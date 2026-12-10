# SPEC_CHAT_EXAMPLES_READ, Rev 0 (2026-12-10)

Request (Atha, 2026-12-10): "Sambil bikin fiturnya biar bisa lewat chat". The number reader of a PRD item (`argus examples-read-run JOB --all`, Hy4 Flash then DeepSeek 1017, SPEC_EXAMPLES_READ_RUN) can only be started from the terminal. The Accept plan card refuses with "the numbers of issue ... have no two agreeing readings ... accept them in writing in the terminal" (chat_accept.py:48, chat_plan.py:240) and gives no way forward in the chat.

## 1. What it is

A fifth chat action `examples_read_run`, in two steps like the others (prepare shows a card with the money, confirm starts the CLI). It is `patch_read_run`'s twin for a PRD plan, and lives in `router/chat_apply.py` next to it. Nothing new is invented: same audit net, same daily exposure, same key slot (the reader key), same spawner.

Confirm runs exactly: `argus.py --jobs-dir D --queues-dir Q [--config C] examples-read-run --all --cap-usd CAP --via ui --key-file <reader key> --yes -- JOB`.

## 2. The card (prepare), refusals in this order

Params: exactly `{job}`. Refusals (409 unless said): the job is no PRD job (404); text-only PRD (`k2.REFUSAL`); state is not AWAITING_HUMAN; the spawner is busy for the job; a queue was already made from this plan (`plans.queue_of`); no item needs a reading (every item `read` in ok / tidak_berlaku / accepted: nothing to read); no reader key (`_need_reader_key`, 409 `key`); the reader's 24 h limit (see 4); the ledger of the job's number readings cannot be read or is not complete (`cap`); the cap is spent (`cap`).

Card: `{action, title "Run the number readers", job, items [n, ...] (the items the run will read: those whose read is not final), readers [two ids], cap_usd, billed_usd, remaining_usd, note}`. The note says: two models (not a person) read the numbers, what they say is not proof; the run stops by itself when a call would pass the cap; a reading that stands is not read again; if both ok, Accept plan opens.

## 3. Money

- Cap: `chat.examples_read_cap_usd` (default 0.30, at most 2.0, same sanity rules as `read_cap`); it is the TOTAL for the turn's readings, as `--cap-usd` says. Billed so far is the job's own ledger (`examples_read_ledger_<turn>.jsonl`, reconciled as `_billed` does). Remaining = cap - billed.
- Exposure of the card = remaining (so the day's money counts the worst case, like patch_read_run). `audited` counts it for 24 h from the `attempt` line; `chat.py` writes `usd` for this action like for the other three.

## 4. Limits

At most READS_PER_DAY (same constant as patch_read_run, 3) confirmed starts per job per 24 h, from the audit; a run in which no model call succeeded does not count (as `_failed_runs`, reading the examples ledger's `llm_call` events). `examples-read-run` itself refuses a cap above 2 and an unknown reader pair.

## 5. Where the button is

- `accept.state(job)`: when the refusal is the "read" gate, it returns `{action: "examples_read_run", why: <the sentence>}` instead of `{action: None}` when `build_read_examples` would be accepted now; else the sentence as before. The refusal sentence of chat_accept/chat_plan stays, and its tail changes to: "press Run the number readers, or accept their concerns in writing in the terminal (argus examples-accept)".
- app.js: `buildAcceptPanel` shows, for `acc.action === "examples_read_run"`, the why text and a button that does the usual prepare (card, with the money) then confirm; the label map of the action card gets a sentence for it. After a confirm the page reloads the steps (the run takes minutes; the spawner reports busy meanwhile).

## 6. What it never does

No model text reaches the foreman; the card carries only harness numbers and ids. No new money path: a confirm is one CLI process with a hard cap. It never accepts a concern (`examples-accept` stays terminal only). It never starts for a text-only PRD, for a plan with a queue, or while the writer works.

## 7. Tests (strict lane: spec review, build, mutants once, precheck, verify_at)

Prepare: each refusal above; card fields; items listed are only the unread ones. Confirm: argv exact (`--all`, cap, `--via ui`, key, `--yes`, job last after `--`); audit `attempt` line with `usd`; exposure counted in the day's total; a second confirm while busy refused; limit after 3 confirms; failed runs not counted. State: `accept.state` offers the action only when the card would build; refusal text mentions the button. Page (Playwright script or the existing app.js string tests): the button shows only for that action.

## 8. Not in this change

Reading of a single item (`--item N`); running the readers automatically at the end of a PRD turn (a later choice: the reader is cheap, but the foreman's "auto" rules are not touched here); accepting concerns from the chat.
