# SPEC_DRAFT_EXACT_SHAPE: the drafter must not assert an exact shape, and the draft review lists the ones it does (2026-12-09)

Status: built, advisory lane (AGENTS.md: it adds a hint and a display for a human; it can never refuse, block, fail or change a draft, an approval, a verdict, a ledger entry, a budget, a sandbox run, a key or a deployment; it never raises into its caller; it reads nothing outside the draft it is given). Author: Claude. Decision: Atha 2026-12-09 ("Ok dua-duanya", after the Opus study of H42b, PENDING_PRIORITAS H42b).

## Why

pos-kafe, 2026-12-07 to 2026-12-09: a drafter (issue 2 of the queue) wrote `tests/test_reports.py::test_get_transaction_items_carry_the_note` with `keys == ["product_name", "unit_price", "qty", "line_total"]`. It did not exist when the PRD and its clash check were made, it is protected from the agent, and issue 8 later added a `discount` key to that dict: three failed attempts and about $0.83 for one issue (the other roots, an agent without `edit_file`, a wrong rewrite gate and an input limit, were fixed separately). In the same queue the drafted tests added `set(result) == TEN_KEYS`, `== RESULT_KEYS`, `== USER_KEYS`, `set(row) == {"id","username","role","full_name"}`: each one a trap for the next issue that adds a name. The issue writer has a rule against exact lists (`issue_writer.py:481-483`); the drafter had none.

## Change

1. `codetask/drafter.py` `SYSTEM` (the pytest prompt only; `SYSTEM_VITEST` is not changed): one rule: a new test must not assert an exact list, set or dict of keys, columns or fields of something a later issue may extend; assert that the names the issue adds are present, or that the old names come first; a shape the issue itself says is fixed is the one exception.
2. New `codetask/exact_shapes.py` (pure, `ast`, never raises): `hits(code)` lists the `==` comparisons in test functions against an exact literal (list, tuple, set, or the keys of a dict) of at least 3 plain strings, or against a constant named `EXPECTED_*`, `*_KEYS`, `*_COLUMNS`, `*_FIELDS` or `*_TABLES`, on either side, at most 10, in line order. A comparison whose other side is a slice (`keys[:4] == [...]`, the old names first: what the rule asks for) is not listed; nor are `<=`, `in`, a literal of fewer than 3 names (a fixed answer such as `{"id": 1, "ok": True}`), and anything outside a `test*` function.
3. `codetask/drafter.py` `_shapes_text(tests)`: the draft review gets a section "Exact shapes in the new tests" (file, test, line of the new code, what), after "Old tests that may break", for the new test files and the code a draft appends to existing ones; no section when nothing is found (a draft review without a hit is byte for byte as before). The text says it is a heuristic, that a shape the issue fixes is fine, and that a comparison through a helper is not seen.

## Not changed, and what is not claimed

Nothing refuses: no gate, no change of `must_pass`, no new LOOSEN entry (Opus, 2026-12-09: do not feed a detector into the clash list or the LOOSEN gate; two of six PRD folders with clash lists already hold doubtful clashes). A draft that rewrites a whole existing test file with `changed_tests` and `content` is not scanned (only appended code and new files), and a shape asserted through a helper or a loop is not seen. The heuristic has false positives (a shape the issue fixes); that is why it only informs the person who reads the draft. Whether the rule changes what drafters write is not measured: look at the next drafts for `Exact shapes in the new tests`.

## Tests

`tests/test_exact_shapes.py` (6): a list with its line and test; a set, a dict, a reversed comparison, a named constant; what is not listed (a slice, `<=`, `in`, a 2-key dict, a helper, a length); text that does not parse, `None`, bytes, and the cap of 10; the review section names the file and is absent when there is nothing, and survives a malformed test entry; the prompt carries the rule and the vitest prompt does not. The existing drafter tests (355) stay green, golden file included.
