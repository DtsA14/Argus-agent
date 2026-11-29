"""Mutants for F50 (the live progress line, the reply box kept, the folded start card). Applied alone; killed = a test FAILED. Throwaway worktree.
Usage: <this> <worktree> <python> [name-part ...]"""
import os
import subprocess
import sys
from pathlib import Path

WT, PY = Path(sys.argv[1]), sys.argv[2]
ONLY = sys.argv[3:]
P, S, W = "router/chat_progress.py", "router/chat_steps.py", "router/chat_static/app.js"
SERVER = ["tests/test_chat_progress.py"]
PAGE = ["tests/test_chat_manager_ui.py", "tests/test_chat_ui_node.py", "tests/test_chat_ui.py"]
M = [
    ("the agent line is shown for a draft stage", P, SERVER, [('            if state == "AGENT_RUNNING" and kind == "agent":', '            if state == "AGENT_RUNNING":')]),
    ("the drafter line is shown for another stage", P, SERVER, [('            if state == "DRAFTING" and kind == "draft":', '            if state == "DRAFTING":')]),
    ("a link is followed", P, SERVER, [("os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=dir_fd)", "os.open(name, os.O_RDONLY, dir_fd=dir_fd)")]),
    ("a run name is not checked", P, SERVER, [("and self.a.RUN_NAME.fullmatch(st[\"run_id\"]):", "and True:")]),
    ("a finished stage is shown", P, SERVER, [("if isinstance(st, dict) and st.get(\"status\") is None and", "if isinstance(st, dict) and")]),
    ("the last tool is shown as it is", P, SERVER, [("last = DOING.get(tools[-1]) if tools else None", "last = str(tools[-1]) if tools else None")]),
    ("the reader numbers are wrong", P, SERVER, [("which = min(2, max(started, 1))", "which = 1")]),
    ("the readers are never done", P, SERVER, [('if done < 2 else "Both readers have read the patch."', 'if True else "Both readers have read the patch."')]),
    ("the time is not shown", P, SERVER, [('            t = f" {when(since)} so far:" if since is not None else ""\n            if state == "DRAFTING"', '            t = ""\n            if state == "DRAFTING"')]),
    ("a step that is not running gets a line", S, SERVER, [("        if cstate in (rj.DRAFTING, rj.AGENT_RUNNING):", "        if True:")]),
    ("the readers line is shown when they do not run", S, SERVER, [('        if cstate == rj.REVIEW_READY and cstep["text"] == READERS_READING:', "        if cstate == rj.REVIEW_READY:")]),
    ("a writing issue has no line", S, SERVER, [("        if state == ri.WRITING:\n            pr = self.prog.writer", "        if False:\n            pr = self.prog.writer")]),
    ("the poll always draws the view again", W, PAGE, [("sig === mgr.sig && anyProgress(m) && updateProgress(m)", "false && sig === mgr.sig")]),
    ("the signature includes the numbers", W, PAGE, [("st.writer, st.issue, !!st.progress]", "st.writer, st.issue, st.progress]")]),
    ("the poll runs while the tab is hidden", W, PAGE, [('if (anyProgress(m) && mode === "manager" && !document.hidden) {', 'if (anyProgress(m) && mode === "manager") {')]),
    ("the poll runs when nothing runs", W, PAGE, [('if (anyProgress(m) && mode === "manager" && !document.hidden) {', 'if (mode === "manager" && !document.hidden) {')]),
    ("leaving does not stop the poll", W, PAGE, [("  function mgrStop() {\n    if (mgr.prog) { clearTimeout(mgr.prog); mgr.prog = null; }", "  function mgrStop() {")]),
    ("the reply box is rebuilt at every redraw", W, PAGE, [("if (!replyNodes[rk]) { replyNodes = {}; replyNodes[rk] = issueReplyBox(st.job, goBtn); }", "replyNodes = {}; replyNodes[rk] = issueReplyBox(st.job, goBtn);")]),
    ("the reply box survives a leave", W, PAGE, [("installTok++; replyNodes = {}; }", "installTok++; }")]),
    ("the start card shows the whole issue", W, PAGE, [('ix.appendChild(el("p", "msg", card.issue_text)); c.appendChild(ix); }', 'ix.appendChild(el("p", "msg", card.issue_text)); c.appendChild(ix); c.appendChild(el("p", "msg", card.issue_text)); }')]),
    ("the cap line is missing", W, PAGE, [('c.appendChild(el("p", "note plain", "At most " + usd(capv) + " can be spent on this step."));', "")]),
    ("the issue title is back above the fold", W, PAGE, [('if (card.issue_title) { fact(tech, "Issue title", card.issue_title); }', 'if (card.issue_title) { fact(c, "Issue title", card.issue_title); }')]),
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
