"""
In-process pub/sub for job progress. Backs the SSE endpoint.

One queue per subscriber, so two browser tabs watching the same job each get
their own copy of every event.
"""

import asyncio


class EventBus:
    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue]] = {}

    def subscribe(self, job_id: str) -> asyncio.Queue:
        """Open a stream of events for one job."""
        stream: asyncio.Queue = asyncio.Queue()
        self._subscribers.setdefault(job_id, set()).add(stream)
        return stream

    def unsubscribe(self, job_id: str, stream: asyncio.Queue) -> None:
        """Close a stream. Safe to call twice."""
        streams = self._subscribers.get(job_id)
        if not streams:
            return
        streams.discard(stream)
        if not streams:
            del self._subscribers[job_id]

    def publish(self, job_id: str, event: dict) -> None:
        """Hand an event to everyone watching this job.

        Call this from the event loop thread. Worker code running in a thread
        pool should go through publish_from_thread instead.
        """
        for stream in list(self._subscribers.get(job_id, ())):
            stream.put_nowait(event)

    def publish_from_thread(
        self, loop: asyncio.AbstractEventLoop, job_id: str, event: dict
    ) -> None:
        """Publish from a worker thread by hopping back onto the event loop."""
        loop.call_soon_threadsafe(self.publish, job_id, event)

    def subscriber_count(self, job_id: str) -> int:
        return len(self._subscribers.get(job_id, ()))


bus = EventBus()
