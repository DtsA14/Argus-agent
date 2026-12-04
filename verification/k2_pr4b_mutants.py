"""K2 step 1 PR 4b mutants: one-line changes; each must fail the test files below. git checkout restores (commit first)."""
import subprocess
PY = ".venv-verify/bin/python"
TESTS = ["tests/test_manager_route.py", "tests/test_route_eval.py", "tests/test_manager_job.py", "tests/test_k2_chat_side.py"]
R, J, E, SH, JS = "router/manager_route.py", "router/manager_job.py", "router/route_eval.py", "docs/CHAT_CAPABILITIES.md", "router/chat_static/app.js"
M = [
 ("prd refuses a text-only repo", R, "if repo not in repos and repo not in text_only:", "if repo not in repos:"),
 ("issue accepts a text-only repo", R, '        if repo not in repos:\n            out.append("an issue proposal', '        if repo not in repos and repo not in text_only:\n            out.append("an issue proposal'),
 ("research accepts a text-only repo", R, "if repo is not None and repo not in repos:", "if repo is not None and repo not in repos and repo not in text_only:"),
 ("no text-only line", R, "    if text_only:\n        out +=", "    if False:\n        out +="),
 ("text-only listed as registered", R, "Registered repositories: {', '.join(sorted(repos))}.\"", "Registered repositories: {', '.join(sorted([*repos, *text_only]))}.\""),
 ("job: proposal check without the list", J, "bad = mr.proposal_problems(got, repos, text_only)", "bad = mr.proposal_problems(got, repos)"),
 ("job: prompt without the list", J, "system = mr.system_prompt(repos, text_only=text_only)", "system = mr.system_prompt(repos)"),
 ("job: empty list", J, "return sorted(k2.text_only_repos(cfg))", "return []"),
 ("eval: judge without the list", E, "why += mr.proposal_problems(turn, repos, text_only)", "why += mr.proposal_problems(turn, repos)"),
 ("eval: run prompt without the list", E, "system = mr.system_prompt(repos, text_only=sorted(k2.text_only_repos(cfg)))", "system = mr.system_prompt(repos)"),
 ("eval: score without the list", E, 'good, why = judge(cases[r["case"]], r["turn"], repos, text_only)', 'good, why = judge(cases[r["case"]], r["turn"], repos)'),
 ("instruction drops the issue and research rule", R, ' and \\"issue\\" and \\"research\\" never name it', ""),
 ("sheet allows issue and research", SH, "`issue` dan `research` TIDAK PERNAH", "`issue` dan `research` BOLEH"),
 ("one tap on a text-only card", JS, " && card.text_only !== true", ""),
]
killed, surv = 0, []
for i, (name, f, old, new) in enumerate(M):
    s = open(f).read()
    if s.count(old) != 1:
        print(i, name, "BAD count", s.count(old), flush=True); surv.append(name + " BAD"); continue
    open(f, "w").write(s.replace(old, new))
    r = subprocess.run([PY, "-m", "pytest", *TESTS, "-q", "-x", "-p", "no:cacheprovider"], capture_output=True, text=True)
    subprocess.run(["git", "checkout", "--", f])
    ok = r.returncode != 0
    print(i, name, "killed" if ok else "SURVIVED", flush=True)
    killed += ok
    if not ok: surv.append(name)
print("RESULT", killed, "killed of", len(M), "; survived:", surv)
print("done")
