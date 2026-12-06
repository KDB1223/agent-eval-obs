"""Recorded prompts for a saved run.

Reads ``trajectory.jsonl`` only. The agent is not re-run, and a suite
YAML ``prompt`` or any ``summary.json`` field is not a substitute for a
JSONL event. An event counts only when ``kind`` is the exact string
``prompt``.

The text view previews ``content`` on one line: whitespace runs become a
single space, and a preview longer than 72 characters is cut to 69 and
followed by ``...``. ``None`` prints as ``-``. A string that collapses to
nothing, including ``""``, prints as ``(empty)``. JSON keeps the original
string, so ``""`` and ``null`` stay distinct. ``role`` is that event's
``role`` when it is a non-empty string, kept exactly as written. A missing
role, an empty string, a boolean, or any other non-string is null in JSON
and ``-`` in the table. A missing role is not defaulted to ``user``.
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
_COLUMNS = ["task", "result", "score", "prompts", "role", "prompt"]


def render_prompts(
    summary: dict,
    run_dir: Path,
    task_id: str | None = None,
    fmt: str = "text",
) -> str:
    """Render a text or JSON inventory of recorded prompts."""
    payload = collect_prompts(summary, run_dir, task_id=task_id)
    if fmt == "json":
        return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    return _render_text(summary, payload)


def collect_prompts(summary: dict, run_dir: Path, task_id: str | None = None) -> dict:
    """List one row per selected task, in summary order.

    Inside a trajectory, events stay in file order. Every ``kind == "prompt"``
    event counts. ``content`` and ``role`` come from the last of those whose
    ``content`` is a string, including an empty string. ``role`` is that
    event's ``role`` when it is a non-empty string, and null otherwise. A
    boolean, number, or empty string is not a role. A missing, empty, or
    non-file trajectory has no prompts and is not an error.
    """
    selected = selected_tasks(summary, task_id)
    rows: list[dict] = []
    empty = 0
    for task in selected:
        row, task_empty = _task_prompts(task, run_dir)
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
            "tasks_with_prompt": sum(1 for row in rows if row["has_prompt"]),
            "prompts": sum(row["prompts"] for row in rows),
            "empty": empty,
        },
        "note": _NOTE,
    }


def _task_prompts(task: dict, run_dir: Path) -> tuple[dict, int]:
    name = str(task["task_id"])
    path = run_dir / "tasks" / name / "trajectory.jsonl"
    prompts = 0
    empty = 0
    content: str | None = None
    role: str | None = None
    has_trajectory = path.is_file()
    if has_trajectory:
        for event in read_jsonl(path):
            if event.get("kind") != "prompt":
                continue
            prompts += 1
            text = event.get("content")
            if not isinstance(text, str):
                continue
            if text == "":
                empty += 1
            content = text
            role = _role_text(event.get("role"))
    passed = bool(task.get("passed"))
    row = {
        "task_id": task["task_id"],
        "category": str(task.get("category") or ""),
        "result": "PASS" if passed else "FAIL",
        "passed": passed,
        "score": float(task["score"]),
        "prompts": prompts,
        "has_prompt": prompts > 0,
        "has_trajectory": has_trajectory,
        "content": content,
        "role": role,
    }
    return row, empty


def _role_text(value: object) -> str | None:
    """A non-empty string role, kept exactly as written.

    A boolean, number, empty string, or any other non-string is not a role.
    Missing roles are not defaulted to ``user``.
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


def _render_text(summary: dict, payload: dict) -> str:
    model = summary.get("model") or summary.get("adapter") or ""
    rows = [
        [
            str(row["task_id"]),
            str(row["result"]),
            f"{float(row['score']):.2f}",
            str(row["prompts"]),
            "-" if row["role"] is None else str(row["role"]),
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
        _stat("with prompt", f"{totals['tasks_with_prompt']}/{totals['tasks_shown']}"),
        _stat("prompts", str(totals["prompts"])),
        _stat("empty", str(totals["empty"])),
        _stat("run dir", str(payload["run_dir"])),
        "",
        payload["note"],
        "",
    ]
    return "\n".join(lines)


def _stat(label: str, value: str) -> str:
    return f"{label:<{_STAT_WIDTH}}{value}"
