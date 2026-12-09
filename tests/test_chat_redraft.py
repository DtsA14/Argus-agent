"""SPEC_CHAT_REDRAFT: `draft_redraft` of the chat and the `redraft --via ui --after` of the command. Part A: router.job (scripted models, as tests/test_redraft_after_agent.py).
Part B: the chat (real files in a temporary jobs and queues directory, a recording spawner, no model), as tests/test_chat_t4b.py."""
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_chat_actions as t  # noqa: E402
import test_chat_cards as tc  # noqa: E402
import test_chat_t4b as t4  # noqa: E402
from test_chat_t4b import QID, J1, J2, TEXT, TEXT2, make_cfg, queue, svc  # noqa: E402,F401
from test_redraft_after_agent import SUBMIT_V2  # noqa: E402,F401
from test_router import Env, failed_a1  # noqa: E402,F401

from router import job as rj  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


# ---- Part A: the command -------------------------------------------------------------------------------------------------------------

def ui(env, note="the tests assume a cleared counter", after="a1", **kw):
    return rj.redraft("jtest", cfg=env.cfg, deps=env.deps, jobs_dir=env.jobs, note=note, via="ui", after=after, **kw)


def test_via_ui_needs_a_note_and_a_stage_and_they_go_together(tmp_path, monkeypatch):
    env = Env(tmp_path)
    failed_a1(env, monkeypatch)
    for kw in ({"note": None}, {"after": None}):
        with pytest.raises(rj.Refused) as e:
            rj.redraft("jtest", cfg=env.cfg, deps=env.deps, jobs_dir=env.jobs, **{"note": "x", "via": "ui", "after": "a1", **kw})
        assert "nothing was started" in str(e.value)
    with pytest.raises(rj.Refused):
        rj.redraft("jtest", cfg=env.cfg, deps=env.deps, jobs_dir=env.jobs, note="x", after="a1")            # --after without --via
    with pytest.raises(rj.Refused):
        rj.redraft("jtest", cfg=env.cfg, deps=env.deps, jobs_dir=env.jobs, note="x", via="terminal", after="a1")
    assert env.job().data["state"] == rj.AGENT_FAILED and "d2" not in env.job().data["stages"]


def test_a_redraft_from_the_chat_records_the_actor_and_the_channel(tmp_path, monkeypatch):
    monkeypatch.delenv("CLAUDECODE", raising=False)
    env = Env(tmp_path)
    failed_a1(env, monkeypatch)
    env.drafter.script[:] = [SUBMIT_V2]
    job, _ = ui(env)
    assert job.data["state"] == rj.AWAITING_APPROVAL and job.data["human_steered"] is True
    e = [x for x in job.data["log"] if x.get("what") == "redraft"][-1]
    assert e["via"] == "ui" and e["actor"] == "ui" and e["stage"] == "d2" and e["note"] is True


def test_a_redraft_without_via_does_not_log_a_channel(tmp_path, monkeypatch):
    monkeypatch.delenv("CLAUDECODE", raising=False)
    env = Env(tmp_path)
    failed_a1(env, monkeypatch)
    env.drafter.script[:] = [SUBMIT_V2]
    job, _ = rj.redraft("jtest", cfg=env.cfg, deps=env.deps, jobs_dir=env.jobs, note="a note")
    e = [x for x in job.data["log"] if x.get("what") == "redraft"][-1]
    assert "via" not in e and e["actor"] == "terminal"


def test_a_job_that_moved_on_since_the_card_is_refused_by_the_command_under_its_lock(tmp_path, monkeypatch):
    env = Env(tmp_path)
    failed_a1(env, monkeypatch)
    with pytest.raises(rj.Refused) as e:
        ui(env, after="a0")
    assert "moved on" in str(e.value) and "a1" in str(e.value)
    assert env.job().data["state"] == rj.AGENT_FAILED and "d2" not in env.job().data["stages"]


def test_from_the_chat_only_a_failed_agent_is_redrafted_not_an_unapproved_draft_or_a_running_agent(tmp_path, monkeypatch):
    env = Env(tmp_path)
    failed_a1(env, monkeypatch)
    job = env.job()
    for state in (rj.AWAITING_APPROVAL, rj.AGENT_RUNNING, rj.APPLIED):
        job.data["state"] = state
        job.save()
        with pytest.raises(rj.Refused) as e:
            ui(env)
        assert ("from the chat only" in str(e.value) or "only a failed or unapproved draft" in str(e.value)) and "d2" not in env.job().data["stages"]


def test_the_chat_redrafts_a_job_at_most_twice(tmp_path, monkeypatch):
    env = Env(tmp_path)
    failed_a1(env, monkeypatch)
    job = env.job()
    job.data["log"] += [{"at": "t", "what": "redraft", "stage": f"d{n}", "via": "ui", "actor": "ui"} for n in (2, 3)]
    job.save()
    with pytest.raises(rj.Refused) as e:
        ui(env)
    assert "already redrafted 2 times from the chat" in str(e.value)


def test_a_terminal_redraft_does_not_count_against_the_chats_two(tmp_path, monkeypatch):
    env = Env(tmp_path)
    failed_a1(env, monkeypatch)
    job = env.job()
    job.data["log"] += [{"at": "t", "what": "redraft", "stage": "d2", "actor": "terminal"}] * 3
    job.save()
    assert rj.ui_redraft_refusal(env.job()) is None


def test_a_stop_that_says_the_draft_is_not_the_problem_is_refused_from_the_chat_too(tmp_path, monkeypatch):
    env = Env(tmp_path)
    failed_a1(env, monkeypatch, result={"status": "BLOCKED", "blocked_reason": "test_conflict", "stop_reason": "conflict with old tests"})
    with pytest.raises(rj.Refused) as e:
        ui(env)
    assert "BLOCKED/test_conflict" in str(e.value)


def test_a_failed_chat_redraft_may_be_redrafted_again_but_a_failed_terminal_one_may_not(tmp_path, monkeypatch):
    env = Env(tmp_path)
    failed_a1(env, monkeypatch)
    job = env.job()
    job.data["state"] = rj.DRAFT_FAILED
    job.data["stages"]["d2"] = {"kind": "draft", "status": "FAILED", "run_id": "x-d2", "usd": 0.01}
    job.data["log"].append({"at": "t", "what": "redraft", "stage": "d2", "via": "ui", "actor": "ui"})
    job.save()
    assert rj.ui_redraft_anchor(env.job()) == "d2"
    job = env.job()
    job.data["log"][-1] = {"at": "t", "what": "redraft", "stage": "d2", "actor": "terminal"}
    job.save()
    assert rj.ui_redraft_anchor(env.job()) is None
    job = env.job()                                                       # a DRAFT_FAILED job whose last drafter stage was nobody's redraft
    job.data["log"][-1] = {"at": "t", "what": "redraft", "stage": "d9", "via": "ui", "actor": "ui"}
    job.save()
    assert rj.ui_redraft_anchor(env.job()) is None


def test_only_a_code_job_has_an_anchor(tmp_path, monkeypatch):
    env = Env(tmp_path)
    failed_a1(env, monkeypatch)
    job = env.job()
    job.data["kind"] = "issue"
    job.save()
    assert rj.ui_redraft_anchor(env.job()) is None


def test_the_note_limit_is_1000_and_781_after_a_draft_test_conflict(tmp_path, monkeypatch):
    env = Env(tmp_path)
    failed_a1(env, monkeypatch)
    assert rj.redraft_note_limit(env.job()) == rj.NOTE_MAX == 1000
    monkeypatch.setattr(rj, "_draft_test_conflict_note", lambda job, room=rj.NOTE_MAX: "facts")
    assert rj.redraft_note_limit(env.job()) == rj.NOTE_MAX - len(" Reviewer (human): ") - rj.NOTE_FACTS_MIN == 781
    with pytest.raises(rj.Refused) as e:
        ui(env, note="x" * 782)
    assert "more than 781" in str(e.value)


def _argus():
    spec = importlib.util.spec_from_file_location("argus_cli", ROOT / "scripts" / "argus.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_the_note_file_is_read_whole_and_a_bad_one_is_refused(tmp_path):
    a = _argus()
    f = tmp_path / "n.txt"
    f.write_text("-x starts with a dash\nsecond line")
    assert a._read_note_file(str(f)) == "-x starts with a dash\nsecond line"
    f.write_bytes(b"\xff\xfe")
    big = tmp_path / "big.txt"
    big.write_text("x" * 9000)
    for bad in (f, big, tmp_path / "missing.txt"):
        with pytest.raises(rj.Refused) as e:
            a._read_note_file(str(bad))
        assert "--note-file" in str(e.value) and "nothing was started" in str(e.value)


def test_the_parser_takes_via_after_and_a_note_file():
    import subprocess
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / "argus.py"), "redraft", "--help"], capture_output=True, text=True, cwd=ROOT).stdout
    assert "--note-file" in out and "--via" in out and "--after" in out


# ---- Part B: the chat -----------------------------------------------------------------------------------------------------------------

NOTE = "-the contract wants 19 tests but the file has 13; count them"


def failed(s, job_id=J1, text=TEXT, state="AGENT_FAILED", max_usd=1.0, d_usd=0.04, a_usd=0.10, result=None, log=(), kind="code", **kw):
    """A code job whose agent failed: one accepted draft (d1) and one agent stage (a1) with the result.json the harness leaves."""
    jd = tc.write_job(s.jobs, job_id, kind=kind, state=state, max_usd=max_usd,
                      inputs={"repo": "/secret/path", "repo_name": "athena", "commit": "c" * 40, "issue": text},
                      approval={"task": "t1", "draft_sha256": "d" * 64},
                      stages={"d1": {"kind": "draft", "status": "DRAFTED", "run_id": "d1-run", "usd": d_usd},
                              "a1": {"kind": "agent", "status": "FAILED_ACCEPTANCE", "run_id": "a1-run", "usd": a_usd}},
                      log=[{"at": "t", "what": "state", "new": state, "reason": "max_iterations"}, *log], **kw)
    for run, name, data in (("d1-run", "draft.json", t4.draft()), ("a1-run", "result.json", result or {"status": "FAILED_ACCEPTANCE", "attempts": 3, "verdict": {"failing": ["validation:target"]}})):
        (jd / "runs" / run).mkdir(parents=True, exist_ok=True)
        (jd / "runs" / run / name).write_text(json.dumps(data))
    return jd


def stopped(s, **kw):
    """A queue the chat approved, stopped at item 1 whose job failed; returns the job's directory."""
    jd = failed(s, **kw)
    queue(s, jobs=(J1, None))
    return jd


def spent(monkeypatch, usd=0.14):
    """What the stage ledgers would say the job spent (the fixtures write no ledgers): left = 1.0 - usd."""
    monkeypatch.setattr(rj, "spent_nano", lambda job: int(round(usd * 1e9)))


def card_of(s, note=NOTE, **kw):
    return s.prepare(action="draft_redraft", queue=QID, note=note, **kw)


def test_the_queue_card_offers_the_redraft_button_for_a_stopped_queue_and_not_for_a_waiting_one(svc):
    stopped(svc)
    st = svc.actions.steps.state(QID, with_job=True)
    assert st["action"] == "draft_redraft" and st["item"] == 1 and st["job"] == J1 and st["why"] is None


def test_an_agent_that_is_still_running_or_a_draft_that_waits_gets_no_redraft_button(svc):
    for state in ("AGENT_RUNNING", "AWAITING_APPROVAL", "REVIEW_READY"):
        stopped(svc, state=state)
        assert svc.actions.steps.state(QID)["action"] != "draft_redraft"


def test_prepare_needs_the_note_and_shows_what_will_happen_without_running_anything(svc, monkeypatch):
    spent(monkeypatch)
    stopped(svc)
    status, out = svc.prepare(action="draft_redraft", queue=QID)
    assert status == 400 and "token" not in out and svc.spawner.calls == []
    status, out = card_of(svc)
    assert status == 200 and svc.spawner.calls == []
    c = out["card"]
    assert c["action"] == "draft_redraft" and c["job"] == J1 and c["item"] == 1 and c["after"] == "a1" and c["human_note"] == NOTE
    assert c["failure"].startswith("agent result: FAILED_ACCEPTANCE, 3 attempt(s), failing: validation:target")
    assert c["redrafts_done"] == 0 and c["redrafts_max"] == rj.UI_REDRAFTS_MAX and c["note_max"] == 1000
    assert c["left_usd"] == pytest.approx(0.86) and out["exposure_usd"] == 0.0 and "approve the new draft yourself" in c["money"]


def test_confirm_spawns_exactly_the_fixed_argv_with_the_note_in_a_file_never_in_argv(svc):
    stopped(svc)
    token = card_of(svc)[1]["token"]
    status, out = svc.confirm(token)
    assert status == 200 and out["started"] is True and out["job"] == J1
    (call,) = svc.spawner.calls
    argv = call["argv"]
    i = argv.index("redraft")
    note_file = argv[i + 3]
    assert call["job"] == QID and call["action"] == "draft_redraft" and call["message"] == Path(note_file)
    assert argv[i:i + 3] == ["redraft", J1, "--note-file"] and argv[i + 4:] == ["--via", "ui", "--after", "a1", "--key-file", t.KEY, "--yes"]
    assert Path(note_file).read_text() == NOTE and "--note" not in argv and NOTE not in " ".join(argv)
    for bad in ("--sha", "--max-usd", "--web", "--reference-patch", "--max-iterations", "--job-id"):
        assert bad not in argv


def test_the_audit_holds_a_hash_and_a_length_of_the_note_never_its_text(svc):
    stopped(svc)
    svc.confirm(card_of(svc)[1]["token"])
    (line,) = t4.audit_confirms(svc, "draft_redraft")
    assert line["note_sha256"] == hashlib.sha256(NOTE.encode()).hexdigest() and line["note_chars"] == len(NOTE) and line["after"] == "a1"
    assert line["queue"] == QID and line["item"] == 1 and line["usd"] == 0.0
    assert NOTE not in json.dumps(svc.audit()) and "the contract wants" not in json.dumps(svc.audit())


def test_outside_the_24_hours_the_redraft_counts_what_is_left_of_the_job_cap_in_the_daily_cap(svc, monkeypatch):
    spent(monkeypatch)
    failed(svc)
    queue(svc, jobs=(J1, None), at=t.NOW - 3 * 24 * 3600)
    status, out = card_of(svc)
    assert status == 200 and out["card"]["outside_window"] is True and out["exposure_usd"] == pytest.approx(0.86)
    svc.confirm(out["token"])
    (line,) = t4.audit_confirms(svc, "draft_redraft")
    assert line["usd"] == pytest.approx(0.86)
    assert svc.actions.steps.audited(t.NOW) == pytest.approx(0.86)


@pytest.mark.parametrize("kw", [{"via": None}, {"via": "terminal"}])
def test_a_queue_the_chat_did_not_approve_is_refused(svc, kw):
    failed(svc)
    queue(svc, jobs=(J1, None), **kw)
    status, out = card_of(svc)
    assert status == 409 and "token" not in out


def test_a_closed_queue_is_refused(svc):
    failed(svc)
    queue(svc, jobs=(J1, None), closed=True)
    assert card_of(svc)[0] == 409


def test_only_the_item_the_queue_stopped_at_is_redrafted_and_an_unrecorded_apply_before_it_stops_everything(svc):
    failed(svc, job_id=J1, state="APPLIED")                                    # APPLIED but no commit recorded in the log: the queue stops here
    failed(svc, job_id=J2, text=TEXT2)
    queue(svc, jobs=(J1, J2))
    status, out = card_of(svc)
    assert status == 409 and "token" not in out


@pytest.mark.parametrize("result,why", [
    ({"status": "BLOCKED", "blocked_reason": "test_conflict", "stop_reason": "x"}, "BLOCKED/test_conflict"),
    ({"status": "FAILED_ACCEPTANCE", "stop_reason": "test_detection: x"}, "test_detection"),
    ({"status": "BLOCKED", "blocked_reason": "contract_changed", "stop_reason": "x"}, "contract_changed"),
    ({"status": "BLOCKED", "blocked_reason": "sandbox_unavailable", "stop_reason": "x"}, "sandbox"),
])
def test_a_stop_that_says_the_draft_is_not_the_problem_gets_no_redraft_card(svc, result, why):
    stopped(svc, result=result)
    status, out = card_of(svc)
    assert status == 409 and why in json.dumps(out) and svc.actions.steps.state(QID)["action"] != "draft_redraft"


def test_a_job_cap_above_the_queues_is_refused(svc):
    stopped(svc, max_usd=2.5)
    assert card_of(svc)[0] == 409


def test_money_that_cannot_pay_a_drafter_attempt_is_refused_so_the_job_does_not_end_blocked(svc, monkeypatch):
    spent(monkeypatch, 0.70)                                                  # 0.30 left, below one drafter attempt (0.35 since 2026-12-09, was 0.70)
    stopped(svc)
    status, out = card_of(svc)
    assert status == 409 and "BLOCKED" in json.dumps(out)


def test_money_that_leaves_no_room_for_an_agent_attempt_after_the_draft_is_refused(svc, monkeypatch):
    spent(monkeypatch)
    stopped(svc)
    from codetask import run as ctrun
    real = ctrun.settings
    monkeypatch.setattr(ctrun, "settings", lambda cfg: {**real(cfg), "attempt_usd": 0.9})
    status, out = card_of(svc)
    assert status == 409 and "strand" in json.dumps(out)


def test_the_worst_case_of_the_drafter_is_a_flag_not_a_refusal(svc, monkeypatch):
    spent(monkeypatch)
    monkeypatch.setattr(rj, "_agent_room_warning", lambda job, cfg: "warning: $0.86 of the job cap is left; after this drafter's cap ($0.75) $0.11 could be left, less than one agent attempt")
    stopped(svc)                                                              # 0.86 left: the drafter's worst case (0.75) leaves less than an agent attempt, the observed 0.04 does not
    status, out = card_of(svc)
    assert status == 200 and any("less than one agent attempt" in f for f in out["card"]["flags"])


def test_a_job_the_chat_redrafted_twice_is_refused(svc):
    stopped(svc, log=[{"at": "t", "what": "redraft", "stage": f"d{n}", "via": "ui", "actor": "ui"} for n in (2, 3)])
    status, out = card_of(svc)
    assert status == 409 and "twice" in json.dumps(out) or "2 times" in json.dumps(out)


def test_a_job_whose_step_is_still_running_is_refused(svc):
    stopped(svc)
    svc.spawner.busy_ids.add(J1)
    assert card_of(svc)[0] == 409


def test_a_job_that_is_not_a_code_job_is_refused(svc):
    stopped(svc, kind="issue")
    assert card_of(svc)[0] == 409


@pytest.mark.parametrize("note", ["", "   ", "x" * 1001, "a​b", "tag\U000e0041", "a\ufe01b", "a\u3164b", "bell\x07", "my sk-ant-abcdefghijkl key", 'password: "hunter2"'])
def test_a_note_that_is_empty_too_long_hidden_or_secret_is_refused_not_altered(svc, note):
    stopped(svc)
    status, out = card_of(svc, note=note)
    assert status == 400 and "token" not in out and svc.spawner.calls == []


def test_a_note_with_crlf_and_a_leading_dash_is_accepted_and_shown_as_the_drafter_will_get_it(svc):
    stopped(svc)
    status, out = card_of(svc, note="-first\r\nsecond")
    assert status == 200 and out["card"]["human_note"] == "-first second"
    svc.confirm(out["token"])
    assert Path(svc.spawner.calls[0]["argv"][svc.spawner.calls[0]["argv"].index("redraft") + 3]).read_text() == "-first second"


def test_only_a_redraft_takes_a_note_and_a_redraft_takes_nothing_else(svc):
    stopped(svc)
    for action in ("queue_step", "draft_approve", "prd_new", "issue_new", "queue_go"):
        status, out = svc.prepare(action=action, queue=QID, note="x")
        assert status == 400 and "token" not in out
    for extra in ({"source_job": J1, "source_turn": "1"}, {"job": J1}, {"sha": "a" * 12}, {"reason": "x" * 20}):
        status, out = card_of(svc, **extra)
        assert status == 400 and "token" not in out


def test_the_foreman_cannot_fill_the_note(svc):
    stopped(svc)
    status, out = svc.prepare(action="draft_redraft", queue=QID, note=NOTE, source_job=J1, source_turn="1")
    assert status == 400 and "token" not in out


def test_a_job_that_moved_on_between_prepare_and_confirm_is_not_run(svc):
    jd = stopped(svc)
    token = card_of(svc)[1]["token"]
    p = jd / "job.json"
    d = json.loads(p.read_text())
    d["stages"]["a2"] = {"kind": "agent", "status": "FAILED_ACCEPTANCE", "run_id": "a2-run", "usd": 0.01}
    p.write_text(json.dumps(d))
    status, out = svc.confirm(token)
    assert status != 200 and svc.spawner.calls == []


def test_the_next_draft_card_says_it_was_written_after_your_note(svc):
    queue(svc, jobs=(J1, None))
    t4.awaiting(svc, job_id=J1, text=TEXT)
    jd = svc.jobs / J1
    d = json.loads((jd / "job.json").read_text())
    d["human_steered"] = True
    (jd / "job.json").write_text(json.dumps(d))
    status, out = svc.prepare(action="draft_approve", queue=QID)
    assert status == 200 and any("after a note of yours" in f for f in out["card"]["flags"])


def test_a_stopped_queue_that_is_not_redraftable_keeps_its_old_sentence(svc):
    stopped(svc, result={"status": "BLOCKED", "blocked_reason": "test_conflict", "stop_reason": "x"})
    st = svc.actions.steps.state(QID)
    assert st["action"] is None


def test_after_a_draft_test_conflict_the_chat_limit_is_781_and_the_card_says_so(svc, monkeypatch):
    stopped(svc)
    monkeypatch.setattr(rj, "_draft_test_conflict_note", lambda job, room=rj.NOTE_MAX: "facts")
    status, out = card_of(svc, note="x" * 781)
    assert status == 200 and out["card"]["note_max"] == 781
    status, out = card_of(svc, note="x" * 782)
    assert status == 400 and "token" not in out


def test_no_other_action_takes_a_note(svc):
    stopped(svc)
    from router import chat_actions as ca
    for action in ca.ACTIONS:
        if action == "draft_redraft":
            continue
        status, out = svc.prepare(action=action, queue=QID, job=J1, repo="athena", message="x", note="a note")
        assert status in (400, 404) and "token" not in out, action
    status, out = svc.prepare(action="manager_new", note="a note")
    assert status in (400, 404) and "token" not in out


def test_money_is_judged_by_what_the_last_draft_cost_not_by_the_drafters_worst_case(svc, monkeypatch):
    spent(monkeypatch)
    from codetask import run as ctrun
    real = ctrun.settings
    monkeypatch.setattr(ctrun, "settings", lambda cfg: {**real(cfg), "attempt_usd": 0.5})       # 0.86 - 0.04 (observed) = 0.82 fits; 0.86 - 0.70 (worst case) = 0.16 would not
    stopped(svc)
    status, out = card_of(svc)
    assert status == 200 and out["card"]["agent_attempt_usd"] == 0.5


def test_the_card_binds_the_redraft_to_the_last_agent_stage_of_the_job(svc):
    jd = stopped(svc)
    p = jd / "job.json"
    d = json.loads(p.read_text())
    d["stages"]["a2"] = {"kind": "agent", "status": "FAILED_ACCEPTANCE", "run_id": "a2-run", "usd": 0.01}
    p.write_text(json.dumps(d))
    (jd / "runs" / "a2-run").mkdir()
    (jd / "runs" / "a2-run" / "result.json").write_text(json.dumps({"status": "FAILED_ACCEPTANCE", "attempts": 1, "verdict": {"failing": ["validation:target"]}}))
    status, out = card_of(svc)
    assert status == 200 and out["card"]["after"] == "a2"
    svc.confirm(out["token"])
    argv = svc.spawner.calls[0]["argv"]
    assert argv[argv.index("--after") + 1] == "a2"


def test_the_real_cli_refuses_a_stale_stage_before_any_model_call(tmp_path, monkeypatch):
    """The command as the chat spawns it (argparse, the note file, --via, --after), against a job directory on disk: a job that moved on is refused with exit 2 and nothing started."""
    import subprocess
    env = Env(tmp_path)
    failed_a1(env, monkeypatch)
    nf = tmp_path / "note.txt"
    nf.write_text("-the draft counts the tests wrong")
    base = [sys.executable, str(ROOT / "scripts" / "argus.py"), "--jobs-dir", str(env.jobs), "redraft", "jtest"]
    r = subprocess.run([*base, "--note-file", str(nf), "--via", "ui", "--after", "a0"], capture_output=True, text=True, cwd=ROOT, env={**__import__("os").environ, "CLAUDECODE": ""})
    assert r.returncode == 2 and "moved on" in r.stderr and "nothing was started" in r.stderr, r.stderr
    r = subprocess.run([*base, "--note", "x", "--note-file", str(nf)], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 2 and "use one" in r.stderr, r.stderr
    r = subprocess.run([*base, "--note-file", str(nf), "--via", "ui"], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 2 and "--via ui and --after go together" in r.stderr, r.stderr
    assert env.job().data["state"] == rj.AGENT_FAILED and "d2" not in env.job().data["stages"]


def test_the_queue_card_names_the_chat_redraft_only_for_a_queue_the_chat_approved(svc):
    failed(svc)
    queue(svc, jobs=(J1, None))
    status, body = svc.request("GET", f"/api/cards/queue/{QID}")
    assert status == 200 and "redraft (dari chat)" in json.loads(body)["next"] if isinstance(body, (str, bytes)) else "redraft (dari chat)" in body["next"]
    queue(svc, jobs=(J1, None), via=None)
    status, body = svc.request("GET", f"/api/cards/queue/{QID}")
    nxt = json.loads(body)["next"] if isinstance(body, (str, bytes)) else body["next"]
    assert status == 200 and "redraft" not in nxt and "argus queue retry" in nxt
