# SPEC_PRD_LIMITS_15 (rev 0, 2026-12-04)

Atha ("gass", 2026-12-04): let one PRD of the writer be as big as the POS prompt (full-stack web app, about 15 issues). Evidence (jobs j20261204_053600_9bdc, _053742_d4ff, _060919_0a4b, kept in jobs/): the writer wrote 16384 tokens twice with no submit (max_items 5, output 16384); after #847 (max_items 15, issue_writer output 32000) it submitted three times and every submit was refused, then the turn ended `context_limit`.

## What changes
1. `router/queue.py` `QUEUE_MAX_ITEMS` 8 -> 15 (the queue's count ceiling; `QUEUE_MAX_USD` 5.00 stays; APPLIED holds only what it spent, so 15 jobs of cap $1 fit under $5 as long as each start finds one cap left).
2. `router/cards.py` `ITEMS_MAX` 8 -> 15 (chat cards, plan and approve cards, examples-read item numbers). `QUEUE_ITEMS_MAX` 20 stays (>= 15).
3. `codetask/prd_writer.py` `TOTAL_MAX` 16000 -> 28000 (characters of all issues; the schema text and the refusal quote it); `VERSIONS["SubmitPRD"]` 2 -> 3 (the schema text changed).
4. `config.yaml` `prd_writer.turn.max_input_tokens` 40000 -> 60000. Observed inputs 5.5k..33.4k; each refused submit adds about 12k. Real input of the 11th call would be about 45k. The 100,000-token price step of Haiku stays out of reach (60,000 x 1.07 under-count = about 64,000).
5. Prompt (`SYSTEM`): two rules. (a) a web app the repository builds and serves is not the viewer: never write /api/... in an issue (`router/prd.py` reads every /api/... as a viewer proxy path and refuses it); endpoints without /api, declared side `ledger`, via_proxy false. (b) stay inside the limits at the first submit; refused submits use up the room.

## Not changed
`max_items` 15 and `issue_writer.max_output_tokens` 32000 (#847); `item_max` 4000 per issue; `QUEUE_MAX_USD`; `code_max_usd`; every gate of `router/prd.py`; the writer's model.

## Risks named
- The prompt rule is a request to a model: not proven to work. The gate still refuses a wrong path; the rule only reduces refusals.
- A 15-item queue is serial and fragile (one failed issue stops the rest); that is the queue's design.
- Constants shared by two modules (`QUEUE_MAX_ITEMS`, `ITEMS_MAX`) must stay equal: a test says so.

## Tests
`tests/test_queue.py` (15 accepted, 16 refused, cards equal queue limit); `tests/test_prd_writer.py` (total limit read from `TOTAL_MAX`, prompt rules, input limit, SubmitPRD version); the two tests that hard-coded 8, 16000 and "5 issues" now read the constants and the config.
