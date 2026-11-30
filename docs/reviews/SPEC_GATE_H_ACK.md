# SPEC_GATE_H_ACK: an issue of a queue approved from the chat does not need an example of new behaviour again at the install card (F58), Rev 0

Status: draft for review (2026-11-30). Atha: "Gass bro" on "perbaiki gerbang (h) untuk issue antrean". Lane: strict (it relaxes one condition of the install card that `code_apply` refuses on).

## 1. What happened

PRD queue `q20261130T160845Z-c00a`, issue 1 ("show the number of counted transactions") had no example of new behaviour. At "Run queue" (`queue_go`) the card made Atha tick "I accept: issue 1 has no example of new behaviour, so the machine cannot check its numbers", and the server refused the confirm unless the ack named exactly those issues (`chat_plan.py:241-247`). Later the install card refused the same issue through condition (h) ("tidak ada contoh untuk perilaku yang baru; pernyataan 'tanpa angka yang diperiksa mesin' belum tercatat di kartu rencana"), because (h) does not read that acknowledgement. The patch was installed from the terminal (twice now, for two different gates). The comment in `approve_code.py` says the stated "no numbers checked by the machine" "is not recorded anywhere yet"; the queue approval is where it is made.

## 2. What exists (read from the code)

- `chat_plan.py` `go_facts`: `need_ack = [i["n"] for i in cf["items"] if i["warning"]]` (an item's `warning` is set when it has no `after` or `whatif` example or the writer gave `no_examples`, approve_cards.py `_item`); `build_go` refuses unless `ack == ",".join(need_ack)`; the confirm runs `argus queue go Q --sha S --via ui [--reason-file F]`; the ack itself is only in the card digest, not in `queue.json` (`approved` = `{actor, at, by, sha, via}`; `reason` only when typed) and not in the chat audit line (digest, usd, queue).
- `queue go --via ui` records `approved.via == "ui"`; `Steps.facts` already relies on it ("approved from the chat", chat_t4b.py:77-78) and `approved.sha == rq.list_sha(q)` (the list that was approved is the list that is there).
- Install card (h) (approve_code.py, F52 text): unreadable block or an unshowable new-behaviour example: False; at least one `after`/`whatif`: True; standalone job: None; else (an item of a PRD queue with no new-behaviour example): False ("tidak ada contoh untuk perilaku yang baru ...").
- `argus apply` uses the examples chain `er.chain` and the readers, not the card's (h).

## 3. Design

**3.1 One more branch, same place.** In the last branch of (h) (a queue item with no new-behaviour example): when the queue the job is an item of was approved from the chat, (h) is `None` (not applicable, does not close C) with the fixed text "tidak berlaku: issue antrean tanpa contoh perilaku baru; antrean ini disetujui dari chat dan Anda sudah menerimanya di Run queue" (plus the F52 suffix for unshowable `same` examples). "Approved from the chat" = the queue's `approved` record has `via == "ui"` AND `approved.sha == rq.list_sha(q)` AND the queue is not closed, read from the queue file the examples chain already matched (the item's queue). Otherwise (h) stays False as today.

**3.2 Why that is the person's acknowledgement.** `queue_go` from the chat refuses unless the ack names every issue with a warning, and a warning is exactly "no new-behaviour example" (the same test as (h)'s last branch); the list sha binds the approval to this list of issues (`issue_sha256` of each item, so the item's warning cannot change after the approval). So a chat-approved queue with a matching list sha means every such issue was ticked.

**3.3 What does not relax.** A queue not approved from the chat (terminal `queue go`, no `via`): (h) False as today. A changed list (sha mismatch), a closed queue, an item that is not bound to its issue/commit/repo, an unreadable block, an unshowable `after`/`whatif` example, a standalone job (None as today), the readers, the sha, every other condition.

**3.4 Plumbing.** `examples_read._chain` returns, on the "no new-behaviour example" outcomes of a queue item, the field `chat_approved` (bool) computed as in 3.1 from the matched `q`; `approve_code` (h) reads `res.get("chat_approved")`. `argus apply` ignores it. No new storage, no CLI change.

## 4. Rules

1. The relaxation is exactly: an item of a PRD queue that was approved from the chat with its list sha intact needs no new-behaviour example at the install card, because the person accepted that at `queue_go`.
2. The text says where the acknowledgement was given.
3. Everything else about (h) is unchanged (F52 text, the defect branch, the standalone branch).

## 5. Tests and mutants (outline)

`tests/test_approve_code.py` (queue helpers `make`, `_queue_without_prd`, `t4.queue`-style files): an item with only `same` or no examples in a queue with `approved.via == "ui"` and a matching list sha: (h) None with the text; same with `via` absent: False; sha mismatch: False; closed queue: False; item not bound: unchanged; an unshowable `after` still False; standalone unchanged None; the F52 suffix still shows; `chat_approved` absent when the job is not an item. `tests/test_examples_read.py`: `chat_approved` per case. Mutants: `via` not checked; sha not checked; closed not checked; `chat_approved` true for every queue; (h) True instead of None; the defect branch reordered after the ack branch; standalone branch skipped; text missing.

## 6. Open questions for the reviewer

1. Is `via == "ui"` plus the list sha enough evidence that the ack was given (a terminal `argus queue go --via ui` passes `--via ui` too, so the ack tick could be skipped there)? Is a durable record needed (`queue go --ack-items`, stored in `approved`), and if so how to treat queues approved before it existed (this one)?
2. Does anything else read (h) or `_chain`'s result in a way this field disturbs (`argus apply`, the control UI, `status`)?
3. Is the (h) None the right value (not True), and what does the card's "open" flag do with it?

---

# Rev 1 (2026-11-30): after the Opus review (NO-GO on Rev 0, seven findings accepted)

1. **Fact (1, 4).** The tick at the real queue's `queue_go` was for "1,2": both issues have `warning` (neither has an examples block). The ack is only in the card digest; the audit line holds digest, usd and queue; `execute` never passed it.
2. **A durable record (finding 1).** `queue go` takes `--ack-items N[,N]` (distinct ints 1..number of items, sorted; anything else is refused before anything is approved) and stores it as `approved.ack_items`. The chat's `build_go` returns the ticked list in its run params and `execute` passes `--ack-items`. A terminal `queue go --via ui` without the flag stores no list, so it acknowledges nothing.
3. **The rule (findings 1, 2, 3, 5).** `examples_read._chat_acked(q, it)` is True only when the queue has a `prd`, `approved` is a dict with `via == "ui"` and `sha == list_sha(q)`, the queue is not closed, and either `it.n` is in `approved.ack_items` (a list of ints) or the queue is one of `LEGACY_ACKED` (the three chat-approved queues made before the list existed: `q20261125T074538Z-310a`, `q20261126T131125Z-33b8`, `q20261130T160845Z-c00a`; each has a matching chat `queue_go` confirm line; exact ids, no date cutoff, and only when no list is present). It never raises: any exception is False (a damaged queue must not make `argus apply` refuse an item that passes today). It is computed AFTER the check that the job's issue is the queue item's issue (sha), and every later return of the chain carries `chat_acked` and `chat_acked_item`.
4. **(h).** `None` (not applicable; it does not close the card) with "tidak berlaku: issue antrean tanpa contoh perilaku baru; Anda menerimanya di Run queue (antrean disetujui dari chat, issue N tercatat)" (+ the F52 suffix) only in the queue-item last branch and only when `chat_acked is True` and `item["examples"]` is a list (a withheld block stays False). The defect branch (unshowable `after`/`whatif`, unreadable block) and the standalone branch keep their place and meaning.
5. **Not touched.** `argus apply` reads only `applicable/ok/kind/standalone/why` of the chain; the extra keys change nothing there. The plan card, the CLI otherwise, the daily-cap scans.
6. **Docs.** The `approve_code.py` comment, AGENTS.md (the chat paragraph) and this spec now say where the acknowledgement is stored.
