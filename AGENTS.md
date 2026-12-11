# Argus: notes for agents and reviewers

Argus is an agent harness on LangGraph. Its value is in the guarantees below; review changes against them first.
Direction (Atha, 2026-11-15): a specialist in its properties, a generalist on its surface; "an agent you can leave alone: its work
is proven, its cost is locked". A new capability enters through the chat, one at a time, and only with a gate or a confirmation card (the two display-only topic-note routes of SPEC_CHAT_SIDE_TOPICS are the one other exception, below).
The guarantees hold on every pipeline:

- **Code job** (`scripts/argus.py code`, `router/job.py`): optional research r1 (`codetask/research.py`) → drafter
  (`codetask/drafter.py`) → human approve → code task (`codetask/run.py`: setup → agent → acceptance) → the two patch
  readers (`argus patch-read-run`, Hy4 Flash and DeepSeek) and `argus judge` (advice) → installed by a human (`argus apply`,
  one commit) → staging (`argus stage`).
- **PRD and queue** (the chat or `argus prd new|reply`, `codetask/prd_writer.py`, `router/queue.py`): the PRD writer turns one
  request into ordered issues with examples → the two number readers (`argus examples-read-run`) → the human
  accepts the plan (`prd approve` + `queue go`, or the chat's `plan_accept`) → the queue runs one code job per issue, as above.
- **Chat** (`router/chat.py`, `argus chat serve`): the foreman (`argus manager turn`) turns a message into one proposal from
  `docs/CHAT_CAPABILITIES.md`; a route that changes a job, spends money or starts a process takes two steps (a card, then a
  confirm bound to it), with the exceptions and per-route rules below.
- **Research job** (`scripts/argus.py research`, `router/research.py`): planner p1 → web workers → synthesis s1 →
  claim checker e1 (`research/stages.py`); each stage is its own one-node graph (`research/loop.py`).
- **`graph.py`** (`main.py`, `runner.py`): the M1–M3 demo (orchestrator → parallel workers → synthesize → evaluator on a
  sales report). Not a production path; kept as the reference graph and for the crash-resume and budget tests on it.

How to verify: `bash scripts/verify.sh` (fresh venv, pinned deps, full suite incl. crash-resume
repeats and stress), or `bash scripts/verify_at.sh <commit>`: the same on that commit in its own git worktree, so
this checkout and its `.venv-verify` stay usable meanwhile; the log is copied into `verification/`. Evidence logs are kept in `verification/`. Open work and its priorities are in `PENDING.md` and
`PENDING_PRIORITAS.md` (the H/F/R rows); the current state is in the newest `docs/HANDOFF_*.md`; the milestone and ADR history (last reconciled
2026-11-16, basis #444) is archived in `docs/reviews/RECONCILIATION_2026-11-16.md`; review briefs are in `docs/reviews/`.

## Code Review Rules

### Budget and money
- Every model call must go through `harness/llm.py` (`LLMCaller.call`). Flag any chat-model call (`.invoke`, `.stream`
  or `.batch` on a chat model, or `build_chat_model`) outside `harness/llm.py` / `models/registry.py`. LangGraph's `graph.invoke`
  and a LangChain tool's `.invoke` (as in `router/gemini_check.py`) are not model calls.
  Exception, by decision (2026-11-11): `scripts/smoke_models.py`, a manual smoke script that a human runs on purpose; it is not part of any job.
- A request must be refused before sending when it does not fit the node's reservation (tokens and USD).
  Flag code paths that can send first and check later.
- Every attempt must reach the ledger (`llm_call_started` before sending, `llm_call` after), and the
  reservation must be charged even when writing the ledger fails. Money is integer nano-dollars.
- Unpriced models must stay refused while `budget.max_usd` is finite. Unknown cost is `null`, never `0`.
- A failed attempt is booked at its worst case, except a gateway 401, 402 or 429 (refused before any model ran): that is booked as nothing (`SPEC_GATEWAY_REFUSED_FREE`). Do not flag those $0 rows as a bug. A gateway 402 whose text says the credits do not cover the calls IN FLIGHT is waited for on a PAID gateway model (`llm.inflight_attempts`, `SPEC_INFLIGHT_402`): flag a plain 402 that is retried, or that wait on a direct provider or a free model.
- Do not describe heuristic token counts (non-Anthropic) as an absolute financial cap.
- **Known limit (E1, accepted by Atha 2026-11-11):** a call on a priced model whose reply reports usage the price cannot cost (a cache write without a write rate) is recorded
  with `usd_nano: null` and counts as 0 to the reservation and to `reconcile_ledger`. No configured model can reach it today (Anthropic must have a write rate, gateway models use the
  gateway's reported cost, DeepSeek direct reports cache hits only), and such a run is marked `usd_complete = false`. Reopen if a direct provider that reports cache-write tokens is
  added, or if `usd_complete = false` ever shows in a real job (`SPEC_FIX_B_UNKNOWN_COST.md`, branch `fix-b-e1-draft`).

### Crash-resume
- A node result committed to the memo (`result_committed`) must never be recomputed or re-bought.
  Work with side effects must be safe to run twice for the same `(node, task, iteration[, step])`.
- Checkpoints use `durability="sync"`. Flag any change back to the default.
- In agent loops, every model reply and tool result is committed before the loop moves on. Step memo
  keys must carry the step's input identity (and a tool step its parent LLM step and tool version).
- A node run's reservation starts from what the ledger says it already spent (`reservation_from_ledger`).

### Providers and keys (SPEC_GEMINI_NATIVE_PROVIDER, SPEC_GEMINI_TOOLS, SPEC_PROVIDER_KEY_ENV, Atha 2026-12-10)
- The Gemini adapter (`models/gemini.py`) keeps the reply's `parts` verbatim in `additional_kwargs["gemini_parts"]` and the memo carries them (`harness/steps.py`): flag any change that drops, reorders or
  rewrites them (a later call answers 400 without the signatures, and a resumed run would send another request than the live one). `harness/llm.py _sent_text` counts the signatures; the prompt hash and memo
  keys stay as they were.
- Thinking tokens are output on the bill: flag a usage mapping that leaves them out. The key is a `SecretStr` that never reaches a URL, an error text or a log; errors carry the status only.
- A provider's own key file may come from `ARGUS_KEY_FILE_<PROVIDER>` in the PROCESS environment only (`router/job.py provider_key_files`), never from a request, a card or a job file; the file goes
  through `read_key_file` (regular, own, 0600, outside repositories and `jobs/`) and the key-shape and swapped-key checks. The named form `--key-file PROVIDER=PATH` is exact and never rewritten.
- The drafter's `notes` (a model's text for a later drafter of the same issue) live in a sidecar `drafter_notes.json` bound to the draft's canonical sha, outside the draft: the draft's sha and its
  approval do not change. They are data, shown fenced and labelled, never an instruction and never an approval input; a key-like note is dropped.

### Plans and tools
- Orchestrator plans are validated by the harness (`nodes/plan.py`), not trusted from the model.
- File tools must stay inside allowed roots; code execution only in the Docker sandbox, never unsandboxed.

### Advisory lane (Atha, 2026-11-11)
A change is **advisory** only if all of these hold: it adds a hint, warning or display for a human; it can never refuse, block, fail or change
a draft, an approval, a verdict, a ledger entry, a budget, a sandbox run, a key or a deployment; it never raises into its caller (any error
returns "no finding"); it reads nothing outside the repository inputs it is given. Advisory changes need a short spec, a test that fails on the
old code and one review; they do not need mutants or a full `verify_at` (run the touched tests). If any condition fails, or a reviewer doubts it,
it is strict-lane. A hint that becomes a gate (refuses, fails or blocks something) is a new strict-lane change.

### Chat app (SPEC_CHAT_APP, Atha 2026-11-14)
- `router/chat.py` and `router/chat_static/` are trusted code written in the strict lane, never by an Argus agent. The viewer (`argus-viewer`, written by
  agents) stays read only on its own origin and never calls a chat route; the two are linked by navigation only, never by `fetch`.
- Flag any chat route that changes a job, spends money or starts a process without the spec's two steps (prepare, then confirm with a token bound to the card),
  any Host check that skips a method, any cookie, any HTML sink or storage in `chat_static/app.js`.
- One exception to the confirmation card, and one more below it (the first is the foreman's turn route, the second is the drawer's topic notes). The first: (SPEC_CHAT_MANAGER_P1, Atha 2026-11-26, K1): `POST /api/manager/turn` sends a message inside a foreman session that was confirmed once (`manager_new`, up to its fixed
  cap). It takes exactly `{session, message}`, passes every gate of a POST, writes one audit line before the run starts (no text), builds one fixed argv (`argus manager turn`), and refuses when
  the session is not `via ui`, not open, expired, busy or out of budget. Flag any other route that spends without prepare and confirm, any model output that reaches `confirm` or a token, and any
  change that lets a turn start anything but that argv.
- The second, display only (SPEC_CHAT_SIDE_TOPICS, Atha 2026-12-06): `POST /api/topics/rename` and `POST /api/topics/archive` change a topic's shown title and its archived flag in `topic_meta.json`, the chat's own file in its state directory, with one tap and no card. They start no process, spend no money, never touch a record the harness wrote, and cannot delete anything (archive is hiding; a real delete is not built). Their gate is the request gates of every POST, the exact two-key bodies, the title rules of a new topic, an audit line before the write (the title's length and sha256, never its text), and a refusal over a file that cannot be read.
- K2 for the foreman's model, as amended (SPEC_FOREMAN_READ_CONTEXT, Atha 2026-12-06, "Boleh, hanya repo daftar putih"): no FILE of a repository ever goes to the foreman's provider. The answer and notes of a finished project reading (model text derived from the files; never a quote) may, for a repository in the session's frozen `readable_repos` AND the config's list now AND the readers' list, built by `argus manager turn` itself from the reader job's own `job.json` and `report.json` (never from the jobs file's words), one JSON line per reading, scrubbed inside the turn after the key is registered. Once that has happened the session carries `evidence` and so does every later entry, a continuation, and every card made from them (`source.evidence`, `one_tap: false`): the page never starts such a card by one tap, whatever the route, and its audit line says so. ONE exception, by Atha's word (SPEC_FOREMAN_AUTO_READ, 2026-12-09: "Otomatis cek repo kalo emang gw minta eksplisit cek repo", "hitung mundur 4 detik dengan tombol Batal sebelum jalan"): the automatic start of a foreman `read` the HUMAN asked for in their own words (`manager_route.explicit_read`: one verb of looking and one object, no negation, at most 200 characters, the repository the message names; the turn sets `auto: "explicit"` on its entry from the human's message, never from the model's JSON; at most 3 per session). The page counts down 4 seconds with a Batal, then confirms the card the server vouched for (`auto_ok`); the server refuses an `auto` prepare unless the stored entry carries the flag, the proposal is as written, it is the newest thing said, at most 10 minutes old, and was not started before (an attempt counts); the audit says `via_auto`. Flag any other zero-tap start, any `auto` the model could set, and any path where the page starts a card without that countdown. Flag any change that sends a quote, a file, or a reading of another repository, builds the part from the jobs file or the chat, sends it without the intersection, clears the flag, or lets an evidenced card start without its own Confirm.
- The chat's only approvals are `prd_approve` and `queue_go` (SPEC_CHAT_T4A) and their composite `plan_accept` (below), each through prepare and confirm; the client sends only the PRD job's id (plus `ack`
  and `reason` when a machine flag asks), the server reads the folder, the queue, the shas and the money; the machine's refusals (two agreeing readings, the
  acknowledgement, the cost reason) are enforced on the server, not only in a page; the queue's money counts in the daily cap. For the items of a queue that the chat
  itself approved (`approved.via == "ui"`) there are two more, `queue_step` and `draft_approve` (SPEC_CHAT_T4B; the client sends only the queue id, the server derives
  the item, the job and the full draft sha, and the card's digest binds them). Flag any chat route that approves a draft or starts a drafter of a queue not approved via
  the UI, applies a patch other than through `code_apply` (below), retries a code job, or redrafts one other than through `draft_redraft` (below: only an item of a queue the chat approved, only after its agent failed, only with a note typed by the human; SPEC_CHAT_REDRAFT) (rejecting or abandoning one stays only `job_reject` and `job_abandon`, SPEC_CONTROL_UI), passes `--max-usd`, `--web`, `--reference-patch` or `--max-iterations`, or lets the client
  pick a queue's item, a job, a sha or an amount. A step of a queue approved more than 24 hours ago counts one job cap in the daily cap (K4). A terminal `queue go` does not enforce them (known).
  The ticks of `ack` are stored as `approved.ack_items` (`queue go --ack-items`); the install card's (h) reads them for an issue with no example of new behaviour (SPEC_GATE_H_ACK, F58); three queues approved before that are listed in `examples_read.LEGACY_ACKED`.
- One more action, `project_research_new` (SPEC_PROJECT_RESEARCH, Atha 2026-12-02; `argus pread new --via ui`): a question about one registered project (`project_research.repos`), read-only, one stage
  with a capped cost. The client sends only the project name and the question; the server reads the commit, the secret-screened copy's counts and the model from the config, the card binds the commit,
  the copy's digest and the rules, and the CLI is started with the question by file, `--commit` (full sha), `--rules-sha`, `--job-id` and the service's writer key, never a path, a cap or `--max-usd`.
  Flag any change that lets a client choose the project's path, the ref, the commit, the model or the cap, that sends the question or a file's text in an argument or the audit, that starts it
  from a foreman proposal other than as SPEC_FOREMAN_READ_ROUTE says (Atha 2026-12-06; the sheet is rev 3 and `route_eval` was measured, pilots/route_eval_v0/RESULT.md rev 3): a foreman `read` proposal prepares this card with its `source`, may start by one tap ONLY when the card has a manager source, no file left out by name or content, and `turn_cap_usd` and `job_cap_usd` at most $0.50, and any other card waits for its Confirm; a typed question always shows its card, that drops its cap from the daily sum (the five places in `chat_actions.py`), or that shows a report as one text
  (each field is scrubbed on its own). `argus-agent` is read only here and is never in `issue_writer.repos` (K2): no "use as PRD input" for it. The reader's model is DeepSeek V4.1 Flash through OpenRouter since 2026-12-06 (Atha: "deepseek flash jadi pembaca default juga", SPEC_READER_DEFAULT_FLASH): the FILES of the secret-screened copy of any readable repository, argus-agent included, go to its pinned upstream hosts (DeepInfra fp8 first, Morph behind it; `data_collection: deny`; the card's `data_sent` names them); a one-tap start does not show that card. The ISSUE writer is the same model since 2026-12-06 (Atha: "Ganti ke DeepSeek + kalimat + effort rendah", SPEC_ISSUE_WRITER_FLASH, role `issue_writer_flash`, reasoning effort low): the files of the repository it reads go to those upstream hosts too, for every registered repository, private ones included (bulking-app, nexus-lite, athena); the environment proposer (`argus env propose`, one call of at most 800 output tokens: its two lines of files-free text) is DeepSeek V4.1 Flash too since 2026-12-06 on the role `issue_writer_flash`, and the role `issue_writer` (Haiku) is used by no writer any more. The PRD WRITER has its own role `prd_writer_flash` since 2026-12-06 (SPEC_PRD_LIMITS_36K: 64,000 output tokens, `timeout_s` 480), and since 2026-12-10 that role runs Gemini 4 Hydrogen at thinking `medium` (Atha: "Pasang sekalian ke penulis prd"; the role keeps its old name), as the DRAFTER does (role `drafter`, Atha: "Ok langsung pasang hydrogen medium"): the files they read go to Google's Gemini API (a billed project, README section Gemini), not to the DeepSeek upstreams above, for every registered repository, private ones included, and for the text-only `argus-agent`. The rollback to DeepSeek is written in `config.yaml` next to each role. Flag the PRD writer on the issue writer's role (32,000 output cannot hold a PRD and its reasoning), a rollback of one of the two lines of a writer without the other (`issue_writer.role` and `issue_writer.turn.max_input_tokens`; `prd_writer.role` and `prd_writer.turn.max_input_tokens`), the new prompt bullet removed, or `prd_writer.item_max` read by one of the writer's gate and the queue's check but not the other. Flag a change of the reader's model or input limit that is not a strict-lane config PR with its two lines together (model and `turn.max_input_tokens`: Haiku is refused above 40,000), that adds a free or fallback model, or that drops the provider from the card.
- Three more actions, SPEC_CHAT_APPLY_REPLY (Atha 2026-11-27, K1-K5): `prd_reply` (`argus prd reply --via ui`, one writer turn), `patch_read_run` (`argus patch-read-run --via ui`, the two
  readers, at most the job's cap and twice per job per 24 hours) and `code_apply` (`argus apply --via ui`, one commit in the registered repository on this machine). The client sends the job,
  the message of a reply, the reason of an accepted concern and, for `code_apply`, the sha12 it was shown as an equality check only; the server reads the full sha, the repository, the caps and
  every option, recomputes the install card at prepare and at confirm, and the card's digest binds them. Flag any of them that pushes, opens a pull request, merges or deploys, passes
  `--allow-failed-examples`, `--note`, `--reader claude`, `--rebase` or `--cap-usd` from the client, applies a patch the page cannot show whole and clean, applies in Argus's own checkout, takes
  a reason a model wrote, counts a paid reply or reading from the in-memory pending list instead of the audit, or can be started by the foreman.

- `plan_accept` (SPEC_ACCEPT_PLAN Rev 1, Atha 2026-12-01): one card for `prd_approve` + `queue_go` + the first `queue_step`; the three builders and the three CLI commands are the old ones, in order. The client sends the PRD job,
  the `ack` and `reason` a machine flag asks for, and `auto_next` ("1" or "0", the one client choice here: it narrows, never widens). The card binds the folder sha, the money, the issues, the config parts the queue will take
  (job cap, environment, repository, drafter cap) and the stage; after the first command the queue found must equal the card or nothing is released; the audit has a line BEFORE the money (`attempt: "go"`, with the queue) that the
  daily cap's net counts, and its failure stops the run; nothing raises after the first command. `code_apply` may carry `--then-step` (only from its card, `then_step`, bound by the digest): after the commit the apply process itself
  starts the next issue's drafter of a queue approved from the chat with `auto_next` (`approved.auto_next is True`, via ui, not closed, inside 24 hours of the approval); a terminal apply never does (`--via ui` is self-declared at a terminal: the known T4A limit). There is no other trigger: flag any
  start of a drafter that is not the tap of `queue_step`, `plan_accept`'s third command, or an apply with `--then-step`, any auto approve of a draft or install, and any client-chosen item, queue, sha or amount.

### Proportional process and real use first (Atha, 2026-11-19)
Atha spent a month building Argus without really using it; the goal is to reach **T6** (`argus env init`, environment node, new repos from a prompt) fast, and a
small PR is not a goal. So:
- **Strict lane** (spec, Opus review, mutants once, `precheck`, one `verify_at`) stays only for code that can hurt: what applies a patch to a real repo, money
  caps and ledgers, keys and the terminal filter, sandbox and approval gates.
- **Light lane** for display, test tools, fixtures, docs and helper scripts: tests that fail on the old code, `precheck`, merge. No Opus review, no mutants, no
  full `verify_at` unless a reviewer doubts it. When a change touches `chat_static/` only as presentation, treat it as advisory (above) and say so.
- **Do not build more reader-test or fixture infrastructure.** Reader quality is learned from real jobs (log whether the reader's note matched the real outcome).
- Before proposing a new gate, ask: does it block a real job Atha wants to run? If not, it waits.
- Prefer a real task over a test: the next piece of work is chosen because Atha wants the result, and the friction it shows is what gets fixed.

### Tests
- A new guarantee needs a test that fails when the guarantee is broken (we mutation-check them).
  A test that is skipped (e.g. Docker unavailable) does not count as passing.

### Casebook (`docs/CASEBOOK.md`, Atha 2026-12-10)
- A change that says it closes a case of the casebook (a PR text, a spec, a PENDING row) is judged by the casebook's rule 2: a machine gate with a behaviour test closes a case; a test that only checks that a prompt rule's text exists ranks with the prompt rule, and a prompt rule closes a case only after one real run showed the model obeying it. Flag a case marked closed on a weaker closing than that.
- A real failure of a job (a refusal, a stall, a wasted agent run, a wrong card) is a case before it is a fix: symptom, root cause down to file:line, class, closing mechanism, locking test. Flag a fix that makes the one job pass (a hand edit, a rebase, a retry, a larger limit for that job) and leaves the harness gap that caused it, unless the gap is logged in `PENDING_PRIORITAS.md` with its reason.
- A case that was found by a spec or a review before any failure belongs in the casebook's section "Dicegah sebelum terjadi", not in its table of incidents.
- Changing or deleting a gate to close a case is refused as a closing (casebook rule 4); loosening needs Atha's word and its own case.
