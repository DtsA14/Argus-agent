# SPEC_PROJECT_RESEARCH_PR3 (F67 PR 3, 2026-12-02): the job and the CLI `argus pread`

Strict lane (a new job kind with money, a config block, a model role). Status: draft, for Opus review, read-only, before any code.
Parent: `docs/reviews/SPEC_PROJECT_RESEARCH.md` (Rev 1 wins over its first text). Built on PR 1 (`codetask/snapshot_plan.py`, merged #826) and PR 2 (`codetask/project_reader.py`, the stage). After this PR a project question can be asked from the terminal; the chat comes in PR 4.

## 0. Two corrections to the parent spec, found while building PR 1-2

1. **Coverage file.** Rev 1 said the lines a read showed are recorded "in the memo under the tool step's key". A replayed step does not call our code, and the memo has no listing by prefix, so PR 2 records them in `<run>/coverage.jsonl` (append, fsync, written before the loop commits the step to the memo). Same guarantee; the parent text is superseded here.
2. **Key values before planning.** `plan_snapshot` withholds a file that holds a value registered in `harness.redact`. Registration happens only when a model client is built, so a process that plans first sees an empty list and may produce another plan (and `snapshot_sha256`) than the process that runs. PR 3 registers the job's key (the value read through `deps.key_file`, the way `rj.live` does) **before** `plan_snapshot`, in the CLI and (PR 4) in the chat service, and stores the plan's `snapshot_sha256` in the job; a resume that computes another digest refuses (section 5).

## 1. Config (strict-lane block, new)

```yaml
project_research:
  role: project_reader
  max_usd: 0.30                       # Atha 2026-12-02 "ok dulu": a starting value; measured on the first real runs, then reviewed
  question_max: 2000
  repos:
    bulking-app: {path: "~/bulking-app"}
    ledger-cli:  {path: "~/ledger-cli"}
    argus-agent: {path: "~/Argus-agent"}     # read only; never in issue_writer.repos (K2)
  turn: {cap_usd: 0.25, attempt_tokens: 1200000, max_input_tokens: 40000, max_steps: 20, max_submits: 4}
```

- `roles.project_reader`: the `issue_writer` role's model (Haiku 5.5 through OpenRouter, `openrouter:anthropic/claude-haiku-5.5`), `max_output_tokens: 8192`, `timeout_s: 180`, **no `fallback_models`**.
- `tools.project_reader: [list_files, search_files, read_file]`. `gateway.check_use` then refuses a free (training) model for this role, as for the writers; a test pins both entries.
- Paths of `bulking-app` and `ledger-cli` equal those of `issue_writer.repos` after expansion (test). `argus-agent` is not in `issue_writer.repos` (test, the K2 pin). `turn.cap_usd <= max_usd` (test and a preflight check).
- `turn.cap_usd` 0.25 inside a $0.30 job: one attempt only; a second attempt does not fit (resume of the same attempt is the only retry).

## 2. The job `router/project_research.py` (pattern of `router/issue.py`)

```
NEW -> READING -> REPORT_READY                 (terminal)
              \-> FAILED | BLOCKED             (terminal; BLOCKED = the provider refused or the cap does not fund the attempt)
any non-terminal -> ABANDONED
```

`LEGAL` is its own table, registered in `Job.move` next to the other kinds (router/job.py:152-163). `job.json`:

```
kind "project_research", state, created_at, max_usd,
inputs {repo_name, repo (path), commit (40 hex), question},
snapshot {the plan's public() form: counts, withheld names, rules_sha, snapshot_sha256},
stages {"r1": {kind "project_read", cap_usd, usd, status}}, log, via?
```

`new(*, repo, question, cfg, deps, jobs_dir, job_id=None, via=None, commit=None)`:
1. `repo` is a name of `project_research.repos` (else Refused, nothing started); the question passes `iw.text_problem(question, "the question", question_max)` with a floor of 20 characters; `via` is `rj.VIA` or None; a `job_id` given with `via` has the exact shape of a harness id (`rr.ui_job_id_problem`, as `prd_job.new`).
2. Preflight as `issue._preflight` with the section `project_research` (role in config, priced, `check_use`, settings, `turn.cap_usd <= max_usd`).
3. The key: register its value in `harness.redact` (section 0.2). No key: the same refusal as `rj.live`.
4. Resolve HEAD to the full sha (`rev-parse --verify HEAD^{commit}`, clean git). `commit`, when given, must equal it, else Refused ("the project's HEAD moved since the card; nothing was started"). `plan_snapshot(path, sha)`; an `IntakeError` (symlink, odd entry) is Refused with its text.
5. Create the job under the job lock (`job.file.exists()` check, as issue), `move(READING)`, one `rj.live(...)` confirmation with the limits printed (project, commit sha12, files kept and withheld, model, cap, "the files of the copy and your question go to <provider>; nothing else leaves the machine"), then `project_reader.run_reader(prepare=lambda d: make_source(d, path, sha, plan))`.
6. Map the result: `REPORTED` -> write `result.json` fields into the job dir as `report.json` (answer, findings, unknown, dropped + the snapshot's public form) and `REPORT.md` (rendered by the harness, quotes through `codetask.review.fence`; first line "Read from <repo> at commit <sha12>: N files, M withheld. A model's reading, not a proof."), move to REPORT_READY; `FAILED` and `FAILED_BUDGET` -> FAILED with the reason; `BLOCKED` -> BLOCKED. The stage's money is booked through the ledger exactly as the writers' (`spent_nano`, reconcile). After any terminal state the run's `source` directory is deleted (PR 1 note: Argus's copy is 86 MB).
7. A crash in READING leaves a job a resume finishes. `deps` is `rj.Deps` as for the writers.

`status_lines(job)`: project, commit, files kept/withheld, state, spent, for REPORT_READY the answer's first 300 characters and "argus pread report <job>"; for FAILED/BLOCKED the reason. `resume(job, cfg, deps)`: only READING; re-registers the key, recomputes the plan and **refuses** (Refused, with `argus abandon` and a new `pread new` as the way out) if its `snapshot_sha256` differs from the job's (rules, keys or the commit changed), else `run_reader(resume=True)`. `abandon`: no special case (nothing is orphaned); `argus resume` on a terminal job refuses as for the others.

`router/job.py` dispatch points to extend (each with a test): `Job.move` LEGAL (152-163), `resume` (1426-1440), `status` (2052-2085), and the "kind" check of anything that lists jobs by kind (`_exposure_scan` is PR 4). `rj.VIA` unchanged.

## 3. The CLI (scripts/argus.py)

```
argus pread new --repo R (--question T | --question-file F) [--commit SHA] [--job-id ID] [--via ui] [--key-file P [--yes]]
argus pread report JOB          prints REPORT.md of a REPORT_READY job (read only, no key, no model)
argus status | resume | abandon JOB     (the generic commands, dispatched by kind)
```

`pread new` prints `rj.status(...)` and exits 0 only for REPORT_READY (as `issue new` for AWAITING_HUMAN). `--yes` needs `--key-file`, as for the writers. The chat (PR 4) will start it with `--commit <full sha of the card>`, never `--max-usd` or a path.

## 4. Money

One attempt, `turn.cap_usd` reserved before the first send, worst case booked on a failure, `reconcile_ledger` as everywhere; the job's `max_usd` bounds the sum. No new payment path; every call through `harness/llm.py` (the stage already does). The chat's day cap (`chat.daily_cap_usd`) counting of this kind is **PR 4** (the five places named in Rev 1); until then a terminal-started job is counted by nobody's fence, which is the same as the other terminal jobs.

## 5. Tests (written first, failing on the old tree)

- config pins: block, role (model, no fallbacks, `max_output_tokens`), tools entry, K2 (`argus-agent` absent from `issue_writer.repos`), path equality, `turn <= max`, free model refused for the role.
- `new`: unregistered repo, question 19/2001 chars, no key, cap too small, a symlink commit, `--commit` not HEAD, `--commit` equal; a job id shape with `via`; the confirmation text names provider, counts and cap; a refusal creates no job.
- the run: REPORTED -> REPORT_READY with `report.json` and `REPORT.md` (header line, fenced quotes, "not a proof"); FAILED (nothing passes) -> FAILED; the provider's refusal -> BLOCKED; `source` deleted at every terminal state; a withheld file never appears in the model's tool answers; the key value in a file withholds it (registered before planning).
- resume: after a crash in READING it finishes without buying again; a changed `snapshot_sha256` refuses; terminal jobs refuse.
- `job.py`: LEGAL transitions of the kind, `resume`, `status`, `abandon`, and that other kinds' LEGAL are unchanged.
- CLI: `pread new` and `pread report` through `main()` with a fake model; exit codes; `--yes` without `--key-file` refuses.
- money: ledger reconciles to the stage's calls; the cap refuses before sending when the reservation does not fit.

## 6. Mutants (the reviewer writes the list; run once)

Registered key after planning; commit check skipped; plan not compared on resume; `source` kept at a terminal state; a withheld file copied; unregistered repo accepted; `argus-agent` added to `issue_writer.repos`; fallback model added to the role; `tools.project_reader` gaining a write tool; LEGAL allowing READING -> NEW; the report rendered without the fence or without the "not a proof" line; `--yes` accepted without a key file; `pread report` on a non-REPORT_READY job printing a partial text; the cap not checked against `turn`.

## 7. After the merge: the first real runs (Claude, from the terminal)

Three runs on real questions (one per project, Argus included), each logged in `pilots/project_research_v0/RESULT.md`: question, cost, findings kept and dropped, withheld counts, and whether Atha found the answer right. Atha reviews the $0.30 cap and the model on that evidence. The key is passed only in the `--key-file openrouter=...` form the guard hook allows.

## 8. Not in this PR

The chat action and card, the report endpoint and page, the day-cap counting, "Use as PRD input", the foreman's route and the capability sheet (PR 4, 5, 6). K2 step 1 (`SPEC_K2_STEP1.md`) after PR 1 (done) and an Opus review of that spec.

## 9. Open points for the reviewer

1. `resume` refuses on a changed snapshot digest: is that too strict (a rules bump between crash and resume strands a paid job)? The alternative, planning once and storing the kept list in the job, makes resume independent of rules at the price of a larger job file.
2. Is one attempt with `turn.cap_usd` 0.25 of 0.30 the right shape, or should the stage get the whole job cap?
3. Does deleting `source` at the terminal state conflict with anything that reads a job's run directory (status, the chat, `reconcile`)?

## Rev 1 (2026-12-02, after the Opus review: GO with twelve should-fixes folded in; no redesign). This section wins over the text above.

**Flow of `new` (S1, S2, S5, S7; replaces 2 steps 3-7).** Order, each refusal creating what the note says:
1. Checks 1-2 and the commit resolution (no key yet, nothing on disk): refusal = nothing created.
2. A key pre-read **only for the numbers on the confirmation screen**, with the same forbidden directories as `rj.live` (`deps.key_forbidden`, the jobs dir, the repo path). `plan_snapshot` for the card (a cache hit later). `IntakeError` -> `Refused`.
3. Create the job in `NEW` (under the lock, `exists()` check), store the plan's `snapshot_sha256`.
4. `with rj.live(deps, stage_config(cfg, turn cap), [role], text, job=job):` and **inside it, in this order**: `left_usd >= cap` else BLOCKED; `move(READING)`; the stage record `{"kind": "project_read", "run_id": f"{job.id}-r1", "cap_usd", "started_at"}` and a `stage_started` note (issue's shape: `runs_spent_nano` and `stage_data.project_job` read `run_id`); **re-run `plan_snapshot` now that `live` has registered the key**: if its `snapshot_sha256` differs from the stored one, abandon ("the snapshot changed after the confirmation"; this, not the pre-read, is the guarantee); make the copy (`make_source`) **before** `run_reader`; on `IntakeError`/`OSError` the stage is BLOCKED with usd 0 and the job BLOCKED ("the repository cannot be copied"); then `run_reader(prepare=lambda d: source, inputs={repo_name, commit, question, counts: plan.counts(), max_usd: stage cap})`.
5. `Refused` while the job is still `NEW` (declined confirmation, bad key) moves it to ABANDONED with no run directory. Nothing is copied before the "y" (a test).
6. The key registered by `live` is what the digest check protects; a test uses a fake provider key that no content pattern matches (an OpenRouter `sk-or-v1-...` is already caught by `sk-[A-Za-z0-9_-]{20,}` and would hide the mutant).

**Outcome table (S8; replaces 2 step 6 and the diagram's BLOCKED note).** BLOCKED: `pr.BLOCKED` (the provider refused), a job cap that does not fund the stage (the `left_usd` check), a copy that cannot be made. FAILED: `pr.FAILED` (`READ_FAILED`: malformed or nothing passed), `FAILED_BUDGET`, any other loop end (steps exhausted, truncated, context limit). REPORT_READY: `pr.REPORTED`. No log `what` outside `stage_data.LOG_WHAT` is written (or it is added there); `stage_data.TITLE_FROM` has no entry: no title is published, intended.

**Money and caps (open point 2, N5).** `turn.cap_usd = max_usd = 0.30` (one stage; the extra $0.05 would never be usable and the card must show what the stage can spend); the test `turn.cap_usd <= max_usd` stays. `roles.project_reader.max_output_tokens` 16384 as `issue_writer` (about $0.004 more reserved per call). `max_input_tokens` 40000 is measured on Argus in the first runs. `rj.live` gets `stage_config(cfg, turn cap)` as issue does.

**Resume (S4, open point 1; replaces 2 resume).** `again = (job.runs/f"{job.id}-r1"/"checkpoints.sqlite").exists()`; `run_reader(resume=again)`. The digest comparison is made **only when the copy must be rebuilt** (no `result.json` in the run and `source` missing); a finished run replays without the plan or the copy. A mismatch refuses with the way out (`argus abandon`, then a new `pread new`). `IntakeError` at resume -> `Refused` (no traceback through `main()`). The kept list is not stored in `job.json` (about 3,500 paths for Argus, rewritten by every note and read by every chat scan). A crash after the run ended and before the terminal move replays the finished graph and rewrites the report files idempotently.

**Abandon and the copy (S6, open point 3).** `rj.abandon` gets a `project_research` branch: after the move, under the lock, remove `<run>/source` and `source.part` of `<job>-r1`. LEGAL also allows `(REPORT_READY | FAILED | BLOCKED, ABANDONED)` as research's does, so the chat's `control.allowed()` never offers a button that fails. At every terminal outcome `source` and `source.part` are deleted **before** the terminal move and after the report files are written (a crash can never leave 86 MB under a terminal job); memo, events and `result.json` stay. Nothing kind-agnostic reads `source` (checked: status, list, budget, stage_data; the two readers that do open only issue and code runs); PR 4's report reader uses `report.json`, never `source`.

**The report (S3, S11).** PR 3 calls PR 2's `render_report(written, meta)` (no second renderer); tests pin its header, "...N files in the copy, M left out. A model's reading, not a proof.". `report.json` and `REPORT.md` are written atomically (`_write`) from `scrub_value`-ed values before the terminal move; `report_sha256` goes into `job.json`. `pread report JOB` refuses unless the kind is `project_research` and the state `REPORT_READY`, refuses a `REPORT.md` whose sha differs, and prints line by line through `rj.clean` (an escape sequence from a repo file never reaches the terminal). `status_lines` shows the answer's first 300 characters labelled "the model's text".

**Repository ref (S9; replaces 1 repos).** `~/Argus-agent`'s checkout is not on main (it was on `spec-kartu-setuju-approved`, 2026-11-17, while main is two weeks ahead, and `verify` switches that checkout's branch). Each repo takes an optional `ref` (default `HEAD`), resolved as `<ref>^{commit}` with clean git; `argus-agent: {path: "~/Argus-agent", ref: main}`. The card, the confirmation and the report header show the ref name next to the sha12. The plan reads git objects only, so a concurrent `verify` is safe. Whether `main` of that checkout is current is Atha's checkout to keep; the card shows the commit's date.

**K2 pin by path (S12).** No `issue_writer.repos` path may resolve to `project_research.repos["argus-agent"]`'s path or to `rj.ROOT`; plus `roles.project_reader.model` has a `prices` entry and a gateway upstream entry (a test pin).

**Scope (S10).** `--via` and `--job-id` are **cut from PR 3** and added in PR 4 together with the `_exposure_scan` branch, so no job is created `--via ui` before the day cap counts it. In PR 3 `pread new` takes `--repo`, `--question|--question-file`, `--commit`, `--key-file`, `--yes`. `--commit` must be exactly 40 lowercase hex (`snapshot_plan.FULL_SHA`), never `HEAD` or a prefix. `--yes` needs `--key-file`.

**Small fixes (N2-N4, N6).** The question's floor uses `len(question.strip()) >= 20`; a question matching `snapshot_plan.CONTENT_PATTERNS` or a registered value is refused (it goes to the provider). The "goes to <provider>" line is built from config (role provider and gateway upstream: "OpenRouter -> Anthropic"). For PR 4: `rj._needs_key(...)` returns tuples, compare `[k[0] for k in ...]`. `scripts/scoreboard.py` per-kind totals get `project_research` later (light lane). `argus resume` exits 0 only when the state string is exactly `router.research.REPORT_READY`: a test.

**Tests added to section 5.** No copy and no READING before the confirmation; a not-confirmed start leaves an ABANDONED job and no run dir (two cases); re-plan after the key with a digest mismatch refused (fake provider key); resume before the checkpoint exists (`resume=False`); `IntakeError` at copy -> BLOCKED, at resume -> Refused; `stage_data.project_job` accepts the job in every state and `runs_spent_nano` counts r1; abandon of READING removes `source` and `source.part`, of REPORT_READY works; `pread report` strips control and ANSI characters, refuses the wrong kind and a tampered report; `--commit HEAD`, a 12-char sha and uppercase hex refused; the K2 path pin; `ref: main` resolution; status at NEW, READING without a stage and each terminal state; the question on its stripped length; a key-like question refused.

**Mutants.** The reviewer's 50 (docs of the review, this thread) are the list; run once after the code, before the review of the diff is applied.
