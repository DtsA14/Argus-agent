"""Mutants for F56 (a writer's Start is one tap). Applied alone; killed = a test FAILED. Throwaway worktree.
Usage: <this> <worktree> <python> [name-part ...]"""
import os
import subprocess
import sys
from pathlib import Path

WT, PY = Path(sys.argv[1]), sys.argv[2]
ONLY = sys.argv[3:]
W = "router/chat_static/app.js"
T = ["tests/test_chat_ui_node.py", "tests/test_chat_manager_ui.py", "tests/test_chat_ui.py"]
M = [
    ("a machine flag no longer stops the one tap", W, [("&& !(card.flags && card.flags.length) && typeof card.turn_cap_usd", "&& typeof card.turn_cap_usd")]),
    ("a big turn no longer stops the one tap", W, [("card.turn_cap_usd > 0 && card.turn_cap_usd <= ONE_TAP_MAX_USD;", "card.turn_cap_usd > 0;")]),
    ("the limit is off by one cent", W, [("var ONE_TAP_MAX_USD = 0.5;", "var ONE_TAP_MAX_USD = 0.51;")]),
    ("research is allowed to start by one tap", W, [('(card.action === "issue_new" || card.action === "prd_new") && !(card.flags', '(card.action === "issue_new" || card.action === "prd_new" || card.action === "research_new") && !(card.flags')]),
    ("a money card is allowed to start by one tap", W, [('(card.action === "issue_new" || card.action === "prd_new") && !(card.flags', '(card.action === "issue_new" || card.action === "prd_new" || card.action === "queue_go") && !(card.flags')]),
    ("the server's delay is not waited", W, [("Math.ceil((prep.min_delay_s || 1) * 1000) + 400);\n      }\n    }).catch", "0);\n      }\n    }).catch")]),
    ("another card on screen is confirmed", W, [("if (pending === c && !c.sent && c.confirmNow)", "if (!c.sent && c.confirmNow)")]),
    ("a card whose confirm is on its way is confirmed again", W, [("if (pending === c && !c.sent && c.confirmNow)", "if (pending === c && c.confirmNow)")]),
    ("the tap without the flag confirms too", W, [("if (opts && opts.oneTap && oneTapSafe(prep.card)) {", "if (oneTapSafe(prep.card)) {")]),
    ("the issue Start is not one tap", W, [('if (pb) { prepare(pb, { oneTap: true }); } });\n      var fill', 'if (pb) { prepare(pb); } });\n      var fill')]),
    ("research Prepare becomes one tap", W, [('prepare(pb, p.route === "research" ? undefined : { oneTap: true }); } });', 'prepare(pb, { oneTap: true }); } });')]),
    ("the editor's Start is not one tap", W, [('prepare(pb, e.propose.route === "research" ? undefined : { oneTap: true }); }\n    });\n    box.appendChild(area);', 'prepare(pb); }\n    });\n    box.appendChild(area);')]),
    ("a writer proposal gets its card by itself again", W, [('lastE.propose && lastE.propose.route === "research" ? proposalBody(lastE) : null;', 'lastE.propose ? proposalBody(lastE) : null;')]),
    ("a PRD start does not read the steps again", W, [('else if ((body.action === "issue_new" || body.action === "prd_new") && r.job) { fastReload(); }', 'else if (body.action === "issue_new" && r.job) { fastReload(); }')]),
    ("the confirm hook is missing", W, [("    c.confirmNow = function () { if (!ok.disabled) { ok.click(); } };", "    c.confirmNow = function () { };")]),
]
killed = ran = 0
for name, f, edits in M:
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
