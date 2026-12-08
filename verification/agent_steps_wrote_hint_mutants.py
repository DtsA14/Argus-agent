"""Mutants for SPEC_AGENT_STEPS_WROTE_HINT. Applied alone; killed = a test FAILED. Throwaway worktree.
Usage: <this> <worktree> <python> [name-part ...]"""
import os
import subprocess
import sys
from pathlib import Path

WT, PY = Path(sys.argv[1]), sys.argv[2]
ONLY = sys.argv[3:]
A = "codetask/agent.py"
T = ["tests/test_agent_context.py"]
BR = '''    if s.get("end") == "max_steps" and s.get("wrote"):                # SPEC_AGENT_STEPS_WROTE_HINT (wrote is True here)
        return [MAX_STEPS_WROTE_KEPT if kept else MAX_STEPS_WROTE_FRESH, RANGES]
'''
M = [
    ("the branch is removed", A, T, [(BR, "")]),
    ("a missing field (wrote None) gets the hint", A, T, [('s.get("end") == "max_steps" and s.get("wrote"):  ', 's.get("end") == "max_steps" and s.get("wrote") is not False:  ')]),
    ("the kept text is given to a carried run and the reverse", A, T, [("MAX_STEPS_WROTE_KEPT if kept else MAX_STEPS_WROTE_FRESH", "MAX_STEPS_WROTE_FRESH if kept else MAX_STEPS_WROTE_KEPT")]),
    ("the context_limit text is reused for max_steps after a write", A, T, [(BR, ""), ('    if s.get("end") != "context_limit":\n        return []\n    if s.get("wrote"):', '    if s.get("end") not in ("context_limit", "max_steps"):\n        return []\n    if s.get("wrote"):')]),
    ("the ranges sentence is missing", A, T, [("MAX_STEPS_WROTE_KEPT if kept else MAX_STEPS_WROTE_FRESH, RANGES]", "MAX_STEPS_WROTE_KEPT if kept else MAX_STEPS_WROTE_FRESH]")]),
    ("the ranges sentence is doubled", A, T, [("MAX_STEPS_WROTE_KEPT if kept else MAX_STEPS_WROTE_FRESH, RANGES]", "MAX_STEPS_WROTE_KEPT if kept else MAX_STEPS_WROTE_FRESH, RANGES, RANGES]")]),
    ("another end after a write gets the hint", A, T, [('    if s.get("end") == "max_steps" and s.get("wrote"):                # SPEC', '    if s.get("wrote"):                # SPEC')]),
    ("the files it read are put into the hint", A, T, [("return [MAX_STEPS_WROTE_KEPT if kept else MAX_STEPS_WROTE_FRESH, RANGES]", "return [(MAX_STEPS_WROTE_KEPT if kept else MAX_STEPS_WROTE_FRESH) + ' Files it read: ' + ', '.join(s.get('read') or []), RANGES]")]),
    ("the kept sentence does not tell to start from the validations", A, T, [("start with \"\n                        \"RunValidation and read only", "start with \"\n                        \"the work and read only")]),
    ("the carried sentence says the changes are kept", A, T, [("This run starts again from the original, without \"\n                         \"its changes:", "Its changes are kept in the workspace: \"\n                         \"x:")]),
]
killed = ran = 0
for name, f, TT, edits in M:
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
        r = subprocess.run([PY, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", "-n0", *TT], cwd=WT, capture_output=True, text=True, timeout=400,
                           env={**os.environ, "PYTHONPATH": f"{WT}:{WT}/scripts:{WT}/tests"})
        dead = r.returncode != 0
    except subprocess.TimeoutExpired:
        dead = True
    finally:
        p.write_text(orig)
    killed += dead
    print("killed " if dead else "SURVIVED", name, flush=True)
print(f"{killed}/{ran} killed")
