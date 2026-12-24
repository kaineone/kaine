# SPDX-License-Identifier: LicenseRef-CAL-0.5
# Copyright (c) 2026 Kaine.One <kaine.one@tuta.com>

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import Any, ClassVar

import pytest

from kaine.bus.client import AsyncBus
from kaine.bus.schema import validate_event
from kaine.entity_clock import EntityClock
from kaine.modules.base import BaseModule
from kaine.modules.context_services import ModuleContext


class Mod(BaseModule):
    name: ClassVar[str] = "fake"

    def __init__(self, bus: Any, clock: EntityClock | None = None) -> None:
        super().__init__(bus)  # type: ignore[arg-type]
        if clock is not None:
            self.attach_context(ModuleContext.build(clock))

    async def on_workspace(self, snapshot: Any) -> None:
        return


def _event(payload: dict[str, Any]):
    return validate_event(
        source="test",
        type="e",
        payload=payload,
        salience=0.5,
        timestamp=datetime.now(timezone.utc),
    )


STREAM = "test.out"


async def _publish(bus: AsyncBus, payload: dict[str, Any]) -> str:
    return await bus.publish(_event(payload))


@pytest.mark.asyncio
async def test_tail_start_skips_history_and_delivers_new_entries(fake_async_bus):
    bus = fake_async_bus
    await _publish(bus, {"n": 0})
    m = Mod(bus, EntityClock())
    received: list[int] = []

    async def handler(entry_id, event):
        received.append(event.payload["n"])

    task = await m.subscribe(STREAM, handler, cursor_key="c", origin="tail")
    await _publish(bus, {"n": 1})
    await asyncio.sleep(0.15)  # infrastructural: real time
    await m.shutdown()
    await asyncio.gather(task, return_exceptions=True)
    assert received == [1]


@pytest.mark.asyncio
async def test_origin_start_delivers_history(fake_async_bus):
    bus = fake_async_bus
    for n in (1, 2, 3):
        await _publish(bus, {"n": n})
    m = Mod(bus, EntityClock())
    received: list[int] = []

    async def handler(entry_id, event):
        received.append(event.payload["n"])

    task = await m.subscribe(STREAM, handler, cursor_key="c", origin="start")
    await asyncio.sleep(0.15)  # infrastructural: real time
    await m.shutdown()
    await asyncio.gather(task, return_exceptions=True)
    assert received == [1, 2, 3]


@pytest.mark.asyncio
async def test_cursor_round_trips_through_serialize(fake_async_bus):
    bus = fake_async_bus
    await _publish(bus, {"n": 1})
    m1 = Mod(bus, EntityClock())
    received1: list[int] = []

    async def handler1(entry_id, event):
        received1.append(event.payload["n"])

    task1 = await m1.subscribe(STREAM, handler1, cursor_key="c", resume=True, origin="start")
    await asyncio.sleep(0.1)  # infrastructural: real time
    state = json.loads(json.dumps(m1.serialize()))
    await m1.shutdown()
    await asyncio.gather(task1, return_exceptions=True)

    await _publish(bus, {"n": 2})
    m2 = Mod(bus, EntityClock())
    m2.deserialize(state)
    received2: list[int] = []

    async def handler2(entry_id, event):
        received2.append(event.payload["n"])

    task2 = await m2.subscribe(STREAM, handler2, cursor_key="c", resume=True)
    await asyncio.sleep(0.15)  # infrastructural: real time
    await m2.shutdown()
    await asyncio.gather(task2, return_exceptions=True)
    assert received1 == [1]
    assert received2 == [2]


@pytest.mark.asyncio
async def test_resume_with_nothing_saved_starts_at_the_tail(fake_async_bus):
    bus = fake_async_bus
    await _publish(bus, {"n": 1})
    m = Mod(bus, EntityClock())
    received: list[int] = []

    async def handler(entry_id, event):
        received.append(event.payload["n"])

    await m.subscribe(STREAM, handler, cursor_key="c", resume=True)
    await _publish(bus, {"n": 2})
    await asyncio.sleep(0.15)  # infrastructural: real time
    await m.shutdown()
    assert received == [2]


@pytest.mark.asyncio
async def test_saved_cursors_survive_shutdown_and_an_idle_restore(fake_async_bus):
    # The supervisor serializes a module after shutting it down, and a restored
    # cursor may be saved again before anything subscribes to it.
    bus = fake_async_bus
    entry_id = await _publish(bus, {"n": 1})
    m = Mod(bus, EntityClock())

    async def handler(entry_id, event):
        return None

    await m.subscribe(STREAM, handler, cursor_key="c", resume=True, origin="start")
    await asyncio.sleep(0.1)  # infrastructural: real time
    await m.shutdown()
    assert m.serialize() == {"_cursors": {"c": entry_id}}

    idle = Mod(bus, EntityClock())
    idle.deserialize({"_cursors": {"c": entry_id}})
    assert idle.serialize() == {"_cursors": {"c": entry_id}}


@pytest.mark.asyncio
async def test_restoring_does_not_move_a_live_cursor_back(fake_async_bus):
    bus = fake_async_bus
    old = await _publish(bus, {"n": 1})
    new = await _publish(bus, {"n": 2})
    m = Mod(bus, EntityClock())

    async def handler(entry_id, event):
        return None

    await m.subscribe(STREAM, handler, cursor_key="c", resume=True)
    m.deserialize({"_cursors": {"c": old}})
    assert m.serialize() == {"_cursors": {"c": new}}
    await m.shutdown()


@pytest.mark.asyncio
async def test_failed_tail_lookup_frees_the_key(fake_async_bus, monkeypatch):
    bus = fake_async_bus
    m = Mod(bus, EntityClock())

    async def handler(entry_id, event):
        return None

    async def broken(*args, **kwargs):
        raise RuntimeError("lookup boom")

    with monkeypatch.context() as patch:
        patch.setattr("kaine.modules.base.tail_id", broken)
        with pytest.raises(RuntimeError):
            await m.subscribe(STREAM, handler, cursor_key="c", strict_tail=True)
    await m.subscribe(STREAM, handler, cursor_key="c")
    await m.shutdown()


@pytest.mark.asyncio
async def test_without_resume_no_cursor_is_saved(fake_async_bus):
    bus = fake_async_bus
    await _publish(bus, {"n": 1})
    m = Mod(bus, EntityClock())
    received: list[int] = []

    async def handler(entry_id, event):
        received.append(event.payload["n"])

    task = await m.subscribe(STREAM, handler, cursor_key="c", origin="start")
    await asyncio.sleep(0.1)  # infrastructural: real time
    assert m.serialize() == {}
    await m.shutdown()
    await asyncio.gather(task, return_exceptions=True)


@pytest.mark.asyncio
async def test_undecodable_batch_advances_the_cursor(fake_async_bus):
    bus = fake_async_bus
    for _ in range(2):
        await bus.client.xadd(STREAM, {"junk": "x"}, approximate=True)
    await _publish(bus, {"n": 42})
    m = Mod(bus, EntityClock())
    received: list[int] = []

    async def handler(entry_id, event):
        received.append(event.payload["n"])

    task = await m.subscribe(STREAM, handler, cursor_key="c", origin="start", count=1)
    await asyncio.sleep(0.2)  # infrastructural: real time
    await m.shutdown()
    await asyncio.gather(task, return_exceptions=True)
    assert received == [42]


@pytest.mark.asyncio
async def test_stop_mid_batch_leaves_later_entries_unread(fake_async_bus):
    bus = fake_async_bus
    for n in (1, 2, 3):
        await _publish(bus, {"n": n})
    m = Mod(bus, EntityClock())
    received: list[int] = []

    async def handler(entry_id, event):
        received.append(event.payload["n"])
        m._stopped.set()

    task = await m.subscribe(STREAM, handler, cursor_key="c", origin="start", count=10)
    await asyncio.sleep(0.1)  # infrastructural: real time
    await asyncio.gather(task, return_exceptions=True)
    assert received == [1]


@pytest.mark.asyncio
async def test_failing_handler_fails_the_task_and_is_not_replayed(fake_async_bus, caplog):
    caplog.set_level("ERROR")
    bus = fake_async_bus
    entry_id_first = await _publish(bus, {"secret": "zebra"})
    m = Mod(bus, EntityClock())
    received: list[str] = []

    async def handler(entry_id, event):
        received.append(str(event.payload.get("secret", "")))
        # An exception that quotes the event, as a validation error does.
        raise RuntimeError(f"bad value {event.payload}")

    task = await m.subscribe(STREAM, handler, cursor_key="c", origin="start")
    await asyncio.sleep(0.1)  # infrastructural: real time
    await asyncio.gather(task, return_exceptions=True)
    assert m.health()["tasks_failed"] == 1
    assert entry_id_first in caplog.text
    assert "RuntimeError" in caplog.text
    assert "zebra" not in caplog.text

    await m.restart()
    received_after: list[str] = []

    async def handler2(entry_id, event):
        received_after.append(str(event.payload.get("type", "new")))
        return None

    await _publish(bus, {"type": "new"})
    task2 = await m.subscribe(STREAM, handler2, cursor_key="c", resume=True)
    await asyncio.sleep(0.15)  # infrastructural: real time
    await m.shutdown()
    await asyncio.gather(task2, return_exceptions=True)
    assert received_after == ["new"]


@pytest.mark.asyncio
async def test_read_errors_retry_and_log_once_per_streak(fake_async_bus, caplog):
    caplog.set_level("WARNING")
    bus = fake_async_bus
    await _publish(bus, {"n": 7})
    m = Mod(bus, EntityClock())

    real_read = bus.read_entries
    calls = {"n": 0}

    async def patched(stream, *, last_id="0", count=100, block_ms=0, **kw):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("read boom")
        return await real_read(stream, last_id=last_id, count=count, block_ms=block_ms, **kw)

    bus.read_entries = patched  # type: ignore[assignment]

    received: list[int] = []

    async def handler(entry_id, event):
        received.append(event.payload["n"])

    task = await m.subscribe(STREAM, handler, cursor_key="c", origin="start")
    await asyncio.sleep(0.6)  # infrastructural: real time (0.5 retry)
    await m.shutdown()
    await asyncio.gather(task, return_exceptions=True)
    bus.read_entries = real_read
    assert received == [7]
    warnings = [r for r in caplog.records if "read failed" in r.getMessage()]
    assert len(warnings) == 1


@pytest.mark.asyncio
async def test_duplicate_cursor_key_raises(fake_async_bus):
    bus = fake_async_bus
    m = Mod(bus, EntityClock())

    async def handler(entry_id, event):
        return None

    task = await m.subscribe(STREAM, handler, cursor_key="c", origin="tail")
    with pytest.raises(ValueError):
        await m.subscribe(STREAM, handler, cursor_key="c", origin="tail")
    await m.restart()
    task2 = await m.subscribe(STREAM, handler, cursor_key="c", origin="tail")
    await m.shutdown()
    await asyncio.gather(task, task2, return_exceptions=True)


@pytest.mark.asyncio
async def test_malformed_saved_cursors_are_ignored():
    bus = AsyncBus.__new__(AsyncBus)
    m = Mod.__new__(Mod)
    BaseModule.__init__(m, bus)  # type: ignore[arg-type]
    assert m._subscription_cursors == {}
    m.deserialize({"_cursors": {"a": 1, 2: "b", "ok": "v"}})
    assert m._subscription_cursors == {"ok": "v"}
    m.deserialize(None)  # type: ignore[arg-type]
    m.deserialize({"_cursors": "nope"})
    m.deserialize("junk")  # type: ignore[arg-type]
    assert m._subscription_cursors == {"ok": "v"}

