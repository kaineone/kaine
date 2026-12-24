# SPDX-License-Identifier: LicenseRef-CAL-0.5
# Copyright (c) 2026 Kaine.One <kaine.one@tuta.com>

from __future__ import annotations

import asyncio
import contextvars
import logging
import math
import time
import traceback
from abc import ABC
from datetime import datetime, timezone
from typing import Any, ClassVar, Optional

from kaine.bus.client import AsyncBus, tail_id
from kaine.bus.schema import Event, validate_event
from kaine.cycle.types import WorkspaceSnapshot
from kaine.oscillator import NEUTRAL_PHASE, OscillatorProtocol

log = logging.getLogger(__name__)

_current_tick: contextvars.ContextVar[int | None] = contextvars.ContextVar(
    "_current_tick", default=None
)


class BaseModule(ABC):
    """Common contract for every KAINE module.

    Subclasses MUST declare a class-level `name` matching their bus
    output stream prefix (e.g. `name = "interoception"` publishes to `interoception.out`).
    Subclasses override `on_workspace` to react to each global
    broadcast and may override `serialize` and `deserialize` to support
    Phase 7 fork/merge.
    """

    name: ClassVar[str]

    # ENGINEERING EXTENSION (paper §3.4.3): the affect module's drives that this module's
    # events tend to relieve. The salience goal factor reads these declarations
    # (see kaine.workspace.strategies.build_drive_sources). Empty means none.
    relieves_drives: ClassVar[frozenset[str]] = frozenset()

    # Polling interval (real seconds) for entity-clocked periodic spawn waits.
    _SPAWN_POLL_S: ClassVar[float] = 0.05

    # Whether this module can participate in lockstep (tick-driven) time, i.e. it
    # emits tick_done through the workspace loop. Boot refuses lockstep when any
    # registered module sets this False.
    lockstep_capable: ClassVar[bool] = True

    def __init__(self, bus: AsyncBus) -> None:
        self._enforce_name()
        self._bus = bus
        self._tasks: list[asyncio.Task[Any]] = []
        self._stopped = asyncio.Event()
        self._workspace_cursor = "$"
        # Optional oscillatory-binding LIF oscillator (oscillatory-layer).
        # None until attached via attach_oscillator(); modules without one
        # report the neutral phase, so the coherence factor degrades to 1.0.
        self._oscillator: Optional[OscillatorProtocol] = None
        # Shared services (entity clock, path resolution, atomic JSON writer,
        # JSONL sink factory, privacy filter). None until attached by boot
        # via attach_context(); reading .context before attachment raises.
        # Stored under a name distinct from the BroadcastContext that
        # interoception/audition/vision already keep in self._context, so
        # attaching the module context never clobbers that broadcast state.
        self._module_context = None
        # Centralized liveness heartbeat for the supervisor. Bumped after
        # each successful on_workspace and at the end of publish; the cycle's
        # 10 Hz broadcast refreshes it for every live module regardless of
        # the module's own publishing activity, so "quiet" never reads as "hung."
        # infrastructural: real time, not subjective — the liveness watchdog
        # measures real elapsed seconds and must not dilate with time_scale.
        self._last_heartbeat = time.monotonic()
        # Monotonic sequence counter: increments on every publish(), persists
        # across serialize/deserialize, resets only at boot.
        self._seq: int = 0
        # Tasks registered via track() for the current tick. Keyed by tick
        # index; _workspace_loop awaits them before emitting tick_done.
        self._tracked_tasks: dict[int, list[asyncio.Task[Any]]] = {}
        # One-shot work spawned via spawn(): kept out of _tasks so a normal
        # completion never marks the module dead.
        self._work: set[asyncio.Task[Any]] = set()
        # Stream-subscription cursors keyed by cursor_key (ALL subscriptions).
        self._subscription_cursors: dict[str, str] = {}
        # cursor_keys currently active on this module instance.
        self._active_subscriptions: set[str] = set()
        # cursor_keys whose cursor is saved: resume=True subscriptions, and cursors
        # restored by deserialize() that nothing has subscribed to yet.
        self._resume_subscriptions: set[str] = set()

    def _beat(self) -> None:
        # infrastructural: real time, not subjective (liveness heartbeat).
        self._last_heartbeat = time.monotonic()

    def heartbeat_age(self) -> float:
        """Seconds since the last liveness heartbeat (real monotonic time)."""
        # infrastructural: real time, not subjective.
        return time.monotonic() - self._last_heartbeat

    def health(self) -> dict[str, Any]:
        """Operational liveness snapshot for the supervisor.

        Pure and never raises — every task introspection is guarded by
        done()/cancelled() so a pending or cancelled task can't blow up.
        """
        tasks_total = len(self._tasks) + len(self._work)
        tasks_done = 0
        tasks_failed = 0
        for t in self._tasks:
            if not t.done():
                continue
            tasks_done += 1
            if t.cancelled():
                continue
            try:
                if t.exception() is not None:
                    tasks_failed += 1
            except Exception:
                # Defensive: never let introspection raise.
                continue
        return {
            "name": self.name,
            "heartbeat_age_s": self.heartbeat_age(),
            "tasks_total": tasks_total,
            "tasks_done": tasks_done,
            "tasks_failed": tasks_failed,
        }

    async def restart(self) -> None:
        """Light restart: tear down, reset for a fresh start, re-initialize.

        Valid only when construction held no external resources (see
        holds_external_resources). The supervisor uses the heavy rebuild
        path for modules that do.
        """
        await self.shutdown()
        self._stopped = asyncio.Event()
        self._workspace_cursor = "$"
        await self.initialize()

    def holds_external_resources(self) -> bool:
        """Whether this module owns external handles (httpx/Qdrant clients,
        model handles, perception supervisors) that a light restart() cannot
        safely recreate. Modules that do override this to return True so the supervisor
        rebuilds them via the boot factory instead."""
        return False

    @classmethod
    def _enforce_name(cls) -> None:
        if not getattr(cls, "name", None):
            raise TypeError(f"{cls.__name__} must declare a class-level `name: ClassVar[str]`")

    @property
    def bus(self) -> AsyncBus:
        return self._bus

    def _start_task(self, coro: Any, name: str) -> asyncio.Task[Any]:
        return asyncio.create_task(coro, name=f"{self.name}-{name}")

    async def initialize(self) -> None:
        if self._workspace_cursor == "$":
            self._workspace_cursor = await self._bus.current_workspace_id()
        task = self._start_task(self._workspace_loop(), name="workspace")
        self._tasks.append(task)

    async def shutdown(self) -> None:
        self._stopped.set()
        tasks = list(self._tasks) + list(self._work)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._tasks.clear()
        self._work.clear()
        # The cursors and the record of which ones are saved both outlive a stop, so
        # a snapshot taken after it still carries them and a restart can resume.
        self._active_subscriptions.clear()

    async def publish(
        self,
        type_: str,
        payload: dict[str, Any],
        *,
        salience: float = 0.5,
        causal_parent: Optional[str] = None,
        drive_oscillator: bool = True,
    ) -> str:
        tick = _current_tick.get()
        seq = self._seq
        self._seq += 1
        event = validate_event(
            source=self.name,
            type=type_,
            payload=payload,
            salience=salience,
            timestamp=datetime.now(timezone.utc),
            causal_parent=causal_parent,
            tick=tick,
            seq=seq,
        )
        # Drive this module's oscillator (if any) from its own activity. v1
        # uses the published salience as a co-activity proxy for the paper's
        # content-relatedness (see design.md). No-op when no oscillator.
        # Pass drive_oscillator=False for events that are not the module's
        # primary activity signal (e.g. the language module's aggregate speech
        # event, where the mode-specific write is already observed) so the
        # oscillator is not driven twice.
        oscillator = getattr(self, "_oscillator", None)
        if drive_oscillator and oscillator is not None:
            try:
                oscillator.step(float(salience))
            except Exception:
                log.debug("oscillator step failed in module %s", self.name, exc_info=True)
        result = await self._bus.publish(event)
        self._beat()
        return result

    async def on_workspace(self, snapshot: WorkspaceSnapshot) -> None:
        """Override in subclasses to react to each broadcast."""
        return

    def track(self, task: asyncio.Task[Any]) -> None:
        """Register a task as follow-on work for the current tick.

        Tracked tasks carry the current tick in their context and
        their completion is required before tick_done is emitted.
        """
        tick = _current_tick.get()
        if tick is not None:
            self._tracked_tasks.setdefault(tick, []).append(task)

    def attach_oscillator(self, oscillator: Optional[OscillatorProtocol]) -> None:
        """Attach (or clear) this module's oscillatory-binding oscillator.

        Called by the boot wiring when ``[oscillator].enabled`` is true and a
        live oscillator could be constructed. Passing ``None`` (or never
        calling this) leaves the module reporting the neutral phase.
        """
        self._oscillator = oscillator

    def attach_context(self, context: Any) -> None:
        """Attach this module's ``ModuleContext`` (shared cycle services).

        Called by boot wiring after every module is registered and before the
        ``_wire_*`` calls. Mirrors ``attach_oscillator``.
        """
        self._module_context = context

    @property
    def context(self) -> Any:
        ctx = getattr(self, "_module_context", None)
        if ctx is None:
            raise RuntimeError(
                f"module {self.name!r}: no ModuleContext attached; "
                "boot attaches one before initialize()"
            )
        return ctx

    @property
    def oscillator(self) -> Optional[OscillatorProtocol]:
        return getattr(self, "_oscillator", None)

    def phase(self) -> float:
        """Current oscillator phase, or the neutral phase when none is attached.

        A module without an oscillator is indistinguishable, for coherence
        purposes, from every other neutral module — they lock perfectly among
        themselves and so never perturb selection relative to one another.
        """
        oscillator = getattr(self, "_oscillator", None)
        if oscillator is None:
            return NEUTRAL_PHASE
        try:
            return float(oscillator.phase())
        except Exception:
            log.debug("oscillator phase failed in module %s", self.name, exc_info=True)
            return NEUTRAL_PHASE

    def set_frequency(self, scale: float) -> None:
        """Scale this module's LIF oscillator drive frequency by ``scale``.

        Called by ``hypnos-fatigue-phases`` phase 1 to slow oscillators during
        maintenance (e.g. 0.5 = half speed during deep sleep). Delegates to the
        attached oscillator; a true no-op when no oscillator is attached, so
        the sleep module can invoke it unconditionally without error regardless of
        oscillatory-layer deployment status. No-op correctness is exercised by
        ``tests/test_sleep_oscillator_hook.py``.

        Args:
            scale: Multiplicative frequency scaling factor.
        """
        oscillator = getattr(self, "_oscillator", None)
        if oscillator is None:
            return
        try:
            oscillator.set_frequency(float(scale))
        except Exception:
            log.debug("oscillator set_frequency failed in %s", self.name, exc_info=True)

    def serialize(self) -> dict[str, Any]:
        """The module's saved state.

        The base class saves the cursors of ``resume=True`` subscriptions under the
        reserved key ``_cursors``. A module that overrides this and subscribes with
        ``resume=True`` must merge the result of ``super().serialize()``.
        """
        cursors: dict[str, str] = {}
        for key in self._resume_subscriptions:
            if key in self._subscription_cursors:
                cursors[key] = self._subscription_cursors[key]
        if cursors:
            return {"_cursors": cursors}
        return {}

    def deserialize(self, state: dict[str, Any]) -> None:
        """Restore what :meth:`serialize` saved. Never raises on malformed cursors.

        A module that overrides this and subscribes with ``resume=True`` must call
        ``super().deserialize(state)``.
        """
        if not isinstance(state, dict):
            return
        cursors = state.get("_cursors")
        if not isinstance(cursors, dict):
            return
        for key, value in cursors.items():
            if key in self._active_subscriptions:
                # Already following the stream: a restored cursor cannot rewind it, and
                # keeping it would make the next save fall behind the live position.
                continue
            if isinstance(key, str) and isinstance(value, str):
                self._subscription_cursors[key] = value
                self._resume_subscriptions.add(key)

    def spawn(
        self,
        work: Any,
        *,
        name: str,
        every_s: float | None = None,
        clock: str = "entity",
        on_error: str = "fail",
        track: bool = True,
    ) -> asyncio.Task[Any]:
        """Start background work that stops with the module and reports its failures.

        Without ``every_s``, ``work`` is a coroutine that runs once. Inside a tick it
        is tracked, which holds back ``tick_done`` until it ends; pass ``track=False``
        for work that is meant to outlive the tick.

        With ``every_s``, ``work`` is a callable returning an awaitable. It runs at
        once and then after each interval, on the entity clock or, with
        ``clock="wall"``, on real time. Periodic work is never tracked.

        A failure is logged and marks the module failed. ``on_error="log"`` only logs
        it, and periodic work carries on.
        """
        is_coro = asyncio.iscoroutine(work)
        # Argument validation happens before any task is created.
        if clock not in ("entity", "wall") or on_error not in ("fail", "log"):
            if is_coro:
                work.close()
            raise ValueError(f"invalid clock or on_error for spawn in {self.name}")
        if every_s is not None:
            if (
                isinstance(every_s, bool)
                or not isinstance(every_s, (int, float))
                or not math.isfinite(every_s)
                or every_s <= 0
            ):
                if is_coro:
                    work.close()
                raise ValueError(f"every_s must be a finite number > 0 in {self.name}")
        if every_s is None:
            # One-shot work must be a coroutine object.
            if not is_coro:
                raise TypeError(f"spawn one-shot work must be a coroutine in {self.name}")
        else:
            # Periodic work must be a callable.
            if is_coro or not callable(work):
                if is_coro:
                    work.close()
                raise TypeError(f"spawn periodic work must be callable in {self.name}")

        if every_s is None:
            task = self._start_task(work, name=name)
            self._work.add(task)

            def _done(t: asyncio.Task[Any]) -> None:
                self._work.discard(t)
                if t.cancelled():
                    return
                try:
                    exc = t.exception()
                except Exception:
                    exc = None
                if exc is not None:
                    log.error(
                        "spawned task %s in module %s raised",
                        t.get_name(),
                        self.name,
                        exc_info=exc,
                    )
                    if on_error == "fail":
                        self._tasks.append(t)

            task.add_done_callback(_done)
            if track:
                self.track(task)
            return task

        # Periodic work.
        if clock == "entity":
            ctx = self.context  # raises RuntimeError if not attached, at call time
            entity_clock = ctx.clock
        else:
            entity_clock = None

        async def _loop() -> None:
            token = _current_tick.set(None)
            try:
                while not self._stopped.is_set():
                    try:
                        await work()
                    except asyncio.CancelledError:
                        raise
                    except Exception as exc:
                        log.error(
                            "periodic task %s in module %s raised",
                            f"{self.name}-{name}",
                            self.name,
                            exc_info=exc,
                        )
                        if on_error == "fail":
                            raise
                    if self._stopped.is_set():
                        break
                    # infrastructural: real time. The entity-clock branch polls in real
                    # time because EntityClock.sleep returns at once when frozen.
                    if clock == "wall":
                        try:
                            await asyncio.wait_for(
                                self._stopped.wait(), timeout=every_s
                            )
                        except asyncio.TimeoutError:
                            pass  # the interval is over: run again
                    else:
                        deadline = entity_clock.now() + every_s  # type: ignore[union-attr]
                        while not self._stopped.is_set():
                            now = entity_clock.now()  # type: ignore[union-attr]
                            if now >= deadline:
                                break
                            scale = entity_clock.scale  # type: ignore[union-attr]
                            if scale > 0 and not entity_clock.lockstep:  # type: ignore[union-attr]
                                remaining_real = (deadline - now) / scale
                                wait = min(self._SPAWN_POLL_S, remaining_real)
                            else:
                                wait = self._SPAWN_POLL_S
                            if wait <= 0:
                                wait = self._SPAWN_POLL_S
                            try:
                                await asyncio.wait_for(
                                    self._stopped.wait(), timeout=wait
                                )
                            except asyncio.TimeoutError:
                                pass  # not stopped: check the entity clock again
            finally:
                _current_tick.reset(token)

        task = self._start_task(_loop(), name=name)
        self._tasks.append(task)
        return task

    async def subscribe(
        self,
        stream: str,
        handler: Any,
        *,
        cursor_key: str,
        resume: bool = False,
        origin: str = "tail",
        strict_tail: bool = False,
        count: int = 32,
        idle_s: float = 0.05,
    ) -> asyncio.Task[Any]:
        """Follow ``stream``, awaiting ``handler(entry_id, event)`` for each entry.

        Reading starts at the stream's newest entry, or at its first with
        ``origin="start"``. With ``resume=True`` a held cursor for ``cursor_key`` takes
        precedence, and the cursor is saved with the module's state. The start point
        is fixed before this returns, so nothing published afterwards is missed.

        The cursor moves to an entry before its handler runs, so no entry is handled
        twice, even when the handler fails. A failing handler marks the module failed.
        """
        if cursor_key in self._active_subscriptions:
            raise ValueError(f"cursor_key {cursor_key!r} already active in {self.name}")
        if origin not in ("tail", "start"):
            raise ValueError(f"origin must be 'tail' or 'start' in {self.name}")

        # Claimed before the await below, so two concurrent calls cannot share a key.
        self._active_subscriptions.add(cursor_key)
        try:
            held = self._subscription_cursors.get(cursor_key) if resume else None
            if held is not None:
                cursor = held
            elif origin == "tail":
                cursor = await tail_id(self._bus, stream, strict=strict_tail)
            else:
                cursor = "0-0"
        except BaseException:
            self._active_subscriptions.discard(cursor_key)
            raise
        self._subscription_cursors[cursor_key] = cursor
        if resume:
            self._resume_subscriptions.add(cursor_key)
        else:
            self._resume_subscriptions.discard(cursor_key)

        async def _loop() -> None:
            token = _current_tick.set(None)
            read_streak = False
            try:
                cursor_local = self._subscription_cursors[cursor_key]
                while not self._stopped.is_set():
                    try:
                        batch, last_scanned = await self._bus.read_entries(
                            stream, last_id=cursor_local, count=count, block_ms=0
                        )
                        read_streak = False
                    except Exception as exc:
                        if not read_streak:
                            log.warning(
                                "subscribe read failed in module %s stream %s: %r",
                                self.name,
                                stream,
                                exc,
                            )
                            read_streak = True
                        # infrastructural: real time (retry back-off).
                        try:
                            await asyncio.wait_for(self._stopped.wait(), timeout=0.5)
                        except asyncio.TimeoutError:
                            pass  # not stopped: read again
                        continue

                    for entry_id, event in batch:
                        if self._stopped.is_set():
                            return
                        self._subscription_cursors[cursor_key] = entry_id
                        cursor_local = entry_id
                        try:
                            await handler(entry_id, event)
                        except Exception as exc:
                            # The exception's own text can quote the event's payload
                            # (heard speech, for one), so only its type and the code
                            # location are logged.
                            log.error(
                                "subscribe handler in module %s stream %s entry %s "
                                "failed: %s\n%s",
                                self.name,
                                stream,
                                entry_id,
                                type(exc).__name__,
                                "".join(traceback.format_tb(exc.__traceback__)),
                            )
                            raise
                    if last_scanned is not None:
                        self._subscription_cursors[cursor_key] = last_scanned
                        cursor_local = last_scanned
                    else:
                        # infrastructural: real time (idle poll).
                        try:
                            await asyncio.wait_for(
                                self._stopped.wait(), timeout=idle_s
                            )
                        except asyncio.TimeoutError:
                            pass  # not stopped: look for new entries
            finally:
                _current_tick.reset(token)

        task = self._start_task(_loop(), name=cursor_key)
        self._tasks.append(task)
        return task

    async def _workspace_loop(self) -> None:
        try:
            # Prefer the blocking subscriber so idle modules do not poll Redis at
            # 20 Hz when quiet. Fall back to the legacy polling subscriber for
            # test doubles / older bus implementations.
            if hasattr(self._bus, "subscribe_workspace_block"):
                subscriber = self._bus.subscribe_workspace_block(last_id=self._workspace_cursor)
            else:
                subscriber = self._bus.subscribe_workspace(last_id=self._workspace_cursor)
            async for entry_id, payload in subscriber:
                if self._stopped.is_set():
                    break
                self._workspace_cursor = entry_id
                try:
                    snapshot = self._snapshot_from_payload(payload)
                except Exception:
                    log.exception("on_workspace failed in module %s", self.name)
                    continue
                tick = snapshot.tick_index
                token = _current_tick.set(tick)
                try:
                    await self.on_workspace(snapshot)
                    self._beat()
                except Exception:
                    log.exception("on_workspace failed in module %s", self.name)
                finally:
                    tracked = self._tracked_tasks.pop(tick, [])
                    if tracked:
                        await asyncio.gather(*tracked, return_exceptions=True)
                    try:
                        await self.publish(
                            f"{self.name}.tick_done",
                            {"tick": tick},
                            salience=0.0,
                        )
                    except Exception:
                        log.exception("tick_done publish failed in module %s", self.name)
                    _current_tick.reset(token)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("workspace subscription loop crashed in module %s", self.name)

    def _snapshot_from_payload(self, payload: dict[str, Any]) -> WorkspaceSnapshot:
        selected: list[tuple[str, Event]] = []
        for item in payload.get("selected", []) or []:
            ts = item.get("timestamp")
            if isinstance(ts, str):
                ts_value = datetime.fromisoformat(ts)
            else:
                ts_value = ts
            try:
                event = Event(
                    source=item["source"],
                    type=item["type"],
                    payload=item.get("payload") or {},
                    salience=float(item["salience"]),
                    timestamp=ts_value,
                    causal_parent=item.get("causal_parent") or None,
                    tick=item.get("tick"),
                    seq=item.get("seq"),
                )
            except Exception:
                log.warning("dropped malformed broadcast item: %s", item, exc_info=True)
                continue
            selected.append((str(item.get("entry_id", "")), event))
        published_at = payload.get("published_at")
        if (
            isinstance(published_at, bool)
            or not isinstance(published_at, (int, float))
            or not math.isfinite(published_at)
        ):
            published_at = None
        else:
            published_at = float(published_at)
        return WorkspaceSnapshot(
            tick_index=int(payload.get("tick_index", 0)),
            selected_events=selected,
            inhibited=bool(payload.get("inhibited", False)),
            is_experiential=bool(payload.get("is_experiential", False)),
            salience_scores={
                str(k): float(v) for k, v in (payload.get("salience_scores") or {}).items()
            },
            metadata=dict(payload.get("metadata") or {}),
            published_at=published_at,
        )
