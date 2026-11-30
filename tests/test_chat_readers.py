"""F47 phase D2 (SPEC_AUTO_PATCH_READERS rev 1), the chat side: the `readers` block of the approve card, its cap, the argv flag, the money in the exposure and the audit line, the reading limit,
and the sentences of the topic's steps while the readers follow the agent. Real files, a recorder for the child."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_chat_actions as t  # noqa: E402
import test_chat_job_approve as ja  # noqa: E402
import test_chat_steps as st  # noqa: E402
import test_chat_t4b as t4  # noqa: E402
from router import chat_actions as ca  # noqa: E402
from router import chat_apply as cap  # noqa: E402
from router import chat_steps as cs  # noqa: E402

J1 = ja.J1


@pytest.fixture
def svc(tmp_path):
    s = t.Service(tmp_path, cfg=t4.make_cfg())
    yield s
    s.stop()


def card(svc, **kw):
    ja.standalone(svc, **kw)
    s, out = ja.approve(svc)
    assert s == 200, out
    return out


def flag(argv):
    return argv[argv.index("--then-read-cap-usd") + 1] if "--then-read-cap-usd" in argv else None


def test_the_card_says_the_readers_follow_and_the_argv_carries_the_total_cap_and_nothing_else(svc):
    out = card(svc)
    r = out["card"]["readers"]
    assert r["auto"] is True and r["cap_usd"] == 0.2 and r["remaining_usd"] == 0.2 and r["reason"] is None and "run by themselves" in r["note"] and "applying stays yours" in r["note"]
    svc.confirm(out["token"])
    (call,) = svc.spawner.calls
    argv = call["argv"]
    assert flag(argv) == "0.2" and argv[-2:] == ["--then-read-cap-usd", "0.2"] and call["readers_auto"] is True
    assert argv[argv.index("approve"):argv.index("--then-read-cap-usd")] == ["approve", J1, "--sha", ja.full_sha(), "--via", "ui", "--key-file", t.KEY, "--yes"]


def test_the_cap_is_the_harnesss_and_a_client_cannot_type_one(svc):
    ja.standalone(svc)
    for extra in ({"readers_cap": 2.0}, {"cap": 1.0}, {"readers": True}):
        s, out = svc.prepare(action="job_approve", job=J1, sha=ja.sha12(svc), **extra)
        assert s == 400


def test_the_cap_follows_the_config_and_the_remaining_money_the_ledger(svc, monkeypatch):
    svc.actions.cfg.setdefault("chat", {})["patch_read_cap_usd"] = 0.5
    monkeypatch.setattr(cap.ApplyReply, "_billed", lambda self, j: (0.1, True))
    out = card(svc)
    r = out["card"]["readers"]
    assert r["auto"] is True and r["cap_usd"] == 0.5 and r["remaining_usd"] == pytest.approx(0.4)
    svc.confirm(out["token"])
    assert flag(svc.spawner.calls[0]["argv"]) == "0.5"                      # the TOTAL cap goes to the command (it counts the ledger itself), the remaining money only to the exposure


@pytest.mark.parametrize("billed, why", [((0.25, True), "spent"), ((0.2, True), "spent"), ((0.05, False), "ledger")])
def test_a_spent_cap_or_an_incomplete_ledger_means_no_automatic_run_and_no_flag(svc, monkeypatch, billed, why):
    monkeypatch.setattr(cap.ApplyReply, "_billed", lambda self, j: billed)
    out = card(svc)
    r = out["card"]["readers"]
    assert r["auto"] is False and r["cap_usd"] is None and r["remaining_usd"] == 0.0 and why in r["reason"] and "do not run by themselves" in r["note"]
    svc.confirm(out["token"])
    assert flag(svc.spawner.calls[0]["argv"]) is None and svc.spawner.calls[0]["readers_auto"] is False
    assert out["exposure_usd"] == 0.0


def test_the_readers_own_key_means_no_automatic_run(svc):
    svc.actions.environ = {**svc.actions.environ, ca.READER_KEY_ENV: "/keys/reader.key"}
    r = card(svc)["card"]["readers"]
    assert r["auto"] is False and "own key" in r["reason"]


def test_a_ledger_that_cannot_be_read_says_the_cap_cannot_be_computed(svc, monkeypatch):
    def boom(self, j):
        raise RuntimeError("x")
    monkeypatch.setattr(cap.ApplyReply, "_billed", boom)
    r = card(svc)["card"]["readers"]
    assert r["auto"] is False and r["reason"] == "the readers' cap cannot be computed"


# ---- the reading limit ---------------------------------------------------------------------------------------------------

def audit_line(svc, **kw):
    svc.actions.audit(**{"attempt": "confirm", "job": J1, **kw})


def test_two_earlier_readings_or_one_automatic_run_and_one_reading_stop_the_automatic_run(svc):
    ja.standalone(svc)
    audit_line(svc, action="patch_read_run")
    assert ja.approve(svc)[1]["card"]["readers"]["auto"] is True            # one reading: the automatic run is the second
    audit_line(svc, action="patch_read_run")
    r = ja.approve(svc)[1]["card"]["readers"]
    assert r["auto"] is False and "twice" in r["reason"]


def test_an_automatic_approval_counts_as_one_reading_for_the_manual_limit_whether_or_not_it_ran(svc):
    ja.standalone(svc)
    audit_line(svc, action="job_approve", readers_auto=True)
    assert svc.actions.apply_reply.reads_today(J1, t.NOW) == 1
    audit_line(svc, action="patch_read_run")
    assert svc.actions.apply_reply.reads_today(J1, t.NOW) == 2
    assert ja.approve(svc)[1]["card"]["readers"]["auto"] is False


def test_an_approval_without_the_mark_another_job_or_an_old_line_does_not_count(svc):
    ja.standalone(svc)
    audit_line(svc, action="job_approve")
    audit_line(svc, action="job_approve", readers_auto=True, job="j20261115_999999_zzzz")
    svc.actions.audit(action="job_approve", attempt="confirm", job=J1, readers_auto=True, at=t.iso(t.NOW - 25 * 3600))
    assert svc.actions.apply_reply.reads_today(J1, t.NOW) == 0


# ---- the money -------------------------------------------------------------------------------------------------------------

def test_the_readers_money_is_counted_for_a_start_the_cap_books_and_it_is_in_the_audit_line(svc):
    out = card(svc)
    assert out["card"]["outside_window"] is False and out["exposure_usd"] == 0.2
    svc.confirm(out["token"])
    rec = [r for r in svc.audit() if r.get("action") == "job_approve" and r.get("attempt") == "confirm"][0]
    assert rec["usd"] == 0.2 and rec["readers_auto"] is True and rec["readers_cap_usd"] == 0.2


def test_an_outside_start_counts_the_agent_cap_and_the_readers(svc):
    out = card(svc, booked=False)
    c = out["card"]
    assert c["outside_window"] is True and out["exposure_usd"] == pytest.approx(c["agent_cap_usd"] + 0.2)


def test_a_card_without_the_automatic_run_has_no_mark_in_the_audit(svc):
    svc.actions.environ = {**svc.actions.environ, ca.READER_KEY_ENV: "/keys/other"}
    svc.confirm(card(svc)["token"])
    rec = [r for r in svc.audit() if r.get("action") == "job_approve" and r.get("attempt") == "confirm"][0]
    assert "readers_auto" not in rec and "readers_cap_usd" not in rec and rec["usd"] == 0.0


def test_the_daily_cap_refuses_an_approval_whose_readers_would_pass_it_and_allows_it_without_them(svc):
    ja.standalone(svc)
    before = svc.actions.exposure()
    svc.actions.cfg["chat"]["daily_cap_usd"] = before + 0.1                     # room for 0.1, the readers need 0.2
    status, out = ja.approve(svc)
    assert status == 403 and "cap" in json.dumps(out).lower() and svc.spawner.calls == []
    svc.actions.environ = {**svc.actions.environ, ca.READER_KEY_ENV: "/keys/other"}      # no readers: the approval adds nothing, as before
    status, out = ja.approve(svc)
    assert status == 200 and out["exposure_usd"] == 0.0


def test_the_digest_covers_the_readers_block_so_a_changed_cap_needs_a_new_card(svc):
    out = card(svc)
    svc.actions.cfg.setdefault("chat", {})["patch_read_cap_usd"] = 0.9               # the card a confirm rebuilds is another card
    status, _res = svc.confirm(out["token"])
    assert status == 409 and svc.spawner.calls == []


# ---- the steps ---------------------------------------------------------------------------------------------------------------

def step_of(svc):
    out = svc.request("GET", f"/api/manager/{st.m.JOB}")[1]["topic_steps"]
    return out[0]


def readers_state(svc, state, running):
    st.handoff(svc, st.ISS, st.CODE, state=state)
    st.link_issue(svc, st.ISS)
    if running:
        svc.spawner.busy_ids.add(st.CODE)
        svc.spawner.readers_ids.add(st.CODE)


@pytest.fixture
def ssvc(tmp_path):
    s = t.Service(tmp_path, cfg=st.m.config())
    st.m.make_session(s.jobs, conversation=[st.p2.HUMAN, st.p2.turn_of(route="issue", repo="argus-viewer", text="x" * 30)])
    yield s
    s.stop()


def test_while_the_agent_runs_with_the_readers_following_the_step_says_so_and_not_otherwise(ssvc):
    readers_state(ssvc, "AGENT_RUNNING", True)
    assert step_of(ssvc)["text"] == cs.AGENT_WITH_READERS
    ssvc.spawner.readers_ids.clear()
    assert step_of(ssvc)["text"] == cs.CODE_SENTENCE["AGENT_RUNNING"]
    ssvc.spawner.readers_ids.add(st.CODE)
    ssvc.spawner.busy_ids.clear()                                              # a restart: the child and its flag are gone
    assert step_of(ssvc)["text"] == cs.CODE_SENTENCE["AGENT_RUNNING"]


def test_while_the_readers_read_the_step_says_so_and_offers_no_card(ssvc):
    readers_state(ssvc, "REVIEW_READY", True)
    n = step_of(ssvc)
    assert n["text"] == cs.READERS_READING and n["act"] is None


def test_a_review_ready_job_not_being_read_still_offers_the_readers_card(ssvc):
    readers_state(ssvc, "REVIEW_READY", False)
    n = step_of(ssvc)
    assert n["text"] == cs.CODE_SENTENCE["REVIEW_READY"] and n["act"] == "patch_read_run"


def test_final_readings_end_the_readers_card_and_offer_the_install_card_below(ssvc, monkeypatch):      # SPEC_FOREMAN_APPLY 3.1
    readers_state(ssvc, "REVIEW_READY", False)
    monkeypatch.setattr(cap.ApplyReply, "_install", lambda self, j: ({"patch_read_kind": "ok"}, b"", ""))
    n = step_of(ssvc)
    assert n["text"] == cs.READ_DONE and n["act"] == "install" and "Decisions" not in n["text"] and "apply" not in n["text"].lower()


def test_a_manual_run_or_an_install_going_gives_no_card_and_says_so(ssvc, monkeypatch):
    readers_state(ssvc, "REVIEW_READY", False)
    ssvc.spawner.busy_ids.add(st.CODE)                                            # busy, but not the automatic readers
    monkeypatch.setattr(cap.ApplyReply, "_install", lambda self, j: ({"patch_read_kind": "ok"}, b"", ""))
    n = step_of(ssvc)
    assert n["text"] == cs.RUN_GOING and n["act"] is None


@pytest.mark.parametrize("state", ["APPLIED", "REJECTED", "AGENT_RUNNING", "REVIEW_INVALID", "AWAITING_APPROVAL", "DRAFTING", "AGENT_FAILED"])
def test_the_install_act_is_only_for_review_ready_with_final_readings(ssvc, monkeypatch, state):
    monkeypatch.setattr(cap.ApplyReply, "_install", lambda self, j: ({"patch_read_kind": "ok"}, b"", ""))
    readers_state(ssvc, state, False)
    assert step_of(ssvc)["act"] != "install"


def test_a_reading_that_is_not_final_keeps_the_readers_card(ssvc, monkeypatch):
    readers_state(ssvc, "REVIEW_READY", False)
    monkeypatch.setattr(cap.ApplyReply, "_install", lambda self, j: ({"patch_read_kind": None}, b"", ""))
    assert step_of(ssvc)["act"] == "patch_read_run"


def test_only_a_few_jobs_per_list_read_an_install_card(ssvc, monkeypatch):
    calls = []
    monkeypatch.setattr(cap.ApplyReply, "_install", lambda self, j: calls.append(j) or ({"patch_read_kind": "ok"}, b"", ""))
    for i in range(cs.FINALS_MAX + 3):
        iss, code = f"j20261115_25{i:02d}00_a{i:03d}", f"j20261115_26{i:02d}00_b{i:03d}"
        st.handoff(ssvc, iss, code, state="HANDED_OFF") if False else st.handoff(ssvc, iss, code)
        p = ssvc.jobs / code / "job.json"
        d = json.loads(p.read_text())
        d["state"] = "REVIEW_READY"
        p.write_text(json.dumps(d))
        st.link_issue(ssvc, iss)
    ssvc.request("GET", f"/api/manager/{st.m.JOB}")
    assert len(calls) == cs.FINALS_MAX


def test_an_install_card_that_cannot_be_read_keeps_the_plain_sentence(ssvc, monkeypatch):
    readers_state(ssvc, "REVIEW_READY", False)

    def boom(self, j):
        raise RuntimeError("x")
    monkeypatch.setattr(cap.ApplyReply, "_install", boom)
    assert step_of(ssvc)["text"] == cs.CODE_SENTENCE["REVIEW_READY"]


# ---- F57: a reading run in which no model call succeeded does not use up the day's reads ---------------------------------------------------------------

def ledger_runs(svc, runs, ts0=None):
    """A readings ledger of runs: each run is a list of llm_call statuses; one patch_context starts it. ts0: the time of the first run (default: a minute before the service's clock)."""
    ts = (t.NOW - 60) if ts0 is None else ts0
    lines = []
    for statuses in runs:
        lines.append(json.dumps({"event": "patch_context", "ts": ts}))
        for st_ in statuses:
            lines.append(json.dumps({"event": "llm_call", "ts": ts + 1, "status": st_}))
        ts += 120
    (svc.jobs / J1 / "patch_read_ledger.jsonl").write_text("\n".join(lines) + "\n")


def attempts(svc, n, action="patch_read_run"):
    for _ in range(n):
        audit_line(svc, action=action)


def test_two_failed_runs_leave_the_reads_of_the_day_untouched(svc):                       # the real case: 404 "No endpoints found that satisfy the max price", twice
    ja.standalone(svc)
    attempts(svc, 2)
    ledger_runs(svc, [["error"], ["error"]])
    assert svc.actions.apply_reply.reads_today(J1, t.NOW) == 0


def test_a_run_with_one_good_call_counts_even_when_the_other_call_failed(svc):
    ja.standalone(svc)
    attempts(svc, 2)
    ledger_runs(svc, [["ok", "error"], ["error"]])
    assert svc.actions.apply_reply.reads_today(J1, t.NOW) == 1


def test_good_runs_count_as_before(svc):
    ja.standalone(svc)
    attempts(svc, 2)
    ledger_runs(svc, [["ok", "ok"], ["ok", "ok"]])
    assert svc.actions.apply_reply.reads_today(J1, t.NOW) == 2


def test_a_failed_run_older_than_a_day_is_not_taken_off(svc):
    ja.standalone(svc)
    attempts(svc, 1)
    ledger_runs(svc, [["error"]], ts0=t.NOW - 25 * 3600)
    assert svc.actions.apply_reply.reads_today(J1, t.NOW) == 1


def test_a_run_that_produced_no_model_call_at_all_counts_as_failed(svc):
    ja.standalone(svc)
    attempts(svc, 1)
    ledger_runs(svc, [[]])
    assert svc.actions.apply_reply.reads_today(J1, t.NOW) == 0


def test_the_count_never_goes_below_zero(svc):
    ja.standalone(svc)
    ledger_runs(svc, [["error"], ["error"], ["error"]])                                     # no audit lines (runs from the terminal): the audit says 0
    assert svc.actions.apply_reply.reads_today(J1, t.NOW) == 0


@pytest.mark.parametrize("content", [None, "{not json\n", "[1,2]\nnull\n"])
def test_a_ledger_that_is_missing_or_hostile_takes_nothing_off(svc, content):
    ja.standalone(svc)
    attempts(svc, 2)
    p = svc.jobs / J1 / "patch_read_ledger.jsonl"
    if content is not None:
        p.write_text(content)
    assert svc.actions.apply_reply.reads_today(J1, t.NOW) == 2


def test_a_ledger_that_is_a_link_takes_nothing_off(svc, tmp_path):
    import os
    ja.standalone(svc)
    attempts(svc, 2)
    other = tmp_path / "elsewhere.jsonl"
    other.write_text(json.dumps({"event": "patch_context", "ts": t.NOW - 60}) + "\n")
    os.symlink(other, svc.jobs / J1 / "patch_read_ledger.jsonl")
    assert svc.actions.apply_reply.reads_today(J1, t.NOW) == 2


def test_after_two_failed_runs_the_readers_card_is_built_again_and_the_automatic_run_is_offered(svc, monkeypatch):
    monkeypatch.setattr(cap.ApplyReply, "_billed", lambda self, j: (0.0, True))                 # the money side is not what is tested here
    ja.standalone(svc)
    attempts(svc, 2)
    ledger_runs(svc, [["error"], ["error"]])
    assert ja.approve(svc)[1]["card"]["readers"]["auto"] is True
    attempts(svc, 2)
    ledger_runs(svc, [["ok", "ok"], ["ok", "ok"], ["error"], ["error"]])
    assert ja.approve(svc)[1]["card"]["readers"]["auto"] is False                             # four attempts, two failed: two good reads: the day's limit


def test_the_hy4_flash_price_pin_is_the_endpoints_current_price_and_reaches_the_request():
    from router import patch_trial as pt
    from runner import load_config
    ref, price, upstream = pt.MODELS["hy4flash"]
    assert ref == "openrouter:tencent/hy4-flash" and price == {"input": 0.07, "output": 0.281} and upstream == ["tencent/fp8"]
    cfg, _r = pt._prepare(load_config(), "hy4flash", 0.2, 5000, None)
    assert cfg["prices"][ref] == {"input": 0.07, "output": 0.281} and cfg["gateway_models"][ref] == {"upstream": ["tencent/fp8"]}
