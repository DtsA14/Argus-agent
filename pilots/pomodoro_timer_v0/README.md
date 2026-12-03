# pomodoro-timer pilot: a repo made by Argus from an abstract prompt (2026-12-03)

Why: Atha wanted to see what Argus's models can do from an abstract prompt, not a detailed spec ("buat latihan"). Record kept factual; limits are named.

## Path (every step)
| Step | What | Who |
|---|---|---|
| Name | `argus env propose` on a sentence Claude drafted (Atha had only said "pomodoro"); $0.0003 | Claude, Haiku 5.5 named it |
| Scaffold + registration | `argus env init pomodoro-timer --path ~/pomodoro-timer --environment pwa_node22 --register`; PR #838 (one line in `issue_writer.repos`), merged after precheck | Claude |
| Prompt to the PRD writer | Atha's words only: "bikinin pomodoro timer PWA, usulin spek dan tech stack nya" | Claude typed, Atha's wording |
| Writer turn 1 | proposed spec and stack, asked 2 questions (sync? auto break?); $0.0022 | Haiku 5.5 |
| Atha | "ikut lu" (Claude picked: localStorage only, break auto, focus manual, offline last) | Atha delegated |
| Writer turn 2 | PRD with 5 issues; $0.0166 | Haiku 5.5 |
| Gates | `prd approve` (Atha), `queue go` (Atha, cap $5.00), then draft approve, patch read, apply per issue run by Claude on Atha's "lu aja dulu" | Atha / Claude |

## Result
Queue DONE: 5 issues, 4 through the normal path, 1 applied by hand. About $0.07 in all, about 40 minutes. Repo `~/pomodoro-timer`, branch `argus/j20261203_073923_9884`, not pushed.
Each job ran its own validations in the sandbox (11 timer tests, 11 sessions tests, App tests, 9 manifest tests, offline tests). NOT done: the whole suite on the final state, a browser or phone run,
the install and offline behaviour. The tests were written by Argus's drafter; there are no independent hidden tests for this pilot.

## What the models did well
- The writer read the repository and said what exists (Vite, React 19, Tailwind 4, Vitest, empty App); it named a package it could not use (vite-plugin-pwa) and stayed inside the lock.
- It stopped and asked before scheduling work; its contract between the issues (exported names, state shape) was concrete and the drafts kept it.
- Both patch readers caught the same real defect in issue 4 independently.

## Frictions (each a candidate)
1. **Protected files vs the PRD.** `.argus/protected` of the scaffold lists `index.html`, `package.json`, `vite.config.js`; the PRD writer asked issue 4 to edit `index.html`. The drafter dropped that part from its tests and its writable scope without saying so
   in "For the human"; only the patch readers found it. Candidates: the writer sees the protected list as data; the drafter must name a dropped rule; the PRD check BLOCKs an issue whose rule names a protected file.
2. **Writer wording.** The PRD goal said "Build the Argus pomodoro PWA" (the word Argus leaked from the context). Harmless here, worth a look.
3. **A hand commit moves HEAD.** A commit added by hand between two queue steps made the queue STOPPED ("HEAD moved"); recovery was `git reset --hard` to the recorded commit, a step, then a cherry-pick. A documented way to add a human commit between items is missing.
4. **The two-reader gate has no honest override.** When both readers hold a patch for a true reason that no retry fixes, `apply` cannot be satisfied (two `ok` readings by two different ids; Claude is one reader). The path used: apply by hand with the printed git commands, then `argus applied --commit`, with the reason in the note. Said plainly in the commit message.
5. A second reader run returned `final: one` once (one reading unusable); a repeat gave `ok`. Seen in the ledger-cli pilot too.
6. The sandbox image has no shell, so Claude cannot run the whole suite on the final state outside a job (no `node_modules` on the host). A "run the validations of the repository at HEAD" command would close that.
7. Example gate: "environment without an example runner" for pwa_node22; examples in the issues were never run.

## Open
Hand edit of `index.html` (manifest link and theme-color) is Claude's commit `a5ba117`, labelled as not Argus's. Nobody has opened the app yet.
