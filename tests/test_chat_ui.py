"""C2b (docs/reviews/SPEC_CHAT_APP.md): the issue mode of the page. The script is read as text (no browser here); what is pinned is
what makes the page safe to hold the buttons: the card is the server's and shown as text, Confirm sends the token and nothing else,
is off at first, is never a form's default and is armed only after the server's delay."""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import router.chat as rc  # noqa: E402

JS = (rc.STATIC_DIR / "app.js").read_text()
HTML = (rc.STATIC_DIR / "index.html").read_text()


def js_index(text):
    return JS.index(text)


def test_confirm_sends_the_token_and_nothing_else():
    assert re.findall(r'post\("/api/confirm", (\{[^}]*\})\)', JS) == ["{ token: prep.token }"]
    assert JS.count('post("/api/confirm"') == 1 and JS.count('post("/api/prepare"') == 1


def test_only_two_paths_are_posted_and_every_post_omits_credentials():
    assert sorted(set(re.findall(r'post\("(/[^"]*)"', JS))) == ["/api/confirm", "/api/manager/turn", "/api/prepare"]      # P3: the foreman's turn is the third, with the session and the message only
    assert JS.count('method: "POST"') == 1 and JS.count('credentials: "omit"') == 2      # get() and post()
    assert 'headers: { "Content-Type": "application/json"' in JS


def test_the_confirm_button_is_off_until_the_servers_delay_and_not_a_submit():
    assert 'ok.type = "button";' in JS and "ok.disabled = true;" in JS
    assert js_index("ok.disabled = true;") < js_index("prep.min_delay_s")
    assert "ok.disabled = false" in JS and JS.count("ok.disabled = false") == 1
    assert "Math.ceil((prep.min_delay_s || 1) * 1000)" in JS
    assert "if (ok.disabled) { return; }" in JS                                          # a click on a disabled button does nothing


def test_the_confirm_button_is_never_focused_or_a_default():
    DRAWER = JS.split("// ---- SPEC_CHAT_SIDE_TOPICS: the topics drawer")[1].split("// SPEC_FOREMAN_TOPICS C2")[0]
    assert ".focus(" not in JS.replace(DRAWER, "") and "autofocus" not in JS and "autofocus" not in HTML           # only the drawer moves the focus, and only to its own close button, the button that opened it and the rename box
    assert sorted(re.findall(r"([\w\-\".()]+)\.focus\(", DRAWER)) == sorted(['document.getElementById("side-close")', "sideBtn", "box", "first", "last"]) and "Confirm" not in DRAWER
    assert 'el("button", "go", "Confirm")' in JS and JS.count("\"Confirm\")") == 1
    # the card is built outside the form: the form holds the composer only, and its one button is Siapkan (prepare: spends nothing)
    form = re.search(r'<form id="issue-form".*?</form>', HTML, re.S).group(0)
    assert "Konfirmasi" not in form and form.count("<button") == 1 and 'id="prepare"' in form


def test_the_card_is_the_servers_card_shown_field_by_field_as_text():
    assert "fact(tech, kv[1]" in JS and "LABELS.forEach" in JS
    assert "document.createTextNode(String(value))" in JS
    assert "Object.keys(card)" not in JS and "for (var" not in JS.split("function renderCard")[1].split("function prepare")[0]


def test_the_page_does_not_build_the_action_from_the_card():
    # prepare takes the action from the button that was pressed; confirm takes the token only: nothing of the card goes back
    body = JS.split("function renderCard")[1].split("function prepare")[0]
    assert "prep.card" in body and "post(" in body
    assert not re.search(r"post\(\"/api/confirm\",[^)]*card", body)


def test_the_issue_chip_is_on_and_the_composer_starts_hidden():
    assert 'data-mode="issue"' not in HTML and "New issue" not in HTML                                     # F53: the New issue type left the "+" menu (the foreman proposes the issue)
    assert re.search(r'<form id="issue-form" hidden[ >]', HTML)
    assert re.search(r'data-mode="research"[^>]*>Research<', HTML) and not re.search(r'data-mode="research"[^>]*disabled', HTML)   # C3


def test_an_enter_in_the_message_box_does_not_prepare_by_a_hidden_default():
    assert "<textarea" in HTML and '<input id="message"' not in HTML                   # Enter is a newline, not a submit


def test_a_reply_or_discard_is_prepared_from_a_button_not_from_the_card():
    for a in ("issue_reply", "issue_start", "issue_abandon", "issue_new"):
        assert f'action: "{a}"' in JS
    assert 'action: "prd_new"' in JS                                # the PRD chip prepares prd_new from the composer, with the repo and the message only
    assert JS.count("action:") == 33                                # (SPEC_CHAT_EXAMPLES_READ: + the two Accept-panel buttons, `action: "examples_read_run"` and `action: "examples_accept"`) (SPEC_FOREMAN_READ_ROUTE: + the read proposal's body, `action: "project_research_new"`) (SPEC_CHAT_REDRAFT: + the queue card's redraft button, `action: "draft_redraft"`) (F65: + the topic step's one queue button, `action: st.next`) (F60: + plan_accept, the Accept plan panel's one prepare) (P3: + manager_new twice, the proposal buttons; F44: + the issue proposal's Prepare; F47-C2: the new topic and the continue cards instead of the two session buttons; F47-D: the three step bodies) (SPEC_CHAT_T4B: + the queue card's one prepare, `action: t4b.action`) the reply is prepared from a button and from the composer; research_new and prd_new from the composer; prd_approve from the plan card


def test_the_one_viewer_link_is_still_the_only_link_and_the_handoff_goes_through_its_guard():
    assert "viewerLink(d.handoff ? VIEWER + d.handoff : null)" in JS
    assert JS.count("href") == 1



# ---- Opus review of C2b (2026-11-15): NO-GO on the nested form, and the rest ------------------------------------------------

def test_no_form_is_opened_inside_another_form():
    from html.parser import HTMLParser

    class P(HTMLParser):
        depth = 0
        bad = []

        def handle_starttag(self, tag, attrs):
            if tag == "form":
                if self.depth:
                    self.bad.append(dict(attrs).get("id"))
                self.depth += 1

        def handle_endtag(self, tag):
            if tag == "form":
                self.depth -= 1
    p = P()
    p.feed(HTML)
    assert p.bad == [] and p.depth == 0
    assert HTML.count("<form ") == 2


def test_every_element_the_script_looks_up_by_id_exists_in_the_page():
    ids = set(re.findall(r'id="([^"]+)"', HTML))
    wanted = set(re.findall(r'getElementById\("([^"]+)"\)', JS))
    assert wanted <= ids, wanted - ids


def test_only_one_card_can_be_live_and_a_new_one_settles_the_old():
    body = JS.split("function dropPending")[1].split("function issueCard")[0]
    assert "    if (pending) { pending.settle(); if (pending.parentNode)" in body and body.count("slot.appendChild(c)") == 2
    assert body.index("dropPending();\n      var c = renderCard") > 0
    assert "stream.insertBefore" not in JS                                              # no card is pushed in under the finger


def test_batal_is_off_once_confirm_was_sent_and_a_card_with_a_confirm_on_its_way_is_kept():
    ok = JS.split('ok.addEventListener("click"')[1].split("post(")[0]
    assert "no.disabled = true;" in ok and "c.sent = true;" in ok
    assert "if (pending && pending.sent) { return; }" in JS
    assert "if (busy || (pending && pending.sent)) { return; }" in JS


def test_a_failed_fetch_is_not_shown_as_a_refusal():
    assert "err.answered = true" in JS and "        if (e.answered) {" in JS and "Status unknown" in JS
    after = JS.split("Status unknown")[1].split("});")[0]
    assert "loadIssues()" in after


def test_the_form_says_whether_it_makes_a_new_issue_or_a_reply():
    assert "Prepare reply" in JS and "Prepare new issue" in JS and "repoSel.hidden = r || (!p && openIssue !== null)" in JS
    assert re.search(r'encodeURIComponent\(id\)\)\.then\(function \(d\) \{\n(\s+if \(mode === "prd"\) \{ return; \}[^\n]*\n)?\s+openIssue = id;', JS)      # set when the thread was read, not before (nothing drawn if the user moved to the PRD form)


def test_a_prepare_answered_after_the_user_moved_on_is_dropped():
    assert "if (mode !== ctx.mode || openIssue !== ctx.open) { return; }" in JS


# ---- second Opus review of C2b: the buttons act on their own card, and a card is tied to the issue on screen --------------------

def test_batal_and_tutup_remove_their_own_card_not_the_current_one():
    assert JS.count("{ removeCard(c); }") == 2
    body = JS.split("function removeCard")[1].split("function dropPending")[0]
    assert "if (pending === c) { pending = null; }" in body and "c.settle();" in body


def test_a_prepare_that_resolves_while_a_confirm_is_on_its_way_shows_nothing():
    assert JS.count("if (pending && pending.sent) { return; }") == 3          # dropPending, the .then and the .catch of prepare


def test_a_finished_confirm_draws_the_thread_only_in_issue_mode():
    assert 'if (r.job && mode === "issue") { showIssue(r.job, true); }' in JS


def test_a_card_is_dropped_when_another_issue_or_the_list_is_opened():
    assert "if (!keep && id !== openIssue) { dropPending(); }" in JS
    assert 'back.addEventListener("click", function () { dropPending(); openIssue = null;' in JS
    assert 'showIssue(openIssue, true)' in JS


def test_the_slot_has_a_vh_fallback_before_dvh():
    css = (rc.STATIC_DIR / "app.css").read_text()
    assert "max-height:50vh;max-height:50dvh" in css


# ---- C3: research mode of the page ----------------------------------------------------------------------------------------

def research_part():
    return JS.split("function researchCard")[1].split("// ---- C4")[0]


def test_the_report_goes_on_the_page_as_text_under_the_servers_banner_and_the_label_comes_from_the_server():
    body = research_part()
    assert 'el("pre", "report", sec.text)' in body and "reportSections(d.report.text)" in body          # 3e: the text is shown by sections, every one a text node
    assert body.index("d.banner") < body.index("d.report.text")
    assert 'd.checked ? "Checked by e1' in body and "Not checked by e1." in body
    assert "report.text.indexOf" not in JS and "match(" not in body and "replace(" not in body       # the text is never read for a label


def test_research_mode_prepares_the_question_and_nothing_else():
    assert 'prepare({ action: "research_new", message: message.value })' in JS
    assert re.findall(r'\{ action: "research_new"[^}]*\}', JS) == ['{ action: "research_new", message: message.value }', '{ action: "research_new", message: text }']      # the composer, and the foreman's proposal button (P3, with its source)
    assert "profile:" not in JS and "job: openResearch" not in JS


def test_a_research_job_has_no_action_buttons_only_a_viewer_link():
    body = research_part()
    assert "act(" not in body      # card click and back: nothing posts
    assert "post(" not in body and "prepare(" not in body
    assert 'viewerLink(d.state === "starting" || d.state === "refused" ? null : VIEWER + d.id)' in body


def test_starting_refused_and_stalled_jobs_are_said_so():
    body = research_part()
    for text in ("The research is starting", "Refused before it started", "it is running from the terminal or has stalled"):
        assert text in body


def test_the_confirm_card_shows_the_go_live_screen_fields():
    for key in ("profile", "stage_models", "stage_caps", "web", "data_sent", "free_models"):
        assert f'["{key}"' in JS


def test_the_form_is_the_research_form_in_research_mode_and_the_repo_is_hidden():
    assert 'var r = mode === "research", p = mode === "prd";' in JS and "Prepare research" in JS and "Prepare PRD" in JS
    assert "issueForm.hidden = !inChat;" in JS


def test_a_finished_research_confirm_opens_the_job_in_research_mode_only():
    assert 'if (mode === "research") { loadResearch(); if (r.job) { showResearch(r.job); } return; }' in JS
    assert 'if (mode !== "research" || my !== researchSeq) { return; }' in research_part()                 # a late answer after the user left the mode draws nothing


def test_the_poll_does_not_redraw_research_while_a_confirm_is_on_its_way():
    assert 'if (mode === "research" && !(pending && pending.sent))' in JS and "else if (researchLive) { showResearch(openResearch); }" in JS


def test_the_report_box_wraps_and_is_bounded():
    css = (rc.STATIC_DIR / "app.css").read_text()
    assert ".report{white-space:pre-wrap" in css and "max-height:60vh" in css


def test_the_e1_tally_is_shown_so_a_report_with_unsupported_claims_does_not_look_clean():
    body = research_part()
    assert "unsupported" in body and "n.UNSUPPORTED" in body and body.index("tally") < body.index("Not checked by e1")


def test_the_poll_redraws_a_research_job_only_while_it_can_change_and_an_older_answer_draws_nothing():
    assert "researchLive = !!(d.busy || d.state === \"starting\" || d.stalled);" in JS
    assert "var my = ++researchSeq;" in JS and "researchSeq++; openResearch = null; renderResearchList()" in JS


def test_the_card_wording_follows_the_action():
    assert 'card.action === "research_new" ? "The result is in the research list."' in JS
    assert 'card.action === "research_new") { loadResearch(); }' in JS


# ---- C4: decisions in the page, and the Decide link ----------------------------------------------------------------------------

def decide_part():
    return JS.split("function decideCard")[1].split("function setMode")[0]


def test_the_decisions_chip_is_on_and_the_only_approve_in_the_page_is_the_plan_button():
    assert re.search(r'data-tab="jobs"[^>]*>Jobs<', HTML) and 'id="decide-badge"' in HTML and 'id="menu-decide"' in HTML          # F53: the waiting badge is on Jobs, the old Decisions view is in the "..." menu
    # the addresses of the READ-ONLY plan and install cards (SPEC_KARTU_SETUJU 6), fetched with get() and nothing else   # the two more are the summary routes (SPEC_JOB_SUMMARY), read by get() in loadSummary
    assert JS.count("/api/approve/") == 5 and 'get("/api/approve/prd/" + encodeURIComponent(id))' in JS
    assert 'get("/api/approve/code/" + encodeURIComponent(id))' in JS
    js = JS.replace('get("/api/approve/prd/" + encodeURIComponent(id))', "").replace('get("/api/approve/code/" + encodeURIComponent(id))', "").replace('get("/api/approve/code/" + encodeURIComponent(st.job))', "")
    js = js.replace('code: "/api/approve/code/", research: "/api/research/", prd: "/api/approve/prd/" }', 'code: "", research: "/api/research/", prd: "" }')       # SPEC_JOB_SUMMARY: read-only routes for the summary, fetched by get() in loadSummary
    waiting = "function waitLabel" + js.split("function waitLabel")[1].split("function waitingCard")[0]            # SPEC_CHAT_UI3B: the fixed labels of the waiting list, pinned below; nothing in them prepares
    assert "prepare(" not in waiting and "approve" not in waiting.replace("prd_approve", "").replace("draft_approve", "") and "Approve" not in waiting and "Setujui" not in waiting
    js = js.replace(waiting, "")
    # SPEC_CHAT_T4B: the queue card's step button is the one other approval the page has, cut out here and pinned below (queue id only, never a sha, a job or an amount)
    step = "function stepActions" + js.split("function stepActions")[1].split("function showCard")[0]
    assert step.count('prepare({ action: t4b.action, queue: id })') == 1 and step.count("prepare(") == 2 and "sha" not in step and "job" not in step
    # SPEC_CHAT_REDRAFT: the one other prepare of the queue card is the redraft: the queue id and the note typed in its own textarea (empty at the start, never filled in), nothing else
    assert step.count('prepare({ action: "draft_redraft", queue: id, note: ta.value })') == 1 and step.count("ta.value") == 2
    assert not re.search(r"\bta\.value\s*=[^=]", step) and "placeholder" in step and "t4b.why" in step           # nothing assigns to the box: a new textarea is empty, and only the person fills it (ta.value is read twice: the enable test and the prepare)
    assert step.count("Accept draft of issue") == 1 and step.count("Start issue") == 1
    js = js.replace(step, "")
    # SPEC_CHAT_T4A: exactly one live approval, the plan's, prepared with the job id and nothing else (the server reads the rest); never a draft approval
    # SPEC_CHAT_JOB_APPROVE: the Decisions card's one other approval, cut out here and pinned: the job and the sha it showed, no reason, no queue, no amount
    blk = 'if (r.allowed.indexOf("approve") !== -1) {' + js.split('if (r.allowed.indexOf("approve") !== -1) {')[1].split('if (r.allowed.indexOf("reject")')[0]
    assert blk.count("prepare(") == 1 and 'prepare({ action: "job_approve", job: r.id, sha: r.sha12 })' in blk and "reason" not in blk and blk.count("Approve draft") == 1
    js = js.replace(blk, "")
    plain = "var PLAIN = {" + js.split("var PLAIN = {")[1].split("};\n")[0] + "};\n"                  # F48: the one plain sentence of each card, by action: fixed text, no field of the card
    assert re.findall(r'(\w+): "', plain) == ["manager_new", "issue_new", "issue_start", "job_approve", "queue_step", "draft_redraft", "draft_approve", "patch_read_run", "code_apply", "examples_read_run", "examples_accept", "plan_accept", "project_research_new"] and "card." not in plain
    js = js.replace(plain, "")
    label = "var STEP_LABEL = {" + js.split("var STEP_LABEL = {")[1].split("};\n")[0] + "};\n"                 # F49: the button text of a step's card, fixed text
    assert re.findall(r'(\w+): "', label) == ["issue_start", "job_approve", "patch_read_run"] and "card." not in label
    js = js.replace(label, "")
    capk = "var CAP_KEY = {" + js.split("var CAP_KEY = {")[1].split("};\n")[0] + "};\n"                         # F50: which money field of a card is the one cap shown outside the fold: fixed names
    assert re.findall(r'(\w+): "', capk) == ["draft_redraft", "issue_new", "issue_start", "job_approve", "patch_read_run", "examples_read_run", "project_research_new"] and "card." not in capk
    js = js.replace(capk, "")
    # SPEC_FOREMAN_STEPS: the topic's steps ask for the cards of three existing actions (the job, and for the draft approval the sha the server gave; no reason, no amount, no queue); cut out and pinned
    sb = "var STEP_BODY = {" + js.split("var STEP_BODY = {")[1].split("function stepKey")[0]
    assert sb.count('action: "job_approve", job: st.job, sha: st.sha12') == 1 and sb.count('action: "issue_start", job: st.job') == 1 and sb.count('action: "patch_read_run", job: st.job') == 1
    assert "reason" not in sb and "usd" not in sb and "queue" not in sb and "message" not in sb and sb.count("action:") == 3
    js = js.replace(sb, "")
    cb = 'if (body.action === "issue_start" || body.action === "job_approve" || body.action === "patch_read_run" || body.action === "examples_read_run" || body.action === "examples_accept" || body.action === "code_apply" || body.action === "issue_reply" || body.action === "prd_reply" || body.action === "plan_accept") { dropInstall(); fastReload(); }'
    assert js.count(cb) == 1
    js = js.replace(cb, "")
    js = js.replace('"The code agent is running (5 to 17 minutes). Nothing is applied. When it finishes, the job shows in Decisions with an Open install card button."', '""').replace('card.action === "job_approve"', 'card.action === ""')       # its confirm card's text and label
    nq = js[js.index('if ((st.next === "queue_step"'):js.index('if (st.act === "queue" && !doneG')]          # F65: the topic step's copy of the queue card's one button: the queue id and nothing else, cut out and pinned
    assert nq.count("prepare(") == 1 and 'prepare({ action: st.next, queue: st.kind === "queue" ? st.job : st.queue })' in nq and "sha" not in nq and "job:" not in nq and "reason" not in nq and "usd" not in nq
    assert nq.count('"Start issue "') == 1 and nq.count('"Accept draft of issue "') == 1 and 'st.next === "draft_approve"' in nq
    js = js.replace(nq, "")
    assert js.count('prepare({ action: "prd_approve", job: id })') == 1 and js.count("prd_approve") == 2          # the call, and the server's name for the button
    assert "job_approve" not in js and "Approve" not in js and "approve" not in js.replace("prd_approve", "")
    assert "Accept plan" not in js and js.count('el("button", "go", label)') == 1 and js.count('acceptButton(id, "Setujui PRD")') == 1 and 'el("button", "go", "Make queue (no money)")' in js and "setujui" not in js          # F60, F71: the composite (plan_accept) is the PRD room's Setujui PRD; the plan card's own button only makes the queue
    assert "setujui" not in HTML and "approve" not in HTML.lower()


def test_run_the_queue_is_prepared_with_the_job_id_the_ack_the_server_names_and_the_typed_reason_only():
    # Atha 2026-11-25: the money button is live. The page never sends a queue, a sha or an amount; the server reads them (SPEC_CHAT_T4A 10)
    body = JS.split('t4.action === "queue_go"')[1].split("} else if (t4.why)")[0]
    assert body.count("prepare(") == 1 and 'var body = { action: "queue_go", job: id };' in body and "prepare(body)" in body
    assert 'body.ack = ackItems.join(",")' in body and "body.reason = why.value.trim()" in body
    assert "sha" not in body and "usd" not in body.lower() and "queue:" not in body
    assert 'p.disabled = (tick !== null && !tick.checked) || (why !== null && why.value.trim().length < 10);' in body and "ready();" in body
    assert 'var p = el("button", "go", "Run queue (money is spent)");' in body and JS.count("Run queue") == 1
    assert "belum aktif" not in JS


def test_the_machine_flags_come_before_every_fact_of_a_confirmation_card():
    body = JS.split("function renderCard")[1].split("function prepare")[0]
    assert body.index("card.flags") < body.index("LABELS.forEach") < body.index("card.request")


def test_the_page_offers_the_button_the_server_names_and_refreshes_the_plan_after_it():
    assert "stream.appendChild(planActions(id, d.t4));" in JS and 'if (t4.action === "prd_approve") {' in JS
    assert 'if (mode === "cards" && openCard !== null) { if (openKind === "queue") { showCard("queue", openCard); } else if (openKind === "install") { showInstall(openCard); } else if (openKind === "draft") { showDraft(openCard); } else if (openKind === "room") { showRoom(openCard, true); } else { showPlan(openCard); } return; }' in JS      # SPEC_PRD_ROOM Rev 1 R8: the room reloads itself, never the plan


def test_a_decision_is_prepared_from_a_button_with_the_sha_the_card_showed_and_the_reason_of_its_own_card():
    body = decide_part()
    assert 'prepare({ action: action, job: r.id, sha: r.sha12 || "", reason: why.value });' in body
    assert 'decide("Reject", "job_reject", true)' in body and 'decide("Abandon", "job_abandon", false)' in body
    assert "if (!r.busy && r.allowed && r.allowed.length)" in body and 'indexOf("reject")' in body and 'indexOf("abandon")' in body
    assert "message.value" not in body                                                   # never the shared composer box

def test_the_decide_link_reads_the_path_once_matches_it_and_opens_a_card_without_preparing():
    assert JS.count("location") == 1 and 'exec(location.pathname)' in JS
    assert r"/^\/jobs\/(j[0-9]{8}_[0-9]{6}_[0-9a-f]{4})$/" in JS
    body = JS.split("function showDecision")[1].split("function setMode")[0]
    pre, rest = body.split("function planActions")                           # the plan's own button (SPEC_CHAT_T4A) is the one prepare of the cards; the decide link never reaches it
    body = pre + "function showPlan" + rest.split("function showPlan")[1]
    body = body.split("function stepActions")[0] + "function showCard" + body.split("function stepActions")[1].split("function showCard")[1]       # the queue card's own button (SPEC_CHAT_T4B)
    assert "prepare(" not in body and "post(" not in body and "message.value" not in body
    assert 'if (deep) { setMode("decide"); showDecision(deep[1]); }' in JS


def test_an_issue_job_from_the_decide_link_opens_its_thread_not_a_decision():
    assert 'if (d.kind === "issue") { setMode("issue"); showIssue(id); return; }' in JS


def test_a_late_answer_for_another_job_or_mode_draws_nothing():
    assert 'if (mode !== "decide" || openDecision !== id) { return; }' in JS


def test_the_reason_is_a_field_inside_each_card_and_a_reject_without_one_is_not_prepared():
    body = decide_part()
    assert 'var why = el("input", "reason");' in body and 'why.placeholder = "Reason (required for Reject)";' in body
    assert 'why.setAttribute("aria-label", "Reason");' in body and "why.maxLength = 300;" in body
    assert 'if (needReason && why.value.trim() === "") { hint.textContent = "Fill in the reason in the field above the button first."; return; }' in body
    assert body.index("why.value.trim()") < body.index("prepare({ action: action")
    assert "issueForm.hidden = !inChat;" in JS                    # the composer is not shown in decisions or in the read-only cards (T2)

def test_the_poll_refreshes_the_list_only_when_no_confirm_is_on_its_way():
    assert 'if (mode === "decide" && openDecision === null && !(pending && pending.sent) && !reasonTyped()) { loadDecisions(); }' in JS


def test_the_decision_card_shows_the_cost_the_draft_and_a_viewer_link_only():
    body = decide_part()
    assert "Read the draft in the viewer" in body and "viewerLink(VIEWER + r.id)" in body
    assert 'el("a"' not in body and "href" not in body


# ---- Opus code review of C4a (2026-11-15) ---------------------------------------------------------------------------------------

def test_after_a_decision_the_opened_card_is_read_again_and_the_texts_name_the_decision_list():
    assert 'if (openDecision !== null) { showDecision(openDecision); } else { loadDecisions(); }' in JS
    assert 'card.action.indexOf("job_") === 0 ? "Decision recorded' in JS
    assert 'else if (card.action.indexOf("job_") === 0) { loadDecisions(); }' in JS


def test_the_form_does_not_submit_in_decisions():
    assert 'if (mode === "decide") { return; }\n    if (mode === "research")' in JS


def test_the_poll_does_not_redraw_the_decision_list_while_a_reason_is_typed_or_focused():
    body = JS.split("function reasonTyped")[1].split("function renderDecisions")[0]
    assert 'querySelectorAll("#stream input.reason, #stream input.accept-in")' in body and 'i.value.trim() !== ""' in body and "i === document.activeElement" in body
    assert "reasonTyped()" in JS.split("setInterval(function () {\n    if (document.hidden) { return; }")[1]          # the page's own poll (the countdown of an automatic reading has a setInterval of its own)


def test_the_empty_hint_of_a_decision_card_is_a_status_region():
    assert 'hint.setAttribute("role", "status");' in decide_part()


def test_the_prd_form_fills_the_repository_list_and_hides_nothing():
    assert 'else if (m === "prd") { openIssue = null; formState(); loadIssues();' in JS      # the list is filled in this mode, not only in Issue mode
    assert 'prepare({ action: "prd_new", repo: repoSel.value, message: message.value })' in JS


# ---- F53: the bottom bar is Chat | Topics | Jobs | Cost, the two pages, no side panel ---------------------------------------------------------

def test_the_bottom_bar_is_chat_jobs_cost_and_the_waiting_badge_is_on_jobs():
    tabs = re.findall(r'data-tab="(\w+)"', HTML)
    assert tabs == ["chat", "jobs", "cost"]                                      # SPEC_CHAT_SIDE_TOPICS: the topics are in the drawer
    assert re.search(r'data-tab="jobs"[^>]*>Jobs<svg.*?<span id="decide-badge" class="badge" hidden></span></button>', HTML, re.S)


def test_the_old_side_panel_is_gone_the_jobs_page_is_a_page_and_the_topics_are_in_the_drawer_outside_main():
    for gone in ('id="panel"', 'id="scrim"', 'id="open-panel"', 'id="close-panel"', 'id="new-request-panel"', 'id="topics-block"', 'id="topics-page"', "All jobs"):
        assert gone not in HTML
    main = HTML.split("<main>")[1].split("</main>")[0]
    jobs = main.split('<section id="jobs-page"')[1].split("</section>")[0]
    for need in ('id="composer"', 'id="query"', 'id="filters"', 'id="threads"', 'id="skipped"', 'id="panel-cost"', 'id="viewer-link"'):
        assert need in jobs
    assert 'id="side-open"' in main.split("</header>")[0] and 'aria-controls="side"' in main and 'aria-expanded="false"' in main.split("</header>")[0]
    assert 'id="side"' not in main and 'id="side-backdrop"' not in main                                # outside <main>: main can be made inert while the drawer is open
    side = HTML.split('<aside id="side"')[1].split("</aside>")[0]
    assert 'role="dialog"' in HTML and 'aria-modal="true"' in HTML and " hidden" in HTML.split('<aside id="side"')[1].split(">")[0]
    for need in ('id="side-close"', 'id="side-search"', 'maxlength="60"', 'aria-label="Search topics"', 'id="topics"', 'id="topics-empty"', 'id="side-archived"', 'id="topics-archived"',
                 'id="side-note"', 'aria-live="polite"', 'id="new-topic"'):
        assert need in side or need in HTML.split('<aside id="side"')[1]
    assert "<a " not in side and "style=" not in side and "<img" not in side


def test_queue_and_the_old_decisions_view_are_in_the_more_menu_and_nothing_moves_the_money_from_there():
    menu = HTML.split('id="more-menu"')[1].split("</div>")[0]
    assert 'id="menu-queue"' in menu and "Queue (PRD)" in menu and 'id="menu-decide"' in menu and "Decisions (older jobs)" in menu
    assert 'getElementById("menu-queue").addEventListener("click", function () { setMode("cards"); });' in JS and 'getElementById("menu-decide").addEventListener("click", function () { setMode("decide"); });' in JS


def test_the_plus_menu_has_no_new_issue_but_keeps_the_foreman_prd_and_research():
    menu = HTML.split('id="plus-menu"')[1].split("</div>")[0]
    assert 'data-mode="manager"' in menu and 'data-mode="prd"' in menu and 'data-mode="research"' in menu and 'data-mode="issue"' not in menu


def test_set_mode_shows_one_page_and_hides_the_stream_for_jobs():
    sm = JS.split("function setMode(m)")[1].split("\n  }\n")[0]
    assert 'stream.hidden = m === "jobs";' in sm and 'getElementById("jobs-page").hidden = m !== "jobs";' in sm and 'm === "topics"' not in sm
    assert 'else if (m === "jobs") { load(); }' in sm
    assert "function closePanel() { }" in JS and "panel.classList" not in JS and "scrim" not in JS


# ---- F55: an element with the hidden attribute is hidden whatever display a class gave it -----------------------------------------------------

CSS_TEXT = (Path(__file__).resolve().parent.parent / "router" / "chat_static" / "app.css").read_text()


def test_the_hidden_attribute_always_wins_over_a_class_display():            # the proposal editor's box (class nav, display flex) was shown although it was hidden
    assert "[hidden]{display:none !important}" in CSS_TEXT
    assert re.search(r"\.nav\{display:flex", CSS_TEXT)                      # the class that made it visible is still there: the rule above is what keeps the hidden ones hidden
    box = JS.split("function proposalEditor")[1].split("function proposalBox")[0]
    assert "box.hidden = true;" in box
