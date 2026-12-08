"""Mutants for SPEC_UNMEETABLE_COUNT_STOP. Applied alone; killed = a test FAILED. Throwaway worktree.
Usage: <this> <worktree> <python> [name-part ...]
Equivalent, not listed: splitting a node id on ":" instead of "::" (the same file part for every id the drafter may write)."""
import os
import subprocess
import sys
from pathlib import Path

WT, PY = Path(sys.argv[1]), sys.argv[2]
ONLY = sys.argv[3:]
R = "codetask/run.py"
T = ["tests/test_unmeetable_count.py"]
M = [
    ("the rule is not applied", R, T, [("unmeetable = unmeetable_count(contract, v, ws, state.get(\"repo_protected\") or ())", "unmeetable = None")]),
    ("a count equal to min_tests is unmeetable", R, T, [("or run >= need:", "or run > need:")]),
    ("a count above min_tests is unmeetable", R, T, [("or run >= need:", "or run <= need:")]),
    ("unittest is accepted", R, T, [("if k not in (\"pytest\", \"vitest\") or not c or", "if not c or")]),
    ("the file check is dropped", R, T, [("and os.path.isfile(p) and not os.path.islink(p)", "")]),
    ("deselected tests are accepted", R, T, [("(ev.get(\"deselected\") or ev.get(\"collected\") != run)", "False")]),
    ("collected is not compared with the count", R, T, [("(ev.get(\"deselected\") or ev.get(\"collected\") != run)", "(ev.get(\"deselected\"))")]),
    ("the repository protection is ignored", R, T, [("protected = list(contract[\"scope\"][\"protected\"]) + list(repo_protected)", "protected = list(contract[\"scope\"][\"protected\"])")]),
    ("vitest paths are read from the whole args", R, T, [("else args[1:])]", "else args[0:])]")]),
    ("a passing validation is accepted", R, T, [("or c.get(\"status\") == \"pass\":", "or False:")]),
    ("errors are accepted", R, T, [("if ev.get(\"errors\") or ev.get(\"consistent\") is not True:", "if ev.get(\"consistent\") is not True:")]),
    ("inconsistent output is accepted", R, T, [("if ev.get(\"errors\") or ev.get(\"consistent\") is not True:", "if ev.get(\"errors\"):")]),
    ("any path is enough", R, T, [("if paths and all(protected_file(x) for x in paths):", "if paths and any(protected_file(x) for x in paths):")]),
    ("no path is enough", R, T, [("if paths and all(protected_file(x) for x in paths):", "if all(protected_file(x) for x in paths):")]),
    ("a boolean is a number", R, T, [("isinstance(x, int) and not isinstance(x, bool) for x in (run, need)", "isinstance(x, int) for x in (run, need)")]),
    ("the reason has no validation id", R, T, [("f\"unmeetable_contract: validation {spec['id']} runs", "f\"unmeetable_contract: validation runs")]),
    ("the rule is checked after max_iterations and stagnation", R, T, [("        if unmeetable:\n            stop = unmeetable\n        elif i + 1 >= lim[\"max_iterations\"]:\n            stop = \"max_iterations\"\n",
                                                                       "        if i + 1 >= lim[\"max_iterations\"]:\n            stop = \"max_iterations\"\n        elif unmeetable and len(history) >= 3:\n            stop = unmeetable\n")]),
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
