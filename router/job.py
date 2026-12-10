"""Router v0 (docs/reviews/SPEC_ROUTER_V0.md): a code task as one resumable job.

  argus code     a new job: intake of the target repository at a commit, then the drafter            -> AWAITING_APPROVAL
                 with --research, first the research stage r1 (read-only, ReadDocs) -> AWAITING_RESEARCH_REVIEW
  argus research-ok  the reviewer accepts the handoff they saw (its sha); the drafter gets it in its issue
  argus approve  the human approves the draft they saw (its sha), then the agent and the review package -> REVIEW_READY
  argus reject / redraft / resume / status
  argus judge    advice on a finished job: another model says PASS or BLOCK; the job is not changed (SPEC_JUDGE)
  argus applied  the human applied the review package's patch in a commit of the target repository        -> APPLIED
  argus apply    the same, done by the command (router/apply.py, SPEC_ARGUS_APPLY): the patch, one commit, then APPLIED
                 (reject also closes a review package that will not be applied)                           -> REJECTED
  argus retry    the agent again on the approved contract (a new stage, told how the previous one ended)

A job lives in jobs/<id>/: job.json (state, inputs, stages, approval, the human's decisions with their times), its own
root (root/fixtures/...: the intake, the approved task and contract, never the Argus checkout's fixtures) and the stage
runs (runs/<id>-d1, -d2, ..., -a1). The router calls no model itself: every model call is a stage run's (run_drafter,
run_code_task), with their reservations and ledgers.

Money: a job has one cap. Before a stage starts, its cap is min(the stage's cap, the job cap minus everything the
stages' ledgers show spent, calls cut off by a crash at their worst case); a stage that cannot fund one attempt is not
started (BLOCKED). The cap is recorded in job.json when the stage starts and a resume uses that number: the run already
counts its own spend from its ledger, so recomputing it from what is left of the job would count that spend twice.

Concurrency: every command that changes a job holds an exclusive flock on jobs/<id>/.lock for as long as it runs,
stage included; a second one is refused at once, before it changes anything. status only reads.

Approval is bound to the draft the human saw: status shows the draft's sha256, approve must be given it, shows it again
with the writable files and validations before [y/N], and refuses a draft that differs; the contract sha it approves
is recorded and the agent's stage refuses a contract that differs from it.
"""
import copy
import hashlib
import json
import os
import re
import secrets
import shlex
import stat
import unicodedata
import subprocess
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from acceptance import changed as ch
from acceptance import contract as ct
from acceptance import draft as dr
from acceptance import intake
from acceptance import leaks, repro
from harness import redact
from harness.redact import scrub_value
from harness.events import parse_lines
from harness.llm import reconcile_ledger, to_nano
from codetask import examples as exl
from router import example_gate as eg
from tools.web import problem as web_problem

ROOT = Path(__file__).resolve().parent.parent
JOBS = ROOT / "jobs"
BASE, TASK = "base", "task"                 # the intake and the task inside a job's own root

NEW, DRAFTING, DRAFT_FAILED, AWAITING_APPROVAL = "NEW", "DRAFTING", "DRAFT_FAILED", "AWAITING_APPROVAL"
AGENT_RUNNING, AGENT_FAILED, REVIEW_READY, REVIEW_INVALID = "AGENT_RUNNING", "AGENT_FAILED", "REVIEW_READY", "REVIEW_INVALID"
REJECTED, BLOCKED, ABANDONED, APPLIED = "REJECTED", "BLOCKED", "ABANDONED", "APPLIED"
# SPEC_RESEARCH_STAGE: the research stage r1 before the drafter (argus code --research)
RESEARCHING, AWAITING_RESEARCH_REVIEW = "RESEARCHING", "AWAITING_RESEARCH_REVIEW"
RESEARCH_INCONCLUSIVE, RESEARCH_FAILED = "RESEARCH_INCONCLUSIVE", "RESEARCH_FAILED"
LEGAL = {(NEW, DRAFTING), (NEW, BLOCKED),
         (NEW, RESEARCHING), (RESEARCHING, AWAITING_RESEARCH_REVIEW), (RESEARCHING, RESEARCH_INCONCLUSIVE),
         (RESEARCHING, RESEARCH_FAILED), (RESEARCHING, BLOCKED),
         (AWAITING_RESEARCH_REVIEW, DRAFTING), (AWAITING_RESEARCH_REVIEW, REJECTED), (AWAITING_RESEARCH_REVIEW, BLOCKED),
         (DRAFTING, AWAITING_APPROVAL), (DRAFTING, DRAFT_FAILED), (DRAFTING, BLOCKED),
         (DRAFT_FAILED, DRAFTING), (DRAFT_FAILED, REJECTED), (DRAFT_FAILED, BLOCKED),
         (DRAFT_FAILED, AGENT_RUNNING),           # an accepted draft stays approvable after a failed redraft
         (AWAITING_APPROVAL, AGENT_RUNNING), (AWAITING_APPROVAL, REJECTED), (AWAITING_APPROVAL, DRAFTING),
         (AWAITING_APPROVAL, BLOCKED),
         (AGENT_RUNNING, REVIEW_READY), (AGENT_RUNNING, REVIEW_INVALID), (AGENT_RUNNING, AGENT_FAILED),
         (AGENT_RUNNING, BLOCKED),
         (AGENT_FAILED, AGENT_RUNNING), (AGENT_FAILED, BLOCKED),
         (AGENT_FAILED, DRAFTING),                 # a draft whose own tests the agent reported as unpassable is redrafted (draft_test_conflict)
         (REVIEW_READY, APPLIED), (REVIEW_READY, REJECTED), (REVIEW_INVALID, REJECTED)} | \
        {(s, ABANDONED) for s in (NEW, DRAFTING, DRAFT_FAILED, AWAITING_APPROVAL, AGENT_RUNNING, AGENT_FAILED, BLOCKED,
                                  RESEARCHING, AWAITING_RESEARCH_REVIEW, RESEARCH_INCONCLUSIVE, RESEARCH_FAILED)}
JOB_ID = re.compile(r"^j[0-9a-z_]{1,40}$")
KEY_SHAPE = {"anthropic": "sk-ant-"}
KEY_NAMED = re.compile(r"^([a-z][a-z0-9_]*)=(.+)$")       # --key-file PROVIDER=PATH
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)?|\x1b[@-_]?")


def clean(text):
    """Text as it may be printed to a terminal (docs/reviews/SPEC_ROUTER_STATUS.md 2.4): parts of what the router prints
    come from a model (criteria, test nodes, writable paths, stop reasons), and a control character or an ANSI escape
    in them could garble or fake the screen. Escapes are dropped whole, every other control character becomes a space."""
    return "".join(" " if unicodedata.category(c) == "Cc" else c for c in ANSI.sub("", str(text)))


class Refused(Exception):
    """A command that cannot run; nothing was changed."""


class JobBusy(Refused):
    pass


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Deps:
    """What a command needs from outside: the human (confirm, key, tty) and, in tests, models and the sandbox."""

    def __init__(self, *, confirm=None, get_key=None, isatty=None, models=None, validate=None, preflight=None,
                 env_preflight=None, clock=now, echo=print, red=None, key_file=None, assume_yes=False,
                 key_forbidden=(ROOT,), web_spawn=None, conflict_red=None, example_runner=None):
        import getpass
        import sys
        self.confirm = confirm or (lambda text: input(text + "\nLanjut? [y/N] ").strip().lower() == "y")
        self.get_key = get_key or (lambda: getpass.getpass("Type or paste the API key, then Enter (not shown): "))
        self.isatty = isatty or (lambda: sys.stdin.isatty())
        self.models, self.validate, self.preflight, self.env_preflight = models, validate, preflight, env_preflight
        self.clock, self.echo, self.red = clock, echo, red        # red: the W2a red check, injected by tests
        # docs/reviews/SPEC_ROUTER_KEY_FILE.md: the key from a 0600 file outside every repository (--key-file), and,
        # only with it, the [y/N] answered by the human in chat (--yes)
        self.key_file, self.assume_yes, self.key_forbidden = key_file, assume_yes, tuple(key_forbidden)
        self.web_spawn = web_spawn                 # ReadDocs's downloader, injected by tests (default: a child process)
        self.conflict_red = conflict_red           # SPEC_REPORT_CONFLICT's red check, injected by tests (default: the sandbox)
        self.example_runner = example_runner       # SPEC_EXAMPLE_GATE: (tree, sandbox cfg) -> (runner, root), injected by tests


# ---- the job file and its lock -----------------------------------------------------------------------------------

class Job:
    def __init__(self, path):
        self.dir = Path(path)
        self.file = self.dir / "job.json"
        self.root = self.dir / "root"
        self.runs = self.dir / "runs"
        self.data = json.loads(self.file.read_text(encoding="utf-8")) if self.file.exists() else None

    @property
    def id(self):
        return self.data["job"]

    def save(self):
        tmp = self.file.with_name(".job.json.part")
        tmp.write_text(json.dumps(scrub_value(self.data), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")   # no key value on disk
        os.replace(tmp, self.file)

    def move(self, new, deps, **why):
        old = self.data["state"]
        if self.data.get("kind") == "research":         # SPEC_RESEARCH_JOB: its own states (router/research.py)
            from router.research import LEGAL as legal
        elif self.data.get("kind") == "issue":          # SPEC_ISSUE_WRITER: its own states (router/issue.py)
            from router.issue import LEGAL as legal
        elif self.data.get("kind") == "prd":            # SPEC_PRD_WRITER: its own states (router/prd_job.py)
            from router.prd_job import LEGAL as legal
        elif self.data.get("kind") == "manager":        # SPEC_CHAT_MANAGER_P1: a chat session (router/manager_job.py)
            from router.manager_job import LEGAL as legal
        elif self.data.get("kind") == "env":            # SPEC_CHAT_PACKAGES: a request for new npm packages (router/env_job.py)
            from router.env_job import LEGAL as legal
        elif self.data.get("kind") == "project_research":   # SPEC_PROJECT_RESEARCH: a question about a project (router/project_research.py)
            from router.project_research import LEGAL as legal
        else:
            legal = LEGAL
        if (old, new) not in legal:
            raise Refused(f"job {self.id}: {old} -> {new} is not a legal transition")
        self.data["state"] = new
        self.note(deps, "state", old=old, new=new, **why)

    def note(self, deps, what, **detail):
        self.data.setdefault("log", []).append({"at": deps.clock(), "what": what, **detail})
        self.save()

    @contextmanager
    def lock(self):
        """An exclusive lock for a command that changes the job; refused at once if another command holds it."""
        import fcntl
        self.dir.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.dir / ".lock", os.O_RDWR | os.O_CREAT, 0o644)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise JobBusy(f"job {self.dir.name} is in use by another command (it runs a stage or changes the job); "
                              "nothing was changed") from None
            self.data = json.loads(self.file.read_text(encoding="utf-8")) if self.file.exists() else None
            yield self
        finally:
            os.close(fd)                 # also releases the lock; a crashed process releases it the same way


def open_job(job_id, jobs_dir=JOBS):
    if not JOB_ID.match(job_id or ""):
        raise Refused(f"{job_id!r} is not a job id")
    job = Job(Path(jobs_dir) / job_id)
    if job.data is None:
        raise Refused(f"no job {job_id!r} in {jobs_dir}")
    return job


# ---- money -------------------------------------------------------------------------------------------------------

def runs_spent_nano(runs, stages):
    """What the given stage runs have spent, from their ledgers (cut-off calls at their worst case). Read only: an
    EventLog would repair a log's cut last line, and a stage may be writing that log at this moment. A run is counted
    only as a stage of the job: the router records a stage before its run starts, so no run of a job is left out.
    (Router pilot #2's thinking agent; it replaces pilot #1's agent change that also counted unrecorded run
    directories, so status and list could differ. Atha, 2026-10-23.)"""
    total = 0
    for stage in (stages or {}).values():
        log = Path(runs) / stage["run_id"] / "events.jsonl"
        if log.exists():
            total += reconcile_ledger(parse_lines(log.read_text(encoding="utf-8")))[1]["usd_nano"]
    return total


def spent_nano(job):
    """Everything the job's stage runs have spent: the number status, list and the job cap all use."""
    return runs_spent_nano(job.runs, job.data.get("stages"))


def left_usd(job):
    return (to_nano(job.data["max_usd"]) - spent_nano(job)) / 1e9


def _set(cfg, dotted, value):
    node = cfg
    *path, last = dotted.split(".")
    for k in path:
        node = node[k]
    node[last] = value


def stage_config(cfg, cap):
    """The config a stage runs with: the router's overrides, and the stage's cap as the run's budget.max_usd."""
    out = copy.deepcopy(cfg)
    for k, v in ((cfg.get("router") or {}).get("overrides") or {}).items():
        _set(out, k, v)
    out["budget"]["max_usd"] = cap
    return out


def check_problem(name, image, root=None):
    """Why environment `name` may not be used with `image`, or None (docs/reviews/SPEC_ENV_FROM_PYTHON_IMAGE.md 2.3): an
    environment defined in environments/NAME/ needs a passing scripts/check_env_image.py record for exactly that image.
    An environment without a definition there (argus, sympy) is not subject to it."""
    root = ROOT if root is None else root
    if not (Path(root) / "environments" / name).is_dir():
        return None
    rec = Path(root) / f".sandbox_image_{name}.check.json"
    try:
        r = json.loads(rec.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return f"sandbox environment {name!r} has not been checked: run scripts/check_env_image.py {name}"
    if not isinstance(r, dict) or r.get("result") != "pass" or r.get("environment") != name:
        return f"sandbox environment {name!r} did not pass its check ({rec.name})"
    if r.get("image") != image:
        return (f"sandbox environment {name!r} was checked with image {r.get('image')}, not {image}: run "
                f"scripts/check_env_image.py {name} again")
    lock = Path(root) / "environments" / name / "package-lock.json"
    if lock.is_file():                       # SPEC_CHAT_PACKAGES S3: a Node environment's image was built from one lock; a different lock under the same name is not that image
        try:
            meta = json.loads((Path(root) / f".sandbox_image_{name}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return f"sandbox environment {name!r} has no readable build metadata (.sandbox_image_{name}.json): build it again"
        want = meta.get("lock_sha256") if isinstance(meta, dict) else None
        if not isinstance(want, str) or not re.fullmatch(r"[0-9a-f]{64}", want):
            return f"sandbox environment {name!r}: the build metadata names no lock hash: build it again"
        if meta.get("image") != image:
            return f"sandbox environment {name!r}: the build metadata is of image {meta.get('image')}, not {image}: build it again"
        try:
            have = hashlib.sha256(lock.read_bytes()).hexdigest()
        except OSError:
            return f"sandbox environment {name!r}: environments/{name}/package-lock.json cannot be read"
        if have != want:
            return f"sandbox environment {name!r}: environments/{name}/package-lock.json is not the lock its image was built from: build it again"
    return None


def environment_pin(cfg, name, root=None):
    """(image id, problem) of sandbox environment `name` as this config resolves it now (SPEC_SWE_PILOT 2.1, K4): an
    unknown name or one without an image is a problem, never another environment's or the default image; so is an
    environment from environments/ whose image has not passed its check (SPEC_ENV_FROM_PYTHON_IMAGE)."""
    from tools import sandbox as sb
    image, problem = sb.pinned_image(cfg.get("sandbox") or {}, name, ROOT if root is None else root)
    if problem:
        return None, problem
    if not image:
        return None, (f"sandbox environment {name!r} has no image (sandbox.environments.{name}.image, "
                      f"ARGUS_SANDBOX_IMAGE_{name.upper()} or .sandbox_image_{name}); it never falls back to another image")
    problem = check_problem(name, image, root)
    if problem:
        return None, problem
    return image, None


def environment_changed(job, cfg):
    """Why the job's pinned environment image is not the one this config resolves now, or None. A job from before
    --environment pins nothing (it ran on argus, as it always did)."""
    name = job.data["inputs"].get("environment")
    if name is None:
        return None
    now, problem = environment_pin(cfg, name)
    was = job.data.get("environment_image")
    if now == was:
        return None
    return (f"the image of sandbox environment {name!r} changed since the job started (was {was}, now "
            f"{now or problem}); an image is not rebuilt identically, so this job cannot continue: "
            f'argus abandon {job.id} "<why>"')


def _check_environment(job, cfg):
    why = environment_changed(job, cfg)
    if why:
        raise Refused(f"job {job.id}: {why}; nothing was changed")


def job_config(job, cfg):
    """The config of a job's stages: its drafter writes validations for the job's environment (SPEC_SWE_PILOT 2.1)."""
    name = job.data["inputs"].get("environment")
    if name is None:
        return cfg
    out = copy.deepcopy(cfg)
    out["drafter"]["environment"] = name
    return out


def draft_sha(path):
    return draft_sha_of(json.loads(Path(path).read_text(encoding="utf-8")))


def draft_sha_of(draft):
    """The sha a draft is approved and staged by: sha256 of its canonical form."""
    return hashlib.sha256(ct.canonical(draft).encode()).hexdigest()


# ---- live stages: the human confirms, then types the key -----------------------------------------------------------

def _needs_key(cfg, roles, providers=()):
    """[(provider, key env var, kind, key prefix)] the roles' models and the extra providers (a web provider) need, one
    per env var. The prefix is the provider's key_prefix, else the kind's (KEY_SHAPE)."""
    from models.registry import ModelRef
    names = [ModelRef.parse(cfg["roles"][role]["model"]).provider for role in roles] + list(providers)
    out = {}
    for name in names:
        prov = (cfg.get("providers") or {}).get(name) or {}
        if prov.get("kind") != "fake":
            env = prov.get("api_key_env")
            out.setdefault(env, (name, env, prov.get("kind"), prov.get("key_prefix") or KEY_SHAPE.get(prov.get("kind"))))
    return sorted(out.values(), key=lambda k: (k[0], str(k[1])))


def key_files(value):
    """--key-file as given: one PATH (the old form, one key), or NAME=PATH per provider -> {provider: PATH}. Mixing
    both forms, or naming a provider twice, is refused."""
    if value is None or isinstance(value, (str, os.PathLike, dict)):
        return value
    items = list(value)
    if len(items) == 1 and not KEY_NAMED.match(items[0]):
        return items[0]
    out = {}
    for item in items:
        m = KEY_NAMED.match(item)
        if not m:
            raise Refused(f"--key-file {item!r}: with more than one key file give each as PROVIDER=PATH")
        if m.group(1) in out:
            raise Refused(f"--key-file names provider {m.group(1)!r} twice")
        out[m.group(1)] = m.group(2)
    return out


PROVIDER_KEY_ENV = "ARGUS_KEY_FILE_"        # + the provider's name in capitals: SPEC_PROVIDER_KEY_ENV


def provider_key_files(files, keys, environ):
    """SPEC_PROVIDER_KEY_ENV: the chat gives every stage ONE key file (the old form). A stage whose models are of another provider than that file's key (the drafter on Gemini, the coder on
    OpenRouter), or of several, would be refused. A provider's own file may be named in the environment of the process, ARGUS_KEY_FILE_<PROVIDER>: for each provider the stage needs that has one, that file is
    its key file; the single path then serves the one provider left, if exactly one is. Anything else is as given (the later refusals stand). The named form (PROVIDER=PATH) is exact and never changed."""
    if not files or isinstance(files, dict):
        return files
    over = {name: environ[PROVIDER_KEY_ENV + name.upper()] for name, *_ in keys if environ.get(PROVIDER_KEY_ENV + name.upper())}
    if not over:
        return files
    rest = [name for name, *_ in keys if name not in over]
    if len(rest) > 1:
        return files
    return {**over, **({rest[0]: files} if rest else {})}


def _peak_lines(deps, cfg, roles):
    """SPEC_PEAK_EDGES P3: a warning per provider of the stage's models at (or within 30 minutes of) its peak price.
    Only shown: it neither refuses nor delays the stage."""
    from models.pricing import WindowError, peak_line
    from models.registry import ModelRef, price_for, window_for
    try:
        now = datetime.strptime(deps.clock(), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        now = datetime.now(timezone.utc)
    lines = []
    for ref in sorted({ModelRef.parse(cfg["roles"][role]["model"]) for role in roles}, key=str):
        try:
            line = peak_line(ref.provider, price_for(cfg, ref), window_for(cfg, ref.provider), now)
        except WindowError:                             # shown only: the stage's own LLMCaller refuses a bad window
            line = f"peak: the {ref.provider} peak window in the config cannot be read; the stage will refuse to call it"
        if line and line not in lines:
            lines.append(line)
    return lines


def read_key_file(path, forbidden):
    """The key in a file the router may use (SPEC_ROUTER_KEY_FILE.md K2): a regular file (no symlink) of this user,
    readable by nobody else, outside every forbidden directory (repositories, jobs/). One newline at the end is
    dropped. A refusal never shows the file's content."""
    p = Path(path).expanduser()
    try:
        st = os.lstat(p)
    except OSError as e:
        raise Refused(f"--key-file {p} cannot be read: {e.strerror}") from None
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
        raise Refused(f"--key-file {p} is not a regular file")
    if st.st_uid != os.getuid():
        raise Refused(f"--key-file {p} is not owned by you")
    if st.st_mode & 0o077:
        raise Refused(f"--key-file {p} can be read by others (mode {oct(st.st_mode & 0o777)}): chmod 600 it")
    real = p.resolve()
    for root in forbidden:
        r = Path(root).expanduser().resolve()
        if real == r or r in real.parents:
            raise Refused(f"--key-file {p} is inside {r}: keep the key outside every repository and jobs/")
    try:
        data = p.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        raise Refused(f"--key-file {p} cannot be read as text") from None
    return data[:-1] if data.endswith("\n") else data


@contextmanager
def live(deps, cfg, roles, text, job=None, providers=()):
    """Confirm, then take each key the stage's real models (and `providers`, e.g. a web provider) need (never an
    argument, never written, unset after). A key is typed in a terminal, or read from deps.key_file: one PATH for a
    stage that needs one key, or {provider: PATH} naming exactly the providers that need one. Only with key files may
    deps.assume_yes replace the [y/N] (the human approved this run in chat), and the limits are then still printed and
    noted in the job."""
    keys = _needs_key(cfg, roles, providers)
    files = provider_key_files(key_files(deps.key_file), keys, os.environ)
    if deps.assume_yes and not files:
        raise Refused("--yes needs --key-file: without a key file the run is confirmed in the terminal")
    if keys and not files and not deps.isatty():
        raise Refused("a live stage needs a terminal: the key is typed, never passed (or use --key-file)")
    if files and not isinstance(files, dict) and len(keys) > 1:
        raise Refused(f"--key-file holds one key; this stage needs {len(keys)} ({', '.join(k[0] for k in keys)}): give "
                      "each as --key-file PROVIDER=PATH")
    if isinstance(files, dict):
        need = {k[0] for k in keys}
        if set(files) != need:
            raise Refused(f"--key-file names {sorted(files)}; this stage needs a key for {sorted(need)}")
    if len(keys) > 1:
        text = "\n".join([text, "keys taken: " + ", ".join(f"{k[0]} ({k[1]})" for k in keys)])
    text = "\n".join([text, *_peak_lines(deps, cfg, roles)])
    # SPEC_ROUTER_STATUS.md 2.1: the human's decisions and their times, for the supervision measure
    if job is not None:
        job.note(deps, "limits_shown", screen=text)
    if deps.assume_yes:
        deps.echo(text + "\n(--yes: approved in chat; no [y/N] asked)")
        if job is not None:
            job.note(deps, "confirmed_by_flag", screen=text)
    else:
        ok = deps.confirm(text)
        if job is not None:
            job.note(deps, "confirmed" if ok else "not_confirmed")
        if not ok:
            raise Refused("not confirmed; nothing was started")
    forbidden = list(deps.key_forbidden) + ([job.dir.parent, *([job.data["inputs"]["repo"]] if job.data["inputs"].get("repo")
                                                               else [])] if job is not None else [])
    set_vars = []
    try:
        for name, var, kind, shape in keys:
            if files:
                path = files[name] if isinstance(files, dict) else files
                key = read_key_file(path, forbidden)
                if job is not None:
                    job.note(deps, "key_from_file", provider=name, path=str(Path(path).expanduser()))
            else:
                if len(keys) > 1:
                    deps.echo(f"key for {name} ({var}):")
                key = deps.get_key() or ""
            if not key:
                raise Refused("the key is empty; nothing was started")
            if re.search(r"\s", key):
                raise Refused("the key contains whitespace (pasted twice?); nothing was started")
            redact.register(key)              # from here on no key value is written to a log, a job file or the terminal
            if shape and (not key.startswith(shape) or key[len(shape):].find(shape) != -1):
                raise Refused(f"the key does not look like one {name} key; nothing was started")
            # a key that looks like another provider's (files swapped, keys typed in the wrong order) never goes out
            other = [n for n, pc in (cfg.get("providers") or {}).items() if n != name and pc.get("key_prefix")
                     and pc["key_prefix"] != shape and not (shape or "").startswith(pc["key_prefix"])
                     and key.startswith(pc["key_prefix"])]
            if other:
                raise Refused(f"the key for {name} looks like a {other[0]} key (swapped?); nothing was started")
            if not deps.key_file and job is not None:
                job.note(deps, "key_typed")             # only when: never the key, its length or its prefix
            os.environ[var] = key
            set_vars.append(var)
        if keys:
            os.environ["ARGUS_LIVE"] = "1"
        yield bool(keys)
    finally:
        for var in set_vars + (["ARGUS_LIVE"] if keys else []):
            os.environ.pop(var, None)


def _limits_text(job, title, lines):
    spent = spent_nano(job) / 1e9
    return "\n".join([f"== {title} (job {job.id}) ==", *map(clean, lines),
                      f"job cap ${job.data['max_usd']:.2f}; spent ${spent:.4f}; left ${job.data['max_usd'] - spent:.4f}"])


# ---- commands ----------------------------------------------------------------------------------------------------

def running(job, what, run_id):
    """What the human sees while a stage runs (it prints nothing else): how long, and how to continue if it stops."""
    return (f"{what} running in {run_id} (usually 1-3 minutes; it prints nothing until it ends). Do not start "
            f"another job for this task: if this stops or the terminal closes, continue it with `argus resume {job.id}`.")


def new_job_id():
    return "j" + datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S") + "_" + secrets.token_hex(2)


def start_code(*, repo, commit, issue, cfg, deps, exclude=(), max_usd=None, jobs_dir=JOBS, job_id=None,
               environment=None, research=False, from_research=None, research_items=None, note=None, note_by=None, via=None, from_findings=None):
    """A new job: intake, then the first drafter stage. Returns the job. via: where the start was decided (recorded with the actor on `created`). environment: the sandbox environment its
    validations run in, with the image it resolves to now pinned for the whole job; None is the job as before
    (the drafter's configured environment, nothing pinned). research: the human grants the research stage r1 and its
    ReadDocs (SPEC_RESEARCH_STAGE); r1 runs instead of the drafter, which starts at research-ok. from_research: a
    finished research job in jobs_dir whose SUPPORTED items (research_items: some of them) are frozen into the job as
    its research context (SPEC_FROM_RESEARCH), for the drafter and the agent's contract. note, note_by: findings of the patch readers on a
    rejected attempt of this same issue (`argus queue retry`), given to the first drafter as data, not a human's note."""
    if via is not None and via not in VIA:
        raise Refused(f"via {via!r} is not one of {', '.join(VIA)}; nothing was started")
    if not isinstance(issue, str) or not issue.strip():
        raise Refused("the issue is empty")
    if from_findings is not None and not (isinstance(from_findings, list) and 0 < len(from_findings) <= 5 and all(
            isinstance(x, dict) and isinstance(x.get("id"), str) and isinstance(x.get("sha256"), str) and re.fullmatch(r"[0-9a-f]{64}", x["sha256"]) for x in from_findings)):
        raise Refused("from_findings is a list of 1 to 5 {id, sha256}; no job was created")           # SPEC_FINDINGS_INBOX: the findings this issue was made from, frozen with the job
    context = None
    if from_research is not None:
        from research.context import ContextError, build
        if research:
            raise Refused("--from-research and --research cannot be used together; no job was created")
        if not JOB_ID.match(str(from_research)):
            raise Refused(f"{from_research!r} is not a job id; no job was created")
        try:
            context = build(Path(jobs_dir) / from_research, research_items)
        except ContextError as e:
            raise Refused(f"{e}; no job was created") from e
    elif research_items is not None:
        raise Refused("--items needs --from-research; no job was created")
    if research:
        w = cfg.get("web") or {}
        if environment not in (w.get("environments") or []) or not w.get("hosts") or not w.get("limits"):
            raise Refused(f"--research needs --environment, one of web.environments ({', '.join(w.get('environments') or [])}); "
                          "no job was created")
    image = None
    if environment is not None:
        image, problem = environment_pin(cfg, environment)
        if problem:
            raise Refused(f"{problem}; no job was created")
    # SPEC_PROTECTED_FILES: the repository's .argus/protected at the commit, read before any job exists so a broken
    # list (or a missing one where the environment requires it) creates none; the intake then takes this same commit.
    # A commit that does not resolve is left to the intake, which blocks the job as before.
    try:
        full = intake.git(repo, "rev-parse", "--verify", f"{commit}^{{commit}}").decode().strip()
    except intake.IntakeError:
        full = None
    if full is not None:
        try:
            protected = intake.read_protected(repo, full)
        except intake.IntakeError as e:
            raise Refused(f"{e}; no job was created") from e
        env_cfg = ((cfg.get("sandbox") or {}).get("environments") or {}).get(environment) or {}
        if protected is None and env_cfg.get("protected_required"):
            raise Refused(f"sandbox environment {environment!r} requires {intake.PROTECTED_FILE} in the commit "
                          f"(SPEC_PROTECTED_FILES K2), and {full[:12]} has none; no job was created")
    job_id = job_id or new_job_id()
    if not JOB_ID.match(job_id):
        raise Refused(f"{job_id!r} is not a job id")
    job = Job(Path(jobs_dir) / job_id)
    if job.file.exists():
        raise Refused(f"job {job_id} already exists")
    router = cfg.get("router") or {}
    # SPEC_RESEARCH_STAGE: the research stage is paid on top of the job cap sized for drafter + agent, not from it
    cap = float(max_usd if max_usd is not None else router.get("job_max_usd", 1.0)
                + (router.get("research_max_usd", 0.30) if research else 0))
    if not cap > 0:
        raise Refused("the job cap must be positive")
    with job.lock():
        job.data = {"job": job_id, "kind": "code", "state": NEW, "created_at": deps.clock(), "max_usd": cap,
                    "inputs": {"repo": str(Path(repo).resolve()), "commit": commit, "issue": issue.strip(),
                               "exclude": list(exclude), **({"environment": environment} if environment else {}),
                               **({"research": context[1]} if context else {}), **({"from_findings": from_findings} if from_findings else {})},
                    **({"environment_image": image} if environment else {}),
                    "stages": {}, "approval": None, "log": []}
        if context:                                 # SPEC_FROM_RESEARCH 3: frozen with the job, before any stage
            tmp = job.dir / (RESEARCH_CONTEXT + ".tmp")     # the exact bytes whose sha was recorded, atomically
            tmp.write_bytes(context[0].encode("utf-8"))
            os.replace(tmp, job.dir / RESEARCH_CONTEXT)
        job.note(deps, "created", by=os.environ.get("USER"), **({"via": via, "actor": actor(via)} if via else {}))
        try:
            rec = (intake.intake(repo, full, BASE, exclude=exclude, root=job.root, protected=protected) if full
                   else intake.intake(repo, commit, BASE, exclude=exclude, root=job.root))
        except intake.IntakeError as e:
            job.move(BLOCKED, deps, reason=f"intake: {e}")
            raise Refused(f"intake failed: {e}") from e
        job.data["intake"] = {k: rec[k] for k in ("commit", "tree", "files", "snapshot_sha256")}
        job.data["protected_repo"] = rec.get("protected")           # SPEC_PROTECTED_FILES P2: the list, frozen
        job.note(deps, "intaken", files=rec["files"])
        _repro(job, cfg, deps)
        _example_gate(job, cfg, deps)           # SPEC_EXAMPLE_GATE 4(2): a wrong example BLOCKS the job before any drafter money
        if research:
            _research(job, cfg, deps)
        else:
            _draft(job, cfg, deps, 1, note=note, note_by=note_by)
    return job


REPRO = "repro.json"


def _repro(job, cfg, deps):
    """SPEC_REPRO_V0 R1: the issue's python examples run on a copy of the base tree and the result is kept with the job.
    Display only: nothing here can refuse, block or change the job, and any error leaves no file."""
    try:
        name = job.data["inputs"].get("environment")
        scfg = {**(cfg.get("sandbox") or {}), **({"environment": name} if name else {})}
        issue = job.data["inputs"]["issue"]
        found = repro.run(job.root / "fixtures" / "repos" / BASE, issue, scfg)
        repro.store(job.dir / REPRO, issue, job.data["intake"]["snapshot_sha256"], found)
    except Exception:
        found = None
        try:
            repro.store(job.dir / REPRO, job.data["inputs"]["issue"], job.data["intake"]["snapshot_sha256"], None)
        except Exception:
            pass
    try:                                    # the event is separate: a failure here never replaces a stored result
        job.note(deps, "repro", blocks=None if found is None else len(found),
                 statuses=None if found is None else [r["status"] for r in found])    # None: it could not run
    except Exception:
        pass


def repro_lines(job):
    """The approve/status line for the stored example run, checked against the issue and base it was made for (a job from
    before this existed has no file and no line)."""
    try:
        if not (job.dir / REPRO).exists():
            return []
        found = repro.load(job.dir / REPRO, job.data["inputs"]["issue"], job.data["intake"]["snapshot_sha256"])
        return [repro.line(found)]
    except Exception:
        return []


def repro_patched_file(job, sid):
    return job.dir / f"repro_patched_{sid}.json"


def _repro_patched(job, sid, out, cfg, deps):
    """SPEC_REPRO_PATCHED: the issue's python examples run again on the base tree with the review package's patch applied.
    Display only, like _repro: nothing here can refuse, block or change the job, and any error leaves "not run"."""
    try:
        issue = job.data["inputs"]["issue"]
        path = repro_patched_file(job, sid)
        patch = Path(out["dir"]) / "changes.patch"
        sha = repro.patch_sha(patch)
        if not out["valid"]:
            repro.store_patched(path, issue, sha, skipped="review package invalid")
            return
        repro.store_patched(path, issue, sha)                    # the marker: a run cut off reads "not run (error)"
        name = job.data["inputs"].get("environment")
        scfg = {**(cfg.get("sandbox") or {}), **({"environment": name} if name else {})}
        found = repro.run_patched(job.root / "fixtures" / "repos" / BASE, patch, issue, scfg)
        repro.store_patched(path, issue, sha, results=found)
    except Exception:
        found = None
    try:
        job.note(deps, "repro_patched", sid=sid, statuses=None if found is None else [r["status"] for r in found])
    except Exception:
        pass


def repro_patched_lines(job):
    """The status line for the stage under review, checked against the issue and the patch on disk now."""
    try:
        sid, st = last_agent(job)
        rv = (st or {}).get("review")
        if not rv:
            return []
        issue = job.data["inputs"]["issue"]
        state = repro.load_patched(repro_patched_file(job, sid), issue, repro.patch_sha(Path(rv["dir"]) / "changes.patch"))
        base = repro.load(job.dir / REPRO, issue, job.data["intake"]["snapshot_sha256"])
        line = repro.patched_line(base, state)
        return [line] if line else []
    except Exception:
        return []


# ---- the example gate (docs/reviews/SPEC_EXAMPLE_GATE.md 4(2), 4(3); router/example_gate.py) --------------------------

def example_runner(job, cfg, deps, tree, n):
    """(runner, root) for n examples on `tree`: the sandbox with the tree read-only at /workspace (no network), one container
    per pass with the time n examples need; tests inject deps.example_runner."""
    name = job.data["inputs"].get("environment")
    scfg = {**(cfg.get("sandbox") or {}), **({"environment": name} if name else {}), "timeout_s": exl.pass_timeout_s(n)}
    if deps.example_runner:
        return deps.example_runner(tree, scfg)
    return eg.sandbox_runner(tree, scfg)


def _example_gate(job, cfg, deps):
    """The issue's examples run on the base tree before the drafter (a `same` that is wrong, a `whatif` whose override changes
    nothing, an `after` that already passes). A problem BLOCKS the job; an unavailable sandbox BLOCKS it as sandbox_unavailable,
    never as a verdict on the examples. An issue without the block is not touched."""
    present, examples, problems = eg.extract(job.data["inputs"]["issue"])
    if not present:
        return

    def block(reason, what):
        job.move(BLOCKED, deps, reason=clean(reason)[:700])
        raise Refused(f"job {job.id}: {clean(what)[:1500]}; no model was called (BLOCKED)")

    if problems:
        block("examples: " + "; ".join(problems), "the argus-examples block of the issue is not usable: " + "; ".join(problems))
    path = job.dir / eg.INTAKE_FILE
    key = eg.intake_key(job.data["intake"]["snapshot_sha256"], examples)
    if eg.no_runner(cfg, job.data["inputs"].get("environment")):
        eg.store(path, key, skipped=eg.RUNNER_NOTE)
        return
    from tools.sandbox import SandboxUnavailable
    try:
        with repro.patched_tree(job.root / "fixtures" / "repos" / BASE) as tree:
            runner, root = example_runner(job, cfg, deps, tree, len(examples))
            results, found = eg.check_base(examples, tree, runner, root)
        eg.store(path, key, results=results)
    except SandboxUnavailable as e:
        block(f"sandbox_unavailable: {e}", f"the sandbox is not available, so the examples could not be run ({e})")
    except Exception as e:
        block(f"examples: the check could not run ({type(e).__name__})", f"the examples could not be run ({type(e).__name__})")
    if found:
        block("examples: " + "; ".join(found) + " " + exl.RUN_LABEL,
              "the issue's examples do not hold on the base commit: " + "; ".join(found) + " " + exl.RUN_LABEL)


def _examples_audit(job, sid, cfg, deps):
    """The examples on the patched tree for agent stage sid, kept bound to the patch's sha256 and the examples. True: a result
    (or "no runner here") is stored. False: it did not finish and the pending marker stays (fail closed: `argus apply` refuses
    it, `argus resume` runs it again). None: nothing to audit (no block, or no valid review package). Never raises."""
    path = key = None
    try:
        present, examples, problems = eg.extract(job.data["inputs"]["issue"])
        rv = (job.data["stages"][sid].get("review") or {})
        if not present or problems or not rv.get("valid"):
            return None
        data = (Path(rv["dir"]) / "changes.patch").read_bytes()         # once: what is keyed is what is applied
        path, key = eg.audit_file(job.dir, sid), eg.audit_key(hashlib.sha256(data).hexdigest(), examples)
        if eg.no_runner(cfg, job.data["inputs"].get("environment")):
            eg.store(path, key, skipped=eg.RUNNER_NOTE)
            return True
        eg.store(path, key)                                   # the marker: a run cut off reads "pending", never "no result"
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "changes.patch"
            copy.write_bytes(data)
            with repro.patched_tree(job.root / "fixtures" / "repos" / BASE, copy) as tree:
                runner, root = example_runner(job, cfg, deps, tree, len(examples))
                results = eg.audit(examples, runner, root)
        eg.store(path, key, results=results)
        return True
    except Exception as e:
        from tools.sandbox import SandboxUnavailable
        reason = ("the sandbox is not available" if isinstance(e, SandboxUnavailable)
                  else "the patch does not apply to the base" if isinstance(e, subprocess.CalledProcessError)
                  else f"{type(e).__name__}")
        try:
            if path is not None:
                eg.store(path, key, reason=reason)
            deps.echo(f"examples audit did not finish ({reason}); `argus apply` refuses until `argus resume {job.id}` finishes it")
        except Exception:
            pass
        return False if path is not None else None


def examples_audit_state(job, sha=None):
    """(kind, value) of the examples audit of the stage under review: ('nogate', None) the issue has no block;
    ('malformed', problems); else eg.load()'s kinds (none, stale, pending, error, skipped, results). sha: the sha256 of the
    patch the caller holds (default: the patch on disk now)."""
    present, examples, problems = eg.extract(job.data["inputs"]["issue"])
    if not present:
        return "nogate", None
    if problems:
        return "malformed", problems
    sid, st = last_agent(job)
    rv = (st or {}).get("review")
    if not rv:
        return "error", None
    sha = sha or repro.patch_sha(Path(rv["dir"]) / "changes.patch")
    return eg.load(eg.audit_file(job.dir, sid), eg.audit_key(sha, examples), examples)


def examples_decision(job, allow=(), sha=None):
    """The ids of the failed examples a human knowingly applies (the same as `allow`, exactly), [] when there is nothing to
    allow. Raises Refused(why) when the issue has examples and the audit for this patch is not a finished result, when an
    example failed and `allow` is not exactly its id list, or when `allow` names an id that did not fail."""
    kind, val = examples_audit_state(job, sha)
    allow = sorted(set(allow or ()))
    if kind == "malformed":
        raise Refused("the argus-examples block of the issue is not usable (" + "; ".join(val)[:300] + ")")
    if kind not in ("nogate", "skipped", "results"):
        raise Refused({"none": "the issue has examples and they were not run on this patch", "stale": "the issue's examples were run on "
                       "another patch or other examples", "pending": "the audit of the issue's examples did not finish"
                       + (f" ({val})" if val else ""), "error": "the stored result of the issue's examples cannot be read"}[kind]
                      + f"; run `argus resume {job.id}` first")
    failed = eg.failing(val) if kind == "results" else []
    if allow != failed:
        if failed:
            raise Refused(f"examples failed on this patch: {', '.join(failed)}; to apply it anyway name exactly these: "
                          f"--allow-failed-examples {','.join(failed)}")
        raise Refused(f"--allow-failed-examples names {', '.join(allow)}, but no example failed on this patch")
    return failed


def example_lines(job):
    """The approve and status lines for the examples on the base; none for an issue without the block."""
    try:
        present, examples, problems = eg.extract(job.data["inputs"]["issue"])
        if not present or problems:
            return []
        key = eg.intake_key(job.data["intake"]["snapshot_sha256"], examples)
        return eg.intake_lines(eg.load(job.dir / eg.INTAKE_FILE, key, examples))
    except Exception:
        return []


def example_audit_lines(job):
    """The status lines for the examples on the patch under review."""
    try:
        kind, val = examples_audit_state(job)
        if kind == "nogate":
            return []
        if kind == "malformed":
            return ["examples after the agent: the argus-examples block of the issue is not usable; `argus apply` refuses it"]
        return eg.audit_lines((kind, val), job.id)
    except Exception:
        return []


RESEARCH_CONTEXT = "research_context.txt"


def job_research(job):
    """The job's frozen research context (SPEC_FROM_RESEARCH), checked against the sha recorded when the job was made;
    None for a job without one."""
    rec = job.data["inputs"].get("research")
    if rec is None:
        return None
    try:
        raw = (job.dir / RESEARCH_CONTEXT).read_bytes()
    except OSError as e:
        raise Refused(f"job {job.id}: the research context cannot be read ({e.strerror})") from e
    if hashlib.sha256(raw).hexdigest() != rec["sha256"]:
        raise Refused(f"job {job.id}: the research context changed after the job was made (not {rec['sha256'][:12]})")
    return raw.decode("utf-8")


def handoff_path(job):
    return job.runs / job.data["stages"]["r1"]["run_id"] / "handoff.json"


def job_issue(job):
    """The issue the drafter and the agent's contract get: the human's issue, and after research-ok the reviewed
    handoff, rendered from the bytes whose sha was approved (SPEC_RESEARCH_STAGE 3)."""
    issue = job.data["inputs"]["issue"]
    ok = job.data.get("research_ok")
    if not ok:
        return issue
    from codetask.research import issue_with
    return issue_with(issue, json.loads(ok["handoff"]))


def _research(job, cfg, deps, resume=False):
    """Start the research stage r1 (its cap fixed now), or resume it with the cap it started with."""
    from codetask.research import INCONCLUSIVE, RESEARCHED, research_settings, run_research
    stage = job.data["stages"].get("r1")
    if stage is None:
        cap = round(min(float((cfg.get("router") or {}).get("research_max_usd", 0.30)), left_usd(job)), 6)
        need = research_settings(stage_config(cfg, 1e9))["attempt_usd"]
        if cap < need:
            job.move(BLOCKED, deps, reason=f"budget: ${cap:.4f} left for the research, one attempt needs ${need:.2f}")
            raise Refused(f"job {job.id}: not enough of the job cap left for the research (BLOCKED)")
    else:
        cap = stage["cap_usd"]
    scfg = stage_config(job_config(job, cfg), cap)
    lim = research_settings(scfg)
    role = scfg["research"]["role"]
    w = scfg.get("web") or {}
    text = _limits_text(job, "research stage r1" + (" (resume)" if resume else ""),
                        [f"model {scfg['roles'][role]['model']}; stage cap ${cap:.4f}; one attempt "
                         f"${lim['attempt_usd']:.2f}; {lim['max_steps']} steps, {lim['max_submits']} submits",
                         f"network: ReadDocs on {len(w.get('hosts') or {})} allowlisted hosts "
                         f"({', '.join(sorted(w.get('hosts') or {}))}), granted by this confirmation",
                         "tools: read-only (ListFiles, SearchFiles, ReadFile, ReadDocs); nothing is written or run",
                         *environment_lines(job)])
    with live(deps, scfg, [role], text, job=job):
        if stage is None:
            job.data["stages"]["r1"] = {"kind": "research", "run_id": f"{job.id}-r1", "cap_usd": cap,
                                        "started_at": deps.clock()}
            job.move(RESEARCHING, deps, stage="r1")
        run_id = job.data["stages"]["r1"]["run_id"]
        again = (job.runs / run_id / "checkpoints.sqlite").exists()
        deps.echo(running(job, "research", run_id))
        r = run_research(run_id=run_id, runs_dir=job.runs, cfg=scfg, intake_name=BASE, issue=job.data["inputs"]["issue"],
                         environment=job.data["inputs"]["environment"], max_usd=cap, resume=again, models=deps.models,
                         root=job.root, web_spawn=deps.web_spawn)
    st = job.data["stages"]["r1"]
    st.update(ended_at=deps.clock(), status=r["status"], usd=r["usd_billed"])
    deps.echo(f"research finished: {r['status']} (${r['usd_billed']:.4f})")
    if r["status"] in (RESEARCHED, INCONCLUSIVE):
        st["handoff_sha256"] = hashlib.sha256(handoff_path(job).read_bytes()).hexdigest()
        job.move(AWAITING_RESEARCH_REVIEW if r["status"] == RESEARCHED else RESEARCH_INCONCLUSIVE, deps, stage="r1")
    else:
        job.move(RESEARCH_FAILED, deps, stage="r1", reason=r.get("stop_reason"))
    return r


def research_ok(job_id, *, sha, cfg, deps, jobs_dir=JOBS):
    """The reviewer accepts the handoff status showed (sha): the drafter stage d1 starts with it in its issue."""
    from codetask.research import MAX_ISSUE
    job = open_job(job_id, jobs_dir)
    with job.lock():
        _check_environment(job, cfg)
        if job.data["state"] != AWAITING_RESEARCH_REVIEW:
            raise Refused(f"job {job.id} is {job.data['state']}, not AWAITING_RESEARCH_REVIEW")
        raw = handoff_path(job).read_bytes()
        seen = hashlib.sha256(raw).hexdigest()
        if seen != job.data["stages"]["r1"].get("handoff_sha256"):
            raise Refused(f"the handoff is {seen[:12]}, not the one the research stage wrote; nothing was accepted")
        if not sha or len(sha) < 12 or not seen.startswith(sha):
            raise Refused(f"the handoff is {seen[:12]}, not the {sha!r} given: accept the handoff status shows "
                          "(at least its first 12 characters)")
        job.data["research_ok"] = {"handoff_sha256": seen, "handoff": raw.decode("utf-8"), "at": deps.clock(),
                                   "by": os.environ.get("USER"), "actor": actor()}
        n = len(job_issue(job))                    # exactly what the drafter and the contract will get
        if n > MAX_ISSUE:
            del job.data["research_ok"]
            raise Refused(f"the issue with the handoff has {n} characters, more than {MAX_ISSUE}; nothing was accepted")
        job.note(deps, "research_ok", handoff=seen[:12], actor=actor())
        return job, _draft(job, cfg, deps, 1)


NOTE_MAX = 1000                  # SPEC_DRAFT_CALL_PATH 2.4: characters of a reviewer's note to the drafter


PREVIOUS_FILE_MAX = 300 * 1024      # SPEC_REDRAFT_FROM_PREVIOUS Rev 1, 4: bytes of an earlier draft.json a redraft is given (measured max of 345 real drafts: 261 KB)


NOTES_FILE_MAX = 8 * 1024           # SPEC_DRAFTER_NOTES Rev 1, 3 and 6: bytes of drafter_notes.json (1,500 characters, written without ASCII escapes)


def _read_regular(dir_fd, name, limit):
    """The bytes of a regular file of an open directory, never through a link, at most `limit` bytes, or None for anything else (missing, a link, not a regular file, too big, unreadable)."""
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY, dir_fd=dir_fd)
    except OSError:
        return None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            return None
        with os.fdopen(fd, "rb", closefd=False) as f:
            raw = f.read(limit + 1)
    except OSError:
        return None
    finally:
        os.close(fd)
    return raw if len(raw) <= limit else None


def _previous_draft(job, n):
    """SPEC_REDRAFT_FROM_PREVIOUS Rev 1, 3-4 and SPEC_DRAFTER_NOTES Rev 1, 3: (stage id, draft, canonical sha, notes or None) of the latest earlier DRAFTED draft stage for a NEW stage n, or None. The
    draft.json is read through descriptors (never a link, a regular file, at most PREVIOUS_FILE_MAX bytes) and used only when its canonical sha is the one the stage recorded when it was drafted:
    any other state passes nothing, and the redraft behaves as before. The drafter's notes (drafter_notes.json of the SAME run, at most NOTES_FILE_MAX bytes) come with it only when the sha
    written in them is the sha of that draft; anything else about the notes file means no notes, and the draft goes on alone."""
    for k in range(n - 1, 0, -1):
        st = job.data["stages"].get(f"d{k}")
        if not isinstance(st, dict) or st.get("kind") != "draft" or st.get("status") != "DRAFTED":
            continue                                                    # the latest earlier DRAFTED one is the one
        rid = st.get("run_id")
        if not isinstance(rid, str) or "/" in rid or not rid:
            return None
        try:
            rfd = os.open(str(job.runs / rid), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        except OSError:
            return None
        try:
            raw = _read_regular(rfd, "draft.json", PREVIOUS_FILE_MAX)
            raw_notes = _read_regular(rfd, "drafter_notes.json", NOTES_FILE_MAX)
        finally:
            os.close(rfd)
        if raw is None:
            return None
        try:
            draft = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError, RecursionError):
            return None
        if not isinstance(draft, dict):
            return None
        sha = draft_sha_of(draft)
        if sha != st.get("draft_sha256"):
            return None
        notes = None
        if raw_notes is not None:
            try:
                rec = json.loads(raw_notes.decode("utf-8"))
                if isinstance(rec, dict) and rec.get("draft_sha256") == sha and isinstance(rec.get("notes"), str) and rec["notes"].strip() and len(rec["notes"]) <= 1500:
                    notes = rec["notes"]
            except (ValueError, UnicodeDecodeError, RecursionError):
                notes = None
        return (f"d{k}", draft, sha, notes)
    return None


def _draft(job, cfg, deps, n, note=None, note_by=None, before_move=None, warn=None):
    """Start drafter stage n (its cap fixed now), or resume it with the cap it started with. note: a reviewer's note
    for a redraft, recorded with the stage when it starts (a resume takes the drafter run's own record); note_by "reader": the note is
    the patch readers' findings (models), so the job is not marked as steered by a human. before_move: called once, after the human confirmed and just before the job
    moves to DRAFTING (a redraft after a stopped agent closes the agent's stage there, so a declined confirmation changes nothing); warn: one more line on the confirmation screen."""
    from codetask.drafter import DRAFTED, drafter_settings, run_drafter
    sid = f"d{n}"
    stage = job.data["stages"].get(sid)
    resume = stage is not None
    if not resume:
        cap = round(min(float((cfg.get("router") or {}).get("draft_max_usd", 0.75)), left_usd(job)), 6)
        need = drafter_settings(stage_config(cfg, 1e9))["attempt_usd"]
        if cap < need:
            job.move(BLOCKED, deps, reason=f"budget: ${cap:.4f} left for the drafter, one attempt needs ${need:.2f}")
            raise Refused(f"job {job.id}: not enough of the job cap left for a drafter (BLOCKED)")
    else:
        cap = stage["cap_usd"]                            # the cap it started with, never recomputed
    research = job_research(job)
    scfg = stage_config(job_config(job, cfg), cap)
    lim = drafter_settings(scfg)
    text = _limits_text(job, f"drafter stage {sid}" + (" (resume)" if resume else ""),
                        [f"model {scfg['roles'][scfg['drafter']['role']]['model']}; stage cap ${cap:.4f}; one attempt "
                         f"${lim['attempt_usd']:.2f}; {scfg['drafter']['max_submits']} submits",
                         f"overrides: {(cfg.get('router') or {}).get('overrides') or {}}", *environment_lines(job), *([warn] if warn else [])])
    prev = None
    if not resume and n > 1:                                            # SPEC_REDRAFT_FROM_PREVIOUS Rev 1: a NEW redraft stage starts from the earlier draft (a resume reads its own inputs.json)
        got = _previous_draft(job, n)
        if got is not None:
            from codetask.drafter import previous_rendering
            try:
                prev = (got[0], previous_rendering(got[1], Path(job.root) / "fixtures" / "repos" / BASE, got[3]), got[2])
            except (KeyError, TypeError, ValueError, AttributeError, OSError):
                prev = None
    with live(deps, scfg, [scfg["drafter"]["role"]], text, job=job):
        if not resume:
            if before_move is not None:
                before_move()
            job.data["stages"][sid] = {"kind": "draft", "run_id": f"{job.id}-{sid}", "cap_usd": cap,
                                       "started_at": deps.clock(), **({"note": note} if note else {}), **({"note_by": note_by} if note and note_by else {}),
                                       **({"from": prev[0], "previous_sha256": prev[2]} if prev else {})}
            if note and note_by == "conflict":
                job.data["conflict_steered"] = True          # the harness's facts about the agent's report
                if "Reviewer (human): " in note:
                    job.data["human_steered"] = True         # and a human's own words
            elif note and note_by != "reader":
                job.data["human_steered"] = True
            elif note:
                job.data["reader_steered"] = True
            job.move(DRAFTING, deps, stage=sid)
        run_id = job.data["stages"][sid]["run_id"]
        again = (job.runs / run_id / "checkpoints.sqlite").exists()
        deps.echo(running(job, "drafter", run_id))
        r = run_drafter(run_id=run_id, runs_dir=job.runs, cfg=scfg, intake_name=BASE, issue=job_issue(job),
                        max_usd=cap, resume=again, models=deps.models, validate=deps.validate,
                        preflight=deps.preflight, env_preflight=deps.env_preflight, root=job.root, red=deps.red,
                        note=job.data["stages"][sid].get("note"), note_by=job.data["stages"][sid].get("note_by"), research=research,
                        previous=prev[1] if prev else None, previous_stage=prev[0] if prev else None, previous_sha256=prev[2] if prev else None)
    st = job.data["stages"][sid]
    st.update(ended_at=deps.clock(), status=r["status"], usd=r["usd_billed"])
    deps.echo(f"drafter finished: {r['status']} (${r['usd_billed']:.4f})")
    if r["status"] == DRAFTED:
        st["draft_sha256"] = draft_sha(job.runs / run_id / "draft.json")
        job.move(AWAITING_APPROVAL, deps, stage=sid)
    else:
        job.move(DRAFT_FAILED, deps, stage=sid, reason=r.get("stop_reason"))
    return r


def conflict_lines(draft):
    """SPEC_CONFLICT_GATE C2: one `conflict:` line per unverifiable entry of the draft that flags a conflict."""
    return [f"conflict: {u}" for u in dr.conflict_entries(draft)]


def _conflict_refusal(job, draft, what):
    """SPEC_CONFLICT_GATE C1: the refusal of a flagged draft, or None."""
    flagged = dr.conflict_entries(draft)
    if not flagged:
        return None
    return Refused(f"job {job.id}: the draft flags a conflict with an existing test ({flagged[0][:300]}); change that "
                   "test (or, when the sandbox cannot run it, the environment) by a commit of yours, then abandon this "
                   f"job and start a new one; nothing was {what}")


def _last_draft(job):
    drafts = [s for s in job.data["stages"].values() if s["kind"] == "draft" and s.get("status") == "DRAFTED"]
    if not drafts:
        raise Refused(f"job {job.id} has no draft")
    st = drafts[-1]
    return st, job.runs / st["run_id"] / "draft.json"


def _env(v):
    return f" (env {v['environment']})" if v.get("environment") else ""


def protected_changed(job, cfg):
    """Why the task record's repository list is not the one the job froze when it was created, or None
    (SPEC_PROTECTED_FILES P2; code review of #270): the run's tools and the review package read the record, so a
    record from before the lists, or one edited since, must never run with less protection than the job showed. A job
    from before the lists runs as before, unless its environment requires one."""
    try:
        task = (job.data.get("approval") or {}).get("task") or TASK
        rec = json.loads((job.root / "fixtures" / "intake" / f"{task}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return f"the task record cannot be read: {e}"
    env = job.data["inputs"].get("environment")
    required = ((((cfg.get("sandbox") or {}).get("environments") or {}).get(env) or {}).get("protected_required")
                if env else False)
    if "protected_repo" not in job.data:
        return (f"sandbox environment {env!r} requires {intake.PROTECTED_FILE}, and this job is from before the lists"
                if required else None)
    if rec.get("protected") != job.data["protected_repo"]:
        return "the task record's protected list is not the one the job was created with"
    if required and job.data["protected_repo"] is None:
        return f"sandbox environment {env!r} requires {intake.PROTECTED_FILE}, and the job has none"
    return None


def environment_lines(job):
    """The job's pinned environment and image, the repository's protected list (SPEC_PROTECTED_FILES P7) and its
    research context (SPEC_FROM_RESEARCH), for every limits screen and the status; a job from before names none."""
    name, image = job.data["inputs"].get("environment"), job.data.get("environment_image")
    lines = [] if name is None else [f"environment {name}, image {str(image).split(':')[-1][:12]}"]
    if "protected_repo" in job.data:
        p = job.data["protected_repo"]
        lines.append("protected by the repository: " + ("none" if p is None else
                                                         f"{len(p['globs'])} globs (.argus/protected sha256 "
                                                         f"{p['sha256'][:12]})"))
    r = job.data["inputs"].get("research")
    if r:                                       # SPEC_FROM_RESEARCH 2: what the drafter and the agent will read
        lines.append(f"research context from job {r['job']}: items {', '.join(r['items'])}; left out "
                     f"{', '.join(r['left_out']) or 'none'}; {r['chars']} characters, sha256 {r['sha256'][:12]}")
    return lines


def changed_lines(job, draft):
    """W2a-ext K6: a draft that changes existing tests says so where it is approved, with the number of K3 warnings
    (computed here from the intake, not read from the drafter's report)."""
    tests = draft.get("changed_tests") or []
    if not tests:
        return []
    old = dr.old_tests(job.root / "fixtures" / "repos" / draft["base"], draft)
    warn = [w for t in tests if old.get(t["path"]) is not None
            for w in ch.warnings(t["path"], old[t["path"]], t["content"], t.get("removed", []))]
    return [f"changes {len(tests)} existing test file(s) ({', '.join(t['path'] for t in tests)}), {len(warn)} "
            "warning(s): read the diff in DRAFT_REVIEW.md"]


def leak_lines(job, draft):
    """SPEC_OLD_TEST_LEAKS: old tests the draft leaves alone that look like they will break (computed here from the
    intake and the issue, not read from the drafter's report)."""
    found = leaks.find(job.root / "fixtures" / "repos" / draft["base"], draft, job_issue(job))
    return [f"old tests that may break (not changed by the draft): {', '.join(h['path'] for h in found)}: "
            "read DRAFT_REVIEW.md"] if found else []


def call_path_lines(draft_path, draft):
    """SPEC_DRAFT_CALL_PATH 2.3: the approve screen says when the draft's failing baseline runs through files that are
    not writable (from the drafter's check report next to the draft)."""
    from codetask.drafter import call_path_warning
    try:
        report = json.loads((Path(draft_path).parent / "check_report.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    w = call_path_warning(draft, report)
    return [f"warning: {w}"] if w else []


def approve(job_id, *, sha, cfg, deps, sandbox_cfg=None, max_usd=None, max_iterations=3, reference_patch=None,
            jobs_dir=JOBS, web=False, via=None):
    """Approve the draft the human saw (sha, as status shows it), then run the agent and build the review package.
    web: the human grants ReadDocs (SPEC_WEB_TOOLS 3), refused for an environment off web.environments."""
    from codetask import run as ctrun
    if via is not None and via not in VIA:
        raise Refused(f"via {via!r} is not one of {', '.join(VIA)}; nothing was approved")
    job = open_job(job_id, jobs_dir)
    with job.lock():
        _check_environment(job, cfg)
        # Router pilot #1: a redraft that failed after a draft was accepted left the job DRAFT_FAILED, and the good
        # draft could no longer be approved. A redraft is an extra attempt, not a rejection: the last accepted draft
        # stays approvable (bound to its sha as always); reject says no.
        if job.data["state"] not in (AWAITING_APPROVAL, DRAFT_FAILED):
            raise Refused(f"job {job.id} is {job.data['state']}, not AWAITING_APPROVAL")
        st, path = _last_draft(job)
        seen = draft_sha(path)
        if not sha or not seen.startswith(sha) or len(sha) < 12:
            raise Refused(f"the draft is {seen[:12]}, not the {sha!r} given: approve the draft status shows "
                          "(at least its first 12 characters)")
        if (job.data.get("approval") or {}).get("draft_sha256") == seen:
            raise Refused(f"the draft {seen[:12]} was already approved and its agent has run: redraft it (a job whose agent reported that "
                          "the draft's tests cannot pass) or retry the agent; nothing was approved")
        draft = json.loads(path.read_text(encoding="utf-8"))
        # SPEC_CONFLICT_GATE C1: before anything else (web, cap, BLOCKED, the confirmation, the agent). Not refused at
        # the draft check: that would be the drafter's feedback, and it would learn to drop the marker.
        refusal = _conflict_refusal(job, draft, "approved")
        if refusal:
            raise refusal
        c = draft["contract"]
        why = web_problem(cfg.get("web"), c) if web else None
        if why:
            raise Refused(f"job {job.id}: {why}; nothing was approved")
        profile = c.get("budget_profile")
        router = cfg.get("router") or {}
        by_profile = router.get("agent_max_usd") or {}
        want = float(max_usd if max_usd is not None else by_profile.get(profile, by_profile.get("default", 0.5)))
        cap = round(min(want, left_usd(job)), 6)
        acfg = stage_config(ctrun.apply_profile(cfg, profile) if profile else cfg, cap)
        need = ctrun.settings(acfg)["attempt_usd"]
        lines = [f"draft {seen[:12]} (from stage {st['run_id']})",
                 "writable: " + ", ".join(c["scope"]["writable"]),
                 *environment_lines(job),
                 *[f"validation {v['id']}{_env(v)}: {' '.join([v['executable'], *v['args']])}; required: "
                   + (", ".join(v.get("must_pass") or []) or "none") for v in c["validation"]],
                 *changed_lines(job, draft),
                 *leak_lines(job, draft),
                 *repro_lines(job),
                 *example_lines(job),
                 *call_path_lines(path, draft),
                 f"tools added: {c.get('tools') or 'none'}; profile {profile}; one attempt ${need:.2f}",
                 *([f"network: ReadDocs on {len(cfg['web']['hosts'])} allowlisted hosts "
                    f"({', '.join(sorted(cfg['web']['hosts']))}), granted by this approval"] if web else []),
                 f"agent cap ${cap:.4f}, {max_iterations} attempts; "
                 + ("reference patch given (proven)" if reference_patch else "no reference patch (unproven)")]
        if cap < need:
            job.move(BLOCKED, deps, reason=f"budget: ${cap:.4f} left for the agent, one attempt needs ${need:.2f}")
            raise Refused(f"job {job.id}: not enough of the job cap left for one agent attempt (BLOCKED)")
        text = _limits_text(job, "approve and run the agent", lines)
        with live(deps, acfg, [acfg["code_task"]["role"]], text, job=job):
            if draft_sha(path) != seen:                 # changed while the human was reading
                raise Refused("the draft changed after it was shown; nothing was approved")
            task = _next_task(job)
            report = dr.check(draft, task=task, issue=job_issue(job), research=job_research(job), max_usd=cap,
                              max_iterations=max_iterations, reference_patch=reference_patch,
                              sandbox_cfg=sandbox_cfg or acfg.get("sandbox") or {}, root=job.root,
                              profiles=sorted((cfg.get("code_task") or {}).get("profiles") or {}),
                              **({"validate": deps.validate} if deps.validate else {}),
                              **({"red": deps.red} if deps.red else {}), web=web)
            if not report["ok"]:
                raise Refused("the draft does not pass its check now: " + "; ".join(report["problems"]))
            record = dr.approve(report, draft, root=job.root)
            from codetask.agent import baseline_errors
            # SPEC_LOCATE_FROM_TRACEBACK 2.2: the red baseline of this check (the approved draft, just now), recorded
            # once; every agent stage's first attempt is told it, a resume included.
            job.data["approval"] = {"draft_sha256": seen, "contract_sha256": record["contract_sha256"], "task": task,
                                    "max_usd": cap, "max_iterations": max_iterations, "at": deps.clock(),
                                    "by": os.environ.get("USER"), "actor": actor(via), **({"via": via} if via else {}), "feasibility": record["feasibility"],
                                    "baseline": baseline_errors(report), "web": bool(web)}
            job.note(deps, "approved", draft=seen[:12], contract=record["contract_sha256"][:12], actor=actor(via), **({"via": via} if via else {}))
            last, _ = last_agent(job)         # a redraft after a draft_test_conflict leaves agent stages behind: this is the next one
            r = _agent(job, cfg, deps, sandbox_cfg, sid=f"a{int(last[1:]) + 1}" if last else "a1")
    return job, r


def _next_task(job):
    """The name of the task this approval publishes: `task` the first time, `task2`, `task3`... after a redraft that followed an agent
    that reported the draft's own tests as unpassable (an approval never overwrites, so the earlier approved task stays as it was)."""
    def taken(t):                  # an approval writes the record, then the contract, then the repository: a cut-off leaves any of them
        return any(p.exists() for p in (job.root / "fixtures" / "repos" / t, job.root / "fixtures" / "intake" / f"{t}.json",
                                        job.root / "fixtures" / "contracts" / f"{t}.json"))
    n = 1
    while taken(TASK if n == 1 else TASK + str(n)):
        n += 1
    return TASK if n == 1 else f"{TASK}{n}"


def agent_stages(job):
    """The job's agent stages, a1, a2, ... in order."""
    return sorted((k for k, s in job.data["stages"].items() if s["kind"] == "agent"), key=lambda k: int(k[1:]))


def last_agent(job):
    sids = agent_stages(job)
    return (sids[-1], job.data["stages"][sids[-1]]) if sids else (None, None)


def _agent(job, cfg, deps, sandbox_cfg=None, resume=False, sid="a1", cap=None, carry=None):
    """An agent stage (a1 after approve, a2... after a retry), bound to the approved contract; then the review
    package. cap and carry are recorded when the stage starts; a resume uses what was recorded."""
    from codetask import review
    from codetask import run as ctrun
    ap = job.data["approval"]
    contract_path = job.root / "fixtures" / "contracts" / f"{ap['task']}.json"
    try:
        _, sha = ct.freeze(json.loads(contract_path.read_text(encoding="utf-8")))
    except (OSError, ValueError, ct.ContractError) as e:
        sha = f"unreadable: {e}"
    if sha != ap["contract_sha256"]:
        job.move(BLOCKED, deps, reason="contract_changed: the contract differs from the approved one")
        raise Refused(f"job {job.id}: the contract is not the one approved (BLOCKED)")
    why = protected_changed(job, cfg)
    if why:
        job.move(BLOCKED, deps, reason=f"protected_changed: {why}")
        raise Refused(f"job {job.id}: {why} (BLOCKED)")
    if sid not in job.data["stages"]:
        job.data["stages"][sid] = {"kind": "agent", "run_id": f"{job.id}-{sid}",
                                   "cap_usd": ap["max_usd"] if cap is None else cap, "started_at": deps.clock()}
        if carry is not None:
            job.data["stages"][sid]["carry"] = carry
        job.move(AGENT_RUNNING, deps, stage=sid)
    st = job.data["stages"][sid]
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    profile = contract.get("budget_profile")
    acfg = stage_config(cfg, st["cap_usd"])                 # the cap it started with, never recomputed
    again = (job.runs / st["run_id"] / "checkpoints.sqlite").exists()
    deps.echo(running(job, "agent", st["run_id"]))
    nc = (st.get("carry") or {}).get("not_a_conflict")       # recorded when the stage started; a resume uses it
    r = ctrun.run_code_task(contract_path=contract_path, run_id=st["run_id"], runs_dir=job.runs, cfg=acfg,
                            resume=again, models=deps.models, validate=deps.validate, preflight=deps.preflight,
                            env_preflight=deps.env_preflight, root=job.root, initial_feedback=stage_feedback(ap, st),
                            initial_conflict={"files": list(nc.get("files") or []), "unconfirmed": [NOT_A_CONFLICT],
                                              "by_human": True} if nc else None, red=deps.conflict_red)
    st.update(ended_at=deps.clock(), status=r["status"], usd=r["usd_billed"], profile=profile)
    deps.echo(f"agent finished: {r['status']} (${r['usd_billed']:.4f})")
    if r["status"] != "DONE":
        job.move(AGENT_FAILED, deps, stage=sid, reason=r.get("stop_reason"))
        return r
    kw = {"validate": deps.validate} if deps.validate else {}
    out = review.build(job.runs / st["run_id"], repo=job.data["inputs"]["repo"],
                       sandbox_cfg=sandbox_cfg or acfg.get("sandbox") or {}, root=job.root, **kw)
    try:        # SPEC_ARGUS_APPLY PR 1: the patch as the review built it, in job.json (provenance.json sits beside the patch on disk)
        patch_sha = hashlib.sha256((Path(out["dir"]) / "changes.patch").read_bytes()).hexdigest()
    except OSError:
        patch_sha = None
    st["review"] = {"valid": out["valid"], "problems": out["problems"], "dir": str(out["dir"]), "patch_sha256": patch_sha}
    job.move(REVIEW_READY if out["valid"] else REVIEW_INVALID, deps, stage=sid)
    _repro_patched(job, sid, out, cfg, deps)      # after the state is saved: nothing here can hold the job
    _examples_audit(job, sid, cfg, deps)          # SPEC_EXAMPLE_GATE 4(3): fail closed, `argus apply` decides from it
    return r


# ---- the judge (docs/reviews/SPEC_JUDGE.md): advisory, never changes the job's state ----------------------------------

JUDGEABLE = (REVIEW_READY, APPLIED, REJECTED)      # J1; APPLIED and REJECTED for the replay of earlier jobs (K1)


def judge_stages(job):
    return sorted((k for k, s in job.data["stages"].items() if s["kind"] == "judge"), key=lambda k: int(k[1:]))


def read_package(review_dir):
    """{name: text} and {name: sha256} of the package files the judge reads, each read once (the sha is of the bytes
    the text comes from)."""
    from codetask.judge import PACKAGE
    raw = {name: (Path(review_dir) / name).read_bytes() for name in PACKAGE}
    return ({k: b.decode("utf-8") for k, b in raw.items()}, {k: hashlib.sha256(b).hexdigest() for k, b in raw.items()})


def approved_draft(job):
    """The draft the human approved: the drafted stage whose recorded sha is approval's, parsed from one read and
    checked against that sha."""
    want = (job.data.get("approval") or {}).get("draft_sha256")
    for s in job.data["stages"].values():
        if want and s["kind"] == "draft" and s.get("status") == "DRAFTED" and s.get("draft_sha256", want) == want:
            try:
                draft = json.loads((job.runs / s["run_id"] / "draft.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if hashlib.sha256(ct.canonical(draft).encode()).hexdigest() == want:
                return want, draft
    raise Refused(f"job {job.id}: the approved draft was not found; nothing was judged")


def judged_review_dir(job):
    """The review package of the last agent stage, under this job's own directory (never the dir recorded in
    job.json, which names where the job ran first: a copied job is judged on its own files). Refused unless that stage
    is DONE with a valid package."""
    _, st = last_agent(job)
    if st is None or st.get("status") != "DONE" or not ((st.get("review") or {}).get("valid")):
        raise Refused(f"job {job.id}: its last agent stage has no valid review package; nothing was judged")
    return job.runs / st["run_id"] / "review"


def judge_file(job, sid):
    return job.dir / f"JUDGE-{sid}.md"


def judge(job_id, *, cfg, deps, jobs_dir=JOBS):
    """Run (or continue) the judge on the job's review package and write JUDGE-<stage>.md. A package already JUDGED is
    shown, never judged again (J5); a stage cut off by a crash continues with its recorded cap."""
    job = open_job(job_id, jobs_dir)
    with job.lock():
        if job.data.get("kind") == "research" or job.data["state"] not in JUDGEABLE:
            raise Refused(f"job {job.id} is {job.data['state']}, not one of {', '.join(JUDGEABLE)}; nothing was judged")
        return job, _judge(job, cfg, deps)


def _judge(job, cfg, deps, resume_only=False):
    """resume_only (argus resume): continue the cut-off stage on the package it started with, never start a new one."""
    from codetask import judge as jd
    from models.registry import ModelRef
    review_dir = judged_review_dir(job)
    try:
        package, shas = read_package(review_dir)
    except (OSError, UnicodeDecodeError) as e:
        raise Refused(f"job {job.id}: the review package cannot be read ({e}); nothing was judged") from None
    sids = judge_stages(job)
    st = job.data["stages"][sids[-1]] if sids else None
    if st is not None and st.get("package") == shas and st.get("status") == jd.JUDGED:
        if not judge_file(job, sids[-1]).exists():         # cut off after the stage was recorded: from its result
            r = json.loads((job.runs / st["run_id"] / "result.json").read_text(encoding="utf-8"))
            _write_judge_file(job, sids[-1], st, r, cfg)
        deps.echo(f"{sids[-1]} already judged this package: {st['verdict']} (nothing was sent)")
        return {"status": st["status"], "verdict": st["verdict"], "usd_billed": 0.0}
    resume = st is not None and st.get("package") == shas and st.get("status") is None
    if resume_only and not resume:
        raise Refused(f"job {job.id}: the cut-off judge stage {sids[-1] if sids else '-'} was for another review package; "
                      f"`argus judge {job.id}` starts a new stage; nothing was judged")
    if resume:
        sid, cap = sids[-1], st["cap_usd"]
    else:
        sid = f"j{len(sids) + 1}"
        cap = round(min(float((cfg.get("router") or {}).get("judge_max_usd", 0.10)), left_usd(job)), 6)
        need = jd.settings(stage_config(cfg, 1e9))["attempt_usd"]
        if cap < need:                            # J6: the judge is advice, so the job is not moved to BLOCKED
            raise Refused(f"job {job.id}: ${cap:.4f} left for the judge, one attempt needs ${need:.2f}; nothing was "
                          "judged")
    draft_sha256, draft = approved_draft(job)
    scfg = stage_config(cfg, cap)
    lim = jd.settings(scfg)
    model = scfg["roles"][lim["role"]]["model"]
    up = _upstream(scfg, model)
    text = _limits_text(job, f"judge stage {sid}" + (" (resume)" if resume else ""),
                        [f"model {model}" + (f" pinned to {', '.join(up)}" if up else "") + f"; stage cap ${cap:.4f}; "
                         f"one attempt ${lim['attempt_usd']:.2f}; {lim['max_steps']} steps, {lim['max_submits']} submits",
                         "advisory only: the job's state and what approve/applied/reject do are not changed",
                         "data sent out: the issue, the approved draft, changes.patch, tests.md and claims.md go to "
                         + ModelRef.parse(model).provider + (f" and on to {', '.join(up)}" if up else ""),
                         "tools: none (SubmitJudgement only); nothing is read or run"])
    with live(deps, scfg, [lim["role"]], text, job=job):
        if not resume:
            job.data["stages"][sid] = {"kind": "judge", "run_id": f"{job.id}-{sid}", "cap_usd": cap,
                                       "started_at": deps.clock(), "package": shas, "draft_sha256": draft_sha256}
            job.save()
        st = job.data["stages"][sid]
        run_id = st["run_id"]
        again = (job.runs / run_id / "checkpoints.sqlite").exists()
        deps.echo(running(job, f"judge {sid}", run_id).replace(f"argus resume {job.id}", f"argus judge {job.id}"))
        r = jd.run_judge(run_id=run_id, runs_dir=job.runs, cfg=scfg, issue=job_issue(job), draft=draft, package=package,
                         max_usd=cap, resume=again, models=deps.models)
    j = r.get("judgement") or {}
    st.update(ended_at=deps.clock(), usd=r["usd_billed"])
    if j:
        st.update(verdict=j["verdict"], findings=len(j["findings"]))
    _write_judge_file(job, sid, {**st, "status": r["status"]}, r, cfg)    # the file first: JUDGED means it exists
    st["status"] = r["status"]
    job.save()
    deps.echo(f"judge {sid} finished: {r['status']}" + (f" {j['verdict']}" if j else f" ({r.get('stop_reason')})")
              + f" (${r['usd_billed']:.4f})")
    return r


def _upstream(cfg, model):
    return ((cfg.get("gateway_models") or {}).get(model) or {}).get("upstream")


def _write_judge_file(job, sid, st, result, cfg):
    from codetask import judge as jd
    model = (cfg.get("roles") or {}).get((cfg.get("code_judge") or {}).get("role"), {}).get("model", "?")
    up = _upstream(cfg, model)
    tmp = judge_file(job, sid).with_suffix(".part")
    tmp.write_text(jd.render(job.id, sid, st, result, model + (f" (pinned to {', '.join(up)})" if up else "")),
                   encoding="utf-8")
    os.replace(tmp, judge_file(job, sid))


def judge_lines(job):
    """The last judge stage, for status: verdict, its file, `stale` when the package is no longer the one judged, and
    how to continue a stage that was cut off."""
    sids = judge_stages(job)
    if not sids:
        return []
    sid, st = sids[-1], job.data["stages"][sids[-1]]
    try:
        stale = read_package(judged_review_dir(job))[1] != st.get("package")
    except (OSError, UnicodeDecodeError, Refused):
        stale = True
    if st.get("status") is None:
        return [f"judge {sid}: cut off before it ended; continue it with `argus judge {job.id}`"
                + (" (STALE: the review package changed since; that starts a new stage)" if stale else "")]
    what = st.get("verdict") or st["status"]
    return [f"judge {sid}: {what}" + (f" ({st['findings']} finding(s))" if st.get("findings") is not None else "")
            + (" STALE: the review package changed since; argus judge runs a new stage" if stale else "")
            + f" ({judge_file(job, sid)})"]


def stage_feedback(approval, stage):
    """What the first attempt of an agent stage is told: the approved draft's red baseline (SPEC_LOCATE_FROM_TRACEBACK
    2.2, absent in jobs approved before it) and, for a retry, the carry. Both recorded; nothing is recomputed."""
    fb = dict(stage.get("carry") or {})
    if approval.get("baseline"):
        fb["baseline"] = approval["baseline"]
    return fb or None


def resume(job_id, *, cfg, deps, sandbox_cfg=None, jobs_dir=JOBS):
    """Continue the stage a crash interrupted, with the cap it started with."""
    job = open_job(job_id, jobs_dir)
    with job.lock():
        if job.data.get("kind") == "research":
            from router import research
            return job, research.resume(job, cfg, deps)
        if job.data.get("kind") == "issue":
            from router import issue
            return job, issue.resume(job, cfg, deps)
        if job.data.get("kind") == "prd":
            from router import prd_job
            return job, prd_job.resume(job, cfg, deps)
        if job.data.get("kind") == "project_research":
            from router import project_research
            return job, project_research.resume(job, cfg, deps)
        if job.data.get("kind") == "env":
            raise Refused(f"job {job.id}: a package request is not resumed (a request whose process died is FAILED; make the request again)")
        if job.data.get("kind") == "manager":
            raise Refused(f"job {job.id}: a manager session is not resumed (a turn that was cut off is paid for in its ledger; send the message again or start a new session)")
        state = job.data["state"]
        sids = judge_stages(job)                 # the judge runs nothing in the sandbox: no environment check
        if sids and job.data["stages"][sids[-1]].get("status") is None and state in JUDGEABLE:
            return job, _judge(job, cfg, deps, resume_only=True)
        _check_environment(job, cfg)
        if state == RESEARCHING:
            return job, _research(job, cfg, deps, resume=True)
        if state == DRAFTING:
            n = max(int(k[1:]) for k, s in job.data["stages"].items() if s["kind"] == "draft")
            return job, _draft(job, cfg, deps, n)
        if state == AGENT_RUNNING:
            from codetask.run import apply_profile
            sid, st = last_agent(job)
            contract = json.loads((job.root / "fixtures" / "contracts" / f"{job.data['approval']['task']}.json")
                                  .read_text(encoding="utf-8"))
            acfg = stage_config(apply_profile(cfg, contract["budget_profile"]) if contract.get("budget_profile")
                                else cfg, st["cap_usd"])
            text = _limits_text(job, "resume the agent", [f"agent stage {st['run_id']}; stage cap ${st['cap_usd']:.4f}",
                                                          *environment_lines(job)])
            with live(deps, acfg, [acfg["code_task"]["role"]], text, job=job):
                return job, _agent(job, cfg, deps, sandbox_cfg, resume=True, sid=sid)
        if state == REVIEW_READY and examples_audit_state(job)[0] in ("none", "stale", "pending", "error"):
            done = _examples_audit(job, last_agent(job)[0], cfg, deps)      # SPEC_EXAMPLE_GATE 4(3): the audit again
            if not done:
                why = examples_audit_state(job)[1]
                raise Refused(f"job {job.id}: the examples audit did not finish" + (f" ({why})" if why else "")
                              + "; the job is as it was, `argus resume` tries again")
            return job, {"kind": "examples", "status": "AUDITED"}
        raise Refused(f"job {job.id} is {state}: nothing to resume")


def _wrote_from_verdict(run_dir, iteration):
    """A run from before attempts recorded `wrote`: whether its last verdict saw any file changed from the original."""
    v = json.loads((Path(run_dir) / f"verdict_{iteration}.json").read_text(encoding="utf-8"))
    for c in v["criteria"]:
        d = (c.get("evidence") or {}).get("diff")
        if isinstance(d, dict):
            return any(p != ct.SUMMARY for k in ("added", "modified", "removed") for p in d.get(k) or [])
    return None


def carry_from(job, sid):
    """SPEC_AGENT_CONTEXT_RETRY 2.4: how the last attempt of agent stage sid ended, from its run's committed result,
    for the first attempt of the next stage. A result that cannot be read refuses the retry (it must not start blind)."""
    from codetask.agent import stopped
    run_dir = job.runs / job.data["stages"][sid]["run_id"]
    try:
        a = dict(json.loads((run_dir / "result.json").read_text(encoding="utf-8"))["attempt"])
        if a.get("wrote") is None:
            a["wrote"] = _wrote_from_verdict(run_dir, a["iteration"])
    except (OSError, ValueError, TypeError, KeyError):
        raise Refused(f"the result of agent stage {sid} cannot be read: a retry would start without knowing how it "
                      "ended; nothing was started") from None
    return {"carried": True, "from": sid, "stopped": stopped(a)}


NOTE_FACTS_MAX = 700
NOTE_FACTS_MIN = 200


def _draft_test_conflict_note(job, room=NOTE_MAX):
    """The facts a redraft after a `draft_test_conflict` carries (at most `room` characters), or None when the last agent stage did
    not stop that way. From the harness's record only: the reported files that are tests of the draft, their failing nodes, and the
    failure lines of those files from the last verdict. The agent's own text is never kept (SPEC_REPORT_CONFLICT). The lines are test
    output and can hold text produced by the agent's code, so the drafter is told they are data, not instructions."""
    from codetask.run import DRAFT_TEST_CONFLICT
    try:
        _, stage = last_agent(job)
        run_dir = job.runs / stage["run_id"]
        r = json.loads((run_dir / "result.json").read_text(encoding="utf-8"))
        if not str(r.get("stop_reason") or "").startswith(DRAFT_TEST_CONFLICT):
            return None
        conf = (r.get("verdict") or {}).get("conflict") or {}
        files = [str(f) for f in (conf.get("draft_tests") or conf.get("files") or [])][:5]
        v = json.loads((run_dir / f"verdict_{(r.get('verdict') or {}).get('iteration', 0)}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None
    nodes, lines = [], []
    for c in v.get("criteria") or []:
        if c.get("layer") != "C" or c.get("status") == "pass":
            continue
        ev = c.get("evidence") or {}
        nodes += [str(n) for n in (ev.get("failed_nodes") or []) if str(n).split("::", 1)[0] in files][:3]
        lines += [ln.strip() for ln in str(ev.get("output_tail") or "").splitlines()
                  if any(f in ln for f in files) or ln.strip().startswith(("AssertionError", "FAIL "))]
    text = " ".join(" ".join(lines).split())[:NOTE_FACTS_MAX]
    out = ("The agent stopped and reported that these tests of the draft cannot pass: " + ", ".join(files)
           + ". This claim was not checked. Failing now: " + (", ".join(nodes[:3]) or "-") + ". Failure lines: " + (text or "-")
           + " Rewrite only the tests that are really impossible for correct code to pass; keep the tests that are correct.")
    return out[:max(room, 0)]


def _last_conflict(job):
    """(blocked_reason, verdict conflict record) of the last agent stage's result.json (SPEC_REPORT_CONFLICT), read only;
    (None, None) for anything unreadable or a run without a report."""
    try:
        _, st = last_agent(job)
        r = json.loads((job.runs / st["run_id"] / "result.json").read_text(encoding="utf-8"))
        c = (r.get("verdict") or {}).get("conflict")
        if c is None and isinstance(r.get("conflict"), dict) and not r["conflict"].get("by_human"):
            c = {"state": "unconfirmed", **r["conflict"]}      # an earlier attempt's report that was not confirmed
        return r.get("blocked_reason"), c
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None, None


NOT_A_CONFLICT = "a human judged this is not a conflict"


def retry(job_id, *, cfg, deps, sandbox_cfg=None, max_usd=None, jobs_dir=JOBS, not_a_conflict=False):
    """Run the agent again on the approved contract, as a new stage a<n+1> with its own cap (the lower of its profile
    and what is left of the job, recorded at start) and how the previous stage ended. not_a_conflict (SPEC_REPORT_CONFLICT
    v3 C6): the human's "this is not a conflict" after a confirmed report; the only way to retry such a run, and the new run
    cannot report again."""
    from codetask import run as ctrun
    job = open_job(job_id, jobs_dir)
    with job.lock():
        _check_environment(job, cfg)
        if job.data["state"] != AGENT_FAILED:
            raise Refused(f"job {job.id} is {job.data['state']}: only a job whose agent failed is retried")
        # SPEC_CONFLICT_GATE: a job approved (before the gate) from a flagged draft is not run again
        refusal = _conflict_refusal(job, json.loads(_last_draft(job)[1].read_text(encoding="utf-8")), "retried")
        if refusal:
            raise refusal
        prev, _ = last_agent(job)
        blocked, conf = _last_conflict(job)
        confirmed = blocked == "test_conflict"
        if confirmed and not not_a_conflict:
            raise Refused(f"job {job.id}: the last run ended BLOCKED/test_conflict: old tests fail with the agent's change "
                          "and the new tests pass, and the harness checked it. A retry would run the same task again. "
                          f"Either `argus abandon {job.id}` and a new job that names the file(s), or, if you judge the old "
                          f"tests right, `argus retry {job.id} --not-a-conflict`")
        if not_a_conflict and not confirmed:
            raise Refused(f"job {job.id}: --not-a-conflict is only for a job whose last run ended BLOCKED/test_conflict")
        sid = f"a{int(prev[1:]) + 1}"
        carry = carry_from(job, prev)
        before_nc = (job.data["stages"][prev].get("carry") or {}).get("not_a_conflict")
        if before_nc and not not_a_conflict:     # the human's judgement holds for the job: a later plain retry keeps it
            carry["not_a_conflict"] = before_nc
        if not_a_conflict:       # facts of the harness's check only (node and type); nothing the agent wrote
            carry["not_a_conflict"] = {"files": list((conf or {}).get("files") or []),
                                       "nodes": [{"node": n.get("node"), "type": n.get("type")}
                                                 for n in (conf or {}).get("nodes") or []][:20]}
        contract = json.loads((job.root / "fixtures" / "contracts" / f"{job.data['approval']['task']}.json")
                              .read_text(encoding="utf-8"))
        profile = contract.get("budget_profile")
        web = "read_docs" in (contract.get("tools") or [])
        why = web_problem(cfg.get("web"), contract) if web else None
        if why:             # the approved grant is used again: checked against this config before anything is asked
            raise Refused(f"job {job.id}: {why}; nothing was retried")
        by_profile = (cfg.get("router") or {}).get("agent_max_usd") or {}
        want = float(max_usd if max_usd is not None else by_profile.get(profile, by_profile.get("default", 0.5)))
        cap = round(min(want, left_usd(job)), 6)
        acfg = stage_config(ctrun.apply_profile(cfg, profile) if profile else cfg, cap)
        need = ctrun.settings(acfg)["attempt_usd"]
        if cap < need:
            job.move(BLOCKED, deps, reason=f"budget: ${cap:.4f} left for the agent, one attempt needs ${need:.2f}")
            raise Refused(f"job {job.id}: not enough of the job cap left for one agent attempt (BLOCKED)")
        s = carry["stopped"]
        lines = [f"agent stage {sid} (retry of {prev}), approved contract {job.data['approval']['contract_sha256'][:12]}",
                 f"{prev} ended: {s['end']} after {s['steps']} steps"
                 + {True: ", files changed", False: ", no file changed"}.get(s["wrote"], ""),
                 f"profile {profile}; max input {ctrun.settings(acfg)['max_input_tokens']}; one attempt ${need:.2f}; "
                 f"agent cap ${cap:.4f}",
                 *environment_lines(job),
                 *([f"network: ReadDocs on {len(cfg['web']['hosts'])} allowlisted hosts "
                    f"({', '.join(sorted(cfg['web']['hosts']))}), granted at approve; this stage downloads again"]
                   if web else [])]
        text = _limits_text(job, "retry the agent", lines)
        with live(deps, acfg, [acfg["code_task"]["role"]], text, job=job):
            job.note(deps, "retry", stage=sid, by=os.environ.get("USER"), actor=actor(), **({"not_a_conflict": True} if not_a_conflict else {}))
            return job, _agent(job, cfg, deps, sandbox_cfg, sid=sid, cap=cap, carry=carry)


def _last_result(job):
    """The committed result.json of the last agent stage's run, or None when there is none (or it cannot be read)."""
    try:
        _, stage = last_agent(job)
        return json.loads((job.runs / stage["run_id"] / "result.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


def _redraft_refusal(job):
    """Why a human may NOT redraft after this agent failure (SPEC_REDRAFT_AFTER_AGENT), or None when they may, with words of their own. Two kinds of stop say the
    draft is not the problem: a confirmed conflict with OLD tests (the way out is a new job that names the file(s), or `retry --not-a-conflict`) and a hit of the
    test-detection gate (the agent's code recognises tests; shown to a human, never fed back). Anything else (max_iterations, stagnation, a budget stop) may be the
    draft's fault, and the human says so by redrafting. Facts come from the run's committed result only."""
    r = _last_result(job)
    if r is None:
        # no result on disk: the job's own record decides (a deleted or damaged file must not let a refused kind through)
        why = str((_why(job) or {}).get("reason") or "")
        if why.startswith("test_detection"):
            return "its agent's code was caught recognising tests (test_detection): a new draft does not change that (`argus abandon` closes the job)"
        if "the harness confirmed its shape" in why:
            return ("its agent's run ended BLOCKED/test_conflict: the harness confirmed a conflict with OLD tests, so the draft is not the problem "
                    "(`argus abandon` and a new job that names the file(s), or `argus retry --not-a-conflict`)")
        return None
    if r.get("blocked_reason") in ("contract_changed", "invalid_contract"):
        return (f"its agent's run ended BLOCKED/{r['blocked_reason']}: the frozen contract or the input repository changed; that is an integrity stop, not a draft problem "
                "(`argus abandon` and a new job)")
    if r.get("blocked_reason") == "test_conflict":
        return ("its agent's run ended BLOCKED/test_conflict: the harness confirmed a conflict with OLD tests, so the draft is not the problem "
                "(`argus abandon` and a new job that names the file(s), or `argus retry --not-a-conflict`)")
    if str(r.get("stop_reason") or "").startswith("test_detection"):
        return "its agent's code was caught recognising tests (test_detection): a new draft does not change that (`argus abandon` closes the job)"
    return None


def _agent_room_warning(job, cfg):
    """One line for the confirmation screen of a redraft after an agent: when the job cap left after the drafter's own cap is less than one agent attempt, the next approve
    may end BLOCKED (budget). None when it fits or cannot be worked out."""
    from codetask import run as ctrun
    try:
        contract = json.loads((job.root / "fixtures" / "contracts" / f"{job.data['approval']['task']}.json").read_text(encoding="utf-8"))
        profile = contract.get("budget_profile")
        left = left_usd(job)
        cap = min(float((cfg.get("router") or {}).get("draft_max_usd", 0.75)), left)
        need = ctrun.settings(stage_config(ctrun.apply_profile(cfg, profile) if profile else cfg, left))["attempt_usd"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if left - cap >= need:
        return None
    return (f"warning: ${left:.2f} of the job cap is left; after this drafter's cap (${cap:.2f}) ${max(left - cap, 0):.2f} could be left, less than one agent "
            f"attempt (${need:.2f}): the next approve may end BLOCKED (budget)")


UI_REDRAFTS_MAX = 2             # SPEC_CHAT_REDRAFT: redrafts of one job started from the chat (counted from the log); the terminal has no such limit


def _last_draft_sid(job):
    sids = [k for k, s in job.data["stages"].items() if s["kind"] == "draft"]
    return max(sids, key=lambda k: int(k[1:])) if sids else None


def ui_redraft_anchor(job):
    """SPEC_CHAT_REDRAFT: the stage a redraft from the chat is bound to, or None when the chat may not redraft this job: the last agent stage of an AGENT_FAILED job, or the last
    drafter stage of a DRAFT_FAILED job whose last drafter stage was itself a redraft started from the chat (otherwise a failed chat redraft would strand its human). Nothing else:
    AGENT_RUNNING (it closes stages and removes containers) and an unapproved draft stay in the terminal."""
    st = job.data.get("state")
    if job.data.get("kind") != "code":
        return None
    if st == AGENT_FAILED:
        return last_agent(job)[0]
    if st == DRAFT_FAILED:
        sid = _last_draft_sid(job)
        mine = [e for e in job.data.get("log") or [] if e.get("what") == "redraft" and e.get("via") == "ui" and e.get("stage") == sid]
        return sid if sid and mine else None
    return None


def ui_redraft_refusal(job, after=None):
    """Why the chat may not redraft this job now, or None. `after`: the stage the card was made for (the command passes it; the card computes the anchor itself): a job that moved on
    since the card is refused here, under the lock, whatever the card said."""
    anchor = ui_redraft_anchor(job)
    if anchor is None:
        return f"job {job.id} is {job.data.get('state')}: from the chat only a code job whose agent failed (or whose last chat redraft failed) is redrafted"
    if after is not None and after != anchor:
        return f"job {job.id} moved on since the card was made (its last stage is {anchor}, the card was for {after})"
    done = [e for e in job.data.get("log") or [] if e.get("what") == "redraft" and e.get("via") == "ui"]
    if len(done) >= UI_REDRAFTS_MAX:
        return f"job {job.id} was already redrafted {len(done)} times from the chat (the most it allows is {UI_REDRAFTS_MAX}): `argus redraft` in the terminal, or abandon it"
    if job.data["state"] == AGENT_FAILED and _draft_test_conflict_note(job) is None:
        why = _redraft_refusal(job)
        if why is not None:
            return f"job {job.id} is AGENT_FAILED and cannot be redrafted: {why}"
    return None


def redraft_note_limit(job):
    """The most characters a human's note may have for this job: NOTE_MAX, less what a `draft_test_conflict` carries (the facts of the agent's report need NOTE_FACTS_MIN of NOTE_MAX)."""
    if job.data.get("approval") and _draft_test_conflict_note(job) is not None:
        return NOTE_MAX - len(" Reviewer (human): ") - NOTE_FACTS_MIN
    return NOTE_MAX


def redraft(job_id, *, cfg, deps, jobs_dir=JOBS, note=None, via=None, after=None):
    """A new drafter stage; note: the reviewer's note it is told (SPEC_DRAFT_CALL_PATH 2.4), which marks the job
    human-steered. Also after an agent that failed (with a note of the human's own, SPEC_REDRAFT_AFTER_AGENT) and after an agent whose process is gone
    (AGENT_RUNNING with nothing holding the job: the human stopped it; the stage is closed as INTERRUPTED first).
    via "ui" (SPEC_CHAT_REDRAFT): started from the chat; needs a note and `after` (the stage the card was made for) and refuses under the lock whatever ui_redraft_refusal says."""
    if via is not None and via not in VIA:
        raise Refused(f"via must be one of {', '.join(VIA)}; nothing was started")
    if (via is None) != (after is None):
        raise Refused("--via ui and --after go together (the chat binds the redraft to the stage its card showed); nothing was started")
    if via is not None and note is None:
        raise Refused("a redraft from the chat needs a note of the human's own; nothing was started")
    if note is not None:
        note = clean(note).strip()
        if not note:
            raise Refused("the note is empty; nothing was started")
        if len(note) > NOTE_MAX:
            raise Refused(f"the note has {len(note)} characters, more than {NOTE_MAX}; nothing was started")
    job = open_job(job_id, jobs_dir)
    with job.lock():
        _check_environment(job, cfg)
        facts, note_by, interrupted = None, None, False
        if job.data["state"] not in (DRAFT_FAILED, AWAITING_APPROVAL, AGENT_FAILED, AGENT_RUNNING):
            raise Refused(f"job {job.id} is {job.data['state']}: only a failed or unapproved draft is redrafted, or a job whose agent failed or was stopped")
        if via is not None:
            why = ui_redraft_refusal(job, after)
            if why is not None:
                raise Refused(why + "; nothing was started")
            if len(note) > redraft_note_limit(job):
                raise Refused(f"the note has {len(note)} characters, more than {redraft_note_limit(job)} for this job; nothing was started")
        if job.data["state"] == AGENT_RUNNING:       # the lock is ours, so no process runs the agent: someone stopped it
            if note is None:
                raise Refused(f"job {job.id} is AGENT_RUNNING and nothing runs it (the agent was stopped): say why the draft must change with --note "
                              "(`argus resume` continues the agent instead); nothing was started")
            if _last_result(job) is not None:        # the run finished (its result is committed) and only the stage record is missing: that work is paid for and may be good
                raise Refused(f"job {job.id} is AGENT_RUNNING but its agent run already finished (a result is on disk): `argus resume` records it; "
                              "nothing was started")
            interrupted = True
        elif job.data["state"] == AGENT_FAILED and _draft_test_conflict_note(job) is None:
            why = _redraft_refusal(job)
            if why is not None:
                raise Refused(f"job {job.id} is AGENT_FAILED and cannot be redrafted: {why}; nothing was started")
            if note is None:
                raise Refused(f"job {job.id} is AGENT_FAILED: a redraft after an agent that failed needs a note of your own (--note: what the draft got wrong); "
                              "retry runs the agent again, abandon closes the job; nothing was started")
        if job.data.get("approval") and _draft_test_conflict_note(job) is not None:
            # the last agent stage stopped that way: every redraft of this job carries the facts, also one after a failed redraft
            room = NOTE_MAX - (len(" Reviewer (human): ") + len(note) if note else 0)
            if room < NOTE_FACTS_MIN:
                raise Refused(f"the note has {len(note)} characters; the facts of the agent's report need at least {NOTE_FACTS_MIN} of the "
                              f"{NOTE_MAX}; nothing was started")
            facts = _draft_test_conflict_note(job, room)
            note = clean(facts + (" Reviewer (human): " + note if note else "")).strip()
            note_by = "conflict"
        n = 1 + max(int(k[1:]) for k, s in job.data["stages"].items() if s["kind"] == "draft")
        warn, before_move = None, None
        if job.data.get("approval") and job.data["state"] in (AGENT_FAILED, AGENT_RUNNING):
            warn = _agent_room_warning(job, cfg)          # the money left after the drafter's cap, against one more agent attempt (shown, not enforced: the drafter rarely spends its cap)
        if interrupted:
            def before_move():      # after the human confirmed: close the stage the stopped process left open, with what its ledger shows it spent
                sid, stage = last_agent(job)
                stage.update(ended_at=deps.clock(), status="INTERRUPTED", usd=runs_spent_nano(job.runs, {sid: stage}) / 1e9)
                if deps.validate is None:                      # a killed harness cannot time out the containers it started (as `resume` does)
                    from tools import sandbox as sb
                    try:
                        sb.remove_labeled(cfg["sandbox"], {"argus.run": stage["run_id"]})
                    except sb.SandboxUnavailable:
                        pass
                job.move(AGENT_FAILED, deps, stage=sid, reason="interrupted: the agent's process stopped before it finished; the draft is redone by a human")
        job.note(deps, "redraft", stage=f"d{n}", by=os.environ.get("USER"), actor=actor(via), **({"via": via} if via else {}), **({"note": True} if note else {}),
                 **({"after": "draft_test_conflict"} if facts else {}), **({"after": "interrupted_agent"} if interrupted else {}))
        return job, _draft(job, cfg, deps, n, note=note, note_by=note_by, before_move=before_move, warn=warn)


VIA = ("ui",)                   # SPEC_CONTROL_UI F4: the only channel a decision is recorded as coming through
ACTORS = ("ui", "claude", "terminal")


def actor(via=None):
    """Who ran the command that records a decision (SPEC_ACTOR_RECORD, 2026-11-24): a fact about the process, never a guess about a person. "claude" when the environment has a
    non-empty CLAUDECODE (Claude Code sets it in every shell it runs, so a command typed by Claude, or by the human with `!` inside its session, reads "claude"; checked FIRST,
    so a Claude shell that passes --via ui is still "claude"); else "ui" when the chat started it (--via ui); else "terminal". It measures "did a Claude Code session run this";
    it does not stop a process that unsets the variable."""
    if os.environ.get("CLAUDECODE"):
        return "claude"
    return "ui" if via == "ui" else "terminal"


SHA_SEEN = re.compile(r"[0-9a-f]{12,64}")             # fullmatch


def _seen(job, sha, via):
    """SPEC_CONTROL_UI F4, under the job's lock: the fields a decision adds to its log entry. sha: the draft the human
    saw (12+ hex), refused unless it starts the sha of the job's last draft; via: where the decision was made."""
    extra = {}
    if via is not None:
        if via not in VIA:
            raise Refused(f"via {via!r} is not one of {', '.join(VIA)}; nothing was changed")
        extra["via"] = via
    if sha is not None:
        if not SHA_SEEN.fullmatch(sha):
            raise Refused(f"{sha!r} is not a draft sha (12 to 64 lowercase hex); nothing was changed")
        try:
            _, path = _last_draft(job)
        except Refused:
            raise Refused(f"job {job.id} has no draft to check the sha {sha} against; nothing was changed") from None
        seen = draft_sha(path)
        if not seen.startswith(sha):
            raise Refused(f"the draft changed: it is {seen[:12]} now, not {sha[:12]}; read it again, nothing was changed")
        extra["sha"] = sha
    return extra


def abandon(job_id, reason, *, deps, jobs_dir=JOBS, sha=None, via=None):
    """Close a job that will not be continued (e.g. a stage stopped and a new job was started instead). It takes the
    lock, so a job whose stage is still running cannot be abandoned under it."""
    job = open_job(job_id, jobs_dir)
    with job.lock():
        if job.data["state"] in (REVIEW_READY, REVIEW_INVALID, REJECTED, ABANDONED, APPLIED):
            raise Refused(f"job {job.id} is {job.data['state']}: there is nothing to abandon")
        if job.data.get("kind") == "issue":
            from router import issue
            code = issue._handed(job, jobs_dir)
            if code is not None:        # a cut-off start made code job X: settle it (start), never orphan X
                raise Refused(f"job {job.id}: a start was cut off after code job {code.id} was made; run `argus issue "
                              "start` again to settle it, then abandon the code job if it is not wanted")
        extra = _seen(job, sha, via)
        if job.data.get("kind") == "prd":         # its folders can no longer be approved (SPEC_PRD_WRITER 4.4); marked first, so a
            from router import prd_job            # cut-off between the two leaves a job that is still open, never an ABANDONED one with approvable folders
            prd_job.mark_superseded(job)
        job.move(ABANDONED, deps, reason=reason, by=os.environ.get("USER"), actor=actor(via), **extra)
        if job.data.get("kind") == "project_research":      # the copy of the project is never kept (SPEC_PROJECT_RESEARCH_PR3 Rev 1)
            from router import project_research
            project_research._drop_copy(job)
        return job


def reject(job_id, reason, *, deps, jobs_dir=JOBS, sha=None, via=None):
    """Reject a draft waiting for approval, or a review package that will not be applied (its outcome, with why)."""
    job = open_job(job_id, jobs_dir)
    with job.lock():
        if job.data["state"] not in (AWAITING_APPROVAL, DRAFT_FAILED, REVIEW_READY, REVIEW_INVALID,
                                     AWAITING_RESEARCH_REVIEW):
            raise Refused(f"job {job.id} is {job.data['state']}: only a research handoff or a draft waiting for review, "
                          "or a review package, is rejected (abandon closes the others)")
        extra = _seen(job, sha, via)
        job.move(REJECTED, deps, reason=reason, by=os.environ.get("USER"), actor=actor(via), **extra)
        return job


def patch_id(repo, diff):
    """git patch-id --stable of a diff: the same for the same changes whatever their line numbers and whitespace."""
    out = intake.git(repo, "patch-id", "--stable", data=diff, clean=True).split()
    return out[0].decode() if out else None


# How the commit's changes are written for the comparison with the package's patch: the way codetask/review.py writes the patch (binary, full
# index, no renames), with no textconv or external diff of the repository and none of its diff configuration (SPEC_ARGUS_APPLY PR 1).
SHOW_AS_PACKAGED = ("-c", "diff.noprefix=false", "-c", "diff.mnemonicPrefix=false", "-c", "diff.renames=false", "-c", "diff.context=3",
                    "-c", "diff.algorithm=default", "-c", "diff.indentHeuristic=true", "-c", "diff.interHunkContext=0", "-c", "core.quotePath=true",
                    "-c", "color.ui=false",
                    "show", "--no-color", "--no-ext-diff", "--no-textconv", "--binary", "--full-index", "--no-renames", "--format=")


def applied(job_id, commit, *, deps, jobs_dir=JOBS, note=None, allow_failed_examples=()):
    """Record that the human applied the review package in `commit` of the target repository: the commit as git
    resolves it, the patch's sha256 as it is on disk now, and whether the commit's changes are the patch's as they
    are (git patch-id), so a patch rewritten before it was committed is told apart from one applied as it was."""
    job = open_job(job_id, jobs_dir)
    with job.lock():
        return _record_applied(job, commit, deps=deps, note=note, allow_failed_examples=allow_failed_examples)


def _record_applied(job, commit, *, deps, note=None, require_as_is=False, allow_failed_examples=(), via=None, **extra):
    """applied() without the lock: the caller holds job.lock() (`argus apply` holds it across its git work). extra: more fields for the log entry."""
    if job.data["state"] != REVIEW_READY:
        raise Refused(f"job {job.id} is {job.data['state']}: only a valid review package is applied")
    reserved = sorted(set(extra) & {"at", "what", "old", "new", "commit", "patch_sha256", "as_is", "by", "actor", "note", "examples_failed"})
    if reserved:
        raise ValueError(f"_record_applied: {reserved} are fields of the log entry itself")
    repo = job.data["inputs"]["repo"]
    patch = Path(last_agent(job)[1]["review"]["dir"]) / "changes.patch"
    try:
        data = patch.read_bytes()                  # once: the sha recorded is of the bytes compared
        sha = intake.git(repo, "rev-parse", "--verify", "--end-of-options", f"{commit}^{{commit}}", clean=True).decode().strip()
        mine = patch_id(repo, data)
        theirs = patch_id(repo, intake.git(repo, *SHOW_AS_PACKAGED, sha, clean=True))
    except (OSError, intake.IntakeError, subprocess.TimeoutExpired) as e:
        raise Refused(f"job {job.id}: {e}") from None
    try:                                    # SPEC_EXAMPLE_GATE: the same rule as `argus apply`, for the patch whose bytes were read here
        failed = examples_decision(job, allow_failed_examples, sha=hashlib.sha256(data).hexdigest())
    except Refused as e:
        raise Refused(f"job {job.id}: {e}") from None
    as_is = None if mine is None or theirs is None else mine == theirs
    if require_as_is and as_is is not True:             # `argus apply`: a commit that is not the patch is not recorded as the job's
        raise Refused(f"job {job.id}: the commit's changes are not the package's patch (as_is {as_is})")
    job.move(APPLIED, deps, commit=sha, patch_sha256=hashlib.sha256(data).hexdigest(),
             as_is=as_is, by=os.environ.get("USER"), actor=actor(via),
             **({"note": note} if note else {}), **({"examples_failed": failed} if failed else {}), **extra)
    return job


def _job_line(path):
    """One job, as a line: its id, state and money; or "<directory> unreadable" if its job.json cannot be read."""
    try:
        data = json.loads((path / "job.json").read_text(encoding="utf-8"))
        state, cap = data["state"], float(data["max_usd"])
    except (OSError, ValueError, TypeError, KeyError):
        return f"{path.name} unreadable"
    return f"{path.name} {state} spent ${runs_spent_nano(path / 'runs', data.get('stages')) / 1e9:.4f} of ${cap:.2f}"


def list_jobs(*, jobs_dir=JOBS):
    """Every job in the jobs directory, one line per job sorted by job id: read only, no lock, nothing changed."""
    root = Path(jobs_dir)
    try:
        entries = sorted(root.iterdir(), key=lambda p: p.name)
    except OSError:
        return "no jobs"
    lines = [_job_line(p) for p in entries if p.is_dir() and (p / "job.json").exists()]
    return "\n".join(lines) if lines else "no jobs"


def _why(job):
    """The log entry of the move into the job's current state (its reason, and who)."""
    moves = [e for e in job.data.get("log") or [] if e.get("what") == "state" and e.get("new") == job.data["state"]]
    return moves[-1] if moves else {}


def _agent_result(job):
    """What the last agent stage's result.json says (read only), as one line; unreadable is said, never raised."""
    _, st = last_agent(job)
    try:
        r = json.loads((job.runs / st["run_id"] / "result.json").read_text(encoding="utf-8"))
        failing = (r.get("verdict") or {}).get("failing") or []
        return (f"agent result: {r['status']}, {r.get('attempts')} attempt(s), failing: "
                + (", ".join(map(str, failing)) or "none"))
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return "agent result: unreadable"


def detection_lines(job):
    """SPEC_TEST_DETECTION_TERMINAL: the hits of the test-detection gate that ended the last agent run (path, line, pattern; never
    the text of a line), for the human. The agent is never told them."""
    try:
        _, st = last_agent(job)
        r = json.loads((job.runs / st["run_id"] / "result.json").read_text(encoding="utf-8"))
        d = (r.get("verdict") or {}).get("detected")
        if not isinstance(d, dict):
            return []
        listed = d.get("hits") or []
        hits = ", ".join(f"{h.get('path')}:{h.get('line')} {h.get('pattern')}" for h in listed)
        more = f" (+{d['total'] - len(listed)} more)" if isinstance(d.get("total"), int) and d["total"] > len(listed) else ""
        return [f"test detection (shown to you, never to the agent): {hits}{more}"]
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return []


def report_conflict_lines(job, last=None):
    """SPEC_REPORT_CONFLICT v2 B3 and v3 C6: what the agent reported and what the harness found. Facts of the harness only
    (the report's own text is never kept); "conflict" is not stated as a fact, only the shape that was checked."""
    blocked, c = last if last is not None else _last_conflict(job)
    if not isinstance(c, dict):
        return []
    files = ", ".join(map(str, c.get("files") or []))
    if c.get("state") == "confirmed" or blocked == "test_conflict":
        out = ["old tests fail with the agent's change, new tests pass (checked by the harness; which side is wrong is "
               "your call):"]
        out += [f"  {n.get('file')}: {n.get('node')} ({n.get('type') or 'failed'})" for n in (c.get("nodes") or [])]
        return out
    why = "; ".join(str(x) for x in (c.get("unconfirmed") or [])[:6]) or "no reason recorded"
    return [f"agent reported a conflict (not confirmed): {files}; failed checks: {why}"]


def _review_lines(job, rv):
    """Where the review package is and, when it is valid, how a human applies it (SPEC_ROUTER_STATUS.md 2.2): the
    patch's sha256 as it is on disk now, apply --check before apply, on a branch at the commit that was taken in."""
    d = Path(rv["dir"])
    patch = d / "changes.patch"
    out = [f"review package: {d} ({'valid' if rv['valid'] else 'NOT valid: ' + '; '.join(rv['problems'])})",
           f"  PR description: {d / 'PR.md'}"]
    if not rv["valid"]:
        return out
    try:
        sha = hashlib.sha256(patch.read_bytes()).hexdigest()
    except OSError:
        sha = "unreadable"
    repo, p, q = shlex.quote(job.data["inputs"]["repo"]), shlex.quote(str(patch)), shlex.quote
    from router import patch_read as pr          # SPEC_KARTU_SETUJU 5; imported here: patch_read imports this module
    sid = last_agent(job)[0]
    kind, note = pr.load(job.dir, sid, sha) if sid and len(sha) == 64 else ("none", None)
    if kind in ("ok", "concerns", "nit"):
        who = note["reader"]["kind"]
        read_line = (f"  patch read: {kind} by {who} at {note['at']}: {note['note']} ({pr.LABEL})")
        if kind == "nit":
            read_line = ("  patch read: nit (two readers; only small notes, apply goes ahead and records them): "
                         + " | ".join(f"{w}: {n}" for w, n in pr.nits(note)))
    else:
        read_line = (f"  patch read: {kind}{' (the note cannot be read)' if kind == 'error' else ''}: {'a second reading is needed' if kind == 'one' else 'write the note first'} "
                     f"(apply refuses without an ok of two readings by two different readers):\n"
                     f"    argus patch-read-run {job.id}      (Hy4 Flash and DeepSeek 1017, both read; costs money)\n"
                     f"    or: argus patch-read {job.id} --sha {sha[:12]} --verdict ok --note \"...\" --reader claude --reader-id <id> [--second]")
    return out + [f"  patch:          {patch} (sha256 {sha})", read_line,
                  "apply (read the patch first; its sha256 is the --read-sha):",
                  f"  argus apply {job.id} --read-sha {sha[:12]}",
                  "or by hand, in the target repository:",
                  f"  sha256sum {p}",
                  f"  git -C {repo} checkout -b {q(branch_name(job.id))} {q(job.data['intake']['commit'])}",
                  f"  git -C {repo} apply --check --whitespace=nowarn {p}",
                  f"  git -C {repo} apply --whitespace=nowarn {p}"]


def _attempt_lines(job):
    """SPEC_AGENT_CONTEXT_RETRY 2.5: how each attempt of each agent stage ended, from its run's events (read only)."""
    out = []
    for sid in agent_stages(job):
        log = job.runs / job.data["stages"][sid]["run_id"] / "events.jsonl"
        try:
            evs = parse_lines(log.read_text(encoding="utf-8", errors="replace"))      # a cut multibyte last line
        except OSError:
            continue
        wrote = {e.get("iteration"): e.get("wrote") for e in evs if e.get("event") == "attempt_summary"}
        parts = [f"{int(e.get('iteration', 0)) + 1} {e.get('reason')} after {e.get('steps')} steps"
                 + {True: ", files changed", False: ", no file changed"}.get(wrote.get(e.get("iteration")), "")
                 for e in evs if e.get("event") == "attempt_end"]
        if parts:
            out.append(f"  {sid} attempts: " + "; ".join(parts))
    return out


def _submit_lines(job):
    """SPEC_MAX_SUBMITS: per draft stage, how many submits the drafter used of the limit it ran with, from the stage's events (read
    only). A submit that a resumed run writes twice counts once; a refused one (draft_submit_refused) is not a submit, so a run
    that used its limit says "7 of 7". No limit event (an older run): the count alone. No events: no line."""
    out = []
    for sid, s in sorted(job.data["stages"].items(), key=lambda kv: int(kv[0][1:]) if kv[0][1:].isdigit() else 0):
        if s.get("kind") != "draft" or not s.get("run_id"):
            continue
        try:
            evs = parse_lines((job.runs / s["run_id"] / "events.jsonl").read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        evs = [e for e in evs if isinstance(e, dict)]
        used = {e["submit"] for e in evs if e.get("event") == "draft_submitted" and isinstance(e.get("submit"), int)}
        limit = next((e["max_submits"] for e in evs if e.get("event") == "drafter_policy" and isinstance(e.get("max_submits"), int)), None)
        out.append(f"  {sid} submits: {len(used)}" + (f" of {limit}" if limit is not None else ""))
    return out


def _estimate_lines(job):
    """SPEC_ESTIMATE_REASONING E3: per stage whose ledger has estimate_miss events (billed input above the estimate it
    was reserved with), how many of its billed (ok) calls and the largest billed / estimated input. Read only."""
    out = []
    for sid, s in job.data["stages"].items():
        if not s.get("run_id"):
            continue
        try:
            evs = parse_lines((job.runs / s["run_id"] / "events.jsonl").read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        misses = [e for e in evs if e.get("event") == "estimate_miss"]
        if not misses:
            continue
        calls = sum(1 for e in evs if e.get("event") == "llm_call" and e.get("status") == "ok")      # billed input
        ratios = [e["input_tokens"] / e["est_input"] for e in misses
                  if isinstance(e.get("input_tokens"), int) and isinstance(e.get("est_input"), int) and e["est_input"] > 0]
        out.append(f"  {sid} estimate misses: {len(misses)} of {calls} calls"
                   + (f", max {max(ratios):.2f}" if ratios else ""))
    return out


def branch_name(job_id):
    return f"argus/{job_id}"


def _handoff_lines(job):
    """The research handoff to review (SPEC_RESEARCH_STAGE 3): its sha, where it is, and what comes next. A handoff file
    that is missing, unreadable or not the one the stage wrote is said so, and research-ok is not offered."""
    path = handoff_path(job)
    try:
        raw = path.read_bytes()
        h = json.loads(raw.decode("utf-8"))
        sha = hashlib.sha256(raw).hexdigest()
        head = (f"{h['verdict']}, {h['dependency']['package']}=={h['dependency']['version']}, "
                f"{len(h['sources'])} quote(s) checked")
    except (OSError, ValueError, KeyError, TypeError) as e:
        return [f"handoff {path}: cannot be read ({type(e).__name__}); next: argus abandon {job.id} \"<why>\""]
    if sha != job.data["stages"]["r1"].get("handoff_sha256"):
        return [f"handoff {path}: changed after the research stage wrote it ({sha[:12]}, recorded "
                f"{str(job.data['stages']['r1'].get('handoff_sha256'))[:12]}); next: argus abandon {job.id} \"<why>\""]
    out = [f"handoff {sha[:12]} ({path.parent / 'HANDOFF.md'}): {head}"]
    if job.data["state"] == AWAITING_RESEARCH_REVIEW:
        out.append(f"next: argus research-ok {job.id} --sha {sha[:12]}  |  argus reject {job.id} \"<why>\"")
    else:
        out.append(f"the documentation did not settle it; next: argus abandon {job.id} \"<why>\"")
    return out


def status(job_id, *, jobs_dir=JOBS, cfg=None):
    """A read-only summary (no lock): state, money, stages, and the draft to approve with its sha. With cfg, also
    whether the job's pinned environment image is still the one the config resolves."""
    job = open_job(job_id, jobs_dir)
    d = job.data
    if d.get("kind") == "research":
        from router import research
        return "\n".join(map(clean, research.status_lines(job)))
    if d.get("kind") == "issue":
        from router import issue
        head = [f"job {job.id}: {d['state']} (issue)", f"money: cap ${d['max_usd']:.2f}, spent ${spent_nano(job) / 1e9:.4f}",
                *[f"  {sid} {s['kind']}: {s.get('status', 'running')} cap ${s['cap_usd']:.4f}"
                  + (f" spent ${s['usd']:.4f}" if s.get("usd") is not None else "") for sid, s in d["stages"].items()]]
        return "\n".join(map(clean, head + issue.status_lines(job)))
    if d.get("kind") == "env":
        from router import env_job
        head = [f"job {job.id}: {d['state']} (env)", "money: none (no model is called)"]
        return "\n".join(map(clean, head + env_job.status_lines(job)))
    if d.get("kind") == "manager":
        from router import manager_job
        head = [f"job {job.id}: {d['state']} (manager)", f"money: cap ${d['max_usd']:.2f}, spent ${spent_nano(job) / 1e9:.4f}"]
        return "\n".join(map(clean, head + manager_job.status_lines(job)))
    if d.get("kind") == "project_research":
        from router import project_research
        head = [f"job {job.id}: {d['state']} (project_research)", f"money: cap ${d['max_usd']:.2f}, spent ${spent_nano(job) / 1e9:.4f}",
                *[f"  {sid} {s['kind']}: {s.get('status', 'running')} cap ${s['cap_usd']:.4f}"
                  + (f" spent ${s['usd']:.4f}" if s.get("usd") is not None else "") for sid, s in d["stages"].items()]]
        return "\n".join(map(clean, head + project_research.status_lines(job)))
    if d.get("kind") == "prd":
        from router import prd_job
        head = [f"job {job.id}: {d['state']} (prd)", f"money: cap ${d['max_usd']:.2f}, spent ${spent_nano(job) / 1e9:.4f}",
                *[f"  {sid} {s['kind']}: {s.get('status', 'running')} cap ${s['cap_usd']:.4f}"
                  + (f" spent ${s['usd']:.4f}" if s.get("usd") is not None else "") for sid, s in d["stages"].items()]]
        return "\n".join(map(clean, head + prd_job.status_lines(job)))
    out = [f"job {job.id}: {d['state']}", f"repo {d['inputs']['repo']} at {d['inputs']['commit']}",
           *environment_lines(job), f"money: cap ${d['max_usd']:.2f}, spent ${spent_nano(job) / 1e9:.4f}"]
    changed = environment_changed(job, cfg) if cfg is not None else None
    if changed:
        out += [f"environment: {changed}", f'next: argus abandon {job.id} "<why>"']
    if d.get("human_steered"):                  # SPEC_DRAFT_CALL_PATH 2.4
        out.append("human-steered: a redraft was given a reviewer's note")
    if d.get("reader_steered"):                 # `argus queue retry`: the first drafter was given the patch readers' findings (models), not a human's note
        out.append("reader-steered: the drafter was given the patch readers' findings on a rejected attempt of this issue")
    for sid_, s_ in d["stages"].items():        # SPEC_REDRAFT_FROM_PREVIOUS Rev 1, 8
        if s_.get("from"):
            out.append(f"{sid_} started from draft {s_['from']} ({str(s_.get('previous_sha256'))[:12]}), given to the drafter as data written by a model")
    if d.get("conflict_steered"):               # a redraft after the agent reported that the draft's own tests cannot pass
        out.append("conflict-steered: the drafter was given the harness's facts after the agent reported unpassable tests of the draft")
    for sid, s in d["stages"].items():
        out.append(f"  {sid} {s['kind']}: {s.get('status', 'running')} cap ${s['cap_usd']:.4f}"
                   + (f" spent ${s['usd']:.4f}" if s.get("usd") is not None else "")
                   + (f"; note: {s['note'][:80]}" + ("..." if len(s["note"]) > 80 else "") if s.get("note") else ""))
    accepted = any(s["kind"] == "draft" and s.get("status") == "DRAFTED" for s in d["stages"].values())
    if d["state"] == AWAITING_APPROVAL or (d["state"] == DRAFT_FAILED and accepted):
        st, path = _last_draft(job)
        sha = draft_sha(path)
        draft = json.loads(path.read_text(encoding="utf-8"))
        c = draft["contract"]
        if d["state"] == DRAFT_FAILED:
            out.append(f"the latest redraft failed; the last accepted draft is from {st['run_id']}")
        out += [*conflict_lines(draft), f"draft {sha[:12]} ({job.runs / st['run_id'] / 'DRAFT_REVIEW.md'})",
                "writable: " + ", ".join(c["scope"]["writable"]),
                *[f"validation {v['id']}{_env(v)}: {' '.join([v['executable'], *v['args']])}" for v in c["validation"]],
                *changed_lines(job, draft),
                *leak_lines(job, draft),
                *repro_lines(job),
                *example_lines(job),
                *call_path_lines(path, draft),
                f"approve: argus approve {job.id} --sha {sha[:12]}"]
    if d["state"] in (AWAITING_RESEARCH_REVIEW, RESEARCH_INCONCLUSIVE):
        out += _handoff_lines(job)
    out += _attempt_lines(job)
    out += _submit_lines(job)
    out += _estimate_lines(job)
    if d["state"] in (REVIEW_READY, REVIEW_INVALID):
        out += _review_lines(job, last_agent(job)[1]["review"])
        out += repro_patched_lines(job)
        if d["state"] == REVIEW_READY:
            out += example_audit_lines(job)
    out += judge_lines(job)
    if d["state"] == APPLIED:
        why = _why(job)
        as_is = {True: "the patch as it was", False: "changes that differ from the patch"}.get(why.get("as_is"),
                                                                                             "changes not compared")
        out.append(f"applied: commit {why.get('commit')} ({as_is})" + (f" (by {why['by']})" if why.get("by") else "")
                   + (f"; note: {why['note']}" if why.get("note") else ""))
        if isinstance(why.get("accepted_concerns"), str):
            out.append("applied with accepted concerns: " + exl.clean(why["accepted_concerns"], 500))
    if d["state"] in (DRAFT_FAILED, AGENT_FAILED, BLOCKED, REJECTED, ABANDONED, RESEARCH_FAILED):
        why = _why(job)
        out.append(f"why: {why.get('reason') or 'not recorded'}" + (f" (by {why['by']})" if why.get("by") else ""))
        if d["state"] == AGENT_FAILED:
            out.append(_agent_result(job))
            last = _last_conflict(job)
            out += report_conflict_lines(job, last)
            out += detection_lines(job)
        blocked = last[0] if d["state"] == AGENT_FAILED else None
        redraftable = d["state"] == AGENT_FAILED and _draft_test_conflict_note(job) is not None
        _res = _last_result(job)
        _killed = d["state"] == AGENT_FAILED and (last_agent(job)[1] or {}).get("status") == "INTERRUPTED"
        may_redraft = (d["state"] == AGENT_FAILED and not redraftable and _redraft_refusal(job) is None
                       and (_res or {}).get("blocked_reason") not in ("sandbox_unavailable", "provider_failed"))
        nxt = {DRAFT_FAILED: [f"argus redraft {job.id}", f'argus reject {job.id} "<why>"'],
               AGENT_FAILED: ([f'argus abandon {job.id} "<why>" and a new job that names the file(s)',
                               f"argus retry {job.id} --not-a-conflict"] if blocked == "test_conflict"
                              else [f"argus redraft {job.id}  (the agent says the draft's own tests cannot pass)",
                                    f"argus retry {job.id}  (if you judge the tests right)", f'argus abandon {job.id} "<why>"'] if redraftable
                              else [f'argus redraft {job.id} --note "<what the draft got wrong>"  (the agent was stopped; it left no result, so retry cannot continue it)',
                                    f'argus abandon {job.id} "<why>"'] if _killed and may_redraft
                              else [f"argus retry {job.id}", f'argus redraft {job.id} --note "<what the draft got wrong>"  (if the draft itself is the problem)',
                                    f'argus abandon {job.id} "<why>"'] if may_redraft
                              else [f"argus retry {job.id}", f'argus abandon {job.id} "<why>"']),
               BLOCKED: [f'argus abandon {job.id} "<why>"'],
               RESEARCH_FAILED: [f'argus abandon {job.id} "<why>"']}.get(d["state"])
        if nxt:
            out.append("next: " + "  |  ".join(nxt))
    return "\n".join(map(clean, out))
