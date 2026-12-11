"""SPEC_ISSUE_WRITER PR 1: the issue job (router/issue.py) and the writer's turn (codetask/issue_writer.py). The model is
a fake; the money goes through the real LLMCaller ledgers; the repository is a real git repository."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_drafter as td  # noqa: E402

from codetask import issue_writer as iw  # noqa: E402
from harness.llm import reconcile_ledger  # noqa: E402
from models.fake import StrictScriptedChatModel  # noqa: E402
from router import issue as ri  # noqa: E402
from router import job as rj  # noqa: E402
from router import stage_data as sd  # noqa: E402
from runner import load_config  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ENV = "pwa_node22"
FIRST = "Kartu job tambahin tanggal dibuat dong"
ISSUE = "\n".join(["The list page: the date under each job id", "", "Each job card shows the date it was made.",
                   "1. `9 Nov, 09:35 WIB` for `2026-11-09T02:35:12Z`.", "",
                   "Nothing else changes: the list page otherwise.", "",
                   "Tests: the date of each example.", f"Environment: {ENV}"])
REPLY = "Di kartu job akan muncul tanggal dibuat, misalnya 9 Nov, 09:35 WIB."


TOUCH = "export const"          # in the code of both repositories below, in no test: no clash_check is needed


def submit_args(issue=ISSUE, reply=REPLY, clashes=(), questions=(), touches=(TOUCH,)):
    return {"reply": reply, "issue": issue, "clashes": list(clashes), "questions": list(questions),
            "touches": list(touches)}


def call(name, args, id):
    return td.call(name, args, id)


def text(m):
    """A message's text, whether its content is a string or blocks (prompt caching marks the last one)."""
    c = m.content
    return c if isinstance(c, str) else "".join(b.get("text", "") for b in c if isinstance(b, dict))


def tool_answers(call_record):
    return [text(m) for m in call_record["messages"] if type(m).__name__ == "ToolMessage"]


READ = call("ReadFile", {"path": "src/list.test.js"}, "r")
SUBMIT = call("SubmitIssue", submit_args(clashes=[{"file": "src/list.test.js", "line": 2, "why": "reads the cell"}],
                                         questions=["Pakai jam juga?"]), "s")
# the issue SUBMIT stores: the harness adds its clash (amendment 3)
STORED = iw.with_clashes(ISSUE, [{"file": "src/list.test.js", "line": 2, "why": "reads the cell"}]) + "\n"


def make_repo(tmp_path):
    repo = tmp_path / "demo"
    (repo / "src").mkdir(parents=True)
    (repo / "src" / "list.js").write_text("export const ID = 'id'\n")
    (repo / "src" / "list.test.js").write_text("test('id', () => {\n  expect(cell).toBe('id')\n})\n")
    td.git(tmp_path, "init", "-q", str(repo))
    td.git(repo, "add", "-A")
    td.git(repo, "commit", "-qm", "base")
    return repo


def role_of(c):
    """The role the ISSUE writer uses (`issue_writer.role`: issue_writer_flash since 2026-12-06): every fixture fakes THIS role, never the literal name (the PRD writer keeps `issue_writer`)."""
    return c["issue_writer"]["role"]


def cfg(repo, **turn):
    c = load_config()
    c["roles"][role_of(c)]["model"] = "fake:scripted"
    assert c["roles"][role_of(c)]["model"].startswith("fake:") and role_of(c) in c["tools"]      # the guard: the fake sits on the role the writer resolves
    c["issue_writer"]["repos"] = {"demo": {"path": str(repo), "environment": ENV}}
    c["issue_writer"]["turn"].update(turn)
    return c


class Env:
    def __init__(self, tmp_path, script, *, confirm=True, **turn):
        self.repo, self.jobs = make_repo(tmp_path), tmp_path / "jobs"
        self.model = StrictScriptedChatModel(script=list(script))
        self.cfg, self.confirms, self.said = cfg(self.repo, **turn), [], []

        def yes(text):
            self.confirms.append(text)
            return confirm
        self.deps = rj.Deps(confirm=yes, get_key=lambda: "unused", isatty=lambda: True,
                            models={role_of(self.cfg): self.model}, clock=lambda: "2026-11-09T12:00:00Z",
                            echo=self.said.append)

    def new(self, message=FIRST, **kw):
        return ri.new(repo="demo", message=message, cfg=self.cfg, deps=self.deps, jobs_dir=self.jobs, job_id="ji",
                      **kw)

    def reply(self, message="Pakai jam juga", **kw):
        return ri.reply("ji", message, cfg=self.cfg, deps=self.deps, jobs_dir=self.jobs, **kw)

    def job(self):
        return rj.open_job("ji", self.jobs)

    def prompts(self):
        return ["\n".join(text(m) for m in c["messages"] if type(m).__name__ == "HumanMessage")
                for c in self.model.calls]


# ---- the job ----------------------------------------------------------------------------------------------------

def test_a_first_message_becomes_an_issue_after_reading_the_frozen_repository(tmp_path):
    env = Env(tmp_path, [READ, SUBMIT])
    job = env.new()
    assert job.data["kind"] == "issue" and job.data["state"] == ri.AWAITING_HUMAN and len(env.confirms) == 1
    assert (job.dir / ri.ISSUE).read_text() == STORED
    human, writer = job.data["conversation"]
    assert (human["from"], human["text"]) == ("human", FIRST)
    assert (writer["from"], writer["text"], writer["stage"]) == ("writer", REPLY, "w1")
    assert writer["clashes"] == [{"file": "src/list.test.js", "line": 2, "why": "reads the cell"}]
    assert writer["questions"] == ["Pakai jam juga?"] and job.data["issue_sha256"] == writer["issue_sha256"]
    answers = tool_answers(env.model.calls[1])
    assert "expect(cell)" in answers[0]                       # the read tool saw the commit's file
    assert FIRST in env.prompts()[0] and "environment: pwa_node22" in env.prompts()[0]
    assert job.data["inputs"]["commit"] == subprocess.run(["git", "-C", str(env.repo), "rev-parse", "HEAD"],
                                                          capture_output=True, text=True).stdout.strip()
    text = rj.status("ji", jobs_dir=env.jobs)
    assert "AWAITING_HUMAN (issue)" in text and "clash: src/list.test.js:2" in text and "argus issue reply ji" in text


def test_the_turn_reads_the_frozen_commit_never_the_live_repository(tmp_path):
    env = Env(tmp_path, [SUBMIT, call("ReadFile", {"path": "src/list.js"}, "r2"),
                         call("ReadFile", {"path": "secret.txt"}, "r3"), call("SubmitIssue", submit_args(), "s2")])
    env.new()
    (env.repo / "src" / "list.js").write_text("export const ID = 'changed'\n")
    td.git(env.repo, "commit", "-qam", "later")
    (env.repo / "secret.txt").write_text("untracked\n")
    env.reply()
    answers = tool_answers(env.model.calls[-1])
    assert "'id'" in answers[-2] and "changed" not in answers[-2]
    assert "No such file" in answers[-1]


def test_a_reply_is_recorded_before_its_turn_and_the_turn_sees_the_last_issue(tmp_path, monkeypatch):
    env = Env(tmp_path, [SUBMIT, call("SubmitIssue", submit_args(reply="Sekarang dengan jam."), "s2")])
    env.new()
    real = iw.run_writer

    def stop(**kw):
        raise KeyboardInterrupt
    monkeypatch.setattr(iw, "run_writer", stop)
    with pytest.raises(KeyboardInterrupt):
        env.reply("Pakai jam juga")
    job = env.job()
    assert job.data["state"] == ri.WRITING and job.data["conversation"][-1]["text"] == "Pakai jam juga"
    monkeypatch.setattr(iw, "run_writer", real)
    job, _ = rj.resume("ji", cfg=env.cfg, deps=env.deps, jobs_dir=env.jobs)
    assert job.data["state"] == ri.AWAITING_HUMAN and [m["from"] for m in job.data["conversation"]] == \
        ["human", "writer", "human", "writer"]
    p = env.prompts()[-1]
    assert "Pakai jam juga" in p and ISSUE.splitlines()[0] in p.split("Your current issue")[1]
    assert sorted(job.data["stages"]) == ["w1", "w2"]


@pytest.mark.parametrize("state", [ri.WRITING, ri.BLOCKED, rj.ABANDONED, ri.NEW])
def test_a_reply_is_taken_only_when_the_writer_waits_or_failed(tmp_path, state):
    env = Env(tmp_path, [SUBMIT])
    job = env.new()
    job.data["state"] = state
    job.save()
    with pytest.raises(rj.Refused, match="a reply is taken when"):
        env.reply()
    assert len(env.job().data["conversation"]) == 2


def test_a_failed_turn_is_tried_again_by_the_next_reply(tmp_path):
    bad = call("SubmitIssue", submit_args(issue="no title rules"), "b")
    env = Env(tmp_path, [bad, bad, bad, SUBMIT], max_submits=3)
    job = env.new()
    assert job.data["state"] == ri.WRITE_FAILED and not (job.dir / ri.ISSUE).exists()
    job = env.reply("Coba lagi")
    assert job.data["state"] == ri.AWAITING_HUMAN and (job.dir / ri.ISSUE).exists()


def test_only_a_repository_of_the_config_is_read(tmp_path):
    env = Env(tmp_path, [SUBMIT])
    for name in ("other", str(env.repo), "../demo"):
        with pytest.raises(rj.Refused, match="is not one of issue_writer.repos"):
            ri.new(repo=name, message=FIRST, cfg=env.cfg, deps=env.deps, jobs_dir=env.jobs, job_id="ji")
    assert not env.jobs.exists() and env.model.calls == []


@pytest.mark.parametrize("message, why", [("", "empty"), ("   ", "empty"), ("x" * 4001, "more than 4000"),
                                          ("a\x07b", "control"), ("a b", "control"), ("a‮b", "control"),
                                          ("a\rb", "control")])
def test_a_bad_message_starts_nothing(tmp_path, message, why):
    env = Env(tmp_path, [SUBMIT])
    with pytest.raises(rj.Refused, match=why):
        env.new(message)
    assert not env.jobs.exists() and env.model.calls == []


def test_a_message_of_several_lines_and_tabs_is_taken(tmp_path):
    env = Env(tmp_path, [SUBMIT])
    text = "baris satu\nbaris dua\n\tkode dengan tab"
    assert env.new(text).data["conversation"][0]["text"] == text


def test_a_reply_longer_than_the_reply_limit_is_refused_and_not_recorded(tmp_path):
    env = Env(tmp_path, [SUBMIT])
    env.new()
    with pytest.raises(rj.Refused, match="more than 2000"):
        env.reply("x" * 2001)
    assert len(env.job().data["conversation"]) == 2 and env.job().data["state"] == ri.AWAITING_HUMAN


def test_not_confirmed_writes_nothing_and_spends_nothing(tmp_path):
    env = Env(tmp_path, [SUBMIT], confirm=False)
    with pytest.raises(rj.Refused, match="not confirmed"):
        env.new()
    assert env.job().data["state"] == rj.ABANDONED and env.model.calls == [] and env.job().data["stages"] == {}


# ---- money ------------------------------------------------------------------------------------------------------

def test_a_job_cap_that_cannot_fund_one_turn_starts_nothing(tmp_path):
    env = Env(tmp_path, [SUBMIT])
    env.cfg["issue_writer"]["max_usd"] = 0.05
    with pytest.raises(rj.Refused, match="does not fund one turn"):
        env.new()
    assert not env.jobs.exists()


def test_a_reply_is_refused_when_the_job_cap_left_cannot_fund_a_turn(tmp_path, monkeypatch):
    env = Env(tmp_path, [SUBMIT])
    env.new()
    monkeypatch.setattr(rj, "left_usd", lambda job: 0.05)
    with pytest.raises(rj.Refused, match="less than one turn"):
        env.reply()
    job = env.job()
    assert job.data["state"] == ri.AWAITING_HUMAN and len(job.data["conversation"]) == 2 and len(env.model.calls) == 1


def test_an_unpriced_model_is_refused_before_anything(tmp_path):
    env = Env(tmp_path, [SUBMIT])
    env.cfg["roles"][role_of(env.cfg)]["model"] = "deepseek:no-such-model"
    with pytest.raises(rj.Refused, match="issue writer"):
        env.new()
    assert not env.jobs.exists()


def test_the_turn_spends_through_its_ledger(tmp_path):
    env = Env(tmp_path, [READ, SUBMIT])
    job = env.new()
    st = job.data["stages"]["w1"]
    _, totals = reconcile_ledger([json.loads(x) for x in (job.runs / st["run_id"] / "events.jsonl").read_text()
                                  .splitlines()])
    assert totals["calls"] == 2 and st["usd"] == pytest.approx(totals["usd"]) and rj.spent_nano(job) > 0


# ---- the gate ---------------------------------------------------------------------------------------------------

@pytest.fixture
def source(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.test.js").write_text("x\n")
    (tmp_path / "src" / "a.js").write_text("export const x = 1\n")
    (tmp_path.parent / "outside.js").write_text("x\n")
    return tmp_path


def gate(source, **kw):
    return iw.issue_gate(submit_args(**kw), source=source, environment=ENV)


def test_tabs_and_a_tests_paragraph_with_its_condition_pass_and_the_stored_issue_fits_a_code_job(source):
    body = "\n".join(["Title", "\tcode with a tab", "Nothing else changes.", "Tests (with a fixed time): t"])
    issue = body + "\n" + "x" * (iw.MAX_ISSUE - 2 - len(body) - len(f"\nEnvironment: {ENV}")) + f"\nEnvironment: {ENV}"
    problems, r = gate(source, issue=issue)
    assert problems == [] and len(r["issue"]) <= iw.MAX_ISSUE


def test_a_good_issue_passes_the_gate(source):
    problems, r = gate(source, clashes=[{"file": "src/a.test.js", "line": 1, "why": "w"}], questions=["q?"])
    assert problems == [] and r["clashes"][0]["file"] == "src/a.test.js"
    assert r["issue"] == iw.with_clashes(ISSUE, r["clashes"]) + "\n"


# ---- amendment 3: an issue that clashes says so ------------------------------------------------------------------

CLASH_A = {"file": "src/a.test.js", "line": 4, "why": "reads the cell"}
CLAIM = ISSUE.replace("the list page otherwise.", "the list page otherwise. The existing tests keep passing unchanged.")


@pytest.mark.parametrize("claim", ["The existing tests keep passing unchanged.", "the old test keeps passing unchanged",
                                   "Existing tests KEEP PASSING UNCHANGED", "the tests continue to pass unchanged",
                                   "they still pass as before", "the suite keeps passing\nwithout any changes"])
def test_an_issue_with_clashes_cannot_say_the_old_tests_keep_passing(source, claim):
    issue = CLAIM.replace("The existing tests keep passing unchanged.", claim)
    problems, r = gate(source, issue=issue, clashes=[CLASH_A])
    assert r is None and any("cannot say the existing tests keep passing unchanged" in p for p in problems), problems


def test_the_claim_is_read_only_in_the_nothing_else_changes_paragraph(source):
    issue = ISSUE.replace("Each job card shows the date it was made.",
                          "Each job card shows the date it was made; the header keeps passing unchanged to the card.")
    problems, r = gate(source, issue=issue, clashes=[CLASH_A])
    assert problems == [] and r is not None


def test_the_claim_paragraph_ends_at_its_blank_line(source):
    issue = ISSUE.replace("Tests: the date of each example.",
                          "Tests: the date of each example; the old helper keeps passing unchanged values to the card.")
    problems, r = gate(source, issue=issue, clashes=[CLASH_A])
    assert problems == [] and r is not None


def test_the_harness_writes_the_clashes_into_the_issue_before_its_environment_line(source):
    (source / "src" / "b.test.js").write_text("y\n")
    clashes = [CLASH_A, {"file": "src/b.test.js", "line": 0, "why": "counts the cells"}]
    problems, r = gate(source, clashes=clashes)
    lines = r["issue"].rstrip("\n").split("\n")
    assert problems == [] and lines[-1] == f"Environment: {ENV}"
    assert lines[-4:-1] == [iw.CLASH_HEADING, "- src/a.test.js line 4: reads the cell", "- src/b.test.js: counts the cells"]
    assert lines[-5] == "" and r["issue"].startswith(ISSUE.rsplit("\n", 1)[0])


def test_the_issue_with_its_clash_list_must_fit_a_code_job(source):
    body = ISSUE.rsplit("\n", 1)[0]
    issue = body + "\n" + "x" * (iw.MAX_ISSUE - 2 - len(ISSUE)) + f"\nEnvironment: {ENV}"
    assert gate(source, issue=issue)[0] == []
    problems, r = gate(source, issue=issue, clashes=[CLASH_A])
    assert r is None and any("with the clash list the harness adds" in p for p in problems), problems


def test_without_clashes_the_issue_is_stored_as_written_and_may_say_the_old_tests_keep_passing(source):
    problems, r = gate(source, issue=CLAIM)
    assert problems == [] and r["issue"] == CLAIM + "\n"


def test_the_writer_is_told_to_name_the_tests_to_loosen():
    assert "never claim the old tests keep passing: the harness adds to the issue the list" in iw.SYSTEM
    assert iw.VERSIONS["SubmitIssue"] == "6"


@pytest.mark.parametrize("kw, why", [
    ({"issue": "\n".join(["x" * 121, "Tests: t", f"Environment: {ENV}"])}, "title"),
    ({"issue": "\n".join(["Title", "Nothing else changes.", f"Environment: {ENV}"])}, "starts with `Tests:`"),
    ({"issue": "\n".join(["Title", "Nothing else changes.", "Testsuite x is slow", f"Environment: {ENV}"])},
     "starts with `Tests:`"),
    ({"issue": "\n".join(["Title", "Tests: t", f"Environment: {ENV}"])}, "starts with `Nothing else changes:`"),
    ({"issue": "x" * iw.MAX_ISSUE}, "more than"),
    ({"issue": "\n".join(["Title", "Tests: t", "Environment: other"])}, f"exactly `Environment: {ENV}`"),
    ({"issue": "\n".join(["Title", "Tests: t", f"Environment: {ENV}", "after"])}, "last line"),
    ({"issue": "\n".join(["Title‮", "Tests: t", f"Environment: {ENV}"])}, "control or format"),
    ({"issue": "x" * (iw.MAX_ISSUE + 1)}, "more than"),
    ({"reply": ""}, "reply is empty"),
    ({"reply": "x" * (iw.REPLY_MAX + 1)}, "more than"),
    ({"clashes": [{"file": "src/none.test.js", "line": 1, "why": "w"}]}, "not a file of the repository"),
    ({"clashes": [{"file": "../outside.js", "line": 1, "why": "w"}]}, "not a file of the repository"),
    ({"clashes": [{"file": "/etc/passwd", "line": 1, "why": "w"}]}, "not a file of the repository"),
    ({"clashes": [{"file": "src", "line": 1, "why": "w"}]}, "not a file of the repository"),
    ({"clashes": [{"file": "src/a.test.js", "line": -1, "why": "w"}]}, "whole number"),
    ({"clashes": [{"file": "src/a.test.js", "line": True, "why": "w"}]}, "whole number"),
    ({"clashes": [{"file": "src/a.test.js", "line": 1, "why": "two\nlines"}]}, "one line"),
    ({"clashes": [{"file": "src/a.test.js", "line": 1, "why": "w"}] * 11}, "at most 10"),
    ({"questions": ["q"] * 6}, "at most 5"),
    ({"questions": ["two\nlines"]}, "one line"),
])
def test_the_gate_refuses_each_rule(source, kw, why):
    problems, r = gate(source, **kw)
    assert r is None and any(why in p for p in problems), problems


def test_a_rejected_submit_is_told_why_and_the_next_one_counts(tmp_path):
    bad = call("SubmitIssue", submit_args(issue="Title\nNothing else changes.\nTests: t\nEnvironment: other"), "b")
    env = Env(tmp_path, [bad, SUBMIT])
    job = env.new()
    assert job.data["state"] == ri.AWAITING_HUMAN
    told = tool_answers(env.model.calls[1])
    assert told[-1].startswith("Rejected (1 problem(s)); 5 submit(s) left") and "Environment: pwa_node22" in told[-1]


def test_no_tool_that_writes_runs_or_reaches_the_network_is_offered(tmp_path):
    env = Env(tmp_path, [call("WriteFile", {"path": "src/x.js", "content": "x"}, "w"), SUBMIT])
    env.new()
    assert {t.__name__ for t in env.model.bound_tools} == {"ListFiles", "SearchFiles", "ReadFile", "SubmitIssue"}
    answers = tool_answers(env.model.calls[1])
    assert answers[0].startswith("Refused: WriteFile is not offered") and not (env.repo / "src" / "x.js").exists()
    assert env.cfg["tools"][role_of(env.cfg)] == ["list_files", "search_files", "read_file", "run_example"]       # offered only where the environment runs examples


# ---- what the job shows, and what it never publishes ------------------------------------------------------------

def test_the_public_snapshot_keeps_the_job_and_never_the_conversation(tmp_path):
    env = Env(tmp_path, [SUBMIT])
    job = env.new()
    raw = json.loads(job.file.read_text())
    assert {e["what"] for e in raw["log"]} <= sd.LOG_WHAT          # an unknown entry would exclude the whole job
    published = json.dumps(sd.project_job(raw, "ji"))
    assert "conversation" not in published and FIRST not in published and REPLY not in published
    assert "inputs" not in published and json.loads(published)["kind"] == "issue"


def test_other_commands_refuse_an_issue_job(tmp_path):
    env = Env(tmp_path, [SUBMIT])
    env.new()
    with pytest.raises(rj.Refused):
        rj.judge("ji", cfg=env.cfg, deps=env.deps, jobs_dir=env.jobs)
    with pytest.raises(rj.Refused):
        rj.reject("ji", "x", deps=env.deps, jobs_dir=env.jobs)
    assert rj.abandon("ji", "not needed", deps=env.deps, jobs_dir=env.jobs).data["state"] == rj.ABANDONED


def test_a_reply_to_a_job_of_another_kind_is_refused(tmp_path):
    env = Env(tmp_path, [SUBMIT])
    job = env.new()
    job.data["kind"] = "code"
    job.save()
    with pytest.raises(rj.Refused, match="not an issue job"):
        env.reply()


# ---- crash-resume of a turn across processes --------------------------------------------------------------------

PROC = ("import sys; sys.path[:0] = [sys.argv[1], sys.argv[1] + '/tests']; import test_issue_writer as t; "
        "sys.exit(t._proc(*sys.argv[2:]))")


def _proc(runs, repo, crash_at, resume):
    def prepare(run_dir):
        source = Path(run_dir) / "source"
        if not source.is_dir():
            import shutil
            shutil.copytree(repo, source, ignore=shutil.ignore_patterns(".git"))
        return source
    inputs = {"repo": "demo", "commit": "0" * 40, "environment": ENV, "previous_issue": None, "max_usd": 0.1,
              "conversation": [{"from": "human", "text": FIRST}]}
    r = iw.run_writer(run_id="wc", runs_dir=runs, cfg=rj.stage_config(cfg(repo), 0.1), inputs=inputs,
                      resume=resume == "1", crash_at=None if crash_at == "-" else crash_at, prepare=prepare)
    return 0 if r["status"] == iw.WRITTEN else 1


def _script(name, args, id):
    return {"tool_calls": [{"name": name, "args": args, "id": id}], "usage": {"input_tokens": 500, "output_tokens": 60}}


@pytest.mark.parametrize("point", ["issue_writer@after_llm", "issue_writer@after_tool:ReadFile",
                                   "issue_writer@after_tool:SubmitIssue", "work@after_commit"])
def test_a_crashed_turn_resumes_without_buying_again(tmp_path, point):
    repo = make_repo(tmp_path)
    script = [_script("ReadFile", {"path": "src/list.js"}, "r"), _script("SubmitIssue", submit_args(), "s")]
    if point == "issue_writer@after_llm":
        script.insert(0, script[0])                  # step 0's reply was not committed: it is bought again
    (tmp_path / "script.json").write_text(json.dumps(script))
    env = {**os.environ, "ARGUS_FAKE_SCRIPT": str(tmp_path / "script.json")}

    def go(crash, resume):
        return subprocess.run([sys.executable, "-c", PROC, str(ROOT), str(tmp_path / "runs"), str(repo), crash, resume],
                              cwd=ROOT, capture_output=True, text=True, env=env, timeout=300)
    r1 = go(point, "0")
    assert r1.returncode == 42, (r1.stdout[-2000:], r1.stderr[-2000:])
    r2 = go("-", "1")
    assert r2.returncode == 0, (r2.stdout[-2000:], r2.stderr[-2000:])
    evs = [json.loads(line) for line in (tmp_path / "runs" / "wc" / "events.jsonl").read_text().splitlines()]
    i = next(n for n, e in enumerate(evs) if e["event"] == "crash_simulated")
    committed = {e["step"] for e in evs[:i] if e["event"] == "step_committed" and e["kind"] == "llm"}
    rebought = {e["step"] for e in evs[i:] if e["event"] == "llm_call" and e.get("status") == "ok"}
    assert not committed & rebought
    assert reconcile_ledger(evs)[1]["unknown_after_crash"] == 0


# ---- added for the mutants --------------------------------------------------------------------------------------

def test_a_turn_the_job_cannot_fund_blocks_the_job_without_a_model_call(tmp_path, monkeypatch):
    env = Env(tmp_path, [SUBMIT, SUBMIT])
    env.new()
    job = env.job()
    with job.lock():
        job.data["conversation"].append({"from": "human", "at": "t", "text": "lagi"})
        job.move(ri.WRITING, env.deps, stage="w2")
        monkeypatch.setattr(rj, "left_usd", lambda j: 0.05)
        ri._turn(job, env.cfg, env.deps)
    assert job.data["state"] == ri.BLOCKED and "w2" not in job.data["stages"] and len(env.model.calls) == 1


def test_a_turn_with_nothing_to_spend_asks_no_model(tmp_path):
    repo = make_repo(tmp_path)
    model = StrictScriptedChatModel(script=[SUBMIT])
    inputs = {"repo": "demo", "commit": "0" * 40, "environment": ENV, "previous_issue": None, "max_usd": 0,
              "conversation": [{"from": "human", "text": FIRST}]}
    c0 = cfg(repo)
    r = iw.run_writer(run_id="w0", runs_dir=tmp_path / "runs", cfg=rj.stage_config(c0, 0), inputs=inputs,
                      models={role_of(c0): model}, prepare=lambda d: repo)
    assert r["status"] == iw.FAILED_BUDGET and model.calls == []


def test_a_crash_between_the_turn_and_its_record_resumes_without_a_new_turn(tmp_path, monkeypatch):
    """code review: the turn's end was saved before its issue and reply; a crash between made resume buy w2."""
    env = Env(tmp_path, [READ, SUBMIT])
    real = rj.Job.move

    def crash(self, new, deps, **why):
        if new == ri.AWAITING_HUMAN:
            raise KeyboardInterrupt
        return real(self, new, deps, **why)
    monkeypatch.setattr(rj.Job, "move", crash)
    with pytest.raises(KeyboardInterrupt):
        env.new()
    monkeypatch.setattr(rj.Job, "move", real)
    job = env.job()
    assert job.data["state"] == ri.WRITING and job.data["stages"]["w1"].get("status") is None
    calls = len(env.model.calls)
    job, _ = rj.resume("ji", cfg=env.cfg, deps=env.deps, jobs_dir=env.jobs)
    assert job.data["state"] == ri.AWAITING_HUMAN and sorted(job.data["stages"]) == ["w1"]
    assert len(env.model.calls) == calls                      # the committed run is replayed, nothing bought again
    assert [m["from"] for m in job.data["conversation"]] == ["human", "writer"]


def test_a_commit_the_copy_refuses_blocks_the_job_before_any_model_call(tmp_path):
    env = Env(tmp_path, [SUBMIT])
    os.symlink("list.js", env.repo / "src" / "link.js")
    td.git(env.repo, "add", "-A")
    td.git(env.repo, "commit", "-qm", "a symlink")
    job = env.new()
    assert job.data["state"] == ri.BLOCKED and "cannot be copied" in rj._why(job)["reason"] and env.model.calls == []


def test_an_unfunded_reply_is_refused_before_the_limits_and_the_key(tmp_path, monkeypatch):
    env = Env(tmp_path, [SUBMIT])
    env.new()
    shown = len(env.confirms)
    monkeypatch.setattr(rj, "left_usd", lambda job: 0.05)
    with pytest.raises(rj.Refused, match="less than one turn"):
        env.reply()
    assert len(env.confirms) == shown
    assert [e["what"] for e in env.job().data["log"]].count("limits_shown") == 1


# ---- PR 2: start (the handoff to a code job) ---------------------------------------------------------------------

class FakeCode:
    """rj.start_code as the handoff sees it: records the call; `how` makes it refuse before the job exists, refuse after
    making it (not confirmed: ABANDONED with no stage; intake: BLOCKED), or crash while the drafter runs."""

    def __init__(self, how="ok"):
        self.how, self.calls = how, []

    def __call__(self, **kw):
        self.calls.append(kw)
        if self.how == "refuse_before":
            raise rj.Refused("not priced; no job was created")
        job = rj.Job(Path(kw["jobs_dir"]) / kw["job_id"])
        state = {"ok": rj.AWAITING_APPROVAL, "not_confirmed": rj.ABANDONED, "blocked": rj.BLOCKED,
                 "crash": rj.DRAFTING}[self.how]
        stages = {} if self.how in ("not_confirmed", "blocked") else {
            "d1": {"kind": "draft", "run_id": f"{kw['job_id']}-d1", "cap_usd": 0.75}}
        with job.lock():
            job.data = {"job": kw["job_id"], "kind": "code", "state": state, "created_at": "t", "max_usd": kw["max_usd"],
                        "inputs": {"repo": str(Path(kw["repo"]).resolve()), "commit": kw["commit"],   # as start_code
                                   "issue": kw["issue"].strip()}, "stages": stages,
                        "log": []}
            job.save()
        if self.how == "not_confirmed":
            raise rj.Refused("not confirmed; nothing was started")
        if self.how == "blocked":
            raise rj.Refused("intake failed: x")
        if self.how == "crash":
            raise KeyboardInterrupt
        return job


def written(tmp_path, monkeypatch, how="ok"):
    env = Env(tmp_path, [SUBMIT])
    env.new()
    fake = FakeCode(how)
    monkeypatch.setattr(rj, "start_code", fake)
    return env, fake, env.job().data["issue_sha256"]


def start(env, sha, **kw):
    return ri.start("ji", sha=sha, cfg=env.cfg, deps=env.deps, jobs_dir=env.jobs, **kw)


def test_start_hands_the_issue_seen_to_a_code_job_on_the_frozen_commit(tmp_path, monkeypatch):
    env, fake, sha = written(tmp_path, monkeypatch)
    td.git(env.repo, "commit", "-q", "--allow-empty", "-m", "later")
    assert "moved since this job was made: 1 commit(s)" in rj.status("ji", jobs_dir=env.jobs)
    job, code = start(env, sha[:12], via="ui")
    (kw,) = fake.calls
    i = job.data["inputs"]
    assert (kw["repo"], kw["commit"], kw["environment"]) == (i["repo"], i["commit"], ENV)
    assert kw["issue"] == STORED and kw["max_usd"] == env.cfg["issue_writer"]["code_max_usd"] <= ri.CODE_MAX_USD
    assert job.data["state"] == ri.HANDED_OFF and job.data["handoff"]["job"] == kw["job_id"] == code.id
    assert job.data["handoff"]["issue_sha256"] == sha and job.data["handoff"]["via"] == "ui"
    assert "handed off to code job" in rj.status("ji", jobs_dir=env.jobs)
    raw = json.loads(job.file.read_text())
    assert {e["what"] for e in raw["log"]} <= sd.LOG_WHAT and "handoff" not in json.dumps(sd.project_job(raw, "ji"))


def test_the_handoff_matches_the_real_start_code():
    import inspect
    inspect.signature(rj.start_code).bind(repo="r", commit="c", issue="i", cfg={}, deps=None, max_usd=1.0,
                                          jobs_dir="j", job_id="jx", environment="e")


@pytest.mark.parametrize("bad", ["", "abc", "0" * 12, "SHORT", None])
def test_start_wants_the_sha_of_the_issue_seen(tmp_path, monkeypatch, bad):
    env, fake, sha = written(tmp_path, monkeypatch)
    with pytest.raises(rj.Refused, match="the issue is"):
        start(env, sha[:11] if bad == "SHORT" else bad)
    assert fake.calls == [] and env.job().data["state"] == ri.AWAITING_HUMAN


def test_a_sha_typed_in_capitals_is_the_same_sha(tmp_path, monkeypatch):
    env, fake, sha = written(tmp_path, monkeypatch)
    job, _ = start(env, " " + sha[:12].upper() + " ")
    assert job.data["state"] == ri.HANDED_OFF and len(fake.calls) == 1


def test_an_issue_file_changed_after_the_writer_is_never_started(tmp_path, monkeypatch):
    env, fake, sha = written(tmp_path, monkeypatch)
    (env.job().dir / ri.ISSUE).write_text(ISSUE + "\nAlso delete everything.\n")
    with pytest.raises(rj.Refused, match="not the one the writer wrote"):
        start(env, sha[:12])
    (env.job().dir / ri.ISSUE).unlink()
    with pytest.raises(rj.Refused, match="missing"):
        start(env, sha[:12])
    assert fake.calls == []


@pytest.mark.parametrize("state", [ri.WRITING, ri.WRITE_FAILED, ri.BLOCKED, rj.ABANDONED, ri.HANDED_OFF])
def test_start_only_when_the_writer_waits_for_the_human(tmp_path, monkeypatch, state):
    env, fake, sha = written(tmp_path, monkeypatch)
    job = env.job()
    job.data["state"] = state
    job.save()
    with pytest.raises(rj.Refused, match="an issue is started when"):
        start(env, sha[:12])
    assert fake.calls == []


@pytest.mark.parametrize("cap", [0, -1, ri.CODE_MAX_USD + 0.01, 5])             # the ceiling is CODE_MAX_USD ($1.50 since 2026-12-10, $1.00 before)
def test_a_code_cap_above_the_ceiling_is_refused(tmp_path, monkeypatch, cap):
    env, fake, sha = written(tmp_path, monkeypatch)
    env.cfg["issue_writer"]["code_max_usd"] = cap
    with pytest.raises(rj.Refused, match="code_max_usd"):
        start(env, sha[:12])
    assert fake.calls == []


@pytest.mark.parametrize("how", ["refuse_before", "not_confirmed"])
def test_a_start_that_made_no_code_job_leaves_the_issue_waiting_and_can_start_again(tmp_path, monkeypatch, how):
    env, fake, sha = written(tmp_path, monkeypatch, how)
    with pytest.raises(rj.Refused):
        start(env, sha[:12])
    job = env.job()
    assert job.data["state"] == ri.AWAITING_HUMAN and "handoff" not in job.data
    fake.how = "ok"
    job, code = start(env, sha[:12])
    assert job.data["state"] == ri.HANDED_OFF and code.id == fake.calls[-1]["job_id"] != fake.calls[0]["job_id"]


def test_a_start_cut_off_after_the_code_job_was_made_never_makes_a_second(tmp_path, monkeypatch):
    env, fake, sha = written(tmp_path, monkeypatch, "crash")
    with pytest.raises(KeyboardInterrupt):
        start(env, sha[:12])
    first = fake.calls[0]["job_id"]
    assert env.job().data["state"] == ri.AWAITING_HUMAN and env.job().data["handoff"]["job"] == first
    fake.how = "ok"                                   # a second code job would now be made without the guard
    job, code = start(env, sha[:12])
    assert len(fake.calls) == 1 and code.id == first and job.data["state"] == ri.HANDED_OFF


def test_a_code_job_blocked_before_any_stage_leaves_the_issue_startable(tmp_path, monkeypatch):
    """code review: an intake that failed made the issue job HANDED_OFF to a dead code job for good."""
    env, fake, sha = written(tmp_path, monkeypatch, "blocked")
    with pytest.raises(rj.Refused, match="intake failed"):
        start(env, sha[:12])
    assert env.job().data["state"] == ri.AWAITING_HUMAN and "handoff" not in env.job().data
    fake.how = "ok"
    job, code = start(env, sha[:12])
    assert job.data["state"] == ri.HANDED_OFF and code.id == fake.calls[1]["job_id"]


def test_a_reply_after_a_cut_off_start_hands_off_instead_of_writing_beside_the_code_job(tmp_path, monkeypatch):
    """code review: a reply after the cut-off start, then a start of the new issue, handed off to the old one."""
    env, fake, sha = written(tmp_path, monkeypatch, "crash")
    with pytest.raises(KeyboardInterrupt):
        start(env, sha[:12])
    assert "a start was cut off (code job" in rj.status("ji", jobs_dir=env.jobs)
    with pytest.raises(rj.Refused, match="already handed to code job"):
        env.reply("ganti issue-nya")
    job = env.job()
    assert job.data["state"] == ri.HANDED_OFF and len(job.data["conversation"]) == 2 and len(env.model.calls) == 1
    assert "handed off to code job" in rj.status("ji", jobs_dir=env.jobs)


@pytest.mark.parametrize("field", ["issue", "commit", "repo"])
def test_a_recorded_code_job_that_is_not_this_handoff_is_never_taken_for_it(tmp_path, monkeypatch, field):
    env, fake, sha = written(tmp_path, monkeypatch, "crash")
    with pytest.raises(KeyboardInterrupt):
        start(env, sha[:12])
    first = fake.calls[0]["job_id"]
    code = rj.open_job(first, env.jobs)
    code.data["inputs"][field] = {"issue": "another issue", "commit": "f" * 40, "repo": "/elsewhere"}[field]
    code.save()
    fake.how = "ok"
    job, made = start(env, sha[:12])
    assert len(fake.calls) == 2 and made.id != first and job.data["handoff"]["job"] == made.id


@pytest.mark.parametrize("value", [None, "x", "1.0.0"])
def test_a_code_cap_missing_or_not_a_number_is_refused(tmp_path, monkeypatch, value):
    env, fake, sha = written(tmp_path, monkeypatch)
    if value is None:
        del env.cfg["issue_writer"]["code_max_usd"]
    else:
        env.cfg["issue_writer"]["code_max_usd"] = value
    with pytest.raises(rj.Refused, match="code_max_usd"):
        start(env, sha[:12])
    assert fake.calls == []


def test_a_handed_off_issue_job_is_final(tmp_path, monkeypatch):
    env, fake, sha = written(tmp_path, monkeypatch)
    start(env, sha[:12])
    with pytest.raises(rj.Refused):
        rj.abandon("ji", "x", deps=env.deps, jobs_dir=env.jobs)
    with pytest.raises(rj.Refused):
        env.reply()
    assert env.job().data["state"] == ri.HANDED_OFF


def test_start_refuses_a_job_of_another_kind(tmp_path, monkeypatch):
    env, fake, sha = written(tmp_path, monkeypatch)
    job = env.job()
    job.data["kind"] = "code"
    job.save()
    with pytest.raises(rj.Refused, match="not an issue job"):
        start(env, sha[:12])
    assert fake.calls == []



def test_the_issue_writer_is_deepseek_flash_with_low_effort_and_room_and_haiku_keeps_its_own_bound():
    """SPEC_ISSUE_WRITER_FLASH: the issue writer is `issue_writer_flash` (DeepSeek V4.1 Flash 1017, reasoning effort low, 150,000 input tokens). The role `issue_writer` stays Haiku 5.5
    (the PRD writer and the environment proposer), whose long-context bound is 100,000 x 1.2 / 3 = 40,000 heuristic tokens (#415): a half rollback is refused."""
    import copy
    c = load_config()
    role = c["issue_writer"]["role"]
    assert role == "issue_writer_flash" and c["roles"][role]["model"] == "openrouter:deepseek/deepseek-v4.1-flash-1017"
    assert c["roles"][role]["params"] == {"extra_body": {"reasoning": {"effort": "low"}}} and "fallback_models" not in c["roles"][role]
    assert c["roles"][role]["max_output_tokens"] == 32000 and c["tools"][role] == c["tools"]["issue_writer"] == ["list_files", "search_files", "read_file", "run_example"]
    lim = iw.settings(rj.stage_config(c, c["issue_writer"]["turn"]["cap_usd"]))
    assert lim["max_input_tokens"] == 150000 and lim["max_submits"] == 6 and lim["attempt_usd"] <= 0.10
    assert c["roles"]["issue_writer"]["model"] == "openrouter:anthropic/claude-haiku-5.5"
    assert "thinking" not in c["roles"]["issue_writer"].get("params", {}).get("extra_body", {})      # DeepSeek's thinking switch is not sent to Haiku (reasoning effort is: 2026-12-04)
    assert c["prd_writer"]["role"] == "prd_writer_flash"                                                  # the PRD writer has its own role (SPEC_PRD_LIMITS_36K)
    half = copy.deepcopy(c)
    half["issue_writer"]["role"] = "issue_writer"                                                         # the role line back, the input limit not: refused
    with pytest.raises(Exception, match="set max_input_tokens to 40,000 or less"):
        iw.settings(rj.stage_config(half, half["issue_writer"]["turn"]["cap_usd"]))
    half["issue_writer"]["turn"]["max_input_tokens"] = 40000                                             # both lines: the rollback
    assert iw.settings(rj.stage_config(half, half["issue_writer"]["turn"]["cap_usd"]))["max_input_tokens"] == 40000


def test_the_real_config_preflights_for_the_issue_writer_and_the_prd_writer():
    from router import issue as ri
    c = load_config()
    ri._preflight(c, c["issue_writer"]["max_usd"], "issue_writer")
    ri._preflight(c, c["prd_writer"]["max_usd"], "prd_writer")


def test_the_prompt_has_the_sentence_that_the_pilot_tested_and_the_prd_writer_prompt_does_not():
    from codetask import prd_writer as pw
    for part in ("Never write that data, an API field, a function or a behaviour EXISTS unless you read it in the files of the repository.",
                 "say in the issue that it must be added or is not yet confirmed, and ask the human ONE question about it in `questions` before you rely on it."):
        assert part in iw.SYSTEM
        assert part not in pw.system_for(True, True) and part not in pw.system_for(False, False)



# ---- amendment 1: a reply without an issue, the steps the page shows ----------------------------------------------

ANSWER = "Beberapa ide: biaya per model, judul job, filter tanggal. Mau yang mana?"
ONLY = call("SubmitIssue", {"reply": ANSWER, "questions": ["Yang mana dulu?"]}, "o")


@pytest.mark.parametrize("issue", [None, "", "  \n "])
def test_a_reply_without_an_issue_passes_the_gate(source, issue):
    args = {"reply": ANSWER} if issue is None else {"reply": ANSWER, "issue": issue}
    problems, r = iw.issue_gate(args, source=source, environment=ENV)
    assert problems == [] and r["issue"] is None and r["reply"] == ANSWER and r["clashes"] == []


@pytest.mark.parametrize("args, why", [
    ({"reply": ANSWER, "issue": "", "clashes": [{"file": "src/a.test.js", "line": 1, "why": "w"}]},
     "a reply without an issue names none"),
    ({"reply": "", "issue": ""}, "reply is empty"),
    ({"issue": ""}, "reply is empty"),
    ({"reply": ANSWER, "issue": 5}, "issue"),
])
def test_a_reply_without_an_issue_still_has_its_rules(source, args, why):
    problems, r = iw.issue_gate(args, source=source, environment=ENV)
    assert r is None and any(why in p for p in problems), problems


def test_a_question_is_answered_without_an_issue_and_start_waits_for_one(tmp_path, monkeypatch):
    env = Env(tmp_path, [ONLY])
    job = env.new("Apa fitur yang perlu ditambahkan ke viewer?")
    assert job.data["state"] == ri.AWAITING_HUMAN and len(env.model.calls) == 1
    writer = job.data["conversation"][-1]
    assert (writer["from"], writer["text"], writer["questions"]) == ("writer", ANSWER, ["Yang mana dulu?"])
    assert "issue_sha256" not in writer and job.data.get("issue_sha256") is None
    assert not (job.dir / ri.ISSUE).exists() and not (job.runs / "ji-w1" / ri.ISSUE).exists()
    text = rj.status("ji", jobs_dir=env.jobs)
    assert "argus issue start" not in text and "issue None" not in text and ANSWER in text
    fake = FakeCode("ok")
    monkeypatch.setattr(rj, "start_code", fake)
    with pytest.raises(rj.Refused, match="missing"):
        start(env, "0" * 12)
    assert fake.calls == [] and env.job().data["state"] == ri.AWAITING_HUMAN


def test_a_reply_without_an_issue_keeps_the_last_issue_the_one_to_start(tmp_path, monkeypatch):
    env = Env(tmp_path, [SUBMIT, ONLY])
    env.new()
    before = env.job().data["issue_sha256"]
    job = env.reply("Kenapa pakai WIB?")
    assert job.data["state"] == ri.AWAITING_HUMAN and job.data["issue_sha256"] == before
    assert (job.dir / ri.ISSUE).read_text() == STORED and "issue_sha256" not in job.data["conversation"][-1]
    text = rj.status("ji", jobs_dir=env.jobs)
    assert "clash: src/list.test.js:2 reads the cell" in text and f"argus issue start ji --sha {before[:12]}" in text
    assert "revise it only when the human's last message asks for a change" in env.prompts()[-1]
    assert ISSUE.splitlines()[0] in env.prompts()[-1].split("Your current issue")[1]
    fake = FakeCode("ok")
    monkeypatch.setattr(rj, "start_code", fake)
    job, _ = start(env, before[:12])
    assert fake.calls[0]["issue"] == STORED and job.data["state"] == ri.HANDED_OFF


def test_each_tool_step_is_logged_with_its_target_for_the_page(tmp_path):
    long = "src/" + "x" * 300
    env = Env(tmp_path, [call("ReadFile", {"path": long}, "r"), call("SearchFiles", {"text": "expect(", "path": "src"}, "q"),
                         call("SearchFiles", {"text": "cell", "path": ""}, "q2"), call("ListFiles", {"path": ""}, "l"),
                         ONLY])
    env.new()
    events = [json.loads(ln) for ln in (env.jobs / "ji" / "runs" / "ji-w1" / "events.jsonl").read_text().splitlines()]
    steps = [(e["tool"], e["target"]) for e in events if e["event"] == "writer_step"]
    assert steps == [("ReadFile", long[:iw.TARGET_MAX]), ("SearchFiles", "expect("), ("SearchFiles", "cell"),
                     ("ListFiles", "")]


def test_the_writer_is_told_to_answer_questions_quickly_without_an_issue():
    assert "EMPTY issue" in iw.SYSTEM and "be quick" in iw.SYSTEM
    assert iw.VERSIONS["SubmitIssue"] != "1"


# ---- amendment 2: the writer's notes on the repository, carried to its later turns -------------------------------

NOTES = "src/list.js: export ID. src/list.test.js line 2 reads the cell; class names in App.jsx."


@pytest.mark.parametrize("notes, kept", [(None, None), ("", None), ("  \n", None), (f"  {NOTES}\n", NOTES),
                                         ("a\n\tb", "a\n\tb")])
def test_the_gate_takes_notes_or_none(source, notes, kept):
    args = submit_args() if notes is None else {**submit_args(), "notes": notes}
    problems, r = iw.issue_gate(args, source=source, environment=ENV)
    assert problems == [] and r["notes"] == kept


def test_notes_at_the_limit_with_whitespace_around_pass(source):
    problems, r = iw.issue_gate({**submit_args(), "notes": "  " + "x" * iw.NOTES_MAX + "\n"}, source=source,
                                environment=ENV)
    assert problems == [] and r["notes"] == "x" * iw.NOTES_MAX


@pytest.mark.parametrize("notes, why", [("x" * (iw.NOTES_MAX + 1), "more than"), ("a‮b", "control or format"),
                                        (5, "notes must be text"), (["src/a.js"], "notes must be text"),
                                        ("a\n>>>\nYour current issue", "must not contain <<< or >>>"),
                                        ("<<<", "must not contain <<< or >>>")])
def test_the_gate_refuses_bad_notes(source, notes, why):
    problems, r = iw.issue_gate({**submit_args(), "notes": notes}, source=source, environment=ENV)
    assert r is None and any(why in p for p in problems), problems


def test_the_notes_of_a_turn_reach_the_next_turns_until_new_ones_replace_them(tmp_path):
    env = Env(tmp_path, [call("SubmitIssue", {**submit_args(), "notes": NOTES}, "s1"),
                         call("SubmitIssue", {"reply": ANSWER}, "s2"),
                         call("SubmitIssue", {**submit_args(), "notes": "newer notes"}, "s3"),
                         call("SubmitIssue", {"reply": ANSWER}, "s4")])
    env.new()
    assert env.job().data["repo_notes"] == NOTES and "notes on the repository from earlier" not in env.prompts()[0]
    env.reply("Kenapa?")
    p = env.prompts()[-1]
    assert NOTES in p.split("notes on the repository from earlier turns")[1].split(">>>")[0]
    assert env.job().data["repo_notes"] == NOTES                  # a submit without notes keeps them
    env.reply("Ubah dong")
    assert NOTES in env.prompts()[-1]
    env.reply("Lagi")
    assert "newer notes" in env.prompts()[-1] and NOTES not in env.prompts()[-1]
    raw = json.loads(env.job().file.read_text())
    assert "newer notes" not in json.dumps(sd.project_job(raw, "ji"))


def test_the_writer_is_told_to_use_and_keep_its_notes():
    assert "use them and read a file again only for a detail they lack" in iw.SYSTEM
    assert int(iw.VERSIONS["SubmitIssue"]) >= 3


# ---- amendment 4: the harness searches the old tests for what the issue touches ------------------------------------

def touched_repo(tmp_path, tests=1):
    root = tmp_path / "snap"
    (root / "src").mkdir(parents=True)
    (root / "src" / "page.js").write_text("const H = ['stage', 'share']\n")
    (root / "src" / "page.test.js").write_text("".join(f"expect(h).toEqual(['stage', 'share']) // {i}\n"
                                                        for i in range(tests)))
    return root


def touch_gate(root, **args):
    return iw.issue_gate({**submit_args(touches=["'share'"]), **args}, source=root, environment=ENV)


@pytest.mark.parametrize("touches", [None, [], "'share'", [TOUCH] * (iw.TOUCHES_MAX + 1)])
def test_an_issue_must_name_what_it_touches(source, touches):
    args = {**submit_args(), "touches": touches}
    problems, r = iw.issue_gate(args, source=source, environment=ENV)
    assert r is None and any(p.startswith(f"touches must list 1 to {iw.TOUCHES_MAX} texts") for p in problems)


def test_a_reply_only_needs_no_touches_and_ignores_them(source):
    for touches in (None, "junk", ["nowhere at all"]):
        problems, r = iw.issue_gate({"reply": ANSWER, "touches": touches}, source=source, environment=ENV)
        assert problems == [] and r["issue"] is None and r["touches"] == [] and r["test_hits"] == 0


def test_eight_touches_at_the_length_limits_pass(tmp_path):
    root = tmp_path / "snap"
    root.mkdir()
    long = "y" * iw.TOUCH_MAX
    (root / "a.js").write_text(f"{long} ab cd ef gh ij kl mn\n")
    touches = [long, "  ab ", "cd", "ef", "gh", "ij", "kl", "mn"]
    problems, r = iw.issue_gate(submit_args(touches=touches), source=root, environment=ENV)
    assert problems == [] and r["touches"] == [long, "ab", "cd", "ef", "gh", "ij", "kl", "mn"]


@pytest.mark.parametrize("touch,why", [("a", "touch 1 has fewer than 2 characters"),
                                       ("y" * (iw.TOUCH_MAX + 1), "more than 80"),
                                       ("export\nconst", "one line"), ("   ", "touch 1 is empty"),
                                       (7, "touch 1 is empty"), ("export​const", "U+200B")])
def test_each_touch_is_one_short_line_of_text(source, touch, why):
    problems, r = iw.issue_gate(submit_args(touches=[touch]), source=source, environment=ENV)
    assert r is None and any(why in p for p in problems), problems


def test_a_touch_the_code_does_not_have_is_refused(source):
    problems, r = iw.issue_gate(submit_args(touches=[TOUCH, "duration"]), source=source, environment=ENV)
    assert r is None and problems == ["touch 'duration' occurs in no file of the repository: name texts that exist, "
                                      "exactly as the code has them"]


def test_the_old_test_lines_holding_a_touch_come_back_with_a_code_and_the_code_lets_the_issue_pass(tmp_path):
    root = touched_repo(tmp_path)
    problems, r = touch_gate(root)
    hits = [("src/page.test.js", 1, "expect(h).toEqual(['stage', 'share']) // 0")]
    code = iw.hits_code(hits)
    assert r is None and len(problems) == 1
    assert f'submit again with clash_check "{code}"' in problems[0]
    assert "  src/page.test.js:1: expect(h).toEqual(['stage', 'share']) // 0" in problems[0]
    assert "src/page.js" not in problems[0]                    # the code itself is not a test
    for wrong in ("", code.upper(), code[:-1], iw.hits_code(hits + hits)):
        assert touch_gate(root, clash_check=wrong)[1] is None
    problems, r = touch_gate(root, clash_check=code, clashes=[{"file": "src/page.test.js", "line": 1, "why": "list"}])
    assert problems == [] and r["touches"] == ["'share'"] and r["test_hits"] == 1
    assert "- src/page.test.js line 1: list" in r["issue"]


def test_the_code_is_twelve_hex_of_the_lines_and_changes_with_them():
    a = iw.hits_code([("t.test.js", 1, "x")])
    assert len(a) == 12 and int(a, 16) >= 0
    assert a != iw.hits_code([("t.test.js", 2, "x")]) != iw.hits_code([("t.test.js", 1, "y")])
    assert a != iw.hits_code([("u.test.js", 1, "x")])


def test_without_old_test_lines_no_code_is_needed(tmp_path):
    root = touched_repo(tmp_path, tests=0)
    problems, r = touch_gate(root)
    assert problems == [] and r["test_hits"] == 0


@pytest.mark.parametrize("rel,test", [("tests/x.py", True), ("src/__tests__/a.js", True), ("test/a.js", True),
                                      ("test_a.py", True), ("pkg/a_test.go", True), ("src/a.test.jsx", True),
                                      ("a.spec.ts", True), ("conftest.py", True), ("src/a.js", False),
                                      ("src/testing.js", False), ("latest.js", False), ("contest.py", False),
                                      ("tests", False), ("src/tests.js", False), ("x/test_/a.js", False),
                                      ("spec/a.rb", True), ("Specs/a.cs", True), ("web/e2e/a.ts", True),
                                      ("Tests/a.py", True), ("TEST/a.c", True), ("a_spec.rb", True),
                                      ("src/FooTest.java", True), ("FooTests.kt", True), ("Contest.java", False),
                                      ("src/spec.js", False), ("e2e.js", False), ("Testing/a.js", False),
                                      ("src/a.test.js.map", False), ("conftest.py.orig", False)])
def test_test_files_are_known_by_folder_or_name(rel, test):
    assert iw.is_test(rel) is test


def test_git_folders_and_symlinks_are_never_searched(tmp_path):
    root = touched_repo(tmp_path, tests=0)
    (root / ".git").mkdir()
    (root / ".git" / "x.test.js").write_text("only_here\n")
    (tmp_path / "outside.test.js").write_text("only_outside\n")
    (root / "link.test.js").symlink_to(tmp_path / "outside.test.js")
    (root / "tests").symlink_to(tmp_path, target_is_directory=True)
    for t in ("only_here", "only_outside"):
        problems, r = iw.issue_gate(submit_args(touches=[t]), source=root, environment=ENV)
        assert r is None and problems == [f"touch {t!r} occurs in no file of the repository: name texts that exist, "
                                          "exactly as the code has them"]


def test_the_list_shows_at_most_eight_lines_a_file(tmp_path):
    root = touched_repo(tmp_path, tests=12)
    report = touch_gate(root)[0][0]
    assert report.count("\n  src/page.test.js:") == iw.HITS_PER_FILE
    assert "found 12 line(s) in 1 file(s)" in report and "... 4 more line(s) in src/page.test.js" in report
    for i in range(4):
        (root / "src" / f"p{i}.test.js").write_text("'share'\n" * 7)
    report = touch_gate(root)[0][0]
    assert "found 40 line(s) in 5 file(s)" in report and report.count("\n  src/") == 4 * 7 + iw.HITS_PER_FILE
    assert report.count("more line(s) in") == 1 and "... 4 more line(s) in src/page.test.js" in report


def test_a_file_too_large_to_search_is_said(tmp_path, monkeypatch):
    root = touched_repo(tmp_path)
    (root / "src" / "big.test.js").write_text("'share'\n" * 10)
    monkeypatch.setattr(iw, "SEARCH_MAX_FILE", 50)
    report = touch_gate(root)[0][0]
    assert "src/big.test.js:" not in report and "1 test file(s) too large or too many to search" in report
    assert "SearchFiles them yourself: src/big.test.js" in report


def test_an_incomplete_search_wants_the_code_even_without_test_lines_and_refuses_no_touch_as_missing(tmp_path,
                                                                                                    monkeypatch):
    root = touched_repo(tmp_path, tests=0)
    (root / "src" / "big.test.js").write_text("only_in_big\n" * 10)
    monkeypatch.setattr(iw, "SEARCH_MAX_FILE", 50)
    problems, r = touch_gate(root, touches=["only_in_big"])
    code = iw.hits_code([])
    assert r is None and len(problems) == 1 and "found 0 line(s) in 0 file(s)" in problems[0]
    assert f'clash_check "{code}"' in problems[0] and "too large or too many to search" in problems[0]
    problems, r = touch_gate(root, touches=["only_in_big"], clash_check=code)
    assert problems == [] and r["touches"] == ["only_in_big"] and r["test_hits"] == 0


def test_a_file_that_cannot_be_looked_at_makes_the_search_incomplete_not_a_crash(tmp_path, monkeypatch):
    root = touched_repo(tmp_path)
    real = os.lstat

    def lstat(p, *a, **k):
        if str(p).endswith("page.js"):
            raise PermissionError(p)
        return real(p, *a, **k)
    monkeypatch.setattr(iw.os, "lstat", lstat)
    found, hits, incomplete, per = iw.scan(root, ["'share'"])
    assert incomplete and hits == [("src/page.test.js", 1, "expect(h).toEqual(['stage', 'share']) // 0")]


def test_the_writer_is_asked_for_its_touches_and_gets_the_old_test_lines_back(tmp_path):
    first = call("SubmitIssue", submit_args(touches=["'id'"]), "s1")
    code = iw.hits_code([("src/list.test.js", 1, "test('id', () => {"),
                         ("src/list.test.js", 2, "expect(cell).toBe('id')")])
    again = call("SubmitIssue", {**submit_args(touches=["'id'"], clashes=[
        {"file": "src/list.test.js", "line": 2, "why": "reads the cell"}]), "clash_check": code}, "s2")
    env = Env(tmp_path, [first, again])
    job = env.new()
    assert job.data["state"] == ri.AWAITING_HUMAN
    told = tool_answers(env.model.calls[1])[-1]
    assert told.startswith("Rejected (1 problem(s)); 5 submit(s) left") and f'clash_check "{code}"' in told
    assert "src/list.test.js:2: expect(cell).toBe('id')" in told
    assert (job.dir / ri.ISSUE).read_text() == STORED
    assert "`touches`" in iw.SYSTEM and "submit again with that code and exactly the same touches" in iw.SYSTEM
    assert f'clash_check "{code}" and the SAME touches' in told              # 2026-11-11: a writer that changed them ran out
    # 2026-11-11 (viewer title issue): a writer took every line shown for a clash; only a test that WILL fail is one
    assert "They are not clashes by themselves" in told and "a line that keeps passing needs nothing" in told
    assert "A test that only might fail, or would fail only with data it does not have" in iw.SYSTEM
    assert "exactly the touches that list was made from" in iw.SubmitIssue.model_json_schema()["properties"]["clash_check"]["description"]
    assert {"touches", "clash_check"} <= set(iw.SubmitIssue.model_json_schema()["properties"])
    assert load_config()["issue_writer"]["turn"]["max_submits"] == 6


# ---- amendment 5: touches too broad to read, Haiku as the writer, the writer's own key -----------------------------

def test_touches_holding_more_old_test_lines_than_can_be_shown_are_refused_with_the_count_per_touch(tmp_path):
    root = touched_repo(tmp_path, tests=iw.HITS_SHOWN)
    (root / "src" / "b.test.js").write_text("'stage' only\n")
    touches = ["'share'", "'stage'", "const H"]
    problems, r = touch_gate(root, touches=touches)
    assert r is None and len(problems) == 1
    assert problems[0].startswith(f"your touches are too broad: the existing tests hold them in {iw.HITS_SHOWN + 1} "
                                  "line(s) in 2 file(s)")
    assert problems[0].split("\n")[1:] == [f"  {touches[0]!r}: 40 line(s) in 1 file(s)",
                                           f"  {touches[1]!r}: 41 line(s) in 2 file(s)",
                                           "  'const H': 0 line(s) in 0 file(s)"]
    assert "clash_check" not in problems[0]
    for code in (iw.hits_code(iw.scan(root, touches)[1]), ""):
        assert touch_gate(root, touches=touches, clash_check=code)[1] is None


def test_forty_old_test_lines_are_still_shown_with_their_code(tmp_path):
    root = touched_repo(tmp_path, tests=iw.HITS_SHOWN)
    problems, r = touch_gate(root)
    assert r is None and "found 40 line(s) in 1 file(s)" in problems[0] and "clash_check" in problems[0]


def test_a_large_file_that_is_no_test_neither_wants_a_code_nor_hides_a_missing_touch_from_the_tests(tmp_path,
                                                                                                  monkeypatch):
    root = touched_repo(tmp_path, tests=0)
    (root / "package-lock.json").write_text("x" * 100)
    monkeypatch.setattr(iw, "SEARCH_MAX_FILE", 50)
    problems, r = touch_gate(root)
    assert problems == [] and r["test_hits"] == 0                  # no clash_check round for the lock file
    assert iw.scan(root, ["'share'"])[2] == ["package-lock.json"]


def test_an_issue_given_back_with_its_clash_list_is_stored_with_one_list(source):
    clash = [{"file": "src/a.test.js", "line": 1, "why": "reads x"}]
    stored = gate(source, clashes=clash)[1]["issue"]
    assert stored.count(iw.CLASH_HEADING) == 1
    for clashes in (clash, [{"file": "src/a.test.js", "line": 2, "why": "reads y"}]):
        again = gate(source, issue=stored, clashes=clashes)[1]["issue"]
        assert again == iw.with_clashes(ISSUE, clashes) + "\n" and again.count(iw.CLASH_HEADING) == 1
    assert gate(source, issue=stored)[1]["issue"] == ISSUE + "\n"   # no clash now: the old list goes too
    assert iw.without_clash_list("a\n- b\n\nc") == "a\n- b\n\nc"      # a list of the writer's own stays



# ---- F51: the reply is plain, short and has at most one question (Atha 2026-11-29: "terlalu teknis") -----------------------------------

@pytest.mark.parametrize("runs, run_example", [(False, False), (True, False), (True, True)])
def test_the_rules_ask_for_a_short_plain_reply_without_technical_words_and_at_most_one_question(runs, run_example):
    text = iw.system_for(runs, run_example)
    for must in ("plain Indonesian for someone who has never read code", "at most five short sentences", "Use NO technical words", "no stderr, exit code, flag, parser, Decimal, CLI, test, harness, module",
                 "no file or function names", "Name an option (for example --top) at most once", "A clash with the old tests is one plain sentence",
                 "ask ONE question and say what you will assume when the person does not answer"):
        assert must in text


def test_the_submit_tool_describes_the_reply_the_same_way():
    d = iw.SubmitIssue.model_json_schema()["properties"]["reply"]["description"]
    assert "five short sentences" in d and "No technical words, no file names; one question at most." in d and str(iw.REPLY_MAX) in d


def test_the_rules_that_the_harness_checks_are_still_there():
    text = iw.SYSTEM
    assert "The issue is in English" in text and "Nothing else changes:" in text and "Environment: <environment>" in text and "EMPTY issue" in text


def test_the_environment_proposer_uses_the_issue_writers_flash_role_and_the_prd_writer_has_its_own():
    """2026-12-06 (Atha: the environment proposer too): `argus env propose` is one small call (800 output tokens, three real calls used 107 to 135 of them for reasoning) on the
    issue writer's flash role; the PRD writer keeps its own role with 64,000 output. The role `issue_writer` (Haiku) is then used by no writer."""
    from router import env_propose
    c = load_config()
    assert c["prd_writer"]["role"] == "prd_writer_flash" and env_propose.ROLE == "issue_writer_flash" == c["issue_writer"]["role"]
    assert c["roles"][env_propose.ROLE]["model"] == "openrouter:deepseek/deepseek-v4.1-flash-1017"
    assert c["prd_writer"]["role"] != env_propose.ROLE and env_propose.MAX_OUTPUT == 800


def test_the_ceiling_and_the_config_agree_and_leave_room_for_a_redraft_and_the_approval():
    """PENDING H61 (Atha 2026-12-10): a Hydrogen draft is $0.23 to $0.39; draft + redraft + the $0.45 the approval needs must fit in a code job's cap."""
    from runner import load_config
    cfg = load_config()
    assert float(cfg["issue_writer"]["code_max_usd"]) == ri.CODE_MAX_USD == 1.50
    assert 0.39 * 2 + 0.45 <= ri.CODE_MAX_USD                                  # two drafts at the dearest measured, then the $0.45 the approval needs


def test_an_issue_given_back_with_the_old_heading_is_stored_with_one_new_block_and_no_old_one(source):
    """H64: a stored issue from before the new heading, given back by the writer, must not keep both."""
    clash = [{"file": "src/a.test.js", "line": 1, "why": "reads x"}]
    old_stored = iw.with_clashes(ISSUE, clash).replace(iw.CLASH_HEADING, iw.OLD_CLASH_HEADING)
    assert iw.OLD_CLASH_HEADING in old_stored and iw.clash_list(old_stored) == clash
    again = gate(source, issue=old_stored, clashes=clash)[1]["issue"]
    assert again == iw.with_clashes(ISSUE, clash) + "\n" and again.count(iw.CLASH_HEADING) == 1 and iw.OLD_CLASH_HEADING not in again
    assert gate(source, issue=old_stored)[1]["issue"] == ISSUE + "\n"
