"""Mutants of SPEC_PRD_CHECKS_H8_H10 part H10 (run once, after the review)."""
import subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
S, P, J = "router/prd_sig.py", "router/prd.py", "router/prd_job.py"
M = [
    ("M1 tests not excluded", S, 'if not name.endswith(".py") or _is_test(name):', 'if not name.endswith(".py"):'),
    ("M2 left boundary dropped", S, 'LEFT = r"(?<![A-Za-z0-9_.@~\\\\$-])"', 'LEFT = r""'),
    ("M3 decorated allowed", S, 'len(v) == 1 and not v[0][3] and', 'len(v) == 1 and'),
    ("M4 class allowed", S, ' and n not in classes and', ' and'),
    ("M5 duplicates allowed", S, 'if len(v) == 1 and', 'if len(v) >= 1 and'),
    ("M6 vararg ignored", S, 'and args.vararg is None:', ':'),
    ("M7 kwarg ignored", S, 'and args.kwarg is None:', ':'),
    ("M8 kwonly not counted", S, 'names = {a.arg for a in [*args.args, *args.kwonlyargs]}', 'names = {a.arg for a in args.args}'),
    ("M9 starred checked", S, 'any(isinstance(a, ast.Starred) for a in call.args) or', ''),
    ("M10 missing arg reported", S, 'names = {a.arg for a in', 'if len(call.args) + len(call.keywords) < len([a for a in args.args if True]) - len(args.defaults):\n        return "misses an argument"\n    names = {a.arg for a in'),
    ("M11 no cap on findings", S, 'if len(out) >= FINDINGS_MAX:', 'if False:'),
    ("M12 raises through", S, 'except Exception:                                   # a check', 'except ZeroDivisionError:                           # a check'),
    ("M13 duplicate call reported", S, 'if src is None or (name, src) in seen:', 'if src is None:'),
    ("M14 level BLOCK", P, 'add(WARN, text.replace(', 'add(BLOCK, text.replace('),
    ("M15 text-only checked", P, 'if not is_text_only:                                # H10', 'if True:                                # H10'),
    ("M16 no tag", P, 'f"item {n} {SIG_TAG}:"', 'f"item {n}:"'),
    ("M17 told every time", J, 'advice = [t for level, t in found if level == rp.WARN and rp.SIG_TAG in t and t not in advised]', 'advice = [t for level, t in found if level == rp.WARN and rp.SIG_TAG in t]'),
    ("M18 never marked told", J, 'advised.update(advice)', 'pass'),
    ("M19 advice dropped with blocks", J, 'return blocks + advice, None', 'return blocks, None'),
    ("M20 any WARN sent", J, 'level == rp.WARN and rp.SIG_TAG in t and t not in advised', 'level == rp.WARN and t not in advised'),
]
T = ["tests/test_prd_sig.py", "-q", "-x"]
bad = 0
for name, f, old, new in M:
    p = ROOT / f
    src = p.read_text()
    if src.count(old) != 1:
        print(name, "SKIP: pattern count", src.count(old)); bad += 1; continue
    p.write_text(src.replace(old, new))
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", *T], cwd=ROOT, capture_output=True, text=True, timeout=600)
        killed = r.returncode != 0
    finally:
        p.write_text(src)
    print(name, "KILLED" if killed else "SURVIVED"); bad += 0 if killed else 1
print("survivors/skips:", bad)
