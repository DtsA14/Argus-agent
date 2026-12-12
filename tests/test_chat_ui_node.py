"""The page's own code, run in node on a tiny DOM (no browser): the queue card's step button, the two confirmation cards of T4b and the money button of the plan card. Skipped without
`node`. The functions are cut out of app.js by name, so a syntax error or a changed call shows here, not in the phone."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
APP = HERE.parent / "router" / "chat_static" / "app.js"
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


def node(*args):
    r = subprocess.run(["node", *map(str, args)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_app_js_is_valid_javascript():
    node("--check", APP)


def test_the_step_button_and_the_two_confirmation_cards_draw_and_prepare_the_queue_id_only():
    out = json.loads(node(HERE / "chat_ui_smoke_steps.js", APP))
    assert json.loads(out["queue_step"]["prepared"]) == [{"action": "queue_step", "queue": "q20261117T100400Z-abcd"}]
    assert json.loads(out["draft_approve"]["prepared"]) == [{"action": "draft_approve", "queue": "q20261117T100400Z-abcd"}]
    assert out["null"]["prepared"] is None and "<button" not in out["null"]["html"]
    assert "Draft sha: </b>aaaaaaaaaaaa" in out["card:draft_approve"] and "tests/test_a.py::test_x" in out["card:draft_approve"] and "(written by a model)" in out["card:draft_approve"]
    rich, note = out["card:draft_approve:3"], out["card:draft_approve:4"]
    assert "This draft changes existing tests: tests/test_old.py and 2 more" in rich and "<details.more>" in rich
    assert "Text by the writer (a model), not proof" in rich and "it may break b" in rich and "no baseline recorded" in rich
    assert "<b>do</b> the thing" in rich and "<b>do</b>" not in rich.replace("&lt;", "").replace("<b>do</b> the thing", "")   # a tag in the text stays text: it is a text node, never markup
    assert "The plan summary is not available" in note and "Text by the writer (a model), not proof" not in note and "changes existing tests" not in note
    chat, term = out["card:prd_approve:5"], out["card:prd_approve:6"]
    assert "first request, started from the chat (recorded via the UI)" in chat and "… (cut)" in chat and "2 replies from the terminal are not shown" in chat
    assert "reference repos (read by the writer, read only)" in chat and "ledger-cli@abcdef123456, athena@123456abcdef" in chat
    assert "<details.more>" in chat and "Writer's summary (written by a model, not proof)" in chat and "</span>ringkasan <b>penulis</b></p></details>" in chat   # the tag is the text of a text node inside the fold
    assert "first request, from the terminal (a person or a Claude session, not recorded)" in term and "(cut)" not in term and "replies from the terminal" not in term
    assert "The reference repos cannot be read" in term and "Writer's summary (written by a model, not proof)" not in term
    assert "Drafter limit" in out["card:queue_step"] and "issue text" in out["card:queue_step"] + out["card:draft_approve"]


def test_the_money_button_waits_for_the_ack_and_the_reason_and_sends_only_what_the_server_named():
    lines = dict(x.rsplit(": ", 1) for x in node(HERE / "chat_ui_smoke_go.js", APP).strip().splitlines())
    assert lines["start disabled"] == "true" and lines["ack only: disabled"] == "true" and lines["short reason: disabled"] == "true" and lines["ack+reason: enabled"] == "true"
    assert json.loads(lines["prepared"]) == {"action": "queue_go", "job": "j20261117_100000_aaaa", "ack": "1,3", "reason": "alasan yang cukup panjang"}
    assert lines["unticked: disabled and nothing sent"] == "true"
    assert lines["no needs: enabled, sends job only"] == json.dumps({"action": "queue_go", "job": "j20261117_100000_aaaa"}, separators=(",", ":"))
    assert json.loads(lines["ack only"]) == {"action": "queue_go", "job": "j20261117_100000_aaaa", "ack": "2"}


def test_the_panel_groups_by_repo_filters_and_the_cost_view_and_badge_say_what_they_know():
    out = json.loads(node(HERE / "chat_ui_smoke_nav.js", APP))
    a = out["all"]
    assert a.index("ledger-cli") < a.index("athena") < a.index("constructor") < a.index("No repo")                                      # the jobs without a repo come last
    assert "<span.gn>ledger-cli</span><span.gw>1 waiting</span>" in a and "<span.gn>athena</span><span.gc>1 job</span>" in a and "<span.gn>constructor</span>" in a        # a repo named like an object method is only a name
    assert "[true]" in a and "Antrean <b>x</b>" in a and "Dexie atau idb" not in a.split("No repo")[0]       # a tag in a title is the text of a text node
    assert "PRD kategori" in a and "<span.kt>research</span>" not in a.split("athena")[0]
    w = out["waiting"]
    assert "Antrean <b>x</b>" in w and "PRD kategori" not in w and "athena" not in w and "No repo" not in w
    r = out["research"]
    assert "Dexie atau idb" in r and "ledger-cli" not in r
    t = out["toggled"]
    assert "[false]" in t and "PRD kategori" not in t and "buffer" in t                                          # a closed group shows no job; an opened one does
    assert "No matching jobs." in out["none"]
    assert out["badge1"] == "false|1" and out["badge0"] == "true|0" and out["badge12"] == "false|9+"
    assert out["summary"] == "5 jobs · 12 waiting" and out["panelcost"] == "Recorded stage cost: $0.2400"
    c = out["cost"]
    assert "Recorded stage cost" in c and "Total (5 jobs in the list): $0.2400" in c and "Code: $0.0300" in c and "Research: $0.1400" in c and "PRD: $0.0700" in c
    assert "1 job has a stage with no cost figure: not counted, not zero." in c
    assert "Only stage figures recorded in the job list (the newest only)." in c and "ledger-cli: PRD kategori" in c and "athena: buffer" not in c   # a job that cost nothing is not listed


def test_the_decisions_page_lists_what_waits_with_fixed_labels_counts_a_draft_job_once_and_says_when_it_may_be_incomplete():
    out = json.loads(node(HERE / "chat_ui_smoke_nav.js", APP))
    assert out["need"] == "false|5|5 jobs · 5 waiting|5 items waiting for you"            # 4 waiting rows + the one open job that is not the draft's own job (jc counts once)
    d = out["decisions"]
    assert d.index("Waiting for you") < d.index("Open jobs") and "Plan ready for your decision" in d and "Draft of issue 2 is ready for you" in d
    assert "Start issue 3 (drafter)" in d and "Queue waits for your go (money)" in d and "a <b>plan</b>" in d and "old job" in d and "draft job" not in d
    n = out["decisionsNotes"]
    assert "The daily cap could not be computed: the queue's go and the steps of queues whose go was more than 24 hours ago are not listed." in n and "Not everything was checked: this list may be incomplete." in n
    assert "Nothing is waiting for you." in out["nothing"] and "Waiting for you" not in out["nothing"] and "Open jobs" not in out["nothing"]
    w = out["panelwaiting"]
    assert "draft job" in w and "other" not in w                                          # the panel's Waiting filter follows the waiting rows' jobs too


def test_the_queue_progress_bar_counts_only_applied_items_and_is_absent_without_a_state_or_a_count_or_when_closed():
    out = json.loads(node(HERE / "chat_ui_smoke_nav.js", APP))
    bars = [b.split("|")[0] for b in out["bars"]]
    assert bars == ["5/5", "", "", "3/1", "", ""]                                  # DONE 5/5, CLOSED none, no state none, WAITING 3/1, a PRD none, a queue of 0 items none
    n = out["nulls"]
    assert "Start the next issue (drafter)" in n and "Draft of the next issue is ready for you" in n and "null" not in n and "undefined" not in n
    assert "Could not refresh this list: the rows shown may be out of date." in n
    assert n.count("athena") == 1                                                    # a queue row whose title is its repository's name shows it once


def test_the_cost_view_has_two_different_numbers_booked_and_recorded_and_never_shows_unknown_as_zero():
    out = json.loads(node(HERE / "chat_ui_smoke_nav.js", APP))
    assert "Loading…" in out["costNull"] and "Booked against the daily cap" in out["costNull"]
    ok = out["costOk"]
    assert "Booked (last 24 hours): $1.08 of $7.00" in ok and "Left: $5.92" in ok and out["bar"] == "7/1.08"
    assert "The cap counts the full limit of every job, start, reply and queue started from this chat in the last 24 hours, not what they spent. A request whose own limit is more than Left is refused." in ok
    assert "Left: $0.00" in out["costOver"] and out["barOver"] == "7/7"                 # over the cap: the bar stops at full, nothing is negative
    for key in ("costUnknown", "costFailed"):
        assert "The daily cap could not be computed right now." in out[key] and "Booked (last 24 hours)" not in out[key] and "$0.00" not in out[key].split("Recorded in the last 24 hours")[0]
    assert "Booked (last 24 hours)" in out["costZero"] and "$0.00 of $0.00" in out["costZero"] and "<progress" not in out["costZero"]       # a cap of 0 has no bar
    day = out["cost"].split("Recorded in the last 24 hours")[1].split("Recorded stage cost")[0]
    assert "Total (3 jobs created): $0.1700" in day and "Code: $0.0300" in day and "Research: $0.1400" in day and "PRD" not in day.replace("Recorded", "")     # j2 is 25 hours old, j5 has no readable date
    assert "Money still being spent by a running stage is not in it yet." in day
    allj = out["cost"].split("Recorded stage cost")[1]
    assert "Total (5 jobs in the list): $0.2400" in allj and "PRD: $0.0700" in allj and "1 job has a stage with no cost figure: not counted, not zero." in allj


def test_the_cost_view_survives_odd_numbers_and_reads_the_24_hours_from_the_job_id():
    out = json.loads(node(HERE / "chat_ui_smoke_nav.js", APP))
    s = out["costStrings"]
    assert "The daily cap could not be computed right now." in s and "Booked (last 24 hours)" not in s and "The cap counts the full limit" in s     # a number that arrives as text is no number; the note stays
    assert "Booked (last 24 hours): $7.00 of $7.00" in out["costRound"] and "Left: $0.00" in out["costRound"]
    # 12:00 on 2026-11-25 is "now": 4 h old yes; 25 h no; exactly 24 h yes; 23 h 59 min 59 s yes; 2027 no; one second in the future no; not a job id no; upper case hex no
    assert out["recent"] == "10110000"
    assert "The list holds only the newest 100 jobs: this total may be incomplete." in out["cost100"] and "may be incomplete" not in out["cost"]


def test_the_draft_page_marks_every_diff_line_by_its_first_character_shows_notes_as_model_text_and_leaves_the_page_when_the_tab_changed():
    out = json.loads(node(HERE / "chat_ui_smoke_draft.js", APP))
    assert out["blockLines"] == "hdr,hdr,hunk,ctx,del,add,add,del,ctx,add"               # `+++i;` is an added line, `--x` a removed one: only the first two lines are headers
    assert "<div.dl.add>+<b>tag</b></div>" in out["blockText"]                              # a tag in the text is the text of a text node
    p = out["page"]
    assert "Draft details" in p and "Draft sha: </b>aaaaaaaaaaaa" in p and "may write" in p and "tests/test_a.py::test_x" in p
    assert "old text matches the recorded hash" in p and "no recorded hash to check the old text against" in p
    assert "the old text does NOT match the recorded hash: this diff may not be against the version the drafter saw" in p and "The diff is cut here: it is longer than the page shows." in p
    assert "No difference between the old text and the new text." in p
    assert "removed (written by a model)" in p and "no <i>longer</i> true" in p and "modified (written by a model)" in p
    assert "(path not shown)" in p and "the path is not shown" in p and "unavailable" in p
    assert "Only the first 6 of 7 files are shown." in p and "The writer's plan is not available for this draft." in p
    assert "step (written by a model)" in p and "risk (written by a model)" in p and "not proven by the machine (written by a model)" in p
    assert out["state"] == "1;j20261117_110000_aaa1;draft;/api/draft/j20261117_110000_aaa1"
    assert "None: the draft only adds new tests." in out["none"] and "Only the first" not in out["none"]
    assert "The draft details cannot be read." in out["failed"]
    assert out["leftTab"] == "<section></section>"                                            # an answer that arrives after the person left the Queue tab draws nothing
    assert out["stale"] == "<section></section>" and out["fresh"] is True                      # an older answer draws nothing; the newest does
    assert "The list of changed tests cannot be read." in out["unreadable"] and "None: the draft only adds new tests." not in out["unreadable"]


# ---- SPEC_CHAT_APPLY_REPLY PR3: the real installActions and replyBox on a tiny DOM -----------------------------------------------------------

def test_the_reply_box_and_the_install_buttons_open_only_when_the_rules_say_and_send_only_the_allowed_fields():
    out = json.loads(node(HERE / "chat_ui_smoke_apply.js", APP))
    assert out["reply_buttons"] == [["", "Prepare reply", True]] and out["reply_value_empty"] == "" and out["reply_click_while_empty"] == "[]"
    assert json.loads(out["reply_sent"]) == [{"action": "prd_reply", "job": "j1", "message": "use two decimals"}]
    assert "<textarea" in out["reply_write_failed"] and "Prepare reply" in out["reply_write_failed"]       # a failed write can be answered too
    assert all(h == "<div.nav></div>" for h in out["reply_other_states"])                       # no box on a plan that is approved, being written or accepted
    assert out["reader_buttons"] == [["go", "Run the two patch readers (money is spent)", False]]
    assert json.loads(out["reader_sent"]) == [{"action": "patch_read_run", "job": "j1"}]
    for k in ("install_fine", "install_concern"):
        x = out[k]
        assert x["before_diff"]["go_off"] is True and x["before_diff"]["tick_off"] is True      # nothing opens before the whole patch is on the page
        assert x["ticked_but_no_diff_click"] == "[]" and x["after_diff"]["html_has_diff"] is True and x["after_diff"]["tick_off"] is False
        assert x["unticked_go_off"] is True                                                    # unticking closes it again
    assert out["install_fine"]["before_diff"]["has_reason_field"] is False and out["install_fine"]["after_diff"]["go_off"] is False
    assert json.loads(out["install_fine"]["sent"]) == [{"action": "code_apply", "job": "j1", "sha": "a1b2c3d4e5f6"}]
    c = out["install_concern"]
    assert c["before_diff"]["has_reason_field"] is True and c["after_diff"]["go_off"] is True and c["no_reason_click"] == "[]" and c["reason_typed_go_off"] is False
    assert json.loads(c["sent"]) == [{"action": "code_apply", "job": "j1", "sha": "a1b2c3d4e5f6", "reason": "because it is only a nit"}]
    for k in ("install_cut", "install_changed"):                                                # a patch that is cut or not the one on the card never opens the button
        assert out[k]["go_off"] is True and out[k]["tick_off"] is True and out[k]["prepared"] == "[]"
    assert "the cap of this job is spent" in out["refused"] and "<button" not in out["refused"]
    assert "never marked applied" in out["started_warning"] and "2026-11-28T01:02:03Z" in out["started_warning"]


def test_a_finished_code_job_in_decisions_gets_a_way_to_the_install_card_and_nothing_else_does():
    out = json.loads(node(HERE / "chat_ui_smoke_apply.js", APP))
    assert "Open install card" in out["decide_ready"] and "Read the patch on the install card" in out["decide_ready"] and "Reject" in out["decide_ready"]
    assert json.loads(out["decide_ready_calls"]) == ["mode:cards", "install:j1"]                      # navigation only: nothing is prepared from this button
    assert "Open install card" not in out["decide_waiting"] and "Read the draft in the viewer" in out["decide_waiting"]
    assert "Open install card" not in out["decide_issue"]


def test_the_job_summary_is_composed_from_card_fields_and_says_only_what_they_say():
    out = json.loads(node(HERE / "chat_ui_smoke_summary.js", APP))
    labels = lambda r: [x[0] for x in r]
    text = lambda r: " | ".join(x[1] for x in r)
    assert labels(out["issue_wait"]) == ["Permintaan", "Hasil", "Menunggu kamu"] and "3 contoh perilaku baru" in text(out["issue_wait"])
    assert out["issue_wait"][0][1] == "Do the thing more"                                              # first text folded to one line
    assert "tanpa contoh" in text(out["issue_none"]).lower() and "(model)" in text(out["issue_none"])
    assert "Sudah diserahkan ke job kode j1" in text(out["issue_handed"]) and "Menunggu kamu" not in labels(out["issue_handed"])
    r = out["code_ready_open"]
    assert labels(r) == ["Permintaan", "Hasil", "Pembaca patch", "Menunggu kamu"] and "2 berkas disentuh. Paket review valid." == r[1][1]
    assert "bukan bukti" in r[2][1] and "Kartu pasang terbuka" in r[3][1]
    assert "Belum terpenuhi: ada contoh perilaku yang baru" in out["code_ready_closed"][3][1] and "terbuka" not in out["code_ready_closed"][3][1]
    assert "bukan bukti" not in out["code_concerns"][2][1] and "ragu" in out["code_concerns"][2][1]
    assert "tidak valid" in out["code_invalid"][1][1]
    assert "tertutup" in out["code_open_missing"][3][1]                                                  # open only when the card says true
    assert "first false" in out["code_two_false"] and "second false" not in out["code_two_false"]        # the first check that is false
    ap = text(out["code_applied"])
    assert "push, merge atau deploy" in ap and "satu commit" in ap and out["code_applied"][3][1].startswith("Tidak ada.")
    assert "Pembaca patch" not in labels(out["code_running"]) and "Belum ada patch" in text(out["code_running"])
    assert "Pembaca patch" not in labels(out["code_approval"]) and "Draf menunggu persetujuan" in text(out["code_approval"])
    assert out["code_cut"].startswith("2+ berkas")
    assert "6 klaim: 5 didukung sumber, 0 sebagian, 1 tidak terbukti" in text(out["research_checked"]) and "bukan perintah dari Argus" in text(out["research_checked"])
    assert "belum diperiksa" in text(out["research_unchecked"]) and "klaim:" not in text(out["research_unchecked"])
    assert "Rencana 2 langkah (giliran w2)." in text(out["prd"]) and "terima atau balas penulis" in text(out["prd"]) and "Menunggu kamu" in labels(out["prd"])
    assert "basi" in text(out["prd_stale"]) and "Menunggu kamu" not in labels(out["prd_stale"])
    for k in ("refused", "null_facts"):
        assert out[k] == [["Ringkasan", "Ringkasan tidak tersedia untuk job ini. Tabel tahap di bawah tetap benar."]]
    assert out["manager"][0][0] == "Ringkasan" and out["long_request"] == 200
    assert "0 klaim" in text(out["odd"]) and "NaN" not in text(out["odd"]) and "<b>" not in text(out["odd"])      # an odd count is zero, never shown
    assert out["det_issue"] == "<details><summary>Teks issue lengkap</summary><p.jfull>full text</p></details>"
    assert "(2+)" in out["det_code"] and out["det_none"] is None


def test_the_job_detail_asks_for_the_summary_and_the_only_button_is_the_install_link():
    js = APP.read_text()
    assert "loadSummary(d.job, sumHost);" in js and "SUMMARY_ROUTE = { issue: \"/api/issues/\", code: \"/api/approve/code/\", research: \"/api/research/\", prd: \"/api/approve/prd/\" }" in js
    body = js[js.index("function loadSummary("):js.index("  function open(id)")]
    assert body.count("prepare(") == 0 and body.count("post(") == 0 and body.count("addEventListener") == 1
    assert 'job.kind === "code" && job.state === "REVIEW_READY"' in body and "if (current !== job.id) { return; }" in body
    assert "innerHTML" not in js[js.index("function summaryRows("):js.index("  function open(id)")]


def test_the_approve_button_of_a_standalone_job_prepares_job_approve_with_the_job_and_the_sha_only():
    out = json.loads(node(HERE / "chat_ui_smoke_apply.js", APP))
    assert "Approve draft" in out["decide_approve"] and "Reject" in out["decide_approve"] and "Abandon" in out["decide_approve"]
    assert json.loads(out["approve_sent"]) == [{"action": "job_approve", "job": "j3", "sha": "61e2d8a4e71f"}]      # no reason, nothing else
    assert out["approve_off_without_sha"] is True
    assert "Approve draft" not in out["decide_no_approve"]


def test_a_drawing_that_is_no_longer_shown_ignores_the_diff_answer_and_the_tick_stays_off():          # F47 phase E: alive() replaces the card view's guard
    out = json.loads(node(HERE / "chat_ui_smoke_apply.js", APP))
    assert out["not_alive"] == {"tick_off": True, "html_has_diff": False}


def test_a_card_shows_one_plain_sentence_on_top_and_the_technical_rows_in_a_fold_the_flags_and_the_money_stay_out():          # F48
    out = json.loads(node(HERE / "chat_ui_smoke_steps.js", APP))
    h = out["card:draft_approve"]
    assert "Technical details</summary><div.tech>" in h and h.index("Technical details") < h.index("Cost exposure counted") and "Draft sha: </b>aaaaaaaaaaaa" in h.split("Technical details")[1]
    assert "Draft sha" not in h.split("Technical details")[0] and "Job: </b>" not in h.split("Technical details")[0]
    assert h.index("machine flag") < h.index("Technical details")                                                             # the machine's marks stay above the fold
    assert "<p.note plain>Let the agent write the code from this draft of the queue. It only prepares a patch; nothing is installed.</p>" in h and h.index("plain") < h.index("machine flag")     # the plain sentence comes first


def test_the_start_card_shows_the_plain_sentence_the_one_cap_that_matters_and_keeps_the_long_issue_and_the_codes_in_folds():          # F50
    out = json.loads(node(HERE / "chat_ui_smoke_steps.js", APP))
    h = out["card:issue_start:7"]
    top = h.split("<details.more>")[0]
    assert "Start the code job: the drafter writes the tests and a plan." in top and "At most $0.5000 can be spent on this step." in top
    assert "Tambah" not in top and "Isi panjang issue" not in top and "j9" not in top and "ledger_py312" not in top and "abcabcabcabc" not in top
    assert "<summary>The full issue text (written by a model)</summary><p.msg>Tambah opsi.\n\nIsi panjang issue.</p></details>" in h
    assert h.count("Isi panjang issue") == 1
    assert "Issue title: </b>Tambah <b>opsi</b>" in h.split("Technical details")[1]                                          # the title is a technical row now
    d = out["card:draft_approve"]
    assert "<summary>The issue text (written by a model)</summary>" in d and "issue text (written by a model, from the PRD writer)" in d.split("The issue text (written by a model)")[1]


def test_the_drawer_draws_one_row_per_topic_and_a_tap_opens_it_and_closes_the_drawer():          # F53, SPEC_CHAT_SIDE_TOPICS
    out = json.loads(node(HERE / "chat_ui_smoke_topics.js", APP))
    assert out["when"][0] == out["todayExpected"] and out["when"][1] == out["earlierExpected"] and out["when"][2:] == ["", "", ""]
    assert out["states"] == [["Open", "ok"], ["Ended: continue", "warn"], ["State unknown", ""], ["State unknown", ""], ["State unknown", ""]]
    assert out["beforeLoad"] == [0, True] and out["none"] == [0, False, True]                                        # nothing is said before the answer; an empty list says so; no archived fold when nothing is archived
    assert out["rows"][0] == 2 and out["rows"][1] is True
    h = out["rows"][2]
    assert "<span.jt>Tambah <b>opsi</b> yang panjang sekali dan terpotong…</span>" in h                              # the title is a text node (the fake DOM prints it raw)
    assert "<span.state ok>Open</span><span> · 29 Nov " in h and "<span.state warn>Ended: continue</span><span> · today " in h
    assert "Sudah selesai" not in h                                                                                  # an archived topic is not in Recents
    assert out["opened"] == [["jT1", "jT2"], ["close", "close"]]


def test_the_archived_list_has_restore_and_no_open():
    out = json.loads(node(HERE / "chat_ui_smoke_topics.js", APP))
    assert out["archived"][:4] == [1, False, True, "Archived (1)"] and "Sudah selesai" in out["archived"][4] and "<button.smore>Restore</button>" in out["archived"][4]
    assert out["restore"] == [False, True, "Restore"]                                                                # unfolded; the title button is disabled: only Restore acts
    assert out["restoreCall"] == [["/api/topics/archive", {"topic": "jT5", "archived": False}]]


def test_the_row_menu_rename_and_archive_send_exactly_the_two_bodies_and_nothing_is_applied_before_the_answer():
    out = json.loads(node(HERE / "chat_ui_smoke_topics.js", APP))
    assert out["menu"][:2] == ["jT1", 3] and "<button>Rename</button><button>Archive</button>" in out["menu"][2] and out["menu"][3:] == ["true", "menu"]
    assert out["menuMoved"] == ["jT2", 2, 3]                                                                         # one menu at a time
    assert out["renaming"] == ["jT2", "input", "Topik kedua", "Rename topic", 60]
    assert out["escape"] == [1, None, "button"]                                                                      # Escape in the box cancels the rename only (stopPropagation) and the title is back
    assert out["rename"][0] == [["/api/topics/rename", {"topic": "jT2", "title": "Nama baru"}]] and out["rename"][1:3] == [None, None]
    assert out["archive"] == [[["/api/topics/archive", {"topic": "jT1", "archived": True}]], ["new", "load"]]       # archiving the open topic leaves the chat on the new-topic view
    assert out["archiveOther"] == [[["/api/topics/archive", {"topic": "jT2", "archived": True}]], ["load"]]
    assert out["search"] == [1, 0]
    assert out["refused"] == [["", "the title holds text the harness cleans away"], False, 1]                       # the server's sentence is said; the box stays; the page is free again


def test_a_poll_does_not_redraw_an_open_menu_or_a_rename_box():
    out = json.loads(node(HERE / "chat_ui_smoke_topics.js", APP))
    assert out["pollKeepsMenu"] == 3 and out["pollKeepsBox"] == "input"


def test_a_writers_start_confirms_its_own_card_after_the_servers_delay_only_when_the_card_is_clean_and_one_turn_is_small():          # F56
    out = json.loads(node(HERE / "chat_ui_smoke_onetap.js", APP))
    assert out["safeSafe"] == [True, True, True] and not any(out["safeNot"])
    assert out["tap"] == {"timers": [1400], "confirms": 0} and out["tapDelay"]["timers"] == [2900]                    # the delay is the server's (min_delay_s) plus 400 ms, then one confirm
    assert out["noTap"]["timers"] == [] and out["flagged"]["timers"] == [] and out["big"]["timers"] == [] and out["research"]["timers"] == []
    assert out["otherCard"] == 0 and out["sentAlready"] == 0 and out["fires"] == 1                                    # another card on screen, or a confirm on its way: nothing is confirmed twice or wrongly


def test_accept_plan_panel_sends_only_the_job_the_ticks_and_the_auto_next_choice_and_the_guard_counts_them():          # F60 (SPEC_ACCEPT_PLAN)
    out = json.loads(node(HERE / "chat_ui_smoke_accept.js", APP))
    assert out["refused"] == {"text": ["queue q1 is already approved"], "buttons": 0}
    assert out["initial"] == {"disabled": True, "inputs": 3, "autoDefault": True} and out["afterTick"] is True and out["shortReason"] is True and out["ready"] is False
    assert out["sentOn"] == [{"action": "plan_accept", "job": "j1", "auto_next": "1", "ack": "1,2", "reason": "a long enough reason"}]
    assert out["sentOff"][0]["auto_next"] == "0" and out["sentWhileDisabled"] == 0
    assert out["plain"] == [{"action": "plan_accept", "job": "j1", "auto_next": "1"}]
    assert (out["untouched"], out["ticked"], out["changedAuto"], out["typed"]) == (False, True, True, True)
    assert out["result"][:3] == ["Done: The plan was accepted.", "Done: The queue's money was released.", "Not done: The drafter of issue 1 started (a few minutes)."] and "stopped at the" in out["result"][3]


def test_a_prd_whose_queue_is_already_approved_offers_no_accept_button():          # F61: the old PRD of yesterday still showed it; the server refuses, the page must not offer it. F71: the button lives in the room only
    js = APP.read_text() if hasattr(APP, "read_text") else open(APP).read()
    assert 'var ROOM_RUNNING = ["WAITING", "STOPPED", "DONE"]' in js
    assert 'return j.text_only !== true && j.state === "AWAITING_HUMAN" && !(d.queue && ROOM_RUNNING.indexOf(d.queue.state) >= 0);' in js
    assert 'var accept = roomCanAccept(d);' in js and js.count("acceptButton(") == 2         # the definition and the room's one call; no step offers it


def test_the_install_card_says_that_the_next_issue_starts_by_itself():          # F63
    js = open(APP).read() if not hasattr(APP, "read_text") else APP.read_text()
    assert 'if (card.then_step) { say(c, "mesin", "then, by itself", "After the install, the drafter of issue " + String(card.then_step.item) + " starts by itself (at most " + usd(card.then_step.drafter_cap_usd) + "). Its draft still waits for you.", "say warn"); }' in js


def test_the_install_card_reads_the_readers_in_plain_sentences_and_folds_the_technical_part():          # F64
    js = open(APP).read() if not hasattr(APP, "read_text") else APP.read_text()
    body = js.split("function readerKind")[1].split("function diffBlock")[0]
    assert '"Pembaca " + (i + 1) + " tidak menemukan masalah."' in body and '" ragu dengan patch ini."' in body and "readersLine(rs)" in body          # F77: the plain sentences are Indonesian
    assert 'if (k !== "ok") { modelLine(box, x.note); }' in body                       # only what a doubtful or remarking reader said is on top, as its own labelled words
    assert body.index('el("details", "more")') > body.index("Ini pernyataan model") and '"Rincian teknis pembacaan"' in body
    assert body.count("modelLine(") == 2                                                 # the second one is inside the fold


def test_direct_modes_show_only_while_the_in_page_switch_is_on_and_nothing_is_kept_in_the_browser():          # F66
    out = json.loads(node(HERE / "chat_ui_smoke_direct.js", APP))
    assert out["off"] == {"text": "Direct modes: off", "checked": "false", "hidden": [True, True]}
    assert out["on"] == {"text": "Direct modes: on", "checked": "true", "hidden": [False, False]}
    assert out["junk"] == [True, True]                                                    # only the boolean true turns it on
    assert "localStorage" not in (open(APP).read() if not hasattr(APP, "read_text") else APP.read_text())


def test_the_chat_tab_is_always_the_foreman_and_a_sent_direct_request_goes_back_to_it():          # F66
    js = open(APP).read() if not hasattr(APP, "read_text") else APP.read_text()
    assert 'setMode(t === "chat" ? "manager" : t)' in js and "lastChat && lastChat" not in js
    blk = js.split('if (mode !== "manager" && (body.action === "prd_new"')[1].split("if (mode === \"research\")")[0]
    assert 'body.action === "research_new" || body.action === "issue_new")) {' in blk and 'setMode("manager");' in blk and "slot.appendChild(kept);" in blk and "pending = kept;" in blk
    assert 'dock").hidden = !inChat || mode === "status"' in js


def test_a_reading_started_from_a_foreman_proposal_is_one_tap_only_with_a_manager_source_no_secret_file_left_out_and_small_caps():          # SPEC_FOREMAN_READ_ROUTE
    out = json.loads(node(HERE / "chat_ui_smoke_readroute.js", APP))
    assert out["clean"] is True and out["capAtLimit"] is True
    for k in ("noSource", "otherSource", "withheldName", "withheldContent", "noCounts", "stringCounts", "turnCapHigh", "jobCapHigh", "turnCapZero", "capString", "nullCard", "other"):
        assert out[k] is False, k
    assert out["writerStill"] is True and out["writerWithCounts"] is False                                           # the writers' own rule is as it was
    assert out["bodyRead"] == {"action": "project_research_new", "repo": "pos-kafe", "message": "Apa yang kurang?", "source_job": "j20261206_000000_aaaa", "source_turn": "4"}
    assert out["bodyReadNoRepo"] is None and out["bodyEdit"]["repo"] == "athena" and out["bodyEdit"]["message"] == "b" and out["bodyResearch"]["action"] == "research_new"


def test_after_evidence_no_card_starts_by_one_tap_whatever_the_route():          # SPEC_FOREMAN_READ_CONTEXT 3
    out = json.loads(node(HERE / "chat_ui_smoke_readroute.js", APP))
    for k in ("evidenceRead", "oneTapFalseRead", "evidenceWriter", "oneTapFalseWriter"):
        assert out[k] is False, k
    assert out["evidenceFalseWriter"] is True and out["clean"] is True                                                  # only a true flag blocks


def test_the_accept_panel_offers_the_number_readers_and_the_acceptance_of_their_concerns_with_the_persons_own_tick_and_reason():          # SPEC_CHAT_EXAMPLES_READ 5, 9
    out = json.loads(node(HERE / "chat_ui_smoke_examples.js", APP))
    assert out["read"] == {"text": "the numbers of issue 1 have no two agreeing readings", "buttons": 1}
    assert out["readSent"] == [{"action": "examples_read_run", "job": "j1"}]
    assert out["acceptInputs"] == 4 and out["acceptDefaults"] == [True, True] and out["acceptStart"] is True
    assert out["afterTick"] is True and out["shortReason"] is True and out["ready"] is False
    assert out["sentBoth"] == [{"action": "examples_accept", "job": "j1", "items": "1,3", "reason": "alasan yang cukup panjang"}]
    assert out["sentOne"][0]["items"] == "1" and out["noneTicked"] is True and out["sentWhenNoneTicked"] == 0
    assert out["untickedRead"] is True                                   # un-ticking "I read the concerns" disarms the button again
    assert out["refused"] == {"text": ["busy"], "buttons": 0}


def test_the_page_names_the_new_actions_where_it_must():
    js = open(APP).read()
    for needle in ('examples_read_run: "remaining_usd"', 'card.action === "examples_read_run" ? "The two number readers are running', 'body.action === "examples_accept"',
                   'card.action === "examples_accept" ? "Your acceptance is recorded'):
        assert needle in js
    assert "card.readers.note" in js and "reader_ids" in js                     # the new card uses reader_ids: the `readers` object keeps its own meaning


def test_the_install_card_offers_the_exception_for_failed_examples_with_a_second_tick_and_the_persons_own_reason():          # SPEC_CHAT_ALLOW_FAILED_EXAMPLES Rev 1, 5
    out = json.loads(node(HERE / "chat_ui_smoke_allow.js", APP))
    assert out["plain"] == {"boxes": 1, "has_reason": False, "mentions_failed": False}
    assert out["plain_sent"] == [{"action": "code_apply", "job": "j1", "sha": "a1b2c3d4e5f6"}]
    a = out["allow"]
    assert a["boxes"] == 2 and a["has_reason"] is True and a["shows_example"] is True and a["shows_actual"] is True and a["nothing_skipped"] is True
    assert out["allow_start"] is True and out["no_allow_tick_go_off"] is True and out["all_ready_go_off"] is False
    assert out["reason_nine_go_off"] is True and out["patch_tick_off_go_off"] is True
    assert out["allow_sent"] == [{"action": "code_apply", "job": "j1", "sha": "a1b2c3d4e5f6", "reason": "contoh e3 salah tulis oleh writer", "allow": "e3"}]
    assert out["unticked_sent"] == 0
    assert out["withheld"] == {"boxes": 1}


def test_the_install_card_opens_with_a_plain_indonesian_summary_built_from_machine_fields_only():          # F77
    out = json.loads(node(HERE / "chat_ui_smoke_install_plain.js", APP))
    o, c, a, e = out["open"], out["closed"], out["allow"], out["empty"]
    assert "<h3>Ringkasan</h3>" in o and "Tidak ada syarat yang menutup pasang: 2 terpenuhi, 1 tidak berlaku. Ini bukan jaminan aman." in o
    assert "Mengubah 2 file; tidak ada yang ditandai mesin." in o and "Kedua pembaca tidak menemukan masalah." in o and "Job ini sudah memakai $0.1234 dari batas $0.5000." in o
    assert "warn" not in o                                                                  # nothing to warn about: no warning class anywhere in the summary
    assert "Belum bisa dipasang: 2 syarat tidak terpenuhi." in c and "<p.cond bad>(f) label f</p><p.cond bad>(g) label g</p>" in c and "(a)" not in c   # only the conditions that are NO are named
    assert "Mengubah 2 file (dan 3 file lagi yang tidak ditampilkan); 1 ditandai mesin, lihat bagian 3." in c
    assert "Kedua pembaca tidak sepenuhnya sepakat: baca kata pembaca yang ragu, lalu putuskan. Kata mereka ada di bagian 5." in c and "melewati batas." in c
    assert "Pasang tertutup hanya karena contoh yang gagal (b). Kamu bisa menerimanya sendiri di bawah, dengan alasanmu." in a and "Baru satu pembaca yang membaca patch ini." in a and "batasnya tidak tercatat." in a
    assert "Daftar file tidak bisa dibaca." in e and "Belum ada pembaca yang membaca patch ini." in e and "biaya" not in e
    for html in (o, c, a, e):                                                               # no model text and no check's `why` ever reaches the summary
        assert "Ringkasan ini dirangkai dari data mesin, bukan dari kata-kata model." in html
        for word in ("NOTE", "WHY", "img", "written by a model", "dilindungi"):
            assert word not in html
    assert "Pembaca 1 ragu dengan patch ini." in out["reader:closed"] and "DOUBT-NOTE" in out["reader:closed"] and "Pembaca 1 punya catatan kecil." in out["reader:allow"]
    assert "Belum ada catatan pembaca." in out["reader:none"] and "Rincian teknis pembacaan" in out["reader:open"]


def test_the_plain_summary_sits_first_in_the_install_card_and_reads_no_model_field():          # F77
    js = APP.read_text()
    body = js.split("function installPlain")[1].split("function drawInstall")[0]
    for banned in (".note", ".why", "purpose", "modelLine", "innerHTML", "get(", "post(", "fetch"):
        assert banned not in body
    draw = js.split("function drawInstall")[1].split("// ---- T2")[0]
    assert draw.index("card.appendChild(installPlain(d));") < draw.index('sec(card, "1. What is the purpose?")')
    assert draw.index("cardHead(card,") < draw.index("installPlain(d)")


def test_f80_the_prd_fill_button_sits_under_the_readings_answer_and_only_fills_the_form():
    """F80 (Atha 2026-12-12): "Jadikan bahan PRD" next to "Buka layar penuh" in the foreman chat; the old button of the project question screen is gone."""
    out = json.loads(node(HERE / "chat_ui_smoke_prd_fill.js", APP))
    s = out["summary"]
    assert s["button"] and s["box"].index("Jadikan bahan PRD") < s["box"].index("Buka layar penuh")
    assert s["after"] == ["setMode:prd", "grow"] and "POST" not in s["after"] and "PREPARE" not in s["after"] and not any(c.startswith("GET") for c in s["after"])   # nothing is sent, nothing starts
    assert s["repo"] == "bulking-app" and s["options"] == ["bulking-app"]
    assert s["text"] == ("Pertanyaan ke proyek: Bagaimana data makan disimpan?\n\nRingkasan pembaca (tulisan model, belum dicek manusia):\nRINGKASAN singkat"
                         "\n\nPermintaan PRD (tulis di sini apa yang harus diubah dan kenapa): ")
    assert s["notes"] == ["Diisi dari jawaban pembaca proyek j20261212_100000_ab12. Ini bacaan model, bukan bukti. Tulis permintaanmu di baris terakhir, ubah bila perlu, lalu tekan Prepare."]
    assert s["back"] and s["back_calls"] == ["setMode:manager"]
    a = out["answer_only"]
    assert a["button"] and "Jawaban pembaca (tulisan model, belum dicek manusia):\nJAWABAN <b>lengkap</b>\n\nPermintaan PRD" in a["text"]
    for name in ("long", "long_astral"):                                                  # cut by code points to the server's PRD limit; the person's request line survives the cut
        assert out[name]["len"] == 4000 and out[name]["text"].endswith("Permintaan PRD (tulis di sini apa yang harus diubah dan kenapa): ")
    for name in ("not_ok", "ok_string", "withheld", "no_answer"):
        assert out[name]["button"] is False and "Jadikan bahan PRD" not in out[name]["box"] and "Buka layar penuh" in out[name]["box"]
