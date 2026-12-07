# SPEC_AGENT_STEPS_60 (2026-12-07): the agent's step and token limits for an issue that spans data, routes and screens

Atha (2026-12-07): "60 cukup ga bro?" then "Ok lanjut". Strict lane (limits of a code agent). Config only (`router.overrides`), plus two pins.

## 1. Evidence (job j20261207_090538_ffe1, item 1 of queue q20261207T083002Z-18ee, pos-kafe)

Both attempts ended `attempt_end reason: max_steps, steps: 30`; `FAILED_ACCEPTANCE: stagnant`. $0.041 for both: the agent was step-limited, not money-limited.
- Attempt 0: 41 tool calls in 30 steps: 18 reads, 14 searches, 1 list, **8 edits, the first at call 34**; 762,278 tokens. Attempt 1 started from an empty context (first call 4,574 input tokens) and read it all again: 24 reads, 15 searches, **3 edits, the first at call 42 of 44**; 677,939 tokens.
- Done at the stop: 10 of the 12 new tests pass, 11 of about 14 edits (data, routes, cashier screen inputs, receipt rows, the checkout payload); missing the history table column, the receipt script that fills the rows, and `SUMMARY.json` (never reached). 7 of 12 gate criteria pass; `regression` fails on `tests/test_db.py::EXPECTED_TABLES`, a test a human must loosen (protected path), not an agent matter.
- Same failure as the pos-kafe pilot of 2026-12-04 ("one oversized issue ran out of 30 agent steps twice").

## 2. The change (`config.yaml` `router.overrides`)

1. `code_task.max_steps` 30 -> **60**: a clean single attempt needs about 34 read calls + 14 edits + a few validations + the summary, about 39 steps (41 calls took 30 steps: 1.37 calls a step); 60 leaves about 35 percent, tight for the larger issues (5 files, 3 paths).
2. `code_task.profiles.large_usd.attempt_tokens` 1,200,000 -> **2,500,000**: 762k tokens in 30 steps and the sum grows with the context, so 1.2M would end the attempt at about step 38, before 60. It stays under `budget.max_tokens` 3,000,000 (the clamp; a pin keeps `attempt_tokens <= budget.max_tokens`).
3. Not changed: `attempt_usd` 0.45 and `agent_max_usd` 0.75 (the bound that stays: 762k tokens cost $0.017 at the cached rate; 2.5M about $0.05 to $0.10), `max_input_tokens` 150,000 estimated (72k at step 30; about 95k at step 40), `max_iterations` 3, `stagnation_rounds` 2.
4. Time: 30 steps took 180 to 230 s, so an attempt of 60 can take 6 to 8 minutes and an 8-issue queue about an hour.

## 3. Not in this spec (recorded in PENDING_PRIORITAS H42 to H48)

The second attempt starting empty and re-reading (H45), stagnation judged by criterion id and not by progress (H43), the loosening of protected tests before `queue go` (H42).

## 4. Tests and rollback

Pins: `tests/test_input_margin.py` (`attempt_tokens == 2_500_000 <= budget.max_tokens`), `tests/test_read_ranges.py` (`code_task.max_steps == 60`). Rollback: the two numbers together.
