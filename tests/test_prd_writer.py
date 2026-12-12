"""SPEC_PRD_WRITER PR 2: the PRD writer's turn (codetask/prd_writer.py), the job (router/prd_job.py) and `argus prd new|reply`.
The model is a fake; the money goes through the real LLMCaller ledgers; the repository is a real git repository; the folder
check is the real router.prd.check."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import test_drafter as td  # noqa: E402
import test_issue_writer as tiw  # noqa: E402

from codetask import issue_writer as iw  # noqa: E402
from codetask import prd_writer as pw  # noqa: E402
from models.fake import FakeHTTPError, StrictScriptedChatModel  # noqa: E402
from router import issue as ri  # noqa: E402
from router import job as rj  # noqa: E402
from router import prd as rp  # noqa: E402
from router import prd_job as pj  # noqa: E402
CODE_CAP = float(__import__('runner').load_config()['issue_writer']['code_max_usd'])    # the cap of a queue's code job: a queue's money is items x this (1.00 until 2026-12-10, PENDING H61)
from router import queue as rq  # noqa: E402
from router import stage_data as sd  # noqa: E402
from runner import load_config  # noqa: E402

ENV = tiw.ENV
TOUCH = tiw.TOUCH                       # "export const": in the code of the demo repository, in no test
FIRST = "Bikin dua perubahan: tanggal di kartu, lalu jam"
REPLY = "PRD-nya dua issue: pertama tanggal di kartu, kedua jam di sebelahnya."
PRD = "Goal: the date, then the time, on each card.\n\nThe contract: issue 1 makes `show_date`; issue 2 uses it.\n"


def issue_text(title="Show the date on the card", env=ENV, extra="", clashes=False):
    keep = "" if clashes else " The existing tests keep passing unchanged."
    return "\n".join([title, "", "Each job card shows the date it was made.", "1. `9 Nov` for `2026-11-09`." + extra, "",
                      "Nothing else changes: the list page otherwise." + keep, "",
                      "Tests: the date of each example.", f"Environment: {env}"])


PLAIN = {"title": "Tanggal muncul di kartu", "text": "Setiap kartu pekerjaan menampilkan tanggal pembuatannya.",
         "label": "Kamu akan lihat", "line": "Tanggal seperti 9 Nov di tiap kartu."}       # SPEC_PRD_PLAIN: a full submit carries plain on every item


def item(title="Show the date on the card", touches=(TOUCH,), creates=(), paths=(), fields=(), clashes=(),
         clash_check="", text=None, plain=PLAIN):
    out = {"issue": text or issue_text(title, clashes=bool(clashes) or bool(clash_check)), "paths": list(paths), "fields": list(fields), "touches": list(touches),
           "creates": list(creates), "clashes": list(clashes), "clash_check": clash_check}
    if plain is not None:
        out["plain"] = dict(plain) if isinstance(plain, dict) else plain
    return out


def prd_args(items=None, reply=REPLY, prd_md=PRD, questions=(), notes=None, **extra):
    items = [item("Show the date on the card", creates=["show_date"]),
             item("Show the time next to the date", touches=["show_date"], creates=["show_time"])] if items is None else items
    a = {"reply": reply, "prd_md": prd_md if items else "", "items": items, "questions": list(questions), **extra}
    if notes is not None:
        a["notes"] = notes
    return a


def submit(args=None, id="s"):
    return td.call("SubmitPRD", prd_args() if args is None else args, id)


def cfg_for(repo, **turn):
    c = load_config()
    role = c["prd_writer"]["role"]                                  # the role the PRD writer resolves (prd_writer_flash since 2026-12-06), never the literal name
    c["roles"][role]["model"] = "fake:scripted"
    assert c["roles"][role]["model"].startswith("fake:") and role in c["tools"] and role != c["issue_writer"]["role"]      # the guard: the fake sits on the PRD writer's own role
    c["issue_writer"]["repos"] = {"demo": {"path": str(repo), "environment": ENV}}
    c["prd_writer"]["turn"].update(turn)
    c["prd_writer"]["viewer_repos"] = ["demo"]        # PENDING H8: the test repository is a viewer repository, so the path checks stay on
    return c


class Env:
    def __init__(self, tmp_path, script, **turn):
        self.repo, self.jobs, self.queues = tiw.make_repo(tmp_path), tmp_path / "jobs", tmp_path / "queues"
        self.model = StrictScriptedChatModel(script=list(script))
        self.cfg, self.said = cfg_for(self.repo, **turn), []
        self.deps = rj.Deps(confirm=lambda t: True, get_key=lambda: "unused", isatty=lambda: True,
                            models={self.cfg["prd_writer"]["role"]: self.model}, clock=lambda: "2026-11-16T12:00:00Z",
                            echo=self.said.append)

    def new(self, message=FIRST, **kw):
        return pj.new(repo="demo", message=message, cfg=self.cfg, deps=self.deps, jobs_dir=self.jobs,
                      queues_dir=self.queues, job_id="jp", **kw)

    def reply(self, message="Tambah satu lagi", **kw):
        return pj.reply("jp", message, cfg=self.cfg, deps=self.deps, jobs_dir=self.jobs, queues_dir=self.queues, **kw)

    def job(self):
        return rj.open_job("jp", self.jobs)

    def head(self):
        return subprocess.run(["git", "-C", str(self.repo), "rev-parse", "HEAD"], check=True, capture_output=True,
                              text=True).stdout.strip()

    def move_head(self, name="more.js"):
        (self.repo / "src" / name).write_text("export const MORE = 1\n")
        td.git(self.repo, "add", "-A")
        td.git(self.repo, "commit", "-qm", f"add {name}")

    def prompts(self):
        return ["\n".join(tiw.text(m) for m in c["messages"] if type(m).__name__ == "HumanMessage")
                for c in self.model.calls]

    def rejections(self):
        return list(dict.fromkeys(a for c in self.model.calls for a in tiw.tool_answers(c) if a.startswith("Rejected")))


def folder(job, sid="w1"):
    return pj.folder_of(job, sid)


# ---- the folder a good turn writes ------------------------------------------------------------------------------

def test_a_good_turn_writes_a_folder_that_prd_check_passes(tmp_path):
    env = Env(tmp_path, [submit()])
    job = env.new()
    assert job.data["state"] == pj.AWAITING_HUMAN
    d = folder(job)
    files = rp.read_folder(d)
    assert sorted(files) == ["PRD.md", "issue-1.md", "issue-2.md", "issues.json"]
    found, parsed = rp.check(files, cfg=env.cfg, queues_dir=env.queues, jobs_dir=env.jobs)
    assert [t for lvl, t in found if lvl == rp.BLOCK] == [] and parsed["valid"] is not None
    spec = json.loads(files["issues.json"])
    assert spec["repo"] == "demo" and spec["commit"] == env.job().data["inputs"]["commit"] and spec["max_usd"] == 2 * CODE_CAP
    assert [it["n"] for it in spec["items"]] == [1, 2] and set(spec) == {"repo", "commit", "max_usd", "items"}
    assert {k for it in spec["items"] for k in it} <= {"n", "paths", "fields"}      # touches/creates/clashes stay out
    assert b"show_date" in files["PRD.md"] and files["issue-1.md"].decode().startswith("Show the date on the card")
    turn = job.data["prd_turns"][0]
    assert turn["folder_sha"] == rp.folder_sha(files) and turn["items"] == 2 and turn["creates"] == [["show_date"], ["show_time"]]
    assert turn["touches"] == [[TOUCH], ["show_date"]] and turn["submits"] == 1


def test_approving_the_writers_folder_makes_the_queue_the_gate_checked(tmp_path):
    env = Env(tmp_path, [submit()])
    job = env.new()
    d = folder(job)
    sha = rp.folder_sha(rp.read_folder(d))
    q = rp.approve(str(d), sha[:12], cfg=env.cfg, deps=env.deps, queues_dir=env.queues, jobs_dir=env.jobs)
    assert q["prd"]["sha"] == sha == job.data["prd_turns"][0]["folder_sha"]
    assert rq.derive(q)[0] == rq.PENDING and len(q["items"]) == 2
    for n in (1, 2):                                    # the queue's issue files are the gate-checked texts, stripped
        assert (env.queues / q["id"] / f"issue-{n}.md").read_text() == (d / f"issue-{n}.md").read_text().strip()


def test_no_folder_byte_is_reserialised_between_the_gate_and_the_disk(tmp_path):
    env = Env(tmp_path, [submit()])
    seen = {}
    real = rp.check

    def spy(files, **kw):
        seen.setdefault("files", dict(files))
        return real(files, **kw)
    import router.prd as module
    module.check = spy
    try:
        job = env.new()
    finally:
        module.check = real
    assert {k: v for k, v in rp.read_folder(folder(job)).items()} == seen["files"]


# ---- the model's arguments --------------------------------------------------------------------------------------

@pytest.mark.parametrize("extra", [{"max_usd": 9}, {"commit": "a" * 40}, {"repo": "x"}])
def test_money_commit_and_repo_are_never_the_models_to_set(tmp_path, extra):
    env = Env(tmp_path, [submit(prd_args(**extra)), submit(prd_args())])
    job = env.new()
    assert job.data["state"] == pj.AWAITING_HUMAN and len(env.rejections()) == 1 and "unknown key" in env.rejections()[0]
    assert json.loads((folder(job) / "issues.json").read_text())["max_usd"] == 2 * CODE_CAP


def test_an_unknown_key_in_an_item_or_a_path_is_refused(tmp_path):
    bad_item = prd_args([{**item(), "max_usd": 3}])
    bad_path = prd_args([item(paths=[{"side": "viewer-api", "path": "/api/summary", "extra": 1}])])
    for n, args in enumerate((bad_item, bad_path)):
        env = Env(tmp_path / str(n), [submit(args), submit()])
        env.new()
        assert len(env.rejections()) == 1


def test_more_items_than_the_configured_maximum_are_refused(tmp_path):
    limit = int(load_config()["prd_writer"]["max_items"])
    items = [item(f"Item {n}", creates=[f"name_{n}"]) for n in range(1, limit + 2)]
    env = Env(tmp_path, [submit(prd_args(items)), submit()])
    env.new()
    assert f"at most {limit} issues" in env.rejections()[0]


def test_a_reply_only_writes_no_folder_and_keeps_the_last_one(tmp_path):
    env = Env(tmp_path, [submit(), submit(prd_args([], reply="Sebaiknya satu issue dulu.", questions=["Pakai jam?"]))])
    job = env.new()
    env.reply("Menurut lu gimana?")
    job = env.job()
    assert job.data["state"] == pj.AWAITING_HUMAN and [t["turn"] for t in job.data["prd_turns"]] == ["w1"]
    assert not (folder(job, "w2")).exists() and not (folder(job) / pj.MARK).exists()
    assert job.data["conversation"][-1]["questions"] == ["Pakai jam?"]


def test_a_reply_without_items_may_not_carry_a_prd(tmp_path):
    env = Env(tmp_path, [submit({**prd_args([]), "prd_md": "A PRD with no items"}), submit(prd_args([]))])
    job = env.new()
    assert "carries no prd_md" in env.rejections()[0] and job.data["prd_turns"] == []


@pytest.mark.parametrize("reply", ["placeholder", "Placeholder.", "TODO", "n/a", "ok", "selesai!", "terlalu pendek", "x" * 19])
def test_a_reply_only_that_is_a_placeholder_or_too_short_is_refused_and_the_writer_may_try_again(tmp_path, reply):
    env = Env(tmp_path, [submit(prd_args([], reply=reply)), submit()])
    job = env.new()
    assert "must be a real answer" in env.rejections()[0] and "do not give up" in env.rejections()[0]
    assert job.data["prd_turns"] and job.data["prd_turns"][0]["items"] >= 1          # the second submit, with items, is the one that stood


def test_a_reply_of_exactly_the_minimum_length_passes(tmp_path):
    env = Env(tmp_path, [submit(), submit(prd_args([], reply="x" * 20))])
    env.new()
    env.reply("Ada yang kurang?")
    assert env.job().data["conversation"][-1]["text"] == "x" * 20


def test_a_real_short_reply_only_still_passes(tmp_path):
    env = Env(tmp_path, [submit(), submit(prd_args([], reply="Tidak ada yang perlu diubah."))])
    env.new()
    env.reply("Ada yang kurang?")
    assert env.rejections() == [] or all("must be a real answer" not in r for r in env.rejections())


def test_a_reply_that_is_only_a_placeholder_at_the_last_submit_ends_without_a_finished_turn(tmp_path):
    env = Env(tmp_path, [submit(prd_args([], reply="placeholder"))] * 6)
    job = env.new()
    assert job.data["prd_turns"] == [] and all("must be a real answer" in r for r in env.rejections())


# ---- touches and creates, in order ------------------------------------------------------------------------------

def test_a_touch_an_earlier_item_creates_passes_and_the_same_touch_in_the_wrong_order_does_not(tmp_path):
    reversed_ = prd_args([item("Use it", touches=["show_date"]), item("Make it", creates=["show_date"])])
    env = Env(tmp_path, [submit(reversed_), submit()])
    env.new()
    bounce = env.rejections()[0]
    assert "item 1" in bounce and "occurs in no file" in bounce and "only a LATER item creates it" in bounce


def test_an_item_cannot_excuse_its_own_touch_by_creating_it(tmp_path):
    own = prd_args([item(touches=["show_date"], creates=["show_date"])])
    env = Env(tmp_path, [submit(own), submit()])
    env.new()
    assert "touch 'show_date' occurs in no file" in env.rejections()[0]


def test_creates_match_exactly_never_as_a_substring(tmp_path):
    near = prd_args([item(creates=["show_date_widget"]), item("Two", touches=["show_date"])])
    env = Env(tmp_path, [submit(near), submit()])
    env.new()
    assert "item 2" in env.rejections()[0] and "'show_date'" in env.rejections()[0]


def test_creates_are_stripped(tmp_path):
    ok = prd_args([item(creates=["  show_date  "]), item("Two", touches=["show_date"])])
    env = Env(tmp_path, [submit(ok)])
    job = env.new()
    assert job.data["state"] == pj.AWAITING_HUMAN and env.rejections() == []
    assert job.data["prd_turns"][0]["creates"] == [["show_date"], []]


def test_a_missing_touch_is_refused_even_when_a_file_went_unread(tmp_path, monkeypatch):
    env = Env(tmp_path, [submit(prd_args([item(touches=["no_such_text"])])), submit()])
    monkeypatch.setattr(iw, "SEARCH_MAX_FILE", 30)             # list.js (22 bytes) read, list.test.js (53) unread
    env.new()
    assert "went unread" in env.rejections()[0] and "item 1" in env.rejections()[0]


# ---- the clash check, per item ----------------------------------------------------------------------------------

def code_for(env, *terms):
    found, hits, unread, per = iw.scan(env.repo, list(terms))
    return iw.hits_code(hits)


def test_the_clash_round_trip_per_item(tmp_path):
    env = Env(tmp_path, [])
    a = item("One", touches=["test('id'"], creates=["a_name"], text=issue_text("One", clashes=True))
    b = item("Two", touches=["expect(cell)"], creates=["b_name"], text=issue_text("Two", clashes=True))
    ca, cb = code_for(env, "test('id'"), code_for(env, "expect(cell)")
    assert ca != cb
    clash = [{"file": "src/list.test.js", "line": 2, "why": "reads the cell"}]
    first = prd_args([a, b])
    swapped = prd_args([{**a, "clash_check": cb, "clashes": clash}, {**b, "clash_check": ca, "clashes": clash}])
    good = prd_args([{**a, "clash_check": ca, "clashes": clash}, {**b, "clash_check": cb, "clashes": clash}])
    env.model = StrictScriptedChatModel(script=[submit(first, "s1"), submit(swapped, "s2"), submit(good, "s3")])
    env.deps.models = {env.cfg["prd_writer"]["role"]: env.model}
    job = env.new()
    r = env.rejections()
    assert len(r) == 2 and job.data["state"] == pj.AWAITING_HUMAN and job.data["prd_turns"][0]["submits"] == 3
    assert "item 1" in r[0] and "item 2" in r[0] and ca in r[0] and cb in r[0]          # one message, every item
    assert "item 1" in r[1] and "item 2" in r[1]                                          # a code of another item is refused
    text = (folder(job) / "issue-1.md").read_text()
    assert iw.CLASH_HEADING in text and "src/list.test.js line 2: reads the cell" in text         # the clash list is in the stored text


def test_the_issue_with_its_clash_list_may_not_pass_the_per_issue_limit(tmp_path):
    clash = [{"file": "src/list.test.js", "line": 2, "why": "w" * 290}] * 2
    lim = load_config()["prd_writer"]["item_max"]                 # 5000: the issue alone is under it, the clash list the harness adds takes it over
    long_issue = issue_text(extra=" " + "x" * (lim - 10 - len(issue_text())), clashes=True)
    a = item(text=long_issue, touches=["expect(cell)"], clashes=clash, clash_check=code_for(Env(tmp_path / "q", []), "expect(cell)"))
    env = Env(tmp_path, [submit(prd_args([a])), submit(prd_args([item()]))])
    env.new()
    assert "item 1: the issue with the clash list the harness adds" in env.rejections()[0]


def test_the_issue_style_is_checked_for_every_item(tmp_path):
    bad = prd_args([item(), item("Two", text=issue_text("Two").replace(f"Environment: {ENV}", "Environment: other"))])
    env = Env(tmp_path, [submit(bad), submit()])
    env.new()
    assert "item 2" in env.rejections()[0] and "Environment: pwa_node22" in env.rejections()[0]


# ---- the folder gate is B1's check, on the running code ---------------------------------------------------------

def test_the_gate_is_the_prd_check_that_runs(tmp_path, monkeypatch):
    env = Env(tmp_path, [submit(), submit()])
    calls = []
    real = rp.check

    def blocking(files, **kw):
        calls.append(sorted(files))
        return ([(rp.BLOCK, "a finding of the check")], real(files, **kw)[1]) if len(calls) == 1 else real(files, **kw)
    monkeypatch.setattr(rp, "check", blocking)
    job = env.new()
    assert "a finding of the check" in env.rejections()[0] and job.data["state"] == pj.AWAITING_HUMAN
    assert calls[0] == ["PRD.md", "issue-1.md", "issue-2.md", "issues.json"]


def test_an_undeclared_path_in_an_issue_text_bounces_to_the_model(tmp_path):
    text = issue_text(extra=" Add `GET /scoreboard/models` to the ledger.")
    declared = [{"side": "ledger", "path": "/scoreboard/models", "via_proxy": False}]
    env = Env(tmp_path, [submit(prd_args([item(text=text)])), submit(prd_args([item(text=text, paths=declared)]))])
    job = env.new()
    assert "it is not in this item's paths" in env.rejections()[0] and job.data["state"] == pj.AWAITING_HUMAN
    assert json.loads((folder(job) / "issues.json").read_text())["items"][0]["paths"] == declared


def test_a_field_the_snapshot_does_not_publish_bounces(tmp_path):
    env = Env(tmp_path, [submit(prd_args([item(fields=["JOB_FIELDS.repo"])])), submit()])
    env.new()
    assert "is not published by the snapshot" in env.rejections()[0]


def test_the_submit_limit_ends_the_turn_and_the_job_can_be_replied_to(tmp_path):
    bad = prd_args([item(touches=["no_such_text"])])
    env = Env(tmp_path, [submit(bad, "s1"), submit(bad, "s2"), submit(prd_args(), "s3")], max_submits=2)
    job = env.new()
    assert job.data["state"] == pj.WRITE_FAILED and job.data["prd_turns"] == []
    r = env.rejections()
    assert len(r) == 1 and r[0].startswith("Rejected (1 problem(s)); 1 submit(s) left:")
    env.reply("coba lagi")
    assert env.job().data["state"] == pj.AWAITING_HUMAN


def test_a_repository_state_refusal_inside_the_turn_blocks_it_without_a_rejection(tmp_path, monkeypatch):
    env = Env(tmp_path, [submit()])
    real = pj._repo_state
    calls = []

    def moving(*a, **k):
        calls.append(1)
        if len(calls) > 1:
            raise rj.Refused("--commit is aaaaaaaaaaaa but the repository's HEAD is bbbbbbbbbbbb")
        return real(*a, **k)
    monkeypatch.setattr(pj, "_repo_state", moving)
    monkeypatch.setattr(rp, "check", lambda files, **kw: ([(rp.BLOCK, "x")], {"valid": None}))
    job = env.new()
    assert job.data["state"] == pj.BLOCKED and env.rejections() == [] and len(env.model.calls) == 1
    assert "HEAD is bbbbbbbbbbbb" in json.dumps(job.data["log"])


# ---- before any model call --------------------------------------------------------------------------------------

def test_new_refuses_a_moved_head_or_a_waiting_queue_without_a_job_or_a_model_call(tmp_path):
    env = Env(tmp_path, [submit()])
    q = rq.new(repo="demo", commit=env.head(), max_usd=CODE_CAP, issues=["An issue that is long enough to be one."],
               cfg=env.cfg, deps=env.deps, queues_dir=env.queues, jobs_dir=env.jobs)
    with pytest.raises(rj.Refused, match="not finished"):
        env.new()
    assert not (env.jobs / "jp").exists() and env.model.calls == [] and q["id"]


def test_reply_refuses_when_head_moved_unless_rebased(tmp_path):
    env = Env(tmp_path, [submit(prd_args(notes="old notes")), submit()])
    env.new()
    old = env.job().data["inputs"]["commit"]
    env.move_head()
    with pytest.raises(rj.Refused, match="HEAD is"):
        env.reply("update")
    assert len(env.model.calls) == 1 and env.job().data["state"] == pj.AWAITING_HUMAN
    env.reply("update", rebase=True)
    job = env.job()
    new_head = env.head()
    assert new_head != old and job.data["inputs"]["commit"] == new_head and job.data["state"] == pj.AWAITING_HUMAN
    assert json.loads((folder(job, "w2") / "issues.json").read_text())["commit"] == new_head
    assert "old notes" not in env.prompts()[-1]


def test_a_reply_is_refused_while_a_queue_waits_on_the_repository(tmp_path):
    env = Env(tmp_path, [submit(), submit()])
    job = env.new()
    d = folder(job)
    rp.approve(str(d), rp.folder_sha(rp.read_folder(d)), cfg=env.cfg, deps=env.deps, queues_dir=env.queues, jobs_dir=env.jobs)
    with pytest.raises(rj.Refused, match="not finished"):
        env.reply("one more thing")
    assert len(env.model.calls) == 1


def test_a_turn_starts_only_when_the_whole_turn_cap_of_the_config_is_left_not_an_older_number(tmp_path, monkeypatch):
    """SPEC_PRD_LIMITS_300K: $0.40 is more than the old cap and less than the new one: the CLI refuses it (its own rule, apart from the chat's); the whole cap left starts the turn."""
    env = Env(tmp_path, [submit(), submit()])
    env.new()
    cap = float(env.cfg["prd_writer"]["turn"]["cap_usd"])
    assert 0.30 < 0.40 < cap
    monkeypatch.setattr(rj, "left_usd", lambda job: 0.40)
    with pytest.raises(rj.Refused, match="less than one turn"):
        env.reply("more")
    assert len(env.model.calls) == 1
    monkeypatch.setattr(rj, "left_usd", lambda job: cap)
    env.reply("more")
    assert len(env.model.calls) == 2


def test_a_turn_does_not_start_without_a_whole_turn_left(tmp_path, monkeypatch):
    env = Env(tmp_path, [submit(), submit()])
    env.new()
    monkeypatch.setattr(rj, "left_usd", lambda job: 0.05)
    with pytest.raises(rj.Refused, match="less than one turn"):
        env.reply("more")
    assert len(env.model.calls) == 1


# ---- old folders ------------------------------------------------------------------------------------------------

def test_a_new_turn_marks_the_old_folder_and_approve_refuses_it(tmp_path):
    env = Env(tmp_path, [submit(), submit(prd_args([item("Only one", creates=["only_one"])]))])
    env.new()
    env.reply("Satu aja")
    job = env.job()
    assert (folder(job, "w1") / pj.MARK).exists() and not (folder(job, "w2") / pj.MARK).exists()
    with pytest.raises(rp.Folder):
        rp.read_folder(folder(job, "w1"))
    with pytest.raises(Exception):
        rp.approve(str(folder(job, "w1")), "0" * 12, cfg=env.cfg, deps=env.deps, queues_dir=env.queues, jobs_dir=env.jobs)
    assert rp.read_folder(folder(job, "w2"))["issues.json"]


def test_abandon_marks_every_folder(tmp_path):
    env = Env(tmp_path, [submit()])
    env.new()
    rj.abandon("jp", "no longer wanted", deps=env.deps, jobs_dir=env.jobs)
    job = env.job()
    assert job.data["state"] == pj.ABANDONED and (folder(job) / pj.MARK).exists()
    with pytest.raises(rp.Folder):
        rp.read_folder(folder(job))


def test_a_hand_edited_folder_no_longer_has_the_recorded_sha(tmp_path):
    env = Env(tmp_path, [submit()])
    job = env.new()
    (folder(job) / "issue-1.md").write_text("an issue written by hand\n")
    assert rp.folder_sha(rp.read_folder(folder(job))) != job.data["prd_turns"][0]["folder_sha"]


def test_a_crash_between_the_folder_and_the_move_leaves_one_valid_folder(tmp_path, monkeypatch):
    env = Env(tmp_path, [submit()])
    real = pj.mark_superseded

    def crash(job, keep=None):
        raise KeyboardInterrupt("cut off after the folder was written")
    monkeypatch.setattr(pj, "mark_superseded", crash)
    with pytest.raises(KeyboardInterrupt):
        env.new()
    monkeypatch.setattr(pj, "mark_superseded", real)
    assert env.job().data["state"] == pj.WRITING and folder(env.job()).is_dir()
    rj.resume("jp", cfg=env.cfg, deps=env.deps, jobs_dir=env.jobs)
    job = env.job()
    assert job.data["state"] == pj.AWAITING_HUMAN and len(env.model.calls) == 1             # no second turn was bought
    assert sorted(p.name for p in job.dir.glob("prd-*")) == ["prd-w1"]
    assert len(job.data["prd_turns"]) == 1 and rp.folder_sha(rp.read_folder(folder(job))) == job.data["prd_turns"][0]["folder_sha"]


# ---- kinds, status, snapshot ------------------------------------------------------------------------------------

def test_the_issue_and_prd_commands_refuse_each_others_jobs(tmp_path):
    env = Env(tmp_path, [submit()])
    env.new()
    with pytest.raises(rj.Refused, match="not an issue job"):
        ri.reply("jp", "x", cfg=env.cfg, deps=env.deps, jobs_dir=env.jobs)
    with pytest.raises(rj.Refused):
        ri.start("jp", sha="0" * 12, cfg=env.cfg, deps=env.deps, jobs_dir=env.jobs)
    other = tiw.Env(tmp_path / "other", [tiw.SUBMIT])
    other.new()
    with pytest.raises(rj.Refused, match="not a PRD job"):
        pj.reply("ji", "x", cfg=other.cfg, deps=other.deps, jobs_dir=other.jobs, queues_dir=tmp_path / "q")


def test_status_names_the_check_line_the_touches_and_the_creates(tmp_path):
    env = Env(tmp_path, [submit()])
    job = env.new()
    text = rj.status("jp", jobs_dir=env.jobs)
    assert f"argus prd check {folder(job)}" in text and "(prd)" in text
    assert "issue 1 'Show the date on the card': touches ['export const']; creates ['show_date']; 0 clash(es)" in text
    assert "issue 2 'Show the time next to the date': touches ['show_date']; creates ['show_time']" in text and REPLY in text
    assert f"proposed queue money ${2 * CODE_CAP:.2f}" in text and f"read: {folder(job).resolve()}/PRD.md" in text


def test_the_public_snapshot_publishes_state_and_money_never_the_texts(tmp_path):
    env = Env(tmp_path, [submit(prd_args(notes="private notes about the repository"))])
    job = env.new()
    raw = json.loads(job.file.read_text())
    assert {e["what"] for e in raw["log"]} <= sd.LOG_WHAT
    published = json.dumps(sd.project_job(raw, "jp"))
    for secret in (FIRST, REPLY, "private notes", "show_date", "Show the date on the card", "prd_turns", "contract"):
        assert secret not in published
    assert json.loads(published)["kind"] == "prd" and json.loads(published).get("title") is None


def test_the_tool_set_is_the_read_only_one_plus_the_submit(tmp_path):
    env = Env(tmp_path, [submit()])
    env.new()
    assert {t.__name__ for t in env.model.bound_tools} == {"ListFiles", "SearchFiles", "ReadFile", "SubmitPRD"}


def test_the_second_turn_carries_the_previous_folder_and_the_notes(tmp_path):
    env = Env(tmp_path, [submit(prd_args(notes="where things live")), submit()])
    env.new()
    env.reply("Ubah urutannya")
    p = env.prompts()[-1]
    assert "where things live" in p and "Show the time next to the date" in p and "PRD.md:" in p and "At most 15 issues" in p


# ---- the CLI ----------------------------------------------------------------------------------------------------

def test_the_prd_subcommands_dispatch_each_their_own_way():
    import argus
    ap = argus.build_parser() if hasattr(argus, "build_parser") else None
    src = Path(argus.__file__).read_text()
    assert 'o.prd_cmd in ("new", "reply")' in src and 'if o.prd_cmd != "approve"' in src
    if ap is not None:
        for argv in (["prd", "new", "--repo", "demo", "--message", "m"], ["prd", "reply", "jp", "--message", "m", "--rebase"],
                     ["prd", "check", "d"], ["prd", "approve", "d", "--sha", "a" * 12]):
            assert ap.parse_args(argv).cmd == "prd"


def test_a_reply_is_refused_from_a_state_that_does_not_wait_for_the_human(tmp_path):
    env = Env(tmp_path, [submit()])
    env.new()
    rj.abandon("jp", "no longer wanted", deps=env.deps, jobs_dir=env.jobs)
    with pytest.raises(rj.Refused, match="is ABANDONED"):
        env.reply("one more")
    assert len(env.model.calls) == 1


def test_the_first_turn_is_blocked_without_a_model_call_when_less_than_a_turn_is_left(tmp_path, monkeypatch):
    env = Env(tmp_path, [submit()])
    monkeypatch.setattr(rj, "left_usd", lambda job: 0.05)
    job = env.new()
    assert job.data["state"] == pj.BLOCKED and env.model.calls == [] and "budget" in json.dumps(job.data["log"])


def test_the_chat_names_a_prd_job_and_shows_nothing_of_it(tmp_path):
    from router import chat_actions as ca
    env = Env(tmp_path, [submit()])
    job = env.new()
    ids = "j20261116_120000_abcd"
    raw = json.loads(job.file.read_text())
    (env.jobs / ids).mkdir()
    (env.jobs / ids / "job.json").write_text(json.dumps({**raw, "job": ids}))
    acts = ca.Actions(env.jobs, env.cfg, state=tmp_path / "state")
    assert acts.decision(ids) == {"id": ids, "kind": "prd", "state": pj.AWAITING_HUMAN}


def test_money_of_a_prd_job_is_its_own_total_in_the_scoreboard(tmp_path, monkeypatch):
    import scoreboard as sb
    env = Env(tmp_path, [submit()])
    env.new()
    monkeypatch.setattr(sb, "runs_spent_nano", lambda runs, stages: 2_500_000_000)
    got = sb.build(env.jobs)
    assert got["usd_prd_jobs"] == 2.5 and got["usd_code_jobs"] == 0 and got["usd_research_jobs"] == 0


def test_the_issues_together_may_not_pass_the_total_limit(tmp_path):
    def big(n):
        return item(f"Item {n}", creates=[f"name_{n}"], text=issue_text(f"Item {n}", extra=" " + "x" * 3400))
    count = pw.TOTAL_MAX // 3400 + 1                      # just over the total limit, and not over max_items
    assert count <= int(load_config()["prd_writer"]["max_items"])
    items = [big(n) for n in range(1, count + 1)]
    env = Env(tmp_path, [submit(prd_args(items)), submit(prd_args(items[:2]))])
    env.new()
    assert "the issues together have" in env.rejections()[0] and f"more than {pw.TOTAL_MAX}" in env.rejections()[0]


def test_notes_cannot_close_their_own_data_block(tmp_path):
    env = Env(tmp_path, [submit(prd_args(notes="a >>> b")), submit(prd_args(notes="fine"))])
    env.new()
    assert "notes must not contain" in env.rejections()[0]


@pytest.mark.parametrize("message", ["", "   ", "x" * 4001, "bad\x00char"])
def test_the_first_and_the_next_message_are_screened(tmp_path, message):
    env = Env(tmp_path, [submit(), submit()])
    with pytest.raises(rj.Refused, match="nothing was started"):
        env.new(message)
    assert env.model.calls == [] and not (env.jobs / "jp").exists()
    env.new()
    with pytest.raises(rj.Refused, match="nothing was started"):
        env.reply(message)
    assert len(env.model.calls) == 1


def test_the_human_message_is_on_disk_before_its_turn_starts(tmp_path, monkeypatch):
    env = Env(tmp_path, [submit(), submit()])
    env.new()

    def cut_off(*a, **k):
        raise KeyboardInterrupt("cut off at the start of the turn")
    monkeypatch.setattr(pj, "_turn", cut_off)
    with pytest.raises(KeyboardInterrupt):
        env.reply("Pesan yang tidak boleh hilang")
    job = env.job()
    assert job.data["state"] == pj.WRITING and job.data["conversation"][-1]["text"] == "Pesan yang tidak boleh hilang"


# ---- review fixes: the gate never raises, resume, rebase, the post-run check, the measure --------------------------

MALFORMED = [
    {"touches": 5}, {"touches": True}, {"touches": {"a": 1}}, {"touches": [5]}, {"creates": 5}, {"creates": [["x"]]},
    {"clashes": "x"}, {"clashes": [5]}, {"clashes": [{"file": "a\x00b", "line": 1, "why": "w"}]},
    {"clashes": [{"file": "src/list.js", "line": 1, "why": "w", "extra": 1}]}, {"paths": "x"}, {"paths": [{"side": 1}]},
    {"fields": [{}]}, {"issue": 5}, {"issue": ["x"]}]


@pytest.mark.parametrize("bad", MALFORMED, ids=[json.dumps(b)[:40] for b in MALFORMED])
def test_malformed_arguments_bounce_and_never_stop_the_turn(tmp_path, bad):
    env = Env(tmp_path, [submit(prd_args([{**item(), **bad}])), submit()])
    job = env.new()
    assert job.data["state"] == pj.AWAITING_HUMAN and len(env.rejections()) == 1
    assert job.data["stages"]["w1"]["rejections"]


@pytest.mark.parametrize("bad", [[5], [None], ["x"], [{"issue": None}], "x", 5])
def test_malformed_items_bounce_too(tmp_path, bad):
    env = Env(tmp_path, [submit(prd_args(bad)), submit()])
    assert env.new().data["state"] == pj.AWAITING_HUMAN and len(env.rejections()) == 1


def test_an_exception_inside_the_gate_comes_back_as_a_rejection(tmp_path, monkeypatch):
    env = Env(tmp_path, [submit(), submit()])
    real = pw.items_gate
    calls = []

    def boom(*a, **k):
        calls.append(1)
        if len(calls) == 1:
            raise RecursionError("deep")
        return real(*a, **k)
    monkeypatch.setattr(pw, "items_gate", boom)
    assert env.new().data["state"] == pj.AWAITING_HUMAN and "malformed (RecursionError)" in env.rejections()[0]


def test_via_proxy_null_is_the_same_as_absent(tmp_path):
    path = {"side": "viewer-api", "path": "/api/summary", "via_proxy": None}
    text = issue_text(extra=" It reads `GET /api/summary`.")
    env = Env(tmp_path, [submit(prd_args([item(text=text, paths=[path])]))])
    job = env.new()
    assert env.rejections() == [] and json.loads((folder(job) / "issues.json").read_text())["items"][0]["paths"] == [
        {"side": "viewer-api", "path": "/api/summary"}]


def test_a_very_long_path_is_refused(tmp_path):
    env = Env(tmp_path, [submit(prd_args([item(paths=[{"side": "viewer-api", "path": "/api/" + "a" * 300}])])), submit()])
    env.new()
    assert "at most 200 characters" in env.rejections()[0]


def test_the_issue_limit_counts_the_newline_the_queue_counts(tmp_path):
    """prd_writer.item_max (5000 since 2026-12-06): the writer's gate and the queue's check are the same number, and both count the newline the stored issue ends with."""
    lim = load_config()["prd_writer"]["item_max"]
    assert lim == 5000
    for length, ok in ((lim - 1, True), (lim, False)):
        text = issue_text(extra=" " + "x" * (length - len(issue_text()) - 1))
        assert len(text) == length
        env = Env(tmp_path / str(length), [submit(prd_args([item(text=text)])), submit()])
        env.new()
        assert (env.rejections() == []) is ok
        if not ok:
            assert f"item 1: the issue with the clash list the harness adds has {lim + 1} characters, 1 more than {lim}: cut at least 1 characters" in env.rejections()[0]


def test_the_queue_refuses_an_issue_over_item_max_and_takes_one_at_it(tmp_path):
    cfg = load_config()
    assert rq.item_max(cfg) == pj.item_max(cfg) == 5000
    for n, ok in ((5000, True), (5001, False)):
        got = None
        try:
            rq.validate_new(repo="demo", commit="0" * 40, max_usd=CODE_CAP, issues=["x" * n], cfg={**cfg, "issue_writer": {**cfg["issue_writer"], "repos": {"demo": {"path": str(tmp_path), "environment": ENV}}}},
                            queues_dir=tmp_path / "q", jobs_dir=tmp_path / "j")
        except Exception as e:
            got = str(e)
        assert (got is None or "issue 1:" not in got) is ok, got
        if not ok:
            assert "issue 1:" in got and "5000" in got


def test_item_max_must_be_a_whole_number_in_the_contracts_bounds():
    cfg = load_config()
    for bad in (999, 8001, 4999.5, True, "5000", None):
        c = json.loads(json.dumps(cfg))
        c["prd_writer"]["item_max"] = bad
        with pytest.raises(rj.Refused, match="item_max"):
            rq.item_max(c)
    for good in (1000, 8000):
        c = json.loads(json.dumps(cfg))
        c["prd_writer"]["item_max"] = good
        assert rq.item_max(c) == good
    c = json.loads(json.dumps(cfg))
    del c["prd_writer"]["item_max"]
    assert rq.item_max(c) == int(c["issue_writer"]["message_max"])                  # a config without the key keeps the old bound


def test_the_folder_check_reads_a_legal_issue_of_the_largest_size(tmp_path):
    """prd.py read at 4000 * 4 + 64 bytes: a 5000-character issue of 4-byte characters (and up to the contract's 8000) must be read whole."""
    assert rp.PRD_ITEM_READ == 8000 * 4 + 64


def test_a_refused_item_says_by_how_many_characters_to_cut(tmp_path):
    over = 137
    text = issue_text(extra=" " + "x" * (5000 - len(issue_text()) - 1 + over))
    env = Env(tmp_path, [submit(prd_args([item(text=text)])), submit()])
    env.new()
    r = env.rejections()[0]
    assert f"has {5000 + over + 1} characters, {over + 1} more than 5000: cut at least {over + 1} characters" in r


def test_the_total_refusal_names_the_excess_and_the_lengths_and_no_issue_text(tmp_path):
    count = pw.TOTAL_MAX // 3400 + 1
    secret = "ZQXJ-UNIQUE-ISSUE-WORDS"
    items = [item(f"Item {n}", creates=[f"name_{n}"], text=issue_text(f"Item {n}", extra=" " + secret + " " + "x" * 3400)) for n in range(1, count + 1)]
    env = Env(tmp_path, [submit(prd_args(items)), submit(prd_args(items[:1]))])
    env.new()
    r = env.rejections()[0]
    total = int(r.split("have ")[1].split(" ")[0])
    over = total - pw.TOTAL_MAX
    assert over > 0 and f"{over} more than {pw.TOTAL_MAX}: cut at least {over} characters, and aim for at most 43200 (cut about {total - 43200})" in r
    assert "lengths now are item 1: " in r and f"item {count}: " in r and secret not in r and "at least " + str(total) not in r
    assert "(text " in r and ", examples 0, clashes 0)" in r                # numbers only: the parts of each stored issue


def test_an_item_refused_by_its_own_gate_is_not_measured_and_the_total_is_a_floor(tmp_path):
    count = pw.TOTAL_MAX // 3400 + 1
    items = [item(f"Item {n}", creates=[f"name_{n}"], text=issue_text(f"Item {n}", extra=" " + "x" * 3400)) for n in range(1, count + 1)]
    items[1]["touches"] = ["no_such_name_anywhere_in_the_repo"]
    env = Env(tmp_path, [submit(prd_args(items)), submit(prd_args(items[:1]))])
    env.new()
    big = [r for r in env.rejections()[0].split("\n") if "the issues together have" in r]
    assert big and "have at least " in big[0] and "item 2: not measured (refused above)" in big[0]


def test_the_prompt_names_the_numbers_it_enforces(tmp_path):
    for runs in (False, True):
        text = pw.system_for(runs, False, 5000)
        assert "48000" in text and "43200" in text and "counted as stored" in text and "5000" in text and "4000" not in text.replace("14000", "").replace("44000", "").replace(f"stay under {pw.PLAIN_TOTAL_MAX} ", "")
        assert f"(at most {pw.PLAIN_TITLE_MAX} characters)" in text and f"(at most {pw.PLAIN_TEXT_MAX})" in text and f"(at most {pw.PLAIN_LINE_MAX})" in text   # SPEC_PRD_PLAIN: the plain limits too
        assert f"stay under {pw.PLAIN_TOTAL_MAX} characters" in text and all(l in text for l in pw.PLAIN_LABELS)
    assert "7777" in pw.system_for(True, False, 7777) and "7777" in pw.system_for(False, False, 7777)


def test_the_real_config_gives_the_prd_writer_its_own_flash_role_with_room_and_time():
    c = load_config()
    role = c["prd_writer"]["role"]
    r = c["roles"][role]
    assert role == "prd_writer_flash" and r["model"] == "gemini:gemini-4-hydrogen" and "fallback_models" not in r          # Atha 2026-12-10; rollback in the config comment
    assert r["params"] == {"thinking_level": "medium"}
    assert r["max_output_tokens"] == 64000 and r["timeout_s"] >= r["max_output_tokens"] / 145            # a whole reply at the measured 145 tokens a second
    assert c["tools"][role] == c["tools"]["issue_writer"] == ["list_files", "search_files", "read_file", "run_example"]
    assert c["roles"]["issue_writer_flash"]["max_output_tokens"] == 32000                                   # the issue writer's turn cap ($0.10) cannot take two worst cases at 64,000
    lim = iw.settings(rj.stage_config(c, c["prd_writer"]["turn"]["cap_usd"]), "prd_writer")
    assert lim["max_input_tokens"] == 300000 and lim["attempt_usd"] <= c["prd_writer"]["turn"]["cap_usd"]
    ri._preflight(c, c["prd_writer"]["max_usd"], "prd_writer")


def test_the_gate_checks_with_the_queues_and_jobs_directories_it_was_given(tmp_path, monkeypatch):
    env = Env(tmp_path, [submit()])
    seen = []
    real = rp.check
    monkeypatch.setattr(rp, "check", lambda files, **kw: seen.append(kw) or real(files, **kw))
    env.new()
    assert seen and all(kw["queues_dir"] == env.queues and kw["jobs_dir"] == env.jobs for kw in seen)


def test_resume_uses_the_queues_directory_the_job_was_made_with_and_asks_the_repository_first(tmp_path, monkeypatch):
    env = Env(tmp_path, [submit()])
    monkeypatch.setattr(pj, "mark_superseded", lambda job, keep=None: (_ for _ in ()).throw(KeyboardInterrupt("cut off")))
    with pytest.raises(KeyboardInterrupt):
        env.new()
    monkeypatch.undo()
    assert env.job().data["queues_dir"] == str(env.queues)
    seen = []
    real = rp.check
    monkeypatch.setattr(rp, "check", lambda files, **kw: seen.append(kw["queues_dir"]) or real(files, **kw))
    env.move_head("moved.js")
    with pytest.raises(rj.Refused, match="HEAD is"):                      # the preflight, before any key or money
        rj.resume("jp", cfg=env.cfg, deps=env.deps, jobs_dir=env.jobs)
    assert env.job().data["state"] == pj.WRITING and len(env.model.calls) == 1


def test_resume_replays_with_the_stored_queues_directory(tmp_path, monkeypatch):
    env = Env(tmp_path, [submit()])
    monkeypatch.setattr(pj, "mark_superseded", lambda job, keep=None: (_ for _ in ()).throw(KeyboardInterrupt("cut off")))
    with pytest.raises(KeyboardInterrupt):
        env.new()
    monkeypatch.undo()
    seen = []
    real = rp.check
    monkeypatch.setattr(rp, "check", lambda files, **kw: seen.append(kw["queues_dir"]) or real(files, **kw))
    rj.resume("jp", cfg=env.cfg, deps=env.deps, jobs_dir=env.jobs)
    assert seen and set(seen) == {env.queues}


def test_a_rebased_job_without_a_new_folder_says_so_and_marks_the_old_one(tmp_path):
    env = Env(tmp_path, [submit(), submit(prd_args([], reply="Belum jelas."))])
    env.new()
    env.move_head()
    env.reply("update", rebase=True)
    job = env.job()
    assert (folder(job) / pj.MARK).exists()
    text = rj.status("jp", jobs_dir=env.jobs)
    assert "no folder for this commit yet" in text and "argus prd check" not in text
    assert "OLDER commit" in env.prompts()[-1]


def test_a_folder_that_no_longer_passes_the_check_is_never_written(tmp_path, monkeypatch):
    env = Env(tmp_path, [submit()])
    real = rp.check
    calls = []

    def later_blocks(files, **kw):
        calls.append(1)
        found, parsed = real(files, **kw)
        return (found + [(rp.BLOCK, "the world moved")], parsed) if len(calls) > 1 else (found, parsed)
    monkeypatch.setattr(rp, "check", later_blocks)
    job = env.new()
    assert job.data["state"] == pj.WRITE_FAILED and not folder(job).exists() and "the world moved" in json.dumps(job.data["log"])
    assert job.data["prd_turns"] == []


def test_abandon_marks_the_folders_before_it_moves(tmp_path, monkeypatch):
    env = Env(tmp_path, [submit()])
    job = env.new()
    real = rj.Job.move

    def cut(self, new, deps, **why):
        if new == pj.ABANDONED:
            raise KeyboardInterrupt("cut off at the move")
        return real(self, new, deps, **why)
    monkeypatch.setattr(rj.Job, "move", cut)
    with pytest.raises(KeyboardInterrupt):
        rj.abandon("jp", "no longer wanted", deps=env.deps, jobs_dir=env.jobs)
    assert (folder(job) / pj.MARK).exists() and env.job().data["state"] == pj.AWAITING_HUMAN


def test_the_stage_records_what_the_gate_refused_by_kind(tmp_path):
    env = Env(tmp_path, [])
    a = item("One", touches=["expect(cell)"], creates=["a_name"], text=issue_text("One", clashes=True))
    code = code_for(env, "expect(cell)")
    clash = [{"file": "src/list.test.js", "line": 2, "why": "reads the cell"}]
    blocked = {**item("Two", fields=["JOB_FIELDS.repo"])}
    env.model = StrictScriptedChatModel(script=[
        submit(prd_args([a]), "s1"), submit(prd_args([{**a, "clash_check": code, "clashes": clash}, blocked]), "s2"),
        submit(prd_args([{**a, "clash_check": code, "clashes": clash}]), "s3")])
    env.deps.models = {env.cfg["prd_writer"]["role"]: env.model}
    job = env.new()
    assert job.data["stages"]["w1"]["rejections"] == {"clash_check": 1, "folder_check": 1}
    assert job.data["prd_turns"][0]["rejections"] == {"clash_check": 1, "folder_check": 1}


def test_a_reply_only_and_a_failed_turn_record_their_rejections_too(tmp_path):
    bad = prd_args([item(touches=["no_such_text"])])
    env = Env(tmp_path, [submit(bad, "s1"), submit(bad, "s2")], max_submits=2)
    job = env.new()
    assert job.data["state"] == pj.WRITE_FAILED and job.data["stages"]["w1"]["rejections"] == {"other": 2}


def test_a_cut_off_or_overfull_reply_ends_the_turn_and_the_job_stays_replyable(tmp_path):
    from models.fake import reply as fake_reply
    cut = fake_reply("", tool_calls=[{"name": "SubmitPRD", "args": prd_args(), "id": "s"}], stop_reason="max_tokens")
    env = Env(tmp_path, [cut, submit()])
    job = env.new()
    assert job.data["state"] == pj.WRITE_FAILED and "output_truncated" in json.dumps(job.data["log"])
    env.reply("coba lagi")
    assert env.job().data["state"] == pj.AWAITING_HUMAN
    env2 = Env(tmp_path / "ctx", [submit(), submit()], max_input_tokens=50)
    job2 = env2.new()
    assert job2.data["state"] == pj.WRITE_FAILED and "context_limit" in json.dumps(job2.data["log"])


@pytest.mark.parametrize("state", [pj.WRITING, pj.BLOCKED])
def test_a_reply_is_refused_while_writing_or_blocked(tmp_path, state):
    env = Env(tmp_path, [submit()])
    env.new()
    job = env.job()
    job.data["state"] = state
    job.save()
    with pytest.raises(rj.Refused, match=f"is {state}"):
        env.reply("more")


def test_an_unpriced_model_is_refused_before_a_job_exists(tmp_path):
    env = Env(tmp_path, [submit()])
    env.cfg["roles"]["prd_role"] = {**env.cfg["roles"]["issue_writer"], "model": "openrouter:anthropic/model-nobody-priced"}
    env.cfg["prd_writer"]["role"] = "prd_role"
    with pytest.raises(rj.Refused, match="prd writer"):
        env.new()
    assert not (env.jobs / "jp").exists() and env.model.calls == []


def test_a_damaged_job_json_is_refused_not_half_read(tmp_path):
    env = Env(tmp_path, [submit(), submit()])
    env.new()
    job = env.job()
    job.data["prd_turns"] = [{"turn": 5}]
    job.save()
    with pytest.raises(rj.Refused, match="not a PRD job's"):
        env.reply("more")
    job.data["prd_turns"], job.data["inputs"], job.data["state"] = [], {"repo": 1}, pj.WRITING
    job.save()
    with pytest.raises(rj.Refused, match="not a PRD job's"):
        rj.resume("jp", cfg=env.cfg, deps=env.deps, jobs_dir=env.jobs)


def test_the_proposed_money_never_falls_below_one_jobs_cap(tmp_path):
    env = Env(tmp_path, [submit()])
    env.cfg["issue_writer"]["code_max_usd"] = 0.125
    assert pj.max_usd_for(env.cfg, 1) == 0.125 and pj.max_usd_for(env.cfg, 40) == rq.QUEUE_MAX_USD


def test_the_chat_lists_a_prd_job_neither_as_an_issue_nor_in_the_public_log(tmp_path):
    from router import chat_actions as ca
    env = Env(tmp_path, [submit()])
    job = env.new()
    ids = "j20261116_120001_abcd"
    (env.jobs / ids).mkdir()
    (env.jobs / ids / "job.json").write_text(json.dumps({**json.loads(job.file.read_text()), "job": ids}))
    assert ca.Actions(env.jobs, env.cfg, state=tmp_path / "state").read_issue(ids) is None
    published = sd.project_job(json.loads(job.file.read_text()), "jp")
    assert all(set(e) <= set(sd.LOG_FIELDS) for e in published["log"])


def test_a_clash_with_an_unknown_key_or_a_nul_in_its_file_is_refused_for_what_it_is(tmp_path):
    base = {"file": "src/list.test.js", "line": 2, "why": "reads the cell"}
    env = Env(tmp_path / "a", [submit(prd_args([item(clashes=[{**base, "extra": 1}])])), submit()])
    env.new()
    assert "clash 1: unknown key(s) 'extra'" in env.rejections()[0]
    env = Env(tmp_path / "b", [submit(prd_args([item(clashes=[{**base, "file": "src/a\x00b"}])])), submit()])
    env.new()
    assert "is not a file of the repository" in env.rejections()[0] and "malformed" not in env.rejections()[0]


# ---- the writer is told the rules the gate enforces (pilot 2 wasted two submits on an unwritten 80-character limit) ----

def test_the_prompt_and_the_schema_state_the_touch_and_creates_rules():
    fields = pw.Item.model_fields
    span = f"{iw.TOUCH_MIN} to {iw.TOUCH_MAX} characters"
    assert span in fields["touches"].description and span in fields["creates"].description
    assert pw.SYSTEM.count(span) == 2                                    # once for touches, once for creates
    assert f"1 to {iw.TOUCHES_MAX} texts" in pw.SYSTEM and f"1 to {iw.TOUCHES_MAX} texts" in fields["touches"].description
    assert f"at most {pw.CREATES_MAX}" in pw.SYSTEM and f"At most {pw.CREATES_MAX}" in fields["creates"].description
    assert "EXACTLY" in pw.SYSTEM and "character for character" in fields["touches"].description
    assert "not by substring" in pw.SYSTEM
    assert "never a signature" in pw.SYSTEM and "never a whole function signature" in pw.SYSTEM
    assert "never a whole" in fields["touches"].description and "never a signature" in fields["creates"].description
    assert "ONE line" in pw.SYSTEM and "one line" in fields["creates"].description and "ONE line" in fields["touches"].description
    assert "a longer text is refused" in pw.SYSTEM


HINT = "that an earlier item creates"


def test_a_touch_that_contains_a_created_name_is_told_which_string_to_write(tmp_path):
    wrong = prd_args([item(creates=["show_date"]), item("Two", touches=["def show_date(entries, week=None):"])])
    env = Env(tmp_path, [submit(wrong), submit()])
    env.new()
    bounce = env.rejections()[0]
    assert "item 2" in bounce and f"the 'show_date' {HINT}" in bounce and "exactly as that string" in bounce


def test_the_longest_created_name_inside_the_touch_is_the_one_named(tmp_path):
    # both names stand in the touch as whole words; the shortest is not the first alphabetically either
    wrong = prd_args([item(creates=["abc", "xyz_long"]), item("Two", touches=["foo(abc, xyz_long)"])])
    env = Env(tmp_path, [submit(wrong), submit()])
    env.new()
    assert f"the 'xyz_long' {HINT}" in env.rejections()[0]


def test_a_name_that_is_only_part_of_a_longer_word_is_not_inside(tmp_path):
    wrong = prd_args([item(creates=["show", "show_date"]), item("Two", touches=["def show_date(x):"])])
    env = Env(tmp_path, [submit(wrong), submit()])
    env.new()
    assert f"the 'show_date' {HINT}" in env.rejections()[0]


def test_a_name_only_a_later_item_creates_is_not_offered_as_the_near_one(tmp_path):
    wrong = prd_args([item("One", creates=["other_name"]), item("Two", touches=["def show_date(x):"]),
                      item("Three", creates=["show_date"])])
    env = Env(tmp_path, [submit(wrong), submit()])
    env.new()
    assert HINT not in env.rejections()[0]


def test_a_touch_inside_a_created_name_is_told_too_with_the_shortest_such_name(tmp_path):
    wrong = prd_args([item(creates=["show_date_widget", "show_date_widget_extra"]), item("Two", touches=["show_date"])])
    env = Env(tmp_path, [submit(wrong), submit()])
    env.new()
    assert f"the 'show_date_widget' {HINT}" in env.rejections()[0]


def test_a_padded_touch_gets_the_hint(tmp_path):
    wrong = prd_args([item(creates=["show_date"]), item("Two", touches=["  def show_date(x):  "])])
    env = Env(tmp_path, [submit(wrong), submit()])
    env.new()
    assert f"the 'show_date' {HINT}" in env.rejections()[0]


def test_a_padded_abbreviation_gets_the_hint_too(tmp_path):
    wrong = prd_args([item(creates=["show_date_widget"]), item("Two", touches=["  show_date  "])])
    env = Env(tmp_path, [submit(wrong), submit()])
    env.new()
    assert f"the 'show_date_widget' {HINT}" in env.rejections()[0]


def test_a_short_created_name_does_not_claim_an_unrelated_typo(tmp_path):
    wrong = prd_args([item(creates=["id"]), item("Two", touches=["grid_widht"])])
    env = Env(tmp_path, [submit(wrong), submit()])
    env.new()
    bounce = env.rejections()[0]
    assert "touch 'grid_widht' occurs in no file" in bounce and HINT not in bounce


def test_a_very_short_touch_does_not_match_inside_a_longer_name(tmp_path):
    wrong = prd_args([item(creates=["show_date_widget"]), item("Two", touches=["how"])])
    env = Env(tmp_path, [submit(wrong), submit()])
    env.new()
    assert HINT not in env.rejections()[0]


def test_the_hint_is_worded_as_a_condition_not_an_order(tmp_path):
    wrong = prd_args([item(creates=["show_date"]), item("Two", touches=["def show_date(x):"])])
    env = Env(tmp_path, [submit(wrong), submit()])
    env.new()
    assert "(if you mean the 'show_date' that an earlier item creates, write the touch exactly as that string" in env.rejections()[0]


def test_a_name_that_only_a_later_item_creates_still_gets_the_later_hint_not_the_near_one(tmp_path):
    wrong = prd_args([item("One", creates=["show_date_widget"]), item("Two", touches=["show_date"]),
                      item("Three", creates=["show_date"])])
    env = Env(tmp_path, [submit(wrong), submit()])
    env.new()
    bounce = env.rejections()[0]
    assert "only a LATER item creates it" in bounce and HINT not in bounce


def test_no_creates_hint_when_nothing_resembles_the_touch(tmp_path):
    wrong = prd_args([item(creates=["show_date"]), item("Two", touches=["no_such_text"])])
    env = Env(tmp_path, [submit(wrong), submit()])
    env.new()
    assert HINT not in env.rejections()[0]


def test_the_hint_names_only_earlier_creates_not_the_items_own(tmp_path):
    wrong = prd_args([item(touches=["def own_name(x):"], creates=["own_name"])])
    env = Env(tmp_path, [submit(wrong), submit()])
    env.new()
    assert HINT not in env.rejections()[0]


def test_a_too_long_touch_gets_the_length_message_and_no_hint(tmp_path):
    long_touch = "show_date" + " " + "x" * 71                          # 81 characters, the pilot's first failure
    assert len(long_touch) == 81
    wrong = prd_args([item(creates=["show_date"]), item("Two", touches=[long_touch])])
    env = Env(tmp_path, [submit(wrong), submit()])
    env.new()
    bounce = env.rejections()[0]
    assert "has 81 characters, more than 80" in bounce and HINT not in bounce


def test_a_touch_found_in_todays_code_gets_no_rejection_and_no_hint(tmp_path):
    ok = prd_args([item(creates=["export"]), item("Two", touches=["export const"])])
    env = Env(tmp_path, [submit(ok)])
    env.new()
    assert env.rejections() == []


def test_the_hint_also_comes_with_the_unread_files_message(tmp_path, monkeypatch):
    wrong = prd_args([item(creates=["show_date"]), item("Two", touches=["def show_date(x):"])])
    env = Env(tmp_path, [submit(wrong), submit()])
    monkeypatch.setattr(iw, "SEARCH_MAX_FILE", 30)
    env.new()
    bounce = env.rejections()[0]
    assert "went unread" in bounce and f"the 'show_date' {HINT}" in bounce


# ---- a provider failure is WRITE_FAILED, not BLOCKED (2026-11-24, SPEC_RETRY_AGENT_FAILED_AND_PRD_PROVIDER) -----------------------------------------

def test_a_provider_failure_in_a_turn_leaves_a_job_that_a_reply_can_continue(tmp_path):
    env = Env(tmp_path, [FakeHTTPError(402, "payment required"), submit()])
    job = env.new()
    assert job.data["state"] == pj.WRITE_FAILED and job.data["state"] != pj.BLOCKED
    assert "402" in json.dumps(job.data["log"])                                                      # the reason says what the provider said
    job = env.reply("coba lagi")
    assert job.data["state"] == pj.AWAITING_HUMAN and job.data["stages"]["w1"]["status"] == pw.FAILED


def test_a_failed_provider_call_ends_the_stage_failed_with_the_providers_reason_and_not_blocked(tmp_path):
    env = Env(tmp_path, [FakeHTTPError(402, "payment required")])
    job = env.new()
    st = job.data["stages"]["w1"]
    assert st["status"] == pw.FAILED and st["status"] != pw.BLOCKED and "402" in str(st.get("stop_reason") or json.dumps(job.data["log"]))


def test_a_turn_that_cannot_be_funded_is_still_blocked_not_write_failed(tmp_path, monkeypatch):
    env = Env(tmp_path, [submit()])
    monkeypatch.setattr(rj, "left_usd", lambda job: 0.05)
    assert env.new().data["state"] == pj.BLOCKED

def test_the_prompt_tells_the_writer_to_match_the_issues_against_each_other_and_to_list_the_assumptions_under_the_contract():
    # NEXUS-lite 2026-11-22: a contract that said "synchronous storage" and an issue that built an asynchronous one passed the writer and `prd check`
    # (PENDING_PRIORITAS 8, the light step: a line in the prompt; the machine check waits for a repeated pattern).
    for env_runs in (False, True):
        text = pw.system_for(env_runs, env_runs)
        assert "Match the issues against each other before you submit" in text
        assert "synchronous or asynchronous" in text and "every assumption an item makes about an earlier one" in text
        assert "Write the word 'contract' in the PRD." in text


# ---- SPEC_CHAT_APPLY_REPLY 12 F2: `prd reply --via ui` records the actor when the job moves to WRITING ------------------------------------

def _writing_actors(job):
    return [e.get("actor") for e in job.data["log"] if e.get("what") == "state" and e.get("new") == pj.WRITING]


def test_a_reply_via_ui_records_ui_and_a_plain_reply_records_terminal(tmp_path, monkeypatch):
    monkeypatch.delenv("CLAUDECODE", raising=False)
    env = Env(tmp_path, [submit(prd_args()), submit(), submit()])
    env.new()
    env.reply("update", via="ui")
    env.reply("again")
    assert _writing_actors(env.job())[-2:] == ["ui", "terminal"]


def test_a_claude_shell_that_replies_via_ui_is_recorded_as_claude(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDECODE", "1")
    env = Env(tmp_path, [submit(prd_args()), submit()])
    env.new()
    env.reply("update", via="ui")
    assert _writing_actors(env.job())[-1] == "claude"


def test_a_reply_with_another_via_is_refused_and_nothing_starts(tmp_path):
    env = Env(tmp_path, [submit(prd_args()), submit()])
    env.new()
    with pytest.raises(rj.Refused, match="via"):
        env.reply("update", via="web")
    assert len(env.model.calls) == 1 and env.job().data["state"] == pj.AWAITING_HUMAN


def test_the_cli_reply_has_a_via_option_that_only_takes_ui():
    out = subprocess.run([sys.executable, str(Path(__file__).resolve().parent.parent / "scripts" / "argus.py"), "prd", "reply", "--help"], capture_output=True, text=True).stdout
    assert "--via {ui}" in out


def test_the_cli_passes_via_to_the_reply_and_the_log_says_via_beside_the_actor(tmp_path, monkeypatch):
    import types
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    import argus
    seen = {}
    monkeypatch.setattr(pj, "reply", lambda job, message, **kw: seen.update(kw) or types.SimpleNamespace(id=job, data={"state": pj.AWAITING_HUMAN}))
    monkeypatch.setattr(rj, "status", lambda *a, **k: "status")
    env = Env(tmp_path, [submit(prd_args())])
    assert argus.main(["--jobs-dir", str(env.jobs), "prd", "reply", "jp", "--message", "x", "--via", "ui"], deps=env.deps) == 0
    assert seen["via"] == "ui"
    seen.clear()
    argus.main(["--jobs-dir", str(env.jobs), "prd", "reply", "jp", "--message", "x"], deps=env.deps)
    assert seen["via"] is None


def test_the_writing_move_carries_via_when_the_chat_replied(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDECODE", "1")
    env = Env(tmp_path, [submit(prd_args()), submit()])
    env.new()
    env.reply("update", via="ui")
    e = [x for x in env.job().data["log"] if x.get("what") == "state" and x.get("new") == pj.WRITING][-1]
    assert e["actor"] == "claude" and e["via"] == "ui"


def test_the_system_prompt_states_the_total_limit_and_keeps_an_own_web_app_off_the_viewer_paths():
    for runs in (False, True):
        text = pw.system_for(runs, False)
        assert f"at most {pw.TOTAL_MAX} characters" in text and "never write /api/... in an issue" in text and "Stay inside the limits at the first submit" in text
        assert "side `ledger` with via_proxy false" in text and "Every refused submit stays in the conversation" in text


def test_the_total_limit_is_exact(tmp_path):
    """Exactly TOTAL_MAX characters pass; one more is refused (found by a mutant that loosened the limit by 3500)."""
    count = pw.TOTAL_MAX // 3400 + 1

    def items(cut):
        return [item(f"Item {n}", creates=[f"name_{n}"], text=issue_text(f"Item {n}", extra=" " + "x" * (3400 - cut // count - (cut % count if n == 1 else 0))))
                for n in range(1, count + 1)]
    probe = Env(tmp_path / "p", [submit(prd_args(items(0))), submit(prd_args(items(0)[:1]))])
    probe.new()
    total = int(probe.rejections()[0].split("have ")[1].split(" ")[0])
    over = total - pw.TOTAL_MAX
    exact = Env(tmp_path / "e", [submit(prd_args(items(over)))])
    exact.new()
    assert exact.rejections() == []
    one_more = Env(tmp_path / "o", [submit(prd_args(items(over - 1))), submit(prd_args(items(over)))])
    one_more.new()
    assert f"have {pw.TOTAL_MAX + 1} characters" in one_more.rejections()[0]


def test_the_real_prd_writer_settings_pass_the_long_context_guard_on_the_real_model():
    """The fake model of cfg_for has no long_context_above, so the guard never ran in the other tests: run it on the real config and the real role."""
    cfg = rj.stage_config(load_config(), load_config()["prd_writer"]["turn"]["cap_usd"])
    assert cfg["roles"][cfg["prd_writer"]["role"]]["model"] == "gemini:gemini-4-hydrogen"
    got = iw.settings(cfg, "prd_writer")
    assert got["max_input_tokens"] == 300000 and pw.VERSIONS["SubmitPRD"] == "5"


def test_the_limits_agree_with_each_other_and_the_total_is_pinned():
    from router import cards
    assert int(load_config()["prd_writer"]["max_items"]) <= rq.QUEUE_MAX_ITEMS == cards.ITEMS_MAX == 15
    assert pw.TOTAL_MAX == 48000 and pw.AIM_MAX == 43200 and int(load_config()["prd_writer"]["item_max"]) == 5000


def test_an_item_that_serves_its_own_endpoints_without_api_passes_the_path_check(tmp_path):
    it = item("Login", creates=["login"], text=issue_text("Login", extra=" POST /auth/login returns a token."))
    it["paths"] = [{"side": "ledger", "path": "/auth/login", "via_proxy": False}]
    env = Env(tmp_path, [submit(prd_args([it]))])
    env.new()
    assert not env.rejections()


def test_the_issue_writer_role_asks_for_low_reasoning():
    """2026-12-04: a PRD turn spent 19,805 of 32,000 output tokens on reasoning and never submitted; with effort low the same prompt submitted (reasoning at most 4,050)."""
    c = load_config()
    assert c["roles"]["issue_writer"]["params"] == {"extra_body": {"reasoning": {"effort": "low"}}}              # the one Haiku keeps for the environment proposer
    assert c["roles"][c["prd_writer"]["role"]]["params"] == {"thinking_level": "medium"}                       # the PRD writer: Hydrogen medium since 2026-12-10 (was DeepSeek, effort low)


# ---- SPEC_PRD_LIMITS_48K: the breakdown of a stored issue and the aim below the limit ----------------------------------------------------

def _example(n=1):
    return {"id": f"e{n}", "tier": "after", "says": "a total", "setup": "from pos import calc; a = [1, 2, 3]", "run": "calc.total(a)", "expect": 6}


def _res(text, clashes=(), examples=None):
    """The result of iw.issue_gate for `text`, built the way it builds it (clash list, then examples block, then the final newline)."""
    from codetask import issue_writer as iw
    from router import example_gate as eg
    base = iw.without_clash_list(eg.without_block(text.strip()).strip()) if examples is not None else iw.without_clash_list(text.strip())
    final = iw.with_clashes(base, list(clashes))
    if examples is not None:
        final = eg.with_block(final, examples)
    return {"issue": final + "\n", "clashes": list(clashes), **({"examples": {"examples": examples}} if examples is not None else {}), "test_hits": 0, "touches": []}


@pytest.mark.parametrize("clashes, examples", [((), None), ((), []), ((), [_example(1), _example(2)]),
                                               (({"file": "tests/a.test.js", "line": 3, "why": "w" * 40},), None),
                                               (({"file": "tests/a.test.js", "line": 3, "why": "w" * 40},), [_example(1)])])
def test_the_breakdown_adds_up_to_the_stored_issue_exactly(clashes, examples):
    text = issue_text(clashes=bool(clashes))
    res = _res(text, clashes, examples)
    parts = pw._parts({"issue": text}, res, examples is not None)
    assert parts is not None and sum(parts) == len(res["issue"]) and all(isinstance(n, int) and n >= 0 for n in parts)
    assert (parts[1] > 0) is bool(examples) and (parts[2] > 0) is bool(clashes) and parts[0] >= len(text.strip())


def test_the_breakdown_is_numbers_only_and_none_when_the_pieces_do_not_add_up():
    text = issue_text(extra=" SECRETWORD-IN-ISSUE")
    ex = _example()
    ex["says"] = "SECRETWORD-IN-EXAMPLE"
    res = _res(text, (), [ex])
    shown = pw._breakdown(pw._parts({"issue": text}, res, True))
    assert shown.startswith("(text ") and "SECRETWORD" not in shown and shown.count(",") == 2
    assert pw._parts({"issue": text}, {**res, "issue": res["issue"] + "x"}, True) is None and pw._breakdown(None) == ""
    assert pw._parts({"issue": text}, {**res, "clashes": "not a list"}, True) is None            # a damaged result never raises


def test_a_block_the_model_left_in_its_text_is_not_counted_as_its_text_when_examples_are_checked():
    ex = [_example()]
    with_fence = _res(issue_text(), (), ex)["issue"].strip()                   # a text that already holds the harness's block
    res = _res(with_fence, (), ex)
    t, c, d = pw._parts({"issue": with_fence}, res, True)
    assert c > 0 and t < len(with_fence)                                      # the block is the examples' part, not the text's
    assert sum((t, c, d)) == len(res["issue"])


def test_an_issue_over_item_max_says_the_aim_the_excess_and_the_parts(tmp_path):
    lim = load_config()["prd_writer"]["item_max"]
    text = issue_text(extra=" " + "x" * (lim - len(issue_text()) - 1 + 137))
    env = Env(tmp_path, [submit(prd_args([item(text=text)])), submit()])
    env.new()
    r = env.rejections()[0]
    over, aim = 138, lim - lim // 20
    assert f"{over} more than {lim}: cut at least {over} characters, and aim for at most {aim} (cut about {lim + over - aim}); (text " in r


def test_the_total_aim_is_nine_tenths_and_the_cut_is_the_distance_to_it(tmp_path):
    count = pw.TOTAL_MAX // 3400 + 1                          # 15: the most items a PRD may have, each about 3,600 characters stored
    items = [item(f"Item {n}", creates=[f"name_{n}"], text=issue_text(f"Item {n}", extra=" " + "x" * 3400)) for n in range(1, count + 1)]
    env = Env(tmp_path, [submit(prd_args(items)), submit(prd_args(items[:1]))])
    env.new()
    r = env.rejections()[0]
    total = int(r.split("have ")[1].split(" ")[0])
    assert total > pw.TOTAL_MAX and f"cut about {total - 43200})" in r and "aim for at most 43200" in r and "merge or drop duplicate examples first" in r


def test_the_tool_versions_changed_with_the_limits():
    import inspect
    from codetask import issue_writer as iw
    assert pw.VERSIONS["SubmitPRD"] == "5"
    assert '"SubmitPRD": f"4:{tv}"' in inspect.getsource(iw.ExampleSupport)          # the runner environments' version (it overrides the one above)


def test_a_block_in_the_text_is_kept_in_the_text_part_when_examples_are_not_checked():
    """issue_gate strips a harness block only when it checks examples: without that check the model's own fence stays part of its text, and so does the breakdown."""
    fenced = _res(issue_text(), (), [_example()])["issue"].strip()
    res = _res(fenced, (), None)
    parts = pw._parts({"issue": fenced}, res, False)
    assert parts is not None and parts[1] == 0 and parts[0] >= len(fenced) and sum(parts) == len(res["issue"])


def test_the_prd_writers_turn_limits_are_the_ones_of_the_300k_spec_and_agree_with_each_other():
    """SPEC_PRD_LIMITS_300K: the first PRD with screens ended `context_limit` at 171,723 estimated against 150,000 (86,329 billed). The five numbers move together."""
    c = load_config()
    t = c["prd_writer"]["turn"]
    assert (t["cap_usd"], t["attempt_tokens"], t["max_input_tokens"], t["max_steps"], t["max_submits"]) == (2.00, 2400000, 300000, 36, 6)
    lim = iw.settings(rj.stage_config(c, t["cap_usd"]), "prd_writer")
    assert lim["attempt_tokens"] == 2400000                         # what the writer really gets: settings() clamps it to router.overrides budget.max_tokens (3,000,000), so the config line alone proves nothing
    assert lim["attempt_tokens"] >= 4 * lim["max_input_tokens"] and lim["attempt_usd"] <= t["cap_usd"] <= c["prd_writer"]["max_usd"]
    js = (Path(__file__).resolve().parent.parent / "router" / "chat_static" / "app.js").read_text()
    one_tap = float(re.search(r"ONE_TAP_MAX_USD\s*=\s*([0-9.]+)", js).group(1))
    assert t["cap_usd"] > one_tap                                   # 2026-12-10 (Hydrogen, Atha): the cap is above the one-tap limit (0.5), so a PRD from the foreman takes the normal card; this is the decision the old line asked for effect
    price = c["prices"][c["roles"][c["prd_writer"]["role"]]["model"]]
    worst = lim["max_input_tokens"] * price["input"] / 1e6 + c["roles"][c["prd_writer"]["role"]]["max_output_tokens"] * price["output"] / 1e6
    assert worst < t["cap_usd"] / 2                                # a call's worst case (at the largest context) is under half the turn's cap: at least two calls fit (was a third with DeepSeek)
    assert c["prd_writer"]["max_usd"] >= 2 * t["cap_usd"]           # a job holds at least two turns (a turn starts only when the whole cap is left; three with DeepSeek)
    ri._preflight(c, c["prd_writer"]["max_usd"], "prd_writer")


def test_the_examples_rules_tell_the_writer_a_same_example_must_survive_the_items_own_change():          # 2026-12-10: pos-kafe issue 1, e3 "the other three ids" (tier same) failed on the right patch, which added a fourth id
    text = pw.system_for(True, True)
    assert "must also stay true AFTER the item's own change" in text and "that example is tier `after`" in text and "IN the list, not that the list EQUALS" in text
    assert text.count("must also stay true AFTER") == 1
    assert "must also stay true AFTER" not in pw.system_for(False, False)          # an environment that runs no examples is not told about their tiers
    assert "{" not in text.split("must also stay true AFTER")[1].split("Never write a number")[0]


def test_the_rules_tell_the_writer_to_rewrite_an_old_test_in_the_item_that_breaks_it_not_in_a_later_one():          # 2026-12-10: pos-kafe issue 2 broke tests/test_pages.py::test_the_other_pages_keep_their_menu_and_their_active_link; the rewrite was left to issue 5, so issue 2 could not pass
    for text in (pw.system_for(True, True), pw.system_for(False, False)):
        assert "must ITSELF say, in its Rules and in its Tests section, which existing test it rewrites" in text
        assert "a later item cannot rescue it" in text and "the FIRST of them rewrites it" in text
        assert text.count("must ITSELF say") == 1
    assert "{" not in pw.SYSTEM.split("must ITSELF say")[1].split("DECLARE data paths")[0]


# ---- SPEC_PRD_PLAIN A and B: each item's plain explanation ----------------------------------------------------------------------

P2 = {"title": "Jam muncul di samping tanggal", "text": "Kartu juga menampilkan jamnya.", "label": "Yang berubah", "line": "Jam di samping tanggal."}


def plain_args(p1=PLAIN, p2=P2, **kw):
    return prd_args([item("Show the date on the card", creates=["show_date"], plain=p1),
                     item("Show the time next to the date", touches=["show_date"], creates=["show_time"], plain=p2)], **kw)


def test_a_full_submit_records_each_items_plain_in_the_turn_and_never_in_the_folder(tmp_path):
    padded = {k: f"  {v}  " for k, v in PLAIN.items()}
    env = Env(tmp_path, [submit(plain_args(p1=padded))])
    job = env.new()
    assert job.data["state"] == pj.AWAITING_HUMAN and env.rejections() == []
    assert job.data["prd_turns"][0]["plain"] == [PLAIN, P2]                                   # stripped, aligned with the items
    files = rp.read_folder(folder(job))
    assert all(PLAIN["title"].encode() not in b and P2["line"].encode() not in b for b in files.values())


def test_the_folder_is_byte_identical_with_and_without_plain():
    res = {"prd_md": "Goal.\n", "items": [{"issue": "One", "paths": [], "fields": []}, {"issue": "Two", "paths": [], "fields": []}]}
    with_plain = {**res, "items": [{**it, "plain": PLAIN} for it in res["items"]]}
    a = pw.folder_files(res, repo="demo", commit="c" * 40, max_usd=1.0)
    b = pw.folder_files(with_plain, repo="demo", commit="c" * 40, max_usd=1.0)
    assert a == b and rp.folder_sha(a) == rp.folder_sha(b)


@pytest.mark.parametrize("bad, says", [
    ("missing", "item 2: plain is missing"),
    ("not an object", "item 2: plain must be an object"),
    ({**P2, "extra": "x"}, "item 2: plain: the keys are exactly"),
    ({k: v for k, v in P2.items() if k != "line"}, "item 2: plain: the keys are exactly"),
    ({**P2, "title": ""}, "item 2: plain.title"),
    ({**P2, "text": "t" * (pw.PLAIN_TEXT_MAX + 1)}, "item 2: plain.text"),
    ({**P2, "title": "t" * (pw.PLAIN_TITLE_MAX + 1)}, "item 2: plain.title"),
    ({**P2, "line": "t" * (pw.PLAIN_LINE_MAX + 1)}, "item 2: plain.line"),
    ({**P2, "line": "   "}, "item 2: plain.line"),
    ({**P2, "line": "satu\ndua"}, "item 2: plain.line"),
    ({**P2, "text": "pakai `show_time`"}, "item 2: plain.text has a backtick"),
    ({**P2, "label": "Catatan"}, "item 2: plain.label must be exactly one of"),
    ({**P2, "title": 7}, "item 2: plain.title"),
])
def test_a_plain_slip_alone_is_accepted_and_that_item_has_none(tmp_path, bad, says):
    p2 = None if bad == "missing" else ("x" if bad == "not an object" else bad)
    env = Env(tmp_path, [submit(plain_args(p2=p2))])
    job = env.new()
    assert job.data["state"] == pj.AWAITING_HUMAN and env.rejections() == []                  # soft: no resubmit for an explanation (R2)
    assert job.data["prd_turns"][0]["plain"] == [PLAIN, None]
    soft = []
    item2 = plain_args(p2=p2)["items"][1]
    assert pw._plain(item2, 2, soft) is None and soft and soft[0].startswith(says)


def test_a_plain_slip_is_listed_beside_another_problem_so_one_resubmit_fixes_both(tmp_path):
    bad = plain_args(p2={**P2, "label": "Catatan"})
    bad["items"][0]["touches"] = ["no_such_text"]
    env = Env(tmp_path, [submit(bad), submit(plain_args())])
    job = env.new()
    r = env.rejections()
    assert len(r) == 1 and "item 1: touch 'no_such_text'" in r[0] and "item 2: plain.label must be exactly one of" in r[0]
    assert job.data["prd_turns"][0]["plain"] == [PLAIN, P2]


def test_an_item_refused_by_its_own_gate_still_has_its_plain_checked(tmp_path):
    bad = plain_args(p1=None)
    bad["items"][0]["touches"] = ["no_such_text"]
    env = Env(tmp_path, [submit(bad), submit(plain_args())])
    env.new()
    r = env.rejections()[0]
    assert "item 1: touch 'no_such_text'" in r and "item 1: plain is missing" in r


def test_a_label_with_a_colon_and_spaces_is_stored_as_the_writer_spells_it(tmp_path):
    env = Env(tmp_path, [submit(plain_args(p2={**P2, "label": "  Yang berubah : "}))])
    assert env.new().data["prd_turns"][0]["plain"][1]["label"] == "Yang berubah"


def test_plain_texts_over_the_total_cap_leave_every_item_none_and_the_submit_passes(tmp_path):
    big = {"title": "j" * pw.PLAIN_TITLE_MAX, "text": "k" * pw.PLAIN_TEXT_MAX, "label": "Yang berubah", "line": "l" * pw.PLAIN_LINE_MAX}
    n = pw.PLAIN_TOTAL_MAX // (pw.PLAIN_TITLE_MAX + pw.PLAIN_TEXT_MAX + pw.PLAIN_LINE_MAX) + 1
    items = [item(f"Item {k}", creates=[f"name_{k}"], plain=big) for k in range(1, n + 1)]
    env = Env(tmp_path, [submit(prd_args(items))])
    job = env.new()
    assert job.data["state"] == pj.AWAITING_HUMAN and env.rejections() == []
    assert job.data["prd_turns"][0]["plain"] == [None] * n


def test_a_reply_only_records_no_turn_and_needs_no_plain(tmp_path):
    env = Env(tmp_path, [submit(prd_args([], reply="Pertanyaan: tema gelap untuk semua halaman atau hanya kartu?"))])
    job = env.new()
    assert job.data["prd_turns"] == [] and env.rejections() == []


def test_the_schema_puts_plain_right_after_issue_and_the_prompt_asks_for_it():
    props = list(pw.Item.model_json_schema()["properties"])
    assert props[:2] == ["issue", "plain"] and set(pw.Plain.model_fields) == set(pw.PLAIN_KEYS)
    text = pw.system_for(False, False, 5000)
    assert "Every item also carries `plain`: a short explanation of that issue" in text and "name no file, function, path or test" in text
    assert "'Kamu akan lihat' for something the person can see" in text and "promise nothing it does not ask" in text
    assert "each with `plain`" in pw.SubmitPRD.model_json_schema()["properties"]["items"]["description"]


def test_the_plain_limits_are_inclusive(tmp_path):
    edge = {"title": "t" * pw.PLAIN_TITLE_MAX, "text": "x" * pw.PLAIN_TEXT_MAX, "label": "Yang berubah", "line": "l" * pw.PLAIN_LINE_MAX}
    env = Env(tmp_path, [submit(plain_args(p2=edge))])
    assert env.new().data["prd_turns"][0]["plain"] == [PLAIN, edge]


@pytest.mark.parametrize("extra, kept", [(0, True), (1, False)])
def test_the_total_cap_is_exactly_plain_total_max(tmp_path, extra, kept):
    per = pw.PLAIN_TOTAL_MAX // 10                                   # 10 items of exactly 400 characters: 80 + 240 + 80
    p = {"title": "t" * pw.PLAIN_TITLE_MAX, "text": "x" * pw.PLAIN_TEXT_MAX, "label": "Yang berubah", "line": "l" * (per - pw.PLAIN_TITLE_MAX - pw.PLAIN_TEXT_MAX)}
    items = [item(f"Item {k}", creates=[f"name_{k}"], plain=p) for k in range(1, 11)]
    items[-1]["plain"] = {**p, "line": p["line"] + "l" * extra}
    env = Env(tmp_path, [submit(prd_args(items))])
    got = env.new().data["prd_turns"][0]["plain"]
    assert (got[0] is not None) is kept and (got[-1] is not None) is kept


def test_two_items_plain_slips_are_both_listed_and_never_counted_as_a_problem(tmp_path):
    bad = plain_args(p1={**PLAIN, "label": "Catatan"}, p2=None)
    bad["items"][0]["touches"] = ["no_such_text"]
    env = Env(tmp_path, [submit(bad), submit(plain_args())])
    job = env.new()
    r = env.rejections()[0]
    assert r.startswith("Rejected (1 problem(s));") and "item 1: plain.label must be exactly one of" in r and "item 2: plain is missing" in r
    assert r.index("item 1: touch") < r.index("Also fix these plain explanations") < r.index("item 2: plain is missing")
    assert job.data["prd_turns"][0]["rejections"] == {"other": 1}


def test_plain_slips_do_not_change_the_rejection_kinds(tmp_path):
    env = Env(tmp_path, [])
    a = item("One", touches=["expect(cell)"], creates=["a_name"], text=issue_text("One", clashes=True), plain=None)      # no plain: the model's usual slip
    code = code_for(env, "expect(cell)")
    clash = [{"file": "src/list.test.js", "line": 2, "why": "reads the cell"}]
    env.model = StrictScriptedChatModel(script=[submit(prd_args([a]), "s1"), submit(prd_args([{**a, "clash_check": code, "clashes": clash}]), "s2")])
    env.deps.models = {env.cfg["prd_writer"]["role"]: env.model}
    job = env.new()
    assert job.data["stages"]["w1"]["rejections"] == {"clash_check": 1} and job.data["prd_turns"][0]["plain"] == [None]
    assert env.rejections()[0].startswith("Rejected (1 problem(s));") and "item 1: plain is missing" in env.rejections()[0]


def test_a_refusal_over_the_total_still_measures_and_lists_the_plain_slip(tmp_path):
    count = pw.TOTAL_MAX // 3400 + 1
    items = [item(f"Item {n}", creates=[f"name_{n}"], text=issue_text(f"Item {n}", extra=" " + "x" * 3400)) for n in range(1, count + 1)]
    items[0]["plain"] = {**PLAIN, "text": "pakai `x`"}
    env = Env(tmp_path, [submit(prd_args(items)), submit(prd_args(items[:1]))])
    env.new()
    r = env.rejections()[0]
    assert "the issues together have" in r and "item 1: " in r and "(text " in r and "item 1: plain.text has a backtick" in r


def test_a_plain_slip_is_told_beside_a_folder_check_refusal(tmp_path):
    env = Env(tmp_path, [])
    blocked = item("Two", fields=["JOB_FIELDS.repo"], plain=None)
    env.model = StrictScriptedChatModel(script=[submit(prd_args([item("One"), blocked]), "s1"), submit(prd_args([item("One")]), "s2")])
    env.deps.models = {env.cfg["prd_writer"]["role"]: env.model}
    job = env.new()
    r = env.rejections()[0]
    assert job.data["prd_turns"][0]["rejections"] == {"folder_check": 1} and "item 2: plain is missing" in r
