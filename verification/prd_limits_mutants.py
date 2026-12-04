"""PRD limits (15) mutants: one-line changes; each must fail the test files below. git checkout restores (commit first)."""
import subprocess
PY = ".venv-verify/bin/python"
TESTS = ["tests/test_queue.py", "tests/test_prd_writer.py", "tests/test_manager_route.py", "tests/test_prd_stage.py"]
Q, C, W, P, CF, SH = "router/queue.py", "router/cards.py", "codetask/prd_writer.py", "router/prd.py", "config.yaml", "docs/CHAT_CAPABILITIES.md"
M = [
 ("queue max 14", Q, "QUEUE_MAX_ITEMS = 15 ", "QUEUE_MAX_ITEMS = 14 "),
 ("queue max 16", Q, "QUEUE_MAX_ITEMS = 15 ", "QUEUE_MAX_ITEMS = 16 "),
 ("queue limit exclusive", Q, "1 <= len(issues) <= QUEUE_MAX_ITEMS", "1 <= len(issues) < QUEUE_MAX_ITEMS"),
 ("cards ITEMS_MAX 8", C, "ITEMS_MAX = 15 ", "ITEMS_MAX = 8 "),
 ("cards QUEUE_ITEMS_MAX 14", C, "QUEUE_ITEMS_MAX = 20", "QUEUE_ITEMS_MAX = 14"),
 ("TOTAL_MAX 16000", W, "TOTAL_MAX = 28000 ", "TOTAL_MAX = 16000 "),
 ("total limit loosened", W, "if total > TOTAL_MAX:", "if total > TOTAL_MAX + 3500:"),
 ("SubmitPRD version 2", W, '"SubmitPRD": "3"', '"SubmitPRD": "2"'),
 ("rule a (own web app) removed", W, "never write /api/... in an issue", "never write the path in an issue"),
 ("rule b (limits at first submit) removed", W, "Stay inside the limits at the first submit", "Try the limits"),
 ("input limit 100000", CF, "max_input_tokens: 40000, max_steps: 24", "max_input_tokens: 100000, max_steps: 24"),
 ("max_items 16", CF, "max_items: 15 ", "max_items: 16 "),
 ("ledger path always through the proxy", P, 'full = "/api" + path if p["via_proxy"] else None', 'full = "/api" + path'),
 ("ledger path under /api/ accepted", P, 'or path.startswith("/api/") ', ""),
 ("sheet says 5 again", SH, "sampai 15 issue", "sampai 5 issue"),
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
