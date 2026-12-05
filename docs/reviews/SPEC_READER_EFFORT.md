# SPEC: reasoning effort `low` for the two patch readers (Rev 2, 2026-12-05, after the Opus read-only review: GO WITH CHANGES, blockers B1-B4 taken)

**STATUS: WITHDRAWN 2026-12-05 by section 6b's own rule (section 8 below). Nothing was merged; `READER_EFFORT` was never added.**

## 1. Problem (measured)
The patch readers (`argus patch-read-run`: Hy4 Flash, then DeepSeek V4.1 Flash 1017, role `code_judge`) run with NO reasoning limit: `patch_read_run._run` calls `pt._prepare(cfg, name, cap, max_output, None)`; `run` defaults `max_output` to 100000 (`_run` only checks it).
Evidence (POS pilot, 2026-12-04/05, job events and ledgers):
- j20261204_145407_9bd3: one DeepSeek reading spent 33,015 of its 33,043 output tokens on reasoning.
- j20261205_035339_26fb: a first reading spent 26,872 of 26,872 output tokens on reasoning and gave no verdict (a second run was needed: "final: one").
- 20,000-33,000 reasoning tokens per DeepSeek reading on large patches; no call longer than 271 s (so not a slow provider).
The patch trial (`argus patch-trial`) already supports `--effort`; the readers do not use it.

## 2. Measurement of the change (done before this spec)
`argus patch-trial --effort low --max-output 32000`, both models, runs 1 and 2, 31 cases (17 defect, 14 good), trial dir kept at the session scratchpad:
- score conditions (a), (b), (c), (d), (f) pass: defects caught 36 of 36 readings per model, good cases flagged 0 of 28, 0 unusable of 128 attempts.
- condition (e) fails only because `pair_score` requires `effort == "default"` (see 4): the readings are `low`.
- reasoning tokens: Hy4 avg 576 (max 4,721), DeepSeek avg 160 (max 1,495); cost $0.0153 + $0.0141 for 128 readings.
Limit of this evidence: the 31 cases are small; the 20k+ reasoning happened on large real patches. Section 6 replays real stored patches after the build.

## 3. Change
One constant in `router/patch_read.py`: `READER_EFFORT = "low"` (code, not config: it is part of what the tested record is bound to, like the template hash).
1. `router/patch_read_run.py` `_run`: `pt._prepare(cfg, name, cap_usd, max_output, pr.READER_EFFORT)`.
2. `router/patch_trial.py`: `pair_score` condition (e) compares `effort` with `READER_EFFORT` instead of the literal `"default"`; `write_tests` default `effort=READER_EFFORT` (and a `--effort` option on `write-tests`, default READER_EFFORT); inside `patch_trial.run`, `effort = effort or READER_EFFORT` as its first line (B1: `scripts/argus.py:543` always passes `effort=o.effort`, which is None without `--effort`, so a new signature default would never apply); an explicit `--effort` still wins and is recorded (line 318 records the effective effort, never the literal "default"). `write-tests` gets NO `--effort` option (B3): it always records READER_EFFORT, because `pair_score` already requires every reading to be at READER_EFFORT; an option could make the record say something other than what was read.
3. `router/approve_code.py` `_same_pair`: `patch.get("effort") == pr.READER_EFFORT` instead of `== "default"`.
4. `verification/reader_tests.json`: the `athena` patch record is rewritten from the measured trial (`write-tests --hash <key sha> --repo athena`). Until then (and for every other repo, which has no record) the patch reader shows as untested, exactly as for a changed template hash. No other repo has a record today.
5. `docs/CHAT_CAPABILITIES.md`/card text: only if it states "effort default" (grep shows none expected).
Nothing else changes: the template, the instruction, the key, the pair of models, the caps, the output limit (100000) and the second-reader rule stay.

## 4. What the change must NOT do
- It must not let an old RECORD (`effort: "default"`) count as tested for the new setting, nor a `low` record for a different `READER_EFFORT` later (changing the constant invalidates the record).
- Accepted gap (B2): a READING stores `template_sha256` but not its effort. After the new record is written, an old reading made at `default` on a still-open job shows "patch reader tested". The reverse is safe (a `low` reading under the old record shows untested). Accepted because the reading itself is unchanged as a note and the label is advisory; checked before the PR: no REVIEW_READY job holds a reading made at default whose patch is still unapplied (count reported in the PR).
- It must not change the reader template or instruction (their hashes stay).
- It must not apply to the domain readers or any other role (`code_judge` role params are set only inside `_prepare` on a copy of the config).

## 5. Tests
- `tests/test_patch_trial.py`: update the literal `"default"` expectations (lines 153, 268) to `READER_EFFORT`; keep the field parametrization (an `effort` other than READER_EFFORT fails the pair); add: a record with `effort: "default"` is NOT `_same_pair`; a record with `READER_EFFORT` is.
- `tests/test_patch_read_run.py` (new test): the call config handed to the model has `extra_body.reasoning.effort == READER_EFFORT` for BOTH readers (scripted model records its cfg), AND `gateway.request_params(cfg_n, ref, params)` carries both `reasoning` and the provider pin into `extra_body` (the real registry/gateway path, not only the scripted model); the role config of the real `config.yaml` is not mutated.
- `tests/test_patch_trial.py`: `run(..., effort=None)` records and sends READER_EFFORT; `write_tests` records READER_EFFORT; the parametrized bad-effort values include `"default"`.
- `tests/test_approve_code.py`: `_tested` true with a record at READER_EFFORT, false at "default".
- A test that `READER_EFFORT` is one of low/medium/high (the options `_prepare` accepts).

## 6. Real-model checks (not a fake model; the POS pilot's lesson: a fake model hid a refused limit)
a. The 128-reading trial of section 2, re-scored by the changed `pair_score` (must pass all six conditions) and then `write-tests` for `athena`. Also a trial run WITHOUT `--effort` must record `low` (B1).
b. Replay of three stored real patches through the real pair with the new setting (`patch-read-run` on copies, cap $0.10): j20261204_145407_9bd3 (33,015 reasoning tokens before), j20261205_035339_26fb (26,872 before), j20261204_150706_350a. Report: reasoning tokens per reading, usable or not, verdicts vs the stored ones. Method (smoke check, one reading each, no repeat): copy the job directory to a scratch `--jobs-dir`, delete its `patch_read_*.json` and ledger readings, set the state to REVIEW_READY, keep the target repo commit available, run `patch-read-run` with cap $0.10. Pass: every reading usable; no DeepSeek reading above 8,000 reasoning tokens; Hy4 reasoning reported before and after (its stored default readings were already 3,724-6,286 tokens, so the 8,000 bound proves nothing for Hy4 and is not claimed to). Verdict rule (B4): 9bd3 had a blocker from both readers; if it loses it, Claude reads the original concern and labels it real or false; real and missed = the check FAILS and the PR is withdrawn. Other verdict differences are listed, not hidden.

## 7. Risks and known limits
- Lower reasoning could lower sensitivity on large real patches; the 31-case trial shows no loss on its defects but is small (Claude-written cases, one defect each). Section 6b is the only evidence on real patches and it has no ground truth.
- Existing readings made at `default` stay valid as notes; only the "tested" label changes.
- If section 6b fails the bound, `READER_EFFORT` stays "default" and the PR is withdrawn.

## 8. Result of the real-model checks (why this was withdrawn)
Built and tested (262 related tests passed; the 31-case trial at `low` passed all six conditions of `pair_score`; the `athena` record was rewritten and then reverted). Then section 6b on real stored patches, copies in a scratch jobs dir, cost about $0.2 in total.
- Reasoning fell a lot for DeepSeek: 33,015 -> 6,084 (j20261204_145407_9bd3), 26,872 -> 2,522 (j20261205_035339_26fb), 27,176 -> 1,331 (j20261204_150706_350a); latency 271 s -> 52 s, 159 -> 20, 206 -> 7. Hy4 barely changed (5,489 -> 4,935; 3,724 -> 3,550; 6,286 -> 3,660).
- 035339 and 150706: ok/ok before and after.
- 145407 has a REAL defect (the 900px media query stacks the cashier panes on tablets; it was fixed in a retry of the POS pilot). Pair result at `low`, four readings: concerns, concerns, concerns, **ok/ok** (defect missed once, both readers). Pair result at the default effort, same patch, same method: concerns in 4 of 4 repeats (plus the original reading, 5 of 5).
- Verdict rule B4: real defect missed by the pair -> the check fails and the PR is withdrawn. 1 of 4 versus 0 of 5 is a small sample (not significant), but a gate that lets a real defect through costs more than the minutes and cents saved (about $0.008 vs $0.018 per patch).
- What remains true: the 20,000-33,000-token DeepSeek readings (and the "no verdict" reading, 26,872 of 26,872) come from the default effort. Options not tried: `medium` effort (needs the same 4-5 repeats on 145407 and a trial), a lower output cap for DeepSeek only, or a retry when a reading uses all its output without a verdict.
