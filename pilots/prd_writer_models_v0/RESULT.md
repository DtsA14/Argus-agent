# Result: the PRD writer, Haiku 5.5 against DeepSeek V4.1 Flash 1017 (effort low) (2026-12-06)

Plan and rule: PLAN.md (written before the results). 6 turns, Atha's POS prompt on the frozen scaffold, jobs in the scratchpad (not kept). Argus main after #879.

| Arm | Job | Result | Items | Seconds | USD | Steps / submits |
|---|---|---|---|---|---|---|
| Haiku | 1 | WRITTEN | 10 | 97 | 0.0140 | 4 / 2 |
| Haiku | 2 | WRITTEN | 11 | 104 | 0.0181 | 4 / 3 |
| Haiku | 3 | WRITTEN | 12 | 110 | 0.0151 | 3 / 2 |
| DeepSeek | 1 | WRITTEN | 9 | 544 | 0.0598 | 8 / 3 |
| DeepSeek | 2 | **WRITE_FAILED** (`submits_exhausted`, 6 of 6 submits rejected) | none | 1366 | 0.1589 | 16 / 6 |
| DeepSeek | 3 | WRITTEN | 10 | 717 | 0.0936 | 11 / 6 |

**Form (C).** The DeepSeek arm fails the pre-registered rule at once: it needs no harness failure in 3 of 3 jobs and one job ended WRITE_FAILED. It also needed 3 to 6 submits where Haiku needed 2 to 3 (the PRD gate rejected more of its drafts). The reasons (read afterwards, from the memo of the two jobs with the most submits): almost all are LENGTH limits, not content: "the issues together have N characters, more than 28000" (34,035, 28,593, 32,417 in the failed job; 31,971, 29,089, 28,817 in job 3) and "the issue with the clash list has N characters, more than 4000" (4,338 to 4,942); the rest: a touch naming a file that does not exist in the scaffold (`tests/test_smoke.py`, `src/pos_kafe/__init__.py`), an example with an empty `setup`, a newline in `run`, a missing `Tests:` paragraph. The prompt states both limits (prd_writer.py:307, 324); DeepSeek does not hold to them and a trim did not trim enough (28,593 then 32,417: it grew again).
**Cost and time (D).** DeepSeek took 9 to 23 minutes and $0.06 to $0.16 a turn, against Haiku's under 2 minutes and about $0.016: about 4 to 10 times the cost and 5 to 14 times the time. For the issue writer the difference was about 4 times and 4 times.
**Coverage (B, crude).** Counted by keywords in both languages over PRD.md and the issue files (11 feature groups): Haiku 10, 11, 10 of 11 (it missed "product CRUD" by words in two jobs; not read in detail); DeepSeek 11 and 11 of 11 (the two jobs that were written). Entry point (`python -m` or a server start), the `/` page, category delete and rename: present in all five written PRDs by keywords, except that the `/` page is named in only one of three Haiku PRDs. No PRD used `/api/` (the viewer-proxy trap): 0 of 5.
**Depth (read, not scored in the plan).** The DeepSeek issues are 2,000 to 4,000 characters each against Haiku's 800 to 1,600, with more rules, exact strings and examples (for instance the money format with negative values, a fixed JSON error shape, an access style per route). Haiku's PRD is correct in outline and thinner per issue. Whether the richer issues make the later code jobs better or worse was not measured here.
**Language.** Haiku wrote its PRD in English (the user wrote Indonesian); DeepSeek wrote Indonesian names and UI strings, closer to the wish.

## What this shows and does not show
- n = 3 per arm, one prompt, one conversation turn, Claude's crude scoring: only a large difference is visible. A and B did not separate the arms; cost, time and the one failure did.
- It does NOT show that DeepSeek's PRD is better in use: the code jobs from each PRD were not run.
- By the rule written before the results the DeepSeek arm is NOT a candidate. The prompt for the PRD writer was not given the bullet added to the issue writer's; the rejections in the failed job are the harness's length limits (see above), not a content problem.
- The decision to move the PRD writer, with its cost and time, is Atha's. Recommendation: do not move it now; a follow-up, if wanted, reads the rejection reasons of the failed job and tries once more with a prompt the gate does not reject.

## Where the cost and the time went (read from the ledger of the failed job, 16 calls)
- Every refused submit makes the model write the WHOLE PRD again: calls of 15,000 to 22,000 output tokens, 60 to 215 s each; 9 of the 16 calls wrote 10,000 or more tokens. That is the 23 minutes and $0.16; the input side stayed small (input grew from 4k to 94k tokens as refusals piled up).
- Reasoning: the effort setting did not hold on the first long calls (19,481, 27,431 and 22,215 reasoning tokens in single calls; later calls 126 to 2,000), so some first drafts spent most of their 32,000 output tokens thinking.
- Haiku's issues are about 1,000 characters each and never reach 28,000 or 4,000, so it finishes in 2 to 3 submits.
- The length limits are the harness's (`TOTAL_MAX` 28000, `item_max` 4000, set 2026-12-04 so that one submit fits the 32,000 output tokens); a richer writer meets them, a terse one does not.

## What would be tried next (not done; Atha decides)
1. Tell the model its measured length in a refusal and the exact number of characters to cut per item, so a trim lands the first time (a harness change, strict lane), or
2. Ask DeepSeek for terser issues in the PRD prompt (a prompt change, same lane), then repeat this pilot once.
Either costs one more pilot of about $0.4; the first is the more reliable. Neither is built.
