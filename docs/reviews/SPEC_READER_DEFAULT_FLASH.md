# SPEC_READER_DEFAULT_FLASH (2026-12-06): DeepSeek V4.1 Flash is the default project reader, with room to read

Atha (2026-12-06): "deepseek flash jadi pembaca default juga" (after the comparison below). Strict lane: it changes which provider receives the files of a copy and the money bound of a reading. PENDING H22 gets its evidence from this.

## 1. Evidence (one run each, scratch directory, the real repository pos-kafe at 56985797c446; not statistics)

| model | question | input limit | result | cost | what it found |
|---|---|---|---|---|---|
| Haiku 5.5 (the reader until now) | "what is missing for it to be a product, with the files" | 40,000 | REPORTED | $0.031 | 7 items, the audit of the code; no shift, no menu variants, no order type |
| Haiku 5.5 | "what does a real cafe need that is not here, ordered by what blocks daily use" | 40,000 | FAILED `context_limit` | $0.027 | (the wider question opens more files than 40,000 tokens hold) |
| Haiku 5.5 | the same | 50,000 and up | refused before any call: "billed at a higher rate above 100,000 input tokens ... set max_input_tokens to 40,000 or less" | $0 | the price tier and a heuristic token count cap Haiku at 40,000 |
| DeepSeek V4.1 Flash | the first question | 90,000 | REPORTED | $0.018 | 7 items, richer than Haiku's (an unused `low_stock_products`, cookie without `secure`, no login rate limit) and a priority line |
| DeepSeek V4.1 Flash | the wider question | 90,000 | REPORTED | $0.014 | 10 items: shifts and cash close, menu variants, order type and table number, stock in and count, shop identity, backup; the claims spot-checked in the code were true (`low_stock_products` has no caller, stock falls only at checkout, a cashier sees only today, no "meja" or "pelanggan" in `src/`) |
| DeepSeek V4 Pro | the wider question | 90,000 | REPORTED | $0.069 | 7 items, no variants or tables, empty `unknown`: a bigger model was not more creative here and cost five times as much |

What it says: the main limit was the harness (the question's wording and the input limit tied to Haiku's price tier), not the model's size. The files of the evidence are in the session's scratchpad, not in the repository.

## 2. The change

1. `config.yaml` `roles.project_reader.model` becomes `openrouter:deepseek/deepseek-v4.1-flash-1017` (it no longer equals `roles.issue_writer.model`, which stays Haiku 5.5). `max_output_tokens` (16384) and `timeout_s` (180) stay. `attempt_tokens` goes from 1,200,000 to 2,000,000 (a full-context call is about 106,000 tokens: at 1,200,000 the token ceiling would bind before the dollar cap). The model is already priced (`prices`), has its upstream pin (`gateway_models`: `[morph/fp8, deepinfra/fp8]`) and is the model the drafter and the foreman use through the same gateway.
2. `project_research.turn.max_input_tokens` becomes 90,000 (it was 40,000, Haiku's price-tier limit). The cap of a reading ($0.30 job, $0.30 turn) and `attempt_tokens` (1,200,000) and `max_steps` (20) stay: the money bound is the cap, not the input limit.
3. The card of the project question names the provider from the config (`ppr._provider`): it now reads "OpenRouter -> Morph/fp8, Deepinfra/fp8" instead of "OpenRouter -> Anthropic". This is the one visible change for the person: the FILES of the secret-screened copy now go to those hosts, as the drafter's files already do. A one-tap start (a clean card) does not show the card: this spec says so, and the AGENTS.md line about the project question is amended with the model change dated 2026-12-06 and Atha's word.
4. The foreman's instruction for `read` (the question it writes): when the user asks what a project lacks or needs, the question asks what a real user of that kind needs and does not find in these files, names the related files or says no file exists, and asks for an order by what blocks daily use. `route_eval` is measured once more (the reading routes are unaffected; the instruction text is what changed).
5. The reader's own system prompt and the quote gate do not change. A finding is still verified; the `answer` text is still not (H23).

## 3. What stays and what this does not claim

Haiku stays the model of the issue writer and the PRD writer. This does not say DeepSeek Flash is a better reader in general: one repository, one run each. It says the old default could not do the wider reading at all, and that the cheaper model did it for $0.014. The comparison to be re-run is written below, not assumed.

## 4. Measurement after the change (recorded in pilots/ and PENDING)

With the real config (no temporary file): `argus pread new` of three questions on pos-kafe (the product question, a factual one: where the tax is computed, a priority question) and two on another registered repository (ledger-cli: where the monthly report is built; what a user of a ledger CLI would miss). Record: state, cost, files read, findings, `dropped`, `unknown`, and whether the factual answers match the code (checked by hand). A reading that FAILS (`reservation_exhausted`, `output_truncated`, a tool-call failure) or is BLOCKED, or an answer that is wrong on a factual question, is a reason to roll back. One of the readings is started FROM THE CHAT (the writer's key and the gateway pin are then the ones the service uses, not a terminal run's).

## 5. Risks

DeepSeek's tool calling through the gateway failing mid-run (a FAILED reading costs what it spent, up to the cap); the upstream hosts (DeepInfra, Morph) being slower or unavailable (the call timeout is 180 s, one attempt: a failure is a new job); a bigger input limit letting one reading spend more before it stops (bounded by the $0.30 cap and by `attempt_tokens`, raised to 2,000,000 so the dollars bind first: a run that runs out of budget is refused its next call, ends FAILED with `reservation_exhausted` and NO report, and has spent what it spent, never more than the cap; at 90,000 tokens a full call reserves about $0.028, so about 11 full-context calls fit in $0.30, and the realistic runs measured cost $0.014 to $0.07). The data flow: files go to DeepInfra and Morph (fp8 hosting of DeepSeek) instead of Anthropic, as for the drafter.

## 6. Tests

`test_project_research.py`: the config block and role (the model is DeepSeek Flash, is priced and gateway-pinned, differs from the issue writer's, `max_input_tokens` is 90,000 and the preflight of the real config passes; the old pin `role["model"] == issue_writer model` is replaced); `ppr._provider` for the new model; `test_chat_project_research.py`: the card's `model` and provider; the foreman's instruction pin; `route_eval` measured. Mutants: the model line, the input limit, the provider text, the instruction sentence. Rollback is TWO config lines together: the model back to `openrouter:anthropic/claude-haiku-5.5` AND `max_input_tokens` back to 40,000 (Haiku above 40,000 is refused in preflight, so a half rollback stops every reading; a test pins that). `verification/project_research_mutants.py` has its config patterns rewritten.

## Rev 1 (2026-12-06, after the Opus review: GO WITH CHANGES, nine edits)

The review confirmed: 90,000 is allowed by the real config for this model (it has no `long_context_above` price tier; the router's input margin is 1.5; `code_task.max_input_tokens_by_model` does not apply to the reader), the gateway refuses only free models (a paid one is pinned to Morph and DeepInfra with `data_collection: deny`), and the earlier choice of Haiku had no recorded privacy reason ("the issue writer's model at first; a cheaper model later is a strict config change"), so no recorded decision is reversed. Changes taken: `attempt_tokens` 2,000,000; the budget-exhausted end is FAILED (not BLOCKED); rollback is two lines; the mutants file is rewritten; the instruction wording is the reviewer's ("which needs a real user of that kind of product has (name the kind) ... which they do not (name the search that found nothing) ... ordered by what blocks daily use ... mark each need as the reader's suggestion, not something the files state") because absence cannot be quoted and the reader's own prompt says what the code does not settle is not stated as a fact; tests for the real preflight, Haiku refused at 90,000, the gateway pin and `data_collection: deny`; AGENTS.md covers argus-agent's files going to Morph and DeepInfra with Atha's words; one reading is started from the chat in the measurement; the comments in config.yaml are amended.

## Result (2026-12-06, after the merge and the restart; the real config, no temporary file)

Six readings with `roles.project_reader` = DeepSeek V4.1 Flash and `max_input_tokens` 90,000: five from the terminal (`argus pread new`, jobs in a scratch directory) and one STARTED FROM THE CHAT (`POST /api/prepare` and `/api/confirm` on the running service, so the writer's key and the gateway pin were the service's own; job `j20261206_141434_7680`, `via ui`, card: 27 files, 0 left out, "OpenRouter -> Morph/fp8, Deepinfra/fp8", caps $0.30).

| reading | question | state | USD | files read | findings kept / dropped |
|---|---|---|---|---|---|
| pos-kafe (chat) | what a small cafe needs that is missing, ordered, marked as suggestions | REPORT_READY | 0.0246 | 10 | 8 / 0 |
| pos-kafe | the same, from the terminal | REPORT_READY | 0.0315 | 9 | 9 / 0 |
| pos-kafe | where the tax is computed, formula, can it be changed | REPORT_READY | 0.0080 | 7 | 12 / 0 |
| pos-kafe | the three worst blockers for daily use | REPORT_READY | 0.0239 | 12 | 6 / 0 |
| ledger-cli | where the monthly report is built and what it computes | REPORT_READY | 0.0106 | 6 | 10 / 0 |
| ledger-cli | what a user of a command-line ledger would miss | REPORT_READY | 0.0186 | 11 | 9 / 0 |

No FAILED, no BLOCKED, no dropped finding, $0.008 to $0.032 each ($0.118 in all). The two factual answers were checked by hand against the code and were right: the tax (`money.py` line 3 `TAX_PERCENT = 11`, lines 53-55, `sales.py` 197-202, the page's `PPN_PERSEN` at `pages.py` 1134, the default `tax_enabled` false in `web.py`; "can be switched off per transaction, the rate cannot be changed from the app") and the ledger-cli monthly report (`report.py` `build_report` 41-77, the `month_key = ...isoformat()[:7]` at line 56, `summarize` in `summary.py`, `category_expenses`, `filter_month`; and an `unknown` that the README does not document `--month`). The two needs readings (chat and terminal) each gave seven items, every need marked "saran pembaca" (8 marks each), and listed the same kinds of gaps (void or refund, restock and stock count, profit report and export, users and password, data and session loss, thermal printer). They were less rich in cafe-specific items than the single Flash run before the change (ten items with shifts, menu variants and table numbers): the question and the instruction shape the answer, and one run each does not make a distribution.

Rollback not needed. Not measured: a reading of argus-agent through one tap, a very large repository (the 90,000 limit and the $0.30 cap are untested at their edge), more than one run per question.
