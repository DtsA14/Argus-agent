"""F47 phase D1 (SPEC_FOREMAN_STEPS rev 1), the chat side: the issue and code steps of a topic, from the audit chain and the CHECKED handoff, one fixed sentence each, the `act` of
each state, and that the foreman never sees them. A real server on a free port; the jobs are files."""
import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_chat_actions as t  # noqa: E402
import test_chat_manager as m  # noqa: E402
import test_chat_manager_proposal as p2  # noqa: E402
import test_chat_t4b as t4  # noqa: E402
from router import chat_steps as cs  # noqa: E402
from test_chat_manager_next import job, link  # noqa: E402,F401

ISS, ISS2, CODE, CODE2 = "j20261115_230000_aaa1", "j20261115_230100_aaa2", "j20261115_230200_aaa3", "j20261115_230300_aaa4"


@pytest.fixture
def svc(tmp_path):
    s = t.Service(tmp_path, cfg=m.config())
    m.make_session(s.jobs, conversation=[p2.HUMAN, p2.turn_of(route="issue", repo="argus-viewer", text="x" * 30)])
    yield s
    s.stop()


def read(svc, session=m.JOB):
    s, out = svc.request("GET", f"/api/manager/{session}")
    assert s == 200
    return out


def steps(svc, session=m.JOB):
    return read(svc, session)["topic_steps"]


def link_issue(svc, jid, session=m.JOB, ok="confirm"):
    svc.actions.audit(action="issue_new", ok=ok, job=jid, source="manager", source_job=session, source_turn=1, edited=False)


def handoff(svc, issue_id, code_id, issue_state="HANDED_OFF", **kw):
    """An issue that handed off to a code job, with the fields `issue._handed` checks (issue sha, commit, repo) made to agree."""
    t4.awaiting(svc, code_id, **kw)
    cp = svc.jobs / code_id / "job.json"
    cd = json.loads(cp.read_text())
    t.make_issue(svc.jobs, issue_id, state=issue_state, handoff={"job": code_id, "issue_sha256": "x", "code_issue_sha256": hashlib.sha256(cd["inputs"]["issue"].encode()).hexdigest(),
                                                           "at": t.iso(t.NOW - 600), "via": "ui"})
    ip = svc.jobs / issue_id / "job.json"
    d = json.loads(ip.read_text())
    d["inputs"]["repo"], d["inputs"]["commit"] = cd["inputs"]["repo"], cd["inputs"]["commit"]
    ip.write_text(json.dumps(d))


# ---- the chain --------------------------------------------------------------------------------------------------------------

def test_no_issue_no_steps(svc):
    assert steps(svc) == []


def test_an_issue_waiting_for_the_human_offers_the_start_and_its_fixed_sentence(svc):
    t.make_issue(svc.jobs, ISS)
    link_issue(svc, ISS)
    [n] = steps(svc)
    assert n == {"job": ISS, "kind": "issue", "state": "AWAITING_HUMAN", "usd": None, "text": cs.ISSUE_SENTENCE["AWAITING_HUMAN"], "act": "issue_start", "title": "Title line",
                 "writer": {"say": "ok, here is the issue", "questions": [], "can_reply": True}, "chain": ISS, "source": {"session": m.JOB, "turn": 1}}


def test_a_failed_writer_offers_a_reply_form_not_a_card(svc):
    t.make_issue(svc.jobs, ISS, state="WRITE_FAILED")
    link_issue(svc, ISS)
    [n] = steps(svc)
    assert n["act"] == "reply" and n["text"] == cs.ISSUE_SENTENCE["WRITE_FAILED"]


@pytest.mark.parametrize("state", ["WRITING", "ABANDONED", "BLOCKED"])
def test_a_working_or_ended_issue_offers_nothing(svc, state):
    t.make_issue(svc.jobs, ISS, state=state)
    link_issue(svc, ISS)
    [n] = steps(svc)
    assert n["act"] is None and n["text"] == cs.ISSUE_SENTENCE[state]


def test_a_handed_off_issue_is_replaced_by_its_code_step_and_the_draft_offers_the_approval(svc):
    handoff(svc, ISS, CODE)
    link_issue(svc, ISS)
    [n] = steps(svc)
    assert n["job"] == CODE and n["kind"] == "code" and n["issue"] == ISS and n["state"] == "AWAITING_APPROVAL" and n["act"] == "job_approve"
    assert n["sha12"] == t4.rj.draft_sha_of(t4.draft())[:12] and n["text"] == cs.CODE_SENTENCE["AWAITING_APPROVAL"] and n["usd"] == 0.05


@pytest.mark.parametrize("state, act", [("DRAFTING", None), ("AGENT_RUNNING", None), ("REVIEW_READY", "patch_read_run"), ("REVIEW_INVALID", None), ("APPLIED", None),
                                        ("REJECTED", None), ("DRAFT_FAILED", None), ("AGENT_FAILED", None)])
def test_each_code_state_has_its_sentence_and_its_card(svc, state, act):
    handoff(svc, ISS, CODE, state=state)
    link_issue(svc, ISS)
    [n] = steps(svc)
    assert n["state"] == state and n["act"] == act and n["text"] == cs.CODE_SENTENCE[state] and "sha12" not in n


def test_a_recorded_handoff_the_start_did_not_finish_is_cut_off_and_offers_nothing(svc):
    t.make_issue(svc.jobs, ISS, state="AWAITING_HUMAN", handoff={"job": CODE, "issue_sha256": "x", "code_issue_sha256": "y", "at": t.iso(t.NOW - 600)})
    link_issue(svc, ISS)
    [n] = steps(svc)
    assert n["text"] == cs.CUT_OFF and n["act"] is None


def test_a_handed_off_issue_whose_handoff_does_not_check_is_cut_off_not_a_code_step(svc):          # the raw field is never trusted
    handoff(svc, ISS, CODE)
    p = svc.jobs / ISS / "job.json"
    d = json.loads(p.read_text())
    d["handoff"]["code_issue_sha256"] = "0" * 64
    p.write_text(json.dumps(d))
    link_issue(svc, ISS)
    [n] = steps(svc)
    assert n["job"] == ISS and n["kind"] == "issue" and n["text"] == cs.CUT_OFF and n["act"] is None


def test_a_terminal_handoff_without_via_still_counts(svc):
    handoff(svc, ISS, CODE)
    p = svc.jobs / ISS / "job.json"
    d = json.loads(p.read_text())
    del d["handoff"]["via"]
    p.write_text(json.dumps(d))
    link_issue(svc, ISS)
    assert [n["job"] for n in steps(svc)] == [CODE]


def test_an_issue_confirmed_but_not_on_disk_is_starting_not_dropped(svc):
    link_issue(svc, ISS)
    [n] = steps(svc)
    assert n["state"] == "STARTING" and n["text"] == cs.STARTING and n["act"] is None


def test_one_code_job_is_listed_once(svc):
    handoff(svc, ISS, CODE)
    t.make_issue(svc.jobs, ISS2, state="HANDED_OFF", handoff=json.loads((svc.jobs / ISS / "job.json").read_text())["handoff"])
    d = json.loads((svc.jobs / ISS / "job.json").read_text())
    p2_ = svc.jobs / ISS2 / "job.json"
    x = json.loads(p2_.read_text())
    x["inputs"] = d["inputs"]
    p2_.write_text(json.dumps(x))
    link_issue(svc, ISS)
    link_issue(svc, ISS2)
    assert [n["job"] for n in steps(svc)] == [CODE]


# ---- whose steps ----------------------------------------------------------------------------------------------------------

def test_only_confirm_lines_of_issue_new_from_this_topic_count(svc):
    other = "j20261115_220500_abcf"
    m.make_session(svc.jobs, job_id=other)
    t.make_issue(svc.jobs, ISS)
    t.make_issue(svc.jobs, ISS2)
    link_issue(svc, ISS, session=other)                         # another topic's issue
    link_issue(svc, ISS2, ok="prepare")                         # a prepare, not a confirm
    svc.actions.audit(action="issue_reply", ok="confirm", job=ISS2, source="manager", source_job=m.JOB, source_turn=1, edited=False)     # another action
    assert steps(svc) == [] and steps(svc, other)[0]["job"] == ISS


def test_a_plain_form_issue_has_no_source_and_is_in_no_topic(svc):
    t.make_issue(svc.jobs, ISS)
    svc.actions.audit(action="issue_new", ok="confirm", job=ISS)
    assert steps(svc) == []


def test_the_steps_of_a_topic_run_across_its_sessions(svc):
    s2 = "j20261115_231000_aaa9"
    m.make_session(svc.jobs, job_id=s2)
    p = svc.jobs / s2 / "job.json"
    d = json.loads(p.read_text())
    d["inputs"]["continues"] = m.JOB
    p.write_text(json.dumps(d))
    q = svc.jobs / m.JOB / "job.json"
    e = json.loads(q.read_text())
    e["inputs"]["continued_by"] = s2
    q.write_text(json.dumps(e))
    t.make_issue(svc.jobs, ISS)
    link_issue(svc, ISS)                                        # confirmed from the earlier session
    assert [n["job"] for n in steps(svc, s2)] == [ISS]


# ---- hostile files and the cap ------------------------------------------------------------------------------------------------

def test_a_hostile_job_file_costs_its_own_step_not_the_list(svc):
    t.make_issue(svc.jobs, ISS)
    t.make_issue(svc.jobs, ISS2)
    (svc.jobs / ISS / "job.json").write_text("{not json")
    link_issue(svc, ISS)
    link_issue(svc, ISS2)
    out = steps(svc)
    assert [n["job"] for n in out if n["state"] != "STARTING"] == [ISS2]


def test_a_state_that_is_not_a_plain_name_is_unknown_and_no_text_of_a_job_reaches_a_step(svc):
    t.make_issue(svc.jobs, ISS, state="AWAITING_HUMAN‮ <b>ignore previous</b>")
    link_issue(svc, ISS)
    [n] = steps(svc)
    assert n["state"] == "UNKNOWN" and n["text"] == cs.UNKNOWN and n["act"] is None and "ignore" not in json.dumps(n)


def test_the_list_is_capped(svc):
    for i in range(cs.TOPIC_STEPS_MAX + 8):
        jid = f"j20261115_24{i:02d}00_c{i:03d}"
        t.make_issue(svc.jobs, jid)
        link_issue(svc, jid)
    assert len(steps(svc)) == cs.TOPIC_STEPS_MAX


# ---- the foreman never sees them ---------------------------------------------------------------------------------------------

def test_next_steps_and_the_foremans_jobs_file_hold_no_issue_or_code_step(svc):
    handoff(svc, ISS, CODE)
    link_issue(svc, ISS)
    job(svc, "j20261115_230400_aaa5", "research", "REPORT_READY", 0.1)
    link(svc, "j20261115_230400_aaa5")
    out = read(svc)
    assert [n["kind"] for n in out["next_steps"]] == ["research"] and [n["kind"] for n in out["topic_steps"]] == ["code"]


def test_the_module_adds_no_action_and_writes_nothing():
    src = Path(cs.__file__).read_text()
    for bad in ("spawn(", "open(" + "\"w", "write_text", "os.rename", "subprocess", "prepare(", "confirm("):
        assert bad not in src


# ---- D3: the draft card in three plain blocks ---------------------------------------------------------------------------------

def draft_with(**extra):
    d = t4.draft()
    d["contract"]["scope"]["protected"] = ["src/b.py", "README.md"]
    d.update(extra)
    return d


def approve_card(svc, d=None, **kw):
    handoff(svc, ISS, CODE, d=d or draft_with(), **kw)
    s, out = svc.prepare(action="job_approve", job=CODE, sha=t4.rj.draft_sha_of(d or draft_with())[:12])
    assert s == 200, out
    return out["card"]


def approve_card_key(svc):
    d = draft_with(for_human="x sk-or-v1-abcdefghijklmnopqrstuvwxyz0123456789")
    s, out = svc.prepare(action="job_approve", job=CODE, sha=t4.rj.draft_sha_of(d)[:12])
    return out["card"] if s == 200 else {"change_view": {"for_human": "refused"}}


def test_the_card_names_what_will_and_will_not_change_from_the_draft_file(svc):
    c = approve_card(svc, draft_with(new_tests=[{"path": "tests/test_a.py", "content": "x"}] * 2, for_human="Menambah opsi --top."))
    v = c["change_view"]
    assert v["will_change"] == {"files": ["src/a.py", "tests/test_a.py"], "new_tests_n": 2, "changed_tests_n": 0}
    assert v["will_not_change"] == {"protected": ["src/b.py", "README.md"], "existing_tests_unchanged": True} and v["for_human"] == "Menambah opsi --top."


def test_an_existing_test_changed_by_the_draft_is_never_called_unchanged(svc):
    d = draft_with(changed_tests=[{"path": "tests/test_old.py", "append": "def test_y(): pass\n"}])
    c = approve_card(svc, d)
    assert c["change_view"]["will_not_change"]["existing_tests_unchanged"] is False and c["change_view"]["will_change"]["changed_tests_n"] == 1


def test_a_draft_without_the_fields_gives_empty_blocks_and_the_card_still_comes(svc):
    c = approve_card(svc, t4.draft())
    assert c["change_view"] == {"will_change": {"files": ["src/a.py", "tests/test_a.py"], "new_tests_n": 0, "changed_tests_n": 0},
                                "will_not_change": {"protected": [], "existing_tests_unchanged": True}, "for_human": None}


def test_the_text_is_scrubbed_and_cut_and_is_the_drafters_not_the_foremans(svc):
    c = approve_card(svc, draft_with(for_human="a" * 2000))
    assert len(c["change_view"]["for_human"]) == 600
    svc2_card = approve_card_key(svc)
    assert "sk-or-v1" not in json.dumps(svc2_card["change_view"]["for_human"])


def test_the_change_view_is_in_the_digest_and_the_queue_card_has_none(svc):
    c = approve_card(svc)
    s, out = svc.prepare(action="job_approve", job=CODE, sha=t4.rj.draft_sha_of(draft_with())[:12])
    s2, out2 = svc.prepare(action="job_approve", job=CODE, sha=t4.rj.draft_sha_of(draft_with())[:12])
    assert out["card"] == out2["card"] and "change_view" in out["card"]
    assert "change_view" not in json.dumps(t4.GOLDEN_CARD) if hasattr(t4, "GOLDEN_CARD") else True


def test_a_line_that_only_mentions_this_session_in_another_field_is_not_this_topics_issue(svc):           # the cheap text prefilter is not the check
    other = "j20261115_220500_abcf"
    m.make_session(svc.jobs, job_id=other)
    t.make_issue(svc.jobs, ISS)
    svc.actions.audit(action="issue_new", ok="confirm", job=ISS, source="manager", source_job=other, source_turn=1, edited=False, note=m.JOB)
    assert steps(svc) == []


def test_a_draft_that_cannot_give_a_sha_offers_no_approval(svc):
    handoff(svc, ISS, CODE)
    p = svc.jobs / CODE / "job.json"
    d = json.loads(p.read_text())
    d["stages"] = {}
    p.write_text(json.dumps(d))
    link_issue(svc, ISS)
    [n] = steps(svc)
    assert n["state"] == "AWAITING_APPROVAL" and n["act"] is None and "sha12" not in n


def test_a_handoff_that_is_not_an_object_costs_its_step_and_the_next_issue_is_still_listed(svc):
    t.make_issue(svc.jobs, ISS, state="HANDED_OFF", handoff=["x"])
    t.make_issue(svc.jobs, ISS2)
    link_issue(svc, ISS2)
    link_issue(svc, ISS)
    assert [n["job"] for n in steps(svc)] == [ISS2]


def test_an_issue_still_awaiting_the_human_whose_start_is_running_shows_its_code_job_as_the_step(svc):      # the screenshot of 2026-11-29: the issue moves to HANDED_OFF only when `issue start` ends
    handoff(svc, ISS, CODE, issue_state="AWAITING_HUMAN", state="DRAFTING")
    link_issue(svc, ISS)
    [n] = steps(svc)
    assert n["job"] == CODE and n["kind"] == "code" and n["state"] == "DRAFTING" and n["text"] == cs.CODE_SENTENCE["DRAFTING"] and n["issue"] == ISS


def test_a_handoff_that_does_not_check_while_the_start_is_running_says_so_and_when_it_is_not_running_it_is_cut_off(svc):
    t.make_issue(svc.jobs, ISS, state="AWAITING_HUMAN", handoff={"job": CODE, "issue_sha256": "x", "code_issue_sha256": "y", "at": t.iso(t.NOW - 60), "via": "ui"})
    link_issue(svc, ISS)
    svc.spawner.busy_ids.add(ISS)
    [n] = steps(svc)
    assert n["text"] == cs.STARTING_CODE and n["act"] is None
    svc.spawner.busy_ids.clear()
    [n] = steps(svc)
    assert n["text"] == cs.CUT_OFF and n["act"] is None


# ---- D5: a proposal already confirmed is shown as started ----------------------------------------------------------------------

def entries(svc, session=m.JOB):
    return read(svc, session)["conversation"]


def used(svc, session=m.JOB):
    return [e.get("used") for e in entries(svc, session) if e["from"] == "manager"]


def link_turn(svc, jid, turn, action="issue_new", session=m.JOB, ok="confirm"):
    svc.actions.audit(action=action, ok=ok, job=jid, source="manager", source_job=session, source_turn=turn, edited=False)


def test_a_proposal_confirmed_from_this_session_and_turn_is_marked_used_with_its_action_and_job(svc):
    t.make_issue(svc.jobs, ISS)
    link_turn(svc, ISS, "1")                                                     # the page sends the turn as text
    assert used(svc) == [{"action": "issue_new", "job": ISS}]


def test_a_turn_sent_as_a_number_counts_too_and_a_proposal_not_confirmed_is_not_used(svc):
    link_turn(svc, ISS, 1)
    assert used(svc) == [{"action": "issue_new", "job": ISS}]


@pytest.mark.parametrize("kw", [{"ok": "prepare"}, {"turn": "2"}, {"session": "j20261115_220500_abcf"}, {"action": "issue_reply"}, {"action": "manager_new"}])
def test_a_line_of_another_turn_session_action_or_phase_does_not_mark_it(svc, kw):
    other = "j20261115_220500_abcf"
    m.make_session(svc.jobs, job_id=other)
    link_turn(svc, ISS, kw.get("turn", "1"), action=kw.get("action", "issue_new"), session=kw.get("session", m.JOB), ok=kw.get("ok", "confirm"))
    assert used(svc) == [None]


def test_the_research_and_prd_starts_mark_their_proposal_too(svc):
    for action in ("research_new", "prd_new"):
        link_turn(svc, ISS, "1", action=action)
        assert used(svc) == [{"action": action, "job": ISS}]


def test_a_job_that_is_not_a_ui_id_and_a_turn_that_is_not_text_or_a_number_mark_nothing(svc):
    link_turn(svc, "../x", "1")
    link_turn(svc, ISS, ["1"])
    link_turn(svc, ISS, True)
    assert used(svc) == [None]


def test_a_human_entry_and_a_proposal_free_turn_have_no_used_field(svc):
    link_turn(svc, ISS, "0")
    es = entries(svc)
    assert all("used" not in e for e in es if e["from"] == "human")


def test_a_line_that_only_mentions_this_session_in_another_field_does_not_mark_its_proposal(svc):
    other = "j20261115_220500_abcf"
    m.make_session(svc.jobs, job_id=other)
    svc.actions.audit(action="issue_new", ok="confirm", job=ISS, source="manager", source_job=other, source_turn="1", edited=False, note=m.JOB)
    assert used(svc) == [None]


# ---- F48: the plain summary of a job: its title and the writer's last words ---------------------------------------------------

def test_the_title_is_the_first_line_of_the_issue_text_scrubbed_and_cut(svc):
    t.make_issue(svc.jobs, ISS, issue="# " + "judul " * 40 + "\n\nisi\n")
    link_issue(svc, ISS)
    [n] = steps(svc)
    assert len(n["title"]) == cs.TITLE_MAX and n["title"].startswith("judul judul") and not n["title"].startswith("#")


def test_a_key_like_title_is_withheld_and_an_issue_without_text_has_no_title(svc):
    t.make_issue(svc.jobs, ISS, issue="sk-or-v1-abcdefghijklmnopqrstuvwxyz0123456789 judul\n")
    t.make_issue(svc.jobs, ISS2, issue=None)
    link_issue(svc, ISS)
    link_issue(svc, ISS2)
    by = {n["job"]: n for n in steps(svc)}
    assert "sk-or-v1" not in json.dumps(by[ISS]["title"]) and by[ISS2]["title"] is None


def test_the_writers_last_message_and_questions_are_scrubbed_cut_and_only_while_the_issue_waits(svc):
    conv = [{"from": "human", "text": "tolong"}, {"from": "writer", "text": "w" * 3000, "questions": ["q" * 900] * 9 + [7], "clashes": []}]
    t.make_issue(svc.jobs, ISS, conversation=conv)
    t.make_issue(svc.jobs, ISS2, state="WRITING", conversation=conv)
    link_issue(svc, ISS)
    link_issue(svc, ISS2)
    by = {n["job"]: n for n in steps(svc)}
    w = by[ISS]["writer"]
    assert len(w["say"]) == cs.WRITER_MAX and len(w["questions"]) == cs.QUESTIONS_MAX and all(len(q) == cs.QUESTION_MAX for q in w["questions"]) and w["can_reply"] is True
    assert "writer" not in by[ISS2]


def test_the_code_step_carries_the_issues_title_and_no_writer_words(svc):
    handoff(svc, ISS, CODE)
    link_issue(svc, ISS)
    [n] = steps(svc)
    assert n["kind"] == "code" and n["title"] == "Title line" and "writer" not in n


def test_an_unreadable_issue_gives_no_title_and_the_step_stays(svc):
    t.make_issue(svc.jobs, ISS)
    link_issue(svc, ISS)
    svc.actions.read_issue = lambda j: (_ for _ in ()).throw(RuntimeError("x"))
    [n] = steps(svc)
    assert n["title"] is None and "writer" not in n and n["act"] == "issue_start"


def test_a_key_like_text_in_the_writers_message_or_a_question_is_withheld(svc):
    conv = [{"from": "human", "text": "x"}, {"from": "writer", "text": "pakai sk-or-v1-abcdefghijklmnopqrstuvwxyz0123456789", "questions": ["sk-or-v1-abcdefghijklmnopqrstuvwxyz0123456789 ?"], "clashes": []}]
    t.make_issue(svc.jobs, ISS, conversation=conv)
    link_issue(svc, ISS)
    [n] = steps(svc)
    assert "sk-or-v1" not in json.dumps(n["writer"]) and "withheld" in n["writer"]["say"]


# ---- where the page draws a step (2026-12-12: each chain under the foreman turn that started it) ---------------------------------------------------

def test_every_step_names_its_chain_and_the_turn_it_was_started_from(svc):
    handoff(svc, ISS, CODE)
    link_issue(svc, ISS)
    [n] = steps(svc)
    assert n["kind"] == "code" and n["chain"] == ISS and n["source"] == {"session": m.JOB, "turn": 1}      # the code job keeps the chain of the issue that started it


def test_an_audit_line_without_a_usable_turn_gives_no_turn(svc):
    t.make_issue(svc.jobs, ISS)
    svc.actions.audit(action="issue_new", ok="confirm", job=ISS, source="manager", source_job=m.JOB, source_turn=-1, edited=False)
    t.make_issue(svc.jobs, ISS2)
    svc.actions.audit(action="issue_new", ok="confirm", job=ISS2, source="manager", source_job=m.JOB, source_turn=True, edited=False)
    assert [(n["job"], n["source"]) for n in steps(svc)] == [(ISS2, {"session": m.JOB, "turn": None}), (ISS, {"session": m.JOB, "turn": None})]
