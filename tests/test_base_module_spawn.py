# SPDX-License-Identifier: LicenseRef-CAL-0.5
# Copyright (c) 2026 Kaine.One <kaine.one@tuta.com>

from __future__ import annotations

import asyncio
import inspect
import time
from typing import Any, ClassVar

import pytest

from kaine.cycle.supervisor import Supervisor, SupervisorConfig
from kaine.entity_clock import EntityClock
from kaine.modules.base import BaseModule, _current_tick
from kaine.modules.context_services import ModuleContext


class FakeBus:
    async def current_workspace_id(self) -> str:
        return "$"


class Mod(BaseModule):
    name: ClassVar[str] = "fake"

    def __init__(self, bus: Any = None, clock: EntityClock | None = None) -> None:
        super().__init__(bus if bus is not None else FakeBus())  # type: ignore[arg-type]
        if clock is not None:
            self.attach_context(ModuleContext.build(clock))

    async def on_workspace(self, snapshot: Any) -> None:
        return


def _supervisor():
    return Supervisor(
        registry=[],
        fork_manager=None,
        kaine_config={},
        config=SupervisorConfig.from_section({}),
        rebuild_module=lambda name: None,
        bus=None,
    )


async def _none():
    return


@pytest.mark.asyncio
async def test_finished_one_shot_leaves_the_module_alive():
    m = Mod(clock=EntityClock())
    async def work():
        return
    task = m.spawn(work(), name="one")
    assert task not in m._tasks, "a finished task in _tasks reads as a crash"
    assert _supervisor().assess(m).state == "alive"
    await task
    assert _supervisor().assess(m).state == "alive"
    await asyncio.sleep(0)
    assert task not in m._tasks
    assert _supervisor().assess(m).state == "alive"


@pytest.mark.asyncio
async def test_failed_one_shot_counts_in_health_and_is_logged(caplog):
    caplog.set_level("ERROR")
    m = Mod(clock=EntityClock())
    async def work():
        raise RuntimeError("boom")
    task = m.spawn(work(), name="one")
    with pytest.raises(RuntimeError):
        await task
    await asyncio.sleep(0)
    assert m.health()["tasks_failed"] == 1
    assert _supervisor().assess(m).state == "dead"
    assert m.name in caplog.text
    assert task.get_name() in caplog.text


@pytest.mark.asyncio
async def test_one_shot_on_error_log_does_not_count(caplog):
    caplog.set_level("ERROR")
    m = Mod(clock=EntityClock())
    async def work():
        raise RuntimeError("boom")
    task = m.spawn(work(), name="one", on_error="log")
    with pytest.raises(RuntimeError):
        await task
    await asyncio.sleep(0)
    assert m.health()["tasks_failed"] == 0
    assert _supervisor().assess(m).state == "alive"


@pytest.mark.asyncio
async def test_one_shot_is_tracked_inside_a_tick():
    m = Mod(clock=EntityClock())
    async def work():
        await asyncio.sleep(0)
        return
    token = _current_tick.set(7)
    try:
        task = m.spawn(work(), name="one", track=True)
    finally:
        _current_tick.reset(token)
    assert any(task in tasks for tasks in m._tracked_tasks.values())
    await task


@pytest.mark.asyncio
async def test_track_false_is_not_tracked():
    m = Mod(clock=EntityClock())
    async def work():
        return
    token = _current_tick.set(7)
    try:
        task = m.spawn(work(), name="one", track=False)
    finally:
        _current_tick.reset(token)
    assert m._tracked_tasks == {}
    await task


@pytest.mark.asyncio
async def test_periodic_repeats_and_stops_with_shutdown():
    m = Mod(clock=EntityClock())
    runs = []
    async def work():
        runs.append(1)
    task = m.spawn(work, name="p", every_s=0.05)
    await asyncio.sleep(0.2)  # infrastructural: real time
    before = len(runs)
    assert before >= 2
    await m.shutdown()
    await asyncio.sleep(0.15)  # infrastructural: real time
    assert len(runs) == before
    assert task.done()


@pytest.mark.asyncio
async def test_periodic_is_never_tracked_and_has_no_tick():
    m = Mod(clock=EntityClock())
    async def work():
        assert _current_tick.get() is None
    token = _current_tick.set(7)
    try:
        task = m.spawn(work, name="p", every_s=0.05, track=True)
    finally:
        _current_tick.reset(token)
    assert m._tracked_tasks == {}
    await asyncio.sleep(0.12)  # infrastructural: real time
    await m.shutdown()
    await asyncio.gather(task, return_exceptions=True)


@pytest.mark.asyncio
async def test_periodic_failure_ends_the_loop():
    m = Mod(clock=EntityClock())
    runs = {"n": 0}
    async def work():
        runs["n"] += 1
        if runs["n"] == 2:
            raise RuntimeError("boom")
    task = m.spawn(work, name="p", every_s=0.05, on_error="fail")
    await asyncio.sleep(0.3)  # infrastructural: real time
    assert task.done()
    assert isinstance(task.exception(), RuntimeError)
    assert m.health()["tasks_failed"] == 1
    assert _supervisor().assess(m).state == "dead"
    assert runs["n"] == 2


@pytest.mark.asyncio
async def test_periodic_on_error_log_continues():
    m = Mod(clock=EntityClock())
    runs = {"n": 0}
    async def work():
        runs["n"] += 1
        if runs["n"] == 1:
            raise RuntimeError("boom")
    task = m.spawn(work, name="p", every_s=0.05, on_error="log")
    await asyncio.sleep(0.25)  # infrastructural: real time
    assert runs["n"] >= 2
    await m.shutdown()
    await asyncio.gather(task, return_exceptions=True)


@pytest.mark.asyncio
async def test_entity_clock_interval_dilates():
    mono = [0.0]
    def monotonic():
        return mono[0]
    clock = EntityClock(scale=0.5, monotonic=monotonic, real_sleep=asyncio.sleep)
    m = Mod(clock=clock)
    runs = []
    async def work():
        runs.append(clock.now())
    task = m.spawn(work, name="p", every_s=0.1, clock="entity")
    t0 = time.monotonic()
    while len(runs) < 2 and time.monotonic() - t0 < 2.0:
        mono[0] += 0.02
        await asyncio.sleep(0.01)  # infrastructural: real time
    await m.shutdown()
    await asyncio.gather(task, return_exceptions=True)
    assert len(runs) >= 2
    # 0.1 entity seconds at half speed is 0.2 seconds of the injected real clock.
    assert runs[1] - runs[0] >= 0.1
    assert mono[0] >= 0.2


@pytest.mark.asyncio
async def test_entity_clock_interval_holds_at_scale_zero():
    mono = [0.0]
    reads = [0]
    def monotonic():
        reads[0] += 1
        return mono[0]
    clock = EntityClock(scale=0.0, monotonic=monotonic, real_sleep=asyncio.sleep)
    m = Mod(clock=clock)
    runs = []
    async def work():
        runs.append(1)
    task = m.spawn(work, name="p", every_s=0.1, clock="entity")
    await asyncio.sleep(0.15)  # infrastructural: real time
    assert len(runs) == 1
    assert reads[0] < 20, "the frozen wait is spinning"
    clock.scale = 1.0
    start = time.monotonic()
    while len(runs) < 2 and time.monotonic() - start < 2.0:
        mono[0] += 0.02
        await asyncio.sleep(0.01)  # infrastructural: real time
    await m.shutdown()
    await asyncio.gather(task, return_exceptions=True)
    assert len(runs) >= 2


@pytest.mark.asyncio
async def test_wall_clock_ignores_scale():
    clock = EntityClock(scale=0.0)
    m = Mod(clock=clock)
    runs = []
    async def work():
        runs.append(1)
    task = m.spawn(work, name="p", every_s=0.1, clock="wall")
    await asyncio.sleep(0.22)  # infrastructural: real time
    assert len(runs) >= 2
    await m.shutdown()
    await asyncio.gather(task, return_exceptions=True)


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        ({"every_s": 0}, ValueError),
        ({"every_s": -1.0}, ValueError),
        ({"every_s": float("nan")}, ValueError),
        ({"every_s": float("inf")}, ValueError),
        ({"clock": "bogus"}, ValueError),
        ({"on_error": "bogus"}, ValueError),
        ({"every_s": 0.1}, TypeError),
    ],
)
@pytest.mark.asyncio
async def test_bad_arguments_raise_and_close_the_coroutine(kwargs, error):
    m = Mod(clock=EntityClock())
    coro = _none()
    with pytest.raises(error):
        m.spawn(coro, name="x", **kwargs)
    assert inspect.getcoroutinestate(coro) == inspect.CORO_CLOSED
    assert not m._tasks and not m._work


@pytest.mark.asyncio
async def test_one_shot_callable_raises():
    with pytest.raises(TypeError):
        Mod(clock=EntityClock()).spawn(lambda: None, name="x")


@pytest.mark.asyncio
async def test_entity_periodic_without_context_raises_at_call():
    m = Mod(bus=FakeBus(), clock=None)
    with pytest.raises(RuntimeError):
        m.spawn(lambda: _none(), name="p", every_s=0.1, clock="entity")
