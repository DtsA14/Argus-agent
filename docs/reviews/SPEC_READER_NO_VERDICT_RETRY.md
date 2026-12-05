# SPEC: one automatic retry when a patch reader gives no verdict (Rev 1, 2026-12-05)

## 1. Problem (measured, POS pilot)
`argus patch-read-run` (router/patch_read_run.py `_run`) asks Hy4 Flash, then DeepSeek V4.1 Flash 1017. When one reply is cut at the output limit (`is_truncated`) or is not the asked JSON (`pt.parse` returns None), the loop writes an "unusable" entry and `break`s: the run ends with "final: one" (or "none"), and a person (Claude) has to start the whole run again by hand.
Evidence: j20261205_035339_26fb: the first DeepSeek reading spent 26,872 of 26,872 output tokens on reasoning and gave no verdict; a second `patch-read-run` was needed (the first reader's ok stayed on record, so only DeepSeek was asked again, 23,686 tokens, ok). Also j20261204_* readings of 20,000-33,000 reasoning tokens. A repeat of the same reader on the same patch gave a verdict every time in the POS replays (7 repeat readings of 145407 at the default effort and at low: all usable).
Decision (Atha, 2026-12-05): do not change the reasoning effort (SPEC_READER_EFFORT withdrawn: a real defect was missed 1 of 4 at `low`, 0 of 5 at the default); fix this failure only.

## 2. Change
In `_run`, per reader, replace the single call with at most TWO attempts:
1. Attempt 1 as today (cap check, reservation, `caller.call`).
2. If the outcome is exactly one of: reply truncated (`is_truncated`), or reply not the asked JSON (`pt.parse` is None): append `{"reader", "usable": False, "why": <as today>, "retried": True}` to `summary["readings"]`, and make attempt 2 with the same messages and the same reader.
3. Before attempt 2 the same two checks as before attempt 1 run again (`usd_complete`; `billed + worst <= cap_usd`); if the cap does not fit: `summary["stopped"] = "cost cap: ..."` as today and the run ends (the failed attempt stays in `readings`).
4. Attempt 2's outcome is final for that reader: truncated or not JSON again -> the same unusable entry WITHOUT `retried`, then `break` (as today); a verdict -> recorded exactly as today (`pr.record`, `second=(n==1)`), `usable: True`.
5. NOT retried: `LLMCallFailed` / `ReservationExhausted` (a provider refusal, 402, timeout: a repeat may cost money for nothing and the cause is not "no verdict"); `rj.Refused` from `pr.record` (the job changed); a valid verdict of any kind (ok, concerns, nit are never asked again).
6. The ledger gets both calls as usual (the caller writes them); the second call's meta has `"step": 1` (the first `"step": 0`) so the two are distinguishable.
Nothing else changes: the template, instruction, models, caps (`cap_usd` stays the TOTAL for the job's readings, retries included), the output limit, the "first concerns does not stop the second" rule, `resume`, `patch_trial.py` (the trial must keep measuring single attempts), and the card/status text.

## 3. What it must NOT do
- It must not ask a reader again after a usable verdict, and must not retry more than once per reader per run.
- It must not exceed `cap_usd` (the retry is refused by the same check, not by a new one).
- It must not hide the failure: the unusable first attempt stays visible in `summary["readings"]` (with `retried: True`) and its cost is in `billed_usd`.
- It must not retry `LLMCallFailed`.

## 4. Tests (scripted models; `CallableChatModel` already counts calls)
- `test_patch_read_run.py`: update `test_an_unusable_first_reading_ends_the_run_and_the_second_is_not_asked` (a model that is ALWAYS cut: two calls to the first reader, the second reader still not asked, final none) and the parametrized not-JSON test (two calls, nothing written).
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
- A retry costs up to one extra reading per reader (about $0.01-0.02); the cap bounds it.
- It does not help a reply that is a wrong verdict (a missed defect): that is another problem (PENDING H9).
- A reader that always reasons past the limit still ends with no verdict after two tries; the run then stops as it does today.
