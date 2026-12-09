"""SPEC_PROJECT_RESEARCH_PR3 Rev 1, the chat side (PR 4a): the action `project_research_new` (card, confirm, the CLI it starts), the daily cap's five places, the
audit line, and the report reader. A real server on a free port; the CLI is a recorder; the project is a real git repository."""
import copy
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_chat_actions as t  # noqa: E402
import test_project_research as tpr  # noqa: E402
from router import chat_actions as ca  # noqa: E402
from runner import load_config  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
Q = "Bagaimana total harga dihitung di toko ini?"
PID = "j20261115_222000_cd34"


def config(repo, **over):
    c = copy.deepcopy(load_config(ROOT / "config.yaml"))
    c["chat"] = {"daily_cap_usd": over.pop("daily", 2.0)}
    c["project_research"]["repos"] = {"demo": {"path": str(repo)}}
    c["issue_writer"]["repos"] = {"pos-kafe": {"path": str(repo), "environment": "ledger_py312"}}          # the repositories of the PRD form: the reader may read them too
    c["project_research"].update(over)
    return c


@pytest.fixture
def svc(tmp_path):
    repo = tpr.make_repo(tmp_path)
    s = t.Service(tmp_path / "svc", cfg=config(repo))
    s.repo = repo
    yield s
    s.stop()


@pytest.fixture(autouse=True)
def _svc_dir(tmp_path):
    (tmp_path / "svc").mkdir(exist_ok=True)


def prep(svc, **kw):
    body = {"action": "project_research_new", "repo": "demo", "message": Q}
    body.update(kw)
    return svc.prepare(**body)


def d_card_rules(svc):
    from codetask import snapshot_plan as sp
    return sp.RULES_SHA


def make_job(jobs, job_id=PID, state="REPORT_READY", via="ui", max_usd=0.30, report=True, kind="project_research", repo="demo", findings=None, salvaged=None):
    d = jobs / job_id
    d.mkdir(parents=True)
    data = {"job": job_id, "kind": kind, "state": state, "max_usd": max_usd, "created_at": t.iso(t.NOW - 100),
            "inputs": {"repo_name": repo, "ref": "HEAD", "commit": "a" * 40, "question": Q},
            "snapshot": {"counts": {"kept": 2, "withheld_name": 1, "withheld_content": 0, "binary": 0, "large": 0}}, "stages": {},
            "log": [{"at": t.iso(t.NOW - 100), "what": "created", **({"via": via} if via else {})}]}
    (d / "job.json").write_text(json.dumps(data))
    if report:
        (d / "report.json").write_text(json.dumps({"answer": "Total dijumlahkan.", "findings": findings if findings is not None else [
            {"file": "src/shop.py", "start_line": 3, "end_line": 3, "quote": "return sum(i.price for i in items)", "note": "the total"}],
            "unknown": ["pajak tidak dibaca"], "dropped": 0, "narrowed": 1, "files_read": 1, **({"salvaged": salvaged} if salvaged else {})}))
    return d


# ---- the card ------------------------------------------------------------------------------------------------------------

def test_prepare_shows_the_project_the_commit_the_copy_the_model_the_cap_and_the_provider_and_starts_nothing(svc):
    s, d = prep(svc)
    assert s == 200 and svc.actions.spawner.calls == []
    c = d["card"]
    sha = tpr.sha_of(svc.repo)
    assert c["title"] == "Ask about a project" and c["repo"] == "demo" and c["commit"] == sha and c["sha12"] == sha[:12] and c["message"] == Q
    assert c["counts"]["kept"] == 2 and c["model"] == "openrouter:deepseek/deepseek-v4.1-flash-1017" and c["job_cap_usd"] == 0.30 and d["exposure_usd"] == 0.30
    assert "OpenRouter -> Morph/fp8, Deepinfra/fp8" in c["data_sent"] and "Anthropic" not in c["data_sent"] and "nothing else leaves the machine" in c["data_sent"]
    assert c["snapshot_sha256"] and c["rules_sha"]


def test_confirm_starts_the_cli_with_the_commit_of_the_card_and_the_question_in_a_file(svc):
    token = prep(svc)[1]["token"]
    s, d = svc.confirm(token)
    assert s == 200 and d["started"] is True and ca.UI_ID.fullmatch(d["job"])
    (call,) = svc.actions.spawner.calls
    a = call["argv"]
    assert call["action"] == "pread" and call["job"] == d["job"] and Path(call["message"]).read_text() == Q
    i = a.index("pread")
    assert a[i + 1] == "new" and a[a.index("--repo") + 1] == "demo" and a[a.index("--commit") + 1] == tpr.sha_of(svc.repo)
    assert a[a.index("--question-file") + 1] == str(call["message"]) and a[a.index("--job-id") + 1] == d["job"]
    assert a[a.index("--via") + 1] == "ui" and "--yes" in a and a[a.index("--key" + "-file") + 1] == t.WKEY
    assert "--max-usd" not in a and str(svc.repo) not in " ".join(a) and a[a.index("--rules-sha") + 1] == d_card_rules(svc)
    assert Q not in a


def test_the_audit_names_the_project_and_the_commit_and_never_the_question(svc):
    svc.confirm(prep(svc)[1]["token"])
    assert Q not in svc.actions.audit_path.read_text()
    rec = svc.audit()
    assert [r.get("ok") or r.get("attempt") for r in rec] == ["prepare", "confirm", "confirm"]
    last = rec[-2]
    assert last["action"] == "project_research_new" and last["repo"] == "demo" and last["commit"] == tpr.sha_of(svc.repo)[:12] and last["usd"] == 0.30


def test_a_project_that_moved_between_the_card_and_the_confirm_is_refused(svc):
    token = prep(svc)[1]["token"]
    (svc.repo / "src" / "shop.py").write_text("def total(items):\n    return 0\n")
    tpr.td.git(svc.repo, "commit", "-qam", "moved")
    s, d = svc.confirm(token)
    assert s == 409 and svc.actions.spawner.calls == []


def test_a_copy_that_changed_with_the_same_commit_rules_is_refused_by_the_digest(svc, monkeypatch):
    token = prep(svc)[1]["token"]
    from codetask import snapshot_plan as sp
    monkeypatch.setattr(sp, "RULES_SHA", "0" * 64)
    sp._cache.clear()
    s, d = svc.confirm(token)
    assert s == 409 and svc.actions.spawner.calls == []


@pytest.mark.parametrize("extra", [{"job": PID}, {"reason": "x"}, {"sha": "a" * 12}, {"title": "t"}])
def test_the_form_takes_the_project_and_the_question_and_nothing_else(svc, extra):
    s, d = prep(svc, **extra)
    assert s == 400 and "token" not in (d or {})


def test_an_unregistered_project_and_bad_questions_are_refused_at_prepare(svc):
    assert prep(svc, repo="not-registered")[0] == 400
    for q in ("terlalu pendek", "x" * 2001, "   ", "Apa isi sk-" + "a" * 30 + " di toko ini?", "pertanyaan dengan​karakter nol lebar tentang toko ini"):
        s, d = prep(svc, message=q)
        assert s == 400 and "token" not in (d or {}), q
    assert svc.actions.spawner.calls == []


def test_a_model_that_needs_another_key_is_refused_before_a_token(tmp_path):
    repo = tpr.make_repo(tmp_path)
    c = config(repo)
    c["roles"]["project_reader"]["model"] = "deepseek:deepseek-flash"
    (tmp_path / "svc").mkdir(exist_ok=True)
    s = t.Service(tmp_path / "svc", cfg=c)
    try:
        st, d = s.prepare(action="project_research_new", repo="demo", message=Q)
        assert st == 409 and "token" not in d
    finally:
        s.stop()


def test_without_any_key_there_is_no_card_and_the_code_key_alone_is_enough(tmp_path):
    repo = tpr.make_repo(tmp_path)
    (tmp_path / "svc").mkdir(exist_ok=True)
    s = t.Service(tmp_path / "svc", cfg=config(repo), environ={})
    try:
        assert s.prepare(action="project_research_new", repo="demo", message=Q)[0] == 409
    finally:
        s.stop()
    (tmp_path / "svc2").mkdir(exist_ok=True)
    s = t.Service(tmp_path / "svc2", cfg=config(repo), environ={ca.KEY_ENV: t.KEY})
    try:
        assert s.prepare(action="project_research_new", repo="demo", message=Q)[0] == 200
    finally:
        s.stop()


def test_a_symlink_in_the_project_is_refused_with_a_reason_and_no_token(tmp_path):
    import os
    repo = tpr.make_repo(tmp_path)
    os.symlink("README.md", repo / "link")
    tpr.td.git(repo, "add", "-A")
    tpr.td.git(repo, "commit", "-qm", "link")
    (tmp_path / "svc").mkdir(exist_ok=True)
    s = t.Service(tmp_path / "svc", cfg=config(repo))
    try:
        st, d = s.prepare(action="project_research_new", repo="demo", message=Q)
        assert st == 409 and "token" not in d and "not regular files" in json.dumps(d)
    finally:
        s.stop()


# ---- the daily cap: the five places ----------------------------------------------------------------------------------------

def test_a_confirmed_question_counts_its_cap_at_once_and_a_second_does_not_fit(tmp_path):
    repo = tpr.make_repo(tmp_path)
    (tmp_path / "svc").mkdir(exist_ok=True)
    s = t.Service(tmp_path / "svc", cfg=config(repo, daily=0.5))
    try:
        assert s.confirm(s.prepare(action="project_research_new", repo="demo", message=Q)[1]["token"])[0] == 200
        st, d = s.prepare(action="project_research_new", repo="demo", message=Q + " Lagi.")
        assert st != 200 and "token" not in (d or {})
    finally:
        s.stop()


def test_a_job_directory_created_via_ui_is_counted_once_with_its_pending_entry_and_audit_line(svc):
    d, _ = prep(svc)[1], None
    svc.confirm(d["token"])
    (job,) = [c["job"] for c in [] ] or [svc.audit()[-1]["job"]]
    make_job(svc.jobs, job_id=job, state="READING", report=False)
    assert svc.actions.exposure() == pytest.approx(0.30)


def test_a_directory_without_via_is_not_counted_and_the_audit_net_counts_a_lost_via(svc):
    make_job(svc.jobs, via=None, report=False)
    assert svc.actions.exposure() == 0.0
    s, d = prep(svc)
    token = d["token"]
    s, out = svc.confirm(token)
    job = out["job"]
    make_job(svc.jobs, job_id=job, via=None, state="READING", report=False)     # the CLI lost its `via`: the audit line still counts it
    svc.actions.pending.clear()
    assert svc.actions.exposure() == pytest.approx(0.30)


def test_an_unreadable_cap_is_a_refused_card_and_an_unknown_exposure(svc):
    svc.actions.cfg["project_research"]["max_usd"] = "abc"
    s, d = prep(svc)
    assert s == 409 and "token" not in (d or {})                     # the card's own checks refuse it first
    with pytest.raises(ca.Refusal) as e:
        svc.actions.exposure()                                       # and the daily sum cannot be computed with it
    assert e.value.status == 503


# ---- the report reader --------------------------------------------------------------------------------------------------

def test_the_thread_of_a_finished_job_shows_the_report_field_by_field(svc):
    make_job(svc.jobs)
    s, d = svc.request("GET", f"/api/pread/{PID}")
    assert s == 200 and d["state"] == "REPORT_READY" and d["repo"] == "demo" and d["commit"] == "a" * 40 and d["question"] == Q
    r = d["report"]
    assert r["answer"] == "Total dijumlahkan." and r["unknown"] == ["pajak tidak dibaca"] and r["narrowed"] == 1 and r["files_read"] == 1
    assert r["findings"][0] == {"file": "src/shop.py", "start_line": 3, "end_line": 3, "quote": "return sum(i.price for i in items)", "note": "the total"}
    assert "bukan bukti" in d["banner"] and d["counts"]["kept"] == 2
    assert r["salvaged"] is None                                              # a normal report is not marked


def test_a_salvaged_report_shows_which_submit_it_is_from(svc):
    """2026-12-09 (review of b9fe823): the reader's last submit was unusable and an earlier report was used; the phone must be able to say so."""
    make_job(svc.jobs, salvaged=2)
    s, d = svc.request("GET", f"/api/pread/{PID}")
    assert s == 200 and d["report"]["salvaged"] == 2
    make_job(svc.jobs, job_id="j20261117_100001_bbbb", salvaged=True)           # a damaged value is no number
    s, d = svc.request("GET", "/api/pread/j20261117_100001_bbbb")
    assert s == 200 and d["report"]["salvaged"] is None


def test_one_key_like_quote_is_withheld_alone_and_the_rest_stays(svc):
    fs = [{"file": "a.py", "start_line": 1, "end_line": 1, "quote": "k = 'sk-ant-api03-" + "Q" * 30 + "'", "note": "a key"},
          {"file": "b.py", "start_line": 2, "end_line": 2, "quote": "plain text of a line", "note": "fine"}]
    make_job(svc.jobs, findings=fs)
    d = svc.request("GET", f"/api/pread/{PID}")[1]
    got = d["report"]["findings"]
    assert got[0]["quote"].startswith("[withheld by the harness") and got[1]["quote"] == "plain text of a line" and d["report"]["answer"] == "Total dijumlahkan."


def test_the_thread_of_a_wrong_kind_a_missing_job_and_a_bad_id_is_404(svc):
    make_job(svc.jobs, job_id="j20261115_222001_ab12", kind="research")
    for jid in ("j20261115_222001_ab12", "j20261115_222002_ff00", "..", "x"):
        assert svc.request("GET", f"/api/pread/{jid}")[0] == 404


def test_a_job_that_is_starting_and_one_that_was_refused_are_told_apart(svc):
    new = "j20261115_223000_dd01"
    svc.actions.spawner.busy_ids.add(new)
    assert svc.request("GET", f"/api/pread/{new}")[1]["state"] == "starting"
    svc.actions.spawner.busy_ids.clear()
    svc.actions.spawner.outcome = lambda job_id: {"code": 2, "line": "the project's HEAD moved since the card", "action": "pread", "text": None}
    r = svc.request("GET", f"/api/pread/{new}")[1]
    assert r["state"] == "refused" and "moved" in r["line"]
    assert svc.request("GET", "/api/pread/j20261115_223000_dd02")[1]["state"] == "refused"       # the fake outcome answers for any id; a real spawner knows only its own


def test_the_pread_route_answers_get_only_and_the_gates_still_apply(svc):
    assert svc.request("POST", "/api/pread/x", {"x": 1})[0] in (404, 405)
    assert svc.request("GET", f"/api/pread/{PID}", host="evil.test:8712")[0] == 421


def test_prd_ok_is_true_only_for_a_project_the_writers_may_read(svc):
    make_job(svc.jobs, job_id="j20261115_222004_ab12", repo="pos-kafe", report=False)
    make_job(svc.jobs, job_id="j20261115_222005_ab12", repo="argus-agent", report=False)
    assert svc.request("GET", "/api/pread/j20261115_222004_ab12")[1]["prd_ok"] is True
    assert svc.request("GET", "/api/pread/j20261115_222005_ab12")[1]["prd_ok"] is True      # SPEC_K2_STEP1 R6: argus-agent is a text-only repository, the button goes through build_prd's text-only branch
    make_job(svc.jobs, job_id="j20261115_222006_ab12", repo="somewhere-else", report=False)
    assert svc.request("GET", "/api/pread/j20261115_222006_ab12")[1]["prd_ok"] is False


def test_a_report_that_is_not_json_or_not_a_file_is_withheld_not_a_500(svc):
    d = make_job(svc.jobs, report=False)
    (d / "report.json").write_text("not json")
    s, out = svc.request("GET", f"/api/pread/{PID}")
    assert s == 200 and "withheld" in out["report"]


# ---- review of PR 4a --------------------------------------------------------------------------------------------------------

def _fresh_scan(svc, **job):
    """A service whose only knowledge is the directory: no pending entry and no audit line."""
    make_job(svc.jobs, **job)
    svc.actions.pending.clear()
    return svc.actions


def test_the_directory_scan_alone_counts_a_via_ui_job_in_the_window_at_its_cap(svc):
    a = _fresh_scan(svc, state="READING", report=False)
    assert a.exposure() == pytest.approx(0.30)


def test_the_directory_scan_takes_the_larger_of_the_job_and_the_configured_cap(svc):
    a = _fresh_scan(svc, state="READING", report=False, max_usd=0.10)
    assert a.exposure() == pytest.approx(0.30)
    svc.actions.cfg["project_research"]["max_usd"] = 0.05
    assert a.exposure() == pytest.approx(0.10)


def test_the_directory_scan_ignores_a_job_older_than_the_window_and_one_not_via_ui(svc):
    old = "j20261110_000000_ab12"
    make_job(svc.jobs, job_id=old, report=False)
    d = json.loads((svc.jobs / old / "job.json").read_text())
    d["log"][0]["at"] = t.iso(t.NOW - 3 * 86400)
    (svc.jobs / old / "job.json").write_text(json.dumps(d))
    assert svc.actions.exposure() == 0.0
    make_job(svc.jobs, job_id="j20261115_222010_ab12", via=None, report=False)
    assert svc.actions.exposure() == 0.0


def test_the_directory_scan_refuses_a_cap_it_cannot_read(svc):
    make_job(svc.jobs, max_usd="abc", report=False)
    with pytest.raises(ca.Refusal) as e:
        svc.actions.exposure()
    assert e.value.status == 503


def test_two_directories_count_twice(svc):
    make_job(svc.jobs, job_id="j20261115_222011_ab12", report=False)
    make_job(svc.jobs, job_id="j20261115_222012_ab12", report=False)
    assert svc.actions.exposure() == pytest.approx(0.60)


def test_a_moved_commit_with_the_same_files_is_refused_because_the_card_binds_the_commit(svc):
    token = prep(svc)[1]["token"]
    tpr.td.git(svc.repo, "commit", "-q", "--allow-empty", "-m", "same tree")
    assert svc.confirm(token)[0] == 409 and svc.actions.spawner.calls == []


def test_the_card_binds_the_copy_counts_and_the_withheld_names(svc):
    (svc.repo / ".env").write_text("A=1\n")
    (svc.repo / "cfg.py").write_text("k = 'sk-ant-api03-" + "Q" * 30 + "'\n")
    tpr.td.git(svc.repo, "add", "-A")
    tpr.td.git(svc.repo, "commit", "-qm", "secrets")
    c = prep(svc)[1]["card"]
    assert c["counts"]["withheld_name"] == 1 and c["counts"]["withheld_content"] == 1 and set(c["withheld"]) == {".env", "cfg.py"}


def test_a_report_json_that_is_not_an_object_and_a_missing_report_are_not_a_crash(svc):
    d = make_job(svc.jobs, report=False)
    (d / "report.json").write_text("[1, 2]")
    s, out = svc.request("GET", f"/api/pread/{PID}")
    assert s == 200 and "withheld" in out["report"]


def test_prd_ok_needs_the_finished_state(svc):
    make_job(svc.jobs, job_id="j20261115_222020_ab12", repo="bulking-app", state="READING", report=False)
    assert svc.request("GET", "/api/pread/j20261115_222020_ab12")[1]["prd_ok"] is False


def test_the_reader_does_not_crash_when_the_config_cannot_be_read(tmp_path):
    repo = tpr.make_repo(tmp_path)
    (tmp_path / "svc").mkdir(exist_ok=True)
    calls = {"n": 0}

    def cfg():
        calls["n"] += 1
        if calls["n"] > 2:
            raise ca.Refusal(503, "config", "config.yaml cannot be read")
        return config(repo)
    s = t.Service(tmp_path / "svc", cfg=cfg)
    try:
        make_job(s.jobs)
        st, out = s.request("GET", f"/api/pread/{PID}")
        assert st == 200 and out["prd_ok"] is False
    finally:
        s.stop()


def test_a_refused_outcome_of_another_action_is_not_shown_as_ours(svc):
    svc.actions.spawner.outcome = lambda job_id: {"code": 2, "line": "something else", "action": "research", "text": None}
    assert svc.request("GET", "/api/pread/j20261115_223000_dd03")[0] == 404


def test_the_commit_of_a_sha256_repository_is_not_cut(svc):
    d = make_job(svc.jobs, job_id="j20261115_222030_ab12", report=False)
    data = json.loads((d / "job.json").read_text())
    data["inputs"]["commit"] = "b" * 64
    (d / "job.json").write_text(json.dumps(data))
    assert svc.request("GET", "/api/pread/j20261115_222030_ab12")[1]["commit"] == "b" * 64


def test_a_file_name_that_is_not_text_is_a_refusal_not_a_500(svc, monkeypatch):
    from acceptance import intake
    monkeypatch.setattr(intake, "tree_entries", lambda *a, **k: (_ for _ in ()).throw(UnicodeDecodeError("utf-8", b"\xff", 0, 1, "bad")))
    from codetask import snapshot_plan as sp
    sp._cache.clear()
    s, d = prep(svc)
    assert s == 409 and "token" not in d


def test_a_config_without_question_max_is_a_refusal_not_a_500(svc):
    svc.actions.cfg["project_research"].pop("question_max")
    s, d = prep(svc)
    assert s == 409 and "token" not in d


# ---- the CLI half: --via, --job-id, --rules-sha ----------------------------------------------------------------------------

def _cli(tmp_path, argv, extra_cfg=None):
    import contextlib
    import io
    import yaml
    sys.path.insert(0, str(ROOT / "scripts"))
    import argus as A
    from router import job as rj
    from models.fake import StrictScriptedChatModel
    repo = tpr.make_repo(tmp_path)
    c = tpr.cfg(repo)
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(c))
    model = StrictScriptedChatModel(script=[tpr.READ, tpr.GOOD])
    deps = rj.Deps(confirm=lambda t: True, get_key=lambda: "u", isatty=lambda: True, models={"project_reader": model})
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = A.main(["--config", str(path), "--jobs-dir", str(tmp_path / "jobs"), "pread", "new", "--repo", "demo", "--question", Q, *argv], deps=deps)
    return code, out.getvalue(), err.getvalue(), tmp_path / "jobs"


def test_via_ui_and_an_id_of_the_time_of_now_make_that_job_and_log_the_via(tmp_path):
    import time
    jid = "j" + time.strftime("%Y%m%d_%H%M%S", time.gmtime()) + "_ab12"
    code, out, err, jobs = _cli(tmp_path, ["--via", "ui", "--job-id", jid])
    assert code == 0, (out, err)
    data = json.loads((jobs / jid / "job.json").read_text())
    assert data["log"][0]["what"] == "created" and data["log"][0]["via"] == "ui"


@pytest.mark.parametrize("jid", ["j20201010_101010_ab12", "not-an-id", "j20261115_222000_ab12\n"])
def test_an_id_with_via_ui_that_is_not_now_or_not_the_shape_is_refused_and_creates_nothing(tmp_path, jid):
    code, out, err, jobs = _cli(tmp_path, ["--via", "ui", "--job-id", jid])
    assert code == 2 and (not jobs.exists() or not list(jobs.iterdir()))


def test_without_via_the_log_has_none_and_a_bad_via_is_refused(tmp_path):
    code, out, err, jobs = _cli(tmp_path, [])
    assert code == 0
    (name,) = [p.name for p in jobs.iterdir()]
    assert "via" not in json.loads((jobs / name / "job.json").read_text())["log"][0]


def test_the_cli_refuses_rules_that_are_not_the_cards(tmp_path):
    code, out, err, jobs = _cli(tmp_path, ["--rules-sha", "0" * 64])
    assert code == 2 and "other secret-screening rules" in err and (not jobs.exists() or not list(jobs.iterdir()))


def test_the_cli_accepts_the_rules_of_the_card(tmp_path):
    from codetask import snapshot_plan as sp
    code, out, err, jobs = _cli(tmp_path, ["--rules-sha", sp.RULES_SHA])
    assert code == 0, (out, err)


# ---- the survivors of the first mutant run ---------------------------------------------------------------------------------

def test_a_job_made_within_two_days_but_logged_more_than_24_hours_ago_is_not_counted(svc):
    d = make_job(svc.jobs, job_id="j20261115_220000_ab12", report=False)
    data = json.loads((d / "job.json").read_text())
    data["log"][0]["at"] = t.iso(t.NOW - 30 * 3600)
    (d / "job.json").write_text(json.dumps(data))
    assert svc.actions.exposure() == 0.0


def test_the_configured_cap_has_its_own_default_for_the_scan(svc):
    svc.actions.cfg["project_research"].pop("max_usd")
    make_job(svc.jobs, max_usd=0.10, report=False)
    svc.actions.pending.clear()
    assert svc.actions.exposure() == pytest.approx(0.30)


def test_a_question_with_a_key_assignment_is_refused_by_the_scrub_even_when_the_patterns_miss_it(svc):
    for q in ('Apa arti api_key = "abc" di toko ini?', 'Kenapa password: "rahasia" muncul di toko ini?'):
        s, d = prep(svc, message=q)
        assert s == 400 and "token" not in (d or {}), q


def test_a_free_or_unpriced_model_gets_no_card(tmp_path):
    repo = tpr.make_repo(tmp_path)
    c = config(repo)
    free = next(m for m, v in c["gateway_models"].items() if v.get("free"))
    for n, model in enumerate((free, "fake:unpriced-model")):
        d = tmp_path / f"svc{n}"
        d.mkdir()
        c2 = copy.deepcopy(c)
        c2["roles"]["project_reader"]["model"] = model
        s = t.Service(d, cfg=c2)
        try:
            st, out = s.prepare(action="project_research_new", repo="demo", message=Q)
            assert st == 409 and "token" not in out, model
        finally:
            s.stop()


def test_the_card_cap_is_the_job_cap_and_the_turn_cap_its_own(tmp_path):
    repo = tpr.make_repo(tmp_path)
    c = config(repo)
    c["project_research"]["turn"]["cap_usd"] = 0.20
    (tmp_path / "svc").mkdir(exist_ok=True)
    s = t.Service(tmp_path / "svc", cfg=c)
    try:
        card = s.prepare(action="project_research_new", repo="demo", message=Q)[1]["card"]
        assert card["job_cap_usd"] == 0.30 and card["turn_cap_usd"] == 0.20
    finally:
        s.stop()


def test_the_reader_shows_at_most_twelve_findings_and_plain_ints(svc):
    fs = [{"file": f"f{i}.py", "start_line": i + 1, "end_line": i + 1, "quote": f"line number {i} of text", "note": "n"} for i in range(15)]
    fs[0]["start_line"] = True
    fs[1]["end_line"] = -5
    make_job(svc.jobs, findings=fs)
    got = svc.request("GET", f"/api/pread/{PID}")[1]["report"]["findings"]
    assert len(got) == 12 and got[0]["start_line"] is None and got[1]["end_line"] is None and got[2]["start_line"] == 3


def test_a_report_is_read_only_for_a_finished_job(svc):
    make_job(svc.jobs, state="READING")
    d = svc.jobs / PID
    (d / "report.json").write_text(json.dumps({"answer": "x", "findings": [], "unknown": []}))
    assert svc.request("GET", f"/api/pread/{PID}")[1]["report"] is None


def test_a_report_over_the_size_limit_is_withheld_not_read(svc):
    d = make_job(svc.jobs, report=False)
    (d / "report.json").write_text(json.dumps({"answer": "x" * (ca.REPORT_MAX + 10), "findings": [], "unknown": []}))
    out = svc.request("GET", f"/api/pread/{PID}")[1]
    assert "withheld" in out["report"]


def test_the_job_refuses_a_via_that_is_not_known_and_an_id_that_is_not_a_job_id(tmp_path):
    from router import project_research as ppr
    from router import job as rj
    from models.fake import StrictScriptedChatModel
    repo = tpr.make_repo(tmp_path)
    c = tpr.cfg(repo)
    deps = rj.Deps(confirm=lambda t: True, get_key=lambda: "u", isatty=lambda: True, models={"project_reader": StrictScriptedChatModel(script=[])})
    with pytest.raises(rj.Refused, match="via"):
        ppr.new(repo="demo", question=Q, cfg=c, deps=deps, jobs_dir=tmp_path / "jobs", via="web")
    with pytest.raises(rj.Refused, match="not a job id"):
        ppr.new(repo="demo", question=Q, cfg=c, deps=deps, jobs_dir=tmp_path / "jobs", job_id="x y")
    assert not (tmp_path / "jobs").exists() or not list((tmp_path / "jobs").iterdir())


# ---- the list route (PR 4b) -----------------------------------------------------------------------------------------------

def test_the_list_shows_project_jobs_only_newest_first_without_report_text_and_names_the_projects(svc):
    make_job(svc.jobs, job_id="j20261115_222010_ab12")
    make_job(svc.jobs, job_id="j20261115_222011_ab12", state="READING", report=False)
    make_job(svc.jobs, job_id="j20261115_222012_ab12", kind="research")
    s, d = svc.request("GET", "/api/pread")
    assert s == 200 and [r["id"] for r in d["pread"]] == ["j20261115_222011_ab12", "j20261115_222010_ab12"]
    assert d["pread"][0]["state"] == "READING" and d["pread"][0]["repo"] == "demo" and d["pread"][1]["title"] == Q
    assert d["repos"] == ["demo", "pos-kafe"]                                          # the reader's own and every repository the PRD form offers: the same names, sorted
    assert set(d["pread"][0]) == {"id", "state", "title", "repo", "busy"}


def test_the_list_scrubs_the_title_and_is_bounded_and_get_only(svc):
    for i in range(ca.RESEARCH_LIST_MAX + 5):
        make_job(svc.jobs, job_id=f"j20261115_2230{i:02d}_ab12", report=False)
    d = svc.request("GET", "/api/pread")[1]
    assert len(d["pread"]) == ca.RESEARCH_LIST_MAX
    assert svc.request("POST", "/api/pread", {"x": 1})[0] in (404, 405)
    assert svc.request("GET", "/api/pread", host="evil.test:8712")[0] == 421


def test_the_list_of_an_empty_or_unreadable_directory_is_empty_not_a_500(svc):
    d = svc.request("GET", "/api/pread")[1]
    assert d["pread"] == [] and d["repos"] == ["demo", "pos-kafe"]


def test_the_list_title_is_scrubbed_before_it_is_cut_and_is_at_most_80(svc):
    key = "sk-ant-api03-" + "Q" * 30
    d = make_job(svc.jobs, job_id="j20261115_224000_ab12", report=False)
    data = json.loads((d / "job.json").read_text())
    data["inputs"]["question"] = "x" * 60 + key + " tail"
    (d / "job.json").write_text(json.dumps(data))
    d2 = make_job(svc.jobs, job_id="j20261115_224001_ab12", report=False)
    data = json.loads((d2 / "job.json").read_text())
    data["inputs"]["question"] = "y" * 200
    (d2 / "job.json").write_text(json.dumps(data))
    rows = {r["id"]: r["title"] for r in svc.request("GET", "/api/pread")[1]["pread"]}
    assert "sk-ant-api03" not in rows["j20261115_224000_ab12"] and "Q" * 10 not in rows["j20261115_224000_ab12"]
    assert rows["j20261115_224001_ab12"] == "y" * 80


def test_the_list_never_asks_for_a_report_or_the_money(svc):
    make_job(svc.jobs, job_id="j20261115_225000_ab12")
    seen = []
    real = svc.actions._read_pread
    svc.actions._read_pread = lambda n, with_report=True: (seen.append(with_report), real(n, with_report))[1]
    svc.request("GET", "/api/pread")
    assert seen == [False]


def test_a_repository_of_the_prd_form_can_be_asked_about_and_the_card_names_it_at_head(tmp_path):
    repo = tpr.make_repo(tmp_path)
    c = config(repo)
    (tmp_path / "svc").mkdir(exist_ok=True)
    s = t.Service(tmp_path / "svc", cfg=c)
    try:
        st, d = s.prepare(action="project_research_new", repo="pos-kafe", message=Q)
        assert st == 200 and d["card"]["repo"] == "pos-kafe" and d["card"]["ref"] == "HEAD" and len(d["card"]["commit"]) == 40
    finally:
        s.stop()


def test_the_list_without_a_project_research_section_has_no_repositories_and_is_not_a_500(tmp_path):
    repo = tpr.make_repo(tmp_path)
    c = config(repo)
    del c["project_research"]
    (tmp_path / "svc").mkdir(exist_ok=True)
    s = t.Service(tmp_path / "svc", cfg=c)
    try:
        st, d = s.request("GET", "/api/pread")
        assert st == 200 and d["repos"] == [] and d["pread"] == []
    finally:
        s.stop()


def test_the_view_of_a_report_carries_the_summary_and_the_missing_headings_as_text(svc):
    """2026-12-09 (Atha: 'rangkuman ditulis pembaca'): the reader's chat-style summary and the points the code found missing reach the page; a damaged value is no summary."""
    d = make_job(svc.jobs)
    rep = json.loads((d / "report.json").read_text())
    rep.update(summary="Udah gue baca: alur bayar ada, split bill belum ada dan itu yang paling mendesak buat kafe.", summary_missing=["Cetak struk", 5, "x" * 200])
    (d / "report.json").write_text(json.dumps(rep))
    s, out = svc.request("GET", f"/api/pread/{PID}")
    r = out["report"]
    assert s == 200 and r["summary"].startswith("Udah gue baca") and r["summary_missing"][0] == "Cetak struk" and len(r["summary_missing"]) == 3 and len(r["summary_missing"][2]) <= 80
    rep["summary"], rep["summary_missing"] = 5, "no"
    (d / "report.json").write_text(json.dumps(rep))
    r = svc.request("GET", f"/api/pread/{PID}")[1]["report"]
    assert r["summary"] is None and r["summary_missing"] is None


def test_a_report_without_a_summary_has_none(svc):
    make_job(svc.jobs)
    r = svc.request("GET", f"/api/pread/{PID}")[1]["report"]
    assert r["summary"] is None and r["summary_missing"] is None
