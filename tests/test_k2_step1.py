"""SPEC_K2_STEP1 Rev 1, PR 1: K2 by path at load, the config key `prd_writer.text_only_repos`, and the refusals: `prd.check` (text_only is the writer's own gate, nobody else's) and
`prd.approve` (keyed on the folder's own repo name and on the job it sits in). The writer itself does not read Argus yet (PR 2)."""
import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_prd_stage as tps  # noqa: E402
import test_queue as tq  # noqa: E402
from models.registry import ConfigError  # noqa: E402
from router import job as rj  # noqa: E402
from router import k2  # noqa: E402
from router import prd as rp  # noqa: E402
from router import queue as rq  # noqa: E402
from runner import load_config  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
qe = tps.qe


@pytest.fixture
def fo(qe, tmp_path):
    qe.cfg.setdefault("prd_writer", {})["text_only_repos"] = {"argus-agent": {"path": str(qe.repo), "ref": "main"}}
    return tps.Folder(qe, tmp_path).write(repo="argus-agent")


def git(*a, cwd):
    subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True, env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"})


# ---- the config -----------------------------------------------------------------------------------------------------------

def test_the_real_config_loads_names_argus_as_text_only_and_never_as_an_issue_repo():
    c = load_config(ROOT / "config.yaml")
    assert set(k2.text_only_repos(c)) == {"argus-agent"} and "argus-agent" not in c["issue_writer"]["repos"]
    assert k2.problems(c) == []


def test_a_name_in_both_lists_is_refused_at_load(tmp_path):
    c = copy.deepcopy(load_config(ROOT / "config.yaml"))
    c["issue_writer"]["repos"]["argus-agent"] = {"path": str(tmp_path), "environment": "x"}
    assert any("is in issue_writer.repos and in prd_writer.text_only_repos" in p for p in k2.problems(c))
    p = tmp_path / "c.yaml"
    p.write_text(yaml.safe_dump(c))
    with pytest.raises(ConfigError, match="text_only_repos"):
        load_config(p)


def test_an_issue_repo_that_resolves_to_argus_is_refused_by_path_not_by_name(tmp_path):
    c = copy.deepcopy(load_config(ROOT / "config.yaml"))
    link = tmp_path / "innocent"
    link.symlink_to(ROOT)
    for name, path in (("argus2", "~/Argus-agent"), ("code-root", str(ROOT)), ("linked", str(link)), ("inside", str(ROOT / "router"))):
        d = copy.deepcopy(c)
        d["issue_writer"]["repos"][name] = {"path": path, "environment": "x"}
        assert any(f"issue_writer.repos.{name}" in p for p in k2.problems(d)), name


def test_a_second_worktree_of_argus_shares_its_git_dir_and_is_refused(tmp_path):
    main = tmp_path / "main"
    main.mkdir()
    git("init", "-q", "-b", "main", cwd=main)
    (main / "a").write_text("x")
    git("add", "a", cwd=main)
    git("commit", "-q", "-m", "x", cwd=main)
    git("worktree", "add", "-q", str(tmp_path / "wt"), cwd=main)
    c = copy.deepcopy(load_config(ROOT / "config.yaml"))
    c["prd_writer"]["text_only_repos"] = {"argus-agent": {"path": str(main)}}
    c["issue_writer"]["repos"]["wt"] = {"path": str(tmp_path / "wt"), "environment": "x"}
    assert any("shares its git directory with Argus" in p for p in k2.problems(c))


def test_an_unrelated_repo_is_fine(tmp_path):
    r = tmp_path / "other"
    r.mkdir()
    git("init", "-q", cwd=r)
    c = copy.deepcopy(load_config(ROOT / "config.yaml"))
    c["issue_writer"]["repos"]["other"] = {"path": str(r), "environment": "x"}
    assert k2.problems(c) == []


def test_the_sentinel_environment_is_never_a_real_environment():
    c = copy.deepcopy(load_config(ROOT / "config.yaml"))
    c["sandbox"]["environments"][k2.SENTINEL_ENV] = {"image": "x"}
    assert any("text-only sentinel" in p for p in k2.problems(c))
    assert k2.SENTINEL_ENV not in load_config(ROOT / "config.yaml")["sandbox"].get("environments", {})


@pytest.mark.parametrize("bad", [None, [], "x", {"a": 1}, {"a": {"path": 3}}, {1: {"path": "p"}}])
def test_a_malformed_text_only_key_is_no_repo_and_no_crash(bad):
    assert k2.text_only_repos({"prd_writer": {"text_only_repos": bad}}) == {}
    assert k2.text_only_repos({"prd_writer": None}) == {} and k2.text_only_repos({}) == {}


# ---- the writer's gate and everybody else's ---------------------------------------------------------------------------------

def test_the_writers_gate_passes_a_text_only_folder_and_everyone_elses_blocks_it(fo):
    files = rp.read_folder(fo.dir)
    f, parsed = rp.check(files, cfg=fo.qe.cfg, queues_dir=fo.qe.queues, jobs_dir=fo.qe.jobs, text_only=True)
    assert not [t for lv, t in f if lv == rp.BLOCK] and parsed is not None and parsed["valid"] is None
    f2, _ = rp.check(files, cfg=fo.qe.cfg, queues_dir=fo.qe.queues, jobs_dir=fo.qe.jobs)
    assert [t for lv, t in f2 if lv == rp.BLOCK] == [k2.REFUSAL]
    text, ok = fo.check()                                   # `argus prd check` is everyone else's gate
    assert not ok and k2.REFUSAL in text


def test_the_flag_changes_nothing_for_a_registered_repo(qe, tmp_path):
    f = tps.Folder(qe, tmp_path).write()
    files = rp.read_folder(f.dir)
    a, pa = rp.check(files, cfg=qe.cfg, queues_dir=qe.queues, jobs_dir=qe.jobs, text_only=True)
    b, p = rp.check(files, cfg=qe.cfg, queues_dir=qe.queues, jobs_dir=qe.jobs)
    assert a == b and p["valid"] is not None and pa["valid"] is not None              # validate_new still ran for a repo the writers may change


def test_approve_refuses_a_text_only_folder_and_makes_no_queue(fo):
    with pytest.raises(rj.Refused, match="text only; Claude builds it through Atha") as e:
        fo.approve()
    assert not str(e.value).startswith("BLOCK")             # approve's own first check spoke, not check()'s finding
    assert not list(fo.qe.queues.glob("*")) if fo.qe.queues.exists() else True


def test_approve_refuses_it_by_its_own_check_even_when_the_repo_is_also_registered(fo):
    fo.qe.cfg["issue_writer"]["repos"]["argus-agent"] = copy.deepcopy(fo.qe.cfg["issue_writer"]["repos"]["demo"])
    with pytest.raises(rj.Refused, match="text only"):
        fo.approve()


def test_a_copied_folder_outside_the_jobs_directory_is_refused_too(fo, tmp_path):
    import shutil
    shutil.copytree(fo.dir, tmp_path / "elsewhere" / "prd")
    with pytest.raises(rj.Refused, match="text only"):
        rp.approve(tmp_path / "elsewhere" / "prd", rp.folder_sha(rp.read_folder(fo.dir))[:12], cfg=fo.qe.cfg, deps=fo.qe.env.deps, queues_dir=fo.qe.queues, jobs_dir=fo.qe.jobs)


def test_a_folder_of_a_text_only_job_is_refused_whatever_its_bytes_say(qe, tmp_path):
    job = tmp_path / "jobs" / "j1"
    (job / "prd-w1").mkdir(parents=True)
    (job / "job.json").write_text(json.dumps({"kind": "prd", "inputs": {"text_only": True}}))
    f = tps.Folder.__new__(tps.Folder)
    f.qe, f.dir = qe, job / "prd-w1"
    f.write()                                              # a registered repo ("demo"): only the job says text_only
    with pytest.raises(rj.Refused, match="text only"):
        f.approve()


def test_a_job_that_is_not_text_only_does_not_change_approve(qe, tmp_path):
    job = tmp_path / "jobs" / "j2"
    (job / "prd-w1").mkdir(parents=True)
    (job / "job.json").write_text(json.dumps({"kind": "prd", "inputs": {"text_only": False}}))
    f = tps.Folder.__new__(tps.Folder)
    f.qe, f.dir = qe, job / "prd-w1"
    f.write()
    assert f.approve() is not None


def test_a_folder_whose_issues_json_is_garbage_is_blocked_not_a_crash(fo):
    (fo.dir / "issues.json").write_text("{not json")
    with pytest.raises(rj.Refused):
        fo.approve(sha="0" * 12)


def test_the_queue_itself_still_refuses_an_unregistered_repo(qe):
    with pytest.raises(rj.Refused, match="issue_writer.repos"):
        rq.validate_new(repo="argus-agent", commit="a" * 40, max_usd=3.0, issues=["x"], cfg=qe.cfg, queues_dir=qe.queues, jobs_dir=qe.jobs)


def test_the_refusal_comes_before_the_sha_is_compared(fo):
    with pytest.raises(rj.Refused) as e:
        fo.approve(sha="0" * 12)
    assert k2.REFUSAL in str(e.value) and not str(e.value).startswith("BLOCK")


def test_the_issues_json_branch_refuses_alone_when_check_is_silent(fo, monkeypatch):
    monkeypatch.setattr(rp, "check", lambda *a, **k: ([], None))
    with pytest.raises(rj.Refused) as e:
        fo.approve()
    assert k2.REFUSAL in str(e.value)


def test_approve_never_asks_for_the_writers_gate(fo, monkeypatch):
    seen = []
    real = rp.check
    monkeypatch.setattr(rp, "text_only_problem", lambda *a, **k: None)          # its own refusal out of the way: check() must still block, with the flag off
    monkeypatch.setattr(rp, "check", lambda *a, **k: (seen.append(k.get("text_only", False)), real(*a, **k))[1])
    with pytest.raises(rj.Refused, match="BLOCK"):
        fo.approve()
    assert seen == [False]


@pytest.mark.parametrize("val", [True, 1, "yes", [1]])
def test_any_truthy_text_only_in_the_job_refuses_in_inputs_or_at_the_top(qe, tmp_path, val):
    for where in ("inputs", "top"):
        job = tmp_path / f"jobs{where}{abs(hash(str(val)))}" / "j"
        (job / "prd-w1").mkdir(parents=True)
        (job / "job.json").write_text(json.dumps({"inputs": {"text_only": val}} if where == "inputs" else {"text_only": val}))
        f = tps.Folder.__new__(tps.Folder)
        f.qe, f.dir = qe, job / "prd-w1"
        f.write()
        with pytest.raises(rj.Refused, match="text only"):
            f.approve()


def test_a_symlinked_folder_is_judged_by_the_job_it_really_sits_in(qe, tmp_path):
    job = tmp_path / "jobs" / "j3"
    (job / "prd-w1").mkdir(parents=True)
    (job / "job.json").write_text(json.dumps({"inputs": {"text_only": True}}))
    f = tps.Folder.__new__(tps.Folder)
    f.qe, f.dir = qe, job / "prd-w1"
    f.write()
    link = tmp_path / "shortcut"
    link.symlink_to(job / "prd-w1")
    with pytest.raises(rj.Refused, match="text only"):
        rp.approve(link, rp.folder_sha(rp.read_folder(link))[:12], cfg=qe.cfg, deps=qe.env.deps, queues_dir=qe.queues, jobs_dir=qe.jobs)


def test_a_parent_of_argus_is_refused_too():
    c = copy.deepcopy(load_config(ROOT / "config.yaml"))
    c["issue_writer"]["repos"]["everything"] = {"path": str(ROOT.parent), "environment": "x"}
    assert any("issue_writer.repos.everything" in p for p in k2.problems(c))


def test_a_git_dir_in_the_environment_does_not_make_an_unrelated_repo_look_like_argus(tmp_path, monkeypatch):
    r = tmp_path / "other"
    r.mkdir()
    git("init", "-q", cwd=r)
    monkeypatch.setenv("GIT_DIR", str(ROOT / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(ROOT))
    k2._CACHE.clear()
    c = copy.deepcopy(load_config(ROOT / "config.yaml"))
    c["issue_writer"]["repos"]["other"] = {"path": str(r), "environment": "x"}
    assert k2.problems(c) == []


def test_the_common_dir_is_asked_once_per_path_and_asked_again_when_the_repository_changes(tmp_path, monkeypatch):
    r = tmp_path / "r"
    r.mkdir()
    git("init", "-q", cwd=r)
    k2._CACHE.clear()
    calls = []
    real = subprocess.run
    monkeypatch.setattr(k2.subprocess, "run", lambda *a, **k: (calls.append(1), real(*a, **k))[1])
    a = k2._common_dir(r)
    assert k2._common_dir(r) == a and len(calls) == 1
    os.utime(r / ".git", ns=(1, 1))                            # the .git entry changed: asked again
    k2._common_dir(r)
    assert len(calls) == 2


@pytest.mark.parametrize("section", [[], "x", 3])
def test_a_malformed_section_is_a_config_error_not_an_attribute_error(section, tmp_path):
    c = copy.deepcopy(load_config(ROOT / "config.yaml"))
    c["issue_writer"] = section
    assert isinstance(k2.problems(c), list)
    c2 = copy.deepcopy(load_config(ROOT / "config.yaml"))
    c2["sandbox"] = section
    assert isinstance(k2.problems(c2), list)


def test_the_chat_answers_503_not_500_when_the_config_breaks_k2(tmp_path):
    from router import chat_actions as ca

    def bad():
        raise ConfigError("issue_writer.repos.x resolves to Argus")
    a = ca.Actions.__new__(ca.Actions)
    a._cfg = bad
    with pytest.raises(ca.Refusal) as e:
        a.cfg
    assert e.value.status == 503


def test_the_chat_server_starts_read_only_on_a_config_that_breaks_k2():
    src = (ROOT / "scripts" / "argus.py").read_text()
    seg = src.split('if o.cmd == "chat":')[1].split("rchat.serve")[0]
    assert "except (OSError, ValueError, ConfigError)" in seg


def test_a_failed_git_call_is_not_remembered(tmp_path, monkeypatch):
    r = tmp_path / "r"
    r.mkdir()
    git("init", "-q", cwd=r)
    k2._CACHE.clear()
    real = subprocess.run

    def boom(*a, **k):
        raise OSError("no git")
    monkeypatch.setattr(k2.subprocess, "run", boom)
    assert k2._common_dir(r) is None
    monkeypatch.setattr(k2.subprocess, "run", real)
    assert k2._common_dir(r) is not None
