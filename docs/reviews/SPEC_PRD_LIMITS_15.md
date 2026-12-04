# SPEC_PRD_LIMITS_15 (rev 1, 2026-12-04)

Atha ("gass", 2026-12-04): let one PRD of the writer be as big as the POS prompt (full-stack web app, about 15 issues). Evidence (jobs j20261204_053600_9bdc, _053742_d4ff, _060919_0a4b, kept in jobs/): the writer wrote 16384 tokens twice with no submit (max_items 5, output 16384); after #847 (max_items 15, issue_writer output 32000) it submitted three times and every submit was refused, then the turn ended `context_limit`.

## What changes
1. `router/queue.py` `QUEUE_MAX_ITEMS` 8 -> 15 (the queue's count ceiling; `QUEUE_MAX_USD` 5.00 stays; APPLIED holds only what it spent, so 15 jobs of cap $1 fit under $5 as long as each start finds one cap left).
2. `router/cards.py` `ITEMS_MAX` 8 -> 15 (chat cards, plan and approve cards, examples-read item numbers). `QUEUE_ITEMS_MAX` 20 stays (>= 15).
3. `codetask/prd_writer.py` `TOTAL_MAX` 16000 -> 28000 (characters of all issues; the schema text and the refusal quote it); `VERSIONS["SubmitPRD"]` 2 -> 3 (the schema text changed).
4. ~~`prd_writer.turn.max_input_tokens` 40000 -> 60000~~ **WITHDRAWN (Opus review, verified):** `harness/llm.py check_long_context` bounds an OpenRouter Haiku call at 100,000 x 1.2 / 3 = 40,000 (a token may be one character); with 60,000 every `prd new` and `prd reply` is refused at load (`ConfigError`). The earlier argument (x1.07 under-count) was wrong. The limit stays 40,000. Consequence: about 3 or 4 submits of ~9k tokens fit in a turn; the prompt rules (5) and the larger TOTAL_MAX are what reduce refusals. A real fix of the cause (a refused submit stays in the conversation) would drop its body from the context: a separate change, not made here.
5. Prompt (`SYSTEM`): two rules. (a) a web app the repository builds and serves is not the viewer: never write /api/... in an issue (`router/prd.py` reads every /api/... as a viewer proxy path and refuses it); endpoints without /api, declared side `ledger`, via_proxy false. (b) stay inside the limits at the first submit; refused submits use up the room.

## Not changed
`max_items` 15 and `issue_writer.max_output_tokens` 32000 (#847); `item_max` 4000 per issue; `QUEUE_MAX_USD`; `code_max_usd`; every gate of `router/prd.py`; the writer's model.

## Risks named
- The prompt rule is a request to a model: not proven to work. The gate still refuses a wrong path; the rule only reduces refusals.
- A 15-item queue is serial and fragile (one failed issue stops the rest); that is the queue's design.
- Constants shared by two modules (`QUEUE_MAX_ITEMS`, `ITEMS_MAX`) must stay equal: a test says so.

## Tests
`tests/test_queue.py` (15 accepted, 16 refused, cards equal queue limit); `tests/test_prd_writer.py` (total limit read from `TOTAL_MAX`, prompt rules, input limit, SubmitPRD version); the two tests that hard-coded 8, 16000 and "5 issues" now read the constants and the config.

## Rev 1 (after the Opus review)
- Input limit stays 40000 (above). Test: `iw.settings` on the REAL config and role (the fake model of `cfg_for` skipped the guard, so the earlier test passed for the wrong reason).
- `docs/CHAT_CAPABILITIES.md` said "sampai 5 issue": now 15; sheet re-pinned (`SHEET_SHA256` 0a5465d75a5d); route baseline re-measured (see the PR).
- Tests added: config `max_items` <= `QUEUE_MAX_ITEMS` == `ITEMS_MAX`; `TOTAL_MAX` pinned at 28000; an item with `POST /auth/login` declared side `ledger`, via_proxy false, passes the folder check.
- Named, not changed: a submit's size outside the issue texts is not bounded in total (worst case above 32000 tokens; a realistic one 12-15k); a 15-item queue needs on average <= $0.286 per item under the $5 ceiling, and after the 24-hour auto-next window each chat step counts one $1 cap against the chat's $7 daily cap; the prompt rule uses side `ledger` for the app's own endpoints (the field text says "the ledger itself": the check is mechanical).
