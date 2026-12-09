# SPEC_CODER_TOOLS_ALWAYS: `edit_file` and `search_files` are always the coder's tools (Rev 0, 2026-12-09)

Status: for review (strict lane: it changes the agent's tool allowlist and a draft gate). Author: Claude. Decision: Atha 2026-12-09 ("Ok lanjutkan setelah pagar", after asking about the two tools; the gate is `SPEC_REWRITE_GATE_MARGIN.md`).

## 1. Why

Today a contract may ADD `edit_file` and `search_files` to the configured allowlist (`acceptance/contract.py` `CONTRACT_TOOLS`; decision A of `docs/reviews/TASK_LARGE_REPO.md`: a per-task choice, chosen so a task could be given more than the global list; nothing in it is about safety). The allowlist of the coder in `config.yaml` is `tools.coder: [list_files, read_file, write_file, run_validation, report_conflict]`, so the agent has the two tools only when the drafter's draft adds them.

Measured on 231 drafts in `jobs/` (all pilots and queues): 186 (80 percent) add both, 17 add only `edit_file`, 28 (12 percent) add neither; of the 26 jobs whose last draft added neither, 17 were applied and 2 ended `AGENT_FAILED`. pos-kafe issue 8 (`j20261209_055426_fcda`) is the case that went wrong: draft d1 added both and attempt a1 used them (19 searches, 25 edits); the redraft d2 added neither ("it rewrites whole files with WriteFile"), attempts a2 and a3 made 0 searches and 0 edits against 63 and 114 reads, could not change `pages.py` (4,218 lines; `WriteFile` replaces the whole file), and the job spent $0.58 without a result. The gate of `SPEC_REWRITE_GATE_MARGIN` refuses a draft with a file too large for a whole rewrite; this spec removes the dependence on the drafter's choice for the DeepSeek coder.

No privilege is added: `edit_file` replaces one exact, unique piece of text in a file of the writable scope (`Toolbox` enforces the scope for it as for `write_file`) and is narrower than `write_file`; `search_files` is read-only on the same files `read_file` reads.

## 2. Change

1. `config.yaml`: `tools.coder` gains `edit_file` and `search_files` (`[list_files, search_files, read_file, write_file, edit_file, run_validation, report_conflict]`, with a comment: the date, Atha, issue 8, rollback = remove the two names). A draft that still lists them adds nothing: `run.effective_tools` already drops duplicates, and `draft_from_args` still validates the `tools` field against `CONTRACT_TOOLS`.
2. `codetask/drafter.py` `rewrite_problems`: the gate is satisfied when `edit_file` is in the draft's `tools` OR in the policy's `agent_tools` (the configured allowlist the drafter is shown, which `policy["agent_tools"]` already holds). Without this a draft that does not name `edit_file` would be refused for a large file although the agent has the tool by config. The size rule of the gate is unchanged.
3. `codetask/drafter.py` prompt (the "The agent's tools:" paragraph): the sentence "WriteFile replaces a whole file, so without edit_file every change rewrites the whole file ..." and "`tools` may add edit_file and search_files ... a draft whose writable files are too large to rewrite in one call is refused unless it adds edit_file" are built from what the agent really has: when `EditFile` is among `agent_tools` the paragraph says so ("EditFile replaces one exact piece of text; prefer it for a change to part of a file") and does not tell the drafter to add it; when it is not (another config, another role) the paragraph is as today. The list of tools a contract may add is printed only for the tools not already configured.
4. Tests: the ones that assumed the coder has neither tool by config are changed on purpose (`test_the_task_names_the_agents_tools_and_what_may_be_added` and any test in `tests/test_codetask.py`, `tests/test_searchfiles.py`, `tests/test_budget_experiment.py`, `tests/test_search_value.py`, `tests/test_report_conflict.py` that builds the coder's allowlist from the config; found by running them, not by guessing).

## 3. Not changed

`CONTRACT_TOOLS`, `HUMAN_TOOLS` (`read_docs` stays the human's grant), the drafter's own allowlist (`tools.drafter`, read-only), every other role, the writable scope and its enforcement, the budget profiles, `rewrite_problems`' size rule, and the stored contracts (they keep naming whatever their draft named).

## 4. Precondition for merging

The tool schemas and the allowlist enter the agent's prompt and its step memo, and the allowlist is read from the config when a run starts, not frozen in the job. A run that is in flight (`AGENT_RUNNING`) when the config changes and is then resumed could see a different tool set than the one it started with. Before merge: no job is `AGENT_RUNNING` or `DRAFTING`; the merge is announced; jobs started after it use the new list.

## 5. Tests (each fails on the old code)

1. The coder's configured allowlist contains `edit_file` and `search_files`; the drafter's does not contain `edit_file`; every other role is unchanged (a test pins each).
2. `effective_tools` for a contract that also lists them has no duplicate.
3. A draft with no `tools` and a 30,000-token writable file is NOT refused when the configured allowlist has `edit_file` (old code: refused after SPEC_REWRITE_GATE_MARGIN); with a config whose allowlist lacks `edit_file` it is refused as before.
4. The drafter prompt for the new config names `EditFile` and `SearchFiles` among the agent's tools and does not tell the drafter to add them; for a config without them the paragraph is as today (the existing text pinned).
5. An agent run with the scripted model can call `edit_file` and `search_files` for a contract with no `tools` (it could not before).
6. `edit_file` outside the writable scope is refused (scope still enforced).

Mutants (written, run once after the review): the config names dropped; `agent_tools` ignored by the gate; the gate satisfied by any tool; the gate skipped for every size; the prompt still telling the drafter to add the tools; `effective_tools` duplicating; the scope check of `edit_file` removed; `read_docs` made automatic; the drafter's own allowlist given `edit_file`.

## 6. Risks and what is not claimed

- The agent may use `edit_file` more on small files, where `write_file` was enough ("must occur exactly once" costs a step when it does not). In 186 drafts the pair was already used; no loss was measured, none was looked for beyond the 231-draft count. Watch the next jobs' step counts.
- The 12 percent of drafts without the tools are small tasks; for them the change adds two tools to the prompt (a few hundred tokens).
- Not claimed: that this alone makes a 4,000-line file easy to navigate; the line ranges of `read_file` and `search_files` are the means, and H45 (an attempt does not inherit what the last read) stays open.

## 7. Cost to build and review

Config: 2 names. Code: about 10 lines in `drafter.py`. Tests: about 8, plus the changed ones. Review: Opus read-only on this spec, mutants once, `precheck`, the component tests, one `verify_at`.
