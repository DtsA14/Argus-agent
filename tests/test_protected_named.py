"""The review shows a warning when the issue or the plan names a file of the repository's own protected list (.argus/protected) that the draft cannot change (pomodoro
pilot, issue 4: the drafter dropped that part and nothing said so). One computation in acceptance.draft.check, kept in check_report.json; DRAFT_REVIEW.md and the approve
screen's summary print the same line. Real files in a temporary intake; no model."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_drafter as td  # noqa: E402
from acceptance import draft as dr  # noqa: E402
from codetask import drafter as dt  # noqa: E402
from router import stage_data as sd  # noqa: E402

PROT = {"sha256": "x", "globs": ["index.html", "package.json", "tests/**"]}
ISSUE = "Add a link to the manual in `index.html`, and show the version. See also package.json. e.g. a link, v1.2."


@pytest.fixture
def base(tmp_path):
    for p in ("index.html", "package.json", "src/app.js", "tests/app.test.js", "docs/index.html"):
        (tmp_path / p).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / p).write_text("x")
    return tmp_path


def draft_of(files=("src/app.js",), new=(), changed=()):
    d = {"plan": {"files": list(files)}, "new_tests": [{"path": p} for p in new], "changed_tests": [{"path": p} for p in changed]}
    return d


def test_the_files_the_issue_names_and_the_repository_protects_are_found_in_order(base):
    assert dr.protected_named(draft_of(), ISSUE, PROT, base) == ["index.html", "package.json"]


def test_the_plan_files_count_too_and_come_first(base):
    assert dr.protected_named(draft_of(files=("package.json", "src/app.js")), ISSUE, PROT, base) == ["package.json", "index.html"]


def test_a_word_of_the_sentence_or_a_missing_file_is_never_a_name(base):
    assert dr.protected_named(draft_of(files=()), "write e.g. a note, version 1.2. in nothing.html", {"globs": ["**"]}, base) == []
    assert dr.protected_named(draft_of(), "change vite.config.js", {"globs": ["vite.config.js"]}, base) == []        # protected but not in the intake: no file to name


def test_the_drafts_own_tests_are_not_a_warning_even_when_protected(base):
    assert dr.protected_named(draft_of(new=("tests/app.test.js",)), "the new tests/app.test.js and index.html", PROT, base) == ["index.html"]
    assert dr.protected_named(draft_of(changed=("tests/app.test.js",)), "tests/app.test.js", PROT, base) == []


def test_dot_names_and_names_without_a_dot_or_slash_are_found(base):
    (base / ".github" / "workflows").mkdir(parents=True)
    (base / ".github" / "workflows" / "ci.yml").write_text("x")
    for n in (".env", "Makefile", "src/[id].tsx"):
        (base / n).parent.mkdir(parents=True, exist_ok=True)
        (base / n).write_text("x")
    prot = {"globs": [".github/**", ".env", "Makefile", "src/*"]}
    got = dr.protected_named(draft_of(files=()), "edit .github/workflows/ci.yml and .env, then the Makefile and ./src/[id].tsx", prot, base)
    assert got == [".github/workflows/ci.yml", ".env", "Makefile", "src/[id].tsx"]


def test_a_name_that_leaves_the_intake_or_cannot_be_asked_about_is_no_name(base, tmp_path):
    outside = tmp_path.parent / "outside_secret.txt"
    outside.write_text("x")
    (base / "link.txt").symlink_to(outside)
    (base / "linkdir").symlink_to(tmp_path.parent)
    prot = {"globs": ["**"]}
    issue = f"/etc/passwd ../../../etc/hostname tests/../../../etc/hostname {outside} link.txt linkdir/outside_secret.txt tests/{'a' * 300}.js " + "x" * 10
    got = dr.protected_named(draft_of(files=("/etc/passwd", "../x", "", "a//b")), issue, prot, base)
    assert got == []                                                       # nothing outside, no link, no 300-byte part, and the plan's src/app.js is not in this plan


def test_a_trailing_full_stop_and_a_directory_are_handled(base):
    assert dr.protected_named(draft_of(), "edit index.html.", PROT, base) == ["index.html"]
    assert dr.protected_named(draft_of(), "edit docs/index.html", PROT, base) == []                                 # another file with the same last part


@pytest.mark.parametrize("prot", [None, {}, {"globs": []}, "x", {"globs": None}])
def test_no_list_no_warning(base, prot):
    assert dr.protected_named(draft_of(), ISSUE, prot, base) == []


def test_the_list_is_cut_and_a_bad_issue_is_no_text(base):
    many = {"globs": ["f*.txt"]}
    for i in range(15):
        (base / f"f{i}.txt").write_text("x")
    assert len(dr.protected_named(draft_of(), " ".join(f"f{i}.txt" for i in range(15)), many, base)) == dr.NAMED_MAX
    assert dr.protected_named(draft_of(), None, PROT, base) == []


# ---- the line ---------------------------------------------------------------------------------------------------------

def test_the_warning_line_names_the_file_and_says_the_part_is_not_covered():
    [w] = dt.protected_warnings({"protected_named": ["index.html"]})
    assert "`index.html`" in w and ".argus/protected" in w and "not covered" in w


@pytest.mark.parametrize("report", [None, {}, {"protected_named": "index.html"}, {"protected_named": None}, {"protected_named": [3, None, "", "x" * 201]}, {"protected_named": {}}])
def test_a_report_without_a_good_list_has_no_warning(report):
    assert dt.protected_warnings(report) == []


def test_the_report_list_is_read_up_to_the_limit_only():
    assert len(dt.protected_warnings({"protected_named": [f"f{i}" for i in range(50)]})) == dr.NAMED_MAX


def test_a_name_with_a_table_character_cannot_break_the_review_line():
    [w] = dt.protected_warnings({"protected_named": ["a|b\nc"]})
    assert "\n" not in w


# ---- the two places that print it ---------------------------------------------------------------------------------------

def _state(report):
    draft, _ = dt.draft_from_args(dict(td.ARGS), base="shop", policy=td.POLICY)
    return draft, {"status": dt.DRAFTED, "draft": draft, "report": report, "drafting": {}}


def test_the_review_shows_the_warning_instead_of_no_scope_warnings(tmp_path):
    draft, state = _state({"protected_named": ["index.html"]})
    text = dt.review_text("d1", {"intake": "shop", "issue": td.ISSUE}, state, {"usd": 0.01, "usd_complete": True, "calls": 1}, tmp_path)
    assert "**Warnings:**" in text and "the issue or the plan names `index.html`" in text and "No scope warnings." not in text


def test_the_review_is_as_before_without_a_name(tmp_path):
    draft, state = _state({})
    text = dt.review_text("d1", {"intake": "shop", "issue": td.ISSUE}, state, {"usd": 0.01, "usd_complete": True, "calls": 1}, tmp_path)
    assert "No scope warnings." in text and "names `" not in text


def test_the_approve_summary_carries_the_same_line_as_the_review(tmp_path):
    draft, state = _state({"protected_named": ["index.html", "package.json"], "draft_sha256": "0" * 64})
    summary = sd.draft_summary(draft, state["report"], {})
    mine = [w for w in summary["warnings"] if "names `" in w]
    assert [w for w in dt.protected_warnings(state["report"])] == mine and len(mine) == 2
    assert not [w for w in sd.draft_summary(draft, {"draft_sha256": "0" * 64}, {})["warnings"] if "names `" in w]


# ---- the check keeps it in the report ------------------------------------------------------------------------------------

def test_check_puts_the_names_in_the_report_from_the_intake_record(tmp_path):
    import json
    import test_draft as tdr
    from acceptance import intake
    root = tdr.make_root(tmp_path)
    rec = root / "fixtures" / "intake" / "shop.json"
    data = json.loads(rec.read_text())
    data["protected"] = intake.parse_protected(b"conftest.py\ntests/test_old.py\n")
    rec.write_text(json.dumps(data))
    report = dr.check(tdr.DRAFT, task="fix_shop", issue="also touch conftest.py and nothing.txt", max_usd=0.5, max_iterations=1, reference_patch=None, sandbox_cfg={}, root=root, profiles=None)
    assert report["protected_named"] == ["conftest.py"] and report["ok"] is False
    data["protected"] = None
    rec.write_text(json.dumps(data))
    report = dr.check(tdr.DRAFT, task="fix_shop", issue="also touch conftest.py", max_usd=0.5, max_iterations=1, reference_patch=None, sandbox_cfg={}, root=root, profiles=None)
    assert report["protected_named"] == []


def test_the_names_are_in_the_report_even_when_the_intake_check_stops_the_check(tmp_path):
    import json
    import test_draft as tdr
    from acceptance import intake
    root = tdr.make_root(tmp_path)
    rec = root / "fixtures" / "intake" / "shop.json"
    data = json.loads(rec.read_text())
    data["protected"] = intake.parse_protected(b"conftest.py\n")
    rec.write_text(json.dumps(data))
    (root / "fixtures" / "repos" / "shop" / "extra.txt").write_text("changed after the intake")
    report = dr.check(tdr.DRAFT, task="fix_shop", issue="conftest.py", max_usd=0.5, max_iterations=1, reference_patch=None, sandbox_cfg={}, root=root, profiles=None)
    assert any(p.startswith("intake shop:") for p in report["problems"]) and report["protected_named"] == ["conftest.py"]


@pytest.mark.parametrize("name, ok", [("src/app.js", True), (".env", True), ("../x", False), ("a/../b", False), ("/etc/passwd", False), ("a//b", False), ("./a", False),
                                      ("", False), ("a/" + "b" * 256, False), ("a/" + "b" * 255, True), ("a\0b", False)])
def test_inside_accepts_only_plain_relative_names(name, ok):
    assert dr._inside(name) is ok


def test_a_file_system_error_is_no_name_not_a_failed_draft(base, monkeypatch):
    def boom(self):
        raise OSError(36, "File name too long")
    monkeypatch.setattr(Path, "is_file", boom)
    assert dr.protected_named(draft_of(), ISSUE, PROT, base) == []
