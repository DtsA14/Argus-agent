"""Mutants of SPEC_READER_EARLIER_FINDINGS (run once, after the review): each edit must make a test of tests/test_patch_read_run.py fail."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
M = [
    ("M1 last stage", "router/patch_read_run.py", '.get("d1")', '.get("d2")'),
    ("M2 no note_by", "router/patch_read_run.py", 'd1.get("note_by") == "reader" and ', ''),
    ("M3 no steered", "router/patch_read_run.py", 'job.data.get("reader_steered") is True and ', ''),
    ("M4 no indent", "router/patch_read.py", 'ind(earlier)', 'earlier'),
    ("M5 header always", "router/patch_read.py", '    if earlier:                      #', '    if True:                      #'),
    ("M6 header char", "router/patch_read.py", "for this same issue, possibly", "for this same issues, possibly"),
    ("M7 no event", "router/patch_read_run.py", 'if (cinfo.get("earlier") or {}).get("count"):', 'if False:'),
    ("M8 wrong count", "router/patch_read_run.py", 'earlier.count("\\n- ") + 1 if earlier else 0', '1 if earlier else 0'),
    ("M9 earlier ignored", "router/patch_read_run.py", 'text, context, earlier), sid, sha', 'text, context), sid, sha'),
    ("M10 section before patch", "router/patch_read.py", '"=== DATA patch ===", ind(patch)]', '"=== DATA patch ===", ind(patch)]; parts[1:1] = ["=== DATA " + HEADER_EARLIER + " ===", ind(earlier)] if earlier else []'),
]
bad = 0
for name, f, old, new in M:
    p = ROOT / f
    src = p.read_text()
    if src.count(old) != 1:
        print(name, "SKIP: pattern count", src.count(old)); bad += 1; continue
    p.write_text(src.replace(old, new))
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "tests/test_patch_read_run.py", "-q", "-x", "-k", "earlier or note or findings or bundle or render or header"], cwd=ROOT, capture_output=True, text=True, timeout=600)
        killed = r.returncode != 0
    finally:
        p.write_text(src)
    print(name, "KILLED" if killed else "SURVIVED"); bad += 0 if killed else 1
print("survivors/skips:", bad)
