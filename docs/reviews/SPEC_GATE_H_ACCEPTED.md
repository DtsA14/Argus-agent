# SPEC_GATE_H_ACCEPTED, Rev 0 (2026-12-10)

PENDING H57 (Atha, 2026-12-10: "Bangun dulu F69-A dan H57"). Gate (h) of the install card (router/approve_code.py ~245) closes the card with "ada contoh yang tidak bisa ditampilkan sebagai angka: kartu cacat" for an example of any tier but `same` that the numbers card cannot show as numbers (`showable` false). pos-kafe issues 1 and 2 (examples about lists of links) hit it: the chat's install button never appeared, and both issues were installed from the terminal, which does not look at (h). The number readers answered `concerns` ("not showable as numbers, nothing to compute"), and Atha ACCEPTED those concerns in writing (`argus examples-accept`, SPEC_ACCEPT_DOMAIN_CONCERNS; (i) is then green: `kind == "accepted"`), but (h) ignores that and closes again.

## 1. The change

In `_check_h`, when the closing reason is an example that cannot be shown as numbers (`bad > 0`, and the block is NOT `unreadable`), and the domain-reader chain (`er.chain`, already computed as `res`) says the item's numbers were ACCEPTED IN WRITING (`res["applicable"] is True`, `res["ok"] is True`, `res["kind"] == "accepted"`), (h) is not closed: it is `None` (not applicable) with the reason "tidak berlaku: contoh tidak bisa ditampilkan sebagai angka; keberatan pembaca angka diterima tertulis: <the human's reason, cut>" (the words of `er.card_text`, plus the suffix `extra` for `same` examples as today). `card["open"]` already treats `None` as not closed.

## 2. Why it is safe

`er.chain` returns `accepted` only when the acceptance holds for THIS bundle and THESE two readings (`accepted_for`: bundle sha and concerns sha both match, readings fresh, by two different readers, at least one a concern); any change of the issue, the examples or the notes makes it stale and the chain not ok, so (h) closes again. The human's written reason is the thing the gate was missing: (h) exists so that the human sees what the machine checked; an acceptance is the human saying they saw that nothing could be computed. Nothing else about (h) changes.

## 3. What does not change

- An `unreadable` block still closes (h). An example block that does not parse is not a number problem.
- Two `ok` readings (not accepted) with an unshowable example: (h) stays closed (that case is not the human's written word; it is left as it is, a possible later decision).
- Tier `same` handling (F52) is untouched. The branches for "no example of new behaviour" (standalone, chat ack, none) are untouched.
- The chat's `build_apply` refuses any check that is `False` except `f` and (with `allow`) `b`: it needs no change; a `None` (h) simply no longer refuses.
- `argus apply` does not read the card: unchanged.

## 4. Tests (strict lane: spec review, build, mutants once, precheck, verify_at)

Card, a PRD queue item with `after` examples that are not showable: (a) accepted in writing -> (h) `None` with the reason text and `open` true when everything else is green; (b) two `ok` readings -> (h) False as before; (c) one `concerns`, not accepted -> False; (d) accepted, then the issue's examples change (acceptance stale) -> False; (e) accepted but the examples block unreadable -> False; (f) accepted with an unshowable `same` example plus a showable `after` -> unchanged (True, with the suffix); (g) a long human reason is cut and shown as text. The chat: `code_apply` prepare for such a job is no longer refused by (h) (`build_apply` builds the card when both patch readers are final), and still refused by another closed check.

## 5. Not in this change

Showing non-numeric examples on the numbers card (a larger change: the card's `showable` rule); the equivalent for two `ok` readings; the install card's wording about numbers.
