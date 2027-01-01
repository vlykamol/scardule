"""Reads and changes the camera settings in the text of an exercise file.

Only the values that differ are rewritten, so comments and layout are kept.
"""

import math
from typing import Any

import yaml

from ..tracking.definition import DefinitionError, load_definition_text

CAMERA_KEYS = ("view", "hint", "visible", "top_margin")


def read_camera(text: str) -> dict[str, Any]:
    """The orientation and camera section (None if there is none) of a correct file."""
    definition = load_definition_text(text)
    camera = definition.camera
    return {
        "orientation": definition.orientation,
        "camera": None
        if camera is None
        else {
            "view": camera.view,
            "hint": camera.hint,
            "visible": list(camera.visible),
            "top_margin": camera.top_margin,
        },
    }


def write_camera(text: str, settings: Any) -> str:
    """Return the file text with these settings.

    `settings` holds "orientation" and the keys of the camera section.

    Raises:
        DefinitionError: If the file or a setting is wrong.
    """
    if not isinstance(settings, dict) or not {"orientation", *CAMERA_KEYS} <= set(settings):
        raise DefinitionError(f"camera settings need: orientation, {', '.join(CAMERA_KEYS)}")
    old = read_camera(text)
    wanted = {key: settings[key] for key in CAMERA_KEYS}
    if isinstance(wanted["hint"], str):
        wanted["hint"] = " ".join(wanted["hint"].split())
    newline = "\r\n" if "\r\n" in text else "\n"

    top = _entries(yaml.compose(text, Loader=yaml.SafeLoader))
    edits: list[tuple[int, int, str]] = []  # Start, end and new text
    added: list[str] = []  # Lines to put after the orientation
    if "orientation" not in top:
        added.append(f"orientation: {_render(settings['orientation'])}")
    elif settings["orientation"] != old["orientation"]:
        edits.append((*_span(top["orientation"][1]), _render(settings["orientation"])))

    if "camera" not in top:
        added.append("camera:")
        added += [f"  {key}: {_render(value)}" for key, value in wanted.items()]
    else:
        edits += _section_edits(text, top["camera"][1], old["camera"], wanted, newline)

    if added:
        block = newline.join(added)
        if "orientation" in top:
            end = _line_end(text, _span(top["orientation"][1])[1])
            edits.append((end, end, newline + block))
        else:  # Before the first long part of the file
            start = top["measurements"][0].start_mark
            at = start.index - start.column
            edits.append((at, at, block + newline + newline))

    for start_at, end_at, new in sorted(edits, reverse=True):
        text = text[:start_at] + new + text[end_at:]
    load_definition_text(text)  # Never hand back a file with a mistake
    return text


def _section_edits(
    text: str, section: Any, old: dict[str, Any], wanted: dict[str, Any], newline: str
) -> list[tuple[int, int, str]]:
    """Changes to a camera section that is already in the file."""
    entries = _entries(section)
    changed = {key: value for key, value in wanted.items() if not _same(key, value, old[key])}
    edits = [
        (*_span(entries[key][1]), _render(value))
        for key, value in changed.items()
        if key in entries
    ]
    missing = [key for key in changed if key not in entries]
    if missing and section.flow_style:
        end = _span(section)[1] - 1  # Before the closing brace
        more = "".join(f", {key}: {_render(changed[key])}" for key in missing)
        edits.append((end, end, more))
    elif missing:
        indent = " " * next(iter(entries.values()))[0].start_mark.column
        end = _line_end(text, max(_span(value)[1] for _, value in entries.values()))
        more = "".join(f"{newline}{indent}{key}: {_render(changed[key])}" for key in missing)
        edits.append((end, end, more))
    return edits


def _entries(node: Any) -> dict[str, tuple[Any, Any]]:
    """Setting name -> its key and value in the file."""
    return {key.value: (key, value) for key, value in node.value}


def _span(node: Any) -> tuple[int, int]:
    """Where a value is in the text. A list or group on several lines ends with its last item."""
    if isinstance(node, yaml.CollectionNode) and not node.flow_style:
        last = node.value[-1]
        return node.start_mark.index, _span(last[1] if isinstance(last, tuple) else last)[1]
    return node.start_mark.index, node.end_mark.index


def _line_end(text: str, index: int) -> int:
    end = text.find("\n", index)
    end = len(text) if end < 0 else end
    return end - 1 if text[:end].endswith("\r") else end


def _same(key: str, new: Any, old: Any) -> bool:
    if key == "visible" and isinstance(new, list):
        return sorted(map(str, new)) == sorted(old)  # The order makes no difference
    return bool(new == old)


def _render(value: Any) -> str:
    """A value written as YAML on one line."""
    if isinstance(value, float) and math.isfinite(value) and value == int(value):
        value = int(value)
    written = yaml.safe_dump([value], default_flow_style=True, allow_unicode=True, width=math.inf)
    return str(written).strip()[1:-1]
