"""
Serial job queue. One job runs at a time, the rest wait.

The machine has a single GPU, so running two transcriptions at once would only
make both slower. Cancellation is cooperative: cancel() raises a flag and the
pipeline checks it between steps.
"""

import asyncio
import logging

logger = logging.getLogger(__name__)


class JobQueue:
    def __init__(self, runner=None) -> None:
        self.runner = runner
        self.current: str | None = None
        self._queue: asyncio.Queue[str] = asyncio.Queue()
        self._worker: asyncio.Task | None = None
        self._cancelled: set[str] = set()
        # Ids waiting in the queue, so a job is never queued twice.
        self._pending: set[str] = set()

    def start(self) -> None:
        """Start draining the queue. Does nothing if already running."""
        if self._worker is None or self._worker.done():
            self._worker = asyncio.create_task(self._drain())

    async def stop(self) -> None:
        """Stop draining. A job in flight is cut off at its next await."""
        if self._worker is None:
            return
        self._worker.cancel()
        try:
            await self._worker
        except asyncio.CancelledError:
            pass
        self._worker = None

    def enqueue(self, job_id: str) -> None:
        """Add a job to the back of the queue, clearing any earlier cancel.

        A job already waiting keeps its place instead of being queued again.
        """
        self._cancelled.discard(job_id)
        if job_id in self._pending:
            return
        self._pending.add(job_id)
        self._queue.put_nowait(job_id)

    def cancel(self, job_id: str) -> None:
        """Ask a job to stop. Queued jobs are skipped, running jobs stop at
        the next step boundary."""
        self._cancelled.add(job_id)

    def is_cancelled(self, job_id: str) -> bool:
        return job_id in self._cancelled

    def pending(self) -> int:
        return self._queue.qsize()

    async def join(self) -> None:
        """Wait until everything queued so far has been handled."""
        await self._queue.join()

    async def _drain(self) -> None:
        while True:
            job_id = await self._queue.get()
            try:
                self._pending.discard(job_id)
                if self.is_cancelled(job_id):
                    continue
                self.current = job_id
                if self.runner is not None:
                    await self.runner(job_id)
            except Exception:
                # One bad job must not take the worker down with it.
                logger.exception("Job %s failed in the worker", job_id)
            finally:
                # Runs on cancellation too, so the count stays right.
                self.current = None
                self._cancelled.discard(job_id)
                self._queue.task_done()


job_queue = JobQueue()
