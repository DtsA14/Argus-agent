"""F47 phase D2 (SPEC_AUTO_PATCH_READERS rev 1), the command line: `argus approve ... --then-read-cap-usd C` runs the two patch readers in the same process only when the approve returned
and the job on disk is REVIEW_READY; the approve's exit code and the job's state are never touched by the readers; the flag is refused before anything runs without --via ui, --key-file,
--yes and a cap in range. The approve and the readers are recorders."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
from test_queue import Q, qe  # noqa: E402,F401
from router import job as rj  # noqa: E402
from router import patch_read_run as prr  # noqa: E402
import argus  # noqa: E402


class FakeJob:
    id = "j1"

    def __init__(self, state="REVIEW_READY"):
        self.data = {"state": state}


@pytest.fixture
def cli(qe, monkeypatch):
    seen = {"approve": [], "read": [], "disk": "REVIEW_READY", "approve_state": "REVIEW_READY"}
    monkeypatch.setattr(rj, "approve", lambda job, **kw: seen["approve"].append(kw) or (FakeJob(seen["approve_state"]), None))
    monkeypatch.setattr(rj, "open_job", lambda job, jobs_dir=None, **k: FakeJob(seen["disk"]))
    monkeypatch.setattr(rj, "key_files", lambda *a, **k: {})
    monkeypatch.setattr(rj, "status", lambda *a, **k: "status")
    monkeypatch.setattr(argus, "load_config", lambda *a, **k: qe.cfg)

    def read(job, **kw):
        seen["read"].append((job, kw))
        if isinstance(seen.get("boom"), BaseException):
            raise seen["boom"]
        return {"final": "ok", "billed_usd": 0.0123}
    monkeypatch.setattr(prr, "run", read)

    def run(*extra, base=("--via", "ui", "--key-file", "/k/key", "--yes")):
        return argus.main(["--jobs-dir", str(qe.jobs), "approve", "j1", "--sha", "a" * 64, *base, *extra], deps=qe.env.deps)
    seen["run"] = run
    return seen


def test_the_readers_run_after_a_valid_review_package_with_the_total_cap_and_the_auto_mark(cli, capsys):
    assert cli["run"]("--then-read-cap-usd", "0.2") == 0
    [(job, kw)] = cli["read"]
    assert job == "j1" and kw["cap_usd"] == 0.2 and kw["via"] == "ui" and kw["auto"] is True and kw["jobs_dir"] is not None
    err = capsys.readouterr().err
    assert "readers: ok (billed $0.0123)" in err and "refused:" not in err


def test_without_the_flag_no_reader_runs(cli):
    assert cli["run"]() == 0 and cli["read"] == []


@pytest.mark.parametrize("disk", ["REVIEW_INVALID", "AGENT_FAILED", "AGENT_RUNNING", "APPLIED", "REJECTED"])
def test_a_job_that_is_not_review_ready_on_disk_runs_no_reader(cli, disk, capsys):
    cli["disk"] = disk
    assert cli["run"]("--then-read-cap-usd", "0.2") in (0, 1)
    assert cli["read"] == [] and "readers: not run (the job is not REVIEW_READY)" in capsys.readouterr().err


def test_the_disk_decides_not_the_state_the_approve_returned(cli):
    cli["approve_state"], cli["disk"] = "REVIEW_READY", "REVIEW_INVALID"
    cli["run"]("--then-read-cap-usd", "0.2")
    assert cli["read"] == []
    cli["approve_state"], cli["disk"] = "REVIEW_INVALID", "REVIEW_READY"
    cli["run"]("--then-read-cap-usd", "0.2")
    assert len(cli["read"]) == 1


def test_a_refused_approve_runs_no_reader(cli, monkeypatch, capsys):
    def refuse(job, **kw):
        raise rj.Refused("the draft changed")
    monkeypatch.setattr(rj, "approve", refuse)
    assert cli["run"]("--then-read-cap-usd", "0.2") == 2
    assert cli["read"] == [] and "refused: the draft changed" in capsys.readouterr().err


@pytest.mark.parametrize("boom", [rj.Refused("the cap"), OSError("disk"), RuntimeError("x"), KeyboardInterrupt()])
def test_a_reader_failure_never_changes_the_exit_code_and_never_prints_a_refused_line(cli, boom, capsys):
    cli["boom"] = boom
    assert cli["run"]("--then-read-cap-usd", "0.2") == 0                   # the approve's own result: REVIEW_READY
    err = capsys.readouterr().err
    assert f"readers: not run ({type(boom).__name__})" in err and "refused:" not in err.replace("refused: --", "")
    assert len(cli["read"]) == 1                                             # called once, not retried


def test_the_exit_code_stays_the_approves_when_the_agent_failed_and_no_reader_ran(cli):
    cli["approve_state"], cli["disk"] = "AGENT_FAILED", "AGENT_FAILED"
    assert cli["run"]("--then-read-cap-usd", "0.2") == 1 and cli["read"] == []


@pytest.mark.parametrize("base, cap", [(("--yes", "--key-file", "/k"), "0.2"), (("--key-file", "/k", "--yes"), "0.2"), (("--via", "ui", "--yes"), "0.2"),
                                       (("--via", "ui", "--key-file", "/k"), "0.2"), (("--via", "ui", "--key-file", "/k", "--yes"), "0"), (("--via", "ui", "--key-file", "/k", "--yes"), "2.01"),
                                       (("--via", "ui", "--key-file", "/k", "--yes"), "-1"), (("--via", "ui", "--key-file", "/k", "--yes"), "nan")])
def test_the_flag_is_refused_before_anything_runs_without_its_conditions(cli, capsys, base, cap):
    assert cli["run"]("--then-read-cap-usd", cap, base=base) == 2
    assert cli["approve"] == [] and cli["read"] == [] and "refused: --then-read-cap-usd needs" in capsys.readouterr().err


def test_the_top_of_the_range_is_accepted(cli):
    assert cli["run"]("--then-read-cap-usd", "2") == 0 and cli["read"][0][1]["cap_usd"] == 2.0
