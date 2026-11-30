"""F58 (SPEC_GATE_H_ACK rev 1): `queue go --ack-items` stores the issues the person ticked at Run queue; the install card's (h) is not applicable for an item of a PRD queue with no new-behaviour example when
that item is in the list (or the queue is one of the three approved before the list existed). Real files; the CLI and the chat's argv are recorders."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import test_approve_code as tac  # noqa: E402
import test_chat_actions as t  # noqa: E402
from router import examples_read as er  # noqa: E402
from router import job as rj  # noqa: E402
from router import queue as rq  # noqa: E402

svc = tac.svc
SUFFIX_SAME = tac.SUFFIX


# ---- rq.go and ack_items_ok ------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("ack, n, want", [([1], 2, [1]), ([2, 1], 2, [1, 2]), ([1, 2, 3], 3, [1, 2, 3]), ([], 2, None), ([0], 2, None), ([3], 2, None), ([1, 1], 2, None), ([True], 2, None),
                                          (["1"], 2, None), ("1,2", 2, None), (None, 2, None), ([1, 2, 3], 2, None), ([1.0], 2, None), ([-1], 2, None)])
def test_the_ack_list_is_distinct_issue_numbers_from_one_to_the_count_and_sorted(ack, n, want):
    assert rq.ack_items_ok(ack, n) == want


class Deps:
    def clock(self):
        return "2026-11-30T16:00:00Z"


def new_queue(tmp_path, n_items=2):
    qdir = tmp_path / "queues"
    qdir.mkdir()
    qid = "q20261130T100000Z-abcd"
    d = qdir / qid
    d.mkdir()
    items = []
    for i in range(1, n_items + 1):
        text = f"Title {i}\n\nBody {i}.\n"
        (d / f"issue-{i}.md").write_text(text)
        import hashlib
        items.append({"n": i, "issue_sha256": hashlib.sha256(text.encode()).hexdigest(), "job": None})
    q = {"id": qid, "repo": "/secret/path", "name": "athena", "base_commit": "c" * 40, "jobs_dir": str(tmp_path / "jobs"), "max_usd": 2.0, "job_cap_usd": 0.5, "environment": "athena_py312",
         "items": items, "approved": None, "closed": None}
    (d / "queue.json").write_text(json.dumps(q))
    return qdir, qid, q


def test_go_stores_the_ticked_issues_with_the_approval_and_nothing_without_them(tmp_path):
    qdir, qid, q = new_queue(tmp_path)
    rq.go(qid, sha=rq.list_sha(q), deps=Deps(), queues_dir=qdir, via="ui", ack_items=[2, 1])
    ap = json.loads((qdir / qid / "queue.json").read_text())["approved"]
    assert ap["ack_items"] == [1, 2] and ap["via"] == "ui"
    (tmp_path / "b").mkdir()
    qdir2, qid2, q2 = new_queue(tmp_path / "b")
    rq.go(qid2, sha=rq.list_sha(q2), deps=Deps(), queues_dir=qdir2, via="ui")
    assert "ack_items" not in json.loads((qdir2 / qid2 / "queue.json").read_text())["approved"]


@pytest.mark.parametrize("bad", [[], [0], [3], [1, 1], "1", [True]])
def test_a_bad_ack_list_refuses_and_approves_nothing(tmp_path, bad):
    qdir, qid, q = new_queue(tmp_path)
    before = (qdir / qid / "queue.json").read_text()
    with pytest.raises(rj.Refused, match="--ack-items"):
        rq.go(qid, sha=rq.list_sha(q), deps=Deps(), queues_dir=qdir, via="ui", ack_items=bad)
    assert (qdir / qid / "queue.json").read_text() == before


# ---- the command line ----------------------------------------------------------------------------------------------------------------------

def test_the_command_line_parses_the_list_and_refuses_a_bad_one_before_anything_is_approved(tmp_path, monkeypatch, capsys):
    import argus
    seen = {}
    monkeypatch.setattr(rq, "go", lambda qid, **kw: seen.update(kw) or {"id": qid})
    monkeypatch.setattr(rq, "status", lambda *a, **k: "status")
    base = ["--queues-dir", str(tmp_path), "--jobs-dir", str(tmp_path), "queue", "go", "q20261130T100000Z-abcd", "--sha", "a" * 12, "--via", "ui"]
    assert argus.main(base + ["--ack-items", "2,1"], deps=None) == 0 and seen["ack_items"] == [2, 1]
    seen.clear()
    assert argus.main(base) == 0 and seen["ack_items"] is None
    seen.clear()
    assert argus.main(base + ["--ack-items", "1,x"]) == 2 and seen == {} and "nothing was approved" in capsys.readouterr().err


# ---- the chat passes the tick --------------------------------------------------------------------------------------------------------------

def test_the_chat_passes_the_ticked_issues_to_queue_go_and_nothing_when_none_were_ticked():
    from router import chat_plan as cp
    src = Path(cp.__file__).read_text()
    assert '"ack": ack or None}' in src and 'tail += ["--ack-items", str(rp_["ack"])]' in src


# ---- _chat_acked ------------------------------------------------------------------------------------------------------------------------------

def q_of(**kw):
    q = {"id": "q20261130T100000Z-abcd", "repo": "/r", "name": "n", "base_commit": "c" * 40, "jobs_dir": "/j", "max_usd": 2.0, "job_cap_usd": 0.5, "environment": "e",
         "items": [{"n": 1, "issue_sha256": "a" * 64}, {"n": 2, "issue_sha256": "b" * 64}], "closed": None, "prd": {"dir": "/j/jx/prd-w1", "sha": "f" * 64}}
    q.update(kw)
    q["approved"] = {"sha": rq.list_sha(q), "via": "ui", "ack_items": [1], **({} if "approved" not in kw else kw["approved"])}
    return q


def test_an_item_in_the_list_of_a_chat_approved_queue_is_acknowledged_and_another_is_not():
    q = q_of()
    assert er._chat_acked(q, q["items"][0]) is True and er._chat_acked(q, q["items"][1]) is False


@pytest.mark.parametrize("change", [{"via": None}, {"via": "terminal"}, {"sha": "0" * 64}])
def test_without_the_chat_or_with_a_changed_list_nothing_is_acknowledged(change):
    q = q_of()
    q["approved"].update(change)
    if change.get("via") is None:
        q["approved"].pop("via")
    assert er._chat_acked(q, q["items"][0]) is False


def test_a_closed_queue_a_queue_without_a_prd_and_an_unapproved_one_acknowledge_nothing():
    for mut in ({"closed": {"at": "t"}}, {"prd": None}, {"approved": None}):
        q = q_of()
        q.update(mut)
        assert er._chat_acked(q, q["items"][0]) is False


@pytest.mark.parametrize("listed", [[], "1", [True], [1.0], ["1"], None])
def test_a_list_that_is_not_ints_acknowledges_nothing(listed):
    q = q_of()
    q["approved"]["ack_items"] = listed
    q["items"][0]["n"] = 1
    if listed is None:
        q["approved"].pop("ack_items")
    assert er._chat_acked(q, q["items"][0]) is False


def test_the_three_queues_approved_before_the_list_existed_are_acknowledged_for_every_item_and_no_other_is():
    for qid in er.LEGACY_ACKED:
        q = q_of(id=qid)
        q["approved"].pop("ack_items")
        assert er._chat_acked(q, q["items"][0]) is True and er._chat_acked(q, q["items"][1]) is True
    q = q_of(id="q20261130T160845Z-c00b")
    q["approved"].pop("ack_items")
    assert er._chat_acked(q, q["items"][0]) is False
    q = q_of(id=er.LEGACY_ACKED[0])                                                        # a list present: the list decides, not the legacy rule
    assert er._chat_acked(q, q["items"][1]) is False
    q = q_of(id=er.LEGACY_ACKED[0])
    q["approved"].pop("ack_items")
    q["approved"].pop("via")
    assert er._chat_acked(q, q["items"][0]) is False                                       # the legacy rule needs via ui too


def test_a_damaged_queue_never_raises_and_never_acknowledges():
    q = q_of()
    del q["environment"]                                                                  # list_sha reads it: the chain must not crash on this
    assert er._chat_acked(q, q["items"][0]) is False
    assert er._chat_acked({}, {}) is False and er._chat_acked(None, None) is False


def test_the_legacy_list_is_exactly_the_three_queues_of_the_chat_that_exist():
    assert len(er.LEGACY_ACKED) == 3 and all(rq.QUEUE_ID.fullmatch(x) for x in er.LEGACY_ACKED)


# ---- (h) ---------------------------------------------------------------------------------------------------------------------------------------

def acked_queue(svc, items_ack=(1,), via="ui", legacy=False, closed=None, sha_ok=True, examples=()):
    """A code job (no examples in its issue) that is item 1 of a PRD queue approved as given."""
    import hashlib
    d = tac.make(svc, examples=examples)
    job = json.loads((d / "job.json").read_text())
    text = job["inputs"]["issue"]
    qd = svc.queues / (er.LEGACY_ACKED[2] if legacy else tac.QID)
    qd.mkdir(exist_ok=True)
    (qd / "issue-1.md").write_text(text)
    q = {"id": qd.name, "repo": "/secret/path", "name": "athena", "base_commit": "c" * 40, "jobs_dir": str(svc.jobs), "max_usd": 2.0, "job_cap_usd": 0.5, "environment": "athena_py312",
         "items": [{"n": 1, "issue_sha256": hashlib.sha256(text.encode()).hexdigest(), "job": tac.CJOB}], "closed": closed,
         "prd": {"dir": str(svc.jobs / "j20261117_120000_prd1" / "prd-w1"), "sha": "a" * 64}}
    ap = {"sha": rq.list_sha(q), "at": "2026-11-30T10:00:00Z", "by": "x", "actor": "ui"}
    if via:
        ap["via"] = via
    if items_ack is not None:
        ap["ack_items"] = list(items_ack)
    if not sha_ok:
        ap["sha"] = "0" * 64
    q["approved"] = ap
    (qd / "queue.json").write_text(json.dumps(q))
    return qd


def h(svc):
    return tac.checks(tac.get(svc)[1])["h"]


def test_a_ticked_issue_of_a_chat_approved_queue_has_h_not_applicable_with_where_it_was_accepted(svc):
    acked_queue(svc)
    k = h(svc)
    assert k["ok"] is None and k["why"] == "tidak berlaku: issue antrean tanpa contoh perilaku baru; Anda menerimanya di Run queue (antrean disetujui dari chat, issue 1 tercatat)"


def test_the_card_stays_closed_only_by_what_else_is_wrong_not_by_h(svc):
    acked_queue(svc)
    c = tac.get(svc)[1]
    assert all(v["ok"] is not False for k, v in tac.checks(c).items() if k in ("h", "i"))


@pytest.mark.parametrize("kw", [{"items_ack": ()}, {"items_ack": (2,)}, {"via": None}, {"closed": {"at": "t", "note": "x"}}, {"sha_ok": False}])
def test_an_unticked_terminal_closed_or_changed_queue_keeps_h_closed(svc, kw):
    acked_queue(svc, **kw)
    k = h(svc)
    assert k["ok"] is False and "tidak ada contoh" in k["why"]


def test_a_queue_approved_before_the_list_existed_is_acknowledged_by_the_legacy_rule(svc):
    acked_queue(svc, items_ack=None, legacy=True)
    assert h(svc)["ok"] is None


def test_an_unlisted_queue_without_a_list_stays_closed(svc):
    acked_queue(svc, items_ack=None, legacy=False)
    assert h(svc)["ok"] is False


def test_an_unshowable_new_behaviour_example_still_closes_h_even_when_the_item_is_ticked(svc):
    acked_queue(svc, examples=(tac.SAME, tac.ODD_AFTER))
    k = h(svc)
    assert k["ok"] is False and k["why"] == "ada contoh yang tidak bisa ditampilkan sebagai angka: kartu cacat"


def test_a_ticked_item_with_an_unshowable_same_example_keeps_the_suffix(svc):
    acked_queue(svc, examples=(tac.ODD_SAME,))
    k = h(svc)
    assert k["ok"] is None and k["why"].endswith("1 " + SUFFIX_SAME)


def test_a_withheld_examples_block_does_not_use_the_acknowledgement(svc, monkeypatch):
    from router import approve_cards as ac
    real = ac.Approve._item

    def withheld(self, *a, **kw):
        item = real(self, *a, **kw)
        item["examples"] = {"withheld": True}
        return item
    monkeypatch.setattr(ac.Approve, "_item", withheld)
    acked_queue(svc)
    assert h(svc)["ok"] is False


def test_a_standalone_job_is_unchanged(svc):
    tac.good(svc, examples=())
    assert tac.checks(tac.get(svc)[1])["h"]["ok"] is None and "bukan item antrean PRD" in tac.checks(tac.get(svc)[1])["h"]["why"]


def test_the_chain_result_carries_chat_acked_for_the_item_and_false_for_another_issue(svc):
    acked_queue(svc)
    job = rj.open_job(tac.CJOB, svc.jobs)
    res = er.chain(job, svc.jobs, svc.queues)
    assert res["chat_acked"] is True and res["applicable"] is False


def test_a_job_whose_issue_is_not_the_items_is_not_acknowledged_and_the_chain_says_so(svc):
    qd = acked_queue(svc)
    q = json.loads((qd / "queue.json").read_text())
    q["items"][0]["issue_sha256"] = "9" * 64
    q["approved"]["sha"] = rq.list_sha(q)
    (qd / "queue.json").write_text(json.dumps(q))
    res = er.chain(rj.open_job(tac.CJOB, svc.jobs), svc.jobs, svc.queues)
    assert res["applicable"] is True and res["ok"] is False and not res.get("chat_acked")


def test_a_crash_in_the_acknowledgement_never_changes_what_argus_apply_sees(svc, monkeypatch):
    acked_queue(svc)
    monkeypatch.setattr(rq, "list_sha", lambda q: (_ for _ in ()).throw(RuntimeError("x")))
    res = er.chain(rj.open_job(tac.CJOB, svc.jobs), svc.jobs, svc.queues)
    assert not res.get("chat_acked")
