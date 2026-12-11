"""SPEC_ACCEPT_PLAN Rev 1 (PR2): `plan_accept` (prd_approve + queue_go + the first queue_step in one card) and the install card's `then_step`. Real files in a temporary jobs and
queues directory, a real server on a free port; the CLI of the plan buttons is a recorder that makes the files the real commands make, the spawner is a recorder. No model."""
import copy
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_chat_actions as t  # noqa: E402
import test_chat_cards as tc  # noqa: E402
import test_chat_plan as tp  # noqa: E402
from router import chat_actions as ca  # noqa: E402
from router import queue as rq  # noqa: E402
from runner import load_config  # noqa: E402

PJOB, QID = tc.PJOB, tc.QID
TWO = tp.TWO


def make_cfg(repo, **chat):
    cfg = copy.deepcopy(load_config())
    cfg["issue_writer"] = {**copy.deepcopy(t.CFG["issue_writer"]), "repos": {"athena": {"path": str(repo), "environment": "athena_py312"}}}
    cfg["chat"] = {"daily_cap_usd": 7.0, **chat}
    return cfg


@pytest.fixture
def svc(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    s = t.Service(tmp_path, cfg=make_cfg(repo))
    s.repo = os.path.realpath(repo)
    s.queues = tmp_path / "queues"
    s.queues.mkdir()
    s.actions.cards.queues_dir = s.queues
    s.cli = []
    s.made = {}                                   # what the fake `prd approve` makes: overridden by a test to make a queue that is not the plan's
    real = s.spawner.spawn

    def spawn(job_id, *a, **kw):
        real(job_id, *a, **kw)
        s.spawner.busy_ids.add(job_id)
    s.spawner.spawn = spawn

    def fake(argv):
        s.cli.append(argv)
        if "prd" in argv and "approve" in argv:
            files_sha = json.loads((s.jobs / PJOB / "job.json").read_text())["prd_turns"][0]["folder_sha"]
            kw = {"repo": s.repo, "environment": "athena_py312", "job_cap_usd": 1.0, "max_usd": 2.0, **s.made}
            tc.write_queue(s, [(x, None) for x in TWO], prd={"sha": files_sha, "dir": str(s.jobs / PJOB / "prd-w1")}, **kw)
            return 0, f"queue {QID} PENDING: 2 issues on athena, up to $2.00, from the PRD abc\n"
        if "queue" in argv and "go" in argv:
            p = s.queues / QID / "queue.json"
            q = json.loads(p.read_text())
            q["approved"] = {"sha": rq.list_sha(q), "at": t.iso(t.NOW - 5), "by": "x", "via": "ui", **({"auto_next": True} if "--auto-next" in argv else {})}
            p.write_text(json.dumps(q))
            return 0, "ok\n"
        return 0, "ok\n"
    s.actions.plans.run = fake
    yield s
    s.stop()


def setup(s, queue=False, **kw):
    d, files, q = tp.setup(s, queue=queue, **kw)
    return d, files


def accept(s, **kw):
    return s.prepare(action="plan_accept", job=PJOB, **kw)


ACK = {"ack": "1,2"}


def clis(s):
    return [" ".join(a[a.index("--queues-dir") + 2:]) for a in s.cli]


# ---- the card ------------------------------------------------------------------------------------------------------

def test_the_card_binds_the_plan_and_runs_nothing(svc):
    setup(svc)
    status, out = accept(svc, **ACK, auto_next="1")
    assert status == 200 and svc.cli == [] and svc.spawner.calls == []
    c = out["card"]
    assert c["action"] == "plan_accept" and c["stage"] == ["plan", "go", "step"] and c["job"] == PJOB and c["queue"] is None and c["list_sha"] is None
    assert c["queue_usd"] == 2.0 and c["job_cap_usd"] == 1.0 and c["environment"] == "athena_py312" and c["auto_next"] is True and c["ack"] == "1,2"
    assert c["drafter_cap_usd"] > 0 and len(c["repo_sha256"]) == 64 and out["exposure_usd"] == 2.0
    assert len(c["flags"]) == 3 and "you still approve every draft" in c["money"]


@pytest.mark.parametrize("body", [{"queue": QID}, {"sha": "a" * 12}, {"auto_next": "yes"}, {"auto_next": "true"}, {"auto_next": ""}])
def test_the_client_sends_the_job_the_flags_and_auto_next_only(svc, body):
    setup(svc)
    status, out = accept(svc, **ACK, **body)
    assert status == 400 and "token" not in out


def test_the_machine_flags_are_enforced_at_prepare(svc):
    setup(svc)
    assert accept(svc)[0] == 409                                              # two issues without an example of new behaviour: tick them
    assert accept(svc, ack="1")[0] == 409
    assert accept(svc, ack="1,2", reason="a long enough reason")[0] in (200, 400)   # a reason is only for a cost ratio from 3.0
    assert svc.cli == []


def test_a_plan_whose_numbers_have_no_two_readings_is_refused_before_anything_runs(svc, monkeypatch):
    setup(svc)
    real = svc.actions.plans.card_facts

    def bad(f):
        cf = real(f)
        cf["items"][0]["read"] = "concerns"
        return cf
    monkeypatch.setattr(svc.actions.plans, "card_facts", bad)
    status, out = accept(svc, **ACK)
    assert status == 409 and "no two agreeing readings" in out["refused"] and svc.cli == []


def test_the_daily_cap_counts_the_money_at_prepare(svc):
    setup(svc)
    svc.actions.pending.append((svc.clock(), ("go", "qother"), 6.0))
    status, out = accept(svc, **ACK)
    assert status == 403 and "token" not in out


def test_no_key_no_card(svc):
    setup(svc)
    svc.actions.environ = {}
    assert accept(svc, **ACK)[0] == 409


# ---- the three commands --------------------------------------------------------------------------------------------

def run_all(svc, **kw):
    token = accept(svc, **ACK, **kw)[1]["token"]
    return svc.confirm(token)


def test_confirm_runs_the_three_commands_in_order_and_reports_each(svc):
    setup(svc)
    status, out = run_all(svc, auto_next="1")
    assert status == 200 and out == {"job": PJOB, "queue": QID, "accepted": True, "released": True, "started": True, "stopped_at": None, "why": None}
    a, g = clis(svc)
    assert a.startswith("prd approve") and g.startswith(f"queue go {QID}") and "--via ui" in g and "--auto-next" in g and "--ack-items 1,2" in g
    (call,) = svc.spawner.calls
    argv = call["argv"]
    i = argv.index("queue")
    assert argv[i:i + 7] == ["queue", "step", QID, "--item", "1", "--via", "ui"] and call["action"] == "queue_step"
    assert svc.actions.exposure() >= 2.0


def test_auto_next_off_is_not_stored(svc):
    setup(svc)
    run_all(svc, auto_next="0")
    assert "--auto-next" not in clis(svc)[1]
    assert "auto_next" not in json.loads((svc.queues / QID / "queue.json").read_text())["approved"]
    svc.spawner.busy_ids.clear()


def test_the_audit_has_the_line_before_the_money_with_the_queue_and_the_net_counts_it(svc):
    setup(svc)
    run_all(svc, auto_next="1")
    lines = [r for r in svc.audit() if r.get("action") == "plan_accept"]
    go = [r for r in lines if r.get("attempt") == "go"]
    assert len(go) == 1 and go[0]["queue"] == QID and go[0]["usd"] == 2.0 and go[0]["auto_next"] is True
    first = [r for r in lines if r.get("attempt") == "confirm"]
    assert first and first[0]["usd"] == 2.0 and first[0]["stage"] == "plan,go,step"
    ok = [r for r in lines if r.get("ok") == "confirm"]
    assert ok and ok[0]["queue"] == QID and ok[0]["released"] is True and ok[0]["started"] is True
    now = svc.actions.clock()
    assert [(q, usd) for q, usd, _ in svc.actions.plans.audited(now)] == [(QID, 2.0)]
    p = svc.queues / QID / "queue.json"                                       # a `via` lost from the queue file: the audit net under the directory count still holds the money
    q = json.loads(p.read_text())
    q["approved"].pop("via")
    p.write_text(json.dumps(q))
    svc.actions.pending.clear()
    assert svc.actions.exposure() >= 2.0


def test_a_second_press_after_a_stop_runs_only_what_is_left(svc):
    setup(svc, queue=True, qkw={"repo": svc.repo, "job_cap_usd": 1.0})            # the plan was approved from the terminal: a PENDING queue exists
    status, out = accept(svc, **ACK)
    assert status == 200 and out["card"]["stage"] == ["go", "step"] and out["card"]["queue"] == QID and len(out["card"]["list_sha"]) == 64
    status, body = svc.confirm(out["token"])
    assert status == 200 and body["released"] is True and body["started"] is True
    assert all(not c.startswith("prd approve") for c in clis(svc)) and len(svc.cli) == 1


def test_an_accepted_queue_is_not_accepted_again(svc):
    setup(svc, queue=True)
    tp.approve_queue(svc, via="ui")
    status, out = accept(svc, **ACK)
    assert status == 409 and "already approved" in out["refused"]


def test_what_changed_between_prepare_and_confirm_gives_409_and_runs_nothing(svc):
    setup(svc)
    token = accept(svc, **ACK)[1]["token"]
    tc.write_queue(svc, [(x, None) for x in TWO], max_usd=2.0, prd={"sha": "f" * 64, "dir": "/elsewhere"})     # a terminal `prd approve` (or another queue) in between: the stage differs
    status, out = svc.confirm(token)
    assert status == 409 and svc.cli == [] and svc.spawner.calls == []


def test_a_config_edit_between_prepare_and_confirm_gives_409(svc):
    setup(svc)
    token = accept(svc, **ACK)[1]["token"]
    svc.actions.cfg["issue_writer"]["code_max_usd"] = 0.8
    status, out = svc.confirm(token)
    assert status == 409 and svc.cli == []


@pytest.mark.parametrize("made", [{"job_cap_usd": 0.5}, {"max_usd": 1.0}, {"environment": "other"}, {"repo": "/somewhere/else"}, {"base_commit": "d" * 40}, {"name": "other"}])
def test_a_queue_that_is_not_the_one_the_card_showed_releases_nothing(svc, made):
    setup(svc)
    svc.made = made
    status, out = run_all(svc)
    assert status == 200 and out["accepted"] is True and out["released"] is False and out["stopped_at"] == "go" and out["queue"] == QID
    assert len(svc.cli) == 1 and svc.spawner.calls == []                       # `prd approve` ran, `queue go` and the step did not


def test_the_audit_line_before_the_money_stops_the_run_when_it_cannot_be_written(svc, monkeypatch):
    setup(svc)
    real = svc.actions.audit

    def audit(**rec):
        if rec.get("attempt") == "go":
            raise OSError("disk")
        return real(**rec)
    monkeypatch.setattr(svc.actions, "audit", audit)
    status, out = run_all(svc)
    assert status == 200 and out["released"] is False and out["stopped_at"] == "go" and "audit" in out["why"] and len(svc.cli) == 1


def test_a_refused_first_command_changes_nothing_and_is_a_409(svc):
    setup(svc)
    token = accept(svc, **ACK)[1]["token"]
    svc.actions.plans.run = lambda argv: (2, "refused: BLOCK: x; nothing was approved\n")
    status, out = svc.confirm(token)
    assert status == 409 and svc.spawner.calls == []


def test_a_step_that_cannot_start_leaves_the_money_released_and_says_so(svc):
    setup(svc)
    token = accept(svc, **ACK)[1]["token"]
    svc.spawner.busy_ids.add(QID)
    status, out = svc.confirm(token)
    assert status == 200 and out["released"] is True and out["started"] is False and out["stopped_at"] == "step" and svc.spawner.calls == []
    assert any(q == QID for q, _u, _a in svc.actions.plans.audited(svc.actions.clock())) and svc.actions.pending


def test_an_exception_in_the_step_never_reaches_the_client_and_keeps_the_money_counted(svc, monkeypatch):
    setup(svc)
    token = accept(svc, **ACK)[1]["token"]

    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(svc.actions.steps, "execute", boom)
    status, out = svc.confirm(token)
    assert status == 200 and out["released"] is True and out["started"] is False and out["stopped_at"] == "step" and out["why"] == "RuntimeError"
    assert svc.actions.pending and svc.actions.pending[-1][2] == 2.0
    ok = [r for r in svc.audit() if r.get("action") == "plan_accept" and r.get("ok") == "confirm"]
    assert ok and ok[0]["released"] is True and ok[0]["started"] is False


def test_the_step_argv_is_the_one_queue_step_builds(svc):
    setup(svc)
    run_all(svc)
    (call,) = svc.spawner.calls
    argv = call["argv"]
    assert "--max-usd" not in argv and "--web" not in argv and "--reference-patch" not in argv and "--max-iterations" not in argv and "--auto" not in argv


def test_the_page_state_offers_the_button_from_the_same_builders(svc):
    setup(svc)
    st = svc.actions.accept.state(PJOB)
    assert st["action"] == "plan_accept" and st["stage"] == ["plan", "go", "step"] and st["needs"] == ["ack"] and st["ack_items"] == [1, 2]
    svc.actions.pending.append((svc.clock(), ("go", "qother"), 6.0))
    st = svc.actions.accept.state(PJOB)
    assert st["action"] is None and "daily cap" in st["why"]
    assert svc.actions.accept.state("not-a-job")["action"] is None


# ---- the install card's then_step ----------------------------------------------------------------------------------

def queue_with_job(svc, auto=True, via="ui", at=None, closed=False):
    d, _ = tc.write_queue(svc, [(TWO[0], "j20261117_120000_aaa1"), (TWO[1], None)], max_usd=2.0, job_cap_usd=1.0, repo=svc.repo)
    p = d / "queue.json"
    q = json.loads(p.read_text())
    q["approved"] = {"sha": rq.list_sha(q), "at": t.iso(t.NOW - 100 if at is None else at), "by": "x", **({"via": via} if via else {}), **({"auto_next": True} if auto else {})}
    if closed:
        q["closed"] = {"at": "t", "note": "x"}
    p.write_text(json.dumps(q))


def test_the_install_card_offers_the_next_start_only_for_a_queue_accepted_with_it(svc):
    ap = svc.actions.apply_reply
    queue_with_job(svc)
    assert ap.then_step("j20261117_120000_aaa1") == {"queue": QID, "item": 2, "drafter_cap_usd": svc.actions.accept.drafter_cap(1.0)}
    assert ap.then_step("j20261117_120000_zzzz") is None                      # not an item's job


@pytest.mark.parametrize("kw", [{"auto": False}, {"via": None}, {"at": t.NOW - 25 * 3600}, {"closed": True}])
def test_the_install_card_offers_nothing_when_a_condition_fails(svc, kw):
    queue_with_job(svc, **kw)
    assert svc.actions.apply_reply.then_step("j20261117_120000_aaa1") is None


def test_the_last_issue_has_no_next_and_no_key_means_no_offer(svc):
    queue_with_job(svc)
    p = svc.queues / QID / "queue.json"
    q = json.loads(p.read_text())
    q["items"][1]["job"] = "j20261117_120100_aaa2"
    p.write_text(json.dumps(q))
    assert svc.actions.apply_reply.then_step("j20261117_120100_aaa2") is None
    assert svc.actions.apply_reply.then_step("j20261117_120000_aaa1") is not None
    svc.actions.environ = {}
    assert svc.actions.apply_reply.then_step("j20261117_120000_aaa1") is None


def apply_argv(svc, then):
    svc.actions.apply_reply.execute("code_apply", {}, {"job": "j20261117_120000_aaa1", "sha": "a" * 64, "reason": None, "then_step": then})
    return svc.spawner.calls[-1]["argv"]


def test_the_apply_command_carries_then_step_only_from_the_card(svc):
    plain = apply_argv(svc, None)
    assert "--then-step" not in plain and "--key-file" not in plain
    full = apply_argv(svc, {"queue": QID, "item": 2, "drafter_cap_usd": 0.5})
    assert "--then-step" in full and "--yes" in full and full[full.index("--key-file") + 1] == t.KEY and "--via" in full and full[full.index("--via") + 1] == "ui"
    assert full[-2:] == ["--", "j20261117_120000_aaa1"]


# ---- review findings ---------------------------------------------------------------------------------------------------

def test_the_install_cards_digest_binds_then_step_and_the_drafter_cap(svc):
    ap = svc.actions.apply_reply
    queue_with_job(svc)
    base = {"job": "j20261117_120000_aaa1"}
    assert ap.then_step(base["job"]) is not None
    a = svc.actions
    before = a.digest({"then_step": ap.then_step(base["job"])})
    svc.actions.cfg["router"] = {"draft_max_usd": 0.3}
    assert a.digest({"then_step": ap.then_step(base["job"])}) != before             # a changed drafter cap is a changed card
    queue_with_job(svc, auto=False)
    assert ap.then_step(base["job"]) is None                                        # a queue that lost the consent: the card now says nothing starts


def test_build_apply_puts_then_step_into_the_card_and_its_run_params(svc, monkeypatch):
    ap = svc.actions.apply_reply
    seen = {}
    monkeypatch.setattr(ap, "_install", lambda job_id: ({"patch_sha12": "a" * 12, "patch_sha256": "a" * 64, "checks": [], "patch_read_kind": "ok", "patch_read": {"reader": {"kind": "argus", "id": "r1"}},
                                                         "patch_read_second": None, "files": []}, b"x", "a" * 64))
    monkeypatch.setattr(ap, "_second", lambda card: {"reader": {"kind": "argus", "id": "r2"}})
    monkeypatch.setattr(ap, "final_readings", lambda card: True)
    monkeypatch.setattr(ap, "_repo_ok", lambda job_id: ("athena", svc.repo))
    monkeypatch.setattr(ap, "patch_text", lambda job_id, have=None: ("a" * 64, "x", None))
    monkeypatch.setattr(ap, "_git_state", lambda repo: ("feature", "h" * 40, False))
    monkeypatch.setattr(ap, "then_step", lambda job_id: seen.setdefault("then", {"queue": QID, "item": 2, "drafter_cap_usd": 0.5}))
    card, rp = ap.build_apply({"job": "j20261117_120000_aaa1", "sha": "a" * 12})
    assert card["then_step"] == {"queue": QID, "item": 2, "drafter_cap_usd": 0.5} and rp["then_step"] == card["then_step"]
    seen.clear()
    monkeypatch.setattr(ap, "then_step", lambda job_id: None)
    card, rp = ap.build_apply({"job": "j20261117_120000_aaa1", "sha": "a" * 12})
    assert card["then_step"] is None and rp["then_step"] is None


def test_a_flag_that_changes_between_prepare_and_confirm_gives_409(svc, monkeypatch):
    setup(svc)
    token = accept(svc, **ACK)[1]["token"]
    real = svc.actions.plans.card_facts

    def changed(f):
        cf = real(f)
        cf["items"][0]["warning"] = False
        return cf
    monkeypatch.setattr(svc.actions.plans, "card_facts", changed)
    status, out = svc.confirm(token)
    assert status in (400, 409) and svc.cli == []


def test_a_drafter_cap_that_is_not_the_cards_stops_before_the_step(svc, monkeypatch):
    setup(svc)
    token = accept(svc, **ACK)[1]["token"]
    real = svc.actions.steps.build_step

    def other(params):
        card, rp = real(params)
        return {**card, "drafter_cap_usd": card["drafter_cap_usd"] + 0.01}, rp
    monkeypatch.setattr(svc.actions.steps, "build_step", other)
    status, out = svc.confirm(token)
    assert status == 200 and out["released"] is True and out["started"] is False and out["stopped_at"] == "step" and "drafter" in out["why"] and svc.spawner.calls == []


def test_an_unexpected_error_between_the_checks_and_the_money_releases_nothing(svc, monkeypatch):
    setup(svc)
    token = accept(svc, **ACK)[1]["token"]

    def boom(params):
        raise RuntimeError("x")
    monkeypatch.setattr(svc.actions.plans, "build_go", boom)
    status, out = svc.confirm(token)
    assert status == 200 and out["accepted"] is True and out["released"] is False and out["stopped_at"] == "go" and len(svc.cli) == 1


def test_a_cut_money_command_is_reported_as_unknown_not_as_not_released(svc):
    setup(svc)
    token = accept(svc, **ACK)[1]["token"]
    real = svc.actions.plans.run

    def run(argv):
        if "queue" in argv and "go" in argv:
            return None, ""
        return real(argv)
    svc.actions.plans.run = run
    status, out = svc.confirm(token)
    assert status == 200 and out["released"] is None and out["stopped_at"] == "go" and "unknown" in out["why"] and svc.spawner.calls == []
    assert svc.actions.pending and svc.actions.pending[-1][2] == 2.0


def test_the_card_with_auto_next_off_says_so_and_differs_from_the_one_with_it_on(svc):
    setup(svc)
    off = accept(svc, **ACK, auto_next="0")[1]["card"]
    on = accept(svc, **ACK, auto_next="1")[1]["card"]
    assert off["auto_next"] is False and on["auto_next"] is True and off["auto_next_note"] is None and on["auto_next_note"]
    assert svc.actions.digest(off) != svc.actions.digest(on)


def test_the_page_never_offers_what_prepare_refuses_for_the_config(svc):
    setup(svc)
    svc.actions.cfg["issue_writer"]["repos"] = {}
    st = svc.actions.accept.state(PJOB)
    assert st["action"] is None and accept(svc, **ACK)[0] == 409


def test_a_queue_made_under_another_config_is_bound_from_the_queue_not_the_config(svc):
    setup(svc, queue=True, qkw={"repo": svc.repo, "job_cap_usd": 0.9})                         # a terminal `prd approve` under another code_max_usd
    status, out = accept(svc, **ACK)
    assert status == 200 and out["card"]["job_cap_usd"] == 0.9
    status, body = svc.confirm(out["token"])
    assert status == 200 and body["released"] is True and body["started"] is True


def test_a_queue_whose_list_changed_while_checking_releases_nothing(svc, monkeypatch):
    setup(svc)
    token = accept(svc, **ACK)[1]["token"]
    real = svc.actions.plans.build_go

    def other(params):
        card, rp = real(params)
        return card, {**rp, "sha": "0" * 64}
    monkeypatch.setattr(svc.actions.plans, "build_go", other)
    status, out = svc.confirm(token)
    assert status == 200 and out["released"] is False and out["stopped_at"] == "go" and "changed" in out["why"] and len(svc.cli) == 1


def test_a_cost_that_needs_a_reason_is_asked_for_before_anything_runs(svc):
    setup(svc, reference=False)                                           # no applied job to compare with: the machine asks for a reason
    status, out = accept(svc, **ACK)
    assert status == 409 and "type why you accept it" in out["refused"] and svc.cli == []
    status, out = accept(svc, **ACK, reason="the cost is fine, two small issues")
    assert status == 200 and out["card"]["reason"] == "the cost is fine, two small issues"
    status, body = svc.confirm(out["token"])
    assert status == 200 and body["released"] is True and any("--reason-file" in " ".join(c) for c in svc.cli)


def test_a_clash_list_asks_for_the_reason_at_the_first_stage_before_any_queue_exists(svc):
    """SPEC_LOOSEN_GATE: the plan can be accepted before a queue exists; the reason is asked now, or a queue that cannot be released would be left behind."""
    from codetask import issue_writer as iw
    clashy = iw.with_clashes(tp.TWO[1], [{"file": "tests/test_db.py", "line": 54, "why": "the exact column set of transactions: it gains a column"}])
    setup(svc, texts=[tp.TWO[0], clashy])                                       # no queue yet
    status, out = accept(svc, **ACK, auto_next="0")
    assert status == 409 and "issue 2 lists existing tests" in out["refused"] and svc.cli == []     # nothing was approved, no queue made
    reason = "the listed test only reads the old column and is not touched by this issue"
    status, out = accept(svc, **ACK, auto_next="0", reason=reason)
    assert status == 200 and out["card"]["reason"] == reason and any("contradict it" in f for f in out["card"]["flags"])
    assert svc.actions.accept.state(PJOB)["needs"] == ["ack", "reason"] if hasattr(svc.actions.accept, "state") else True
