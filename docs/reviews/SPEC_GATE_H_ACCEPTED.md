# SPEC_GATE_H_ACCEPTED, Rev 1 (2026-12-10)

Rev 1 takes the Opus review of Rev 0 (GO after R1 and R2): see "Rev 1 changes" at the end, which win over the text above where they differ.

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

## Rev 1 changes (binding)

1. **R1: the accepted bundle is not the card's tree.** The install card computes `showable` against the run's FINAL workspace (approve_code.py:172-175); the bundle the readers saw and the human accepted was made against the PRD writer's tree (examples_read.py `gather`). An example can be showable in what was accepted and unshowable on the final code (a renamed parameter, or a missing workspace): accepting concerns about the first must not open (h) for the second. (h) is therefore opened only when EVERY example that closes it here (`bad`, tier not `same`) was ALSO `showable: False` in the accepted bundle: `er.gather(jobs_dir, res["prd_job"], res["item"])["cards"]`, read now, failing closed (any exception, a missing id, a showable card: (h) stays False).
2. **R2: tiers.** The accepted branch applies only when every such example is of tier `after` or `whatif` (`TIERS = (same, whatif, after)` and `bad` excludes `same`, so this is the only case in practice; an unknown tier still closes, as F52 says).
3. **Branch order of `_check_h`** (pseudocode): (a) `unreadable` -> False "kartu cacat"; (b) `bad` and accepted (applicable and ok and kind == accepted) and R1 and R2 -> `None`; (c) `bad` -> False "kartu cacat"; (d) the existing branches unchanged (`after + whatif >= 1` True; standalone None; chat ack None; else False).
4. **The text.** `None` with: "tidak berlaku: contoh tidak bisa ditampilkan sebagai angka; " + `er.card_text(res)` (its own words: "keberatan pembaca angka diterima secara tertulis (bukan ok dari pembaca): <reason>") cut at 400 characters + " (" + `er.ACCEPT_LABEL` ("recorded on the human's word in chat; the record cannot tell the human from a Claude session") + ")" + the F52 `extra`. The reason is text; nothing in it is interpreted.
5. **Two `ok` readings with an unshowable example** is possible (template rule 7: readers judge only the numbers shown). It stays closed, and has no path in the chat (`concerns_of` needs a concern before anything can be accepted): the (h) text for that state is unchanged and the human's way out is the terminal. Stated, not changed.
6. **Tests added** (on top of section 4): (h) showable in the accepted bundle, unshowable on the final tree, accepted -> False; an unknown tier plus an acceptance -> False; a stale acceptance where one reading is rewritten so the concerns sha changes while the bundle stays the same -> False (the Rev 0 test (d), changing the job's issue, fails earlier and is a different case); the text holds the reason and the ACCEPT_LABEL clause.
7. **Mutants** (once, after the build): the 12 of the Opus review (kind check weakened, `applicable` dropped, branch order, `concerns` accepted too, `None` -> True, R1 dropped, R2 dropped, `extra` dropped, concerns-sha comparison, reason missing from the text, accepted bypassing `bad == 0`, `build_apply` `is False` -> `not ok`).
