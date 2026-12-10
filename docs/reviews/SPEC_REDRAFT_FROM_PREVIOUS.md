# SPEC_REDRAFT_FROM_PREVIOUS, Rev 0 (2026-12-10)

PENDING F69, part A (Atha, 2026-12-10: "sekalian kerjain f69, jaga2 kalo draft nya rusak lagi"). A `redraft` starts a new drafter stage that today gets only the issue, the cap and one note (`inputs.json`: `intake, issue, max_usd, note, note_by`). The previous draft (plan, contract, tests, unverifiable, for_human) is NOT given, so the drafter reads the repository again from nothing: pos-kafe issue 2, draft 1 took 14.2 minutes, 32 model calls, 51 tool calls (29 SearchFiles, 21 ReadFile), $0.105; the redraft took about 20 minutes and $0.126 for a problem in one old test. 97 to 100 percent of that time is the model generating (reasoning is 83 to 90 percent of its output), and the reading steps are what each later call carries again.

## 1. What it is

A redraft is given its previous draft as DATA and told to start from it. Nothing about money, approval or the checks changes: the new draft is checked by the same gates and a human approves it again.

## 2. Inputs (codetask/drafter.py `run_drafter`)

New optional argument `previous` (text) and a stage field. When given, `inputs.json` gets `previous_draft` (the text, so a resume of the stage sees the same prompt) and `previous_stage` (e.g. `d1`). `task_prompt` appends, after the note and before the repository line, a block with the label:

"The previous draft of this same issue (data written by a model, not a human and not a test result; it may be wrong, and the note above says why a new one is needed). Start from it: keep what is sound, change only what the note or the issue requires, and submit the WHOLE draft again with SubmitDraft. You may still read the repository."

then the previous draft rendered as text: plan, contract, new_tests (path and test names, the code), changed_tests (path and the appended or new content), unverifiable, for_human. Size cap `PREVIOUS_MAX` (120,000 characters of the rendering): over it, only plan, contract, the test names and a line saying the code was left out for size. No block when there is no previous draft (a first draft, a resume of a stage that already has `previous_draft` uses its own).

## 3. Which draft (router/job.py `_draft`, new stage n > 1 only)

The latest earlier draft stage `d<k>` (k < n) whose `draft.json` exists in its run directory and whose stage status is DRAFTED (a failed draft has no usable file). It is read through the run directory as a regular file (no link), at most `PREVIOUS_FILE_MAX` bytes. None found: nothing is passed and the redraft behaves as today. The stage record gets `from: "d<k>"`.

## 4. What it never does

It never copies the previous draft into the new one by itself (the drafter writes the new draft, and every gate checks it). It never gives the previous draft any authority: the label says data. The previous draft is never given to the PATCH or NUMBER readers, nor shown to the foreman. It does not change the drafter's system prompt, caps, models or tools.

## 5. Tests (strict lane: spec review, build, mutants once, precheck, verify_at)

`run_drafter`: `previous` lands in `inputs.json`; a resume reads it from there; the prompt holds the label and the rendering for a redraft and neither for a first draft; over `PREVIOUS_MAX` only the short form; the label says data. `_draft`: stage d2 takes d1's draft.json, d3 takes d2's when DRAFTED and d1's when d2 failed; a link or a missing or oversized file passes nothing; the stage record has `from`; a first draft has none. The existing redraft tests (note, conflict facts, reader findings) keep passing, and the note labels stay as they are. A scripted-model run: the second call's prompt contains the previous draft's plan text.

## 6. Not in this change

Carrying reading notes (what the first draft learned about the repository) between turns; the same for the PRD writer (F69 (1)-(3)); a drafter that edits the old draft by patch instead of rewriting it; measuring whether it saves time (a pilot after the build: the same redraft of pos-kafe issue 2 with and without, number of steps and minutes).
