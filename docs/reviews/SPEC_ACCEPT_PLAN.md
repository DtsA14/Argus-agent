# SPEC_ACCEPT_PLAN: one "Accept plan" card, and the next issue starts by itself (Rev 0, 2026-12-01)

Status: Rev 0, written by Claude, for the Opus review (strict lane: money path). Atha's order (2026-12-01): "Accept plan" beside "Prepare reply" in the PRD step; one card does `prd_approve` + `queue_go` + the start of issue 1's drafter; issue N+1 starts by itself once issue N is installed; **every draft approval stays Atha's** (his bulking-app nav-tab case). It merges with F54 stage 2 (`SPEC_FOREMAN_PRD_STEPS.md` Rev 1 items 2 and 8: node keys, confirm hook, typing guard) because the card is drawn inline in the step.

## 1. What exists today (read from the code, 2026-12-01)

- `prd_approve` (`router/chat_plan.py` `build_approve`, `execute`): `argus prd approve DIR --sha S`; no money; makes a PENDING queue from exactly the folder of the last turn.
- `queue_go` (`build_go`, `execute`): `argus queue go Q --sha LISTSHA --via ui [--ack-items ..] [--reason-file ..]`; the money; the server enforces M8 (two agreeing readings per issue with calls), the ack of issues with no example of new behaviour, the typed reason when cost ratio >= 3.0 (`RATIO_REASON`), and the daily cap (`check_cap`, exposure = `queue_usd`).
- `queue_step` (`router/chat_t4b.py` `build_step`, `execute`): `argus queue step Q --item N --via ui --key-file K --yes` spawned in the background; only for a queue approved via ui; exposure 0 inside 24 h of the approval, else one job cap (K4 = A).
- `draft_approve` (`build_approve`): the human approves each draft; unchanged by this spec.
- `code_apply` (`chat_apply.py`): the install of an issue's patch; the queue then sees the item as applied (`_applied_commit`, `queue.step`).

## 2. The new action `plan_accept` (one card, three commands in order)

`prepare {action: "plan_accept", job, ack?, reason?}`; the client sends only the PRD job id, and `ack` / `reason` only when the card says a machine flag asks for them (same rule as `queue_go`). The server reads everything else.

**Stage table (computed on the server, at prepare and again at confirm).**

| State of the plan | Commands the confirm runs |
|---|---|
| PRD job AWAITING_HUMAN, no queue from this folder | 1 `prd approve` -> 2 `queue go` -> 3 `queue step --item 1` |
| the queue from this folder exists, PENDING (an earlier Accept stopped after command 1 or the terminal approved the plan) | 2, 3 |
| queue approved via ui, item 1 has no job | none: this is the existing `queue_step` card; `plan_accept` refuses 409 "already accepted" and the page shows that card |
| anything else (queue approved from the terminal, CLOSED, busy, superseded folder, more than one queue) | refuse with the same gate words as `build_approve` / `go_facts` |

**The card** shows what the human must read, once: the request (as `request_fields`), the summary, every issue with its calls, warning and number reading, the money (`queue_usd`, `job_cap_usd`, per-issue ratio text), the flags (`Plan.flags`) first, the ack ticks and the reason box when needed, and three plain lines: "1. approve the plan, 2. release up to $X for the queue, 3. start the drafter of issue 1 (up to $Y)", and "**You still approve every draft yourself, and install every patch yourself. The next issue starts by itself when the previous one is installed (section 4).**"

**Prepare facts that do not exist before command 1.** The queue's `list_sha` and its `approved` record do not exist before `prd approve` runs, so the card cannot show them. The card binds instead: PRD job, folder sha (`turn.folder_sha`), `max_usd`, issue count, `ack`, `reason`, per-issue (n, title, calls, warning, read), the commit, the auto-next flag (section 4). The confirm token digest covers all of these (never the list sha).

**Confirm (server).**
1. Recompute the card (`facts`, stage table, `card_facts`, flags, need_ack, need_reason from the turn alone: `each = max_usd / items`, the ratio, `RATIO_REASON`) and compare the digest; any difference: 409 and nothing runs.
2. `check_cap` with exposure = `queue_usd` (the same figure `queue_go` counts); one audit line before command 1 runs (section 6).
3. Run command 1 (if the stage needs it) through `Plan.execute("prd_approve")`; read the new queue id from its output (`NEW_QUEUE`) and, independently, find the queue by `queue_of(f)`; require `queue.prd.sha == card.folder_sha`, `to_nano(queue.max_usd) == to_nano(card.max_usd)`, `len(items) == card.issues`. Mismatch: stop, report "plan approved, queue made but it is not the plan shown: nothing was released".
4. Run `go_facts(job)` again against the real queue (all M8, ack, reason, list-sha-readable gates) and then `Plan.execute("queue_go")` with `sha = rq.list_sha(q)`. The CLI keeps its own gates. The new queue's list sha is derived from the folder the card was bound to, so it is not a fresh decision of the client.
5. Only if command 2 returned 0: spawn command 3 exactly as `Steps.execute("queue_step")` does (`argus queue step Q --item 1 --via ui --key-file K --yes`, background). Before it, run `Steps.build_step({"queue": q})` for its refusals (money for the drafter attempt, busy, key). A refusal here is NOT an error of the card: the money is released, the drafter is not started, the response says so and the page then shows the ordinary "Start issue 1" button.
6. The response lists each command's result: `{approved: bool, queue: id, released: bool, started: bool, stopped_at: "approve"|"go"|"step"|null, why}`. The page shows it in plain words; a stop in the middle leaves the files in a state the stage table handles (pressing Accept again resumes from the right command). No command is ever run twice for the same state: the stage table is the only source.

**No model and no new key for commands 1 and 2** (as today). Command 3 uses the drafter key exactly as `queue_step`.

## 3. Why one card is not weaker than three

Each of the three old cards keeps its gate on the server; `plan_accept` calls the same builders and the same CLI. What it removes is two taps, not a check. What the human does NOT see before commands 1 and 2 (the queue file) is derived from the folder the card bound. The one new property is that the queue's `list_sha` is read after the plan was approved in the same confirm; the reviewer must check that this cannot be used to release money for a list the card did not show (finding target: step 3 and 4 of section 2).

## 4. Auto-next: "issue N+1 starts by itself after issue N is installed"

**Consent.** `plan_accept` carries a tick (default ON, shown in plain words on the card: "start the next issue by itself after each install; I still approve each draft"). The chosen value goes to the queue as `approved.auto_next = true|false` through a new flag of `argus queue go` (`--auto-next`, accepted only with `--via ui`), stored in the queue file under `approved` and covered by `list_sha`? **No**: it is not part of `list_sha` (the list is the issues and money); it is part of the approval record, like `ack_items`.

**Trigger.** After `code_apply` confirms and its CLI returns 0 for an item of a queue with `approved.auto_next == true`, the chat server (same process, same function that finished the apply) calls `Steps.build_step({"queue": qid})` and, only if it returns a card and `check_cap(card)` passes, runs `Steps.execute("queue_step", ...)` for that item. Conditions that must all hold, otherwise it does nothing and says why in the audit (`auto_step skipped: <gate>`):
- the queue is approved via ui, not closed, `auto_next` true;
- the item just applied belongs to that queue and the next item is the one `build_step` finds (no skipping, no choosing);
- inside the 24 h window of `approved.at` (outside it a step counts one job cap in the daily cap, K4: an unattended start must not spend that; the page shows the ordinary button);
- the daily cap has room for `exposure_of(card)` (0 inside the window);
- the spawner is not busy for the queue or the job.

**What auto-next never does:** approve a draft, apply a patch, retry or redraft, pass any option, choose an item, start from a terminal apply (only an apply confirmed in the chat triggers it; a terminal apply leaves the ordinary button), restart after a server restart (nothing is queued in memory: a missed trigger shows as the ordinary "Start issue N" button).

**Stop conditions (kill switch).** `queue close` or `queue stop` (terminal) makes `build_step` refuse; `auto_next` can also be switched off from the card of the queue by a new confirmed action? **No, out of scope**: close from the terminal or just do not press install.

**Money.** Auto steps are inside the money `queue_go` already released and counted; exposure 0 in window. A drafter attempt that fails is the existing retry path (`queue retry`, terminal) and never auto.

## 5. Page (F54 stage 2 merged)

- The PRD step shows **Accept plan** beside **Prepare reply** while the stage table says `plan_accept` is possible; the action is offered from the same builder (`Plan.state` extended with `plan_accept`: it calls `build` and `check_cap`; it never raises).
- The card is drawn inline in the step with the existing card renderer and its confirm/prepare buttons; the old Plan card and Queue card stay in the Queue view (nothing removed in this spec).
- F54 stage 2 rules: node key for the inline plan block = (PRD job, state, last turn, folder sha12, queue id, queue state, approved); a redraw is skipped while an inline input (ack tick, reason box, reply box) has focus or text; the confirm hook knows `plan_accept` next to `prd_approve`, `queue_go`, `queue_step`, `draft_approve`, `prd_reply`. No HTML sink, no storage (AGENTS.md chat rules).
- After Accept, the topic shows issue 1 as a step (existing F54 stage 1 steps); the human's next act is the existing draft approval card.

## 6. Audit and the daily cap

- A new action name `plan_accept` with its own audit line before command 1 runs (job, queue if known, usd = `queue_usd`, `ack` list, reason hash only, auto_next). The cap's net (`Plan.audited`) today reads lines with `action == "queue_go"`; it must read `plan_accept` lines too, otherwise the audit net undercounts: the review must check every reader of `queue_go` audit lines (`chat.py:482`, `chat_plan.audited`, `chat_actions` pending list) and `exposure()` (which reads the queue directories, so it already counts a queue approved via ui whatever started it).
- `auto_step` has its own audit line (queue, item, usd 0, `auto: true`) written before the spawn.
- `a.pending.append(("go", queue))` as `Plan.execute` does for `queue_go`, so the cap counts the money while the directory has not caught up.
- The actor recorded in the queue/job logs for command 3 started by the trigger is `ui` and the log line says `auto` (new `--auto` marker of `queue step`, accepted only with `--via ui`; used in the log and `item.actor`).

## 7. CLI changes (PR1)

- `argus queue go ... --auto-next`: only with `--via ui`; stored as `approved.auto_next`; refused otherwise (message like the other `--via` rules).
- `argus queue step ... --auto`: only with `--via ui` and `--item`; recorded in the log line; no change of behaviour.
- Tests: the flags are refused without `--via ui`; `approved.auto_next` is stored and read; old queues read as false.

## 8. Tests that must fail when the guarantee breaks (mutation-checked)

1. `plan_accept` cannot run commands out of stage-table order; a stop after command 1 leaves a PENDING queue and a second press runs only 2 and 3.
2. Digest: a changed folder sha, money, issue count, ack, reason, auto_next or flags between prepare and confirm gives 409 and no process.
3. The queue found after command 1 must equal the card (folder sha, money, issue count); each mismatch stops before `queue go`.
4. `go_facts` gates hold inside `plan_accept`: no two agreeing readings, missing ack, missing reason at ratio >= 3, daily cap exceeded: 409 before command 1 (checked at prepare and confirm; a gate that only appears after command 1 stops before command 2 and the response says so).
5. The daily cap counts `plan_accept` (audit net and pending); two Accepts in a day against the cap behave like two `queue_go`.
6. Command 3 refusal (key missing, drafter money, busy) leaves the money released and reports `started: false`; no retry loop.
7. Auto-next: starts the next item only after a chat-confirmed `code_apply` of the previous item, only for `auto_next` true, only in window, only when `check_cap` passes, never for a queue not approved via ui, never twice for the same item (spawner busy, item already has a job), never after close; a terminal apply or a restart triggers nothing.
8. No auto path calls `draft_approve`, `code_apply`, `queue retry`, passes `--max-usd`, `--web`, `--reference-patch`, `--max-iterations`, or accepts a client-chosen item, job or sha.
9. Page: Accept plan button appears only when the server's state says so; the inline card keeps typed text across a redraw; the confirm hook exists for `plan_accept`; hash pins of `chat_static` updated.

## 9. AGENTS.md and spec amendments (same PR as PR2)

- AGENTS.md "Chat app": the chat's approvals now include `plan_accept` (the composite of `prd_approve`, `queue_go` and the first `queue_step`, one card, the client sends the PRD job id and the flags the card asks for) and `auto_step`, the **second and only other exception** to "no route spends or starts a process without prepare and confirm": it starts the drafter of the next item of a queue the human approved via the chat with `auto_next`, only right after a chat-confirmed `code_apply` of the previous item, only in the 24 h window and the daily cap, with the one fixed argv of `queue_step`. Flag any other trigger, any auto approve of a draft or apply, and any client-chosen parameter.
- SPEC_CHAT_T4A / T4B / FOREMAN_PRD_STEPS: one line each pointing here.

## 10. PRs (strict lane: Opus review of this spec; build; mutants once; precheck; `verify_at`)

- **PR1 (CLI):** `queue go --auto-next`, `queue step --auto`, tests.
- **PR2 (chat server):** `router/chat_accept.py` (builders, stage table, execute, trigger), wiring in `chat_actions` (ACTIONS, WAITING_ACTIONS, build, execute, exposure_of, audit readers), `Plan.state` extension, AGENTS.md amendment, tests, mutants.
- **PR3 (page):** the inline Accept plan card (F54 stage 2 items), tests, hash pins.

## 11. Decisions for Atha

| | Question | Claude's proposal |
|---|---|---|
| A1 | Is "start the next issue by itself" ON by default on the Accept card? | ON, with a visible tick; you still approve every draft and every install. |
| A2 | After the 24 h window of the approval, should auto-next stop (the ordinary button counts a job cap)? | Yes, stop; the ordinary button stays. |
| A3 | Should a terminal-installed issue also trigger the next start? | No (only an install confirmed in the chat), to keep the one trigger easy to audit. |
| A4 | Switch auto-next off after the fact without the terminal? | Not in this spec; `queue close` or simply not installing stops it. |

---

# Rev 1 (2026-12-01): after the Opus review (GO WITH CHANGES, 3 blockers, 3 major, 4 minor; all accepted). Rev 1 overrides Rev 0 where they differ.

1. **Auto-next is a flag of the confirmed install, not a trigger in the server (blocker 1, option A).** There is no "trigger in the apply confirm path": `code_apply` is a background child (`chat_apply.py:427`), its exit is only seen by `Spawner.reap()` (also from GETs). So section 4 is replaced: `argus apply ... --then-step` (only with `--via ui`, `--key-file`, `--yes`, like `approve --then-read-cap-usd`). After the commit succeeds, the apply process itself calls `rq.step(qid, via="ui", item_n=n+1, auto=True)` under the queue lock. The CLI checks, strictly: queue `approved.via == "ui"`, `approved.auto_next is True` (never truthy), not closed, `approved.at` inside 24 h, the item applied is of that queue, and `n+1` is the next item. Any miss: the apply still succeeds, nothing starts, one log line says why. The install card (`build_apply`) shows "then issue N+1's drafter starts (up to $Y)" when the CLI would pass those checks, and its digest binds `then_step`, N+1 and the drafter cap. The chat passes `--then-step` only from that card. A terminal apply has no flag, so it starts nothing (A3). There is no second exception in AGENTS.md: the start is part of a confirmed card. The AGENTS amendment is "`code_apply` may carry `--then-step`, only from its card".
2. **Audit and cap for `plan_accept` (blocker 2).** (a) A second audit line is written before command 2, once the queue id is known: `{action: plan_accept, attempt: "go", job, queue, usd: queue_usd, reason_sha256, ack, auto_next}`; if the write fails, stop before command 2. (b) `Plan.audited` also reads `plan_accept` lines with `attempt == "go"` (counted even if `go` then failed). (c) `a.pending.append((now, ("go", q), queue_usd))` right after command 2 returns 0 or times out, before command 3. (d) Command 3 is wrapped: any exception becomes `started: false`; the confirm never raises after the money is released. (e) `chat.py` audit of the `ok` line carries `queue`, `usd`, `released` for `plan_accept`. (f) `exposure_of(plan_accept) = queue_usd`. (g) No `check_cap` inside the same confirm after line (a) (it would count the queue twice).
3. **Bind what the queue takes from config (blocker 3).** The card binds `job_cap_usd` (`ri._settings(cfg)["code_max_usd"]`), the drafter cap (formula of `chat_t4b.py:128`), `environment`, the repo realpath and the commit. After command 1 require equality of `job_cap_usd`, `environment`, repo realpath, `jobs_dir == realpath(a.jobs_dir)`, `prd.dir == folder`, `base_commit` starts with the card's commit, plus folder sha, `max_usd` (`to_nano`), issue count. Any miss stops before command 2. Before command 3 compare `build_step`'s `job_cap_usd` and `drafter_cap_usd` with the card's; a difference gives `started: false`.
4. **Command 2 is `build_go`, not `go_facts` (major 4).** Call `plans.build_go({job, ack, reason})` with the card's values and run `Plan.execute("queue_go", go_card, go_rp)`; require `go_card` `queue_usd`, `job_cap_usd`, `issues`, `flags` equal the Accept card's.
5. **Digest (major 5).** The card and digest carry `stage` (the command list): a terminal `prd approve` or `queue go` between prepare and confirm gives 409. When the stage starts at 2 the queue exists, so `queue` and `list_sha` are bound as `queue_go` does. `auto_next` is a request param `"1"` or `"0"` only (`chat.py` `PARAMS`, values are strings); AGENTS names it as the one client choice allowed here (it narrows, never widens).
6. **Strict reads (major 6).** `approved.auto_next is True`. `--via ui` is self-declared at a terminal (known T4A limit, AGENTS:73); the spec says so.
7. **Minor.** The in-window cap check is bookkeeping (extra 0 returns at once, `chat_actions.py:1487`); the real gates are the 24 h window, `via == ui`, not closed, busy, `build_step`. There is no `queue stop`: removed from section 4. Page: the confirm hook (`app.js:491`) gets `plan_accept`, `prd_approve`, `queue_go`, `queue_step`, `draft_approve` ADDED; the typing guard `reasonTyped` also counts a checked ack box and a changed auto-next tick; the page does not rely on the confirm response (two CLI runs up to 30 s each under `_SERIAL`): after a lost response it re-reads `Plan.state`. PR3 changes a money card: strict (hash pins), not advisory.
8. **PRs.** PR1 (CLI): `queue go --auto-next`, `queue step --auto`, `apply --then-step`, tests. PR2 (server): `router/chat_accept.py`, wiring, audit readers, install-card binding for `then_step`, AGENTS amendment, tests, mutants. PR3 (page).
9. **Mutants:** the Opus list of 24 (nine for `chat_accept`, audit and cap, and the trigger ones moved to `apply --then-step` in `scripts/argus.py` / `router/apply.py`) is the PR2 mutant set; run once after the review of the code.

Decisions A1-A4 stay as proposed (A3 now holds by construction).
