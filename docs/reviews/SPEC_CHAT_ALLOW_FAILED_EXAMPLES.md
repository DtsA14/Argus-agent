# SPEC_CHAT_ALLOW_FAILED_EXAMPLES, Rev 0 (2026-12-10)

Request (Atha, 2026-12-10, "buat fiturnya supaya bisa diterima dari chat"). Case: issue 1 of the pos-kafe side-panel PRD (job j20261210_080150_a8a5). Its example e3 (tier `same`, "the other three cards keep their ids") failed on the patched code because the patch rightly adds a fourth id (issue rule 2 says exactly four). The install card's gate (b) refused with "contoh tidak benar pada kode akhir: e3 (pengecualian 'sengaja berubah' belum ada di kartu rencana)" and the chat has no way to say what the CLI says with `argus apply --allow-failed-examples e3`. Claude applied it from the terminal on Atha's word. This change lets the human do it from the install card.

## 1. What it is

An optional, exact and typed exception on the existing `code_apply` action (no new action). The human sees the failing examples on the install card, ticks that they accept them as failed, writes their own reason, and the apply runs with `--allow-failed-examples=<ids>` as the CLI already supports. The CLI stays the real gate: `job.examples_decision` refuses unless the allowed list equals EXACTLY the list of ids that failed on this patch, and refuses an audit that is not a finished result.

## 2. The card (router/approve_code.py)

The install card gets `examples_failed`: `[{id, tier, says, actual}]`, only when the audit state is `results` (a finished audit of THIS patch: `examples_audit_state` kind `results`) and some result is not a pass (`eg.failing(val)`), else `[]`. `says` is the writer's text (a model): scrubbed, cut at 200, labelled on the page "written by the writer". `actual` is what the code returned, shown with `ex.clean` and cut at 200. A `skipped`, `none`, `stale`, `pending`, `error` or `malformed` audit gives `[]`: those stay refusals, as today. Gate (b)'s own text stays.

## 3. The builder (router/chat_apply.py `build_apply`)

Params: `{job, sha}` plus optionally `reason` (as today) and `allow` (text: example ids, `e` and digits, comma separated, 1 to 10, no repeats). The refusal loop over `checks` skips key `b` ONLY when `card.examples_failed` is non-empty and `allow` equals, as a sorted list, exactly the ids of `examples_failed` (the CLI's own rule, checked here first so the card is never built for an `allow` the CLI would refuse); any other check still refuses; `b` without a matching `allow` still refuses with today's sentence. An `allow` when nothing failed is a 409 (the CLI's "no example failed on this patch"). `reason` is required whenever `allow` is present (own words, `rreason.check`, 10 to 500, refused not cut), even when both patch readers said ok; one reason serves both when the readers also said concerns (the card says so). The card gains `allow_failed: [ids]` and the failing examples, so the digest binds them: a re-run of the audit between prepare and confirm that changes the list is a 409 `card`.

## 4. The run

`execute` adds `--allow-failed-examples=<ids>` (equals form) when the card has `allow_failed`, and the reason as before as `--accept-concerns=R` when the readers said concerns; when they did not (an allow with two `ok`), the reason goes as `--note=R` so the job's log holds the human's words. Never both flags with different text. The audit line gets `allow` (the ids) and the reason hash as today, never the text.

## 5. The button (`_state`) and the page

`_state` returns, besides `needs_reason`, `needs_allow: [ids]` (the failing ids, from the card) and passes a placeholder `allow` + a 10-character reason to `build_apply` the way it does for concerns, so the button is offered exactly when the builder would accept. The install card's page code (the `code_apply` button with its reason box) shows, when `needs_allow` is set: the failing examples as text with the id, tier, `says` (writer) and `actual`; a line "these examples failed on the patched code: either the patch or the example is wrong, you decide"; a tick "I accept that these examples failed"; the reason box becomes required (10 characters) and the body sent is `{action: "code_apply", job, sha, allow: "e3", reason}`. The tick is page-side only (the server cannot see it): the card says so.

## 6. What it never does

It never allows an example that did not fail, never a partial list, never an audit that is not a finished result of this patch, never skips another check (a protected file, a dirty tree, a stale reading), and never lets a model fill `allow` or `reason` (SOURCE_KEYS refuse them for this action as for the others). It does not change what an `ok` of the domain reader means.

## 7. Tests (strict lane: spec review, build, mutants once, precheck, verify_at)

Card: `examples_failed` only for a finished `results` audit with a non-pass, with id, tier, scrubbed says/actual; empty for `skipped`/`none`/`stale`/`pending`/`error`/`malformed` and for an all-pass audit. Builder: gate (b) with no `allow` refuses as before; `allow` exactly equal to the failing ids builds (with a reason), a subset, a superset or a wrong id is 409/400; `allow` with nothing failed is 409; `allow` without a reason is 400 even with two `ok`; a reason of 9 characters is 400; another failing check (c..i except f) still refuses with `allow` present; the card carries `allow_failed` and the digest changes when the list changes. Run: argv has `--allow-failed-examples=e3` equals-form, `--accept-concerns=R` when the readers said concerns, `--note=R` when they did not, never both texts, the job last after `--`; audit has `allow` and no reason text. `_state`: `needs_allow` present exactly when the builder accepts. Page: the box and the tick appear only with `needs_allow`, the button waits for tick and 10 characters, the body is exactly `{action, job, sha, allow, reason}`; the failing examples render as text.

## 8. Not in this change

A rule for the PRD writer not to write a `same` example for something the issue changes (a pending item); allowing from the queue card; accepting a skipped or unfinished audit (always the terminal's `argus resume` first).
