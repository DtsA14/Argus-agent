"""SPEC_FOREMAN_AUTO_READ: a reading starts by itself only when the HUMAN's own words ask for it. The decision is code (router.manager_route.explicit_read / auto_flag, set by the turn from the
human's message); the server checks the stored turn at prepare (flag, as written, newest, fresh, once) and the page counts down 4 seconds with a Batal. No model, no network."""
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_chat_actions as t  # noqa: E402
import test_chat_manager as m  # noqa: E402
import test_chat_project_research as tpr_chat  # noqa: E402
import test_manager_job as tmj  # noqa: E402
from router import chat_actions as ca  # noqa: E402
from router import manager_route as mr  # noqa: E402

svc = tpr_chat.svc
ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / "router" / "chat_static" / "app.js").read_text()
REPOS = ["pos-kafe", "bulking-app", "athena"]
Q = tpr_chat.Q


@pytest.fixture(autouse=True)
def _svc_dir(tmp_path):
    (tmp_path / "svc").mkdir(exist_ok=True)


# ---- the words: explicit_read, affirmation, auto_flag --------------------------------------------------------------------------------

@pytest.mark.parametrize("message, repo", [
    ("Cek repo pos kafe bro. Fitur apa yang masih kurang buat layak jadi produk?", "pos-kafe"), ("tolong baca kode pos-kafe", "pos-kafe"), ("bacain repo bulking-app dong", "bulking-app"),
    ("lihat repo pos-kafe, fitur apa yang kurang?", "pos-kafe"), ("CEK REPO POS-KAFE!!!", "pos-kafe"), ("periksa berkas athena", "athena"), ("cek repo", None), ("review kode", None)])
def test_an_explicit_request_to_look_is_explicit(message, repo):
    assert mr.explicit_read(message, REPOS) == (True, repo)


@pytest.mark.parametrize("message", [
    "fitur apa yang kurang?", "apa fungsi checkout di pos-kafe?", "repo mana yang paling besar", "cek", "repo", "jangan cek repo dulu", "nggak usah baca kode pos-kafe", "gak perlu lihat repo",
    "belum perlu baca repo", "lu bisa baca repo?", "apakah kamu dapat cek repo pos-kafe?", "cek pos-kafe dan athena", "tanpa baca repo ya", "x" * 201 + " cek repo", "", "ya"])
def test_everything_else_is_not_explicit(message):
    assert mr.explicit_read(message, REPOS)[0] is False


def test_the_message_may_be_any_text_but_only_a_string_of_the_limit_counts():
    assert mr.explicit_read(None, REPOS) == (False, None) and mr.explicit_read(5, REPOS) == (False, None)
    assert mr.explicit_read("cek repo pos kafe " + "x" * 190, REPOS)[0] is False and mr.explicit_read("cek repo pos kafe", [])[0] is True


@pytest.mark.parametrize("word", ["ya", "Ya", "iya", "Iya!", "  gas. ", "OKE", "ok", "boleh", "lanjut", "mulai", "baca", "yup", "yap", "okay"])
def test_one_short_word_of_consent_is_a_yes(word):
    assert mr.affirmation(word) is True


@pytest.mark.parametrize("text", ["ya tapi cek shift saja", "ya ya", "tidak", "ga", "yaaa", "", "ya " + "x" * 30, "mungkin", "nanti ya"])
def test_anything_longer_or_other_is_not_a_yes(text):
    assert mr.affirmation(text) is False


def test_the_page_and_the_server_know_the_same_words_of_consent():
    js = re.search(r"var AFFIRM_WORDS = \{([^}]*)\}", JS).group(1)
    assert set(re.findall(r"(\w+): 1", js)) == set(mr.AFFIRMATIONS)
    assert "String(text).length <= 20" in JS and "AUTO_SECONDS = 4" in JS


def read(repo="pos-kafe"):
    return {"route": "read", "repo": repo, "text": Q, "why": "w"}


def test_auto_needs_a_read_of_an_allowed_repository_the_human_named_and_fewer_than_three_earlier_ones():
    ok = mr.auto_flag("cek repo pos kafe bro", read(), ["pos-kafe"], 0)
    assert ok == "explicit"
    assert mr.auto_flag("cek repo", read(), ["pos-kafe"], 0) == "explicit"                              # names none, exactly one is allowed
    assert mr.auto_flag("cek repo", read(), ["pos-kafe", "athena"], 0) is None                         # names none, several are allowed: the offer
    assert mr.auto_flag("cek repo athena", read("pos-kafe"), ["pos-kafe", "athena"], 0) is None         # the model chose another repository than the one named
    assert mr.auto_flag("cek repo pos kafe", read("bulking-app"), ["pos-kafe"], 0) is None             # not in the allowed list
    assert mr.auto_flag("cek repo", read("bulking-app"), ["pos-kafe"], 0) is None                      # the message names none, one repository is allowed, the proposal is another
    assert mr.auto_flag("cek repo pos kafe", read(), ["pos-kafe"], mr.AUTO_READS_PER_SESSION) is None   # the per-session limit
    assert mr.auto_flag("cek repo pos kafe", read(), ["pos-kafe"], mr.AUTO_READS_PER_SESSION - 1) == "explicit"
    assert mr.auto_flag("fitur apa yang kurang", read(), ["pos-kafe"], 0) is None                      # not explicit
    for route in ("issue", "prd", "research", "ask", "none"):
        assert mr.auto_flag("cek repo pos kafe", {**read(), "route": route}, ["pos-kafe"], 0) is None
    assert mr.auto_flag("cek repo pos kafe", None, ["pos-kafe"], 0) is None and mr.auto_flag("cek repo pos kafe", read(), None, 0) is None


# ---- the foreman's turn sets it from the human's words, never from the model ----------------------------------------------------------

def turn(tmp_path, message, propose=None, earlier=(), repo_whitelist=None):
    j = tmj.session(tmp_path)
    if earlier or repo_whitelist is not None:
        p = tmp_path / "jobs" / j / "job.json" if (tmp_path / "jobs" / j / "job.json").exists() else None
        d = json.loads(tmj.data_path(tmp_path, j).read_text()) if hasattr(tmj, "data_path") else None
    prop = propose if propose is not None else read()
    entry, _ = tmj.run_turn(tmp_path, j, message, lambda msgs: tmj.reply(json.dumps({"say": "Gue baca dulu.", "propose": prop}), 0.0003))
    return entry


def test_a_turn_marks_a_read_proposal_auto_only_for_an_explicit_message(tmp_path):
    assert turn(tmp_path, "cek repo pos-kafe, fitur apa yang kurang?")["auto"] == "explicit"
    assert "auto" not in turn(tmp_path / "b", "fitur apa yang kurang di pos-kafe?")


def test_a_turn_never_marks_another_route_and_never_takes_the_flag_from_the_model(tmp_path):
    e = turn(tmp_path, "cek repo pos-kafe", propose={"route": "issue", "repo": "pos-kafe", "text": "Tambah tombol cetak struk di halaman riwayat transaksi.", "why": "satu perubahan kecil"})
    assert "auto" not in e
    sneaky = json.dumps({"say": "ok", "auto": "explicit", "propose": read()})
    j = tmj.session(tmp_path / "c")
    entry, _ = tmj.run_turn(tmp_path / "c", j, "halo", lambda msgs: tmj.reply(sneaky, 0.0003))
    assert entry["propose"] is None and "auto" not in entry                                             # an extra key is a refused reply, and no flag comes of it
    inside = json.dumps({"say": "ok", "propose": {**read(), "auto": "explicit"}})
    j = tmj.session(tmp_path / "d")
    entry, _ = tmj.run_turn(tmp_path / "d", j, "cek repo pos-kafe", lambda msgs: tmj.reply(inside, 0.0003))
    assert entry["propose"] is None and "auto" not in entry


def test_a_read_outside_the_whitelist_frozen_in_the_session_is_never_automatic(tmp_path):
    j = tmj.session(tmp_path)
    path = tmp_path / j.id / "job.json"
    d = json.loads(path.read_text())
    d["inputs"]["readable_repos"] = ["bulking-app"]                                                      # the session was frozen without pos-kafe
    path.write_text(json.dumps(d))
    entry, _ = tmj.run_turn(tmp_path, j, "cek repo pos-kafe", lambda msgs: tmj.reply(json.dumps({"say": "Gue baca dulu.", "propose": read()}), 0.0003))
    assert entry["propose"]["repo"] == "pos-kafe" and "auto" not in entry


def test_the_third_automatic_read_of_a_session_is_the_last(tmp_path):
    j = tmj.session(tmp_path)
    flags = []
    for n in range(4):
        entry, _ = tmj.run_turn(tmp_path, j, "cek repo pos-kafe", lambda msgs: tmj.reply(json.dumps({"say": "Gue baca dulu.", "propose": read()}), 0.0003))
        flags.append(entry.get("auto"))
    assert flags == ["explicit", "explicit", "explicit", None]


# ---- the server: prepare checks the stored turn ----------------------------------------------------------------------------------------

def session_auto(svc, *, auto="explicit", route="read", age=30, later_human=False, evidence=False, spent_extra=()):
    svc.jobs.mkdir(parents=True, exist_ok=True)
    conv = [{"from": "human", "at": t.iso(t.NOW - age - 5), "text": "cek repo pos-kafe"},
            {"from": "manager", "at": t.iso(t.NOW - age), "say": "ok", "propose": {"route": route, "repo": "pos-kafe", "text": Q, "why": "w"}, "usd": 0.0004, "calls": 1,
             **({"auto": auto} if auto else {}), **({"evidence": True} if evidence else {})}]
    if later_human:
        conv.append({"from": "human", "at": t.iso(t.NOW - 5), "text": "eh jangan"})
    m.make_session(svc.jobs, conversation=conv)


def prep_auto(svc, **kw):
    body = {"action": "project_research_new", "repo": "pos-kafe", "message": Q, "source_job": m.JOB, "source_turn": "1", "auto": "explicit"}
    body.update(kw)
    return svc.prepare(**body)


def test_a_flagged_fresh_unedited_newest_proposal_gets_the_card_the_page_may_confirm_by_itself(svc):
    session_auto(svc)
    s, out = prep_auto(svc)
    c = out["card"]
    assert s == 200 and c["source"] == {"from": "manager", "job": m.JOB, "turn": 1, "edited": False, "auto": "explicit"} and c["auto_ok"] is True
    s2, plain = svc.prepare(action="project_research_new", repo="pos-kafe", message=Q, source_job=m.JOB, source_turn="1")
    assert s2 == 200 and "auto_ok" not in plain["card"] and "auto" not in plain["card"]["source"] and plain["token"] != out["token"]          # the flag is in the digest
    lines = [json.loads(x) for x in svc.actions.audit_path.read_text().splitlines()]
    assert [x for x in lines if x.get("ok") == "prepare" and x.get("via_auto") == "explicit"]


@pytest.mark.parametrize("kw, why", [({"auto": None}, "not marked"), ({"auto": "explicit", "route": "issue"}, "not marked"), ({"later_human": True}, "wrote again"), ({"age": 700}, "too old")])
def test_an_automatic_start_is_refused_unless_every_condition_of_the_stored_turn_holds(svc, kw, why):
    session_auto(svc, **kw)
    s, out = prep_auto(svc)
    assert s == 409 and why in json.dumps(out)


def test_the_edit_of_the_text_or_the_repository_or_another_action_or_a_wrong_value_is_refused(svc):
    session_auto(svc)
    assert prep_auto(svc, message=Q + " Dan juga pajak?")[0] == 409
    svc.actions.cfg["issue_writer"]["repos"]["bulking-app"] = {"path": str(svc.repo), "environment": "ledger_py312"}
    assert prep_auto(svc, repo="bulking-app")[0] == 409
    assert prep_auto(svc, auto="yes")[0] == 409
    s, out = svc.prepare(action="prd_new", repo="pos-kafe", message=Q, source_job=m.JOB, source_turn="1", auto="explicit")
    assert s == 409
    assert svc.prepare(action="project_research_new", repo="pos-kafe", message=Q, auto="explicit")[0] == 400                 # an automatic start names its source


def test_an_automatic_start_happens_once_even_after_a_crash_between_the_attempt_and_the_answer(svc):
    session_auto(svc)
    s, out = prep_auto(svc)
    s, d = svc.confirm(out["token"])
    assert s == 200 and d.get("job")
    lines = [json.loads(x) for x in svc.actions.audit_path.read_text().splitlines()]
    assert [x for x in lines if x.get("ok") == "confirm" and x.get("via_auto") == "explicit"]
    s2, again = prep_auto(svc)
    assert s2 == 409 and "already started" in json.dumps(again)


def test_an_attempt_without_an_answer_also_blocks_a_second_automatic_start(svc):
    session_auto(svc)
    svc.actions.audit_path.parent.mkdir(parents=True, exist_ok=True)
    with open(svc.actions.audit_path, "a") as f:
        f.write(json.dumps({"action": "project_research_new", "at": "2026-11-15T22:00:00Z", "attempt": "confirm", "source_job": m.JOB, "source_turn": 1, "job": None}) + "\n")
    assert prep_auto(svc)[0] == 409


def test_the_automatic_card_survives_the_evidence_rule_by_design_and_a_plain_one_does_not(svc):
    """AGENTS.md exception (Atha 2026-12-09): with text of a repository in the foreman's context a card is never one-tap, EXCEPT the automatic start of a read the human asked for in words."""
    session_auto(svc, evidence=True)
    c = prep_auto(svc)[1]["card"]
    assert c["auto_ok"] is True and c["one_tap"] is False and c["source"]["evidence"] is True
    plain = svc.prepare(action="project_research_new", repo="pos-kafe", message=Q, source_job=m.JOB, source_turn="1")[1]["card"]
    assert plain["one_tap"] is False and "auto_ok" not in plain


def test_the_page_view_of_the_session_carries_the_flag_only_where_the_turn_set_it(svc):
    session_auto(svc)
    d = svc.actions.read_manager(m.JOB)
    assert [e.get("auto") for e in d["conversation"] if e.get("from") == "manager"] == ["explicit"]


# ---- the page ----------------------------------------------------------------------------------------------------------------------

def test_the_page_starts_an_automatic_proposal_only_through_the_card_the_server_vouched_for():
    safe = JS.split("function autoSafe")[1].split("function prepare")[0]
    for need in ("card.auto_ok !== true", 'card.action !== "project_research_new"', 'card.source.auto !== "explicit"', "card.source.edited === true", "cp.withheld_name === 0", "card.job_cap_usd <= 0.3"):
        assert need in safe
    prep = JS.split("function prepare(body, opts)")[1].split("function issueCard")[0]
    assert "opts && opts.auto && autoSafe(prep.card)" in prep and "pending === c && !c.sent && c.confirmNow" in prep
    body = JS.split("function proposalBody")[1].split("function proposalEditor")[0]
    assert 'e.auto === "explicit" && !over && p.route === "read"' in body and "mgr.data && mgr.data.job ? mgr.data.job : mgr.job" in body


def test_the_countdown_is_four_seconds_with_batal_and_mulai_sekarang_and_never_restarts_on_a_redraw():
    cd = JS.split("function autoCountdown")[1].split("function proposalBox")[0]
    assert "st = autoState[key]" in cd and "!st" in cd and "setInterval" in cd and "AUTO_SECONDS" in JS and '"Batal"' in cd and '"Mulai sekarang"' in cd
    assert "st.cancelled = true" in cd and "startAuto(e)" in cd and "document.hidden" in cd
    assert "n.n !== e.n" in cd                                                                                   # only the newest entry counts down
    start = JS.split("function startAuto")[1].split("function autoCountdown")[0]
    assert "st.cancelled || st.started" in start and "st.started = true" in start and 'pb.auto === "explicit"' in start


def test_a_typed_yes_is_the_ordinary_one_tap_start_and_is_not_sent_to_the_foreman():
    ty = JS.split("function typedYes")[1].split("function sendTurn")[0]
    assert "isAffirmation(text)" in ty and 'n.propose.route !== "read"' in ty and "n.used" in ty and "proposalBody(n, {})" in ty and "prepare(pb, { oneTap: true })" in ty
    assert "st.cancelled = true" in ty
    send = JS.split("function sendTurn")[1].split("var job = mgr.job")[0]
    assert send.index("typedYes(text)") < send.index('post("/api/manager/turn"') if 'post("/api/manager/turn"' in send else "typedYes(text)" in send
    assert "atau balas ya" in JS
