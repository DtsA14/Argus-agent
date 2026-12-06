"""SPEC_K2_STEP1 Rev 1, PR 3 (R4, R6): a PRD about Argus has no plan step in the chat. Six places hide it and three builders refuse on their own. The form offers the text-only repository
to the PRD form only. A card with counts (text only) is never confirmed by the one tap. Real files in a temporary jobs directory; no model."""
import copy
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_chat_actions as t  # noqa: E402
import test_chat_cards as tc  # noqa: E402
import test_chat_plan as tp  # noqa: E402
from router import k2  # noqa: E402
from router import manager_route as mr  # noqa: E402

@pytest.fixture
def svc(tmp_path):
    s = t.Service(tmp_path, cfg={**copy.deepcopy(t.CFG), "chat": {"daily_cap_usd": 7.0}, "prd_writer": {"text_only_repos": {"argus-agent": {"path": str(tmp_path), "ref": "main"}}}})
    s.queues = tmp_path / "queues"
    s.queues.mkdir()
    s.actions.cards.queues_dir = s.queues
    s.cli = []
    s.actions.plans.run = lambda argv: (s.cli.append(argv), (0, "ok\n"))[1]
    yield s
    s.stop()
PJOB = tc.PJOB
JS = (Path(__file__).resolve().parent.parent / "router" / "chat_static" / "app.js").read_text()


def make(s, text_only=True, where="inputs", **kw):
    """The usual PRD job with a plan that would otherwise be acceptable; text_only marks it the way the writer job does (inputs) or at the top of job.json."""
    tp.setup(s, queue=False, **kw)
    p = s.jobs / PJOB / "job.json"
    d = json.loads(p.read_text())
    if text_only:
        (d["inputs"] if where == "inputs" else d).update(text_only=True)
    p.write_text(json.dumps(d))


def refused(status_body):
    s, b = status_body
    return s == 409 and b == {"refused": k2.REFUSAL}


# ---- the helper ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("data, want", [
    ({"inputs": {"text_only": True}}, True), ({"text_only": True}, True), ({"inputs": {"text_only": 1}}, True),
    ({"inputs": {"text_only": False}}, False), ({"inputs": {}}, False), ({}, False), (None, False), ("x", False), ({"inputs": "x"}, False)])
def test_job_text_only_reads_the_two_places_prd_approve_reads(data, want):
    assert k2.job_text_only(data) is want


# ---- the builders each refuse -------------------------------------------------------------------------------------

@pytest.mark.parametrize("action", ["prd_approve", "plan_accept"])
@pytest.mark.parametrize("where", ["inputs", "top"])
def test_the_plan_buttons_refuse_a_text_only_prd_and_run_nothing(svc, action, where):
    make(svc, where=where)
    out = tp.prep(svc, action)
    assert refused(out) and svc.cli == [] and svc.spawner.calls == []


def test_the_same_plan_is_fine_when_it_is_not_text_only(svc):
    make(svc, text_only=False)
    assert tp.prep(svc, "prd_approve")[0] == 200


def test_queue_go_is_refused_for_a_text_only_prd_that_somehow_has_a_pending_queue(svc):
    tp.setup(svc, queue=True)                                           # a queue tied to the plan's folder, as a hand-made or older one would be
    assert tp.prep_go(svc, ack="1,2")[0] == 200                         # the same plan and queue are fine when it is not text only
    p = svc.jobs / PJOB / "job.json"
    d = json.loads(p.read_text())
    d["inputs"]["text_only"] = True
    p.write_text(json.dumps(d))
    assert refused(tp.prep_go(svc, ack="1,2")) and svc.cli == []


def test_the_repository_name_alone_says_text_only_to_the_builders_not_only_the_flag(svc):
    make(svc, text_only=False)
    p = svc.jobs / PJOB / "job.json"
    d = json.loads(p.read_text())
    d["inputs"]["repo_name"] = "argus-agent"                            # a job made before the repository was listed, or edited by hand
    p.write_text(json.dumps(d))
    assert refused(tp.prep(svc, "prd_approve")) and refused(tp.prep(svc, "plan_accept", ack="1,2"))
    assert k2.job_text_only(d) is False and k2.job_text_only(d, svc.actions.cfg) is True      # the flag-only question stays flag-only


def test_the_state_of_the_buttons_offers_nothing_for_a_text_only_prd(svc):
    make(svc)
    assert svc.actions.plans.state(PJOB)["action"] is None and k2.REFUSAL in svc.actions.plans.state(PJOB)["why"]
    st = svc.actions.accept.state(PJOB)
    assert st["action"] is None and k2.REFUSAL in st["why"]
    make(svc, text_only=False)
    assert svc.actions.plans.state(PJOB)["action"] == "prd_approve"


def test_build_approve_refuses_on_its_own_when_facts_does_not(svc, monkeypatch):
    make(svc, text_only=False)
    plans = svc.actions.plans
    real = plans.facts

    def facts(job):
        f = real(job)
        f["data"]["inputs"]["text_only"] = True                  # facts answered; the builder's own check must still stop it
        return f
    monkeypatch.setattr(plans, "facts", facts)
    with pytest.raises(plans.Refusal) as e:
        plans.build_approve({"job": PJOB})
    assert e.value.gate == "text_only"


def test_the_accept_facts_refuse_on_their_own_when_plans_facts_does_not(svc, monkeypatch):
    make(svc, text_only=False)
    plans = svc.actions.plans
    real = plans.facts

    def facts(job):
        f = real(job)
        f["data"]["inputs"]["text_only"] = True
        return f
    monkeypatch.setattr(plans, "facts", facts)
    monkeypatch.setattr(plans, "refuse_text_only", lambda data: None)      # not even the shared helper stands in for the accept step's own call
    with pytest.raises(svc.actions.accept.Refusal) as e:
        svc.actions.accept.facts(PJOB)
    assert e.value.gate == "text_only"


def test_plan_build_refuses(svc):
    make(svc)
    with pytest.raises(svc.actions.accept.Refusal) as e:
        svc.actions.accept.build({"job": PJOB, "ack": "1,2"})
    assert e.value.gate == "text_only"


# ---- the hidden places ----------------------------------------------------------------------------------------------

def test_the_waiting_scan_never_offers_a_plan_for_a_text_only_prd(svc):
    make(svc)
    svc.actions._waiting_cache = None
    s, body = svc.request("GET", "/api/waiting")
    assert s == 200 and body["waiting"] == []
    make(svc, text_only=False)
    svc.actions._waiting_cache = None
    assert [r["id"] for r in svc.request("GET", "/api/waiting")[1]["waiting"]] == [PJOB]


def test_the_scan_filter_is_its_own_not_only_the_refusal_of_state(svc, monkeypatch):
    make(svc)
    monkeypatch.setattr(svc.actions.plans, "state", lambda job_id: {"action": "prd_approve", "why": None, "needs": [], "ack_items": []})      # a state that would offer it
    svc.actions._waiting_cache = None
    assert svc.request("GET", "/api/waiting")[1]["waiting"] == []


def test_the_listing_and_the_card_say_text_only(svc):
    make(svc)
    c = svc.actions.cards
    assert [r["text_only"] for r in c.listing()["rows"] if r["kind"] == "prd"] == [True]
    assert c.prd(PJOB)["text_only"] is True
    make(svc, text_only=False)
    assert [r["text_only"] for r in c.listing()["rows"] if r["kind"] == "prd"] == [False]
    assert c.prd(PJOB)["text_only"] is False


def test_the_topic_step_has_no_plan_act_and_a_sentence_without_a_queue(svc):
    make(svc)
    [step] = svc.actions.steps_view._prd(PJOB, set())[:1]
    assert step["act"] is None and "no plan to accept" in step["text"] and "no queue" in step["text"] and step["state"] == "AWAITING_HUMAN"
    make(svc, text_only=False)
    [step] = svc.actions.steps_view._prd(PJOB, set())[:1]
    assert step["act"] == "plan" and "accept it" in step["text"]


def test_a_failed_text_only_writer_has_no_plan_act_either(svc):
    make(svc)
    p = svc.jobs / PJOB / "job.json"
    d = json.loads(p.read_text())
    d["state"] = "WRITE_FAILED"
    p.write_text(json.dumps(d))
    assert svc.actions.steps_view._prd(PJOB, set())[0]["act"] is None


def test_next_steps_tell_the_foreman_and_the_page_there_is_no_queue(svc):
    make(svc)
    sess = "j20261203_000000_aaaa"
    svc.actions.audit(action="prd_new", ok="confirm", job=PJOB, source="manager", source_job=sess, source_turn=1, edited=False)
    [n] = svc.actions.next_steps(sess)
    assert n["state"] == mr.TEXT_ONLY_STATE and n["hint"] == "none" and "no queue" in n["text"] and "Queue tab" not in n["text"]
    make(svc, text_only=False)
    [n] = svc.actions.next_steps(sess)
    assert n["state"] == "AWAITING_HUMAN" and n["hint"] == "queue"


def test_step_hint_for_the_text_only_state():
    hint, text = mr.step_hint("prd", mr.TEXT_ONLY_STATE)
    assert hint == "none" and "no queue" in text
    assert mr.step_hint("prd", "AWAITING_HUMAN")[0] == "queue"          # the usual PRD is unchanged
    assert mr.step_hint("research", mr.TEXT_ONLY_STATE)[0] == "wait"    # only a PRD has this state


# ---- the form -----------------------------------------------------------------------------------------------------

def test_the_prd_form_offers_the_text_only_repository_and_the_issue_form_does_not(svc):
    s, body = svc.request("GET", "/api/issues")
    assert s == 200 and "argus-agent" not in body["repos"] and "argus-agent" in body["prd_repos"]
    assert set(body["repos"]) < set(body["prd_repos"])                  # every ordinary repository stays on the PRD form


def test_prd_repos_is_empty_when_the_directory_cannot_be_read(svc, monkeypatch):
    import os
    monkeypatch.setattr(os, "listdir", lambda p: (_ for _ in ()).throw(OSError("x")))
    assert svc.request("GET", "/api/issues")[1] == {"issues": [], "repos": [], "prd_repos": []}


def test_an_unreadable_config_offers_no_text_only_repository(svc, monkeypatch):
    from router import chat_actions as ca
    monkeypatch.setattr(ca, "k2", type("K", (), {"text_only_repos": staticmethod(lambda cfg: (_ for _ in ()).throw(ca.Refusal(503, "config", "x")))}))
    assert "argus-agent" not in svc.actions._prd_repo_names()


# ---- the page ---------------------------------------------------------------------------------------------------

def test_the_one_tap_never_confirms_a_card_with_counts():
    m = re.search(r"function oneTapSafe\(card\) \{.*?\n  \}", JS, re.S)
    assert m and "!card.counts" in m.group(0) and "prd_new" in m.group(0)


def test_the_prd_form_reads_prd_repos_in_prd_mode_only():
    assert '((mode === "prd" && d.prd_repos) || d.repos || [])' in JS


def test_the_note_after_a_text_only_start_names_no_queue():
    assert 'card.action === "prd_new" && card.counts ?' in JS and "there is no plan to accept and no queue" in JS


# ---- --ref never names Argus (R6) ----------------------------------------------------------------------------------

def _cfg(tmp_path):
    other = tmp_path / "other"
    other.mkdir(exist_ok=True)
    return {"issue_writer": {"repos": {"athena": {"path": str(other), "environment": "athena_py312"}}}, "prd_writer": {"text_only_repos": {"argus-agent": {"path": str(tmp_path), "ref": "main"}}}}


@pytest.mark.parametrize("name, target", [("argus-agent", "athena"), ("athena", "argus-agent")])
def test_a_reference_never_names_a_text_only_repository_either_way(tmp_path, name, target):
    from router import prd_refs
    from router import job as rj
    with pytest.raises(rj.Refused, match="not one of issue_writer.repos"):
        prd_refs.read(_cfg(tmp_path), name, target=target)


# ---- review of PR 3: the words and the reply box ----------------------------------------------------------------------

def test_the_plan_card_carries_text_only_and_the_topic_step_offers_a_reply_but_no_plan(svc):
    make(svc)
    assert svc.actions.approve.plan(PJOB)["text_only"] is True
    [step] = svc.actions.steps_view._prd(PJOB, set())[:1]
    assert step["writer"]["can_reply"] is True and step["act"] is None            # PR 4a: the writer's questions can be answered in the chat; there is still no plan to accept
    make(svc, text_only=False)
    assert svc.actions.approve.plan(PJOB)["text_only"] is False
    [step] = svc.actions.steps_view._prd(PJOB, set())[:1]
    assert step["writer"]["can_reply"] is True


def test_the_page_says_so_in_words_and_draws_the_reply_box_for_a_text_only_plan_too():
    assert 'st === "AWAITING_HUMAN" && f.text_only === true' in JS and "tidak ada antrean" in JS
    m = re.search(r'function replyBox\(id, d\) \{(.*?)\n    var ta = ', JS, re.S)
    assert m and "text_only" not in m.group(1) and 'd.state !== "AWAITING_HUMAN" && d.state !== "WRITE_FAILED"' in m.group(1)


def test_the_one_tap_also_needs_the_explicit_text_only_marker_to_be_absent():
    assert "card.text_only !== true" in JS


def test_the_accept_step_checks_the_repository_name_on_its_own(svc, monkeypatch):
    make(svc, text_only=False)
    p = svc.jobs / PJOB / "job.json"
    d = json.loads(p.read_text())
    d["inputs"]["repo_name"] = "argus-agent"
    p.write_text(json.dumps(d))
    monkeypatch.setattr(svc.actions.plans, "refuse_text_only", lambda data: None)      # the shared helper is out of the way: the accept step's own call with the config decides
    with pytest.raises(svc.actions.accept.Refusal) as e:
        svc.actions.accept.facts(PJOB)
    assert e.value.gate == "text_only"


def test_next_steps_say_a_plan_with_a_queue_is_queued_not_waiting_in_the_queue_tab(svc):
    make(svc, text_only=False)
    sess = "j20261203_000000_aaaa"
    svc.actions.audit(action="prd_new", ok="confirm", job=PJOB, source="manager", source_job=sess, source_turn=1, edited=False)
    [n] = svc.actions.next_steps(sess)
    assert n["state"] == "AWAITING_HUMAN" and n["hint"] == "queue"                       # no queue yet: unchanged
    svc.actions.cards._queue_rows = lambda derive=True: ([{"id": "q1", "prd_job": PJOB}], False)
    [n] = svc.actions.next_steps(sess)
    assert n["state"] == mr.QUEUED_STATE and n["hint"] == "none" and "Queue tab" in n["text"] and "waits" not in n["text"]
    svc.actions.cards._queue_rows = lambda derive=True: ([{"id": "q1", "prd_job": "j20261203_999999_ffff"}], False)
    [n] = svc.actions.next_steps(sess)
    assert n["state"] == "AWAITING_HUMAN"                                                # another plan's queue
    def boom(derive=True):
        raise OSError("gone")
    svc.actions.cards._queue_rows = boom
    [n] = svc.actions.next_steps(sess)
    assert n["state"] == "AWAITING_HUMAN"                                                # unreadable: the old behaviour


def test_step_hint_for_the_queued_state_and_only_for_a_prd():
    hint, text = mr.step_hint("prd", mr.QUEUED_STATE)
    assert hint == "none" and "queue was made" in text
    assert mr.step_hint("research", mr.QUEUED_STATE)[0] == "wait"
    assert mr.STATE_SHAPE.fullmatch(mr.QUEUED_STATE)
