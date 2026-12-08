"""Recorded observations over a saved run. The agent is not re-run."""

import json
from pathlib import Path

import pytest

from aeo.cli import main
from aeo.errors import RunError, UsageError
from aeo.observations import collect_observations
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
FIX_SUM_OBSERVATION = "updated math_utils.py (1 replacement)"
_SUITE_PROMPT = "math_utils.py implements add() with subtraction."
_NOTE = "Computed from the JSONL log. The agent was not re-run."
_COLUMNS = ["task", "result", "score", "observations", "tool", "ok", "observation"]
_PREVIEW_LIMIT = 72
_EMPTY = "(empty)"
_ROW_KEYS = {
    "task_id",
    "category",
    "result",
    "passed",
    "score",
    "observations",
    "has_observation",
    "has_trajectory",
    "tool",
    "ok",
    "call_id",
    "content",
}
_EDGE_ORDER = [
    "missing",
    "empty-log",
    "calls-only",
    "multi",
    "later",
    "blank",
    "no-text",
    "ignored",
    "ok-false",
    "ok-bad",
    "ok-true",
    "spaced",
    "long",
    "literal",
    "dir-traj",
    "spaces",
]
_LONG = "hello   world\n" + ("y" * 80)
_SPACED = "  line one\n\nline\ttwo  答案  "
_SPACES = "  \n\t  "


def test_baseline_and_candidate_fixtures(capsys: pytest.CaptureFixture[str]) -> None:
    baseline = FIXTURES / "baseline"
    candidate = FIXTURES / "candidate"
    before = {"baseline": _snapshot(baseline), "candidate": _snapshot(candidate)}

    exit_code = main(["observations", str(baseline)])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.err == ""
    text = captured.out
    assert text.startswith("agent-eval-obs 0.1.0  run baseline  adapter=fixture  model=fixture\n")
    assert text.endswith("\n")
    assert _shown_ids(text, BASELINE_TASKS) == BASELINE_TASKS
    fix = _row_line(text, "fix-sum").split()
    assert fix[1:6] == ["PASS", "1.00", "1", "edit_file", "true"]
    assert _row_line(text, "fix-sum").endswith(FIX_SUM_OBSERVATION)
    assert "call_1" not in text
    assert "True" not in text
    assert "False" not in text
    assert _SUITE_PROMPT not in text
    assert "Change add() so it returns a sum." not in text
    assert "Read the file first." not in text
    assert "add() now returns the sum of its arguments." not in text
    assert "Keep the function signature" not in text
    for task_id in BASELINE_TASKS:
        if task_id == "fix-sum":
            continue
        cells = _row_line(text, task_id).split()
        assert cells[3:] == ["0", "-", "-", "-"]
        assert FIX_SUM_OBSERVATION not in _row_line(text, task_id)
    assert _stat_line(text, "with observation").endswith("1/8")
    assert _stat_line(text, "observations").endswith("1")
    assert _stat_line(text, "empty").endswith("0")
    assert str(baseline) in text
    assert _NOTE in text
    assert "call_id" not in text.splitlines()[2]

    exit_code = main(["observations", str(baseline), "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.out.endswith("\n")
    assert captured.out.startswith("{\n")
    payload = json.loads(captured.out)
    assert payload == collect_observations(load_summary(baseline), baseline)
    assert payload["version"] == "0.1.0"
    assert payload["run_id"] == "baseline"
    assert payload["adapter"] == "fixture"
    assert payload["model"] == "fixture"
    assert payload["run_dir"] == str(baseline)
    assert payload["note"] == _NOTE
    assert [row["task_id"] for row in payload["tasks"]] == BASELINE_TASKS
    summary_tasks = _summary_tasks(baseline)
    by_id = {row["task_id"]: row for row in payload["tasks"]}
    for task in summary_tasks:
        row = by_id[task["task_id"]]
        assert set(row) == _ROW_KEYS
        assert "step" not in row
        assert row["category"] == task["category"]
        assert row["score"] == float(task["score"])
        assert row["passed"] is bool(task["passed"])
        assert row["result"] == ("PASS" if task["passed"] else "FAIL")
        assert row["content"] != task.get("final_answer")
        if task["task_id"] == "fix-sum":
            assert row["observations"] == 1
            assert row["has_observation"] is True
            assert row["has_trajectory"] is True
            assert row["tool"] == "edit_file"
            assert row["ok"] is True
            assert row["call_id"] == "call_1"
            assert row["content"] == FIX_SUM_OBSERVATION
        else:
            assert row["observations"] == 0
            assert row["has_observation"] is False
            assert row["has_trajectory"] is False
            assert row["tool"] is None
            assert row["ok"] is None
            assert row["call_id"] is None
            assert row["content"] is None
    assert payload["totals"] == {
        "tasks_shown": 8,
        "tasks_with_observation": 1,
        "observations": 1,
        "empty": 0,
    }
    assert "api_key" not in captured.out.lower()
    _assert_text_matches_payload(text, payload)

    exit_code = main(
        ["observations", "baseline", "--root", str(FIXTURES), "--task", "fix-sum"]
    )
    captured = capsys.readouterr()
    assert exit_code == 0
    assert _shown_ids(captured.out, BASELINE_TASKS) == ["fix-sum"]
    assert "fizzbuzz" not in captured.out
    assert FIX_SUM_OBSERVATION in captured.out
    assert "call_1" not in captured.out
    assert _stat_line(captured.out, "with observation").endswith("1/1")
    assert _stat_line(captured.out, "observations").endswith("1")
    assert _stat_line(captured.out, "empty").endswith("0")
    assert _NOTE in captured.out

    exit_code = main(["observations", str(baseline), "--task", "fix-sum", "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    filtered = json.loads(captured.out)
    assert [row["task_id"] for row in filtered["tasks"]] == ["fix-sum"]
    assert filtered["tasks"][0]["content"] == FIX_SUM_OBSERVATION
    assert filtered["tasks"][0]["tool"] == "edit_file"
    assert filtered["tasks"][0]["ok"] is True
    assert filtered["tasks"][0]["call_id"] == "call_1"
    assert filtered["totals"] == {
        "tasks_shown": 1,
        "tasks_with_observation": 1,
        "observations": 1,
        "empty": 0,
    }

    exit_code = main(["observations", str(baseline), "--task", "fizzbuzz"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert _shown_ids(captured.out, BASELINE_TASKS) == ["fizzbuzz"]
    assert _row_line(captured.out, "fizzbuzz").split()[1:] == ["FAIL", "0.50", "0", "-", "-", "-"]
    assert FIX_SUM_OBSERVATION not in captured.out
    assert "fix-sum" not in captured.out
    assert _stat_line(captured.out, "with observation").endswith("0/1")
    assert _stat_line(captured.out, "observations").endswith("0")
    assert _stat_line(captured.out, "empty").endswith("0")
    assert _NOTE in captured.out

    exit_code = main(["observations", str(baseline), "--task", "fizzbuzz", "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    fizz = json.loads(captured.out)
    assert fizz["tasks"][0]["task_id"] == "fizzbuzz"
    assert fizz["tasks"][0]["has_trajectory"] is False
    assert fizz["tasks"][0]["has_observation"] is False
    assert fizz["tasks"][0]["observations"] == 0
    assert fizz["tasks"][0]["tool"] is None
    assert fizz["tasks"][0]["ok"] is None
    assert fizz["tasks"][0]["call_id"] is None
    assert fizz["tasks"][0]["content"] is None
    assert fizz["tasks"][0]["result"] == "FAIL"
    assert fizz["tasks"][0]["score"] == 0.5
    assert fizz["totals"] == {
        "tasks_shown": 1,
        "tasks_with_observation": 0,
        "observations": 0,
        "empty": 0,
    }

    exit_code = main(["observations", str(baseline), "--task", "not-a-task"])
    captured = capsys.readouterr()
    assert exit_code == 2
    assert captured.out == ""
    assert "not-a-task" in captured.err
    with pytest.raises(UsageError):
        collect_observations(load_summary(baseline), baseline, task_id="not-a-task")

    exit_code = main(["observations", str(candidate)])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.err == ""
    body = captured.out
    candidate_ids = [task["task_id"] for task in _summary_tasks(candidate)]
    assert body.startswith(
        "agent-eval-obs 0.1.0  run candidate  adapter=fixture  model=fixture\n"
    )
    assert _shown_ids(body, candidate_ids) == candidate_ids
    assert len(candidate_ids) == 8
    assert FIX_SUM_OBSERVATION not in body
    for task_id in candidate_ids:
        cells = _row_line(body, task_id).split()
        assert cells[3:] == ["0", "-", "-", "-"]
    assert "FAIL" in _row_line(body, "edit-json")
    assert "0.00" in _row_line(body, "edit-json")
    assert "PASS" in _row_line(body, "fizzbuzz")
    assert _stat_line(body, "with observation").endswith("0/8")
    assert _stat_line(body, "observations").endswith("0")
    assert _stat_line(body, "empty").endswith("0")
    assert _NOTE in body

    exit_code = main(["observations", str(candidate), "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    candidate_payload = json.loads(captured.out)
    assert candidate_payload == collect_observations(load_summary(candidate), candidate)
    assert candidate_payload["run_id"] == "candidate"
    assert [row["task_id"] for row in candidate_payload["tasks"]] == candidate_ids
    assert all(row["observations"] == 0 for row in candidate_payload["tasks"])
    assert all(row["has_observation"] is False for row in candidate_payload["tasks"])
    assert all(row["has_trajectory"] is False for row in candidate_payload["tasks"])
    assert all(row["tool"] is None for row in candidate_payload["tasks"])
    assert all(row["ok"] is None for row in candidate_payload["tasks"])
    assert all(row["call_id"] is None for row in candidate_payload["tasks"])
    assert all(row["content"] is None for row in candidate_payload["tasks"])
    assert candidate_payload["totals"] == {
        "tasks_shown": 8,
        "tasks_with_observation": 0,
        "observations": 0,
        "empty": 0,
    }
    assert candidate_payload["note"] == _NOTE
    edit = next(row for row in candidate_payload["tasks"] if row["task_id"] == "edit-json")
    assert edit["result"] == "FAIL"
    assert edit["score"] == 0.0
    assert edit["category"] == "tool-use"
    fizz_row = next(row for row in candidate_payload["tasks"] if row["task_id"] == "fizzbuzz")
    assert fizz_row["result"] == "PASS"
    assert fizz_row["content"] is None
    assert fizz_row["tool"] is None
    assert fizz_row["ok"] is None
    assert "api_key" not in captured.out.lower()
    _assert_text_matches_payload(body, candidate_payload)

    exit_code = main(["observations", str(candidate), "--task", "fix-sum", "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    one = json.loads(captured.out)
    assert one["tasks"][0]["task_id"] == "fix-sum"
    assert one["tasks"][0]["observations"] == 0
    assert one["tasks"][0]["content"] is None
    assert one["tasks"][0]["tool"] is None
    assert one["tasks"][0]["ok"] is None
    assert one["tasks"][0]["call_id"] is None
    assert one["totals"]["tasks_shown"] == 1
    assert one["totals"]["tasks_with_observation"] == 0

    assert {"baseline": _snapshot(baseline), "candidate": _snapshot(candidate)} == before


def test_observation_rules_do_not_rewrite_the_run(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    run_dir = _write_edge_run(tmp_path / "edges")
    before = _snapshot(run_dir)

    exit_code = main(["observations", str(run_dir)])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.err == ""
    text = captured.out
    assert text.startswith("agent-eval-obs 0.1.0  run edges  adapter=probe  model=probe\n")
    assert _shown_ids(text, _EDGE_ORDER) == _EDGE_ORDER
    assert "step" not in text
    assert "99" not in text
    assert "call_" not in text
    assert "from-summary" not in text
    assert "from-suite-yaml" not in text
    assert "from-result" not in text
    assert "should-not-use" not in text
    assert "dir-summary" not in text
    assert "dir-observation" not in text
    assert "only-on-disk.py" not in text
    assert "not-in-log.py" not in text
    assert "first answer" not in text
    assert "discarded" not in text
    assert "early text" not in text
    assert "dropped string" not in text
    assert "from tool_call" not in text
    assert "not an observation" not in text
    assert "wrong case" not in text
    assert "wrong name" not in text
    assert "Admin" not in text
    assert "earlier true" not in text
    assert "earlier bool" not in text
    assert "zero is not false" not in text
    assert "string true" not in text
    assert "string false" not in text
    assert "number one" not in text
    assert "int one" not in text
    assert "prompt-not-observation" not in text
    assert "final-not-observation" not in text
    assert FIX_SUM_OBSERVATION not in text
    assert "True" not in text
    assert "False" not in text
    assert "yes" not in text
    assert "second answer" in text
    assert "the real one" in text
    assert "false wins" in text
    assert "true wins" in text
    assert "missing ok" in text
    assert "line one line two 答案" in text
    assert "\\u" not in text
    assert _row_line(text, "missing").split()[1:] == ["PASS", "1.00", "0", "-", "-", "-"]
    assert _row_line(text, "empty-log").split()[3:] == ["0", "-", "-", "-"]
    assert _row_line(text, "calls-only").split()[1:] == ["FAIL", "0.00", "0", "-", "-", "-"]
    assert _row_line(text, "multi").split()[1:6] == ["PASS", "1.00", "3", "read_file", "true"]
    assert _row_line(text, "multi").endswith("second answer")
    assert "edit_file" not in _row_line(text, "multi")
    assert _row_line(text, "later").split()[3:] == ["3", "list_dir", "false", "-"]
    assert "edit_file" not in _row_line(text, "later")
    assert "write_file" not in _row_line(text, "later")
    blank = _row_line(text, "blank").split()
    assert blank[1:6] == ["FAIL", "0.00", "3", "search", "false"]
    assert blank[-1] == _EMPTY
    assert _row_line(text, "no-text").split()[3:] == ["5", "-", "-", "-"]
    assert "edit_file" not in _row_line(text, "no-text")
    assert "write_file" not in _row_line(text, "no-text")
    assert _row_line(text, "ignored").split()[3:6] == ["1", "Edit_File", "true"]
    assert _row_line(text, "ignored").endswith("the real one")
    assert "edit_file" not in _row_line(text, "ignored")
    assert _row_line(text, "ok-false").split()[3:6] == ["2", "write_file", "false"]
    assert _row_line(text, "ok-false").endswith("false wins")
    assert "true" not in _row_line(text, "ok-false")
    assert _row_line(text, "ok-bad").split()[3:6] == ["6", "kept-tool", "-"]
    assert _row_line(text, "ok-bad").endswith("missing ok")
    assert "true" not in _row_line(text, "ok-bad")
    assert "false" not in _row_line(text, "ok-bad")
    assert _row_line(text, "ok-true").split()[3:6] == ["3", "edit_file", "true"]
    assert _row_line(text, "ok-true").endswith("true wins")
    assert "True" not in _row_line(text, "ok-true")
    spaced = _row_line(text, "spaced").split()
    assert spaced[3:6] == ["1", "edit_file", "true"]
    assert _row_line(text, "spaced").endswith("line one line two 答案")
    assert _row_line(text, "long").split()[4] == "write_file"
    assert _row_line(text, "long").split()[5] == "true"
    assert _preview(_LONG) in _row_line(text, "long")
    assert _LONG not in text
    assert " ".join(_LONG.split()) not in text
    assert _row_line(text, "literal").split()[3:] == ["1", "-", "-", "null"]
    assert _row_line(text, "dir-traj").split()[3:] == ["0", "-", "-", "-"]
    assert _row_line(text, "spaces").endswith(_EMPTY)
    assert _row_line(text, "spaces").split()[3:6] == ["1", "list_dir", "false"]
    assert _stat_line(text, "with observation").endswith("12/16")
    assert _stat_line(text, "observations").endswith("30")
    assert _stat_line(text, "empty").endswith("4")
    assert _NOTE in text

    exit_code = main(["observations", str(run_dir), "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert _snapshot(run_dir) == before
    assert captured.out.endswith("\n")
    assert "\\u" not in captured.out
    assert "答案" in captured.out
    assert "编码" in captured.out
    payload = json.loads(captured.out)
    assert payload == collect_observations(load_summary(run_dir), run_dir)
    by_id = {row["task_id"]: row for row in payload["tasks"]}

    missing = by_id["missing"]
    assert missing["has_trajectory"] is False
    assert missing["has_observation"] is False
    assert missing["observations"] == 0
    assert missing["content"] is None
    assert missing["tool"] is None
    assert missing["ok"] is None
    assert missing["call_id"] is None
    assert missing["result"] == "PASS"
    assert missing["category"] == "coding"
    assert "step" not in missing

    empty_log = by_id["empty-log"]
    assert empty_log["has_trajectory"] is True
    assert empty_log["observations"] == 0
    assert empty_log["content"] is None
    assert empty_log["tool"] is None
    assert empty_log["ok"] is None
    assert empty_log["result"] == "FAIL"

    calls_only = by_id["calls-only"]
    assert calls_only["has_trajectory"] is True
    assert calls_only["has_observation"] is False
    assert calls_only["observations"] == 0
    assert calls_only["content"] is None
    assert calls_only["tool"] is None
    assert calls_only["ok"] is None
    assert calls_only["call_id"] is None

    multi = by_id["multi"]
    assert multi["observations"] == 3
    assert multi["has_observation"] is True
    assert multi["content"] == "second answer"
    assert multi["tool"] == "read_file"
    assert multi["ok"] is True
    assert multi["call_id"] == "call_3"
    assert multi["category"] == "tool-use"
    assert "step" not in multi

    later = by_id["later"]
    assert later["observations"] == 3
    assert later["has_observation"] is True
    assert later["content"] is None
    assert later["tool"] == "list_dir"
    assert later["ok"] is False
    assert later["call_id"] == "call_last"

    blank = by_id["blank"]
    assert blank["observations"] == 3
    assert blank["has_observation"] is True
    assert blank["content"] == ""
    assert blank["tool"] == "search"
    assert blank["ok"] is False
    assert blank["call_id"] == "call_blank"
    assert blank["result"] == "FAIL"
    assert blank["score"] == 0.0

    no_text = by_id["no-text"]
    assert no_text["observations"] == 5
    assert no_text["has_observation"] is True
    assert no_text["content"] is None
    assert no_text["tool"] is None
    assert no_text["ok"] is None
    assert no_text["call_id"] is None
    assert no_text["score"] == 0.5

    ignored = by_id["ignored"]
    assert ignored["observations"] == 1
    assert ignored["content"] == "the real one"
    assert ignored["tool"] == " Edit_File "
    assert ignored["ok"] is True
    assert ignored["call_id"] == " call_1 "

    ok_false = by_id["ok-false"]
    assert ok_false["observations"] == 2
    assert ok_false["content"] == "false wins"
    assert ok_false["tool"] == "write_file"
    assert ok_false["ok"] is False
    assert ok_false["call_id"] == "call_f"

    ok_bad = by_id["ok-bad"]
    assert ok_bad["observations"] == 6
    assert ok_bad["content"] == "missing ok"
    assert ok_bad["tool"] == "kept-tool"
    assert ok_bad["ok"] is None
    assert ok_bad["call_id"] == "kept-id"

    ok_true = by_id["ok-true"]
    assert ok_true["observations"] == 3
    assert ok_true["content"] == "true wins"
    assert ok_true["tool"] == "edit_file"
    assert ok_true["ok"] is True
    assert ok_true["call_id"] == "call_true"

    spaced = by_id["spaced"]
    assert spaced["category"] == "编码"
    assert spaced["content"] == _SPACED
    assert spaced["tool"] == "edit_file"
    assert spaced["ok"] is True
    assert spaced["call_id"] == "call_sp"
    assert spaced["observations"] == 1

    long_row = by_id["long"]
    assert long_row["content"] == _LONG
    assert long_row["tool"] == "write_file"
    assert long_row["ok"] is True
    assert long_row["call_id"] == "call_long"
    assert len(long_row["content"]) > _PREVIEW_LIMIT

    literal = by_id["literal"]
    assert literal["content"] == "null"
    assert literal["tool"] is None
    assert literal["ok"] is None
    assert literal["call_id"] is None

    directory = by_id["dir-traj"]
    assert directory["has_trajectory"] is False
    assert directory["observations"] == 0
    assert directory["content"] is None
    assert directory["tool"] is None
    assert directory["ok"] is None
    assert directory["call_id"] is None
    assert directory["category"] == ""
    assert directory["result"] == "FAIL"

    spaces = by_id["spaces"]
    assert spaces["content"] == _SPACES
    assert spaces["content"] != ""
    assert spaces["tool"] == "list_dir"
    assert spaces["ok"] is False
    assert spaces["call_id"] == "call_ws"
    assert spaces["observations"] == 1
    assert spaces["has_observation"] is True

    assert payload["totals"] == {
        "tasks_shown": 16,
        "tasks_with_observation": 12,
        "observations": 30,
        "empty": 4,
    }
    assert payload["note"] == _NOTE
    assert "api_key" not in captured.out.lower()
    assert "sk-test-secret" not in captured.out
    assert "from-summary" not in json.dumps(payload)
    assert "from-suite-yaml" not in json.dumps(payload)
    assert "only-on-disk.py" not in json.dumps(payload)
    assert "from-result" not in json.dumps(payload)
    assert "from tool_call" not in json.dumps(payload)
    _assert_text_matches_payload(text, payload)
    assert _snapshot(run_dir) == before

    exit_code = main(["observations", str(run_dir), "--task", "multi"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert _shown_ids(captured.out, _EDGE_ORDER) == ["multi"]
    assert "false wins" not in captured.out
    assert "second answer" in captured.out
    assert "call_3" not in captured.out
    assert _stat_line(captured.out, "with observation").endswith("1/1")
    assert _stat_line(captured.out, "observations").endswith("3")
    assert _stat_line(captured.out, "empty").endswith("1")

    exit_code = main(["observations", str(run_dir), "--task", "blank", "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    blank_payload = json.loads(captured.out)
    assert blank_payload["tasks"][0]["content"] == ""
    assert blank_payload["tasks"][0]["tool"] == "search"
    assert blank_payload["tasks"][0]["ok"] is False
    assert blank_payload["tasks"][0]["call_id"] == "call_blank"
    assert blank_payload["totals"] == {
        "tasks_shown": 1,
        "tasks_with_observation": 1,
        "observations": 3,
        "empty": 2,
    }
    assert "discarded" not in captured.out

    exit_code = main(["observations", str(run_dir), "--task", "later", "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    later_payload = json.loads(captured.out)
    assert later_payload["tasks"][0]["content"] is None
    assert later_payload["tasks"][0]["tool"] == "list_dir"
    assert later_payload["tasks"][0]["ok"] is False
    assert later_payload["tasks"][0]["call_id"] == "call_last"
    assert later_payload["tasks"][0]["observations"] == 3
    assert later_payload["totals"]["empty"] == 1
    assert "early text" not in captured.out

    exit_code = main(["observations", str(run_dir), "--task", "no-text"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert _row_line(captured.out, "no-text").split()[3:] == ["5", "-", "-", "-"]
    assert "dropped string" not in captured.out
    assert _stat_line(captured.out, "with observation").endswith("1/1")
    assert _stat_line(captured.out, "observations").endswith("5")
    assert _stat_line(captured.out, "empty").endswith("0")

    exit_code = main(["observations", str(run_dir), "--task", "calls-only", "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    calls_payload = json.loads(captured.out)
    assert calls_payload["tasks"][0]["has_trajectory"] is True
    assert calls_payload["tasks"][0]["observations"] == 0
    assert calls_payload["tasks"][0]["content"] is None
    assert calls_payload["tasks"][0]["tool"] is None
    assert FIX_SUM_OBSERVATION not in captured.out

    exit_code = main(["observations", str(run_dir), "--task", "missing"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "from-summary" not in captured.out
    assert "from-suite-yaml" not in captured.out
    assert "from-result" not in captured.out
    assert "only-on-disk.py" not in captured.out
    assert _stat_line(captured.out, "with observation").endswith("0/1")
    assert _stat_line(captured.out, "observations").endswith("0")

    exit_code = main(["observations", str(run_dir), "--task", "not-a-task"])
    captured = capsys.readouterr()
    assert exit_code == 2
    assert captured.out == ""
    assert "not-a-task" in captured.err
    with pytest.raises(UsageError):
        collect_observations(load_summary(run_dir), run_dir, task_id="not-a-task")
    assert _snapshot(run_dir) == before


def test_invalid_jsonl_raises_and_leaves_the_run(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    run_dir = tmp_path / "broken"
    task_dir = run_dir / "tasks" / "only"
    task_dir.mkdir(parents=True)
    (task_dir / "trajectory.jsonl").write_text(
        '{"kind": "observation", "content": "kept"}\n{not json\n',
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
        collect_observations(load_summary(run_dir), run_dir)
    exit_code = main(["observations", str(run_dir)])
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
        collect_observations(load_summary(array_dir), array_dir)
    exit_code = main(["observations", str(array_dir), "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 1
    assert captured.out == ""
    assert "expected a JSON object" in captured.err
    assert _snapshot(array_dir) == before_array


def test_unknown_run_and_usage_exit_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = main(["observations", "missing-run", "--root", str(tmp_path)])
    captured = capsys.readouterr()
    assert exit_code == 2
    assert captured.out == ""
    assert "run not found" in captured.err

    empty = tmp_path / "empty"
    empty.mkdir()
    exit_code = main(["observations", str(empty)])
    captured = capsys.readouterr()
    assert exit_code == 2
    assert captured.out == ""
    assert "run not found" in captured.err

    with pytest.raises(SystemExit) as exc:
        main(["observations"])
    assert exc.value.code == 2

    with pytest.raises(SystemExit) as exc:
        main(["observations", str(FIXTURES / "baseline"), "--format", "yaml"])
    assert exc.value.code == 2

    capsys.readouterr()
    with pytest.raises(SystemExit) as exc:
        main(["observations", "--help"])
    assert exc.value.code == 0
    help_text = capsys.readouterr().out
    assert "observation" in help_text
    assert "saved run" in help_text
    assert "JSONL" in help_text
    assert "not re-run" in help_text

    capsys.readouterr()
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    top = capsys.readouterr().out
    assert "observations" in top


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
    exit_code = main(["observations", str(run_dir)])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.out.startswith(
        "agent-eval-obs 0.1.0  run no-model  adapter=probe  model=probe\n"
    )
    assert _row_line(captured.out, "empty").split()[3:] == ["0", "-", "-", "-"]
    assert _stat_line(captured.out, "with observation").endswith("0/1")
    assert _stat_line(captured.out, "observations").endswith("0")
    exit_code = main(["observations", str(run_dir), "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    payload = json.loads(captured.out)
    assert payload["model"] == ""
    assert payload["adapter"] == "probe"
    assert payload["tasks"][0]["has_trajectory"] is False
    assert payload["tasks"][0]["content"] is None
    assert payload["tasks"][0]["tool"] is None
    assert payload["tasks"][0]["ok"] is None
    assert payload["tasks"][0]["call_id"] is None
    assert payload["totals"]["tasks_shown"] == 1
    assert payload["totals"]["tasks_with_observation"] == 0
    assert payload["totals"]["observations"] == 0


def _assert_text_matches_payload(text: str, payload: dict) -> None:
    assert text.startswith(
        f"agent-eval-obs {payload['version']}  run {payload['run_id']}  "
        f"adapter={payload['adapter']}  "
    )
    if payload["model"]:
        assert f"model={payload['model']}" in text.splitlines()[0]
    ids = [row["task_id"] for row in payload["tasks"]]
    assert _shown_ids(text, ids) == ids
    table = render_table(
        _COLUMNS,
        [
            [
                str(row["task_id"]),
                str(row["result"]),
                f"{float(row['score']):.2f}",
                str(row["observations"]),
                "-" if row["tool"] is None else str(row["tool"]),
                _ok_cell(row["ok"]),
                _preview(row["content"]),
            ]
            for row in payload["tasks"]
        ],
    )
    assert table in text
    totals = payload["totals"]
    assert _stat_line(text, "with observation").endswith(
        f"{totals['tasks_with_observation']}/{totals['tasks_shown']}"
    )
    assert _stat_line(text, "observations").endswith(str(totals["observations"]))
    assert _stat_line(text, "empty").endswith(str(totals["empty"]))
    assert payload["run_dir"] in _stat_line(text, "run dir")
    assert payload["note"] in text
    assert text.endswith("\n")


def _ok_cell(value: object) -> str:
    if value is True:
        return "true"
    if value is False:
        return "false"
    return "-"


def _preview(content: object) -> str:
    if not isinstance(content, str):
        return "-"
    collapsed = " ".join(content.split())
    if collapsed == "":
        return _EMPTY
    if len(collapsed) <= _PREVIEW_LIMIT:
        return collapsed
    return collapsed[: _PREVIEW_LIMIT - 3] + "..."


def _stat_line(text: str, label: str) -> str:
    for line in text.splitlines():
        if line.split("  ")[0] == label:
            return line
    raise AssertionError(label)


def _shown_ids(text: str, ids: list[str]) -> list[str]:
    wanted = set(ids)
    return [line.split("  ")[0] for line in text.splitlines() if line.split("  ")[0] in wanted]


def _row_line(text: str, task_id: str) -> str:
    for line in text.splitlines():
        if line.split("  ")[0] == task_id:
            return line
    raise AssertionError(task_id)


def _summary_tasks(run_dir: Path) -> list[dict]:
    payload = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    return list(payload["tasks"])


def _write_edge_run(run_dir: Path) -> Path:
    run_dir.mkdir(parents=True)
    summary = {
        "schema": 1,
        "run_id": "edges",
        "adapter": "probe",
        "model": "probe",
        "api_key": "sk-test-secret",
        "passed": 8,
        "total": 12,
        "mean_score": 0.5,
        "tasks": [
            {
                "task_id": "missing",
                "category": "coding",
                "passed": True,
                "score": 1,
                "final_answer": "from-summary",
                "prompt": "from-suite-yaml",
                "observation": "from-summary",
                "tool": "from-summary",
                "ok": True,
                "call_id": "from-summary",
                "content": "from-summary",
            },
            {
                "task_id": "empty-log",
                "category": "coding",
                "passed": False,
                "score": 0,
                "final_answer": "should-not-use",
                "observation": "should-not-use",
            },
            {"task_id": "calls-only", "category": "tool-use", "passed": False, "score": 0},
            {"task_id": "multi", "category": "tool-use", "passed": True, "score": 1},
            {"task_id": "later", "category": "coding", "passed": True, "score": 1},
            {"task_id": "blank", "category": "coding", "passed": False, "score": 0},
            {"task_id": "no-text", "category": "tool-use", "passed": False, "score": 0.5},
            {"task_id": "ignored", "category": "coding", "passed": True, "score": 1},
            {"task_id": "ok-false", "category": "coding", "passed": True, "score": 1},
            {"task_id": "ok-bad", "category": "coding", "passed": True, "score": 1},
            {"task_id": "ok-true", "category": "coding", "passed": True, "score": 1},
            {"task_id": "spaced", "category": "编码", "passed": True, "score": 1},
            {"task_id": "long", "category": "coding", "passed": True, "score": 1},
            {"task_id": "literal", "category": "coding", "passed": True, "score": 1},
            {
                "task_id": "dir-traj",
                "passed": False,
                "score": 0,
                "final_answer": "dir-summary",
                "observation": "dir-observation",
            },
            {"task_id": "spaces", "category": "coding", "passed": True, "score": 1},
        ],
    }
    (run_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    # Write later tasks first so summary order has to win over directory order.
    spaces = run_dir / "tasks" / "spaces"
    spaces.mkdir(parents=True)
    _write_jsonl(
        spaces / "trajectory.jsonl",
        [
            {
                "kind": "observation",
                "tool": "list_dir",
                "ok": False,
                "call_id": "call_ws",
                "content": _SPACES,
            }
        ],
    )
    literal = run_dir / "tasks" / "literal"
    literal.mkdir(parents=True)
    _write_jsonl(
        literal / "trajectory.jsonl",
        [{"kind": "observation", "content": "null"}],
    )
    long_dir = run_dir / "tasks" / "long"
    long_dir.mkdir(parents=True)
    _write_jsonl(
        long_dir / "trajectory.jsonl",
        [
            {
                "kind": "observation",
                "tool": "write_file",
                "ok": True,
                "call_id": "call_long",
                "content": _LONG,
            }
        ],
    )
    spaced = run_dir / "tasks" / "spaced"
    spaced.mkdir(parents=True)
    _write_jsonl(
        spaced / "trajectory.jsonl",
        [
            {
                "kind": "observation",
                "tool": "edit_file",
                "ok": True,
                "call_id": "call_sp",
                "content": _SPACED,
            }
        ],
    )
    ok_true = run_dir / "tasks" / "ok-true"
    ok_true.mkdir(parents=True)
    _write_jsonl(
        ok_true / "trajectory.jsonl",
        [
            {"kind": "observation", "ok": 1, "tool": "nope", "call_id": "no", "content": "int one"},
            {
                "kind": "observation",
                "ok": "true",
                "tool": "also-nope",
                "call_id": "nope",
                "content": "string true",
            },
            {
                "kind": "observation",
                "ok": True,
                "tool": "edit_file",
                "call_id": "call_true",
                "content": "true wins",
            },
        ],
    )
    ok_bad = run_dir / "tasks" / "ok-bad"
    ok_bad.mkdir(parents=True)
    _write_jsonl(
        ok_bad / "trajectory.jsonl",
        [
            {
                "kind": "observation",
                "ok": True,
                "tool": "edit_file",
                "call_id": "call_b",
                "content": "earlier bool",
            },
            {
                "kind": "observation",
                "ok": 1,
                "tool": "read_file",
                "call_id": "call_one",
                "content": "number one",
            },
            {
                "kind": "observation",
                "ok": 0,
                "tool": "list_dir",
                "call_id": "call_z",
                "content": "zero is not false",
            },
            {
                "kind": "observation",
                "ok": "true",
                "tool": "search",
                "call_id": "call_s",
                "content": "string true",
            },
            {
                "kind": "observation",
                "ok": "false",
                "tool": "write_file",
                "call_id": "call_sf",
                "content": "string false",
            },
            {
                "kind": "observation",
                "ok": None,
                "tool": "kept-tool",
                "call_id": "kept-id",
                "content": "missing ok",
            },
        ],
    )
    ok_false = run_dir / "tasks" / "ok-false"
    ok_false.mkdir(parents=True)
    _write_jsonl(
        ok_false / "trajectory.jsonl",
        [
            {
                "kind": "observation",
                "tool": "edit_file",
                "ok": True,
                "call_id": "call_t",
                "content": "earlier true",
            },
            {
                "kind": "observation",
                "tool": "write_file",
                "ok": False,
                "call_id": "call_f",
                "content": "false wins",
            },
        ],
    )
    ignored = run_dir / "tasks" / "ignored"
    ignored.mkdir(parents=True)
    _write_jsonl(
        ignored / "trajectory.jsonl",
        [
            {
                "kind": "observation",
                "tool": " Edit_File ",
                "ok": True,
                "call_id": " call_1 ",
                "content": "the real one",
            },
            {
                "kind": "Observation",
                "tool": "Admin",
                "ok": True,
                "call_id": "call_admin",
                "content": "wrong case",
            },
            {"kind": "observations", "tool": "edit_file", "ok": True, "content": "wrong name"},
            {"kind": "", "content": "empty kind"},
            {"kind": 0, "content": "number kind"},
            {"content": "missing kind"},
            {"kind": " observation", "content": "padded"},
            {"kind": "observation ", "content": "trailing"},
            {"kind": "OBSERVATION", "content": "upper"},
            {"kind": True, "content": "bool kind"},
            {"kind": None, "content": "null kind"},
            {
                "kind": "tool_call",
                "tool": "search",
                "ok": True,
                "call_id": "call_tool",
                "content": "from tool_call",
            },
            {"kind": "prompt", "content": "not an observation"},
            {"kind": "thought", "content": "not an observation"},
            {"kind": "final", "content": "not an observation"},
        ],
    )
    no_text = run_dir / "tasks" / "no-text"
    no_text.mkdir(parents=True)
    _write_jsonl(
        no_text / "trajectory.jsonl",
        [
            {
                "kind": "observation",
                "tool": "edit_file",
                "ok": True,
                "call_id": "call_1",
                "content": "dropped string",
            },
            {"kind": "observation", "tool": "write_file", "ok": False, "call_id": "call_2", "content": 0},
            {"kind": "observation", "tool": "list_dir", "ok": True, "call_id": "call_3", "content": False},
            {"kind": "observation", "tool": "search", "ok": False, "call_id": "call_4", "content": ["x"]},
            {"kind": "observation", "tool": True, "ok": "yes", "call_id": True, "content": None},
        ],
    )
    blank = run_dir / "tasks" / "blank"
    blank.mkdir(parents=True)
    _write_jsonl(
        blank / "trajectory.jsonl",
        [
            {
                "kind": "observation",
                "tool": "edit_file",
                "ok": True,
                "call_id": "old",
                "content": "discarded",
            },
            {"kind": "observation", "tool": "write_file", "ok": True, "call_id": "mid", "content": ""},
            {
                "kind": "observation",
                "tool": "search",
                "ok": False,
                "call_id": "call_blank",
                "content": "",
            },
        ],
    )
    later = run_dir / "tasks" / "later"
    later.mkdir(parents=True)
    _write_jsonl(
        later / "trajectory.jsonl",
        [
            {
                "kind": "observation",
                "tool": "edit_file",
                "ok": True,
                "call_id": "call_early",
                "content": "early text",
            },
            {
                "kind": "observation",
                "tool": "write_file",
                "ok": True,
                "call_id": "call_empty",
                "content": "",
            },
            {
                "kind": "observation",
                "tool": "list_dir",
                "ok": False,
                "call_id": "call_last",
                "content": {"text": "no"},
            },
        ],
    )
    multi = run_dir / "tasks" / "multi"
    multi.mkdir(parents=True)
    _write_jsonl(
        multi / "trajectory.jsonl",
        [
            {"kind": "thought", "content": "not an observation"},
            {
                "kind": "observation",
                "tool": "edit_file",
                "ok": True,
                "call_id": "call_1",
                "content": "first answer",
            },
            {
                "kind": "observation",
                "tool": "write_file",
                "ok": False,
                "call_id": "call_2",
                "content": "",
            },
            {
                "kind": "tool_call",
                "tool": "search",
                "ok": True,
                "call_id": "call_x",
                "arguments": {"path": "not-in-log.py"},
                "content": "from tool_call",
            },
            {
                "kind": "observation",
                "tool": "read_file",
                "ok": True,
                "call_id": "call_3",
                "step": 99,
                "content": "second answer",
            },
        ],
    )
    calls_only = run_dir / "tasks" / "calls-only"
    calls_only.mkdir(parents=True)
    _write_jsonl(
        calls_only / "trajectory.jsonl",
        [
            {
                "kind": "tool_call",
                "tool": "edit_file",
                "ok": True,
                "call_id": "call_only",
                "content": FIX_SUM_OBSERVATION,
                "arguments": {"path": "not-in-log.py"},
            },
            {"kind": "prompt", "role": "user", "content": "prompt-not-observation"},
            {"kind": "thought", "content": "not an observation"},
            {"kind": "final", "content": "final-not-observation"},
        ],
    )
    empty_log = run_dir / "tasks" / "empty-log"
    empty_log.mkdir(parents=True)
    (empty_log / "trajectory.jsonl").write_text("\n\n", encoding="utf-8")
    missing = run_dir / "tasks" / "missing"
    (missing / "workspace").mkdir(parents=True)
    (missing / "workspace" / "only-on-disk.py").write_text("not a trajectory\n", encoding="utf-8")
    (missing / "result.json").write_text(
        json.dumps(
            {
                "kind": "observation",
                "tool": "edit_file",
                "ok": True,
                "call_id": "from-result",
                "content": "from-result",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    directory = run_dir / "tasks" / "dir-traj"
    (directory / "trajectory.jsonl").mkdir(parents=True)
    (directory / "trajectory.jsonl" / "nested.txt").write_text("not a log\n", encoding="utf-8")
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
