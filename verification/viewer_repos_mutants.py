"""Mutants of SPEC_PRD_CHECKS_H8_H10 part H8 (run once, after the review)."""
import subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
P, K = "router/prd.py", "router/k2.py"
M = [
    ("M1 inverted", P, 'viewer = vr is None or spec["repo"] in vr', 'viewer = vr is None or spec["repo"] not in vr'),
    ("M2 absent = empty", P, 'viewer = vr is None or spec["repo"] in vr', 'viewer = spec["repo"] in (vr or [])'),
    ("M3 fields skipped", P, 'for ref in item.get("fields", []):', 'for ref in (item.get("fields", []) if viewer else []):'),
    ("M4 paths loop kept", P, '(item.get("paths", []) if viewer else [])', 'item.get("paths", [])'),
    ("M5 hits loop kept", P, '(_hits(text) if viewer else [])', '_hits(text)'),
    ("M6 no load validation", K, 'if "viewer_repos" in pw:', 'if False:'),
    ("M7 string accepted", K, 'return list(v) if isinstance(v, list) and all', 'return list(v) if isinstance(v, (list, str)) and all'),
    ("M8 wrong block", K, '(cfg.get("prd_writer") or {}).get("viewer_repos")', '(cfg.get("issue_writer") or {}).get("viewer_repos")'),
    ("M9 no note", P, 'if vr is not None and spec_repo not in vr:', 'if False:'),
    ("M10 name not checked", K, 'if name not in iw:', 'if False:'),
]
T = ["tests/test_prd_viewer_repos.py", "tests/test_prd_stage.py", "-q", "-x"]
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
