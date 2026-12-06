"""SPEC_PROJECT_RESEARCH_PR3 Rev 1: the job `project_research` (router/project_research.py) and `argus pread`. The model is a fake; the money goes
through the real ledgers; the project is a real git repository."""
import contextlib
import io
import json
import os
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import test_drafter as td  # noqa: E402
import test_project_reader as tp  # noqa: E402

from codetask import project_reader as pr  # noqa: E402
from codetask import snapshot_plan as sp  # noqa: E402
from harness import redact  # noqa: E402
from models import gateway  # noqa: E402
from models.fake import StrictScriptedChatModel  # noqa: E402
from models.registry import ConfigError, ModelRef  # noqa: E402
from router import job as rj  # noqa: E402
from router import project_research as ppr  # noqa: E402
from runner import load_config  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
Q = "Bagaimana total harga dihitung di toko ini?"
READ = tp.read()
GOOD = tp.report()


def make_repo(tmp_path, extra=None):
    repo = tmp_path / "demo"
    (repo / "src").mkdir(parents=True)
    (repo / "src" / "shop.py").write_text(tp.BODY)
    (repo / "README.md").write_text("# demo\n")
    for name, data in (extra or {}).items():
        (repo / name).write_text(data)
    td.git(tmp_path, "init", "-q", "-b", "main", str(repo))
    td.git(repo, "add", "-A")
    td.git(repo, "commit", "-qm", "base")
    return repo


def cfg(repo, **over):
    c = load_config()
    c["roles"]["project_reader"]["model"] = "fake:scripted"
    c["project_research"]["repos"] = {"demo": {"path": str(repo)}}
    c["project_research"].update(over)
    return c


class Env:
    def __init__(self, tmp_path, script, *, confirm=True, extra=None, **over):
        self.repo, self.jobs = make_repo(tmp_path, extra), tmp_path / "jobs"
        self.model = StrictScriptedChatModel(script=list(script))
        self.cfg, self.confirms, self.said = cfg(self.repo, **over), [], []

        def yes(text):
            self.confirms.append(text)
            return confirm
        self.deps = rj.Deps(confirm=yes, get_key=lambda: "unused", isatty=lambda: True, models={"project_reader": self.model},
                            clock=lambda: "2026-12-02T12:00:00Z", echo=self.said.append)

    def new(self, question=Q, **kw):
        return ppr.new(repo="demo", question=question, cfg=self.cfg, deps=self.deps, jobs_dir=self.jobs, **kw)

    def jobs_made(self):
        return sorted(p.name for p in self.jobs.iterdir()) if self.jobs.exists() else []


def sha_of(repo):
    import subprocess
    return subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()


# ---- the config pins -----------------------------------------------------------------------------------------------

def test_the_config_block_the_role_and_the_tools_entry():
    c = load_config()
    s = c["project_research"]
    assert s["role"] == "project_reader" and s["max_usd"] == 0.30 and s["turn"]["cap_usd"] <= s["max_usd"]
    assert set(s["repos"]) == {"bulking-app", "ledger-cli", "argus-agent", "pos-kafe"} and s["repos"]["argus-agent"]["ref"] == "main" and s["repos"]["pos-kafe"]["ref"] == "main"
    role = c["roles"]["project_reader"]
    assert role["model"] == "openrouter:deepseek/deepseek-v4.1-flash-1017" and role["model"] != c["roles"]["issue_writer"]["model"] and "fallback_models" not in role          # SPEC_READER_DEFAULT_FLASH
    assert c["tools"]["project_reader"] == ["list_files", "search_files", "read_file"]
    assert role["model"] in c["prices"] and role["model"] in (c.get("gateway_models") or {})


def test_argus_is_read_only_here_by_name_and_by_path():
    c = load_config()
    assert "argus-agent" not in c["issue_writer"]["repos"]
    argus = Path(c["project_research"]["repos"]["argus-agent"]["path"]).expanduser().resolve()
    for name, r in c["issue_writer"]["repos"].items():
        p = Path(r["path"]).expanduser().resolve()
        assert p != argus and p != rj.ROOT.resolve(), name


def test_the_shared_projects_have_the_same_paths_in_both_blocks():
    c = load_config()
    for name in ("bulking-app", "ledger-cli"):
        a = Path(c["project_research"]["repos"][name]["path"]).expanduser()
        b = Path(c["issue_writer"]["repos"][name]["path"]).expanduser()
        assert a == b


def test_a_free_model_is_refused_for_the_role():
    c = load_config()
    free = next(m for m, v in c["gateway_models"].items() if v.get("free"))
    c["roles"]["project_reader"]["model"] = free
    with pytest.raises((ConfigError, rj.Refused, ValueError)):
        gateway.check_use(c, "project_reader", ModelRef.parse(free))


def test_a_free_or_unpriced_model_is_refused_by_new_before_anything_is_made(tmp_path):
    env = Env(tmp_path, [READ, GOOD])
    free = next(m for m, v in env.cfg["gateway_models"].items() if v.get("free"))
    for model in (free, "fake:unpriced-model"):
        env.cfg["roles"]["project_reader"]["model"] = model
        with pytest.raises(rj.Refused):
            env.new()
    assert env.jobs_made() == [] and env.model.calls == []


def test_pins_the_output_room_the_equal_caps_and_the_provider_line():
    c = load_config()
    assert c["roles"]["project_reader"]["max_output_tokens"] == 16384
    assert c["project_research"]["turn"]["cap_usd"] == c["project_research"]["max_usd"] == 0.30
    assert ppr._provider(c, "openrouter:anthropic/claude-haiku-5.5") == "OpenRouter -> Anthropic"
    assert ppr._provider(c, "openrouter:deepseek/deepseek-v4.1-flash-1017") == "OpenRouter -> Morph/fp8, Deepinfra/fp8"
    assert ppr._provider(c, "fake:scripted") == "fake"


def test_turn_cap_over_the_job_cap_is_refused(tmp_path):
    env = Env(tmp_path, [READ, GOOD])
    env.cfg["project_research"]["turn"]["cap_usd"] = 0.5
    with pytest.raises(rj.Refused, match="at most max_usd"):
        env.new()
    assert env.jobs_made() == []


# ---- refusals create nothing -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("question, why", [("x" * 19 + "   ", "fewer than 20"), ("y" * 2001, "more than 2000"),
                                           ("Apa isi " + "sk-ant-api03-" + "Q" * 30 + " di toko ini", "holds a key")])
def test_a_bad_question_is_refused_before_anything_is_made(tmp_path, question, why):
    env = Env(tmp_path, [READ, GOOD])
    with pytest.raises(rj.Refused, match=why):
        env.new(question)
    assert env.jobs_made() == [] and env.confirms == []


def test_an_unregistered_project_is_refused(tmp_path):
    env = Env(tmp_path, [READ, GOOD])
    with pytest.raises(rj.Refused, match="not one the reader may read"):
        ppr.new(repo="/etc", question=Q, cfg=env.cfg, deps=env.deps, jobs_dir=env.jobs)
    assert env.jobs_made() == []


@pytest.mark.parametrize("commit", ["HEAD", "abc123def456", "A" * 40, "g" * 40])
def test_a_commit_must_be_a_full_lowercase_sha(tmp_path, commit):
    env = Env(tmp_path, [READ, GOOD])
    with pytest.raises(rj.Refused, match="full sha"):
        env.new(commit=commit)
    assert env.jobs_made() == []


def test_a_commit_that_is_not_the_ref_any_more_is_refused(tmp_path):
    env = Env(tmp_path, [READ, GOOD])
    with pytest.raises(rj.Refused, match="moved since the card"):
        env.new(commit="0" * 40)
    assert env.jobs_made() == [] and env.confirms == []


def test_the_commit_of_the_card_is_accepted(tmp_path):
    env = Env(tmp_path, [READ, GOOD])
    assert env.new(commit=sha_of(env.repo)).data["state"] == ppr.REPORT_READY


def test_a_symlink_in_the_project_is_refused_with_its_reason(tmp_path):
    repo = make_repo(tmp_path)
    os.symlink("README.md", repo / "link")
    td.git(repo, "add", "-A")
    td.git(repo, "commit", "-qm", "link")
    env = Env.__new__(Env)
    env.cfg, env.jobs, env.confirms = cfg(repo), tmp_path / "jobs", []
    env.deps = rj.Deps(confirm=lambda t: True, get_key=lambda: "u", isatty=lambda: True, models={"project_reader": StrictScriptedChatModel(script=[])})
    with pytest.raises(rj.Refused, match="not regular files"):
        ppr.new(repo="demo", question=Q, cfg=env.cfg, deps=env.deps, jobs_dir=env.jobs)
    assert not env.jobs.exists() or not list(env.jobs.iterdir())


# ---- the confirmation and what happens before it ---------------------------------------------------------------------

def test_the_screen_names_project_ref_commit_counts_model_cap_and_provider(tmp_path):
    env = Env(tmp_path, [READ, GOOD], extra={".env": "A=1\n", "k.pem": "x"})
    env.new()
    screen = env.confirms[0]
    sha = sha_of(env.repo)
    assert "project demo (HEAD = main)" in screen and sha[:12] in screen and "2 left out" in screen and "2 by name" in screen
    assert "fake:scripted" in screen and "run cap $0.30" in screen and "job cap $0.30" in screen
    assert "go to fake" in screen and "nothing else leaves the machine" in screen


def test_nothing_is_copied_or_started_before_the_yes_and_a_no_leaves_an_abandoned_job(tmp_path):
    env = Env(tmp_path, [READ, GOOD], confirm=False)
    seen = {}
    real = env.deps.confirm

    def look(text):
        job_dir = next(env.jobs.iterdir())
        seen["state"] = json.loads((job_dir / "job.json").read_text())["state"]
        seen["runs"] = sorted(os.listdir(job_dir / "runs")) if (job_dir / "runs").exists() else []
        return real(text)
    env.deps.confirm = look
    with pytest.raises(rj.Refused, match="not confirmed"):
        env.new()
    (name,) = env.jobs_made()
    job = rj.open_job(name, env.jobs)
    assert seen == {"state": "NEW", "runs": []} and job.data["state"] == ppr.ABANDONED and not (job.dir / "runs").exists()
    assert env.model.calls == []


# ---- the run -----------------------------------------------------------------------------------------------------------

def test_a_cited_report_makes_a_finished_job_with_the_report_and_no_copy(tmp_path):
    env = Env(tmp_path, [READ, GOOD])
    job = env.new()
    d = job.data
    assert d["state"] == ppr.REPORT_READY and d["kind"] == "project_research" and d["stages"]["r1"]["status"] == pr.REPORTED
    assert d["inputs"]["commit"] == sha_of(env.repo) and d["inputs"]["ref"] == "HEAD" and d["snapshot"]["counts"]["kept"] == 2
    md = (job.dir / "REPORT.md").read_text()
    assert md.splitlines()[0].startswith("Read from demo (HEAD) at commit " + sha_of(env.repo)[:12])
    assert "A model's reading, not a proof." in md.splitlines()[0] and "return sum(i.price for i in items)" in md
    doc = json.loads((job.dir / "report.json").read_text())
    assert doc["answer"] and doc["findings"][0]["file"] == "src/shop.py" and doc["files_read"] == 1 and doc["snapshot"]["counts"]["kept"] == 2
    run = job.runs / f"{job.id}-r1"
    assert not (run / "source").exists() and not (run / "source.part").exists() and (run / "result.json").exists()
    assert ppr.report_text(job) == md
    text = rj.status(job.id, jobs_dir=env.jobs, cfg=env.cfg)
    assert "REPORT_READY (project_research)" in text and "the model's text:" in text and f"argus pread report {job.id}" in text
    assert "r1 project_read" in text and "spent $" in text


def test_the_ledger_pays_the_stage_and_the_cap_binds(tmp_path):
    env = Env(tmp_path, [READ, GOOD])
    job = env.new()
    assert rj.spent_nano(job) > 0 and rj.spent_nano(job) <= rj.to_nano(job.data["max_usd"])
    assert [e["what"] for e in job.data["log"] if e["what"] in ("created", "limits_shown", "confirmed", "stage_started")] == \
        ["created", "limits_shown", "confirmed", "stage_started"]


def test_a_report_nothing_passes_is_a_failed_job_without_a_copy(tmp_path):
    bad = tp.finding(quote="not in the file at all")
    env = Env(tmp_path, [READ, tp.report([bad], id="a"), tp.report([bad], id="b"), tp.report([bad], id="c"), tp.report([bad], id="d")])
    job = env.new()
    assert job.data["state"] == ppr.FAILED and job.data["stages"]["r1"]["status"] == pr.FAILED
    assert not (job.runs / f"{job.id}-r1" / "source").exists() and not (job.dir / "REPORT.md").exists()
    assert "why: no finding passed" in rj.status(job.id, jobs_dir=env.jobs, cfg=env.cfg)


def test_a_run_with_no_money_is_failed_budget_and_a_job_cap_that_cannot_fund_it_is_blocked(tmp_path):
    env = Env(tmp_path, [READ, GOOD])
    env.cfg["project_research"]["turn"]["cap_usd"] = 0.30
    env.cfg["project_research"]["max_usd"] = 0.30
    import router.job as J
    orig = J.left_usd
    J.left_usd = lambda job: 0.05
    try:
        job = env.new()
    finally:
        J.left_usd = orig
    assert job.data["state"] == ppr.BLOCKED and "budget" in rj.status(job.id, jobs_dir=env.jobs)
    assert env.model.calls == [] and not (job.runs).exists()


def test_a_withheld_file_never_reaches_the_model(tmp_path):
    env = Env(tmp_path, [tp.read("README.md"), tp.read(".env", id="r2"), tp.read("cfg.py", id="r3"), GOOD],
              extra={".env": "TOKEN=hunter2\n", "cfg.py": "k = 'sk-ant-api03-" + "Z" * 30 + "'\n"})
    job = env.new()
    told = "\n".join(tp.text(m) for c in env.model.calls for m in c["messages"])
    assert "hunter2" not in told and "sk-ant-api03" not in told
    assert job.data["snapshot"]["counts"]["withheld_name"] == 1 and job.data["snapshot"]["counts"]["withheld_content"] == 1
    assert ".env" in job.data["snapshot"]["withheld_name"]


def test_the_copy_that_changed_after_the_confirmation_abandons_the_job(tmp_path, monkeypatch):
    env = Env(tmp_path, [READ, GOOD])
    real = rj.live
    from contextlib import contextmanager

    @contextmanager
    def live_with_a_new_key(*a, **k):
        with real(*a, **k) as v:
            redact.register("README-value-the-key-holds")        # a registered value now sits in a project file
            yield v
    (env.repo / "README.md").write_text("# demo\nREADME-value-the-key-holds\n")
    td.git(env.repo, "commit", "-qam", "readme")
    monkeypatch.setattr(redact, "_secrets", set())
    monkeypatch.setattr(redact, "_ordered", ())
    monkeypatch.setattr(rj, "live", live_with_a_new_key)
    with pytest.raises(rj.Refused, match="copy changed after the confirmation"):
        env.new()
    (name,) = env.jobs_made()
    job = rj.open_job(name, env.jobs)
    assert job.data["state"] == ppr.ABANDONED and env.model.calls == [] and not (job.runs / f"{name}-r1" / "source").exists()


def test_a_copy_that_cannot_be_made_is_a_blocked_job(tmp_path, monkeypatch):
    env = Env(tmp_path, [READ, GOOD])

    def boom(*a, **k):
        raise OSError("disk full")
    monkeypatch.setattr(sp, "make_source", boom)
    job = env.new()
    assert job.data["state"] == ppr.BLOCKED and "cannot be copied" in rj.status(job.id, jobs_dir=env.jobs) and env.model.calls == []
    assert job.data["stages"]["r1"]["usd"] == 0.0 and job.data["stages"]["r1"]["status"] == pr.BLOCKED


# ---- resume, abandon, the table ------------------------------------------------------------------------------------

def test_a_crash_before_the_first_checkpoint_resumes_from_scratch(tmp_path, monkeypatch):
    env = Env(tmp_path, [READ, GOOD])
    real = pr.run_reader

    def cut(**k):
        raise KeyboardInterrupt
    monkeypatch.setattr(pr, "run_reader", cut)
    with pytest.raises(KeyboardInterrupt):
        env.new()
    (name,) = env.jobs_made()
    job = rj.open_job(name, env.jobs)
    assert job.data["state"] == ppr.READING and "argus resume" in rj.status(name, jobs_dir=env.jobs)
    monkeypatch.setattr(pr, "run_reader", real)
    job, _ = rj.resume(name, cfg=env.cfg, deps=env.deps, sandbox_cfg={}, jobs_dir=env.jobs)
    assert job.data["state"] == ppr.REPORT_READY and not (job.runs / f"{name}-r1" / "source").exists()


def test_a_run_that_ended_before_the_move_is_finished_by_resume_without_the_model_or_the_copy(tmp_path, monkeypatch):
    env = Env(tmp_path, [READ, GOOD])
    real = ppr._write_report
    calls = {"n": 0}

    def once(job, r):
        calls["n"] += 1
        if calls["n"] == 1:
            raise KeyboardInterrupt
        return real(job, r)
    monkeypatch.setattr(ppr, "_write_report", once)
    with pytest.raises(KeyboardInterrupt):
        env.new()
    (name,) = env.jobs_made()
    asked = len(env.model.calls)
    import shutil
    shutil.rmtree(env.jobs / name / "runs" / f"{name}-r1" / "source")                # the copy is gone and the run is finished: nothing is rebuilt
    monkeypatch.setattr(sp, "plan_snapshot", lambda *a, **k: (_ for _ in ()).throw(AssertionError("planned again")))
    monkeypatch.setattr(sp, "make_source", lambda *a, **k: (_ for _ in ()).throw(AssertionError("copied again")))
    job, _ = rj.resume(name, cfg=env.cfg, deps=env.deps, sandbox_cfg={}, jobs_dir=env.jobs)
    assert job.data["state"] == ppr.REPORT_READY and len(env.model.calls) == asked


def test_resume_refuses_when_the_copy_must_be_rebuilt_and_is_not_the_confirmed_one(tmp_path, monkeypatch):
    env = Env(tmp_path, [READ, GOOD])
    monkeypatch.setattr(pr, "run_reader", lambda **k: (_ for _ in ()).throw(KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        env.new()
    (name,) = env.jobs_made()
    jf = env.jobs / name / "job.json"
    data = json.loads(jf.read_text())
    data["snapshot"]["snapshot_sha256"] = "0" * 64
    jf.write_text(json.dumps(data))
    import shutil
    shutil.rmtree(env.jobs / name / "runs" / f"{name}-r1" / "source")           # the copy must be rebuilt now, so the plan is compared
    with pytest.raises(rj.Refused, match="argus abandon"):
        rj.resume(name, cfg=env.cfg, deps=env.deps, sandbox_cfg={}, jobs_dir=env.jobs)


def test_resume_of_a_terminal_job_is_refused(tmp_path):
    env = Env(tmp_path, [READ, GOOD])
    job = env.new()
    with pytest.raises(rj.Refused, match="nothing to resume"):
        rj.resume(job.id, cfg=env.cfg, deps=env.deps, sandbox_cfg={}, jobs_dir=env.jobs)


def test_abandon_removes_a_leftover_copy_and_works_from_every_state(tmp_path, monkeypatch):
    env = Env(tmp_path, [READ, GOOD])
    monkeypatch.setattr(pr, "run_reader", lambda **k: (_ for _ in ()).throw(KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        env.new()
    (name,) = env.jobs_made()
    run = env.jobs / name / "runs" / f"{name}-r1"
    assert (run / "source").is_dir()
    (run / "source.part").mkdir()
    job = rj.abandon(name, "not wanted", deps=env.deps, jobs_dir=env.jobs)
    assert job.data["state"] == ppr.ABANDONED and not (run / "source").exists() and not (run / "source.part").exists()
    monkeypatch.undo()
    env2 = Env(tmp_path / "e2", [READ, GOOD])
    done = env2.new()
    assert rj.abandon(done.id, "not wanted", deps=env2.deps, jobs_dir=env2.jobs).data["state"] == ppr.ABANDONED


def test_the_legal_moves_and_the_other_kinds_are_unchanged():
    assert (ppr.READING, ppr.REPORT_READY) in ppr.LEGAL and (ppr.NEW, ppr.READING) in ppr.LEGAL
    assert (ppr.READING, ppr.NEW) not in ppr.LEGAL and (ppr.REPORT_READY, ppr.READING) not in ppr.LEGAL
    assert all(s != ppr.READING for pair in rj.LEGAL for s in pair)
    assert ppr.REPORT_READY == "REPORT_READY"


# ---- the report command ---------------------------------------------------------------------------------------------------

def test_report_text_refuses_the_wrong_kind_state_and_a_tampered_file(tmp_path):
    env = Env(tmp_path, [READ, GOOD])
    job = env.new()
    (job.dir / "REPORT.md").write_text("changed\n")
    with pytest.raises(rj.Refused, match="sha differs"):
        ppr.report_text(job)
    job.data["state"] = ppr.READING
    with pytest.raises(rj.Refused, match="only a finished job"):
        ppr.report_text(job)
    job.data["kind"] = "issue"
    with pytest.raises(rj.Refused, match="not a project research job"):
        ppr.report_text(job)


def _main(argv, deps, tmp_path, cfg_dict):
    import argus as A
    deps = rj.Deps(confirm=deps.confirm, get_key=deps.get_key, isatty=deps.isatty, models=deps.models, clock=deps.clock, echo=deps.echo)   # main() sets assume_yes on what it is given
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(cfg_dict))
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = A.main(["--config", str(path), "--jobs-dir", str(tmp_path / "jobs"), *argv], deps=deps)
    return code, out.getvalue(), err.getvalue()


def test_the_command_line_asks_then_prints_the_report_without_control_characters(tmp_path):
    esc = "\x1b[31mred text from a project file\x1b[0m"
    env = Env(tmp_path, [tp.read("notes.txt"), tp.report([tp.finding(file="notes.txt", start_line=1, end_line=1, quote="red text from a project file")], answer="Catatan ada di notes.")],
              extra={"notes.txt": esc + "\n"})
    # the model cites the plain text; the escape sequence is in the file, so it can reach the report through a quote that includes it
    env.model = StrictScriptedChatModel(script=[tp.read("notes.txt"), tp.report([tp.finding(file="notes.txt", start_line=1, end_line=1, quote=esc)], answer="Catatan ada di notes.")])
    env.deps.models = {"project_reader": env.model}
    code, out, err = _main(["pread", "new", "--repo", "demo", "--question", Q], env.deps, tmp_path, env.cfg)
    assert code == 0 and "REPORT_READY (project_research)" in out, (out, err)
    (name,) = env.jobs_made()
    assert "\x1b" not in (env.jobs / name / "REPORT.md").read_text()            # the fence already drops control characters from a quote...
    code, out, err = _main(["pread", "report", name], env.deps, tmp_path, env.cfg)
    assert code == 0 and "\x1b" not in out and "red text from a project file" in out and "A model's reading, not a proof." in out   # ...and `pread report` cleans what it prints on top of that


def test_the_command_line_refuses_yes_without_a_key_file_and_a_non_ready_report(tmp_path):
    env = Env(tmp_path, [READ, GOOD])
    code, out, err = _main(["pread", "new", "--repo", "demo", "--question", Q, "--yes"], env.deps, tmp_path, env.cfg)
    assert code == 2 and "--yes needs --key-file" in err and env.jobs_made() == [] and env.confirms == []     # refused before any job is made
    job = env.new()
    j = rj.open_job(job.id, env.jobs)
    j.data["state"] = ppr.READING
    j.save()
    code, out, err = _main(["pread", "report", job.id], env.deps, tmp_path, env.cfg)
    assert code == 2 and "only a finished job" in err


def test_a_question_file_that_is_not_utf8_is_a_sentence_not_a_traceback(tmp_path):
    env = Env(tmp_path, [READ, GOOD])
    bad = tmp_path / "q.txt"
    bad.write_bytes(b"\xff\xfe not utf-8 " * 5)
    code, out, err = _main(["pread", "new", "--repo", "demo", "--question-file", str(bad)], env.deps, tmp_path, env.cfg)
    assert code == 2 and "not UTF-8" in err and env.jobs_made() == []


def test_argus_resume_exits_zero_for_a_resumed_report(tmp_path, monkeypatch):
    env = Env(tmp_path, [READ, GOOD])
    monkeypatch.setattr(pr, "run_reader", lambda **k: (_ for _ in ()).throw(KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        env.new()
    (name,) = env.jobs_made()
    monkeypatch.undo()
    code, out, err = _main(["resume", name], env.deps, tmp_path, env.cfg)
    assert code == 0, (out, err)


# ---- review of PR 3 ------------------------------------------------------------------------------------------------------

def test_a_key_file_whose_value_is_in_a_project_file_withholds_that_file_before_the_plan(tmp_path, monkeypatch):
    monkeypatch.setattr(redact, "_secrets", set())
    monkeypatch.setattr(redact, "_ordered", ())
    key = tmp_path / "k" / "key"
    key.parent.mkdir()
    key.write_text("zz-a-key-value-that-no-pattern-matches\n")
    key.chmod(0o600)
    env = Env(tmp_path, [READ, GOOD], extra={"README.md": "# demo\nthe key is zz-a-key-value-that-no-pattern-matches ok\n"})
    env.deps.key_file, env.deps.assume_yes = str(key), True
    monkeypatch.setattr(rj, "_needs_key", lambda cfg, roles, providers=(): [("fake", "FAKE_KEY_VAR", "key", "")])
    job = env.new()
    assert job.data["state"] == ppr.REPORT_READY and job.data["snapshot"]["counts"]["withheld_content"] == 1
    assert "1 by content" in "\n".join(env.said) or "1 by content" in job.data["log"][1]["screen"]


def test_the_key_pre_read_refuses_a_key_file_inside_the_project(tmp_path, monkeypatch):
    env = Env(tmp_path, [READ, GOOD])
    key = env.repo / "key"
    key.write_text("zz-a-key-value\n")
    key.chmod(0o600)
    env.deps.key_file, env.deps.assume_yes = str(key), True
    monkeypatch.setattr(rj, "_needs_key", lambda cfg, roles, providers=(): [("fake", "FAKE_KEY_VAR", "key", "")])
    with pytest.raises(rj.Refused, match="inside"):
        env.new()
    assert env.jobs_made() == []


def test_a_registered_value_in_the_question_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(redact, "_secrets", set())
    monkeypatch.setattr(redact, "_ordered", ())
    redact.register("zz-question-secret-value-9")
    env = Env(tmp_path, [READ, GOOD])
    with pytest.raises(rj.Refused, match="holds a key"):
        env.new("Apa arti zz-question-secret-value-9 di dalam toko ini?")


def test_the_ref_is_resolved_and_a_name_that_could_be_an_option_is_refused(tmp_path):
    env = Env(tmp_path, [READ, GOOD])
    import subprocess
    main_sha = sha_of(env.repo)
    for cmd in (["checkout", "-q", "-b", "other"],):
        subprocess.run(["git", "-C", str(env.repo), *cmd], check=True)
    (env.repo / "extra.txt").write_text("more\n")
    subprocess.run(["git", "-C", str(env.repo), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(env.repo), "-c", "user.name=t", "-c", "user.email=t@x", "commit", "-qm", "x"], check=True)
    assert sha_of(env.repo) != main_sha
    env.cfg["project_research"]["repos"]["demo"]["ref"] = "main"
    job = env.new()
    assert job.data["inputs"]["commit"] == main_sha and job.data["inputs"]["ref"] == "main" and "project demo (main)" in env.confirms[0]
    env.cfg["project_research"]["repos"]["demo"].pop("ref")
    env2 = Env(tmp_path / "e2", [READ, GOOD])
    subprocess.run(["git", "-C", str(env2.repo), "checkout", "-q", "-b", "argus/j1"], check=True)
    env2.new()
    assert "project demo (HEAD = argus/j1)" in env2.confirms[0]
    env.cfg["project_research"]["repos"]["demo"]["ref"] = "-x"
    with pytest.raises(rj.Refused, match="not a branch or commit name"):
        env.new()


def test_a_provider_refusal_is_a_blocked_job_without_a_copy(tmp_path):
    env = Env(tmp_path, [RuntimeError("provider down")] * 6)
    job = env.new()
    assert job.data["state"] == ppr.BLOCKED and job.data["stages"]["r1"]["status"] == pr.BLOCKED
    assert "the model provider failed" in rj.status(job.id, jobs_dir=env.jobs)
    assert not (job.runs / f"{job.id}-r1" / "source").exists() and not (job.dir / "REPORT.md").exists()


def test_a_cut_between_the_move_and_the_stage_record_resumes(tmp_path, monkeypatch):
    env = Env(tmp_path, [READ, GOOD])
    real = rj.Job.note

    def cut(self, deps, what, **d):
        if what == "stage_started":
            raise KeyboardInterrupt
        return real(self, deps, what, **d)
    monkeypatch.setattr(rj.Job, "note", cut)
    with pytest.raises(KeyboardInterrupt):
        env.new()
    monkeypatch.undo()
    (name,) = env.jobs_made()
    job = rj.open_job(name, env.jobs)
    assert job.data["state"] == ppr.READING and job.data["stages"] == {}
    assert "READING" in rj.status(name, jobs_dir=env.jobs)
    job, _ = rj.resume(name, cfg=env.cfg, deps=env.deps, sandbox_cfg={}, jobs_dir=env.jobs)
    assert job.data["state"] == ppr.REPORT_READY


def test_resume_with_the_copy_intact_does_not_replan_and_without_it_a_failed_copy_is_a_refusal(tmp_path, monkeypatch):
    env = Env(tmp_path, [READ, GOOD])
    monkeypatch.setattr(pr, "run_reader", lambda **k: (_ for _ in ()).throw(KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        env.new()
    (name,) = env.jobs_made()
    jf = env.jobs / name / "job.json"
    data = json.loads(jf.read_text())
    data["snapshot"]["snapshot_sha256"] = "0" * 64                  # the rules or a key changed since: irrelevant while the copy is intact
    jf.write_text(json.dumps(data))
    monkeypatch.undo()
    monkeypatch.setattr(sp, "plan_snapshot", lambda *a, **k: (_ for _ in ()).throw(AssertionError("planned again")))
    job, _ = rj.resume(name, cfg=env.cfg, deps=env.deps, sandbox_cfg={}, jobs_dir=env.jobs)
    assert job.data["state"] == ppr.REPORT_READY


def test_a_copy_that_cannot_be_made_again_at_resume_is_a_refusal(tmp_path, monkeypatch):
    env = Env(tmp_path, [READ, GOOD])
    monkeypatch.setattr(pr, "run_reader", lambda **k: (_ for _ in ()).throw(KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        env.new()
    (name,) = env.jobs_made()
    import shutil
    shutil.rmtree(env.jobs / name / "runs" / f"{name}-r1" / "source")
    monkeypatch.undo()
    monkeypatch.setattr(sp, "make_source", lambda *a, **k: (_ for _ in ()).throw(OSError("gone")))
    with pytest.raises(rj.Refused, match="cannot be made again"):
        rj.resume(name, cfg=env.cfg, deps=env.deps, sandbox_cfg={}, jobs_dir=env.jobs)
    assert rj.open_job(name, env.jobs).data["state"] == ppr.READING


def test_status_before_and_during_a_run_and_publication_in_every_state(tmp_path):
    from router import stage_data as sd
    env = Env(tmp_path, [READ, GOOD])
    job = env.new()
    raw = json.loads((job.dir / "job.json").read_text())
    for state in (ppr.NEW, ppr.READING, ppr.REPORT_READY, ppr.FAILED, ppr.BLOCKED, ppr.ABANDONED):
        raw["state"] = state
        sd.project_job(raw, job.id)                                  # every log `what` and the stage are publishable: nothing raises Excluded
        job.data["state"] = state
        job.data["stages"] = {} if state in (ppr.NEW, ppr.READING) else job.data["stages"]
        job.save()
        assert f"{state} (project_research)" in rj.status(job.id, jobs_dir=env.jobs)


def test_the_report_files_are_scrubbed_of_a_registered_value(tmp_path, monkeypatch):
    monkeypatch.setattr(redact, "_secrets", set())
    monkeypatch.setattr(redact, "_ordered", ())
    env = Env(tmp_path, [READ, tp.report(answer="Kuncinya zz-answer-secret-value-42 dan total dijumlahkan.")])
    redact.register("zz-answer-secret-value-42")
    job = env.new()
    assert job.data["state"] == ppr.REPORT_READY
    for name in ("REPORT.md", "report.json"):
        assert "zz-answer-secret-value-42" not in (job.dir / name).read_text()


def test_the_status_line_shows_at_most_300_characters_of_the_answer(tmp_path):
    env = Env(tmp_path, [READ, tp.report(answer=("kata " * 200).strip())])
    job = env.new()
    line = next(l for l in rj.status(job.id, jobs_dir=env.jobs).splitlines() if l.startswith("the model's text:"))
    assert len(line) <= len("the model's text: ") + 300


def test_a_key_in_the_question_that_only_the_key_file_knows_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(redact, "_secrets", set())
    monkeypatch.setattr(redact, "_ordered", ())
    key = tmp_path / "k" / "key"
    key.parent.mkdir()
    key.write_text("zz-a-key-in-the-question-12345\n")
    key.chmod(0o600)
    env = Env(tmp_path, [READ, GOOD])
    env.deps.key_file, env.deps.assume_yes = str(key), True
    monkeypatch.setattr(rj, "_needs_key", lambda cfg, roles, providers=(): [("fake", "FAKE_KEY_VAR", "key", "")])
    with pytest.raises(rj.Refused, match="holds a key"):
        env.new("Apa arti zz-a-key-in-the-question-12345 di toko ini?")
    assert env.jobs_made() == []


def test_the_report_command_cleans_what_the_fence_keeps(tmp_path):
    c1 = "\u009b31mred csi from a project file"               # a C1 control: the fence keeps it (it is above 31), the terminal would obey it
    env = Env(tmp_path, [tp.read("notes.txt"), tp.report([tp.finding(file="notes.txt", start_line=1, end_line=1, quote=c1)], answer="Catatan ada di notes.")],
              extra={"notes.txt": c1 + "\n"})
    code, out, err = _main(["pread", "new", "--repo", "demo", "--question", Q], env.deps, tmp_path, env.cfg)
    assert code == 0, (out, err)
    (name,) = env.jobs_made()
    assert "\u009b" in (env.jobs / name / "REPORT.md").read_text()
    code, out, err = _main(["pread", "report", name], env.deps, tmp_path, env.cfg)
    assert code == 0 and "\u009b" not in out and "red csi from a project file" in out


# ---- SPEC_PROJECT_RESEARCH_ALL_REPOS: the reader may read every repository the PRD and issue forms offer -------------------------------------

def test_the_reader_may_read_every_issue_writer_repository_with_ref_head_and_its_own_projects_keep_their_ref():
    cfg = {"issue_writer": {"repos": {"pos-kafe": {"path": "/x/pos-kafe", "environment": "e"}, "bulking-app": {"path": "/x/bulk"}}},
           "project_research": {"repos": {"bulking-app": {"path": "/y/bulk", "ref": "main"}, "argus-agent": {"path": "/y/argus", "ref": "main"}}}}
    assert ppr.repos(cfg) == {"pos-kafe": {"path": "/x/pos-kafe"}, "bulking-app": {"path": "/y/bulk", "ref": "main"}, "argus-agent": {"path": "/y/argus", "ref": "main"}}
    assert ppr.repo_of(cfg, "pos-kafe") == ("/x/pos-kafe", "HEAD")
    assert ppr.repo_of(cfg, "bulking-app") == ("/y/bulk", "main")                                   # the reader's own entry wins over the issue writer's
    assert ppr.repo_of(cfg, "argus-agent") == ("/y/argus", "main")
    with pytest.raises(rj.Refused, match="not one the reader may read"):
        ppr.repo_of(cfg, "nope")


def test_a_malformed_issue_writer_entry_is_left_out_and_a_missing_section_leaves_the_readers_own():
    cfg = {"issue_writer": {"repos": {"a": {"path": 5}, "b": "x", "c": {}, "ok": {"path": "/p"}}}, "project_research": {"repos": {}}}
    assert ppr.repos(cfg) == {"ok": {"path": "/p"}}
    assert ppr.repos({"issue_writer": {"repos": {5: {"path": "/p5"}, "k": {"path": "/pk"}}}, "project_research": {"repos": {}}}) == {"k": {"path": "/pk"}}      # a name that is not text is left out
    assert ppr.repos({"project_research": {"repos": {"only": {"path": "/q"}}}}) == {"only": {"path": "/q"}}
    assert ppr.repos({"issue_writer": {"repos": None}, "project_research": {"repos": {"only": {"path": "/q"}}}}) == {"only": {"path": "/q"}}
    assert ppr.repos({"issue_writer": {"repos": ["not", "a", "map"]}, "project_research": {"repos": {"only": {"path": "/q"}}}}) == {"only": {"path": "/q"}}


def test_a_ref_of_an_issue_writer_repository_is_never_taken_from_it():
    cfg = {"issue_writer": {"repos": {"r": {"path": "/p", "ref": "--upload-pack=x"}}}, "project_research": {"repos": {}}}
    assert ppr.repo_of(cfg, "r") == ("/p", "HEAD")


def test_a_name_in_both_lists_keeps_the_readers_own_entry_and_a_repository_only_in_the_prd_form_is_read_at_head_not_main():
    cfg = {"issue_writer": {"repos": {"same": {"path": "/a", "ref": "dev"}}}, "project_research": {"repos": {"same": {"path": "/a", "ref": "main"}}}}
    assert ppr.repo_of(cfg, "same") == ("/a", "main")
    cfg["project_research"]["repos"] = {}
    assert ppr.repo_of(cfg, "same") == ("/a", "HEAD")


# ---- SPEC_READER_DEFAULT_FLASH: DeepSeek V4.1 Flash is the default reader, with room to read -----------------------------------------------------------

def test_the_real_config_gives_the_reader_room_and_a_budget_that_binds_in_dollars_not_tokens():
    c = load_config()
    t = c["project_research"]["turn"]
    assert t["max_input_tokens"] == 90000 and t["attempt_tokens"] == 2000000 and t["max_steps"] == 20 and t["cap_usd"] == 0.30
    assert ppr._preflight(c) == 0.30                                              # the real config passes the same checks the chat and the CLI run before a reading


def test_the_reader_is_priced_gateway_pinned_and_denied_to_data_collection():
    from models import gateway as gw
    from models.registry import ModelRef
    c = load_config()
    ref = ModelRef.parse(c["roles"]["project_reader"]["model"])
    assert c["roles"]["project_reader"]["model"] in c["prices"]
    e = gw.entry(c, ref)
    assert e["upstream"] == ["morph/fp8", "deepinfra/fp8"] and e["free"] is False
    prm = gw.request_params(c, ref, {})
    assert prm["extra_body"]["provider"]["data_collection"] == "deny"


def test_haiku_at_the_wide_limit_is_refused_in_preflight_so_a_half_rollback_stops_every_reading():
    c = load_config()
    c["roles"]["project_reader"]["model"] = "openrouter:anthropic/claude-haiku-5.5"
    with pytest.raises(rj.Refused, match="100,000"):
        ppr._preflight(c)
    c["project_research"]["turn"]["max_input_tokens"] = 40000                     # the two lines of a rollback together
    assert ppr._preflight(c) == 0.30
