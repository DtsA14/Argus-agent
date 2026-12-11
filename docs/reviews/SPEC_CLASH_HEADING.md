# SPEC_CLASH_HEADING (H64) Rev 2

Status: Rev 2 draft, strict lane (the text is read by a parser and pinned by sha in stored issues and queues). Author: Claude, 2026-12-11. Decision: Atha 2026-12-11 ("Ok h56 aja dulu bro, Lanjut h64"). Opus review (read only) 2026-12-11: GO WITH FIXES, all applied in this Rev 2 (finding numbers in brackets).

## 1. What happened (measured)

Pos-kafe, issues 3, 4 (and 5 in part), 2026-12-10/11: the patch reader DeepSeek gave `concerns` with severity blocker. For issue 3 the reason was that the draft rewrote two old tests (lines 683 and 702) although "the issue says a human loosens them first". The stored issue ends with the clash list the harness writes (`codetask/issue_writer.py:51`):

    A human loosens these existing tests first (the issue writer's clash check, added by the harness):
    - tests/test_pages.py line 683: ...

The drafter is told the opposite since #958 (`codetask/drafter.py:336`): such a test is changed in THIS draft through `changed_tests` (`replace`, #972) and a human reads the rewrite at the approval. So two Argus instructions contradict each other, and the readers read both. Casebook C16.

Root: the harness heading describes the OLD flow (a human edits the test before the job). Since #958/#972 the normal flow is that the draft rewrites it. The drafter prompt patches over the heading by telling the model to ignore its meaning; a reader has no such patch.

## 2. Change

1. `codetask/issue_writer.py`: a new constant `CLASH_HEADING` = `These existing tests contradict this issue and change with it (the issue writer's clash check, added by the harness):`. It does NOT say who changes them or how: the pytest drafter has `changed_tests`, the vitest (JS) drafter has none and its own rule stands (`drafter.py:240-242`, `tests/test_drafter.py:1071`), and `with_clashes` does not know the runner [1]. The pytest drafter rule (item 4) says how. `with_clashes` writes `CLASH_HEADING` (one line, no newline inside). `LOOSEN` is renamed `OLD_CLASH_HEADING` with a comment ("read only, never written: stored issues carry it"), and `LOOSEN = OLD_CLASH_HEADING` is NOT kept, so no new code can build a new issue with it [6]; tests that build old-heading text by hand use `OLD_CLASH_HEADING`.
2. `without_clash_list` and `clash_list` recognise a line EQUAL to `CLASH_HEADING` OR equal to `LOOSEN` as the start of a clash list (`HEADINGS = (CLASH_HEADING, OLD_CLASH_HEADING)`), with the same rules as today (followed by `- ` lines; never decided by whether a line parses). Stored issues written before this change (queues, PRD folders, jobs, pinned by sha) are NOT rewritten and keep working: same clash items, same H42 reason gate.
3. A stored issue that holds both headings: both blocks are clash lists (each is read; `without_clash_list` removes both). No new refusal.
4. `codetask/drafter.py` rule (line ~336, pytest only): the text names the new heading as the normal one and the old as what older stored issues carry; the vitest rule (no `changed_tests`) is untouched; the rule keeps its content (a listed test is changed in THIS draft through `changed_tests`, `replace`, required and must fail now; a human reads the rewrite at the approval; a reviewer's note asking for it is a request to do exactly this). It no longer calls the heading "the harness's wording that does NOT tell you to leave them": the new heading already says it.
5. `codetask/issue_writer.py` prompt line ~511 and the problem text ~467: "the tests a human loosens first" becomes "the tests this issue contradicts (the draft rewrites them)". Line ~519 (the writer's reply to the human when it finds a clash) is NOT changed: it speaks to the human about the issue, before any draft exists.
6. Human-facing texts [2]: `router/queue.py:286` (`go` refusal), `router/chat_plan.py:256,286,309` and `router/prd.py:136` say "a human must loosen first" / "the listed tests do not really break". They are reworded to give both ways out truthfully: the listed tests contradict the issue; either loosen them first (one commit), or release with your own reason saying that the draft rewrites them (pytest) and you read the rewrite at the approval. The TRIGGER, the reason requirement and every field stay. `issue_writer.py:519` (the writer's reply to the human) says "a human must loosen that test first, or change the issue so it does not clash": reworded to "that test changes with this issue; or change the issue so it does not clash".
7. Given-back issues [3]: a writer or PRD redraft that gives back a stored issue with the OLD heading goes through `without_clash_list` (`issue_writer.py:462`, `prd_writer.py:156`) before `with_clashes`, so the result holds exactly one NEW block and no old one; `prd_writer._parts` still matches (`fin + "\n" == res["issue"]`). No tool version bump (`SubmitIssue` "6", `SubmitPRD` "4"): saved results with the old heading stay valid because the old heading is still read [8].
8. The readers (patch and examples): no code change. They read the stored issue; with the new heading the issue itself says the rewrite is expected, so a rewritten old test is no longer a contradiction.

## 3. Not changed

The H42 gate (`router/queue.py go`, `chat_plan`, `prd check`): same triggers (`clash_list`/`clash_items`), same reason requirement and fields (only the WORDING of the texts changes, item 6; the human may still loosen first, one commit; the gate offers both ways out). `with_clashes` signature and the issue's position of the block. The pins of existing issues. `exact_shapes`. Size: the new heading is 199 characters against 98 (+101) [4]. The caps that bind are `MAX_ISSUE - 1` for one issue and, for PRD items, `prd_writer.item_max` 5000 (`config.yaml:349`) and `TOTAL_MAX` 48000 (15 items that all have clashes add about 1.5k); stored issues are not re-gated, a PRD redraft of an item within 101 characters of 5000 can now be refused and the writer is told to cut (accepted).

## 4. Tests (each fails on the old code)

1. `with_clashes` writes `CLASH_HEADING`, not `LOOSEN`; the block sits before the Environment line as before (replaces the assertion at `tests/test_issue_writer.py:328`; same for `:1132`, `:1135` and `tests/test_prd_writer.py:298`) [5].
2. `clash_list` and `without_clash_list` read a stored issue with the OLD heading exactly as before (the existing `test_loosen_gate.py` cases, rebuilt with `iw.OLD_CLASH_HEADING`; they pass on the old code too and lock behaviour that must not regress) and read the NEW heading the same way (round trip with and without a line number; a `why` containing `: `).
3. A text holding both headings: `clash_list` returns the lines of both; `without_clash_list` leaves none of them.
4. `rq.clash_items` / `go` refuse without a reason for an issue carrying the NEW heading (the H42 gate holds for new issues).
5. The pytest drafter prompt: names `CLASH_HEADING` and still says the listed test is changed in THIS draft through `changed_tests` and read at the approval (replaces the pytest test at `tests/test_drafter.py:1064`; the count of the sentence stays 1); the vitest assertion at `:1071` ("a JS repository cannot change old tests: its own rule stands") stays in its new form and the vitest prompt does not gain the pytest clash rule.
6. A heading sentence mid-line or inside a fence line that is not equal to either heading is no clash list (as today).
7. Given-back issues: `gate(source, issue=<stored text with the OLD heading>, clashes=...)` gives exactly one NEW block and no old heading; the same for `prd_writer._parts` (`fin + "\n" == res["issue"]`).
8. Human texts: the `go` refusal and the chat flags name both ways out and no longer say the listed tests "do not really break" as the only reason; the trigger and the reason requirement are unchanged.
9. The new heading contains no `\n`, is one line, and is at most 300 characters (a test pins the shape the parser compares by equality).

Tests 1, 4 (new heading), 5, 7 and 9 fail on the old code; 2 and 6 pass on it (they lock what must not regress); 3 fails only in its new-heading half [5].

Mutants (written, run once after the build): `with_clashes` writes the old heading again; `HEADINGS` only new (old stored issues lose the H42 gate); `HEADINGS` only old; `without_clash_list` removes only the first block; `clash_list` reads the old heading but `without_clash_list` does not (one changed, not the other); `clash_list` with `startswith`/`in` instead of `==`; a newline inside `CLASH_HEADING`; `clash_items` using only the old heading; the gate skipping `without_clash_list` (two blocks when an old issue is given back); the pytest drafter prompt without the `changed_tests` sentence; the vitest prompt gaining the pytest clash rule; the vitest path writing a heading that names `changed_tests`.

## 5. Not claimed

That the readers will stop giving `concerns` on rewritten old tests: they may still object to a test placed in a new file (the validation friction of issues 3, 4, 5, separate). To be measured on the next real PRD with a clash list (casebook: close C16 only then).
