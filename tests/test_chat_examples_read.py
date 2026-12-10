"""SPEC_CHAT_EXAMPLES_READ Rev 3: `examples_read_run` and `examples_accept`, the chat's two actions on the number readers of a PRD plan. Real files in a temporary jobs directory,
a real server on a free port; the spawner and the argv runner are recorders; no model, no network."""
import copy
import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_chat_actions as t  # noqa: E402
import test_chat_accept as tca  # noqa: E402
import test_examples_read as ter  # noqa: E402
from router import chat_actions as ca  # noqa: E402
from router import examples_read as er  # noqa: E402
from router import examples_read_run as erun  # noqa: E402
from test_chat_cards import PJOB  # noqa: E402

REASON = "angka tata letak adalah pilihan desain penulis, tidak ada angka yang salah"


@pytest.fixture
def svc(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    s = t.Service(tmp_path, cfg=tca.make_cfg(repo))
    s.repo = os.path.realpath(repo)
    s.queues = tmp_path / "queues"
    s.queues.mkdir()
    s.actions.cards.queues_dir = s.queues
    s.cli = []
    s.cli_code = 0
    s.cli_line = ""

    def fake(argv):
        s.cli.append(argv)
        return s.cli_code, s.cli_line
    s.actions.plans.run = fake
    ter.make(s.jobs, extra_items=1)                       # item 1 has examples, item 2 has none
    yield s
    s.stop()


def plan_dir(s):
    return s.jobs / PJOB


def read_first(s, verdict="concerns", sources=("hanya tulisan penulis",), rid="opus-1", item=1):
    text, info = er.bundle(s.jobs, PJOB, item)
    return er.record(PJOB, item, verdict, info["bundle_sha256"], rid, list(sources), "angka hanya dari tulisan penulis", deps=ter.DEPS, jobs_dir=s.jobs)


def read_second(s, verdict="concerns", sources=("hanya tulisan penulis",), rid="opus-2", item=1):
    text, info = er.bundle(s.jobs, PJOB, item)
    return er.record(PJOB, item, verdict, info["bundle_sha256"], rid, list(sources), "angka hanya dari tulisan penulis", deps=ter.DEPS, jobs_dir=s.jobs, second=True)


def ledger_call(svc, call_id, usd=0.05, ts=1.0, status="ok", priced=True):
    """Two lines of the turn's examples ledger as the harness writes them: the start (with its worst case) and the end of one call."""
    lines = [{"ts": ts, "event": "llm_call_started", "call_id": call_id, "worst_tokens": 100, "worst_usd_nano": int(usd * 2e9)},
             {"ts": ts + 0.1, "event": "llm_call", "call_id": call_id, "status": status, "tokens": 50, **({"usd_nano": int(usd * 1e9)} if priced else {})}]
    with open(plan_dir(svc) / "examples_read_ledger_w1.jsonl", "a") as f:
        for ln in lines:
            f.write(json.dumps(ln) + "\n")


def prep_read(s, **kw):
    return s.prepare(action="examples_read_run", job=PJOB, **kw)


def prep_accept(s, items="1", reason=REASON, **kw):
    return s.prepare(action="examples_accept", job=PJOB, items=items, reason=reason, **kw)


def audit_lines(s):
    p = s.actions.audit_path
    return [json.loads(x) for x in Path(p).read_text().splitlines()] if Path(p).exists() else []


# ---- examples_read_run: the card ----------------------------------------------------------------------------------------------------

def test_the_read_card_lists_the_items_with_something_to_read_and_the_money(svc):
    status, out = prep_read(svc)
    assert status == 200, out
    c = out["card"]
    assert c["action"] == "examples_read_run" and c["items"] == [1] and c["turn"] == "w1" and len(c["folder_sha"]) == 64
    assert c["reader_ids"] == [erun.reader_id(erun.FIRST), erun.reader_id(erun.SECOND)]
    assert c["cap_usd"] == 0.30 and c["billed_usd"] == 0.0 and c["remaining_usd"] == 0.30 and "readers" not in c
    assert svc.spawner.calls == []


def test_a_pair_that_stands_is_not_listed_and_nothing_to_read_is_refused(svc):
    read_first(svc, "ok", ("permintaan Atha",))
    read_second(svc, "ok", ("permintaan Atha",))
    status, out = prep_read(svc)
    assert status == 409 and "nothing to read" in json.dumps(out)


def test_two_fresh_readings_with_a_concerns_alone_are_nothing_to_read_but_something_to_accept(svc):
    read_first(svc)
    read_second(svc)
    status, out = prep_read(svc)
    assert status == 409 and "nothing to read" in json.dumps(out)
    status, out = prep_accept(svc)
    assert status == 200 and [x["n"] for x in out["card"]["items"]] == [1]


def test_a_damaged_note_file_refuses_the_card(svc):
    (plan_dir(svc) / "examples_read_w1.json").write_text("not json")
    status, out = prep_read(svc)
    assert status == 409 and "cannot be set up" in json.dumps(out)


def test_only_the_job_is_a_parameter(svc):
    assert svc.prepare(action="examples_read_run", job=PJOB, reason="x" * 12)[0] == 400
    assert svc.prepare(action="examples_read_run")[0] in (400, 404)


def test_no_reader_key_refuses(svc):
    svc.actions.environ = {}
    status, out = prep_read(svc)
    assert status == 409 and "is not set" in json.dumps(out)


def test_busy_job_refuses(svc):
    svc.spawner.busy_ids.add(PJOB)
    status, out = prep_read(svc)
    assert status == 409 and "is going on" in json.dumps(out)


def test_a_pending_queue_does_not_refuse_but_an_approved_one_does(svc):
    from test_chat_cards import write_queue
    sha = json.loads((plan_dir(svc) / "job.json").read_text())["prd_turns"][0]["folder_sha"]
    write_queue(svc, [("do one thing\n", None)], prd={"sha": sha, "dir": str(plan_dir(svc) / "prd-w1")}, repo=svc.repo, jobs_dir=str(svc.jobs))
    assert prep_read(svc)[0] == 200
    qp = svc.queues / tca.QID / "queue.json"
    q = json.loads(qp.read_text())
    q["approved"] = {"sha": "x", "at": t.iso(t.NOW - 5), "by": "x", "via": "ui"}
    qp.write_text(json.dumps(q))
    status, out = prep_read(svc)
    assert status == 409 and "already approved" in json.dumps(out)


# ---- examples_read_run: the confirm, the money, the limits ---------------------------------------------------------------------------------

def confirm_read(svc):
    status, out = prep_read(svc)
    assert status == 200, out
    return svc.confirm(out["token"])


def test_confirm_starts_exactly_the_cli_with_the_reader_key_and_the_job_last(svc):
    status, out = confirm_read(svc)
    assert status == 200 and out["started"] is True
    [call] = svc.spawner.calls
    argv = call["argv"]
    assert call["action"] == "examples_read_run" and call["job"] == PJOB
    i = argv.index("examples-read-run")
    assert argv[i:i + 9] == ["examples-read-run", "--all", "--cap-usd", "0.3", "--via", "ui", "--key-file", t.KEY, "--yes"] and argv[-2:] == ["--", PJOB]
    assert "--item" not in argv


def test_the_reader_key_is_the_reader_slot_when_there_is_one(svc):
    svc.actions.environ = {**svc.actions.environ, ca.READER_KEY_ENV: "/keys/reader"}
    confirm_read(svc)
    assert "/keys/reader" in svc.spawner.calls[0]["argv"]


def test_the_attempt_line_carries_the_money_the_day_counts(svc):
    confirm_read(svc)
    [line] = [r for r in audit_lines(svc) if r.get("action") == "examples_read_run" and r.get("attempt") == "confirm"]
    assert line["usd"] == 0.30 and line["job"] == PJOB
    assert svc.actions.apply_reply.audited(svc.clock()) == pytest.approx(0.30)


def test_the_exposure_of_the_card_is_what_remains_of_the_cap(svc):
    ledger_call(svc, "c1", usd=0.05)
    status, out = prep_read(svc)
    assert status == 200
    c = out["card"]
    assert c["billed_usd"] == pytest.approx(0.05) and c["remaining_usd"] == pytest.approx(0.25)
    assert svc.actions.exposure_of(c) == pytest.approx(0.25)


def test_a_spent_cap_refuses(svc):
    svc.actions.cfg["chat"]["examples_read_cap_usd"] = 0.05
    ledger_call(svc, "c1", usd=0.05)
    status, out = prep_read(svc)
    assert status == 409 and "not enough for a reading" in json.dumps(out)


def test_the_cap_comes_from_the_config_and_a_bad_value_is_the_default(svc):
    svc.actions.cfg["chat"]["examples_read_cap_usd"] = 0.5
    assert prep_read(svc)[1]["card"]["cap_usd"] == 0.5
    for bad in (0, -1, 9, "x", True, float("nan")):
        svc.actions.cfg["chat"]["examples_read_cap_usd"] = bad
        assert prep_read(svc)[1]["card"]["cap_usd"] == 0.30


def test_a_ledger_without_a_price_refuses(svc):
    ledger_call(svc, "c1", priced=False)
    status, out = prep_read(svc)
    assert status == 409 and "not complete" in json.dumps(out)


def test_the_limit_is_two_confirmed_runs_a_day_and_it_is_this_actions_own(svc):
    for n in range(2):
        confirm_read(svc)
        svc.spawner.busy_ids.discard(PJOB)
        ledger_call(svc, f"c{n}", usd=0.001, ts=svc.clock() + n)        # a run that made a call: the ledger line sits inside its window
    status, out = prep_read(svc)
    assert status == 409 and "2 times" in json.dumps(out)


def test_a_patch_read_on_the_same_audit_does_not_count_here(svc):
    for n in range(3):
        svc.clock.t += 10
        svc.actions.audit(action="patch_read_run", attempt="confirm", job=PJOB, usd=0.1)
        ledger_call(svc, f"p{n}", usd=0.001, ts=svc.clock.t + 1)          # a call sits in each window: the patch runs would count if the counter were shared
    assert svc.actions.apply_reply.examples_reads_today(PJOB, "w1", svc.clock()) == 0
    assert prep_read(svc)[0] == 200


def test_a_failed_call_in_the_window_is_not_a_successful_run(svc):
    for n in range(3):
        svc.clock.t += 10
        status, out = prep_read(svc)
        assert status == 200
        svc.confirm(out["token"])
        svc.spawner.busy_ids.discard(PJOB)
        ledger_call(svc, f"f{n}", usd=0.001, ts=svc.clock.t + 1, status="error")
    assert svc.actions.apply_reply.examples_reads_today(PJOB, "w1", svc.clock()) == 0


def test_a_run_in_which_no_call_succeeded_is_not_counted(svc):
    for _ in range(3):
        status, out = prep_read(svc)
        assert status == 200
        svc.confirm(out["token"])
        svc.spawner.busy_ids.discard(PJOB)
    assert svc.actions.apply_reply.examples_reads_today(PJOB, "w1", svc.clock()) == 0


def test_a_new_turn_between_prepare_and_confirm_is_a_409_card(svc):
    status, out = prep_read(svc)
    data = json.loads((plan_dir(svc) / "job.json").read_text())
    data["prd_turns"][0]["folder_sha"] = "e" * 64
    (plan_dir(svc) / "job.json").write_text(json.dumps(data))
    status, out2 = svc.confirm(out["token"])
    assert status in (404, 409) and svc.spawner.calls == []


# ---- examples_accept ------------------------------------------------------------------------------------------------------------------

def concerns_pair(svc):
    read_first(svc)
    read_second(svc)


def confirm_accept(svc, **kw):
    status, out = prep_accept(svc, **kw)
    assert status == 200, out
    return svc.confirm(out["token"])


def test_the_accept_card_shows_the_notes_as_text_with_the_full_shas_and_the_label(svc):
    concerns_pair(svc)
    status, out = prep_accept(svc)
    assert status == 200
    c = out["card"]
    [it] = c["items"]
    found, info = er.concerns_of(svc.jobs, PJOB, 1)
    assert it["n"] == 1 and it["bundle_sha256"] == info["bundle_sha256"] and it["concerns_sha256"] == er.concerns_digest(found)
    assert [x["reader_id"] for x in it["concerns"]] == ["opus-1", "opus-2"] and it["concerns"][0]["note"].startswith("angka hanya")
    assert c["reason"] == REASON and c["label"] == er.ACCEPT_LABEL and c["turn"] == "w1" and len(c["folder_sha"]) == 64
    assert svc.cli == [] and svc.spawner.calls == []


def test_confirm_runs_examples_accept_per_item_with_the_equal_sign_reason_and_never_apply(svc):
    concerns_pair(svc)
    status, out = confirm_accept(svc, reason="- alasan yang diawali garis, aman " + "x" * 5)
    assert status == 200 and out["accepted"] == [1] and out["done"] is True
    [argv] = svc.cli
    i = argv.index("examples-accept")
    found, info = er.concerns_of(svc.jobs, PJOB, 1)
    assert argv[i:] == ["examples-accept", "--item", "1", "--bundle-sha", info["bundle_sha256"], "--concerns-sha", er.concerns_digest(found),
                        "--reason=- alasan yang diawali garis, aman xxxxx", "--", PJOB]
    assert "apply" not in argv and svc.spawner.calls == []


def test_the_items_are_text_and_must_be_ticked_ones_that_qualify(svc):
    concerns_pair(svc)
    for bad in ("", "1,1", "a", "1;2", "0", "1,2,3,4,5,6,7,8,9,10,11"):
        assert prep_accept(svc, items=bad)[0] == 400
    status, out = prep_accept(svc, items="2")                          # item 2 has no examples: nothing to accept
    assert status == 409 and "no concerns to accept" in json.dumps(out)
    status, out = prep_accept(svc, items="1,9")
    assert status == 409


def test_a_ticked_item_that_stops_qualifying_is_a_409_not_dropped(svc):
    concerns_pair(svc)
    status, out = prep_accept(svc)
    shas = out["card"]["items"][0]["concerns_sha256"]
    (svc.jobs / PJOB / "examples_read_w1.json").unlink()
    status, out2 = svc.confirm(out["token"])
    assert status == 409 and svc.cli == []


def test_a_bundle_that_changed_between_prepare_and_confirm_is_a_409_card(svc):
    concerns_pair(svc)
    status, out = prep_accept(svc)
    path = svc.jobs / PJOB / "examples_read_w1.json"
    data = json.loads(path.read_text())
    data["entries"]["1"]["note"] = "another note"                        # other concerns, same bundle: the concerns sha moves
    path.write_text(json.dumps(data))
    status, out2 = svc.confirm(out["token"])
    assert status == 409 and svc.cli == []


@pytest.mark.parametrize("reason", ["", "pendek", "x" * 501, "ada\x07kontrol disini", "sk-or-v1-" + "a1" * 30 + " itu kunci"])
def test_the_reason_is_the_humans_own_and_refused_when_not_allowed(svc, reason):
    concerns_pair(svc)
    assert prep_accept(svc, reason=reason)[0] == 400


def test_a_reason_nine_characters_long_is_refused_and_ten_passes(svc):
    concerns_pair(svc)
    assert prep_accept(svc, reason="x" * 9)[0] == 400
    assert prep_accept(svc, reason="x" * 10)[0] == 200


def test_a_foreman_proposal_cannot_fill_the_reason_or_the_items(svc):
    concerns_pair(svc)
    status, out = svc.prepare(action="examples_accept", job=PJOB, items="1", reason=REASON, source_job="j20261210_000000_aaaa", source_turn="1")
    assert status in (400, 409)


def test_the_first_failure_stops_the_rest_and_says_what_was_done(svc):
    ter.make(svc.jobs, extra_items=0)                                      # one examples item; make a second one with examples through a second run
    concerns_pair(svc)
    svc.cli_code, svc.cli_line = 1, "refused: the bundle is not the one you were shown"
    status, out = confirm_accept(svc)
    assert status == 409 and "stopped at item 1" in json.dumps(out) and "the bundle is not the one" in json.dumps(out)


def test_the_audit_has_the_items_and_a_hash_of_the_reason_never_its_text_and_no_money(svc):
    concerns_pair(svc)
    confirm_accept(svc)
    lines = [r for r in audit_lines(svc) if r.get("action") == "examples_accept"]
    assert lines
    for r in lines:
        assert "reason" not in r and REASON not in json.dumps(r)
    [att] = [r for r in lines if r.get("attempt") == "confirm"]
    assert att["usd"] == 0.0 and att["items"] == [1] and att["reason_sha256"] == hashlib.sha256(REASON.encode()).hexdigest()
    assert svc.actions.apply_reply.audited(svc.clock()) == 0.0


def test_an_accept_is_not_money_and_not_a_read_of_the_day(svc):
    concerns_pair(svc)
    confirm_accept(svc)
    assert svc.actions.exposure_of(prep_accept(svc, items="1")[1]["card"]) == 0.0 if prep_accept(svc, items="1")[0] == 200 else True
    assert svc.actions.apply_reply.examples_reads_today(PJOB, "w1", svc.clock()) == 0


def test_the_accepted_item_is_no_longer_offered_and_the_cli_stub_wrote_nothing_by_itself(svc):
    concerns_pair(svc)
    # the real command: accept through the library as the CLI does, then the card has nothing left
    found, info = er.concerns_of(svc.jobs, PJOB, 1)
    er.accept(PJOB, 1, info["bundle_sha256"], er.concerns_digest(found), REASON, deps=ter.DEPS, jobs_dir=svc.jobs)
    status, out = prep_accept(svc)
    assert status == 409 and "no concerns to accept" in json.dumps(out)


# ---- the Accept panel's state ---------------------------------------------------------------------------------------------------------


def test_the_panel_offers_the_readers_first_then_the_concerns_then_the_plan(svc):
    s0 = svc.actions.accept.state(PJOB)
    assert s0["action"] == "examples_read_run" and "no two agreeing readings" in s0["why"] and s0["stage"] == [] and s0["needs"] == [] and s0["ack_items"] == []
    concerns_pair(svc)
    s1 = svc.actions.accept.state(PJOB)
    assert s1["action"] == "examples_accept" and s1["items"] == [1]
    found, info = er.concerns_of(svc.jobs, PJOB, 1)
    er.accept(PJOB, 1, info["bundle_sha256"], er.concerns_digest(found), REASON, deps=ter.DEPS, jobs_dir=svc.jobs)
    s2 = svc.actions.accept.state(PJOB)
    assert s2["action"] in ("plan_accept", None) and s2["action"] not in ("examples_read_run", "examples_accept")


def test_the_panel_offers_the_acceptance_when_the_read_card_refuses_for_the_cap(svc):
    concerns_pair(svc)
    svc.actions.cfg["chat"]["examples_read_cap_usd"] = 0.02
    ledger_call(svc, "c1", usd=0.019)
    s = svc.actions.accept.state(PJOB)
    assert s["action"] == "examples_accept"


def test_the_panel_offers_nothing_for_other_gates(svc):
    svc.spawner.busy_ids.add(PJOB)
    s = svc.actions.accept.state(PJOB)
    assert s["action"] is None


def test_the_foreman_never_sees_the_reason(svc):
    concerns_pair(svc)
    confirm_accept(svc)
    from router import manager_route as mr
    ctx = mr.steps_context([{"job": PJOB, "kind": "prd", "state": "AWAITING_HUMAN", "usd": None}])
    assert REASON not in ctx
    for name in ("manager_route", "manager_job"):
        src = (Path(__file__).resolve().parent.parent / "router" / f"{name}.py").read_text()
        assert "examples_accept" not in src and "examples_read_run" not in src
