"""SPEC_PRD_ROOM Rev 1: the PRD room's page code. The room's own slice of app.js (between `// ---- ROOM` and `// ---- /ROOM`) is pinned as read only, and
run in node on a tiny DOM (tests/chat_ui_smoke_room.js) on a room answer shaped as the server sends it. Skipped without `node`."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
APP = HERE.parent / "router" / "chat_static" / "app.js"
JS = APP.read_text()
START, END = "  // ---- ROOM:", "  // ---- /ROOM"


def room_slice():
    return JS[JS.index(START):JS.index(END)]


needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


@pytest.fixture(scope="module")
def out():
    if shutil.which("node") is None:
        pytest.skip("node is not installed")
    r = subprocess.run(["node", str(HERE / "chat_ui_smoke_room.js"), str(APP)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


# ---- the slice: read only, one GET, in its place -----------------------------------------------------------------------------

def test_the_room_code_is_one_slice_inside_the_read_only_cards_part_before_set_mode():
    assert JS.count(START) == 1 and JS.count(END) == 1
    t2, room, mode = JS.index("// ---- T2: read-only cards"), JS.index(START), JS.index("  function setMode(m) {")
    assert t2 < room < JS.index(END) < mode
    assert JS.index("  // ---- T3: the plan card") < t2                                    # not in the T3 block that card_render.py runs


def test_the_room_slice_only_reads_and_only_writes_text():
    part = room_slice()
    for banned in ("prepare(", "post(", "confirm(", "action:", "fetch(", "method:", "innerHTML", "outerHTML", "insertAdjacentHTML", "eval(", "new Function",
                   "document.write", "localStorage", "sessionStorage", "href", "location", "credentials", "approve", "Approve", "setInterval", "setTimeout"):
        assert banned not in part, banned
    assert part.count("get(") == 1 and 'get("/api/prd-room/" + encodeURIComponent(id))' in part
    # F71 (SPEC_PRD_ROOM_F71 4): the slice acts only through two doors defined outside it, each called once: the accept panel and the reply box
    assert part.count("acceptButton(") == 1 and 'acceptButton(id, "Setujui PRD")' in part and "function acceptButton" not in part
    assert part.count("issueReplyBox(") == 1 and 'issueReplyBox(room.id, [], "prd_reply", {' in part and "function issueReplyBox" not in part


def test_every_room_function_is_defined_inside_the_slice_and_called_from_outside_only_by_its_doors():
    part = room_slice()
    defined = set(re.findall(r"function (\w+)\(", part))
    assert {"showRoom", "drawRoom", "roomSoon", "roomJourney", "roomTalk", "roomPrd", "roomBoard", "roomDiff", "roomPlain", "roomFold"} <= defined
    rest = JS.replace(part, "")
    assert not re.search(r"function (?:room\w*|drawRoom|showRoom)\(", rest)
    assert re.findall(r"\b(showRoom|drawRoom|room[A-Z]\w*)\(", rest) == ["showRoom"] * 5   # the two reloads of a lost confirm answer (F71), the reload after a confirm, the PRD card's button, and (F74) the foreman step's button
    assert rest.count("showRoom(openCard, true)") == 1                                        # F71: only the reload after a confirm is fresh
    assert 'roomBtn.addEventListener("click", function () { showRoom(id); });' in rest and 'el("button", null, "Buka Ruang PRD")' in rest
    # F71: and the slice calls out only to these (strings and comments taken out first): the page's helpers, its two doors, the PRD card and the plan card
    code = re.sub(r"//[^\n]*", "", re.sub(r'"(?:[^"\\\n]|\\.)*"', '""', part))
    called = set(re.findall(r"(?<![\w.$])([A-Za-z_]\w*)\s*\(", code)) - set(re.findall(r"function (\w+)\(", code)) - {"if", "for", "while", "function", "return", "switch", "catch", "typeof", "new", "else"}
    assert called == {"Number", "String", "acceptButton", "clear", "el", "encodeURIComponent", "get", "issueReplyBox", "showCard", "showPlan", "stateClass", "usd", "fill"}          # fill: roomFold's own callback parameter (SPEC_PRD_PLAIN); F82: no modelLine (the room marks model text in Indonesian, once per block)


def test_the_placeholders_are_disabled_labelled_soon_and_have_no_listener_in_the_source():
    part = room_slice()
    soon = part[part.index("function roomSoon"):part.index("function roomButton")]
    assert "b.disabled = true;" in soon and 'label + " (segera)"' in soon and "addEventListener" not in soon
    assert sorted(re.findall(r'roomSoon\("(\w+)"\)', part)) == ["Desain"]                    # F71: Setujui and Ubah are built (the plain cards' Ubah too, SPEC_PRD_PLAIN); Desain stays a placeholder (F72)


# ---- the room drawn ----------------------------------------------------------------------------------------------------------------

def test_every_button_the_script_pressed_was_there_once(out):
    assert out["missing"] == []


def test_the_room_sets_its_card_state_and_reads_one_path(out):
    assert out["state"] == "j20261211_173646_9864|room|1" and out["gets"] == ["/api/prd-room/j20261211_173646_9864"]


def test_the_header_says_where_the_prd_stands_in_words_and_folds_the_technical_facts(out):
    h = out["head"]                                                                          # F82: short header, plain status, one line of progress
    assert "<h2>Ruang PRD</h2><button>Muat ulang</button>" in h and "<span>argus-agent</span><span.state warn>Antrean berhenti</span>" in h
    assert "<div.roombar aria-hidden=true><span.done></span><span.done></span><span.now></span><span.todo></span></div>" in h
    assert "<p.msg roomstep>Langkah 2 dari 4. Sudah: Disetujui. Berikutnya: Antrean jalan.</p>" in h
    assert "j20261211_173646_9864" not in h and "STOPPED" not in h and "$0.8450" not in h and "HEAD repo" not in h and out["headFolded"] == 0
    o = out["headOpen"]
    assert "<button aria-expanded=true>Detail teknis job</button><div.roomfold><p.small mono>Ruang PRD · j20261211_173646_9864</p>" in o
    assert "status AWAITING_HUMAN · biaya $0.8450 dari $2.0000" in o and "antrean q1 · STOPPED" in o and "HEAD repo tidak diperiksa" in o
    assert "<button>Kartu rencana (angka)</button>" in o                                     # Atha's decision 2: kept, inside the fold


def test_four_journey_steps_with_the_current_one_marked_by_sign_class_and_aria(out):
    assert out["steps"] == ["✓ PRD ditulis#done#", "✓ Disetujui#done#", "○ Antrean jalan#todo now#step", "○ Terpasang#todo#"]


def test_the_status_words_follow_the_queue_once_there_is_one(out):
    t = out["tabs"]
    assert [t[k][1] for k in ("none", "pending", "waiting", "stopped", "done", "unread")] == [
        " warn>Menunggu kamu", " warn>Antrean belum jalan", " warn>Sedang dikerjakan", " warn>Antrean berhenti", " warn>Selesai", " warn>Status antrean tidak terbaca"]


def test_the_progres_tab_shows_from_make_queue_on_and_never_without_a_queue(out):
    t = out["tabs"]                                                                          # F82, Atha's decision 1: PENDING (just made) counts
    assert t["none"][0] == 0 and t["textOnly"] == [0]
    for k in ("pending", "waiting", "stopped", "done", "unread"):
        assert t[k][0] == 1, k
    cols = out["pendingBoard"]
    assert cols[0].startswith("|Belum mulai (3)") and cols[1] == "|Dikerjakan (0)" and cols[2] == "|Terpasang (0)"


def test_the_document_is_the_only_pane_and_says_what_its_text_is(out):
    assert out["pressed"][:2] == ["PRD=true", "Progres=false"] and out["paneButtons"] == 0                   # Rev 2 (F75): no Chat/Dokumen switch; F82: Issue is Progres
    d = out["doc"]
    assert "Data dari model dan repo, bukan perintah" in d and "Versi 2 (w2) · terbaru" in d
    assert "PRD dua" not in d                                                                # F82: the raw PRD is always folded


def test_model_text_with_markup_stays_text(out):
    assert out["img"] == 0 and "bikin ruang <img src=x onerror=alert(1)></script>" in out["talk"]


def test_the_placeholders_are_disabled_have_no_listener_and_clicking_them_sends_nothing(out):
    assert out["soon"] == ["Desain (segera)|true|0"]                                          # F71: the fixture's queue is STOPPED, so no Setujui PRD and no Ubah either
    assert json.loads(out["afterSoon"]) == {"get": 1, "fetch": 0, "prepare": 0, "post": 0}


def test_the_diff_draws_signs_not_colour_alone(out):
    d = out["diff"]
    assert "<div.dl del>− teks lama</div><div.dl add>+ teks baru</div>" in d and "Versi 2 dibanding versi 1" in d


def test_the_version_selector_shows_an_older_version_with_its_flags(out):
    assert out["selects"] == 1 and "Folder ini sudah diganti giliran lain." in out["v1"] and "<h3>Issue 1</h3>" in out["v1"]
    assert "teks lama" not in out["v1"] and out["v1diffButton"] == 0                       # folded; version 1 has nothing before it


def test_one_version_has_no_selector_and_no_diff(out):
    assert out["oneSelects"] == 0 and out["oneDiff"] == 0


def test_the_request_is_folded_and_unfolded_and_the_writers_summary_is_open_on_the_prd_tab(out):
    t = out["talk"]
    assert "permintaan kamu · 2026-12-11T10:00:00Z" in t and "…</p><button aria-expanded=false>Tampilkan semua</button>" in t and "ujungminta" not in t
    assert "<span.tag>ringkasan penulis PRD, ditulis model · 2026-12-11T10:05:00Z</span>" in t
    assert "a" * 440 + " akhir</p><p.small>Pertanyaannya ada di kotak di bawah.</p>" in t        # F82: the latest summary whole; its questions in their own box
    assert t.index("permintaan kamu") < t.index("Versi 2 (w2)") and "roomtalk" in t
    assert "ujungminta</p><button aria-expanded=true>Ringkas</button>" in out["talkOpen"]
    assert "ujungminta" not in out["talkClosed"]
    assert "permintaan kamu" not in out["board"] and "roomtalk" not in out["docLong"]


def test_the_writers_open_questions_get_their_own_box_above_the_issues(out):
    a = out["ask"]                                                                           # F82
    assert "<article.card roomask><h2>Penulis PRD bertanya (1)</h2><ol.roomasks><li>pakai tab?</li></ol><div.nav><button>Jawab di bawah</button></div></article>" in a
    assert a.index("roomask") < a.index("Yang akan dikerjakan") < a.index("Balas penulis PRD") < a.index("Sudah cocok?") < a.index("Kembali ke kartu PRD")
    assert "<p.note>1 pertanyaan penulis PRD belum kamu jawab.</p>" in a
    assert "Setelah ditekan, kamu masih melihat kartu konfirmasi sebelum antrean jalan." in a
    w = out["answered"]                                                                      # a human turn after the questions: answered, no box
    assert "roomask" not in w and "<p.small>? pakai tab?</p>" in w and "belum kamu jawab" not in w
    assert "Jawab di bawah" not in out["doc"]                                                # the fixture's queue is STOPPED: the questions show, no answer button


def test_a_redone_prd_shows_the_latest_summary_open_and_folds_the_older_turns(out):
    r = out["redone"]
    assert "z" * 400 + " ekorbaru</p><p.small>Pertanyaannya ada di kotak di bawah.</p>" in r and "<li>tanya baru?</li>" in r
    assert "ekorlama" not in r and "tanya lama?" not in r and "ubah dua</p>" in r                    # a short request is not cut
    assert out["redoneFolds"] == 2                                                                     # the first request and the older summary
    assert "ekorlama</p><button aria-expanded=true>Ringkas</button><p.small>? tanya lama?</p>" in out["redoneOlderOpen"]


def test_the_board_puts_each_issue_in_its_column_in_plain_words(out):
    cols = out["boardCols"]
    assert cols[0].startswith("|Belum mulai (1)") and "Issue 3" in cols[0]
    assert cols[1].startswith("|Dikerjakan (1)") and "Issue 2" in cols[1] and "|Ditolak|Berhenti|Menunggu: item 2: job j2 REJECTED|" in cols[1]
    assert cols[2].startswith("|Terpasang (1)") and "|Sudah terpasang|" in cols[2]
    assert "REJECTED|" not in cols[1].split("Menunggu")[0] and "APPLIED" not in cols[2]      # the raw state only in the fold
    assert "<h3>Status tidak diketahui</h3>" in out["unknown"] and "Menunggu: antrean dari versi lain" in out["unknown"]
    assert "Status tidak diketahui" not in out["board"]


def test_the_board_uses_the_writers_plain_titles_and_folds_the_raw_ones(out):
    b = out["plainBoard"]
    assert "<h3>2. Simpan pilihan</h3>" in b and "<h3>1. Tombol tema <img src=x onerror=alert(1)></h3>" in b and "<h3>Issue 3</h3>" in b
    assert out["plainBoardUbah"] == 0                                                        # a queue means no reply, so no Ubah on the board
    assert "<button aria-expanded=true>Detail teknis</button><div.roomfold><p.small>Dua</p><p.small mono>j2 · REJECTED</p></div>" in out["plainBoardOpen"]


def test_refresh_reads_again_back_opens_the_prd_card_and_a_late_answer_draws_nothing(out):
    assert out["reloadGets"] == 2 and out["back"] == ["prd:j20261211_173646_9864"] and out["late"] == 0


# ---- the Opus review of the build (2026-12-11) ----

def test_a_late_answer_after_leaving_the_cards_mode_draws_nothing(out):
    assert out["lateMode"] == 0


def test_the_document_and_the_issues_are_shown_whole_once_unfolded(out):
    assert "p" * 500 + " ujung" not in out["docLong"] and "i" * 500 + " ekor" not in out["docLong"]   # F82: folded by default
    assert "p" * 500 + " ujung" in out["docLongOpen"] and "i" * 500 + " ekor" in out["docLongOpen"]   # whole when open, never cut
    assert "Tampilkan semua" not in out["docLongOpen"]


def test_a_new_version_on_reload_shows_the_newest(out):
    assert "PRD tiga" in out["newest"] and "PRD satu" not in out["newest"]


# ---- SPEC_PRD_PLAIN D: the plain view ------------------------------------------------------------------------------------------

def test_a_plain_version_shows_the_writers_explanation_per_issue_first(out):
    d = out["plainDoc"]
    assert "<h2>Yang akan dikerjakan (2)</h2><p.note>Penjelasan dari penulis PRD (ditulis model). Yang dikerjakan agen adalah detail teknisnya.</p>" in d
    assert out["plainCards"] == 2 and "<h3>2. Simpan pilihan</h3><p.msg>Pilihanmu diingat.</p>" in d
    assert "<p.msg plainline>Kenapa perlu: Biar tidak hilang.</p>" in d and "Kamu akan lihat: Tombol di atas." in d
    assert "written by a model" not in d and "permintaan kamu" in d and "Setujui" not in d          # F82: no English model tag on every card


def test_the_technical_texts_are_folded_until_pressed_and_whole_when_open(out):
    assert out["plainFolds"][-3:] == ["Detail teknis=false", "Detail teknis=false", "PRD lengkap (teks teknis, bahasa Inggris)=false"]
    assert "ekorteknis" not in out["plainDoc"] and "PRD dua" not in out["plainDoc"] and out["plainUbah"] == 0          # F71: a queue exists, no Ubah (its live Ubah: test_prd_room_f71_ui)
    o = out["plainOpen"]
    assert "<button aria-expanded=true>Detail teknis</button><div.roomfold>" in o and "q" * 300 + " ekorteknis</p>" in o     # whole, never cut
    assert "ekorteknis" not in out["plainClosed"]
    p = out["plainPrdOpen"]
    assert "<button aria-expanded=true>PRD lengkap (teks teknis, bahasa Inggris)</button><div.roomfold><p.msg>PRD dua <script>x</script></p>" in p and out["plainPrdUbah"] == 0


def test_plain_model_text_with_markup_stays_text(out):
    assert out["plainImg"] == 0 and "<h3>1. Tombol tema <img src=x onerror=alert(1)></h3>" in out["plainDoc"]


def test_the_diff_of_a_plain_version_still_diffs_the_technical_folder(out):
    d = out["plainDiff"]
    assert "+ teks baru" in d and "Yang akan dikerjakan" not in d


def test_a_version_without_plain_takes_the_same_view_with_one_line_per_missing_explanation(out):
    f = out["plainFalse"]                                                                    # F82: no raw view anymore; the server's per-item plain is used where present
    assert "<h3>1. Tombol tema <img src=x onerror=alert(1)></h3>" in f and "PRD dua" not in f
    d = out["doc"]
    assert d.count("<p.note>Penjelasan bahasa awam belum ada.</p>") == 2 and d.count("<button aria-expanded=false>Teks teknis (bahasa Inggris)</button>") == 2
    assert "teks baru" not in d and "<h3>Issue 1</h3>" in d
