"""Mutants for F48 (UI polish: plain summaries, the newest proposal's card by itself, staying in the chat, the reply box). Applied alone; killed = a test FAILED. Throwaway worktree.
Usage: <this> <worktree> <python> [name-part ...]"""
import os
import subprocess
import sys
from pathlib import Path

WT, PY = Path(sys.argv[1]), sys.argv[2]
ONLY = sys.argv[3:]
S, W = "router/chat_steps.py", "router/chat_static/app.js"
SERVER = ["tests/test_chat_steps.py"]
PAGE = ["tests/test_chat_manager_ui.py", "tests/test_chat_ui_node.py", "tests/test_chat_ui.py"]
M = [
    ("the title is not cut", S, SERVER, [("    return scrub(str(text))[:n]", "    return scrub(str(text))")]),
    ("the writer's words come for any state", S, SERVER, [("            if state not in (ri.AWAITING_HUMAN, ri.WRITE_FAILED):\n                return title, None", "            if False:\n                return title, None")]),
    ("the questions are not limited", S, SERVER, [("if isinstance(q, str)][:QUESTIONS_MAX]", "if isinstance(q, str)]")]),
    ("the code step has no title", S, SERVER, [('"issue": issue_id, "title": step["title"],', '"issue": issue_id,')]),
    ("the writer's words are not scrubbed", S, SERVER, [('say = _scrub((last or {}).get("text") or "", WRITER_MAX) if last else ""', 'say = str((last or {}).get("text") or "")[:WRITER_MAX] if last else ""')]),
    ("the code step carries the writer's words", S, SERVER, [('        cstep = {"job": code.id, "kind": "code",', '        cstep = {"writer": {"say": "x", "questions": [], "can_reply": True}, "job": code.id, "kind": "code",')]),
    ("the proposal card comes while the tab is hidden", W, PAGE, [("if (pbody && mode === \"manager\" && !document.hidden &&", "if (pbody && mode === \"manager\" &&")]),
    ("the proposal card comes again at every redraw", W, PAGE, [("&& !proposalSeen[mgr.job + \":\" + lastE.n] && !pending", "&& !pending")]),
    ("a used proposal gets a card", W, PAGE, [('lastE.from === "manager" && !lastE.used ? proposalBody(lastE) : null;', 'lastE.from === "manager" ? proposalBody(lastE) : null;')]),
    ("an older proposal gets a card", W, PAGE, [("    var lastE = (d.conversation || [])[(d.conversation || []).length - 1];", "    var lastE = (d.conversation || []).filter(function (x) { return x.from === \"manager\"; }).pop();")]),
    ("the proposal card comes over another card", W, PAGE, [("proposalSeen[mgr.job + \":\" + lastE.n] && !pending && !busy && !d.busy)", "proposalSeen[mgr.job + \":\" + lastE.n] && !busy && !d.busy)")]),
    ("the proposal card comes while the foreman is answering", W, PAGE, [("&& !pending && !busy && !d.busy) { proposalSeen", "&& !pending && !busy) { proposalSeen")]),
    ("the confirm of the writer moves to the issue view", W, PAGE, [("else if (body.action === \"issue_new\" && r.job) { fastReload(); }", "else if (body.action === \"issue_new\" && r.job) { setMode(\"issue\"); showIssue(r.job, true); }")]),
    ("the steps are read once after a confirm", W, PAGE, [("[3000, 9000, 20000].forEach(function (ms) {", "[].forEach(function (ms) {")]),
    ("the reply box sends a blank reply", W, PAGE, [("ta.addEventListener(\"input\", function () { b.disabled = ta.value.trim().length === 0; });\n    b.addEventListener(\"click\", function () { if (!b.disabled) { prepare({ action: \"issue_reply\"", "ta.addEventListener(\"input\", function () { b.disabled = false; });\n    b.addEventListener(\"click\", function () { if (true) { prepare({ action: \"issue_reply\"")]),
    ("the reply body carries a repo", W, PAGE, [('prepare({ action: "issue_reply", job: job, message: ta.value })', 'prepare({ action: "issue_reply", job: job, message: ta.value, repo: "x" })')]),
    ("the technical rows are back on the card", W, PAGE, [('      fact(tech, kv[1], USD_KEYS[kv[0]] ? usd(v) : v);', '      fact(c, kv[1], USD_KEYS[kv[0]] ? usd(v) : v);')]),
    ("the machine's marks go into the fold", W, PAGE, [('    (card.flags || []).forEach(function (f) { say(c, "mesin", "machine flag", f, "say warn"); });', '    (card.flags || []).forEach(function (f) { say(tech, "mesin", "machine flag", f, "say warn"); });')]),
    ("the steps show the state code in the sentence", W, PAGE, [('      row.appendChild(el("p", "note", st.text));\n      if (st.writer) {', '      row.appendChild(el("p", "note", st.state + ": " + st.text));\n      if (st.writer) {')]),
    ("the steps lose their title", W, PAGE, [('row.appendChild(el("p", "step-title", st.title || (st.kind === "code" ? "Code job" : "Issue")));', 'row.appendChild(el("p", "step-title", st.kind));')]),
    ("the plain sentence is not shown", W, PAGE, [('    if (PLAIN[card.action]) { c.appendChild(el("p", "note plain", PLAIN[card.action])); }', '')]),
    ("the step's button is not beside the reply", W, PAGE, [("    if (extra) { line.appendChild(extra); }", "")]),
    ("a step's button is named Show the card again", W, PAGE, [('job_approve: "Send the draft to the agent"', 'job_approve: "Show the card"')]),
    ("the issue title is shown again", W, PAGE, [('row.appendChild(el("p", "step-title", st.kind === "code" ? "Code job" : "Issue writer"));', 'row.appendChild(el("p", "step-title", st.title || "Issue writer"));')]),
    ("a list after a lead-in line stays a paragraph", W, PAGE, [("if (last && last.item === isItem) { last.lines.push(l); }", "if (last) { last.lines.push(l); }")]),
    ("lists are not recognised", W, PAGE, [("        if (r.item) {\n          var list", "        if (false) {\n          var list")]),
    ("bold is not formatted", W, PAGE, [('p.appendChild(tok.charAt(0) === "*" ? el("strong", null, tok.slice(2, -2)) : el("code", null, tok.slice(1, -1)));', 'p.appendChild(document.createTextNode(tok));')]),
    ("line breaks are lost", W, PAGE, [('        if (i) { p.appendChild(el("br")); }', "")]),
    ("blank lines do not split paragraphs", W, PAGE, [('split(/\\n{2,}/)', 'split(/\\n{9,}/)')]),
    ("the foreman's reply is not laid out", W, PAGE, [('formatText(c, e.say, "say foreman");', 'c.appendChild(el("p", "say foreman", String(e.say)));')]),
    ("a finished card still blocks the next one", W, PAGE, [("  function cardOnScreen() { return !!pending && !pending.done; }", "  function cardOnScreen() { return !!pending; }")]),
    ("the finished flag is not set", W, PAGE, [("        c.done = true;                                  // F49", "        //                                  // F49")]),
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
