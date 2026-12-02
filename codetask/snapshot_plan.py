"""SPEC_PROJECT_RESEARCH Rev 1 (snapshot): which files of one commit a model may see.

`plan_snapshot` reads the commit's tree and blobs and decides, before anything is written, for every file: kept, withheld by name (a
secret-looking name, case-insensitive, any path component, so a `secrets/` directory withholds its subtree), withheld by content (the
WHOLE blob holds a key-like value, or a value registered in harness.redact), binary (a NUL in the first 8000 bytes) or large (over
MAX_FILE, the read tools' limit; such a blob is never read). Untracked files are never in a commit, so they are never in the plan. A
symlink or a submodule that is not withheld is an IntakeError (the copy holds regular files only).

`make_source` writes exactly the kept paths into `<run>/source.part` and renames it to `<run>/source`: nothing is written and then
deleted, so a crash leaves either no `source` or a complete one. The plan is cached by (repo, commit, rules sha, registered keys).
"""
import fnmatch
import hashlib
import json
import os
import re
import shutil
import threading
from dataclasses import dataclass
from pathlib import Path

from acceptance import intake
from harness import redact

MAX_FILE = 2_000_000                  # = codetask.tools.READ_MAX_FILE (a test pins it): a file over it cannot be read in parts either
BINARY_HEAD = 8000
CHUNK_BYTES = 32_000_000              # blobs are read in chunks of at most this many bytes, never the whole tree at once
RULES_VERSION = 1                     # bump with any change of the matching code below: it is part of RULES_SHA
NAME_PATTERNS = (".env*", "*.env", "*.pem", "*.key", "id_rsa*", "id_ed25519*", "id_ecdsa*", "id_dsa*", "*.p12", "*.pfx", "*.jks", "*.ppk",
                 "credentials*", "secret*", "*secret*.json", "*.keystore", ".npmrc", ".netrc", ".pypirc", ".git-credentials", "*.tfvars",
                 "*.tfstate*", ".htpasswd", ".ssh", ".aws", ".gnupg", "__pycache__")
# The forms are tightened where a bare prefix would match the scanner's own source ("github_pat_" alone is a word in this file).
CONTENT_PATTERNS = tuple(re.compile(p) for p in (
    rb"sk-ant-[A-Za-z0-9_-]{8,}", rb"sk-[A-Za-z0-9_-]{20,}", rb"github_pat_[A-Za-z0-9_]{20,}", rb"gh[opsu]_[A-Za-z0-9]{30,}",
    rb"AIza[0-9A-Za-z_-]{35}", rb"[sr]k_live_[0-9A-Za-z]{16,}", rb"xox[abpe]-[0-9A-Za-z-]{10,}", rb"AKIA[0-9A-Z]{16}", rb"ASIA[0-9A-Z]{16}",
    rb"-----BEGIN [A-Z ]*PRIVATE KEY( BLOCK)?-----", rb"glpat-[0-9A-Za-z_-]{20,}", rb"hf_[A-Za-z0-9]{30,}", rb"npm_[A-Za-z0-9]{36}",
    rb"(?<![a-z0-9+.-])[a-z][a-z0-9+.-]{1,20}://[^/\s:@]{1,100}:[^/\s@]{6,200}@"))
RULES_SHA = hashlib.sha256(json.dumps([NAME_PATTERNS, [p.pattern.decode() for p in CONTENT_PATTERNS], MAX_FILE, BINARY_HEAD, RULES_VERSION]).encode()).hexdigest()
NAMES_SHOWN = 200                     # the public form lists at most this many withheld names per kind (the counts are exact)


@dataclass(frozen=True)
class Plan:
    commit: str
    kept: tuple
    kept_blobs: tuple                 # ((path, blob sha), ...) of the kept files: the copy writes only these blobs
    withheld_name: tuple
    withheld_content: tuple
    binary: tuple
    large: tuple
    rules_sha: str
    snapshot_sha256: str

    def counts(self):
        return {"kept": len(self.kept), "withheld_name": len(self.withheld_name), "withheld_content": len(self.withheld_content),
                "binary": len(self.binary), "large": len(self.large)}

    def public(self):
        """What a job file and a card may carry: counts, the withheld names (capped) and the pins; never the kept list's contents."""
        return {"commit": self.commit, "rules_sha": self.rules_sha, "snapshot_sha256": self.snapshot_sha256, "counts": self.counts(),
                "withheld_name": list(self.withheld_name[:NAMES_SHOWN]), "withheld_content": list(self.withheld_content[:NAMES_SHOWN]),
                "binary": list(self.binary[:NAMES_SHOWN]), "large": list(self.large[:NAMES_SHOWN])}


def name_withheld(path):
    """True when any component of the path matches a secret-looking name, compared in lower case."""
    return any(fnmatch.fnmatchcase(part.lower(), pat) for part in path.split("/") for pat in NAME_PATTERNS)


def _sizes(repo, shas):
    out = intake.git(repo, "cat-file", "--batch-check", data="".join(f"{s}\n" for s in shas).encode(), clean=True).decode()
    sizes = {}
    for line in out.splitlines():
        fields = line.split()
        if len(fields) != 3 or not fields[2].isdigit():
            raise intake.IntakeError(f"git cat-file could not size a blob: {line[:120]}")
        sizes[fields[0]] = int(fields[2])
    return sizes


def _chunks(shas, sizes):
    cur, total = [], 0
    for s in shas:
        if cur and total + sizes[s] > CHUNK_BYTES:
            yield cur
            cur, total = [], 0
        cur.append(s)
        total += sizes[s]
    if cur:
        yield cur


def _blobs(repo, shas):
    """{sha: bytes} of one chunk, from one `git cat-file --batch`."""
    raw = intake.git(repo, "cat-file", "--batch", data="".join(f"{s}\n" for s in shas).encode(), clean=True)
    pos, out = 0, {}
    for sha in shas:
        header_end = raw.index(b"\n", pos)
        fields = raw[pos:header_end].decode().split()
        if len(fields) != 3 or fields[0] != sha:
            raise intake.IntakeError(f"git cat-file returned {raw[pos:header_end][:120]!r} for {sha}")
        got, _, size = fields
        if got != sha:
            raise intake.IntakeError(f"git cat-file returned {got} for {sha}")
        start = header_end + 1
        out[sha] = raw[start:start + int(size)]
        pos = start + int(size) + 1
    return out


def _holds_secret(body, registered):
    return any(p.search(body) for p in CONTENT_PATTERNS) or any(v.encode("utf-8") in body for v in registered)


_cache = {}
_cache_lock = threading.Lock()       # the chat server is threaded: get, evict and set are one step


FULL_SHA = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


def plan_snapshot(repo, commit):
    """The plan for `commit`, a sha or a ref: it is resolved to the full sha first, so the plan, its cache key and the copy are of one commit.
    Registered key values are read from harness.redact: a caller that plans for a live job registers the key file's value first (PR 3/4)."""
    if not isinstance(commit, str) or not commit or commit.startswith("-"):
        raise intake.IntakeError("commit must be a name or a sha")
    commit = intake.git(repo, "rev-parse", "--verify", f"{commit}^{{commit}}", clean=True).decode().strip()
    registered = redact.registered()
    key = (str(repo), commit, RULES_SHA, hashlib.sha256("\0".join(registered).encode()).hexdigest())
    with _cache_lock:
        hit = _cache.get(key)
    if hit is not None:
        return hit
    entries = intake.tree_entries(repo, commit, clean=True)
    odd = [p for m, k, s, p in entries if (k != "blob" or m not in ("100644", "100755")) and not name_withheld(p)]
    if odd:
        raise intake.IntakeError(f"not regular files (symlink or submodule), so the project cannot be read as a snapshot: {odd[:10]}")
    name, rest = [], []
    for m, k, s, p in entries:
        (name if name_withheld(p) else rest).append((s, p))
    sizes = _sizes(repo, sorted({s for s, _ in rest})) if rest else {}
    large = [p for s, p in rest if sizes[s] > MAX_FILE]
    readable = sorted({s for s, p in rest if sizes[s] <= MAX_FILE})
    verdict = {}                                      # sha -> "binary" | "content" | "ok"
    for chunk in _chunks(readable, sizes):
        for sha, body in _blobs(repo, chunk).items():
            verdict[sha] = "binary" if b"\0" in body[:BINARY_HEAD] else "content" if _holds_secret(body, registered) else "ok"
    kept, binary, content = [], [], []
    for s, p in rest:
        if sizes[s] > MAX_FILE:
            continue
        v = verdict[s]
        (kept if v == "ok" else binary if v == "binary" else content).append(p)
    blob_of = {p: s for s, p in rest}
    kept.sort()
    digest = hashlib.sha256("".join(f"{p}\0{blob_of[p]}\n" for p in kept).encode("utf-8")).hexdigest()
    plan = Plan(commit=commit, kept=tuple(kept), kept_blobs=tuple((p, blob_of[p]) for p in kept), withheld_name=tuple(sorted(p for _, p in name)), withheld_content=tuple(sorted(content)),
                binary=tuple(sorted(binary)), large=tuple(sorted(large)), rules_sha=RULES_SHA, snapshot_sha256=digest)
    with _cache_lock:
        while len(_cache) >= 8:
            _cache.pop(next(iter(_cache)), None)
        _cache[key] = plan
    return plan


def make_source(run_dir, repo, commit, plan):
    """<run_dir>/source holding exactly plan.kept at `commit`; a resume finds it. A leftover source.part from a crash is removed first."""
    if not FULL_SHA.fullmatch(commit or "") or plan.commit != commit:
        raise intake.IntakeError("the plan is for another commit (give the full sha the plan holds)")
    source = Path(run_dir) / "source"
    if not source.is_dir():
        part = Path(run_dir) / "source.part"
        if part.exists():
            shutil.rmtree(part)
        part.mkdir(parents=True)
        intake.write_tree(repo, commit, part, (), only=dict(plan.kept_blobs), clean=True)
        os.replace(part, source)
    return source
