"""Counts reps by following a person through the states of an exercise definition.

A rep counts only when every state was passed in order, each held for long enough, with
good form. Time comes from the pose timestamps, so results do not depend on frame rate.
"""

import logging
from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime

from ..core.types import PoseResult
from .definition import ExerciseDefinition, FormRule, Pose, State

logger = logging.getLogger(__name__)

# Changes are measured from the average of this long in the start state, just before the rep.
# Longer would include getting into position.
BASELINE_SECONDS = 1.0

Values = Mapping[str, float | None]  # Measurement name -> value, or None if unknown


@dataclass(frozen=True)
class RepResult:
    """How one trip through the states ended.

    Attributes:
        counted: Whether it was a rep.
        timestamp: When it ended.
        duration_seconds: Time since leaving the start state.
        depth: Smallest value of the definition's depth measurement.
        problem: Why it did not count, or what was wrong with the form of a counted rep.
    """

    counted: bool
    timestamp: datetime
    duration_seconds: float
    depth: float
    problem: str = ""


@dataclass
class _Attempt:
    """What has been seen since leaving the start state."""

    started_at: datetime
    entered_state_at: datetime
    depth: float = 180.0
    held: dict[str, float] = field(default_factory=dict)  # State name -> seconds in its pose
    bad_form: dict[int, float] = field(default_factory=dict)  # Form rule index -> seconds
    too_slow: State | None = None
    seen: set[str] = field(default_factory=set)  # attempt_during measurements that matched
    left_range: bool = False  # attempt_always was broken


class RepStateMachine:
    """Moves through an exercise's states, one frame at a time."""

    def __init__(self, definition: ExerciseDefinition):
        self.definition = definition
        self.reset()

    def reset(self) -> None:
        """Forget everything and wait for the start state."""
        self._index: int | None = None  # Position in definition.states; None = not started
        self._attempt: _Attempt | None = None
        self._start_held = 0.0
        self._baseline = self._new_baseline()
        self._new_rest = self._new_baseline()
        self._last_clear: datetime | None = None
        self._last_values: Values = {}

    def _new_baseline(self) -> "_Baseline":
        """Measurements with a change limit in the start state must be steady to within half of it."""
        limits = self.definition.states[0].pose.items()
        return _Baseline(
            {
                name: min(abs(c) for c in (x.min_change, x.max_change) if c is not None) / 2
                for name, x in limits
                if x.uses_change
            }
        )

    @property
    def state(self) -> State | None:
        """Current state, or None while waiting for the start state."""
        return None if self._index is None else self.definition.states[self._index]

    @property
    def in_rep(self) -> bool:
        """Whether a rep is in progress."""
        return self._attempt is not None

    def is_clear(self, pose: PoseResult) -> bool:
        """Whether the person is visible enough to judge this frame."""
        return bool(pose.landmarks) and pose.confidence >= self.definition.min_confidence

    def update(self, pose: PoseResult) -> RepResult | None:
        """Process one frame and return the rep or failed rep that ended on it, if any."""
        now = pose.timestamp
        elapsed = 0.0
        if self._last_clear is not None:
            elapsed = max(0.0, (now - self._last_clear).total_seconds())
            if elapsed > self.definition.lost_seconds:
                logger.info("Person not clearly visible for %.1fs, starting over", elapsed)
                self.reset()
                elapsed = 0.0
        if not self.is_clear(pose):
            # Keep the state, so a short tracking dropout does not cost a rep
            self._last_values = {}
            return None

        values = {name: m.measure(pose) for name, m in self.definition.measurements.items()}
        # What was seen in the last clear frame lasted until this one
        self._add_time(self._last_values, elapsed)
        self._last_clear = now
        self._last_values = values

        if self._attempt is not None and self._index is not None:
            return self._continue_rep(self._attempt, self._index, values, now)
        self._wait_in_start(values, now)
        return None

    def form_problem(self) -> str:
        """Message of the first form rule broken in the last clear frame, or ""."""
        rule = self._broken_rule(self._last_values)
        return rule.message if rule else ""

    def _wait_in_start(self, values: Values, now: datetime) -> None:
        """Handle a frame before a rep: get into the start state, or leave it."""
        start, first = self.definition.states[:2]
        if self._index is None:
            if self._can_start(values) and not self._broken_rule(values, required=True):
                self._enter(0, values)
                self._start_held = 0.0
                self._baseline = self._new_baseline()
                self._baseline.add(values, now)
        elif self._matches(start.pose, values):
            self._baseline.add(values, now)
        elif self._matches(first.pose, values):
            if self._start_held < start.min_seconds:
                self._index = None  # Moved before being ready
                return
            self._attempt = _Attempt(started_at=now, entered_state_at=now)
            self._enter(1, values)
            self._observe(self._attempt, values)
        elif self._can_start(values):
            self._baseline.add(values, now)  # Shifting a little, but no rep has begun

    def _continue_rep(
        self, attempt: _Attempt, index: int, values: Values, now: datetime
    ) -> RepResult | None:
        """Handle a frame during a rep. Moves on by at most one state per frame."""
        states = self.definition.states
        state = states[index]
        next_index = (index + 1) % len(states)
        self._observe(attempt, values)
        if self._has_settled_elsewhere(values, now):
            return None

        in_state = (now - attempt.entered_state_at).total_seconds()
        if state.max_seconds is not None and in_state > state.max_seconds:
            attempt.too_slow = attempt.too_slow or state

        at_start = self._matches(states[0].pose, values)
        # A state cannot be left early, so one misread frame does not skip past it
        if attempt.held.get(state.name, 0.0) < state.min_seconds:
            if not at_start:
                return None
            problem = state.missed or f"hold {state.name} for {state.min_seconds:g}s"
        elif next_index == 0 or not self._matches(states[next_index].pose, values):
            if not at_start:
                return None
            problem = "" if next_index == 0 else self._not_reached(states[next_index])
        else:
            self._enter(next_index, values)
            attempt.entered_state_at = now
            return None
        self._enter(0, values)
        return self._finish(attempt, problem, values, now)

    def _has_settled_elsewhere(self, values: Values, now: datetime) -> bool:
        """Notice someone who only moved to a new resting position, and rest there instead.

        Without this, a start state with a change limit could never be reached again.
        """
        if not self._can_start(values) or self._matches(self.definition.states[0].pose, values):
            self._new_rest = self._new_baseline()
            return False
        self._new_rest.add(values, now)
        if not self._new_rest.is_known_steady:
            return False
        logger.debug("Resting in a new position")
        self._attempt = None
        self._start_held = BASELINE_SECONDS
        self._baseline, self._new_rest = self._new_rest, self._new_baseline()
        self._enter(0, values)
        return True

    @staticmethod
    def _not_reached(state: State) -> str:
        return state.missed or f"{state.name} not reached"

    def _finish(
        self, attempt: _Attempt, problem: str, values: Values, now: datetime
    ) -> RepResult | None:
        """End the rep at the start state and decide whether it counts.

        `problem` says which state was missed, or is "" if all were passed.
        """
        self._attempt = None
        self._start_held = 0.0
        self._baseline.restart()
        self._baseline.add(values, now)
        duration = (now - attempt.started_at).total_seconds()

        broken = [
            rule
            for index, rule in enumerate(self.definition.form)
            if attempt.bad_form.get(index, 0.0) > rule.grace_seconds
        ]
        bad_form = next((rule.message for rule in broken if rule.required), "")
        too_slow = f"{attempt.too_slow.name} took too long" if attempt.too_slow else ""
        problem = bad_form or problem or too_slow
        if problem:
            tried = attempt.seen >= self.definition.attempt_during.keys()
            if not tried or attempt.left_range:
                logger.debug("Ignored a movement that was not an attempt: %s", problem)
                self._index = None  # Still getting into position, so look for the start again
                return None
            logger.info("Rep missed: %s", problem)
        elif duration < self.definition.min_rep_seconds:
            logger.debug("Ignored a movement of %.2fs: too quick to be a rep", duration)
            self._index = None
            return None

        return RepResult(
            counted=not problem,
            timestamp=now,
            duration_seconds=duration,
            depth=attempt.depth,
            problem=problem or (broken[0].message if broken else ""),
        )

    def _add_time(self, values: Values, seconds: float) -> None:
        """Credit time to the current state's pose and to any broken form rules."""
        state = self.state
        if state is None or seconds <= 0.0:
            return
        if self._attempt is None:
            if self._can_start(values):
                self._start_held += seconds
            return
        if self._matches(state.pose, values):
            held = self._attempt.held
            held[state.name] = held.get(state.name, 0.0) + seconds
        for index, rule in enumerate(self.definition.form):
            if self._breaks(rule, values):
                bad = self._attempt.bad_form
                bad[index] = bad.get(index, 0.0) + seconds

    def _observe(self, attempt: _Attempt, values: Values) -> None:
        """Note the depth, and whether this looks like a real attempt."""
        depth = values.get(self.definition.depth)
        if depth is not None:
            attempt.depth = min(attempt.depth, depth)
        for name, limits in self.definition.attempt_during.items():
            if self._matches({name: limits}, values):
                attempt.seen.add(name)
        if self._outside(self.definition.attempt_always, values):
            attempt.left_range = True

    def _enter(self, index: int, values: Values) -> None:
        self._index = index
        if logger.isEnabledFor(logging.DEBUG):
            shown = ", ".join(
                f"{name}=?" if value is None else f"{name}={value:.2f}"
                for name, value in values.items()
            )
            logger.debug("State %s: %s", self.definition.states[index].name, shown)

    def _can_start(self, values: Values) -> bool:
        """Whether this is the start pose. Changes are ignored: this pose is what they compare to."""
        return all(
            (value := values.get(name)) is not None and limits.in_range(value)
            for name, limits in self.definition.states[0].pose.items()
        )

    def _matches(self, pose: Pose, values: Values) -> bool:
        """Whether every limit is met. An unknown measurement does not match."""
        for name, limits in pose.items():
            value = values.get(name)
            if value is None or not limits.allows(value, self._baseline.get(name)):
                return False
        return True

    def _outside(self, pose: Pose, values: Values) -> bool:
        """Whether any limit is clearly broken. An unknown measurement is not."""
        return any(
            (value := values.get(name)) is not None
            and not (limits.uses_change and self._baseline.get(name) is None)
            and not limits.allows(value, self._baseline.get(name))
            for name, limits in pose.items()
        )

    def _breaks(self, rule: FormRule, values: Values) -> bool:
        return self._outside(rule.pose, values)

    def _broken_rule(self, values: Values, required: bool = False) -> FormRule | None:
        for rule in self.definition.form:
            if (rule.required or not required) and self._breaks(rule, values):
                return rule
        return None


class _Baseline:
    """What each measurement reads while resting in the start state.

    This is the average of the last moments. If `steady_within` names measurements, it only
    follows while those readings stay that close together, so a slow start of a rep does not
    pull the resting values along with it.
    """

    def __init__(self, steady_within: Mapping[str, float]) -> None:
        self._steady_within = steady_within
        self._steady: dict[str, float] = {}
        self._recent: deque[tuple[datetime, Values]] = deque()

    @property
    def is_known_steady(self) -> bool:
        """Whether a steady resting position was seen."""
        return bool(self._steady)

    def restart(self) -> None:
        """Forget the last moments after a rep, but keep the steady resting values."""
        self._recent.clear()

    def add(self, values: Values, now: datetime) -> None:
        self._recent.append((now, values))
        full = False
        while (now - self._recent[0][0]).total_seconds() > BASELINE_SECONDS:
            self._recent.popleft()
            full = True
        if full and self._steady_within and self._is_steady():
            averages = {name: self._average(name) for name in values}
            self._steady = {name: value for name, value in averages.items() if value is not None}

    def get(self, name: str) -> float | None:
        return self._steady[name] if name in self._steady else self._average(name)

    def _is_steady(self) -> bool:
        for name, room in self._steady_within.items():
            known = self._known(name)
            if not known or max(known) - min(known) > room:
                return False
        return True

    def _average(self, name: str) -> float | None:
        known = self._known(name)
        return sum(known) / len(known) if known else None

    def _known(self, name: str) -> list[float]:
        return [value for _, values in self._recent if (value := values.get(name)) is not None]
