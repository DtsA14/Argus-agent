"""SPEC_PRD_ROOM Rev 1: the PRD room's data (`Cards.prd_room`, GET /api/prd-room/<id>). Real files in a temporary jobs and queues directory and a real
server on a free port, as test_chat_cards.py; no model, no Docker, no process."""
import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_chat_actions import HOST, Service  # noqa: E402
from test_chat_cards import AFTER, IJOB, PJOB, QID, SAME, code_job, issue_text, stored_for, write_job  # noqa: E402

from router import cards as rcards  # noqa: E402
from router import example_gate as eg  # noqa: E402
from router import prd as rp  # noqa: E402

CJ1, CJ2, CJ3 = "j20261117_100200_cccc", "j20261117_100300_dddd", "j20261117_100500_eeee"
QOLD = "q20261117T090000Z-0001"


@pytest.fixture
def svc(tmp_path):
    s = Service(tmp_path)
    s.queues = tmp_path / "queues"
    s.queues.mkdir()
    s.actions.cards.queues_dir = s.queues
    yield s
    s.stop()


def room(s, job=PJOB, **headers):
    return s.request("GET", f"/api/prd-room/{job}", headers=headers or None)


def folder_files(texts, prd_md=b"Goal: x.\nThe contract: y.\n"):
    files = {"PRD.md": prd_md, "issues.json": json.dumps({"items": [{"n": i} for i in range(1, len(texts) + 1)]}).encode()}
    for n, t in enumerate(texts, 1):
        files[f"issue-{n}.md"] = t.encode()
    return files


def write_turns(jobs, versions, conversation=None, **job):
    """A PRD job with one folder per version; versions: [(texts, prd_md or None)]. Returns (dir, [files])."""
    turns, all_files = [], []
    for k, (texts, prd_md) in enumerate(versions, 1):
        files = folder_files(texts, *( [prd_md] if prd_md is not None else []))
        all_files.append(files)
        turns.append({"turn": f"w{k}", "folder_sha": rp.folder_sha(files), "commit": "c" * 40, "items": len(texts), "examples": [None] * len(texts)})
    d = write_job(jobs, PJOB, kind="prd", conversation=conversation if conversation is not None else
                  [{"from": "human", "at": "2026-12-11T10:00:00Z", "text": "bikin ruang"}, {"from": "writer", "at": "2026-12-11T10:05:00Z", "text": "ok", "questions": ["satu?"]}],
                  prd_turns=turns, stages={f"w{k}": {"kind": "write", "usd": 0.05} for k in range(1, len(versions) + 1)}, **job)
    for k, files in enumerate(all_files, 1):
        f = d / f"prd-w{k}"
        f.mkdir(exist_ok=True)
        for name, data in files.items():
            (f / name).write_bytes(data)
    return d, all_files


def write_q(s, texts, qid=QID, jobs=None, files=None, **kw):
    """A queue made from the PRD folder `files` (prd.sha and prd.dir as `prd approve` writes them)."""
    d = s.queues / qid
    d.mkdir(exist_ok=True)
    entries = []
    for n, text in enumerate(texts, 1):
        (d / f"issue-{n}.md").write_text(text)
        entries.append({"n": n, "issue_sha256": hashlib.sha256(text.encode()).hexdigest(), "job": (jobs or [None] * len(texts))[n - 1]})
    q = {"id": qid, "repo": "/secret/path", "name": "athena", "base_commit": "c" * 40, "jobs_dir": str(s.jobs), "max_usd": 2.0,
         "job_cap_usd": 0.5, "environment": "athena_py312", "items": entries, "approved": None, "closed": None,
         "prd": {"sha": rp.folder_sha(files), "dir": str(s.jobs / PJOB / "prd-w1")}, **kw}
    (d / "queue.json").write_text(json.dumps(q))
    return d


T1, T2, T3 = issue_text(SAME, title="Floor the total"), issue_text(AFTER, title="Show it"), issue_text(title="Third")


# ---- 1. the journey -----------------------------------------------------------------------------------------------------------

def journey(r):
    return [s["done"] for s in r["journey"]["steps"]], r["journey"]["current"]


def test_journey_with_no_queue_is_written_only_and_waits_for_the_prd(svc):
    write_turns(svc.jobs, [([T1, T2], None)])
    status, r = room(svc)
    assert status == 200 and r["data_only"] is True and journey(r) == ([True, False, False, False], 1)
    assert r["journey"]["steps"][0]["detail"] == "$0.0500" and r["queue"] is None and r["queues"] == []
    assert [(i["status"], i["waiting_for"]) for i in r["issues"]] == [("belum_mulai", rcards.ROOM_WAIT_PRD)] * 2


def test_journey_follows_the_queue_state(svc):
    _, files = write_turns(svc.jobs, [([T1, T2], None)])
    write_q(svc, [T1, T2], files=files[0])                                                   # PENDING: made by prd approve, no money yet
    r = room(svc)[1]
    assert journey(r) == ([True, True, False, False], 2) and r["queue"]["state"] == "PENDING" and r["queue"]["same_version"] is True
    assert [i["waiting_for"] for i in r["issues"]] == [rcards.ROOM_WAIT_GO] * 2
    write_q(svc, [T1, T2], files=files[0], approved={"sha": "x", "via": "ui"})               # WAITING: item 1 can start
    r = room(svc)[1]
    assert journey(r) == ([True, True, True, False], 3) and r["queue"]["state"] == "WAITING"
    assert r["issues"][0]["waiting_for"].startswith("item 1 bisa mulai") and r["issues"][1]["waiting_for"] is None


def test_journey_done_when_every_item_is_applied(svc):
    _, files = write_turns(svc.jobs, [([T1], None)])
    code_job(svc, CJ1, T1, state="APPLIED", log=[{"what": "state", "new": "APPLIED", "commit": "e" * 40, "as_is": True}])
    write_q(svc, [T1], files=files[0], jobs=[CJ1], approved={"sha": "x"})
    r = room(svc)[1]
    assert journey(r) == ([True, True, True, True], 3) and r["issues"][0]["status"] == "terpasang" and r["issues"][0]["waiting_for"] is None


def test_journey_stopped_counts_as_running_and_a_failed_job_is_marked_stopped(svc):
    _, files = write_turns(svc.jobs, [([T1, T2], None)])
    code_job(svc, CJ1, T1, state="REJECTED")
    write_q(svc, [T1, T2], files=files[0], jobs=[CJ1, None], approved={"sha": "x"})
    r = room(svc)[1]
    assert journey(r) == ([True, True, True, False], 3) and r["queue"]["state"] == "STOPPED"
    first = r["issues"][0]
    assert first["status"] == "dikerjakan" and first["stopped"] is True and first["job_state"] == "REJECTED" and first["waiting_for"].startswith("item 1: ")
    assert r["issues"][1]["status"] == "belum_mulai" and r["issues"][1]["stopped"] is False


def test_a_closed_queue_is_skipped_for_the_newest_open_one_and_alone_gives_an_unknown_board(svc):
    _, files = write_turns(svc.jobs, [([T1], None)])
    write_q(svc, [T1], qid=QOLD, files=files[0], closed={"note": "x", "at": "t"})
    r = room(svc)[1]
    assert journey(r) == ([True, False, False, False], 1) and "antrean ditutup" in r["journey"]["steps"][1]["detail"]
    assert [(i["status"], i["waiting_for"]) for i in r["issues"]] == [("tidak_diketahui", "antrean ditutup")]
    write_q(svc, [T1], files=files[0])                                                       # a newer queue, open
    r = room(svc)[1]
    assert r["queue"]["id"] == QID and journey(r) == ([True, True, False, False], 2) and sorted(r["queues"]) == sorted([QID, QOLD])


def test_a_text_only_job_never_reaches_the_queue_steps(svc):
    write_turns(svc.jobs, [([T1], None)], text_only=True)
    r = room(svc)[1]
    assert journey(r) == ([True, False, False, False], 1)
    assert all(s["detail"] == rcards.ROOM_TEXT_ONLY for s in r["journey"]["steps"][1:])
    assert r["issues"][0]["waiting_for"] == rcards.ROOM_TEXT_ONLY and r["job"]["text_only"] is True


def test_a_job_with_no_turn_has_empty_lists_and_says_so(svc):
    write_job(svc.jobs, PJOB, kind="prd", conversation=[{"from": "human", "text": "x"}])
    r = room(svc)[1]
    assert r["versions"] == [] and r["diffs"] == [] and r["issues"] == [] and r["latest"] is None and r["why"] == "belum ada folder"
    assert journey(r) == ([False, False, False, False], 0)


def test_unknown_spent_is_never_zero(svc):
    write_turns(svc.jobs, [([T1], None)])
    j = json.loads((svc.jobs / PJOB / "job.json").read_text())
    j["stages"]["w1"]["usd"] = None
    (svc.jobs / PJOB / "job.json").write_text(json.dumps(j))
    r = room(svc)[1]
    assert r["job"]["spent"] is None and r["journey"]["steps"][0]["detail"] == "biaya tidak diketahui"


# ---- 2. the board ---------------------------------------------------------------------------------------------------------------

def test_a_queue_made_from_another_version_is_not_mapped(svc):
    _, files = write_turns(svc.jobs, [([T1], None), ([T1, T2], b"Goal: x, changed.\n")])
    write_q(svc, [T1], files=files[0], approved={"sha": "x"})                                # made from w1; w2 is newer
    r = room(svc)[1]
    assert r["queue"]["same_version"] is False and journey(r) == ([True, False, False, False], 1)
    assert [(i["status"], i["waiting_for"]) for i in r["issues"]] == [("tidak_diketahui", "antrean dari versi lain")] * 2


def test_a_changed_issue_file_of_the_queue_says_so(svc):
    _, files = write_turns(svc.jobs, [([T1, T2], None)])
    write_q(svc, [T1, T2], files=files[0], approved={"sha": "x"})
    (svc.queues / QID / "issue-2.md").write_text("edited by hand")
    r = room(svc)[1]
    assert r["issues"][1]["waiting_for"] == "berkas issue berubah"


@pytest.mark.parametrize("state,want", [("NEW", "belum_mulai"), ("ABANDONED", "belum_mulai"), ("AWAITING_APPROVAL", "dikerjakan"), ("AGENT_FAILED", "dikerjakan")])
def test_the_column_follows_the_job_state(svc, state, want):
    _, files = write_turns(svc.jobs, [([T1], None)])
    d = code_job(svc, CJ1, T1, state=state)
    if state in ("NEW", "ABANDONED"):                                                         # a job that never ran a stage
        j = json.loads((d / "job.json").read_text())
        j["stages"] = {}
        (d / "job.json").write_text(json.dumps(j))
    write_q(svc, [T1], files=files[0], jobs=[CJ1], approved={"sha": "x"})
    it = room(svc)[1]["issues"][0]
    assert it["status"] == want and it["stopped"] is (state == "AGENT_FAILED")


def test_the_waiting_line_of_item_1_is_not_given_to_item_12():
    c = rcards.Cards("/nonexistent", "/nonexistent", lambda t: t)
    q = {"state": "WAITING", "next": "item 12 bisa mulai (HEAD tidak diperiksa)"}
    assert c._room_issue(1, "t", None, q)["waiting_for"] is None
    assert c._room_issue(12, "t", None, q)["waiting_for"].startswith("item 12 bisa mulai")
    assert c._room_issue(3, "t", None, {"state": "STOPPED", "next": "item 3: job x REJECTED"})["waiting_for"] == "item 3: job x REJECTED"


# ---- 3. the conversation ----------------------------------------------------------------------------------------------------------

def test_the_conversation_is_bounded_and_only_human_and_writer(svc):
    conv = [{"from": "human", "text": f"pesan {k}"} for k in range(50)] + [{"from": "system", "text": "x"}, "not a dict",
                                                                            {"from": "writer", "text": "ok", "questions": ["q" * 900, 3, "ok"]}]
    write_turns(svc.jobs, [([T1], None)], conversation=conv)
    c = room(svc)[1]["conversation"]
    assert len(c) == 40 and {m["from"] for m in c} == {"human", "writer"} and c[0]["text"] == "pesan 11"
    assert c[-1]["questions"] == ["q" * 500, "ok"] and c[0]["questions"] == []


def test_a_key_is_scrubbed_from_the_whole_text_before_the_cut(svc):
    key = "sk-ant-" + "A" * 40
    write_turns(svc.jobs, [([T1], None)], conversation=[{"from": "writer", "text": "y" * (rcards.ROOM_TEXT_MAX - 12) + key}])
    t = room(svc)[1]["conversation"][0]["text"]
    assert "sk-ant-" not in t and t.startswith("[withheld by the harness")         # cut first, "sk-ant-AAAAA" would be too short to match and would show


def test_a_long_text_is_cut_with_a_visible_marker(svc):
    write_turns(svc.jobs, [([T1], None)], conversation=[{"from": "writer", "text": "a" * 7000}])
    t = room(svc)[1]["conversation"][0]["text"]
    assert t == "a" * 6000 + rcards.ROOM_CUT


# ---- 4. versions and diffs ----------------------------------------------------------------------------------------------------------

def test_one_version_has_no_diff_and_the_examples_block_is_not_shown(svc):
    write_turns(svc.jobs, [([T1, T2], None)])
    r = room(svc)[1]
    v = r["versions"][0]
    assert r["diffs"] == [] and r["latest"] == 1 and v["version"] == 1 and v["bound"] is True and v["superseded"] is False and v["stale"] is False
    assert "argus-examples" not in json.dumps(r) and v["items"][0]["title"] == "Floor the total" and "Nothing else changes" in v["items"][0]["text"]


def test_two_versions_give_exactly_the_changed_lines(svc):
    t1b = T1.replace("A discount larger than the sum gives 0.", "A discount larger than the sum gives zero.")
    write_turns(svc.jobs, [([T1], None), ([t1b, T3], None)])
    r = room(svc)[1]
    (entry,) = r["diffs"]
    assert entry["version"] == 2 and entry["against"] == 1
    by = {f["file"]: f["hunks"] for f in entry["files"]}
    assert "PRD.md" not in by
    assert by["issue-1.md"] == [{"kind": "del", "text": "A discount larger than the sum gives 0."}, {"kind": "add", "text": "A discount larger than the sum gives zero."}]
    assert all(h["kind"] == "add" for h in by["issue-2.md"]) and by["issue-2.md"][0]["text"] == "Third"
    assert not any("argus-examples" in h["text"] for f in entry["files"] for h in f["hunks"])          # the diff runs over the text without its block


def test_the_diff_runs_over_the_scrubbed_text(svc):
    key = "sk-ant-" + "B" * 40
    write_turns(svc.jobs, [([T1], None), ([T1], b"Goal: x.\ntoken: " + key.encode() + b"\n")])
    assert key not in json.dumps(room(svc)[1])


def test_more_than_six_turns_keep_the_latest_six_with_stable_numbers(svc):
    write_turns(svc.jobs, [([T1], f"Goal v{k}.\n".encode()) for k in range(1, 9)])
    r = room(svc)[1]
    assert [v["version"] for v in r["versions"]] == [3, 4, 5, 6, 7, 8] and r["latest"] == 8
    assert [d["version"] for d in r["diffs"]] == [4, 5, 6, 7, 8]


def test_an_unreadable_folder_gives_why_for_that_version_only(svc):
    d, _ = write_turns(svc.jobs, [([T1], None), ([T1, T2], None)])
    (d / "prd-w1" / "issue-1.md").unlink()
    r = room(svc)[1]
    assert r["versions"][0] == {"version": 1, "turn": "w1", "why": "berkas folder tidak terbaca atau terlalu besar"}
    assert r["versions"][1]["prd_md"].startswith("Goal") and r["diffs"] == []


def test_a_superseded_or_changed_folder_is_flagged_and_the_marker_never_reaches_a_diff(svc):
    d, _ = write_turns(svc.jobs, [([T1], None), ([T1], b"Goal: y.\n")])
    (d / "prd-w1" / "SUPERSEDED").write_text("")
    (d / "prd-w2" / "issue-1.md").write_text(T2)
    r = room(svc)[1]
    assert r["versions"][0]["superseded"] is True and r["versions"][1]["superseded"] is False and r["versions"][1]["bound"] is False
    assert "__superseded__" not in json.dumps(r) and all(f["file"] != "__superseded__" for e in r["diffs"] for f in e["files"])


def test_the_changed_lines_are_bounded(svc):
    old = "\n".join(f"line {k}" for k in range(300))
    new = "\n".join(f"LINE {k}" for k in range(300))
    write_turns(svc.jobs, [([T1], old.encode()), ([T1], new.encode())])
    (entry,) = room(svc)[1]["diffs"]
    assert sum(len(f["hunks"]) for f in entry["files"]) == rcards.ROOM_DIFF_MAX and entry["files"][0]["cut"] is True


def test_a_file_too_long_to_compare_is_not_diffed(svc):
    write_turns(svc.jobs, [([T1], b"a\n" * 3500), ([T1], b"b\n" * 3500)])
    f = room(svc)[1]["diffs"][0]["files"][0]
    assert f == {"file": "PRD.md", "hunks": [], "cut": True, "why": "terlalu panjang untuk dibandingkan"}


def test_the_byte_budget_keeps_the_newest_version_and_refuses_older_ones(svc, monkeypatch):
    big = issue_text(title="Big") + "\n" + "x" * 40_000
    write_turns(svc.jobs, [([big], None), ([big], b"Goal: y.\n")])
    monkeypatch.setattr(rcards, "ROOM_BYTES", 60_000)
    r = room(svc)[1]
    assert r["versions"][1]["prd_md"] == "Goal: y.\n" and r["versions"][0]["why"] == rcards.ROOM_TOO_BIG and r["diffs"] == []


# ---- 5. safety ------------------------------------------------------------------------------------------------------------------------

def test_a_symlinked_folder_or_job_json_is_not_followed(svc, tmp_path):
    d, _ = write_turns(svc.jobs, [([T1], None)])
    real = tmp_path / "elsewhere"
    os.rename(d / "prd-w1", real)
    os.symlink(real, d / "prd-w1")
    r = room(svc)[1]
    assert r["versions"] == [{"version": 1, "turn": "w1", "why": "folder tidak terbaca"}] and r["issues"] == []
    jj = tmp_path / "job.json"
    os.rename(d / "job.json", jj)
    os.symlink(jj, d / "job.json")
    assert room(svc)[0] == 404


def test_a_turn_name_that_is_not_a_turn_is_never_opened(svc):
    d, _ = write_turns(svc.jobs, [([T1], None)])
    j = json.loads((d / "job.json").read_text())
    j["prd_turns"][0]["turn"] = "../x"
    (d / "job.json").write_text(json.dumps(j))
    assert room(svc)[1]["versions"] == [{"version": 1, "turn": "../x", "why": "nama giliran tidak sah"}]


@pytest.mark.parametrize("job", [IJOB, "../j20261117_100000_aaaa", "j2026", "nothing"])
def test_only_a_prd_job_with_a_job_id_answers(svc, job):
    write_turns(svc.jobs, [([T1], None)])
    write_job(svc.jobs, IJOB, kind="issue")
    assert room(svc, job=job)[0] == 404


def test_the_route_is_behind_the_api_gates(svc):
    write_turns(svc.jobs, [([T1], None)])
    assert svc.request("GET", f"/api/prd-room/{PJOB}", host="evil.example:8711")[0] == 421
    assert room(svc, **{"Sec-Fetch-Site": "cross-site"})[0] == 403
    assert svc.request("POST", f"/api/prd-room/{PJOB}", body={})[0] in (403, 405)


def tree(root):
    out = {}
    for p in sorted(Path(root).rglob("*")):
        out[str(p)] = p.read_bytes() if p.is_file() and not p.is_symlink() else None
    return out


def test_nothing_is_written(svc):
    _, files = write_turns(svc.jobs, [([T1], None), ([T1, T2], None)])
    write_q(svc, [T1, T2], files=files[1], approved={"sha": "x"})
    before = (tree(svc.jobs), tree(svc.queues))
    assert room(svc)[0] == 200
    assert (tree(svc.jobs), tree(svc.queues)) == before


def test_the_prd_card_is_unchanged(svc):
    _, files = write_turns(svc.jobs, [([T1, T2], None)])
    write_q(svc, [T1, T2], files=files[0])
    before = svc.request("GET", f"/api/cards/prd/{PJOB}")[1]
    room(svc)
    assert svc.request("GET", f"/api/cards/prd/{PJOB}")[1] == before and "data_only" not in before


# ---- 6. the Opus review of the build (2026-12-11) ---------------------------------------------------------------------------------

def test_a_rule_line_or_a_double_plus_line_is_a_changed_line_like_any_other(svc):
    write_turns(svc.jobs, [([T1], b"Intro\n---\nold\n"), ([T1], b"Intro\nnew\n++x\n")])
    (entry,) = room(svc)[1]["diffs"]
    assert entry["files"] == [{"file": "PRD.md", "cut": False, "why": None,
                               "hunks": [{"kind": "del", "text": "---"}, {"kind": "del", "text": "old"},
                                         {"kind": "add", "text": "new"}, {"kind": "add", "text": "++x"}]}]


def test_once_the_shown_lines_are_used_up_no_file_is_compared(svc, monkeypatch):
    old = "\n".join(f"line {k}" for k in range(450))
    new = "\n".join(f"LINE {k}" for k in range(450))
    write_turns(svc.jobs, [([T1, T2], old.encode()), ([T2, T1], new.encode())])
    calls = []
    real = rcards.difflib.SequenceMatcher
    monkeypatch.setattr(rcards.difflib, "SequenceMatcher", lambda *a, **k: calls.append(1) or real(*a, **k))
    (entry,) = room(svc)[1]["diffs"]
    assert len(calls) == 1                                                                   # PRD.md alone fills the 400 lines
    assert [(f["file"], f["hunks"], f["cut"]) for f in entry["files"][1:]] == [("issue-1.md", [], True), ("issue-2.md", [], True)]


def test_the_lines_compared_in_one_answer_are_bounded(svc, monkeypatch):
    write_turns(svc.jobs, [([T1], b"a\n" * 50), ([T2], b"b\n" * 50)])
    monkeypatch.setattr(rcards, "ROOM_DIFF_WORK", 105)                          # PRD.md takes 102
    files = room(svc)[1]["diffs"][0]["files"]
    assert files[0]["file"] == "PRD.md" and len(files[0]["hunks"]) == 100
    assert files[1] == {"file": "issue-1.md", "hunks": [], "cut": True, "why": rcards.ROOM_DIFF_LONG}


def test_a_queue_that_cannot_be_read_leaves_the_room_and_says_so(svc, monkeypatch):
    _, files = write_turns(svc.jobs, [([T1, T2], None)])
    write_q(svc, [T1, T2], files=files[0], approved={"sha": "x"})

    def boom(self, qid):
        raise ValueError("broken queue")
    monkeypatch.setattr(rcards.Cards, "_queue", boom)
    status, r = room(svc)
    assert status == 200 and journey(r) == ([True, True, False, False], 2)
    assert r["queue"] == {"id": QID, "state": None, "next": None, "same_version": None} and r["journey"]["steps"][2]["detail"] == rcards.ROOM_QUEUE_UNREAD
    assert [(i["status"], i["waiting_for"]) for i in r["issues"]] == [("tidak_diketahui", rcards.ROOM_QUEUE_UNREAD)] * 2


def test_a_queue_of_the_latest_turn_whose_folder_was_edited_is_not_mapped(svc):
    d, files = write_turns(svc.jobs, [([T1, T2], None)])
    write_q(svc, [T1, T2], files=files[0], approved={"sha": "x"})                           # made from w1, which is the latest turn
    (d / "prd-w1" / "issue-2.md").write_text(T3)                                             # the folder no longer matches its folder_sha
    r = room(svc)[1]
    assert r["versions"][0]["bound"] is False and r["queue"]["same_version"] is False and journey(r) == ([True, False, False, False], 1)
    assert r["journey"]["steps"][1]["detail"] == rcards.ROOM_LATEST_UNMAPPED
    assert [(i["status"], i["waiting_for"]) for i in r["issues"]] == [("tidak_diketahui", rcards.ROOM_LATEST_UNMAPPED)] * 2


def test_a_symlinked_issue_file_is_unreadable_not_too_big(svc, tmp_path):
    d, _ = write_turns(svc.jobs, [([T1], None)])
    real = tmp_path / "issue.md"
    real.write_text(T1)
    (d / "prd-w1" / "issue-1.md").unlink()
    os.symlink(real, d / "prd-w1" / "issue-1.md")
    assert room(svc)[1]["versions"][0]["why"] == "berkas folder tidak terbaca atau terlalu besar"


def test_the_title_of_a_withheld_issue_is_withheld_too(svc):
    key = "sk-ant-" + "C" * 40
    write_turns(svc.jobs, [([f"Plain title\n\nbody {key}"], None)])                       # the key is in the body: the whole text is withheld
    (item,) = room(svc)[1]["versions"][0]["items"]
    assert key not in json.dumps(item) and "Plain title" not in json.dumps(item) and item["title"] == item["text"].split("\n", 1)[0]


# ---- SPEC_PRD_PLAIN C: the writer's plain explanation per item ---------------------------------------------------------------------

P1 = {"title": "Total tidak pernah minus", "text": "Diskon besar membuat total nol.", "label": "Kenapa perlu", "line": "Total minus membingungkan."}
P2 = {"title": "Tampilkan totalnya", "text": "Total muncul di halaman.", "label": "Kamu akan lihat", "line": "Angka total di bawah daftar."}


def set_plain(d, plains, turn=0):
    path = d / "job.json"
    data = json.loads(path.read_text())
    data["prd_turns"][turn]["plain"] = plains
    path.write_text(json.dumps(data))


def test_a_bound_version_with_every_items_plain_answers_plain_true(svc):
    d, _ = write_turns(svc.jobs, [([T1, T2], None)])
    set_plain(d, [P1, P2])
    v = room(svc)[1]["versions"][0]
    assert v["plain"] is True and v["items"][0]["plain"] == P1 and v["items"][1]["plain"] == P2
    assert v["items"][0]["title"] == "Floor the total" and "Nothing else changes" in v["items"][0]["text"]     # the technical text stays


def test_an_old_turn_without_plain_answers_plain_false(svc):
    write_turns(svc.jobs, [([T1, T2], None)])
    v = room(svc)[1]["versions"][0]
    assert v["plain"] is False and [it["plain"] for it in v["items"]] == [None, None]


@pytest.mark.parametrize("plains", [
    "not a list", [P1], [P1, P2, P2], None,
])
def test_a_plain_list_that_does_not_match_the_items_gives_none_for_every_item(svc, plains):
    d, _ = write_turns(svc.jobs, [([T1, T2], None)])
    set_plain(d, plains)
    v = room(svc)[1]["versions"][0]
    assert v["plain"] is False and [it["plain"] for it in v["items"]] == [None, None]


@pytest.mark.parametrize("bad", [
    None, "text", {**P2, "label": "Lainnya"}, {**P2, "label": "Kamu akan lihat:"}, {**P2, "text": 3}, {**P2, "line": "   "},
    {k: v for k, v in P2.items() if k != "title"},
])
def test_a_bad_entry_gives_none_for_that_item_and_plain_false(svc, bad):
    d, _ = write_turns(svc.jobs, [([T1, T2], None)])
    set_plain(d, [P1, bad])
    v = room(svc)[1]["versions"][0]
    assert v["plain"] is False and v["items"][0]["plain"] == P1 and v["items"][1]["plain"] is None


def test_plain_is_scrubbed_then_cut_to_the_writers_limits(svc):
    from codetask import prd_writer as pw
    key = "sk-ant-" + "A" * 40
    d, _ = write_turns(svc.jobs, [([T1], None)])
    set_plain(d, [{"title": "t" * 300, "text": "Kunci " + key, "label": "Yang berubah", "line": " baris "}])
    p = room(svc)[1]["versions"][0]["items"][0]["plain"]
    assert p["title"] == "t" * pw.PLAIN_TITLE_MAX + rcards.ROOM_CUT and "sk-ant-" not in p["text"] and p["line"] == "baris"
    assert set(p) == {"title", "text", "label", "line"}


def test_an_unbound_version_never_shows_plain(svc):
    d, _ = write_turns(svc.jobs, [([T1], None)])
    set_plain(d, [P1])
    (d / "prd-w1" / "issue-1.md").write_text(T2)
    v = room(svc)[1]["versions"][0]
    assert v["bound"] is False and v["plain"] is False and v["items"][0]["plain"] is None
