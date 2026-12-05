# SPEC: reasoning effort `low` for the two patch readers (Rev 1, 2026-12-05)

## 1. Problem (measured)
The patch readers (`argus patch-read-run`: Hy4 Flash, then DeepSeek V4.1 Flash 1017, role `code_judge`) run with NO reasoning limit: `patch_read_run._run` calls `pt._prepare(cfg, name, cap, max_output, None)` and `max_output` defaults to 100000.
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
2. `router/patch_trial.py`: `pair_score` condition (e) compares `effort` with `READER_EFFORT` instead of the literal `"default"`; `write_tests` default `effort=READER_EFFORT` (and a `--effort` option on `write-tests`, default READER_EFFORT); the trial `run` default effort is READER_EFFORT when `--effort` is not given (an explicit `--effort` still wins and is recorded).
3. `router/approve_code.py` `_same_pair`: `patch.get("effort") == pr.READER_EFFORT` instead of `== "default"`.
4. `verification/reader_tests.json`: the `athena` patch record is rewritten from the measured trial (`write-tests --hash <key sha> --repo athena`). Until then (and for every other repo, which has no record) the patch reader shows as untested, exactly as for a changed template hash. No other repo has a record today.
5. `docs/CHAT_CAPABILITIES.md`/card text: only if it states "effort default" (grep shows none expected).
Nothing else changes: the template, the instruction, the key, the pair of models, the caps, the output limit (100000) and the second-reader rule stay.

## 4. What the change must NOT do
- It must not let an old record (`effort: "default"`) count as tested for the new setting, nor a `low` record for a different `READER_EFFORT` later (changing the constant invalidates the record, like a template change).
- It must not change the reader template or instruction (their hashes stay).
- It must not apply to the domain readers or any other role (`code_judge` role params are set only inside `_prepare` on a copy of the config).

## 5. Tests
- `tests/test_patch_trial.py`: update the literal `"default"` expectations (lines 153, 268) to `READER_EFFORT`; keep the field parametrization (an `effort` other than READER_EFFORT fails the pair); add: a record with `effort: "default"` is NOT `_same_pair`; a record with `READER_EFFORT` is.
- `tests/test_patch_read_run.py` (new test): the call config handed to the model has `extra_body.reasoning.effort == READER_EFFORT` for BOTH readers (scripted model records its cfg); and the role config of the real `config.yaml` is not mutated.
- `tests/test_approve_code.py`: `_tested` true with a record at READER_EFFORT, false at "default".
- A test that `READER_EFFORT` is one of low/medium/high (the options `_prepare` accepts).

## 6. Real-model checks (not a fake model; the POS pilot's lesson: a fake model hid a refused limit)
a. The 128-reading trial of section 2, re-scored by the changed `pair_score` (must pass all six conditions) and then `write-tests` for `athena`.
b. Replay of three stored real patches through the real pair with the new setting (`patch-read-run` on copies, cap $0.10): j20261204_145407_9bd3 (33,015 reasoning tokens before), j20261205_035339_26fb (26,872 before), j20261204_150706_350a. Report: reasoning tokens per reading, usable or not, verdicts vs the stored ones. Pass: no reading above 8,000 reasoning tokens and all usable; verdict differences are listed, not hidden.

## 7. Risks and known limits
- Lower reasoning could lower sensitivity on large real patches; the 31-case trial shows no loss on its defects but is small (Claude-written cases, one defect each). Section 6b is the only evidence on real patches and it has no ground truth.
- Existing readings made at `default` stay valid as notes; only the "tested" label changes.
- If section 6b fails the bound, `READER_EFFORT` stays "default" and the PR is withdrawn.
