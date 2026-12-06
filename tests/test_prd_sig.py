"""SPEC_PRD_CHECKS_H8_H10 / PENDING H10: a call written in an issue is compared with the function's signature in the repository at the PRD's commit (WARN, never a BLOCK)."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_drafter as td  # noqa: E402
import test_issue_writer as tiw  # noqa: E402
import test_prd_writer as tpw  # noqa: E402
from router import prd as rp  # noqa: E402
from router import prd_sig as ps  # noqa: E402
from router import job as rj  # noqa: E402

CODE = '''import functools


def render_cashier():
    return "x"


def show(a, b=1, *, mode="x"):
    return a


def spread(*args, **kw):
    return args


def many(a, b, c):
    return a


def deco_target(a):
    return a


@functools.cache
def cached(a):
    return a


def twice(a):
    return a


class Thing:
    def render_cashier(self, role):
        return role


class Order:
    pass
'''
OTHER = '''def twice(x, y):
    return x


def Order(a, b):
    return a
'''
TESTFILE = '''def render_cashier(role):
    return role


def helper_only_in_tests(a):
    return a
'''


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "demo"
    (r / "src").mkdir(parents=True)
    (r / "tests").mkdir()
    (r / "src" / "pages.py").write_text(CODE)
    (r / "src" / "other.py").write_text(OTHER)
    (r / "tests" / "test_pages.py").write_text(TESTFILE)
    td.git(tmp_path, "init", "-q", str(r))
    td.git(r, "add", "-A")
    td.git(r, "commit", "-qm", "base")
    return r


def cfg_of(repo):
    return {"issue_writer": {"repos": {"demo": {"path": str(repo), "environment": tiw.ENV}}}}


def head(repo):
    return subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()


def found(repo, *texts):
    return ps.findings(cfg_of(repo), "demo", head(repo), list(texts))


def test_a_positional_argument_the_function_does_not_take_is_found(repo):
    f = found(repo, "Change the page `render_cashier('kasir')` so it shows the cashier.")
    assert len(f) == 1 and f[0][0] == 1 and "takes no argument" in f[0][1] and "src/pages.py:4" in f[0][1] and "def render_cashier()" in f[0][1]


def test_the_whole_text_is_read_not_only_backticks(repo):
    assert len(found(repo, "The page calls render_cashier('kasir') and nothing else.")) == 1


def test_a_keyword_the_function_does_not_have_is_found(repo):
    f = found(repo, "Call `show(1, role='x')`.")
    assert len(f) == 1 and "keyword `role`" in f[0][1]


def test_too_many_positional_arguments_are_found(repo):
    f = found(repo, "Call `many(1, 2, 3, 4)`.")
    assert len(f) == 1 and "at most 3" in f[0][1]


@pytest.mark.parametrize("text", [
    "Call `show(1)`.", "Call `show(1, 2, mode='y')`.", "Call `show(a=1, b=2)`.", "Call `spread(1, 2, 3, x=1)`.",
    "Call `many()`.", "Call `many(1)`.",                                  # a missing argument is prose, never reported
    "Call `cached(1, 2)`.",                                                # decorated: the signature is not the one written
    "Call `twice(1, 2, 3)`.",                                              # defined twice (in neither signature would 3 fit: the name is not judged at all)
    "Call `Order(1, 2, 3)`.",                                              # a class of that name exists
    "Call `Thing().render_cashier('x')`.", "Call `obj.show(1, 2, 3)`.",    # a method / an attribute: not the module function
    "Call `unknown_function(1, 2)`.", "Call `show(*xs, 1, 2, 3)`.", "Call `show(**kw)`.", "Call `show(1, (2` and more",
    "Call `helper_only_in_tests(1, 2)`.",                                  # defined only in tests/
])
def test_what_is_not_a_mismatch_adds_nothing(repo, text):
    assert found(repo, text) == []


def test_a_definition_in_a_test_file_does_not_hide_the_code(repo):
    assert len(found(repo, "Call `render_cashier('kasir')`.")) == 1        # tests/test_pages.py also defines render_cashier(role)


def test_each_item_and_each_call_is_reported_once(repo):
    f = found(repo, "x", "`many(1,2,3,4)` and again `many(1,2,3,4)`; also `show(1, role=2)`")
    assert [n for n, _ in f] == [2, 2]


def test_the_commit_decides_not_the_working_tree(repo):
    c = head(repo)
    (repo / "src" / "pages.py").write_text(CODE.replace("def render_cashier():", "def render_cashier(role):"))
    assert len(ps.findings(cfg_of(repo), "demo", c, ["`render_cashier('kasir')`"])) == 1


@pytest.mark.parametrize("name,commit", [("nope", None), ("demo", "0" * 40), ("demo", "not-a-commit")])
def test_anything_unreadable_adds_nothing(repo, name, commit):
    assert ps.findings(cfg_of(repo), name, commit or head(repo), ["`render_cashier('kasir')`"]) == []


def test_a_syntax_error_in_one_file_does_not_stop_the_others(repo):
    (repo / "src" / "broken.py").write_text("def broken(:\n")
    td.git(repo, "add", "-A")
    td.git(repo, "commit", "-qm", "broken")
    assert len(found(repo, "`render_cashier('kasir')`")) == 1


def test_over_a_cap_nothing_is_reported(repo, monkeypatch):
    monkeypatch.setattr(ps, "FILES_MAX", 1)
    assert found(repo, "`render_cashier('kasir')`") == []


def test_a_large_file_is_left_out(repo, monkeypatch):
    monkeypatch.setattr(ps, "FILE_BYTES", 10)
    assert found(repo, "`render_cashier('kasir')`") == []


def test_at_most_ten_findings(repo):
    assert len(found(repo, " ".join(f"`many(1,2,3,{i})`" for i in range(30)))) == ps.FINDINGS_MAX


# ---- inside check and the writer's turn -----------------------------------------------------------------------------

def python_env(tmp_path, script):
    env = tpw.Env(tmp_path, script)
    (env.repo / "src" / "util.py").write_text("def show_date(card):\n    return card\n")
    td.git(env.repo, "add", "-A")
    td.git(env.repo, "commit", "-qm", "python")
    return env


def call_item(call):
    return tpw.item("Show the date on the card", creates=["show_date"], text=tpw.issue_text(extra=f" The card is drawn by `{call}`."))


def test_check_makes_a_warn_with_the_tag_and_no_block(tmp_path):
    env = python_env(tmp_path, [])
    commit = env.head()
    items = [{"issue": tpw.issue_text(extra=" It calls `show_date(card, 2)`."), "paths": [], "fields": []}]
    files = {"issues.json": json.dumps({"repo": "demo", "commit": commit, "max_usd": 2.0, "items": [{"n": 1}]}).encode(),
             "issue-1.md": items[0]["issue"].encode(), "PRD.md": b"the contract"}
    f, _ = rp.check(files, cfg=env.cfg, queues_dir=env.queues, jobs_dir=env.jobs)
    sig = [(lvl, t) for lvl, t in f if rp.SIG_TAG in t]
    assert len(sig) == 1 and sig[0][0] == rp.WARN and "show_date(card, 2)" in sig[0][1] and not [t for lvl, t in f if lvl == rp.BLOCK]


def test_the_writer_is_told_once_and_a_repeat_is_accepted(tmp_path):
    bad = tpw.prd_args([call_item("show_date(card, 2)"), tpw.item("Show the time next to the date", touches=["show_date"], creates=["show_time"])])
    env = python_env(tmp_path, [])
    env.model = tiw.StrictScriptedChatModel(script=[tpw.submit(bad, "s1"), tpw.submit(bad, "s2")])
    env.deps.models = {env.cfg["prd_writer"]["role"]: env.model}
    job = env.new()
    assert job.data["state"] == tpw.pj.AWAITING_HUMAN
    said = env.rejections()
    assert len(said) == 1 and rp.SIG_TAG in said[0] and "submit it again unchanged" in said[0]
    assert job.data["stages"]["w1"]["rejections"] == {"folder_check": 1}


def test_a_new_finding_in_the_next_submit_is_told_too(tmp_path):
    a = tpw.prd_args([call_item("show_date(card, 2)"), tpw.item("Show the time next to the date", touches=["show_date"], creates=["show_time"])])
    b = tpw.prd_args([call_item("show_date(card, 2)"), tpw.item("Show the time next to the date", touches=["show_date"], creates=["show_time"],
                                                                text=tpw.issue_text("Show the time next to the date", extra=" It uses `show_date(card, flag=1)`."))])
    env = python_env(tmp_path, [])
    env.model = tiw.StrictScriptedChatModel(script=[tpw.submit(a, "s1"), tpw.submit(b, "s2"), tpw.submit(b, "s3")])
    env.deps.models = {env.cfg["prd_writer"]["role"]: env.model}
    job = env.new()
    assert job.data["state"] == tpw.pj.AWAITING_HUMAN and len(env.rejections()) == 2
    assert "item 2" in env.rejections()[1] and "show_date(card, 2)" not in env.rejections()[1]


def test_a_block_and_the_advice_arrive_together(tmp_path):
    bad = tpw.prd_args([call_item("show_date(card, 2)"), tpw.item("Two", fields=["JOB_FIELDS.repo"])])
    env = python_env(tmp_path, [])
    env.model = tiw.StrictScriptedChatModel(script=[tpw.submit(bad, "s1")])
    env.deps.models = {env.cfg["prd_writer"]["role"]: env.model}
    env.new()
    first = env.rejections()[0]
    assert "JOB_FIELDS.repo" in first and rp.SIG_TAG in first


def test_a_text_only_repository_gets_no_signature_advice(tmp_path):
    env = python_env(tmp_path, [])
    cfg = json.loads(json.dumps(env.cfg))
    cfg["prd_writer"]["text_only_repos"] = {"demo": {"path": str(env.repo)}}
    files = {"issues.json": json.dumps({"repo": "demo", "commit": env.head(), "max_usd": 0, "items": [{"n": 1}]}).encode(),
             "issue-1.md": tpw.issue_text(extra=" It calls `show_date(card, 2)`.").encode(), "PRD.md": b"the contract"}
    f, _ = rp.check(files, cfg=cfg, queues_dir=env.queues, jobs_dir=env.jobs, text_only=True)
    assert [t for _, t in f if rp.SIG_TAG in t] == []
    f, _ = rp.check(files, cfg=env.cfg, queues_dir=env.queues, jobs_dir=env.jobs)
    assert [t for _, t in f if rp.SIG_TAG in t]                                # the control: the same folder, a code repository


def test_another_warn_is_not_sent_to_the_writer(tmp_path):
    env = python_env(tmp_path, [])
    env.model = tiw.StrictScriptedChatModel(script=[tpw.submit(tpw.prd_args(prd_md="Goal: the date. No more words."), "s1")])
    env.deps.models = {env.cfg["prd_writer"]["role"]: env.model}
    job = env.new()
    assert job.data["state"] == tpw.pj.AWAITING_HUMAN and env.rejections() == []
    f, _ = rp.check(rp.read_folder(tpw.pj.folder_of(job, "w1")), cfg=env.cfg, queues_dir=env.queues, jobs_dir=env.jobs)
    assert any(lvl == rp.WARN and "contract" in t for lvl, t in f)           # the WARN exists; only the card shows it
