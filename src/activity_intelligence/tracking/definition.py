"""Describes a rep-based exercise as data, and loads it from a YAML file.

See docs/creating-exercises.md for the file format. Files are checked completely when
loaded, so a mistake is reported at startup and not in the middle of a workout.
"""

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ..core.types import JOINT_NAMES
from .measurements import DEGREE_KINDS, MEASUREMENT_JOINTS, SCALABLE_KINDS, SIDES, Measurement

_NAME_PATTERN = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
_REQUIRED: Any = object()


class DefinitionError(ValueError):
    """An exercise file is wrong. The message says where and how."""


@dataclass(frozen=True)
class Limits:
    """Allowed range for one measurement. All given limits must hold.

    `min_change` and `max_change` compare with the start state just before the rep. In the
    start state itself they only apply when coming back to it.
    """

    min: float | None = None
    max: float | None = None
    min_change: float | None = None
    max_change: float | None = None

    @property
    def uses_change(self) -> bool:
        return self.min_change is not None or self.max_change is not None

    def in_range(self, value: float) -> bool:
        """Whether the value is within `min` and `max`, ignoring the change limits."""
        return (self.min is None or value >= self.min) and (self.max is None or value <= self.max)

    def allows(self, value: float, baseline: float | None) -> bool:
        """Whether the value is in range. `baseline` is the value in the start state."""
        if not self.in_range(value):
            return False
        if not self.uses_change:
            return True
        if baseline is None:
            return False
        change = value - baseline
        return (self.min_change is None or change >= self.min_change) and (
            self.max_change is None or change <= self.max_change
        )


Pose = Mapping[str, Limits]  # Measurement name -> allowed range


@dataclass(frozen=True)
class CameraSetup:
    """How the camera and picture should be when the exercise is filmed.

    Attributes:
        view: Where the camera looks from: "side", "front" or "either" (front or back).
        hint: How to set up the camera, shown on screen.
        visible: Joints that must all be in the picture.
        top_margin: No listed joint may be higher than this fraction of the picture height.
    """

    view: str
    hint: str
    visible: tuple[str, ...]
    top_margin: float = 0.0


@dataclass(frozen=True)
class State:
    """One step of an exercise.

    Attributes:
        name: State name, shown on screen.
        pose: Limits that must all hold to enter the state.
        previous: State that comes before this one.
        next: State that comes after this one.
        min_seconds: Time the pose must be held before moving on.
        max_seconds: Longest time allowed in the state (None = no limit).
        hint: What to do in this state, shown on screen.
        missed: Tip shown when a rep fails because of this state.
    """

    name: str
    pose: Pose
    previous: str
    next: str
    min_seconds: float = 0.0
    max_seconds: float | None = None
    hint: str = ""
    missed: str = ""


@dataclass(frozen=True)
class FormRule:
    """Something that must stay true through the whole rep.

    Attributes:
        pose: Limits that must all hold.
        message: Tip shown when they do not.
        grace_seconds: Bad form adding up to this much in a rep is forgiven.
        required: True = a rep with bad form does not count. False = it counts, marked as
            not in good form.
    """

    pose: Pose
    message: str
    grace_seconds: float = 0.0
    required: bool = True


@dataclass(frozen=True)
class ExerciseDefinition:
    """A complete rep-based exercise.

    Attributes:
        name: Name used with --exercise.
        display_name: Name shown on screen.
        met: Energy use, for the calorie estimate.
        measurements: Measurement name -> how to measure it.
        states: The states in order, starting with the one where a rep begins and ends.
        depth: Angle or tilt whose smallest value is saved with each rep.
        form: Rules that apply through the whole rep.
        attempt_during: Must be seen at least once for a failed rep to count as missed.
        attempt_always: Must hold throughout for a failed rep to count as missed.
        min_confidence: Frames where the pose is less clear than this are skipped.
        lost_seconds: A rep is dropped if the pose is unclear for longer than this.
        min_rep_seconds: A rep quicker than this is not counted. Missed reps are reported
            however quick they were.
        orientation: How to stand a phone to film it: "portrait" or "landscape".
        camera: How the camera and picture should be, or None if the file does not say.
    """

    name: str
    display_name: str
    met: float
    measurements: Mapping[str, Measurement]
    states: tuple[State, ...]
    depth: str
    form: tuple[FormRule, ...] = ()
    attempt_during: Pose = field(default_factory=dict)
    attempt_always: Pose = field(default_factory=dict)
    min_confidence: float = 0.5
    lost_seconds: float = 1.0
    min_rep_seconds: float = 0.0
    orientation: str = "portrait"
    camera: CameraSetup | None = None


@dataclass(frozen=True)
class HoldRule:
    """One rule that must stay true during a timed hold.

    Attributes:
        pose: Limits that must all hold.
        message: Tip shown when they do not.
        when: Optional guard limits; when set, this rule applies only if all match.
    """

    pose: Pose
    message: str
    when: Pose = field(default_factory=dict)


@dataclass(frozen=True)
class HoldDefinition:
    """A complete timed hold exercise (e.g., plank, wall sit).

    With `per_side`, the left and right sides are timed as separate holds. The side is the
    one whose shoulder is lower in the picture.
    """

    name: str
    display_name: str
    met: float
    measurements: Mapping[str, Measurement]
    rules: tuple[HoldRule, ...]
    min_seconds: float = 1.0
    grace_seconds: float = 0.5
    end_seconds: float = 3.0
    hint: str = "Hold steady!"
    start_hint: str = ""
    min_confidence: float = 0.5
    per_side: bool = False
    orientation: str = "portrait"
    camera: CameraSetup | None = None


AnyDefinition = ExerciseDefinition | HoldDefinition


def load_definition(path: str | Path) -> AnyDefinition:
    """Read and check an exercise file.

    Raises:
        DefinitionError: If the file cannot be read or anything in it is wrong.
    """
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise DefinitionError(f"{path}: cannot read exercise file: {error}") from error
    try:
        return load_definition_text(text)
    except DefinitionError as error:
        raise DefinitionError(f"{path}: {error}") from error


def load_definition_text(text: str) -> AnyDefinition:
    """Check the text of an exercise file and build the definition."""
    try:
        # _StrictLoader is a SafeLoader, so a file can only hold plain data
        data = yaml.load(text, Loader=_StrictLoader)  # noqa: S506 # nosec B506
    except yaml.YAMLError as error:
        raise DefinitionError(f"cannot read exercise file: {error}") from error
    return parse_definition(data)


def parse_definition(data: Any) -> AnyDefinition:
    """Check exercise data, as read from a file, and build the definition."""
    top = _Section(data, "")
    name = top.text("name")
    if not _NAME_PATTERN.fullmatch(name):
        raise DefinitionError(
            f"name: use small letters, digits and hyphens, like 'push-up'; got {name!r}"
        )

    kind = top.text("kind", "reps")
    if kind not in ("reps", "hold"):
        raise DefinitionError(f"kind: must be 'reps' or 'hold'; got {kind!r}")

    orientation = top.text("orientation", "portrait")
    if orientation not in ("portrait", "landscape"):
        raise DefinitionError(
            f"orientation: must be 'portrait' or 'landscape'; got {orientation!r}"
        )

    camera = _parse_camera(top.section("camera")) if top.has("camera") else None

    measurements = {
        key: _parse_measurement(section) for key, section in top.sections("measurements")
    }
    if kind == "hold":
        return _parse_hold_definition(top, name, measurements, orientation, camera)

    start = top.text("start")
    states = [_parse_state(key, sec, measurements) for key, sec in top.sections("states")]
    attempt = top.section("attempt", {})
    definition = ExerciseDefinition(
        name=name,
        display_name=top.text("display_name"),
        met=top.number("met", above=0),
        measurements=measurements,
        states=_order_states(states, start),
        depth=top.text("depth"),
        form=tuple(_parse_form_rule(s, measurements) for s in top.section_list("form")),
        attempt_during=_parse_pose(attempt.section("during", {}), measurements),
        attempt_always=_parse_pose(attempt.section("always", {}), measurements),
        min_confidence=top.number("min_confidence", 0.5, at_least=0, at_most=1),
        lost_seconds=top.number("lost_seconds", 1.0, above=0),
        min_rep_seconds=top.number("min_rep_seconds", 0.0, at_least=0),
        orientation=orientation,
        camera=camera,
    )
    attempt.finish()
    top.finish()

    if definition.depth not in measurements:
        raise DefinitionError(f"depth: unknown measurement {definition.depth!r}")
    if measurements[definition.depth].kind not in DEGREE_KINDS:
        raise DefinitionError("depth: must be an angle or tilt measurement")
    _check_rep_needs_movement(definition.states)
    return definition


def _parse_hold_definition(
    top: "_Section",
    name: str,
    measurements: Mapping[str, Measurement],
    orientation: str,
    camera: CameraSetup | None,
) -> HoldDefinition:
    hold = top.section("hold")
    raw_rules = hold.section_list("rules")
    if not raw_rules:
        raise hold.error("rules", "needs at least one rule")
    rules = tuple(_parse_hold_rule(s, measurements) for s in raw_rules)
    min_seconds = hold.number("min_seconds", 1.0, at_least=0)
    grace_seconds = hold.number("grace_seconds", 0.5, at_least=0)
    end_seconds = hold.number("end_seconds", 3.0, above=0)
    if end_seconds < grace_seconds:
        raise hold.error("end_seconds", "is below grace_seconds")
    hint = hold.text("hint", "Hold steady!")
    start_hint = hold.text("start_hint", f"Get into a {name} position to start")
    per_side = hold.flag("per_side", False)
    hold.finish()

    definition = HoldDefinition(
        name=name,
        display_name=top.text("display_name"),
        met=top.number("met", above=0),
        measurements=measurements,
        rules=rules,
        min_seconds=min_seconds,
        grace_seconds=grace_seconds,
        end_seconds=end_seconds,
        hint=hint,
        start_hint=start_hint,
        min_confidence=top.number("min_confidence", 0.5, at_least=0, at_most=1),
        per_side=per_side,
        orientation=orientation,
        camera=camera,
    )
    top.finish()
    return definition


def _parse_camera(section: "_Section") -> CameraSetup:
    view = section.text("view")
    if view not in ("side", "front", "either"):
        raise section.error("view", f"must be side, front or either; got {view!r}")
    hint = section.text("hint")
    visible = section.joints("visible")
    if not visible:
        raise section.error("visible", "needs at least one joint")
    if any(joint.startswith(("left_", "right_")) for joint in visible):
        raise section.error("visible", "leave out left_ and right_; either side counts")
    if len(set(visible)) != len(visible):
        raise section.error("visible", "lists a joint twice")
    top_margin = section.number("top_margin", 0.0, at_least=0, at_most=0.5)
    section.finish()
    return CameraSetup(view=view, hint=hint, visible=visible, top_margin=top_margin)


def _parse_measurement(section: "_Section") -> Measurement:
    kinds = [kind for kind in MEASUREMENT_JOINTS if section.has(kind)]
    if len(kinds) != 1:
        raise section.error("", f"needs exactly one of: {', '.join(MEASUREMENT_JOINTS)}")
    kind = kinds[0]
    joints = section.joints(kind)
    if len(joints) != MEASUREMENT_JOINTS[kind]:
        raise section.error(kind, f"needs {MEASUREMENT_JOINTS[kind]} joint(s), got {len(joints)}")

    relative_to = section.joints("relative_to") if section.has("relative_to") else ()
    if relative_to and kind not in SCALABLE_KINDS:
        raise section.error("relative_to", f"only works with: {', '.join(SCALABLE_KINDS)}")
    if len(relative_to) == 1:
        raise section.error("relative_to", "needs at least 2 joints")

    side = section.text("side", "auto")
    if side not in ("auto", "average", "lower", *SIDES):
        raise section.error("side", f"must be auto, left, right, average or lower; got {side!r}")
    measurement = Measurement(
        kind=kind,
        joints=joints,
        side=side,
        relative_to=relative_to,
        min_visibility=section.number("min_visibility", 0.0, at_least=0, at_most=1),
    )
    section.finish()
    return measurement


def _parse_pose(section: "_Section", measurements: Mapping[str, Measurement]) -> Pose:
    pose = {}
    for name in section.keys():
        if name not in measurements:
            known = ", ".join(measurements)
            raise section.error(name, f"unknown measurement; known ones: {known}")
        limits = section.section(name)
        values = {
            key: limits.number(key)
            for key in ("min", "max", "min_change", "max_change")
            if limits.has(key)
        }
        limits.finish()
        if not values:
            raise limits.error("", "needs min, max, min_change or max_change")
        for low, high in (("min", "max"), ("min_change", "max_change")):
            if low in values and high in values and values[low] > values[high]:
                raise limits.error("", f"{low} is above {high}, so it can never be met")
        pose[name] = Limits(**values)
    return pose


def _parse_state(name: str, section: "_Section", measurements: Mapping[str, Measurement]) -> State:
    pose = _parse_pose(section.section("pose"), measurements)
    if not pose:
        raise section.error("pose", "needs at least one measurement")
    state = State(
        name=name,
        pose=pose,
        previous=section.text("previous"),
        next=section.text("next"),
        min_seconds=section.number("min_seconds", 0.0, at_least=0),
        max_seconds=section.number("max_seconds", above=0) if section.has("max_seconds") else None,
        hint=section.text("hint", ""),
        missed=section.text("missed", ""),
    )
    section.finish()
    if state.max_seconds is not None and state.max_seconds < state.min_seconds:
        raise section.error("max_seconds", "is below min_seconds")
    return state


def _parse_form_rule(section: "_Section", measurements: Mapping[str, Measurement]) -> FormRule:
    pose = _parse_pose(section.section("pose"), measurements)
    if not pose:
        raise section.error("pose", "needs at least one measurement")
    rule = FormRule(
        pose=pose,
        message=section.text("message"),
        grace_seconds=section.number("grace_seconds", 0.0, at_least=0),
        required=section.flag("required", True),
    )
    section.finish()
    return rule


def _parse_hold_rule(section: "_Section", measurements: Mapping[str, Measurement]) -> HoldRule:
    pose = _parse_pose(section.section("pose"), measurements)
    if not pose:
        raise section.error("pose", "needs at least one measurement")
    when = _parse_pose(section.section("when", {}), measurements)
    for field_name, group in (("pose", pose), ("when", when)):
        if any(limits.uses_change for limits in group.values()):
            raise section.error(
                field_name,
                "hold exercises have no start state, so use min or max instead of min_change/max_change",
            )
    rule = HoldRule(pose=pose, message=section.text("message"), when=when)
    section.finish()
    return rule


def _order_states(states: list[State], start: str) -> tuple[State, ...]:
    """Follow `next` from the start, checking that it is one loop through every state."""
    by_name = {state.name: state for state in states}
    if len(states) < 2:
        raise DefinitionError("states: a rep needs at least 2 states")
    if start not in by_name:
        raise DefinitionError(f"start: unknown state {start!r}")
    for state in states:
        for direction, other in (("next", state.next), ("previous", state.previous)):
            if other not in by_name:
                raise DefinitionError(f"states.{state.name}.{direction}: unknown state {other!r}")
        if by_name[state.next].previous != state.name:
            raise DefinitionError(
                f"states.{state.name}.next is {state.next!r}, but states.{state.next}.previous "
                f"is {by_name[state.next].previous!r}"
            )

    ordered = [by_name[start]]
    while ordered[-1].next != start:
        ordered.append(by_name[ordered[-1].next])
    unreached = [state.name for state in states if state not in ordered]
    if unreached:
        raise DefinitionError(f"states: never reached from {start!r}: {', '.join(unreached)}")

    _check_start(ordered[0])
    return tuple(ordered)


def _check_start(first: State) -> None:
    if first.max_seconds is not None:
        raise DefinitionError(
            f"states.{first.name}.max_seconds: resting in the start state is allowed"
        )
    if all(limits.min is None and limits.max is None for limits in first.pose.values()):
        raise DefinitionError(
            f"states.{first.name}.pose: changes are measured from the start state, "
            "so it also needs min or max"
        )


def _check_rep_needs_movement(states: tuple[State, ...]) -> None:
    """Reject poses that overlap so much that standing still would count reps."""

    def excludes_start(state: State) -> bool:
        for name, limits in state.pose.items():
            if (limits.min_change or 0) > 0 or (limits.max_change or 0) < 0:
                return True
            start = states[0].pose.get(name, Limits())
            for a, b in ((limits, start), (start, limits)):
                if a.min is not None and b.max is not None and a.min > b.max:
                    return True
        return False

    if not any(excludes_start(state) for state in states[1:]):
        raise DefinitionError(
            f"states: one pose could match every state, so staying still would count reps. "
            f"Give some state limits that cannot be met in {states[0].name!r}"
        )


class _Section:
    """Reads one mapping of the file, reporting problems with their full path."""

    def __init__(self, data: Any, path: str):
        self._path = path
        if not isinstance(data, dict):
            raise self.error("", f"expected a group of settings, got {data!r}")
        for key in data:
            if not isinstance(key, str):
                raise self.error("", f"setting names must be text; got {key!r} (try quoting it)")
        self._data = data
        self._used: set[str] = set()

    def error(self, key: str, message: str) -> DefinitionError:
        where = ".".join(part for part in (self._path, key) if part)
        return DefinitionError(f"{where}: {message}" if where else message)

    def has(self, key: str) -> bool:
        return key in self._data

    def keys(self) -> list[str]:
        return list(self._data)

    def finish(self) -> None:
        """Report settings that were never read, which are usually spelling mistakes."""
        unknown = [key for key in self._data if key not in self._used]
        if unknown:
            raise self.error("", f"unknown setting(s): {', '.join(unknown)}")

    def _get(self, key: str, default: Any) -> Any:
        self._used.add(key)
        if key in self._data:
            return self._data[key]
        if default is _REQUIRED:
            raise self.error(key, "is missing")
        return default

    def text(self, key: str, default: Any = _REQUIRED) -> str:
        value = self._get(key, default)
        if not isinstance(value, str) or (default is _REQUIRED and not value.strip()):
            raise self.error(key, f"must be text, got {value!r}")
        return value

    def flag(self, key: str, default: bool) -> bool:
        value = self._get(key, default)
        if not isinstance(value, bool):
            raise self.error(key, f"must be true or false, got {value!r}")
        return value

    def number(
        self,
        key: str,
        default: Any = _REQUIRED,
        *,
        above: float | None = None,
        at_least: float | None = None,
        at_most: float | None = None,
    ) -> float:
        value = self._get(key, default)
        if (
            isinstance(value, bool)
            or not isinstance(value, int | float)
            or not math.isfinite(value)
        ):
            raise self.error(key, f"must be a number, got {value!r}")
        if above is not None and value <= above:
            raise self.error(key, f"must be above {above}, got {value}")
        if at_least is not None and value < at_least:
            raise self.error(key, f"must be at least {at_least}, got {value}")
        if at_most is not None and value > at_most:
            raise self.error(key, f"must be at most {at_most}, got {value}")
        return float(value)

    def joints(self, key: str) -> tuple[str, ...]:
        value = self._get(key, _REQUIRED)
        names = [value] if isinstance(value, str) else value
        if not isinstance(names, list):
            raise self.error(key, f"must be a list of joints, got {value!r}")
        for name in map(str, names):
            if name not in JOINT_NAMES and f"left_{name}" not in JOINT_NAMES:
                known = sorted({joint.split("_", 1)[1] for joint in JOINT_NAMES})
                raise self.error(
                    key, f"unknown joint {name!r}; use {', '.join(known)}, or add left_ or right_"
                )
        return tuple(names)

    def section(self, key: str, default: Any = _REQUIRED) -> "_Section":
        return _Section(self._get(key, default), f"{self._path}.{key}" if self._path else key)

    def sections(self, key: str) -> list[tuple[str, "_Section"]]:
        group = self.section(key)
        return [(name, group.section(name)) for name in group.keys()]

    def section_list(self, key: str) -> list["_Section"]:
        value = self._get(key, [])
        if not isinstance(value, list):
            raise self.error(key, f"must be a list, got {value!r}")
        base = f"{self._path}.{key}" if self._path else key
        return [_Section(item, f"{base}[{number}]") for number, item in enumerate(value, 1)]


class _StrictLoader(yaml.SafeLoader):
    """SafeLoader that rejects repeated settings, instead of silently keeping the last one."""

    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict:
        seen = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=True)
            if isinstance(key, str) and key in seen:
                raise yaml.constructor.ConstructorError(
                    None, None, f"{key!r} is given twice", key_node.start_mark
                )
            if isinstance(key, str):
                seen.add(key)
        mapping: dict = super().construct_mapping(node, deep)
        return mapping
