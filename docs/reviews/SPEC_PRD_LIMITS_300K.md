# SPEC_PRD_LIMITS_300K (2026-12-07): the PRD writer's turn limits for a PRD that needs the repository's screens

Atha (2026-12-07): "Ok gass bro" (after the report below and the question "Mau gue mulai dari batasnya dulu?"). Strict lane (a limit: money and tokens of a model turn). Config only, plus pins.

## 1. Evidence

Job j20261207_063008_7f47 (pos-kafe, eight needs, then Atha's reply "Tiap kebutuhan harus bisa dipakai dari layar"): w1 (backend only) WRITTEN, 400 s, $0.072, 8 issues. w2 (with screens) WRITE_FAILED, `stop_reason: context_limit`, 23 steps, 3 submits, 535 s, $0.109, 916,038 tokens used.
- The turn read pages.py (3,209 lines) and other files: estimated input grew from 26,818 to 69,715 over 20 steps (billed 15,734 to 40,135).
- Every submit stays in the conversation: output 30,197, 21,523, 20,769 tokens; the estimate went 108,782 -> 108,275 -> 141,534 -> **171,723 > max_input_tokens 150,000**: the call was refused before it was sent (`input_limit`, step 23). Billed input at the last call that ran: 86,329 of the model's 1,000,000 (the harness estimate is about 1.65 times the bill: heuristic count with the 1.5 margin of `router.overrides`).
- It also used 23 of `max_steps` 24 and 916k of `attempt_tokens` 1,200,000, so raising the input limit alone would move the wall to the next two numbers.
- Replying again does not help: the steps are checkpointed and the resumed turn meets the same wall.

## 2. The change (`config.yaml`, `prd_writer.turn`)

`{cap_usd: 0.30, attempt_tokens: 1200000, max_input_tokens: 150000, max_steps: 24, max_submits: 6}` -> `{cap_usd: 0.50, attempt_tokens: 2400000, max_input_tokens: 300000, max_steps: 36, max_submits: 6}`.
- `max_input_tokens` 300,000 estimated = about 180,000 billed, 18 percent of the model's window.
- The worst case of one call is 300,000 x $0.20/M + 64,000 x $0.60/M = **$0.098** (was $0.050), inside the turn cap $0.50 (the cap must not be below a few worst cases: a test pins worst < cap / 3).
- `prd_job` refuses to start a turn when less than the whole `cap_usd` is left in the job (`left + 1e-12 < cap`, prd_job.py:299): with `max_usd` 1.50 a job holds **three** turns at the cap, not five. Not changed here; a test pins `max_usd >= 3 * cap_usd`.
- The chat's 24-hour exposure is NOT unchanged (review item 2): a `prd_reply` on a job the 24-hour window does not hold counts the TURN cap (`chat_apply.py:464`, `chat_actions.py:1830`): $0.50 a reply against the $7.00 daily cap; a new PRD still counts the job cap (`prd_writer.max_usd` 1.50). The turn cap also shows in the `prd_job` screens and the card text ("turn cap $0.50").
- **One tap:** the page allows a one-tap start from the foreman only while `turn_cap_usd <= ONE_TAP_MAX_USD` (0.5, `chat_static/app.js:483`). $0.50 sits exactly on the line; any later raise makes a PRD start two taps. A test pins `cap_usd <=` the constant read from the page.
- **Untested upstream:** the largest input ever billed on this model is 86,329 (Morph); about 180,000 billed with a 64,000 output has never run on Morph or DeepInfra and the config records no context limits for them. If an upstream refuses, the 400 is not transient: the turn ends WRITE_FAILED and is booked once at worst case (at most $0.098). Accepted, no separate probe: the next real PRD is the probe.
- Worst-case time: a full 64,000-token reply at 136 tokens/s is about 470 s plus the prefill of a 180k context, which can reach `timeout_s` 480 (the output limit is unchanged, so the risk existed before; it is slightly worse with a longer context).
- Rollback: the five numbers together.

## 3. Not in this spec (next PRs, Atha's plan "1, 2, 3")

Pruning superseded submits out of the conversation (the root of the growth), a context heads-up to the model, a live progress line on the page. This change only moves the wall.

## 4. Tests

The two pins of the real PRD settings (`max_input_tokens` 300000, `attempt_usd <= 0.50`); a new test that pins the five numbers and their relations (attempt_tokens >= 4 x max_input_tokens; attempt_usd <= cap <= job cap; a call's worst case < cap/3; a job holds three turns; the preflight on the real config passes). Mutants: each of the five numbers back; the cap below three worst cases; the job cap below three turns.
