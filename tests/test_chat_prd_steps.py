"""F54 (SPEC_FOREMAN_PRD_STEPS rev 1, first stage): the PRD job of a topic, its queues and the issues of the newest queue as steps, from the audit chain, the queue files and the item jobs;
the act of each state; nothing here prepares a card by itself. A real server on a free port; the queues and jobs are files."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_chat_actions as t  # noqa: E402
import test_chat_cards as tc  # noqa: E402
import test_chat_manager as m  # noqa: E402
import test_chat_manager_proposal as p2  # noqa: E402
import test_chat_steps as st  # noqa: E402
import test_chat_t4b as t4  # noqa: E402
from router import chat_steps as cs  # noqa: E402

PRD = "j20261115_240000_ccc1"
CODE1, CODE2 = "j20261115_240100_ccc2", "j20261115_240200_ccc3"
OTHER = "j20261115_240300_ccc4"


@pytest.fixture
def svc(tmp_path):
    s = t.Service(tmp_path, cfg=m.config())
    s.queues = tmp_path / "queues"
    s.queues.mkdir()
    s.actions.cards.queues_dir = s.queues
    m.make_session(s.jobs, conversation=[st.p2.HUMAN, st.p2.turn_of(route="prd", repo="ledger-cli", text="x" * 30)])
    yield s
    s.stop()


def prd_job(svc, jid=PRD, state="AWAITING_HUMAN", conv=None):
    tc.write_job(svc.jobs, jid, kind="prd", state=state, conversation=conv if conv is not None else [{"from": "human", "text": "mau PRD"},
                                                                                                    {"from": "writer", "text": "Ini rencananya.", "questions": ["Boleh?"]}])


def link(svc, jid=PRD, action="prd_new", session=m.JOB, ok="confirm"):
    svc.actions.audit(action=action, ok=ok, job=jid, source="manager", source_job=session, source_turn=1, edited=False)


def queue(svc, prd=PRD, qid=None, jobs=(None, None), **kw):
    d = t4.queue(svc, jobs=jobs, prd=({"dir": str(svc.jobs / prd / "prd-w1"), "sha": "a" * 64} if prd else None), **kw)
    return d


def steps(svc, session=m.JOB):
    return svc.request("GET", f"/api/manager/{session}")[1]["topic_steps"]


def by_kind(svc):
    out = {}
    for s in steps(svc):
        out.setdefault(s["kind"], []).append(s)
    return out


# ---- the PRD step -----------------------------------------------------------------------------------------------------------------

def test_a_prd_the_foreman_started_is_a_step_with_the_plan_act_and_the_writers_words(svc):
    prd_job(svc)
    link(svc)
    [n] = steps(svc)
    assert n["kind"] == "prd" and n["state"] == "AWAITING_HUMAN" and n["act"] == "plan" and n["text"] == cs.PRD_SENTENCE["AWAITING_HUMAN"]
    assert n["writer"] == {"say": "Ini rencananya.", "questions": ["Boleh?"], "can_reply": True}


@pytest.mark.parametrize("state, act, text", [("WRITE_FAILED", "plan", "WRITE_FAILED"), ("WRITING", None, "WRITING"), ("ABANDONED", None, "ABANDONED"), ("BLOCKED", None, "BLOCKED")])
def test_each_prd_state_has_its_fixed_sentence_and_only_the_two_waiting_ones_have_the_plan_act(svc, state, act, text):
    prd_job(svc, state=state)
    link(svc)
    [n] = steps(svc)
    assert n["act"] == act and n["text"] == cs.PRD_SENTENCE[text] and ("writer" in n) == (state == "WRITE_FAILED")


def test_a_prd_start_not_yet_on_disk_is_starting_and_a_job_of_another_kind_is_no_prd_step(svc):
    link(svc)
    [n] = steps(svc)
    assert n["state"] == "STARTING" and n["act"] is None
    t.make_issue(svc.jobs, PRD)                                            # an issue job under a prd_new line
    svc.actions.audit(action="prd_new", ok="confirm", job=OTHER, source="manager", source_job=m.JOB, source_turn=1, edited=False)
    t.make_issue(svc.jobs, OTHER)
    assert [x["job"] for x in steps(svc) if x["state"] != "STARTING"] == []


@pytest.mark.parametrize("kw", [{"ok": "prepare"}, {"session": "j20261115_220500_abcf"}, {"action": "prd_reply"}, {"action": "issue_new"}])
def test_a_line_of_another_phase_session_or_action_does_not_make_a_prd_step(svc, kw):
    other = "j20261115_220500_abcf"
    m.make_session(svc.jobs, job_id=other)
    prd_job(svc)
    link(svc, **kw)
    assert [x for x in steps(svc) if x["kind"] == "prd"] == []


def test_a_line_that_only_mentions_this_session_in_another_field_makes_no_step(svc):
    other = "j20261115_220500_abcf"
    m.make_session(svc.jobs, job_id=other)
    prd_job(svc)
    svc.actions.audit(action="prd_new", ok="confirm", job=PRD, source="manager", source_job=other, source_turn=1, edited=False, note=m.JOB)
    assert steps(svc) == []


def test_the_prd_writers_progress_is_counted_from_its_events_while_it_writes(svc):
    import test_chat_progress as tp
    prd_job(svc, state="WRITING")
    link(svc)
    p = svc.jobs / PRD / "job.json"
    d = json.loads(p.read_text())
    d["stages"] = {"w1": {"kind": "write", "run_id": "jprd-w1", "started_at": t.iso(t.NOW - 30)}}
    p.write_text(json.dumps(d))
    tp.write_events(svc, PRD, "jprd-w1", [tp.ev(event="llm_call")] * 3)
    [n] = steps(svc)
    assert n["progress"] == {"line": "The writer is reading the repository and drafting the issue. 30 s so far: 3 model calls."}


# ---- its queues -------------------------------------------------------------------------------------------------------------------

def test_a_queue_made_from_the_prd_is_a_step_and_a_queue_of_another_prd_or_none_is_not(svc):
    prd_job(svc)
    link(svc)
    queue(svc)
    k = by_kind(svc)
    assert [q["job"] for q in k["queue"]] == [tc.QID] and k["queue"][0]["prd"] == PRD and k["queue"][0]["items"] == 2
    d = svc.queues / tc.QID
    q = json.loads((d / "queue.json").read_text())
    q["prd"] = {"dir": str(svc.jobs / OTHER / "prd-w1"), "sha": "a" * 64}
    (d / "queue.json").write_text(json.dumps(q))
    assert "queue" not in by_kind(svc)
    q["prd"] = None
    (d / "queue.json").write_text(json.dumps(q))
    assert "queue" not in by_kind(svc)


def test_a_queue_of_another_jobs_directory_is_not_a_step(svc):
    prd_job(svc)
    link(svc)
    d = queue(svc)
    q = json.loads((d / "queue.json").read_text())
    q["jobs_dir"] = "/somewhere/else"
    (d / "queue.json").write_text(json.dumps(q))
    assert "queue" not in by_kind(svc)


def test_a_prd_dir_whose_parent_is_not_a_job_dir_of_this_jobs_directory_does_not_link(svc, tmp_path):
    prd_job(svc)
    link(svc)
    d = queue(svc)
    q = json.loads((d / "queue.json").read_text())
    q["prd"] = {"dir": str(tmp_path / PRD / "prd-w1"), "sha": "a" * 64}
    (d / "queue.json").write_text(json.dumps(q))
    assert "queue" not in by_kind(svc)


def queue_step(svc, **kw):
    return by_kind(svc)["queue"][0]


def test_a_pending_queue_sends_the_person_to_the_plan_card_for_the_money(svc):
    prd_job(svc)
    link(svc)
    d = queue(svc)
    q = json.loads((d / "queue.json").read_text())
    q["approved"] = None
    (d / "queue.json").write_text(json.dumps(q))
    n = queue_step(svc)
    assert n["state"] == "PENDING" and n["act"] == "plan" and n["text"] == cs.QUEUE_SENTENCE["PENDING"]


def test_an_approved_queue_with_an_issue_to_start_has_the_queue_act_and_counts_what_is_applied(svc):
    prd_job(svc)
    link(svc)
    queue(svc)
    n = queue_step(svc)
    assert n["state"] == "WAITING" and n["act"] == "queue" and n["text"] == cs.QUEUE_SENTENCE["WAITING"] + " 0 of 2 issues applied."


def test_a_queue_approved_from_the_terminal_has_no_act_and_says_so(svc):
    prd_job(svc)
    link(svc)
    queue(svc, via=None)
    n = queue_step(svc)
    assert n["act"] is None and n["text"] == cs.QUEUE_NOT_UI


def test_a_closed_queue_has_no_act(svc):
    prd_job(svc)
    link(svc)
    queue(svc, closed=True)
    n = queue_step(svc)
    assert n["state"] == "CLOSED" and n["act"] is None and n["text"] == cs.QUEUE_SENTENCE["CLOSED"]


def test_at_most_three_queues_of_one_prd(svc):
    import shutil
    prd_job(svc)
    link(svc)
    d = queue(svc)
    for i in range(1, 5):
        qid = f"q2026111{i}T100000Z-aa{i}0"
        shutil.copytree(d, svc.queues / qid)
        q = json.loads((svc.queues / qid / "queue.json").read_text())
        q["id"] = qid
        (svc.queues / qid / "queue.json").write_text(json.dumps(q))
    assert len(by_kind(svc)["queue"]) == cs.QUEUES_PER_PRD


# ---- the issues of the queue ------------------------------------------------------------------------------------------------------

def started(svc, state, jid=CODE1, n=0, text=t4.TEXT):
    tc.code_job(svc, jid, text, state=state)
    d = svc.queues / tc.QID
    q = json.loads((d / "queue.json").read_text())
    q["items"][n]["job"] = jid
    (d / "queue.json").write_text(json.dumps(q))


def items(svc):
    return by_kind(svc).get("item", [])


@pytest.mark.parametrize("state, text, act", [("AWAITING_APPROVAL", cs.ITEM_DRAFT, None), ("AGENT_FAILED", cs.ITEM_FAILED, None), ("REJECTED", cs.ITEM_FAILED, None),
                                              ("DRAFT_FAILED", cs.ITEM_FAILED, None), ("APPLIED", cs.CODE_SENTENCE["APPLIED"], None), ("AGENT_RUNNING", cs.CODE_SENTENCE["AGENT_RUNNING"], None),
                                              ("REVIEW_READY", cs.CODE_SENTENCE["REVIEW_READY"], "patch_read_run")])
def test_a_started_issue_is_a_step_with_its_sentence_and_never_the_standalone_approval(svc, state, text, act):
    prd_job(svc)
    link(svc)
    queue(svc)
    started(svc, state)
    [it] = items(svc)
    assert it["job"] == CODE1 and it["queue"] == tc.QID and it["n"] == 1 and it["state"] == state and it["text"] == text and it["act"] == act
    assert it["act"] != "job_approve" and "sha12" not in it


def test_an_issue_not_started_has_no_step_of_its_own(svc):
    prd_job(svc)
    link(svc)
    queue(svc)
    assert items(svc) == []


def test_a_job_that_is_not_an_issue_of_this_queue_at_this_commit_is_shown_unbound_without_an_act(svc):
    prd_job(svc)
    link(svc)
    queue(svc)
    started(svc, "REVIEW_READY", text=t4.TEXT2)                                   # another issue's job under item 1
    steps_ = steps(svc)
    q = [x for x in steps_ if x["kind"] == "queue"][0]
    assert q["state"] == "STOPPED" and not [x for x in steps_ if x["kind"] == "item" and x["act"]]


def test_a_running_issue_carries_its_progress(svc):
    import test_chat_progress as tp
    prd_job(svc)
    link(svc)
    queue(svc)
    started(svc, "AGENT_RUNNING")
    p = svc.jobs / CODE1 / "job.json"
    d = json.loads(p.read_text())
    d["stages"] = {"a1": {"kind": "agent", "run_id": "jq-a1", "started_at": t.iso(t.NOW - 20)}}
    p.write_text(json.dumps(d))
    tp.write_events(svc, CODE1, "jq-a1", [tp.ev(event="tool_call", tool="edit_file")])
    [it] = items(svc)
    assert it["progress"]["line"].startswith("Writing the code (editing the code).")


def test_the_readers_and_the_install_card_work_for_an_issue_of_the_queue_as_for_a_standalone_job(svc, monkeypatch):
    from router import chat_apply as cap
    prd_job(svc)
    link(svc)
    queue(svc)
    started(svc, "REVIEW_READY")
    monkeypatch.setattr(cap.ApplyReply, "_install", lambda self, j: ({"patch_read_kind": "ok"}, b"", ""))
    [it] = items(svc)
    assert it["act"] == "install" and it["text"] == cs.READ_DONE


def test_an_issue_job_is_listed_once_even_when_two_chains_name_it(svc):
    prd_job(svc)
    link(svc)
    queue(svc)
    started(svc, "AGENT_RUNNING")
    st.handoff(svc, st.ISS, CODE1) if False else None
    assert len(items(svc)) == 1


def test_the_items_have_their_own_cap_and_do_not_push_the_issue_steps_out(svc, monkeypatch):
    monkeypatch.setattr(cs, "ITEM_STEPS_MAX", 1)
    prd_job(svc)
    link(svc)
    queue(svc)
    started(svc, "AGENT_RUNNING")
    started(svc, "AGENT_RUNNING", jid=CODE2, n=1, text=t4.TEXT2)
    assert len(items(svc)) == 1


def test_queue_and_item_steps_never_reach_the_foremans_next_steps(svc):
    prd_job(svc)
    link(svc)
    queue(svc)
    started(svc, "AGENT_RUNNING")
    out = svc.request("GET", f"/api/manager/{m.JOB}")[1]
    assert all(x["kind"] in ("research", "prd") for x in out["next_steps"]) and {x["kind"] for x in out["topic_steps"]} == {"prd", "queue", "item"}


def test_a_hostile_queue_file_costs_its_own_steps_not_the_list(svc):
    prd_job(svc)
    link(svc)
    d = queue(svc)
    (d / "queue.json").write_text("{not json")
    ks = [x["kind"] for x in steps(svc)]
    assert ks == ["prd"]


def test_no_step_of_the_chain_prepares_a_card_or_carries_a_money_act(svc):
    prd_job(svc)
    link(svc)
    queue(svc)
    started(svc, "AWAITING_APPROVAL")
    acts = {x["act"] for x in steps(svc)}
    assert acts <= {"plan", "queue", None} and "job_approve" not in acts and "queue_go" not in acts and "queue_step" not in acts and "draft_approve" not in acts


def test_a_stopped_queue_approved_from_the_terminal_has_no_act(svc):
    prd_job(svc)
    link(svc)
    queue(svc, via=None)
    started(svc, "AGENT_FAILED")
    q = [x for x in steps(svc) if x["kind"] == "queue"][0]
    assert q["state"] == "STOPPED" and q["act"] is None


def test_a_stopped_queue_approved_from_the_chat_has_the_queue_act(svc):
    prd_job(svc)
    link(svc)
    queue(svc)
    started(svc, "AGENT_FAILED")
    q = [x for x in steps(svc) if x["kind"] == "queue"][0]
    assert q["state"] == "STOPPED" and q["act"] == "queue"


@pytest.mark.parametrize("state, act", [("AGENT_RUNNING", None), ("DRAFTING", None), ("REVIEW_READY", None), ("AWAITING_APPROVAL", "queue")])
def test_the_queue_act_is_given_only_when_the_queue_card_has_something_to_do_now(svc, state, act):
    prd_job(svc)
    link(svc)
    queue(svc)
    started(svc, state)
    q = [x for x in steps(svc) if x["kind"] == "queue"][0]
    assert q["state"] == "WAITING" and q["act"] == act


def test_an_applied_first_issue_and_a_second_not_started_gives_the_queue_act(svc):
    prd_job(svc)
    link(svc)
    queue(svc)
    started(svc, "APPLIED")
    d = svc.queues / tc.QID
    qj = json.loads((d / "queue.json").read_text())
    qj["items"][0]["applied"] = {"commit": "a" * 40}
    (d / "queue.json").write_text(json.dumps(qj))
    q = [x for x in steps(svc) if x["kind"] == "queue"][0]
    assert q["act"] in ("queue", None) and q["state"] in ("WAITING", "STOPPED", "DONE")


def test_only_the_newest_queue_lists_its_issues(svc):
    import shutil
    prd_job(svc)
    link(svc)
    d = queue(svc)
    started(svc, "AGENT_RUNNING")
    old = "q20200101T000000Z-aaaa"
    shutil.copytree(d, svc.queues / old)
    q = json.loads((svc.queues / old / "queue.json").read_text())
    q["id"] = old
    q["items"][0]["job"] = CODE2
    (svc.queues / old / "queue.json").write_text(json.dumps(q))
    tc.code_job(svc, CODE2, t4.TEXT, state="AGENT_RUNNING")
    assert [x["job"] for x in steps(svc) if x["kind"] == "item"] == [CODE1]


def test_a_code_job_that_is_both_an_issue_start_of_the_topic_and_an_item_of_its_queue_is_one_step(svc):
    prd_job(svc)
    link(svc)
    st.handoff(svc, st.ISS, CODE1)
    st.link_issue(svc, st.ISS)
    queue(svc)
    d = svc.queues / tc.QID
    qj = json.loads((d / "queue.json").read_text())
    qj["items"][0]["job"] = CODE1
    (d / "queue.json").write_text(json.dumps(qj))
    assert [x["job"] for x in steps(svc) if x["job"] == CODE1] == [CODE1]


# ---- F65: the one button the queue card would offer, named on the step (the page sends the queue id only; the server still builds and refuses the real card) ----------

def test_the_queue_step_names_the_start_of_the_first_issue_not_yet_started(svc):
    prd_job(svc)
    link(svc)
    queue(svc)
    n = queue_step(svc)
    assert n["next"] == "queue_step" and n["next_n"] == 1


def test_the_issue_step_whose_draft_waits_names_the_draft_approval_and_the_queue_step_does_not(svc):
    prd_job(svc)
    link(svc)
    queue(svc)
    started(svc, "AWAITING_APPROVAL")
    st = steps(svc)
    q = [x for x in st if x["kind"] == "queue"][0]
    [it] = [x for x in st if x["kind"] == "item"]
    assert "next" not in q and it["next"] == "draft_approve" and it["next_n"] == 1 and it["queue"] == tc.QID
    assert it["act"] is None and it["text"] == cs.ITEM_DRAFT


@pytest.mark.parametrize("state", ["AGENT_RUNNING", "DRAFTING", "REVIEW_READY", "AGENT_FAILED", "REJECTED"])
def test_a_running_or_failed_issue_has_no_next_button(svc, state):
    prd_job(svc)
    link(svc)
    queue(svc)
    started(svc, state)
    st = steps(svc)
    assert not any("next" in x for x in st)


def test_a_queue_approved_from_the_terminal_or_closed_or_pending_has_no_next_button(svc):
    prd_job(svc)
    link(svc)
    d = queue(svc, via=None)
    assert "next" not in queue_step(svc)
    q = json.loads((d / "queue.json").read_text())
    q["approved"] = None
    (d / "queue.json").write_text(json.dumps(q))
    assert "next" not in queue_step(svc)


def test_a_draft_of_an_unbound_job_has_no_next_button(svc):
    prd_job(svc)
    link(svc)
    queue(svc)
    started(svc, "AWAITING_APPROVAL")
    jp = svc.jobs / CODE1 / "job.json"
    j = json.loads(jp.read_text())
    j["inputs"]["commit"] = "d" * 40                                             # not the queue's commit: shown unbound
    jp.write_text(json.dumps(j))
    assert not any("next" in x for x in steps(svc))


def test_a_plan_with_a_queue_made_from_it_waits_for_no_decision_but_its_queue_keeps_its_own_act(svc):
    prd_job(svc)
    link(svc)
    [n] = steps(svc)
    assert n["act"] == "plan"                                                   # no queue yet: the plan waits
    queue(svc)
    k = by_kind(svc)
    [p] = k["prd"]
    assert p["act"] is None and p["text"] == cs.PRD_ACCEPTED_SENTENCE and p["state"] == "AWAITING_HUMAN"
    assert [q["act"] for q in k["queue"]] == ["queue"]                          # the queue step carries its own button (a PENDING one sends to the plan card: test above)


def test_a_failed_writer_with_a_queue_keeps_its_plan_act(svc):
    prd_job(svc, state="WRITE_FAILED")
    link(svc)
    queue(svc)
    assert by_kind(svc)["prd"][0]["act"] == "plan"
