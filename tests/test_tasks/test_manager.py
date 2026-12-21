"""Tests for z8ter.tasks.TaskManager."""

from __future__ import annotations

import asyncio
import logging
import warnings
from pathlib import Path

import pytest

import z8ter
from z8ter.tasks import TaskManager


def test_sync_task_inherits_app_directory(tmp_path: Path) -> None:
    manager = TaskManager()
    observed: list[Path] = []

    def read_app_dir() -> None:
        observed.append(z8ter.get_app_dir())

    async def scenario() -> None:
        z8ter.set_app_dir(tmp_path)
        await manager.spawn(read_app_dir)

    asyncio.run(scenario())
    assert observed == [tmp_path.resolve()]


def test_startup_tasks_run_on_start() -> None:
    manager = TaskManager()
    ran: list[str] = []

    async def async_startup() -> None:
        ran.append("async")

    def sync_startup(tag: str) -> None:
        ran.append(tag)

    manager.add_startup_task(async_startup)
    manager.add_startup_task(sync_startup, "sync")

    async def scenario() -> None:
        await manager.start()
        await manager.stop()

    asyncio.run(scenario())
    assert ran == ["async", "sync"]


def test_interval_task_runs_repeatedly() -> None:
    manager = TaskManager()
    ticks: list[int] = []

    manager.add_interval_task(lambda: ticks.append(1), seconds=0.02, name="ticker")

    async def scenario() -> None:
        await manager.start()
        await asyncio.sleep(0.11)
        await manager.stop()

    asyncio.run(scenario())
    assert len(ticks) >= 2


def test_interval_decorator_and_run_immediately() -> None:
    manager = TaskManager()
    ticks: list[int] = []

    @manager.interval(seconds=60, run_immediately=True)
    async def tick() -> None:
        ticks.append(1)

    async def scenario() -> None:
        await manager.start()
        # Yield so the interval loop task gets a chance to do its
        # immediate run before we cancel it.
        await asyncio.sleep(0.05)
        await manager.stop()

    asyncio.run(scenario())
    # Ran exactly once at startup; the 60s interval never elapsed.
    assert ticks == [1]


@pytest.mark.parametrize("seconds", [0, -1, float("nan"), float("inf")])
def test_invalid_interval_rejected(seconds: float) -> None:
    manager = TaskManager()
    with pytest.raises(ValueError, match="must be > 0"):
        manager.add_interval_task(lambda: None, seconds=seconds)


def test_interval_registered_during_startup_runs_once_after_startup() -> None:
    manager = TaskManager()
    events: list[str] = []

    async def tick() -> None:
        events.append("tick")

    async def register() -> None:
        manager.add_interval_task(tick, seconds=60, run_immediately=True)
        await asyncio.sleep(0)
        events.append("ready")

    async def scenario() -> None:
        manager.add_startup_task(register)
        await manager.start()
        await asyncio.sleep(0)
        await manager.stop()

    asyncio.run(scenario())
    assert events == ["ready", "tick"]


def test_cancelled_startup_cleans_up_and_allows_restart() -> None:
    async def scenario() -> None:
        manager = TaskManager()
        running = asyncio.Event()
        stopped = asyncio.Event()

        async def job() -> None:
            running.set()
            try:
                await asyncio.Event().wait()
            finally:
                stopped.set()

        async def startup() -> None:
            if not stopped.is_set():
                manager.spawn(job)
                await asyncio.Event().wait()

        manager.add_startup_task(startup)
        start = asyncio.create_task(manager.start())
        await asyncio.wait_for(running.wait(), timeout=1)
        start.cancel()
        with pytest.raises(asyncio.CancelledError):
            await start
        assert not manager.started
        assert stopped.is_set()
        await manager.start()
        assert manager.started
        await manager.stop()

    asyncio.run(scenario())


def test_stop_cancels_standalone_spawn_before_first_tick() -> None:
    async def scenario() -> None:
        manager = TaskManager()
        task = manager.spawn(asyncio.sleep, 60)
        await manager.stop()
        assert task.cancelled()

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", RuntimeWarning)
        asyncio.run(scenario())
    assert not any("never awaited" in str(w.message) for w in caught)


def test_shutdown_timeout_tracks_late_interval_until_it_finishes(caplog) -> None:
    async def scenario() -> None:
        manager = TaskManager()
        running = asyncio.Event()
        release = asyncio.Event()

        @manager.interval(seconds=60, run_immediately=True)
        async def tick() -> None:
            running.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                await release.wait()

        await manager.start()
        await asyncio.wait_for(running.wait(), timeout=1)
        await manager.stop(timeout=0)
        assert len(manager._running_tasks) == 1
        late_task = next(iter(manager._running_tasks))
        await manager.start()
        release.set()
        await asyncio.wait_for(late_task, timeout=1)
        assert late_task not in manager._running_tasks
        await manager.stop()

    with caplog.at_level(logging.WARNING, logger="z8ter.tasks"):
        asyncio.run(scenario())
    assert "1 background task(s) still running" in caplog.text


def test_shutdown_rejects_new_work_from_cancellation_handlers() -> None:
    async def scenario() -> None:
        manager = TaskManager()
        rejected = asyncio.Event()

        async def job() -> None:
            try:
                await asyncio.sleep(60)
            finally:
                with pytest.raises(RuntimeError, match="during shutdown"):
                    manager.spawn(asyncio.sleep, 60)
                rejected.set()

        await manager.start()
        manager.spawn(job)
        await asyncio.sleep(0)
        await manager.stop()
        assert rejected.is_set()
        assert not manager._running_tasks

    asyncio.run(scenario())


def test_failing_task_logged_and_schedule_survives(caplog) -> None:
    manager = TaskManager()
    ticks: list[int] = []

    def flaky() -> None:
        ticks.append(1)
        raise RuntimeError("boom")

    manager.add_interval_task(flaky, seconds=0.02, name="flaky")

    async def scenario() -> None:
        await manager.start()
        await asyncio.sleep(0.07)
        await manager.stop()

    with caplog.at_level(logging.ERROR, logger="z8ter.tasks"):
        asyncio.run(scenario())

    assert len(ticks) >= 2  # kept running after the first failure
    assert "flaky" in caplog.text


def test_spawn_fire_and_forget() -> None:
    manager = TaskManager()
    done: list[str] = []

    async def job(tag: str) -> None:
        done.append(tag)

    async def scenario() -> None:
        task = manager.spawn(job, "one")
        await task

    asyncio.run(scenario())
    assert done == ["one"]


def test_start_is_idempotent() -> None:
    manager = TaskManager()
    ran: list[int] = []
    manager.add_startup_task(lambda: ran.append(1))

    async def scenario() -> None:
        await manager.start()
        await manager.start()
        await manager.stop()

    asyncio.run(scenario())
    assert ran == [1]


def test_lifespan_starts_and_stops_manager() -> None:
    from starlette.testclient import TestClient

    from z8ter.builders.app_builder import AppBuilder

    builder = AppBuilder()
    builder.use_background_tasks(session_cleanup_interval=None)
    app = builder.build(debug=True)
    manager = app.starlette_app.state.task_manager
    assert isinstance(manager, TaskManager)
    assert not manager.started

    with TestClient(app.starlette_app):
        assert manager.started
    assert not manager.started


def test_session_cleanup_task_registered() -> None:
    from z8ter.builders.app_builder import AppBuilder

    builder = AppBuilder()
    builder.use_background_tasks(session_cleanup_interval=3600)
    app = builder.build(debug=True)
    manager = app.starlette_app.state.task_manager
    names = [spec.name for spec in manager._interval_specs]
    assert "session_cleanup" in names
