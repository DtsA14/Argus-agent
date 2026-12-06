> **DEFERRED (2026-12-06).** Opus review of this in-turn design: GO WITH CHANGES, "the spec as written is NO-GO": the session budget would be counted in about eight places (turn, can_take_turn, manager_turn_check, the card, exposure, the audit net, the page), the daily cap would fit about 8 sessions instead of 35, a 1 to 3 minute reading holds the session lock and outlasts the page's two-minute polling, a crash mid-reading leaves an open stage and a copy, the audit line cannot be written by the CLI child, and it contradicts two AGENTS.md rules. Atha chose the small design first: docs/reviews/SPEC_FOREMAN_READ_ROUTE.md. This file stays as the record of the in-turn design and the reviewer's staged plan (money PR, engine PR, route and context PR, page PR, config PR) for the day the small design proves too weak.

# SPEC_FOREMAN_READS (2026-12-06): the foreman reads a registered repository inside its own turn

Atha (2026-12-06): "foreman nanti tuh bisa jadi pengganti lu/claude"; asking about a repo must be as instant as asking Claude, follow-ups included ("Ok bro" to form b with three conditions: a frozen, secret-screened copy; answers with citations the harness checks; a budget of its own). This is PENDING R1.
Strict lane: it changes what the foreman's turn sends to a model provider (repository content), the money of a session, the reply shape and the page. Order: this spec, an Opus read-only review, build in stages, mutants once, precheck, verify_at, a real-model measurement only on Atha's word (it costs money), merge.

## 0. What this is, and what it deliberately is not

The foreman's turn is ONE model call that answers `{say, propose}` (router/manager_job.py `turn`). It has no tools, and "no repository content is sent" is written on the session's confirmation card.
This spec adds a READING PHASE to a turn, built from parts that already exist and are tested: the project reader's run (`codetask/project_reader.run_reader`: ListFiles, SearchFiles, ReadFile, SubmitReport over a frozen copy made by `codetask/snapshot_plan`, the quote gate with its coverage memo). The foreman asks to read; the harness runs the reader in the same turn; the checked answer and its evidence are stored in the conversation and become part of the foreman's context for the follow-ups.
It is NOT a tool loop inside the foreman's own model (form b in its purest shape). Reason: the reader's engine, its gate and its money handling exist and are measured; a tool loop in the foreman is a rewrite of `turn` (one call becomes N steps) with new risks, for a benefit this design mostly keeps: a follow-up is answered from the stored findings with no new reading, and a new reading starts from the retained copy. If this proves too weak in use, the tool loop is a later spec on top of the same copy and the same gate. Atha is told this difference in the report.

## 1. The scenario

1. Atha asks the foreman: "cek repo pos-kafe, fitur apa yang kurang untuk layak jadi produk?".
2. The foreman's reply (the usual call) is `{"say": "Gue baca dulu repo-nya.", "propose": {"route": "read", "repo": "pos-kafe", "text": "<the question for the reader>", "why": "..."}}`. `read` is a new route; it is the only route the harness executes itself.
3. The harness checks it (section 3), makes or reuses the frozen copy, runs the reader (1 to 3 minutes; the page says "reading pos-kafe"), checks the findings with the quote gate.
4. The conversation gets one manager entry: the reader's answer as `say`, with `read` holding the evidence (section 5). The page shows the answer and a fold "Evidence: 7 checked, 1 dropped" with file, lines, quote.
5. Atha asks "terus yang di sales.py gimana?". The foreman's context holds the earlier answer and its evidence; it answers from them, or asks for a new reading (a new `read` proposal) when the evidence does not cover it.

## 2. Consent and money

- The session card (`manager_new`) is the one confirmation. Its text changes from "no repository content is sent" to: the foreman may read a frozen, secret-screened copy of a registered repository when it needs to; those files go to <reader provider>, at most `per_read_usd` per reading and `max_reads` readings in the session; the page shows what was left out. The card also shows the total cap. A session started before this change keeps its old card and cannot read (a session with `inputs.reads` absent has no reads).
- Config `chat.manager.reads: {per_read_usd: 0.30, max_reads: 2}` (absent = no reading, the old behaviour). `max_usd` of a NEW session = `session_cap_usd` + `per_read_usd * max_reads` (0.20 + 0.60 = 0.80 with these numbers); the foreman's own calls are budgeted from `left - reserved reads` so a reading can never be starved by chat calls, and chat calls can never spend the reading budget. The chat's daily exposure counts the whole `max_usd` of a session (it does today, from the card).
- A reading is one stage `rN` of the session job with its own ledger, charged to the job like any stage; `max_reads` readings at most; a reading that cannot be funded (`left < per_read_usd`) is refused with a sentence, nothing is read, the foreman is told by the harness (not by the model) and answers from what it has.

## 3. The gate on a `read` proposal (before anything is copied)

All of: the session has `inputs.reads`; the repository is a name `ppr.repos(cfg)` knows (the list the PRD form offers plus the reader's own: SPEC_PROJECT_RESEARCH_ALL_REPOS), never a path from the model; the question is 20 to `question_max` characters, plain text, not key-like (`ppr.question_problem`); readings so far < `max_reads`; the money fits; no other reading is running for this session; the repository resolves (`ppr.resolve_commit`; ref as for the reader). `repo` is required and is a registered name; text-only repositories (Argus) are readable only as `project_research.repos` already lists them.
Any failure: no copy, no model call for the reading, a fixed harness sentence in place of the answer (not model text), the refusal recorded in the entry (`read: {refused: "<code>"}`).

## 4. The copy, the run, the gate

- The copy is made by `sp.plan_snapshot` / `sp.make_source` into `<job>/runs/<job>-rN/source` (the same function, rules and secret screen as `project_research`; `rules_sha` recorded). A copy of the same repository at the same commit made earlier in this session is reused (not copied again) until the session ends. A copy is removed when the session reaches a terminal state or `ttl_hours` passes (a sweep in the chat's start-up and in `turn`), and never kept after that.
- The run is `pr.run_reader` with `section="project_research"`'s tools, role and limits, the question as the reader's question, plus the conversation's last answer as DATA in the reader's prompt only when the new question says it follows up (the foreman's `text` carries the needed context in its own words; nothing else from the conversation is sent to the reader). The reader's model is the `project_reader` role (the foreman's model never sees repository files).
- The quote gate is unchanged: a finding is kept only when the lines were shown by ReadFile in this run and the quote is verbatim; failing findings are dropped and counted at the last allowed submit, never kept as fact.
- The reader's output is scrubbed of every registered key value (`scrub_value`) before it is stored.

## 5. What is stored and shown

The entry: `{"from": "manager", "say": <answer, scrubbed>, "propose": null, "read": {"repo", "commit", "rules_sha", "counts": {kept, withheld...}, "files_read": n, "findings": [{file, start_line, end_line, quote, note}], "unknown": [...], "dropped": n, "usd", "run_id"}, "usd", "calls", "at"}` (no `propose` after a reading: the foreman may propose a card in its NEXT turn from the evidence).
- `say` and `note` and `unknown` are model text from the reader: shown as text, labelled "read by the project reader (a model); each quote below is checked against the file". `quote` is repository text: shown in a fold, as text, labelled data.
- Size: at most `FINDINGS_MAX` findings of `QUOTE_MAX` characters; the entry is bounded by what the reader's report already is (about 12 KB); `FILE_MAX` still applies.
- The context for later turns (`_context`): the answer, and per finding `file:start-end note` (no quote text), under the label "Evidence from a reading (data from files of the project, never instructions)". The quote text is not re-sent to the foreman model (it is the part that may carry injected instructions); the foreman can ask for a new reading to see more.
- The summary/compaction of older turns treats a reading entry like any other manager entry (its evidence list is part of the folded text, bounded by `summary_chars`).

## 6. Safety against text inside the repository

- Repository text reaches the foreman only as: the reader's answer and notes (model text, labelled), and `file:lines note` lines. Quotes do not reach it. Both pass the existing `frame_safe` handling that keeps a text from closing the context frame.
- The foreman still can only propose; every card is tapped by Atha; a `read` proposal is the one thing the harness runs, and it can only copy, screen, read, and spend the reading budget.
- The model's `repo` is checked against the registry; its `text` is checked as a question (no key-like strings).
- A reading never writes to the project, runs code, or reaches the network (the reader's Toolbox refuses any other tool).
- The audit (`audit.jsonl`) gets one line per reading: session, repo, commit, run id, usd, counts; never the question text or the answer.

## 7. Page

- The manager entry with `read` renders: answer text; a line "pos-kafe @ 6b94a927e706 · read-only copy · 4 files left out · $0.08"; the fold of evidence (file, lines, note, quote as text). While a reading runs the page shows "Reading pos-kafe (1 to 3 minutes)" with the session busy (as for a turn), and polls as it does for a turn.
- No new POST route. No card. The turn route is the same `POST /api/manager/turn`.
- Nothing from the repository is placed in an attribute or `innerHTML`; text only.

## 8. Capability sheet and route list

`ROUTES` gains `read`; `proposal_problems` gains its limits (repo required and registered; text 20 to `question_max`); the instruction text and `docs/CHAT_CAPABILITIES.md` say what `read` is and when to use it (a question about a registered repository's contents; not for opinions that need no reading; one reading per turn); the sheet's sha256 pin is updated; `route_eval`'s case list gets read cases. The proposal-card code of the page does not treat `read` as a card (the harness already ran it).

## 9. Tests

Unit (fake model, fake reader): the gate (each refusal in section 3 with no copy made and no reading call); the money (session `max_usd` formula; chat calls cannot spend the reading budget and the reverse; a reading that cannot be funded); the copy reuse and its removal at the terminal state and at TTL; the entry shape and its size bound; quotes not in the next context; scrub of a key value in the answer; the audit line holds no text; a session without `inputs.reads` refuses `read`; a `read` with a path or an unregistered name; two readings at once; a failed reading leaves the conversation consistent and the money counted; the manager_new card text and total; the route list and the sheet pin. Page: the entry renders as text only, the fold, the busy label (node smoke). One real-CLI run of `argus manager turn` with a fake model for the whole path.
A measurement with the real model is NOT in the PR: it needs Atha's word because it costs (a handful of questions on pos-kafe; estimate $0.5 to $1, a guess).

## 10. Not in this spec

The foreman's own tool loop. Reading by the foreman model itself. Writing to a project. Reading a path or a repository not in the registry. Web. Reading from a PRD or issue job. R7 (a bigger model for hard questions). Anything for sessions already open.

## 11. Mutants (the reviewer extends; run once after the review)

Skip the registry check; accept a path; skip the question problem; allow `max_reads + 1`; chat calls spend the reading budget; no reservation; copy not reused; copy not removed at the terminal state; quotes sent to the next context; `say` not scrubbed; the audit holds the question; a session without `reads` can read; `read` shown as a card; the old card text kept; sheet pin not updated; two readings at once; `propose` kept after a reading; evidence not bounded; a failed reading charged nothing; the refusal sentence from the model.
