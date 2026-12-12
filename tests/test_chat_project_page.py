"""F67 PR 4b: the project question page. Text nodes only, one prepare with the project and the question, no key read from the text, no new write."""
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATIC = HERE.parent / "router" / "chat_static"
JS = (STATIC / "app.js").read_text()
HTML = (STATIC / "index.html").read_text()
BLOCK = "// ---- F67: project research." + JS.split("// ---- F67: project research.")[1].split("// ---- C4")[0]


def test_the_block_draws_only_text_nodes_and_never_a_html_sink():
    for bad in ("innerHTML", "outerHTML", "insertAdjacent", "document.write", "eval(", "localStorage", "sessionStorage", "indexedDB", "href", ".src"):
        assert bad not in BLOCK
    assert 'el("pre", "report", f.quote)' in BLOCK and 'say(c, "model", "answer (written by a model; not proof)", rp.answer, "say")' in BLOCK
    assert BLOCK.index("d.banner") < BLOCK.index("rp.answer")                        # the server's banner is above the model's text


def test_the_block_reads_nothing_for_a_label_and_starts_nothing():
    assert 'method: "POST"' not in BLOCK and "post(" not in BLOCK and "prepare(" not in BLOCK and "confirm" not in BLOCK.lower()
    assert "match(" not in BLOCK and "RegExp" not in BLOCK and ".test(" not in BLOCK and "approve" not in BLOCK.lower() and "prd_ok" not in BLOCK      # F80: the PRD fill-in button moved to the reading's answer in the foreman chat


def test_the_form_prepares_the_project_and_the_question_only():
    assert JS.count('prepare({ action: "project_research_new", repo: repoSel.value, message: message.value })') == 1
    assert JS.count('"project_research_new"') == 11 and JS.count("action: \"project_research_new\"") == 2          # the form's own body, and the foreman proposal's body (SPEC_FOREMAN_READ_ROUTE)


def test_the_card_of_a_project_question_shows_the_copy_and_the_left_out_files_as_text():
    assert 'fact(tech, "The copy"' in JS and 'fact(tech, "Left out by name or content (first ones)"' in JS and 'fact(tech, "Copy digest"' in JS
    assert 'kv[0] === "sha12" && card.action === "project_research_new"' in JS


def test_the_menu_item_sits_with_the_direct_modes_and_is_hidden_at_first():
    assert re.search(r'data-mode="project" class="more-type" hidden>Project question<', HTML)


def test_the_poll_redraws_only_a_job_that_can_still_change():
    assert 'preadLive = !!(d.busy || d.state === "starting" || d.state === "NEW" || d.state === "READING")' in BLOCK
    assert 'if (mode === "project" && !(pending && pending.sent)) { if (openPread === null) { loadPread(); } else if (preadLive) { showPread(openPread); } }' in JS


def test_a_draw_that_was_overtaken_draws_nothing():
    assert 'if (mode !== "project" || my !== preadSeq) { return; }' in BLOCK and "preadSeq++" in JS.split("function setMode")[1].split("function drawDirect")[0]


def test_the_box_and_the_menu_are_shown_in_project_mode():
    chrome = JS.split("function setChrome()")[1].split("function closeMenu")[0]
    assert 'mode === "project"' in chrome and chrome.index('mode === "project"') < chrome.index('document.getElementById("dock")')


def test_the_project_select_is_never_hidden_by_an_open_issue_and_never_refilled_by_the_issue_list():
    assert "(!p && openIssue !== null)" in JS      # a stale open issue is dropped on entering the mode (setMode), below
    assert JS.split("function loadIssues")[1].split("}).catch")[0].index('if (mode === "project") { return; }') < JS.split("function loadIssues")[1].split("}).catch")[0].index("clear(repoSel)")
    assert "preadRepos.indexOf(keep) !== -1" in BLOCK and 'else if (m === "project") { openIssue = null; clear(repoSel);' in JS


def test_a_failed_read_after_the_user_left_draws_nothing():
    assert 'catch(function () { if (mode !== "project" || my !== preadSeq) { return; } clear(stream);' in BLOCK


def test_a_late_answer_is_dropped_before_anything_is_drawn_and_the_question_is_capped_at_2000():
    assert 'if (mode !== "project" || my !== preadSeq) { return; }\n      preadLive = ' in BLOCK
    assert "if (q) { message.maxLength = 2000; }" in JS


def test_the_project_question_screen_has_no_prd_button_any_more_and_the_fill_lives_in_the_foreman_chat():
    """F80 (Atha 2026-12-12: "Pindahin input as prd"): one place only, under the reading's answer in the foreman chat."""
    assert "Use as PRD input" not in JS and "Filled from project question" not in JS and "Jawaban riset (bacaan model, belum dicek)" not in JS
    show = BLOCK.split("function showPread")[1]
    assert "PRD" not in show and "setMode(\"prd\")" not in show
    assert JS.count('setMode("prd")') == 1 and JS.count("preadPrdButton(") == 2           # the definition and its one use
    btn = JS.split("function preadPrdButton")[1].split("\n  }\n")[0]
    assert 'd.prd_ok !== true' in btn and "rp.withheld" in btn and 'rp.answer === ""' in btn
    for bad in ("post(", "prepare(", "source_job", "source_turn", "fromProposal", "oneTap", "fetch(", "get(", "innerHTML"):
        assert bad not in btn
    inline = JS.split("function preadInline")[1].split("function openRoomButton")[0]
    assert "var pb = preadPrdButton(d);" in inline and inline.count(" full(d);") == 1          # only the full answer gets the button; withheld or unreadable answers call full() without it
    assert "var PRD_FILL_MAX = 4000;" in BLOCK


def test_the_fill_limit_is_the_servers_prd_limit():
    import yaml
    assert yaml.safe_load((HERE.parent / "config.yaml").read_text())["prd_writer"]["message_max"] == 4000


def test_a_one_tap_start_for_a_project_question_needs_a_foreman_source_and_a_clean_card_and_small_caps():
    fn = JS.split("function oneTapSafe")[1].split("\n  }")[0]
    block = fn.split('card.action === "project_research_new"')[1].split("return !!card &&")[0]
    assert "card.source.from === \"manager\"" in block and "!!card.source" in block                                  # never a question the person typed
    assert "cp.withheld_name === 0" in block and "cp.withheld_content === 0" in block and "!!cp" in block              # not one file left out as a secret (binary and large files leave nothing out for that reason)
    assert "card.turn_cap_usd > 0 && card.turn_cap_usd <= ONE_TAP_MAX_USD" in block and "card.job_cap_usd > 0 && card.job_cap_usd <= ONE_TAP_MAX_USD" in block
    assert 'card.action === "issue_new" || card.action === "prd_new"' in fn                                          # the writers' own rule is unchanged
    typed = JS.split('prepare({ action: "project_research_new", repo: repoSel.value, message: message.value })')[1][:80]
    assert "oneTap" not in typed                                                                                     # a typed question always shows its card
