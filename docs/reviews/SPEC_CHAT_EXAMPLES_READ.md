# SPEC_CHAT_EXAMPLES_READ, Rev 2 (2026-12-10)

Rev 2 adds the second half (Atha: "Spek fitur chat ya", after the first real run showed that reading alone does not open Accept plan: all five items of the pos-kafe side-panel PRD came back `concerns`, and accepting concerns was terminal only): a sixth chat action `examples_accept` (section 9). Sections 1 to 8 are Rev 1.

Rev 1 takes the Opus review of Rev 0 (NO-GO until six changes, all wording and binding): B1 the daily constant is `READS_PER_DAY` = 2 with its own counter; B2 the card is refused only while the plan has no APPROVED queue... see 2; B3 the item list is computed as the CLI decides (`ers._slots`, `ers.decide`); B4 a failed run is defined by a window of the audit and the ledger; B5 the card binds `turn` and `folder_sha`; B6 the ledger name is `ers.ledger_name(turn)` read through descriptors.

Request (Atha, 2026-12-10): "Sambil bikin fiturnya biar bisa lewat chat". The number reader of a PRD item (`argus examples-read-run JOB --all`, Hy4 Flash then DeepSeek 1017, SPEC_EXAMPLES_READ_RUN) can only be started from the terminal. The Accept plan card refuses with "the numbers of issue ... have no two agreeing readings ... accept them in writing in the terminal" (chat_accept.py:48, chat_plan.py:240) and gives no way forward in the chat.

## 1. What it is

A fifth chat action `examples_read_run`, in two steps like the others (prepare shows a card with the money, confirm starts the CLI). It is `patch_read_run`'s twin for a PRD plan, and lives in `router/chat_apply.py` next to it. Nothing new is invented: same audit net, same daily exposure, same key slot (the reader key), same spawner.

Confirm runs exactly: `argus.py --jobs-dir D --queues-dir Q [--config C] examples-read-run --all --cap-usd CAP --via ui --key-file <reader key> --yes -- JOB`.

## 2. The card (prepare), refusals in this order

Params: exactly `{job}`. Refusals (409 unless said): the job is no PRD job (404); text-only PRD (`k2.REFUSAL`); state is not AWAITING_HUMAN; the spawner is busy for the job (the sentence says "the readers or the writer are working", from the spawner's own `action`); the plan has a queue that is APPROVED (the readings are then the money step's business: `go_facts` already stands on them; a PENDING queue, made by approving the plan before the money, still needs the readings, so it does not refuse); no item has anything to read (3); a reading cannot be set up (3); no reader key (`_need_reader_key`, 409 `key`); the 24 h limit (4); the ledger of the turn's number readings cannot be read (503 `cap`) or is not complete (409 `cap`); the cap is spent or less than one call's worst case remains (409 `cap`).

Card: `{action, title "Run the number readers", job, turn, folder_sha, items [n...], reader_ids [two ids], cap_usd, billed_usd, remaining_usd, note}`. `turn` and `folder_sha` are the turn's own (from `plans.facts`), so the digest re-check at confirm refuses a card whose turn moved on (409 `card`). The field is `reader_ids`, not `readers` (the page prints `card.readers.note` for a `readers` object).

Notes the card states: two models (not a person) read the numbers, not proof; the run stops by itself when a call would pass the cap; a reading that stands is not read again; if both say ok, Accept plan opens. A terminal run holding `.examples_read_run.lock` is invisible to the chat: the CLI then refuses it with JobBusy, nothing is spent, but the confirm still used one of the day's reads (a known nit).

## 2b. Which items the run reads (as the CLI decides)

The list is NOT taken from the card's `read` field. For each n in `_item_numbers` the chat calls `ers._slots` and `ers.decide` exactly as `examples_read_run._run` does (the way `final_readings` at chat_apply.py:128 does for the patch): an item is listed only when `decide` returns a non-empty ask. An item with two fresh readings that includes a `concerns` shows as not final on the card but is read for nothing: it is NOT listed, and a card with an empty list refuses "nothing to read" (the concerns are the human's: `examples-accept`). When any item raises (`Refused` from `_slots`, `gather` or `decide`: a damaged note file, a superseded or changed folder, a `tidak_terbaca` item) the card refuses, because `run()` catches only `NoExamples` and one such item would stop the whole `--all` run. The page and the foreman get a sentence, not the exception text.

## 3. Money

- Cap: `chat.examples_read_cap_usd` (default 0.30, at most 2.0, same sanity rules as `read_cap`); it is the TOTAL for the turn's readings, as `--cap-usd` says. Billed so far is the turn's ledger, named by `ers.ledger_name(turn)` (never rebuilt in a second place; the turn is already checked against TURN by `plans.facts`), read through the job's directory descriptors like `_billed` (503 on a read error, 409 when `usd_complete` is false), reconciled with `reconcile_ledger`. Remaining = cap - billed.
- Exposure of the card = remaining (so the day's money counts the worst case, like patch_read_run). `audited` counts it for 24 h from the `attempt` line; the action is added to the THREE hard-coded tuples that name the money actions (`chat_apply.audited`, `chat_actions.exposure_of`, `chat.py` audit `usd`): a test per tuple fails when it is missed (the exposure would silently become 0).

## 4. Limits

At most `READS_PER_DAY` (= 2, the constant `patch_read_run` already uses) confirmed starts per job per 24 h, counted from the audit by this action's OWN counter (`action == "examples_read_run"`: a patch run does not count here, nor this one there). A run in which no model call succeeded does not count. A run is the window from one `confirm` audit line of the job to the next one for the same job (or now); it is failed when `examples_read_ledger_<turn>.jsonl` holds no `llm_call` with status `ok` timed inside the window. (The examples ledger has no run-start event; no CLI change is made for this.) `examples-read-run` itself refuses a cap above 2 and an unknown reader pair.

## 5. Where the button is

- `accept.state(job)`: when the refusal is the "read" gate AND the card would build now (including `check_cap`, as `plan_accept`'s state does), it returns `{action: "examples_read_run", why: <the sentence>, stage: [], needs: [], ack_items: []}` (the keys the page reads stay); else `{action: None, why}` as before. Only the "read" gate offers it (not busy, key, queue). It renders each item's bundle once more per GET of the approve view: accepted. The refusal sentence of chat_accept.py:48 changes its tail to: "press Run the number readers, or accept their concerns in writing in the terminal (argus examples-accept)".
- The sentence at chat_plan.py:240 (the money step, a queue that is approved) is NOT changed: there the readings are the terminal's or the button's, and the button's state is the Accept panel's.
- app.js: `buildAcceptPanel` shows, for `acc.action === "examples_read_run"`, the why text and a button that does the usual prepare (card with the money) then confirm. The page places for the action: the label map (~338), `CAP_KEY` (~342) to `remaining_usd`, the after-confirm note (~433: not "The result is in the issue list"), and the reload list (~516). After a confirm the page reloads the steps (the run takes minutes; the spawner reports busy meanwhile).

## 6. What it never does

No model text reaches the foreman; the card carries only harness numbers and ids. No new money path: a confirm is one CLI process with a hard cap. It never accepts a concern by itself: acceptance is the separate action of section 9, with the human's own typed reason. It never starts for a text-only PRD, for a plan with a queue, or while the writer works.

## 7. Tests (strict lane: spec review, build, mutants once, precheck, verify_at)

Prepare: each refusal above, including: a queue exists and is PENDING (builds) vs APPROVED (refused); an item with two fresh readings including a concerns alone (refused "nothing to read"); a damaged note file or a `tidak_terbaca` item (refused); the card lists only items with a non-empty ask; the daily limit at prepare and at `state`; the cap spent; remaining below one call. Card: fields incl. `turn`, `folder_sha`, `reader_ids`; billed from the turn's own ledger (two turns: the last one); incomplete ledger refused. Confirm: argv exact (`--all`, `--cap-usd`, `--via ui`, the reader key (differs from the code key in the test), `--yes`, `--` then the job); audit `attempt` line with `usd`; the exposure in the day's total at all three tuples; a new writer turn between prepare and confirm is 409 `card`; a second confirm while busy refused; the limit after 2 confirms; a failed run (no ok `llm_call` in the window) not counted; a patch run on the same audit not counted. State: offered only for the "read" gate and only when the card builds; the page's keys stay. Page (string tests on app.js and a Playwright check on the real CSS): the button shows only for that action; no "undefined" fact; the note and the reload after a confirm.

## 9. `examples_accept` (Rev 2): the human's written acceptance of the readers' concerns, from the chat

Why. What happened on 2026-12-10 (job j20261210_054626_7981): two readers per item, `concerns` on all five, every concern of one kind ("the numbers come only from the writer's text": layout constants such as 240px, 768, 3 and 10 entries). Accept plan then refuses until each item is `ok` or accepted; `argus examples-accept` was the only way. It stays a human's act: a model never accepts, the foreman never fills the reason.

What it is. `examples_accept`, in `router/chat_apply.py`, two steps. Params: exactly `{job, reason, items}` where `items` is the list of item numbers the human ticked (default: all that qualify). It runs `argus.py ... examples-accept --item N --bundle-sha B --concerns-sha C --reason R -- JOB` once per ticked item, one after the other (no key, no money), through the same synchronous runner `job_reject`/`job_abandon` use; the first failure stops the rest and is shown with what was done.

Prepare refuses (409 unless said): not a PRD job (404); text-only; state not AWAITING_HUMAN; spawner busy; a queue that is APPROVED; no item qualifies. An item qualifies exactly as `examples-accept` decides it (`ers` pair of fresh readings of the current bundle with a concern among them, `--show` rules: the same function, never a second copy), and an item already accepted or `ok` is not listed. `reason` is the human's own words, 10 to 500 characters, scrubbed, never prefilled (not from the foreman's proposal either: `SOURCE_KEYS` on this action are refused). The page asks for a tick "I read the concerns of the items listed" before confirm, like the existing `ack` tick.

Card: `{action, title "Accept the readers' concerns", job, turn, folder_sha, items: [{n, bundle_sha12, concerns_sha12, concerns: [{reader_id, sources, note}]}], reason, label, note}`. Each concern note is model text: scrubbed, cut at 500, shown as text only (createTextNode), labelled "written by a model reader". The digest binds `turn`, `folder_sha` and, per item, the two full shas, so a bundle that changed between prepare and confirm (a new writer turn, an edited issue) is a 409 `card`; the CLI checks the shas again.

Audit: an `attempt` line with the items and `reason_sha256` (the reason only as a hash, as `code_apply` does); `usd` 0. The exposure is 0: it is not in the three money tuples of section 3. It is NOT counted in the readers' daily reads.

What the foreman and the topic steps see. Nothing new: the accepted state is read from the job like any note. The accept reason text is never put in the foreman's context.

What it never does. It never accepts for an item without a fresh pair; never accepts a concern about the patch (the patch reader's `accept-concerns` is code_apply's own); never runs while the readers run; one confirm is one decision of one human for the ticked items, and the card says "this applies to every item listed".

Flow in the Accept panel (`accept.state`): no readings -> `examples_read_run` (section 5); concerns that qualify -> `examples_accept`; all `ok` or accepted -> `plan_accept` as before. A state with both unread and concern items offers the read first (the human decides the concerns once the readings are in).

Tests (strict lane): prepare refusals above; the qualifying list equals `examples-accept --show`'s (same items, same shas) in a fixture of mixed items; a reason of 9 or 501 characters refused; a reason from a proposal (`source_job`) refused; scrub and cut of notes; digest 409 after a bundle change; argv exact per item and the order; a failing first item stops the rest and reports it; audit line has `reason_sha256` and no reason text; exposure 0; the foreman's steps never contain the reason; the page: the card shows the notes as text, the tick is required, the button needs a reason; end to end with `accept.state` going from `examples_accept` to `plan_accept` after the confirm.

## 8. Not in this change

Reading of a single item (`--item N`); running the readers automatically at the end of a PRD turn (a later choice: the reader is cheap, but the foreman's "auto" rules are not touched here); accepting concerns for the patch reader.
