# SPEC_PRD_LIMITS_36K (2026-12-06): wider PRD limits, a number to cut in every length refusal, and the PRD writer on DeepSeek V4.1 Flash

Atha (2026-12-06), after pilots/prd_writer_models_v0 (RESULT.md): "Ok naikan 36.000, per issue 5000 plus angka potong di penolakan", then "Penulis prd deepseek bro". He asked for no further Haiku-against-DeepSeek test. Strict lane (a model provider for repository files, the PRD writer's limits and refusals). Builds on SPEC_ISSUE_WRITER_FLASH (the role `issue_writer_flash` exists since #879) and SPEC_PRD_LIMITS_15.

## 1. Evidence

DeepSeek V4.1 Flash (effort low) wrote richer PRDs (issues of 2,000 to 4,000 characters with exact error strings, executable examples whose numbers Claude recomputed correctly) and was refused for LENGTH: "the issues together have N characters, more than 28000" (34,035, 28,593, 32,417) and "the issue with the clash list has N characters, more than 4000" (4,338 to 4,942). Each refusal made it rewrite the whole PRD (15,000 to 22,000 output tokens, 60 to 215 s a call): one job of three ended `submits_exhausted` after 23 minutes and $0.16; the two written took 9 and 12 minutes and $0.06 and $0.09. The refusal said what the limit is, not how far over the text was or where to cut.

## 2. The change

1. `codetask/prd_writer.py`: `TOTAL_MAX` 28000 -> **36000**. The prompt line "all issues together at most {TOTAL_MAX} characters" and the submit field description follow the constant; the size of one submit is about 18,000 to 20,000 output tokens at the measured two characters a token, which fits the 32,000 `max_output_tokens` with about 12,000 left for reasoning (the 2026-12-04 truncation had 19,805 reasoning tokens at 16,000 characters: the room for reasoning is the risk; section 5).
2. **Per issue 5000.** Today `item_max` is passed from `router/prd_job.py:448` as `ri._settings(cfg)["message_max"]` (the issue writer's human-message limit, 4000: a different thing). New config key `prd_writer.item_max: 5000` (required, an integer 1,000 to `MAX_ISSUE` = 8000, the bound of a contract's issue and a drafter's); `prd_job.py` passes `int(_settings(cfg)["item_max"])`; the `run_prd_writer` default stays 4000 for callers that pass nothing (tests); the examples sentence in the prompt ("the examples take up to 3000 of them") is unchanged; `router/prd.py:75` reads an issue file with `4000 * 4 + 64` bytes: it becomes `PRD_ITEM_READ = 8000 * 4 + 64` (the largest an issue may be, whatever the config), so the folder check never cuts a legal file.
3. **The number to cut.** Each length refusal says by how much and where:
   - one item: `item K: the issue with the clash list the harness adds has N characters, X more than item_max M: cut at least X characters (examples included)`;
   - the total: `the issues together have N characters, X more than T: cut at least X characters in all; the lengths now are item 1: a, item 2: b, ...; cut where an item is longest`. The list is only the numbers the harness measured (no issue text), at most `max_items` entries.
4. **The PRD writer moves to the role `issue_writer_flash`:** `prd_writer.role: issue_writer_flash`, `prd_writer.turn.max_input_tokens: 150000` (the role's model has no long-context price tier; Haiku's 40,000 no longer applies to this section; the worst case per call is $0.049 as in SPEC_ISSUE_WRITER_FLASH 3 and the turn cap stays $0.30). The role `issue_writer` (Haiku, effort low) now serves only `router/env_propose.py`. The PRD prompt is NOT given the issue writer's "never write that data exists" bullet: not tested on the PRD writer.
5. Data flow: the files of the repository the PRD writer reads go to Morph and DeepInfra (fp8, data_collection deny) for every registered repository, as for the issue writer since #879. AGENTS.md says so with Atha's words.

## 3. Rollback

Four lines together: `prd_writer.role: issue_writer`, `prd_writer.turn.max_input_tokens: 40000`, and optionally `item_max` 4000 and `TOTAL_MAX` 28000. The role line without the input limit is refused in preflight (Haiku above 40,000), as for the issue writer.

## 4. Not in this spec

No test of PRDs against code (Atha: not needed). No new bullet for the PRD prompt. The environment proposer stays on Haiku. No change to `max_items`, `QUEUE_MAX_ITEMS`, the code job limits, or the drafter's `MAX_ISSUE`.

## 5. Tests and mutants

Pins: `TOTAL_MAX == 36000`, `prd_writer.item_max == 5000` and `<= MAX_ISSUE`, `prd_writer.role == issue_writer_flash`, the input limit 150000, `env_propose.ROLE` still `issue_writer`, the PRD writer's real-config preflight; exactly TOTAL_MAX passes and one more is refused (the old test at 1066 follows the constant); an item of exactly `item_max` passes and one more is refused with the number `1` in "cut at least 1"; the total refusal carries the right cut number and per-item lengths and no issue text; the folder check reads a legal 8000-character issue; the PRD prompt names 36000; fixtures that fake the PRD role resolve `prd_writer.role` (not the literal `issue_writer`) with the guard of the earlier PR; every test that pinned Haiku for the PRD writer follows. Mutants: `TOTAL_MAX` back to 28000, off by one (`>=`), the item limit read from `message_max`, `item_max` in config not read, the read size back to 16064, the cut number wrong (the limit instead of the excess), the per-item list missing or holding text, `prd_writer.role` back, the input limit back to 40000, `env_propose.ROLE` moved, `item_max` above `MAX_ISSUE` accepted.

## 6. What stays unproven

n = 3 per arm in the pilot; whether the new limits make DeepSeek finish in 2 to 3 submits is measured after the merge on one real PRD (the POS prompt, a scratch config, about $0.1 to $0.2); whether the richer issues make better code is not measured and, by Atha, will not be tested here. The effort setting did not hold on the first long calls (19,481 to 27,431 reasoning tokens in single calls): a PRD may still be refused for `output_truncated`; then the rollback or a cap on reasoning is the next step.
