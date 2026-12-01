"""F59 (SPEC_AUTO_PATCH_READERS for the issues of a queue): the draft approval of a queue item carries the `readers` block, the argv flag, the money in the exposure, the audit line and the day's reads; the
steps of the item say so. Real files; the child is a recorder."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_chat_actions as t  # noqa: E402
import test_chat_job_approve as ja  # noqa: E402
import test_chat_manager as m  # noqa: E402
import test_chat_steps as st  # noqa: E402
import test_chat_prd_steps as tp  # noqa: E402
import test_chat_t4b as t4  # noqa: E402
from router import chat_actions as ca  # noqa: E402
from router import chat_apply as cap  # noqa: E402
from router import chat_steps as cs  # noqa: E402

J1 = t4.J1


@pytest.fixture
def svc(tmp_path):
    s = t.Service(tmp_path, cfg=t4.make_cfg())
    s.queues = tmp_path / "queues"
    s.queues.mkdir()
    s.actions.cards.queues_dir = s.queues
    real = s.spawner.spawn

    def spawn(job_id, *a, **kw):
        real(job_id, *a, **kw)
        s.spawner.busy_ids.add(job_id)
    s.spawner.spawn = spawn
    m.make_session(s.jobs, conversation=[st.p2.HUMAN, st.p2.turn_of(route="prd", repo="ledger-cli", text="x" * 30)])
    yield s
    s.stop()


def setup(svc, **qkw):
    t4.queue(svc, jobs=(J1, None), **qkw)
    t4.awaiting(svc, J1, t4.TEXT)


def card(svc):
    s, out = t4.prep(svc, "draft_approve")
    assert s == 200, out
    return out


def flag(argv):
    return argv[argv.index("--then-read-cap-usd") + 1] if "--then-read-cap-usd" in argv else None


def test_the_queue_items_draft_card_says_the_readers_follow_and_the_argv_carries_the_total_cap(svc):
    setup(svc)
    out = card(svc)
    r = out["card"]["readers"]
    assert r["auto"] is True and r["cap_usd"] == 0.2 and r["remaining_usd"] == 0.2 and "run by themselves" in r["note"]
    svc.confirm(out["token"])
    (call,) = svc.spawner.calls
    argv = call["argv"]
    assert call["job"] == t4.QID and call["readers_auto"] is True                                   # a queue's run is keyed by the queue id
    assert argv[argv.index("approve"):] == ["approve", J1, "--sha", out["card"]["draft_sha"], "--via", "ui", "--key-file", t.KEY, "--yes", "--then-read-cap-usd", "0.2"]


def test_the_readers_money_is_the_whole_exposure_of_a_queue_draft_approval_and_is_in_the_audit_line(svc):
    setup(svc)
    out = card(svc)
    assert out["exposure_usd"] == 0.2
    svc.confirm(out["token"])
    rec = [r for r in svc.audit() if r.get("action") == "draft_approve" and r.get("attempt") == "confirm"][0]
    assert rec["usd"] == 0.2 and rec["readers_auto"] is True and rec["readers_cap_usd"] == 0.2


def test_the_daily_exposure_scan_reads_the_draft_approvals_money_now(svc):
    setup(svc)
    svc.confirm(card(svc)["token"])
    assert svc.actions.steps.audited(t.NOW) == 0.2


def test_without_the_automatic_run_nothing_is_added_and_no_flag_goes(svc):
    svc.actions.environ = {**svc.actions.environ, ca.READER_KEY_ENV: "/keys/other"}
    setup(svc)
    out = card(svc)
    assert out["card"]["readers"]["auto"] is False and out["exposure_usd"] == 0.0
    svc.confirm(out["token"])
    assert flag(svc.spawner.calls[0]["argv"]) is None and svc.spawner.calls[0]["readers_auto"] is False
    rec = [r for r in svc.audit() if r.get("action") == "draft_approve" and r.get("attempt") == "confirm"][0]
    assert "readers_auto" not in rec and rec["usd"] == 0.0


def test_a_spent_cap_or_the_reading_limit_turns_the_automatic_run_off(svc, monkeypatch):
    setup(svc)
    monkeypatch.setattr(cap.ApplyReply, "_billed", lambda self, j: (0.25, True))
    assert card(svc)["card"]["readers"]["auto"] is False
    monkeypatch.setattr(cap.ApplyReply, "_billed", lambda self, j: (0.0, True))
    for _ in range(2):
        svc.actions.audit(action="patch_read_run", attempt="confirm", job=J1)
    r = card(svc)["card"]["readers"]
    assert r["auto"] is False and "twice" in r["reason"]


def test_an_automatic_queue_approval_counts_as_one_reading_for_the_day(svc):
    setup(svc)
    svc.actions.audit(action="draft_approve", attempt="confirm", job=J1, readers_auto=True)
    assert svc.actions.apply_reply.reads_today(J1, t.NOW) == 1
    svc.actions.audit(action="draft_approve", attempt="confirm", job=J1)                      # without the mark: not a reading
    assert svc.actions.apply_reply.reads_today(J1, t.NOW) == 1


def test_a_client_cannot_type_the_readers_cap(svc):
    setup(svc)
    s, out = svc.prepare(action="draft_approve", queue=t4.QID, readers_cap=2.0)
    assert s == 400 or s == 409


def test_the_digest_covers_the_readers_block(svc):
    setup(svc)
    out = card(svc)
    svc.actions.cfg.setdefault("chat", {})["patch_read_cap_usd"] = 0.9
    status, _res = svc.confirm(out["token"])
    assert status == 409 and svc.spawner.calls == []


# ---- the steps of the item ------------------------------------------------------------------------------------------------------------------

def item_setup(svc, state):
    tp.prd_job(svc)
    tp.link(svc)
    tp.queue(svc)
    tp.started(svc, state)


def item_step(svc):
    return [x for x in tp.steps(svc) if x["kind"] == "item"][0]


def test_while_the_agent_of_a_queue_item_runs_with_the_readers_following_the_step_says_so(svc):
    item_setup(svc, "AGENT_RUNNING")
    svc.spawner.busy_ids.add(t4.QID)
    svc.spawner.readers_ids.add(t4.QID)
    assert item_step(svc)["text"] == cs.AGENT_WITH_READERS
    svc.spawner.readers_ids.clear()
    assert item_step(svc)["text"] == cs.CODE_SENTENCE["AGENT_RUNNING"]


def test_while_the_readers_read_a_queue_item_the_step_has_no_card_and_says_so(svc):
    item_setup(svc, "REVIEW_READY")
    svc.spawner.busy_ids.add(t4.QID)
    svc.spawner.readers_ids.add(t4.QID)
    n = item_step(svc)
    assert n["text"] == cs.READERS_READING and n["act"] is None


def test_a_manual_run_on_the_item_job_also_gives_no_card(svc):
    item_setup(svc, "REVIEW_READY")
    svc.spawner.busy_ids.add(tp.CODE1)
    n = item_step(svc)
    assert n["text"] == cs.RUN_GOING and n["act"] is None
