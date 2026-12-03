"""K2 (Atha 2026-11-09, step 1 lifted 2026-12-02; docs/reviews/SPEC_K2_STEP1.md Rev 1): no writer, queue or code job may change Argus. The PRD writer may write TEXT
about Argus (`prd_writer.text_only_repos`); everything after the writer refuses such a PRD. One place for the config-level rules, run by `runner.load_config`:

- no `issue_writer.repos` entry may resolve (realpath) to an Argus checkout (the code root, a text-only repo's path, ~/Argus-agent) or share a git common dir with one;
- a text-only repo is never also an issue_writer repo;
- the sentinel environment name `text-only` is never a key of `sandbox.environments` (a text-only folder must not name a real environment)."""
import os
import subprocess
from pathlib import Path

ROOT_REAL = Path(__file__).resolve().parent.parent
SENTINEL_ENV = "text-only"
REFUSAL = "this PRD is about Argus itself: it is text only; Claude builds it through Atha"


def text_only_repos(cfg):
    """{name: {path, ...}} of `prd_writer.text_only_repos`, or {} (a missing or malformed key is no repo, never a crash)."""
    try:
        r = (cfg.get("prd_writer") or {}).get("text_only_repos") or {}
    except AttributeError:
        return {}
    return {k: v for k, v in r.items() if isinstance(k, str) and isinstance(v, dict) and isinstance(v.get("path"), str)} if isinstance(r, dict) else {}


def _real(p):
    try:
        return Path(os.path.realpath(os.path.expanduser(str(p))))
    except (OSError, ValueError):
        return None


def _common_dir(p):
    try:
        out = subprocess.run(["git", "-C", str(p), "rev-parse", "--git-common-dir"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0 or not out.stdout.strip():
        return None
    d = Path(out.stdout.strip())
    return _real(d if d.is_absolute() else Path(p) / d)


def argus_roots(cfg):
    """Every path that is Argus: the code root, ~/Argus-agent, and each text-only repo's path (real paths)."""
    roots = {ROOT_REAL, _real("~/Argus-agent")}
    roots |= {_real(v["path"]) for v in text_only_repos(cfg).values()}
    return {r for r in roots if r is not None}


def problems(cfg):
    """[str]: what in the config breaks K2 (empty when it holds)."""
    out = []
    iw = (cfg.get("issue_writer") or {}).get("repos") or {}
    to = text_only_repos(cfg)
    for name in sorted(set(iw) & set(to)):
        out.append(f"{name!r} is in issue_writer.repos and in prd_writer.text_only_repos: a text-only repository is never one the writers may change")
    roots = argus_roots(cfg)
    commons = {c for c in (_common_dir(r) for r in roots) if c is not None}
    for name, r in sorted(iw.items(), key=lambda kv: str(kv[0])):
        p = _real(r.get("path")) if isinstance(r, dict) else None
        if p is None:
            continue
        if any(p == a or a in p.parents or p in a.parents for a in roots):
            out.append(f"issue_writer.repos.{name} resolves to Argus ({p}): K2, no writer changes Argus")
            continue
        c = _common_dir(p)
        if c is not None and c in commons:
            out.append(f"issue_writer.repos.{name} shares its git directory with Argus ({c}): K2, no writer changes Argus")
    envs = ((cfg.get("sandbox") or {}).get("environments") or {})
    if isinstance(envs, dict) and SENTINEL_ENV in envs:
        out.append(f"sandbox.environments names {SENTINEL_ENV!r}: that name is the text-only sentinel and must not be a real environment")
    return out
