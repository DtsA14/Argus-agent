"""SPEC_FOREMAN_READ_ROUTE PR 1: the foreman's route `read`. A proposal to read one repository the reader may read; the page prepares the Project question's own card with the
source; the harness's facts about the session's jobs include the reading. No model, no network: the reading job itself is tested in test_project_research.py."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_chat_actions as t  # noqa: E402
import test_chat_manager as m  # noqa: E402
import test_chat_project_research as tpr_chat  # noqa: E402
import test_manager_job as tmj  # noqa: E402
from router import chat_actions as ca  # noqa: E402
from router import manager_job as mj  # noqa: E402
from router import manager_route as mr  # noqa: E402
from router import project_research as ppr  # noqa: E402
from runner import load_config  # noqa: E402

svc = tpr_chat.svc


@pytest.fixture(autouse=True)
def _svc_dir(tmp_path):
    (tmp_path / "svc").mkdir(exist_ok=True)
Q = tpr_chat.Q
READABLE = ["bulking-app", "pos-kafe"]


def reply(route="read", repo="pos-kafe", text="Fitur apa yang masih kurang agar aplikasi ini layak dipakai sehari-hari?", why="jawabannya ada di berkas"):
    return json.dumps({"say": "Gue baca dulu.", "propose": {"route": route, "repo": repo, "text": text, "why": why}})


def problems(route="read", repo="pos-kafe", text="Fitur apa yang masih kurang agar aplikasi ini layak dipakai sehari-hari?", readable=tuple(READABLE)):
    turn, why = mr.parse_turn(reply(route, repo, text))
    assert turn is not None, why
    return mr.proposal_problems(turn, ["athena"], (), readable)


# ---- the route, its limits, the prompt, the sheet ----------------------------------------------------------------------------

def test_read_is_a_route_and_a_good_proposal_has_no_problem():
    assert "read" in mr.ROUTES and mr.READ_TEXT == (20, 2000)
    assert problems() == []


@pytest.mark.parametrize("kw", [{"repo": "tokoku"}, {"repo": None}, {"repo": "../etc"}, {"text": "pendek"}, {"text": "x" * 2001}, {"text": "Apa arti ini di berkas konfigurasi" + chr(0x2028) + "proyek ini sebenarnya?"}])      # a key-like or invisible text is refused by the parser before this validator
def test_a_bad_read_proposal_has_a_problem(kw):
    assert problems(**kw)


def test_a_read_proposal_with_no_readable_list_has_a_problem():
    assert problems(readable=())


def test_the_limits_are_the_project_questions_own():
    cfg = load_config()
    assert mr.READ_TEXT == (ppr.QUESTION_MIN, int(cfg["project_research"]["question_max"]))


def test_the_system_prompt_lists_the_readable_repositories_and_says_what_read_is():
    p = mr.system_prompt(["athena"], text_only=["argus-agent"], readable=["pos-kafe", "athena"])
    assert "Readable repositories (route read only" in p and "athena, pos-kafe" in p and '"read"' in p and "FILES of ONE repository" in p
    assert "Readable repositories (route read only" not in mr.system_prompt(["athena"])


def test_the_sheet_names_the_route_and_its_pin_is_current():
    s = mr.sheet_text()
    assert mr.sheet_ok() and "rev 3" in s and "**read**" in s and "Readable repositories" in s and "`read`, satu repo, bukan `research`" in s


def test_a_read_route_and_the_research_route_are_not_confused_in_the_instruction():
    assert 'route \\"read\\"' in repr(mr.INSTRUCTION) or 'route "read"' in mr.INSTRUCTION


# ---- the readable list ------------------------------------------------------------------------------------------------------

def test_the_readable_list_is_the_readers_and_the_prd_forms_and_a_config_without_the_section_reads_nothing():
    cfg = load_config()
    names = mj._readable(cfg)
    assert "pos-kafe" in names and "argus-agent" in names and names == sorted(names)
    no = {k: v for k, v in cfg.items() if k != "project_research"}
    assert mj._readable(no) == sorted(cfg["issue_writer"]["repos"]) or mj._readable(no) == []
    assert mj._readable({}) == []


# ---- the foreman's turn ---------------------------------------------------------------------------------------------------

def test_a_turn_keeps_a_read_proposal_for_a_readable_repository(tmp_path):
    j = tmj.session(tmp_path)
    entry, _ = tmj.run_turn(tmp_path, j, "cek repo pos-kafe", lambda msgs: tmj.reply(reply(), 0.0003))
    assert entry["propose"]["route"] == "read" and entry["propose"]["repo"] == "pos-kafe" and entry["calls"] == 1


def test_a_read_of_an_unreadable_repository_is_repaired_once_then_is_no_proposal(tmp_path):
    j = tmj.session(tmp_path)
    calls = []

    def answer(msgs):
        calls.append(msgs)
        return tmj.reply(reply(repo="tokoku"), 0.0003)
    entry, _ = tmj.run_turn(tmp_path, j, "cek repo tokoku", answer)
    assert entry["propose"] is None and entry["say"] == mj.FIXED_SAY and entry["calls"] == 2
    assert "readable repository" in repr(calls[1])                                                  # the second call was told what was wrong


def test_the_turn_sends_the_readable_list_in_the_system_prompt(tmp_path):
    j = tmj.session(tmp_path)
    seen = []

    def answer(msgs):
        seen.append(msgs[0].content)
        return tmj.reply(tmj.say(), 0.0003)
    tmj.run_turn(tmp_path, j, "halo", answer)
    assert "Readable repositories (route read only" in seen[0] and "pos-kafe" in seen[0]


# ---- the card of a read proposal --------------------------------------------------------------------------------------------

def session_with(svc, **kw):
    svc.jobs.mkdir(parents=True, exist_ok=True)
    m.make_session(svc.jobs, conversation=[tpr_chat.t.NOW and {"from": "human", "at": "2026-11-15T21:59:00Z", "text": "cek repo"},
                                            {"from": "manager", "at": "2026-11-15T21:59:30Z", "say": "ok",
                                             "propose": {"route": kw.get("route", "read"), "repo": kw.get("repo", "pos-kafe"), "text": Q, "why": "w"}, "usd": 0.0004, "calls": 1}])


def prep(svc, **kw):
    body = {"action": "project_research_new", "repo": "pos-kafe", "message": Q, "source_job": m.JOB, "source_turn": "1"}
    body.update(kw)
    return svc.prepare(**body)


def test_a_project_question_filled_from_a_proposal_gets_the_typed_card_plus_the_source(svc):
    session_with(svc)
    s, out = prep(svc)
    s2, typed = svc.prepare(action="project_research_new", repo="pos-kafe", message=Q)
    assert s == s2 == 200
    c, c2 = out["card"], typed["card"]
    assert c["source"] == {"from": "manager", "job": m.JOB, "turn": 1, "edited": False} and c["source_note"] == ca.SOURCE_NOTE
    assert {k: v for k, v in c.items() if k not in ("source", "source_note")} == c2 and "source" not in c2
    assert c["repo"] == "pos-kafe" and c["ref"] == "HEAD" and c["counts"]["withheld_name"] == 0 and c["job_cap_usd"] == 0.30
    assert out["token"] != typed["token"]                                                           # the source is in the digest: another card, another token


def test_the_edit_of_the_text_or_the_repository_is_marked(svc):
    session_with(svc)
    assert prep(svc, message=Q + " Dan juga bagian pajak?")[1]["card"]["source"]["edited"] is True
    svc.actions.cfg["issue_writer"]["repos"]["bulking-app"] = {"path": str(svc.repo), "environment": "ledger_py312"}
    assert prep(svc, repo="bulking-app")[1]["card"]["source"]["edited"] is True


def test_a_source_that_is_not_a_foreman_proposal_is_refused_and_the_other_actions_still_refuse_a_source(svc):
    session_with(svc, route="ask")
    assert prep(svc)[0] == 404
    s, out = svc.prepare(action="job_reject", job="j20261115_222000_cd34", sha="", reason="x" * 12, source_job=m.JOB, source_turn="1")
    assert s == 400 and "project question" in json.dumps(out)
    assert prep(svc, source_turn="9")[0] == 404
    assert prep(svc, source_job="j20261115_999999_ffff")[0] == 404


def test_the_why_of_the_model_is_not_in_the_card(svc):
    session_with(svc)
    assert "w" != json.dumps(prep(svc)[1]["card"].get("why")) and "why" not in prep(svc)[1]["card"]


def test_the_confirm_runs_the_reader_job_with_the_source_in_the_audit_and_the_proposal_is_then_used(svc):
    session_with(svc)
    s, out = prep(svc)
    s, d = svc.confirm(out["token"])
    assert s == 200 and d.get("job")
    lines = [json.loads(x) for x in svc.actions.audit_path.read_text().splitlines()]
    c = [x for x in lines if x.get("action") == "project_research_new" and x.get("ok") == "confirm"]
    assert c and c[0]["source_job"] == m.JOB and c[0]["source_turn"] == 1
    used = svc.actions.steps_view.proposal_uses(m.JOB)
    assert used["1"]["action"] == "project_research_new" and used["1"]["job"] == d["job"]


# ---- the answer comes back as a step ----------------------------------------------------------------------------------------

def test_a_finished_reading_is_a_next_step_with_the_fixed_sentence_and_a_hint_and_the_foreman_is_told_its_state_only(svc):
    session_with(svc)
    tpr_chat.make_job(svc.jobs, job_id="j20261115_222030_ab12", repo="pos-kafe")
    svc.actions.audit(action="project_research_new", ok="confirm", job="j20261115_222030_ab12", source="manager", source_job=m.JOB, source_turn=1, edited=False)
    steps = svc.actions.next_steps(m.JOB)
    assert [(n["kind"], n["state"], n["hint"]) for n in steps] == [("project_research", "REPORT_READY", "project")]
    assert steps[0]["text"] == "The reading is done. Open its answer in the Project question view."
    items, why = mr.parse_steps(json.dumps([{k: steps[0][k] for k in sorted(mr.STEP_KEYS)}]))
    assert why is None and "Total dijumlahkan" not in mr.steps_context(items) and "pos-kafe" not in mr.steps_context(items)        # facts only: no answer, no repository name


def test_a_reading_that_failed_or_is_going_has_the_generic_sentences():
    assert mr.step_hint("project_research", "READING") == ("wait", "This project_research job is still going: READING.")
    assert mr.step_hint("project_research", "FAILED")[0] == "none"
    assert mr.step_hint("research", "REPORT_READY")[0] == "research"


def test_a_secret_pattern_in_a_read_text_is_a_problem_even_if_the_parser_let_it_through(monkeypatch):
    import re
    from codetask import snapshot_plan as sp
    monkeypatch.setattr(sp, "CONTENT_PATTERNS", [re.compile(rb"SECRETWORD")])
    turn = {"say": "x", "propose": {"route": "read", "repo": "pos-kafe", "text": "Apa arti SECRETWORD di berkas konfigurasi proyek ini?", "why": "w"}}
    assert any("secret" in w for w in mr.proposal_problems(turn, [], (), ["pos-kafe"]))
    turn["propose"]["text"] = "Apa arti kata sandi di berkas konfigurasi proyek ini?"
    assert mr.proposal_problems(turn, [], (), ["pos-kafe"]) == []


def test_the_next_steps_box_has_no_second_way_to_the_answer_now_that_the_step_draws_it():
    """2026-12-09: the answer of a finished reading is drawn under its step (preadInline); the next-steps box keeps its label for the reading and no longer carries an 'Open the answer' button."""
    js = (Path(__file__).resolve().parent.parent / "router" / "chat_static" / "app.js").read_text()
    box = js.split("function nextStepsBox")[1].split("function continueCard")[0]
    assert 'n.hint === "project"' not in box and 'n.kind === "project_research" ? "Project question"' in box and "innerHTML" not in box
    assert 'setMode("project"); showPread(st.job);' in js.split("function preadInline")[1].split("function topicStepsBox")[0]          # the full screen is still one button away


def test_the_instruction_asks_a_question_that_lets_the_reader_say_what_a_project_needs_and_marks_it_as_a_suggestion():          # SPEC_READER_DEFAULT_FLASH 2.4
    i = mr.INSTRUCTION
    assert "which needs a real user of that kind of product has (name the kind)" in i and "which they do not (name the search that found nothing)" in i
    assert "ordered by what blocks daily use" in i and "mark each need as the reader's suggestion, not something the files state" in i
