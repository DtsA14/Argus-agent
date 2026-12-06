"""Mutants of SPEC_PRD_LIMITS_36K (run once, after the review; the reviewer's list adapted to the code as built)."""
import subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
C, PW, PJ, Q, P, EP = "config.yaml", "codetask/prd_writer.py", "router/prd_job.py", "router/queue.py", "router/prd.py", "router/env_propose.py"
FL = 'prd_writer_flash:\n    model: "openrouter:deepseek/deepseek-v4.1-flash-1017"\n    max_output_tokens: 64000\n    timeout_s: 480\n'
M = [
    ("M1 TOTAL_MAX back to 28000", PW, "TOTAL_MAX = 36000 ", "TOTAL_MAX = 28000 "),
    ("M2 the total check is >=", PW, "    if total > TOTAL_MAX:", "    if total >= TOTAL_MAX:"),
    ("M3 the writer's item limit read from message_max", PJ, "item_max=item_max(cfg), example_runner", 'item_max=int(ri._settings(cfg)["message_max"]), example_runner'),
    ("M4 the queue keeps message_max", Q, 'iw.text_problem(t, "the message", item_max(cfg))', 'iw.text_problem(t, "the message", int(ri._settings(cfg)["message_max"]))'),
    ("M5 the config item_max is not read", Q, '    if "item_max" not in section:', "    if True:"),
    ("M6 item_max above MAX_ISSUE accepted", Q, "not 1000 <= v <= MAX_ISSUE", "not 1000 <= v <= 10 * MAX_ISSUE"),
    ("M7 the folder read size back to 16064", P, "PRD_ITEM_READ = 8000 * 4 + 64", "PRD_ITEM_READ = 4000 * 4 + 64"),
    ("M8 the item refusal names the limit", PW, 'f"{item_max}: cut at least {over} characters', 'f"{item_max}: cut at least {item_max} characters'),
    ("M9 the total refusal names the limit", PW, "cut at least {over} \"\n                        f\"characters in all", "cut at least {TOTAL_MAX} \"\n                        f\"characters in all"),
    ("M10 the per-item list dropped", PW, "the lengths now are {', '.join(rows)}; ", ""),
    ("M11 the per-item list holds issue text", PW, 'f"item {k}: {measured[k]}" if k in measured', 'f"item {k}: {items[k - 1][\'issue\'][:40]}" if k in measured'),
    ("M12 the prompt drops the item number", PW, '.replace("{ITEM_MAX}", str(item_max))', '.replace("{ITEM_MAX}", "")'),
    ("M13 the PRD writer back on the issue writer's role", C, "prd_writer:\n  role: prd_writer_flash", "prd_writer:\n  role: issue_writer"),
    ("M14 the PRD input limit back to 40000", C, "turn: {cap_usd: 0.30, attempt_tokens: 1200000, max_input_tokens: 150000, max_steps: 24, max_submits: 6}", "turn: {cap_usd: 0.30, attempt_tokens: 1200000, max_input_tokens: 40000, max_steps: 24, max_submits: 6}"),
    ("M15 the PRD role's output back to 32000", C, FL, FL.replace("64000", "32000")),
    ("M16 the PRD role's timeout back to 180", C, FL, FL.replace("480", "180")),
    ("M17 the environment proposer moves to the PRD role", EP, 'ROLE = "issue_writer_flash"', 'ROLE = "prd_writer_flash"'),
    ("M21 the environment proposer back on Haiku", EP, 'ROLE = "issue_writer_flash"', 'ROLE = "issue_writer"'),
    ("M18 no tools entry for the PRD role", C, "  prd_writer_flash: [list_files, search_files, read_file, run_example]     # the PRD writer's own role (SPEC_PRD_LIMITS_36K): the same tools\n", ""),
    ("M19 the unmeasured items are not named", PW, "not measured (refused above)", "measured"),
    ("M20 the issue writer's output raised to 64000", C, "  issue_writer_flash:\n    model: \"openrouter:deepseek/deepseek-v4.1-flash-1017\"\n    max_output_tokens: 32000", "  issue_writer_flash:\n    model: \"openrouter:deepseek/deepseek-v4.1-flash-1017\"\n    max_output_tokens: 64000"),
]
TESTS = ["tests/test_prd_writer.py", "tests/test_prd_stage.py", "tests/test_issue_writer.py", "tests/test_example_prd.py", "tests/test_queue.py", "tests/test_env_propose.py", "-q", "-x", "-p", "no:cacheprovider"]
bad = 0
only = set(sys.argv[1:])
for name, f, old, new in M:
    if only and name.split()[0] not in only:
        continue
    p = ROOT / f
    src = p.read_text()
    if src.count(old) != 1:
        print(name, "SKIP: pattern count", src.count(old), flush=True); bad += 1; continue
    p.write_text(src.replace(old, new))
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", *TESTS], cwd=ROOT, capture_output=True, text=True, timeout=900)
        killed = r.returncode != 0
    finally:
        p.write_text(src)
    print(name, "KILLED" if killed else "SURVIVED", flush=True); bad += 0 if killed else 1
print("survivors/skips:", bad)
