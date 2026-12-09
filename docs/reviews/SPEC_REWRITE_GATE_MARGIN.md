# SPEC_REWRITE_GATE_MARGIN: a draft may rewrite a file whole only if it fits well inside one call's output (Rev 1, 2026-12-09)

Status: Rev 1 after the Opus review (GO WITH CHANGES, no blocker; taken below) and built (strict lane: it tightens a gate that refuses drafts, `codetask/drafter.py` `rewrite_problems`). Author: Claude. Decision: Atha 2026-12-09 ("perbaiki dulu akar masalahnya", pos-kafe issue 8).

## 1. What went wrong (measured)

pos-kafe issue 8 (job `j20261209_055426_fcda`, discount per item and promo, 5 writable code files) failed three attempts for the same reason:

- Draft d1 gave the agent `edit_file` and `search_files` (`Tools added for the agent: edit_file, search_files`). Attempt a1 used them (19 searches, 25 edits) and was stopped only by a bad test of the draft (`"400"` as text).
- The redraft d2 (a Claude note about that test) chose `Tools added for the agent: none (it rewrites whole files with WriteFile)`. Attempts a2 and a3 then had NO `edit_file` and NO `search_files` (`result.json` `tools`), made 0 searches and 0 edits, 63 and 114+ `read_file` calls against 5 to 9 `write_file`, and ended `context_limit` / `stagnant` (a2) or were still reading (a3). `src/pos_kafe/pages.py` (the cashier screen and the product page, in writable scope) could not be changed: `WriteFile` replaces the whole file.
- The gate that should refuse such a draft let it through: `rewrite_problems` compares `size // BYTES_PER_TOKEN` with the profile's `max_output_tokens`: `pages.py` at the base commit is 120,305 bytes, 120,305 // 4 = 30,076 tokens, `large_usd` allows 32,000 output tokens, 30,076 < 32,000, no problem found.

That comparison is wrong in two ways: the reasoning tokens of the reply count against the same output budget (the reasoning is 70 to 90 percent of the output of the drafter and agent runs measured on 2026-12-09), and the file grows with the change (the workspace `pages.py` reached 4,218 lines). A whole file of 30,000 tokens cannot be written in one 32,000-token reply.

## 2. Change

In `rewrite_problems`: a writable file may be rewritten whole (no `edit_file` in the draft's `tools`) only when its estimated size is at most `REWRITE_PERCENT` percent of the profile's output cap, `size // BYTES_PER_TOKEN <= cap * REWRITE_PERCENT // 100`. `REWRITE_PERCENT = 40` (a module constant next to `BYTES_PER_TOKEN`, not a config key: it is a safety margin of the gate, not a tuning knob; integer arithmetic, `limit = cap * 40 // 100`). For `large_usd` (32,000: `code_task.max_output_tokens_by_model` of the coder model, applied by `run.apply_profile`, not the router overrides; the profile in config.yaml says 8,192 for a token profile) that is 12,800 tokens, about 51,000 bytes; `pages.py` (120,305 bytes) would have been refused and the drafter told to add `edit_file`, as it is today for a file above 100 percent. The refusal text is the same as today's with the margin named ("does not fit the output of one call with room for the reasoning and for growth").

Nothing else changes: a draft that already has `edit_file` is not touched, the drafter prompt line about `edit_file` stays, the agent's tools, the budget profiles and the config are unchanged. `search_files` is NOT forced by this gate (it is not needed to write); see Q1.

The drafter prompt (drafter.py near line 383) is NOT changed: the drafter learns the limit from the refusal, which costs one of its 7 submits and names the file, its size, the limit and the fix (`ReviseDraft {tools: [.., edit_file]}` clears it). The gate runs before the sandbox, so a refused submit runs nothing. A draft accepted before this change is never checked again (a resume replays the memo; approved contracts and queued jobs do not call the gate).

## 3. Tests (each fails on the old code)

Changed on purpose: `test_the_drafter_is_told_the_profiles_as_the_coder_model_runs_them` asserted that a 20,000-token file passes on `large_usd`; it now uses a 10,000-token file (12,800 limit) and the Sonnet profile (8,192, limit 3,276). The expected limits in the new tests are literals (12,800 for 32,000; 1,638 for 4,096), with `REWRITE_PERCENT == 40` and `BYTES_PER_TOKEN == 4` pinned, so a changed constant cannot move the expectation with it.

1. A writable file of 30,000 estimated tokens with a 32,000 cap and no `edit_file` is a problem (old code: none).
2. A file at the limit (12,800 tokens at 32,000) is not a problem; one token over is.
3. With `edit_file` in `tools` no problem for any size.
4. A protected file, or a file outside the writable scope, is never a problem.
5. The refusal text names the file, its size and the margin.
6. `default` profile: the same margin applied to its own cap (a test with the real `max_output_tokens` of each profile, so a change of a cap cannot leave the gate on the old number).

Mutants (13, run once after the review, all killed): percent 100 (the old rule) and 50; `>=` for `>`; `limit = cap`; the `edit_file` check on `search_files`; protected files counted; the writable test removed; the cap of a fixed profile; only the first file named; the text without the limit; the gate call dropped; the division on the wrong side; `BYTES_PER_TOKEN` 5. A test with two oversize files and one that fits was added for the 'first file only' mutant.

## 4. Risks and what is not claimed

- More drafts get `edit_file`: every writable file above about 51 KB (large cap) or about 13 KB (a profile with an 8,192 cap). `edit_file` replaces one exact piece of text and fails when the text is not unique; the agent has used it in most pos-kafe issues without a problem (the drafts of issues 5, 6 and 7, the ones inspected, all added it; issues 1 to 4 were not checked for this spec). Not proven for every repository.
- `BYTES_PER_TOKEN` 4 may underestimate the tokens of code, and a `WriteFile` call carries the file inside JSON arguments (quotes and newlines escaped, more tokens): both support a margin. The 70 to 90 percent reasoning share was measured at the default effort; the coder now runs at effort low, so the share is probably smaller; 40 percent still holds as a margin.
- It does not make the agent navigate a 4,000-line file well; that needs `search_files` and the line ranges of `read_file`, which the agent already has when the draft adds them.
- It does not touch H45 (a later attempt does not inherit what the earlier read; the context hints already tell it to read ranges) or the input limit (raised to 250,000 on 2026-12-09).
- One incident (issue 8) is the evidence; the same gate has passed other drafts with a whole-file rewrite of a smaller file.

## 5. Open questions for Atha

Q1: also make `search_files` automatic for every code job (it is read-only and cost nothing), instead of leaving it to the draft? Proposed: yes, in a separate small change after this one; not required to fix issue 8. Q2: `REWRITE_FRACTION` 0.4 or stricter (always require `edit_file` for any file above 20 KB)? Proposed: 0.4.

## 6. Cost to build and to review

Build: about 10 lines and 6 tests. Review: Opus read-only on this spec (short), mutants once, `precheck`, the component tests of the drafter, one `verify_at`.
