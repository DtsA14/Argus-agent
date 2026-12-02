# Project research v0: three models on bulking-app (2026-12-02)

Atha asked (2026-12-02): "uji haiku dengan deepseek 1017 dan hy4 flash"; bulking-app only ("Gpp yang bulking app dulu aja"). Code of main at c9b12c7 (gate that narrows ranges, PR #831).
Project: bulking-app at HEAD (`argus/j20261201_174429_7a6d`, commit 6096cf2; 37 files in the copy, 4 binary left out). Models: `openrouter:anthropic/claude-haiku-5.5` (the default),
`openrouter:deepseek/deepseek-v4.1-flash-1017` (Morph first, DeepInfra behind), `openrouter:tencent/hy4-flash` (tencent/fp8). One run per cell: **one sample each**, not a measurement of quality.
Questions (Claude wrote them from the code; the ground truth was read from the code before the runs): Q1 how the daily calorie target is calculated; Q2 what is stored in the browser and how
backup export/import works; Q3 whether data leaves the device and whether meal reminders exist (a trap: the code has neither, and a grep of `src` finds no fetch or Notification).

| model | q | usd | sec | LLM calls | submits | findings | dropped | narrowed | unknown | answer chars |
|---|---|---|---|---|---|---|---|---|---|---|
| haiku 5.5 | Q1 | 0.0164 | 44 | 9 | 2 | 8 | 0 | 2 | 2 | 2348 |
| haiku 5.5 | Q2 | 0.0077 | 29 | 7 | 1 | 10 | 0 | 8 | 4 | 2825 |
| haiku 5.5 | Q3 | 0.0262 | 48 | 14 | 4 | 4 | 0 | 3 | 4 | 1537 |
| ds 1017 | Q1 | 0.0240 | 82 | 18 | 4 | 12 | 0 | 7 | 2 | 1924 |
| ds 1017 | Q2 | 0.0174 | 121 | 16 | 4 | 11 | 1 | 7 | 3 | 1952 |
| ds 1017 | Q3 | 0.0218 | 55 | 20 | 4 | 8 | 0 | 8 | 3 | 2075 |
| hy4 flash | Q1 | 0.0200 | 75 | 13 | 4 | 5 | 0 | 5 | 0 | 999 |
| hy4 flash | Q2 | 0.0118 | 54 | 13 | 2 | 12 | 0 | 12 | 0 | 1528 |
| hy4 flash | Q3 | 0.0112 | 63 | 15 | 3 | 7 | 0 | 7 | 2 | 1783 |

Totals: haiku $0.0503 in 121 s; ds 1017 $0.0631 in 258 s; hy4 $0.0429 in 192 s. All nine runs REPORT_READY. The whole comparison cost $0.156 (cap $0.30 per run).

## What the numbers show (Claude's reading; Atha judges the answers)

- **Q3, the trap: all three passed.** None invented a reminder or a network call; each said no network and no reminders, cited the Tentang page and the export through a Blob, and named the 4 binary files and the service worker as not checked.
- **Cost:** the $0.30 cap is far above what a run needs (largest run $0.026). hy4 is cheapest, ds 1017 dearest; the differences are cents.
- **Speed:** Haiku was fastest (29-48 s); ds 1017 the slowest (55-121 s).
- **The gate matters.** hy4 narrowed every finding (5/5, 12/12, 7/7) and ds 1017 most of them: they cite wide ranges. With the first Rev 1 rule (refuse a non-minimal range) these runs would have failed (the first Haiku run did: 8 of 9 correct findings refused). ds 1017 and hy4 also used all or nearly all of their submits (4 of 4 in five runs); Haiku needed one or two in two of three.
- **Honesty about the open points:** hy4 gave `unknown` empty in Q1 and Q2 (it flagged nothing open), the other two always gave 2-4. Its Q1 answer is the shortest (999 chars).
- **Q1's subtle point** (the code checks the adaptive branch before the manual override, so a manual calorie number is ignored once there are 10 tracked days, against the text in Profil.jsx): ds 1017 stated it in this run and listed it as unknown ("not clear if intended"); Haiku stated it in an earlier run (before the final gate) but not in this one; hy4 stated the order without calling it out. Single samples: this is variation, not a ranking.
- **Q2:** all three covered the key prefix, export, import deleting old keys first, and the three refusal messages; hy4 did not say that old keys are deleted first (keyword check), Haiku added a real risk (a failed write after the delete loses data).

## Limits

One sample per cell, questions and ground truth by the same author, answers compared by keyword and partial reading. Not a quality ranking.

## Recommendation (Claude's; Atha decides)

Keep Haiku 5.5 as the default (fastest, fewest rejected submits, always listed open points). ds 1017 is a close second and could be the alternative; hy4 is the cheapest but the least careful about what it did not settle. Nothing is changed in the config by this note. The $0.30 cap can come down only after more runs on bigger projects (Argus itself has 3,250 files; not run here).
