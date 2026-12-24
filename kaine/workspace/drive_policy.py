# SPDX-License-Identifier: LicenseRef-CAL-0.5
# Copyright (c) 2026 Kaine.One <kaine.one@tuta.com>

"""Drive-biased executive action selection.

The keystone ``executive-action-intent`` change gave KAINE an inhibition-gated
action layer (:mod:`kaine.workspace.action_selection`) whose default policy only
*responds* to a user utterance. The affect module already publishes ``affect.drive``
threshold-crossing events for its four drives (curiosity, boredom,
social_drive, restlessness) — but until now nothing consumed them. The entity
had motivations that could not move it.

This module closes that loop. :class:`DriveBiasedActionSelectionPolicy`
subsumes the default user-communication handling and, additionally, turns a
drive crossing that reached the (non-inhibited) accessed coalition into an
intent - the paper's framing that executive inhibition is what "prevents the
system from acting on every impulse" (§37): a drive crossing is an impulse,
and only one that was *selected* into the coalition and *not inhibited* can
move the entity.

Mapping (conservative v1):
  - ``social_drive``   → ``speak``  (communicative initiative; external).
  - ``curiosity`` /
    ``boredom`` /
    ``restlessness``   → ``think``  (internal deliberation; never reaches TTS).
    A curiosity crossing marks a progress niche (learning progress is high), so its
    think intent attends to what is being learned rather than to a lack (paper A.4).

Guards (all inherited from the executive design, never bypassing it):
  - the action selection module checks inhibition first; this policy is only called when the
    snapshot is NOT inhibited.
  - At most ONE ``speak`` intent per call. A present user utterance OUTRANKS a
    social-drive initiative (the single speak answers the user).
  - Separate one-in-flight guards for ``speak`` and ``think`` prevent storms;
    each is released when the organ publishes the entity's matching own output
    (``external_speech`` / ``internal_speech``), accessed or not (paper A.6
    step 1), when that output is accessed, or after the guard timeout.
  - The entity never responds to its own output (source ``language``).

Injectable like the default policy, so a future change can parameterize the
drive→kind mapping without touching the action selection module's plumbing.
"""

from __future__ import annotations

from typing import Callable, Iterable, Optional

from kaine.cycle.types import WorkspaceSnapshot
from kaine.faithful.templates import felt_drive_phrase
from kaine.module_names import AFFECT
from kaine.workspace.action_selection import (
    OWN_EXTERNAL_SPEECH_SOURCE,
    OWN_EXTERNAL_SPEECH_TYPE,
    OWN_INTERNAL_SPEECH_TYPE,
    SPEAK,
    THINK,
    DefaultActionSelectionPolicy,
    Intent,
)

# The drive-crossing events the affect module publishes.
AFFECT_DRIVE_SOURCE = AFFECT
AFFECT_DRIVE_TYPE = "affect.drive"

# Drive → intent-kind mapping (conservative v1; see module docstring).
DRIVE_INTENT_KINDS: dict[str, str] = {
    "social_drive": SPEAK,
    "curiosity": THINK,
    "boredom": THINK,
    "restlessness": THINK,
}


class DriveBiasedActionSelectionPolicy(DefaultActionSelectionPolicy):
    """Default user-response behavior PLUS drive-initiated intents.

    Subclasses :class:`DefaultActionSelectionPolicy` to reuse its
    user-communication detection and ``speak``-in-flight guard, and adds a
    parallel ``think``-in-flight guard for drive-initiated internal speech.
    """

    def __init__(
        self,
        clock: Callable[[], float] | None = None,
        operator_sources: Iterable[str] | None = None,
    ) -> None:
        # The parent policy owns the injected clock (used by both guard
        # timeouts); pass it through rather than shadowing its _clock.
        super().__init__(clock=clock, operator_sources=operator_sources)
        self._think_in_flight = False

    @property
    def think_in_flight(self) -> bool:
        return self._think_in_flight

    def mark_realized(self) -> None:
        """Clear the speak one-in-flight guard because the organ published external speech."""
        self._speak_in_flight = False
        self._speak_armed_at = None

    def mark_think_realized(self) -> None:
        """Clear the think one-in-flight guard because the organ published internal speech."""
        self._think_in_flight = False
        self._think_armed_at = None

    def note_external_intent(self, kind: str, when: float | None = None) -> None:
        """Arm the corresponding in-flight guard as if the policy emitted it."""
        now = when if when is not None else self._guard_now()
        if kind == SPEAK:
            self._speak_in_flight = True
            self._speak_armed_at = now
        elif kind == THINK:
            self._think_in_flight = True
            self._think_armed_at = now

    def _clear_guards_on_own_output(self, snapshot: WorkspaceSnapshot) -> None:
        """Clear each guard when the entity's matching output is now accessed.

        ``language.external`` realizes a prior ``speak``; ``language.internal``
        realizes a prior ``think``. We key on the event *type* (channel) rather
        than just the source so a private monologue does not spuriously clear
        the external-speech guard, and vice versa.
        """
        # C3 belt-and-suspenders: refractory-scaled guard timeouts - a guard
        # armed longer than the window without the organ's matching output
        # is cleared, so a failed realization cannot permanently mute the entity
        # through the drive policy.
        self._apply_guard_timeouts()
        for _, event in snapshot.selected_events:
            if event.source != OWN_EXTERNAL_SPEECH_SOURCE:
                continue
            if event.type == OWN_EXTERNAL_SPEECH_TYPE:
                self._speak_in_flight = False
                self._speak_armed_at = None
            elif event.type == OWN_INTERNAL_SPEECH_TYPE:
                self._think_in_flight = False
                self._think_armed_at = None

    _GUARD_TIMEOUT_S = 48.0  # refractory-scaled (6x the speak refractory)

    def _guard_now(self) -> float:
        """Guard timestamps come from the injected policy clock when one is
        present (the parent's ``clock`` kwarg), else the real monotonic
        clock — so arming and timeout checks can never diverge."""
        clock = getattr(self, "_clock", None)
        if callable(clock):
            return clock()
        import time

        # wall clock: the speak guard times real audio playback so a lost
        # "done speaking" report unsticks after real seconds.
        return time.monotonic()

    def _apply_guard_timeouts(self) -> None:
        """Clear in-flight guards armed too long without matching output."""
        now = self._guard_now()
        if self._speak_in_flight:
            if getattr(self, "_speak_armed_at", None) is None:
                self._speak_armed_at = now
            elif (now - self._speak_armed_at) >= self._GUARD_TIMEOUT_S:
                self._speak_in_flight = False
                self._speak_armed_at = None
        if self._think_in_flight:
            if getattr(self, "_think_armed_at", None) is None:
                self._think_armed_at = now
            elif (now - self._think_armed_at) >= self._GUARD_TIMEOUT_S:
                self._think_in_flight = False
                self._think_armed_at = None

    def _drive_name(self, event) -> Optional[str]:
        """Return the drive name on a ``affect.drive`` crossing event, else None."""
        if event.source == AFFECT_DRIVE_SOURCE and event.type == AFFECT_DRIVE_TYPE:
            name = event.payload.get("drive")
            if isinstance(name, str) and name in DRIVE_INTENT_KINDS:
                return name
        return None

    def __call__(self, snapshot: WorkspaceSnapshot) -> list[Intent]:
        # Realization-observed: clear the speak/think guards independently when
        # the corresponding own output is accessed.
        self._clear_guards_on_own_output(snapshot)

        intents: list[Intent] = []

        # --- speak (at most one per call) ---------------------------------
        # A present user utterance OUTRANKS a social-drive initiative.
        if not self._speak_in_flight:
            speak_intent = self._user_response_intent(snapshot)
            if speak_intent is None:
                # No user to answer; consider a social-drive initiative.
                speak_intent = self._social_drive_speak(snapshot)
            if speak_intent is not None:
                self._speak_in_flight = True
                # Stamp at ARM time: a stale or zero-initialized armed_at
                # must not time the guard out on the very next call.
                self._speak_armed_at = self._guard_now()
                intents.append(speak_intent)

        # --- think (separate one-in-flight guard) -------------------------
        if not self._think_in_flight:
            think_intent = self._deliberative_drive_think(snapshot)
            if think_intent is not None:
                self._think_in_flight = True
                self._think_armed_at = self._guard_now()
                intents.append(think_intent)

        return intents

    def _social_drive_speak(self, snapshot: WorkspaceSnapshot) -> Optional[Intent]:
        """A ``speak`` intent from a ``social_drive`` crossing, if present."""
        for entry_id, event in snapshot.selected_events:
            if self._is_own_speech(event):
                continue
            name = self._drive_name(event)
            if name == "social_drive":
                return Intent(
                    kind=SPEAK,
                    about=felt_drive_phrase(name, event.payload.get("value")),
                    about_kind="felt",
                    entry_id=entry_id or None,
                )
        return None

    def _deliberative_drive_think(self, snapshot: WorkspaceSnapshot) -> Optional[Intent]:
        """A ``think`` intent from a curiosity/boredom/restlessness crossing."""
        for entry_id, event in snapshot.selected_events:
            if self._is_own_speech(event):
                continue
            name = self._drive_name(event)
            if name is not None and DRIVE_INTENT_KINDS[name] == THINK:
                return Intent(
                    kind=THINK,
                    about=felt_drive_phrase(name, event.payload.get("value")),
                    about_kind="felt",
                    entry_id=entry_id or None,
                )
        return None
