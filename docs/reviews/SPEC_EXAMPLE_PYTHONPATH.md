# SPEC: the example runner uses the repository's own pytest `pythonpath` (PENDING H7, 2026-12-05)

## 1. Problem (measured, POS pilot)
`codetask/examples.py` CHILD does `sys.path.insert(0, root)` only. The scaffold (`router/env_init.py:35`) is a `src` layout with `[tool.pytest.ini_options] pythonpath = ["src"]`, so an example that imports the package (`from pos_kafe.x import y`) ends with `ModuleNotFoundError: No module named 'pos_kafe'`: every example of POS phase 1 errored after the agent, the PRD writer's RunExample calls (`issue_writer.py:633`) failed the same way, the examples layer gave no signal for the whole pilot and `apply` needed `--allow-failed-examples`.

## 2. Change
In CHILD (runs inside the sandbox, at the repository root `root`), after `sys.path.insert(0, root)`: read `root/pyproject.toml` with `tomllib`, take `tool.pytest.ini_options.pythonpath` when it is a list, at most 8 entries; for each entry that is a non-empty relative string, `full = normpath(join(root, rel))`; insert `full` at position 1 only when `full` is `root` or inside `root`, is an existing directory and is not yet on the path. Any exception (no file, damaged TOML, wrong types, no `tomllib`) is ignored: the runner behaves exactly as before.
Nothing else changes: argv shape, payload, frame, overrides, timeouts, result lines. No caller changes (the same CHILD serves `evaluate`, the example gate and the writer's RunExample).

## 3. What it must NOT do
- It must not make a path outside `root` importable (`../x`, absolute, `src/../../x`).
- It must not change anything for a repository without that pyproject setting (still the root only, `ModuleNotFoundError` as before).
- It must not raise: a broken pyproject must not turn a passing example into an error of the runner.
- It adds no new power: the example already runs the agent's code with `root` on the path inside the sandbox.

## 4. Tests (tests/test_examples_pythonpath.py, 6)
src layout imports; no pyproject -> still ModuleNotFoundError; paths leaving the root (`../outside`, absolute, `src/../../outside`, with a real package there) ignored; missing dir / string / non-string entries / damaged TOML ignored; the 9th entry is not taken; a flat package at the root still wins (root first).

## 5. Real check
Re-run the phase 1 examples of POS (queue 1 issue examples) against the applied ~/pos-kafe commit with the changed runner: they must stop being ModuleNotFoundError.

## 6. Questions for the reviewer
1. Is reading `pyproject.toml` from the repo (agent-writable) a new risk beyond "the agent's code already runs in the sandbox with root on the path"? Is the sandbox's Python always >= 3.11 (tomllib)? What does the container image use?
2. Are there tests or pins that hash CHILD or the examples runner text (they would go stale)?
3. Does `tautology_problem` (`examples.py`, "a module under src counts as the repository's own") already assume `src`, and does any other code reproduce the import path rules?
4. Mutant list (write only).

## 7. Result (2026-12-05)
Opus read-only review: GO WITH CHANGES (premise confirmed; no hash pins on CHILD; tomllib needs Python >= 3.11, only the `sympy_py39` image lacks it and then the runner behaves as before; a symlinked `src` adds no power). Taken: the list is walked `reversed` so the first entry stays first (as pytest does), and 5 more tests (no pytest section, `ini_options` a string, sibling directory with the same prefix, entry order, string `pythonpath`, bad entry before a good one).
Mutants (verification/example_pythonpath_mutants.py): 10 of 11 killed in the full run; M10/M11 survived the first run and were killed after two tests were added (checked by hand); M6 (dropping the `isdir` check) is equivalent in behaviour (a missing directory only adds a harmless path entry).
Evidence: precheck 229; verify_at 4a5a064 PASS (9748 passed, sandbox skipped 0).
Real check: the POS repo (~/pos-kafe, host Python, not the container): `from pos_kafe import pages` with the OLD runner: ModuleNotFoundError; with the NEW runner: ok. Not shown: the container run itself and a full re-evaluation of the phase 1 examples (they live in the closed job files); that the PRD writer's RunExample now gives a signal on a new src-layout repo is expected from the shared CHILD, not run.
Open (logged in PENDING): `tautology_problem` assumes a folder named `src` and does not read pyproject (a repository with `pythonpath = ["lib"]` imports in the runner but is judged a tautology).
