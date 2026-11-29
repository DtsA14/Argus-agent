"""Mutants for SPEC_FOREMAN_STEPS (F47 phase D, rev 1). Applied alone; killed = a test FAILED. Run in a throwaway worktree.
Usage: <this> <worktree> <python> [name-part ...]"""
import os
import subprocess
import sys
from pathlib import Path

WT, PY = Path(sys.argv[1]), sys.argv[2]
ONLY = sys.argv[3:]
S, B, A, J = "router/chat_steps.py", "router/chat_t4b.py", "router/chat_actions.py", "router/static_unused"
W = "router/chat_static/app.js"
SERVER = ["tests/test_chat_steps.py", "tests/test_chat_manager_next.py", "tests/test_chat_job_approve.py", "tests/test_chat_topics.py"]
PAGE = ["tests/test_chat_manager_ui.py", "tests/test_chat_ui.py", "tests/test_chat_ui_node.py"]
M = [
    ("a source_job of another topic is accepted", S, SERVER, [('r.get("source_job") in sessions', 'r.get("source_job")')]),
    ("a prepare line counts as a confirm", S, SERVER, [('r.get("ok") == "confirm" and r.get("action") == "issue_new"', 'r.get("action") == "issue_new"')]),
    ("another action counts as an issue start", S, SERVER, [('r.get("action") == "issue_new" and r.get("source_job")', 'r.get("source_job")')]),
    ("the raw handoff is trusted instead of the checked one", S, SERVER, [("code = ri._handed(rj.open_job(issue_id, a.jobs_dir), a.jobs_dir)  # the checked handoff, never the raw field",
                                                                          "code = rj.open_job(d['handoff']['job'], a.jobs_dir)")]),
    ("a cut-off start still offers an action", S, SERVER, [('            step["text"], step["act"] = CUT_OFF, None\n        if state != ri.HANDED_OFF:', '            step["text"] = CUT_OFF\n        if state != ri.HANDED_OFF:')]),
    ("the handoff must come from the UI", S, SERVER, [("        code = ri._handed(", "        if (d.get('handoff') or {}).get('via') != 'ui':\n            return [step]\n        code = ri._handed(")]),
    ("a code job is listed twice", S, SERVER, [("        if code.id in listed:\n            return None\n", "")]),
    ("the list is not capped", S, SERVER, [("        return out[:TOPIC_STEPS_MAX]", "        return out"), ("                if len(out) >= TOPIC_STEPS_MAX:\n                    break\n", "")]),
    ("a state is not sanitised", S, SERVER, [('state = state if isinstance(state, str) and STATE_SHAPE.fullmatch(state) else "UNKNOWN"\n        step =', 'state = state if isinstance(state, str) else "UNKNOWN"\n        step =')]),
    ("REVIEW_READY offers the apply card", S, SERVER, [("rj.REVIEW_READY: \"patch_read_run\"}", "rj.REVIEW_READY: \"code_apply\"}")]),
    ("an approval is offered without the draft sha", S, SERVER, [('            else:\n                cstep["act"] = None', "            else:\n                pass")]),
    ("the sha comes from the job state not the draft", S, SERVER, [("            sha = a._sha(code.id, cd)", "            sha = str(cd.get('state', ''))[:12].ljust(12, '0')")]),
    ("a hostile job costs the list", S, SERVER, [("            except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError, rj.Refused, RecursionError):\n                step = None", "            except RecursionError:\n                step = None")]),
    ("an issue not on disk is dropped", S, SERVER, [('            return [{"job": issue_id, "kind": "issue", "state": "STARTING", "usd": None, "text": STARTING, "act": None}]', "            return None")]),
    ("the steps leak into the foreman's next steps", A, SERVER, [('"next_steps": self.next_steps(job_id)', '"next_steps": self.next_steps(job_id) + self.topic_steps_of(job_id)')]),
    ("the steps read only the latest session", S, SERVER, [('        sessions = [x["id"] for x in a.topic_sessions(session)] or [session]', "        sessions = [session]")]),
    ("the protected block is dropped", B, SERVER, [('            out["will_not_change"]["protected"] = [scrub(str(x))[:200] for x in (sc.get("protected") or [])][:self.CHANGE_FILES_MAX]', "            pass")]),
    ("existing tests are called unchanged when some change", B, SERVER, [('= not (draft.get("changed_tests") or [])', "= True")]),
    ("the plain words are not cut", B, SERVER, [("scrub(fh)[:self.FOR_HUMAN_CHARS]", "scrub(fh)")]),
    ("the new tests are not counted", B, SERVER, [('out["will_change"]["new_tests_n"] = len(nt) if isinstance(nt, list) else 0', 'out["will_change"]["new_tests_n"] = 0')]),
    ("the change view is popped before the digest", B, SERVER, [('        card["change_view"] = self.change_view(df["draft"], df["extra"])', '        pass')]),
    ("the page picks an unknown action", W, PAGE, [("if (!first && st.act && STEP_BODY[st.act] && STEP_BODY[st.act](st)) { first = st; }", "if (!first && st.act) { first = st; }")]),
    ("the banner fires on any change", W, PAGE, [("if (was !== undefined && was !== st.state && st.act) {", "if (was !== st.state) {")]),
    ("the banner fires on the first sight", W, PAGE, [("if (was !== undefined && was !== st.state && st.act) {", "if (was !== st.state && st.act) {")]),
    ("the card is shown again at every render", W, PAGE, [("!stepSeen[stepKey(auto)] && !pending", "!pending")]),
    ("the card is shown while the tab is hidden", W, PAGE, [("mode === \"manager\" && !document.hidden && !stepSeen", "mode === \"manager\" && !stepSeen")]),
    ("the card is shown over another card", W, PAGE, [("&& !pending && !busy) { showStepCard(auto); }", "&& !busy) { showStepCard(auto); }")]),
    ("the seen key ignores the state", W, PAGE, [('function stepKey(st) { return st.job + "|" + st.act + "|" + st.state; }', 'function stepKey(st) { return st.job + "|" + st.act; }')]),
    ("the approval body carries a reason", W, PAGE, [('{ action: "job_approve", job: st.job, sha: st.sha12 }', '{ action: "job_approve", job: st.job, sha: st.sha12, reason: "ok" }')]),
    ("the title stays when nothing waits", W, PAGE, [('document.title = waiting ? "(!) Argus" : "Argus";', 'document.title = "(!) Argus";')]),
    ("a changed test is shown as unchanged", W, PAGE, [('n.existing_tests_unchanged ? "No existing test is changed."', 'true ? "No existing test is changed."')]),
    ("the protected files are not shown", W, PAGE, [('n.protected && n.protected.length ? "The agent is blocked from writing: "', 'false ? "The agent is blocked from writing: "')]),
    ("an issue still awaiting the human with a handoff is cut off (the 2026-11-29 screenshot)", S, SERVER, [('        if state not in (ri.AWAITING_HUMAN, ri.HANDED_OFF) or not d.get("handoff"):', '        if state != ri.HANDED_OFF or not d.get("handoff"):')]),
    ("a start that is running is called cut off", S, SERVER, [("(STARTING_CODE, None) if a.spawner.busy(issue_id) else (CUT_OFF, None)", "(CUT_OFF, None)")]),
    ("a start that is not running is called starting", S, SERVER, [("(STARTING_CODE, None) if a.spawner.busy(issue_id) else (CUT_OFF, None)", "(STARTING_CODE, None)")]),
    ("a proposal of another session is marked used", S, SERVER, [('r.get("source_job") == session and isinstance(job, str)', 'isinstance(job, str)')]),
    ("a prepare line marks a proposal used", S, SERVER, [('if (r.get("ok") == "confirm" and r.get("action") in self.USED_ACTIONS', 'if (r.get("action") in self.USED_ACTIONS')]),
    ("any action marks a proposal used", S, SERVER, [('r.get("ok") == "confirm" and r.get("action") in self.USED_ACTIONS and', 'r.get("ok") == "confirm" and')]),
    ("a job that is not a ui id marks a proposal used", S, SERVER, [("isinstance(job, str) and UI_ID.fullmatch(job)\n                        and isinstance(turn", "isinstance(job, str)\n                        and isinstance(turn")]),
    ("every proposal is marked by the turn of the last start", S, SERVER, [("out[str(turn)] = {", "out['1'] = {")]),
    ("the page offers a used proposal again", W, PAGE, [("    if (e.used) {                                       // D5", "    if (false) {                                       // D5")]),
    ("the steps are drawn above the conversation again", W, PAGE, [("    if (stepsEl) { c.appendChild(stepsEl); }\n", "")]),
    ("the header does not count the waiting steps", W, PAGE, [("    if (waitingN) { row.appendChild(", "    if (false) { row.appendChild(")]),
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
