# SPEC_CODER_TOOLS_ALWAYS: `edit_file` and `search_files` are always the coder's tools (Rev 1.1, 2026-12-09)

Status: Rev 1 after the Opus review (GO WITH CHANGES, no blocker; 11 findings, taken below; the design changed: the harness writes the tools into every draft instead of changing the config allowlist) (strict lane: it changes the agent's tool allowlist and a draft gate). Author: Claude. Decision: Atha 2026-12-09 ("Ok lanjutkan setelah pagar", after asking about the two tools; the gate is `SPEC_REWRITE_GATE_MARGIN.md`).

## 1. Why

Today a contract may ADD `edit_file` and `search_files` to the configured allowlist (`acceptance/contract.py` `CONTRACT_TOOLS`; decision A of `docs/reviews/TASK_LARGE_REPO.md`: a per-task choice, chosen so a task could be given more than the global list; nothing in it is about safety). The allowlist of the coder in `config.yaml` is `tools.coder: [list_files, read_file, write_file, run_validation, report_conflict]`, so the agent has the two tools only when the drafter's draft adds them. The allowlist is frozen per run at setup (`codetask/run.py:350` puts `effective_tools(contract)` in the checkpoint state; `run.py:363-371` reads it from there; `tests/test_codetask.py:318-331` pins it): a resume keeps the old list, `retry` (a new run id) and `redraft` get the new one.

Measured on 231 drafts in `jobs/` (all pilots and queues): 186 (80 percent) add both, 17 add only `edit_file`, 28 (12 percent) add neither; of the 26 jobs whose last draft added neither, 17 were applied and 2 ended `AGENT_FAILED`. pos-kafe issue 8 (`j20261209_055426_fcda`) is the case that went wrong: draft d1 added both and attempt a1 used them (19 searches, 25 edits); the redraft d2 added neither ("it rewrites whole files with WriteFile"), attempts a2 and a3 made 0 searches and 0 edits against 63 and 114 reads, could not change `pages.py` (4,218 lines; `WriteFile` replaces the whole file), and the job spent $0.58 without a result. The gate of `SPEC_REWRITE_GATE_MARGIN` refuses a draft with a file too large for a whole rewrite; this spec removes the dependence on the drafter's choice for the DeepSeek coder.

No privilege is added: `edit_file` replaces one exact, unique piece of text in a file of the writable scope (`Toolbox` enforces the scope for it as for `write_file`) and is narrower than `write_file`; `search_files` is read-only on the same files `read_file` reads.

## 2. Design (changed from Rev 0)

Rev 0 added the two names to `tools.coder` in the config. The review showed what that costs: the draft review would print "Tools added for the agent: none (it rewrites whole files with WriteFile)" for every draft (untrue, and it is what the human reads before approving; pinned by `tests/golden/draft_review.md:42`); a rollback of the config would leave a draft approved in between without `edit_file` on a large file (issue 8 again, nothing re-checks the gate at approve or at run setup); the gate would have to read `policy["agent_tools"]`, which holds class names ("EditFile", `drafter.py:1297-1299`); and about ten tests, scripts and pilots that build the coder's allowlist from the config would change meaning (`tests/test_codetask.py:285-331`, `tests/test_searchfiles.py:141-143`, `tests/test_search_value.py:138-147`, `scripts/measure_context.py:47,329`, `pilots/m6_pilot3/3a/replay_3a.py:66`, `evals/runner.py:67`).

Rev 1: the HARNESS adds the tools to the DRAFT, so the contract carries them.

1. New config key `drafter.always_tools: [edit_file, search_files]` (a list of names from `CONTRACT_TOOLS`; absent or empty = today's behaviour). `tools.coder` and every other allowlist stay as they are.
2. `draft_from_args` (`codetask/drafter.py`, where `tools` is validated and written to the contract, near lines 571-583): the contract's `tools` is the drafter's own `tools` plus the `always_tools` of the frozen policy (`policy["always_tools"]`, built where `policy` is built, near line 1295), de-duplicated, in a fixed order, BEFORE the draft sha is taken. Nothing else about the draft changes.
2b. **Only for a profile priced in USD** (`attempt_usd` set, today `large_usd`). A profile counted in tokens (`default`, 30,000 per attempt) does not get them: measured, the two schemas are 1,755 characters (EditFile 949, SearchFiles 806) plus two system-prompt lines, about 500 real tokens (750 to 800 estimated) in every call, and `default` is already tight (4 of its 7 recorded attempts used more than 24,000 of 30,000 tokens). For `default` the drafter may still name the tools itself, and the gate of SPEC_REWRITE_GATE_MARGIN (a file above 1,638 estimated tokens, about 6.5 KB) tells it to when a file needs them. Under the router's USD profiles the effect is below one cent (90 steps x 500 tokens).
3. Because the contract names `edit_file`, `rewrite_problems` (SPEC_REWRITE_GATE_MARGIN) is satisfied with no change, `effective_tools` and the Toolbox work as they do today, the draft review and the approve card say "Tools added for the agent: `edit_file`, `search_files`" truthfully, a rollback of the config key leaves every existing draft with its tools, and a redraft or a retry gets them like any draft.
4. The drafter prompt paragraph about the agent's tools is NOT rewritten for the new config: the drafter may still add them itself (a no-op after the merge). One sentence is appended only when `always_tools` is set: "The harness adds <names> to every draft; you need not." The `tools` field description of `SubmitDraft` (`drafter.py:161,204`) is left as it is (changing it would change the schema and the memo keys). With `always_tools` absent the paragraph is byte for byte today's, which keeps the tests that use `agent_tools: []` and the resumed drafter checkpoints on the old path.
5. The drafter's policy is frozen at its setup (`drafter.py:1297`, `1304-1306`): a drafter run in flight keeps the old `always_tools` (none); a new drafter run, a redraft included, gets the new one.

## 3. Not changed

`CONTRACT_TOOLS`, `HUMAN_TOOLS` (`read_docs` stays the human's grant and `always_tools` may not name it: a name outside `CONTRACT_TOOLS` is refused when the policy is built), the drafter's own allowlist (`tools.drafter`, read-only), every other role, the coder's configured allowlist, the writable scope and its enforcement, the budget profiles, the gate's size rule, stored contracts and jobs, the eval and replay scripts.

## 4. Preconditions

Rev 0's "no job in flight at merge" is no longer a safety argument (the allowlist is frozen per run); the merge is still announced, and jobs started after it get the tools. This builds on SPEC_REWRITE_GATE_MARGIN (commit 993281e): the gate is built and merged first.

## 5. Budget effect (measured at build)

The two tool schemas and their two system-prompt lines (`agent.py:164-168`) enter every call (`harness/llm.py:347-351`) and the memo key. The review estimated about 1,100 characters, 400 to 600 estimated tokens per call. Measured at build: 1,755 characters of schemas plus the two prompt lines, about 500 real tokens a call; that is why section 2 item 2b leaves `default` out.

## 6. Tests (each fails on the old code)

1. With `drafter.always_tools` set, a draft submitted with no `tools` has `contract["tools"] == ["edit_file", "search_files"]`; with `tools: ["search_files"]` it still has both, once each, in the fixed order; with the key absent or empty the contract has no `tools` (today).
2. The draft sha changes with the tools (they are in the contract before the sha).
3. A name outside `CONTRACT_TOOLS` (`read_docs`, a typo) in `drafter.always_tools` refuses at policy build.
4. The 30,000-token file draft with no `tools` is accepted when `always_tools` is set (the gate sees the contract's `edit_file`) and refused when it is not (SPEC_REWRITE_GATE_MARGIN, `tiny()` and the end-to-end test at `tests/test_drafter.py:723-732` keep testing the gate: their config has no `always_tools`).
5. The draft review and the approve card list the tools truthfully for such a draft (the golden file for a config without the key is unchanged).
6. The prompt paragraph is byte for byte today's without the key and has the one sentence with it.
7. A `default`-profile draft is NOT given the tools; a draft that names its own tools keeps them (a partial `always_tools` list adds only its own names).
8. A resumed drafter run keeps the policy it was set up with.

Mutants (14, run once after the build, all killed; a partial-list test and a line-end pin of the old paragraph were added for two that survived): `always_tools` ignored; tools added after the sha; tools replaced by the drafter's instead of merged; duplicates kept; order not fixed; `read_docs` accepted; a name outside `CONTRACT_TOOLS` accepted; the key read from the live config instead of the frozen policy; the sentence added without the key; the paragraph changed by one byte without the key; `always_tools` also given to `tools.drafter`.

## 7. Risks and what is not claimed

- The agent may use `edit_file` more on small files ("must occur exactly once" costs a step when it does not). In 186 of 231 drafts the pair was already used; no loss was measured, none was looked for beyond that count. Watch the step counts of the next jobs.
- The prompt of every agent call grows by the measured amount (section 5).
- Not claimed: that this alone makes a 4,000-line file easy to navigate; the line ranges of `read_file` and `search_files` are the means, and H45 (an attempt does not inherit what the last read) stays open.

## 8. Cost to build and review

Config: one key. Code: about 12 lines in `drafter.py` (policy, `draft_from_args`, one prompt sentence). Tests: about 10. Review: Opus read-only on this spec (done: Rev 1 takes it) and on the diff; mutants once; `precheck`; one `verify_at`.
