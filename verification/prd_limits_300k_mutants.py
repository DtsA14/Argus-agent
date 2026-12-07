"""Mutants of SPEC_PRD_LIMITS_300K (run once, after the review; the reviewer's list adapted)."""
import subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
C, A, P = "config.yaml", "router/chat_static/app.js", "router/prd_job.py"
T = "turn: {cap_usd: 0.50, attempt_tokens: 2400000, max_input_tokens: 300000, max_steps: 36, max_submits: 6}"
M = [
    ("M1 cap_usd back to 0.30", C, T, T.replace("cap_usd: 0.50", "cap_usd: 0.30")),
    ("M2 max_input_tokens back to 150000", C, T, T.replace("max_input_tokens: 300000", "max_input_tokens: 150000")),
    ("M3 attempt_tokens 1199999", C, T, T.replace("attempt_tokens: 2400000", "attempt_tokens: 1199999")),
    ("M4 max_steps back to 24", C, T, T.replace("max_steps: 36", "max_steps: 24")),
    ("M5 cap_usd 0.29", C, T, T.replace("cap_usd: 0.50", "cap_usd: 0.29")),
    ("M6 the job cap 1.49", C, "prd_writer:\n  role: prd_writer_flash   # 2026-12-06 (Atha \"Penulis prd deepseek bro\", SPEC_PRD_LIMITS_36K). Rollback: `role: issue_writer`, turn.max_input_tokens 40000 (and item_max 4000, codetask/prd_writer.py TOTAL_MAX 28000) together.\n  max_usd: 1.50", "prd_writer:\n  role: prd_writer_flash   # 2026-12-06 (Atha \"Penulis prd deepseek bro\", SPEC_PRD_LIMITS_36K). Rollback: `role: issue_writer`, turn.max_input_tokens 40000 (and item_max 4000, codetask/prd_writer.py TOTAL_MAX 28000) together.\n  max_usd: 1.49"),
    ("M7 the budget.max_tokens override lowered", C, "max_tokens: 3000000", "max_tokens: 2000000"),
    ("M8 the turn cap above one tap", C, T, T.replace("cap_usd: 0.50", "cap_usd: 0.60")),
    ("M9 prd_job starts a turn on the old cap", P, "if left + 1e-12 < float(s[\"turn\"][\"cap_usd\"]):", "if left + 1e-12 < 0.30:"),
    ("M10 the output room doubled", C, "max_output_tokens: 64000\n    timeout_s: 480", "max_output_tokens: 128000\n    timeout_s: 480"),
    ("M11 ONE_TAP_MAX_USD lowered", A, "var ONE_TAP_MAX_USD = 0.5;", "var ONE_TAP_MAX_USD = 0.3;"),
]
TESTS = ["tests/test_prd_writer.py", "tests/test_chat_apply_reply.py", "-q", "-x", "-p", "no:cacheprovider"]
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
