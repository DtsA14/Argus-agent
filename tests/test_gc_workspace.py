"""scripts/gc_workspace.py (SPEC_WORKSPACE_GC): the report, `apply --branches`, `apply --images`. Real git on throwaway repositories, a fake `docker` and a fake `gh` on PATH, a git shim that
logs the order of calls: nothing here touches the real docker, the real network, the real branches or this checkout's worktrees."""
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import gc_workspace as gw  # noqa: E402

SCRIPT = ROOT / "scripts" / "gc_workspace.py"
FAKEBIN, GITSHIM = ROOT / "tests" / "fakebin", ROOT / "tests" / "fakebin_git"
GIT_ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@x", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@x",
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
OLD = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()


def ago_days(d):
    return (datetime.now(timezone.utc) - timedelta(days=d)).isoformat()


def iid(n):
    return f"sha256:{n:064x}"


def layer(n):
    return f"sha256:{n + 5000:064x}"


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True, env=GIT_ENV).stdout.strip()


class World:
    def __init__(self, tmp_path):
        self.tmp, self.home = tmp_path, tmp_path / "home"
        self.home.mkdir()
        self.repo = tmp_path / "live"
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.repo)], check=True, env=GIT_ENV)
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "A")
        self.A = git(self.repo, "rev-parse", "HEAD")
        git(self.repo, "update-ref", "refs/remotes/origin/main", self.A)
        self.prs = []
        self.docker_state, self.docker_log, self.git_log = tmp_path / "state.json", tmp_path / "docker.log", tmp_path / "git.log"
        self.s = {"images": {}, "containers": {}, "refs": {}, "refuse": [], "log": str(self.docker_log)}
        self.image(9000, tags=["keep:1"])
        self.gh = tmp_path / "gh.json"
        self.proc = tmp_path / "proc"
        self.proc.mkdir()

    # git ---------------------------------------------------------------------------------------------------------------------------------
    def commit(self, parent, msg):
        tree = git(self.repo, "rev-parse", f"{parent}^{{tree}}")
        return git(self.repo, "commit-tree", tree, "-p", parent, "-m", msg)

    def branch(self, name, sha):
        git(self.repo, "update-ref", f"refs/heads/{name}", sha)

    def pr(self, name, oid):
        self.prs.append({"headRefName": name, "headRefOid": oid})

    def branches(self):
        return sorted(git(self.repo, "for-each-ref", "--format=%(refname:short)", "refs/heads/").split())

    # docker ------------------------------------------------------------------------------------------------------------------------------
    def image(self, n, created=OLD, layers=None, tags=None, size="216MB"):
        self.s["images"][iid(n)] = {"created": created, "layers": layers if layers is not None else [layer(n)], "tags": tags or [], "size": size}
        return iid(n)

    def pin(self, where, name, n):
        Path(where).mkdir(parents=True, exist_ok=True)
        (Path(where) / f".sandbox_image_{name}").write_text(iid(n) + "\n")

    def run(self, *args, env=None, shim=False):
        self.docker_state.write_text(json.dumps(self.s))
        self.gh.write_text(json.dumps(self.prs))
        path = f"{GITSHIM if shim else ''}{os.pathsep if shim else ''}{FAKEBIN}{os.pathsep}{os.environ['PATH']}"
        e = {**os.environ, **GIT_ENV, "PATH": path, "FAKE_DOCKER": str(self.docker_state), "FAKE_GH": str(self.gh), "GIT_SHIM_LOG": str(self.git_log),
             "REAL_GIT": shutil.which("git"), **(env or {})}
        r = subprocess.run([sys.executable, str(SCRIPT), *args, "--repo", str(self.repo), "--home", str(self.home), "--proc-root", str(self.proc)],
                           capture_output=True, text=True, env=e, timeout=120)
        if self.docker_state.exists():
            self.after = json.loads(self.docker_state.read_text())
        return r

    def rmis(self):
        return [json.loads(l) for l in self.docker_log.read_text().splitlines() if json.loads(l)[:1] == ["rmi"]] if self.docker_log.exists() else []

    def gitlog(self):
        return self.git_log.read_text().splitlines() if self.git_log.exists() else []


@pytest.fixture
def w(tmp_path):
    return World(tmp_path)


def branch_world(w):
    X = w.commit(w.A, "X")
    X2 = w.commit(X, "X2")
    Y = w.commit(w.A, "Y")
    Z = w.commit(w.A, "Z")
    N = w.commit(w.A, "N")
    for name, sha in {"b_equal": X, "b_ancestor": X, "b_ahead": X2, "b_diff": Z, "b_nopr": N, "b_inmain": w.A, "b_checked": X}.items():
        w.branch(name, sha)
    w.pr("b_equal", X)
    w.pr("b_ancestor", X2)
    w.pr("b_ahead", X)
    w.pr("b_diff", Y)
    w.pr("b_checked", X)
    wt = w.tmp / "wt"
    git(w.repo, "worktree", "add", "-q", str(wt), "b_checked")
    return X


# ---- branches -----------------------------------------------------------------------------------------------------------------------------

def test_the_branch_rule_equal_ancestor_in_main_and_the_kept_ones(w):
    branch_world(w)
    r = w.run("report")
    assert r.returncode == 0, r.stderr
    out = r.stdout
    for name in ("b_equal", "b_ancestor", "b_inmain"):
        assert f"delete {name} " in out
    for name in ("b_ahead", "b_diff", "b_nopr", "b_checked", "main"):
        assert f"delete {name} " not in out
    assert "ahead of its merged PR head" in out and "checked out in" in out and "no merged PR and not in origin/main" in out
    assert w.branches().count("b_equal") == 1                      # a report deletes nothing


def test_a_report_and_a_bare_apply_delete_nothing_and_apply_needs_a_flag(w):
    branch_world(w)
    before = w.branches()
    assert w.run("report").returncode == 0 and w.branches() == before
    r = w.run("apply")
    assert r.returncode == 2 and "apply needs" in r.stdout and w.branches() == before and w.rmis() == []


def test_apply_branches_bundles_first_writes_the_names_first_and_deletes_only_candidates(w):
    branch_world(w)
    r = w.run("apply", "--branches", shim=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert sorted(set(w.branches()) & {"b_equal", "b_ancestor", "b_inmain"}) == []
    assert {"b_ahead", "b_diff", "b_nopr", "b_checked", "main"} <= set(w.branches())
    log = w.gitlog()
    first_delete = next(i for i, l in enumerate(log) if " branch -D " in l)
    assert any("bundle create" in l for l in log[:first_delete]) and any("bundle verify" in l for l in log[:first_delete])
    assert all("-f" not in l.split() for l in log if " branch " in l)
    backup = w.home / "backups" / "gc"
    (bundle,) = backup.glob("branches-*.bundle")
    (names,) = backup.glob("deleted-branches-*.txt")
    assert sorted(l.split()[0] for l in names.read_text().splitlines()) == ["b_ancestor", "b_equal", "b_inmain"]
    assert subprocess.run(["git", "-C", str(w.repo), "bundle", "verify", str(bundle)], capture_output=True, env=GIT_ENV).returncode == 0


def test_a_failing_bundle_keeps_every_branch(w):
    branch_world(w)
    before = w.branches()
    r = w.run("apply", "--branches", shim=True, env={"GIT_SHIM_FAIL_BUNDLE": "1"})
    assert r.returncode == 4 and "no branch was deleted" in r.stdout and w.branches() == before
    assert not any(" branch -D " in l for l in w.gitlog())


@pytest.mark.parametrize("how", ["fail", "empty"])
def test_gh_failing_or_printing_nothing_makes_no_branch_a_candidate(w, how):
    branch_world(w)
    before = w.branches()
    w.prs = [] if how == "empty" else w.prs
    r = w.run("apply", "--branches", env={"FAKE_GH_FAIL": "1"} if how == "fail" else None)
    assert w.branches() == before and ("gh is unavailable" in r.stdout or "gh printed no merged PRs" in r.stdout) and "delete b_equal" not in r.stdout


def test_a_name_reused_by_two_prs_matches_any_of_their_heads(w):
    X = w.commit(w.A, "X")
    Y = w.commit(w.A, "Y")
    w.branch("reused", Y)
    w.pr("reused", X)
    w.pr("reused", Y)
    assert "delete reused " in w.run("report").stdout


def test_a_result_as_long_as_the_limit_prints_a_warning(w):
    X = w.commit(w.A, "X")
    w.branch("b", X)
    w.pr("b", X)
    w.prs += [{"headRefName": f"other{i}", "headRefOid": X} for i in range(2)]
    w.gh.write_text(json.dumps(w.prs))
    env = {**GIT_ENV, "PATH": f"{FAKEBIN}{os.pathsep}{os.environ['PATH']}", "FAKE_GH": str(w.gh)}
    code = f"import sys; sys.path.insert(0, {str(ROOT / 'scripts')!r}); import gc_workspace as g; print(g.branch_plan({str(w.repo)!r}, limit=3)[2])"
    assert "as many as --limit" in subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env).stdout


# ---- images -------------------------------------------------------------------------------------------------------------------------------

def image_world(w):
    """Candidates: 1 (own layer, big), 2 (own layer, small); 3 and 4 share a layer with the protected pinned image 5; 6 is young; 7 is tagged."""
    w.image(1, size="300MB")
    w.image(2, size="100MB")
    w.image(5, layers=[layer(50)], size="216MB")
    w.image(3, layers=[layer(50)])
    w.image(4, layers=[layer(50)])
    w.image(6, created=ago_days(2))
    w.image(7, tags=["tagged:1"])
    w.pin(w.repo, "x", 5)


def test_the_report_counts_protects_and_estimates_only_layers_candidates_alone_hold(w):
    image_world(w)
    r = w.run("report")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "candidates 4" in r.stdout and "younger than 7 days and unprotected 1" in r.stdout
    assert "with a gain: 2; no gain (duplicates of a layer another image holds): 2" in r.stdout
    assert "estimate of the gain 0.40 GB" in r.stdout                 # 300 MB + 100 MB; the two duplicates of a protected layer free nothing
    assert "ATTENTION: there is something to apply" in r.stdout
    assert (w.home / "backups" / "gc" / "latest.txt").read_text() == r.stdout


def test_apply_images_removes_the_largest_gain_first_with_a_plain_rmi_and_leaves_duplicates(w):
    image_world(w)
    r = w.run("apply", "--images")
    assert r.returncode == 0, r.stdout + r.stderr
    assert [c[1] for c in w.rmis()] == [iid(1), iid(2)] and all(c == ["rmi", c[1]] for c in w.rmis())
    assert {iid(3), iid(4), iid(5), iid(6), iid(7), iid(9000)} <= set(w.after["images"])


def test_max_limits_the_run_and_all_duplicates_adds_the_zero_gain_ones(w):
    image_world(w)
    assert [c[1] for c in (w.run("apply", "--images", "--max", "1") and w.rmis())] == [iid(1)]
    image_world(w)
    w2 = w.run("apply", "--images", "--all-duplicates")
    assert w2.returncode == 0 and {iid(3), iid(4)} <= {c[1] for c in w.rmis()}


def test_apply_branches_makes_no_rmi_and_apply_images_makes_no_branch_deletion(w):
    image_world(w)
    branch_world(w)
    w.run("apply", "--branches", shim=True)
    assert w.rmis() == []
    before = w.branches()
    w.git_log.write_text("")
    w.run("apply", "--images", shim=True)
    assert w.branches() == before and not any(" branch -D " in l for l in w.gitlog()) and w.rmis() != []


@pytest.mark.parametrize("source", ["pin_other_worktree", "pin_json_base", "job_json", "job_nested", "env_base", "container", "tagged", "backup_pin", "staging", "jobs_build_pin"])
def test_each_source_of_protection_keeps_its_image(w, source):
    a = w.image(1)
    other = w.tmp / "other"
    git(w.repo, "worktree", "add", "-q", "--detach", str(other))
    if source == "pin_other_worktree":
        w.pin(other, "y", 1)
    elif source == "pin_json_base":
        (other / ".sandbox_image_y.json").write_text(json.dumps({"base": a}))
    elif source == "job_json":
        d = w.repo / "jobs" / "j1"
        d.mkdir(parents=True)
        (d / "job.json").write_text(json.dumps({"environment_image": a}))
    elif source == "job_nested":
        d = w.repo / "jobs" / "j1"
        d.mkdir(parents=True)
        (d / "job.json").write_text(json.dumps({"stages": {"w1": {"built": {"image": a}}}}))
    elif source == "env_base":
        d = w.repo / "environments" / "e"
        d.mkdir(parents=True)
        ref = "python@sha256:" + "cd" * 32
        (d / "base").write_text(ref + "\n")
        w.s["refs"] = {ref: a}
    elif source == "container":
        w.s["containers"] = {"c": a}
    elif source == "tagged":
        w.s["images"][a]["tags"] = ["t:1"]
    elif source == "backup_pin":
        w.pin(w.home / ".argus-image-backup", "z", 1)
    elif source == "staging":
        (w.home / "argus-staging").mkdir()
        (w.home / "argus-staging" / "releases.jsonl").write_text(json.dumps({"image": a}) + "\n")
    elif source == "jobs_build_pin":
        w.pin(w.repo / "jobs" / "j2" / "build" / "out", "q", 1)
    r = w.run("apply", "--images")
    assert r.returncode == 0, r.stdout + r.stderr
    assert w.rmis() == [] and a in w.after["images"]


def test_an_image_younger_than_seven_days_is_kept_and_the_age_rule_counts_days(w):
    w.image(1, created=ago_days(6))
    w.image(2, created=ago_days(8))
    w.run("apply", "--images")
    assert [c[1] for c in w.rmis()] == [iid(2)]


def test_an_unreadable_pin_or_failing_docker_ps_refuses_the_image_part(w):
    w.image(1)
    bad = w.repo / ".sandbox_image_y"
    bad.write_text(iid(1))
    bad.chmod(0)
    try:
        r = w.run("apply", "--images")
    finally:
        bad.chmod(0o600)
    assert r.returncode == 3 and "REFUSED" in r.stdout and w.rmis() == []
    bad.unlink()
    w.s["ps_fail"] = True
    r = w.run("apply", "--images")
    assert r.returncode == 3 and w.rmis() == []


def test_an_unreadable_environment_base_refuses_the_image_part(w):
    w.image(1)
    d = w.repo / "environments" / "e"
    d.mkdir(parents=True)
    base = d / "base"
    base.write_text("python@sha256:" + "cd" * 32 + "\n")
    base.chmod(0)
    try:
        r = w.run("apply", "--images")
    finally:
        base.chmod(0o600)
    assert r.returncode == 3 and "REFUSED" in r.stdout and "cannot be read" in r.stdout and w.rmis() == []


def test_docker_refusing_one_rmi_is_reported_and_the_others_still_go(w):
    w.image(1, size="300MB")
    w.image(2, size="100MB")
    w.s["refuse"] = [iid(1)]
    r = w.run("apply", "--images")
    assert r.returncode == 0 and "refused by docker 1" in r.stdout and iid(2) not in w.after["images"] and iid(1) in w.after["images"]


def test_a_pin_written_between_batches_protects_its_image(w):
    for n in (1, 2, 3, 4):
        w.image(n, size=f"{400 - n * 10}MB")
    w.s["pin_after_rmi"] = {"n": 1, "path": str(w.repo / ".sandbox_image_late"), "content": iid(2) + "\n"}
    r = w.run("apply", "--images", "--batch", "1")
    assert r.returncode == 0, r.stdout + r.stderr
    assert iid(2) in w.after["images"] and iid(1) not in w.after["images"]                  # the pin written after the first removal came before the second batch


def test_the_verification_after_apply_fails_when_a_protected_image_is_gone_or_the_tagged_count_changed(w):
    w.image(1)
    w.docker_state.write_text(json.dumps(w.s))
    env = {**GIT_ENV, "PATH": f"{FAKEBIN}{os.pathsep}{os.environ['PATH']}", "FAKE_DOCKER": str(w.docker_state)}

    def run(ip):
        code = (f"import sys; sys.path.insert(0, {str(ROOT / 'scripts')!r}); import gc_workspace as g; "
                f"print('RC', g.apply_images({str(w.repo)!r}, {str(w.home)!r}, {ip!r}, 0, 20, False, '.'))")
        return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env).stdout
    gone = run({"protected": {iid(777): "pin"}, "candidates": [], "gain": {}, "tagged": 1, "tagged_ids": set()})
    assert "GC VERIFY FAILED: protected image" in gone and gone.strip().endswith("RC 4")
    count = run({"protected": {}, "candidates": [], "gain": {}, "tagged": 5, "tagged_ids": set()})
    assert "GC VERIFY FAILED: the tagged images are 1, they were 5" in count and count.strip().endswith("RC 4")
    fine = run({"protected": {}, "candidates": [], "gain": {}, "tagged": 1, "tagged_ids": set()})
    assert "GC VERIFY FAILED" not in fine and fine.strip().endswith("RC 0")


# ---- the process guard --------------------------------------------------------------------------------------------------------------------

def fake_proc(root, pid, argv, ppid=1):
    d = root / str(pid)
    d.mkdir()
    (d / "cmdline").write_bytes(b"\0".join(a.encode() for a in argv) + b"\0")
    (d / "status").write_text(f"Name:\tx\nPPid:\t{ppid}\n")


def test_the_process_guard_matches_by_argv_basename_and_excludes_self_and_ancestors(tmp_path, monkeypatch):
    fake_proc(tmp_path, 100, ["python3", "gc_workspace.py", "apply"], ppid=50)
    fake_proc(tmp_path, 50, ["bash", "scripts/verify_at.sh", "abc"], ppid=1)           # an ancestor of this run: never counts
    fake_proc(tmp_path, 60, ["bash", "scripts/precheck.sh"])
    fake_proc(tmp_path, 61, ["/x/python", "-m", "pytest", "tests"])
    fake_proc(tmp_path, 62, ["bash", "scripts/build_env_node.sh", "pwa_node22"])
    fake_proc(tmp_path, 70, ["python", "scripts/argus.py", "chat", "serve", "--port", "8711"])
    fake_proc(tmp_path, 71, ["python", "scripts/argus.py", "stage", "proxy"])
    fake_proc(tmp_path, 72, ["bash", "-c", "echo mentions verify_at.sh in text"])
    monkeypatch.setattr(os, "getpid", lambda: 100)
    assert sorted(p for p, _ in gw.busy_processes(str(tmp_path))) == [60, 61, 62]


def test_a_running_verification_refuses_apply_and_prints_its_pid(w):
    w.image(1)
    fake_proc(w.proc, 4242, ["bash", "scripts/verify_at.sh", "abc"])
    r = w.run("apply", "--images")
    assert r.returncode == 3 and "pid 4242" in r.stdout and w.rmis() == []
    assert w.run("report").returncode == 0                                              # a report never refuses


# ---- PR 3 ---------------------------------------------------------------------------------------------------------------------------------

def test_the_timer_runs_the_report_only_from_the_live_checkout():
    unit = (ROOT / "deploy" / "systemd" / "argus-gc-report.service").read_text()
    timer = (ROOT / "deploy" / "systemd" / "argus-gc-report.timer").read_text()
    live = [l for l in unit.splitlines() if l.strip() and not l.lstrip().startswith("#")]                 # the comments name `apply`; the lines that run do not
    assert any(l.startswith("ExecStart=") and l.endswith("scripts/gc_workspace.py report") for l in live) and not any("apply" in l for l in live)
    assert "WorkingDirectory=%h/pilot3a_live" in live and "Type=oneshot" in live
    assert "OnCalendar=Sun" in timer and "Persistent=false" in timer and "argus-gc-report.service" in timer
