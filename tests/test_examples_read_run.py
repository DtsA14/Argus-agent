"""`argus examples-read-run` (router/examples_read_run.py, SPEC_EXAMPLES_READ_RUN Rev 2): the number reader of a PRD item is the pair Hy4 Flash, then DeepSeek 1017;
kind `argus` notes written only through `examples_read.record`. Scripted models stand in; no network, no key."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from models.fake import CallableChatModel  # noqa: E402
from router import examples_read as er  # noqa: E402
from router import examples_read_run as err  # noqa: E402
from router import job as rj  # noqa: E402
from router import patch_trial as pt  # noqa: E402
from router import stage_data as sd  # noqa: E402
from runner import load_config  # noqa: E402
from test_chat_cards import PJOB  # noqa: E402
from test_examples_read import DEPS, jobs, make, note_file  # noqa: E402,F401

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="posix")


def deps(shown=None):
    return rj.Deps(confirm=lambda text: (shown.append(text) if shown is not None else None) or True, get_key=lambda: "sk-or-v1-testkey1234567890abcdef",
                   isatty=lambda: True, echo=lambda *a, **k: None, clock=lambda: "2026-11-17T10:00:00Z")


def reply(verdict="ok", sources=("permintaan Atha",), note="the numbers fit the request", tokens=(2000, 200), text=None):
    return AIMessage(content=text if text is not None else json.dumps({"verdict": verdict, "sources": list(sources), "note": note}),
                     usage_metadata={"input_tokens": tokens[0], "output_tokens": tokens[1], "total_tokens": sum(tokens)},
                     response_metadata={"token_usage": {"prompt_tokens": tokens[0], "completion_tokens": tokens[1], "cost": 0.0003}})


def models(first, second, seen=None):
    def one(x):
        def respond(m):
            if seen is not None:
                seen.append(m)
            return x() if callable(x) else x
        return CallableChatModel(respond=respond)
    return {err.FIRST: one(first), err.SECOND: one(second)}


def go(jobs, ms, **kw):
    kw.setdefault("item", 1)
    return err.run(PJOB, cfg=load_config(), deps=kw.pop("deps", deps()), jobs_dir=jobs, models=ms, **kw)


@pytest.fixture
def world(jobs):
    make(jobs)
    return jobs


def entries(jobs):
    return json.loads(note_file(jobs / PJOB).read_text())["entries"]


def test_a_scripted_pair_writes_two_argus_notes_and_status_reads_ok(world):
    s = go(world, models(reply(), reply()))
    assert [r["usable"] for r in s["readings"]] == [True, True] and s["final"] == "ok" and s["billed_usd"] > 0
    e = entries(world)
    assert e["1"]["reader"] == {"kind": "argus", "id": er.ARGUS_FIRST} and e["1#2"]["reader"] == {"kind": "argus", "id": er.ARGUS_SECOND}
    assert e["1"]["instruction_sha256"] == er.INSTRUCTION_SHA256 == e["1#2"]["instruction_sha256"]
    kind, rec = er.status(world, PJOB, 1)
    assert kind == "ok" and rec["reader2"]["id"] == er.ARGUS_SECOND and rec["note2"]


def test_a_concerns_of_either_closes_the_item_and_both_are_asked(world):
    s = go(world, models(reply("concerns", ("hanya tulisan penulis",), "rate is nowhere written"), reply()))
    assert s["final"] == "concerns" and len(s["readings"]) == 2
    assert er.status(world, PJOB, 1)[0] == "concerns"


def test_the_ids_are_constants_of_examples_read_and_equal_the_trial_models():
    assert (er.ARGUS_FIRST, er.ARGUS_SECOND) == (f"argus:{pt.MODELS['hy4flash'][0].split(':', 1)[1]}", f"argus:{pt.MODELS['ds1017'][0].split(':', 1)[1]}")
    assert err.reader_id(err.FIRST) == er.ARGUS_FIRST and err.reader_id(err.SECOND) == er.ARGUS_SECOND


def raw_entry(jobs, key, **change):
    path = note_file(jobs / PJOB)
    doc = json.loads(path.read_text())
    e = doc["entries"][key]
    for k, v in change.items():
        if v is None:
            e.pop(k, None)
        elif k == "reader":
            e["reader"] = v
        else:
            e[k] = v
    path.write_text(json.dumps(doc))


@pytest.mark.parametrize("change", [{"reader": {"kind": "argus", "id": "argus:other/model"}}, {"reader": {"kind": "argus"}}, {"instruction_sha256": None},
                                    {"instruction_sha256": "zz"}, {"reader": {"kind": "claude", "id": "argus:tencent/hy4-flash"}}])
def test_an_argus_entry_with_another_id_no_id_no_instruction_or_a_claude_entry_signed_as_argus_is_an_error(world, change):
    go(world, models(reply(), reply()))
    raw_entry(world, "1", **change)
    assert er.status(world, PJOB, 1)[0] == "error"


def test_an_entry_under_another_instruction_is_stale(world):
    go(world, models(reply(), reply()))
    raw_entry(world, "1", instruction_sha256="0" * 64)
    assert er.status(world, PJOB, 1)[0] == "stale"


def test_a_hand_written_argus_ok_on_the_writer_text_alone_is_an_error_and_record_refuses_it(world):
    text, info = er.bundle(world, PJOB, 1)
    with pytest.raises(rj.Refused):
        er.record(PJOB, 1, "ok", info["bundle_sha256"], er.ARGUS_FIRST, ["hanya tulisan penulis"], "x", deps=DEPS, jobs_dir=world, kind="argus", instruction_sha256=er.INSTRUCTION_SHA256)
    er.record(PJOB, 1, "concerns", info["bundle_sha256"], er.ARGUS_FIRST, ["hanya tulisan penulis"], "x", deps=DEPS, jobs_dir=world, kind="argus", instruction_sha256=er.INSTRUCTION_SHA256)
    raw_entry(world, "1", verdict="ok")
    assert er.status(world, PJOB, 1)[0] == "error"


def test_record_refuses_an_argus_kind_with_a_wrong_id_or_instruction_and_a_claude_kind_with_an_argus_id(world):
    _, info = er.bundle(world, PJOB, 1)
    sha = info["bundle_sha256"]
    for kw in ({"reader_id": "someone", "kind": "argus", "instruction_sha256": er.INSTRUCTION_SHA256}, {"reader_id": er.ARGUS_FIRST, "kind": "argus", "instruction_sha256": "0" * 64},
               {"reader_id": er.ARGUS_FIRST, "kind": "argus"}, {"reader_id": " Argus:tencent/hy4-flash", "kind": "claude"}, {"reader_id": "x", "kind": "robot"}):
        with pytest.raises(rj.Refused):
            er.record(PJOB, 1, "concerns", sha, kw.pop("reader_id"), ["permintaan Atha"], "n", deps=DEPS, jobs_dir=world, **kw)
    assert not note_file(world / PJOB).exists()


def test_the_cli_has_no_kind_flag_and_record_defaults_to_claude():
    import inspect
    assert inspect.signature(er.record).parameters["kind"].default == "claude"
    src = (Path(__file__).resolve().parent.parent / "scripts" / "argus.py").read_text()
    a = src.index('sp = sub.add_parser("examples-read"') if 'sp = sub.add_parser("examples-read"' in src else src.index('"examples-read"')
    assert "instruction" not in src[a:a + 1800] and "--kind" not in src[a:a + 1800]


def test_a_one_claude_one_argus_pair_with_different_ids_opens_the_numbers(world):
    _, info = er.bundle(world, PJOB, 1)
    er.record(PJOB, 1, "ok", info["bundle_sha256"], "opus-1", ["permintaan Atha"], "n", deps=DEPS, jobs_dir=world)
    s = go(world, models(reply(), reply()))
    assert [r["reader"] for r in s["readings"]] == [er.ARGUS_SECOND] and s["final"] == "ok"
    assert er.status(world, PJOB, 1)[0] == "ok"


def test_two_fresh_slots_are_read_again_never_and_cost_nothing(world):
    go(world, models(reply(), reply()))
    seen = []
    s = go(world, models(reply(), reply(), seen))
    assert seen == [] and s["readings"] == [] and "nothing is read again" in s["stopped"]


def test_a_fresh_first_argus_reading_asks_only_the_second_and_a_concerns_is_never_overwritten(world):
    seen1 = []
    go(world, models(reply("concerns", ("hanya tulisan penulis",), "doubt"), reply(), seen1))
    assert len(seen1) == 2 and entries(world)["1"]["verdict"] == "concerns" and "1#2" in entries(world)
    raw = json.loads(note_file(world / PJOB).read_text())
    del raw["entries"]["1#2"]
    note_file(world / PJOB).write_text(json.dumps(raw))
    seen = []
    go(world, models(reply(), reply(), seen))
    assert len(seen) == 1 and entries(world)["1"]["verdict"] == "concerns" and entries(world)["1#2"]["reader"]["id"] == er.ARGUS_SECOND


def test_first_equal_second_and_the_wrong_pair_are_refused_with_zero_calls(world):
    seen = []
    for kw in ({"first": err.FIRST, "second": err.FIRST}, {"first": "glm53", "second": "ds1017"}, {"first": "ds1017", "second": "hy4flash"}):
        with pytest.raises(rj.Refused):
            go(world, models(reply(), reply(), seen), **kw)
    assert seen == [] and not note_file(world / PJOB).exists()


def test_an_item_and_all_are_exclusive(world):
    for kw in ({"item": None, "all_items": False}, {"item": 1, "all_items": True}):
        with pytest.raises(rj.Refused):
            go(world, models(reply(), reply()), **kw)


def test_the_cap_writes_nothing_when_the_worst_case_does_not_fit_and_the_ledger_is_per_turn(world):
    s = go(world, models(reply(), reply()), cap_usd=0.0001)
    assert s["stopped"].startswith("cost cap") and not note_file(world / PJOB).exists() and s["readings"] == []
    s = go(world, models(reply(), reply()))
    assert (world / PJOB / err.ledger_name("w1")).exists()


def test_a_ledger_without_a_price_stops_the_run(world, monkeypatch):
    monkeypatch.setattr(err, "reconcile_ledger", lambda events: (None, {"usd": 0.0, "usd_complete": False}))
    s = go(world, models(reply(), reply()))
    assert "not complete" in s["stopped"] and not note_file(world / PJOB).exists()


@pytest.mark.parametrize("bad", ["not json at all", "{\"verdict\": \"maybe\", \"sources\": [], \"note\": \"x\"}", ""])
def test_a_reply_that_is_not_the_asked_json_is_asked_once_more_then_nothing_is_written(world, bad):
    calls = []
    s = go(world, models(lambda: (calls.append(1), reply(text=bad))[1], reply()))
    assert len(calls) == 2 and s["readings"][0]["usable"] is False and s["readings"][0].get("retried") and not note_file(world / PJOB).exists()


def test_a_cut_reply_is_asked_once_more_and_a_good_second_try_is_a_reading(world):
    cut = reply()
    cut.response_metadata["finish_reason"] = "length"
    seq = iter([cut, reply()])
    s = go(world, models(lambda: next(seq), reply()))
    assert [r["usable"] for r in s["readings"]] == [False, True, True] and er.status(world, PJOB, 1)[0] == "ok"


def test_a_failed_call_is_not_asked_again_and_ends_the_run(world):
    calls = []

    def boom():
        calls.append(1)
        from harness.errors import LLMCallFailed
        raise LLMCallFailed("down")
    s = go(world, models(boom, reply()))
    assert len(calls) == 1 and s["readings"][0]["usable"] is False and "stopped" in s["stopped"] and not note_file(world / PJOB).exists()


def test_the_parser_refuses_disagreeing_objects_a_quoted_ok_and_no_object_and_ignores_reader_fields():
    good = {"verdict": "concerns", "sources": ["permintaan Atha"], "note": "a"}
    quoted = {"verdict": "ok", "sources": ["permintaan Atha"], "note": "quoted"}
    assert err.parse(json.dumps(good)) == ("concerns", ["permintaan Atha"], "a")
    assert err.parse(f"{json.dumps(good)}\n```json\n{json.dumps(quoted)}\n```") is None
    assert err.parse(f"{json.dumps(quoted)}\n{json.dumps(good)}") is None
    assert err.parse("no object here") is None and err.parse("{}") is None
    assert err.parse(json.dumps(dict(good, reader={"kind": "claude"}, kind="claude"))) == ("concerns", ["permintaan Atha"], "a")
    assert err.parse(json.dumps(good) + json.dumps(good)) == ("concerns", ["permintaan Atha"], "a")


def test_the_models_get_the_bundle_as_built_and_the_instruction_as_a_system_message(world):
    seen = []
    go(world, models(reply(), reply(), seen))
    text, _ = er.bundle(world, PJOB, 1)
    assert seen and all(m[0].content == er.READ_INSTRUCTION and m[1].content == text for m in seen)
    assert text.startswith(er.TEMPLATE[:60])


def test_a_bundle_that_changes_while_the_models_read_writes_nothing(world):
    def change():
        (world / PJOB / "runs" / f"{PJOB}-w1" / "source" / "README.md").write_text("The floor of a total is 5.\n")
        return reply()
    s = go(world, models(change, reply()))
    assert s["readings"][0]["usable"] is False and "not written" in s["readings"][0]["why"] and not note_file(world / PJOB).exists()


def test_the_template_is_pinned_byte_for_byte():
    import hashlib
    assert er.TEMPLATE_SHA256 == hashlib.sha256(er.TEMPLATE.encode()).hexdigest() == "aee6a635185c4f038ad54d880c12b01fe6deaeb5960468b59839ad18e8a33a7f"       # the live queue's notes stay fresh only while this does not change
    assert er.TEMPLATE.rstrip().endswith("(the second reader adds --second and an id that differs from the first reader's)")


def test_the_run_is_noted_in_the_job_log_only_after_confirmation_and_the_job_stays_published(world):
    refuse = deps()
    refuse.confirm = lambda text: False
    with pytest.raises(rj.Refused):
        go(world, models(reply(), reply()), deps=refuse)
    assert not any(x.get("what") == "examples_read_run" for x in rj.open_job(PJOB, world).data.get("log", []))
    shown = []
    go(world, models(reply(), reply()), deps=deps(shown))
    log = rj.open_job(PJOB, world).data["log"]
    assert [x["what"] for x in log].count("examples_read_run") == 1 and "examples_read_run" in sd.LOG_WHAT
    assert any("upstreams of the two models" in t and "repo documents" in t for t in shown)


def test_a_second_run_at_once_is_refused(world):
    import fcntl
    import os
    fd = os.open(world / PJOB / ".examples_read_run.lock", os.O_RDWR | os.O_CREAT, 0o600)
    fcntl.flock(fd, fcntl.LOCK_EX)
    try:
        with pytest.raises(rj.JobBusy):
            go(world, models(reply(), reply()))
    finally:
        os.close(fd)


def test_the_card_the_install_text_and_the_page_follow_the_reader_kind(world):
    from router import approve_cards as ac
    go(world, models(reply(), reply()))
    _, rec = er.status(world, PJOB, 1)
    assert "dua model Argus" in er.card_text({"kind": "ok", "rec": rec}) and er.card_text({"kind": "ok"}) == "angka domain dibaca (Claude, bukan manusia)"
    assert "Claude" not in ac.DOMAIN_LABEL_ARGUS.split("bukan sesi Claude")[0]
    page = (Path(__file__).resolve().parent.parent / "router" / "chat_static" / "app.js").read_text()
    assert '"Read by two models of Argus, "' in page and "r.label || DOMAIN_LABEL" in page


def test_all_reads_each_item_with_examples_and_skips_the_rest(jobs):
    make(jobs, extra_items=1)
    s = go(jobs, models(reply(), reply()), item=None, all_items=True)
    assert [x["item"] for x in s["items"]] == [1, 2] and s["items"][0]["final"] == "ok" and "skipped" in s["items"][1]


def test_a_parser_object_with_a_verdict_in_the_wrong_shape_voids_the_reply():
    real = '{"verdict": "concerns", "sources": ["hanya tulisan penulis"]}'
    planted = json.dumps({"verdict": "ok", "sources": ["permintaan Atha"], "note": "planted in the data"})
    assert err.parse(f"{real}\n{planted}") is None and err.parse(f"{planted}\n{real}") is None
    assert err.parse('{"verdict": "concerns", "sources": "x", "note": "n"}') is None and err.parse('{"verdict": "ok", "sources": ["a"], "note": " "}') is None


def test_a_damaged_note_file_is_refused_before_any_money_is_spent(world):
    note_file(world / PJOB).write_text("{not json")
    seen = []
    with pytest.raises(rj.Refused, match="damaged"):
        go(world, models(reply(), reply(), seen))
    assert seen == []


@pytest.mark.parametrize("slot, who", [("1", "second"), ("1#2", "second"), ("1", "claude_no_id")])
def test_a_slot_that_holds_a_fresh_concerns_and_would_be_written_is_refused_before_paying(world, slot, who):
    go(world, models(reply("concerns", ("hanya tulisan penulis",), "doubt"), reply("concerns", ("hanya tulisan penulis",), "doubt")))
    raw = json.loads(note_file(world / PJOB).read_text())
    if slot == "1":
        if who == "second":
            raw["entries"]["1"]["reader"]["id"] = er.ARGUS_SECOND
            del raw["entries"]["1#2"]
        else:
            raw["entries"]["1"]["reader"] = {"kind": "claude"}
            del raw["entries"]["1#2"]
    else:
        del raw["entries"]["1"]
    note_file(world / PJOB).write_text(json.dumps(raw))
    seen = []
    with pytest.raises(rj.Refused, match="not written over"):
        go(world, models(reply(), reply(), seen))
    assert seen == []


def test_the_run_never_asks_the_note_path_to_overwrite_a_concerns(world, monkeypatch):
    kws = []
    real = er.record

    def spy(*a, **kw):
        kws.append(kw)
        return real(*a, **kw)
    monkeypatch.setattr(er, "record", spy)
    go(world, models(reply(), reply()))
    assert len(kws) == 2 and all(not kw.get("overwrite_concerns") for kw in kws) and [kw["second"] for kw in kws] == [False, True]
    assert all(kw["kind"] == "argus" and kw["instruction_sha256"] == er.INSTRUCTION_SHA256 for kw in kws)


def test_the_via_must_be_a_known_one(world):
    with pytest.raises(rj.Refused, match="via"):
        go(world, models(reply(), reply()), via="nowhere")


def test_all_stops_after_a_cap_stop_a_failed_call_and_a_refused_reading(jobs):
    make(jobs, extra_items=1)
    s = go(jobs, models(reply(), reply()), item=None, all_items=True, cap_usd=0.0001)
    assert len(s["items"]) == 1 and s["items"][0]["stopped"].startswith("cost cap")
    seen = []

    def stale():
        (jobs / PJOB / "runs" / f"{PJOB}-w1" / "source" / "README.md").write_text("The floor of a total is 7.\n")
        return reply()
    s = go(jobs, models(stale, reply(), seen), item=None, all_items=True)
    assert len(s["items"]) == 1 and "refused" in s["items"][0]["stopped"]


def test_a_refused_reading_is_not_asked_again_after_the_verdict(world):
    calls = []

    def stale():
        calls.append(1)
        (world / PJOB / "runs" / f"{PJOB}-w1" / "source" / "README.md").write_text("The floor of a total is 9.\n")
        return reply()
    go(world, models(stale, reply()))
    assert len(calls) == 1


def test_a_mixed_pair_is_named_as_mixed_everywhere(world):
    from router import approve_cards as ac
    _, info = er.bundle(world, PJOB, 1)
    er.record(PJOB, 1, "ok", info["bundle_sha256"], "opus-1", ["permintaan Atha"], "n", deps=DEPS, jobs_dir=world)
    go(world, models(reply(), reply()))
    _, rec = er.status(world, PJOB, 1)
    assert er.reader_kinds(rec) == {"claude", "argus"} and "satu sesi Claude dan satu model Argus" in er.card_text({"kind": "ok", "rec": rec})
    assert "satu sesi Claude dan satu model Argus" in ac.DOMAIN_LABEL_MIXED


def test_a_concerns_shows_the_other_reading_too(world):
    go(world, models(reply("concerns", ("hanya tulisan penulis",), "first doubt"), reply("ok", ("permintaan Atha",), "second fine")))
    kind, rec = er.status(world, PJOB, 1)
    assert kind == "concerns" and rec["note"] == "first doubt" and rec["note2"] == "second fine" and rec["reader2"]["id"] == er.ARGUS_SECOND


def test_only_the_second_reader_reasons_at_effort_low_and_the_screen_says_so(world, monkeypatch):
    seen, shown = {}, []
    real = pt._prepare

    def spy(cfg, name, cap, mx, effort):
        seen[name] = effort
        out = real(cfg, name, cap, mx, effort)
        seen[name + "_cfg"] = out[0]["roles"][pt.ROLE].get("params", {}).get("extra_body", {}).get("reasoning")
        return out
    monkeypatch.setattr(pt, "_prepare", spy)
    s = go(world, models(reply(), reply()), deps=deps(shown))
    assert seen["hy4flash"] is None and seen["ds1017"] == "low" and seen["ds1017_cfg"] == {"effort": "low"} and seen["hy4flash_cfg"] is None
    assert any("provider default" in t and "low" in t for t in shown) and s["effort"][er.ARGUS_SECOND] == "low"
