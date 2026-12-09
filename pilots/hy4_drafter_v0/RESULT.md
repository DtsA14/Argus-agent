# hy4_drafter_v0: Hy4 Flash as the drafter against DeepSeek 1017 (2026-12-09)

Atha: "Drafter kalo pake hy4 flash gimana bro? Perlu diukur lagi?", then "Ok coba mulai". Config copy with `roles.drafter.model: openrouter:tencent/hy4-flash` (pin `tencent/fp8`, $0.07 / $0.281 per million; the live config untouched). Four drafts of pos-kafe issue 6 at base commit d6b107b, `argus code` only (no approve, no agent). The comparison is the four DeepSeek default drafts of `effort_v0` (same issue, same base, same prompt). Each draft's test files are written into four trees and run in the sandbox image (`eval_draft.py`): GOOD (the real solution d90f01d), BASE (d6b107b), LD1 and DD2 (two coder patches of `effort_v0` with a real defect each; LD1 accepts the text '100000' as cash).

| | Hy4 (4 drafts) | DeepSeek default (4 drafts) |
|---|---|---|
| status | 4 DRAFTED | 4 DRAFTED |
| mean time | 258 s | 343 s |
| mean cost | $0.0136 | $0.0313 |
| mean submits | 3.0 | 3.5 |
| tests per draft | 11, 9, 13, 13 | 21, 15, 18, 16 |
| drafts whose tests FAIL on the real solution | 2 of 4 (4 of 9 tests; 1 of 13) | 1 of 4 (1 of 15) |
| fail on BASE (red) | all | all |
| defects caught (a failure beyond the GOOD baseline; draft x defect, of 8) | 5 | 4 |

Readings:
- Hy4 is about 25 percent faster and 2.3 times cheaper per draft, and every draft passed the check (no format failure).
- Its drafts hold fewer tests (9 to 13 against 15 to 21), and two of its four have tests that fail on the real solution (over-specific or wrong, against one of four). A draft like that costs a failed agent attempt ($0.05 to $0.25 and about 10 minutes, as pos-kafe issue 8's first draft did), far more than the $0.018 and 85 s a draft saves.
- Defect catching is not separated: 5 against 4 of 8 pairs, with n = 4.
- Not shown: one issue; four drafts a side; "fails on the real solution" means "disagrees with that implementation", not "wrong"; the coder was not run on the Hy4 drafts; no run-to-run variation. Not a basis to change a config; F42 stays open.
