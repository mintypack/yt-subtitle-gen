import asyncio

from app.events import EventBus
from app.worker.queue import JobQueue


def run(coro):
    return asyncio.run(coro)


# Event bus


def test_a_subscriber_receives_a_published_event():
    async def scenario():
        bus = EventBus()
        stream = bus.subscribe("job-1")
        bus.publish("job-1", {"step": "fetch"})
        return await asyncio.wait_for(stream.get(), timeout=1)

    assert run(scenario()) == {"step": "fetch"}


def test_every_subscriber_receives_the_same_event():
    async def scenario():
        bus = EventBus()
        a, b = bus.subscribe("job-1"), bus.subscribe("job-1")
        bus.publish("job-1", {"step": "build"})
        return await a.get(), await b.get()

    first, second = run(scenario())
    assert first == second == {"step": "build"}


def test_events_do_not_leak_between_jobs():
    async def scenario():
        bus = EventBus()
        other = bus.subscribe("job-2")
        bus.publish("job-1", {"step": "fetch"})
        return other.qsize()

    assert run(scenario()) == 0


def test_unsubscribing_stops_delivery():
    async def scenario():
        bus = EventBus()
        stream = bus.subscribe("job-1")
        bus.unsubscribe("job-1", stream)
        bus.publish("job-1", {"step": "fetch"})
        return stream.qsize(), bus.subscriber_count("job-1")

    assert run(scenario()) == (0, 0)


def test_publishing_with_no_subscribers_is_harmless():
    async def scenario():
        EventBus().publish("nobody-listening", {"step": "fetch"})

    run(scenario())


# Job queue


def test_queued_jobs_run_one_at_a_time_in_order():
    order = []

    async def runner(job_id):
        order.append(f"start:{job_id}")
        await asyncio.sleep(0)
        order.append(f"end:{job_id}")

    async def scenario():
        queue = JobQueue(runner)
        queue.start()
        queue.enqueue("a")
        queue.enqueue("b")
        await queue.join()
        await queue.stop()

    run(scenario())

    assert order == ["start:a", "end:a", "start:b", "end:b"]


def test_cancelling_a_queued_job_stops_it_from_running():
    ran = []

    async def runner(job_id):
        ran.append(job_id)

    async def scenario():
        queue = JobQueue(runner)
        queue.enqueue("a")
        queue.enqueue("b")
        queue.cancel("a")
        queue.start()
        await queue.join()
        await queue.stop()

    run(scenario())

    assert ran == ["b"]


def test_a_running_job_can_see_that_it_was_cancelled():
    seen = {}

    async def runner(job_id):
        queue = seen["queue"]
        queue.cancel(job_id)
        seen["cancelled"] = queue.is_cancelled(job_id)

    async def scenario():
        queue = JobQueue(runner)
        seen["queue"] = queue
        queue.start()
        queue.enqueue("a")
        await queue.join()
        await queue.stop()

    run(scenario())

    assert seen["cancelled"] is True


def test_the_queue_keeps_going_after_a_job_raises():
    ran = []

    async def runner(job_id):
        ran.append(job_id)
        if job_id == "a":
            raise RuntimeError("boom")

    async def scenario():
        queue = JobQueue(runner)
        queue.start()
        queue.enqueue("a")
        queue.enqueue("b")
        await queue.join()
        await queue.stop()

    run(scenario())

    assert ran == ["a", "b"]


def test_the_queue_reports_which_job_is_running():
    seen = {}

    async def runner(job_id):
        seen["current"] = seen["queue"].current

    async def scenario():
        queue = JobQueue(runner)
        seen["queue"] = queue
        queue.start()
        queue.enqueue("a")
        await queue.join()
        seen["after"] = queue.current
        await queue.stop()

    run(scenario())

    assert seen["current"] == "a"
    assert seen["after"] is None


def test_requeueing_a_job_clears_an_earlier_cancel():
    ran = []

    async def runner(job_id):
        ran.append(job_id)

    async def scenario():
        queue = JobQueue(runner)
        queue.cancel("a")
        queue.enqueue("a")
        queue.start()
        await queue.join()
        await queue.stop()

    run(scenario())

    assert ran == ["a"]


def test_cancel_then_requeue_runs_the_job_once():
    ran = []

    async def runner(job_id):
        ran.append(job_id)

    async def scenario():
        queue = JobQueue(runner)
        queue.enqueue("a")
        queue.cancel("a")
        queue.enqueue("a")
        queue.start()
        await queue.join()
        await queue.stop()

    run(scenario())

    assert ran == ["a"]
