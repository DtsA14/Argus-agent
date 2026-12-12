"""P3 (SPEC_CHAT_MANAGER_P3): the foreman on the page. The page's own functions run in node on a tiny DOM (skipped without `node`); the static facts are read from the files."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
STATIC = HERE.parent / "router" / "chat_static"
JS = (STATIC / "app.js").read_text()
HTML = (STATIC / "index.html").read_text()
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


@pytest.fixture(scope="module")
def out():
    r = subprocess.run(["node", str(HERE / "chat_ui_smoke_manager.js"), str(STATIC / "app.js")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_the_plus_menu_offers_the_foreman_and_the_script_knows_the_mode():
    assert re.search(r'data-mode="manager"[^>]*>Foreman<', HTML) and not re.search(r'data-mode="manager"[^>]*disabled', HTML)
    assert 'm === "manager"' in JS and 'else if (m === "manager") { openIssue = null; formState(); loadManager(); }' in JS
    chrome = JS.split("function setChrome()")[1].split("function closeMenu")[0]
    assert 'mode === "manager"' in chrome and 'mode === "manager"' in JS.split("function updateSummary")[1].split("function setChrome")[0] + chrome
    assert "message.maxLength = f ? 2000 : 6000;" in JS


def test_the_turn_is_posted_with_the_session_and_the_message_and_nothing_else():
    assert re.findall(r'post\("/api/manager/turn", (\{[^}]*\})\)', JS) == ['{ session: job, message: text }']
    assert JS.count('post("/api/manager/turn"') == 1


def test_nothing_of_a_proposal_goes_to_confirm_and_the_proposal_text_is_only_ever_a_text_node():
    box = JS.split("function proposalBox")[1].split("var stepSeen")[0]
    assert "/api/confirm" not in box and "token" not in box and "innerHTML" not in JS
    assert box.count("var pb = proposalBody(e);") == 2 and box.count("prepare(") == 2 and box.count("{ oneTap: true }") == 2                      # F48/F56: both buttons send the one body; a writer's is one tap
    body = JS.split("function proposalBody")[1].split("function proposalEditor")[0]
    assert re.findall(r'\{ action: "(\w+)"', body) == ["issue_new", "prd_new", "research_new", "project_research_new"]
    assert "body.source_job = mgr.data && mgr.data.job ? mgr.data.job : mgr.job" in body and "body.source_turn = String(e.n)" in body and 'p.route === "issue" && repo' in body and 'p.route === "prd" && repo' in body and "over.repo" in body


def test_the_source_is_added_to_a_form_only_from_a_proposal_and_every_move_clears_it():
    assert JS.count("fromProposal = null;") >= 2 and "fromProposal = { job: job, turn: e.n }" not in JS            # F53: nothing sets it any more (Edit first is in the topic); the clearing stays harmless
    prep = JS.split("function prepare(body, opts)")[1].split("var ctx")[0]
    assert 'body.action === "research_new" || body.action === "prd_new" || body.action === "issue_new"' in prep and "body.source_job === undefined" in prep
    assert "issue_reply" not in prep and "issue_*" not in prep and 'indexOf("issue' not in prep
    setmode = JS.split("function setMode(m)")[1].split("issueForm.hidden")[0]
    assert "fromProposal = null;" in setmode and "mgrStop();" in setmode


def test_the_card_of_a_session_shows_what_one_confirmation_covers_and_where_a_text_came_from():
    for k in ("ttl_hours", "max_turns", "turn_note", "confirms", "source_note"):
        assert f'["{k}"' in JS
    assert "the foreman's proposal" in JS and "edited by you" in JS


@needs_node
def test_the_foreman_view_is_text_with_its_speaker_and_the_budget_and_time_left(out):
    h = out["open"]
    assert "left $0.1996 of $0.2000" in h and "time left 11 h 59 min" in h
    assert "<p.msg human mine>ide <b>x</b></p>" in h                    # a tag in the text is text, not markup (the fake DOM prints text as it is)
    assert "foreman (a model, not Argus)" not in h and h.count("<p.say foreman>") == 5 and "alasan (ditulis model)" in h
    assert "Foreman menunggu jawaban lu." in h and "Foreman nggak melihat jalur di Argus untuk ini." in h
    assert "This turn failed: unusable" in h and "Belum ada yang dimulai." in h
    assert "The foreman is answering." in out["busy"] and "left unknown" in out["blocked"]
    assert "New topic" in out["none"] and "Topic title (optional)" not in out["none"] and "New topic" not in out["starting"] and "The session is starting." in out["starting"]


@needs_node
def test_a_proposal_button_prepares_the_form_with_its_source_and_starts_nothing(out):
    assert out["buttons"] == ["Mulai", "Ubah dulu", "Mulai dengan ubahan gue", "Siapkan", "Ubah dulu", "Siapkan dengan ubahan gue"]            # F56: writers start by one tap; research still prepares a card
    assert [json.loads(x) for x in out["prepared"]] == [
        {"action": "prd_new", "repo": "ledger-cli", "message": "Tambah <b>ringkasan</b>", "source_job": "j20261126_023857_708b", "source_turn": "1"},
        {"action": "research_new", "message": "Bandingkan dua pustaka", "source_job": "j20261126_023857_708b", "source_turn": "4"}]
    assert out["norepo"] == ["Mulai[off]", "Ubah dulu", "Mulai dengan ubahan gue[off]"]


@needs_node
def test_edit_first_opens_an_editor_in_the_topic_and_prepares_the_same_card_with_the_changed_text_and_the_source(out):          # F53
    assert out["editClosed"] is True and out["editOpen"] is False and out["editStart"] == ["Tambah <b>ringkasan</b>", False, 6000]
    assert out["editBlank"] is True and out["editBlankSent"] == 0                                                   # a blank text sends nothing
    assert [json.loads(x) for x in out["editSent"]] == [{"action": "prd_new", "repo": "ledger-cli", "message": "Teks <b>yang diubah</b>", "source_job": "j20261126_023857_708b", "source_turn": "1"}]
    assert out["editNoMove"] == [0, None]                                                                           # no move to another view, no form filled


@needs_node
def test_a_proposal_without_a_repository_gets_a_repository_box_in_its_editor_and_stays_off_until_one_is_chosen(out):       # F53
    assert out["pickOptions"] == ["Pilih repo", "ledger-cli", "athena"] and out["pickOff"] is True and out["pickOn"] is False
    assert [json.loads(x) for x in out["pickSent"]] == [{"action": "issue_new", "repo": "athena", "message": "Tambah opsi --month <b>x</b>", "source_job": "j20261126_023857_708b", "source_turn": "1"}]


@needs_node
def test_a_turn_is_sent_only_into_an_open_idle_session_with_a_message(out):
    for k in ("sendNoSession", "sendBusy", "sendEnded", "sendEmpty"):
        assert json.loads(out[k])[0] == []
    assert "no open foreman session" in out["sendNoSession"] and "still answering" in out["sendBusy"]
    posted, notes, box, left, polling = json.loads(out["sendOk"])
    assert posted == ['/api/manager/turn {"session":"j20261126_023857_708b","message":"halo mandor"}'] and notes == [] and box == "" and left == 59 and polling is True
    posted, notes, kept, stuck = json.loads(out["sendRefused"])
    assert notes == ["Could not send: the session is busy"] and kept == "halo lagi" and stuck is True          # a refused turn keeps what was typed, and the card then offers a new session
    assert out["timeLeft"] == "11 h 59 min|0 h 1 min|unknown|unknown"


@needs_node
def test_the_offer_to_continue_the_topic_is_the_servers_answer_and_a_refused_turn_is_only_a_note(out):         # F47-C2
    o = out["over"]
    assert o["ended"] is True and o["healthy"] is False and o["busy"] is False
    assert o["unknown"] is False and o["missing"] is False                                                        # no answer, no offer
    assert o["expiredButTrue"] is False and o["poorButTrue"] is False                                            # the page no longer derives it from the time or the money
    assert o["stuck"] is False and out["stuckNote"] is True and out["unknownNote"] is True


@needs_node
def test_the_topic_shows_its_title_its_sessions_the_carried_head_and_the_two_cards_send_exact_bodies(out):    # F47-C2
    h = out["topicHtml"]
    assert "<h2>Ekspor <b>CSV</b></h2>" in h and "<span>2 sessions</span>" in h                                  # the title is a text node (the fake DOM prints it raw)
    assert "<summary>Carried over from the earlier session (by a model and by you)</summary><p.note>kepala</p.note>" in h or "<summary>Carried over from the earlier session (by a model and by you)</summary><p.note>kepala</p>" in h
    assert "Summary so far" not in h and "Continue this topic?" in h and h.count("say foreman") == 0
    assert [json.loads(x) for x in out["continueBody"]] == [{"action": "manager_new", "topic": "jT1"}]
    assert out["newTopicInput"] == [60, "Topic title"]
    assert [json.loads(x) for x in out["newTopicBodies"]] == [{"action": "manager_new", "title": "Judul topik"}, {"action": "manager_new"}]          # a blank title is no title


@needs_node
def test_load_manager_shows_the_chosen_topic_else_the_newest_open_one_and_waits_for_a_session_just_confirmed(out):   # F47-C2
    assert json.loads(out["pickDefault"]) == ["jT2", "jT3", None, False, 0]                                                   # not the newest topic: the newest that can take a turn
    assert json.loads(out["pickChosen"]) == ["jT1", "jT1", None, False, 0]
    assert json.loads(out["pickGone"]) == ["jT2", "jT3", None, False, 0]
    assert json.loads(out["pickWant"]) == ["jT2", "jT3", None, False, 0]                                                      # the confirmed session is picked when it appears
    assert json.loads(out["pickWantLate"]) == [None, None, "jLATER", False, 4]                                                # not listed yet: nothing picked, waiting
    assert json.loads(out["pickNew"]) == [None, None, None, True, 0] and out["newCard"] is True and json.loads(out["pickEmpty"]) == [None, None, None, False, 0]
    assert out["search"] == "13|0"


@needs_node
def test_an_archived_topic_is_never_the_automatic_pick_or_the_chosen_one(out):          # SPEC_CHAT_SIDE_TOPICS Rev 1 item 14
    assert json.loads(out["pickArchivedDefault"]) == ["jT1", "jT1", None, False, 0]            # jT2 (open) is archived: the next unarchived topic, not jT2
    assert json.loads(out["pickArchivedChosen"]) == ["jT1", "jT1", None, False, 0]             # a chosen topic that was archived meanwhile: the default again
    assert json.loads(out["pickAllArchived"]) == [None, None, None, False, 0]                  # all archived: nothing is picked (the new-topic view shows, as for an empty list)


def test_the_topic_code_posts_only_title_or_topic_builds_nothing_and_never_derives_the_offer():
    cards = JS.split("function continueCard")[1].split("function renderManager")[0]
    assert cards.count('prepare(') == 1 and 'topic: d.topic.id' in cards and "innerHTML" not in cards and "title: v" in cards
    panel = JS.split("function loadTopics")[1].split("function loadManager")[0]
    assert "prepare(" not in panel and "post(" not in panel and "innerHTML" not in panel and "textContent" not in panel
    render = JS.split("function renderManager(")[1].split("function pollManager(")[0]
    assert "var over = d.can_take_turn === false;" in render and "expires_in_s" not in render.split("var over")[1].split("\n")[0] and "continueCard(d)" in render


@needs_node
def test_two_quick_sends_post_once(out):
    assert json.loads(out["double"]) == [1, "The foreman is still answering."]


@needs_node
def test_a_turn_answered_after_the_person_left_the_mode_draws_and_polls_nothing(out):
    box, timer, timers, sending = json.loads(out["leave"])
    assert box == "form lain" and timer is None and timers == 0 and sending is False


@needs_node
def test_the_polls_and_the_session_search_are_bounded(out):
    assert out["pollDone"] == "0|"                               # the answer is in: no read, no timer
    assert out["pollBound"] == "2|"                              # three reads allowed: two taken, then it stops
    assert out["search"] == "13|0"                               # one read and twelve retries, then none


def test_the_source_is_cleared_after_a_confirm_and_the_new_session_card_has_its_own_texts():
    cb = JS.split("var c = renderCard(prep, function (r) {")[1].split("mgr.expect = 12")[0]
    assert "fromProposal = null;" in cb
    assert 'if (card.action === "manager_new") { removeCard(c); done(r); return; }' in JS and "The session is being made" not in JS and 'card.action === "manager_new" ? "Foreman view"' in JS      # 2026-12-09: no Started card for a new session; the unknown-status text keeps its Foreman view
    assert 'p.route !== "research" && p.route !== "prd"' in JS


@needs_node
def test_next_steps_are_the_harness_sentences_as_text_and_their_buttons_only_move_the_person(out):
    h = out["next"]
    assert "Next steps (from the harness, not the foreman)" in h and "Research · REPORT_READY · $0.1050:" in h and "PRD · AWAITING_HUMAN · $0.0000:" in h
    assert "Research · RESEARCHING:" in h and "<b>x</b>" in h                # no figure when there is none; a tag in the text is text
    assert out["nextButtons"][:2] == ["Open the report", "Open the Queue tab"] and out["nextNone"] is False
    modes, shown, prepared, posted = json.loads(out["nextClicks"])
    assert modes == ["research", "cards"] and shown == ["j20261126_052522_fcc7"]
    assert prepared == len(out["prepared"]) == 2 and posted == 0              # only the two proposal clicks of the earlier scenario prepared anything; a next-step button adds none


def test_the_next_steps_box_posts_and_prepares_nothing():
    box = JS.split("function nextStepsBox")[1].split("function continueCard")[0]
    assert "post(" not in box and "prepare(" not in box and "/api/" not in box and "innerHTML" not in box
    assert 'setMode("research"); showResearch(n.job);' in box and 'setMode("cards");' in box


def test_a_next_steps_value_that_is_not_a_list_draws_no_box():
    assert "(Array.isArray(d.next_steps) ? d.next_steps : [])" in JS


@needs_node
def test_an_issue_proposal_has_prepare_with_its_source_and_an_editor_in_the_topic(out):                 # F44: SPEC_FOREMAN_ISSUE_PREPARE
    assert out["issueButtons"] == ["Mulai", "Ubah dulu", "Mulai dengan ubahan gue"] and out["issuePrepared"] == 0
    assert "Issue di ledger-cli" in out["issueHtml"] and "The foreman proposes" not in out["issueHtml"] and "Mulai langsung menjalankan penulis issue." in out["issueHtml"]
    assert json.loads(out["issueOpts"]) == ['{"oneTap":true}'] and json.loads(out["preparedOpts"]) == ['{"oneTap":true}', None]          # the writers' Start is one tap; research is not
    assert [json.loads(x) for x in out["issueBodies"]] == [{"action": "issue_new", "repo": "ledger-cli", "message": "Tambah opsi --month <b>x</b>",
                                                             "source_job": "j20261126_023857_708b", "source_turn": "1"}]
    assert out["issueNoRepo"] == ["Mulai[off]", "Ubah dulu", "Mulai dengan ubahan gue[off]"] and "repo belum disebut: pilih lewat Ubah dulu" in out["issueNoRepoHtml"]


def test_the_issue_proposal_code_is_text_only_and_never_moves_to_another_view():       # F53: Edit first is in the topic
    box = JS.split("function proposalBox")[1].split("function nextStepsBox")[0]
    issue = box.split('if (p.route === "issue") {')[1].split("return b;")[0]
    assert "innerHTML" not in issue and issue.count('el("button"') == 2 and 'igo.disabled = !p.repo' in issue and 'setMode(' not in issue and "fromProposal" not in issue
    assert "var pb = proposalBody(e); if (pb) { prepare(pb, { oneTap: true }); }" in issue and "ied.hidden = !ied.hidden" in issue
    editor = JS.split("function proposalEditor")[1].split("var autoState")[0]
    assert "innerHTML" not in editor and editor.count("prepare(") == 1 and "proposalBody(e, { repo: sel ? sel.value : null, message: area.value })" in editor and "setMode" not in editor
    show = JS.split("function showIssue")[1].split("get(")[0]
    assert "if (!keep) { fromProposal = null; }" in show


def test_a_confirmed_issue_card_from_the_foreman_stays_in_the_chat_and_keeps_the_started_card():       # F46
    cb = JS.split('var c = renderCard(prep, function (r) {')[1].split("pending = c;")[0]
    man = cb.split('if (mode === "manager") {')[1].split("return;")[0]
    assert 'body.action === "issue_new" || body.action === "prd_new" || body.action === "project_research_new") && r.job' in man and "fastReload();" in man.split('body.action === "project_research_new") && r.job')[1] and 'setMode("issue")' not in man and "showIssue" not in man            # F48: the person stays in the chat
    assert 'body.action === "manager_new"' in man and 'body.action === "research_new"' not in man          # research stays where it is (its Started card says where it went); a project reading from a proposal reloads the steps (its answer comes under Next steps)


@needs_node
def test_a_summary_is_a_closed_fold_of_text_never_a_foreman_turn_or_a_proposal(out):                   # F47-A
    h = out["summaryHtml"]
    assert "<details.fold><summary>Summary so far (written by a model, used as data)</summary><p.note>Fakta: repo <b>ledger-cli</b></p.note></details>" in h or \
        "<details.fold><summary>Summary so far (written by a model, used as data)</summary><p.note>Fakta: repo <b>ledger-cli</b></p></details>" in h
    assert h.count("say foreman") == 1 and "Siapkan" not in h and "Ubah dulu" not in h and "<b>ledger-cli</b>" in h          # the <b> is text in the fake DOM: textContent only
    assert "<details" not in JS and 'el("details", "fold")' in JS.split("function renderManager(")[1].split("function pollManager(")[0] and "innerHTML" not in JS


@needs_node
def test_the_poll_waits_for_the_foremans_own_entry_not_for_a_count(out):
    assert out["pollDone"].startswith("0|") and out["pollBound"].startswith("2|")                # an answer in: stops at once; none: reads, waits
    assert out["pollSummaryWaits"] == "1|true" and out["pollSummaryDone"].startswith("0|")       # after a compaction a turn adds three entries: the human entry alone does not stop it
    poll = JS.split("function pollManager")[1].split("function sendTurn")[0]
    assert 'e.from === "manager" && e.n >= mgr.before' in poll and "mgr.before + 2" not in poll


# ---- F47 phase D: the steps of a topic (SPEC_FOREMAN_STEPS rev 1) ----------------------------------------------------------------

@needs_node
def test_the_steps_box_shows_fixed_sentences_as_text_and_one_button_per_step_that_has_a_card(out):
    h = out["stepsHtml"]
    assert h.count("<button.go>") == 1 and "<button.go>Send the draft to the agent</button>" in h and "Show the card" not in h and "Open the issue" not in h and "A step is waiting for you: z" in h        # F49: the card's own button, named for what it does
    assert "x <b>y</b>" in h and "Steps of this topic" in h                                                       # the fake DOM prints a text node raw: the text is never parsed
    assert "<p.step-title>Issue writer</p>" in h and "Judul" not in h and "the issue writer (a model) says" not in h and "the writer asks" not in h and "<p.say>w <b>1</b></p>" in h and "<p.say>q1</p><p.say>q2</p>" in h      # F49: no title, no label
    assert "<textarea.reply></textarea><div.actions><button[disabled]>Prepare reply</button></div>" in h
    notes = [x for x in h.split("<p.note>")[1:]]
    assert all("AWAITING_APPROVAL" not in n.split("</p>")[0] and "WRITE_FAILED" not in n.split("</p>")[0] for n in notes)                  # the codes and the cost are only in the Details fold
    assert "<details.more><summary>Details</summary><p.small>Code job jC1 · AWAITING_APPROVAL · cost so far $0.0500</p></details>" in h


@needs_node
def test_a_step_asks_for_exactly_the_three_bodies_and_never_for_an_unknown_action_or_a_draft_approval_without_the_servers_sha(out):
    assert [json.loads(x) for x in out["stepBodies"]] == [{"action": "job_approve", "job": "jC1", "sha": "61e2d8a4e71f"}, {"action": "issue_start", "job": "jI9"},
                                                         {"action": "patch_read_run", "job": "jC1"}]
    assert out["stepNoBody"] == []


@needs_node
def test_the_banner_comes_only_when_a_step_with_a_card_changes_state_and_the_title_follows_what_waits(out):
    assert json.loads(out["bannerFirst"])["banner"] is None and json.loads(out["bannerSame"]) is None                  # the first sight and no change: no banner
    assert json.loads(out["bannerChanged"]) == "A step is waiting for you: The draft waits for you."
    assert json.loads(out["bannerNoAct"]) is None and out["titleWaiting"] == "(!) Argus" and out["titleIdle"] == "Argus"
    assert json.loads(out["autoPick"]) == "jC"                                                                    # the first step whose action is known and whose body can be built


@needs_node
def test_the_first_waiting_steps_card_comes_by_itself_once_per_state_only_while_shown_and_free(out):
    assert out["auto1"] == 1 and out["auto2"] == 1                                                                # a second render of the same state prepares nothing more
    assert out["autoHidden"] == 0 and out["autoPending"] == 0 and out["autoBusy"] == 0 and out["autoMode"] == 0
    assert out["autoOnce"] == [0, 0, 1] and out["noStepsBox"] is True


@needs_node
def test_the_three_blocks_of_the_draft_say_what_the_drafter_declared_and_never_call_a_changed_test_unchanged(out):
    v, w = out["viewHtml"], out["viewHtml2"]
    assert "a.py, <b>t.py</b>." in v and "2 new test file(s); 0 existing test file(s) changed." in v and "The agent is blocked from writing: README.md." in v
    assert "No existing test is changed." in v and "in plain words (written by the drafter, a model)" in v and "Menambah opsi" in v
    assert "no file named." in w and "The draft changes existing tests" in w and "No existing test is changed." not in w and "No protected file is named" in w and "plain words" not in w
    assert "say no and write it in the topic" in v and "say no and write it in the topic" in w


def test_the_step_code_builds_no_body_of_its_own_and_reads_nothing_it_derives():
    box = JS.split("var stepSeen")[1].split("function nextStepsBox")[0]
    assert "innerHTML" not in box and "/api/confirm" not in box and "token" not in box and box.count("prepare(") == 6 and box.count("prepare(body)") == 2            # SPEC_CHAT_EXAMPLES_READ: + two panel buttons, each with the job and the person's own ticks and reason; F48: + the reply box's own prepare; F65: + the step's queue button (the queue id only); F60: + the accept panel's prepare(body) (the job, what was ticked or typed, auto_next)
    assert "sha12" in box and "usd" not in box.split("function topicStepsBox")[0]


def test_the_card_shows_the_readers_line_and_money_as_facts_from_the_server_and_builds_no_text_of_its_own():       # F47-D2
    line = [ln for ln in JS.splitlines() if "card.readers" in ln]
    assert len(line) == 1 and 'fact(c, "Then, by itself", String(card.readers.note))' in line[0] and "card.readers.auto === true" in line[0] and "usd(card.readers.remaining_usd)" in line[0]
    assert "innerHTML" not in line[0] and "readers.reason" not in line[0]


# ---- F47 phase D5: one chat (the steps under the conversation, a used proposal shown as started) -----------------------------------

@needs_node
def test_a_proposal_already_confirmed_shows_started_and_no_button_and_an_unused_one_keeps_its_buttons(out):
    u, n = out["usedHtml"], out["unusedHtml"]
    assert "Sudah dimulai: penulis issue (job jI7). Langkahnya ada di bawah." in u and "Issue di" not in u and "Mulai" not in u.split("Steps of this topic")[0]
    assert "Issue di" in n and "Mulai" in n and "Sudah dimulai:" not in n
    assert out["usedPrd"] is True and out["usedResearch"] is True


@needs_node
def test_the_steps_come_after_the_conversation_and_the_header_counts_the_steps_that_wait(out):
    u = out["usedHtml"]
    assert u.index("halo") < u.index("Sudah dimulai:") < u.index("Steps of this topic")
    assert "1 step waits for you" in u and out["twoWait"] is True and out["noneWait"] is True


def test_the_used_mark_is_read_from_the_server_and_nothing_derives_it_in_the_page():
    box = JS.split("function proposalBox")[1].split("var stepSeen")[0]
    assert "e.used" in box and box.count("e.used.action") == 3 and "innerHTML" not in box
    assert "return b;" in box.split("if (e.used) {")[1].split('if (p.route === "ask")')[0]


# ---- F47 phase E: the install card under the step (SPEC_FOREMAN_APPLY rev 1) -----------------------------------------------------

@needs_node
def test_an_install_step_draws_the_install_card_once_keeps_it_across_redraws_and_prepares_nothing(out):
    assert out["instNoPrepare"] == 0 and out["instGets1"] == 1 and out["instDrawn"] == "abc123abc123"
    assert out["instGets2"] == 1 and out["instKept"] is True and out["instNodeIdentity"] is True            # the same node, the tick and the typed reason with it


@needs_node
def test_the_install_card_is_drawn_again_when_the_steps_state_changes_and_dropped_on_a_leave(out):
    assert out["instGets3"] == 2 and out["instRebuilt"] is True and out["instGets4"] == 3 and out["instGets5"] == 4


@needs_node
def test_a_late_answer_after_a_drop_draws_nothing_and_alive_is_false_after_a_leave_of_the_mode(out):
    assert out["instLate"] is True and out["instAlive"] == [True] and out["instAliveLeft"] is False


@needs_node
def test_only_one_install_card_is_inline_the_other_step_has_a_button_and_only_an_install_step_draws_it(out):
    assert out["instTwo"] == [1, True, "/api/approve/code/jA"] and out["instTwoSwitched"] == ["jB", 2]
    assert out["instOther"] is False and out["instOtherGets"] == 0
    assert out["instWaiting"] == [True, "(!) Argus"]


def test_the_install_code_has_one_fetch_no_prepare_of_its_own_and_every_leave_drops_it():
    box = JS.split("var installNode")[1].split("function issueReplyBox")[0]
    assert box.count('get("/api/approve/code/" + encodeURIComponent(st.job))') == 1 and "prepare(" not in box and "innerHTML" not in box and "installActions(st.job, d, alive)" in box
    assert "installTok === tok" in box and "mode === \"manager\"" in box
    for fn in ("function mgrStop() {", "function openTopic(id) {", "function openNewTopic() {"):
        assert "dropInstall();" in JS.split(fn)[1].split("\n  }\n")[0]
    assert "install" not in JS.split("var STEP_BODY = {")[1].split("function stepKey")[0]


@needs_node
def test_the_reply_box_sends_exactly_the_reply_body_and_a_blank_reply_sends_nothing(out):                    # F48
    assert out["replyOff"] is True and out["replyBlank"] == 0
    assert [json.loads(x) for x in out["replySent"]] == [{"action": "issue_reply", "job": "jI1", "message": "pakai dua desimal"}]


@needs_node
def test_the_newest_unused_proposal_gets_its_card_by_itself_once_and_only_when_shown_and_free(out):         # F48
    assert out["pAuto"] == [1, 1]                                                                              # F56: only research still gets its card by itself
    assert [json.loads(x) for x in out["pBody"]] == [{"action": "research_new", "message": "Bandingkan dua pustaka", "source_job": "j20261126_023857_708b", "source_turn": "1"}]          # the session the entry was read from (mgr.data.job), not mgr.job
    for k in ("pHidden", "pPending", "pBusy", "pSessionBusy", "pUsed", "pNoRepo", "pNotLast", "pResearch", "pPrd"):
        assert out[k] == 0, k                                                                                  # an issue or a PRD proposal gets no card by itself: it starts by the tap on Start
    assert out["pAsk"] == out["pPrd"]


@needs_node
def test_after_a_confirm_the_steps_are_read_now_and_three_more_times_while_the_job_gets_going(out):         # F48
    assert out["fast"][0] == 3 and out["fast"][1] == "3000,9000,20000"


def test_the_proposal_auto_prepare_and_the_steps_never_derive_a_body_in_the_page():
    body = JS.split("function proposalBody")[1].split("function proposalEditor")[0]
    assert "innerHTML" not in body and body.count("body.source_job = mgr.data && mgr.data.job ? mgr.data.job : mgr.job;") == 1
    tail = JS.split("var lastE =")[1].split("\n  }\n")[0]
    assert "proposalSeen[mgr.job + \":\" + lastE.n]" in tail and "!document.hidden" in tail and "!cardOnScreen() && !busy && !d.busy" in tail


# ---- F49: the step's own button beside "Prepare reply", the foreman's reply laid out neatly ----------------------------------------

@needs_node
def test_the_steps_own_button_sits_beside_prepare_reply_and_its_label_names_what_the_card_does(out):
    assert "<div.actions><button[disabled]>Prepare reply</button><button.go>Start the code job</button></div>" in out["sideBySide"]
    assert out["labels"] == [True, True, True]


@needs_node
def test_a_reply_is_laid_out_as_paragraphs_lists_bold_and_code_and_every_character_stays_a_text_node(out):
    f = out["fmt"]
    assert f["paras"] == "<section><p.say foreman>satu</p><p.say foreman>dua</p></section>" and f["crlf"] == "<section><p.say foreman>a</p><p.say foreman>b</p></section>"
    assert f["breaks"] == "<section><p.say foreman>a<br></br>b</p></section>"
    assert f["ul"] == "<section><ul.say foreman><li>a</li><li>b</li></ul></section>" and f["star"] == f["ul"] and f["ol"] == "<section><ol.say foreman><li>a</li><li>b</li></ol></section>"
    assert f["mixed"] == "<section><p.say foreman>intro</p><ul.say foreman><li>a</li><li>b</li></ul></section>"                  # a list right after a lead-in line
    assert f["bold"] == "<section><p.say foreman>ini <strong>tebal</strong> dan <code>kode</code></p></section>" and f["head"] == "<section><p.say foreman><strong>Judul</strong><br></br>isi</p></section>"
    assert f["unmatched"] == "<section><p.say foreman>a ** b `c</p></section>" and f["empty"] == "<section></section>"
    assert f["tag"] == "<section><p.say foreman><b>x</b> & <script>1</script></p></section>"                                   # the fake DOM prints a text node raw: a tag is text, never markup
    assert f["nested"] == "<section><p.say foreman><strong>a `b` c</strong></p></section>"


@needs_node
def test_a_card_that_was_answered_no_longer_blocks_the_next_card_by_itself_but_one_waiting_for_its_confirm_does(out):
    assert out["onScreen"] == [False, True, False]


def test_the_formatter_builds_elements_only_and_the_replies_go_through_it():
    fmt = JS.split("var LIST_ITEM")[1].split("function proposalBody")[0]
    assert "innerHTML" not in fmt and "insertAdjacentHTML" not in fmt and "createTextNode" in fmt and fmt.count("el(") >= 6
    assert 'formatText(c, e.say, "say foreman");' in JS and "c.done = true;" in JS


# ---- F50: the live progress line, the reply box that keeps what was typed ------------------------------------------------------------

@needs_node
def test_the_progress_line_is_changed_in_place_while_only_the_numbers_change_and_the_view_is_drawn_again_for_a_real_change(out):
    assert out["pgFirst"] is True and out["pgTimer"] == 1
    assert out["pgInPlace"] == [True, True, True, True]                                                         # the same node, the same view element, the new text, no old text
    assert out["pgRedrawOnState"] is True and out["pgRedrawOnDone"] is True


@needs_node
def test_the_steps_are_read_every_five_seconds_only_while_something_runs_and_the_tab_is_shown(out):
    assert out["pgNoTimerWhenDone"] == 0 and out["pgNoTimerHidden"] == 0


@needs_node
def test_a_reply_that_was_being_typed_survives_a_redraw_and_is_dropped_on_a_leave_or_when_the_step_moves_on(out):
    assert out["replyKept"] == [True, "jawaban setengah jadi"] and out["replyTwoBoxes"] == 2 and out["replyDroppedOnLeave"] is True
    assert out["replyBothKept"] == [True, True] and out["replyLetGo"] is True


def test_the_progress_code_derives_nothing_and_only_changes_text_nodes():
    box = JS.split("var progressNodes")[1].split("var STEP_LABEL")[0]
    assert "innerHTML" not in box and "prepare(" not in box and "post(" not in box and "[st.job, st.kind, st.state, st.act, st.text, st.sha12, st.writer, st.issue, !!st.progress]" in box
    assert 'document.createTextNode(String(st.progress.line))' in box
    sched = JS.split("function scheduleProgress")[1].split("function mgrStop")[0]
    assert "5000" in sched and "!document.hidden" in sched and 'mode === "manager"' in sched and "!(pending && pending.sent)" in sched
    assert "if (mgr.prog) { clearTimeout(mgr.prog); mgr.prog = null; }" in JS.split("function mgrStop() {")[1].split("\n  }\n")[0]


# ---- F54, first stage: the PRD, its queue and the issues of the queue as steps ---------------------------------------------------------

@needs_node
def test_the_prd_queue_and_item_steps_have_their_own_titles_and_only_a_going_queue_opens_the_queue_card(out):
    h = out["prdHtml"]
    assert "<p.step-title>PRD writer</p>" in h and h.count("<p.step-title>Queue</p>") == 2 and "<p.step-title>Queue issue 2</p>" in h
    assert out["prdLinks"] == ["Open the queue card"]                             # F71: no "Open the plan card" on a PRD or PENDING queue step; the room takes it
    modes, plans, cards = (json.loads(x) for x in out["prdOpened"])
    assert modes == ["cards"] and plans == [] and cards == [["queue", "qQ1"]]
    assert "<p.progress>Writing the code.</p>" in h


@needs_node
def test_f71_a_prd_step_has_no_reply_box_and_no_accept_or_reply_button(out):
    assert out["prdBoxes"] == 0 and out["prdOldButtons"] == 0 and out["roomHintBoxes"] == 0


@needs_node
def test_f74_f71_the_prd_step_and_the_pending_queue_step_open_the_room_and_send_nothing(out):
    assert out["roomBtns"] == 2
    assert out["roomRows"] == ["Buka Ruang PRD", "Buka Ruang PRD|Setujui di Ruang PRD."]          # the PRD has a queue: no line sends the person to a box the room does not show
    modes, rooms = json.loads(out["roomOpened"][0]), json.loads(out["roomOpened"][1])
    assert modes == ["cards", "cards"] and rooms == ["jPRD", "jPRD"]                # a PENDING queue step opens its PRD's room, not the queue
    assert out["roomOpened"][2] == 0 and out["roomOpened"][3] == 0                 # no prepare body, no POST: the room is one read-only GET


@needs_node
def test_f71_the_line_beside_the_room_button_says_what_waits_in_the_room(out):
    r = out["roomHints"]
    assert r["asks"] == ["Buka Ruang PRD|Penulis PRD bertanya, jawab di Ruang PRD."]                     # a question wins over the plan line
    assert r["asksWithQueue"] == ["Buka Ruang PRD"]                                                       # with a queue the room has no box to answer in
    assert r["failed"] == ["Buka Ruang PRD|Penulis PRD gagal menulis; balas di Ruang PRD untuk mencoba lagi."]
    assert r["plan"] == ["Buka Ruang PRD|Setujui atau minta ubah di Ruang PRD."]
    assert r["reply"] == ["Buka Ruang PRD|Jawab atau minta ubah di Ruang PRD."]
    assert r["replyWithQueue"] == ["Buka Ruang PRD"]                                # a queue exists: the PRD can't be changed, so no "minta ubah"
    assert r["writing"] == ["Buka Ruang PRD"]
    assert r["queuePlan"] == ["Buka Ruang PRD|Setujui di Ruang PRD."]
    assert r["queueNoPrd"] == [] and r["queueGoing"] == []


def test_f74_f71_the_room_button_is_ui_only_and_keyed_on_the_prd_or_a_pending_queue():
    fn = JS.split("function openRoomButton(id) {")[1].split("\n  }\n")[0]
    assert 'setMode("cards"); showRoom(id);' in fn and "prepare(" not in fn and "post(" not in fn and "fetch(" not in fn
    box = JS.split("function topicStepsBox(items, banner) {")[1].split('if (st.act === "install") {')[0]
    assert 'var roomId = st.kind === "prd" ? st.job : (st.kind === "queue" && st.act === "plan" && st.prd) ? st.prd : null;' in box
    assert box.count("openRoomButton(roomId)") == 1 and "prd_reply" not in box and "acceptButton(" not in box and "showPlan(" not in box
    hint = JS.split("function stepRoomHint(st, hasQueue) {")[1].split("\n  }\n")[0]
    assert "prepare(" not in hint and "post(" not in hint and "innerHTML" not in hint


def test_a_plan_or_queue_step_has_only_a_link_button_and_no_step_body():
    box = JS.split("var STEP_BODY = {")[1].split("function stepKey")[0]
    assert "plan" not in box and "queue" not in box and "prd_reply" not in box
    row = JS.split('if (st.act === "queue" && !doneG[gOf[idx]]) {')[1].split('if (st.act === "install") {')[0]
    assert "prepare(" not in row and "post(" not in row and 'setMode("cards")' in row and 'showCard("queue", st.job)' in row


@needs_node
def test_the_editors_start_is_one_tap_too(out):                                                           # F56
    assert json.loads(out["editOpts"]) == ['{"oneTap":true}']


def test_the_card_confirms_itself_only_through_its_own_confirm_button_and_only_when_that_is_armed():
    assert "c.confirmNow = function () { if (!ok.disabled) { ok.click(); } };" in JS               # the same click a thumb makes: the armed Confirm, its token, its digest
    card = JS.split("function renderCard(prep, done) {")[1].split("  function prepare(body, opts) {")[0]
    assert "ok.disabled = true;" in card and "var armed = setTimeout(function () { ok.disabled = false; }" in card


def test_finished_groups_are_folded_and_the_newest_live_group_is_last():          # F62: display only
    box = JS.split("function topicStepsBox")[1].split("function stepsAfterRender")[0]
    assert 'if (s0.kind === "queue" && s0.state === "DONE") { doneG[gi] = true; groups[gi].done = true; }' in box
    assert "stepsGroupBox(topicStepGroups(items).reverse()" in box and 'el("details", "more finished")' in box and '"Finished (" + fin.length + ")"' in box
    assert "st.writer.can_reply && !doneG[gOf[idx]]" in box                      # a finished plan offers no reply box


@needs_node
def test_a_proposal_is_the_tail_of_the_foremans_message_in_the_foremans_language(out):
    """2026-12-09 (Atha, form A): no framed box and no English heading; a title line, the request in quotes, the model's reason labelled, the notes in Indonesian; the buttons stay buttons."""
    h = out["issueHtml"]
    assert "<div.proposal inline>" in h and "<h3>" not in h and "<div.what>Issue di ledger-cli</div>" in h
    assert "“Tambah opsi --month <b>x</b>”" in h                      # the request is text in quotes: a tag in it is text, not markup
    assert "alasan (ditulis model)" in h and "Mulai langsung menjalankan penulis issue." in h
    assert "Start" not in h and "Edit first" not in h and "The foreman proposes" not in h


def test_the_inline_proposal_style_is_scoped_to_the_proposal_of_the_foreman():
    css = (Path(__file__).resolve().parent.parent / "router" / "chat_static" / "app.css").read_text()
    assert ".proposal.inline{" in css and "border:0;border-left:3px solid var(--accent)" in css
    assert ".proposal{border:1px dashed var(--line)" in css                    # the other boxes of that class keep their frame


# ---- the order of the foreman chat (2026-12-12, Atha: "tampilannya acak2an, urutan job/chat nya ga bener") -------------------------------------

@needs_node
def test_each_job_is_drawn_under_the_foreman_turn_that_started_it_not_after_the_whole_conversation(out):
    h = out["orderHtml"]
    seq = ["RINGKASAN", "STEP-OLD", "TANYA-SATU", "JAWAB-SATU", "STEP-READ", "TANYA-DUA", "JAWAB-DUA", "STEP-PRD", "STEP-QUEUE", "TANYA-TIGA", "JAWAB-TIGA"]
    assert [h.index(x) for x in seq] == sorted(h.index(x) for x in seq)                   # the chat reads in the order things happened
    assert "Steps from the earlier sessions" in h and "Steps of this topic" not in h          # an earlier session's job comes before this session's turns; nothing is left for the end box


@needs_node
def test_a_job_that_is_a_step_is_not_listed_again_at_the_top_and_a_harness_line_goes_under_its_turn(out):
    h = out["orderHtml"]
    assert "HARNESS-PRD" not in h                                                             # the PRD is drawn once, as its step (before: also in a box above the whole chat)
    assert h.index("HARNESS-WEB") < h.index("TANYA-SATU")                                     # a web research no turn names stays at the top, as before


@needs_node
def test_a_reading_or_an_issue_is_a_chain_of_its_own_and_the_chains_read_oldest_first(out):
    h = out["groupHtml"]
    fold = out["groupFold"]
    assert "G-PRD" in fold and "G-QUEUE" in fold and "G-ISSUE-OLD" not in fold and "G-READ-NEW" not in fold      # before: the issue was folded away with the finished PRD
    assert h.index("G-ISSUE-OLD") < h.index("G-READ-NEW")                                    # before: newest first inside a lumped group
