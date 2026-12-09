# SPEC_LOOSEN_GATE: no money for a queue whose issues still list tests a human must loosen first (Rev 1, 2026-12-09)

Status: Rev 1 after the Opus review (GO WITH CHANGES; 1 blocker, 6 should-fix, 4 nits; all taken) (strict lane: it is a new refusal in the money step, `router/queue.py` `go` and the chat's `queue_go` / `plan_accept` builders). Author: Claude. Decision: Atha 2026-12-09 ("Ok kerjain H42"). PENDING_PRIORITAS H42.

## 1. What happened (measured)

The issue writer has a clash check (`codetask/issue_writer.py`): when an issue cannot pass unless an existing test changes, the harness writes a paragraph into the stored issue,

    A human loosens these existing tests first (the issue writer's clash check, added by the harness):
    - tests/test_db.py line 54: <why>

(`LOOSEN`, `with_clashes`, `without_clash_list`). `tests/**` is protected from the agent, so only a person can loosen them. On the pos-kafe queue (2026-12-07) issues 1, 2, 3 and 8 added a column, so `tests/test_db.py::EXPECTED_TABLES` (exact columns) had to be loosened; the issues said so, and nothing stopped `queue go`. The queue is bound to its base commit, so loosening after `queue go` moves HEAD and costs a new PRD freeze, a new number reading (16 sessions) and a new queue, about 40 minutes.

Not covered by the clash check (2026-12-09, issue 8, job `j20261209_082513_3c09`): the issue made `get_transaction` items gain a `discount` key and an old test, `tests/test_reports.py::test_get_transaction_items_carry_the_note`, asserted the exact key list. The issue text had no LOOSEN paragraph. The agent reported the conflict at its end ($0.048, 48 steps, everything else passing) and the harness confirmed it (`BLOCKED`, `test_conflict`). This gate would NOT have stopped that case; it only enforces what the clash check found. (Raising the check's recall is a separate item, noted in section 6.)

## 2. Change

The blocker of the review: the plan can be ACCEPTED before any queue exists (`plan_accept` STAGE_FULL, `chat_accept.py:42-52`, returns without `go_facts`; its execute runs `prd approve`, which makes a PENDING queue, and only then the money step would refuse). A PENDING queue that can never be released also blocks the repository (`validate_new`, `prd reply`; the chat has no close action). So the gate belongs where the PLAN is approved as well as where the money is released.

1. `codetask/issue_writer.py`: `clash_list(issue)`: the clash lines of a stored issue. A clash list is a line EQUAL to `LOOSEN` followed by at least one `- ` line (the rule of `without_clash_list`, `:150-164`), never decided by whether a line parses. Each `- ` line is returned as `{"file", "line", "why"}` by matching only the leading `- <file>` and an optional ` line <n>` and then `: ` (the `why` may itself contain `: `, as the live `queues/q20261207T083002Z-18ee/issue-2.md:19` does); a line that does not match keeps its whole text as `why` with an empty `file`. `[]` for any other text and for non-string input; never raises. A test round-trips `with_clashes` to `clash_list`.
2. `router/queue.py`: ONE function `loosen_problem(texts)` (`texts`: `[(n, text)]`) returns `None` or the refusal text, so every site says the same thing. The text starts with the step (the CLI and the chat cut a refusal at 300 characters, `chat_plan.py:345`, `chat_accept.py:126`, and the step must survive): `A plan whose issues list existing tests that a human must loosen first cannot be approved or released.` then `issue <n>: <file> line <line>: <why>` for at most 3 issues and 3 lines each, `and <k> more` after, each line cut to 160 characters, the whole text to 1,500, passed through `sd.clean_text` and the hidden-character filter the cards use (the `why` was cleaned one line at write time, the file name only checked for existence, and a key-like string is not screened). Then the recovery, in this order: `if a queue was made from this plan: argus queue close <id>`; `loosen the tests in the repository (one commit)`; `argus prd reply <job> --rebase --message-file <file>` (terminal only: the chat never passes `--rebase`, `chat_actions.py:166`) or a new PRD; `if a listed test does not really break, say so to the writer: reply to it in the chat at the same commit and it drops the claim` (the harness does NOT verify a clash: `issue_writer.py:409-425` checks that the file exists, that the line is a non-negative integer and that the `why` is clean text; the writer's `scan` only makes it look at the tests).
3. Where it applies (each one calls `loosen_problem` on the texts it already holds):
   a. `router/prd.py` `check(...)`: a BLOCK finding. `prd check` prints it, `prd approve` refuses with it (`approve` already refuses on any BLOCK), so the terminal path and the chat's `prd_approve`/`plan_accept` execute (which run the CLI) are covered. `queue new --issue-file` and `validate_new` are NOT changed (a queue made by hand is the human's own).
   b. `router/chat_plan.py` `build_approve` (prepare: the page never offers a button the CLI would refuse) and `go_facts`, both BEFORE the readings check (a plan with clashes is rewritten anyway, which stales every reading: the person must see the clash before paying for readings). The clash list is computed from the same raw bytes the folder or queue is already read through (`facts()` reads the folder's issue files; `Plan.queues()` reads the queue's, descriptor based), not from a second path read.
   c. `router/chat_accept.py` STAGE_FULL branch of `PlanAccept.facts`: before the `bad` readings check, on the folder's `issue-N.md` (the bytes `validate_new` will strip into the queue; the card binds the folder sha).
   d. `router/queue.py` `go`: the backstop, after the `approved`/`closed` checks and after `_issue_text` has validated each file, on the text `_issue_text` returned (not a fresh read); it covers a PENDING queue made before this change or by hand, the terminal `queue go` and the chat's confirm.
4. The refusal is `Refusal(409, "loosen", text)` in the chat (no gate list to register: `state()` returns any `why`, the page does not switch on gates, `chat.py:412` audits any gate name).
5. No override in this version (the phone path for a wrong clash is the writer reply of item 2).

## 3. Not changed, and known gaps

An already approved queue (`go` refuses it first), `queue new`, `queue step`, `queue retry`, the daily cap, the drafter, the agent, the readings and examples gates, the clash check itself (its recall is H42b), `with_clashes`, the LOOSEN line. `waiting()` (`chat_actions.py:975-978`) drops a plan whose `state()` has no action: a plan blocked by this gate leaves the "waiting" list and only its own card says why (accepted). Known gaps, named rather than closed: the single-issue path (`argus issue start`, chat `issue_start`, `router/issue.py:308-355`) starts a code job from the same stored text and spends `code_max_usd` without this gate; `argus code --issue-file` is a person's own file.

## 4. Tests (each fails on the old code)

1. `clash_list`: round trip with and without a line number; a `why` containing `: `; `[]` for no LOOSEN line, for a LOOSEN line with no `- ` lines, for the sentence quoted mid-line or in a code fence line that is not equal to it, for non-str input; an unparsable `- ` line keeps its text and still counts as a clash.
2. `loosen_problem`: the step comes first; the caps (3 issues, 3 lines, 160 and 1,500 characters) and `and <k> more`; control and hidden characters and a key-like string removed; the recovery commands in the order of section 2 item 2.
3. `prd check` shows the BLOCK and `prd approve` refuses a folder with a clash list and writes no queue; it approves the same folder once the block is gone, and a folder without one exactly as before.
4. `rq.go` refuses a queue with a clash list in item 2 (nothing written: `approved` absent, the queue file unchanged), approves it once the block is gone, refuses an approved queue with its own "already approved" message first, and tests the text `_issue_text` returned.
5. Chat: `build_approve` and `go_facts` raise 409 `loosen`, before the readings check (a plan with a clash and no readings says `loosen`, not `read`); `state()` offers no action and returns the text; `plan_accept` in STAGE_FULL refuses before anything is approved (no PENDING queue exists after the refusal); a confirm that re-runs `go_facts` with the clash reader flipped between prepare and confirm refuses with `loosen`.
6. The terminal and the chat produce the same text (one function).
7. The existing tests of `go`, `prd approve`, `plan_accept`, `queue_go` stay green (none of them uses LOOSEN text).

Mutants (written, run once after the build): the check removed from `go`, `go_facts`, `build_approve`, `check`, the STAGE_FULL branch (each alone); placed before the `approved`/`closed` check in `go`; before `_issue_text` validates; only `items[0]` examined; a LOOSEN line with zero `- ` lines refused; a mid-line or fenced LOOSEN substring accepted as a clash; `clash_list` raising or dropping an unparsable line; the gate keyed on the parsed `file`; ordered after the `read` gate; gate name `read` or `queue`; the file or the line dropped from the text; a cap removed; control or key-like characters kept; the step cut by the 300-character cut; two texts for the terminal and the chat; `go` saving before it raises; a stale clash flag in `queues()`; the gate refusing `step` or `retry` of an approved queue; the gate inside `validate_new`; in STAGE_FULL the check run on text after `without_clash_list`.

## 5. Risks and what is not claimed

- A wrong clash blocks the plan until the writer drops it or the PRD is rewritten; the harness does not verify clashes (section 2 item 2). The rate of wrong clashes is not measured.
- The gate does not make the loosening cheaper: after a loosening commit the PRD must be re-frozen with `prd reply --rebase` (terminal) or a new PRD, and its readings are stale (H49, H52).
- A PENDING queue made before this change with a clash list is refused at its `go`, which is intended. No PENDING queue on disk has one today (`e871`, `8b70` none).
- Not claimed: that it prevents the issue 8 case (section 1: no LOOSEN paragraph there).

## 6. Related items, not in this change

H42b (the clash check's recall, e.g. old tests that assert an exact key list or column set of what the issue changes); H52; the single-issue path above.

## 7. Cost to build and review

About 80 lines in five files (`issue_writer.py`, `queue.py`, `prd.py`, `chat_plan.py`, `chat_accept.py`) and about 15 tests. Review: Opus read-only on the spec (done: this revision takes it); mutants once after the build; `precheck`; the component tests of the queue, the PRD and the chat plan; one `verify_at`.
