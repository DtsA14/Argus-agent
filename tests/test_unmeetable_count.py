"""docs/reviews/SPEC_UNMEETABLE_COUNT_STOP.md: a failing validation that runs fewer tests than the contract's min_tests, over protected test files, ends the
run after the verdict of the first attempt (nothing the agent writes can add a test), and only then."""
import copy
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_attempt_usd as tau  # noqa: E402
from test_attempt_usd import counter  # noqa: E402,F401  (the fixture)

from codetask import status as st  # noqa: E402
from codetask.run import run_code_task, unmeetable_count  # noqa: E402
from models.fake import StrictScriptedChatModel  # noqa: E402

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the path jail needs openat; the VM runs these")

SC = {"writable": ["src/**"], "protected": ["tests/**"]}


def spec(id="db", args=None, min_tests=18, executable="python"):
    return {"id": id, "executable": executable, "args": args or ["-m", "pytest", "tests/test_db.py"], "timeout_s": 60, "min_tests": min_tests, "max_skipped": 0}


def verdict(id="db", status="fail", **ev):
    base = {"tests_run": 15, "errors": 0, "consistent": True, "collected": 15, "deselected": 0}
    base.update(ev)
    return {"criteria": [{"id": f"validation:{id}", "status": status, "evidence": base}]}


@pytest.fixture
def ws(tmp_path):
    w = tmp_path / "ws"
    (w / "tests" / "unit").mkdir(parents=True)
    (w / "src").mkdir()
    (w / "tests" / "test_db.py").write_text("def test_a():\n    pass\n")
    (w / "src" / "x.py").write_text("x = 1\n")
    (w / "tests" / "link.py").symlink_to(w / "src" / "x.py")
    return w


def stop(contract_validations, v, ws, repo_protected=(), scope=SC):
    return unmeetable_count({"scope": scope, "validation": contract_validations}, v, ws, repo_protected)


def test_a_count_below_min_tests_on_protected_files_is_unmeetable_and_says_which_validation(ws):
    why = stop([spec()], verdict(), ws)
    assert why.startswith("unmeetable_contract: validation db runs 15 tests but the contract requires at least 18")
    assert "redraft" in why


def test_a_node_id_on_a_protected_file_counts(ws):
    assert stop([spec(args=["-m", "pytest", "tests/test_db.py::test_a"])], verdict(), ws)


def test_vitest_paths_come_after_run(ws):
    (ws / "tests" / "a.test.js").write_text("")
    assert stop([spec(args=["run", "tests/a.test.js"], executable="vitest")], verdict(tests_run=2, collected=None), ws)
    assert not stop([spec(args=["run", "src/x.py"], executable="vitest")], verdict(tests_run=2), ws)        # not protected


def test_only_the_validation_that_cannot_be_met_is_named(ws):
    v = {"criteria": verdict("ok", status="fail", tests_run=40, collected=40)["criteria"] + verdict("db")["criteria"]}
    why = stop([spec("ok", min_tests=20), spec("db")], v, ws)
    assert "validation db runs" in why and "validation ok" not in why


@pytest.mark.parametrize("ev", [
    {"tests_run": 18}, {"tests_run": 30},                       # met, or more than met: the failure is something else
    {"tests_run": None}, {"tests_run": True}, {"tests_run": "15"}, {"tests_run": 15.0},
    {"errors": 1}, {"consistent": False}, {"consistent": None},
    {"deselected": 2, "collected": 17}, {"collected": 17}, {"collected": None},
])
def test_a_count_that_cannot_be_trusted_is_never_unmeetable(ws, ev):
    assert stop([spec()], verdict(**ev), ws) is None


def test_a_passing_validation_and_a_boolean_min_tests_are_never_unmeetable(ws):
    assert stop([spec()], verdict(status="pass"), ws) is None
    assert stop([spec(min_tests=True)], verdict(tests_run=0, collected=0), ws) is None
    assert stop([spec(min_tests="18")], verdict(), ws) is None


def test_unittest_is_never_unmeetable(ws):
    assert stop([spec(args=["-m", "unittest", "discover", "-s", "tests"])], verdict(), ws) is None
    assert stop([spec(args=["-c", "tests/test_db.py"])], verdict(), ws) is None         # not pytest, so no count to trust, whatever its paths are


@pytest.mark.parametrize("path", ["tests/unit", "tests/missing.py", "tests/link.py", "src/x.py", "tests"])
def test_a_path_that_is_not_a_protected_regular_file_is_never_unmeetable(ws, path):
    assert stop([spec(args=["-m", "pytest", path])], verdict(), ws) is None


def test_every_path_must_be_protected_and_the_repository_protection_counts(ws):
    assert stop([spec(args=["-m", "pytest", "tests/test_db.py", "src/x.py"])], verdict(), ws) is None
    (ws / "src" / "t.py").write_text("")
    assert stop([spec(args=["-m", "pytest", "src/t.py"])], verdict(), ws) is None
    assert stop([spec(args=["-m", "pytest", "src/t.py"])], verdict(), ws, repo_protected=["src/t.py"])


def test_a_command_without_any_path_is_never_unmeetable(ws):
    assert stop([spec(args=["-m", "pytest"])], verdict(), ws) is None


def test_a_missing_criterion_or_validation_is_ignored(ws):
    assert stop([spec()], {"criteria": []}, ws) is None
    assert stop([], verdict(), ws) is None
    assert stop([spec()], {}, ws) is None


# ---- through a whole run: the first verdict ends it -----------------------------------------------------------------------

def config():
    c = tau.cfg(small={"attempt_tokens": 400000, "attempt_usd": 0.45, "max_input_tokens": 100000, "max_output_tokens": 1024})
    c["roles"]["coder"]["model"] = "fake:scripted"
    c["code_task"]["context_notice_at"] = None
    return c


def pytest_contract(min_tests):
    c = tau.contract("small")
    c["validation"] = copy.deepcopy(c["validation"])
    c["validation"][0] = {**c["validation"][0], "args": ["-m", "pytest", "tests/test_calc.py"], "min_tests": min_tests}
    return c


def fake_validate(spec_, workspace, sandbox_cfg, log=None):
    if spec_["id"] != "unit":
        return {"id": f"validation:{spec_['id']}", "layer": "C", "status": "pass", "reason": "", "evidence": {"must_pass": {}, "tests_run": 7}}
    return {"id": "validation:unit", "layer": "C", "status": "fail", "reason": "x",
            "evidence": {"must_pass": {}, "tests_run": 7, "collected": 7, "deselected": 0, "errors": 0, "consistent": True, "failures": 1, "output_tail": ""}}


def go(tmp_path, contract, script):
    path = tmp_path / "contract.json"
    path.write_text(json.dumps(contract), encoding="utf-8")
    model = StrictScriptedChatModel(script=list(script))
    r = run_code_task(contract_path=path, run_id="t", runs_dir=tmp_path / "runs", cfg=config(), models={"coder": model},
                      validate=fake_validate, preflight=lambda: (True, "ok"))
    return r, model, tmp_path / "runs" / "t"


def test_a_run_whose_contract_cannot_be_met_ends_after_the_first_attempt(tmp_path, counter):
    r, model, d = go(tmp_path, pytest_contract(9), [tau.WRITE, tau.FINISH])
    assert r["status"] == st.FAILED_ACCEPTANCE and r["stop_reason"].startswith("unmeetable_contract: validation unit runs 7 tests")
    assert len(tau.ends(d)) == 1 and len(model.calls) == 2                       # one attempt, not max_iterations
    assert (d / "verdict_0.json").exists()


def test_a_run_that_fails_for_another_reason_goes_on(tmp_path, counter):
    r, model, d = go(tmp_path, pytest_contract(7), [tau.WRITE, tau.FINISH, tau.FINISH, tau.FINISH, tau.FINISH])
    assert not str(r["stop_reason"]).startswith("unmeetable_contract") and len(tau.ends(d)) >= 2
