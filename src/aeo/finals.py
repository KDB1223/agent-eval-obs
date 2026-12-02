"""Recorded final answers for a saved run.

Reads ``trajectory.jsonl`` only. The agent is not re-run, and a task's
``final_answer`` in ``summary.json`` is not a substitute for a JSONL event.
An event counts only when ``kind`` is the exact string ``final``.

The text view previews ``content`` on one line: whitespace runs become a
single space, and a preview longer than 72 characters is cut to 69 and
followed by ``...``. ``None`` prints as ``-``. A string that collapses to
nothing, including ``""``, prints as ``(empty)``. JSON keeps the original
string, so ``""`` and ``null`` stay distinct.
"""

from __future__ import annotations

import json
from pathlib import Path

from aeo import __version__
from aeo.failures import selected_tasks
from aeo.jsonl import read_jsonl
from aeo.scoreboard import render_table

_NOTE = "Computed from the JSONL log. The agent was not re-run."
_STAT_WIDTH = 14
_PREVIEW_LIMIT = 72
_EMPTY = "(empty)"
_COLUMNS = ["task", "result", "score", "finals", "step", "final"]


def render_finals(
    summary: dict,
    run_dir: Path,
    task_id: str | None = None,
    fmt: str = "text",
) -> str:
    """Render a text or JSON inventory of recorded final answers."""
    payload = collect_finals(summary, run_dir, task_id=task_id)
    if fmt == "json":
        return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    return _render_text(summary, payload)


def collect_finals(summary: dict, run_dir: Path, task_id: str | None = None) -> dict:
    """List one row per selected task, in summary order.

    Inside a trajectory, events stay in file order. Every ``kind == "final"``
    event counts. ``content`` and ``step`` come from the last of those whose
    ``content`` is a string, including an empty string. ``step`` is that
    event's ``step`` when it is an int, and null otherwise. A boolean is not
    an int. A missing, empty, or non-file trajectory has no finals and is
    not an error.
    """
    selected = selected_tasks(summary, task_id)
    rows: list[dict] = []
    empty = 0
    for task in selected:
        row, task_empty = _task_finals(task, run_dir)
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
            "tasks_with_final": sum(1 for row in rows if row["has_final"]),
            "finals": sum(row["finals"] for row in rows),
            "empty": empty,
        },
        "note": _NOTE,
    }


def _task_finals(task: dict, run_dir: Path) -> tuple[dict, int]:
    name = str(task["task_id"])
    path = run_dir / "tasks" / name / "trajectory.jsonl"
    finals = 0
    empty = 0
    content: str | None = None
    step: int | None = None
    has_trajectory = path.is_file()
    if has_trajectory:
        for event in read_jsonl(path):
            if event.get("kind") != "final":
                continue
            finals += 1
            text = event.get("content")
            if not isinstance(text, str):
                continue
            if text == "":
                empty += 1
            content = text
            step = _int_step(event.get("step"))
    passed = bool(task.get("passed"))
    row = {
        "task_id": task["task_id"],
        "category": str(task.get("category") or ""),
        "result": "PASS" if passed else "FAIL",
        "passed": passed,
        "score": float(task["score"]),
        "finals": finals,
        "has_final": finals > 0,
        "has_trajectory": has_trajectory,
        "content": content,
        "step": step,
    }
    return row, empty


def _int_step(value: object) -> int | None:
    """A JSON integer. ``true`` and ``false`` are not steps."""
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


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


def _render_text(summary: dict, payload: dict) -> str:
    model = summary.get("model") or summary.get("adapter") or ""
    rows = [
        [
            str(row["task_id"]),
            str(row["result"]),
            f"{float(row['score']):.2f}",
            str(row["finals"]),
            "-" if row["step"] is None else str(row["step"]),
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
        _stat("with final", f"{totals['tasks_with_final']}/{totals['tasks_shown']}"),
        _stat("finals", str(totals["finals"])),
        _stat("empty", str(totals["empty"])),
        _stat("run dir", str(payload["run_dir"])),
        "",
        payload["note"],
        "",
    ]
    return "\n".join(lines)


def _stat(label: str, value: str) -> str:
    return f"{label:<{_STAT_WIDTH}}{value}"
