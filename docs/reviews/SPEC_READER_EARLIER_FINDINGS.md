# SPEC (draft for the Opus read-only review): the patch readers of a retried issue must see the earlier findings (H9, 2026-12-05)

## 1. Problem (verified in the code, 2026-12-05)
`argus queue retry` keeps the readers' blocker findings of the rejected job and hands them to the NEXT DRAFTER as data (`retry_note`, `rj.start_code(..., note=..., note_by="reader")`; the job stores them in `stages[sid]["note"]`, `note_by == "reader"`). The patch readers of the new job get no such thing: `router/patch_read_run.py bundle()` builds `pr.render(issue, touches, fact, patch, context)` from the issue, the touched files, one machine fact, the patch and the context. They judge the new patch against the issue text only.

Consequence seen in the POS pilot: a finding (category update/delete missing, issue 9; cashier id still stored as NULL, issue 5) was in the drafter's note, the retry changed something else (renamed a function, added a parameter to match a wrong PRD sentence), both readers said ok, and the finding was never re-checked. Whether the finding still stood was not asked of anyone.

## 2. Two options (the review must pick one, or reject both)
**A. Template change.** Add a rule 6 to `patch_read.TEMPLATE` and an optional `=== DATA earlier findings ===` section in `render`. Rule 1 says that a sentence in the data aimed at the reader is a defect, so rule 6 must carve the exception for exactly that header. Cost: `TEMPLATE_SHA256` changes, so `verification/reader_tests.json` (bound to the template) no longer holds; the planted-patch trial (31 cases, two readers) must be re-run with the new template, and every patch of every job is now read under a changed template. The withdrawn reader-effort change (SPEC_READER_EFFORT) showed how a small change to the readers moved a real defect from 0/5 to 1/4 missed.

**B. Additive follow-up reading, tested readers untouched.** Only when the job's drafter note has `note_by == "reader"`: after the two normal readings, one more call (one model, a NEW template `TEMPLATE_FOLLOWUP`, its own hash and its own small trial) gets the issue, the earlier findings (labelled as statements of earlier readers), the patch, and must answer per finding: `resolved` (with the hunk) or `open`. Any `open` is recorded as a blocker `concerns` reading. Open design problems: `pr.record` has two reading slots (first, second) and an `ok` needs two different reader ids, so a third reading either (i) is folded into the second reader's note, or (ii) is a separate file `patch_read_followup_<sid>.json` that `apply` also checks. This touches `apply`'s gate (strict lane, high-risk) either way.

## 3. What it must not do
- Never change how a job WITHOUT earlier findings is read (byte-identical bundle, same calls).
- Never let the findings text act as an instruction to the reader beyond "check whether this patch still has this" (earlier findings are model text, derived from a patch; labelled as data).
- Never loosen the `ok` gate; a finding that cannot be judged counts as open.
- Cost: option A adds only the findings text to two calls (a few hundred tokens); option B adds one call per retried job (about $0.005-0.02).

## 4. Questions for the reviewer
1. A or B (or a third way: the findings checked by a deterministic step, or shown to the HUMAN next to the readers' verdict in the card/CLI and not to a model at all)?
2. For A: is a re-run of the 31-case trial enough, and should a planted case "earlier finding still present" be added (and one "earlier finding resolved")?
3. For B: which of (i)/(ii), and what does `apply` check?
4. Where do the findings come from at read time: `job.data["stages"][first sid]["note"]` (with `note_by == "reader"`)? Is that stage always the first, and can it be forged by an issue text or a PRD?
5. Anything in the retry flow that makes the findings stale (a second retry: findings of both rejected jobs, or only the last one)?

## 5. Not decided
Tests, mutants and the real-model check follow the choice. Nothing is built until the review is back.


## 6. Decision and result (2026-12-05)
Opus read-only review: GO WITH CHANGES. Neither A nor B: the findings are one more `=== DATA earlier findings ... ===` section in `patch_read.render` (after the patch and the context), TEMPLATE and INSTRUCTION unchanged (so nothing goes stale and the trial bundles stay byte-identical). Source: `stages["d1"]["note"]` only when `note_by == "reader"` and `reader_steered` (a later stage is never read). The ledger gets `patch_findings` (count, sha256, no text). Built: router/patch_read.py, router/patch_read_run.py; 9 new tests; 10 mutants (verification/earlier_findings_mutants.py): 9 killed in the full run, the 10th (one letter of the header) killed after a header-text test was added.
Evidence: precheck 180 passed; verify_at a0262c2 PASS (9737 passed, sandbox skipped 0).
Real model: the retried POS issue-9 patch (j20261204_155121_b1ed, a COPY in a scratch jobs dir, state set to REVIEW_READY) was read again: BOTH readers now say concerns/blocker, both naming "category Ubah/Hapus missing". In the real run the same two readers had said ok without the findings. One sample, readers are not deterministic, and the issue text also says "category CRUD": this shows the section reaches them and they act on it, not a measured catch rate. Cost $0.021 (record: verification/h9_real_replay_b1ed_patch_read.json).
NOT built: the card/`apply` text that shows the earlier findings to the human (advisory, light lane); the AGENT_FAILED retry still drops earlier REJECTED findings (queue.py:314), logged in PENDING.
