"""SPEC_CHANGED_REPLACE Rev 1: a changed_tests entry may carry `replace` (the new source of named tests); the harness puts it in the place of the old one and the draft
holds `content` as ever. The size rule measures what a draft changes. No sandbox, no network, no key."""
import hashlib
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_append_tests as ta  # noqa: E402
import test_drafter as td  # noqa: E402
from acceptance import changed as ch  # noqa: E402
from acceptance import contract as ct  # noqa: E402
from acceptance import intake  # noqa: E402
from codetask import drafter  # noqa: E402

PATH = "tests/test_x.py"
OLD = ('import x\n\n\n@mark\ndef test_a():\n    s = """\nraw line at column zero\n"""\n    assert s\n\n\ndef helper():\n    return 1\n\n\n'
       'async def test_async():\n    assert await helper()\n\n\nclass TestC:\n    def test_b(self):\n        assert 2\n\n    # a comment\n    def test_c(self):\n        assert 3\n')
A_NEW = "@mark\ndef test_a():\n    assert 10\n"
B_NEW = "    def test_b(self):\n        assert 20\n"


def build(items, old=OLD, **entry):
    return ch.from_append([{"path": PATH, "replace": items, **entry}], {PATH: old}.get, intake._plain)


def lines_changed(old, new):
    import difflib
    return [l for l in difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=0) if l[:1] in "+-" and l[:3] not in ("+++", "---")]


# ---- the builder -------------------------------------------------------------------------------------------------------------------------

def test_a_function_and_a_method_are_replaced_and_nothing_else_of_the_file_changes():
    out, problems = build([{"node": "test_a", "code": A_NEW}, {"node": "TestC::test_b", "code": B_NEW}])
    assert problems == [] and len(out) == 1 and set(out[0]) == {"path", "content"}
    new = out[0]["content"]
    assert new == OLD.replace('@mark\ndef test_a():\n    s = """\nraw line at column zero\n"""\n    assert s\n', A_NEW).replace("    def test_b(self):\n        assert 2\n", B_NEW)
    assert "    # a comment\n" in new and "def helper():" in new and "async def test_async" in new                  # the rest is the intake's, byte for byte


def test_the_async_test_and_a_decorated_one_are_replaced_with_their_decorators_and_kind():
    out, problems = build([{"node": "test_async", "code": "async def test_async():\n    assert 1\n"}])
    assert problems == [] and "async def test_async():\n    assert 1\n" in out[0]["content"]
    out, problems = build([{"node": "test_a", "code": "def test_a():\n    assert 10\n"}])             # the old decorator goes with the old test
    assert problems == [] and "@mark" not in out[0]["content"]
    _o, problems = build([{"node": "test_async", "code": "def test_async():\n    assert 1\n"}])
    assert problems and "async" in problems[0]


def test_the_result_is_the_same_whichever_order_the_tests_are_named_and_the_final_newline_state_is_kept():
    a = build([{"node": "test_a", "code": A_NEW}, {"node": "TestC::test_c", "code": "    def test_c(self):\n        assert 30\n"}])[0][0]["content"]
    b = build([{"node": "TestC::test_c", "code": "    def test_c(self):\n        assert 30\n"}, {"node": "test_a", "code": A_NEW}])[0][0]["content"]
    assert a == b
    no_nl = OLD.rstrip("\n")
    out, problems = build([{"node": "test_a", "code": A_NEW}], old=no_nl)
    assert problems == [] and not out[0]["content"].endswith("\n")
    out, problems = build([{"node": "TestC::test_c", "code": "    def test_c(self):\n        assert 30"}], old=no_nl)       # the last test of the file
    assert problems == [] and out[0]["content"].endswith("assert 30")


def test_only_the_replaced_lines_differ():
    new = build([{"node": "test_a", "code": A_NEW}])[0][0]["content"]
    changed = lines_changed(OLD, new)
    assert all(l[1:] in OLD.splitlines() + A_NEW.splitlines() for l in changed) and len(changed) > 0
    assert new.count("def helper") == 1 and new.count("class TestC") == 1


@pytest.mark.parametrize("items, why", [
    ([{"node": "helper", "code": "def helper():\n    return 2\n"}], "not a test"),
    ([{"node": "TestC", "code": "class TestC:\n    pass\n"}], "not a test"),
    ([{"node": "test_zzz", "code": "def test_zzz():\n    pass\n"}], "not a test"),
    ([{"node": "test_a", "code": A_NEW}, {"node": "test_a", "code": A_NEW}], "twice"),
    ([{"node": "test_a", "code": "def test_renamed():\n    assert 1\n"}], "one function named"),
    ([{"node": "test_a", "code": "def test_a():\n    assert 1\n\n\ndef extra():\n    pass\n"}], "number of statements"),
    ([{"node": "test_a", "code": "def test_a():\n    assert 1\nVALUE = 1\n"}], "number of statements"),
    ([{"node": "test_a", "code": "x = 1\n"}], "one function named"),
    ([{"node": "test_a", "code": "def test_a(:\n    assert 1\n"}], "does not parse"),
    ([{"node": "TestC::test_b", "code": "def test_b(self):\n    assert 1\n"}], "whitespace"),          # a method must carry its indentation
    ([{"node": "test_a", "code": "    @mark\n    def test_a():\n        assert 1\n"}], "whitespace"),
    ([{"node": "test_a", "code": "\t@mark\ndef test_a():\n    assert 1\n"}], "whitespace"),
    ([{"node": "test_a", "code": "   "}], "must be a list"),
    ([{"node": "test_a"}], "must be a list"),
    ([{"node": "test_a", "code": A_NEW, "why": "x"}], "must be a list"),
    ([{"node": "../test_a", "code": A_NEW}], "must be a list"),
    ("test_a", "must be a list"),
    ([{"node": f"test_{i}", "code": "def f():\n    pass\n"} for i in range(ch.REPLACE_MAX + 1)], "must be a list"),
])
def test_a_replace_the_harness_cannot_make_safe_is_refused_with_the_reason(items, why):
    out, problems = build(items)
    assert out is None or out == [] or problems
    assert problems and why in " ".join(problems), problems


@pytest.mark.parametrize("old, code", [
    ("def test_a():\r\n    assert 1\r\n", "def test_a():\n    assert 2\n"),             # CR in the intake
    (OLD, "def test_a():\r\n    assert 2\r\n"),                                       # CR in the code
    (OLD, "def test_a():\n    assert 2\x0c\n"),                                       # form feed
    (OLD, "def test_a():\n    assert 2\x0b\n"),                                       # vertical tab
])
def test_carriage_returns_vertical_tabs_and_form_feeds_are_refused(old, code):
    out, problems = build([{"node": "test_a", "code": code}], old=old)
    assert problems and "carriage returns" in problems[0] and not out


def test_a_name_defined_twice_in_its_scope_is_refused_because_pytest_keeps_the_last():
    old = "def test_a():\n    assert 1\n\n\ndef test_a():\n    assert 2\n"
    out, problems = build([{"node": "test_a", "code": "def test_a():\n    assert 3\n"}], old=old)
    assert problems and "more than once" in problems[0]


def test_an_empty_replace_list_is_noise_and_the_entry_is_left_to_the_shape_check():
    out, problems = build([])
    assert problems == [] and out == [{"path": PATH}]


def test_replace_goes_with_path_and_modified_only():
    for extra in ({"content": "x = 1\n"}, {"append": "def test_n():\n    pass\n"}, {"into_class": "TestC"}, {"removed": [{"node": "test_c", "reason": "r"}]}):
        out, problems = build([{"node": "test_a", "code": A_NEW}], **extra)
        assert problems and "replace goes with path and modified only" in problems[0] and not out
    mod = [{"node": "test_a", "reason": "the issue changes it"}]
    out, problems = build([{"node": "test_a", "code": A_NEW}], modified=mod)
    assert problems == [] and out[0]["modified"] == mod
    out, problems = ch.from_append([{"path": PATH, "replace": [{"node": "test_a", "code": A_NEW}], "foo": 1}], {PATH: OLD}.get, intake._plain)
    assert problems and "must be {path, replace}" in problems[0]


def test_a_model_dump_with_none_or_empty_replace_is_the_entry_it_was_before():
    out, problems = ch.from_append([{"path": PATH, "replace": None, "content": "x = 1\n", "append": None, "removed": []}], {PATH: OLD}.get, intake._plain)
    assert problems == [] and out == [{"path": PATH, "content": "x = 1\n"}]
    out, problems = ch.from_append([{"path": PATH, "replace": [], "append": "def test_n():\n    pass\n"}], {PATH: OLD}.get, intake._plain)
    assert problems == [] and out[0]["content"].endswith("def test_n():\n    pass\n")


def test_a_missing_file_or_a_path_that_is_not_plain_is_refused():
    out, problems = ch.from_append([{"path": PATH, "replace": [{"node": "test_a", "code": A_NEW}]}], {}.get, intake._plain)
    assert problems and "does not exist" in problems[0]
    out, problems = ch.from_append([{"path": "../etc/test_x.py", "replace": [{"node": "test_a", "code": A_NEW}]}], {PATH: OLD}.get, intake._plain)
    assert problems and "plain relative path" in problems[0]


def test_the_input_is_never_changed():
    import copy
    entries = [{"path": PATH, "replace": [{"node": "test_a", "code": A_NEW}]}]
    before = copy.deepcopy(entries)
    ch.from_append(entries, {PATH: OLD}.get, intake._plain)
    assert entries == before


# ---- the measure ---------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text", [OLD, OLD.rstrip("\n"), "x = 1", "", "# only a comment\n", "@d\nclass A(B):\n    '''doc'''\n    x = 1\n\n    @p\n    def f(self):\n        pass\n\n\n# tail\n",
                                 "import a\n\n\n\n\ndef f():\n    pass\n\n\n\n"])
def test_the_chunks_add_up_to_the_whole_text(text):
    parts = ch.chunks(text)
    assert parts is not None and sum(len(c.encode()) + 1 for c in parts) == len(text.encode()) + 1


def test_the_measure_of_a_text_with_itself_is_zero_and_a_comment_or_a_changed_base_class_counts():
    assert ch.changed_bytes(OLD, OLD) == 0
    assert ch.changed_bytes(OLD, OLD + "#" * 50_001) >= 50_001                                  # a comment between or after statements is bytes
    assert ch.changed_bytes(OLD, OLD.replace("class TestC:", "class TestC(Evil):")) > 0          # a header
    assert ch.changed_bytes(OLD, OLD.replace("    # a comment\n", "    # " + "x" * 60_000 + "\n")) >= 60_000
    assert ch.changed_bytes(OLD, OLD.replace("def helper():", "def helper():  # edited")) > 0


def test_a_statement_that_only_moved_costs_nothing_and_a_repeated_statement_counts_once_more():
    a, b = "def test_a():\n    assert 1\n", "def test_b():\n    assert 2\n"
    assert ch.changed_bytes(a + "\n\n" + b, b + "\n\n" + a) == 0
    assert ch.changed_bytes(a, a + "\n\n" + a) == 29                                            # the repeated statement (26 + newline) and the blank line between


@pytest.mark.parametrize("old, new", [("def f(:\n", "x = 1\n"), ("x = 1\n", "def f(:\n"), ("x = 1\r\n", "x = 2\r\n"), ("x = 1\n", "x = 2\x0c\n")])
def test_a_text_that_cannot_be_cut_measures_its_whole_length(old, new):
    assert ch.changed_bytes(old, new) == len(new.encode("utf-8"))


def big_file(tests=82, pad=560):
    return "import x\n\n\n" + "".join(f"def test_n{i}():\n    # {'p' * pad}\n    assert {i} == {i}\n\n\n" for i in range(tests))


def test_two_tests_replaced_in_a_file_of_49_kb_change_a_few_hundred_bytes():
    old = big_file()
    assert 40_000 < len(old.encode()) < 50_000
    out, problems = build([{"node": "test_n3", "code": "def test_n3():\n    assert 3 == 4\n"}, {"node": "test_n40", "code": "def test_n40():\n    assert 40 == 41\n"}], old=old)
    assert problems == [] and ch.changed_bytes(old, out[0]["content"]) < 200
    whole = out[0]["content"] + "".join(f"def test_extra{i}():\n    assert {i}\n\n\n" for i in range(150))
    assert len(whole.encode()) > 50_000 > ch.changed_bytes(old, whole)                           # a long file with small changes is no longer refused for its length


# ---- the gate end to end ------------------------------------------------------------------------------------------------------------------

def spec_target(must):
    return ta.spec(PATH, list(must))


def gate_draft(old, content, must, new_tests=()):
    d = {"draft_version": 1, "base": "shop", "plan": {"files": ["src/shop.py"], "steps": ["do it"], "risks": ["none"]},
         "contract": {"scope": {"writable": ["src/*.py"], "protected": ["tests/**", "conftest.py"]}, "validation": [spec_target(must)]},
         "new_tests": list(new_tests), "changed_tests": [{"path": PATH, "content": content}], "unverifiable": ["none"]}
    base = {"src/shop.py": "s", "conftest.py": "c", PATH: hashlib.sha256(old.encode()).hexdigest()}
    from acceptance import draft as dr
    return dr.static_problems(d, ta.contract_of(d), base, {PATH: old})


def test_the_pos_kafe_shape_passes_the_size_rule_through_replace_and_through_content_and_a_50_001_byte_change_does_not():
    old = big_file()
    items = [{"node": "test_n3", "code": "def test_n3():\n    assert 3 == 4\n"}, {"node": "test_n40", "code": "def test_n40():\n    assert 40 == 41\n"}]
    new = build(items, old=old)[0][0]["content"]
    new_file = [{"path": "tests/test_cashier_panel.py", "content": "def test_panel():\n    assert False\n"}]
    big = new + "".join(f"def test_extra{i}():\n    assert {i}\n\n\n" for i in range(150))             # over 50,000 bytes as a whole, about 6,000 bytes changed
    assert len(big.encode()) > 50_000
    for content in (new, big):
        assert not [p for p in gate_draft(old, content, [f"{PATH}::test_n3", f"{PATH}::test_n40"], new_file) if "larger than" in p], content[:20]
    comment_only = old.replace("def test_n3():", "# " + "z" * 50_001 + "\ndef test_n3():")
    assert any("larger than" in p for p in gate_draft(old, comment_only, [f"{PATH}::test_n3"], new_file))


def test_a_test_extended_at_the_end_of_the_file_is_no_addition_but_a_real_addition_still_is():
    old = "def test_a():\n    assert 1\n"
    assert not ch.pure_addition(old, "def test_a():\n    assert 1\n    assert 2\n")             # the old text is a prefix, the old AST is not
    assert ch.insertion(old, "def test_a():\n    assert 1\n    assert 2\n") is None or ch.insertion(old, "def test_a():\n    assert 1\n    assert 2\n").get("kind") != "end"
    assert ch.pure_addition(old, old + "\n\ndef test_b():\n    assert 2\n")
    assert not ch.pure_addition(old, old + "\n\n# only a comment\n")                          # no statement more
    assert not ch.pure_addition(old, "def f(:\n")


def test_a_replace_that_weakens_an_old_test_is_caught_like_a_rewrite():
    old = "def test_a():\n    assert helper() == 1\n\n\ndef test_b():\n    assert 2\n"
    new = build([{"node": "test_a", "code": "def test_a():\n    assert True\n"}], old=old)[0][0]["content"]
    problems = gate_draft(old, new, [f"{PATH}::test_b"], [{"path": "tests/test_n.py", "content": "def test_n():\n    assert False\n"}])
    assert any("test_a differs from the intake version but is neither required nor listed in modified" in p for p in problems), problems


# ---- through the drafter's arguments --------------------------------------------------------------------------------------------------------

def args_replace(**entry):
    a = td.args_with(new_tests=[{"path": "tests/test_panel.py", "content": "def test_panel():\n    assert False\n"}],
                     validation=[{"id": "target", "paths": [PATH], "must_pass": [f"{PATH}::test_a"], "min_tests": 1}])
    a["changed_tests"] = [{"path": PATH, **entry}]
    return a


def test_the_drafter_turns_replace_arguments_into_a_draft_with_the_whole_file_and_the_same_sha_as_content(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / PATH).write_text(OLD)
    sha = lambda d: hashlib.sha256(ct.canonical(d).encode()).hexdigest()    # noqa: E731
    mod = [{"node": "test_a", "reason": "the issue changes it"}]
    a, pa = drafter.draft_from_args(args_replace(replace=[{"node": "test_a", "code": A_NEW}], modified=mod), base="shop", policy=td.POLICY, intake_dir=tmp_path)
    content = build([{"node": "test_a", "code": A_NEW}])[0][0]["content"]
    b, pb = drafter.draft_from_args(args_replace(content=content, modified=mod), base="shop", policy=td.POLICY, intake_dir=tmp_path)
    assert pa == [] and pb == [], (pa, pb)
    assert a["changed_tests"] == [{"path": PATH, "content": content, "modified": mod}] and a == b and sha(a) == sha(b)


def test_the_drafter_model_offers_replace_and_the_rules_say_so():
    assert "replace" in drafter.ChangedTest.model_fields and drafter.ReplaceTest.model_fields.keys() == {"node", "code"}
    text = drafter.system("pytest")
    assert "with replace (the new source of the tests that change" in text and "replace (its new source describes the behaviour" in text
    src = Path(drafter.__file__).read_text()
    assert '"SubmitDraft": f"7:' in src and '"ReviseDraft": f"7:' in src


# ---- the review's diff has a guard ---------------------------------------------------------------------------------------------------------

def test_a_normal_diff_is_made_as_before_and_one_that_is_too_large_is_not_attempted():
    d = ch.unified(PATH, OLD, OLD.replace("assert 2", "assert 5"))
    assert "-        assert 2" in d and "+        assert 5" in d
    stmts = [f"def test_s{i}():\n    assert {i}\n" for i in range(3000)]
    a, b = "\n\n".join(stmts), "\n\n".join(reversed(stmts))                        # the same statements, only moved: measures zero, but the diff would be huge
    assert ch.changed_bytes(a, b) == 0
    t0 = time.monotonic()
    out = ch.unified(PATH, a, b)
    assert time.monotonic() - t0 < 5 and "the diff is not made here" in out


@pytest.mark.parametrize("n", [7, 2992])                         # near the start and near the end of the file: both the common head and the common tail are dropped
def test_a_large_file_with_a_small_change_keeps_its_diff(n):
    old = big_file(tests=3000, pad=10)
    new = old.replace(f"assert {n} == {n}", f"assert {n} == {n + 1}")
    d = ch.unified(PATH, old, new)
    assert f"+    assert {n} == {n + 1}" in d and "not made here" not in d


def test_the_indentation_is_compared_as_text_so_a_tab_is_not_a_space():
    old = "class TestT:\n\tdef test_b(self):\n\t\tassert 2\n"
    out, problems = build([{"node": "TestT::test_b", "code": " def test_b(self):\n  assert 5\n"}], old=old)           # one space is one character, like the tab, but not the same text
    assert not out and problems and "whitespace" in problems[0]
    out, problems = build([{"node": "TestT::test_b", "code": "\tdef test_b(self):\n\t\tassert 5\n"}], old=old)
    assert problems == [] and "\t\tassert 5" in out[0]["content"]


# ---- the second review (F1-F4 and the mutants it asked for) ------------------------------------------------------------------------------

DEEP = "X = " + "+".join(["1"] * 20_000) + "\n"


def test_a_deeply_nested_expression_is_refused_or_no_addition_and_never_raises():
    old = DEEP + "\n\ndef test_q():\n    pass\n"
    out, problems = build([{"node": "test_q", "code": "def test_q():\n    assert 1\n"}], old=old)             # F1: the intake itself is deep
    assert not out and problems and "deeply nested" in problems[0]
    out, problems = build([{"node": "test_a", "code": "def test_a():\n    y = " + "+".join(["1"] * 20_000) + "\n"}])
    assert not out and problems                                                                          # F1: the code is deep
    assert ch.pure_addition("y = 1\n", "y = 1\n" + DEEP) is False                                       # it was pure text before the AST check


@pytest.mark.skipif(sys.version_info < (3, 12), reason="class type parameters need 3.12")
def test_a_code_that_opens_a_string_cannot_change_a_class_header_even_its_type_parameters():
    old = "def test_a():\n    pass\n\n\nclass TestB[T]:\n    def test_m(self):\n        pass\n"
    out, problems = build([{"node": "test_a", "code": "def test_a():\n    x = '''"},
                           {"node": "TestB::test_m", "code": "    def test_m(self):\n'''\nclass TestB[U]:\n    def test_m(self):\n        assert 0"}], old=old)
    assert not out and problems and "class TestB" in " ".join(problems)                                   # F2


def test_a_code_that_opens_a_string_cannot_change_the_bases_of_a_class():
    old = "def test_a():\n    pass\n\n\nclass TestB:\n    def test_m(self):\n        pass\n"
    out, problems = build([{"node": "test_a", "code": "def test_a():\n    x = '''"},
                           {"node": "TestB::test_m", "code": "    def test_m(self):\n'''\nclass TestB(Evil):\n    def test_m(self):\n        assert 0"}], old=old)
    assert not out and problems and "class TestB" in " ".join(problems)


def test_one_code_cannot_change_the_decorators_of_the_next_target():
    out, problems = build([{"node": "TestC::test_b", "code": "    def test_b(self):\n        assert 20\n\n    @pytest.mark.skip"},
                           {"node": "TestC::test_c", "code": "    def test_c(self):\n        assert 30\n"}])
    assert not out and problems and "does not end where the test ends" in " ".join(problems)             # F3


def test_the_schema_text_steers_to_replace_not_only_to_content():
    d = drafter.SubmitDraft.model_fields["changed_tests"].description
    assert "(replace)" in d and "whole file when most of it changes (content)" in d
    assert "replace" in drafter.ChangedTest.model_fields["content"].description and "never both" not in drafter.ChangedTest.model_fields["content"].description
    assert "content only" in drafter.ChangedTest.model_fields["removed"].description


def test_the_total_size_of_the_code_and_of_the_resulting_file_are_limited(monkeypatch):
    out, problems = ch.from_append([{"path": PATH, "replace": [{"node": "test_a", "code": A_NEW + "# " + "x" * 200 + "\n"}]}], {PATH: OLD}.get, intake._plain, 100)
    assert not out and problems and "larger than 100 bytes" in problems[0]
    monkeypatch.setattr(ch, "MAX_CHANGED_BYTES", 50)
    out, problems = build([{"node": "test_a", "code": A_NEW}])
    assert not out and problems and "would be larger than" in problems[0]


def test_a_change_inside_a_class_is_measured_by_the_method_not_by_the_class():
    cls = "class TestBig:\n    def test_long(self):\n" + "".join(f"        assert {i} == {i}\n" for i in range(400)) + "\n    def test_short(self):\n        assert 1\n"
    assert len(cls.encode()) > 4000
    assert ch.changed_bytes(cls, cls.replace("assert 1\n", "assert 2\n")) < 100


def test_the_diff_guard_is_exact_at_its_edge(monkeypatch):
    monkeypatch.setattr(ch, "UNIFIED_LINES_IN", 10)
    a = "\n".join(f"a{i}" for i in range(5))
    b = "\n".join(f"b{i}" for i in range(5))                                                              # 5 + 5 = 10 lines differ: still diffed
    assert "not made here" not in ch.unified(PATH, a, b)
    assert "not made here" in ch.unified(PATH, a, b + "\nb5")                                              # 11


def test_the_replace_scopes_are_the_tests_pytest_collects_exactly_as_functions_says():
    import ast
    src = ("def test_a():\n    pass\n\n\ndef testfoo():\n    pass\n\n\nasync def test_c():\n    pass\n\n\ndef helper():\n    pass\n\n\n"
           "class TestX:\n    def test_m(self):\n        pass\n\n    def helper(self):\n        pass\n\n\nclass Other:\n    def test_n(self):\n        pass\n")
    tree = ast.parse(src)
    assert set(ch._scopes(tree)) == set(ch.functions(tree)) == {"test_a", "testfoo", "test_c", "TestX::test_m"}
    out, problems = build([{"node": "testfoo", "code": "def testfoo():\n    assert 1\n"}], old=src)
    assert problems == [] and "assert 1" in out[0]["content"]
