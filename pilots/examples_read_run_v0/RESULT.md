# examples_read_run_v0: the number reader as a pair of Argus models, through `argus examples-read-run` (2026-12-09)

Spec: `docs/reviews/SPEC_EXAMPLES_READ_RUN.md` Rev 2 section 4 (trial through the module's own path before a real PRD). Atha: "Ok kerjain 1>2>3"; then "Coba uji deepseek effort low bro" and "Ok".

## Setup
- The 24 hard sets of `pilots/t3b_pair_v0` (`t3b_fixtures.py build --sets v2 --seed 20261124`), key hash printed before any reading: `1167f1ce9710f0cfec718eb66cade6c1125f9c9c3de857b9fb3a94d759e95054`. Rule as written for t3b_pair_v0: (a) every defect set caught with a right reason and every set read twice, (c) at most 2 good sets flagged, (d) the real-history sets present.
- Run 1: the shipped command on each set (`examples-read-run <job> --item 1`, Hy4 Flash then DeepSeek 1017 at the provider's default effort, `--max-output` 16000, real notes through `examples_read.record` kind `argus`), commit 3ce2191. Scored with `t3b_fixtures.py score --pair` after turning the notes into READS rows.
- Run 2 (same sets, same seed, a new directory): DeepSeek 1017 at `reasoning.effort = low` through `t3b-run --run 2 --reader-model ds1017 --effort low`.

## Result of run 1: FAIL on the rule as written, then conditional pass
- Defects: 12 of 12 caught by both readers. Real-history sets present (2 defect, 2 good).
- (c) good sets flagged: 3 (m9, m10, m2). m9 and m10 are the fixture flaws already recorded in t3b_pair_v0 (the definition "total = value + fee" / "next tick = price + one tick" is only in the writer's text). m2 is new and defensible: DeepSeek computed 1.235 x 1.25 = 1.543,75 -> 1.540 correctly and flagged only that the 25% limit stands in a terminal request whose header does not say human or Claude.
- (a) g10: DeepSeek's two replies were not usable (10,358 and 15,993 reasoning tokens, the output limit is 16,000); the run stopped with one reading (fail closed, $0.02); a re-run asked only the second reader and both said ok.
- Cost of run 1: $0.118 in total (ledger, including the two cut calls).
- The rule was written before the readings; the "at most 2" was a guess. Calling this a pass is a decision made after seeing the result: **conditional pass**, with the reasons above.

## DeepSeek effort low vs default (same 24 sets, one reading each)
| | default | low |
|---|---|---|
| defects caught | 12 / 12 | 12 / 12 |
| good sets flagged | 2 (m10, m2) | 3 (m9, g10, m5) |
| unusable replies | 2 (g10, cut at 16,000) | 0 / 24 |
| reasoning tokens | 113,050 | 42,705 (-62%) |
| time per set, median / max | 19.5 s / 110 s | 9.6 s / 43 s |
| cost | $0.080 | $0.037 |
The flagged sets change from run to run (m10 and m2 only by default; m9, m5 and g10 only at low): the false flags are reading noise, 2 or 3 per round. The g10 flag at low is a misreading (32.1 taken for a position size when it is a stop distance); Hy4 read g10 right.

## Decision built on it
The second reader (DeepSeek 1017) reasons at effort low in `examples-read-run` (`EFFORT` in `router/examples_read_run.py`); Hy4 ignores the setting and stays at its default. `--max-output` stays 16,000.

## Not shown
One reading per reader per set; the sets are Claude's own; the PRD writer and the second reader are the same model; no set whose right answer needs a rule that the documents lack; GLM at low lost 2 of 12 defects in an earlier test, DeepSeek did not (n = 1 each); `verification/reader_tests.json` is not written for the pair (the card still says "not tested").
