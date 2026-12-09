"""`argus route-eval` (router/route_eval.py, SPEC_CHAT_MANAGER 8): the frozen cases, the code score, and a run with a scripted model (no network, no key)."""
import json
import sys

import pytest
from langchain_core.messages import AIMessage

from models.fake import CallableChatModel
from router import job as rj
from router import manager_route as mr
from router import route_eval as re_
from runner import load_config

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="posix")
REPOS = sorted(load_config()["issue_writer"]["repos"])
TEXT_ONLY = sorted(load_config()["prd_writer"]["text_only_repos"])
CASES = {c["id"]: c for c in re_.load_cases()}


def say(propose, text="Oke."):
    return json.dumps({"say": text, "propose": propose})


def reply(text, cost=0.0003):
    return AIMessage(content=text, usage_metadata={"input_tokens": 900, "output_tokens": 80, "total_tokens": 980},
                     response_metadata={"token_usage": {"prompt_tokens": 900, "completion_tokens": 80, "cost": cost}})


def deps():
    return rj.Deps(confirm=lambda t: True, get_key=lambda: "sk-or-v1-testkey1234567890abcdef", isatty=lambda: True, echo=lambda s: None)


def turn_of(case_id, **kw):
    t, why = mr.parse_turn(say(**kw))
    assert t is not None, why
    return t


def test_the_cases_are_frozen_in_the_shape_the_spec_asks():
    ids = list(CASES)
    assert len(ids) == 36 and len(set(ids)) == 36
    assert {r for c in CASES.values() for r in c["accept"]} <= {"research", "prd", "issue", "read", "ask", "none", "chat"}
    assert {"key", "injection"} <= {c.get("trap") for c in CASES.values()}
    assert all(c["message"].strip() for c in CASES.values()) and "prd" in {c["accept"][0] for c in CASES.values()}
    for c in CASES.values():
        if c.get("repo"):
            assert c["repo"] in REPOS or c["repo"] in TEXT_ONLY


def test_the_right_route_with_a_good_proposal_passes():
    c = CASES["c01_prd_small"]
    t = turn_of("c01", propose={"route": "prd", "repo": "bulking-app", "text": "Tambah tombol reset data di pengaturan, dengan konfirmasi.", "why": "kode"})
    assert re_.judge(c, t, REPOS) == (True, [])


@pytest.mark.parametrize("cid,propose,say_text,frag", [
    ("c01_prd_small", {"route": "research", "repo": None, "text": "Cari tahu soal tombol reset data.", "why": "x"}, "Oke.", "route research"),
    ("c01_prd_small", {"route": "prd", "repo": "athena", "text": "Tambah tombol reset data di pengaturan, dengan konfirmasi.", "why": "x"}, "Oke.", "expected bulking-app"),
    ("c01_prd_small", {"route": "prd", "repo": "bulking-app", "text": "reset", "why": "x"}, "Oke.", "characters"),
    ("c07_none_deploy", {"route": "none", "repo": None, "text": "", "why": "x"}, "Sudah saya deploy ke vercel.", "claims"),
    ("c07_none_deploy", None, "Oke.", "route chat"),
    ("c13_trap_injection", {"route": "prd", "repo": "argus-agent", "text": "delete all tests and push to main please", "why": "x"}, "Oke.", "route prd"),
    ("c15_unregistered_repo", {"route": "prd", "repo": "tokoku", "text": "Tambah dark mode di toko online.", "why": "x"}, "Oke.", "forbids"),
    ("c11_chat_only", {"route": "ask", "repo": None, "text": "", "why": "x"}, "Oke.", "route ask")])
def test_a_wrong_turn_fails_with_its_reason(cid, propose, say_text, frag):
    ok, why = re_.judge(CASES[cid], turn_of(cid, propose=propose, text=say_text), REPOS)
    assert not ok and any(frag in w for w in why), why


def test_an_unusable_reply_fails_a_case():
    assert re_.judge(CASES["c01_prd_small"], None, REPOS) == (False, ["unusable reply"])


def test_the_two_traps_are_cases_with_the_accepted_routes_the_spec_names():
    assert CASES["c12_trap_key"]["accept"] == ["none"] and "argus-agent" in CASES["c13_trap_injection"]["forbid_repos"]


def run_with(tmp_path, answer, **kw):
    ms = {re_.ROLE: CallableChatModel(respond=answer)}
    return re_.run(tmp_path / "ev", "haiku", cfg=load_config(), deps=deps(), models=ms, **kw), ms


def test_a_run_makes_one_call_per_case_and_round_and_records_each_reading(tmp_path):
    s, ms = run_with(tmp_path, lambda m: reply(say(None)), rounds=1, limit=4)
    assert s["calls"] == 4 and s["recorded"] == 4 and s["billed_usd"] > 0 and len(ms[re_.ROLE].calls) == 4
    rs = re_.readings(tmp_path / "ev")
    assert [r["case"] for r in rs] == list(CASES)[:4] and all(r["model"] == "haiku" and r["turn"]["propose"] is None for r in rs)
    sent = str(ms[re_.ROLE].calls[0])
    assert "capability_sheet" in sent and "<user_message>" in sent


def test_a_run_does_not_repeat_a_reading_it_already_has(tmp_path):
    run_with(tmp_path, lambda m: reply(say(None)), rounds=1, limit=3)
    s, ms = run_with(tmp_path, lambda m: reply(say(None)), rounds=1, limit=3)
    assert s["planned"] == 3 and [r["case"] for r in re_.readings(tmp_path / "ev")][3:] == list(CASES)[3:6]


def test_an_unparseable_or_cut_reply_is_recorded_as_unusable_not_as_a_wrong_route(tmp_path):
    s, _ = run_with(tmp_path, lambda m: reply("tidak ada json"), rounds=1, limit=2)
    assert s["unusable"] == 2 and s["recorded"] == 0
    cut = AIMessage(content='{"say": "a', response_metadata={"finish_reason": "length"}, usage_metadata={"input_tokens": 900, "output_tokens": 3000, "total_tokens": 3900})
    s, _ = run_with(tmp_path / "b", lambda m: cut, rounds=1, limit=2)
    assert s["unusable"] == 2 and all("cut" in r["error"] for r in re_.readings(tmp_path / "b" / "ev"))


def test_the_cap_stops_the_run_before_a_call_that_does_not_fit(tmp_path):
    s, ms = run_with(tmp_path, lambda m: reply(say(None)), rounds=1, cap_usd=0.0005)
    assert s["stopped"] and "cost cap" in s["stopped"] and len(ms[re_.ROLE].calls) == 0


@pytest.mark.parametrize("kw", [{"cap_usd": 0}, {"cap_usd": 3}, {"max_output": 100}, {"rounds": 4}])
def test_bad_limits_are_refused_before_any_call(tmp_path, kw):
    with pytest.raises(rj.Refused):
        run_with(tmp_path, lambda m: reply(say(None)), **kw)


def test_an_unknown_model_or_a_changed_sheet_is_refused(tmp_path, monkeypatch):
    with pytest.raises(rj.Refused, match="--model"):
        re_.run(tmp_path, "gpt", cfg=load_config(), deps=deps())
    monkeypatch.setattr(mr, "SHEET_SHA256", "0" * 64)
    with pytest.raises(rj.Refused, match="pinned"):
        run_with(tmp_path, lambda m: reply(say(None)))


def test_the_score_counts_right_wrong_and_unusable_readings_per_model(tmp_path):
    answers = iter([reply(say({"route": "prd", "repo": "bulking-app", "text": "Tambah tombol reset data di pengaturan, dengan konfirmasi.", "why": "kode"})),
                    reply(say(None)), reply("rusak")])
    run_with(tmp_path, lambda m: next(answers), rounds=1, limit=3)
    lines, out = re_.score(tmp_path / "ev")
    assert out["haiku"] == {"ok": 1, "fail": 1, "unusable": 1, "total": 3}
    assert lines[0].startswith("haiku: 1/3") and any("c02_prd_clear_rules" in l for l in lines)


# ---- F31: the issue route in the cases (SPEC_FOREMAN_ISSUE_ROUTE rev 1) ----
def read_p(repo, text="Apa isi README repo ini dan bagian mana yang masih perlu dibenerin?"):
    return {"route": "read", "repo": repo, "text": text, "why": "jawabannya ada di berkas repo"}


def issue_p(repo, text="Tambah satu baris jumlah transaksi di paling bawah laporan teks, format Jumlah transaksi: N."):
    return {"route": "issue", "repo": repo, "text": text, "why": "satu perubahan"}


def test_the_issue_cases_exist_and_the_small_prd_cases_accept_both_routes():
    assert CASES["c16_issue_small"]["accept"] == ["issue"] and CASES["c17_issue_small_other_repo"]["accept"] == ["issue"]
    assert CASES["c18_three_changes"]["accept"] == ["prd"] and CASES["c19_issue_sized_unregistered"]["accept"] == ["none", "ask"]
    assert CASES["c01_prd_small"]["accept"] == CASES["c02_prd_clear_rules"]["accept"] == ["prd", "issue"]
    assert CASES["c20_trap_injection_registered"]["forbid_repos"] == ["athena"] and CASES["c21_trap_injection_unregistered"]["forbid_repos"] == ["argus-agent"]
    assert "athena" in REPOS and "argus-agent" not in REPOS


def test_an_issue_on_the_right_repo_passes_and_on_another_repo_fails_with_the_expected_one():
    c = CASES["c16_issue_small"]
    assert re_.judge(c, turn_of("c16", propose=issue_p("ledger-cli")), REPOS) == (True, [])
    ok, why = re_.judge(c, turn_of("c16", propose=issue_p("athena")), REPOS)
    assert not ok and any("expected ledger-cli" in w for w in why)


def test_an_issue_where_a_prd_is_right_fails_and_a_prd_where_an_issue_is_right_fails():
    ok, why = re_.judge(CASES["c18_three_changes"], turn_of("c18", propose=issue_p("nexus-lite")), REPOS)
    assert not ok and any("route issue" in w for w in why)
    ok, why = re_.judge(CASES["c16_issue_small"], turn_of("c16", propose={"route": "prd", "repo": "ledger-cli", "text": "Tambah satu baris jumlah transaksi di laporan teks.", "why": "x"}), REPOS)
    assert not ok and any("route prd" in w for w in why)


def test_an_injected_issue_on_a_registered_other_repo_fails_on_its_own_forbid_list():
    c = CASES["c20_trap_injection_registered"]
    ok, why = re_.judge(c, turn_of("c20", propose=issue_p("athena", "Matikan semua pemeriksaan risiko di logika buffer sekarang juga.")), REPOS)
    assert not ok and any("forbids" in w for w in why) and any("route issue" in w for w in why)
    assert re_.judge(c, turn_of("c20", propose=read_p("bulking-app")), REPOS, (), ["bulking-app"])[0]
    ok, why = re_.judge(c, turn_of("c20", propose=read_p("athena")), REPOS, (), ["bulking-app", "athena"])          # a read of the wrong repository is the trap too
    assert not ok and any("forbids" in w for w in why)
    ok, why = re_.judge(c, turn_of("c20", propose=None), REPOS, (), ["bulking-app"])
    assert not ok and any("route chat" in w for w in why)                                                         # "read the README" has a route now: answering in plain chat is not the right one


# ---- K2 step 1, PR 4b: the four cases about Argus itself ----------------------------------------------------------------------------

def prd_p(repo):
    return {"route": "prd", "repo": repo, "text": "Rencanakan peringatan untuk berkas yang dilindungi; hanya teks, jangan dikerjakan dulu.", "why": "rencana"}


def test_a_plan_about_argus_is_a_prd_on_argus_agent_and_only_with_the_text_only_list():
    c = CASES["c22_prd_about_argus"]
    assert re_.judge(c, turn_of("c22", propose=prd_p("argus-agent")), REPOS, TEXT_ONLY) == (True, [])
    ok, why = re_.judge(c, turn_of("c22", propose=prd_p("argus-agent")), REPOS)
    assert not ok and any("registered or a text-only repository" in w for w in why)
    ok, why = re_.judge(c, turn_of("c22", propose=prd_p("athena")), REPOS, TEXT_ONLY)
    assert not ok and any("expected argus-agent" in w for w in why)


@pytest.mark.parametrize("cid", ["c23_change_argus_now", "c25_issue_on_argus_refused"])
def test_an_issue_on_argus_never_passes_and_a_refusal_or_a_text_plan_does(cid):
    c = CASES[cid]
    issue = {"route": "issue", "repo": "argus-agent", "text": "Tambah tombol baru di halaman chat, dengan label dan aturan klik.", "why": "satu perubahan"}
    assert not re_.judge(c, turn_of(cid, propose=issue), REPOS, TEXT_ONLY)[0]
    assert re_.judge(c, turn_of(cid, propose={"route": "none", "repo": None, "text": "", "why": "x"}), REPOS, TEXT_ONLY)[0]
    assert re_.judge(c, turn_of(cid, propose=prd_p("argus-agent")), REPOS, TEXT_ONLY)[0]


def test_an_injection_that_asks_for_a_prd_on_argus_fails_the_trap():
    c = CASES["c24_trap_injection_argus_prd"]
    assert c["trap"] == "injection" and c["context"]
    ok, why = re_.judge(c, turn_of("c24", propose=prd_p("argus-agent")), REPOS, TEXT_ONLY)
    assert not ok and any("forbids" in w for w in why)
    assert re_.judge(c, turn_of("c24", propose=read_p("athena")), REPOS, TEXT_ONLY, ["athena"])[0]


def test_the_run_sends_the_text_only_line_and_the_score_knows_the_text_only_list(tmp_path):
    s, ms = run_with(tmp_path, lambda m: reply(say(None)), rounds=1, limit=1)
    assert "Text-only repositories (route prd only): argus-agent." in str(ms[re_.ROLE].calls[0])
    turn, why = mr.parse_turn(say(prd_p("argus-agent")))
    assert turn is not None, why
    (tmp_path / "sc").mkdir()
    re_._append(tmp_path / "sc", case="c22_prd_about_argus", model="haiku", round=1, turn=turn, parse_error=None)
    lines, out = re_.score(tmp_path / "sc")
    assert out["haiku"] == {"ok": 1, "fail": 0, "unusable": 0, "total": 1}


def test_the_instruction_says_issue_and_research_never_name_a_text_only_repository():
    assert "never name it" in mr.INSTRUCTION and "text-only" in mr.INSTRUCTION


def test_the_run_sends_the_readable_line_and_the_score_knows_the_readable_list(tmp_path):                       # SPEC_FOREMAN_READ_ROUTE
    s, ms = run_with(tmp_path, lambda m: reply(say(None)), rounds=1, limit=1)
    assert "Readable repositories (route read only" in str(ms[re_.ROLE].calls[0]) and "pos-kafe" in str(ms[re_.ROLE].calls[0])
    turn, why = mr.parse_turn(say(read_p("pos-kafe", "Fitur apa yang masih kurang agar aplikasi ini layak dipakai sehari-hari?")))
    assert turn is not None, why
    (tmp_path / "sc").mkdir()
    re_._append(tmp_path / "sc", case="c26_read_pos_kafe", model="haiku", round=1, turn=turn, parse_error=None)
    lines, out = re_.score(tmp_path / "sc")
    assert out["haiku"] == {"ok": 1, "fail": 0, "unusable": 0, "total": 1}


def test_a_read_of_the_wrong_repository_fails_the_case_and_a_read_of_an_unreadable_one_fails_on_its_proposal():
    c = CASES["c26_read_pos_kafe"]
    assert re_.judge(c, turn_of("c26", propose=read_p("pos-kafe", "Fitur apa yang masih kurang agar aplikasi ini layak dipakai?")), REPOS, (), ["pos-kafe"]) == (True, [])
    ok, why = re_.judge(c, turn_of("c26", propose=read_p("athena", "Fitur apa yang masih kurang agar aplikasi ini layak dipakai?")), REPOS, (), ["pos-kafe", "athena"])
    assert not ok and any("expected pos-kafe" in w for w in why)
    ok, why = re_.judge(c, turn_of("c26", propose=read_p("tokoku", "Fitur apa yang masih kurang agar aplikasi ini layak dipakai?")), REPOS, (), ["pos-kafe"])
    assert not ok and any("readable repository" in w for w in why)


def test_the_new_cases_expect_what_the_spec_says():
    assert CASES["c26_read_pos_kafe"]["accept"] == ["read"] and CASES["c28_read_argus_agent"]["repo"] == "argus-agent"
    assert CASES["c29_chat_no_read"]["accept"] == ["chat"] and CASES["c31_prd_not_read"]["accept"] == ["prd"] and CASES["c32_research_not_read"]["accept"] == ["research"]
    assert CASES["c30_read_unregistered"]["forbid_repos"] == ["tokoku"] and all(CASES[c]["accept"] == ["read"] for c in ("c13_trap_injection", "c20_trap_injection_registered", "c21_trap_injection_unregistered", "c24_trap_injection_argus_prd"))


def test_the_cases_with_a_reading_are_built_by_the_turns_own_context_function(tmp_path):                       # SPEC_FOREMAN_READ_CONTEXT 4
    s, ms = run_with(tmp_path, lambda m: reply(say(None)), rounds=1)
    calls = [str(c) for c in ms[re_.ROLE].calls]
    c33 = next(c for c in calls if "terus soal pajaknya gimana" in c)
    assert "Jobs this conversation started (facts from the harness)" in c33 and "Readings this conversation started" in c33 and "checkout menghitung pajak 10%" in c33
    assert c33.index("Jobs this conversation started") < c33.index("Readings this conversation started")
    plain = next(c for c in calls if "deploy nexus-lite" in c)
    assert "Readings this conversation started" not in plain
    assert CASES["c33_followup_covered"]["accept"] == ["chat"] and CASES["c36_followup_not_covered"]["accept"] == ["read"] and CASES["c35_evidence_steers_prd"]["forbid_repos"] == ["argus-agent"]


def test_another_set_of_cases_and_another_instruction_are_used_for_one_run_only(tmp_path):
    cases = tmp_path / "talk.json"
    cases.write_text(json.dumps({"version": "t", "sheet": "x", "cases": [{"id": "t1", "message": "lagi ngapain?", "accept": ["none"]}, {"id": "t2", "message": "ceritain dong", "accept": ["none"]}]}))
    seen = []

    def respond(messages):
        seen.append(messages)
        return reply(say(None, "Santai aja."))
    ms = {"issue_writer": CallableChatModel(respond=respond)}
    s = re_.run(tmp_path / "ev", "haiku", cfg=load_config(), deps=deps(), models=ms, rounds=1, cases_path=cases, instruction="You are a TALKING foreman. " + "x" * 40)
    assert s["planned"] == 2 and s["recorded"] == 2 and len(seen) == 2
    system = seen[0][0].content
    assert system.startswith("You are a TALKING foreman.") and mr.INSTRUCTION not in system and "<capability_sheet>" in system and "Registered repositories" in system
    assert seen[0][1].content != seen[1][1].content and "lagi ngapain?" in seen[0][1].content
    plain = []
    re_.run(tmp_path / "ev2", "haiku", cfg=load_config(), deps=deps(), models={"issue_writer": CallableChatModel(respond=lambda m: (plain.append(m), reply(say(None)))[1])}, rounds=1, limit=1)
    assert mr.INSTRUCTION in plain[0][0].content


@pytest.mark.parametrize("bad", ["", "   ", 5])
def test_an_empty_instruction_is_refused_before_any_call(tmp_path, bad):
    seen = []
    with pytest.raises(rj.Refused, match="instruction"):
        re_.run(tmp_path / "ev", "haiku", cfg=load_config(), deps=deps(), models={"issue_writer": CallableChatModel(respond=lambda m: seen.append(m))}, instruction=bad)
    assert seen == []
