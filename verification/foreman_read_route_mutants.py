"""Mutants of SPEC_FOREMAN_READ_ROUTE PR 1 (run once, after the review; the reviewer's list adapted to the code as built)."""
import subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
MR, MJ, CA, CS, RE, JS = "router/manager_route.py", "router/manager_job.py", "router/chat_actions.py", "router/chat_steps.py", "router/route_eval.py", "router/chat_static/app.js"
M = [
    ("M1 read not a route", MR, 'ROUTES = ("research", "prd", "issue", "read", "ask", "none")', 'ROUTES = ("research", "prd", "issue", "ask", "none")'),
    ("M2 any repo is readable", MR, 'if not isinstance(repo, str) or repo not in readable:', 'if not isinstance(repo, str):'),
    ("M3 an empty readable list accepts", MR, 'repo not in readable:', 'repo not in (readable or [repo]):'),
    ("M4 no repo accepted", MR, 'if not isinstance(repo, str) or repo not in readable:', 'if repo is not None and repo not in readable:'),
    ("M5 text lower bound gone", MR, 'READ_TEXT = (20, 2000)', 'READ_TEXT = (1, 2000)'),
    ("M6 text upper bound gone", MR, 'READ_TEXT = (20, 2000)', 'READ_TEXT = (20, 20000)'),
    ("M7 text rules skipped", MR, 'elif iw.text_problem(p["text"], "a read text", hi):', 'elif False:'),
    ("M8 secret patterns skipped", MR, 'elif any(pt.search(p["text"].encode("utf-8", "backslashreplace")) for pt in sp.CONTENT_PATTERNS):', 'elif False:'),
    ("M9 the prompt has no readable line", MR, '    if readable:\n        out += f"\\nReadable repositories', '    if False:\n        out += f"\\nReadable repositories'),
    ("M10 the sheet pin is the old one", MR, 'SHEET_SHA256 = "5ff563cb355fd51b3116035c52c779ccbbb3dd4543ebc0e443b9fd1c026e13ed"', 'SHEET_SHA256 = "0a5465d75a5d79951e7fda7041de189522c8008dfebe63347ead64be93099474"'),
    ("M11 the readable fallback raises", MJ, "except (rj.Refused, KeyError, TypeError, AttributeError):\n        return []", "except KeyError:\n        return []"),
    ("M12 the turn does not check the readable list", MJ, "bad = mr.proposal_problems(got, repos, text_only, readable)", "bad = mr.proposal_problems(got, repos, text_only)"),
    ("M13 the turn sends no readable line", MJ, "system = mr.system_prompt(repos, text_only=text_only, readable=readable)", "system = mr.system_prompt(repos, text_only=text_only)"),
    ("M14 read has no action", CA, '"issue": "issue_new", "read": "project_research_new"}', '"issue": "issue_new"}'),
    ("M15 a source for the project question is refused", CA, 'action not in ("research_new", "prd_new", "issue_new", "project_research_new"):', 'action not in ("research_new", "prd_new", "issue_new"):'),
    ("M16 the builder runs before the source is taken", CA, "src, params = self.manager_source(action, params)         # before the builder: it refuses any key but the repo and the question", "src = None"),
    ("M17 the card has no source note", CA, "card, rp = self.build_project_research(cfg, params)\n            return ({**card, \"source\": src, \"source_note\": SOURCE_NOTE} if src else card), rp", "card, rp = self.build_project_research(cfg, params)\n            return ({**card, \"source\": src} if src else card), rp"),
    ("M18 an edited repository is not marked", CA, '(action in ("prd_new", "issue_new", "project_research_new") and p.get("repo") != rest.get("repo"))', '(action in ("prd_new", "issue_new") and p.get("repo") != rest.get("repo"))'),
    ("M19 a used proposal is offered again", CS, 'USED_ACTIONS = ("research_new", "prd_new", "issue_new", "project_research_new")', 'USED_ACTIONS = ("research_new", "prd_new", "issue_new")'),
    ("M20 a reading is no next step (audit)", CA, 'r.get("action") in ("research_new", "prd_new", "project_research_new")):', 'r.get("action") in ("research_new", "prd_new")):'),
    ("M21 a reading is no next step (kind)", CA, 'not in ("research", "prd", "project_research"):', 'not in ("research", "prd"):'),
    ("M22 the foreman cannot be told the reading", MR, 'STEP_KINDS = ("research", "prd", "project_research")', 'STEP_KINDS = ("research", "prd")'),
    ("M23 no sentence for a finished reading", MR, 'if kind == "project_research" and state == "REPORT_READY":', 'if False:'),
    ("M24 one tap with a file left out by name", JS, "cp.withheld_name === 0 && ", ""),
    ("M25 one tap with a file left out by content", JS, "cp.withheld_content === 0 && ", ""),
    ("M26 one tap with big caps", JS, "card.turn_cap_usd <= ONE_TAP_MAX_USD && typeof card.job_cap_usd", "card.turn_cap_usd <= 99 && typeof card.job_cap_usd"),
    ("M27 one tap for a typed question", JS, '!!card.source && card.source.from === "manager" && !!cp', "!!cp"),
    ("M28 a read proposal with no repo is prepared", JS, 'else if (p.route === "read" && repo) {', 'else if (p.route === "read") {'),
    ("M29 the box says no route for read", JS, 'p.route !== "issue" && p.route !== "read") {', 'p.route !== "issue") {'),
    ("M30 the steps are not reloaded after a reading", JS, '|| body.action === "project_research_new") && r.job) { fastReload(); }', ') && r.job) { fastReload(); }'),
    ("M31 the answer cannot be opened", JS, 'n.hint === "project"', 'n.hint === "projectx"'),
    ("M32 the judge ignores the repo of a read", RE, 'route in ("prd", "issue", "read") and p["repo"] != case["repo"]', 'route in ("prd", "issue") and p["repo"] != case["repo"]'),
    ("M33 the score knows no readable list", RE, 'good, why = judge(cases[r["case"]], r["turn"], repos, text_only, readable)', 'good, why = judge(cases[r["case"]], r["turn"], repos, text_only)'),
    ("M34 the run sends no readable line", RE, "system = mr.system_prompt(repos, text_only=sorted(k2.text_only_repos(cfg)), readable=sorted(ppr.repos(cfg)))", "system = mr.system_prompt(repos, text_only=sorted(k2.text_only_repos(cfg)))"),
]
TESTS = ["tests/test_foreman_read_route.py", "tests/test_manager_route.py", "tests/test_manager_job.py", "tests/test_route_eval.py", "tests/test_chat_manager_proposal.py",
         "tests/test_chat_ui_node.py", "tests/test_chat_manager_ui.py", "tests/test_chat_project_page.py", "tests/test_chat_ui.py", "-q", "-x", "-p", "no:cacheprovider"]
bad = 0
for name, f, old, new in M:
    p = ROOT / f
    src = p.read_text()
    if src.count(old) != 1:
        print(name, "SKIP: pattern count", src.count(old), flush=True); bad += 1; continue
    p.write_text(src.replace(old, new))
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", *TESTS], cwd=ROOT, capture_output=True, text=True, timeout=600)
        killed = r.returncode != 0
    finally:
        p.write_text(src)
    print(name, "KILLED" if killed else "SURVIVED", flush=True); bad += 0 if killed else 1
print("survivors/skips:", bad)
