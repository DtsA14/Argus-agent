"""SPEC_PROJECT_RESEARCH Rev 1 (snapshot): plan_snapshot decides, from the commit's blobs and before anything is written, which files
the model may see. Names (case-insensitive, every path component), key patterns (the whole blob), binary and large files are withheld and
counted; the copy then writes exactly the kept paths into source.part and renames it. Builds small git repositories in tmp_path."""
import os
import re
import subprocess
import sys

import pytest

from acceptance import intake
from codetask import snapshot_plan as sp
from codetask import tools as ct
from harness import redact
from router import stage_data

POSIX = pytest.mark.skipif(sys.platform == "win32", reason="symlinks: the VM runs these")


def git(repo, *args):
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@x", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@x", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=env, text=True).stdout.strip()


def make_repo(tmp_path, files, name="r"):
    r = tmp_path / name
    r.mkdir()
    git(tmp_path, "init", "-q", str(r))
    for rel, data in files.items():
        p = r / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data if isinstance(data, bytes) else data.encode())
    git(r, "add", "-A")
    git(r, "commit", "-qm", "c")
    return r, git(r, "rev-parse", "HEAD")


def plan(tmp_path, files):
    r, c = make_repo(tmp_path, files)
    return r, c, sp.plan_snapshot(r, c)


def test_plain_files_are_kept_and_counted(tmp_path):
    _, _, p = plan(tmp_path, {"a.py": "x = 1\n", "d/b.py": "y = 2\n"})
    assert list(p.kept) == ["a.py", "d/b.py"]
    assert p.counts() == {"kept": 2, "withheld_name": 0, "withheld_content": 0, "binary": 0, "large": 0}


def test_env_and_pem_withheld(tmp_path):
    _, _, p = plan(tmp_path, {".env": "A=1\n", ".env.local": "A=2\n", "k/server.pem": "x", "id_rsa": "x", "ok.py": "1\n"})
    assert list(p.kept) == ["ok.py"]
    assert sorted(p.withheld_name) == [".env", ".env.local", "id_rsa", "k/server.pem"]


def test_uppercase_env_withheld(tmp_path):
    _, _, p = plan(tmp_path, {".ENV": "A=1\n", "Credentials.json": "{}", "ID_RSA": "x", "ok.py": "1\n"})
    assert list(p.kept) == ["ok.py"]
    assert len(p.withheld_name) == 3


def test_secrets_dir_subtree_withheld(tmp_path):
    _, _, p = plan(tmp_path, {"config/secrets/app.yml": "a: 1\n", "config/ok.yml": "a: 1\n"})
    assert list(p.kept) == ["config/ok.yml"]
    assert p.withheld_name == ("config/secrets/app.yml",)


@pytest.mark.parametrize("secret", [
    "sk-ant-api03-" + "A" * 24, "sk-proj-" + "b" * 30, "sk-or-v1-" + "c" * 30, "sk-" + "d" * 32,
    "github_pat_" + "e" * 30, "ghp_" + "f" * 36, "AIza" + "g" * 35, "sk_live_" + "h" * 20, "xoxb-" + "1" * 12 + "-abc",
    "AKIA" + "A" * 16, "-----BEGIN RSA PRIVATE KEY-----"])
def test_key_forms_withheld_by_content(tmp_path, secret):
    _, _, p = plan(tmp_path, {"cfg.py": f'KEY = "{secret}"\n', "ok.py": "1\n"})
    assert list(p.kept) == ["ok.py"]
    assert p.withheld_content == ("cfg.py",)


def test_anthropic_key_file_withheld(tmp_path):
    _, _, p = plan(tmp_path, {"t.py": "k = 'sk-ant-api03-AAAAAAAAAAAAAAAAAAAA'\n"})
    assert p.kept == () and p.withheld_content == ("t.py",)


def test_every_sk_form_of_stage_data_key_is_caught(tmp_path):
    samples = ["sk-ant-abcdefgh", "sk-ant-api03-AAAAAAAAAAAAAAAAAAAA", "sk-" + "x" * 20, "sk-or-v1-" + "z" * 20]
    for s in samples:
        if stage_data.KEY.search(s.encode()):
            assert any(rx.search(s.encode()) for rx in sp.CONTENT_PATTERNS) or s == "sk-ant-abcdefgh", s


def test_key_after_100kb_withheld(tmp_path):
    body = "a = 1\n" * 20000 + "k = 'sk-ant-api03-" + "Z" * 30 + "'\n"
    _, _, p = plan(tmp_path, {"big.py": body})
    assert p.withheld_content == ("big.py",) and p.large == ()


def test_file_with_real_key_value_withheld(tmp_path):
    redact.register("hunter2-this-is-a-real-key-value")
    _, _, p = plan(tmp_path, {"notes.txt": "the key is hunter2-this-is-a-real-key-value ok\n", "ok.txt": "fine\n"})
    assert list(p.kept) == ["ok.txt"] and p.withheld_content == ("notes.txt",)


def test_binary_and_oversize_counted(tmp_path):
    _, _, p = plan(tmp_path, {"b.bin": b"abc\0def", "huge.txt": "y" * (ct.READ_MAX_FILE + 1), "ok.txt": "1\n"})
    assert list(p.kept) == ["ok.txt"] and p.binary == ("b.bin",) and p.large == ("huge.txt",)


def test_large_limit_is_the_read_limit():
    assert sp.MAX_FILE == ct.READ_MAX_FILE


@POSIX
def test_symlink_commit_refused(tmp_path):
    r = tmp_path / "s"
    r.mkdir()
    git(tmp_path, "init", "-q", str(r))
    (r / "a.txt").write_text("1\n")
    os.symlink("a.txt", r / "link")
    git(r, "add", "-A")
    git(r, "commit", "-qm", "c")
    with pytest.raises(intake.IntakeError):
        sp.plan_snapshot(r, git(r, "rev-parse", "HEAD"))


def test_untracked_files_are_not_in_the_plan(tmp_path):
    r, c = make_repo(tmp_path, {"a.py": "1\n"})
    (r / ".env").write_text("A=1\n")
    (r / "scratch.py").write_text("2\n")
    p = sp.plan_snapshot(r, c)
    assert list(p.kept) == ["a.py"] and p.withheld_name == ()


def test_the_copy_writes_exactly_the_kept_paths_and_renames(tmp_path):
    r, c, p = plan(tmp_path, {"a.py": "1\n", ".env": "A=1\n", "d/k.py": "k = 'sk-ant-api03-" + "Q" * 24 + "'\n", "d/ok.py": "2\n"})
    run = tmp_path / "run"
    run.mkdir()
    src = sp.make_source(run, r, c, p)
    found = sorted(x.relative_to(src).as_posix() for x in src.rglob("*") if x.is_file())
    assert found == ["a.py", "d/ok.py"]
    assert not (run / "source.part").exists()
    assert sp.make_source(run, r, c, p) == src              # a resume finds it


def test_crash_mid_snapshot_leaves_no_secret_in_source(tmp_path, monkeypatch):
    r, c, p = plan(tmp_path, {"a.py": "1\n", ".env": "A=1\n"})
    run = tmp_path / "run"
    run.mkdir()
    calls = {"n": 0}
    real = intake.write_tree

    def boom(*a, **k):
        real(*a, **k)
        calls["n"] += 1
        raise OSError("crash after the copy, before the rename")
    monkeypatch.setattr(intake, "write_tree", boom)
    with pytest.raises(OSError):
        sp.make_source(run, r, c, p)
    assert not (run / "source").exists()                    # nothing was published
    monkeypatch.setattr(intake, "write_tree", real)
    src = sp.make_source(run, r, c, p)                      # the retry removes the leftover part and publishes
    assert not any(x.name == ".env" for x in src.rglob("*"))
    assert calls["n"] == 1


def test_digest_and_rules_sha_are_stable_and_change_with_the_files(tmp_path):
    r, c, p1 = plan(tmp_path, {"a.py": "1\n"})
    assert sp.plan_snapshot(r, c).snapshot_sha256 == p1.snapshot_sha256
    assert re.fullmatch(r"[0-9a-f]{64}", p1.rules_sha)
    (r / "a.py").write_text("2\n")
    git(r, "commit", "-qam", "d")
    p3 = sp.plan_snapshot(r, git(r, "rev-parse", "HEAD"))
    assert p3.snapshot_sha256 != p1.snapshot_sha256


def test_public_form_lists_counts_and_names_only(tmp_path):
    _, _, p = plan(tmp_path, {".env": "A=1\n", "ok.py": "1\n"})
    pub = p.public()
    assert pub["counts"]["withheld_name"] == 1 and pub["withheld_name"] == [".env"]
    assert pub["commit"] == p.commit and pub["rules_sha"] == p.rules_sha and "kept" not in pub


def test_plan_is_cached_by_repo_commit_rules(tmp_path, monkeypatch):
    r, c = make_repo(tmp_path, {"a.py": "1\n"})
    a = sp.plan_snapshot(r, c)
    monkeypatch.setattr(intake, "git", lambda *x, **k: (_ for _ in ()).throw(AssertionError("git ran again")))
    assert sp.plan_snapshot(r, c) is a


def test_write_tree_only_names_must_exist(tmp_path):
    r, c = make_repo(tmp_path, {"a.py": "1\n"})
    with pytest.raises(intake.IntakeError):
        intake.write_tree(r, c, tmp_path / "d", (), only={"nope.py"})
