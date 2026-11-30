"""Mutants for F53 (bottom bar Chat/Topics/Jobs/Cost, the two pages, Edit first in the topic, a title in whole words). Applied alone; killed = a test FAILED. Throwaway worktree.
Usage: <this> <worktree> <python> [name-part ...]"""
import os
import subprocess
import sys
from pathlib import Path

WT, PY = Path(sys.argv[1]), sys.argv[2]
ONLY = sys.argv[3:]
H, W, J = "router/chat_static/index.html", "router/chat_static/app.js", "router/manager_job.py"
PAGE = ["tests/test_chat_ui.py", "tests/test_chat_ui_node.py", "tests/test_chat_manager_ui.py"]
SERVER = ["tests/test_foreman_topics.py", "tests/test_chat_topics.py"]
M = [
    ("the Topics tab is missing", H, PAGE, [('data-tab="topics" aria-pressed="false">Topics', 'data-tab="queue2" aria-pressed="false">Topics')]),
    ("the Decisions tab is back", H, PAGE, [('data-tab="jobs" aria-pressed="false">Jobs', 'data-tab="decide" aria-pressed="false">Jobs')]),
    ("the side panel is back", H, PAGE, [('  <main>\n', '  <aside id="panel"></aside>\n  <main>\n')]),
    ("New issue is back in the plus menu", H, PAGE, [('        <button type="button" role="menuitem" data-mode="manager">Foreman</button>', '        <button type="button" role="menuitem" data-mode="manager">Foreman</button>\n        <button type="button" role="menuitem" data-mode="issue">New issue</button>')]),
    ("the Queue is gone from the menu", H, PAGE, [('        <button id="menu-queue" type="button" role="menuitem">Queue (PRD)</button>\n', '')]),
    ("the jobs page loses the search", H, PAGE, [('        <input id="query" type="text" maxlength="200" placeholder="Search jobs: id, status, title" aria-label="Search jobs">\n', '')]),
    ("the stream stays visible on the pages", W, PAGE, [('    stream.hidden = m === "topics" || m === "jobs";', '    stream.hidden = false;')]),
    ("the topics page is never drawn", W, PAGE, [('else if (m === "topics") { drawTopics(); loadTopics(); }', 'else if (m === "topics") { loadTopics(); }')]),
    ("the jobs page is never loaded", W, PAGE, [('    else if (m === "jobs") { load(); }', '    else if (m === "jobs") { }')]),
    ("a topic row shows no state", W, PAGE, [('sub.appendChild(el("span", "state " + st[1], st[0]));\n      var w = whenText', 'var w = whenText')]),
    ("today is not recognised", W, PAGE, [('if (d.getFullYear() === now.getFullYear() && d.getMonth() === now.getMonth() && d.getDate() === now.getDate()) { return "today " + hh; }', '')]),
    ("one session is announced", W, PAGE, [('if (typeof t.sessions === "number" && t.sessions > 1) { sub.appendChild(el("span", null, " · " + t.sessions + " sessions")); }', 'if (typeof t.sessions === "number") { sub.appendChild(el("span", null, " · " + t.sessions + " sessions")); }')]),
    ("the editor sends the original text", W, PAGE, [('var pb = proposalBody(e, { repo: sel ? sel.value : null, message: area.value });', 'var pb = proposalBody(e, { repo: sel ? sel.value : null });')]),
    ("the editor sends a blank text", W, PAGE, [('var ready = function () { go.disabled = area.value.trim().length === 0 || (sel !== null && !sel.value); };', 'var ready = function () { go.disabled = (sel !== null && !sel.value); };')]),
    ("the editor has no repository box", W, PAGE, [('if ((e.propose.route === "issue" || e.propose.route === "prd") && !e.propose.repo) {', 'if (false) {')]),
    ("the editor sends without a chosen repository", W, PAGE, [('(sel !== null && !sel.value); };', 'false); };')]),
    ("Edit first moves to the form again", W, PAGE, [('fill.addEventListener("click", function () { ied.hidden = !ied.hidden; });', 'fill.addEventListener("click", function () { setMode("issue"); });')]),
    ("a title is cut in the middle of a word", J, SERVER, [("    base = cut[:space] if space >= n // 2 else text[:n]", "    base = text[:n]")]),
    ("a title that fits is marked", J, SERVER, [("    if len(text) <= n:\n        return text\n    cut", "    if len(text) < 0:\n        return text\n    cut")]),
    ("the mark follows a comma", J, SERVER, [('    return base.rstrip(" ,.;:-") + "\\u2026"', '    return base + "\\u2026"')]),
    ("a line break joins two words", J, SERVER, [('.replace("\\n", " ").replace("\\r", " ").replace("\\t", " ")', '')]),
]
killed = ran = 0
for name, f, T, edits in M:
    if ONLY and not any(o in name for o in ONLY):
        continue
    p = WT / f
    orig = p.read_text()
    text = orig
    if any(text.count(a) != 1 for a, _ in edits):
        print("STALE  ", name, [text.count(a) for a, _ in edits], flush=True)
        continue
    for a, b in edits:
        text = text.replace(a, b, 1)
    p.write_text(text)
    ran += 1
    try:
        r = subprocess.run([PY, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", "-n0", *T], cwd=WT, capture_output=True, text=True, timeout=400,
                           env={**os.environ, "PYTHONPATH": f"{WT}:{WT}/scripts:{WT}/tests"})
        dead = r.returncode != 0
    except subprocess.TimeoutExpired:
        dead = True
    finally:
        p.write_text(orig)
    killed += dead
    print("killed " if dead else "SURVIVED", name, flush=True)
print(f"{killed}/{ran} killed")
