"""SPEC_CHAT_SIDE_TOPICS (Rev 1): the drawer's rename and archive. The store (router/topic_notes.py) and the two POST routes. Real files, a real server, no model, no CLI."""
import json
import os
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_chat_actions as t  # noqa: E402
import test_chat_manager as m  # noqa: E402
from router import topic_notes as tn  # noqa: E402
from test_chat_topics import S1, S2, S3, sess  # noqa: E402

R, A = "/api/topics/rename", "/api/topics/archive"
OTHER = "j20261115_229999_ffff"


@pytest.fixture
def svc(tmp_path):
    s = t.Service(tmp_path, cfg=m.config())
    s.cli_called = []
    s.spawner.start = lambda *a, **k: s.cli_called.append(a)        # a rename never starts a process
    yield s
    s.stop()


def lines(svc):
    return [json.loads(x) for x in svc.actions.audit_path.read_text().splitlines()] if svc.actions.audit_path.exists() else []


def meta(svc):
    return svc.actions.state / tn.FILE


def rows(svc):
    return {r["id"]: r for r in svc.request("GET", "/api/topics")[1]["topics"]}


# ---- the routes ------------------------------------------------------------------------------------------------------

def test_a_rename_shows_in_the_list_at_once_and_the_derived_title_stays_in_the_session(svc):
    sess(svc, S1, title="Lama")
    s, out = svc.request("POST", R, {"topic": S1, "title": "  Baru  "})
    assert s == 200 and out == {"topic": S1, "title": "Baru", "archived": False, "changed": True}
    assert rows(svc)[S1]["title"] == "Baru"
    assert json.loads((svc.jobs / S1 / "job.json").read_text())["inputs"]["topic"]["title"] == "Lama"      # the harness's record is untouched
    assert oct(meta(svc).stat().st_mode & 0o777) == "0o600" and not Path(str(meta(svc)) + ".part").exists()


def test_the_list_is_not_stale_after_a_write_even_inside_the_topics_cache_window(svc):
    sess(svc, S1, title="Lama")
    assert rows(svc)[S1]["title"] == "Lama"                                                                   # fills the 5 s cache
    svc.request("POST", R, {"topic": S1, "title": "Baru"})
    assert rows(svc)[S1]["title"] == "Baru"
    svc.request("POST", R, {"topic": S1, "title": ""})
    assert rows(svc)[S1]["title"] == "Lama" and S1 not in json.loads(meta(svc).read_text())["topics"]         # an empty title clears it; an empty entry is removed


def test_archive_and_restore_and_a_double_tap_changes_nothing(svc):
    sess(svc, S1, title="Satu")
    assert rows(svc)[S1]["archived"] is False
    assert svc.request("POST", A, {"topic": S1, "archived": True})[1]["changed"] is True
    assert rows(svc)[S1]["archived"] is True
    before = meta(svc).read_bytes()
    s, out = svc.request("POST", A, {"topic": S1, "archived": True})
    assert s == 200 and out["changed"] is False and meta(svc).read_bytes() == before
    assert svc.request("POST", A, {"topic": S1, "archived": False})[1]["archived"] is False
    assert rows(svc)[S1]["archived"] is False and not json.loads(meta(svc).read_text())["topics"]


@pytest.mark.parametrize("path, body", [(R, {"topic": S1}), (R, {"topic": S1, "title": "x", "x": 1}), (R, {"topic": S1, "title": 5}), (R, {"topic": 5, "title": "x"}),
                                        (R, {"topic": "../x", "title": "x"}), (A, {"topic": S1}), (A, {"topic": S1, "archived": "true"}), (A, {"topic": S1, "archived": 1}),
                                        (A, {"topic": S1, "archived": None}), (A, {"topic": S1, "archived": True, "title": "x"})])
def test_a_bad_body_is_a_400_and_writes_nothing(svc, path, body):
    sess(svc, S1, title="Satu")
    s, _ = svc.request("POST", path, body)
    assert s == 400 and not meta(svc).exists() and not any(x.get("attempt") for x in lines(svc))


def test_an_unknown_topic_and_a_non_root_session_are_a_404(svc):
    sess(svc, S1, title="Satu", continued_by=S2)
    sess(svc, S2, continues=S1)
    assert svc.request("POST", R, {"topic": OTHER, "title": "x"})[0] == 404
    assert svc.request("POST", A, {"topic": S2, "archived": True})[0] == 404                                  # the continuation is not the root
    assert svc.request("POST", A, {"topic": S1, "archived": True})[0] == 200
    assert not any(x.get("attempt") for x in lines(svc)[:2])


def test_the_topic_is_checked_fresh_not_from_the_cache(svc):
    sess(svc, S1, title="Satu")
    rows(svc)                                                                                                 # the cache holds only S1
    sess(svc, S2, title="Dua")
    assert svc.request("POST", R, {"topic": S2, "title": "Dua!"})[0] == 200


@pytest.mark.parametrize("title", ["x" * 61, "Foreman", "a\nb", "a\u200bb", "sk-" + "a" * 40 + " key", "a\u2028b"])
def test_a_title_the_new_topic_form_would_refuse_is_a_400(svc, title):
    sess(svc, S1, title="Satu")
    s, _ = svc.request("POST", R, {"topic": S1, "title": title})
    assert s == 400 and not meta(svc).exists()


def test_sixty_characters_pass_and_sixty_one_do_not(svc):
    sess(svc, S1, title="Satu")
    assert svc.request("POST", R, {"topic": S1, "title": "y" * 60})[0] == 200
    assert svc.request("POST", R, {"topic": S1, "title": "y" * 61})[0] == 400


@pytest.mark.parametrize("kw", [{"host": "evil.example"}, {"headers": {"Origin": "http://evil.example"}}, {"headers": {"Content-Type": "text/plain"}}, {"headers": {"Sec-Fetch-Site": "cross-site"}}])
def test_the_request_gates_of_every_post_apply(svc, kw):
    sess(svc, S1, title="Satu")
    s, _ = svc.request("POST", R, {"topic": S1, "title": "x"}, **kw)
    assert s in (403, 415, 421) and not meta(svc).exists()


def test_a_get_or_another_path_is_not_a_route(svc):
    assert svc.request("GET", R)[0] in (404, 405) and svc.request("POST", "/api/topics/delete", {})[0] in (404, 405)


def test_the_audit_line_comes_first_holds_the_hash_and_never_the_title(svc):
    sess(svc, S1, title="Satu")
    svc.request("POST", R, {"topic": S1, "title": "Rahasia judul"})
    a = [x for x in lines(svc) if x.get("action") == "topic_rename"]
    assert [bool(x.get("attempt")) for x in a] == [True, False] and a[1]["ok"] == "topic_rename" and a[1]["changed"] is True
    assert all(x["topic"] == S1 and x["title_chars"] == 13 and len(x["title_sha256"]) == 64 for x in a)
    assert "Rahasia" not in svc.actions.audit_path.read_text()


def test_a_bad_topic_id_is_audited_as_bad_not_as_given(svc):
    svc.request("POST", R, {"topic": "../etc", "title": "x"})
    assert [x["topic"] for x in lines(svc) if x.get("action") == "topic_rename"] == ["bad"]


def test_when_the_audit_cannot_be_written_nothing_is_changed(svc, monkeypatch):
    sess(svc, S1, title="Satu")

    def boom(**rec):
        raise OSError("disk")
    monkeypatch.setattr(svc.actions, "audit", boom)
    s, _ = svc.request("POST", R, {"topic": S1, "title": "x"})
    assert s == 503 and not meta(svc).exists()


def test_no_process_is_started_and_the_session_files_are_not_touched(svc):
    sess(svc, S1, title="Satu")
    before = (svc.jobs / S1 / "job.json").read_bytes()
    svc.request("POST", R, {"topic": S1, "title": "Dua"})
    svc.request("POST", A, {"topic": S1, "archived": True})
    assert svc.cli_called == [] and (svc.jobs / S1 / "job.json").read_bytes() == before


def test_read_manager_and_the_continue_card_show_the_rename(svc):
    sess(svc, S1, title="Lama", continued_by=S2, state="EXPIRED")
    sess(svc, S2, continues=S1, state="EXPIRED")
    svc.request("POST", R, {"topic": S1, "title": "Nama baru"})
    assert svc.request("GET", f"/api/manager/{S2}")[1]["topic"]["title"] == "Nama baru"          # the second session finds the root through its chain
    assert svc.request("GET", f"/api/manager/{S1}")[1]["topic"]["title"] == "Nama baru"


def test_a_damaged_file_refuses_a_write_before_the_attempt_line_and_is_left_alone(svc):
    sess(svc, S1, title="Satu")
    meta(svc).parent.mkdir(parents=True, exist_ok=True)
    meta(svc).write_text("{bad")
    s, out = svc.request("POST", R, {"topic": S1, "title": "x"})
    assert s == 503 and "move it aside" in json.dumps(out) and meta(svc).read_text() == "{bad"
    assert not any(x.get("attempt") for x in lines(svc))                                                      # a cheap refusal comes before the attempt line
    assert rows(svc)[S1]["title"] == "Satu"                                                                 # a read of a damaged file is empty, not an error


def test_the_entry_limit_is_a_409_for_a_new_topic_and_not_for_an_old_one(svc, monkeypatch):
    sess(svc, S1, title="Satu")
    sess(svc, S2, title="Dua")
    monkeypatch.setattr(tn, "ENTRIES_MAX", 1)
    assert svc.request("POST", R, {"topic": S1, "title": "A"})[0] == 200
    assert svc.request("POST", R, {"topic": S2, "title": "B"})[0] == 409
    assert svc.request("POST", R, {"topic": S1, "title": "C"})[0] == 200


# ---- the store ---------------------------------------------------------------------------------------------------------

def ok(x):
    return isinstance(x, str) and 0 < len(x) <= 60


def store(tmp_path):
    return tn.TopicNotes(tmp_path / "st", ok)


def test_a_missing_file_is_empty_and_not_damaged(tmp_path):
    s = store(tmp_path)
    assert s.read() == {} and s.damaged() is False


@pytest.mark.parametrize("data", [b"{bad", b"[]", b'{"v": 2, "topics": {}}', b'{"v": true, "topics": {}}', b'{"v": 1, "topics": []}', b"[" * 200000, b"x" * (tn.SIZE_MAX + 1), b"\xff\xfe"])
def test_a_file_that_cannot_be_trusted_reads_empty_and_is_damaged_and_a_write_is_refused(tmp_path, data):
    s = store(tmp_path)
    (tmp_path / "st").mkdir()
    Path(s.path).write_bytes(data)
    assert s.read() == {} and s.damaged() is True
    with pytest.raises(tn.Damaged):
        s.update(S1, archived=True)
    assert Path(s.path).read_bytes() == data


def test_one_bad_entry_is_left_out_and_the_others_stay_and_the_next_write_drops_it(tmp_path):
    s = store(tmp_path)
    (tmp_path / "st").mkdir()
    Path(s.path).write_text(json.dumps({"v": 1, "topics": {S1: {"title": "ok", "archived": True}, S2: {"title": "x" * 99}, "bad": {"archived": True}, S3: {"archived": "yes"}}}))
    assert s.read() == {S1: {"title": "ok", "archived": True}}
    s.update(S1, title="z")
    assert json.loads(Path(s.path).read_text())["topics"] == {S1: {"title": "z", "archived": True}}


def test_a_symlinked_file_is_not_followed(tmp_path):
    s = store(tmp_path)
    (tmp_path / "st").mkdir()
    target = tmp_path / "target.json"
    target.write_text('{"v": 1, "topics": {}}')
    os.symlink(target, s.path)
    assert s.damaged() is True
    with pytest.raises(tn.Damaged):
        s.update(S1, archived=True)
    assert target.read_text() == '{"v": 1, "topics": {}}'


def test_a_stale_part_file_with_a_wide_mode_is_replaced_and_the_result_is_0600(tmp_path):
    s = store(tmp_path)
    (tmp_path / "st").mkdir()
    part = Path(s.path + ".part")
    part.write_text("old")
    os.chmod(part, 0o644)
    s.update(S1, archived=True)
    assert not part.exists() and oct(Path(s.path).stat().st_mode & 0o777) == "0o600"


def test_a_failed_replace_leaves_the_old_file_whole(tmp_path, monkeypatch):
    s = store(tmp_path)
    s.update(S1, title="one")
    old = Path(s.path).read_bytes()

    def boom(a, b):
        raise OSError("no")
    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        s.update(S2, title="two")
    assert Path(s.path).read_bytes() == old


def test_ids_with_no_job_directory_are_pruned_on_a_write(tmp_path):
    s = store(tmp_path)
    s.update(S1, title="one")
    s.update(S2, title="two", exists=lambda i: i == S2)
    assert json.loads(Path(s.path).read_text())["topics"] == {S2: {"title": "two"}}


def test_pruning_makes_room_before_the_limit_refuses(tmp_path, monkeypatch):
    monkeypatch.setattr(tn, "ENTRIES_MAX", 1)
    s = store(tmp_path)
    s.update(S1, title="one")
    with pytest.raises(tn.Full):
        s.update(S2, title="two")
    s.update(S2, title="two", exists=lambda i: i == S2)                       # S1's directory is gone: its entry goes, the new one fits
    assert list(json.loads(Path(s.path).read_text())["topics"]) == [S2]


def test_two_writers_do_not_lose_each_others_entry(tmp_path):
    s1, s2 = store(tmp_path), store(tmp_path)
    errs = []

    def w(s, tid, n):
        try:
            for i in range(n):
                s.update(tid, title=f"t{i}")
        except Exception as e:                                                  # pragma: no cover
            errs.append(e)
    a = threading.Thread(target=w, args=(s1, S1, 30))
    b = threading.Thread(target=w, args=(s2, S2, 30))
    a.start(); b.start(); a.join(); b.join()
    assert not errs and set(json.loads(Path(s1.path).read_text())["topics"]) == {S1, S2}


def test_the_path_is_the_one_given_at_call_time_never_a_module_constant(tmp_path):
    a, b = tn.TopicNotes(tmp_path / "a", ok), tn.TopicNotes(tmp_path / "b", ok)
    a.update(S1, archived=True)
    assert Path(a.path).exists() and not (tmp_path / "b").exists() and b.read() == {}


def test_a_valid_but_oversized_file_is_damaged(tmp_path):
    s = store(tmp_path)
    (tmp_path / "st").mkdir()
    pad = " " * (tn.SIZE_MAX + 10)
    Path(s.path).write_text('{"v": 1, "topics": {}}' + pad)
    assert s.damaged() is True and s.read() == {}


def test_the_continue_card_names_the_renamed_topic(svc):
    sess(svc, S1, title="Lama")
    svc.request("POST", R, {"topic": S1, "title": "Nama baru"})
    s, out = svc.prepare(action="manager_new", topic=S1)
    assert s == 200 and out["card"]["topic_title"] == "Nama baru"
