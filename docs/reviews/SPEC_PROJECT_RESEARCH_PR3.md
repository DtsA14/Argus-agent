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
