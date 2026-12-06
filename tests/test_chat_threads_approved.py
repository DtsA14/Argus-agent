"""The jobs list says "queued" for a PRD job a queue was made from (the job itself stays AWAITING_HUMAN: there is no such state). Display only."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_chat_cards as tc  # noqa: E402
import test_chat_plan as tp  # noqa: E402

svc = tp.svc
PJOB = tc.PJOB


def row(s, job=PJOB):
    st, body = s.request("GET", "/api/threads")
    assert st == 200
    return next(t for t in body["threads"] if t["id"] == job)


def test_a_plan_with_a_queue_is_marked_approved_and_its_state_is_untouched(svc):
    tp.setup(svc)
    r = row(svc)
    assert r["state"] == "AWAITING_HUMAN" and r["queued"] is True


def test_a_plan_without_a_queue_is_not_marked(svc):
    tp.setup(svc, queue=False)
    r = row(svc)
    assert r["state"] == "AWAITING_HUMAN" and "queued" not in r


def test_a_queue_from_another_folder_does_not_mark_this_plan(svc, tmp_path):
    tp.setup(svc, queue=False)
    tc.write_queue(svc, [(tc.issue_text(), None)], approved={"sha": "x"}, prd={"sha": "a" * 64, "dir": str(tmp_path / "elsewhere" / PJOB / "prd-w1")})
    assert "queued" not in row(svc)


def test_only_a_plan_waiting_for_the_person_is_marked(svc):
    tp.setup(svc)
    tc.write_job(svc.jobs, "j20261117_090000_bbb1", kind="code", state="APPLIED", max_usd=1.0)
    assert "queued" not in row(svc, "j20261117_090000_bbb1")


def test_an_unreadable_queue_directory_means_no_label_and_no_error(svc, monkeypatch):
    tp.setup(svc)

    def boom(*a, **k):
        raise OSError("gone")
    monkeypatch.setattr(svc.actions.cards, "_queue_rows", boom)
    r = row(svc)
    assert r["state"] == "AWAITING_HUMAN" and "queued" not in r


def test_a_plan_that_is_not_waiting_is_not_marked_even_with_a_queue(svc):
    tp.setup(svc)
    path = svc.jobs / PJOB / "job.json"
    import json
    d = json.loads(path.read_text())
    d["state"] = "WRITE_FAILED"
    path.write_text(json.dumps(d))
    assert "queued" not in row(svc)


def test_a_job_of_another_kind_is_never_marked_even_if_a_queue_names_it(svc):
    tc.write_job(svc.jobs, "j20261117_090000_bbb2", kind="code", state="AWAITING_HUMAN", max_usd=1.0)
    tc.write_queue(svc, [(tc.issue_text(), None)], approved={"sha": "x"}, prd={"sha": "a" * 64, "dir": str(svc.jobs / "j20261117_090000_bbb2" / "prd-w1")})
    assert "queued" not in row(svc, "j20261117_090000_bbb2")
