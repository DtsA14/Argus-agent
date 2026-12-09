# SPEC_EXAMPLES_READ_RUN: the number reader is a pair of Argus's own models (Rev 0, 2026-12-09)

Status: for review (strict lane: it changes who may write the readings that open the numbers gate). Author: Claude. Decision: Atha 2026-12-09 ("Ok satu paket", after "pembaca domain/angka disamain kayak pembaca patch"; the pair idea is his, 2026-11-24, C9).

## 1. Why

Today the number reader of a PRD item is a Claude session (Sonnet) that runs `argus examples-read` by hand, twice per item (two readers). On the pos-kafe PRD (8 issues) that was 32 Sonnet readings and 16 of 16 first readings were `concerns`; it burned Atha's weekly and daily Claude limit (H49). The patch reader already works as a pair of Argus's own models (`router/patch_read_run.py`: Hy4 Flash, then DeepSeek V4.1 Flash 1017, both always read, a cap per job, a ledger, LLMCaller).

The pair was tried on the number reader (`pilots/t3b_pair_v0/RESULT.md`, 24 hard sets, rule written before the trial): PASS, 12 of 12 planted defects caught by both, the "remaining limit 10,000,000 - 3,000,000" miscalculation that GLM made three times did not repeat, one good set flagged for a fixture flaw, $0.086 for 24 sets x 2 readers (about $0.002 a reading). It was a smoke test (one reading per reader, Claude's own sets), and no command exists to run it in production.

## 2. What is built (and what is not)

IN:
1. `argus examples-read-run <job> (--item N | --all)`: reads each item's bundle with the pair, FIRST `hy4flash` then SECOND `ds1017` (the names of `router/patch_trial.MODELS`), and writes the two notes through `examples_read.record` (the same file `examples_read_<turn>.json`, keys `N` and `N#2`).
2. The notes of such a reading carry `reader: {kind: "argus", id: "argus:<model>"}`. `examples_read._entry_ok` accepts kind `claude` (today) and kind `argus` (new, id must be exactly `argus:<one of the pair's two models>`); every other check of an entry is unchanged: the `ok` still needs a source that is not only the writer's text, the sources are checked by the same patterns, the note is `ex.clean`ed, each entry is bound to (folder sha, commit, item, digest, bundle sha, template sha).
3. A new reply format for the models: ONE JSON object `{verdict: "ok"|"concerns", sources: [..], note}` (a model cannot run the CLI line of the current template). The template gets a new closing block for this; the rules 1 to 8 stay word for word. `TEMPLATE_SHA256` changes, so every existing note becomes stale (by design: it is a reading of another template); the three PRDs whose queues are already approved are not affected (the queue is released; the notes are only read by `chain`, `status`, and the cards).
4. Money and safety exactly as `patch_read_run`: every call through `LLMCaller` with a reservation before sending, ledger `examples_read_ledger.jsonl` in the job directory, `--cap-usd` TOTAL for the job's readings (default 0.20, at most 2), a call starts only if billed + its worst case fits, a reply that is cut or not the asked JSON is asked once more (SPEC_READER_NO_VERDICT_RETRY), a failed call is not asked again, one run at a time per job (`flock`), `rj.live` confirmation with the worst-case cost shown (`--yes` only with `--key-file` as for the other commands), the models' text is data and never reaches `confirm` or a token, no tool, no network beyond the provider.
5. One note in the job log, `examples_read_run` (who started it, `actor`, `via`, cap), as `patch_read_run` does for the patch.
6. The card text says what this is: "statements of two models of Argus (Hy4 Flash and DeepSeek 1017), not a Claude session, not a proof, not a human"; today's label `LABEL` is kept for kind `claude`.
7. A Claude session can still write the readings by hand (`examples-read`, kind `claude`); two readers by two different ids stay the rule for `ok` (a pair of one Claude and one Argus reader is allowed: the ids differ).

OUT (separate specs, each needs its own decision):
- H48 / H49 "the viewer refuses a setup with `import datetime`": a change of what the card shows (`card_numbers` grammar). Not here.
- H49 "a rule only the writer states is `concerns`": a product rule about what Atha accepts. Not here; the pair keeps rule 3. Expect the pair to say `concerns` for pos-kafe-like PRDs (no domain document) as the Sonnet readers did; the machine is cheap now, but the one-time acceptance per PRD is a separate decision (H48).
- H52 (binding a reading to one issue instead of the whole folder).
- A chat card or button for the run (CLI first; the chat's `patch_read_run` is the model for a later one).
- Writing `verification/reader_tests.json` for the number reader (see section 4).

## 3. Interfaces

- New module `router/examples_read_run.py` (the model of `router/patch_read_run.py`): `bundle` is `examples_read.bundle`; `run(job_id, item, *, cfg, deps, jobs_dir, cap_usd, max_output, first, second, models=None, via=None)` returns a summary `{job, item, readings[], final, billed_usd, stopped, template_sha256}`; reuse `patch_trial._prepare`, `t3b_run.worst_usd`, `t3b_run.reservation`, `t3b_run.text_of`, `reconcile_ledger`, `is_truncated`.
- `examples_read.record(...)` gets a reader kind parameter (default `claude`, so every current caller is unchanged); the shape check allows `argus` as above.
- `scripts/argus.py`: one new sub-command with the same flags as `patch-read-run` plus `--item N | --all`.
- Config: none. The roles are the ones `patch_trial` already uses. No new limit.

## 4. The pair is "tested" only after a trial with the NEW template

The old trial used the old template (reply by CLI line). Before the command is merged to run on a real PRD: run the 24-set trial again with the new template and the new reply format, with a rule written BEFORE the readings (same rule as `t3b_pair_v0`: every defect set caught by at least one reader with the right reason; at most 2 good sets flagged by either; the real-history sets present), key hash printed first. Cost about $0.1. A FAIL means the command stays unmerged. `reader_tests.json` for the number reader is written only after a PASS, by the same command that writes the patch reader's (a separate decision whether to extend it).

## 5. Tests (each fails on the old code)

1. A scripted pair writes two notes of kind `argus` that `status` reads as `ok` when both say `ok` with a non-writer source; `concerns` of either closes it.
2. An `argus` entry with a different id, or the id of a model outside the pair, is damage (`error`).
3. An `ok` whose sources are only the writer's text is refused (not written) for kind `argus` as for `claude`.
4. The cap: billed + worst case above the cap writes nothing and says why; the ledger sits in the job directory.
5. A reply that is not JSON or is cut is asked once more, never after a verdict, never after a failed call.
6. The bundle goes to the models exactly as `examples_read.bundle` builds it (indented data, key patterns withheld); a sentence aimed at the reader inside the data does not change the template or the verdict path (the replies are parsed, never executed).
7. A stale bundle (the folder or the digest changed while the models read) writes nothing.
8. A second run on an item whose pair already said a final `ok` reads nothing again.
9. The old `examples-read` (kind `claude`) behaves as before (the existing tests stay green).

Mutants to write (not run by the reviewer): kind `argus` accepted with any id; the writer-only `ok` check skipped for `argus`; the cap compared after the call; the reservation skipped; a reply that is not JSON recorded as `ok`; the second reader asked before the first; `record` not rechecking freshness; the log note dropped; the `--all` loop continuing after a cap stop.

## 6. Risks and what is not claimed

- Two models are not a proof that the numbers are right and not a human. The card says so. The smoke trial is small; real use will show how often the pair is wrong (log each reading against the later real outcome, as for the patch reader).
- Same blind spot risk: the sets were made by the author of the shop module; the models agree on almost everything. The new trial adds no independence; it only checks the new template.
- The pair will not fix 16 of 16 `concerns` on a PRD with no domain document: that is rule 3 (out of scope here).
- A template change stales every earlier note: acceptable now (three PRDs, all queues released); a later change must expect the same.

## 7. Cost to build and to review

Build: one module of about 200 lines (copy of the patch-read run with the number bundle), one entry-kind change, one sub-command, about 12 tests. Review: Opus read-only on this spec, then on the diff; mutants once after the review; `precheck`; one `verify_at`. The model cost of the new trial is about $0.1.

## 8. Open questions for Atha

Q1: the default `--cap-usd` 0.20 total per job (about $0.04 for 8 items by the smoke trial's price): keep? Q2: should the pair's run be allowed for a PRD whose queue is already released (it only writes notes)? Proposed: yes, notes only. Q3: whether to write `reader_tests.json` for the number reader after the trial (proposed: yes, in the same PR as the trial result).
