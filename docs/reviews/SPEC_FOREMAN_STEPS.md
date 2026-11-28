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
