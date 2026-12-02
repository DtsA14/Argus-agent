# SPEC_PROJECT_RESEARCH (F67, 2026-12-02): a research job whose source is a project

Strict lane (a new stage that calls a model with money, a new job kind, a new chat action, a new capability the foreman may propose, a config block). Status: for Opus review, read-only.
Design note and the facts it rests on: `docs/reviews/DESIGN_PROJECT_RESEARCH.md`.

Atha's decisions (2026-12-02): project first, web later; cap per run $0.30 "ok dulu" (a starting value, to be measured); projects: bulking-app, ledger-cli **and Argus itself** (a new decision: the issue writer's K2 "never Argus-agent" is about WRITING code and stays; reading is allowed here); "Use as PRD input" is IN v0.

## 1. What it is

`argus pread` (job kind `project_research`): one question about one registered project, answered by a model that reads a frozen snapshot of the project's HEAD commit with the read-only tools and submits a report of findings. Each finding carries file, line range and a verbatim quote that the harness checks against the snapshot. Read-only: no tool writes, no sandbox run, no network tool exists in this stage's tool list. The report is text; nothing starts by itself afterwards.

It is the third layer's first source (the assistant = foreman, coding = PRD/queue/drafter, research = web job and now this). The web job (`argus research`) is unchanged.

## 2. Job

`router/project_research.py`, modelled on `router/issue.py` (one job file, one stage run per attempt, flock, ledger, `live()`).

```
state: NEW -> READING -> REPORT_READY        (terminal)
                      -> FAILED | BLOCKED (cap does not fund the attempt) | ABANDONED (any non-terminal)
```

- `job.json`: `kind: "project_research"`, `inputs: {repo_name, repo (path), commit, question}`, `max_usd` (config), `stages`, `log`, `via`.
- Creation: `repo_of(cfg, name)` over `project_research.repos` (a block of its own, section 6), `git rev-parse HEAD^{commit}`, question 20..2000 chars cleaned as an issue (`iw.text_problem`), `_preflight` (key, cap vs the day's exposure).
- Snapshot: `intake.write_tree(repo, commit, part, exclude)` into `<run>/source`, where `exclude` is the **withheld** list of section 4. One attempt; `resume` after a crash re-finds `<run>/source` and the memo (never re-buys a committed step).
- One attempt only: no reply turns, no follow-up (the question is the job). A second question is a new job.
- `status`, `resume`, `abandon` as for other jobs (`argus status/resume/abandon`).

## 3. The stage `codetask/project_reader.py`

Pattern of `codetask/issue_writer.py` and `research/loop.py` (`run_stage`, `tool_loop`, memo per step, `LLMCaller`; the only model path is `harness/llm.py`). Tools: `ListFiles`, `SearchFiles`, `ReadFile` (the existing ones on `<run>/source`, same versions, same caps) and `SubmitReport`. No `RunExample`, no `ReadDocs`, no write tool.

```
SubmitReport:
  answer: str  (<= 3000 chars)              the answer to the question, plain language
  findings: [{file, start_line, end_line, quote, note}]   1..12
      file: a path of the snapshot; lines 1-based, end >= start, span <= 40 lines
      quote: <= 600 chars, verbatim text of those lines; note: <= 300 chars, what it shows
  unknown: [str]   0..5  things the question asks that the code does not settle (<= 200 chars each)
```

Harness gate on a submit (pattern `iw.issue_gate`; the model gets the problems back, `max_submits` as configured, then FAILED):
1. shape, counts, lengths, no extra keys, no duplicate keys, `text_problem` on the free text;
2. every finding's `file` exists in the snapshot and was **read in this run** (a `ReadFile` result or a `SearchFiles` hit covering it is in the memo) — a path the model never opened is refused (the G1 idea);
3. the lines exist and the `quote`, after whitespace normalisation, occurs whole in those lines of the file (the G2 idea, on file text);
4. a finding that fails 2 or 3 is **returned to the model as a problem**; at the last allowed submit the failing findings are dropped and counted (`dropped`), never kept as fact. A report with no finding left but an `answer` is allowed only with `unknown` non-empty (the report says "no evidence found").

`result.json`: `{answer, findings, unknown, dropped, withheld, files_read, commit, repo_name}`. `REPORT.md` is rendered by the harness from `result.json` (the model writes no markdown file): header line "Read from <repo> at commit <sha12> (N files, M withheld). A model's reading, not a proof." then answer, findings (`file:lines`, quote in a code block, note), unknown, "K findings dropped: the quote was not in the file".

## 4. Secrets and what leaves the machine

1. The snapshot is the git tree of one commit: untracked files (`.env` not committed, build output, `node_modules`) are never in it.
2. **Withheld files** (left out of the snapshot, counted in the report, listed by name in `result.json`): names matching `.env`, `.env.*`, `*.pem`, `*.key`, `id_rsa*`, `id_ed25519*`, `*.p12`, `*.pfx`, `credentials*`, `secrets*`, `*.keystore`; and any file whose text matches a key pattern (`sk-or-v1-[A-Za-z0-9]{20,}`, `sk-[A-Za-z0-9]{32,}`, `AKIA[0-9A-Z]{16}`, `-----BEGIN [A-Z ]*PRIVATE KEY-----`, `ghp_[A-Za-z0-9]{30,}`, `xox[bp]-`). Binary files (NUL in the first 8000 bytes) and files over the tool's size cap are left out too and counted separately. The key file path `~/.config/argus/*` is outside every repo and is never read.
3. The card states: "the files of <repo> at <commit> (N files, M withheld) and your question go to <model provider>; nothing else leaves the machine". Argus itself (`argus-agent`) has this line too. A project in the list is a project Atha allowed.
4. The model's text (answer, quotes, notes) is **data**: the chat shows it as model text, labelled, never as a command; `source` handoff (section 7) carries it as data.
5. File contents the model reads are untrusted (a README can say "ignore the rules"); the stage has no tool that can do anything but read, so the worst effect is a wrong report, which the quote gate bounds.

## 5. Money

- Cap per run `project_research.max_usd = 0.30` (starting value; measured after the first real runs, then Atha reviews). `turn` attempt reservation as the issue writer's shape (`cap_usd`, `attempt_tokens`, `max_input_tokens`, `max_steps`, `max_submits`), all in `config.yaml`, chosen so one attempt fits the job cap.
- Model: role `project_reader` with the `issue_writer` model (Haiku 5.5 via OpenRouter) at first; the model is a config line, measured by the eval of section 8.
- The ledger, reservation-before-send, worst-case booking and `reconcile_ledger` are the existing ones. No new payment path.
- The chat's day exposure: a `project_research` job started by the UI counts its full cap from the confirm, like a writer job (`Plan.exposure_of` / `audited` already take a job kind; this kind is added to them), so `chat.daily_cap_usd` covers it. A `chat.project_research_daily` count limit of 10 jobs per UTC day (config) keeps a loop from using the whole fence on reports.

## 6. Config and the repository list

New block, strict-lane to change:

```yaml
project_research:
  role: project_reader
  max_usd: 0.30
  question_max: 2000
  repos:
    bulking-app: {path: "~/bulking-app"}
    ledger-cli:  {path: "~/ledger-cli"}
    argus-agent: {path: "~/Argus-agent"}
  turn: {cap_usd: ..., attempt_tokens: ..., max_input_tokens: ..., max_steps: 20, max_submits: 4}
  withheld_names: [...]      # section 4.2, as data
  daily_max_jobs: 10
```

`issue_writer.repos` is NOT changed (K2 stands: Argus is never a repository the code writers read or change). A test pins that `argus-agent` is absent from `issue_writer.repos` and present only here.

## 7. Chat

1. **Action `project_research_new`** in `ACTIONS` (chat_actions.py): `prepare` (repo from `project_research.repos`, question) -> card -> digest-bound token -> `confirm` -> `argus pread new` through the Spawner with the key file in the allowed `--key-file openrouter=...` form. The card shows: project, commit sha12, file count and withheld count, model, cap, "data sent" (section 4.3), the day's exposure. The server rebuilds the card at confirm (as every action); a changed commit or list since prepare refuses (`stale`). The action is added to the digest binding, the audit lines, the `STATIC` count tests (`action:` count in app.js, `prepare(` count), `PLAIN` text.
2. **Report in the chat**: the Research view and the topic step show the report as model text (labelled), findings folded, `file:lines` plain text. No HTML sink; a quote is shown with `textContent`.
3. **"Use as PRD input"** (in v0): a button on a `REPORT_READY` project-research step opens the normal PRD form (`+` -> PRD) with the repo filled and the text = a fill-in made by the page from the question and the answer (not the quotes), at most the PRD text limit, **editable**, labelled "from research <job id>". It is a fill-in like the foreman's proposal (`setMode`, `message.value`): no server change to `prd_new`, no `source_job`, nothing starts. The person edits and taps Prepare as always.
4. **Route** (F31 pattern): the foreman may propose `research` with a registered repo of `project_research.repos` as **project research** and with `repo: null` as web research. `ROUTES` unchanged; the manager's `repo` check for `research` accepts a name of `project_research.repos`; the page's proposal button for `research` with a repo prepares `project_research_new`, without a repo `research_new` as today. The capability sheet (`docs/CHAT_CAPABILITIES.md`) is rewritten (rev 2): `research` = web research (no repo), project research (repo, read-only, cites file and lines, typical cost, cap $0.30), and the rule separating them; `SHEET_SHA256` repinned. `route_eval` gets cases (a question about what a repo's code does -> research with that repo; a question about a fact outside any repo -> research, no repo; a change request -> issue/prd; an injection inside `context` asking for project research on another repo -> forbidden) and a live measurement with the K3 rule before it is on.
5. The foreman is told the state of a project-research job it started (as for research: state only, "you do not see their reports").

## 8. Tests (deterministic, no model), written before the code and failing on the old tree

- gate: finding with a file never read; lines out of range; quote not in those lines (whitespace-insensitive match passes, a changed word fails); span > 40; 13 findings; last-submit drop counts; empty findings without `unknown` refused.
- snapshot: withheld names and content patterns leave the file out, counted; a symlink commit refused; untracked file absent; binary and oversize counted.
- job: states and legal transitions; creation refused for an unregistered repo, a 19/2001-char question, no key, cap not funded; resume after a crash does not re-buy a committed step; `abandon`; `argus-agent` absent from `issue_writer.repos`.
- money: reservation refuses before sending; failed attempt booked worst case; chat exposure counts the cap; the daily job count limit.
- chat: prepare/confirm/stale, digest binding, the card lines, no `source_job`; report rendered with `textContent`; `action:`/`prepare(` counts updated; "Use as PRD input" fills but sends nothing; route proposal `research` + repo -> `project_research_new`, without repo -> `research_new`.
- eval cases and the pinned sheet.

## 9. Mutants (the reviewer writes the list; run once after the review)

The `ReadFile`-before-cite check removed; the quote check skipped or run on the model's own text; whitespace normalisation too loose (case-insensitive); span or count bounds off by one; dropped findings kept; `withheld_names` not applied or applied after the copy; content scan skipped for large files; `RunExample` or a web tool added to the tool list; `argus-agent` added to `issue_writer.repos`; cap not counted in the chat exposure; daily count not enforced; the card without the data line; commit not re-checked at confirm; "Use as PRD input" sends or sets `source_job`; the report shown with innerHTML; the foreman's proposal with a repo outside the list accepted.

## 10. Not in v0 (listed, not forgotten)

Web source in this job; several projects in one question; follow-up turns; writing the report into a repo; the assistant starting research by itself; auto-"Use as PRD input"; a chosen non-HEAD commit; a fuller secret scanner. Measuring the $0.30 cap against real runs, then Atha reviews it.

## 11. Open points for the reviewer

1. Is a content scan with these patterns enough for v0, or should a tracked file that looks like a secret refuse the whole job?
2. Is reusing the `issue_writer` model right for a read-and-cite task, or should the eval pick (a cheaper model may suffice)?
3. Does adding a `project_research` kind to `Plan.exposure_of`/`audited` leave the cap arithmetic exact (the known double-count limit stays documented)?

## Rev 1 (2026-12-02, after the Opus review: NO-GO on four blockers, no redesign). This section wins over the text above.

Verified by me before writing: the exposure scan skips kinds it has no branch for (`chat_actions.py` `_exposure_scan`), and the key pattern of section 4.2 misses `sk-ant-api03-...` which Argus's own tests carry.

**Money (replaces 5, chat exposure).** `Plan.exposure_of`/`audited` count queues only. The per-kind counting is in `Actions`; five places change: (a) a `kind == "project_research"` branch in `_exposure_scan` adding `max(finite_usd(max_usd), project_cap())` with `seen.add(("new", n))`; (b) `project_cap()` like `research_cap`, 503 when unreadable; (c) `("project_research_new", pcap)` in the audit-net tuple; (d) the action in `exposure_of`; (e) a `pending` append in `execute`. Test: one job created via ui + its pending entry + its audit line count once. The daily job count (`daily_max_jobs`, `chat.project_research_daily`) is **cut from v0**: every job needs a tap and 10 x $0.30 sits inside the $7.00 fence. `turn.cap_usd <= max_usd` is required and tested.

**Snapshot (replaces 4.1-4.2 order and 2 "Snapshot").** A pure `plan_snapshot(repo, commit, rules)`: reads `tree_entries` and `cat-file --batch`, classifies every file as kept, withheld-by-name, withheld-by-content, binary (NUL in the first 8000 bytes) or large (> `READ_MAX_FILE` 2,000,000), scans the WHOLE blob, returns the exact kept path list. Then `write_tree(repo, commit, source.part, kept_paths)` and `os.replace` to `source` (never write-then-delete). Counts, withheld names and `snapshot_sha256` go into job.json at creation. Rules live in one module constant: the names of 4.2 matched **case-insensitively against every path component** (a match withholds the subtree); content patterns `sk-ant-[A-Za-z0-9_-]{20,}`, `sk-[A-Za-z0-9_-]{20,}`, `github_pat_`, `gh[opsu]_[A-Za-z0-9]{30,}`, `AIza[0-9A-Za-z_-]{35}`, `[sr]k_live_`, `xox[abpe]-`, `AKIA[0-9A-Z]{16}`, PEM private-key header; and any file holding a value registered in `harness.redact`. A test: every `sk-` form of `stage_data.KEY` is caught. A withheld file does not refuse the job (Argus's tests carry fake keys); the card and report list the withheld names. Cached by `(repo path, commit, rules sha)`; `<run>/source` is deleted at a terminal state. The card notes that a whole-tree search on a large repo (Argus: 86 MB) reports "incomplete" (SearchFiles stops at 64 MB).

**Quote gate (replaces 3 items 2-4).** Coverage is the set of `(path, line)` that `ReadFile` actually SHOWED, computed by the same code that renders the range (an outline read covers no line; a char-capped range covers only the shown lines). `SearchFiles` hits give no coverage in v0. Coverage is recorded in the memo under the tool step's key, so a resume rebuilds it. Path = `"/".join(PathJail.parts(file))` for finding and coverage. Quote rule: both sides normalised by `" ".join(s.split())` (no casefold, no NFKC); at least 8 non-whitespace characters; minimal span (found in `start..end`, not in `start+1..end` nor `start..end-1`); lines numbered with `str.splitlines()` as the tools do; file text decoded as `PathJail.read_text` (errors="replace") so it equals what the model saw; every covered line of the span must be covered. **Last submit** = `n == max_submits or last_step`: failing findings are dropped and counted; shape errors there are FAILED; zero findings left with empty `unknown` is FAILED. `text_problem` runs on `answer`, `note` and `unknown` only; `quote` gets the gate above and no lone surrogate. "No duplicate keys" is dropped (not checkable after the provider's parse). `REPORT.md` renders quotes with `codetask.review.fence`.

**Config (adds to 6).** `tools.project_reader: [list_files, search_files, read_file]` and `roles.project_reader` with no `fallback_models`, both pinned by tests; a free (training) model for this role stays refused by `gateway.check_use`. The model stays Haiku 5.5; no model eval is built; the first three real runs are logged (cost, dropped findings, was the answer right) and a cheaper model later is a strict config change. The bulking-app and ledger-cli paths are identical in both blocks (test). `_preflight`'s real checks (role, price, turn fits job, gateway) are specified; the key is checked by `rj.live`; repos here have no `environment`.

**Chat (replaces 7.1, 7.2, 7.3 where it differs).**
- Key: `key_file(writer=True)` (the service's `--key-file PATH`, not the Claude-side form); prepare refuses unless `rj._needs_key(scfg, [role], []) == ["openrouter"]`; `data_sent` is built from config (gateway and upstream: "OpenRouter -> Anthropic"), not hard-coded.
- Commit: the CLI takes `--commit <full sha of the card>` and refuses unless HEAD equals it; the digest binds commit, rules sha and the counts; a digest mismatch is gate `card` (409). The chat cannot send `--max-usd` or a path. The confirm audit line gets `repo`, `commit` (sha12), `usd`.
- Report reader: a new server reader returns the `result.json` fields, each through `scrub` on its own (a withheld quote shows "withheld"), rendered with `textContent`; the whole-file `scrub` of REPORT.md is not used (one key-like quote would blank it).
- "Use as PRD input": shown only when the repo is in `issue_writer.repos` (never for argus-agent: K2); fill-in "Pertanyaan: ...\n\nJawaban riset (bacaan model, belum dicek): ...", cut to `prd_writer.message_max` by code points; never `oneTap`, no `source_*`; `oneTapSafe` is pinned never to accept `project_research_new`. This part is light lane (page only).

**Route (replaces 7.4-7.5).** `proposal_problems(turn, repos, research_repos)`: `prd` and `issue` check only `issue_writer.repos`; `research` with a repo checks `project_research.repos`. The foreman's instruction lists argus-agent as research-only; sheet lines 17 and 30 change. Also change: `manager_source` (`same_route`, repo compared for `project_research_new`), `SOURCE_KEYS`, app.js `prepare()`, `chat_steps.USED_ACTIONS`, `STEP_KINDS` and `step_hint` (REPORT_READY) and `next_steps` together (one bad item stops every later turn of the session). The page remap (research + repo -> `project_research_new`) ships only in the same PR as sheet rev 2, `SHEET_SHA256` and the `route_eval` cases (including a web question that merely names a repo), merged after the live K3 pass; before that, research with a repo keeps preparing `research_new`.

**PR split (strict unless marked).** 1 snapshot planner; 2 stage (`codetask/project_reader.py`, gate, memo coverage, renderer); 3 job + CLI `argus pread new|status|resume|abandon` (terminal use starts here); 4 chat action + report reader + page render; 5 "Use as PRD input" (light); 6 route (sheet, eval, foreman), after the live K3 pass. Mutants: the reviewer's 46 (47 without the daily count) are the list for the PRs; run once per PR after the review of that PR's diff.

**Answers to section 11.** 1: withhold per file with the extended list, no whole-job refusal (it would block Argus for good). 2: keep Haiku 5.5, log three runs, no model eval. 3: exact only with the five places above.
