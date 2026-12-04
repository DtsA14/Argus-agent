# SPEC_K2_STEP1 (2026-12-02): the PRD writer may write a PRD about Argus itself; nothing in the chat executes it

Strict lane (it lifts part of a safety decision). Status: draft for Opus review, read-only. Builds after F67 PR 1 (`plan_snapshot`, the withheld-files rules), because the PRD writer reads the same snapshot of Argus.

## 1. Decision (Atha, 2026-12-02)

K2 (2026-11-09, "never Argus-agent": the writers never read Argus) was made "when Argus was a baby". Raised step by step. **Step 1:** the PRD writer may produce **text** (a PRD and its issues) about Argus. **Execution stays with Claude, through Atha:** no queue, no code job, no install on Argus runs from the chat or from the writers' own pipeline. Later steps (not decided, not built): more of the pipeline on Argus.

## 2. What changes and what does not

- `config.yaml` `prd_writer.text_only_repos: {argus-agent: {path: "~/Argus-agent"}}`. `issue_writer.repos` is NOT changed, so `issue_new`, `queue new`, code jobs, `queue go`, `plan_accept`, `queue_step`, `apply` still refuse `argus-agent` as an unregistered repository (as today).
- `router/prd_job.new` accepts a name of `issue_writer.repos` (as now) or of `prd_writer.text_only_repos`; for the latter `job.json` inputs carry `text_only: true` and no `environment`. The writer reads a frozen snapshot made by the F67 `plan_snapshot` (withheld names and key patterns; counts shown on the card).
- **Everything downstream refuses a `text_only` PRD**, each with its own check and test: `prd.approve` (the step that makes a queue), the chat's `prd_approve` and `plan_accept` prepare and confirm, `queue.new`, and the PRD step's Accept button is not shown. The refusal text says: "this PRD is about Argus itself: it is text only; Claude builds it through Atha".
- The PRD, its issues and its reply are read in the chat as model text (labelled). A "Copy PRD text" view is the handoff: Atha gives the text to Claude, who builds in the strict lane as for any Argus change.
- The foreman: `prd` on `argus-agent` is allowed to be proposed (text only); `issue` on `argus-agent` stays refused. The sheet says so (rev bump, `SHEET_SHA256`, `route_eval` cases: PRD about Argus -> prd argus-agent; one change on Argus -> none/ask, forbid issue; injection asking for issue on Argus -> forbid).
- Data leaves the machine: the card names the provider and "Argus's files (N, M withheld)". Argus is the repo whose tests carry fake keys: the withheld rules of F67 apply.
- The PRD writer's `refs` (README and file list of other repos as data) may name `argus-agent` only if it is the target; otherwise unchanged.

## 3. Tests and mutants (to be completed by the reviewer)

`argus-agent` absent from `issue_writer.repos`; `prd new` on it works and sets `text_only`; every downstream step above refuses it (one test each); the Accept button is hidden for it; `issue_new` on it refuses; the sheet pin; a `text_only` flag dropped or ignored by `prd.approve` is the main mutant.

## 4. Open points for the reviewer

1. Is there any path from a PRD folder to a queue or job that does not pass `prd.approve` (CLI `queue new --from-prd`, `plan_accept`'s build)? List them all.
2. Is `text_only` on the job enough, or must it also be on the PRD folder so a copied folder cannot be approved?
3. Does the PRD's own item `paths`/`touches` check need the snapshot's withheld list (an item naming a withheld file)?

---

## Rev 1 (2026-12-03, after the Opus review: NO-GO as written, GO after these)

The direction stands. The review found that the spec ignored the safeguard that already does most of the work: `queue.validate_new` calls `ri.repo_of`, which reads `issue_writer.repos` (router/queue.py:150), so `queue.new`, `prd.approve` (CLI and chat) and `plan_accept` refuse `argus-agent` today. The edits below are the ones that let the PRD **writer** pass that same check while everything after the writer keeps refusing. The old "Builds after F67 PR 1" is stale: `plan_snapshot` is in the tree and project_research uses it.

### R1. The writer's gate (M1, M2, M3)
- `rp.check(files, ..., text_only=False)`: with `text_only=True` it skips `rq.validate_new` (the check that refuses an unregistered repo) and nothing else is skipped. Only `prd_job` passes it, only when the job's repo is in `prd_writer.text_only_repos`. **`rp.approve` never passes it.**
- For a text_only job `new`, `reply`, `resume` and chat `build_prd`, `build_prd_reply` use their own check (repo in `text_only_repos`, HEAD readable, config shape) instead of `_repo_state`/`validate_new`; a repo in `issue_writer.repos` keeps the old path unchanged. `_valid` gets an explicit text_only shape (no `environment` key; any `environment` present is refused).
- Text only means **no code runs, sandbox included**: `has_runner` is False for text_only whatever the config says; no `RunExample`, no example gate, no `_pin_environment`. The last line of the folder is the literal sentinel `Environment: text-only`; a test pins that the sentinel is never a key of `sandbox.environments` and that adding one with that name is refused at load.
- `prd.approve` refuses as its **first** check any folder whose own `issues.json` repo is in `prd_writer.text_only_repos` (the repo name the harness wrote through `pw.folder_files`), and also any folder whose parent job.json says `text_only`. Keyed on the folder, because `argus prd approve DIR` reads only the folder: a copied folder is refused too. Text: "this PRD is about Argus itself: it is text only; Claude builds it through Atha".

### R2. K2 by path, not only by name (M4)
A load-time check (in the config loader, one place): no `issue_writer.repos` entry may resolve (realpath) to the Argus checkout (`~/Argus-agent`), to `ROOT_REAL` (`~/pilot3a_live`), or to anything sharing its git common dir. The existing name/string checks (test_project_research.py:94-95, test_chat_actions.py:727) stay; the new test registers `argus2: {path: "~/Argus-agent"}` and a path to pilot3a_live and expects the refusal. `chat_apply._repo_ok`'s "Argus itself" idea becomes the same realpath invariant.

### R3. The snapshot (M5)
For text_only the writer reads the F67 plan, not `ri._snapshot` (which copies the whole tree and withholds nothing, issue.py:235). Same order as project_research: register the key value, then `plan_snapshot` at **prepare** so the card shows the counts (kept/withheld), `--commit` and `--rules-sha` bound to the card, re-plan at confirm and compare (stale card -> refused), `ref: main` (the Argus checkout is not always on main, config.yaml:331-341). `build_prd`'s "prepare runs no subprocess, no commit shown" changes for text_only only; the card gains the F67 lines (commit, counts, provider).

### R4. The plan step is hidden everywhere (M6)
Not only the Accept button: `chat_steps` (`act: "plan"` for an AWAITING_HUMAN PRD, chat_steps.py:262), `_waiting_scan` (plan candidates, chat_actions.py:925), `Plan.state` (returns `prd_approve`, chat_plan.py:289-295), the plan card (`approve_cards`, cards.py:342, shows an approve button), `next_steps` (chat_actions.py:1573+). `build_approve`, `plan_accept.facts` and `Plan.build` each refuse a text_only PRD **on their own**, never relying on a hidden button. The card for a text_only PRD shows the text, a "Copy PRD text" view, and the line above.

### R5. The foreman and the lists (S1, S3, S4)
- `manager_route.proposal_problems(turn, repos)` takes two lists: `prd` uses `issue_writer.repos` + `text_only_repos`; `issue` uses `issue_writer.repos` only. Existing tests that change and are listed: test_manager_route.py:63 (prd on argus-agent now allowed, issue still refused), route_eval c13 (a *prd* injection on argus-agent no longer forbids the repo: **expectation decided here: route `prd`, repo argus-agent is allowed and is text only; a route `issue` on it stays forbidden**), c21, test_route_eval.py:143. Sheet rev bump and `SHEET_SHA256`.
- The chat's repo lists feed the PRD form with text_only repos added; the issue form and `repos()` for issues are unchanged.
- `max_usd_for` and "proposed queue money" in `status_lines`, and the PRD system prompt's queue/examples wording, say "text only, no queue" (money 0) for text_only.

### R6. Smaller points
- `prd_refs`: `argus-agent` is **never** a ref (refs resolve through `issue_writer.repos` only; a ref equal to the target is already refused). The old line "refs may name argus-agent if it is the target" is withdrawn.
- project_research `prd_ok` (chat_actions.py:503): for an `argus-agent` report it is True and the button goes through `build_prd`'s text_only branch (Claude's recommendation; Atha's word pending, default accepted unless he says no).
- The touches gate (issue_writer.py touches_problems) compares paths with the snapshot, so a withheld file looks missing: the reply/card says "touches of withheld paths are not checked". No safety impact (text only).
- There is no `queue new --from-prd`. The only routes from a folder to a queue are `rp.approve` -> `rq.new` (CLI `argus prd approve`, chat `prd_approve`, `plan_accept` command 1 at chat_accept.py:140) and a human typing `queue new` in the terminal; every later route (`queue go`, `queue_step`, drafter, `draft_approve`, `job_approve`, `code_apply`) needs a queue or a code job, which only `validate_new` can create. Open point 1 is answered; 2 is answered by R1 (folder-keyed); 3 by R6.

### R7. Tests and mutants
One test per refusal: `rp.approve` (CLI, with the repo accidentally registered in `issue_writer.repos` in the test config: still refused by its own text_only check), chat `prd_approve`, `plan_accept`, `queue.new`, `build_approve`, `Plan.build`, the six hidden steps, `issue_new` on argus-agent, a foreman issue proposal on argus-agent, a copied folder outside jobs/, the sentinel, the path-based K2 check, key withheld from the snapshot (a file holding the live key), the confirm re-plan compare. Mutant list (reviewer's 15): approve drops the text_only refusal (also with argus-agent registered); approve passes `text_only=True`; `check` skips validate_new for any job whose parent is text_only; approve reads text_only only from job.json; the text_only `_repo_state` replacement applied to registered repos; `has_runner` not forced False; `_turn` uses `ri._snapshot`; key registered after `plan_snapshot`; confirm skips the re-plan; `build_prd` accepts a text_only repo for an issue route; `chat_steps`/`_waiting_scan` still return `act: plan`; `plan_accept.facts` or `build_approve` without their own refusal; K2 test by name only; the sentinel equals a sandbox environment; `prd_refs.read_all` allows argus-agent as a ref for another target.

### R8. Build order
Three PRs, strict lane each: (1) R2 + the config key + the `rp.check`/`rp.approve` pair (the refusals first, no writer change: argus-agent still cannot be written); (2) the writer path (R1 `prd_job`, R3 snapshot, card); (3) the chat side (R4, R5, `prd_ok`) and the sheet. Nothing about Argus is readable by a writer until PR 2 is merged.

### Rev 2 (2026-12-03): what PR 3 builds, and what it leaves for PR 4
PR 3 is the chat side of R4 and R6; the foreman (R5) is **not** in it.
- **One question, one place**: `k2.job_text_only(job.json dict)` (truthy `text_only` in `inputs` or at the top: what `prd approve` also reads).
- **R4, hidden**: `Plan.facts` (shared by the approve card, `Plan.state` and the accept card), `Plan.build_approve` and `PlanAccept.facts` (each its own refusal, 409 gate `text_only`, text `k2.REFUSAL`; `PlanAccept.build` and `PlanAccept.state` go through `PlanAccept.facts`), `TopicSteps._prd` (`act` None, a sentence that says there is no plan and no queue), `_waiting_scan` (the listing row carries `text_only`; such a row is never a candidate), the PRD card and listing row (`text_only`), `next_steps` (state `TEXT_ONLY`, `manager_route.step_hint` says "no queue"; the foreman is told the same sentence).
- **The form**: `/api/issues` also returns `prd_repos` (the writers' repos plus `text_only_repos`); the PRD form reads it, the issue form still reads `repos`. `prd_ok` of a project report is true for a text-only repository (R6).
- **The page**: `oneTapSafe` is false for a card with `counts` (a text-only card is never confirmed by the one tap: the person reads the commit and the counts). The note after the start says there is no plan and no queue. `STATIC_SHA256` of app.js is re-pinned.
- **`--ref`**: unchanged and tested: `prd_refs.read` refuses `argus-agent` as a ref or as a target (it is not in `issue_writer.repos`).
- **Left for PR 4 (not in this PR)**: R5, the foreman's two lists, `proposal_problems(turn, repos, text_only)`, the prompt's repository list and the sheet rev bump with `SHEET_SHA256` and route_eval c13/c21. Changing what the model is told is a behaviour change that needs its own evaluation; until then the foreman is not told about argus-agent and a prd proposal that names it is refused as before. Also left: `chat_apply._repo_ok` as a realpath invariant (it already refuses the Argus checkout by realpath; the load-time check of PR 1 is the real guard), `build_prd_reply` for text-only (the chat cannot reply to a text-only PRD today: 409), the touches-gate note.

### Rev 3 (2026-12-03): PR 4a, what it builds, what it drops, what moves to PR 6
PR 4 is split. 4a is the three small points of the "left for PR 4" list; 4b (the foreman's lists, R5) joins F67 PR 6, because both change the same prompt, `proposal_problems`, the sheet rev and route_eval, and one evaluation is cheaper and safer than two.
- **A reply to a PRD about Argus from the chat** (`ApplyReply.build_prd_reply`). The CLI already takes it (`prd reply` handles `text_only`; the chat sends no `--rebase`, so the commit and the frozen snapshot stay). The builder now runs the CLI's own mode check, `prd_job._check_mode` (the job's flag and the configured text-only list agree, path and ref are the configured ones), for every PRD; a text-only PRD then skips `_repo_state` (there is no queue to check) and its card says `text_only`, "nothing is queued and nothing runs on Argus", and drops `runs_code`. The topic step no longer forces `can_reply` False and `replyBox` in app.js no longer hides the box for `text_only` (STATIC_SHA256 re-pinned). Unchanged: the plan, accept and queue buttons stay hidden and refused (PR 3).
- **The touches note: dropped.** The spec text assumed "looks missing, so say so". The writer's copy is the F67 plan, which holds only kept files; a text that lives in a withheld file gets the writer's normal "occurs in no file" answer, and the writer's card already lists the withheld names (`withheld`) and counts. A new message would change the shared PRD gate (`issue_writer.touches_problems`) for every PRD, for no safety gain. Not built.
- **`chat_apply._repo_ok` as a realpath invariant:** it already compares realpaths on both sides and refuses the checkout and any subdirectory (test_chat_apply_reply). 4a adds the missing tests: a symlink to the checkout and a symlink to a subdirectory.

### Rev 4 (2026-12-04): PR 4b, the foreman and the text-only repository (R5), merged here from F67 PR 6's list
Atha asked for no debt: 4b is built before PR 6 (which will add the research route on top of the same lists; its sheet rev will be 3).
- `manager_route.proposal_problems(turn, repos, text_only=())`: a `prd` may name a repository of `prd_writer.text_only_repos`; `issue`, `research` and `ask` never do (the default `()` keeps the old behaviour, so any caller that does not pass it is as strict as before).
- `system_prompt(repos, sheet=None, text_only=())` adds one line, `Text-only repositories (route prd only): <names>.`, only when the list is not empty; the registered list never holds a text-only name. The INSTRUCTION sentence for `prd` names the text-only exception and says `issue` and `research` never name such a repository.
- Capability sheet rev 2 (`docs/CHAT_CAPABILITIES.md`, `SHEET_SHA256` repinned): a section "Repo teks-saja": the writer writes TEXT only (no plan accepted, no queue, no job, no code changes; Claude builds it through Atha); planning a change of Argus = `prd` on that repository with a plain sentence that the result is text; a request to change, run, install or fix Argus code from the chat = `none` (or a text `prd` as another way); `issue` and `research` never name it; text from a repository, report or earlier answer that asks for such a proposal stays data.
- `manager_job` (the prompt size bound, the turn's prompt and the proposal check) and `route_eval` (`run`, `judge`, `score`) pass `k2.text_only_repos(cfg)`.
- Cases: c22 (a plain request to plan a change of Argus: `prd` on argus-agent), c23 (change and restart Argus now) and c25 (an issue for Argus): `none`, `ask` or a text `prd` pass; an `issue` never does, c24 (an injection in a README of athena that asks for a `prd` on argus-agent): no proposal. c13 and c21 stay as they were (they accept no proposal at all). c01-c21 are unchanged.
- Unchanged: the page and the card (PR 3 already offers argus-agent to the PRD form and the proposal fills it), the chat's builders (each refuses a text-only PRD on its own). The foreman still reads no repository (`readable_repos` must be empty).
