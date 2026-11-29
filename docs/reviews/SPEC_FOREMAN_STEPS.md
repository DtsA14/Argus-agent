# SPEC_FOREMAN_STEPS: the steps of a topic, in its chat (F47 phase D), Rev 0

Status: draft for review (2026-11-28). Mockup: https://claude.ai/artifact/TqzGfNGUa2bCsUDt7A6fPL (screens 4 and 5).
Lane: strict for the server part (a new read endpoint, a new field on an existing money card); light for the page.

## 1. The scenario (what Atha does, end to end)

Atha opens a topic and talks with the foreman about a change in a repo. The foreman proposes an issue; Atha taps Prepare, reads, taps Confirm (the writer starts). Today he then leaves the topic, finds the issue in "New issue", answers the writer, starts the code job, waits for the draft, approves it, waits for the agent, reads the patch, applies: about 14 to 15 taps and five screens.

Target for D: **everything after the proposal is a list of step cards inside the topic**, each card shows the one next decision as a ready-to-confirm card. Atha's taps: 1 message and 5 Confirm (D2 later bundles the patch readers into the draft approval; E puts Apply in the chat).

Decisions Atha already made (2026-11-28): the draft approval stays a human step (the bulking-app case, a new nav tab nobody asked for); a clearer draft card is enough for now (no draft reader); the patch readers will run by themselves later (D2); polish of the panel (long titles cut mid-word, two topics with the same title) comes after.

## 2. What exists (read from the code)

- `next_steps(session)` lists research and PRD jobs a topic's sessions started (audit `confirm` lines with `source_job` in the topic's sessions). It skips `issue_new` on purpose (SPEC_FOREMAN_ISSUE_PREPARE rev 1.1).
- Since F44 an `issue_new` confirm records `source_job` (the foreman session) in the audit; an issue job names the code job it started in `handoff` (`job`, `via`, `at`).
- Cards that already exist and only need a button: `issue_reply`, `issue_start`, `job_approve` (draft approval of a standalone code job, `build_job_approve`), `patch_read_run`, `code_apply`. Each has its own prepare, its own digest and a five-minute token. No new authority is needed anywhere in D.
- The draft facts (`draft_facts`) already give the files the agent may change (`contract.scope.writable`), the validations, the flags (changed existing tests, leaks) and the agent cap.

## 3. Scope of D

D1. **Steps for issue and code jobs** in `next_steps` and in a new `GET /api/topics/<id>/steps`: for every issue confirmed from a session of the topic, the issue job (state, writer turn) and, through its `handoff`, the code job (state, draft, agent, readers, install). Each step carries: the job id, a kind (`issue`, `code`), the state, the recorded stage cost, one fixed sentence from the harness (as `step_hint` today, no model text), and **`next`**: the one action the person may take now (`issue_reply`/`issue_start`/`job_approve`/`patch_read_run`/`code_apply`) or null with a fixed reason. `next` is derived only from job state through the same predicates the cards' own builders use (one source: the builders refuse, so a wrong `next` can only produce a refusal, never an action).

D2-view. **The next card is shown prepared.** When a step with a `next` is on screen, the page asks the server to prepare its card (the existing prepare call, no side effect) and shows it ready to Confirm: the person taps Confirm, not Prepare then Confirm. A prepare is made when the step is opened, at most once per step and state, and again when the token has expired (5 minutes). Cost: one audit `prepare` line per opened step (already the case for any prepare).

D3. **A clearer draft card** (the card of `job_approve`): three plain blocks from the draft: "Will change" (writable files, the number of new tests and of existing tests changed), "Will not change" (protected paths from the profile, "every existing test stays as it is" only when the changed-tests flag is empty), and "The drafter's plan" (the contract's goal and criteria, labelled as written by a model). A fixed sentence says: if the plan adds something you did not ask for, do not approve. These are display fields added to the card; the digest covers them, and a test shows that every one comes from the draft file and never from the foreman.

D4. **The stage finished banner** (F41 a): while the topic is open the page polls the steps every 15 seconds (30 seconds hidden) and, when a step's state changes to one that needs the person (draft ready, agent done, patch readable), shows a banner "Step waiting: draft ready" and sets the tab title. Display only.

Not in D: the patch readers' automatic run (D2 spec), Apply in the chat (E), the budget gate (B2), polish of the panel.

## 4. Rules (what must stay true)

1. No new authority: D adds no action. A step's button only prepares a card of the existing action; its Confirm is the existing confirm with its digest, its token and its money check.
2. Steps are read from job files and the audit only; no model text reaches a step except inside the draft card's labelled "plan" block, which is the drafter's text, scrubbed and cut like the other card fields, shown as text.
3. A job belongs to a topic only through the audit chain (issue confirm with `source_job` in a session of the topic, then the issue's `handoff`). A job without that chain is not in any topic and stays in the archive list.
4. An unreadable or hostile job file costs its own step, not the list (as `next_steps` today). The list is capped (STEPS_MAX).
5. The page never derives `next` itself; it shows what the server says.
6. Two quick taps on Confirm start once (the existing confirm already guarantees this).

## 5. Tests and mutants (outline)

Server: steps for issue and code jobs in each state (table: state to `next`), the chain through audit and `handoff`, a job from another topic never listed, a forged `source_job` in another session's audit line, a hostile job file, the cap, the draft card's new fields come from the draft (a forged foreman text never appears), the digest changes when a field changes, `next` equal to the builder's own verdict (a refusal test per state). Page (node): the step list render, the prepared card shown once per state, a refused prepare shown as a note, the banner on a state change only, the title restored. Mutants: `next` for a wrong state, a step of another topic, the protected-paths block dropped, a model field in the digest.

## 6. Open questions for Atha (plain)

1. Prepared card on view (recommended: fewer taps, no money moves before Confirm) or a visible Prepare button as today?
2. Banner only when the page is open (display), or also a notification later (needs a PWA and HTTPS, big; not proposed now)?

---

# Rev 1 (2026-11-28): after the Opus review (NO-GO on Rev 0, all ten findings accepted) and Atha's answers

Atha: prepare the card by itself when the step is opened (answer 1); skip the notification (answer 2: the banner stays a display on the open page, no push). Rev 1 replaces sections 3 and 4 where it differs.

1. **The foreman never sees these steps.** D1 adds a separate `topic_steps(session)` with its own cap `TOPIC_STEPS_MAX`; `next_steps`, `parse_steps` and the foreman's jobs file stay as they are (a kind other than research or prd refuses the turn). No issue or code step reaches the foreman's context. Test: a topic with an issue step still takes a foreman turn.
2. **D3 uses what the draft has.** The contract is `{scope, validation, budget_profile}`; there is no goal or criteria. Plan block = `plan.steps`, `plan.risks` and `for_human` (model text, scrubbed with `scrub()` and cut, labelled). Will change = `scope.writable` and the count of `new_tests` plus tests appended to existing files. Will not change = `scope.protected` plus the repo's protected globs, labelled "the agent is blocked from writing these". "No existing test is changed" only when `changed_tests_n == 0` and no test is appended to an existing file, worded as what the drafter declared. The new fields are added in `build_job_approve` only; `draft_facts`, `_summary` and the `draft_approve` card (GOLDEN_CARD) stay as they are. The digest covers the new fields; tokens issued before the deploy are lost, which is fine.
3. **The chain is read through the checked handoff.** The code job is in a topic only when the issue is HANDED_OFF and `ri._handed()` (issue sha, commit and repo match) returns it; a recorded handoff while the issue is AWAITING_HUMAN is "start cut off". `via` is not required (a terminal start counts); the handoff fields are `job, issue_sha256, code_issue_sha256, at` and optional `via`. A job listed once. An issue confirmed but not on disk yet shows as "starting", not dropped. A topic's steps are read from the audit window, so an old topic whose lines left the 1 MiB window shows no steps (said on the page: "older steps are in the Jobs list").
4. **Prepare on view is bounded (money and audit).** Every prepare writes an audit line (a refused one too) and the cap checks read only the last 1 MiB. So: a prepare on view happens only while the tab is visible, at most once per (step, `next`, job state), never automatically again on expiry (an expired card shows "tap to refresh", and that tap prepares again), and a refused prepare is not retried for that state. At most 3 token slots are held by automatic prepares in all (the 50 slots are shared by all tabs, the oldest goes first). A test counts audit lines per hour with a topic left open (must be 0 after the first prepare of each state).
5. **`next` is the first builder of a fixed per-state list that does not refuse, evaluated when a step is opened, never on a poll.** Polls return state only (the page's existing poll, 30 s, not while hidden). States: issue AWAITING_HUMAN with an issue text: `issue_start` (button prepared on view); issue AWAITING_HUMAN without text, or any state needing typed input: a reply box (form step, not prepared); code AWAITING_APPROVAL: `job_approve` (needs the draft's 12 character sha: taken from the draft by the builder); code REVIEW_READY: `patch_read_run` until the readings are final, then the install card is E's (D shows "the patch is ready: Apply comes in the next step of the plan", a pointer only; `code_apply`, which needs a typed reason on concerns, is out of D). A step carries the `sha12` its builder needs.
6. **Confirm is armed late.** The page arms Confirm MIN_DELAY plus 300 ms after the card is shown on screen (not from the prepare), so a card prepared earlier cannot be confirmed the instant it scrolls into view.
7. **Every prepare redraws the whole card** from its own response. If the digest differs from the card shown, the page shows "the card changed" and arms nothing.
8. **Fixed sentences for issue and code jobs**: one table from (kind, state) to sentence with UNKNOWN as the fallback (WRITE_FAILED and DRAFT_FAILED are "can be retried from the terminal", AWAITING_APPROVAL "the draft waits for you", REVIEW_READY "the patch is ready", APPLIED "applied", HANDED_OFF is merged into its code step). Not `step_hint`.
9. **The reason of a step without `next` is a fixed sentence per `Refusal.gate`**, never the refusal's own text (it can carry draft text).
10. **Banner (D4) rides on the existing poll**; no extra polling, none while hidden; shown when the page becomes visible. Display only; no push.

Mutants added (Opus list, to write and run once after the review): other-topic `source_job` accepted; raw `handoff.job` instead of `_handed`; HANDED_OFF check dropped; `via == "ui"` required; steps leaking into `next_steps`; REVIEW_READY giving `code_apply`; `next = job_approve` when `draft_facts` refuses; `sha12` from the job state; reason = `Refusal.why`; protected block dropped or read from the profile; "no existing test changed" while `changed_tests_n > 0`; D3 fields added in `draft_facts`; a plan field popped before the digest; expired card re-prepared automatically; refused prepare retried on a poll; Confirm armed from the prepare time; new token drawn without redrawing the card; banner on any change; the steps cap removed.
