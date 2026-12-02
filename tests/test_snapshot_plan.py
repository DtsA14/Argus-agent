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


def test_every_sk_form_of_stage_data_key_is_caught():
    for prefix in ("sk-ant-", "sk-ant-api03-", "sk-or-v1-", "sk-", "sk-proj-"):
        for n in range(1, 41):
            text = (prefix + "A" * n).encode()
            if stage_data.KEY.search(text):
                assert any(rx.search(text) for rx in sp.CONTENT_PATTERNS), text


def test_key_after_100kb_withheld(tmp_path):
    body = "a = 1\n" * 20000 + "k = 'sk-ant-api03-" + "Z" * 30 + "'\n"
    _, _, p = plan(tmp_path, {"big.py": body})
    assert p.withheld_content == ("big.py",) and p.large == ()


def test_file_with_real_key_value_withheld(tmp_path, monkeypatch):
    monkeypatch.setattr(redact, "_secrets", set())
    monkeypatch.setattr(redact, "_ordered", ())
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
    monkeypatch.setattr(intake, "tree_entries", lambda *x, **k: (_ for _ in ()).throw(AssertionError("the tree was read again")))
    assert sp.plan_snapshot(r, c) is a


def test_new_registered_value_after_a_cached_plan_gives_a_fresh_plan(tmp_path, monkeypatch):
    monkeypatch.setattr(redact, "_secrets", set())
    monkeypatch.setattr(redact, "_ordered", ())
    r, c = make_repo(tmp_path, {"n.txt": "token is zz-registered-later-value-1234\n"})
    assert list(sp.plan_snapshot(r, c).kept) == ["n.txt"]
    redact.register("zz-registered-later-value-1234")
    assert sp.plan_snapshot(r, c).withheld_content == ("n.txt",)


def test_ref_is_resolved_and_a_moved_head_cannot_copy_a_secret(tmp_path):
    r, c = make_repo(tmp_path, {"a.py": "1\n"})
    p = sp.plan_snapshot(r, "HEAD")
    assert p.commit == c and re.fullmatch(r"[0-9a-f]{40}", p.commit)
    (r / "a.py").write_text("k = 'sk-ant-api03-" + "Q" * 30 + "'\n")
    git(r, "commit", "-qam", "leak")
    run = tmp_path / "run"
    run.mkdir()
    with pytest.raises(intake.IntakeError):
        sp.make_source(run, r, "HEAD", p)                       # a ref is not accepted by the copy
    src = sp.make_source(run, r, p.commit, p)                    # the pinned commit: the scanned blob, not HEAD's
    assert (src / "a.py").read_text() == "1\n"


def test_make_source_refuses_another_commit(tmp_path):
    r, c = make_repo(tmp_path, {"a.py": "1\n"})
    p = sp.plan_snapshot(r, c)
    with pytest.raises(intake.IntakeError):
        sp.make_source(tmp_path, r, "0" * 40, p)


def test_copy_refuses_a_blob_that_is_not_the_scanned_one(tmp_path):
    r, c = make_repo(tmp_path, {"a.py": "1\n"})
    with pytest.raises(intake.IntakeError):
        intake.write_tree(r, c, tmp_path / "d", (), only={"a.py": "0" * 40})


def test_only_and_exclude_do_not_mix(tmp_path):
    r, c = make_repo(tmp_path, {"a.py": "1\n", "b.py": "2\n"})
    with pytest.raises(intake.IntakeError):
        intake.write_tree(r, c, tmp_path / "d", ["b.py"], only={})


def test_empty_kept_copies_nothing(tmp_path):
    r, c = make_repo(tmp_path, {".env": "A=1\n"})
    p = sp.plan_snapshot(r, c)
    assert p.kept == ()
    run = tmp_path / "run"
    run.mkdir()
    assert not any((sp.make_source(run, r, c, p)).rglob("*"))


@pytest.mark.parametrize("path", [".env-prod", "prod.env", "client_secret.json", "secret.yml", ".npmrc", ".netrc", ".pypirc", "x.tfvars",
                                  "terraform.tfstate", ".htpasswd", "k.jks", "k.ppk", ".ssh/config", ".aws/credentials", "a/__pycache__/x.txt",
                                  "Config/SECRETS/a.yml", "Deep/Dir/.GNUPG/k"])
def test_more_names_withheld(tmp_path, path):
    _, _, p = plan(tmp_path, {path: "x\n", "ok.py": "1\n"})
    assert list(p.kept) == ["ok.py"] and p.withheld_name == (path,)


@pytest.mark.parametrize("text", ["-----BEGIN PGP PRIVATE KEY BLOCK-----", "ASIA" + "B" * 16, "glpat-" + "c" * 22, "hf_" + "d" * 32,
                                  "npm_" + "e" * 36, "postgres://user:s3cretpw@db.example.com/app"])
def test_more_key_forms_withheld(tmp_path, text):
    _, _, p = plan(tmp_path, {"c.txt": text + "\n", "ok.py": "1\n"})
    assert p.withheld_content == ("c.txt",)


def test_name_withheld_symlink_does_not_refuse_the_plan(tmp_path):
    r = tmp_path / "s"
    r.mkdir()
    git(tmp_path, "init", "-q", str(r))
    (r / "a.txt").write_text("1\n")
    os.symlink("a.txt", r / ".env")
    git(r, "add", "-A")
    git(r, "commit", "-qm", "c")
    p = sp.plan_snapshot(r, git(r, "rev-parse", "HEAD"))
    assert list(p.kept) == ["a.txt"] and p.withheld_name == (".env",)


def test_size_boundaries(tmp_path):
    _, _, p = plan(tmp_path, {"at.txt": "y" * ct.READ_MAX_FILE, "over.txt": "y" * (ct.READ_MAX_FILE + 1)})
    assert list(p.kept) == ["at.txt"] and p.large == ("over.txt",)


def test_binary_window_is_8000_bytes(tmp_path):
    key = b"sk-ant-api03-" + b"Q" * 30
    inside = b"a" * 7999 + b"\0" + key
    outside = b"a" * 8000 + b"\0" + key
    _, _, p = plan(tmp_path, {"in.bin": inside, "out.bin": outside})
    assert p.binary == ("in.bin",) and p.withheld_content == ("out.bin",)


def test_large_blobs_never_reach_the_reader(tmp_path, monkeypatch):
    seen = []
    real = sp._blobs
    monkeypatch.setattr(sp, "_blobs", lambda repo, shas: (seen.extend(shas), real(repo, shas))[1])
    r, c = make_repo(tmp_path, {"huge.txt": "y" * (ct.READ_MAX_FILE + 1), "ok.txt": "1\n"})
    p = sp.plan_snapshot(r, c)
    assert p.large == ("huge.txt",) and len(seen) == 1


def test_chunking_keeps_every_verdict(tmp_path, monkeypatch):
    monkeypatch.setattr(sp, "CHUNK_BYTES", 10)
    _, _, p = plan(tmp_path, {"a.txt": "aaaaaaaaaaaa\n", "b.txt": "k = 'sk-ant-api03-" + "Q" * 24 + "'\n", "c.bin": b"x\0y" * 5, "d.txt": "dddddddddddd\n"})
    assert list(p.kept) == ["a.txt", "d.txt"] and p.withheld_content == ("b.txt",) and p.binary == ("c.bin",)


def test_public_form_caps_the_name_lists(tmp_path):
    _, _, p = plan(tmp_path, {f"s{i}.pem": "x" for i in range(sp.NAMES_SHOWN + 5)})
    pub = p.public()
    assert sp.NAMES_SHOWN == 200
    assert pub["counts"]["withheld_name"] == 205 and len(pub["withheld_name"]) == 200


def test_make_source_refuses_a_commit_with_the_same_files_and_a_ref(tmp_path):
    r, c = make_repo(tmp_path, {"a.py": "1\n"})
    p = sp.plan_snapshot(r, c)
    git(r, "commit", "-q", "--allow-empty", "-m", "same tree")           # another commit, the very same blobs
    later = git(r, "rev-parse", "HEAD")
    assert later != c
    for bad in (later, "HEAD", c[:12]):
        with pytest.raises(intake.IntakeError):
            sp.make_source(tmp_path, r, bad, p)


def test_cache_get_evict_and_set_happen_under_the_lock(tmp_path, monkeypatch):
    class Counting:
        n = 0

        def __enter__(self):
            Counting.n += 1

        def __exit__(self, *a):
            return False
    monkeypatch.setattr(sp, "_cache_lock", Counting())
    monkeypatch.setattr(sp, "_cache", {("x", str(i)): None for i in range(8)})
    r, c = make_repo(tmp_path, {"a.py": "1\n"})
    sp.plan_snapshot(r, c)
    assert Counting.n == 2 and len(sp._cache) == 8


def test_rules_version_is_part_of_the_rules_sha(monkeypatch):
    import hashlib, json
    base = json.dumps([sp.NAME_PATTERNS, [x.pattern.decode() for x in sp.CONTENT_PATTERNS], sp.MAX_FILE, sp.BINARY_HEAD, sp.RULES_VERSION]).encode()
    assert sp.RULES_SHA == hashlib.sha256(base).hexdigest()


def test_the_cache_survives_threads(tmp_path):
    import threading
    r, c = make_repo(tmp_path, {"a.py": "1\n"})
    errors = []

    def go():
        try:
            for _ in range(20):
                sp._cache.clear()
                sp.plan_snapshot(r, c)
        except Exception as e:                       # the race the lock closes: KeyError or "changed size"
            errors.append(e)
    ts = [threading.Thread(target=go) for _ in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errors


def test_write_tree_only_names_must_exist(tmp_path):
    r, c = make_repo(tmp_path, {"a.py": "1\n"})
    with pytest.raises(intake.IntakeError):
        intake.write_tree(r, c, tmp_path / "d", (), only={"nope.py": "0" * 40})
