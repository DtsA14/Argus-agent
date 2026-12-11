# SPEC_CASEBOOK_SYNC, Rev 0 (2026-12-11)

Advisory lane (AGENTS.md "Advisory lane"): a read-only scan that adds candidates to a file of its own; a short spec, a test that fails on the old code, one Opus review, the touched tests; no mutants, no full `verify_at`. Atha, 2026-12-11: "Kalo buku kasus pake finding sync juga kaya temuan pembaca patch bisa bro?" and "Ok mulai bikin speknya".

## Why

`docs/CASEBOOK.md` (PENDING R5) turns real incidents into permanent machine checks. Today an incident enters the book only when a person notices it and writes it down: the case "the chat said the PRD started but the CLI had refused it" was written only because it was asked about. The jobs directory already holds the trace of every failure in a structured form. R5 says the book is "filled backwards from the job trace". This adds the collecting half: a command that finds the candidates. Finding the ROOT CAUSE and the closing machine check stays manual (casebook rules 1-3); nothing here edits `CASEBOOK.md`.

## What it is

`argus casebook sync | list | show | mark`, in `router/casebook_sync.py`, modelled on `router/findings.py` (same store primitives: one JSON file beside the jobs directory, `casebook/candidates.json`; an exclusive lock; written through a directory descriptor as a unique temp file and a rename; never through a symlink; never over a damaged, oversize or other-version file). No model call, no network, no money, no hook in any job code: `sync` reads, and is run by a person (or later by a topic note), never automatically.

### The signals (Rev 0: the three that are structured and cheap)

1. **A job that failed or was blocked.** In `job.json` `log`, an entry `{"what": "state", "old", "new", "stage"?, "reason"?}` whose `new` is one of `DRAFT_FAILED`, `AGENT_FAILED`, `BLOCKED`, `REVIEW_INVALID`, `RESEARCH_FAILED`, `WRITE_FAILED`, `FAILED` (names as in `router/job.py` and the PRD/research writers; an unknown state is ignored). Candidate id `<job>.<index of the log entry>`, kind `job_failed`, with the job's kind (`code`, `prd`, `research`...), the repository name, the stage id, the `reason` text and the time.
2. **A queue that stopped.** `router/queue.py derive(q)` returns a status and a detail; for `STOPPED` (the money, `HEAD moved`, an item job that ended) the candidate id is `<queue id>.<first 8 hex of sha256(detail)>`, kind `queue_stopped`, with the detail and the repository. Read through `derive`, never by re-implementing it; an exception in `derive` skips that queue.
3. **A patch reader's concern** is NOT collected here: it is already the findings inbox (`argus findings sync`); a candidate of kind `job_failed` does not repeat it.

Not in Rev 0 (listed so the reviewer can say yes): a job `REJECTED` or `ABANDONED` by a human with a reason (50 and 29 jobs today, many are housekeeping: too noisy without a filter); a draft that the gates refused on the way (normal iteration, many per job); the chat's own refused starts (`REFUSED` steps live in the chat's state directory); ledger anomalies in a run's `result.json` (`budget_violations`, `usd_complete: false`); a failed `verify_at` or a CI run.

### A candidate

`{id, kind, status, job, queue, repo, job_kind, stage, state, reason, signature, at, first_seen, case, noise}`.
- `reason` is the harness's own text, cleaned like `findings.clean_text` (one line, at most 500 characters, a text that looks like a key is replaced by a marker and never stored). It is DATA: displayed fenced and labelled, never an instruction.
- `signature` groups repeats: the reason lowercased, hex runs of 6 or more, job and queue ids, numbers and quoted file paths replaced by `#`, cut at 80 characters, with `kind` and the new state in front. Ten `AGENT_FAILED` jobs that say "the agent reported a conflict with old tests" share one signature; a signature seen three or more times is itself a pattern worth a case.
- `status`: `open` (not investigated), `case` (it became a case of the casebook: `case` holds its id, `C16`), `noise` (an expected refusal that is not a gap: `noise` holds the reason, 10 to 500 characters, whoever types it).

### Commands

- `casebook sync [--jobs-dir D] [--queues-dir Q] [--casebook-dir C] [--via ui]`: idempotent; prints `{added, open, groups}`. At most `MAX_CANDIDATES = 2000` (a sync that would pass it writes nothing and says so).
- `casebook list [--all] [--by-signature]`: `open` ones (or all); `--by-signature` shows one line per signature with the count, the first and last time and one example job: the view that shows what repeats.
- `casebook show ID`: one candidate, the reason fenced as data.
- `casebook mark ID --case Cn` or `--noise --reason-file F` (`--note` is refused: no text in argv): moves an `open` candidate; a marked candidate is not changed again (refused, as in findings). For all candidates of one signature: `--signature SIG`.

## Safety and limits

Reads only `job.json` through the same directory-descriptor helpers as `findings._read_json_file` (`O_NOFOLLOW`, size cap 1 MiB per job file; a job whose file is damaged, oversize or not an object is skipped); queue files through `queue._load`/`derive`. Never raises into a caller (there is none: it is a command; an unreadable job is skipped and counted). Candidate texts come from model-influenced job text: they are cleaned, length-capped, key-screened, and printed with the terminal cleaner (`rj.clean`). The file path and the file name are fixed; the directory is `Path(jobs_dir).resolve().parent / "casebook"`.

## Tests (to write)

Fixture jobs dir with: an `AGENT_FAILED` job with a reason, a `BLOCKED` one, a `DRAFT_FAILED` without a reason, an `APPLIED` one, a `REJECTED` one with a reason (ignored), a damaged `job.json`, a symlinked job directory, a state name that is unknown. `sync` adds exactly the three failed ones, ids stable, a second `sync` adds nothing, a new log entry in a job adds one more; a reason with a key shape is withheld; a 5,000-character reason is cut; control characters and ANSI escapes are cleaned; signatures: two reasons that differ only in a job id, a number and a hex run share one, a different reason does not; queue: a stopped queue (HEAD moved) gives one candidate, a second sync none, a `derive` that raises is skipped; `list --by-signature` counts; `mark` transitions, refuses a second mark, refuses a bad id, a short or missing reason, a case id that is not `C<digits>`; the store: a damaged file, an oversize file, an other-version file and a symlinked directory are refused and never overwritten; the 2000 cap writes nothing; two syncs under the lock do not lose a candidate; the file is never written by `list` or `show`. A failing-before test: `sync` on today's jobs directory fixture finds the pos-kafe `AGENT_FAILED` with "the agent reported a conflict with old tests" (copied as a synthetic fixture, no repository text).

## Questions for the review

Are the three signals the right Rev 0 (what is missing that is cheap and structured)? Is the signature normalisation safe (does it over-merge different failures)? Is `noise` with a reason typed by anyone acceptable for an advisory file, or must it follow the findings rule (a human's reason)? Does anything here need the chat (no: display only later)? Is the "never automatic" rule right, or should the weekly GC report mention open candidates? What did I miss?

## Rev 1 (the Opus review, GO with R1-R7; these win over the text above)

- **R1, signal 2 is read from `queue.json`, not from `derive`** (`derive` runs `git rev-parse HEAD` in a path taken from a file and reads another jobs directory: that broke advisory condition 4, and its STOPPED detail changes with every commit and every settled dollar). `<qid>.closed` (kind `queue_closed`) for a closed queue with unfinished items (an item with no recorded job, or whose job is not `APPLIED` in the scan), the reason is the closing note; `<qid>.<n>.r<k>` (kind `queue_retry`) for each recorded retry of item n, the reason is the retry's `findings` text. The queue file goes through `queue.shape_ok` and the same safe reader as a job file. No `derive`, no git.
- **R2, the state set:** `DRAFT_FAILED, AGENT_FAILED, BLOCKED, REVIEW_INVALID, RESEARCH_FAILED, RESEARCH_INCONCLUSIVE, PLAN_FAILED, SYNTHESIS_FAILED, WRITE_FAILED, FAILED, REFUSED`. `HANDED_OFF` is a success and stays out. A candidate without a `reason` is allowed (`reason: null`).
- **R3, human endings:** `REJECTED` and `ABANDONED` become a candidate (kind `job_dropped`) only when `old` is `AWAITING_APPROVAL`, `NEW`, `DRAFTING` or `AGENT_RUNNING`; from `REVIEW_READY` (patch-reader concerns, the findings inbox, housekeeping) or from a failure state (a duplicate of the earlier entry) they are ignored.
- **R4, reading:** the jobs directory is opened with `O_DIRECTORY|O_NOFOLLOW`; each job directory is opened relative to it with `O_DIRECTORY|O_NOFOLLOW`; `job.json` relative to that, with `O_NOFOLLOW|O_NONBLOCK`, an `fstat` that it is a regular file, at most 1 MiB; every job inside `try/except Exception` (counted as skipped). The job id is the DIRECTORY NAME (`rj.JOB_ID`), never `data["job"]`. `findings._read_json_file` is NOT reused: it follows a symlinked directory and blocks on a FIFO.
- **R5, types:** `log` must be a list of dicts; `new`, `old`, `stage`, `reason`, `at` must be strings (else the entry is skipped or the field is null); `stage` must match `^[a-z][0-9]{1,3}$`; `repo` (the base name of `inputs.repo`) and `job_kind` are cleaned and length-capped like `reason`; `at` must look like a timestamp else null.
- **R6, signature at display time, not stored** (a later change of the rule must not split old candidates from new ones): lowercase; drop `(output of ...)`; job and queue ids to `<id>`; `\b[0-9a-f]{7,64}\b` to `<hex>`; unquoted paths (`(?<![\w/.-])[\w.-]*/[\w./-]+` and `\b[\w-]+\.(py|jsx?|tsx?|json|md|css|html)\b`) to `<path>`; `\$?\d[\d,]*(\.\d+)?` to `#`; collapse whitespace; key = `kind:state:` plus the text before the first `:`, `;` or `(` when that is at least 4 characters, else the first 60 characters.
- **R7, the store:** its own validator and writer (copied from `findings`, which are tied to the findings document), `MAX_BYTES = 2 MiB`, `MAX_CANDIDATES = 2000`; only the generic `clean_text` and `_lock` are imported. `noise` goes through `reason.check` from `--reason-file` and records `rj.actor(None)`; `mark` takes no text in argv. `--via` is left out until a chat route exists (that would be strict lane).
- Not built (stated): the optional stage-without-`ended_at` signal, run `result.json` anomalies (0 of 770 today), the chat's refused starts.
