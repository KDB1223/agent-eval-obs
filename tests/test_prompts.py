"""Recorded prompts over a saved run. The agent is not re-run."""

import json
from pathlib import Path

import pytest

from aeo.cli import main
from aeo.errors import RunError, UsageError
from aeo.prompts import collect_prompts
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
FIX_SUM_PROMPT = "Change add() so it returns a sum."
_SUITE_PROMPT = "math_utils.py implements add() with subtraction."
_NOTE = "Computed from the JSONL log. The agent was not re-run."
_COLUMNS = ["task", "result", "score", "prompts", "role", "prompt"]
_PREVIEW_LIMIT = 72
_EMPTY = "(empty)"
_ROW_KEYS = {
    "task_id",
    "category",
    "result",
    "passed",
    "score",
    "prompts",
    "has_prompt",
    "has_trajectory",
    "content",
    "role",
}
_EDGE_ORDER = [
    "missing",
    "empty-log",
    "multi",
    "later",
    "blank",
    "no-text",
    "ignored",
    "bad-role",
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

    exit_code = main(["prompts", str(baseline)])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.err == ""
    text = captured.out
    assert text.startswith("agent-eval-obs 0.1.0  run baseline  adapter=fixture  model=fixture\n")
    assert text.endswith("\n")
    assert _shown_ids(text, BASELINE_TASKS) == BASELINE_TASKS
    fix = _row_line(text, "fix-sum").split()
    assert fix[1:5] == ["PASS", "1.00", "1", "user"]
    assert _row_line(text, "fix-sum").endswith(FIX_SUM_PROMPT)
    assert _SUITE_PROMPT not in text
    assert "Keep the function signature" not in text
    for task_id in BASELINE_TASKS:
        if task_id == "fix-sum":
            continue
        cells = _row_line(text, task_id).split()
        assert cells[3:] == ["0", "-", "-"]
        assert FIX_SUM_PROMPT not in _row_line(text, task_id)
    assert _stat_line(text, "with prompt").endswith("1/8")
    assert _stat_line(text, "prompts").endswith("1")
    assert _stat_line(text, "empty").endswith("0")
    assert str(baseline) in text
    assert _NOTE in text

    exit_code = main(["prompts", str(baseline), "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.out.endswith("\n")
    assert captured.out.startswith("{\n")
    payload = json.loads(captured.out)
    assert payload == collect_prompts(load_summary(baseline), baseline)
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
            assert row["prompts"] == 1
            assert row["has_prompt"] is True
            assert row["has_trajectory"] is True
            assert row["content"] == FIX_SUM_PROMPT
            assert row["role"] == "user"
        else:
            assert row["prompts"] == 0
            assert row["has_prompt"] is False
            assert row["has_trajectory"] is False
            assert row["content"] is None
            assert row["role"] is None
    assert payload["totals"] == {
        "tasks_shown": 8,
        "tasks_with_prompt": 1,
        "prompts": 1,
        "empty": 0,
    }
    assert "api_key" not in captured.out.lower()
    _assert_text_matches_payload(text, payload)

    exit_code = main(["prompts", "baseline", "--root", str(FIXTURES), "--task", "fix-sum"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert _shown_ids(captured.out, BASELINE_TASKS) == ["fix-sum"]
    assert "fizzbuzz" not in captured.out
    assert FIX_SUM_PROMPT in captured.out
    assert _stat_line(captured.out, "with prompt").endswith("1/1")
    assert _stat_line(captured.out, "prompts").endswith("1")
    assert _stat_line(captured.out, "empty").endswith("0")
    assert _NOTE in captured.out

    exit_code = main(["prompts", str(baseline), "--task", "fix-sum", "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    filtered = json.loads(captured.out)
    assert [row["task_id"] for row in filtered["tasks"]] == ["fix-sum"]
    assert filtered["tasks"][0]["content"] == FIX_SUM_PROMPT
    assert filtered["tasks"][0]["role"] == "user"
    assert filtered["totals"] == {
        "tasks_shown": 1,
        "tasks_with_prompt": 1,
        "prompts": 1,
        "empty": 0,
    }

    exit_code = main(["prompts", str(baseline), "--task", "fizzbuzz"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert _shown_ids(captured.out, BASELINE_TASKS) == ["fizzbuzz"]
    assert _row_line(captured.out, "fizzbuzz").split()[1:] == ["FAIL", "0.50", "0", "-", "-"]
    assert FIX_SUM_PROMPT not in captured.out
    assert "fix-sum" not in captured.out
    assert _stat_line(captured.out, "with prompt").endswith("0/1")
    assert _stat_line(captured.out, "prompts").endswith("0")
    assert _stat_line(captured.out, "empty").endswith("0")
    assert _NOTE in captured.out

    exit_code = main(["prompts", str(baseline), "--task", "fizzbuzz", "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    fizz = json.loads(captured.out)
    assert fizz["tasks"][0]["task_id"] == "fizzbuzz"
    assert fizz["tasks"][0]["has_trajectory"] is False
    assert fizz["tasks"][0]["has_prompt"] is False
    assert fizz["tasks"][0]["prompts"] == 0
    assert fizz["tasks"][0]["content"] is None
    assert fizz["tasks"][0]["role"] is None
    assert fizz["tasks"][0]["result"] == "FAIL"
    assert fizz["tasks"][0]["score"] == 0.5
    assert fizz["totals"] == {
        "tasks_shown": 1,
        "tasks_with_prompt": 0,
        "prompts": 0,
        "empty": 0,
    }

    exit_code = main(["prompts", str(baseline), "--task", "not-a-task"])
    captured = capsys.readouterr()
    assert exit_code == 2
    assert captured.out == ""
    assert "not-a-task" in captured.err
    with pytest.raises(UsageError):
        collect_prompts(load_summary(baseline), baseline, task_id="not-a-task")

    exit_code = main(["prompts", str(candidate)])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.err == ""
    body = captured.out
    candidate_ids = [task["task_id"] for task in _summary_tasks(candidate)]
    assert body.startswith("agent-eval-obs 0.1.0  run candidate  adapter=fixture  model=fixture\n")
    assert _shown_ids(body, candidate_ids) == candidate_ids
    assert len(candidate_ids) == 8
    assert FIX_SUM_PROMPT not in body
    for task_id in candidate_ids:
        cells = _row_line(body, task_id).split()
        assert cells[3:] == ["0", "-", "-"]
    assert "FAIL" in _row_line(body, "edit-json")
    assert "0.00" in _row_line(body, "edit-json")
    assert "PASS" in _row_line(body, "fizzbuzz")
    assert _stat_line(body, "with prompt").endswith("0/8")
    assert _stat_line(body, "prompts").endswith("0")
    assert _stat_line(body, "empty").endswith("0")
    assert _NOTE in body

    exit_code = main(["prompts", str(candidate), "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    candidate_payload = json.loads(captured.out)
    assert candidate_payload == collect_prompts(load_summary(candidate), candidate)
    assert candidate_payload["run_id"] == "candidate"
    assert [row["task_id"] for row in candidate_payload["tasks"]] == candidate_ids
    assert all(row["prompts"] == 0 for row in candidate_payload["tasks"])
    assert all(row["has_prompt"] is False for row in candidate_payload["tasks"])
    assert all(row["has_trajectory"] is False for row in candidate_payload["tasks"])
    assert all(row["content"] is None for row in candidate_payload["tasks"])
    assert all(row["role"] is None for row in candidate_payload["tasks"])
    assert candidate_payload["totals"] == {
        "tasks_shown": 8,
        "tasks_with_prompt": 0,
        "prompts": 0,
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
    assert fizz_row["role"] is None
    assert "api_key" not in captured.out.lower()
    _assert_text_matches_payload(body, candidate_payload)

    exit_code = main(["prompts", str(candidate), "--task", "fix-sum", "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    one = json.loads(captured.out)
    assert one["tasks"][0]["task_id"] == "fix-sum"
    assert one["tasks"][0]["prompts"] == 0
    assert one["tasks"][0]["content"] is None
    assert one["tasks"][0]["role"] is None
    assert one["totals"]["tasks_shown"] == 1
    assert one["totals"]["tasks_with_prompt"] == 0

    assert {"baseline": _snapshot(baseline), "candidate": _snapshot(candidate)} == before


def test_prompt_rules_do_not_rewrite_the_run(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    run_dir = _write_edge_run(tmp_path / "edges")
    before = _snapshot(run_dir)

    exit_code = main(["prompts", str(run_dir)])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.err == ""
    text = captured.out
    assert text.startswith("agent-eval-obs 0.1.0  run edges  adapter=probe  model=probe\n")
    assert _shown_ids(text, _EDGE_ORDER) == _EDGE_ORDER
    assert "step" not in text
    assert "99" not in text
    assert "from-summary" not in text
    assert "from-suite-yaml" not in text
    assert "should-not-use" not in text
    assert "dir-summary" not in text
    assert "dir-prompt" not in text
    assert "from-result" not in text
    assert "only-on-disk.py" not in text
    assert "not-in-log.py" not in text
    assert "first answer" not in text
    assert "discarded" not in text
    assert "wrong case" not in text
    assert "wrong name" not in text
    assert "Admin" not in text
    assert "earlier with role" not in text
    assert "number role" not in text
    assert "bool is not a role" not in text
    assert "not a prompt" not in text
    assert "early" not in text
    assert "second answer" in text
    assert "kept answer" in text
    assert "the real one" in text
    assert "empty role wins" in text
    assert "line one line two 答案" in text
    assert "\\u" not in text
    assert _row_line(text, "missing").split()[1:] == ["PASS", "1.00", "0", "-", "-"]
    assert _row_line(text, "empty-log").split()[3:] == ["0", "-", "-"]
    assert _row_line(text, "multi").split()[1:5] == ["PASS", "1.00", "3", "assistant"]
    assert _row_line(text, "multi").endswith("second answer")
    assert "user" not in _row_line(text, "multi")
    assert _row_line(text, "later").split()[3:5] == ["5", "assistant"]
    assert _row_line(text, "later").endswith("kept answer")
    assert "user" not in _row_line(text, "later")
    assert "system" not in _row_line(text, "later")
    blank = _row_line(text, "blank").split()
    assert blank[1:5] == ["FAIL", "0.00", "3", "system"]
    assert blank[-1] == _EMPTY
    assert _row_line(text, "no-text").split()[3:] == ["5", "-", "-"]
    assert "user" not in _row_line(text, "no-text")
    assert _row_line(text, "ignored").split()[3:5] == ["1", "User"]
    assert _row_line(text, "ignored").endswith("the real one")
    bad = _row_line(text, "bad-role").split()
    assert bad[3:] == ["4", "-", "empty", "role", "wins"]
    assert "user" not in _row_line(text, "bad-role")
    assert "True" not in _row_line(text, "bad-role")
    assert "2" not in _row_line(text, "bad-role")
    spaced = _row_line(text, "spaced").split()
    assert spaced[3:5] == ["1", "User"]
    assert "user" not in _row_line(text, "spaced")
    assert _row_line(text, "spaced").endswith("line one line two 答案")
    assert _row_line(text, "long").split()[4] == "user"
    assert _preview(_LONG) in _row_line(text, "long")
    assert _LONG not in text
    assert " ".join(_LONG.split()) not in text
    assert _row_line(text, "literal").split()[3:] == ["1", "-", "null"]
    assert "user" not in _row_line(text, "literal")
    assert _row_line(text, "dir-traj").split()[3:] == ["0", "-", "-"]
    assert _row_line(text, "spaces").endswith(_EMPTY)
    assert _row_line(text, "spaces").split()[3:5] == ["1", "system"]
    assert _stat_line(text, "with prompt").endswith("10/13")
    assert _stat_line(text, "prompts").endswith("25")
    assert _stat_line(text, "empty").endswith("3")
    assert _NOTE in text

    exit_code = main(["prompts", str(run_dir), "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert _snapshot(run_dir) == before
    assert captured.out.endswith("\n")
    assert "\\u" not in captured.out
    assert "答案" in captured.out
    assert "编码" in captured.out
    payload = json.loads(captured.out)
    assert payload == collect_prompts(load_summary(run_dir), run_dir)
    by_id = {row["task_id"]: row for row in payload["tasks"]}

    missing = by_id["missing"]
    assert missing["has_trajectory"] is False
    assert missing["has_prompt"] is False
    assert missing["prompts"] == 0
    assert missing["content"] is None
    assert missing["role"] is None
    assert missing["result"] == "PASS"
    assert missing["category"] == "coding"
    assert "step" not in missing

    empty_log = by_id["empty-log"]
    assert empty_log["has_trajectory"] is True
    assert empty_log["prompts"] == 0
    assert empty_log["content"] is None
    assert empty_log["role"] is None
    assert empty_log["result"] == "FAIL"

    multi = by_id["multi"]
    assert multi["prompts"] == 3
    assert multi["has_prompt"] is True
    assert multi["content"] == "second answer"
    assert multi["role"] == "assistant"
    assert multi["category"] == "tool-use"
    assert "step" not in multi

    later = by_id["later"]
    assert later["prompts"] == 5
    assert later["content"] == "kept answer"
    assert later["role"] == "assistant"

    blank = by_id["blank"]
    assert blank["prompts"] == 3
    assert blank["has_prompt"] is True
    assert blank["content"] == ""
    assert blank["role"] == "system"
    assert blank["result"] == "FAIL"
    assert blank["score"] == 0.0

    no_text = by_id["no-text"]
    assert no_text["prompts"] == 5
    assert no_text["has_prompt"] is True
    assert no_text["content"] is None
    assert no_text["role"] is None
    assert no_text["score"] == 0.5

    ignored = by_id["ignored"]
    assert ignored["prompts"] == 1
    assert ignored["content"] == "the real one"
    assert ignored["role"] == " User "

    bad_role = by_id["bad-role"]
    assert bad_role["prompts"] == 4
    assert bad_role["content"] == "empty role wins"
    assert bad_role["role"] is None

    spaced = by_id["spaced"]
    assert spaced["category"] == "编码"
    assert spaced["content"] == _SPACED
    assert spaced["role"] == "User"
    assert spaced["prompts"] == 1

    long_row = by_id["long"]
    assert long_row["content"] == _LONG
    assert long_row["role"] == "user"
    assert len(long_row["content"]) > _PREVIEW_LIMIT

    literal = by_id["literal"]
    assert literal["content"] == "null"
    assert literal["role"] is None

    directory = by_id["dir-traj"]
    assert directory["has_trajectory"] is False
    assert directory["prompts"] == 0
    assert directory["content"] is None
    assert directory["role"] is None
    assert directory["category"] == ""
    assert directory["result"] == "FAIL"

    spaces = by_id["spaces"]
    assert spaces["content"] == _SPACES
    assert spaces["content"] != ""
    assert spaces["role"] == "system"
    assert spaces["prompts"] == 1
    assert spaces["has_prompt"] is True

    assert payload["totals"] == {
        "tasks_shown": 13,
        "tasks_with_prompt": 10,
        "prompts": 25,
        "empty": 3,
    }
    assert payload["note"] == _NOTE
    assert "api_key" not in captured.out.lower()
    assert "sk-test-secret" not in captured.out
    assert "from-summary" not in json.dumps(payload)
    assert "from-suite-yaml" not in json.dumps(payload)
    assert "only-on-disk.py" not in json.dumps(payload)
    assert "from-result" not in json.dumps(payload)
    _assert_text_matches_payload(text, payload)
    assert _snapshot(run_dir) == before

    exit_code = main(["prompts", str(run_dir), "--task", "multi"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert _shown_ids(captured.out, _EDGE_ORDER) == ["multi"]
    assert "kept answer" not in captured.out
    assert "second answer" in captured.out
    assert _stat_line(captured.out, "with prompt").endswith("1/1")
    assert _stat_line(captured.out, "prompts").endswith("3")
    assert _stat_line(captured.out, "empty").endswith("1")

    exit_code = main(["prompts", str(run_dir), "--task", "blank", "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    blank_payload = json.loads(captured.out)
    assert blank_payload["tasks"][0]["content"] == ""
    assert blank_payload["tasks"][0]["role"] == "system"
    assert blank_payload["totals"] == {
        "tasks_shown": 1,
        "tasks_with_prompt": 1,
        "prompts": 3,
        "empty": 2,
    }
    assert "discarded" not in captured.out

    exit_code = main(["prompts", str(run_dir), "--task", "no-text"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert _row_line(captured.out, "no-text").split()[3:] == ["5", "-", "-"]
    assert _stat_line(captured.out, "with prompt").endswith("1/1")
    assert _stat_line(captured.out, "prompts").endswith("5")
    assert _stat_line(captured.out, "empty").endswith("0")

    exit_code = main(["prompts", str(run_dir), "--task", "missing"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "from-summary" not in captured.out
    assert "from-suite-yaml" not in captured.out
    assert "only-on-disk.py" not in captured.out
    assert _stat_line(captured.out, "with prompt").endswith("0/1")
    assert _stat_line(captured.out, "prompts").endswith("0")

    exit_code = main(["prompts", str(run_dir), "--task", "not-a-task"])
    captured = capsys.readouterr()
    assert exit_code == 2
    assert captured.out == ""
    assert "not-a-task" in captured.err
    with pytest.raises(UsageError):
        collect_prompts(load_summary(run_dir), run_dir, task_id="not-a-task")
    assert _snapshot(run_dir) == before


def test_invalid_jsonl_raises_and_leaves_the_run(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    run_dir = tmp_path / "broken"
    task_dir = run_dir / "tasks" / "only"
    task_dir.mkdir(parents=True)
    (task_dir / "trajectory.jsonl").write_text(
        '{"kind": "prompt", "content": "kept"}\n{not json\n',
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
        collect_prompts(load_summary(run_dir), run_dir)
    exit_code = main(["prompts", str(run_dir)])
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
        collect_prompts(load_summary(array_dir), array_dir)
    exit_code = main(["prompts", str(array_dir), "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 1
    assert captured.out == ""
    assert "expected a JSON object" in captured.err
    assert _snapshot(array_dir) == before_array


def test_unknown_run_and_usage_exit_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = main(["prompts", "missing-run", "--root", str(tmp_path)])
    captured = capsys.readouterr()
    assert exit_code == 2
    assert captured.out == ""
    assert "run not found" in captured.err

    empty = tmp_path / "empty"
    empty.mkdir()
    exit_code = main(["prompts", str(empty)])
    captured = capsys.readouterr()
    assert exit_code == 2
    assert captured.out == ""
    assert "run not found" in captured.err

    with pytest.raises(SystemExit) as exc:
        main(["prompts"])
    assert exc.value.code == 2

    with pytest.raises(SystemExit) as exc:
        main(["prompts", str(FIXTURES / "baseline"), "--format", "yaml"])
    assert exc.value.code == 2

    capsys.readouterr()
    with pytest.raises(SystemExit) as exc:
        main(["prompts", "--help"])
    assert exc.value.code == 0
    help_text = capsys.readouterr().out
    assert "prompt" in help_text
    assert "saved run" in help_text
    assert "JSONL" in help_text
    assert "not re-run" in help_text

    capsys.readouterr()
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    top = capsys.readouterr().out
    assert "prompts" in top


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
    exit_code = main(["prompts", str(run_dir)])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.out.startswith(
        "agent-eval-obs 0.1.0  run no-model  adapter=probe  model=probe\n"
    )
    assert _row_line(captured.out, "empty").split()[3:] == ["0", "-", "-"]
    assert _stat_line(captured.out, "with prompt").endswith("0/1")
    assert _stat_line(captured.out, "prompts").endswith("0")
    exit_code = main(["prompts", str(run_dir), "--format", "json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    payload = json.loads(captured.out)
    assert payload["model"] == ""
    assert payload["adapter"] == "probe"
    assert payload["tasks"][0]["has_trajectory"] is False
    assert payload["tasks"][0]["content"] is None
    assert payload["tasks"][0]["role"] is None
    assert payload["totals"]["tasks_shown"] == 1
    assert payload["totals"]["tasks_with_prompt"] == 0
    assert payload["totals"]["prompts"] == 0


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
                str(row["prompts"]),
                "-" if row["role"] is None else str(row["role"]),
                _preview(row["content"]),
            ]
            for row in payload["tasks"]
        ],
    )
    assert table in text
    totals = payload["totals"]
    assert _stat_line(text, "with prompt").endswith(
        f"{totals['tasks_with_prompt']}/{totals['tasks_shown']}"
    )
    assert _stat_line(text, "prompts").endswith(str(totals["prompts"]))
    assert _stat_line(text, "empty").endswith(str(totals["empty"]))
    assert payload["run_dir"] in _stat_line(text, "run dir")
    assert payload["note"] in text
    assert text.endswith("\n")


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
            },
            {
                "task_id": "empty-log",
                "category": "coding",
                "passed": False,
                "score": 0,
                "final_answer": "should-not-use",
                "prompt": "should-not-use",
            },
            {"task_id": "multi", "category": "tool-use", "passed": True, "score": 1},
            {"task_id": "later", "category": "coding", "passed": True, "score": 1},
            {"task_id": "blank", "category": "coding", "passed": False, "score": 0},
            {"task_id": "no-text", "category": "tool-use", "passed": False, "score": 0.5},
            {"task_id": "ignored", "category": "coding", "passed": True, "score": 1},
            {"task_id": "bad-role", "category": "coding", "passed": True, "score": 1},
            {"task_id": "spaced", "category": "编码", "passed": True, "score": 1},
            {"task_id": "long", "category": "coding", "passed": True, "score": 1},
            {"task_id": "literal", "category": "coding", "passed": True, "score": 1},
            {
                "task_id": "dir-traj",
                "passed": False,
                "score": 0,
                "final_answer": "dir-summary",
                "prompt": "dir-prompt",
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
        [{"kind": "prompt", "role": "system", "content": _SPACES}],
    )
    literal = run_dir / "tasks" / "literal"
    literal.mkdir(parents=True)
    _write_jsonl(
        literal / "trajectory.jsonl",
        [{"kind": "prompt", "content": "null"}],
    )
    long_dir = run_dir / "tasks" / "long"
    long_dir.mkdir(parents=True)
    _write_jsonl(
        long_dir / "trajectory.jsonl",
        [{"kind": "prompt", "role": "user", "content": _LONG}],
    )
    spaced = run_dir / "tasks" / "spaced"
    spaced.mkdir(parents=True)
    _write_jsonl(
        spaced / "trajectory.jsonl",
        [{"kind": "prompt", "role": "User", "content": _SPACED}],
    )
    bad_role = run_dir / "tasks" / "bad-role"
    bad_role.mkdir(parents=True)
    _write_jsonl(
        bad_role / "trajectory.jsonl",
        [
            {"kind": "prompt", "role": "user", "content": "earlier with role"},
            {"kind": "prompt", "role": 2, "content": "number role"},
            {"kind": "prompt", "role": True, "content": "bool is not a role"},
            {"kind": "prompt", "role": "", "content": "empty role wins"},
        ],
    )
    ignored = run_dir / "tasks" / "ignored"
    ignored.mkdir(parents=True)
    _write_jsonl(
        ignored / "trajectory.jsonl",
        [
            {"kind": "prompt", "role": " User ", "content": "the real one"},
            {"kind": "Prompt", "role": "Admin", "content": "wrong case"},
            {"kind": "prompts", "role": "user", "content": "wrong name"},
            {"kind": "", "content": "empty kind"},
            {"kind": 0, "content": "number kind"},
            {"content": "missing kind"},
            {"kind": " prompt", "content": "padded"},
            {"kind": "prompt ", "content": "trailing"},
            {"kind": "PROMPT", "content": "upper"},
            {"kind": True, "content": "bool kind"},
            {"kind": None, "content": "null kind"},
            {"kind": "prompts", "content": "plural"},
        ],
    )
    no_text = run_dir / "tasks" / "no-text"
    no_text.mkdir(parents=True)
    _write_jsonl(
        no_text / "trajectory.jsonl",
        [
            {"kind": "prompt", "role": "user"},
            {"kind": "prompt", "role": "user", "content": 0},
            {"kind": "prompt", "role": "assistant", "content": False},
            {"kind": "prompt", "role": "system", "content": ["x"]},
            {"kind": "prompt", "role": "user", "content": None},
        ],
    )
    blank = run_dir / "tasks" / "blank"
    blank.mkdir(parents=True)
    _write_jsonl(
        blank / "trajectory.jsonl",
        [
            {"kind": "prompt", "role": "user", "content": "discarded"},
            {"kind": "prompt", "content": ""},
            {"kind": "prompt", "role": "system", "content": ""},
        ],
    )
    later = run_dir / "tasks" / "later"
    later.mkdir(parents=True)
    _write_jsonl(
        later / "trajectory.jsonl",
        [
            {"kind": "prompt", "role": "user", "content": "early"},
            {"kind": "prompt", "role": "assistant", "content": "kept answer"},
            {"kind": "prompt", "role": "system", "content": {"text": "no"}},
            {"kind": "prompt", "role": "tool", "content": None},
            {"kind": "prompt", "role": "user"},
        ],
    )
    multi = run_dir / "tasks" / "multi"
    multi.mkdir(parents=True)
    _write_jsonl(
        multi / "trajectory.jsonl",
        [
            {"kind": "thought", "content": "not a prompt"},
            {"kind": "prompt", "role": "user", "content": "first answer"},
            {"kind": "prompt", "role": "system", "content": ""},
            {"kind": "tool_call", "tool": "edit_file", "arguments": {"path": "not-in-log.py"}},
            {"kind": "prompt", "role": "assistant", "step": 99, "content": "second answer"},
        ],
    )
    empty_log = run_dir / "tasks" / "empty-log"
    empty_log.mkdir(parents=True)
    (empty_log / "trajectory.jsonl").write_text("\n\n", encoding="utf-8")
    missing = run_dir / "tasks" / "missing"
    (missing / "workspace").mkdir(parents=True)
    (missing / "workspace" / "only-on-disk.py").write_text("not a trajectory\n", encoding="utf-8")
    (missing / "result.json").write_text(
        json.dumps({"kind": "prompt", "role": "user", "content": "from-result"}) + "\n",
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
