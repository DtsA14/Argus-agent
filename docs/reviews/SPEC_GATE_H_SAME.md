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

---

# Rev 1 (2026-11-29): after the Opus review (GO on the condition that findings 1 and 2 are in the text; all seven accepted)

1. **Fact (section 1, correction).** The stdlib import is only the first grammar violation: `import sys` trips `NOT_REPO` (card_numbers.py:144); without it the example still fails ("an argument is not a literal": nested calls such as `Transaction(...)`, `datetime.date(...)`, `Decimal(...)`, and `sys.path.insert` as a non-import statement). Widening the grammar would not have helped; relaxing the gate is the right lever. The grammar's repo-only imports (SPEC_KARTU_SETUJU 37) stop hidden name shadowing and constant patching and are not touched.
2. **Only a `same` card is excused (finding 1).** `bad` = the unshowable cards whose tier is NOT exactly `same` (a card with tier `None` or any other tier counts); `same_bad` = the unshowable cards whose tier is exactly `same`.
3. **No new item field (finding 2).** `approve_cards.py` is not changed. Check (h) computes both counts in `approve_code` from `item["examples"]` when it is a list (`isinstance(e, dict)` and `not e.get("showable")`). `item["defects"]` and the plan card stay as they are. The early returns of `_item` (text None, withheld) have no list of cards, so both counts are 0 there as before (`unreadable` and the withheld branch are unchanged).
4. **Wording (finding 3).** The suffix uses the page's word for the tier ("What must not change"): "; {n} contoh 'yang tidak boleh berubah' tidak bisa ditampilkan sebagai angka (bukan bukti perilaku baru; hasil audit mesinnya ada di kartu)". A count only, no ids or example text (`withhold_keys` runs after (h)).
5. **Location (finding 4).** The suffix is in the `why` of (h), appended to the True, the not-applicable and the queue-item False branches (after "tidak ada contoh ..."); never when `same_bad == 0`.
6. **Known difference (finding 5, section 3.4).** The plan card still counts the example ("N examples cannot be shown as numbers (defective card)"); (h) no longer closes on it.
7. **Docs and comments (finding 7).** SPEC_KARTU_SETUJU.md (the grammar line and the (h) line), the `card_numbers.py` docstring, the `approve_code.py` comment and SPEC_STANDALONE_H.md name the exception. A `same` example whose audit proof failed or did not run still closes the card through (b) (`eg.failing`), not through (h); no `proof.status` condition is added to (h) (it would duplicate (b)); a test pins that.

Through the new rule the real job `j20261129_092151_9e49` gives (h) `None` ("tidak berlaku: ...") with the suffix; (b) stays True; with the job in REVIEW_READY the card would have been open.
