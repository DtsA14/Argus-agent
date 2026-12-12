"""A project reading the foreman proposed is a step of the topic, drawn under the conversation where the person reads (SPEC_FOREMAN_READ_ROUTE, after a live trial: the reading finished
and only the box at the top of the page said so). No model, no network."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_chat_manager as m  # noqa: E402
import test_chat_project_research as tpr_chat  # noqa: E402
from router import chat_steps as cs  # noqa: E402

svc = tpr_chat.svc
RJOB = "j20261206_222030_ab12"
JS = (Path(__file__).resolve().parent.parent / "router" / "chat_static" / "app.js").read_text()


@pytest.fixture(autouse=True)
def _svc_dir(tmp_path):
    (tmp_path / "svc").mkdir(exist_ok=True)


def link(svc, job=RJOB, source=m.JOB, action="project_research_new"):
    svc.actions.audit(action=action, ok="confirm", job=job, source="manager", source_job=source, source_turn=1, edited=False)


def steps(svc):
    svc.jobs.mkdir(parents=True, exist_ok=True)
    return svc.request("GET", f"/api/manager/{m.JOB}")[1]["topic_steps"]


def start(svc):
    svc.jobs.mkdir(parents=True, exist_ok=True)
    m.make_session(svc.jobs, conversation=[{"from": "human", "text": "x"}])


def test_the_sentences_are_the_fixed_ones():
    assert cs.READING_SENTENCE["REPORT_READY"] == "The reading is done. Its answer is ready to open."
    assert cs.READING_SENTENCE["READING"].startswith("The project reader is reading a frozen, read-only copy")
    assert set(cs.READING_SENTENCE) == {"NEW", "READING", "REPORT_READY", "FAILED", "BLOCKED", "ABANDONED"}


def test_a_finished_reading_is_a_step_with_the_open_mark_and_never_the_answer(svc):
    start(svc)
    tpr_chat.make_job(svc.jobs, job_id=RJOB, repo="pos-kafe")
    link(svc)
    [st] = steps(svc)
    assert st["kind"] == "project_research" and st["state"] == "REPORT_READY" and st["open"] == "project" and st["act"] is None
    assert st["text"] == cs.READING_SENTENCE["REPORT_READY"] and st["repo"] == "pos-kafe" and st["title"] == tpr_chat.Q
    assert "Total dijumlahkan" not in json.dumps(st) and "return sum(" not in json.dumps(st)


@pytest.mark.parametrize("state", ["READING", "FAILED", "BLOCKED", "ABANDONED"])
def test_a_reading_in_another_state_has_its_fixed_sentence_and_no_open_mark(svc, state):
    start(svc)
    tpr_chat.make_job(svc.jobs, job_id=RJOB, state=state, report=False)
    link(svc)
    [st] = steps(svc)
    assert st["state"] == state and st["open"] is None and st["text"] == cs.READING_SENTENCE[state] and st["act"] is None


def test_a_reading_not_yet_on_disk_is_starting_and_a_job_of_another_kind_is_no_reading(svc):
    start(svc)
    link(svc)
    assert [(s["state"], s["text"], s["act"]) for s in steps(svc)] == [("STARTING", cs.READING_SENTENCE["NEW"], None)]
    tpr_chat.make_job(svc.jobs, job_id=RJOB, kind="research", report=False)
    assert steps(svc) == []


def test_a_question_typed_by_the_person_is_not_a_step_of_the_topic(svc):
    start(svc)
    tpr_chat.make_job(svc.jobs, job_id=RJOB)
    svc.actions.audit(action="project_research_new", ok="confirm", job=RJOB)                  # no source: the person's own form
    svc.actions.audit(action="project_research_new", ok="confirm", job=RJOB, source="manager", source_job="j20261206_999999_ffff", source_turn=1, edited=False)   # another session's
    assert steps(svc) == []


def test_the_label_is_text_cut_and_scrubbed(svc):
    start(svc)
    tpr_chat.make_job(svc.jobs, job_id=RJOB)
    p = svc.jobs / RJOB / "job.json"
    d = json.loads(p.read_text())
    d["inputs"]["question"] = "<b>x</b> " + "y" * 400
    d["inputs"]["repo_name"] = "r" * 300
    p.write_text(json.dumps(d))
    link(svc)
    [st] = steps(svc)
    assert len(st["title"]) <= 120 and len(st["repo"]) <= 80 and st["title"].startswith("<b>x</b>")        # the page puts it in as text


def test_the_reading_does_not_count_as_a_step_that_waits_for_the_person(svc):
    start(svc)
    tpr_chat.make_job(svc.jobs, job_id=RJOB)
    link(svc)
    assert not any(s.get("act") for s in steps(svc))


def test_the_page_draws_the_answer_of_a_finished_reading_under_its_step_with_the_model_label_and_folds():
    """2026-12-09 (Atha: 'jawaban langsung di chat'): the step draws the answer itself; the project view is one small button ('Buka layar penuh')."""
    box = JS.split("function topicStepsBox")[1].split("function stepsAfterRender")[0]
    assert 'st.kind === "project_research" ? "Project question"' in box and 'if (st.kind === "project_research" && st.title)' in box
    assert 'if (st.open === "project") { preadInline(row, st); }' in box and '"Open the answer"' not in JS and "innerHTML" not in box
    inline = JS.split("function preadInline")[1].split("function topicStepsBox")[0]
    assert "jawaban pembaca (tulisan model; bukan bukti)" in inline and "Bukti: " in inline and "diperiksa mesin" in inline and "Yang belum terjawab oleh kode" in inline
    assert 'setMode("project"); showPread(st.job);' in inline and "innerHTML" not in inline and "d.banner" in inline         # text nodes only, the harness's banner kept
    assert "rp.withheld" in inline and "rp.salvaged" in inline and "inlineReads[st.job]" in inline and "formatText(box, rp.answer" in inline and "ringkasan pembaca (tulisan model; kutipan diperiksa mesin)" in inline and "rp.summary_missing" in inline and "Jawaban lengkap pembaca" in inline and "formatText(box, rp.summary" in inline
    after = JS.split("function stepsAfterRender")[1].split("function nextStepsBox")[0]
    assert 'st.open === "project"' in after and "Pembacaan selesai: jawabannya ada di bawah pertanyaannya." in after
    nxt = JS.split("function nextStepsBox")[1].split("function ")[0]
    assert 'n.hint === "project"' not in nxt
