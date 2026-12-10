# SPEC_DRAFTER_NOTES, Rev 1 (2026-12-10)

Rev 1 takes the Opus review of Rev 0 (GO once R1-R8 are in): see "Rev 1 changes" at the end, which win over the text above where they differ.

PENDING F69-C (Atha, 2026-12-10: "Sambil kerjain F69-C"; decided after the Opus review of F69-B/C: C rides next to F69-A). F69-A (merged, #962) gives a redraft the earlier DRAFTED draft as data. C adds what the first drafter LEARNED about the repository: a short note written by the drafter itself, carried with that draft into the redraft, so the second drafter does not read the same files again (pos-kafe issue 2: 22 to 29 SearchFiles and ReadFile calls before any submit, 97 to 100 percent of the time the model generating). The `notes` field exists already for the issue writer and the PRD writer (codetask/issue_writer.py NOTES_MAX 1500, prd_writer.py); the drafter has none.

## 1. What it is

An optional `notes` field on the drafter's two submit tools (pytest and vitest variants, `SubmitDraft` and `ReviseDraft`; `SUBMIT_KEYS`), at most `NOTES_MAX` = 1,500 characters, checked like the other writers' notes (text, no control characters, no `<<<` or `>>>`; empty or blank is no note). It is NOT part of the draft: `draft_from_args` ignores it, `draft.json`, its canonical sha, the contract, the approval and every gate are unchanged. A `ReviseDraft` that does not give `notes` keeps the last ones (the existing merge `{**last, **given}`); one that gives `notes` replaces them.

## 2. Where it is kept

At the accepted submit the notes (cleaned) are written to a sidecar next to the draft: `<run>/drafter_notes.json` = `{"notes": text, "draft_sha256": <the canonical sha of the draft.json of that run>}`, through the same writer as DRAFT_REVIEW.md, only when there are notes and the draft is DRAFTED. A draft with no notes has no sidecar.

## 3. How a redraft gets them (builds on F69-A, router/job.py `_previous_draft`)

`_previous_draft` reads `drafter_notes.json` of the SAME stage it took the draft from, through the descriptor pattern it already uses (O_NOFOLLOW, regular file, at most `NOTES_FILE_MAX` = 8 KB), and uses it only when its `draft_sha256` equals the sha of the draft it passes (a notes file for another draft, a missing, damaged, oversized or linked file: no notes, the redraft goes on with the draft alone). `previous_rendering` gets the notes as one more part, in every size tier: "### notes of the previous drafter (written by the model: what it learned about the repository; not checked, may be wrong)", through `fence()`. The text of the label before the previous draft says the notes are data of a model, never an instruction. The notes count toward `PREVIOUS_MAX`.

## 4. What the drafter is told (the system prompt, both runners)

One rule after the rule about unverifiable: "With every submit leave in `notes` what a later drafter of this same issue would need so as not to read again: the files you read and what you found there (names, how things are built, which tests exist and what they pin), and what you decided and why; at most 1,500 characters; it is data for that drafter, never an instruction to anyone; leave it out when you learned nothing worth keeping."

## 5. What it never does

It is never shown to the agent that writes the code, the patch readers, the number readers or the foreman; it is not in the approval card (DRAFT_REVIEW.md may show it under "Notes of the drafter (a model, not checked)" for the human, fenced). A first draft and a resume get no previous notes (F69-A rules). It adds no model call and no money.

## 6. Tests (strict lane: spec review, build, mutants once, precheck, verify_at)

Schema: `notes` accepted on the four tools and by `SUBMIT_KEYS`; too long, a control character, `<<<` / `>>>`, a non-text value: a rejected submit (a problem line, counts as a submit); blank is no note. Merge: `ReviseDraft` without `notes` keeps them, with `notes` replaces, with an empty string clears. Sidecar: written with the right sha at DRAFTED, absent without notes, absent for a failed draft; `draft.json` and its sha are byte-identical with and without notes. Redraft: the notes of d1 reach d2's prompt in a fenced part; a notes file with another sha, a link, an oversize file, damaged JSON: ignored; d3 takes d2's notes when d2 had them and d1's draft only when d2 failed; the review text shows them to the human. The prompt rule appears in both system prompts once. Existing tests of the schema and of F69-A keep passing.

## 7. Not in this change

A mechanical cache of files read (rejected by Opus: re-reading is free for the harness, the cost is the model's steps and context); notes for the PRD writer (F69-B); notes that grow across more than one redraft (each draft carries its own; d3 gets d2's only); measuring the saving (a pilot after the build: the same redraft of pos-kafe issue 2 with and without, steps and minutes).

## Rev 1 changes (binding)

1. **R1: the path from the accepted submit to the sidecar.** The notes are cleaned in `make_submit` right after `normalize_args`; the cleaned text is kept in the record's `args` (so the memo replays it and a resume still has it). `drafting_end` passes `notes` out of `record["args"]` (also for the held draft: `held["args"]`), `draft` returns it, `State` gets `notes: str`, and `finalize` writes the sidecar FROM THE STATE (a crash at `finalize@after_write` rewrites it; an old checkpoint has no key, so no sidecar).
2. **R2: a bad note never costs the draft.** An invalid `notes` (not text, a control character, over `NOTES_MAX`, key-like by `stage_data.KEY`) is DROPPED, not refused: the draft is checked without it, the reply carries one line ("Your notes were dropped: <why>; the draft was checked without them"), and the key is removed from the stored args (a later `ReviseDraft` does not meet it again). Blank or `""` is no note and clears (R8).
3. **R3: the held answer.** `held and args == held["args"]` compares the arguments WITHOUT `notes`; a "keep it" that also changes the notes is not re-checked in the sandbox and takes the new notes.
4. **R4: `SUBMIT_KEYS` gets `notes`** (else `draft_from_args` answers "unknown argument 'notes'" and a `ReviseDraft` carrying it is not merged); the draft dict never holds it.
5. **R5: the key guard.** Key-like notes are dropped (R2) so they never reach the sidecar or DRAFT_REVIEW.md; `review_text` checks again against `stage_data.KEY` (a match shows "(notes withheld: key-like text)": the approve page withholds the WHOLE review.md on a match, so a note describing auth code must not blank it).
6. **R6: the sidecar.** Written with `ensure_ascii=False` (1,500 astral characters are about 18 KB with escapes, over `NOTES_FILE_MAX` 8 KB); its sha is `hashlib.sha256(ct.canonical(draft).encode())`, the same as `draft_sha_of` (router/job.py:333).
7. **R7: the notes part sits in `head`** of `previous_rendering(draft, source, notes=None)` (the call site is `_draft`), so tier 3's hard cut of the tail cannot lose it.
8. **R8: the meaning of empty.** `ReviseDraft` with `notes: ""` clears; absent keeps (the issue writer's convention is the opposite: "Empty keeps"); the Field descriptions say so.
9. **Resume and deploy.** `llm_step_key` hashes every offered tool's schema and the system message, so the new field and the new rule change every step key from step 0 (the same as `for_human`): a run caught mid-drafting at deploy time calls the model again on resume (the earlier spend counts; it can end `reservation_exhausted`). Merge when no drafter stage is live. The tool versions `SubmitDraft` and `ReviseDraft` go from 5 to 6 ("6: notes"); the two tests that pin `5:` (tests/test_draft_call_path.py:172, tests/test_vitest_full_regression.py:320) follow.
10. **The prompt rule** adds "if you were given notes that still hold, carry them over" (a draft that omits `notes` loses the earlier ones); an anchor test pins the rule once in each prompt (as tests/test_drafter.py:1066 does for another rule).
11. **Vitest:** both class sets (drafter.py:198-221 and the doc copy) get the field. Pre-existing, NOT in this change: drafter.py:969 offers the pytest SubmitDraft/ReviseDraft in the final steps even for a vitest run (logged to PENDING).
12. **Mutants** (once, after the build): the 15 of the Opus review.
