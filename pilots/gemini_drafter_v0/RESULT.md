# gemini_drafter_v0: Gemini 4 Hydrogen as the drafter (2026-12-10)

Same case, base and scoring as pilots/hy4_drafter_v0 (pos-kafe issue 6 at d6b107b; `eval_draft.py` runs a draft's tests on GOOD d90f01d, BASE d6b107b and two defective patches LD1, DD2). Config copy with `roles.drafter.model: gemini:gemini-4-hydrogen`, `params.thinking_level` low / medium / high, `drafter.attempt_usd` 0.55; one `argus code` draft per level (no approve, no agent). The pos-kafe code went to Google (paid key; Atha agreed).

| | low | medium | high | DeepSeek (4 drafts) |
|---|---|---|---|---|
| time | 72 s | 248 s | 221 s | 264-454 s |
| cost | $0.106 | $0.231 | $0.391 | $0.03-0.04 |
| thinking tokens | 1,700 | 7,300 | 16,100 | 19,000-48,000 |
| new tests (fail on BASE) | 7 | 7 | 11 | 15-21 |
| fail on the real solution | 1 | 0 | 0 | 1 of 4 drafts |
| defects caught of 2 | 0 | 1 | 2 | LD1 caught |
| submits | 3 | 3 | 1 | 3-4 |

medium and high put their tests into five existing test files and only added lines (0 removed, checked against the base files). Reading: high is the cleanest draft measured on this issue; low is thin; medium sits between. One draft per level: no run-to-run variation, one issue, two planted defects. Atha chose medium for cost and time. Spent about $0.73.
