# SPEC_FOREMAN_PRD_STEPS: the PRD and its queue as steps of a topic (F54), Rev 0

Status: draft for review (2026-11-30). Atha: "Prd masih gw pake bro. Kalo queue digantikan langkah di topik juga gimana bro?" (2026-11-30), then "Ok f54".
Lane: strict (it places money forms: `queue_go`, `queue_step`, `draft_approve`, in a new view). The rule is the one of D and E: **no new authority**; every control, card, digest, typed reason and money check is the existing one, only its place changes.

## 1. The scenario

Today a PRD is a trip through four screens: the foreman proposes a PRD (`prd_new`), the writer talks in the PRD mode, the plan card and its buttons are in the Queue tab (Accept plan, Release money with a typed acknowledgement, Start issue N, Accept draft of issue N), each started issue is a code job whose draft, agent and patch readers are in Decisions, and the install card is another screen. With F54 all of it is the steps of the topic that proposed the PRD, as the issue flow already is (D, D2, E, F50). After it the Queue tab can leave the menu.

## 2. What exists (read from the code, to be verified by the reviewer)

- A PRD job (`kind: prd`, `router/prd_job.py`): states NEW, WRITING, AWAITING_HUMAN, WRITE_FAILED, BLOCKED, ABANDONED; turns in `prd-wN/` folders; the chat starts it with `prd_new` (audit `confirm` line with `source_job`, `source_turn` when it comes from a foreman proposal, F44) and replies with `prd_reply`.
- `argus prd approve DIR --sha S` (chat action `prd_approve`, router/chat_plan.py) makes a queue (`queues/q*/queue.json`) in PENDING; `queue.json` holds `prd: {dir, sha}` (the PRD folder), `items[]` (`n`, `issue_sha256`, `job`, `retries`, `actor`), `approved` (set by `queue_go`, with `via`), `closed`, caps (`max_usd`, `job_cap_usd`).
- `queue_go` (`argus queue go Q --sha S --via ui`) releases the money; the card asks for a typed acknowledgement and reason when a machine flag says so (router/chat_plan.py, the page's `planActions(id, d.t4)`).
- `queue_step` starts the next item (a code job through `queue step --via ui`) and `draft_approve` approves the item's draft (router/chat_t4b.py `Steps.facts`, kind `start` / `approve`); both refuse unless the queue was approved from the chat (`ap.via == "ui"`).
- Each item is a code job; its drafter, agent, progress lines, patch readers and install card are those of D, F50 and E (the automatic readers of D2 are for standalone `job_approve` only: an item's readers stay a manual card).
- The page shows the plan card (`GET /api/approve/prd/<job>`, `showPlan`, with `planActions` and `replyBox` for `prd_reply`) and the queue card (`GET /api/cards/queue/<id>`, `showCard`, with `stepActions(id, t4b)`).

## 3. Design

**3.1 The chain (server).** `topic_steps` also lists PRD jobs confirmed from a session of the topic (`prd_new` with `source_job` in the sessions, the same audit scan as `issue_new`). A PRD job's queues are the queues whose `prd.dir` lies inside that job's folder (read through the queues directory descriptors, at most QUEUES_PER_PRD = 3, newest first). A queue's items are its `items[]` with each `job` read as a code job (the code-step rules of D: state, cost, progress, readers, install). Steps are capped as in D (TOPIC_STEPS_MAX shared by the topic).

**3.2 The steps.**
1. **PRD step** (kind `prd`): fixed sentences per state (the PRD writer is working / the plan is ready, read it below / failed, you can reply / ended); `progress` while WRITING (F50, from the run's events); the writer's last message and questions as text with a reply box (`prd_reply`, as the issue step has `issue_reply`); `act: "plan"`.
2. **Queue step** (kind `queue`) when a queue exists for the PRD: PENDING (the plan is accepted, the money is not released), RUNNING (approved, items going), CLOSED; `act: "queue"` while something can be done.
3. **Item steps** (kind `item`, one per `items[]` entry, in order): "not started yet" (the next one has the start button), the code job's states with fixed sentences (drafting, draft waits, agent running, patch ready, applied, failed, retried), `progress` while running, and the same `install` inline card (E) when the readings are final.

**3.3 The controls are the existing ones, shown inline.** For `act: "plan"` the page draws, inside the step, the plan card of `GET /api/approve/prd/<id>` (a drawing function shared with `showPlan`, as `drawInstall` is shared) followed by the existing `planActions(id, d.t4)` (Accept plan, Release money with its typed acknowledgement and reason) and `replyBox`. For `act: "queue"` it draws the queue card's own block with the existing `stepActions(id, t4b)` (Start issue N / Accept draft of issue N). The page builds no request body of its own beyond what those existing functions build; the server's `next` verdict (`t4`, `t4b`) decides which button exists. An item's install is the E inline card; an item's readers are the existing manual `patch_read_run` card.

**3.4 No auto-prepare of money.** The cards of `queue_go`, `queue_step`, `draft_approve`, `prd_approve` come only by a tap on their own button (the plan card's and the queue card's existing buttons), never by themselves; only the issue flow's free-of-new-money cards (D) keep the automatic card. A card that prepares is shown with its own Confirm, MIN_DELAY and digest as today.

**3.5 The page keeps what the person is doing.** The inline plan, queue and install blocks use the per-drawing token and the keep-the-node rule of E (re-attached at a redraw, dropped when the step's state changes, on a leave, and after a confirm); the typed acknowledgement and reason of `queue_go` live in those nodes, so the 5 s progress poll never wipes them (the in-place update of F50).

**3.6 Queue tab.** After F54 is live and tried, the Queue entry leaves the ... menu (a later one-line change, Atha's go). Until then the Queue view stays as it is.

## 4. Rules

1. No new action or authority; no change to a digest, a token, MIN_DELAY, a cap, a typed reason, the `ap.via == "ui"` rule, or the daily exposure scan.
2. A queue not approved from the chat keeps its steps in the terminal (the server's own refusal): the topic shows it as "approved from the terminal" with no button.
3. A PRD job, queue or item that is not on the topic's audit chain is in no topic and stays in Jobs and the Queue view.
4. Text of the writer, the PRD and the issues is model text, shown as text with the labels the plan card already uses; titles come from the issue's first line, scrubbed and cut.
5. One hostile file costs its own step, not the list; every list is capped; files are read through descriptors, never a link.

## 5. Tests and mutants (outline)

Server: the PRD job from `prd_new` audit with `source_job` in the topic (and not from another topic, another action, a prepare line, a forged mention: the prefilter lesson of D), the queue found by `prd.dir` (and not a queue of another PRD), items in order with their code job states, `act` per state (PENDING, approved from the terminal, closed, next item start, draft waits, REVIEW_READY with final readings), progress for a running item, a hostile `queue.json` or issue file, the caps. Page (node): the plan and queue blocks drawn once and kept across a redraw, dropped on a state change, a late answer ignored, no money card by itself, the typed acknowledgement kept across the 5 s poll, the existing functions' bodies unchanged (pins of `prepare({ action: "prd_approve"...` counts). Mutants: a queue of another PRD listed; an item of another queue; `act` on a closed queue; a card prepared by itself for queue_go; the inline block rebuilt on a poll (typed reason lost); the plan inline without `planActions`; the token of a leave not reset; a forged `source_job` accepted.

## 6. Open questions for the reviewer

1. Is the `prd.dir`-to-job link exact (what do the real queues hold, are there queues with `prd: None`, can one PRD job have several queues, what does a retry or `--rebase` do to the link)?
2. Can `planActions`, `replyBox`, `stepActions` and the card drawing functions be shared with an `alive()` guard the way `installActions` was, without breaking the pins of tests/test_chat_ui.py, test_chat_ui_cards.py, test_chat_t4a.py, test_chat_t4b.py and the node smokes?
3. What re-render hazards does a typed `queue_go` acknowledgement meet (the poll, `pollManager`, a confirm card in the slot), and is the F50 in-place update enough?
4. Is the item state derivable from `items[].job` and the code job alone (retries, a job rejected, a job abandoned, the retry record), or does the queue's own state add a case?
5. What does the daily-exposure scan read for `queue_go`/`queue_step` and is it indifferent to where the page shows the card?

---

# Rev 1 (2026-11-30): after the Opus review (NO-GO on Rev 0, eight findings accepted); built in two stages

**Stage 1 (this build).** The steps (the PRD, its queues, the started issues of the newest queue), their states, sentences, progress, the writer's words and the PRD reply box are in the topic; the MONEY AND APPROVAL FORMS stay on the Queue view's own cards: a step's button opens the plan card or the queue card (`setMode("cards")` first, finding 6). **Stage 2 (later, own spec text and review)** draws those cards inline with the node-key, confirm-hook and typing-guard rules of findings 2 and 3 below. Atha's goal "everything in one chat" is reached in stage 2; stage 1 already shows where each PRD and queue stands.

1. **The act table (finding 1).** PRD AWAITING_HUMAN or WRITE_FAILED: `plan`; WRITING: none, with progress; others: none. Queue: PENDING: `plan` (the money is released on the PRD's plan card); WAITING approved from the chat (`approved.via == "ui"`) and the first not applied issue has no job or its draft waits (AWAITING_APPROVAL): `queue`; STOPPED approved from the chat: `queue`; approved from the terminal: none, the text says so; CLOSED, DONE, unknown: none. Item: never `job_approve`, `queue_step` or `draft_approve`; AWAITING_APPROVAL: none, the sentence sends to the queue card; failed or rejected states: none, with a fixed sentence; REVIEW_READY: `patch_read_run`, and `install` once the readings are final, only when the item is `bound`. Computed from files only (`cards._queue_rows`, `_derive`, `_item_job`), never from `plans.state`, `steps.state`, `draft_facts` or `check_cap` (no exposure scan per poll).
2. **Node keys and the confirm hook (finding 2, stage 2).** The plan node key is (PRD job, state, last turn, folder sha12, queue id, queue state, approved); the queue node key is (queue id, derived state, next item n, its job state); the server will send both as `key`. The confirm hook gets `prd_approve`, `queue_go`, `queue_step`, `draft_approve`, `prd_reply` (stage 1 adds `prd_reply`, whose box is in the step) and a redraw is skipped while an inline input has focus or text.
3. **The exact link (finding 3).** A queue belongs to PRD job J iff `cards._prd_job_of(q) == J` (the parent directory name of `prd.dir` is the job id and its grandparent is this jobs directory) and `cards._same_jobs_dir(q)`; no resolve of the queue's own path. Several queues per PRD job are normal (real data: 4, 3, 3): at most QUEUES_PER_PRD = 3, newest first, and only the newest one's issues are listed (older ones are a line each).
4. **An issue must be `bound` (finding 4).** An item whose job is not bound (issue sha, commit, repo as `cards._derive` says) shows "not an issue of this queue at this commit" and has no act; one code job is listed once per topic (`listed`).
5. **Caps (finding 5).** Issues of queues have their own cap ITEM_STEPS_MAX = 8 so the issue steps are not pushed out; an issue not started has no step of its own (the queue's text counts "N of M issues applied").
6. **Links (finding 6).** The buttons "Open the plan card" and "Open the queue card" call `setMode("cards")` first (`showPlan` and `showCard` return when the mode is not `cards`).
7. **No automatic money card (finding 7, corrects 3.4).** D already auto-prepares `job_approve` and `patch_read_run` (paid); F54 adds no act to `STEP_BODY`; `plan` and `queue` are never automatic.
8. **Foreman context and reply (finding 8).** Queue and item steps never enter `next_steps` or the foreman's jobs file; the reason field is never prefilled; the PRD reply lives only in the step's reply box (the body is `prd_reply`, the job and the typed message).

Real data check (read only): `_prd` on the real PRD jobs gives the plan step and the queues made from them (`fded`: 2 of its 3 queues, the third is of another jobs directory and is correctly left out).
