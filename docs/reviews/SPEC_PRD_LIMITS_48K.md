# SPEC_PRD_LIMITS_48K (2026-12-06): the PRD total limit 48,000 and refusals that ask for a cut BELOW the limit and show where the length is

Atha (2026-12-06): "Ok lanjut bro" to the plan Opus gave after the POS rerun ("Coba tanya opus bro"). Strict lane (a limit). **Merge only on Atha's word**, after the three-job measurement below. Builds on SPEC_PRD_LIMITS_36K (#882).

## 1. Evidence (pilots/prd_writer_models_v0, the rerun with the 36,000 / 5,000 limits; three POS jobs, DeepSeek V4.1 Flash on `prd_writer_flash`)

One WRITTEN (364 s, $0.092, 4 submits), two WRITE_FAILED after 6 submits, both on the TOTAL: totals 46,025 -> 41,474 -> 38,143 -> 36,390 -> 36,306 (job 04a1) and 38,xxx -> 36,271 -> 36,253 -> 36,032 (job 05a1, 32 over). Opus's reading of the memo and events:
1. The model cuts less than asked, and least when the ask is small: asked 10,025, cut 4,551; asked 5,474, cut 3,331; asked 2,143, cut 1,753; asked 390, cut 84; asked 271, cut 18; asked 253, cut 221. Telling it the exact excess does not land it under the limit.
2. About a third of what the gate measures is not the `issue` text the model writes: the harness adds the clash list and the examples block (each example repeats its whole setup code). Job 04a1: the model's text 24,100 -> 24,016 while the gate counted 36,390 -> 36,306 (about 12,290 characters, 34 percent, the examples). The per-item list gave one number per item, so the model could not see where the length was.
3. Per-item refusals work (asked 10, 632, 135, 110, 62: each met in one round); the total does not.
4. Nothing breaks above 36,000: `TOTAL_MAX` is used only in the gate, to keep one submit inside the output tokens; a 60,829-character submit went through untruncated; revisions run at about 2.75 characters a token. A worst case of 48,000 + PRD.md 8,000 + reply and notes is about 60,000 characters, about 22,000 tokens, with about 24,000 of reasoning on a first draft: about 46,000 of the 64,000 output tokens. The per-issue limit (`prd_writer.item_max` 5,000) is what protects a code job's input and stays.
5. "47,321 reasoning tokens" in one call was mostly a reporting quirk (the call wrote a 22,000-token submit); first drafts reason 19,000 to 24,000 tokens, revisions 72 to 2,331.

## 2. The change (`codetask/prd_writer.py`; `config.yaml` comments; tests)

1. `TOTAL_MAX` 36000 -> **48000** (the prompt and the submit field description follow the constant).
2. **The total refusal asks for a cut below the limit.** With `excess = total - TOTAL_MAX` and `aim = TOTAL_MAX * 9 // 10` (43,200): `the issues together have N characters, X more than 48000: cut at least X characters, and aim for at most 43200 (cut about Y, X plus a tenth of the limit, so that the next submit fits with room); the lengths now are item 1: a (text b, examples c, clashes d), item 2: ...; the examples block repeats each example's whole setup: shorten examples first, then text`. `Y = excess + TOTAL_MAX // 10`.
3. **The per-item refusal likewise:** `item K: ... has N characters, X more than M: cut at least X characters, and aim for at most M - M // 20 (cut about Y, X plus a twentieth of the limit); text b, examples c, clashes d (the examples block counts too)`.
4. **The breakdown** `(text b, examples c, clashes d)`: numbers only, never issue text. `b` is the characters of the issue the model wrote (stripped, without the clash list and without the examples block), `d` the characters the harness's clash list adds, `c` the characters the examples block adds, so `b + c + d` is within 1 of the measured length (the final newline). Computed from the checked result (`res["issue"]`, `res["clashes"]`, the examples helpers of `codetask/examples.py`), not from the model's arguments. An item refused by its own gate keeps the text "not measured (refused above)" (SPEC_PRD_LIMITS_36K Rev 1 item 5).
5. **Prompt:** the line "Stay inside the limits at the first submit" names the new total and says to aim for at most nine tenths of it (so a refusal is the exception). The per-item sentence names 5000 as today.
6. Not changed: `item_max` 5000, the role, `max_output_tokens` 64,000, `max_submits` 6, the gate of any other check, the queue's limit (it reads `prd_writer.item_max`, not the total).

## 3. Measurement before the merge (Atha's word decides)

Three POS-prompt jobs from the branch with the scratch config used before, `pos-fe2f` (frozen scaffold fe2f955), real config otherwise; in PARALLEL when `llm.inflight_attempts` (SPEC_INFLIGHT_402) is merged and live in the branch, else one after another. Pass rule, written before the runs: **3 of 3 WRITTEN and a median of at most 3 submits**; time and cost are reported, not judged. If it is not met the report says so and the proposal is to roll the PRD writer back to Haiku (`prd_writer.role: issue_writer`, `prd_writer.turn.max_input_tokens` 40000, and optionally the limits): four config lines, Atha's word.

## 4. Tests and mutants

Pins: `TOTAL_MAX == 48000`; the exact-total test follows the constant (48,000 passes, 48,001 is refused with "1 more than 48000"); the refusal numbers (excess, aim 43,200, cut about excess + 4,800) on a known total; the per-item numbers (aim 4,750, cut about excess + 250); the breakdown sums to the measured length within 1 and holds no issue text (a unique word in the issue and in an example is absent from the refusal); the list has one entry per item (at most `max_items`); the unmeasured item still named; the prompt names 48000, 43200-or-"nine tenths" and 5000. Mutants: the old total; `>=`; the aim missing; the aim equal to the limit; the cut about equal to the excess; the breakdown without examples; the breakdown holding text; `item_max` aim missing; the prompt without the aim; `TOTAL_MAX` 60000.

## 5. Not in this spec

Per-item revision (`ReviseItems`), an outline-then-items turn, DeepSeek for small and Haiku for big PRDs, Haiku writing and DeepSeek reviewing: Parkiran, only if the measurement shows four or more submits are still common.
