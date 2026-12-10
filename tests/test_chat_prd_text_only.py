"""SPEC_K2_STEP1 Rev 1, PR 2b: the chat's card for a PRD about a text-only repository (build_prd) and the CLI it starts. A real server on a free port; the CLI is a recorder; the
repository is a real git repository. The form's repo lists and the hidden plan step are PR 3."""
import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_chat_actions as t  # noqa: E402
import test_project_research as tpr  # noqa: E402
from codetask import snapshot_plan as sp  # noqa: E402
from runner import load_config  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
MSG = "Jelaskan bagaimana kartu konfirmasi di chat dibangun, dan usulkan satu perbaikan kecil."
NAME = "argus-agent"


def config(repo):
    c = copy.deepcopy(load_config(ROOT / "config.yaml"))
    c["chat"] = {"daily_cap_usd": 2 * float(c["prd_writer"]["max_usd"])}       # two PRD jobs (was 3.0 against 1.5)
    c["prd_writer"]["text_only_repos"] = {NAME: {"path": str(repo), "ref": "HEAD"}}
    return c


@pytest.fixture
def svc(tmp_path):
    repo = tpr.make_repo(tmp_path)
    (tmp_path / "svc").mkdir(exist_ok=True)
    s = t.Service(tmp_path / "svc", cfg=config(repo))
    s.repo = repo
    yield s
    s.stop()


def prep(svc, **kw):
    body = {"action": "prd_new", "repo": NAME, "message": MSG}
    body.update(kw)
    return svc.prepare(**body)


def test_the_card_shows_the_commit_the_copy_the_model_and_that_it_is_text_only_and_starts_nothing(svc):
    s, d = prep(svc)
    assert s == 200 and svc.actions.spawner.calls == []
    c = d["card"]
    sha = tpr.sha_of(svc.repo)
    assert c["text_only"] is True
    assert c["action"] == "prd_new" and c["repo"] == NAME and c["commit"] == sha and c["ref"] == "HEAD" and c["message"] == MSG
    assert c["counts"]["kept"] >= 1 and c["snapshot_sha256"] and "environment" not in c and "runs_code" not in c
    assert c["model"] and c["job_cap_usd"] > 0 and d["exposure_usd"] == c["job_cap_usd"]
    assert "Text only" in c["data_sent"] and "no queue" in c["data_sent"] and "Google (Gemini)" in c["data_sent"]
    assert c["rules_sha"] == sp.RULES_SHA


def test_confirm_starts_the_cli_with_the_commit_and_rules_of_the_card_and_the_message_in_a_file(svc):
    s, d = svc.confirm(prep(svc)[1]["token"])
    assert s == 200 and d["started"] is True
    (call,) = svc.actions.spawner.calls
    a = call["argv"]
    assert call["action"] == "prd" and Path(call["message"]).read_text() == MSG and MSG not in a
    i = a.index("prd")
    assert a[i + 1] == "new" and a[a.index("--repo") + 1] == NAME and a[a.index("--commit") + 1] == tpr.sha_of(svc.repo)
    assert a[a.index("--rules-sha") + 1] == sp.RULES_SHA and a[a.index("--job-id") + 1] == d["job"] and a[a.index("--via") + 1] == "ui" and "--yes" in a
    assert "--max-usd" not in a and "--ref" not in a and str(svc.repo) not in " ".join(a)


def test_a_commit_that_moved_between_the_card_and_the_confirm_is_refused(svc):
    token = prep(svc)[1]["token"]
    tpr.td.git(svc.repo, "commit", "-q", "--allow-empty", "-m", "moved")          # the copy is the same, only the commit moved
    s, d = svc.confirm(token)
    assert s == 409 and svc.actions.spawner.calls == []


def test_a_changed_copy_with_the_same_commit_is_refused(svc, monkeypatch):
    token = prep(svc)[1]["token"]
    real = sp.plan_snapshot

    def other(repo, commit):
        p = real(repo, commit)
        return sp.Plan(**{**p.__dict__, "snapshot_sha256": "0" * 64}) if hasattr(p, "__dict__") else p
    monkeypatch.setattr(sp, "plan_snapshot", other)
    s, d = svc.confirm(token)
    assert s == 409 and svc.actions.spawner.calls == []


def test_changed_screening_rules_between_the_card_and_the_confirm_are_refused(svc, monkeypatch):
    token = prep(svc)[1]["token"]
    monkeypatch.setattr(sp, "RULES_SHA", "0" * 64)
    sp._cache.clear()
    s, d = svc.confirm(token)
    assert s == 409 and svc.actions.spawner.calls == []


@pytest.mark.parametrize("extra", [{"job": "j1"}, {"commit": "a" * 40}, {"rules_sha": "b" * 64}, {"environment": "x"}, {"ref": ["other"]}])
def test_the_form_takes_the_repo_and_the_message_and_nothing_else(svc, extra):
    s, d = prep(svc, **extra)
    assert s == 400 and "token" not in (d or {})


def test_bad_messages_and_unlisted_repos_are_refused_before_a_token(svc):
    assert prep(svc, repo="elsewhere")[0] == 400
    for m in ("   ", "x" * 7000, "Apa isi sk-" + "a" * 30 + " di sini?", "pesan dengan​karakter nol lebar tentang kartu"):
        s, d = prep(svc, message=m)
        assert s == 400 and "token" not in (d or {}), m
    assert svc.actions.spawner.calls == []


def test_an_ordinary_repository_keeps_its_card_and_its_cli(tmp_path):
    repo = tpr.make_repo(tmp_path)
    (tmp_path / "svc").mkdir(exist_ok=True)
    c = config(repo)
    c["issue_writer"]["repos"] = {"demo": {"path": str(repo), "environment": next(iter(c["sandbox"]["environments"]))}}
    s = t.Service(tmp_path / "svc", cfg=c)
    try:
        st, d = s.prepare(action="prd_new", repo="demo", message=MSG)
        assert st == 200 and d["card"]["commit"] == "HEAD when the job is created" and "counts" not in d["card"] and "environment" in d["card"]
        s.confirm(d["token"])
        a = s.actions.spawner.calls[0]["argv"]
        assert "--commit" not in a and "--rules-sha" not in a
    finally:
        s.stop()


def test_a_name_in_both_lists_is_refused_not_given_either_card(tmp_path):
    repo = tpr.make_repo(tmp_path)
    (tmp_path / "svc").mkdir(exist_ok=True)
    c = config(repo)
    c["issue_writer"]["repos"] = {NAME: {"path": str(repo), "environment": next(iter(c["sandbox"]["environments"]))}}      # load_config refuses this; the card must not turn it text-only
    s = t.Service(tmp_path / "svc", cfg=c)
    try:
        st, d = s.prepare(action="prd_new", repo=NAME, message=MSG)
        assert st == 409 and "token" not in (d or {}) and s.actions.spawner.calls == []
    finally:
        s.stop()


def test_the_card_counts_what_is_left_out_and_scrubs_the_names(svc):
    (svc.repo / ".env").write_text("A=1\n")
    tpr.td.git(svc.repo, "add", "-f", ".env")
    tpr.td.git(svc.repo, "commit", "-qm", "env")
    c = prep(svc)[1]["card"]
    assert c["counts"]["withheld_name"] == 1 and ".env" in c["withheld"]
    held = sum(v for k, v in c["counts"].items() if k != "kept")
    assert held == 1 and f"({c['counts']['kept']} files, 1 left out)" in c["data_sent"]


def test_no_token_without_the_writers_key(tmp_path):
    repo = tpr.make_repo(tmp_path)
    (tmp_path / "svc").mkdir(exist_ok=True)
    s = t.Service(tmp_path / "svc", cfg=config(repo), environ={})
    try:
        st, d = s.prepare(action="prd_new", repo=NAME, message=MSG)
        assert st in (409, 503) and "token" not in (d or {})
    finally:
        s.stop()


def test_a_broken_ref_or_path_is_refused_at_prepare(tmp_path):
    repo = tpr.make_repo(tmp_path)
    (tmp_path / "svc").mkdir(exist_ok=True)
    for bad in ({"path": str(tmp_path / "nowhere"), "ref": "HEAD"}, {"path": str(repo), "ref": "no-such-branch"}, {"path": str(repo), "ref": "--x"}):
        c = config(repo)
        c["prd_writer"]["text_only_repos"] = {NAME: bad}
        s = t.Service(tmp_path / "svc", cfg=c)
        try:
            st, d = s.prepare(action="prd_new", repo=NAME, message=MSG)
            assert st in (409, 400) and "token" not in (d or {}), bad
        finally:
            s.stop()


def test_the_audit_names_the_repository_and_the_commit_and_never_the_message(svc):
    svc.confirm(prep(svc)[1]["token"])
    assert MSG not in svc.actions.audit_path.read_text()
    last = [r for r in svc.audit() if r.get("attempt") == "confirm" or r.get("ok") == "confirm"][-1]
    assert last["repo"] == NAME and last["commit"] == tpr.sha_of(svc.repo)[:12]


def test_the_writers_own_preflight_can_refuse_the_card(svc, monkeypatch):
    from router import job as rj
    from router import prd_job as pj

    def no(cfg, cap):
        raise rj.Refused("the writer cannot be funded")
    monkeypatch.setattr(pj, "_preflight", no)
    s, d = prep(svc)
    assert s == 409 and "token" not in (d or {}) and svc.actions.spawner.calls == []
