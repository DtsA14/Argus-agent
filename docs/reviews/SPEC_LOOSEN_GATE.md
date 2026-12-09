# SPEC_LOOSEN_GATE: no money for a queue whose issues still list tests a human must loosen first (Rev 0, 2026-12-09)

Status: for review (strict lane: it is a new refusal in the money step, `router/queue.py` `go` and the chat's `queue_go` / `plan_accept` builders). Author: Claude. Decision: Atha 2026-12-09 ("Ok kerjain H42"). PENDING_PRIORITAS H42.

## 1. What happened (measured)

The issue writer has a clash check (`codetask/issue_writer.py`): when an issue cannot pass unless an existing test changes, the harness writes a paragraph into the stored issue,

    A human loosens these existing tests first (the issue writer's clash check, added by the harness):
    - tests/test_db.py line 54: <why>

(`LOOSEN`, `with_clashes`, `without_clash_list`). `tests/**` is protected from the agent, so only a person can loosen them. On the pos-kafe queue (2026-12-07) issues 1, 2, 3 and 8 added a column, so `tests/test_db.py::EXPECTED_TABLES` (exact columns) had to be loosened; the issues said so, and nothing stopped `queue go`. The queue is bound to its base commit, so loosening after `queue go` moves HEAD and costs a new PRD freeze, a new number reading (16 sessions) and a new queue, about 40 minutes.

Not covered by the clash check (2026-12-09, issue 8, job `j20261209_082513_3c09`): the issue made `get_transaction` items gain a `discount` key and an old test, `tests/test_reports.py::test_get_transaction_items_carry_the_note`, asserted the exact key list. The issue text had no LOOSEN paragraph. The agent reported the conflict at its end ($0.048, 48 steps, everything else passing) and the harness confirmed it (`BLOCKED`, `test_conflict`). This gate would NOT have stopped that case; it only enforces what the clash check found. (Raising the check's recall is a separate item, noted in section 6.)

## 2. Change

1. `codetask/issue_writer.py`: `clash_list(issue)` returns the list of the clash lines of a stored issue: the `- ` lines that follow the `LOOSEN` line, each as `{"file", "line", "why"}` parsed with the format `with_clashes` writes (`- <file> line <n>: <why>` or `- <file>: <why>`); a `- ` line that does not parse keeps its whole text as `why` with `file` empty; `[]` for an issue with no `LOOSEN` line and for anything unreadable (never raises). It is the inverse of `with_clashes` (a test round-trips `with_clashes` -> `clash_list`).
2. `router/queue.py` `go`: after `_issue_text(d, item)` has read every item (the file is the one the queue was made with), if any item's text has a clash list, refuse with `Refused`, nothing approved. This covers the terminal `queue go` and the confirm step of the chat (to be checked in review: the chat's `queue_go` confirm starts the CLI `queue go`, so it reaches this code).
3. `router/chat_plan.py` `go_facts`: after the readings check and before the facts are returned, the same test raises `self._no(409, "loosen", why)`. `go_facts` feeds `state()` (the page shows no button and the `why`), `build_go` (`queue_go` prepare) and `chat_accept` `plan_accept` (the composite's own call at `chat_accept.py:55`), so the page never offers what `go` would refuse, and prepare and confirm both refuse.
4. The text (the same in both places, built by one function of `router/queue.py` so the two cannot differ): `issue <n> lists existing tests a human must loosen first: <file> line <line>: <why>; ...` (up to 5 lines per issue and 5 issues, then "and <k> more"; each line cut to 200 characters, control characters removed). Then the step: `Loosen them in the repository (one commit), then rewrite the PRD so its issues are written again at the new commit; the clash check runs again, and nothing is released while an issue still lists a clash.`
5. No override in this version, in the terminal or in the chat. A clash that is wrong is removed by rewriting the PRD (the writer's own rule drops a claim it cannot support, `issue_writer.py:442`) or by closing the queue; the gate adds a way to say "go anyway" only if real use shows a false positive (a person who needs it asks).

## 3. Not changed

`prd approve` (it makes a PENDING queue and spends nothing), `queue new`, an already approved queue (the gate is in the step that releases the money, `approved` is never recomputed), `queue step`, `queue retry`, the drafter, the agent, the examples and readings gates, the daily cap, the clash check itself, `with_clashes` and the LOOSEN line.

## 4. Tests (each fails on the old code)

1. `clash_list` round-trips `with_clashes` for clashes with and without a line number; returns `[]` for an issue with no LOOSEN line, for a LOOSEN line with no `- ` lines, for text that merely quotes the sentence mid-line, and for non-string input; an unparsable `- ` line keeps its text.
2. `queue.go` refuses a queue whose item 2 has a LOOSEN block (the message names issue 2, the file, the line and the step), approves the same queue after the block is gone, and approves a queue with no block exactly as before (an existing test of `go` stays green).
3. A refused `go` writes nothing: `approved` is absent, the queue file is unchanged.
4. `go_facts` raises 409 `loosen` for such a queue; `state()` returns `action: None` with the `why`; `build_go` and the `plan_accept` path refuse at prepare, and a queue whose block appears between prepare and confirm is refused at confirm.
5. The message is capped (5 lines, 5 issues, 200 characters a line) and carries no control character.
6. The terminal and the chat refuse with the same text (one function).
7. An item whose text has the sentence in a code block or inside another line is not a clash list (only a line that IS the `LOOSEN` line starts one).

Mutants (written, run once after the review): the check removed from `go`; from `go_facts`; the `plan_accept` call not covered; checked before `_issue_text` validates the file; only the first item looked at; a clash list of zero lines refused; a block that is gone still refused (a stale cache); the line number or the file dropped from the text; the text uncapped; control characters kept; the gate reading `approved` queues; the 409 `loosen` gate named `read`; two separate texts for the terminal and the chat.

## 5. Risks and what is not claimed

- A wrong clash (the writer's claim is mistaken) blocks the money until the PRD is rewritten. The writer's prompt says a test that only might clash is not reported (`issue_writer.py:494`), and the writer searches the repository's tests for the terms of the issue (`scan`, to be checked in review: whether the harness also verifies each listed clash); the rate of wrong clashes is not measured.
- The gate does not make the loosening cheaper: it only stops the money from going before it. The 40-minute re-freeze after a loosening stays (H52 is the open item for that cost).
- Existing queues approved before this change are not touched; a PENDING queue with a clash list that was made before it will be refused at its `go`, which is intended.
- Not claimed: that it prevents the issue 8 case (section 1).

## 6. Related items, not in this change

- H42b (new): the clash check missed `tests/test_reports.py`'s exact key list. Its recall could be raised by running every old test that names a key list or a column set of a table the issue changes; not specified here.
- H52: a revised issue stales every reading; the cost after a loosening.

## 7. Cost to build and review

About 40 lines (one parser, one message function, two call sites) and about 10 tests. Review: Opus read-only on this spec and, as the other strict changes of 2026-12-09, mutants once after the build, `precheck`, the component tests of the queue and the chat plan, one `verify_at`.
