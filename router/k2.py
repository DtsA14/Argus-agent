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


def viewer_repos(cfg):
    """The names in `prd_writer.viewer_repos` (SPEC_PRD_CHECKS_H8_H10): the repositories whose code goes through the Argus viewer's proxy, the only ones whose PRDs get the path and /api checks
    of router/prd.py. None when the key is absent or malformed: then EVERY repository is checked, as before the key existed (fails closed; load_config refuses a malformed key)."""
    try:
        v = (cfg.get("prd_writer") or {}).get("viewer_repos")
    except AttributeError:
        return None
    return list(v) if isinstance(v, list) and all(isinstance(x, str) for x in v) else None


def job_text_only(data, cfg=None):
    """True when a PRD job's own job.json says it is text only (any truthy value in `inputs` or at the top: what `prd approve` also reads). The chat's six plan places and
    each builder ask this one question (the builders also pass the config: the repository name counts too); a job the file cannot answer for is not text only here, and the builders' other gates still stand."""
    if not isinstance(data, dict):
        return False
    inputs = data.get("inputs")
    if (isinstance(inputs, dict) and inputs.get("text_only")) or data.get("text_only"):
        return True
    return cfg is not None and isinstance(inputs, dict) and inputs.get("repo_name") in text_only_repos(cfg)      # a job made before the repository was listed, or edited by hand: the repository's own name says it


def _real(p):
    try:
        return Path(os.path.realpath(os.path.expanduser(str(p))))
    except (OSError, ValueError):
        return None


GIT_ENV_DROP = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_CEILING_DIRECTORIES", "GIT_OBJECT_DIRECTORY", "GIT_NAMESPACE")
_CACHE = {}


def _stamp(p):
    try:
        return os.stat(Path(p) / ".git").st_mtime_ns
    except OSError:
        return None


def _common_dir(p):
    """The real git common dir of a path, or None (no git, not a repository). Git runs with the repository variables of the caller's environment dropped (inside a hook or a
    `rebase -x` GIT_DIR would point every path at one repository). Cached per process on (path, mtime of its .git entry): the chat loads the config on every request."""
    key = (str(p), _stamp(p))
    if key in _CACHE:
        return _CACHE[key]
    env = {k: v for k, v in os.environ.items() if k not in GIT_ENV_DROP}
    try:
        out = subprocess.run(["git", "-C", str(p), "rev-parse", "--git-common-dir"], capture_output=True, text=True, timeout=10, env=env)
    except (OSError, subprocess.SubprocessError):
        return None                                     # not cached: git may come back
    if out.returncode != 0 or not out.stdout.strip():
        got = None
    else:
        d = Path(out.stdout.strip())
        got = _real(d if d.is_absolute() else Path(p) / d)
    if len(_CACHE) > 256:
        _CACHE.clear()
    _CACHE[key] = got
    return got


def argus_roots(cfg):
    """Every path that is Argus: the code root, ~/Argus-agent, and each text-only repo's path (real paths)."""
    roots = {ROOT_REAL, _real("~/Argus-agent")}
    roots |= {_real(v["path"]) for v in text_only_repos(cfg).values()}
    return {r for r in roots if r is not None}


def problems(cfg):
    """[str]: what in the config breaks K2 (empty when it holds)."""
    out = []
    iw = (cfg.get("issue_writer") or {}).get("repos") if isinstance(cfg.get("issue_writer"), dict) else None
    iw = iw if isinstance(iw, dict) else {}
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
    pw = cfg.get("prd_writer") if isinstance(cfg.get("prd_writer"), dict) else {}
    if "viewer_repos" in pw:
        vr = pw["viewer_repos"]
        if not isinstance(vr, list) or not all(isinstance(x, str) for x in vr):
            out.append("prd_writer.viewer_repos must be a list of repository names")
        else:
            for name in vr:
                if name not in iw:
                    out.append(f"prd_writer.viewer_repos names {name!r}, which is not a key of issue_writer.repos")
    envs = (cfg.get("sandbox") or {}).get("environments") if isinstance(cfg.get("sandbox"), dict) else None
    if isinstance(envs, dict) and SENTINEL_ENV in envs:
        out.append(f"sandbox.environments names {SENTINEL_ENV!r}: that name is the text-only sentinel and must not be a real environment")
    return out
