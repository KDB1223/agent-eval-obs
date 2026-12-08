"""Recorded observations for a saved run.

Reads ``trajectory.jsonl`` only. The agent is not re-run, and a
``tool_call`` or any ``summary.json`` field is not a substitute for a
JSONL event. An event counts only when ``kind`` is the exact string
``observation``.

``tool``, ``ok``, ``call_id``, and ``content`` come from the last event
whose ``kind`` is exactly ``observation``, including one whose ``content``
is missing or not a string. ``tool`` and ``call_id`` are that event's
values when they are non-empty strings, kept exactly as written. A missing
value, an empty string, or any non-string is null. ``ok`` stays a boolean
when the field is a boolean. Any other type, or a missing field, is null.
``content`` is that event's ``content`` when it is a string, so ``""`` and
null stay distinct. Otherwise ``content`` is null.

The text view previews ``content`` on one line: whitespace runs become a
single space, and a preview longer than 72 characters is cut to 69 and
followed by ``...``. ``None`` prints as ``-``. A string that collapses to
nothing, including ``""``, prints as ``(empty)``. The text table prints
``ok`` as ``true``, ``false``, or ``-``. ``call_id`` is part of the JSON
row and is not a text column.
"""

from __future__ import annotations

import json
from pathlib import Path

from aeo import __version__
from aeo.failures import selected_tasks
from aeo.jsonl import read_jsonl
from aeo.scoreboard import render_table

_NOTE = "Computed from the JSONL log. The agent was not re-run."
_STAT_WIDTH = 18
_PREVIEW_LIMIT = 72
_EMPTY = "(empty)"
_COLUMNS = ["task", "result", "score", "observations", "tool", "ok", "observation"]


def render_observations(
    summary: dict,
    run_dir: Path,
    task_id: str | None = None,
    fmt: str = "text",
) -> str:
    """Render a text or JSON inventory of recorded observations."""
    payload = collect_observations(summary, run_dir, task_id=task_id)
    if fmt == "json":
        return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    return _render_text(summary, payload)


def collect_observations(summary: dict, run_dir: Path, task_id: str | None = None) -> dict:
    """List one row per selected task, in summary order.

    Inside a trajectory, events stay in file order. Every ``kind == "observation"``
    event counts. ``tool``, ``ok``, ``call_id``, and ``content`` come from the
    last of those events, not only the last one whose ``content`` is a string.
    A missing, empty, or non-file trajectory has no observations and is not
    an error.
    """
    selected = selected_tasks(summary, task_id)
    rows: list[dict] = []
    empty = 0
    for task in selected:
        row, task_empty = _task_observations(task, run_dir)
        rows.append(row)
        empty += task_empty
    return {
        "version": __version__,
        "run_id": summary["run_id"],
        "adapter": summary.get("adapter") or "",
        "model": summary.get("model") or "",
        "run_dir": str(run_dir),
        "tasks": rows,
        "totals": {
            "tasks_shown": len(rows),
            "tasks_with_observation": sum(1 for row in rows if row["has_observation"]),
            "observations": sum(row["observations"] for row in rows),
            "empty": empty,
        },
        "note": _NOTE,
    }


def _task_observations(task: dict, run_dir: Path) -> tuple[dict, int]:
    name = str(task["task_id"])
    path = run_dir / "tasks" / name / "trajectory.jsonl"
    observations = 0
    empty = 0
    last: dict | None = None
    has_trajectory = path.is_file()
    if has_trajectory:
        for event in read_jsonl(path):
            if event.get("kind") != "observation":
                continue
            observations += 1
            text = event.get("content")
            if isinstance(text, str) and text == "":
                empty += 1
            last = event
    tool, ok, call_id, content = _displayed(last)
    passed = bool(task.get("passed"))
    row = {
        "task_id": task["task_id"],
        "category": str(task.get("category") or ""),
        "result": "PASS" if passed else "FAIL",
        "passed": passed,
        "score": float(task["score"]),
        "observations": observations,
        "has_observation": observations > 0,
        "has_trajectory": has_trajectory,
        "tool": tool,
        "ok": ok,
        "call_id": call_id,
        "content": content,
    }
    return row, empty


def _displayed(event: dict | None) -> tuple[str | None, bool | None, str | None, str | None]:
    """Fields from the last observation, or nulls when there is none."""
    if event is None:
        return None, None, None, None
    text = event.get("content")
    content = text if isinstance(text, str) else None
    ok_value = event.get("ok")
    ok = ok_value if isinstance(ok_value, bool) else None
    return _nonempty_str(event.get("tool")), ok, _nonempty_str(event.get("call_id")), content


def _nonempty_str(value: object) -> str | None:
    """A non-empty string, kept exactly as written.

    A boolean, number, empty string, or any other non-string is not kept.
    """
    if isinstance(value, str) and value != "":
        return value
    return None


def _preview(content: object) -> str:
    """Collapse a recorded string into one table cell."""
    if not isinstance(content, str):
        return "-"
    collapsed = " ".join(content.split())
    if collapsed == "":
        return _EMPTY
    if len(collapsed) <= _PREVIEW_LIMIT:
        return collapsed
    return collapsed[: _PREVIEW_LIMIT - 3] + "..."


def _ok_text(value: bool | None) -> str:
    if value is True:
        return "true"
    if value is False:
        return "false"
    return "-"


def _render_text(summary: dict, payload: dict) -> str:
    model = summary.get("model") or summary.get("adapter") or ""
    rows = [
        [
            str(row["task_id"]),
            str(row["result"]),
            f"{float(row['score']):.2f}",
            str(row["observations"]),
            "-" if row["tool"] is None else str(row["tool"]),
            _ok_text(row["ok"]),
            _preview(row["content"]),
        ]
        for row in payload["tasks"]
    ]
    totals = payload["totals"]
    lines = [
        (
            f"agent-eval-obs {__version__}  "
            f"run {summary['run_id']}  "
            f"adapter={summary.get('adapter') or ''}  "
            f"model={model}"
        ),
        "",
        render_table(_COLUMNS, rows),
        "",
        _stat("with observation", f"{totals['tasks_with_observation']}/{totals['tasks_shown']}"),
        _stat("observations", str(totals["observations"])),
        _stat("empty", str(totals["empty"])),
        _stat("run dir", str(payload["run_dir"])),
        "",
        payload["note"],
        "",
    ]
    return "\n".join(lines)


def _stat(label: str, value: str) -> str:
    return f"{label:<{_STAT_WIDTH}}{value}"
