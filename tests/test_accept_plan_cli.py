"""SPEC_ACCEPT_PLAN PR1 (CLI): `queue go --auto-next`, `queue step --auto`, `apply --then-step` and the one function that decides whether an install may start the next issue."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_queue import Q  # noqa: E402,F401
from router import job as rj  # noqa: E402
from router import queue as rq  # noqa: E402

ARGUS = str(Path(__file__).resolve().parent.parent / "scripts" / "argus.py")


@pytest.fixture
def qe(tmp_path, monkeypatch):
    from test_queue import Q
    return Q(tmp_path, monkeypatch)


def go_auto(qe, q, **kw):
    return rq.go(q["id"], sha=rq.list_sha(q)[:12], deps=qe.env.deps, queues_dir=qe.queues, via="ui", auto_next=True, **kw)


def now_of(qe):
    return rq._parse_utc(qe.env.deps.clock())


# ---- go --auto-next ------------------------------------------------------------------------------------------------

def test_auto_next_is_stored_only_with_via_ui(qe):
    q = qe.new()
    with pytest.raises(rq.Refused, match="--auto-next needs --via ui"):
        rq.go(q["id"], sha=rq.list_sha(q)[:12], deps=qe.env.deps, queues_dir=qe.queues, auto_next=True)
    assert not qe.q(q).get("approved")                                   # nothing was approved
    go_auto(qe, q)
    assert qe.q(q)["approved"]["auto_next"] is True and qe.q(q)["approved"]["via"] == "ui"


def test_a_queue_approved_without_it_has_no_auto_next(qe):
    q = qe.ready()
    assert "auto_next" not in qe.q(q)["approved"]
    qe.step(q)
    qe.apply(q, 0)
    assert rq.auto_next_after(qe.q(q), qe.q(q)["items"][0]["job"], now_of(qe))[0] is None


# ---- step --auto ---------------------------------------------------------------------------------------------------

def test_step_auto_needs_via_ui_and_an_item_and_records_itself(qe):
    q = qe.new()
    go_auto(qe, q)
    for kw in ({"auto": True}, {"auto": True, "via": "ui"}, {"auto": True, "item_n": 1}):
        with pytest.raises(rq.Refused, match="--auto needs --via ui and --item"):
            rq.step(q["id"], cfg=qe.cfg, deps=qe.env.deps, queues_dir=qe.queues, jobs_dir=qe.jobs, **kw)
    assert qe.q(q)["items"][0]["job"] is None and not qe.calls            # nothing was started
    rq.step(q["id"], cfg=qe.cfg, deps=qe.env.deps, queues_dir=qe.queues, jobs_dir=qe.jobs, via="ui", item_n=1, auto=True)
    assert qe.q(q)["items"][0]["auto"] is True and len(qe.calls) == 1


def test_a_plain_step_does_not_keep_an_earlier_auto_mark(qe):
    q = qe.new()
    go_auto(qe, q)
    qe.step(q)
    assert "auto" not in qe.q(q)["items"][0]


# ---- the decision --------------------------------------------------------------------------------------------------

def started(qe, q):
    qe.step(q)
    return qe.q(q)["items"][0]["job"]


def test_install_of_an_item_may_start_the_next_one_only_when_every_condition_holds(qe):
    q = qe.new()
    go_auto(qe, q)
    job = started(qe, q)
    assert rq.auto_next_after(qe.q(q), job, now_of(qe)) == (2, None)


@pytest.mark.parametrize("mutate,why", [
    (lambda d: d["approved"].pop("auto_next"), "auto-next"),
    (lambda d: d["approved"].__setitem__("auto_next", "true"), "auto-next"),          # never truthy
    (lambda d: d["approved"].__setitem__("auto_next", 1), "auto-next"),
    (lambda d: d["approved"].__setitem__("via", "terminal"), "auto-next"),   # a hand-edited file
    (lambda d: d["approved"].pop("via"), "auto-next"),
    (lambda d: d.__setitem__("closed", {"at": "t"}), "closed"),
    (lambda d: d["approved"].__setitem__("at", "2000-01-01T00:00:00Z"), "24 hours"),
    (lambda d: d["approved"].__setitem__("sha", "0" * 64), "list changed"),
])
def test_a_queue_that_fails_one_condition_starts_nothing(qe, mutate, why):
    q = qe.new()
    go_auto(qe, q)
    job = started(qe, q)
    d = qe.q(q)
    mutate(d)
    n, reason = rq.auto_next_after(d, job, now_of(qe))
    assert n is None and why in reason


def test_the_last_issue_and_a_job_of_no_item_start_nothing(qe):
    q = qe.new(n=2)
    go_auto(qe, q)
    j1 = started(qe, q)
    d = qe.q(q)
    assert rq.auto_next_after(d, "j-unknown", now_of(qe))[0] is None
    d["items"][1]["job"] = "j2"
    assert rq.auto_next_after(d, "j2", now_of(qe)) == (None, "this was the last issue")
    assert rq.auto_next_after(d, j1, now_of(qe))[0] == 2


def test_a_damaged_record_starts_nothing_and_does_not_raise(qe):
    q = qe.new()
    go_auto(qe, q)
    job = started(qe, q)
    d = qe.q(q)
    d["approved"]["at"] = 12345
    assert rq.auto_next_after(d, job, now_of(qe))[0] is None


# ---- step_after_apply ----------------------------------------------------------------------------------------------

def test_step_after_apply_starts_exactly_the_next_issue_once(qe):
    q = qe.new()
    go_auto(qe, q)
    job = started(qe, q)
    qe.apply(q, 0)
    out = rq.step_after_apply(job, cfg=qe.cfg, deps=qe.env.deps, queues_dir=qe.queues, jobs_dir=qe.jobs)
    assert "issue 2" in out and qe.q(q)["items"][1]["job"] and qe.q(q)["items"][1]["auto"] is True
    assert len(qe.calls) == 2
    out2 = rq.step_after_apply(job, cfg=qe.cfg, deps=qe.env.deps, queues_dir=qe.queues, jobs_dir=qe.jobs)
    assert len(qe.calls) == 2 and "not run" in out2                      # item 2 already has its job: never a second start
    assert qe.q(q)["items"][2]["job"] is None                            # and never issue 3


def test_step_after_apply_for_a_queue_without_the_consent_starts_nothing(qe):
    q = qe.ready()
    job = started(qe, q)
    qe.apply(q, 0)
    out = rq.step_after_apply(job, cfg=qe.cfg, deps=qe.env.deps, queues_dir=qe.queues, jobs_dir=qe.jobs)
    assert "not run" in out and len(qe.calls) == 1


def test_step_after_apply_never_raises_and_never_starts_on_a_head_that_moved(qe):
    q = qe.new()
    go_auto(qe, q)
    job = started(qe, q)
    # applied as something that is not the patch: the queue stops, and the step is refused inside, reported, not raised
    qe.set_state(qe.job(q, 0), rj.APPLIED, commit="0" * 40, as_is=True)
    out = rq.step_after_apply(job, cfg=qe.cfg, deps=qe.env.deps, queues_dir=qe.queues, jobs_dir=qe.jobs)
    assert out.startswith("auto-next:") and len(qe.calls) == 1


def test_a_job_of_no_queue_is_reported_not_started(qe):
    out = rq.step_after_apply("j-none", cfg=qe.cfg, deps=qe.env.deps, queues_dir=qe.queues, jobs_dir=qe.jobs)
    assert "not an item of a queue" in out


# ---- the command line ----------------------------------------------------------------------------------------------

def run(*a):
    return subprocess.run([sys.executable, ARGUS, *a], capture_output=True, text=True, timeout=60)


@pytest.mark.parametrize("args", [
    ["apply", "j", "--read-sha", "a" * 12, "--then-step"],
    ["apply", "j", "--read-sha", "a" * 12, "--then-step", "--via", "ui", "--yes"],
    ["apply", "j", "--read-sha", "a" * 12, "--then-step", "--via", "ui", "--key-file", "/nonexistent"],
])
def test_then_step_is_refused_before_anything_runs_without_via_ui_key_and_yes(args):
    r = run(*args)
    assert r.returncode == 2 and "--then-step needs --via ui, --key-file and --yes" in r.stderr


@pytest.mark.parametrize("args", [["queue", "step", "q1", "--auto"], ["queue", "step", "q1", "--auto", "--via", "ui"], ["queue", "step", "q1", "--auto", "--item", "1"]])
def test_step_auto_is_refused_on_the_command_line_without_via_ui_and_item(args):
    r = run(*args)
    assert r.returncode == 2 and "--auto needs --via ui and --item" in r.stderr


def test_go_auto_next_without_via_ui_is_refused_on_the_command_line(qe, tmp_path):
    q = qe.new()
    r = run("--jobs-dir", str(qe.jobs), "--queues-dir", str(qe.queues), "queue", "go", q["id"], "--sha", rq.list_sha(q)[:12], "--auto-next")
    assert r.returncode == 2 and "--auto-next needs --via ui" in r.stderr
    assert not qe.q(q).get("approved")


# ---- the apply command line (review finding 2) -------------------------------------------------------------------------

def _apply_main(monkeypatch, tmp_path, extra, step_raises=None, config_raises=False):
    """`argus apply` through main() with the apply and the step faked: returns (exit code, output, calls of step_after_apply)."""
    import io
    import contextlib
    sys.path.insert(0, str(Path(ARGUS).parent))
    import argus as A
    from router import apply as ra
    calls = []

    class Done:
        id = "j1"
        data = {"log": [{"branch": "b", "head_before": "h" * 12}]}
    monkeypatch.setattr(ra, "apply", lambda *a, **k: Done())
    monkeypatch.setattr(rj, "status", lambda *a, **k: "status")
    monkeypatch.setattr(rj, "open_job", lambda *a, **k: (_ for _ in ()).throw(rj.Refused("no")))

    def fake(job_id, **k):
        calls.append((job_id, k.get("item")))
        if step_raises:
            raise step_raises
        return "auto-next: issue 2 of queue q started"
    monkeypatch.setattr(rq, "step_after_apply", fake)
    if config_raises:
        monkeypatch.setattr(A, "load_config", lambda *a, **k: (_ for _ in ()).throw(TypeError("empty config")))
    key = tmp_path / "k"
    key.write_text("x")
    key.chmod(0o600)
    argv = ["apply", "j1", "--read-sha", "a" * 12, "--via", "ui", *extra]
    buf, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
        code = A.main(argv + (["--key-file", str(key), "--yes"] if "--then-step" in extra else []))
    return code, buf.getvalue() + err.getvalue(), calls


def test_a_plain_apply_never_starts_the_next_issue(monkeypatch, tmp_path):
    code, out, calls = _apply_main(monkeypatch, tmp_path, [])
    assert code == 0 and calls == [] and "auto-next" not in out


def test_apply_with_then_step_reports_the_step_once_and_passes_the_card_item(monkeypatch, tmp_path):
    code, out, calls = _apply_main(monkeypatch, tmp_path, ["--then-step", "--then-step-item", "2"])
    assert code == 0 and calls == [("j1", 2)] and "auto-next: issue 2" in out


@pytest.mark.parametrize("kw", [{"step_raises": RuntimeError("boom")}, {"step_raises": KeyboardInterrupt()}, {"config_raises": True}])
def test_a_failure_of_the_step_never_changes_the_exit_code_of_an_apply_that_committed(monkeypatch, tmp_path, kw):
    code, out, calls = _apply_main(monkeypatch, tmp_path, ["--then-step"], **kw)
    assert code == 0 and "auto-next: not run" in out and not any(ln.startswith("refused:") for ln in out.splitlines())


def test_then_step_item_needs_then_step():
    r = run("apply", "j", "--read-sha", "a" * 12, "--via", "ui", "--then-step-item", "2")
    assert r.returncode == 2 and "--then-step-item needs --then-step" in r.stderr


def test_a_card_item_that_is_not_the_next_one_starts_nothing(qe):
    q = qe.new()
    go_auto(qe, q)
    job = started(qe, q)
    qe.apply(q, 0)
    out = rq.step_after_apply(job, cfg=qe.cfg, deps=qe.env.deps, queues_dir=qe.queues, jobs_dir=qe.jobs, item=3)
    assert "not run" in out and len(qe.calls) == 1


def test_the_window_ends_after_24_hours_exactly(qe):
    q = qe.new()
    go_auto(qe, q)
    job = started(qe, q)
    d = qe.q(q)
    at = rq._parse_utc(d["approved"]["at"])
    assert rq.auto_next_after(d, job, at + rq.AUTO_WINDOW)[0] == 2
    assert rq.auto_next_after(d, job, at + rq.AUTO_WINDOW + 1)[0] is None


def test_a_plain_step_clears_an_auto_mark_left_on_the_item(qe):
    q = qe.new()
    go_auto(qe, q)
    p = qe.queues / q["id"] / "queue.json"
    d = json.loads(p.read_text())
    d["items"][0]["auto"] = True                                          # left by an earlier automatic start of this item (a retry starts it again)
    p.write_text(json.dumps(d))
    qe.step(q)
    assert "auto" not in qe.q(q)["items"][0]
