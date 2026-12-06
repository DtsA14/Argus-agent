"""SPEC_CHAT_SIDE_TOPICS: pins on the drawer's text (the behaviour is in test_chat_ui_node.py through chat_ui_smoke_topics.js and in test_chat_topic_notes.py)."""
import re
from pathlib import Path

from router import chat as rc

STATIC = rc.STATIC_DIR
JS = (STATIC / "app.js").read_text()
CSS = (STATIC / "app.css").read_text()
DRAWER = JS.split("// ---- SPEC_CHAT_SIDE_TOPICS: the topics drawer")[1].split("// SPEC_FOREMAN_TOPICS C2")[0]
AGENTS = (Path(__file__).resolve().parent.parent / "AGENTS.md").read_text()


def test_the_drawer_writes_through_two_posts_with_exactly_the_two_bodies_and_nothing_else():
    assert re.findall(r'post\(([^,]+),', DRAWER) == ["path"]                                                    # one helper, called by sideSave only
    assert 'sideSave("/api/topics/rename", { topic: t.id, title: value.trim() }' in DRAWER
    assert 'sideSave("/api/topics/archive", { topic: t.id, archived: flag }' in DRAWER
    assert DRAWER.count("sideSave(") == 3                                                                      # its definition and the two calls
    assert "prepare(" not in DRAWER and "confirm" not in DRAWER.lower() and "fetch(" not in DRAWER and "innerHTML" not in DRAWER and "outerHTML" not in DRAWER


def test_restore_sends_false_and_archive_sends_true():
    assert "sideArchive(t, false)" in DRAWER and "sideArchive(t, true)" in DRAWER
    assert 'archived: flag' in DRAWER and 'archived: "true"' not in DRAWER and "archived: 1" not in DRAWER


def test_the_page_applies_nothing_before_the_server_answers():
    save = DRAWER.split("function sideSave")[1].split("function sideRename")[0]
    assert save.index("post(path, body)") < save.index("side.renaming = null") and "sideDraw()" not in save.split("post(path, body)")[0]
    assert "side.busy = true" in save and "side.busy = false" in save.split(".catch")[1]


def test_the_drawer_makes_main_inert_closes_on_escape_backdrop_and_pick_and_hands_the_focus_back():
    assert 'document.querySelector("main").inert = true;' in DRAWER and 'document.querySelector("main").inert = false;' in DRAWER
    assert 'sideBack.addEventListener("click", closeSide)' in DRAWER and 'e.key === "Escape"' in DRAWER and 'document.addEventListener("keydown"' in DRAWER
    assert 'main.addEventListener("click", function () { closeSide(); openTopic(t.id); });' in DRAWER
    assert "sideBtn.focus();" in DRAWER.split("function closeSide")[1].split("function sideSave")[0]
    assert "transitionend" not in JS and "sideEl.hidden = true;" in DRAWER.split("function closeSide")[1]            # closing never waits for a transition (reduced motion has none)
    assert 'sideEl.hidden = false;' in DRAWER.split("function openSide")[1].split("function closeSide")[0] and "requestAnimationFrame" in DRAWER


def test_escape_in_the_rename_box_cancels_only_the_rename_and_a_poll_leaves_the_box_and_the_menu_alone():
    assert 'e.key === "Escape") { e.preventDefault(); e.stopPropagation(); side.renaming = null; sideDraw(); }' in DRAWER
    assert "function drawTopics() {" in JS and "if (!sideBusyDrawing()) { sideDraw(); }" in JS
    assert "return side.open && (side.renaming !== null || side.menu !== null);" in DRAWER


def test_an_archived_row_cannot_be_opened_and_the_archived_list_has_the_one_action_restore():
    assert "main.disabled = true;" in DRAWER and 'archived ? "Restore" : "⋯"' in DRAWER


def test_the_row_buttons_carry_their_aria_state_and_the_titles_are_text():
    assert 'setAttribute("aria-haspopup", "menu")' in DRAWER and 'setAttribute("aria-expanded"' in DRAWER and 'setAttribute("role", "menuitem")' in DRAWER
    assert '"aria-label", "Rename topic"' in DRAWER and '"aria-label", (archived ? "Restore " : "Options for ") + title' in DRAWER
    assert "String(t.title)" in DRAWER and "setAttribute(\"style\"" not in DRAWER and ".style." not in DRAWER


def test_the_old_topics_page_is_gone_from_the_script_and_the_load_time_lines_only_use_ids_the_page_has():
    html = (STATIC / "index.html").read_text()
    for gone in ("topics-page", 'data-tab="topics"', 'm === "topics"', 'setMode("topics")'):
        assert gone not in html and gone not in JS
    ids = set(re.findall(r'id="([\w-]+)"', html))
    top = JS
    for i in re.findall(r'^\s*(?:var \w+ = |document\.)?.*?getElementById\("([\w-]+)"\)', DRAWER, re.M):
        assert i in ids, i
    assert 'document.getElementById("new-topic").addEventListener("click", function () { closeSide(); openNewTopic(); });' in top


def test_the_css_has_the_drawer_hidden_rule_reduced_motion_and_44px_targets_and_no_url():
    assert "#side[hidden],#side-backdrop[hidden]{display:none !important}" in CSS
    assert "@media (prefers-reduced-motion:reduce){#side,#side-backdrop{transition:none}}" in CSS
    assert "overscroll-behavior:contain" in CSS.split("#side-scroll")[1].split("}")[0]
    for sel in (".sbtn{", ".smore{", ".sgo,.sno{", ".srename{", ".side-fold{"):
        assert "min-height:2.75rem" in CSS.split(sel)[1].split("}")[0] or "min-width:2.75rem" in CSS.split(sel)[1].split("}")[0]
    assert "url(" not in CSS and "@import" not in CSS


def test_agents_md_names_the_second_exception_in_both_places():
    assert "SPEC_CHAT_SIDE_TOPICS" in AGENTS.split("\n")[4] and "POST /api/topics/rename" in AGENTS and "never touch a record the harness wrote" in AGENTS and "cannot delete anything" in AGENTS
