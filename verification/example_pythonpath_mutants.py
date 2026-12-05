"""Mutants of SPEC_EXAMPLE_PYTHONPATH (run once, after the review)."""
import subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
F = "codetask/examples.py"
M = [
    ("M1 no try block", 'extra = tomllib.load(f)["tool"]["pytest"]["ini_options"]["pythonpath"]', 'extra = []'),
    ("M2 nine entries", "[:8]):", "[:9]):"),
    ("M3 no os.sep", "full.startswith(os.path.normpath(root) + os.sep)", "full.startswith(os.path.normpath(root))"),
    ("M5 no normpath", "full = os.path.normpath(os.path.join(root, rel)) if", "full = os.path.join(root, rel) if"),
    ("M6 no isdir", "and os.path.isdir(full) and", "and"),
    ("M8 insert 0", "sys.path.insert(1, full)", "sys.path.insert(0, full)"),
    ("M9 narrow except", "except Exception:\n    pass\nreal, sink", "except (OSError, ValueError):\n    pass\nreal, sink"),
    ("M10 no list check", "(extra if isinstance(extra, list) else [])", "extra"),
    ("M11 no str check", "isinstance(rel, str) and rel and ", ""),
    ("M13 wrong key", '["ini_options"]["pythonpath"]', '["ini_options"]["pythonpaths"]'),
    ("M14 no reversed", "for rel in reversed((extra if isinstance(extra, list) else [])[:8]):", "for rel in (extra if isinstance(extra, list) else [])[:8]:"),
]
bad = 0
for name, old, new in M:
    p = ROOT / F
    src = p.read_text()
    if src.count(old) != 1:
        print(name, "SKIP: pattern count", src.count(old)); bad += 1; continue
    p.write_text(src.replace(old, new))
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "tests/test_examples_pythonpath.py", "-q", "-x"], cwd=ROOT, capture_output=True, text=True, timeout=300)
        killed = r.returncode != 0
    finally:
        p.write_text(src)
    print(name, "KILLED" if killed else "SURVIVED"); bad += 0 if killed else 1
print("survivors/skips:", bad)
