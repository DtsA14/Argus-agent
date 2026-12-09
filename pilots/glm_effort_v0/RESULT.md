# glm_effort_v0: three number readers, effort default against low (2026-12-09)

Atha: "cobain glm dulu, uji juga effort default vs low", then "yang hy4 juga", "uji juga deepseek ... dengan 2 lengan". The rule and the key hashes were written before the readings (`RULE.md`). Same 24 hard sets (`t3b_fixtures.py build --sets v2 --seed 20261124`), built once per arm, ONE reading per set per arm, run 1, max output 16000, key hash checked by `score_one.py`. Run through `argus t3b-run` with the same bundle and template the paired trial used. Arms ran in parallel on one machine (times are not clean).

| arm | reader, effort | PASS by the rule | defects caught | good sets flagged | unusable | s/set | $ | reasoning tokens |
|---|---|---|---|---|---|---|---|---|
| A | GLM 5.3 flash, default | no (g10 cut at 16,000) | 12/12 read (none missed) | none | 1 cut | 94.5 | 0.0756 | 128,489 |
| B | GLM 5.3 flash, low | **FAIL** | 10/12 (h2, k4 missed) | m9 | 0 | 11.1 | 0.0151 | 8,441 |
| C | Hy4 Flash, default | PASS | 12/12 | m9 | 0 | 39.8 | 0.0413 | 128,885 |
| D | Hy4 Flash, low | PASS | 12/12 | g9, m9 | 0 | 39.7 | 0.0416 | 129,839 |
| E | DeepSeek 1017, default | PASS | 12/12 | m9 | 0 | 19.5 | 0.0351 | 58,600 |
| F | DeepSeek 1017, low | no (k9 empty reply) | 12/12 read (none missed) | m10 | 1 empty | 15.7 | 0.0275 | 44,200 |

Readings:
- Hy4 ignores the effort parameter (C and D equal in reasoning, time and cost). DeepSeek honours it (reasoning -25 %, time -20 %, cost -22 %) but one reply was empty. GLM low is cheap and fast (reasoning 8 k) and missed 2 defects of 12: not usable.
- GLM default is the most accurate on these sets (no miss, no good set flagged) and the slowest (94.5 s a set) and spent 16,000 output tokens on one set (cut): it needs a larger output limit and the retry.
- m9 and m10 are the known fixture flaws (the definition is only in the writer's text); every reader flags them at times.
- Not shown: one reading per reader per arm, so no run-to-run variation; Claude's own sets; parallel arms on one machine; the earlier trial's Hy4 and GLM numbers (26 s and 78 s a set) were faster. Not a basis to change a config; it is input to SPEC_EXAMPLES_READ_RUN (the second reader).
