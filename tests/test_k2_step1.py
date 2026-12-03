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
    a, _ = rp.check(files, cfg=qe.cfg, queues_dir=qe.queues, jobs_dir=qe.jobs, text_only=True)
    b, p = rp.check(files, cfg=qe.cfg, queues_dir=qe.queues, jobs_dir=qe.jobs)
    assert a == b and p["valid"] is not None              # validate_new still ran for a repo the writers may change


def test_approve_refuses_a_text_only_folder_and_makes_no_queue(fo):
    with pytest.raises(rj.Refused, match="text only; Claude builds it through Atha"):
        fo.approve()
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
