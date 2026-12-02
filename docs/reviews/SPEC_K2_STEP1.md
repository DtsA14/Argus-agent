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
