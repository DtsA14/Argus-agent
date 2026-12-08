"""Mutants for SPEC_DRAFT_MIN_TESTS_GATE (H14). Applied alone; killed = a test FAILED. Throwaway worktree.
Equivalent when removed ONE AT A TIME (each guard is covered by another: `len(problems) == mark` already holds after an errors or an
inconsistent-output problem): "fires even when other problems exist", "ignores errors", "ignores inconsistent output". The combined mutant kills.
Usage: <this> <worktree> <python> [name-part ...]"""
import os
import subprocess
import sys
from pathlib import Path

WT, PY = Path(sys.argv[1]), sys.argv[2]
ONLY = sys.argv[3:]
A = "acceptance/draft.py"
T = ["tests/test_draft.py", "-k", "min_tests"]
COND = '''        if (len(problems) == mark and e.get("consistent") is not False and not e.get("errors")
                and all(isinstance(x, int) and not isinstance(x, bool) for x in (run, need)) and need > run):'''
M = [
    ("the gate is removed", A, T, [(COND, "        if False:")]),
    ("the gate fires when min equals the number run", A, T, [("for x in (run, need)) and need > run):", "for x in (run, need)) and need >= run):")]),
    ("the gate fires when min is below the number run", A, T, [("for x in (run, need)) and need > run):", "for x in (run, need)) and need < run):")]),
    ("the gate fires even when other problems exist", A, T, [("if (len(problems) == mark and e.get(\"consistent\") is not False", "if (e.get(\"consistent\") is not False")]),
    ("the gate ignores errors", A, T, [(' and not e.get("errors")\n                and all(', '\n                and all(')]),
    ("the gate ignores inconsistent output", A, T, [('and e.get("consistent") is not False and not e.get("errors")', 'and not e.get("errors")')]),
    ("a bool is accepted as a number", A, T, [("isinstance(x, int) and not isinstance(x, bool) for x in (run, need)", "isinstance(x, int) for x in (run, need)")]),
    ("a missing count is read as zero", A, T, [('run, need = e.get("tests_run"), spec.get("min_tests")', 'run, need = e.get("tests_run") or 0, spec.get("min_tests")')]),
    ("the failures count is compared instead of tests_run", A, T, [('run, need = e.get("tests_run"), spec.get("min_tests")', 'run, need = e.get("failures"), spec.get("min_tests")')]),
    ("the red check still runs after a gate problem", A, T, [("        if len(problems) == mark:     # the red nodes are known to FAIL; now why", "        if True:     # the red nodes are known to FAIL; now why")]),
    ("the message has no validation id", A, T, [("f\"validation {spec['id']}: min_tests is {need} but", "f\"validation: min_tests is {need} but")]),
    ("the message has no advice number", A, T, [("f\"Set min_tests to at most {run} (the number of tests the validation really runs)\")", "\"Set min_tests lower\")")]),
    ("all three guards are removed together (other problems, errors, inconsistent output)", A, T, [(COND, "        if all(isinstance(x, int) and not isinstance(x, bool) for x in (run, need)) and need > run:")]),
    ("only the first validation is checked", A, T, [("        run, need = e.get(\"tests_run\"), spec.get(\"min_tests\")\n", "        run, need = e.get(\"tests_run\"), spec.get(\"min_tests\")\n        if spec is not contract[\"validation\"][0]:\n            need = 0\n")]),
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
