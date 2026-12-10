"""P2a (SPEC_CHAT_MANAGER 13.2, 13.3, 13.8, 13.9): a PRD job typed by the human, from the chat. A real server on a free port; the CLI is a
recorder; the config is the repository's own, so the card is what the terminal's go-live screen would show."""
import copy
import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_chat_actions as t  # noqa: E402
from router import chat_actions as ca  # noqa: E402
from router import job as rj  # noqa: E402
from router import prd_job as pj  # noqa: E402
from runner import load_config  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BASE = load_config(ROOT / "config.yaml")
MSG = "Tambah ringkasan mingguan di halaman Progress dan jelaskan alasannya."
REPO = next(iter(BASE["issue_writer"]["repos"]))


def config(**over):
    c = copy.deepcopy(BASE)
    c["chat"] = {"daily_cap_usd": float(BASE["prd_writer"]["max_usd"]) * 4 / 3}       # room for one PRD job and not for two (was 2.0 against 1.5)
    c.update(over)
    return c


@pytest.fixture
def svc(tmp_path):
    s = t.Service(tmp_path, cfg=config())
    yield s
    s.stop()


def prep(svc, **kw):
    return svc.prepare(**{"action": "prd_new", "repo": REPO, "message": MSG, **kw})


def make_prd(jobs, job_id, via="ui", created=t.NOW - 100, max_usd=float(BASE["prd_writer"]["max_usd"]), kind="prd"):
    d = jobs / job_id
    d.mkdir(parents=True)
    (d / "job.json").write_text(json.dumps({"job": job_id, "kind": kind, "state": "AWAITING_HUMAN", "max_usd": max_usd,
                                            "created_at": t.iso(created),
                                            "log": [{"at": t.iso(created), "what": "created", **({"via": via} if via else {})}]}))


# ---- the card ----------------------------------------------------------------------------------------------------------------

def test_prepare_shows_the_screen_facts_and_runs_nothing(svc):
    status, out = prep(svc)
    assert status == 200 and svc.spawner.calls == []
    card = out["card"]
    f = pj.screen_facts(svc.actions.cfg, BASE["issue_writer"]["repos"][REPO].get("environment"))
    assert card["action"] == "prd_new" and card["repo"] == REPO and card["message"] == MSG
    assert card["model"] == f["model"] and card["turn_cap_usd"] == f["turn_cap"]            # one function for the screen and the card
    assert card["job_cap_usd"] == float(BASE["prd_writer"]["max_usd"]) and card["commit"] == "HEAD when the job is created"
    pw = BASE["prd_writer"]
    assert card["model"] == BASE["roles"][pw["role"]]["model"] and card["turn_cap_usd"] == float(pw["turn"]["cap_usd"])    # and from the config itself
    assert ("runs_code" in card) == f["has_runner"]
    assert out["exposure_usd"] == card["job_cap_usd"]


@pytest.mark.parametrize("body", [
    {"ref": "other"}, {"max_usd": "9"}, {"rebase": "1"}, {"profile": "x"}, {"job": "j20261115_100000_aaaa"}, {"sha": "abc"}])
def test_the_card_takes_the_repo_and_the_message_and_nothing_else(svc, body):
    status, out = prep(svc, **body)
    assert status == 400 and "token" not in out and svc.spawner.calls == []


@pytest.mark.parametrize("over", [
    {"repo": "not-a-repo"}, {"repo": ""}, {"message": ""}, {"message": "x" * 5000},
    {"message": "key sk-ant-api03-" + "a" * 40}, {"message": "hidden​text in the message"}])
def test_a_bad_repo_or_message_gets_no_card(svc, over):
    status, out = prep(svc, **over)
    assert status == 400 and "token" not in out


def test_no_writer_key_means_no_card(tmp_path):
    s = t.Service(tmp_path, cfg=config(), environ={})
    try:
        status, out = prep(s)
        assert status == 409 and "token" not in out
    finally:
        s.stop()


def test_a_job_cap_that_funds_no_turn_gets_no_card(tmp_path):
    c = config()
    c["prd_writer"]["max_usd"] = 0.1                                          # below one turn (the preflight the CLI would refuse with)
    s = t.Service(tmp_path, cfg=c)
    try:
        status, out = prep(s)
        assert status == 409 and "token" not in out and "fund one turn" in out["refused"]
    finally:
        s.stop()


def test_a_config_without_the_prd_writer_gets_no_card(tmp_path):
    c = config()
    del c["prd_writer"]
    s = t.Service(tmp_path, cfg=c)
    try:
        status, out = prep(s)
        assert status == 409 and "token" not in out
    finally:
        s.stop()


# ---- confirm: the argv ---------------------------------------------------------------------------------------------------------

def test_confirm_starts_prd_new_with_the_flags_the_chat_owns(svc):
    token = prep(svc)[1]["token"]
    status, out = svc.confirm(token)
    assert status == 200 and out["started"] is True and ca.UI_ID.fullmatch(out["job"])
    (call,) = svc.spawner.calls
    argv = call["argv"]
    assert argv[argv.index("prd") + 1] == "new" and call["action"] == "prd" and call["job"] == out["job"]
    assert argv[argv.index("--via") + 1] == "ui" and argv[argv.index("--job-id") + 1] == out["job"]
    assert argv[argv.index("--key-file") + 1] == t.WKEY and "--yes" in argv                # the writer's key slot, not the code key
    assert argv[argv.index("--repo") + 1] == REPO and "--message-file" in argv and MSG not in " ".join(argv)
    assert argv[argv.index("--queues-dir") + 1] == str(svc.actions.cards.queues_dir) and argv.index("--queues-dir") < argv.index("prd")
    for never in ("--ref", "--rebase", "--max-usd", "--profile"):
        assert never not in argv
    assert call["text"] == MSG


def test_a_config_change_between_prepare_and_confirm_is_refused_and_runs_nothing(svc):
    token = prep(svc)[1]["token"]
    svc.actions._cfg["prd_writer"]["max_usd"] = float(svc.actions._cfg["prd_writer"]["max_usd"]) - 0.1     # what the card showed changed
    status, out = svc.confirm(token)
    assert status == 409 and out["refused"] and svc.spawner.calls == []


def test_the_run_reads_the_queues_directory_the_chat_was_given(svc, tmp_path):
    svc.actions.cards.queues_dir = tmp_path / "other_queues"
    svc.confirm(prep(svc)[1]["token"])
    argv = svc.spawner.calls[0]["argv"]
    assert argv[argv.index("--queues-dir") + 1] == str(tmp_path / "other_queues")


def test_a_token_works_once_and_confirm_rebuilds_the_card(svc):
    token = prep(svc)[1]["token"]
    assert svc.confirm(token)[0] == 200
    assert svc.confirm(token)[0] == 403 and len(svc.spawner.calls) == 1


# ---- the money -------------------------------------------------------------------------------------------------------------------

def test_a_prd_job_started_from_the_ui_counts_as_exposure(svc):
    make_prd(svc.jobs, "j20261115_100000_aaaa")
    make_prd(svc.jobs, "j20261115_110000_aaaa", via="cli")                    # not from the UI
    make_prd(svc.jobs, "j20261113_100000_aaaa", created=t.NOW - 3600 * 60)    # two days ago
    assert svc.actions.exposure() == pytest.approx(float(BASE["prd_writer"]["max_usd"]))


def test_the_24_hour_window_of_a_prd_job_is_its_creation_not_its_name(svc):
    make_prd(svc.jobs, "j20261114_162000_aaaa", created=t.NOW - 3600 * 30)        # named inside 48 hours, created 30 hours ago
    make_prd(svc.jobs, "j20261115_100000_bbbb", created=t.NOW - 3600 * 12)
    assert svc.actions.exposure() == pytest.approx(float(BASE["prd_writer"]["max_usd"]))


def test_a_prd_job_counts_at_least_the_configured_cap(svc):
    make_prd(svc.jobs, "j20261115_100000_aaaa", max_usd=0.1)
    assert svc.actions.exposure() == pytest.approx(float(BASE["prd_writer"]["max_usd"]))


def test_the_audit_net_counts_a_confirmed_prd_job_whose_via_is_missing(svc):
    token = prep(svc)[1]["token"]
    job = svc.confirm(token)[1]["job"]
    svc.actions.pending.clear()                                               # what a restart forgets
    make_prd(svc.jobs, job, via=None, created=t.NOW)                           # the CLI wrote a job but lost its `via`
    assert svc.actions.exposure() == pytest.approx(float(BASE["prd_writer"]["max_usd"]))


def test_a_confirmed_prd_job_is_counted_once_by_pending_directory_and_audit(svc):
    token = prep(svc)[1]["token"]
    job = svc.confirm(token)[1]["job"]
    cap = float(BASE["prd_writer"]["max_usd"])
    assert svc.actions.exposure() == pytest.approx(cap)                        # pending and audit, no directory yet
    make_prd(svc.jobs, job, created=t.NOW)                                     # the CLI's job appears: still one job
    assert svc.actions.exposure() == pytest.approx(cap)


def test_a_prd_is_refused_when_the_cap_would_be_passed(svc):
    make_prd(svc.jobs, "j20261115_100000_aaaa")
    status, out = prep(svc)                                                   # one PRD job cap twice > the daily cap
    assert status == 403 and "daily cap" in out["refused"] and "token" not in out and svc.spawner.calls == []


def test_two_confirms_back_to_back_cannot_beat_the_cap(svc):
    a = prep(svc)[1]["token"]
    b = prep(svc)[1]["token"]                                                 # both prepared before either runs: one PRD job cap each
    assert svc.confirm(a)[0] == 200
    status, out = svc.confirm(b)
    assert status == 403 and "daily cap" in out["refused"] and len(svc.spawner.calls) == 1


# ---- an action with no branch never starts another one ------------------------------------------------------------------

def test_an_unknown_action_is_never_dispatched_to_issue_start(svc):
    with pytest.raises(ca.Refusal) as e:
        svc.actions.execute("not_an_action", {"action": "x", "job_cap_usd": 0}, {"job": "j20261115_100000_aaaa", "sha": "abc"})
    assert e.value.status == 500 and svc.spawner.calls == []


@pytest.mark.parametrize("sub,body", [
    ("prd", {"action": "prd_new", "repo": REPO, "message": MSG}),
    ("issue", {"action": "issue_new", "repo": REPO, "message": MSG}),
    ("research", {"action": "research_new", "message": "Apa perbedaan utama antara Python 3.13 dan 3.14 dalam hal kinerja?"})])
def test_each_new_job_action_starts_its_own_subcommand_and_nothing_else(tmp_path, sub, body):
    s = t.Service(tmp_path, cfg=config())
    try:
        status, out = s.prepare(**body)
        assert status == 200, out
        assert s.confirm(out["token"])[0] == 200
        (call,) = s.spawner.calls
        assert [a for a in ("prd", "issue", "research") if a in call["argv"]] == [sub]
    finally:
        s.stop()


# ---- the CLI side: --via, the id, the screen -------------------------------------------------------------------------------

def test_prd_new_via_must_be_a_known_place_and_the_id_a_harness_id(tmp_path):
    import test_prd_writer as w
    env = w.Env(tmp_path, [w.submit()])
    kw = dict(repo="demo", message=w.FIRST, cfg=env.cfg, deps=env.deps, jobs_dir=env.jobs, queues_dir=env.queues)
    with pytest.raises(rj.Refused, match="via"):
        pj.new(**kw, job_id="j20261116_120000_ab12", via="elsewhere")
    with pytest.raises(rj.Refused, match="shape"):
        pj.new(**kw, job_id="jp", via="ui")                                     # a chat-started id is the exact shape, now
    with pytest.raises(rj.Refused, match="within"):
        pj.new(**kw, job_id="j20261116_130000_ab12", via="ui")                  # an hour off
    assert not list(env.jobs.glob("j*")) and env.model.calls == []


def test_prd_new_via_ui_is_written_to_the_created_note(tmp_path):
    import test_prd_writer as w
    env = w.Env(tmp_path, [w.submit()])
    job = pj.new(repo="demo", message=w.FIRST, cfg=env.cfg, deps=env.deps, jobs_dir=env.jobs, queues_dir=env.queues,
                 job_id="j20261116_120000_ab12", via="ui")
    created = [e for e in job.data["log"] if e.get("what") == "created"]
    assert len(created) == 1 and created[0].get("via") == "ui"


def test_prd_new_without_via_writes_none(tmp_path):
    import test_prd_writer as w
    env = w.Env(tmp_path, [w.submit()])
    job = env.new()
    assert [e for e in job.data["log"] if e.get("what") == "created"][0].get("via") is None


def test_a_job_id_with_a_trailing_newline_is_refused(tmp_path):
    import test_prd_writer as w
    env = w.Env(tmp_path, [w.submit()])
    with pytest.raises(rj.Refused, match="not a job id"):
        pj.new(repo="demo", message=w.FIRST, cfg=env.cfg, deps=env.deps, jobs_dir=env.jobs, queues_dir=env.queues, job_id="jp\n")
    assert env.model.calls == []


def test_the_terminal_screen_reads_the_same_facts_as_the_chat_card(tmp_path):
    import test_prd_writer as w
    env = w.Env(tmp_path, [w.submit()])
    job = env.new()
    f = pj.screen_facts(env.cfg, w.ENV)
    text = pj._screen(job, env.cfg, "first turn")
    assert f"model {f['model']}; turn cap ${f['turn_cap']:.2f}" in text


def test_the_cli_passes_via_and_the_id_to_the_job_and_refuses_an_unknown_via(monkeypatch, tmp_path):
    import argus
    seen = {}

    class J:
        id = "jx"
        data = {"state": pj.AWAITING_HUMAN}

    monkeypatch.setattr(pj, "new", lambda **kw: seen.update(kw) or J)
    monkeypatch.setattr(rj, "status", lambda *a, **k: "status")
    base = ["--jobs-dir", str(tmp_path / "jobs"), "prd", "new", "--repo", "demo", "--message", "m"]
    assert argus.main([*base, "--via", "ui", "--job-id", "j20261116_120000_ab12"]) == 0
    assert seen["via"] == "ui" and seen["job_id"] == "j20261116_120000_ab12"
    seen.clear()
    assert argus.main(base) == 0 and seen["via"] is None
    with pytest.raises(SystemExit):
        argus.main([*base, "--via", "elsewhere"])


# ---- an unfinished queue on the repository: said at the card, not after "started" (HANDOFF 2026-12-10) ------------------------

def put_queue(svc, qid, repo_path, **kw):
    d = svc.actions.cards.queues_dir / qid
    d.mkdir(parents=True)
    text = "Do one thing.\n"
    (d / "issue-1.md").write_text(text)
    (d / "queue.json").write_text(json.dumps({"id": qid, "repo": str(Path(repo_path).resolve()), "name": REPO, "base_commit": "c" * 40, "jobs_dir": str(svc.jobs),
                                              "max_usd": 2.0, "job_cap_usd": 0.5, "environment": "e",
                                              "items": [{"n": 1, "issue_sha256": hashlib.sha256(text.encode()).hexdigest(), "job": None}], **kw}))


def repo_path():
    from router import issue as ri
    return ri.repo_of(BASE, REPO)[0]


def test_an_unfinished_queue_on_the_repository_is_refused_at_the_card_with_the_way_out(svc):
    put_queue(svc, "q20261208T182021Z-8b70", repo_path())
    status, out = prep(svc)
    assert status == 409 and svc.spawner.calls == []
    assert "q20261208T182021Z-8b70" in json.dumps(out) and "not finished" in json.dumps(out) and "queue close" in json.dumps(out)


def test_a_closed_queue_does_not_stand_in_the_way(svc):
    put_queue(svc, "q20261208T182021Z-8b70", repo_path(), closed={"at": 1, "note": "x"})
    status, out = prep(svc)
    assert status == 200 and out["card"]["action"] == "prd_new"


def test_an_unfinished_queue_on_another_repository_does_not_stand_in_the_way(svc, tmp_path):
    put_queue(svc, "q20261208T182021Z-8b70", tmp_path / "somewhere_else")
    status, _ = prep(svc)
    assert status == 200
