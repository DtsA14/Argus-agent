# SPEC_LOOSEN_GATE: a queue whose issues still list tests a human must loosen first is released only with the human's own reason (Rev 2, 2026-12-09)

Status: Rev 2 (strict lane: it is a new refusal in the money step, `router/queue.py` `go` and the chat's `queue_go` / `plan_accept` builders). Author: Claude. Decision: Atha 2026-12-09 ("Ok kerjain H42", then "Ok dua-duanya" after the Opus study of H42b, which found doubtful clashes in 2 of 6 PRD folders with a clash list: a gate without an override would hold money for them). PENDING_PRIORITAS H42.

## 1. What happened (measured)

The issue writer has a clash check (`codetask/issue_writer.py`): when an issue cannot pass unless an existing test changes, the harness writes a paragraph into the stored issue,

    A human loosens these existing tests first (the issue writer's clash check, added by the harness):
    - tests/test_db.py line 54: <why>

(`LOOSEN`, `with_clashes`, `without_clash_list`). `tests/**` is protected from the agent, so only a person can loosen them. On the pos-kafe queue (2026-12-07) issues 1, 2, 3 and 8 added a column, so `tests/test_db.py::EXPECTED_TABLES` (exact columns) had to be loosened; the issues said so, and nothing stopped `queue go`. The queue is bound to its base commit, so loosening after `queue go` moves HEAD and costs a new PRD freeze, a new number reading (16 sessions) and a new queue, about 40 minutes.

Not covered by the clash check (2026-12-09, issue 8, job `j20261209_082513_3c09`): the issue made `get_transaction` items gain a `discount` key and an old test, `tests/test_reports.py::test_get_transaction_items_carry_the_note`, asserted the exact key list. The issue text had no LOOSEN paragraph. The agent reported the conflict at its end ($0.048, 48 steps, everything else passing) and the harness confirmed it (`BLOCKED`, `test_conflict`). This gate would NOT have stopped that case; it only enforces what the clash check found. (Raising the check's recall is a separate item, noted in section 6.)

## 2. Why Rev 2 is not Rev 1

Rev 1 (after its Opus review) refused `prd approve`, the plan card and `go` outright. Two facts changed that. (1) The Opus study of H42b found doubtful clash claims in 2 of the 6 PRD folders that carry a clash list (`jobs/j20261204_090112_c4bb/prd-w1/issue-1.md`: "the version is kept, so it still passes"; `jobs/j20261203_105822_7e0b/prd-w2/issue-1.md`: two conditional clashes), and the harness does not verify a clash (`issue_writer.py:409-425` checks that the file exists, that the line is a non-negative integer and that the `why` is clean text). A refusal with no way through would hold money for a claim that is wrong. (2) The Rev 1 refusal at `prd approve` was needed only because a PENDING queue that can never be released blocks the repository; with a way through at the money step that queue is not dead. So: the clash list becomes a flag the human must answer with their own reason at the money step, the pattern the cost flag already uses (`need_reason`, SPEC_CHAT_T4A 3), instead of a gate with no door.

## 3. Change

1. `codetask/issue_writer.py`: `clash_list(issue)`: the clash lines of a stored issue. A clash list is a line EQUAL to `LOOSEN` followed by at least one `- ` line (the rule of `without_clash_list`, `:150-164`), never decided by whether a line parses. Each `- ` line becomes `{"file", "line", "why"}` by matching only the leading `- <file>` and an optional ` line <n>` and then `: ` (the `why` may contain `: `, as `queues/q20261207T083002Z-18ee/issue-2.md:19` does); a line that does not match keeps its whole text as `why` with an empty `file`. `[]` for any other text and for non-string input; never raises. A test round-trips `with_clashes` to `clash_list`.
2. `router/queue.py`: `clash_items(texts)` (`texts`: `[(n, text)]`) returns the sorted issue numbers that carry a clash list and ONE function `clash_summary(texts)` builds the text every site shows: for at most 3 issues and 3 lines each, `issue <n>: <file> line <line>: <why>`, then `and <k> more`; each line cut to 160 characters, the whole to 1,500, passed through `sd.clean_text` and the hidden-character filter the cards use (the `why` is cleaned one line at write time, the file name is only checked for existence, a key-like string is not screened).
3. `router/queue.py` `go`: after `_issue_text` has validated each file (and after the `approved` and `closed` checks), if any item has a clash list and no `reason` was given, refuse with `Refused`, nothing written: `issue <n> lists existing tests that a human must loosen first (<summary>). Either loosen them in the repository (one commit; then the PRD must be rewritten at the new commit: terminal \`argus prd reply <job> --rebase\` or a new PRD; \`argus queue close <id>\` first), or release the queue with your own reason (--reason-file) saying why the listed tests do not really break.` With a reason (the same `reason_rule.check`: your words, 10 to 500 characters, never a model's) the queue is approved as before and `approved.clash_items` records the issue numbers whose clash lists the reason covered (like `ack_items`), with the reason stored in `approved.reason` as it is for the cost flag.
4. `router/chat_plan.py`: `card_facts` adds `clash` to each item (the capped, scrubbed lines) and a total; `flags()` adds, for each such item, `issue <n>: lists tests a human must loosen first: <lines>; a reason of yours is needed to release the money`; `go_facts` and the STAGE_FULL branch of `router/chat_accept.py` set `need_reason` when any item has a clash list (they already return `need_reason` to `human_inputs` and the card, so the page shows the reason field it already knows). The server enforces it exactly as it enforces the cost reason (`human_inputs`: a missing or too short reason is refused with the same 400; a reason when none is needed is refused). The clash list is read from the same raw bytes the card already reads (`facts()` for the folder; `Plan.queues()` for the queue), not from a second path read.
5. `router/prd.py` `check`: a WARN finding, not a BLOCK (`issue <n> lists tests a human must loosen first; the money step will ask for your reason`): `prd check` and the approve card show it early; `prd approve` is not refused.
6. `scripts/argus.py` `queue go`: no new flag; `--reason-file` already carries the reason (the refusal text names it).

## 4. Not changed, and known gaps

`prd approve`, `queue new`, `validate_new`, an approved queue, `queue step`, `queue retry`, the daily cap, the drafter, the agent, the readings and examples gates, the clash check itself (its recall is H42b: the Opus study found the issue 8 miss was a timing gap, the test did not exist at the PRD's base, and recommends prevention in the drafter, built separately as SPEC_DRAFT_EXACT_SHAPE), `with_clashes`, the LOOSEN line. The single-issue path (`argus issue start`, chat `issue_start`, `router/issue.py:308-355`) starts a code job from the same stored text and spends `code_max_usd` without this flag; `argus code --issue-file` is a person's own file. Both are named gaps.

## 5. Tests (each fails on the old code)

1. `clash_list`: round trip with and without a line number; a `why` containing `: `; `[]` for no LOOSEN line, for a LOOSEN line with no `- ` lines, for the sentence quoted mid-line or in a fence line that is not equal to it, for non-str input; an unparsable `- ` line keeps its text and still counts as a clash.
2. `clash_summary`: the caps (3 issues, 3 lines, 160 and 1,500 characters) and `and <k> more`; control and hidden characters and a key-like string removed.
3. `rq.go` on a queue with a clash list in item 2: refused without a reason (nothing written: `approved` absent, the queue file unchanged; the text names the issue, the file, the line and both ways out); approved with a reason, `approved.clash_items == [2]` and `approved.reason` stored; a reason shorter than 10 or longer than 500 refused; a queue with no clash list approved exactly as before (the existing tests of `go` stay green); an approved queue answers "already approved" first.
4. Chat: `card_facts` carries the clash lines; `flags()` names them; `go_facts` and the STAGE_FULL branch return `need_reason` true for such a plan and `human_inputs` refuses a missing reason with the cost reason's 400 and accepts a valid one; a plan with no clash list and a good cost ratio still needs no reason; a plan with both needs one reason (the flag text names both).
5. `prd check` returns a WARN (not a BLOCK) for such a folder and `prd approve` still approves it.
6. The terminal and the chat show the same clash text (one function).

Mutants (written, run once after the build): the check removed from `go`; `clash_items` looking at only the first item; a LOOSEN line with zero `- ` lines counted as a clash; a mid-line or fenced LOOSEN substring counted; `clash_list` raising or dropping an unparsable line; the reason not required; any text accepted as a reason; `clash_items` not recorded; the clash check placed before the `approved` check or before `_issue_text` validates the file; `card_facts` without `clash`; `need_reason` not set by a clash in `go_facts` or in the STAGE_FULL branch (each alone); the text uncapped or with control characters kept; two texts for the terminal and the chat; `prd check` a BLOCK; `go` saving before it raises.

## 6. Risks and what is not claimed

- A reason is a speed bump the human answers in their own words; it does not prove the clash is wrong. The record (`approved.reason`, `approved.clash_items`) is the audit trail.
- The harness does not verify clashes; a wrong clash costs one reason typed. A right one that is waved through costs what it costs today (a confirmed test conflict at the agent's end, about $0.05 to $0.13 an issue, as in pos-kafe issue 8).
- Not claimed: that it prevents a clash the check never listed (issue 8, `test_reports`: no LOOSEN paragraph).
- The page already shows the reason field for the cost flag; whether the page text explains a clash-only reason well is checked by looking at the card, not by a test.

## 7. Cost to build and review

About 60 lines in five files (`issue_writer.py`, `queue.py`, `prd.py`, `chat_plan.py`, `chat_accept.py`) and about 15 tests. Review: Opus read-only on this Rev 2; mutants once after the build; `precheck`; the component tests of the queue, the PRD and the chat plan; one `verify_at`; merge on Atha's word.
