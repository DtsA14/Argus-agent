# SPEC_GATE_H_SAME: an unchanged-behaviour example that cannot be shown does not close the install card (F52), Rev 0

Status: draft for review (2026-11-29). Lane: strict (it relaxes one condition of the install card, router/approve_code.py check (h), which the chat's `code_apply` refuses on).

## 1. What happened

Job `j20261129_092151_9e49` (ledger-cli `--min-amount`): both patch readers said `ok`, every other condition held, and the chat refused to install: "(h) ada contoh perilaku yang baru: ada contoh yang tidak bisa ditampilkan sebagai angka: kartu cacat". The issue had one example, `e1`, tier `same` ("without the option the report is as today"), whose `setup` imports a standard-library module. The card-numbers grammar (router/card_numbers.py) only accepts modules of the repository, so `showable` was false, `item.defects` was 1, and check (h) failed. The machine had run that example on the final code and the proof was `pass` ("kode akhir memberi angka ini ...; cocok dengan yang diharapkan"). The patch was installed from the terminal (`argus apply` does not use check (h)). The earlier job (`--top`) passed because its examples only used repository modules.

## 2. What exists (read from the code)

- `approve_cards._item` (approve_cards.py:299-340) derives one card per example (`cn.derive`), sets `item["defects"] = sum(1 for x in cards if not x["showable"])` over ALL tiers, and counts `same`, `whatif`, `after`.
- `approve_code` check (h) (approve_code.py:236-250): `item.get("unreadable") or item.get("defects")` gives `ok False` ("kartu cacat"); else at least one `after` or `whatif` example gives `ok True`; else a standalone job gives `ok None` (not applicable) and a queue item `ok False` ("tidak ada contoh").
- The plan card (PRD) sums `defects` over its items (approve_cards.py:253) and the page shows a defect line from `d.defects`; `build_apply` (chat_apply.py) refuses any check whose `key != "f"` has `ok is False`.
- A `same` example states behaviour that must NOT change (true on today's code); it is not evidence that the new behaviour exists. The examples audit (does the example hold on the final code, `proof.status`) is separate from the card's showability.

## 3. Design

**3.1 A new field, the old one stays.** `_item` also computes `item["new_defects"]` = the number of cards of tier `after` or `whatif` that are not showable, and `item["same_unshowable"]` = the number of cards of tier `same` that are not showable. `item["defects"]` keeps its meaning (every tier) so the plan card, its page line and the totals do not change.

**3.2 Check (h) uses the new field.** `if item.get("unreadable") or item.get("new_defects")` gives `ok False` as today (text unchanged). An item whose only unshowable examples are `same` no longer fails. The `why` of `ok True` / `ok None` / the queue-item branch gets a fixed suffix when `same_unshowable > 0`: "; {n} contoh 'tetap sama' tidak bisa ditampilkan sebagai angka (bukan bukti perilaku baru; hasil audit mesinnya ada di kartu)". The branch order stays: unreadable or a new-behaviour defect first, then at least one new-behaviour example, then standalone not-applicable, then the queue-item "no examples".

**3.3 What does not relax.** An unreadable example block, an unshowable `after` or `whatif` example, a `same` example whose audit proof failed (the examples gate is a separate stage and `--allow-failed-examples` stays), the patch readers, the sha, every other condition. A `same` example that is unshowable is still listed on the card with its own `why`, its `proof` and its `says`.

**3.4 The page.** The install card already lists the examples with their `why`; no page change. The card's defect line (`d.defects` of the plan card) is the plan card's and is not touched.

## 4. Rules

1. The relaxation is exactly: unshowable examples of tier `same` stop counting for check (h). Nothing else about the gate changes.
2. `item["defects"]` and the plan card's `defects` are unchanged (a test pins both).
3. The check's refusal text for a real defect is unchanged.
4. A job with only unshowable `same` examples and no `after`/`whatif` example behaves as a job with no examples (standalone: not applicable; queue item: "tidak ada contoh" fails) plus the suffix.

## 5. Tests and mutants (outline)

`tests/test_approve_code.py` (the existing (h) tests at 531, 537, 652, 659, 668, 676, 701 stay green): a standalone job with one unshowable `same` example and a showable `after` example: (h) True with the suffix; with only the unshowable `same`: standalone None with the suffix, queue item False "tidak ada contoh"; an unshowable `after` or `whatif`: False as today; unshowable `same` plus unshowable `after`: False; unreadable block: False; the plan card's `defects` still counts the `same` example; `item["new_defects"]` and `same_unshowable` per tier; the card still lists the unshowable `same` example. The chat (`code_apply`) then builds its card for such a job. Mutants: `new_defects` counts `same`; `same_unshowable` counted wrong; (h) still reads `defects`; the suffix missing; `defects` changed to new-behaviour only; the `unreadable` guard dropped; a failed-proof `same` example treated as fine for (h) (must stay a separate gate).

## 6. Open questions for the reviewer

1. Is any other consumer of `item["defects"]` or of check (h) (the control UI, `argus status`, the CLI apply, the replay tools) affected?
2. Is a `same` example the right line, or can a `same` example hide a defect worth blocking (for example a failing audit)?
3. Should the suffix text sit in `why` of (h) or in a separate field?
