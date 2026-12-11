"""SPEC_CASEBOOK_SYNC Rev 1: the casebook's candidates, found by a read-only scan of the jobs and queues directories. Synthetic jobs only (no repository text)."""
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from router import casebook_sync as cb  # noqa: E402
from router import job as rj  # noqa: E402

CLOCK = "2026-12-11T00:00:00Z"
DEPS = rj.Deps(clock=lambda: CLOCK)
AT = "2026-12-10T10:00:00Z"
J1, J2, J3, J4 = "j20261210_100000_aaaa", "j20261210_100100_bbbb", "j20261210_100200_cccc", "j20261210_100300_dddd"


def state(old, new, stage=None, reason=None, at=AT):
    e = {"at": at, "what": "state", "old": old, "new": new}
    if stage:
        e["stage"] = stage
    if reason is not None:
        e["reason"] = reason
    return e


def make_job(jobs, job_id, log, kind="code", state_name=None, repo="/home/ubuntu/pos-kafe", **extra):
    d = Path(jobs) / job_id
    d.mkdir(parents=True)
    (d / "job.json").write_text(json.dumps({"job": job_id, "kind": kind, "state": state_name or (log[-1]["new"] if log and isinstance(log[-1], dict) else "NEW"), "inputs": {"repo": repo}, "log": log, **extra}))
    return d


def make_queue(queues, qid, items, closed=None, name="pos-kafe"):
    d = Path(queues) / qid
    d.mkdir(parents=True)
    q = {"id": qid, "max_usd": 5.0, "job_cap_usd": 1.0, "repo": "/home/ubuntu/pos-kafe", "name": name, "base_commit": "a" * 40, "jobs_dir": "/x", "items": items}
    if closed is not None:
        q["closed"] = closed
    (d / "queue.json").write_text(json.dumps(q))
    return d


@pytest.fixture
def dirs(tmp_path):
    (tmp_path / "jobs").mkdir()
    (tmp_path / "queues").mkdir()
    return tmp_path / "jobs", tmp_path / "queues", tmp_path / "casebook"


def run(dirs):
    jobs, queues, cdir = dirs
    return cb.sync(jobs_dir=jobs, queues_dir=queues, casebook_dir=cdir, deps=DEPS)


def doc_of(dirs):
    return json.loads((dirs[2] / cb.NAME).read_text())


def ids(dirs):
    return sorted(c["id"] for c in doc_of(dirs)["candidates"])


# ---- the job signal ----------------------------------------------------------------------------------------------------------------------

def test_the_failed_and_blocked_jobs_are_found_and_the_others_are_not(dirs):
    jobs = dirs[0]
    make_job(jobs, J1, [state("AGENT_RUNNING", "AGENT_FAILED", "a1", "the agent reported a conflict with old tests and the harness confirmed")])
    make_job(jobs, J2, [state("NEW", "BLOCKED", None, "examples: example e2: its setup imports no module")])
    make_job(jobs, J3, [state("DRAFTING", "DRAFT_FAILED", "d1")])                                           # no reason
    make_job(jobs, J4, [state("AWAITING_APPROVAL", "AGENT_RUNNING", "a1"), state("AGENT_RUNNING", "REVIEW_READY", "a1"), state("REVIEW_READY", "APPLIED")])
    make_job(jobs, "j20261210_100400_eeee", [state("NEW", "HANDED_OFF")], kind="issue")                       # a success
    make_job(jobs, "j20261210_100500_ffff", [state("AGENT_RUNNING", "REVIEW_READY"), state("REVIEW_READY", "REJECTED", None, "housekeeping")])     # findings inbox / housekeeping
    r = run(dirs)
    assert r["added"] == 3 and r["open"] == 3 and r["jobs"] == 6 and r["skipped"] == 0
    assert ids(dirs) == [f"{J1}.0", f"{J2}.0", f"{J3}.0"]
    by = {c["id"]: c for c in doc_of(dirs)["candidates"]}
    assert by[f"{J1}.0"]["reason"].startswith("the agent reported a conflict with old tests") and by[f"{J1}.0"]["stage"] == "a1" and by[f"{J1}.0"]["state"] == "AGENT_FAILED"
    assert by[f"{J1}.0"]["repo"] == "pos-kafe" and by[f"{J1}.0"]["job_kind"] == "code" and by[f"{J1}.0"]["status"] == "open" and by[f"{J1}.0"]["first_seen"] == CLOCK
    assert by[f"{J3}.0"]["reason"] is None


@pytest.mark.parametrize("new", sorted(cb.FAIL_STATES))
def test_every_failure_state_of_the_set_is_a_candidate_with_or_without_a_reason(dirs, new):
    make_job(dirs[0], J1, [state("RUNNING", new, None, "why" if new != "REVIEW_INVALID" else None)])
    assert run(dirs)["added"] == 1


@pytest.mark.parametrize("old, new, found", [
    ("AWAITING_APPROVAL", "REJECTED", True), ("NEW", "ABANDONED", True), ("DRAFTING", "ABANDONED", True), ("AGENT_RUNNING", "REJECTED", True),
    ("REVIEW_READY", "REJECTED", False), ("AGENT_FAILED", "ABANDONED", False), ("DRAFT_FAILED", "REJECTED", False), ("AWAITING_HUMAN", "ABANDONED", False), (None, "REJECTED", False)])
def test_a_human_ending_is_a_candidate_only_when_unfinished_work_was_dropped(dirs, old, new, found):
    make_job(dirs[0], J1, [state(old, new, None, "gave up")])
    assert run(dirs)["added"] == (1 if found else 0)


def test_sync_is_idempotent_and_a_new_log_entry_adds_exactly_one(dirs):
    jobs = dirs[0]
    d = make_job(jobs, J1, [state("AGENT_RUNNING", "AGENT_FAILED", "a1", "r")])
    assert run(dirs)["added"] == 1 and run(dirs)["added"] == 0
    data = json.loads((d / "job.json").read_text())
    data["log"] += [state("AGENT_FAILED", "AGENT_RUNNING", "a1"), state("AGENT_RUNNING", "AGENT_FAILED", "a1", "again")]
    (d / "job.json").write_text(json.dumps(data))
    assert run(dirs)["added"] == 1 and ids(dirs) == [f"{J1}.0", f"{J1}.2"]


def test_the_job_id_is_the_directory_name_and_the_fields_are_checked(dirs):
    d = make_job(dirs[0], J1, [state("RUNNING", "AGENT_FAILED", "../x", "r", at="yesterday")], kind="a b/c", repo="/home/ubuntu/some repo")
    data = json.loads((d / "job.json").read_text())
    data["job"] = "j99999999_999999_ffff"
    (d / "job.json").write_text(json.dumps(data))
    run(dirs)
    [c] = doc_of(dirs)["candidates"]
    assert c["id"] == f"{J1}.0" and c["job"] == J1 and c["stage"] is None and c["at"] is None and c["job_kind"] is None and c["repo"] == "some repo"


# ---- hostile and damaged input (the five tests of the review) ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("log", [{"a": 1}, "text", 5, None, [1, "x", None, [], {"what": "state"}, {"what": "state", "new": ["AGENT_FAILED"]}, {"what": "state", "new": 5}]])
def test_a_log_that_is_not_a_list_of_dicts_and_entries_with_wrong_types_are_skipped(dirs, log):
    make_job(dirs[0], J1, log, state_name="X")
    r = run(dirs)
    assert r["added"] == 0 and r["jobs"] == 1


def test_wrong_typed_fields_become_null_and_the_sync_goes_on(dirs):
    make_job(dirs[0], J1, [{"what": "state", "new": "AGENT_FAILED", "old": ["x"], "stage": 5, "reason": ["a"], "at": 7}])
    run(dirs)
    [c] = doc_of(dirs)["candidates"]
    assert c["reason"] is None and c["stage"] is None and c["at"] is None and c["old"] is None


def test_a_symlinked_job_directory_a_fifo_and_a_damaged_file_are_skipped_not_followed(dirs, tmp_path):
    jobs = dirs[0]
    real = make_job(tmp_path, "j20261201_000000_0000", [state("RUNNING", "AGENT_FAILED", "a1", "r")])           # outside the jobs directory
    os.symlink(real, jobs / J1)                                                                               # a link to a job directory
    d2 = jobs / J2
    d2.mkdir()
    os.mkfifo(d2 / "job.json")                                                                                # not a regular file
    d3 = jobs / J3
    d3.mkdir()
    (d3 / "job.json").write_text("{not json")
    d4 = jobs / J4
    d4.mkdir()
    (d4 / "job.json").write_text(json.dumps({"log": [], "pad": "x" * (cb.FILE_MAX + 1)}))                     # over the size cap
    (jobs / "notes").mkdir()                                                                                  # not a job id
    r = run(dirs)
    assert r["added"] == 0 and r["skipped"] == 4 and not (dirs[2] / cb.NAME).exists()                         # nothing found: no file is written


def test_a_reason_is_cut_cleaned_and_a_key_is_withheld_even_when_a_control_character_splits_it(dirs):
    long = "x" * 5000
    make_job(dirs[0], J1, [state("RUNNING", "AGENT_FAILED", "a1", long)])
    make_job(dirs[0], J2, [state("RUNNING", "AGENT_FAILED", "a1", "bad \x1b[31mred\x1b[0m\x07 text")])
    make_job(dirs[0], J3, [state("RUNNING", "AGENT_FAILED", "a1", "the key sk-ant-abcdefgh12345678 leaked")])
    make_job(dirs[0], J4, [state("RUNNING", "AGENT_FAILED", "a1", "split sk-ant-\x00abcdefgh12345678 key")])
    run(dirs)
    by = {c["job"]: c for c in doc_of(dirs)["candidates"]}
    assert len(by[J1]["reason"]) <= cb.REASON_MAX and by[J1]["reason"].endswith("...")
    assert "\x1b" not in by[J2]["reason"] and "\x07" not in by[J2]["reason"] and "red" in by[J2]["reason"]
    assert by[J3]["reason"] == cb.fnd.WITHHELD and by[J4]["reason"] == cb.fnd.WITHHELD
    assert "sk-ant" not in (dirs[2] / cb.NAME).read_text()


# ---- the queue signal --------------------------------------------------------------------------------------------------------------------------

def item(n, job=None, retries=None):
    return {"n": n, "issue_sha256": "b" * 64, "job": job, **({"retries": retries} if retries is not None else {})}


def test_a_closed_queue_with_unfinished_items_is_one_stable_candidate_a_finished_one_is_none(dirs):
    jobs, queues, _ = dirs
    make_job(jobs, J1, [state("REVIEW_READY", "APPLIED")])
    make_queue(queues, "q20261210T080147Z-c9ad", [item(1, J1), item(2), item(3)], closed={"at": AT, "note": "two queues would race"})
    make_queue(queues, "q20261210T090000Z-aaaa", [item(1, J1)], closed={"at": AT, "note": "all done"})
    make_queue(queues, "q20261210T091000Z-bbbb", [item(1)])                                                  # open, not closed
    r = run(dirs)
    assert r["added"] == 1 and ids(dirs) == ["q20261210T080147Z-c9ad.closed"]
    c = doc_of(dirs)["candidates"][0]
    assert c["kind"] == "queue_closed" and c["unfinished"] == 2 and c["items"] == 3 and c["reason"] == "two queues would race" and c["queue"] == "q20261210T080147Z-c9ad"
    assert run(dirs)["added"] == 0                                                                           # no git, no commit in the id: nothing to change it


def test_each_recorded_retry_is_a_candidate_and_a_broken_queue_is_skipped(dirs):
    jobs, queues, _ = dirs
    make_queue(queues, "q20261210T080147Z-c9ad", [item(1, J1, retries=[{"job": J2, "spent_nano": 1, "findings": "the agent ran out of steps"}, {"job": J3, "spent_nano": 2, "findings": "again"}]), item(2)])
    bad = Path(queues) / "q20261210T080000Z-dead"
    bad.mkdir()
    (bad / "queue.json").write_text(json.dumps({"id": "other", "items": []}))
    r = run(dirs)
    assert ids(dirs) == ["q20261210T080147Z-c9ad.1.r1", "q20261210T080147Z-c9ad.1.r2"] and r["skipped"] == 0
    assert {c["reason"] for c in doc_of(dirs)["candidates"]} == {"the agent ran out of steps", "again"}


def test_a_linked_queue_directory_is_not_followed(dirs, tmp_path):
    jobs, queues, _ = dirs
    real = make_queue(tmp_path / "elsewhere", "q20261210T080147Z-c9ad", [item(1)], closed={"at": AT, "note": "n"})
    os.symlink(real, queues / "q20261210T080147Z-c9ad")
    assert run(dirs)["added"] == 0


# ---- the signature ------------------------------------------------------------------------------------------------------------------------------

def cand(reason, kind="job_failed", state_name="AGENT_FAILED"):
    return {"kind": kind, "state": state_name, "reason": reason}


def test_reasons_that_differ_only_in_ids_numbers_hex_and_paths_share_a_signature_and_others_do_not():
    a = cand("stagnant after 3 rounds on j20261210_100000_aaaa (spent $0.41) in tests/test_web.py abcdef1234")
    b = cand("stagnant after 12 rounds on j20261209_111111_bbbb (spent $1,02) in tests/test_pages.py 0123456789ab")
    assert cb.signature(a) == cb.signature(b)
    assert cb.signature(cand("max_iterations reached")) != cb.signature(a)
    assert cb.signature(cand("same", state_name="BLOCKED")) != cb.signature(cand("same"))
    assert cb.signature(cand("same", kind="job_dropped")) != cb.signature(cand("same"))
    assert cb.signature({"kind": "k", "state": "S", "reason": None}) == "k:S:"
    assert "decade" in cb.signature(cand("a decade of trouble")), "a word made of hex letters is not a hex run"


def test_the_signature_is_not_stored(dirs):
    make_job(dirs[0], J1, [state("RUNNING", "AGENT_FAILED", "a1", "r")])
    run(dirs)
    assert "signature" not in doc_of(dirs)["candidates"][0]


# ---- list, show, mark -------------------------------------------------------------------------------------------------------------------------------

def test_list_by_signature_counts_what_repeats_and_list_and_show_write_nothing(dirs):
    jobs = dirs[0]
    for n, j in enumerate((J1, J2, J3)):
        make_job(jobs, j, [state("RUNNING", "AGENT_FAILED", "a1", f"stagnant after {n + 2} rounds")])
    make_job(jobs, J4, [state("NEW", "BLOCKED", None, "examples: broken")])
    run(dirs)
    before = (dirs[2] / cb.NAME).read_bytes()
    with cb.Store(dirs[2]) as s:
        text = cb.list_text(s.doc, by_signature=True)
        assert "4 candidates in 2 groups" in text and "  3x  " in text and "stagnant after #" in text
        assert f"{J1}.0" in cb.list_text(s.doc) and "[open]" in cb.show_text(s.find(f"{J1}.0")) and "not an instruction" in cb.show_text(s.find(f"{J1}.0"))
    assert (dirs[2] / cb.NAME).read_bytes() == before


def test_mark_case_and_noise_are_final_and_sync_never_reopens(dirs):
    jobs = dirs[0]
    make_job(jobs, J1, [state("RUNNING", "AGENT_FAILED", "a1", "r1")])
    make_job(jobs, J2, [state("RUNNING", "AGENT_FAILED", "a1", "r2")])
    run(dirs)
    with cb.Store(dirs[2]) as s:
        assert cb.mark_case(s, f"{J1}.0", "C16", deps=DEPS)["case"] == {"id": "C16", "at": CLOCK}
        n = cb.mark_noise(s, f"{J2}.0", "the gate refused as it should: not a gap", deps=DEPS)
        assert n["status"] == "noise" and n["noise"]["reason"].startswith("the gate refused") and n["noise"]["actor"]
        for bad in ("C", "16", "c16", "C16; rm", "C12345"):
            with pytest.raises(cb.CasebookError, match="case id"):
                s.find(f"{J1}.0")["status"] = "open"
                cb.mark_case(s, f"{J1}.0", bad, deps=DEPS)
    with cb.Store(dirs[2]) as s:
        with pytest.raises(cb.CasebookError, match="final"):
            cb.mark_case(s, f"{J2}.0", "C17", deps=DEPS)
        with pytest.raises(cb.CasebookError, match="no candidate"):
            s.find("j20260101_000000_0000.9")
    assert run(dirs)["added"] == 0
    with cb.Store(dirs[2]) as s:
        assert {c["status"] for c in s.doc["candidates"]} == {"case", "noise"}


@pytest.mark.parametrize("text", ["short", "x" * 501, "bad \x07 control char here", "token = \"abcdefghijkl\" in the reason"])
def test_a_noise_reason_must_be_plain_text_of_10_to_500_characters_without_a_key(dirs, text):
    make_job(dirs[0], J1, [state("RUNNING", "AGENT_FAILED", "a1", "r")])
    run(dirs)
    with cb.Store(dirs[2]) as s:
        with pytest.raises(rj.Refused):
            cb.mark_noise(s, f"{J1}.0", text, deps=DEPS)
        assert s.find(f"{J1}.0")["status"] == "open"


# ---- the store ------------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("content", ["{broken", json.dumps({"version": 2, "candidates": []}), json.dumps({"version": 1, "candidates": [{"id": "bad id", "status": "open", "kind": "job_failed"}]}),
                                      json.dumps({"version": 1, "candidates": "x"})])
def test_a_damaged_or_foreign_file_is_refused_and_never_overwritten(dirs, content):
    make_job(dirs[0], J1, [state("RUNNING", "AGENT_FAILED", "a1", "r")])
    dirs[2].mkdir()
    (dirs[2] / cb.NAME).write_text(content)
    with pytest.raises(cb.CasebookError, match="damaged"):
        run(dirs)
    assert (dirs[2] / cb.NAME).read_text() == content


def test_an_oversize_file_a_linked_file_and_a_linked_directory_are_refused(dirs, tmp_path):
    make_job(dirs[0], J1, [state("RUNNING", "AGENT_FAILED", "a1", "r")])
    dirs[2].mkdir()
    (dirs[2] / cb.NAME).write_bytes(b" " * (cb.MAX_BYTES + 1))
    with pytest.raises(cb.CasebookError):
        run(dirs)
    (dirs[2] / cb.NAME).unlink()
    real = tmp_path / "real.json"
    real.write_text(json.dumps({"version": 1, "candidates": []}))
    os.symlink(real, dirs[2] / cb.NAME)
    with pytest.raises(cb.CasebookError, match="link"):
        run(dirs)
    (dirs[2] / cb.NAME).unlink()
    __import__("shutil").rmtree(dirs[2])
    os.symlink(tmp_path, dirs[2])
    with pytest.raises(cb.CasebookError):
        run(dirs)


def test_the_cap_of_2000_candidates_bites_before_the_byte_cap_and_writes_nothing(dirs):
    cands = [{"id": f"{J1}.{i}", "kind": "job_failed", "status": "open", "reason": "x" * 500, "state": "AGENT_FAILED"} for i in range(cb.MAX_CANDIDATES)]
    raw = json.dumps({"version": 1, "candidates": cands}, ensure_ascii=False, indent=1).encode()
    assert len(raw) < cb.MAX_BYTES                                                                          # the count cap, not the size, is what stops
    dirs[2].mkdir()
    (dirs[2] / cb.NAME).write_bytes(raw)
    make_job(dirs[0], J2, [state("RUNNING", "AGENT_FAILED", "a1", "one more")])
    with pytest.raises(cb.CasebookError, match="more than 2000"):
        run(dirs)
    assert (dirs[2] / cb.NAME).read_bytes() == raw


def test_two_holders_of_the_file_do_not_lose_a_candidate(dirs):
    make_job(dirs[0], J1, [state("RUNNING", "AGENT_FAILED", "a1", "r")])
    with cb.Store(dirs[2]):
        cb.fnd.LOCK_WAIT_S, old = 0.1, cb.fnd.LOCK_WAIT_S
        try:
            with pytest.raises(cb.CasebookError, match="another command"):
                run(dirs)
        finally:
            cb.fnd.LOCK_WAIT_S = old
    assert run(dirs)["added"] == 1


# ---- the command ----------------------------------------------------------------------------------------------------------------------------------

def test_the_command_syncs_lists_and_marks(dirs, capsys):
    import argus as cli
    jobs, queues, cdir = dirs
    make_job(jobs, J1, [state("AGENT_RUNNING", "AGENT_FAILED", "a1", "the agent reported a conflict with old tests and the harness confirmed")])
    base = ["--jobs-dir", str(jobs), "--queues-dir", str(queues), "casebook"]
    assert cli.main(base + ["sync"], deps=DEPS) == 0
    assert json.loads(capsys.readouterr().out)["added"] == 1
    assert cli.main(base + ["list", "--by-signature"], deps=DEPS) == 0
    assert "1 candidates in 1 groups" in capsys.readouterr().out
    assert cli.main(base + ["mark", f"{J1}.0", "--case", "C14"], deps=DEPS) == 0
    assert "case C14" in capsys.readouterr().out
    assert cli.main(base + ["mark", f"{J1}.0", "--case", "C15"], deps=DEPS) == 2
    assert "final" in capsys.readouterr().err
