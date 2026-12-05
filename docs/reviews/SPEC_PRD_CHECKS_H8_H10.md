# SPEC (draft for the Opus read-only review): two mechanical PRD checks, H8 and H10 (2026-12-05)

Both change `router/prd.py` (`check`), so they are one branch, one review, one mutant run, one verify_at, one PR (two commits).

## 1. H8: the /api and `paths` checks apply only to repos that have a viewer
**Problem.** `router/prd.py check()` reads every `/api/...` and `GET /path` in an issue as a path of the Argus viewer's proxy (`sv.API`), and BLOCKS a path that the issue names and the item's `paths` does not declare (and any `/api/...` on side `ledger`). That is Argus's own viewer layout, applied to every repo. POS (FastAPI, own pages, no viewer) had to declare 19-20 routes per PRD as `side ledger, via_proxy false`, and every writer turn paid 1-2 `folder_check` rounds (context 32,032 tokens at the first submit instead of ~25,000). Memory of SPEC_PRD_LIMITS_15: "a web app the repository builds and serves is not the viewer; never write /api/... in an issue".
**Data (stored PRD folders, jobs/*/prd-w*/issues.json):** `paths` was non-empty only for pos-kafe (2-20 per PRD) and ledger-cli (5-6, the web pilot); 0 for bulking-app, nexus-lite, ledger-browser, athena, pomodoro-timer, argus-agent.
**Proposal (to be settled by the review).** A repo-level flag in config: `prd_writer.own_web_repos` (a list of repo names) = repos whose web code is their own: for them the viewer-proxy checks are skipped (`_proxy_problem`, the "named but not declared" BLOCK, the `/api` ledger refusal); `fields` (snapshot tables) stay checked when present. Initial list: `pos-kafe`, `pomodoro-timer`. Not listed = checked as today (opt-out, so no existing repo changes behaviour unless named). Open: opt-out list (above) versus opt-in `viewer_repos: [argus-viewer, ledger-cli, ...]`; and whether a config key is a "config limit" for the merge rule (it is a classification, not a number).

## 2. H10: a call in an issue is checked against the real signature
**Problem.** The POS PRD wrote `render_cashier('kasir')` while the function takes no parameter. The readers then said "will 500", the retry added a `role` parameter to the code to match the PRD error (`pages.py:1511`). No mechanical step compared the text with the code.
**Proposal.** In `check()`, for a repo of `issue_writer.repos` at `spec["commit"]`: collect `name(args)` calls written in backticks (and in fenced code) in each issue text where `name` is a function defined once in the repo's Python files at that commit (`ast` of the files; ignore names that are defined more than once, builtins, methods through an object we cannot resolve; only the module-level and the `module.func` forms). Bind the literal arguments to the parameters (`inspect.Signature.bind` on a signature rebuilt from the AST: positional count, keyword names, required ones). A bind failure -> WARN (BLOCK only after the review), text: "issue N calls `render_cashier('kasir')` but pages.py:1511 `render_cashier()` takes no argument; say so in the issue (a change of the signature must be asked for explicitly) or fix the call". A new function (named in the issue as "add function X") is not checked.
**Not in this change (logged):** the writer prompt rule "each page of the prompt gets a test that requests the page and checks its link" (needs a prompt edit and a re-run of the route eval 75/75 with a real model); stored in PENDING as H10b.

## 3. What neither may do
- H8 must not change a repo that is not named; H10 must never block a PRD about code it cannot read (no repo path, no commit, a git failure, a syntax error, more than one definition): then it adds nothing.
- Both are mechanical (no model call); both run inside the existing `check` (the writer's `folder_check` and `prd approve` use the same function).

## 4. Tests / real replay
Unit tests for each branch; a REPLAY of every stored PRD folder through the new `check` to count the findings that appear and disappear (H8: pos-kafe PRDs stop needing paths; H10: how many warnings the real PRDs get, and whether the known `render_cashier('kasir')` one is among them, with no false positive on the applied issues).

## 5. Questions for the reviewer
1. H8: opt-out versus opt-in, the key name and where `runner.load_config`/k2.py validate it; is `fields` still wanted for an own-web repo? Does `queue.validate_new` or `prd approve` have its own path logic that must follow?
2. H10: how does `check` get the repo's files at `spec["commit"]` (an existing helper? `git show`/`git archive` in the sandbox?); the cost and the failure modes; is WARN right or should it BLOCK; what false positives to expect (decorated functions, `*args`, classes called like functions, methods, same names in two modules, calls to functions the issue itself asks to add).
3. Is it right to put both in one PR, or does H10's file reading make it a different risk class?
4. Mutant list (write only).
