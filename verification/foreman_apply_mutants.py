"""Mutants for SPEC_FOREMAN_APPLY (F47 phase E, rev 1). Applied alone; killed = a test FAILED. Run in a throwaway worktree.
Usage: <this> <worktree> <python> [name-part ...]"""
import os
import subprocess
import sys
from pathlib import Path

WT, PY = Path(sys.argv[1]), sys.argv[2]
ONLY = sys.argv[3:]
S, W = "router/chat_steps.py", "router/chat_static/app.js"
SERVER = ["tests/test_chat_readers.py", "tests/test_chat_steps.py"]
PAGE = ["tests/test_chat_manager_ui.py", "tests/test_chat_ui_node.py", "tests/test_chat_apply_reply.py", "tests/test_chat_ui.py"]
M = [
    ("install is offered for readings that are not final", S, SERVER, [("                if a.apply_reply.final_readings(card):\n                    cstep[\"text\"], cstep[\"act\"] = READ_DONE, \"install\"", "                if True:\n                    cstep[\"text\"], cstep[\"act\"] = READ_DONE, \"install\"")]),
    ("install is offered while a run is going", S, SERVER, [('            elif cstate == rj.REVIEW_READY and a.spawner.busy(code_id):', '            elif False:')]),
    ("the sentence points to Decisions again", S, SERVER, [('READ_DONE = "The readers have read the patch: the install card is below."', 'READ_DONE = "The readers have read the patch: open it in Decisions."')]),
    ("the act is a prepare body", S, SERVER, [('READ_DONE, "install"', 'READ_DONE, "patch_read_run"')]),
    ("install is added to the step bodies", W, PAGE, [("                    job_approve: function (st) {", "                    install: function (st) { return { action: \"code_apply\", job: st.job }; },\n                    job_approve: function (st) {")]),
    ("the install node is rebuilt at every redraw", W, PAGE, [("    if (installNode && installJob === st.job && installState === st.state) { return installNode; }", "    if (false) { return installNode; }")]),
    ("a changed state keeps the old node", W, PAGE, [("installJob === st.job && installState === st.state) { return installNode; }", "installJob === st.job) { return installNode; }")]),
    ("leaving the mode does not drop it", W, PAGE, [("  function mgrStop() {\n    dropInstall();", "  function mgrStop() {")]),
    ("opening a topic does not drop it", W, PAGE, [("  function openTopic(id) {\n    closePanel();\n    dropInstall();", "  function openTopic(id) {\n    closePanel();")]),
    ("a new topic does not drop it", W, PAGE, [("  function openNewTopic() {\n    closePanel();\n    dropInstall();", "  function openNewTopic() {\n    closePanel();")]),
    ("alive ignores the token", W, PAGE, [('var alive = function () { return mode === "manager" && installTok === tok; };', 'var alive = function () { return mode === "manager"; };')]),
    ("alive ignores the mode", W, PAGE, [('var alive = function () { return mode === "manager" && installTok === tok; };', 'var alive = function () { return installTok === tok; };')]),
    ("the confirm does not drop the node", W, PAGE, [('body.action === "code_apply") { dropInstall(); mgr.seq++; loadManager(); }', 'body.action === "code_apply") { mgr.seq++; loadManager(); }')]),
    ("the confirm of the install is not followed by a read of the steps", W, PAGE, [('|| body.action === "code_apply") { dropInstall(); mgr.seq++; loadManager(); }', ') { dropInstall(); mgr.seq++; loadManager(); }')]),
    ("every install step draws its card", W, PAGE, [("        if (st.job === instJob) { row.appendChild(installBox(st)); }", "        if (true) { row.appendChild(installBox(st)); }")]),
    ("a step that is not an install draws the card", W, PAGE, [('      else if (st.act === "install") {', '      else if (st.act) {')]),
    ("the diff answer ignores alive", W, PAGE, [("      get(\"/api/diff/\" + encodeURIComponent(id)).then(function (x) {\n        if (!alive()) { return; }", "      get(\"/api/diff/\" + encodeURIComponent(id)).then(function (x) {\n        if (false) { return; }")]),
    ("the card view lost its guard", W, PAGE, [('function () { return seq === cardSeq && mode === "cards"; }', "function () { return true; }")]),
    ("the install card is fetched twice", W, PAGE, [('    get("/api/approve/code/" + encodeURIComponent(st.job)).then(function (d) {', '    get("/api/approve/code/" + encodeURIComponent(st.job)); get("/api/approve/code/" + encodeURIComponent(st.job)).then(function (d) {')]),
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
