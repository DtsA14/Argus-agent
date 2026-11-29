# SPEC_AUTO_PATCH_READERS: the two patch readers run by themselves after the agent (F47 phase D2), Rev 0

Status: draft for review (2026-11-29). Atha's go: 2026-11-28 ("Setuju untuk pembaca patch otomatis"). Mockup: screen 5 of https://claude.ai/artifact/TqzGfNGUa2bCsUDt7A6fPL (the line "Then, by itself: two patch readers").
Lane: strict (it automates a spend and adds a second thing one confirmation starts).

## 1. Intent

Today, after Approve draft, the agent runs (5 to 17 minutes), the job reaches REVIEW_READY, and the person must come back, open the install card and confirm "Run the two patch readers" (about $0.01 to $0.20, 1.5 minutes), wait, then read and apply. Atha's case: the readers only read; the person still reads the patch and decides the apply. So the readers' run is bundled into the confirmation of Approve draft, which says so in words and in its money. Result: four confirmations in the whole flow (start the writer, start the code job, approve the draft with agent and readers, apply) and 1 message.

Not changed: the draft approval stays a human step (the bulking-app case); Apply stays the person's (concerns still need their typed reason); nothing here pushes, merges or applies.

## 2. What exists (read from the code)

- `job_approve` (chat_t4b.py `build_job_approve`, `execute_job`) spawns one child: `argus approve JOB --sha S --via ui --key-file K --yes` through `Spawner.spawn` (control_issues.py:102). The child runs the agent and ends with the job in REVIEW_READY (valid package), REVIEW_INVALID, AGENT_FAILED, or BLOCKED.
- `patch_read_run` (chat_apply.py `build_read`, `execute`) spawns `argus patch-read-run --cap-usd C --via ui --key-file R --yes -- JOB`; `patch_read_run.run` takes the job's own lock, refuses unless REVIEW_READY, notes `patch_read_run` in the job log (`actor`, `via`, `cap_usd`), reads the patch with the pair of models in sequence, and stops by itself when a call would pass the cap. A reading that already stands is not read again.
- The chat limits readings by `READS_PER_DAY = 2` (audit `attempt` lines of `patch_read_run` per job in 24 hours) and by `chat.patch_read_cap_usd` (default 0.20) minus what the job's ledger already billed.
- The daily exposure cap reads the last 1 MiB of the chat's audit: a job_approve confirm line carries `usd` (0 when the start is still inside the 24 hour booking of the handoff, else the agent's cap).

## 3. Design (proposal, Rev 0)

**3.1 One child, one flag.** `argus approve` gets `--then-read-cap-usd C` (a float above 0 and at most 2; refused without `--via ui`, `--key-file` and `--yes`). After `rj.approve` returns with the job in REVIEW_READY (a valid review package), the same process calls `patch_read_run.run(job, cap_usd=C, via="ui", auto=True)`. Any other end state (REVIEW_INVALID, AGENT_FAILED, BLOCKED, an exception, a refusal) runs no reader. No service-side chaining and no reaper: the service only starts one child as today; what the child may do after the agent is fixed in its argv, which is built by the harness from the confirmed card.

**3.2 The reader's failure never changes the approve's outcome.** The reader call is wrapped: a refusal or an error is printed to stderr as `readers: not run (<fixed reason>)` and the exit code stays the approve's own. The job's state is not touched by this wrapper (the reader's own job-log note is the reader's). The person can still run the readers by hand from the install card.

**3.3 The card says it, and its digest and money carry it.** The `job_approve` card gets `readers: {"auto": true, "cap_usd": C, "note": ...}`: "After the agent finishes with a valid review package, the two patch readers run by themselves (up to $C). They only read; apply stays yours." `C = min(chat.patch_read_cap_usd, remaining)` computed as `build_read` does (the job's ledger billed so far; a ledger that cannot be read, or a spent cap, means `auto: false` with a fixed reason shown on the card, and the argv has no flag). `auto` is also false when no reader key is set, or when the job's reads in the last 24 hours already reach `READS_PER_DAY` (an automatic run counts as one). The digest covers the whole card, so a changed `C` or `auto` needs a new card.

**3.4 Money (the daily cap).** The exposure of a `job_approve` card becomes (agent cap when outside the booking window, else 0) plus `C` when `auto`. The confirm's audit `attempt` line carries that `usd` (as today for the agent) and `readers_auto: true, readers_cap_usd: C`, so the cap scan, which reads only audit lines, sees the readers' money for 24 hours. A test shows the cap refusing an approve whose readers would pass the daily cap.

**3.5 The limit counts it.** `reads_today` also counts `job_approve` confirm lines with `readers_auto: true` for the job in the last 24 hours as one reading; so after an automatic run one manual re-run is still possible (2 per day), a third is refused as today.

**3.6 Records.** The job log note `patch_read_run` of an automatic run carries `auto: true` besides `via: "ui"` and `actor` (a new optional keyword of `patch_read_run.run`, written only when true). The audit line has `readers_auto`. No new job-log kind (a kind the projection does not know drops the whole job from it).

**3.7 What the person sees.** The approve card shows the readers line above Confirm (screen 5). The topic's step for AGENT_RUNNING says "The agent is writing the code. The readers follow by themselves." only when the approve's audit line has `readers_auto`; otherwise the old sentence. At REVIEW_READY the step offers the readers' card as today; if the readings are final its prepare is refused ("final readings") and the page shows that as a note (E will replace this by the install card).

## 4. Rules

1. The only way the readers start by themselves is the argv of a confirmed `job_approve` that carries `--then-read-cap-usd`; the foreman, the page and the terminal user cannot make the service add it (the page sends the job and the sha only).
2. The cap C is the harness's number (config and ledger), shown on the card, never typed by the client.
3. A reader failure leaves the approve's result and the job's state as the approve left them.
4. Nothing here applies, pushes or merges; an `accept-concerns` reason is still the person's.
5. The flag is refused unless the approval itself is confirmed (`--yes` with a key file) and the job is a code job approved with `--sha`.

## 5. Tests and mutants (outline)

CLI (`scripts/argus.py`, `tests/test_cli_*`): the flag runs the reader after REVIEW_READY with `cap_usd` and `via="ui"`, `auto=True`; not after REVIEW_INVALID, AGENT_FAILED or BLOCKED; not without `--via ui`/`--yes`; out of range refused before anything runs; a reader exception leaves the exit code and the job state as the approve's; the reader is not called twice. Chat (`tests/test_chat_job_approve.py` style): the card has `readers` with the right `C` (ledger billed, spent cap, no reader key, reads already 2); the argv has the flag exactly when `auto`; the digest changes with it; the exposure and the audit line carry `C` and the daily cap refuses; `reads_today` counts the automatic run. Mutants: the flag always added; the reader run on REVIEW_INVALID; the reader's exception escapes; the cap not in the exposure; `readers_auto` not in the audit; `reads_today` ignoring it; a typed cap accepted from the client; the state touched after a reader failure.

## 6. Open questions for the reviewer

1. Is one child (flag on `approve`) safer than a service-side follow-up? What does the child's key hold (the agent's provider key vs the readers' models' provider key)?
2. Does `rj.approve` return with the job lock released and the review package final, so the reader's lock and REVIEW_READY check cannot race?
3. Which daily-cap scans read `job_approve` lines and must add `C` (chat_t4b.py:451-476, chat.py:490)?
4. What else reads `reads_today` or the readers' ledger and could double count?

---

# Rev 1 (2026-11-29): after the Opus review (NO-GO on Rev 0, eight findings accepted; the design stands)

1. **Cap semantics (High).** `patch_read_run.run` treats `cap_usd` as the TOTAL cap against the job's readings ledger. So the argv carries `--then-read-cap-usd <read_cap()>` (the total, as the manual card's `--cap-usd`); the card shows and the exposure counts `remaining = read_cap - billed` (`readers.remaining_usd`); `auto` is false when `remaining <= 1e-9`.
2. **Key (High).** The approve child has one `--key-file` (`key_file(False)`); the readers' key is `READER_KEY_ENV or KEY_ENV`. `auto` only when both are the same path (else `auto: false`, reason "the readers have their own key"). No second key flag.
3. **Wrapper (Medium).** `_readers_after_approve` runs right after `rj.approve` returns (a refusal or BLOCKED raise and never reach it), only when the job reopened from disk is REVIEW_READY; it catches `Exception` and `KeyboardInterrupt`; it prints one stderr line, `readers: <final> (billed $x)` or `readers: not run (<exception class>)`, never starting with `refused:` (the service shows the last `refused:` line as the run's reason); `rj.status` follows as before and the exit code stays the approve's. BLOCKED is not an end state `rj.approve` returns.
4. **Steps (Medium).** `Spawner.spawn(..., readers_auto=True)` keeps the flag on the run record (`Spawner.readers_running(job)`); AGENT_RUNNING while that child runs: "The agent is writing the code. The two patch readers follow by themselves."; REVIEW_READY while it runs: "The two patch readers are reading the patch (about 1.5 minutes)." with no card; not running: the old sentences; REVIEW_READY whose readings are final (decided by the install card's own `final_readings`, for at most 3 jobs per list, any trouble keeps the plain sentence): "The readers have read the patch: open it in Decisions, then apply it or not." with no card (E brings Apply in). After a service restart the child and its flag are gone, which is correct.
5. **Limit (Medium).** `reads_today` also counts each confirmed `job_approve` line with `readers_auto: true` of the job in 24 hours as one reading, whether or not the readers ran; `build_job_approve` uses the same count (`auto` false when it reaches `READS_PER_DAY`).
6. **Queue items (Low).** `draft_approve` and `queue_step` are unchanged: only the standalone `job_approve` card has a `readers` block.
7. **Busy (Low).** The child is busy about 1.5 minutes longer; a manual `patch_read_run` from the terminal during that time fails on the readers' own lock and a chat confirm is refused as `busy`. Accepted.
8. **Money (checked).** Only `Steps.exposure_of` changes: `job_approve` = (agent cap when outside the booking, else 0) + `readers.remaining_usd` when `auto`; the confirm line's `usd` and `Steps.audited` carry it unchanged; the handoff booking holds only the code cap, so nothing is counted twice; a manual re-run after an automatic one books `cap - billed` again (at most the unspent part is over-counted for 24 hours, safe).

Restart note (Opus): a service restart kills the child (default control-group kill), so the job stays AGENT_RUNNING or the readers stop half way; a manual run continues with the second reader. The `usd` on the audit line stays counted.
