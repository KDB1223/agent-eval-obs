"""Event-kind inventory for a saved run, grouped by recorded kind.

Reads ``trajectory.jsonl`` only. The agent is not re-run, and files left
in a task workspace are not scanned. Every JSONL object counts. The kind
is the event's ``kind`` when that value is a non-empty string, kept
exactly as written.
"""

from __future__ import annotations

import json
from pathlib import Path

from aeo import __version__
from aeo.failures import selected_tasks
from aeo.jsonl import read_jsonl
from aeo.scoreboard import render_table

_MISSING_KIND = "(missing)"
_NOTE = "Computed from the JSONL log. The agent was not re-run."
_STAT_WIDTH = 14


def render_events(
    summary: dict,
    run_dir: Path,
    task_id: str | None = None,
    fmt: str = "text",
) -> str:
    """Render a text or JSON inventory of event kinds for the selected tasks."""
    payload = collect_events(summary, run_dir, task_id=task_id)
    if fmt == "json":
        return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    return _render_text(summary, payload)


def collect_events(summary: dict, run_dir: Path, task_id: str | None = None) -> dict:
    """Count every JSONL object by kind, in summary order then file order.

    The kind is ``event["kind"]`` when that value is a non-empty string,
    kept exactly as written. A missing, empty, or non-string kind is
    ``(missing)``. Rows and the task ids under each kind stay in first-seen
    order. A missing trajectory, or a file with no events, adds nothing.
    """
    selected = selected_tasks(summary, task_id)
    rows: list[dict] = []
    index: dict[str, dict] = {}
    tasks_with_events = 0
    for task in selected:
        name = str(task["task_id"])
        path = run_dir / "tasks" / name / "trajectory.jsonl"
        if not path.is_file():
            continue
        events = read_jsonl(path)
        if not events:
            continue
        tasks_with_events += 1
        _accumulate(index, rows, name, events)
    return {
        "version": __version__,
        "run_id": summary["run_id"],
        "adapter": summary.get("adapter") or "",
        "model": summary.get("model") or "",
        "run_dir": str(run_dir),
        "kinds": rows,
        "totals": {
            "kinds": len(rows),
            "events": sum(row["events"] for row in rows),
            "tasks_with_events": tasks_with_events,
            "tasks_shown": len(selected),
        },
        "note": _NOTE,
    }


def _accumulate(index: dict[str, dict], rows: list[dict], task_id: str, events: list[dict]) -> None:
    for event in events:
        kind = _kind_label(event)
        row = index.get(kind)
        if row is None:
            row = {"kind": kind, "events": 0, "tasks": []}
            index[kind] = row
            rows.append(row)
        row["events"] += 1
        if task_id not in row["tasks"]:
            row["tasks"].append(task_id)


def _kind_label(event: dict) -> str:
    kind = event.get("kind")
    if isinstance(kind, str) and kind != "":
        return kind
    return _MISSING_KIND


def _render_text(summary: dict, payload: dict) -> str:
    model = summary.get("model") or summary.get("adapter") or ""
    lines = [
        (
            f"agent-eval-obs {__version__}  "
            f"run {summary['run_id']}  "
            f"adapter={summary.get('adapter') or ''}  "
            f"model={model}"
        ),
        "",
    ]
    if not payload["kinds"]:
        lines.append("no events")
        lines.append("")
    else:
        table_rows = [
            [str(row["kind"]), str(row["events"]), _format_list(row["tasks"])]
            for row in payload["kinds"]
        ]
        lines.append(render_table(["kind", "events", "tasks"], table_rows))
        lines.append("")
    totals = payload["totals"]
    lines.extend(
        [
            _stat("kinds", str(totals["kinds"])),
            _stat("events", str(totals["events"])),
            _stat("tasks", f"{totals['tasks_with_events']}/{totals['tasks_shown']}"),
            _stat("run dir", str(payload["run_dir"])),
            "",
            payload["note"],
            "",
        ]
    )
    return "\n".join(lines)


def _format_list(items: list[str]) -> str:
    if not items:
        return "-"
    return ", ".join(items)


def _stat(label: str, value: str) -> str:
    return f"{label:<{_STAT_WIDTH}}{value}"
