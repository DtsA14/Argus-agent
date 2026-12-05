# SPEC: one automatic retry when a patch reader gives no verdict (Rev 2, 2026-12-05, after the Opus read-only review: GO WITH CHANGES, blockers 1-3 taken)

## 1. Problem (measured, POS pilot)
`argus patch-read-run` (router/patch_read_run.py `_run`) asks Hy4 Flash, then DeepSeek V4.1 Flash 1017. When one reply is cut at the output limit (`is_truncated`) or is not the asked JSON (`pt.parse` returns None), the loop writes an "unusable" entry and `break`s: the run ends with "final: one" (or "none"), and a person (Claude) has to start the whole run again by hand.
Evidence: j20261205_035339_26fb: the first DeepSeek reading spent 26,872 of 26,872 output tokens on reasoning and gave no verdict; a second `patch-read-run` was needed (the first reader's ok stayed on record, so only DeepSeek was asked again, 23,686 tokens, ok). Also j20261204_* readings of 20,000-33,000 reasoning tokens. A repeat of the same reader on the same patch gave a verdict every time in the POS replays (7 repeat readings of 145407 at the default effort and at low: all usable).
Decision (Atha, 2026-12-05): do not change the reasoning effort (SPEC_READER_EFFORT withdrawn: a real defect was missed 1 of 4 at `low`, 0 of 5 at the default); fix this failure only.

## 2. Change
In `_run`, per reader, replace the single call with at most TWO attempts:
1. Attempt 1 as today (cap check, reservation, `caller.call`).
2. If the outcome is exactly one of: reply truncated (`is_truncated`), or reply not the asked JSON (`pt.parse` is None): append `{"reader", "usable": False, "why": <as today>, "retried": True}` to `summary["readings"]`, and make attempt 2 with the same messages and the same reader.
3. EACH call has its own ledger read, `usd_complete` check, cap check (`billed + worst <= cap_usd`; `worst` is per call, so nothing is counted twice) and its OWN `tr.reservation(...)` (blocker 1: one reservation is spent by one call; reusing it would shrink the output cap and cut the retry). If the cap does not fit: `summary["stopped"] = "cost cap: ..."` as today and the run ends; the stop ends the OUTER reader loop too (the second reader is not asked), and the failed attempt stays in `readings`. Implemented as an inner `for step in (0, 1)` loop with a `stop` flag.
4. Attempt 2's outcome is final for that reader: truncated or not JSON again -> the same unusable entry WITHOUT `retried`, then `break` (as today); a verdict -> recorded exactly as today (`pr.record`, `second=(n==1)`), `usable: True`.
5. NOT retried: `LLMCallFailed` / `ReservationExhausted` (a provider refusal, 402, timeout: a repeat may cost money for nothing and the cause is not "no verdict"); `rj.Refused` from `pr.record` (the job changed); a valid verdict of any kind (ok, concerns, nit are never asked again).
6. The ledger gets both calls as usual (the caller writes them); the second call's meta has `"step": 1` (the first `"step": 0`) so the two are distinguishable (`step` is an allowed meta key; call ids are random and `reconcile_ledger` groups by call id, so the second call cannot be taken for a copy of the first; the word `attempt` already means the transient retries inside ONE call).
One more file changes (blocker 2): `router/chat_progress.py` `readers()` counted `llm_call_started`/`llm_call` events, so after a retry of reader 1 the chat said "Reader 2 of 2" and then "Both readers have read the patch" while reader 2 was still reading. It now counts readers by `model` (falling back to counting events when an event has no model) and says "Both readers have read the patch" only when two models have a finished call AND no call is in flight (started > finished). Test in `tests/test_chat_progress.py`.
Nothing else changes: the template, instruction, models, caps (`cap_usd` stays the TOTAL for the job's readings, retries included), the output limit, the "first concerns does not stop the second" rule, `resume`, `patch_trial.py` (the trial must keep measuring single attempts), and the card/status text.

## 3. What it must NOT do
- It must not ask a reader again after a usable verdict, and must not retry more than once per reader per run.
- It must not exceed `cap_usd` (the retry is refused by the same check, not by a new one).
- It must not hide the failure: the unusable first attempt stays visible in `summary["readings"]` (with `retried: True`) and its cost is in `billed_usd`.
- It must not retry `LLMCallFailed`.

## 4. Tests (scripted models; `CallableChatModel` already counts calls)
- Existing tests: none breaks (checked by the review: no test counts calls on a reader that is retried), which also means only the NEW tests catch "no retry".
- `test_patch_read_run.py`: new tests below; an ALWAYS-cut model gets exactly two calls and the second reader is not asked.
- New: first reply cut, second reply ok -> `readings[0]` is `{usable False, retried True}`, `readings[1]` usable, the patch gets the reading, exactly 2 calls to that reader and the other reader asked once.
- New: first reply not JSON, retry ok -> same.
- New: first usable verdict -> exactly 1 call (never re-asked); a `concerns` is not re-asked either.
- New: the second reader is cut then ok: the first reader's reading stands and the final is read normally.
- New: retry refused by the cap (cap just fits one call): stopped = cost cap, 1 call, unusable entry kept, `billed_usd` equals the first call.
- New: `LLMCallFailed` on attempt 1 -> no second attempt (1 call).
- New: both calls appear in the ledger with `step` 0 and 1.
- `test_a_failed_second_call_leaves_the_first_reading...` (second reader not-JSON) now sees 2 calls to the second reader; adjust the counts, keep its meaning.

## 5. Real-model check (a fake model hid a refused limit in the POS pilot)
Not a retry of a real no-verdict (cannot be forced reliably). Instead: (a) three real readings through the changed `patch-read-run` on stored patches (copies in a scratch jobs dir) must behave exactly as before when every reply is a verdict: 2 calls each, same verdicts class; (b) one real run with `--max-output 600` on a stored patch (so reasoning cuts every reply) must show 2 attempts per reader in the ledger, `retried: True` on the first entry of the first reader, stop after the second cut, cost within the cap. Cost about $0.03.

## 6. Known limits
- A retry can double the time of a reader (code_judge `timeout_s` 480 per call): the chat's "a few minutes" may become ten.
- If the job changes during the retry, `pr.record` refuses and nothing is written, but the money is spent (as today for the first call).
- A retry costs up to one extra reading per reader (about $0.01-0.02); the cap bounds it.
- It does not help a reply that is a wrong verdict (a missed defect): that is another problem (PENDING H9).
- A reader that always reasons past the limit still ends with no verdict after two tries; the run then stops as it does today.

## 7. Result (2026-12-05)
- Opus spec review: GO WITH CHANGES (3 blockers, all taken in Rev 2). Mutants (`verification/reader_retry_mutants.py`): 15 of 16 killed in the full run; the 16th ("reuse the reservation") survived because the test spent only 99,000 of the 103,000-token reservation; the test now spends it all and the mutant is killed (checked by hand, not a second full run). One of the original mutants ("three attempts") was equivalent and was replaced by a two-edit mutant.
- `precheck.sh`: 129 passed. `verify_at` b38390f: last RESULT line PASS, 9728 passed, 1 skipped (py_mini_racer, unrelated), sandbox skipped 0.
- Real models: (a) a stored patch, normal run: 1 call per reader at step 0, ok/ok, $0.0072. (b) `--max-output 600 --first ds1017 --second hy4flash` on j20261204_145407_9bd3: DeepSeek cut at step 0 and step 1 (`stop: length`), first entry `retried: true`, the run stopped after the second cut, Hy4 not asked, final none, $0.0010.
- Not shown with a real model: a real retry that SUCCEEDS (a real no-verdict cannot be forced reliably; the unit tests with the real LLMCaller and a fresh reservation cover it).
