"""SPEC_DRAFT_EXACT_SHAPE: the exact shapes a drafted test asserts are listed in the draft review (advisory)."""
from codetask import drafter as dt
from codetask import exact_shapes as es

KEYS_TEST = '''
def test_the_item_keys():
    keys = [k for k in item if k != "note"]
    assert keys == ["product_name", "unit_price", "qty", "line_total"]
'''


def test_an_exact_list_of_names_is_listed_with_its_line_and_test():
    assert es.hits(KEYS_TEST) == [(4, "test_the_item_keys", "an exact list, set or dict of 4 names (product_name, unit_price, qty, line_total)")]


def test_a_set_a_dict_a_reversed_comparison_and_a_named_constant_are_listed():
    code = ('def test_a():\n    assert set(row) == {"id", "name", "role"}\n'
            'def test_b():\n    assert {"a": 1, "b": 2, "c": 3} == result\n'
            'def test_c():\n    assert found == EXPECTED_TABLES\n'
            'def test_d():\n    assert sorted(x) == USER_KEYS\n')
    got = es.hits(code)
    assert [(n, h.split(" (")[0]) for _, n, h in got] == [
        ("test_a", "an exact list, set or dict of 3 names"), ("test_b", "an exact list, set or dict of 3 names"),
        ("test_c", "the constant EXPECTED_TABLES as an exact shape"), ("test_d", "the constant USER_KEYS as an exact shape")]


def test_what_is_not_an_exact_shape_is_not_listed():
    code = ('def test_a():\n    assert set(["a", "b", "c"]) <= set(row)\n'                 # contains: the right way
            'def test_b():\n    assert payload == {"id": 1, "ok": True}\n'                  # two names: a fixed answer
            'def test_c():\n    assert keys[:3] == ["a", "b", "c"]\n'                      # the old names first: the way the prompt asks for it
            'def test_d():\n    assert "discount" in item\n'
            'def helper():\n    assert keys == ["a", "b", "c", "d"]\n'                      # not a test function
            'def test_e():\n    assert 3 == len(rows)\n')
    assert es.hits(code) == []                                                              # a slice, `<=`, `in`, a 2-key dict, a helper and a length are not exact shapes


def test_text_that_does_not_parse_or_is_not_text_is_no_finding_and_the_list_is_capped():
    assert es.hits("def test_(:\n  pass") == [] and es.hits(None) == [] and es.hits(b"x") == [] and es.hits("") == []
    many = "".join(f'def test_{i}():\n    assert x == ["a", "b", "c"]\n' for i in range(30))
    assert len(es.hits(many)) == es.SHOWN_MAX


def test_the_draft_review_section_names_the_file_and_stays_out_when_there_is_nothing():
    text = "\n".join(dt._shapes_text([{"path": "tests/test_reports.py", "content": KEYS_TEST}]))
    assert "## Exact shapes in the new tests" in text and "`tests/test_reports.py` `test_the_item_keys` (line 4 of the new code)" in text
    assert "a heuristic; it may be wrong" in text
    assert dt._shapes_text([{"path": "tests/t.py", "content": "def test_a():\n    assert 1 == 1\n"}]) == []
    assert dt._shapes_text([{"path": "tests/t.py"}, None, {"path": "x", "content": 5}]) == []


def test_the_drafter_prompt_tells_the_drafter_not_to_assert_an_exact_shape():
    assert "must not assert an EXACT list, set or dict of keys, columns or fields" in dt.SYSTEM
    assert "must not assert an EXACT" not in dt.SYSTEM_VITEST                              # the vitest prompt is not changed


def test_methods_a_draft_inserts_into_a_class_are_scanned_though_they_are_indented():
    code = ('    def test_the_keys(self):\n        keys = list(row)\n        self.assertTrue(keys == ["a", "b", "c"])\n'
            '    def test_other(self):\n        assert set(row) == {"id", "name", "role"}\n')
    assert [(n, h.split(" (")[0]) for _, n, h in es.hits(code)] == [("test_the_keys", "an exact list, set or dict of 3 names"),
                                                                       ("test_other", "an exact list, set or dict of 3 names")]
