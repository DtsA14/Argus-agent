# Argus

An agent you can leave alone: **its work is proven and its cost is locked.** Argus builds software changes with cheap models, and it will not spend
more than the cap you gave it, apply a patch you did not see, or lose a paid step to a crash. You drive it from a phone chat or a terminal.

It is an agent harness on LangGraph. What it guarantees (the part that matters):

- **Money is locked.** Every model call reserves its worst case first and is refused if it does not fit; every call is written to a ledger in integer
  nano-dollars; a step that was paid for is never paid for twice, even after a crash.
- **Code runs only in a sandbox.** What a model writes is executed in Docker with no network and a read-only root, never on the host.
- **A human decides what lands.** Nothing is pushed, merged or deployed by Argus. A draft is approved by you, a patch is installed by you, and each
  chat action is two steps (a card, then a confirm bound to that card).
- **Work is proven, not claimed.** A draft's tests must fail before the change and pass after it; two independent readers (Hy4 Flash and DeepSeek) read the numbers and
  the patch; what they flag you see on the card.

Current state: the newest `docs/HANDOFF_*.md`; open work: `PENDING.md` and `PENDING_PRIORITAS.md`; milestone and ADR history up to 2026-11-16: `docs/reviews/RECONCILIATION_2026-11-16.md`; the rules a reviewer applies: `AGENTS.md`; specs and their reviews:
`docs/reviews/`; measured pilots: `pilots/`.

## How it works today

You ask in the chat (or the terminal). The work goes through gates, each one a stage with its own cost cap:

```text
you --phone----> chat app --+   the foreman turns talk
you --terminal-> argus.py --+   into one proposal
                            v
          router/ (job.json = state of every job)

request
  v
PRD writer: reads the repo, writes up to
15 ordered issues + examples; the machine
checks clashes and examples
  v
[you accept the plan]
  v
QUEUE: one issue at a time, for each:
  drafter: plan + tests that fail first
  v
  [you approve the draft]  (install gates a-i)
  v
  agent (coder) works in the sandbox
  v
  acceptance: the draft's tests pass
  v
  readers: 2 models read numbers + patch
  v
  [you install]: one commit in the repo

also: research job, project reader,
findings inbox, env builder

every model call of every stage:
  harness/llm.py LLMCaller:
    reserve > refuse if no fit > call
     |--> ledger events.jsonl
     '--> memo   memo.sqlite
          (paid once, never twice)

code a model writes runs only in the
Docker sandbox: no network, read-only
```

- **Chat app** (`router/chat.py`, `router/chat_static/`): a phone page on 127.0.0.1. The one door through which capabilities are added, one at a time. What
  the foreman can propose is in `docs/CHAT_CAPABILITIES.md`.
- **Code job** (`router/job.py`, `codetask/`): optional research, drafter (`codetask/drafter.py`: a plan, a contract of what may change, and the tests), your
  approval, the agent in the sandbox (`codetask/run.py`), acceptance, the readers, your install (`argus apply`, one commit in a local registered repo).
- **PRD writer and queue** (`codetask/prd_writer.py`, `router/queue.py`): one request becomes an ordered list of issues; the queue runs them one at a time.
- **Research job** (`router/research.py`, `research/`): planner, web workers, synthesis, claim checker; each stage is a one-node graph.

## Models in use

Everything is in `config.yaml` (`providers`, `roles`, `prices`). The cheap models do the work; two different readers check it.

| Role | Model | Notes |
|---|---|---|
| drafter, PRD writer | Gemini 4 Hydrogen, thinking `medium` | since 2026-12-10; about 10x DeepSeek per token (a draft was $0.23 in the pilot); rollback in the config comments |
| coder (the agent) | DeepSeek V4.1 Flash via OpenRouter, effort `low` | |
| issue writer, foreman, project reader | DeepSeek V4.1 Flash via OpenRouter | |
| number and patch readers | two independent models (Hy4 Flash and DeepSeek) | both read each patch; what either flags shows on the card |
| judge (advice) | GLM 5.3 via OpenRouter | |
| research | DeepSeek Flash (direct) and free OpenRouter models | |

A model with no price in `config.yaml` is refused while the budget is finite. Prices are public figures; `usd_complete: false` marks a run with an unpriced call.

## Quick start

Needs Python 3.13 (`requirements.txt` is pinned to the versions the suite was verified with on it) and Docker: every code a model
writes runs in the Docker sandbox, and the sandbox tests are skipped (SANDBOX NOT AVAILABLE) when Docker is missing.

    python3.13 -m venv .venv && . .venv/bin/activate
    pip install -r requirements.txt

### The chat (the usual way)

    python scripts/argus.py chat serve --port 8711          # 127.0.0.1 only; a user systemd unit keeps it running

Keys are never typed into the page: the service is started with key files (see "Keys").

### The terminal

These need a provider key, a pinned sandbox image (see "Tools, path jail and sandbox") and a budget. Each command shows a confirmation screen with the
limits before anything is spent.

    # one code job: a drafter writes the tests, you approve, an agent works in the sandbox, you apply the patch
    python scripts/argus.py code --repo /path/to/repo --commit <sha> --issue-file issue.md --max-usd 1.5 --environment <name>
    python scripts/argus.py list                            # jobs and their state
    python scripts/argus.py status <job>
    python scripts/argus.py approve <job> --sha <draft sha> # then: patch-read-run, apply, stage (--help of each)

    # a request that becomes many issues, run one at a time
    python scripts/argus.py prd new --repo <name> --message-file request.txt
    python scripts/argus.py queue new|go|step|status|retry|close   # --help of each; `queue go` approves the list and its money

    # a research job
    python scripts/argus.py research --question "..." --max-usd 1.0

`python scripts/argus.py --help` lists every command (`prd`, `queue`, `issue`, `findings`, `pread`, `env`, `manager`, `chat`, ...). Each stage's cap
(`prd_writer.turn`, `drafter.attempt_usd`, `code_task`, ...) is in `config.yaml`.

### Keys

- A terminal asks for the key and never echoes it. Without a terminal use `--key-file PATH` (a 0600 file of yours outside every repository and `jobs/`) and
  `--yes`; a stage that needs keys of several providers takes `--key-file PROVIDER=PATH` once per provider.
- The chat service gives each job one key file; a stage whose model belongs to another provider finds that provider's file in the service's environment
  (`ARGUS_KEY_FILE_<PROVIDER>`, for example `ARGUS_KEY_FILE_GEMINI`). A key of the wrong shape is refused before anything is sent.
- Keys are registered with a redactor and never reach a log, a job file or an error text. No key goes in a repository.

### Verify

    bash scripts/precheck.sh               # about a minute: the tests of what a change touches (not a proof)
    bash scripts/verify_at.sh <commit>     # the full suite on that commit in its own worktree (about 17 minutes); evidence goes to verification/
    bash scripts/verify.sh                 # the same in this checkout: fresh venv, pinned dependencies

A change is not done on `precheck` alone: `verify_at` runs everything, including the Docker sandbox tests (a skipped sandbox test fails the run).

## Where things are

| Path | What |
|---|---|
| `router/` | job and queue state, the chat app, cards, install gates, readers, findings |
| `codetask/` | drafter, code task (setup, agent, acceptance), PRD and issue writers, research stage |
| `harness/` | `LLMCaller`, ledger, memo, step commit, budget reservation |
| `models/` | providers (Anthropic, OpenAI, DeepSeek, OpenRouter gateway, Gemini), prices, peak windows |
| `tools/` | path jail and the Docker sandbox |
| `research/`, `acceptance/` | research stages (planner, workers, synthesis, claim checker); the code task's contract, intake, verdict and leak checks |
| `scripts/` | `argus.py` (the real entry point), `precheck.sh`, `verify_at.sh`, image builders |
| `environments/` | one sandbox environment per target repository (a base image and pinned dependencies), e.g. `ledger_py312`, `pwa_node22` |
| `deploy/systemd/` | user systemd units: the chat and control services, the staging proxy, monitor and restart, the workspace report (deletes nothing) |
| `evals/` | eval sets and their runner (`v1`, `budget_v1`, `research_v0`, `search_v1`) |
| `verification/` | evidence: `verify_at` logs, mutant runs, live eval and calibration runs, scoreboards |
| `docs/` | the newest `HANDOFF_*.md` (current state), `CASEBOOK.md`, `CHAT_CAPABILITIES.md` (the foreman's sheet, pinned by sha256) |
| `docs/reviews/` | one spec per capability, with the reviews that shaped it |
| `pilots/` | measured trials (what was tried, what it cost, what it showed) |
| `graph.py`, `main.py` | the M1-M3 demo graph: the reference for the budget and crash-resume tests, not a production path |

## Reference: guarantees in detail

The sections below describe the harness every pipeline shares. Items marked *(demo graph)* belong to `main.py` only.

### What a run leaves behind

Every run writes `events.jsonl` (the ledger) and `result.json`. The result of the demo run `python main.py --scenario pass`:

```json
{
  "status": "DONE",
  "stop_reason": "",
  "iteration": 1,
  "tokens_used": 11500,
  "tokens_spent": 11500,
  "usd_billed": 0.0,
  "usd_complete": true,
  "llm_calls": 0,
  "llm_calls_unknown": 0,
  "budget_violations": 0,
  "events_skipped": 0
}
```

`tokens_used` is the accounted figure and `tokens_spent` what really ran (they differ only after a crash). `usd_complete: false`
means some call had no known price, so `usd_billed` is a lower bound. `llm_calls_unknown` counts calls that were started and never
answered (the process died mid-request); they are charged at their worst case.

One model call in the ledger of a real run (a PRD writer turn from the weeks when that role ran Haiku 5.5 through OpenRouter; it runs Gemini now; only
the main fields), written in integer nano-dollars:

```json
{"event": "llm_call_started", "call_id": "3bd961c069b1", "model": "openrouter:anthropic/claude-haiku-5.5", "est_input": 5178, "worst_usd_nano": 8709800}
{"event": "llm_call", "call_id": "3bd961c069b1", "status": "ok", "input_tokens": 4558, "output_tokens": 182, "usd_nano": 546800, "charged": "actual", "stop_reason": "tool_calls"}
```

The first line is written before the request with the worst case the reservation must cover; the second after it, with what
the provider billed. The same `call_id` ties them together.

### Budget guarantees

- **Tokens (hard):** an iteration starts only if its worst-case cost (`token_estimates`,
  orchestrator + `max_workers` workers + synthesize + evaluator) fits in what is left, so
  `tokens_used <= max_tokens` always. A node reporting more than its estimate raises
  `EstimateExceeded`; a plan wider than `max_workers` raises `PlanRejected`.
- **USD (hard):** same reservation rule with `budget.max_usd`; each node's worst case is its token
  estimate at the dearer of its model's input/output rate (times the peak multiplier). Models without a
  price are refused unless `budget.allow_unpriced: true`.
- **Per request (harness/llm.py):** every model call goes through `LLMCaller`. It counts input tokens
  over the whole context (content, assistant tool calls and their arguments, tool results, tool schemas),
  sets `max_tokens` to what is left of the node's reservation in tokens and USD, and refuses before
  sending when that is below `llm.min_output_tokens`. SDK-internal retries are disabled so no attempt
  escapes the ledger.
- **How hard is the cap?** With an exact counter (Anthropic) charges cannot exceed the reservation.
  With a heuristic counter (OpenAI, DeepSeek) the cap holds against an estimate with a margin: if a
  provider bills more input than estimated and the node goes over, that is a `budget_violation`, logged,
  further calls are refused, and the run ends `FAILED_BUDGET`. Detected and reported, but **not an
  absolute financial cap**.
- **Unpriced models** are refused whenever `max_usd` is finite (`allow_unpriced` only applies with
  `max_usd: null`). Their cost is recorded as unknown (`null`) per call, never as $0. A run's total `usd_billed` is then the sum of the
  priced calls only (a lower bound), and `result.json` shows `usd_complete: false`. Whatever adds costs up (the eval
  runner, `scripts/run_series.py`) treats a run whose `usd_billed` is missing, or whose `usd_complete` is not true, as
  unknown, stops, and reports the amount as a lower bound, never as a total.
- **Ledger lifecycle:** `llm_call_started` (with a `call_id` and the worst case) is written before each
  request, the final `llm_call` after it, and only then is the reservation charged (even if writing the
  ledger fails). A started call with no final event, because the process died mid-request, is
  reconciled as `unknown_after_crash` at worst case (`reconcile_ledger`, `llm_calls_unknown` in
  `result.json`). Errors record `delivery`: `received` (the provider answered with a status) or
  `unknown` (timeout or connection error: it may or may not have been processed or billed).
- Money is accounted in **integer nano-dollars** (`usd_nano`), so the ledger and the reservations sum
  exactly. `meta` passed to a call is limited to `run_id, node, task, iteration, step, tool_call_id`.
- **Iterations (hard, demo graph):** checked before each iteration.
- **Time (soft, demo graph):** `max_seconds` is the sum of node run times (parallel workers add up),
  checked between iterations only. It does not interrupt a running node.
- **Stagnation (demo graph):** a score that is equal or lower than the best so far is a stale round;
  `stagnation_rounds` stale rounds in a row stop the run. Status priority: passed > budget > stagnation.
- Every run ends with a `run_end` event and `result.json` carrying `status` and `stop_reason`.

### Crash-resume guarantees

Against a hard crash, "exactly once" is impossible: work can finish and the process can die before
its result is saved. What the harness guarantees (tested, including 50 parallel-worker crashes):

1. The resumed run ends with the same outcome and the same `tokens_used` as an uninterrupted run.
2. A node run whose result was committed to the memo (`result_committed`) is never performed again;
   if LangGraph schedules it again, the memo answers (`memo_hit`).
3. Work is redone only when it had no committed result at the crash: a node still running, or one
   that finished in the short window before its commit. `tokens_spent` in `result.json` (sum of
   `body_done` events) shows that real extra spend; `tokens_used` stays the accounted figure.

Inside an agent loop (LLM worker, phase 2c) the same holds **per step**: each model reply and each
tool result is committed to the memo before the loop moves on, keyed by the step's input identity
(messages so far, tool schemas, model; tool steps also by their requesting LLM step and the tool's
version). On resume, committed steps are replayed with zero model calls and zero tool runs, and a
changed instruction, feedback, model or tool version never reuses an old entry. A node run's
reservation is restored from the ledger after a crash, so its limit holds across processes.

Consequence for real tools: anything with side effects (files, messages, payments) must be safe to
run twice for the same `(node, task, iteration)`, e.g. write to a temp file and rename.

Simulate crashes yourself: `python main.py --crash-at worker`, or `--crash-at worker@after_commit`,
then the same command with `--resume`. A fresh run refuses an existing `--run-id`.
Inside nodes: `orchestrator@after_llm`, `worker@after_llm` (reply not yet committed),
`worker@llm_committed`, `worker@tool_committed`.

### Tools, path jail and sandbox

- **File tools** go through `tools/fs.py` (`PathJail`): paths are relative to an allowed root; absolute
  paths, `..` above the root and NUL bytes are refused. No symlink is followed anywhere below the
  root: each directory is opened with `openat(O_DIRECTORY|O_NOFOLLOW)` relative to its already-opened
  parent and the file relative to its directory's descriptor, so swapping a parent directory for a
  symlink mid-operation cannot redirect it outside. Only regular files are read. Writes are atomic
  (temp, fsync, `renameat`, fsync of the directory) and safe to repeat. The report is written inside
  the run directory only.
- **Path jail threat model:** holds against any path from the model and against a concurrent local
  process modifying directories *inside* the root (e.g. sandboxed code writing in its workspace).
  Not covered: an attacker who can change the root path or anything above it (trusted configuration).
- **`RunPython`** (LLM workers) runs in Docker (`tools/sandbox.py`): no network, read-only root fs,
  user nobody, no capabilities (bounding set empty), `no-new-privileges`, memory/CPU/pids limits,
  only `/workspace/<task>` writable, data read-only, wall-clock timeout that kills and removes the
  container. There is **no unsandboxed fallback**. Enable with `sandbox.kind: docker`.
- **Output is bounded on the host:** stdout and stderr are drained in chunks; the harness keeps at most
  `max_output_bytes` per stream and discards the rest (it never stops reading, so the code cannot
  block on a full pipe). Past `kill_after_output_bytes` in total the container is killed early.
  Container logging is off (`--log-driver none`), so output is never copied to the host disk either.
- **Cleanup is bounded:** after a timeout or output flood, kill/remove/waits share one
  `cleanup_timeout_s` budget, so a hung Docker daemon cannot stretch a call much past
  `timeout_s + cleanup_timeout_s`. Removal is confirmed with `docker ps`; if it cannot be confirmed the
  result has `cleanup_failed: true` and a `sandbox_cleanup_failed` event names the container.
- The image must be **pinned** (`name@sha256:...` or an image id). On a machine with registry access:
  `bash scripts/pin_sandbox_image.sh` (writes `.sandbox_image`). Without registry access:
  `bash scripts/build_local_sandbox_image.sh` (builds one from the local python3 with `docker import`).
  The pinned image is part of the RunPython tool version, so a new image never reuses memo results.
- `tests/test_sandbox.py` checks each flag's effect from inside a real container (mounts, CapBnd,
  cgroup limits, OOM kill, fork bomb, timeout cleanup). Skipped sandbox tests make `verify.sh` FAIL
  unless `ARGUS_SANDBOX_OPTIONAL=1`.

### Providers and models

Everything lives in `config.yaml` (`providers`, `roles`, `prices`).

- Keys: see "Keys" above. Environment variables (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `DEEPSEEK_API_KEY`, `OPENROUTER_API_KEY`, `GEMINI_API_KEY`) are what a stage sets for its own run; never put keys in files of a repository.
- Swap a model for one demo run: `python main.py --model worker=deepseek:deepseek-flash`. Swap permanently: edit `roles.<role>.model` in `config.yaml`.
- Add an OpenAI-style provider: an entry with `kind: openai_compatible` and a `base_url`. No code. A new kind of provider: `@register_kind("name")` in `models/registry.py`.

#### Gemini (native endpoint, since 2026-12-10)

`kind: gemini` (`models/gemini.py`) talks to Google's own `generateContent`, not the OpenAI-compatible endpoint (AI Studio keys start with `AQ.` and that endpoint refuses them).
Key: `GEMINI_API_KEY`, from a project with an active billing account (paid terms: prompts are not used to improve Google's products). What the adapter does that others do not:

- **Thinking.** The role's `params: {thinking_level: low|medium|high}` is required (the model cannot think nothing). Thinking tokens are reported apart and billed as output: they are added to the
  output tokens so the ledger does not undercount.
- **Tools and thought signatures.** `bind_tools` sends function declarations; a reply's `parts` are kept verbatim in the message (`additional_kwargs["gemini_parts"]`) and carried by the step memo
  (`harness/steps.py`), because Google refuses a later call that does not send each signature back unchanged. A resumed run therefore sends the same request.
- **Live roles.** The drafter and the PRD writer run on `gemini:gemini-4-hydrogen` at `medium`. The measurement is in `pilots/gemini_drafter_v0/RESULT.md` (one draft per level on pos-kafe issue 6;
  not a proof); the rollback to DeepSeek is written in the comments of `config.yaml` next to each role.
- **Check it live:** `python scripts/argus.py gemini-tools-check <dir> --key-file gemini=PATH --yes` runs one made-up two-tool task (no repository data) and prints calls, signature and cost.
- **Keys in the chat.** The chat gives each job one key file. A stage whose model is of another provider finds that provider's own file in `ARGUS_KEY_FILE_<PROVIDER>` (for example
  `ARGUS_KEY_FILE_GEMINI`, set in the chat service's environment); a key of the wrong shape is refused before anything is sent (`docs/reviews/SPEC_PROVIDER_KEY_ENV.md`).

### Verify against the real APIs (needs your keys)

    python scripts/smoke_models.py                  # key, model id, chat, tool calling, cost per role
    python scripts/smoke_models.py --list --grep gpt   # which model ids the provider really offers

No role uses the direct OpenAI provider today; confirm a model id with `--list` before pointing a role at it.
Prices are public figures; each block of `prices` in `config.yaml` says where and when it was checked (Anthropic 2026-10-22, DeepSeek
2026-10-23, OpenRouter 2026-11-04 to 2026-11-10, Gemini 2026-12-10). A call to a model with no price is refused unless the budget is unlimited and
`budget.allow_unpriced` is on.

### Node implementations (demo graph)

`impl` in `config.yaml` picks each node's implementation: `fake` (deterministic, no model calls) or
`llm` (real model through `harness/llm.py`). Per run: `--impl orchestrator=llm`.

Try the LLM orchestrator offline with the scripted `fake` provider:

    ARGUS_FAKE_SCRIPT=script.json python main.py --impl orchestrator=llm --model orchestrator=fake:scripted

where `script.json` is a list of replies, e.g. `[{"tool_calls": [{"name": "SubmitPlan", "args": {...}, "id": "p1"}]}]`.
See `tests/test_orchestrator_llm.py` for complete plans. `--config other.yaml` runs with another config file.

### The demo graph (`main.py`)

`main.py` runs a small graph on fake nodes: no keys, no cost. It is the reference for the budget and crash-resume tests, not a production path.

    python main.py --scenario fail_then_pass        # pass | fail_then_pass | never_pass | flaky
    python -m pytest -q

```text
orchestrator > workers (parallel) > synthesize > evaluator
      ^                                              |
      '------ score too low, budget left ------------'
evaluator: pass, budget or stagnation > run_end + result.json
```


### Notes

- DeepSeek charges 2x on weekdays 01-04 and 06-10 UTC (08-11 and 13-17 WIB); `models/pricing.py` models this.
- Gemini 4 Hydrogen costs $1.50 input, $7.50 output (thinking included) and $0.075 cached input per million tokens, about 10 times DeepSeek: a drafter draft was $0.23 at `medium` in the pilot,
  and the PRD writer's turn cap is $2.00 (a PRD job $4.00) because one call at the largest context can reserve about $0.93.
- Checkpoints use `durability="sync"` so a hard crash does not lose the last step.
