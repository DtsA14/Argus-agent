"""SPEC_K2_STEP1 Rev 1, PR 2a: the PRD writer may write TEXT about a repository of `prd_writer.text_only_repos` (router/prd_job.py). The model is a fake; the repository is a real
git repository; the folder check is the real router.prd.check. What must hold: the writer passes its own gate and nobody else's, no queue is validated and none can be made, no code
runs (not even in the sandbox), the writer reads the F67 snapshot (secrets withheld), and the job is bound to a commit and to the screening rules."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_drafter as td  # noqa: E402
import test_prd_writer as tpw  # noqa: E402
from harness import redact  # noqa: E402
from router import job as rj  # noqa: E402
from router import k2  # noqa: E402
from router import prd as rp  # noqa: E402
from router import prd_job as pj  # noqa: E402
from router import queue as rq  # noqa: E402

SENT = k2.SENTINEL_ENV
NAME = "argus-agent"


def text_issue(title="Explain the card", extra=""):
    return tpw.issue_text(title, env=SENT, extra=extra)


def text_args(items=None, **kw):
    items = [tpw.item("Explain the card", creates=["card_note"], text=text_issue())] if items is None else items
    return tpw.prd_args(items=items, **kw)


class TEnv(tpw.Env):
    def __init__(self, tmp_path, script, **turn):
        super().__init__(tmp_path, script, **turn)
        self.cfg["issue_writer"]["repos"] = {}
        self.cfg["prd_writer"]["text_only_repos"] = {NAME: {"path": str(self.repo), "ref": "HEAD"}}
        self.calls, self.screens = [], []
        self.deps.confirm = lambda t: self.screens.append(t) or True
        self.deps.example_runner = lambda *a, **k: self.calls.append("runner") or (_ for _ in ()).throw(AssertionError("no code runs for a text-only repository"))

    def new(self, message=tpw.FIRST, **kw):
        return pj.new(repo=NAME, message=message, cfg=self.cfg, deps=self.deps, jobs_dir=self.jobs, queues_dir=self.queues, job_id="jp", **kw)


@pytest.fixture(autouse=True)
def no_registered_keys():
    redact.clear()
    yield
    redact.clear()


def test_a_text_only_job_writes_a_folder_that_only_the_writers_own_gate_passes(tmp_path):
    env = TEnv(tmp_path, [tpw.submit(text_args())])
    job = env.new()
    assert job.data["state"] == pj.AWAITING_HUMAN
    files = rp.read_folder(pj.folder_of(job, "w1"))
    spec = json.loads(files["issues.json"])
    assert spec["repo"] == NAME and spec["max_usd"] == 0
    assert files["issue-1.md"].decode().rstrip().endswith(f"Environment: {SENT}")
    own, parsed = rp.check(files, cfg=env.cfg, queues_dir=env.queues, jobs_dir=env.jobs, text_only=True)
    assert [t for lvl, t in own if lvl == rp.BLOCK] == [] and parsed is not None
    other, _ = rp.check(files, cfg=env.cfg, queues_dir=env.queues, jobs_dir=env.jobs)
    assert any(lvl == rp.BLOCK and k2.REFUSAL in t for lvl, t in other)


def test_approve_refuses_that_folder_even_when_the_repo_is_also_registered_for_issues(tmp_path):
    env = TEnv(tmp_path, [tpw.submit(text_args())])
    job = env.new()
    d = pj.folder_of(job, "w1")
    sha = rp.folder_sha(rp.read_folder(d))
    env.cfg["issue_writer"]["repos"][NAME] = {"path": str(env.repo), "environment": tpw.ENV}      # a mistake in the config: still no queue
    with pytest.raises(rj.Refused, match="text only"):
        rp.approve(str(d), sha[:12], cfg=env.cfg, deps=env.deps, queues_dir=env.queues, jobs_dir=env.jobs)
    assert not list(env.queues.glob("q*")) if env.queues.exists() else True


def test_no_queue_is_validated_for_a_text_only_job(tmp_path, monkeypatch):
    def boom(**kw):
        raise AssertionError("queue.validate_new must not run for a text-only job")
    monkeypatch.setattr(rq, "validate_new", boom)
    env = TEnv(tmp_path, [tpw.submit(text_args())])
    assert env.new().data["state"] == pj.AWAITING_HUMAN


def test_a_waiting_queue_on_the_repository_does_not_block_a_text_only_writer(tmp_path):
    env = TEnv(tmp_path, [tpw.submit(text_args())])
    (env.queues / "qx").mkdir(parents=True)
    (env.queues / "qx" / "queue.json").write_text(json.dumps({"id": "qx", "repo": str(env.repo)}))
    assert env.new().data["state"] == pj.AWAITING_HUMAN


def test_no_code_runs_even_when_the_config_names_the_sentinel_as_an_environment(tmp_path):
    env = TEnv(tmp_path, [tpw.submit(text_args())])
    env.cfg["sandbox"]["environments"][SENT] = dict(env.cfg["sandbox"]["environments"][tpw.ENV])      # load_config refuses this; a test config does not
    job = env.new()
    assert job.data["state"] == pj.AWAITING_HUMAN and env.calls == []
    assert "environment_image" not in job.data
    assert "RUNS in the sandbox" not in "\n".join(env.screens)


def test_the_job_has_no_environment_key_and_is_bound_to_the_snapshot(tmp_path):
    env = TEnv(tmp_path, [tpw.submit(text_args())])
    i = env.new().data["inputs"]
    assert i["text_only"] is True and "environment" not in i and i["repo_name"] == NAME
    snap = env.job().data["snapshot"]
    assert snap["commit"] == i["commit"] and set(snap["counts"]) == {"kept", "withheld_name", "withheld_content", "binary", "large"}


def test_the_writer_reads_the_snapshot_and_a_file_holding_a_live_key_is_withheld(tmp_path):
    secret = "plainsecret-a1b2c3d4-xyzzy"
    env = TEnv(tmp_path, [td.call("ReadFile", {"path": "src/leak.js"}, "r1"), tpw.submit(text_args())])
    (env.repo / "src" / "leak.js").write_text(f"export const K = '{secret}'\n")
    td.git(env.repo, "add", "-A")
    td.git(env.repo, "commit", "-qm", "leak")
    redact.register(secret)
    job = env.new()
    assert secret not in "\n".join(env.prompts()) and secret not in json.dumps(job.data)
    assert "src/leak.js" in job.data["snapshot"]["withheld_content"] and job.data["snapshot"]["counts"]["withheld_content"] == 1


def test_a_card_commit_or_rules_that_no_longer_match_refuse_before_any_job(tmp_path):
    env = TEnv(tmp_path, [tpw.submit(text_args())])
    with pytest.raises(rj.Refused, match="moved since the card"):
        env.new(commit="0" * 40)
    with pytest.raises(rj.Refused, match="other secret-screening rules"):
        env.new(rules_sha="f" * 64)
    assert not (env.jobs / "jp").exists() and env.model.calls == []


def test_the_ref_of_the_config_is_what_is_read_not_the_checkout_head(tmp_path):
    env = TEnv(tmp_path, [tpw.submit(text_args())])
    td.git(env.repo, "branch", "-q", "main")
    env.cfg["prd_writer"]["text_only_repos"][NAME]["ref"] = "main"
    td.git(env.repo, "checkout", "-q", "-b", "work")
    (env.repo / "src" / "wip.js").write_text("export const WIP = 1\n")
    td.git(env.repo, "add", "-A")
    td.git(env.repo, "commit", "-qm", "wip")
    main = td_rev(env.repo, "main")
    assert env.new().data["inputs"]["commit"] == main != td_rev(env.repo, "HEAD")


def td_rev(repo, ref):
    import subprocess
    return subprocess.run(["git", "-C", str(repo), "rev-parse", ref], check=True, capture_output=True, text=True).stdout.strip()


def test_a_reply_goes_on_without_a_queue_check_and_a_changed_snapshot_is_refused(tmp_path):
    env = TEnv(tmp_path, [tpw.submit(text_args()), tpw.submit(text_args(reply="Revisi: satu catatan lagi."))])
    env.new()
    secret = "plainsecret-9f8e7d6c-plugh"
    (env.repo / "src" / "keyed.js").write_text(f"export const ID = '{secret}'\n")
    td.git(env.repo, "add", "-A")
    td.git(env.repo, "commit", "-qm", "key")
    redact.register(secret)
    # same frozen commit: the old commit holds no key, so the snapshot is the same and the reply goes on
    assert env.reply().data["state"] == pj.AWAITING_HUMAN
    # a rebase moves to the commit that holds the key: the file is withheld, the plan is re-made and stored
    env.model.script.append(tpw.submit(text_args(reply="Setelah rebase.")))
    job = env.reply(rebase=True)
    assert job.data["state"] == pj.AWAITING_HUMAN and job.data["snapshot"]["commit"] == job.data["inputs"]["commit"] == td_rev(env.repo, "HEAD")
    assert "src/keyed.js" in job.data["snapshot"]["withheld_content"]


def test_a_key_registered_after_the_job_froze_its_plan_stops_the_turn(tmp_path):
    secret = "plainsecret-5a4b3c2d-quux"
    env = TEnv(tmp_path, [tpw.submit(text_args()), tpw.submit(text_args())])
    (env.repo / "src" / "k.js").write_text(f"export const K = '{secret}'\n")
    td.git(env.repo, "add", "-A")
    td.git(env.repo, "commit", "-qm", "k")
    env.new()                                                                      # the key is not known yet: the file is kept
    assert env.job().data["snapshot"]["counts"]["withheld_content"] == 0
    redact.register(secret)                                                        # now it is: the plan the job froze is not the plan of this turn
    job = env.reply()
    assert job.data["state"] == pj.BLOCKED and "not the one this job froze" in job.data["log"][-1].get("reason", "")
    assert len(env.model.calls) == 1 and secret not in "\n".join(env.prompts())


def test_a_damaged_text_only_job_is_refused_not_half_read(tmp_path):
    env = TEnv(tmp_path, [tpw.submit(text_args()), tpw.submit(text_args())])
    job = env.new()
    with job.lock():
        job.data["inputs"]["environment"] = tpw.ENV                                # a text-only job never names an environment
        job.save()
    with pytest.raises(rj.Refused, match="not a PRD job's"):
        env.reply()
    with job.lock():
        del job.data["inputs"]["environment"]
        job.data["inputs"]["text_only"] = False                                     # the flag dropped while the repo is a text-only one
        job.save()
    with pytest.raises(rj.Refused, match="not a PRD job's|text-only"):
        env.reply()
    with job.lock():
        job.data["inputs"]["text_only"] = True
        job.save()
    del env.cfg["prd_writer"]["text_only_repos"][NAME]                              # the config no longer lists it
    with pytest.raises(rj.Refused, match="text-only"):
        env.reply()
    assert len(env.model.calls) == 1


def test_an_ordinary_repository_keeps_its_old_path(tmp_path):
    env = tpw.Env(tmp_path, [tpw.submit()])
    job = env.new()
    assert job.data["state"] == pj.AWAITING_HUMAN and job.data["inputs"]["environment"] == tpw.ENV and "text_only" not in job.data["inputs"]
    assert "snapshot" not in job.data
    spec = json.loads(rp.read_folder(pj.folder_of(job, "w1"))["issues.json"])
    assert spec["max_usd"] == 2 * float(env.cfg["issue_writer"]["code_max_usd"])


def test_a_name_that_is_in_neither_list_is_refused(tmp_path):
    env = TEnv(tmp_path, [])
    with pytest.raises(rj.Refused, match="not one of"):
        pj.new(repo="elsewhere", message="x", cfg=env.cfg, deps=env.deps, jobs_dir=env.jobs, queues_dir=env.queues, job_id="jq")
    assert env.model.calls == []


def test_the_screen_says_text_only_and_what_leaves_the_machine(tmp_path):
    env = TEnv(tmp_path, [tpw.submit(text_args())])
    env.new()
    screen = "\n".join(env.screens)
    assert "text only" in screen and "files in a read-only copy" in screen and "model provider" in screen and "RUNS in the sandbox" not in screen


# ---- the review of PR 2a (Opus, 2026-12-03) ---------------------------------------------------------------------------------------

def _tamper(env, mutate):
    job = env.job()
    with job.lock():
        mutate(job.data)
        job.save()
    return job


def test_a_text_only_flag_dropped_while_the_environment_stays_is_refused_by_the_mode_check_for_reply_and_resume(tmp_path):
    env = TEnv(tmp_path, [tpw.submit(text_args()), tpw.submit(text_args())])
    env.new()
    _tamper(env, lambda d: d["inputs"].update(text_only=False, environment=tpw.ENV))          # a well-formed ordinary job that names a text-only repository
    with pytest.raises(rj.Refused, match="a text-only repository now, and the job says an ordinary"):
        env.reply()

    def to_writing(d):
        d["state"] = pj.WRITING
    job = _tamper(env, to_writing)
    with pytest.raises(rj.Refused, match="a text-only repository now, and the job says an ordinary"):
        pj.resume(job, env.cfg, env.deps)
    assert len(env.model.calls) == 1


def test_a_path_or_ref_edited_in_job_json_is_not_the_one_the_config_names(tmp_path):
    env = TEnv(tmp_path, [tpw.submit(text_args()), tpw.submit(text_args())])
    env.new()
    _tamper(env, lambda d: d["inputs"].update(repo=str(tmp_path)))
    with pytest.raises(rj.Refused, match="path or ref is not the one"):
        env.reply()
    _tamper(env, lambda d: d["inputs"].update(repo=str(env.repo), ref="main"))
    with pytest.raises(rj.Refused, match="path or ref is not the one"):
        env.reply()
    assert len(env.model.calls) == 1


@pytest.mark.parametrize("kind", ["only_commit", "no_commit", "text", "none", "other_commit", "counts_missing", "counts_not_int", "sha_short"])
def test_a_snapshot_that_is_not_what_the_plan_writes_is_refused_not_half_read(tmp_path, kind):
    env = TEnv(tmp_path, [tpw.submit(text_args())])
    env.new()
    good = env.job().data["snapshot"]
    snap = {"only_commit": {"commit": good["commit"]}, "no_commit": {k: v for k, v in good.items() if k != "commit"}, "text": "text", "none": None,
            "other_commit": {**good, "commit": "0" * 40}, "counts_missing": {k: v for k, v in good.items() if k != "counts"},
            "counts_not_int": {**good, "counts": {**good["counts"], "kept": "3"}}, "sha_short": {**good, "snapshot_sha256": "abc"}}[kind]
    _tamper(env, lambda d: d.update(snapshot=snap))
    with pytest.raises(rj.Refused, match="not a PRD job's"):
        env.reply()
    assert len(env.model.calls) == 1


def test_a_rebase_reads_the_configured_ref_not_the_checkout_head(tmp_path):
    env = TEnv(tmp_path, [tpw.submit(text_args()), tpw.submit(text_args(reply="Setelah rebase."))])
    td.git(env.repo, "branch", "-q", "main")
    env.cfg["prd_writer"]["text_only_repos"][NAME]["ref"] = "main"
    env.new()
    td.git(env.repo, "checkout", "-q", "-b", "work")
    (env.repo / "src" / "wip.js").write_text("export const WIP = 1\n")
    td.git(env.repo, "add", "-A")
    td.git(env.repo, "commit", "-qm", "wip")
    td.git(env.repo, "branch", "-qf", "main", "HEAD~1")
    td.git(env.repo, "checkout", "-q", "main")
    (env.repo / "src" / "m.js").write_text("export const M = 1\n")
    td.git(env.repo, "add", "-A")
    td.git(env.repo, "commit", "-qm", "main moves")
    td.git(env.repo, "checkout", "-q", "work")
    job = env.reply(rebase=True)
    assert job.data["inputs"]["commit"] == td_rev(env.repo, "main") != td_rev(env.repo, "HEAD")
    assert job.data["snapshot"]["commit"] == job.data["inputs"]["commit"]


def test_the_key_is_registered_before_the_copy_is_planned_and_for_the_writers_role(tmp_path, monkeypatch):
    order = []
    monkeypatch.setattr(pj.ppr, "_preread_key", lambda cfg, deps, jobs_dir, path, role=None: order.append(("key", role)))
    real = pj.sp.plan_snapshot
    monkeypatch.setattr(pj.sp, "plan_snapshot", lambda *a, **k: order.append(("plan", None)) or real(*a, **k))
    env = TEnv(tmp_path, [tpw.submit(text_args())])
    env.new()
    assert order[0] == ("key", pj._settings(env.cfg)["role"]) and order[1][0] == "plan"
    assert pj._settings(env.cfg)["role"] != pj.ppr._settings(env.cfg)["role"]


def test_the_preread_key_takes_the_role_it_is_given(monkeypatch, tmp_path):
    roles = []
    monkeypatch.setattr(pj.ppr.rj, "key_files", lambda kf: {"fake": "x"})
    monkeypatch.setattr(pj.ppr.rj, "_needs_key", lambda cfg, rs, extra: roles.append(list(rs)) or [])
    env = TEnv(tmp_path, [])
    deps = type("D", (), {"key_file": "k", "key_forbidden": ()})()
    pj.ppr._preread_key(env.cfg, deps, tmp_path, tmp_path, role="writer_role")
    pj.ppr._preread_key(env.cfg, deps, tmp_path, tmp_path)
    assert roles == [["writer_role"], [pj.ppr._settings(env.cfg)["role"]]]


def test_the_writer_is_given_a_runner_that_refuses_and_a_config_without_the_sentinel(tmp_path, monkeypatch):
    seen = {}
    real = pj.pw.run_prd_writer

    def spy(**kw):
        seen.update(runner=kw["example_runner"], envs=dict((kw["cfg"].get("sandbox") or {}).get("environments") or {}), env=kw["inputs"]["environment"])
        return real(**kw)
    monkeypatch.setattr(pj.pw, "run_prd_writer", spy)
    env = TEnv(tmp_path, [tpw.submit(text_args())])
    env.cfg["sandbox"]["environments"][SENT] = dict(env.cfg["sandbox"]["environments"][tpw.ENV])
    env.new()
    assert seen["runner"] is pj._no_code_runs and SENT not in seen["envs"] and seen["env"] == SENT
    with pytest.raises(rj.Refused, match="runs no code"):
        seen["runner"]()


def test_the_copy_the_turn_reads_is_the_plan_not_the_plain_tree(tmp_path):
    secret = "plainsecret-77aa-zork"
    env = TEnv(tmp_path, [tpw.submit(text_args())])
    (env.repo / "src" / "leak.js").write_text(f"export const K = '{secret}'\n")
    td.git(env.repo, "add", "-A")
    td.git(env.repo, "commit", "-qm", "leak")
    redact.register(secret)
    env.new()
    src = env.jobs / "jp" / "runs" / "jp-w1" / "source"
    assert (src / "src" / "list.js").exists() and not (src / "src" / "leak.js").exists()


def test_a_commit_or_rules_sha_for_an_ordinary_repository_is_refused(tmp_path):
    env = tpw.Env(tmp_path, [tpw.submit()])
    for kw in ({"commit": "0" * 40}, {"rules_sha": "f" * 64}):
        with pytest.raises(rj.Refused, match="belong to a text-only repository"):
            env.new(**kw)
    assert not (env.jobs / "jp").exists() and env.model.calls == []


def test_a_ref_that_looks_like_an_option_is_refused(tmp_path):
    env = TEnv(tmp_path, [])
    env.cfg["prd_writer"]["text_only_repos"][NAME]["ref"] = "--upload-pack=x"
    with pytest.raises(rj.Refused, match="not a branch or commit name"):
        env.new()


def test_the_command_line_passes_the_card_commit_and_rules_to_the_job(tmp_path):
    import subprocess
    root = Path(__file__).resolve().parent.parent
    out = subprocess.run([sys.executable, str(root / "scripts" / "argus.py"), "--jobs-dir", str(tmp_path / "j"), "--queues-dir", str(tmp_path / "q"),
                          "prd", "new", "--repo", NAME, "--commit", "0" * 40, "--message", "x"], capture_output=True, text=True, cwd=root, timeout=120)
    assert out.returncode != 0 and "moved since the card" in out.stdout + out.stderr, out.stdout + out.stderr
