"""Mutants for SPEC_FOREMAN_PRD_STEPS stage 1 (F54). Applied alone; killed = a test FAILED. Throwaway worktree.
Usage: <this> <worktree> <python> [name-part ...]"""
import os
import subprocess
import sys
from pathlib import Path

WT, PY = Path(sys.argv[1]), sys.argv[2]
ONLY = sys.argv[3:]
S, W = "router/chat_steps.py", "router/chat_static/app.js"
SERVER = ["tests/test_chat_prd_steps.py", "tests/test_chat_steps.py"]
PAGE = ["tests/test_chat_manager_ui.py", "tests/test_chat_ui.py"]
M = [
    ("a queue of another PRD is listed", S, SERVER, [('ids = [r["id"] for r in rows if r.get("prd_job") == prd_id][:QUEUES_PER_PRD]', 'ids = [r["id"] for r in rows][:QUEUES_PER_PRD]')]),
    ("the jobs directory of a queue is not checked", S, SERVER, [("                    if not c._same_jobs_dir(q):\n                        continue\n", "")]),
    ("the queue cap is removed", S, SERVER, [("[:QUEUES_PER_PRD]\n        out = []", "\n        out = []")]),
    ("an unbound issue keeps its act", S, SERVER, [('        if not info.get("bound"):\n            cstep["text"] = ITEM_NOT_BOUND\n            return cstep', '        if not info.get("bound"):\n            cstep["text"] = ITEM_NOT_BOUND')]),
    ("a waiting draft gets the standalone approval", S, SERVER, [("        if cstate == rj.AWAITING_APPROVAL:\n            cstep[\"text\"] = ITEM_DRAFT", "        if cstate == rj.AWAITING_APPROVAL:\n            cstep[\"text\"] = ITEM_DRAFT\n            cstep[\"act\"] = \"job_approve\"")]),
    ("a failed issue gets an act", S, SERVER, [('            cstep["text"] = ITEM_FAILED\n        got =', '            cstep["text"] = ITEM_FAILED\n            cstep["act"] = "queue"\n        got =')]),
    ("the queue act is given without the chat's approval", S, SERVER, [("        elif ui and state == \"STOPPED\":", "        elif state == \"STOPPED\":")]),
    ("the queue act is given for a running issue", S, SERVER, [('            if not isinstance(nxt, dict) or not nxt.get("job") or nxt.get("job_state") == rj.AWAITING_APPROVAL:\n                act = "queue"', '            act = "queue"')]),
    ("a closed queue gets an act", S, SERVER, [('        elif ui and state == "STOPPED":\n            act = "queue"', '        elif state == "STOPPED" or state == "CLOSED":\n            act = "queue"')]),
    ("a pending queue has no plan act", S, SERVER, [('        if state == "PENDING":\n            act = "plan"', '        if False:\n            act = "plan"')]),
    ("an older queue lists its issues too", S, SERVER, [("expand=(n == 0)", "expand=True")]),
    ("the issue cap is removed", S, SERVER, [("            if not isinstance(info, dict) or not info.get(\"job\") or self.items_left <= 0:", "            if not isinstance(info, dict) or not info.get(\"job\"):")]),
    ("a job is listed twice", S, SERVER, [("            if code_id in listed:\n                continue\n            listed.add(code_id)\n            self.items_left -= 1", "            self.items_left -= 1")]),
    ("a prd_reply line makes a PRD step", S, SERVER, [('    CHAIN_ACTIONS = ("issue_new", "prd_new")', '    CHAIN_ACTIONS = ("issue_new", "prd_new", "prd_reply")')]),
    ("a PRD in another state gets the plan act", S, SERVER, [('"act": "plan" if state in (ri.AWAITING_HUMAN, ri.WRITE_FAILED) else None}', '"act": "plan"}')]),
    ("the writer's words are not given for a failed PRD", S, SERVER, [("        if state in (ri.AWAITING_HUMAN, ri.WRITE_FAILED):\n            try:\n                step[\"writer\"]", "        if state in (ri.AWAITING_HUMAN,):\n            try:\n                step[\"writer\"]")]),
    ("the link does not go through the cards mode", W, PAGE, [('lk.addEventListener("click", function () { setMode("cards"); if (st.act', 'lk.addEventListener("click", function () { if (st.act')]),
    ("the PRD reply sends the issue reply", W, PAGE, [('action === "prd_reply" ? "prd_reply" : "issue_reply"', '"issue_reply"')]),
    ("a PRD step has the issue title", W, PAGE, [('st.kind === "prd" ? "PRD writer" : ', '')]),
    ("the plan act is a step body", W, PAGE, [("                    job_approve: function (st) {", "                    plan: function (st) { return { action: \"queue_go\", job: st.job }; },\n                    job_approve: function (st) {")]),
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
