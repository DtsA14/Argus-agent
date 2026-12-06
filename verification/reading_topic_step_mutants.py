import subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
CS, JS = "router/chat_steps.py", "router/chat_static/app.js"
M = [
 ("R1 not chained", CS, 'CHAIN_ACTIONS = ("issue_new", "prd_new", "project_research_new")', 'CHAIN_ACTIONS = ("issue_new", "prd_new")'),
 ("R2 dispatch to the PRD step", CS, 'else self._reading(job_id) if action == "project_research_new" else self._prd(job_id, listed)', 'else self._prd(job_id, listed)'),
 ("R3 open mark always", CS, '"open": "project" if state == "REPORT_READY" else None', '"open": "project"'),
 ("R4 other kinds accepted", CS, '        if d.get("kind") != "project_research":\n            return None', '        if False:\n            return None'),
 ("R5 reading counts as waiting", CS, '"text": READING_SENTENCE.get(state, UNKNOWN), "act": None,', '"text": READING_SENTENCE.get(state, UNKNOWN), "act": "plan",'),
 ("R6 title not cut", CS, 'a._text_field(" ".join(q.split()), 120)', 'a._text_field(" ".join(q.split()), 9000)'),
 ("R7 sentence of the done state wrong", CS, '"REPORT_READY": "The reading is done. Its answer is ready to open.",', '"REPORT_READY": "x",'),
 ("R8 no button", JS, 'if (st.open === "project") {                       // a finished reading', 'if (false) {                       // a finished reading'),
 ("R9 no banner", JS, 'else if (was !== undefined && was !== st.state && st.open === "project") { banner = "A reading finished: open its answer below."; }', ''),
 ("R10 no title line", JS, 'if (st.kind === "project_research" && st.title) { row.appendChild(el("p", "note", st.title)); }', ''),
]
bad = 0
for name, f, old, new in M:
    p = ROOT / f
    src = p.read_text()
    if src.count(old) != 1:
        print(name, "SKIP", src.count(old)); bad += 1; continue
    p.write_text(src.replace(old, new))
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "tests/test_chat_reading_step.py", "-q", "-x", "-p", "no:cacheprovider"], cwd=ROOT, capture_output=True, text=True, timeout=300)
        killed = r.returncode != 0
    finally:
        p.write_text(src)
    print(name, "KILLED" if killed else "SURVIVED"); bad += 0 if killed else 1
print("survivors/skips:", bad)
