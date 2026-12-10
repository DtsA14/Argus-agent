"""A job of kind "project_research" (docs/reviews/SPEC_PROJECT_RESEARCH.md Rev 1, SPEC_PROJECT_RESEARCH_PR3.md Rev 1): one question about one project,
answered by a reader that sees a frozen, secret-screened copy of the project at one commit and submits findings the harness checked.

  argus pread new --repo NAME --question-file F [--commit SHA]     a job, then the reader's one run
  argus pread report JOB                                           the report of a finished job
  argus status | resume | abandon JOB                              (the generic commands)

  NEW -> READING -> REPORT_READY | FAILED | BLOCKED;  every state -> ABANDONED.

One attempt: a failed run is not tried again (the answer is a new job); `resume` finishes the run a crash cut off, from its memo, never buying a step twice.
The copy (codetask/snapshot_plan.py) is made after the confirmation and removed before the job reaches a terminal state, so a finished job holds a report and
the run's ledger, never the project. The report is made by the harness (project_reader.render_report) from what passed the quote gate.
"""
import hashlib
import json
import os
import re
import shutil
from pathlib import Path

from acceptance import intake
from codetask import issue_writer as iw
from codetask import project_reader as pr
from codetask import snapshot_plan as sp
from codetask.drafter import _write
from harness import redact
from harness.redact import scrub_value

from . import issue as ri
from . import job as rj

SECTION = "project_research"
READING, REPORT_READY, FAILED = "READING", "REPORT_READY", "FAILED"
NEW, BLOCKED, ABANDONED = rj.NEW, rj.BLOCKED, rj.ABANDONED
LEGAL = {(NEW, READING), (NEW, BLOCKED), (READING, REPORT_READY), (READING, FAILED), (READING, BLOCKED)} | \
        {(s, ABANDONED) for s in (NEW, READING, REPORT_READY, FAILED, BLOCKED)}
STAGE = "r1"
REPORT_JSON, REPORT_MD = "report.json", "REPORT.md"
QUESTION_MIN = 20
REF = re.compile(r"[A-Za-z0-9._/-]{1,100}")


def _settings(cfg):
    if SECTION not in cfg:
        raise rj.Refused(f"the config has no {SECTION} section; nothing was started")
    return cfg[SECTION]


def repos(cfg):
    """{name: {path, ref?}} of the projects the reader may read (SPEC_PROJECT_RESEARCH_ALL_REPOS): every repository the issue and PRD forms offer (`issue_writer.repos`, the path
    only: the ref is HEAD, the commit the PRD writer reads too), and the projects of `project_research.repos` (their own path and ref; one of the same name wins over the
    issue_writer's). Never a path from the caller."""
    out = {}
    base = (cfg.get("issue_writer") or {}).get("repos") if isinstance(cfg, dict) else None
    if isinstance(base, dict):
        for n, r in base.items():
            if isinstance(n, str) and isinstance(r, dict) and isinstance(r.get("path"), str):
                out[n] = {"path": r["path"]}
    own = _settings(cfg).get("repos") or {}
    for n, r in own.items():
        out[n] = r
    return out


def repo_of(cfg, name):
    """(path, ref) of a project the reader may read, or Refused: never a path from the caller."""
    known = repos(cfg)
    if not isinstance(name, str) or name not in known:
        raise rj.Refused(f"project {name!r} is not one the reader may read ({', '.join(sorted(known))}); nothing was started")
    r = known[name]
    ref = str(r.get("ref") or "HEAD")
    if not REF.fullmatch(ref) or ref.startswith("-"):
        raise rj.Refused(f"the ref {ref!r} of project {name!r} is not a branch or commit name; nothing was started")
    return str(Path(r["path"]).expanduser()), ref


def question_problem(cfg, text):
    """Why a question is not allowed, or None: 20 characters after strip, the configured maximum, plain text, and nothing that looks like a key (it
    goes to the model provider, and a job file only scrubs the keys this process has registered)."""
    if not isinstance(text, str) or len(text.strip()) < QUESTION_MIN:
        return f"the question has fewer than {QUESTION_MIN} characters"
    why = iw.text_problem(text, "the question", int(_settings(cfg)["question_max"]))
    if why:
        return why
    raw = text.encode("utf-8", "backslashreplace")
    if any(p.search(raw) for p in sp.CONTENT_PATTERNS) or any(v.encode("utf-8") in raw for v in redact.registered()):
        return "the question looks like it holds a key or a secret; it goes to the model provider"
    return None


def branch_of(path, ref):
    """The branch name `ref` stands for ('HEAD' is whatever the checkout is on, a job branch for a project Argus built), for the screen; '' when detached."""
    try:
        b = intake.git(path, "rev-parse", "--abbrev-ref", ref, clean=True).decode().strip()
    except intake.IntakeError:
        return ""
    return "" if b == "HEAD" and ref == "HEAD" else b


def resolve_commit(path, ref):
    """The full sha `ref` names in the project (clean git: no inherited GIT_* variable)."""
    return intake.git(path, "rev-parse", "--verify", f"{ref}^{{commit}}", clean=True).decode().strip()


def _preflight(cfg):
    s = _settings(cfg)
    cap, turn = float(s["max_usd"]), float(s["turn"]["cap_usd"])
    if not (cap > 0 and turn > 0 and turn <= cap + 1e-12):
        raise rj.Refused(f"{SECTION}: turn.cap_usd (${turn:.2f}) must be more than 0 and at most max_usd (${cap:.2f}); nothing was started")
    ri._preflight(cfg, cap, SECTION)
    return cap


def _preread_key(cfg, deps, jobs_dir, repo_path, role=None):
    """With --key-file, the key's value is registered before the copy is planned, so a project file that holds the very key is withheld. This is for the
    confirmation screen; the guarantee is the re-plan inside `live` (a typed key is only known there). The same forbidden directories as `live`."""
    files = rj.key_files(deps.key_file)
    if not files:
        return
    forbidden = list(deps.key_forbidden) + [Path(jobs_dir), repo_path]
    for name, _var, _kind, _shape in rj._needs_key(cfg, [role or _settings(cfg)["role"]], ()):
        path = files.get(name) if isinstance(files, dict) else files
        if path:
            key = rj.read_key_file(path, forbidden)
            if key:
                redact.register(key)


def _screen(job, cfg, what):
    s = _settings(cfg)
    i, snap = job.data["inputs"], job.data["snapshot"]
    c = snap["counts"]
    held = sum(v for k, v in c.items() if k != "kept")
    model = cfg["roles"][s["role"]]["model"]
    return "\n".join([
        f"project reader: {what} for job {job.id}",
        f"project {i['repo_name']} ({i['ref']}{' = ' + i['branch'] if i.get('branch') and i['branch'] != i['ref'] else ''}) at {i['commit'][:12]}: {c['kept']} files in a read-only copy, {held} left out "
        f"({c['withheld_name']} by name, {c['withheld_content']} by content, {c['binary']} binary, {c['large']} large)",
        f"model {model}; run cap ${float(s['turn']['cap_usd']):.2f}; job cap ${job.data['max_usd']:.2f}, spent ${rj.spent_nano(job) / 1e9:.4f}",
        f"the files of the copy and your question go to {_provider(cfg, model)}; nothing else leaves the machine"])


def _provider(cfg, model):
    """'OpenRouter -> Anthropic' from the config: the model's provider and, for a gateway model, the upstream pinned for it."""
    prov = model.split(":", 1)[0]
    name = {"openrouter": "OpenRouter", "gemini": "Google (Gemini)"}.get(prov, prov)
    up = ((cfg.get("gateway_models") or {}).get(model) or {}).get("upstream")
    if isinstance(up, (list, tuple)) and up:
        return f"{name} -> {', '.join(str(u).capitalize() for u in up)}"
    return name


def new(*, repo, question, cfg, deps, jobs_dir=rj.JOBS, commit=None, job_id=None, via=None, rules_sha=None):
    """A new job, the confirmation, then the reader's run. Returns the job. via: where it was started (`ui`: the chat's daily cap counts a job created
    via "ui", so an id given with it is the exact shape of a harness id, as for the other kinds)."""
    s = _settings(cfg)
    if via is not None and via not in rj.VIA:
        raise rj.Refused(f"via {via!r} is not one of {', '.join(rj.VIA)}; nothing was started")
    if via is not None and job_id is not None:
        from . import research as rr
        why = rr.ui_job_id_problem(job_id, deps.clock())
        if why:
            raise rj.Refused(f"{why}; nothing was started")
    if rules_sha is not None and rules_sha != sp.RULES_SHA:
        raise rj.Refused("the card was made with other secret-screening rules than this command has (the program changed since the card); ask again; nothing was started")
    path, ref = repo_of(cfg, repo)
    why = question_problem(cfg, question)
    if why:
        raise rj.Refused(f"{why}; nothing was started")
    if commit is not None and not sp.FULL_SHA.fullmatch(commit):
        raise rj.Refused("--commit must be the full sha (40 lowercase hex characters), as the card shows it; nothing was started")
    cap = _preflight(cfg)
    try:
        sha = resolve_commit(path, ref)
    except intake.IntakeError as e:
        raise rj.Refused(f"project {repo} ({ref}): {e}; nothing was started") from e
    if commit is not None and commit != sha:
        raise rj.Refused(f"project {repo}: {ref} is {sha[:12]} now, not {commit[:12]} (it moved since the card); nothing was started")
    if deps.assume_yes and not rj.key_files(deps.key_file):
        raise rj.Refused("--yes needs --key-file: without a key file the run is confirmed in the terminal; nothing was started")
    _preread_key(cfg, deps, jobs_dir, path)
    why = question_problem(cfg, question)                   # again: a key value registered just now may be in the question
    if why:
        raise rj.Refused(f"{why}; nothing was started")
    try:
        plan = sp.plan_snapshot(path, sha)
    except (intake.IntakeError, OSError) as e:
        raise rj.Refused(f"project {repo}: {e}; nothing was started") from e
    job_id = job_id or rj.new_job_id()
    if not rj.JOB_ID.fullmatch(job_id):                       # fullmatch: JOB_ID's `$` accepts a trailing newline
        raise rj.Refused(f"{job_id!r} is not a job id; nothing was started")
    job = rj.Job(Path(jobs_dir) / job_id)
    if job.file.exists():
        raise rj.Refused(f"job {job_id} already exists")
    with job.lock():
        if job.data is not None:
            raise rj.Refused(f"job {job_id} already exists")
        job.data = {"job": job_id, "kind": "project_research", "state": NEW, "created_at": deps.clock(), "max_usd": cap,
                    "inputs": {"repo": path, "repo_name": repo, "ref": ref, "branch": branch_of(path, ref), "commit": sha, "question": question.strip()},
                    "snapshot": plan.public(), "stages": {}, "log": []}
        job.note(deps, "created", by=os.environ.get("USER"), **({"via": via} if via else {}))
        try:
            with rj.live(deps, rj.stage_config(cfg, float(s["turn"]["cap_usd"])), [s["role"]], _screen(job, cfg, "a new question"), job=job):
                _run(job, cfg, deps, fresh=True)
        except rj.Refused:
            if job.data["state"] == NEW:
                job.move(ABANDONED, deps, reason="not started: not confirmed or no key")
            raise
    return job


def resume(job, cfg, deps):
    """Finish the run a crash cut off (the caller holds the job's lock)."""
    if job.data["state"] != READING:
        raise rj.Refused(f"job {job.id} is {job.data['state']}: nothing to resume")
    s = _settings(cfg)
    _preflight(cfg)
    _preread_key(cfg, deps, job.dir.parent, job.data["inputs"]["repo"])
    with rj.live(deps, rj.stage_config(cfg, float(s["turn"]["cap_usd"])), [s["role"]], _screen(job, cfg, "resume the run"), job=job):
        _run(job, cfg, deps, fresh=False)
    return job


def _drop_copy(job):
    """The copy of the project is never kept: removed before a terminal state (a crash between the two leaves a job a resume ends again)."""
    run = job.runs / f"{job.id}-{STAGE}"
    for name in ("source", "source.part"):
        shutil.rmtree(run / name, ignore_errors=True)


def _run(job, cfg, deps, *, fresh):
    s = _settings(cfg)
    i = job.data["inputs"]
    st = job.data["stages"].get(STAGE)
    if st is None:
        cap = round(float(s["turn"]["cap_usd"]), 6)
        left = rj.left_usd(job)
        if left + 1e-12 < cap:
            job.move(BLOCKED, deps, stage=STAGE, reason=f"budget: ${left:.4f} left, the run's cap is ${cap:.2f}")
            return
        if job.data["state"] == NEW:                       # a crash between this move and the stage record leaves READING without a stage: the resume goes on from here
            job.move(READING, deps, stage=STAGE, by=os.environ.get("USER"))
        job.data["stages"][STAGE] = {"kind": "project_read", "run_id": f"{job.id}-{STAGE}", "cap_usd": cap, "started_at": deps.clock()}
        job.note(deps, "stage_started", stage=STAGE)
        st = job.data["stages"][STAGE]
    run_id = st["run_id"]
    run_dir = job.runs / run_id
    again = (run_dir / "checkpoints.sqlite").exists()
    finished = (run_dir / "result.json").exists()           # a run that ended replays from its memo without the copy
    source = run_dir / "source"
    plan = None
    if not finished and not source.is_dir():
        try:
            plan = sp.plan_snapshot(i["repo"], i["commit"])  # the key is registered by now (live): the plan the confirmation showed must be this one
        except (intake.IntakeError, OSError) as e:
            return _cannot_copy(job, st, deps, fresh, e)
        if plan.snapshot_sha256 != job.data["snapshot"]["snapshot_sha256"]:
            if fresh:
                st.update(ended_at=deps.clock(), status=pr.BLOCKED, usd=0.0)
                job.move(ABANDONED, deps, reason="the copy changed after the confirmation (a key value or a file); nothing was read")
            raise rj.Refused("the project's copy is not the one this job was confirmed for (a key value or a file changed): `argus abandon` it "
                             "and ask again; nothing was read" if not fresh else "the copy changed after the confirmation; the job was abandoned, nothing was read")
        try:
            source = sp.make_source(run_dir, i["repo"], i["commit"], plan)
        except (intake.IntakeError, OSError) as e:
            return _cannot_copy(job, st, deps, fresh, e)
    inputs = {"repo_name": i["repo_name"], "commit": i["commit"], "question": i["question"], "counts": job.data["snapshot"]["counts"],
              "max_usd": st["cap_usd"]}
    deps.echo(rj.running(job, "project reader", run_id))
    scfg = rj.stage_config(cfg, st["cap_usd"])
    r = pr.run_reader(run_id=run_id, runs_dir=job.runs, cfg=scfg, inputs=inputs, resume=again, models=deps.models, prepare=lambda d: source,
                      section=SECTION)
    deps.echo(f"{STAGE} finished: {r.get('status')} (${r.get('usd_billed', 0):.4f})")
    st.update(ended_at=deps.clock(), status=r.get("status"), usd=r.get("usd_billed"))
    if r.get("status") != pr.REPORTED:
        _drop_copy(job)
        job.move(BLOCKED if r.get("status") == pr.BLOCKED else FAILED, deps, stage=STAGE, reason=r.get("stop_reason"))
        return
    _write_report(job, r)
    _drop_copy(job)
    job.move(REPORT_READY, deps, stage=STAGE)


def _cannot_copy(job, st, deps, fresh, e):
    if not fresh:
        raise rj.Refused(f"job {job.id}: the project's copy cannot be made again ({e}); `argus abandon` it and ask again")
    if st is not None:
        st.update(ended_at=deps.clock(), status=pr.BLOCKED, usd=0.0)
    job.move(BLOCKED, deps, stage=STAGE, reason=f"the repository cannot be copied: {e}")


def _write_report(job, r):
    """report.json and REPORT.md, atomically, from the checked result with every registered key value scrubbed; the sha of REPORT.md goes into the job."""
    i = job.data["inputs"]
    meta = {"repo_name": i["repo_name"], "ref": i["ref"], "commit": i["commit"], "counts": job.data["snapshot"]["counts"]}
    written = scrub_value(r["written"])
    md = pr.render_report(written, meta)
    doc = scrub_value({**written, **meta, "files_read": r.get("files_read"), "snapshot": job.data["snapshot"]})
    _write(job.dir / REPORT_JSON, json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
    _write(job.dir / REPORT_MD, md)
    job.data["report_sha256"] = hashlib.sha256(md.encode("utf-8")).hexdigest()


def report_text(job):
    """REPORT.md of a REPORT_READY job, or Refused: the wrong kind or state, or a file that is not the one that was written."""
    d = job.data
    if d.get("kind") != "project_research":
        raise rj.Refused(f"job {job.id} is not a project research job")
    if d["state"] != REPORT_READY:
        raise rj.Refused(f"job {job.id} is {d['state']}: only a finished job (REPORT_READY) has a report")
    try:
        raw = (job.dir / REPORT_MD).read_bytes()
    except OSError:
        raise rj.Refused(f"job {job.id}: its report cannot be read") from None
    if hashlib.sha256(raw).hexdigest() != d.get("report_sha256"):
        raise rj.Refused(f"job {job.id}: REPORT.md is not the report that was written (its sha differs)")
    return raw.decode("utf-8")


def status_lines(job):
    d = job.data
    i, snap = d["inputs"], d["snapshot"]
    c = snap["counts"]
    out = [f"project {i['repo_name']} ({i['ref']}) at {i['commit'][:12]}: {c['kept']} files read from, "
           f"{sum(v for k, v in c.items() if k != 'kept')} left out"]
    if d["state"] == REPORT_READY:
        try:
            answer = json.loads((job.dir / REPORT_JSON).read_text(encoding="utf-8")).get("answer", "")
        except (OSError, ValueError):
            answer = ""
        out += [f"the model's text: {' '.join(answer.split())[:300]}", f"the whole report: argus pread report {job.id}"]
    elif d["state"] in (FAILED, BLOCKED):
        last = next((e for e in reversed(d.get("log") or []) if e.get("what") == "state"), {})
        if last.get("reason"):
            out.append(f"why: {last['reason']}")
    elif d["state"] == READING:
        out.append(f"a crash cut the run off: argus resume {job.id}")
    return out
