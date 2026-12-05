# SPEC (draft for the Opus read-only review): `redraft` of a queue item from the chat (2026-12-05)

## 1. Problem (seen in the POS run, 2026-12-05)
Issue 3 of the POS phase 3 queue ended `AGENT_FAILED` (`FAILED_ACCEPTANCE`, 3 attempts, $0.106) because the DRAFT was wrong: its contract demanded `min_tests: 19` of a file that has 13. No agent can pass that. The way out was `argus redraft JOB --note "..."` (CLI). The chat cannot do it: `router/chat_actions.py:66` ("no retry/redraft of a code job from here"), SPEC_CHAT_T4B §13 and the chat rule in `AGENTS.md:72` ("the chat never ... retries or redrafts a code job"). `chat_t4b.Steps.facts()` also refuses an item whose job is not `AWAITING_APPROVAL` ("item N is not waiting for a start or a draft approval"). So a person who works only from the chat is stuck at a draft that cannot pass, and the queue card shows no button.
Atha asked (2026-12-05, "Bangun redraft untuk chat") to build it. This amends a written rule, so it is strict lane.

## 2. What exists
- `router/job.py redraft(job_id, cfg, deps, note=None)`: states DRAFT_FAILED, AWAITING_APPROVAL, AGENT_FAILED, AGENT_RUNNING (nothing holds it). After an agent failure it needs a note of the human's own (1..`NOTE_MAX` = 1000 chars after `clean`), refuses when `_redraft_refusal(job)` says the draft is not the problem (confirmed old-test conflict, `contract_changed`, test_detection), adds `_agent_room_warning`, writes a `redraft` log entry with `actor()`, starts a drafter stage `d<n>` with `note_by` None (the job becomes `human_steered`); for a `draft_test_conflict` the facts of the agent's report are carried too.
- `scripts/argus.py redraft JOB [--note] [--key-file] [--yes]`: no `--via`.
- `chat_t4b.Steps`: `facts(params)` (the chat-approved queue, its next item, kind `start` or `approve`), `build_step/build_approve` (cards), `execute` (spawns `argus.py ... --via ui --key-file K --yes` through the spawner), `state(qid)` (the button the queue card offers), `exposure_of(card)` (the daily cap), audit lines `attempt`/`ok`.
- The queue card in `router/chat_static/app.js` (pinned by tests) shows one button from `state()`.

## 3. Proposal
New chat action **`draft_redraft`** (name to be settled by the review), same shape as `draft_approve`:
1. **CLI:** `argus redraft` gets `--via ui` (the only value, as `approve` has), recorded through `actor("ui")`. Nothing else in the CLI changes.
2. **Facts:** `Steps.facts()` gets a third kind `redraft`: the queue's next unapplied item whose job exists and is `AGENT_FAILED` (nothing else: DRAFT_FAILED and the others stay in the terminal). Every existing gate of `facts` stays (queue approved via the chat, list sha, not closed, same jobs dir, job cap). The item must not be busy (spawner).
3. **Card (`build_redraft`)**: params `{queue, note}`; `note` is text typed by the human in the card form: required, `clean`ed and length-checked exactly like `redraft()` (so a card never passes what the command refuses); shown back to the human in full, as the human's own words. The card also shows (read through the same descriptors-safe readers as `draft_facts`): the agent's failure (status, failing validations, attempts, the last stop reason), the job's money left, the drafter cap that will be spent (`min(draft_max_usd, left)`, refused when below one attempt), `_agent_room_warning` as a flag, and `_redraft_refusal` as a refusal (a job whose failure says the draft is not the problem gets no redraft button; the card says why and what the terminal can do). No `source_job`/`source_turn`: the foreman (a model) never fills the note.
4. **Run (`execute`)**: `argus.py --jobs-dir D --queues-dir Q redraft JOB --note NOTE --via ui --key-file K --yes` through the spawner (argv list, no shell). After it the job is `AWAITING_APPROVAL` with a new draft, and the existing `draft_approve` button takes over (kind `approve`). Nothing is approved by this action.
5. **Money:** the drafter's cap comes out of the job cap the queue's approval already holds, so inside the 24-hour window the exposure is 0 (as `draft_approve`); outside the window it counts one drafter cap in the daily cap (as `queue_step` counts a job cap). Audit lines like the other steps; `WAITING_ACTIONS` and `chat.py` places that list `queue_step`/`draft_approve` get the new action.
6. **UI:** the queue card offers "Redraft with a note" when `state()` says so: a textarea (max 1000) and one confirm, through the same prepare/confirm tokens (TOKEN_TTL, MIN_DELAY) as every action. `app.js` changes, so its pin and the UI tests are updated.
7. **Rules text:** `AGENTS.md` chat rule and `chat_actions.py:66` / SPEC_CHAT_T4B §13 note amended: the chat may redraft an item of a queue it approved, only after an AGENT_FAILED, only with a note typed by the human; it never retries, never approves a draft without the human's own tap, never redrafts a job outside such a queue.

## 4. What it must not do
- Never run for a queue the chat did not approve, a closed queue, a job that is not `AGENT_FAILED`, or one that `_redraft_refusal` refuses.
- Never take the note from anything but the card's field (not from a model, a PRD, an issue text, a retry note). The note is the human's; it goes to the drafter as `redraft()` already sends it.
- Never loosen a gate of `redraft()` or `draft_approve`; never approve; never apply.
- Never change how the CLI `redraft` behaves without `--via`.

## 5. Questions for the reviewer
1. Is `AGENT_FAILED` alone the right scope, or also `DRAFT_FAILED` (a drafter that failed: a redraft needs no note in the CLI)? And the `AGENT_RUNNING` "nothing holds it" case stays terminal-only?
2. Is a typed note in the card acceptable as the only source (any injection or approval-laundering path: the note is read by a model; the readers later read the patch, not the note)?
3. Daily cap exposure: is "drafter cap outside the window, 0 inside" right? Does the audit net (`audited`) count it?
4. The note travels as argv (`--note TEXT`). Any issue with length, newlines, a leading `-`, or visibility in `ps`? Should it be a file (`--note-file`) like `--reason-file`?
5. Races: the job changes between prepare and confirm (the card's facts must be re-read at confirm; the card carries which facts as the other actions do: list sha, job state, last draft sha?).
6. Anything the `state()`/`next` hints (`cards._stopped_hint` for AGENT_FAILED says "retry/redraft in the terminal") and the foreman's view must follow.
7. Mutant list (write only, do not run).

## 6. Not decided
Tests, mutants, the real check (a copy of the POS job j20261205_160409_d3d2 state is not available: the job is APPLIED; a scratch job in a scratch jobs dir with a fake model is the plan) follow the review. Nothing is built until it is back.

## 6. Decision of the review (2026-12-05): GO WITH CHANGES (Opus, read-only)
Changes taken (numbering is the reviewer's):
1. `Steps.facts()` refuses every AGENT_FAILED queue (cards._derive gives STOPPED, chat_t4b.py:87-89): let STOPPED through only for the redraft kind, when the stop is at the first unapplied item, its job is AGENT_FAILED and bound, and every earlier item has `facts[i]["applied"]` truthy (an APPLIED job without a recorded commit also stops the queue).
2. Per-kind parameter whitelist: `{"queue","note"}` for the redraft only.
3. `state()` cannot call a note-required builder: split `redraft_facts(f)` (every gate but the note) used by `state()` and `build_redraft`; only `build_redraft` checks the note.
4. Bind the job in the CLI: `redraft --via ui --after aN` (last agent stage id from the card); under the lock refuse unless AGENT_FAILED (or the Q1 case below) and `last_agent(job)[0] == aN`.
5. The note goes by file: `--note-file` (0600, `spawner.message_file`), never `--note` (argparse refuses a value that starts with `-`; argv is readable in /proc). Audit only `note_sha256` and the length.
6. `redraft()` logs `actor("ui")` and `via: "ui"`.
7. One shared check in job.py `redraft_problem(job, note, cfg)` used by `redraft()` and the card; after a `draft_test_conflict` the note may be at most 781 characters (`NOTE_MAX - 19 - len(note) >= NOTE_FACTS_MIN`), not 1000.
8. Card refusals beyond `_redraft_refusal`: job kind != code; UI_ID mismatch or a linked job dir; `environment_changed`; last conflict `sandbox_unavailable`; job max_usd above the queue's job cap; drafter cap below one attempt (else `_draft` moves the job to BLOCKED).
9. Money after the redraft: refuse when `left - drafter_attempt < agent_attempt`; keep `_agent_room_warning` for the band between.
10. Daily cap outside the 24-hour window counts `left_usd(job)`, not only the drafter cap; `audited()` (chat_t4b.py:541), `exposure_of` and the audit `usd` (chat.py:499) must list the new action.
11. Update every list: chat_actions.py:65-66, 76, 629-632, 1714, 1796; chat_t4b.py:1-4, 23, 484, 501-507, 512, 541; chat.py:35 (PARAMS adds `note`; refuse `note` for every other action), 467, 499; chat_steps.py:38, 73, 328-348 (`CODE_SENTENCE[AGENT_FAILED]`, `ITEM_FAILED`, F65 `next: "draft_redraft"`); app.js:337, 1496, 2264; tests/test_chat_t4b.py:512 (asserts redraft stays out of ACTIONS), tests/chat_ui_smoke_steps.js, tests/chat_ui_smoke_nav.js, tests/test_chat_waiting.py:43; docs/CHAT_CAPABILITIES.md:13 (pinned by tests/test_repin.py:15), SPEC_CHAT_T4B.md:13/17, AGENTS.md:72; cards._stopped_hint for ui-approved queues names the chat alternative.
Q1: AGENT_FAILED, plus one case: DRAFT_FAILED whose drafter stage is a redraft started via ui (else a failed chat redraft leaves the person stuck again); a note is required there too; at most 2 chat redrafts per job (counted from `redraft` log entries with `via: "ui"`). AGENT_RUNNING stays terminal-only.
Q2: a typed note is the only source; `draft_redraft` stays out of the `source_job`/`source_turn` tuple; the textarea starts empty and is never prefilled; the following `draft_approve` card shows a flag "steered by your note". Text hygiene in the chat: `normalize` (control_issues.py:49), refuse (not strip) with `iw.text_problem` and hidden/invisible characters, refuse key-like text (`sd.clean_text` raising `Excluded`), show `clean(note).strip()` (what the drafter receives); the card renders the note as text nodes only.
Q5: a redrafted draft identical to the approved one is refused as "already approved" (chat_t4b.py:192-193): noted, not handled.
Reviewer's mutant list (20) and test list are the basis of verification/chat_redraft_mutants.py and tests/test_chat_redraft.py.

## 7. Result (2026-12-05)
Built as §6, with these deviations and notes:
- **Money gate (change 9):** the reviewer's "refuse when left - drafter_attempt < agent_attempt" uses the drafter's worst case ($0.70 an attempt); on the real POS job (left $0.874 of $1.00, the CLI redraft really cost $0.035) it would have refused the case this feature exists for. Built: refuse when `left - (what the job's drafter stages really cost, the largest) < agent_attempt`; the worst case stays the `_agent_room_warning` flag on the card.
- **F65 topic button not built:** a redraft needs a typed note, so the topic list keeps pointing at the queue card (`act: "queue"`); only the queue card has the textarea.
- **Hint:** `cards._stopped_hint` for an AGENT_FAILED item of a chat-approved queue now ends with "Atau, kalau drafnya yang salah: tulis catatan lo di kolom bawah dan redraft (dari chat)."; a terminal-approved queue keeps the old text.
- The card key for the note is `human_note` (the key `note` already means a text note on other cards); `draft_facts` flags a human-steered draft ("written after a note of yours") on the next `draft_approve` card.
Evidence: 56 tests (tests/test_chat_redraft.py: Part A the command, Part B the chat, one real-CLI run of the refusal paths); tests/test_chat_ui.py pins amended (30 `action:`, the PLAIN, CAP_KEY and step pins, the textarea starts empty and `prepare` carries only the queue id and `ta.value`); 30 mutants (verification/chat_redraft_mutants.py): 23 killed in the full run, 1 skipped (pattern matched twice: fixed and killed by hand), 3 survived and were killed by added tests (M11 is the exception, see below), 3 equivalent: M3 (a closed queue is refused earlier as state CLOSED), M8 (the length is checked again after cleaning), M30 (the foreman's source keys are refused by `build()` first). M11 (`note` allowed for any action) stays alive: every other action already refuses a note through its own parameter whitelist (a test proves it for the whole ACTIONS list); the guard is a second defence.
Real check: a chat server on scratch data (fake spawner, a clock that runs), driven in WebKit through a proxy that rewrites Host/Origin: the queue card shows the textarea empty, the button disabled until text, the confirm card shows the note as the human's words and the money, Confirm spawns `redraft JOB --note-file F --via ui --after a1 --key-file K --yes`, the note is in the file and not in argv. NOT done with a real model: the drafter run itself is the unchanged `redraft()` path (scripted drafter in Part A).
Not handled (reviewer Q5): a redrafted draft identical to the approved one is refused by `draft_approve` as already approved, and the person is stuck again.
