"""Mutants for SPEC_GATE_H_SAME (F52, rev 1). Applied alone; killed = a test FAILED. Throwaway worktree.
Usage: <this> <worktree> <python> [name-part ...]"""
import os
import subprocess
import sys
from pathlib import Path

WT, PY = Path(sys.argv[1]), sys.argv[2]
ONLY = sys.argv[3:]
A, C = "router/approve_code.py", "router/approve_cards.py"
T = ["tests/test_approve_code.py", "tests/test_approve_plan.py", "tests/test_chat_apply_reply.py"]
BAD = 'bad = sum(1 for e in shown if isinstance(e, dict) and not e.get("showable") and e.get("tier") != "same")'
M = [
    ("an unshowable same example closes (h) again", A, [(BAD, 'bad = sum(1 for e in shown if isinstance(e, dict) and not e.get("showable"))')]),
    ("only after and whatif count (an unknown tier escapes)", A, [(BAD, 'bad = sum(1 for e in shown if isinstance(e, dict) and not e.get("showable") and e.get("tier") in ("after", "whatif"))')]),
    ("(h) reads the old defects again", A, [('if item.get("unreadable") or bad:', 'if item.get("unreadable") or item.get("defects"):')]),
    ("the unreadable guard is dropped", A, [('if item.get("unreadable") or bad:', "if bad:")]),
    ("the suffix is missing on the true branch", A, [('"ada contoh perilaku baru" + extra)', '"ada contoh perilaku baru")')]),
    ("the suffix is missing on the not applicable branch", A, [('"yang menjaga: dua pembaca patch dan Anda membaca seluruh patch" + extra)', '"yang menjaga: dua pembaca patch dan Anda membaca seluruh patch")')]),
    ("the suffix is missing on the queue branch", A, [("belum tercatat di kartu rencana\" + extra)", "belum tercatat di kartu rencana\")")]),
    ("the suffix is added without an unshowable same example", A, [('tidak bisa ditampilkan sebagai angka (bukan bukti perilaku baru; hasil audit mesinnya ada di kartu)" if same_bad else "")', 'tidak bisa ditampilkan sebagai angka (bukan bukti perilaku baru; hasil audit mesinnya ada di kartu)" if True else "")')]),
    ("the count is hard coded to one", A, [('extra = (f"; {same_bad} contoh', 'extra = (f"; 1 contoh')]),
    ("an unshowable after next to an unshowable same is excused", A, [("            if item.get(\"unreadable\") or bad:", "            if item.get(\"unreadable\") or (bad and not same_bad):")]),
    ("the branch order is swapped (new examples before defects)", A, [("            if item.get(\"unreadable\") or bad:\n                checks[\"h\"] = _chk(\"h\", False, \"ada contoh yang tidak bisa ditampilkan sebagai angka: kartu cacat\")\n            elif counts[\"after\"] + counts[\"whatif\"] >= 1:",
                                                                      "            if counts[\"after\"] + counts[\"whatif\"] >= 1 and not item.get(\"unreadable\"):\n                checks[\"h\"] = _chk(\"h\", True, \"ada contoh perilaku baru\" + extra)\n            elif item.get(\"unreadable\") or bad:\n                checks[\"h\"] = _chk(\"h\", False, \"ada contoh yang tidak bisa ditampilkan sebagai angka: kartu cacat\")\n            elif counts[\"after\"] + counts[\"whatif\"] >= 1:")]),
    ("the defect refusal text is changed", A, [('"ada contoh yang tidak bisa ditampilkan sebagai angka: kartu cacat")', '"kartu cacat")')]),
    ("a card without the showable key counts as showable", A, [('not e.get("showable") and e.get("tier") != "same")', 'e.get("showable", True) is False and e.get("tier") != "same")')]),
    ("the plan card's defects exclude same", C, [('item["defects"] = sum(1 for x in cards if not x["showable"])', 'item["defects"] = sum(1 for x in cards if not x["showable"] and x["tier"] != "same")')]),
]
killed = ran = 0
for name, f, edits in M:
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
