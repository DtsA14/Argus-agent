"""scripts/release_run_images.py (SPEC_VERIFY_AT_IMAGES): the images one verify_at run made are removed when it ends. A fake `docker` on PATH (tests/fakebin) and real git on throwaway
repositories: nothing here touches the real docker, the real images or this checkout's worktrees."""
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HELPER = ROOT / "scripts" / "release_run_images.py"
FAKEBIN = ROOT / "tests" / "fakebin"
GIT_ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@x", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@x",
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
OLD = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()


def ago(seconds):
    """A creation time `seconds` before NOW, taken when the test runs (a module constant went stale under a loaded verify_at: 5 s before the import was minutes before the test)."""
    return (datetime.now(timezone.utc) - timedelta(seconds=seconds)).isoformat()


def iid(n):
    return f"sha256:{n:064x}"


def layer(n):
    return f"sha256:{n + 1000:064x}"


class World:
    def __init__(self, tmp_path):
        self.tmp = tmp_path
        self.repo = tmp_path / "live"
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True, env=GIT_ENV)
        subprocess.run(["git", "-C", str(self.repo), "commit", "-q", "--allow-empty", "-m", "x"], check=True, env=GIT_ENV)
        self.own = tmp_path / "own"
        self.other = tmp_path / "other"
        for w in (self.own, self.other):
            subprocess.run(["git", "-C", str(self.repo), "worktree", "add", "-q", "--detach", str(w)], check=True, env=GIT_ENV)
        self.state = tmp_path / "state.json"
        self.log = tmp_path / "docker.log"
        self.s = {"images": {}, "containers": {}, "refs": {}, "refuse": [], "log": str(self.log)}
        self.snap = tmp_path / "snap"
        self.image(9000)                                   # an image that was there before every run: a snapshot is never empty on a real machine

    def image(self, n, created=OLD, layers=None):
        self.s["images"][iid(n)] = {"created": created, "layers": layers if layers is not None else [layer(n)]}
        return iid(n)

    def pin(self, where, name, n, raw=None):
        (Path(where) / f".sandbox_image_{name}").write_text(raw if raw is not None else iid(n) + "\n")

    def json(self, where, name, **fields):
        (Path(where) / f".sandbox_image_{name}.json").write_text(json.dumps(fields))

    def snapshot_now(self, *keep_out):
        """The snapshot holds every image now, except the ones the test calls the run's (made after it)."""
        self.snap.write_text("".join(i + "\n" for i in sorted(self.s["images"]) if i not in keep_out))

    def release(self, own=None, snap=True, extra_env=None):
        self.state.write_text(json.dumps(self.s))
        env = {**os.environ, "PATH": f"{FAKEBIN}:{os.environ['PATH']}", "FAKE_DOCKER": str(self.state), **(extra_env or {})}
        r = subprocess.run([sys.executable, str(HELPER), "release", str(self.snap), "--own", str(own or self.own), "--repo", str(self.repo)],
                           capture_output=True, text=True, env=env, timeout=60)
        self.after = json.loads(self.state.read_text())
        return r

    def calls(self):
        return [json.loads(l) for l in self.log.read_text().splitlines()] if self.log.exists() else []

    def rmis(self):
        return [c for c in self.calls() if c[:1] == ["rmi"]]


@pytest.fixture
def w(tmp_path):
    return World(tmp_path)


def test_an_image_in_the_runs_own_pins_is_removed_with_a_plain_rmi(w):
    a = w.image(1)
    w.snapshot_now(a)
    w.pin(w.own, "sympy_py39", 1)
    r = w.release()
    assert r.returncode == 0, r.stdout + r.stderr
    assert w.rmis() == [["rmi", a]] and a not in w.after["images"]
    assert all("-f" not in c and "--force" not in c for c in w.calls())
    assert "images removed 1 (sympy_py39 1)" in r.stdout and "RESULT:" not in r.stdout


def test_a_new_image_with_the_layer_of_the_runs_build_metadata_is_removed(w):
    own, twin = w.image(1), w.image(2, layers=[layer(1)])          # a test of the run built the same reproducible layer
    w.snapshot_now(own, twin)
    w.pin(w.own, "sympy_py39", 1)
    w.json(w.own, "sympy_py39", image=own, rootfs=layer(1))
    r = w.release()
    assert sorted(c[1] for c in w.rmis()) == sorted([own, twin]) and "images removed 2 (sympy_py39 2)" in r.stdout


def test_a_new_image_with_a_foreign_layer_is_kept_it_may_be_a_chat_build(w):
    own, foreign = w.image(1), w.image(2)
    w.snapshot_now(own, foreign)
    w.pin(w.own, "sympy_py39", 1)
    w.json(w.own, "sympy_py39", image=own, rootfs=layer(1))
    r = w.release()
    assert [c[1] for c in w.rmis()] == [own] and foreign in w.after["images"] and "not this run 1" in r.stdout


def test_an_image_that_existed_before_the_snapshot_is_kept_even_when_pinned_by_the_run(w):
    old = w.image(1)
    w.snapshot_now()
    w.pin(w.own, "argus", 1)
    r = w.release()
    assert w.rmis() == [] and old in w.after["images"] and "removed 0" in r.stdout


@pytest.mark.parametrize("where", ["live", "other"])
def test_a_pin_of_another_worktree_or_the_invoking_checkout_protects_the_image(w, where):
    a = w.image(1)
    w.snapshot_now(a)
    w.pin(w.own, "sympy_py39", 1)
    w.pin(w.repo if where == "live" else w.other, "sympy_py39", 1)
    r = w.release()
    assert w.rmis() == [] and a in w.after["images"] and "protected 1" in r.stdout


def test_a_chat_build_pin_in_jobs_build_out_protects_the_image(w):
    a = w.image(1)
    w.snapshot_now(a)
    w.pin(w.own, "x", 1)
    out = w.repo / "jobs" / "j1" / "build" / "out"
    out.mkdir(parents=True)
    w.pin(out, "x", 1)
    r = w.release()
    assert w.rmis() == [] and "protected 1" in r.stdout


def test_an_image_used_by_a_container_running_or_stopped_is_kept(w):
    a = w.image(1)
    w.snapshot_now(a)
    w.pin(w.own, "x", 1)
    w.s["containers"] = {"c1": a}
    r = w.release()
    assert w.rmis() == [] and ["ps", "-a", "-q", "--no-trunc"] in w.calls() and "protected 1" in r.stdout


def test_an_image_younger_than_two_minutes_is_kept(w):
    a = w.image(1, created=ago(5))
    w.snapshot_now(a)
    w.pin(w.own, "x", 1)
    r = w.release()
    assert w.rmis() == [] and "young 1" in r.stdout


def test_docker_refusing_one_rmi_is_reported_and_the_others_still_go(w):
    a, b = w.image(1), w.image(2)
    w.snapshot_now(a, b)
    w.pin(w.own, "x", 1)
    w.pin(w.own, "y", 2)
    w.s["refuse"] = [a]
    r = w.release()
    assert r.returncode == 0 and sorted(c[1] for c in w.rmis()) == sorted([a, b]) and b not in w.after["images"] and a in w.after["images"]
    assert "removed 1" in r.stdout and "refused 1" in r.stdout


def test_an_unreadable_pin_removes_nothing_and_says_so(w):
    a = w.image(1)
    w.snapshot_now(a)
    w.pin(w.own, "x", 1)
    bad = w.other / ".sandbox_image_y"
    bad.write_text(iid(1))
    bad.chmod(0)
    try:
        r = w.release()
    finally:
        bad.chmod(0o600)
    assert r.returncode == 3 and "images REFUSED" in r.stdout and "nothing was removed" in r.stdout and w.rmis() == []


def test_a_failing_docker_ps_removes_nothing(w):
    a = w.image(1)
    w.snapshot_now(a)
    w.pin(w.own, "x", 1)
    w.s["ps_fail"] = True
    r = w.release()
    assert r.returncode == 3 and "REFUSED" in r.stdout and w.rmis() == []


@pytest.mark.parametrize("content", [None, ""])
def test_a_missing_or_empty_snapshot_removes_nothing(w, content):
    a = w.image(1)
    w.pin(w.own, "x", 1)
    if content is not None:
        w.snap.write_text(content)
    r = w.release()
    assert r.returncode == 3 and "snapshot" in r.stdout and w.rmis() == [] and a in w.after["images"]


def test_a_pin_in_name_at_sha256_form_is_resolved_and_protects_its_image(w):
    a = w.image(1)
    w.snapshot_now(a)
    w.pin(w.own, "x", 1)
    ref = "python@sha256:" + "ab" * 32
    w.s["refs"] = {ref: a}
    (w.other / ".sandbox_image").write_text(ref + "\n")
    r = w.release()
    assert r.returncode == 0 and w.rmis() == [] and "protected 1" in r.stdout


def test_a_check_json_is_not_build_metadata_of_the_run(w):
    a = w.image(1, layers=[layer(7)])
    w.snapshot_now(a)
    (w.own / ".sandbox_image_x.check.json").write_text(json.dumps({"rootfs": layer(7)}))
    r = w.release()
    assert w.rmis() == [] and "not this run 1" in r.stdout


def test_the_summary_line_counts_names_and_the_docker_totals(w):
    a, b, c = w.image(1), w.image(2), w.image(3)
    w.image(9)                                                        # another image from before the run
    w.snapshot_now(a, b, c)
    w.pin(w.own, "argus", 1)
    w.pin(w.own, "sympy_py39", 2)
    w.pin(w.own, "pwa_node22", 3)
    r = w.release()
    line = [l for l in r.stdout.splitlines() if l.startswith("verify_at: images")][0]
    assert line.startswith("verify_at: images removed 3 (argus 1, pwa_node22 1, sympy_py39 1), kept 0 [protected 0, young 0, refused 0, not this run 0]; docker 2→2")


def test_snapshot_writes_the_sorted_ids_and_an_empty_file_when_docker_fails(w, tmp_path):
    w.image(2)
    w.image(1)
    w.state.write_text(json.dumps(w.s))
    env = {**os.environ, "PATH": f"{FAKEBIN}:{os.environ['PATH']}", "FAKE_DOCKER": str(w.state)}
    out = tmp_path / "snap_out"
    assert subprocess.run([sys.executable, str(HELPER), "snapshot", str(out)], env=env, capture_output=True).returncode == 0
    assert out.read_text().split() == sorted([iid(1), iid(2), iid(9000)])
    w.s["images_fail"] = True
    w.state.write_text(json.dumps(w.s))
    assert subprocess.run([sys.executable, str(HELPER), "snapshot", str(out)], env=env, capture_output=True).returncode == 0
    assert out.read_text() == ""
