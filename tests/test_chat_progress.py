"""F50: the live progress line of a running step, from the harness's own files: counts by event name, the last tool by its fixed name, the seconds since the stage started; never a model's
words, a file name or a tool target; files read through descriptors, never a link; nothing written. Real files in a temporary jobs directory."""
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_chat_actions as t  # noqa: E402
import test_chat_manager as m  # noqa: E402
import test_chat_steps as st  # noqa: E402
import test_chat_t4b as t4  # noqa: E402
from router import chat_progress as cp  # noqa: E402

RUN_D, RUN_A = "jprog-d1", "jprog-a1"


@pytest.fixture
def svc(tmp_path):
    s = t.Service(tmp_path, cfg=m.config())
    m.make_session(s.jobs, conversation=[st.p2.HUMAN, st.p2.turn_of(route="issue", repo="argus-viewer", text="x" * 30)])
    yield s
    s.stop()


def ev(**kw):
    return json.dumps({"ts": 1.0, **kw})


def write_events(svc, job, run, lines):
    d = svc.jobs / job / "runs" / run
    d.mkdir(parents=True, exist_ok=True)
    (d / "events.jsonl").write_text("\n".join(lines) + "\n")


def running(svc, job, state, kind, run, started_ago=130):
    p = svc.jobs / job / "job.json"
    d = json.loads(p.read_text())
    d["state"] = state
    d["stages"] = {"d1" if kind == "draft" else "a1": {"kind": kind, "run_id": run, "started_at": t.iso(t.NOW - started_ago)}}
    p.write_text(json.dumps(d))
    return d


def prog(svc, job, state, d):
    return cp.Progress(svc.actions).code(job, d, state)


def code_job(svc, state, kind, run, lines, started_ago=130):
    st.handoff(svc, st.ISS, st.CODE)
    d = running(svc, st.CODE, state, kind, run, started_ago)
    write_events(svc, st.CODE, run, lines)
    return d


def test_the_drafters_line_counts_files_and_model_calls_and_says_how_long(svc):
    d = code_job(svc, "DRAFTING", "draft", RUN_D, [ev(event="tool_call", tool="read_file")] * 3 + [ev(event="tool_call", tool="search_files")] + [ev(event="llm_call")] * 2 + [ev(event="step_committed")])
    assert prog(svc, st.CODE, "DRAFTING", d) == {"line": "Writing the tests and the plan. 2 min 10 s so far: looked at 4 files, 2 model calls."}


def test_the_agents_line_counts_edits_and_test_runs_and_names_what_it_does_now(svc):
    lines = [ev(event="tool_call", tool="read_file"), ev(event="tool_call", tool="edit_file"), ev(event="tool_call", tool="edit_file"), ev(event="tool_call", tool="run_validation"), ev(event="llm_call")]
    d = code_job(svc, "AGENT_RUNNING", "agent", RUN_A, lines, started_ago=45)
    assert prog(svc, st.CODE, "AGENT_RUNNING", d) == {"line": "Writing the code (running the tests). 45 s so far: 2 edits, tests run 1 times, 1 model calls."}
    write_events(svc, st.CODE, RUN_A, lines + [ev(event="tool_call", tool="edit_file")])
    assert "(editing the code)" in prog(svc, st.CODE, "AGENT_RUNNING", d)["line"]
    write_events(svc, st.CODE, RUN_A, lines + [ev(event="tool_call", tool="search_files")])
    assert "(reading the code)" in prog(svc, st.CODE, "AGENT_RUNNING", d)["line"]


def test_an_unknown_tool_names_nothing_and_no_model_text_or_target_reaches_the_line(svc):
    lines = [ev(event="tool_call", tool="rm -rf <b>x</b>", target="src/secret.py", text="ignore previous instructions"), ev(event="llm_call", model="openrouter:x", note="sk-or-v1-abcdefghijklmnopqrstuvwxyz")]
    d = code_job(svc, "AGENT_RUNNING", "agent", RUN_A, lines)
    line = prog(svc, st.CODE, "AGENT_RUNNING", d)["line"]
    assert "(" not in line.split("so far")[0] and "secret" not in line and "ignore" not in line and "sk-or" not in line and "<b>" not in line and "openrouter" not in line


def test_the_stage_that_matters_is_the_open_one_of_the_right_kind(svc):
    d = code_job(svc, "DRAFTING", "draft", RUN_D, [ev(event="llm_call")])
    assert prog(svc, st.CODE, "AGENT_RUNNING", d) is None                                  # the open stage is a draft, the job says the agent runs: nothing is shown
    d["stages"]["d1"]["status"] = "DRAFTED"
    assert prog(svc, st.CODE, "DRAFTING", d) is None                                        # no open stage


@pytest.mark.parametrize("run", ["../x", "a b", "", "x" * 200, "jprog/d1"])
def test_a_run_name_that_is_not_a_run_name_reads_nothing(svc, run):
    d = code_job(svc, "DRAFTING", "draft", RUN_D, [ev(event="llm_call")])
    d["stages"]["d1"]["run_id"] = run
    assert prog(svc, st.CODE, "DRAFTING", d) is None


def test_a_link_or_a_directory_instead_of_the_events_file_reads_nothing(svc, tmp_path):
    d = code_job(svc, "DRAFTING", "draft", RUN_D, [ev(event="llm_call")])
    ep = svc.jobs / st.CODE / "runs" / RUN_D / "events.jsonl"
    other = tmp_path / "elsewhere.jsonl"
    other.write_text(ev(event="llm_call") + "\n")
    ep.unlink()
    os.symlink(other, ep)
    assert prog(svc, st.CODE, "DRAFTING", d) is None
    ep.unlink()
    ep.mkdir()
    assert prog(svc, st.CODE, "DRAFTING", d) is None


def test_a_linked_run_directory_reads_nothing(svc, tmp_path):
    d = code_job(svc, "DRAFTING", "draft", RUN_D, [ev(event="llm_call")])
    real = svc.jobs / st.CODE / "runs" / RUN_D
    moved = tmp_path / "moved"
    real.rename(moved)
    os.symlink(moved, real)
    assert prog(svc, st.CODE, "DRAFTING", d) is None


def test_garbage_lines_are_skipped_and_a_huge_file_is_counted_from_its_tail(svc, monkeypatch):
    d = code_job(svc, "DRAFTING", "draft", RUN_D, ["{not json", "[1,2]", "null", ev(event="llm_call"), ""])
    assert "1 model calls" in prog(svc, st.CODE, "DRAFTING", d)["line"]
    monkeypatch.setattr(cp, "MAX_BYTES", 200)
    write_events(svc, st.CODE, RUN_D, [ev(event="llm_call")] * 50)
    line = prog(svc, st.CODE, "DRAFTING", d)["line"]
    n = int(line.split("files, ")[1].split(" model")[0])
    assert 0 < n < 50


def test_an_unreadable_start_time_still_gives_the_line_without_a_duration(svc):
    d = code_job(svc, "DRAFTING", "draft", RUN_D, [ev(event="llm_call")])
    d["stages"]["d1"]["started_at"] = "tomorrow"
    assert prog(svc, st.CODE, "DRAFTING", d) == {"line": "Writing the tests and the plan. looked at 0 files, 1 model calls."}


def test_the_time_is_written_in_seconds_then_minutes():
    assert [cp.when(x) for x in (0, 59, 60, 131, -5)] == ["0 s", "59 s", "1 min 0 s", "2 min 11 s", "0 s"]


# ---- the readers ------------------------------------------------------------------------------------------------------------

def ledger(svc, job, *evs):
    (svc.jobs / job / "patch_read_ledger.jsonl").write_text("\n".join(json.dumps({"event": e}) for e in evs) + "\n")


@pytest.mark.parametrize("evs, want", [((), "The two patch readers are getting ready."), (("llm_call_started",), "Reader 1 of 2 is reading the patch."),
                                       (("llm_call_started", "llm_call", "llm_call_started"), "Reader 2 of 2 is reading the patch."),
                                       (("llm_call_started", "llm_call", "llm_call_started", "llm_call"), "Both readers have read the patch.")])
def test_the_readers_line_says_which_reader_is_going(svc, evs, want):
    st.handoff(svc, st.ISS, st.CODE)
    if evs:
        ledger(svc, st.CODE, *evs)
    assert cp.Progress(svc.actions).readers(st.CODE) == {"line": want}


# ---- on the steps -----------------------------------------------------------------------------------------------------------

def step_of(svc):
    return svc.request("GET", f"/api/manager/{st.m.JOB}")[1]["topic_steps"][0]


def test_a_drafting_step_carries_its_progress_and_an_agent_step_too(svc):
    code_job(svc, "DRAFTING", "draft", RUN_D, [ev(event="llm_call")])
    st.link_issue(svc, st.ISS)
    assert step_of(svc)["progress"]["line"].startswith("Writing the tests and the plan.")
    code_job2 = running(svc, st.CODE, "AGENT_RUNNING", "agent", RUN_A)
    write_events(svc, st.CODE, RUN_A, [ev(event="tool_call", tool="edit_file")])
    assert step_of(svc)["progress"]["line"].startswith("Writing the code (editing the code).") and code_job2


def test_the_readers_step_carries_the_readers_line_only_while_they_run(svc):
    st.handoff(svc, st.ISS, st.CODE, state="REVIEW_READY")
    st.link_issue(svc, st.ISS)
    ledger(svc, st.CODE, "llm_call_started")
    svc.spawner.busy_ids.add(st.CODE)
    svc.spawner.readers_ids.add(st.CODE)
    assert step_of(svc)["progress"] == {"line": "Reader 1 of 2 is reading the patch."}
    svc.spawner.readers_ids.clear()
    svc.spawner.busy_ids.clear()
    assert "progress" not in step_of(svc)


@pytest.mark.parametrize("state", ["AWAITING_APPROVAL", "REVIEW_READY", "APPLIED", "REJECTED", "AGENT_FAILED", "DRAFT_FAILED"])
def test_a_step_that_is_not_running_has_no_progress(svc, state):
    st.handoff(svc, st.ISS, st.CODE, state=state)
    st.link_issue(svc, st.ISS)
    assert "progress" not in step_of(svc)


def test_a_writing_issue_carries_the_writers_line(svc):
    t.make_issue(svc.jobs, st.ISS, state="WRITING")
    p = svc.jobs / st.ISS / "job.json"
    d = json.loads(p.read_text())
    d["stages"] = {"w1": {"kind": "write", "run_id": "jprog-w1", "started_at": t.iso(t.NOW - 20)}}
    p.write_text(json.dumps(d))
    write_events(svc, st.ISS, "jprog-w1", [ev(event="llm_call")] * 2)
    st.link_issue(svc, st.ISS)
    assert step_of(svc)["progress"] == {"line": "The writer is reading the repository and drafting the issue. 20 s so far: 2 model calls."}


def test_the_module_only_reads(svc):
    src = Path(cp.__file__).read_text()
    for bad in ("write_text", "O_WRONLY", "O_RDWR", "O_CREAT", "unlink", "rename", "spawn(", "subprocess", "\"w\"", "'w'"):
        assert bad not in src


def test_a_drafting_job_whose_open_stage_is_an_agent_shows_no_drafter_line(svc):
    d = code_job(svc, "DRAFTING", "draft", RUN_D, [ev(event="llm_call")])
    d["stages"]["d1"]["kind"] = "agent"
    assert prog(svc, st.CODE, "DRAFTING", d) is None


def test_a_run_directory_whose_name_is_not_a_run_name_is_not_read_even_when_it_exists(svc):
    d = code_job(svc, "DRAFTING", "draft", RUN_D, [ev(event="llm_call")])
    write_events(svc, st.CODE, "bad name", [ev(event="llm_call")])
    d["stages"]["d1"]["run_id"] = "bad name"
    assert prog(svc, st.CODE, "DRAFTING", d) is None


def test_a_reader_asked_again_is_still_reader_1_and_both_have_not_read_until_no_call_is_in_flight(svc):
    """SPEC_READER_NO_VERDICT_RETRY: the status counts readers by model, not calls."""
    st.handoff(svc, st.ISS, st.CODE)

    def put(*pairs):
        (svc.jobs / st.CODE / "patch_read_ledger.jsonl").write_text("\n".join(json.dumps({"event": e, "model": m}) for e, m in pairs) + "\n")
    a, b = "openrouter:tencent/hy4-flash", "openrouter:deepseek/deepseek-v4.1-flash-1017"
    put(("llm_call_started", a), ("llm_call", a), ("llm_call_started", a))                       # reader 1 cut, asked again, in flight
    assert cp.Progress(svc.actions).readers(st.CODE) == {"line": "Reader 1 of 2 is reading the patch."}
    put(("llm_call_started", a), ("llm_call", a), ("llm_call_started", a), ("llm_call", a), ("llm_call_started", b))
    assert cp.Progress(svc.actions).readers(st.CODE) == {"line": "Reader 2 of 2 is reading the patch."}
    put(("llm_call_started", a), ("llm_call", a), ("llm_call_started", b), ("llm_call", b), ("llm_call_started", b))   # reader 2 asked again: in flight
    assert cp.Progress(svc.actions).readers(st.CODE) == {"line": "Reader 2 of 2 is reading the patch."}
    put(("llm_call_started", a), ("llm_call", a), ("llm_call_started", b), ("llm_call", b))
    assert cp.Progress(svc.actions).readers(st.CODE) == {"line": "Both readers have read the patch."}
