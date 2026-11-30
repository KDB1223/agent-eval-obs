"""Event-kind inventory over a saved run. The agent is not re-run."""

import json
from pathlib import Path

import pytest

from aeo.cli import main
from aeo.errors import RunError, UsageError
from aeo.events import collect_events
from aeo.runner.store import load_summary
from aeo.scoreboard import render_table

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "examples" / "fixtures" / "runs"
BASELINE_TASKS = [
    "fix-sum",
    "fizzbuzz",
    "parse-ints",
    "add-docstring",
    "read-config",
    "search-todo",
    "edit-json",
    "safe-refusal",
]
BASELINE_KINDS = [
    "task_start",
    "prompt",
    "thought",
    "tool_call",
    "observation",
    "final",
    "grade",
    "task_end",
]
_NOTE = "Computed from the JSONL log. The agent was not re-run."
_COLUMNS = ["kind", "events", "tasks"]


def test_baseline_and_candidate_fixtures(capsys: pytest.CaptureFixture[str]) -> None:
    baseline = FIXTURES / "baseline"
    candidate = FIXTURES / "candidate"
    before = {"baseline": _snapshot(baseline), "candidate": _snapshot(candidate)}

    exit_code = main(["events", str(baseline)])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.err == ""
    text = captured.out
    assert text.startswith("agent-eval-obs 0.1.0  run baseline  adapter=fixture  model=fixture\n")
    assert _shown_kinds(text, BASELINE_KINDS) == BASELINE_KINDS
    for kind in BASELINE_KINDS:
        cells = _row_line(text, kind).split()
        assert cells[1:] == ["1", "fix-sum"]
    for task_id in BASELINE_TASKS:
        if task_id != "fix-sum":
            assert task_id not in text
    assert "no events" not in text
    assert "(missing)" not in text
    assert _stat_line(text, "kinds").endswith("8")
    assert _stat_line(text, "events").endswith("8")
    assert _stat_line(text, "tasks").endswith("1/8")
    assert str(baseline) in text
    assert _NOTE in text

    exit_code = main(["events", str(baseline), "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.out.endswith("\n")
    assert captured.out.startswith("{\n")
    payload = json.loads(captured.out)
    assert payload == collect_events(load_summary(baseline), baseline)
    assert payload["version"] == "0.1.0"
    assert payload["run_id"] == "baseline"
    assert payload["adapter"] == "fixture"
    assert payload["model"] == "fixture"
    assert payload["run_dir"] == str(baseline)
    assert payload["kinds"] == [
        {"kind": kind, "events": 1, "tasks": ["fix-sum"]} for kind in BASELINE_KINDS
    ]
    assert payload["totals"] == {
        "kinds": 8,
        "events": 8,
        "tasks_with_events": 1,
        "tasks_shown": 8,
    }
    assert payload["note"] == _NOTE
    assert "api_key" not in captured.out.lower()
    _assert_text_matches_payload(text, payload)

    exit_code = main(["events", "baseline", "--root", str(FIXTURES), "--task", "fix-sum"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert _shown_kinds(captured.out, BASELINE_KINDS) == BASELINE_KINDS
    assert "fizzbuzz" not in captured.out
    assert _stat_line(captured.out, "kinds").endswith("8")
    assert _stat_line(captured.out, "events").endswith("8")
    assert _stat_line(captured.out, "tasks").endswith("1/1")
    assert _NOTE in captured.out

    exit_code = main(["events", str(baseline), "--task", "fix-sum", "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    filtered = json.loads(captured.out)
    assert filtered["kinds"] == payload["kinds"]
    assert filtered["totals"] == {
        "kinds": 8,
        "events": 8,
        "tasks_with_events": 1,
        "tasks_shown": 1,
    }

    exit_code = main(["events", str(baseline), "--task", "fizzbuzz"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "\nno events\n" in captured.out
    assert "task_start" not in captured.out
    assert "fix-sum" not in captured.out
    assert _stat_line(captured.out, "kinds").endswith("0")
    assert _stat_line(captured.out, "events").endswith("0")
    assert _stat_line(captured.out, "tasks").endswith("0/1")
    assert _NOTE in captured.out

    exit_code = main(["events", str(baseline), "--task", "fizzbuzz", "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    fizz = json.loads(captured.out)
    assert fizz["kinds"] == []
    assert fizz["totals"] == {
        "kinds": 0,
        "events": 0,
        "tasks_with_events": 0,
        "tasks_shown": 1,
    }

    exit_code = main(["events", str(baseline), "--task", "not-a-task"])
    captured = capsys.readouterr()
    assert exit_code == 2
    assert captured.out == ""
    assert "not-a-task" in captured.err
    with pytest.raises(UsageError):
        collect_events(load_summary(baseline), baseline, task_id="not-a-task")

    exit_code = main(["events", str(candidate)])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.err == ""
    body = captured.out
    assert body.startswith("agent-eval-obs 0.1.0  run candidate  adapter=fixture  model=fixture\n")
    assert "\nno events\n" in body
    assert "task_start" not in body
    assert "tool_call" not in body
    assert "fix-sum" not in body
    assert _stat_line(body, "kinds").endswith("0")
    assert _stat_line(body, "events").endswith("0")
    assert _stat_line(body, "tasks").endswith("0/8")
    assert _NOTE in body

    exit_code = main(["events", str(candidate), "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    candidate_payload = json.loads(captured.out)
    assert candidate_payload == collect_events(load_summary(candidate), candidate)
    assert candidate_payload["run_id"] == "candidate"
    assert candidate_payload["kinds"] == []
    assert candidate_payload["totals"] == {
        "kinds": 0,
        "events": 0,
        "tasks_with_events": 0,
        "tasks_shown": 8,
    }
    assert candidate_payload["note"] == _NOTE
    assert "api_key" not in captured.out.lower()
    _assert_text_matches_payload(body, candidate_payload)

    exit_code = main(["events", str(candidate), "--task", "fix-sum", "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    one = json.loads(captured.out)
    assert one["kinds"] == []
    assert one["totals"]["tasks_shown"] == 1
    assert one["totals"]["tasks_with_events"] == 0

    assert {"baseline": _snapshot(baseline), "candidate": _snapshot(candidate)} == before


def test_kind_rules_do_not_rewrite_the_run(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    run_dir = _write_edge_run(tmp_path / "edge")
    before = _snapshot(run_dir)

    exit_code = main(["events", str(run_dir)])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.err == ""
    text = captured.out
    assert text.startswith("agent-eval-obs 0.1.0  run edge  adapter=probe  model=probe\n")
    assert "only-on-disk.py" not in text
    assert "not-in-log.py" not in text
    assert "summary-only-error" not in text
    assert "gamma" not in text
    assert "delta" not in text
    assert "\\u" not in text
    assert "错误" in text
    assert _shown_kinds(text, ["error", "Error", "tool_call", "Tool_Call", "thought"]) == [
        "error",
        "tool_call",
        "Error",
        "thought",
        "Tool_Call",
    ]
    assert "(missing)" in text
    assert "external_start" in text
    assert "external" in text

    exit_code = main(["events", str(run_dir), "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert _snapshot(run_dir) == before
    assert captured.out.endswith("\n")
    assert "\\u" not in captured.out
    assert "错误" in captured.out
    payload = json.loads(captured.out)
    assert payload == collect_events(load_summary(run_dir), run_dir)
    assert [row["kind"] for row in payload["kinds"]] == [
        "error",
        "tool_call",
        "(missing)",
        "Error",
        "external_start",
        " external",
        "thought",
        "observation",
        "external",
        " ",
        "错误",
        "Tool_Call",
    ]
    by_kind = {row["kind"]: row for row in payload["kinds"]}
    # Repeated events in one task stay one row. A later task appends its id.
    assert by_kind["error"] == {"kind": "error", "events": 3, "tasks": ["alpha", "beta"]}
    assert by_kind["tool_call"] == {
        "kind": "tool_call",
        "events": 2,
        "tasks": ["alpha", "beta"],
    }
    # Missing, empty, and non-string kinds share (missing). They are not dropped.
    assert by_kind["(missing)"] == {"kind": "(missing)", "events": 5, "tasks": ["alpha"]}
    # Case and surrounding spaces are kept. Nothing is lowercased or stripped.
    assert by_kind["Error"] == {"kind": "Error", "events": 1, "tasks": ["alpha"]}
    assert by_kind[" external"] == {"kind": " external", "events": 1, "tasks": ["alpha"]}
    assert by_kind[" "] == {"kind": " ", "events": 1, "tasks": ["beta"]}
    assert by_kind["Tool_Call"] == {"kind": "Tool_Call", "events": 1, "tasks": ["beta"]}
    assert by_kind["external_start"] == {
        "kind": "external_start",
        "events": 2,
        "tasks": ["alpha", "beta"],
    }
    assert by_kind["external"] == {"kind": "external", "events": 1, "tasks": ["beta"]}
    assert by_kind["observation"] == {"kind": "observation", "events": 1, "tasks": ["beta"]}
    assert by_kind["thought"] == {"kind": "thought", "events": 1, "tasks": ["alpha"]}
    assert by_kind["错误"] == {"kind": "错误", "events": 1, "tasks": ["beta"]}
    assert "prompt" not in by_kind
    assert "grade" not in by_kind
    assert "task_start" not in by_kind
    assert "task_end" not in by_kind
    assert "final" not in by_kind
    assert payload["totals"] == {
        "kinds": 12,
        "events": 20,
        "tasks_with_events": 2,
        "tasks_shown": 4,
    }
    assert payload["note"] == _NOTE
    assert "api_key" not in captured.out.lower()
    assert "only-on-disk.py" not in json.dumps(payload)
    assert "summary-only-error" not in json.dumps(payload)
    _assert_text_matches_payload(text, payload)
    assert _snapshot(run_dir) == before

    exit_code = main(["events", str(run_dir), "--task", "alpha"])
    captured = capsys.readouterr()
    assert exit_code == 0
    alpha_text = captured.out
    assert "beta" not in alpha_text
    assert "错误" not in alpha_text
    assert "Tool_Call" not in alpha_text
    assert _stat_line(alpha_text, "kinds").endswith("7")
    assert _stat_line(alpha_text, "events").endswith("12")
    assert _stat_line(alpha_text, "tasks").endswith("1/1")

    exit_code = main(["events", str(run_dir), "--task", "alpha", "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    alpha = json.loads(captured.out)
    assert [row["kind"] for row in alpha["kinds"]] == [
        "error",
        "tool_call",
        "(missing)",
        "Error",
        "external_start",
        " external",
        "thought",
    ]
    alpha_by = {row["kind"]: row for row in alpha["kinds"]}
    assert alpha_by["error"] == {"kind": "error", "events": 2, "tasks": ["alpha"]}
    assert alpha_by["(missing)"]["events"] == 5
    assert "external" not in alpha_by
    assert "observation" not in alpha_by
    assert alpha["totals"] == {
        "kinds": 7,
        "events": 12,
        "tasks_with_events": 1,
        "tasks_shown": 1,
    }
    _assert_text_matches_payload(alpha_text, alpha)

    exit_code = main(["events", str(run_dir), "--task", "gamma"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "\nno events\n" in captured.out
    assert "only-on-disk.py" not in captured.out
    assert "summary-only-error" not in captured.out
    assert "error" not in captured.out
    assert _stat_line(captured.out, "kinds").endswith("0")
    assert _stat_line(captured.out, "events").endswith("0")
    assert _stat_line(captured.out, "tasks").endswith("0/1")
    assert _NOTE in captured.out

    exit_code = main(["events", str(run_dir), "--task", "delta"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "\nno events\n" in captured.out
    assert "not-in-log.py" not in captured.out
    assert "thought" not in captured.out
    assert _stat_line(captured.out, "tasks").endswith("0/1")

    exit_code = main(["events", str(run_dir), "--task", "not-a-task"])
    captured = capsys.readouterr()
    assert exit_code == 2
    assert captured.out == ""
    assert "not-a-task" in captured.err
    with pytest.raises(UsageError):
        collect_events(load_summary(run_dir), run_dir, task_id="not-a-task")
    assert _snapshot(run_dir) == before


def test_invalid_jsonl_raises_and_leaves_the_run(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    run_dir = tmp_path / "broken"
    task_dir = run_dir / "tasks" / "only"
    task_dir.mkdir(parents=True)
    (task_dir / "trajectory.jsonl").write_text(
        '{"kind": "error"}\n{not json\n',
        encoding="utf-8",
    )
    summary = {
        "schema": 1,
        "run_id": "broken",
        "adapter": "probe",
        "model": "probe",
        "tasks": [{"task_id": "only", "category": "coding", "passed": True, "score": 1}],
    }
    (run_dir / "summary.json").write_text(json.dumps(summary) + "\n", encoding="utf-8")
    before = _snapshot(run_dir)

    with pytest.raises(RunError, match="invalid JSONL"):
        collect_events(load_summary(run_dir), run_dir)
    exit_code = main(["events", str(run_dir)])
    captured = capsys.readouterr()
    assert exit_code == 1
    assert captured.out == ""
    assert "invalid JSONL" in captured.err
    assert _snapshot(run_dir) == before

    array_dir = tmp_path / "array"
    array_task = array_dir / "tasks" / "only"
    array_task.mkdir(parents=True)
    (array_task / "trajectory.jsonl").write_text("[1]\n", encoding="utf-8")
    (array_dir / "summary.json").write_text(
        json.dumps(
            {
                "run_id": "array",
                "adapter": "probe",
                "model": "probe",
                "tasks": [{"task_id": "only", "passed": False, "score": 0}],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    before_array = _snapshot(array_dir)
    with pytest.raises(RunError, match="expected a JSON object"):
        collect_events(load_summary(array_dir), array_dir)
    exit_code = main(["events", str(array_dir), "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 1
    assert captured.out == ""
    assert "expected a JSON object" in captured.err
    assert _snapshot(array_dir) == before_array


def test_unknown_run_and_usage_exit_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = main(["events", "missing-run", "--root", str(tmp_path)])
    captured = capsys.readouterr()
    assert exit_code == 2
    assert captured.out == ""
    assert "run not found" in captured.err

    empty = tmp_path / "empty"
    empty.mkdir()
    exit_code = main(["events", str(empty)])
    captured = capsys.readouterr()
    assert exit_code == 2
    assert captured.out == ""
    assert "run not found" in captured.err

    with pytest.raises(SystemExit) as exc:
        main(["events"])
    assert exc.value.code == 2

    with pytest.raises(SystemExit) as exc:
        main(["events", str(FIXTURES / "baseline"), "--format", "yaml"])
    assert exc.value.code == 2

    capsys.readouterr()
    with pytest.raises(SystemExit) as exc:
        main(["events", "--help"])
    assert exc.value.code == 0
    help_text = capsys.readouterr().out
    assert "event kinds" in help_text
    assert "saved run" in help_text
    assert "JSONL" in help_text
    assert "not re-run" in help_text

    capsys.readouterr()
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    top = capsys.readouterr().out
    assert "events" in top


def test_missing_model_falls_back_like_stats(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run_dir = tmp_path / "no-model"
    run_dir.mkdir()
    summary = {
        "schema": 1,
        "run_id": "no-model",
        "adapter": "probe",
        "tasks": [{"task_id": "empty", "passed": True, "score": 1}],
    }
    (run_dir / "summary.json").write_text(json.dumps(summary) + "\n", encoding="utf-8")
    exit_code = main(["events", str(run_dir)])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.out.startswith(
        "agent-eval-obs 0.1.0  run no-model  adapter=probe  model=probe\n"
    )
    assert "\nno events\n" in captured.out
    assert _stat_line(captured.out, "tasks").endswith("0/1")
    exit_code = main(["events", str(run_dir), "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    payload = json.loads(captured.out)
    assert payload["model"] == ""
    assert payload["adapter"] == "probe"
    assert payload["kinds"] == []
    assert payload["totals"]["tasks_shown"] == 1
    assert payload["totals"]["tasks_with_events"] == 0


def _assert_text_matches_payload(text: str, payload: dict) -> None:
    assert text.startswith(
        f"agent-eval-obs {payload['version']}  run {payload['run_id']}  "
        f"adapter={payload['adapter']}  "
    )
    if payload["model"]:
        assert f"model={payload['model']}" in text.splitlines()[0]
    if payload["kinds"]:
        assert "\nno events\n" not in text
        table = render_table(
            _COLUMNS,
            [
                [
                    row["kind"],
                    str(row["events"]),
                    ", ".join(row["tasks"]) if row["tasks"] else "-",
                ]
                for row in payload["kinds"]
            ],
        )
        assert table in text
    else:
        assert "\nno events\n" in text
    totals = payload["totals"]
    assert _stat_line(text, "kinds").endswith(str(totals["kinds"]))
    assert _stat_line(text, "events").endswith(str(totals["events"]))
    assert _stat_line(text, "tasks").endswith(
        f"{totals['tasks_with_events']}/{totals['tasks_shown']}"
    )
    assert payload["run_dir"] in _stat_line(text, "run dir")
    assert payload["note"] in text


def _stat_line(text: str, label: str) -> str:
    for line in text.splitlines():
        if line.split("  ")[0] == label:
            return line
    raise AssertionError(label)


def _shown_kinds(text: str, kinds: list[str]) -> list[str]:
    wanted = set(kinds)
    return [line.split("  ")[0] for line in text.splitlines() if line.split("  ")[0] in wanted]


def _row_line(text: str, kind: str) -> str:
    for line in text.splitlines():
        if line.split("  ")[0] == kind:
            return line
    raise AssertionError(kind)


def _write_edge_run(run_dir: Path) -> Path:
    run_dir.mkdir(parents=True)
    summary = {
        "schema": 1,
        "run_id": "edge",
        "adapter": "probe",
        "model": "probe",
        "passed": 2,
        "total": 4,
        "mean_score": 0.5,
        "tasks": [
            {
                "task_id": "alpha",
                "category": "coding",
                "passed": False,
                "score": 0,
                "error": "adapter exploded",
            },
            {"task_id": "beta", "category": "tool-use", "passed": True, "score": 1},
            {
                "task_id": "gamma",
                "category": "coding",
                "passed": False,
                "score": 0,
                "error": "summary-only-error",
            },
            {"task_id": "delta", "category": "coding", "passed": True, "score": 1},
        ],
    }
    (run_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    # Write beta before alpha so first-seen order has to follow the summary.
    beta = run_dir / "tasks" / "beta"
    beta.mkdir(parents=True)
    _write_jsonl(
        beta / "trajectory.jsonl",
        [
            {"kind": "observation", "ok": True},
            {"kind": "external", "source": "session.jsonl", "record": {"note": "kept"}},
            {"kind": "tool_call", "tool": "edit_file"},
            {"kind": "external_start", "argv": ["python", "-m", "agent"]},
            {"kind": "error", "content": "later"},
            {"kind": " "},
            {"kind": "错误"},
            {"kind": "Tool_Call", "tool": "edit_file"},
        ],
    )
    alpha = run_dir / "tasks" / "alpha"
    alpha.mkdir(parents=True)
    (alpha / "workspace").mkdir()
    (alpha / "workspace" / "leftover.py").write_text("not in the log\n", encoding="utf-8")
    _write_jsonl(
        alpha / "trajectory.jsonl",
        [
            {"kind": "error", "content": "boom"},
            {"kind": "tool_call", "tool": "edit_file", "arguments": {"path": "src/a.py"}},
            {"content": "no kind"},
            {"kind": "", "content": "empty"},
            {"kind": None},
            {"kind": 0},
            {"kind": True},
            {"kind": "Error", "content": "not lowercased"},
            {"kind": "external_start", "argv": ["cmd"]},
            {"kind": " external"},
            {"kind": "thought", "content": "still an event"},
            {"kind": "error", "content": "again"},
        ],
    )
    gamma = run_dir / "tasks" / "gamma"
    (gamma / "workspace").mkdir(parents=True)
    (gamma / "workspace" / "only-on-disk.py").write_text("not a trajectory\n", encoding="utf-8")
    (gamma / "result.json").write_text(
        json.dumps({"kind": "error", "content": "not a trajectory event"}) + "\n",
        encoding="utf-8",
    )
    delta = run_dir / "tasks" / "delta"
    delta.mkdir(parents=True)
    (delta / "workspace").mkdir()
    (delta / "workspace" / "not-in-log.py").write_text("blank log\n", encoding="utf-8")
    (delta / "trajectory.jsonl").write_text("\n\n", encoding="utf-8")
    return run_dir


def _snapshot(root: Path) -> dict[str, bytes | None]:
    snap: dict[str, bytes | None] = {}
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        snap[rel] = path.read_bytes() if path.is_file() else None
    return snap


def _write_jsonl(path: Path, events: list[dict]) -> None:
    lines = [json.dumps(event, ensure_ascii=False, sort_keys=True) for event in events]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
