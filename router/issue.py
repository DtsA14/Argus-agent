"""A job of kind "issue" (docs/reviews/SPEC_ISSUE_WRITER.md section 3): a conversation with the issue writer.

  argus issue new --repo NAME --message-file F     a job, the human's first message, then the writer's turn w1
  argus issue reply JOB --message-file F           the human's next message, then the next turn
  argus issue start JOB --sha SHA                  a code job (`argus code`) from the last issue, the one the human saw

  NEW -> WRITING (wN) -> AWAITING_HUMAN -> WRITING (reply) -> ... ; WRITING -> WRITE_FAILED (a reply tries again)
  AWAITING_HUMAN -> HANDED_OFF (start: a code job exists from the issue; the issue job ends there)
  BLOCKED when a turn cannot be funded or the provider fails; every state but HANDED_OFF -> ABANDONED.

The repository is frozen when the job is made (its path and the commit HEAD is then); every turn's read tools see a copy
of that commit's tracked files, never the live repository. A human message is in job.json before its turn starts, so a
crash never loses it; a resume continues the turn that was interrupted. The job's ledgers fund every turn: a turn starts
only when what is left of the job cap funds its whole cap. job.json's log uses only the entries the public snapshot
allows (router/stage_data.py LOG_WHAT); the conversation and the issue are never published.
"""
import hashlib
import json
import math
import os
import shutil
import subprocess
from pathlib import Path

from acceptance import intake
from codetask import issue_writer as iw
from codetask.drafter import _write

from . import example_gate as eg
from . import job as rj

WRITING, AWAITING_HUMAN, WRITE_FAILED, HANDED_OFF = "WRITING", "AWAITING_HUMAN", "WRITE_FAILED", "HANDED_OFF"
NEW, BLOCKED, ABANDONED = rj.NEW, rj.BLOCKED, rj.ABANDONED
LEGAL = {(NEW, WRITING), (NEW, BLOCKED), (WRITING, AWAITING_HUMAN), (WRITING, WRITE_FAILED), (WRITING, BLOCKED),
         (AWAITING_HUMAN, WRITING), (WRITE_FAILED, WRITING), (AWAITING_HUMAN, HANDED_OFF)} | \
        {(s, ABANDONED) for s in (NEW, WRITING, AWAITING_HUMAN, WRITE_FAILED, BLOCKED)}
REPLYABLE = (AWAITING_HUMAN, WRITE_FAILED)
ISSUE = "issue.txt"
CODE_MAX_USD = 1.50             # K3: a code job started from an issue job never has a larger cap (checked on the config); 1.00 until 2026-12-10 (Atha, PENDING H61)



def _settings(cfg, section="issue_writer"):
    """The config section of the writer (the issue writer's, or the PRD writer's: SPEC_PRD_WRITER 4.3)."""
    if section not in cfg:
        raise rj.Refused(f"the config has no {section} section; nothing was started")
    return cfg[section]


def repo_of(cfg, name):
    """(path, environment) of a repository the writer may read (K2), or Refused: never a path from the caller."""
    repos = _settings(cfg).get("repos") or {}
    if not isinstance(name, str) or name not in repos:
        raise rj.Refused(f"repository {name!r} is not one of issue_writer.repos ({', '.join(sorted(repos))}); "
                         "nothing was started")
    r = repos[name]
    return str(Path(r["path"]).expanduser()), r["environment"]


def message_problem(cfg, text, first):
    hi = int(_settings(cfg)["message_max" if first else "reply_max"])
    return iw.text_problem(text, "the message", hi)


def _preflight(cfg, cap, section="issue_writer"):
    """The writer's model is priced and allowed, its limits hold for it, and a whole turn fits the job cap: checked
    before anything is created or paid."""
    from harness.llm import check_priced
    from models import gateway
    from models.registry import ConfigError, ModelRef
    s = _settings(cfg, section)
    role = s["role"]
    if role not in cfg.get("roles", {}):
        raise rj.Refused(f"{section}.role {role!r} is not in the config; nothing was started")
    turn = float(s["turn"]["cap_usd"])
    if not (math.isfinite(cap) and cap + 1e-9 >= turn):
        raise rj.Refused(f"the job cap ${cap:.2f} does not fund one turn (${turn:.2f}); nothing was started")
    scfg = rj.stage_config(cfg, turn)
    label = "issue writer" if section == "issue_writer" else section.replace("_", " ")
    try:
        ref = ModelRef.parse(scfg["roles"][role]["model"])
        check_priced(scfg, ref, f"{label} (role {role!r})")
        gateway.check_use(scfg, role, ref)
        iw.settings(scfg, section)
    except (ConfigError, KeyError, ValueError) as e:
        raise rj.Refused(f"{label} (role {role!r}): {e}; nothing was started") from e


def _screen(job, cfg, what):
    s = _settings(cfg)
    i = job.data["inputs"]
    runs = iw.has_runner(cfg, i["environment"])
    return "\n".join([
        f"issue writer: {what} for job {job.id}",
        f"repository {i['repo_name']} at {i['commit'][:12]} (read-only copy), environment {i['environment']}",
        f"model {cfg['roles'][s['role']]['model']}; turn cap ${float(s['turn']['cap_usd']):.2f}; "
        f"job cap ${job.data['max_usd']:.2f}, spent ${rj.spent_nano(job) / 1e9:.4f}",
        "the repository's files and the conversation go to the model provider",
        *(["example code written by the model RUNS in the sandbox (RunExample and the gate: no network, the repository read-only, "
           f"image {str(job.data.get('environment_image'))[:19]}); the turn is no longer read-only"] if runs else [])])


def _pin_environment(job, cfg):
    """Before every turn in an environment that runs examples (SPEC_EXAMPLE_GATE 4(1)): its image is pinned in the job (a job from
    before the gate is pinned at its next turn) and a turn on another image is refused, as a code job's `environment_changed`
    refuses it: a gate result of one image is not a result of another."""
    env = job.data["inputs"]["environment"]
    if not iw.has_runner(cfg, env):
        return
    if "environment_image" not in job.data:
        image, problem = rj.environment_pin(cfg, env)
        if problem:
            raise rj.Refused(f"{problem}; nothing was started")
        job.data["environment_image"] = image
        job.save()
        return
    why = rj.environment_changed(job, cfg)
    if why:
        raise rj.Refused(f"job {job.id}: {why}; nothing was started")


def new(*, repo, message=None, cfg, deps, jobs_dir=rj.JOBS, job_id=None, via=None, from_findings=None, findings_dir=None):
    """A new issue job with the human's first message, then the writer's first turn. Returns the job. from_findings: ids of open findings of the repository
    (SPEC_FINDINGS_INBOX): the first message is then built by the harness from their texts (never together with a message)."""
    s = _settings(cfg)
    path, env = repo_of(cfg, repo)
    built = None
    if from_findings is not None:
        if message is not None:
            raise rj.Refused("--from-findings and a message cannot be used together; nothing was started")
        from router import findings as fnd
        fdir = findings_dir or fnd.default_dir(jobs_dir)
        fnd.sync(path, repo, jobs_dir=jobs_dir, findings_dir=fdir, deps=deps, via=via)
        with fnd.Store(fdir, path, repo) as st:
            message, built = fnd.request_from(st, from_findings)
    why = message_problem(cfg, message, first=True)
    if why:
        raise rj.Refused(f"{why}; nothing was started")
    if via is not None and via not in rj.VIA:
        raise rj.Refused(f"via {via!r} is not one of {', '.join(rj.VIA)}; nothing was started")
    cap = float(s["max_usd"])
    _preflight(cfg, cap)
    try:
        commit = intake.git(path, "rev-parse", "--verify", "HEAD^{commit}").decode().strip()
    except intake.IntakeError as e:
        raise rj.Refused(f"repository {repo}: {e}; nothing was started") from e
    job_id = job_id or rj.new_job_id()
    if not rj.JOB_ID.match(job_id):
        raise rj.Refused(f"{job_id!r} is not a job id")
    job = rj.Job(Path(jobs_dir) / job_id)
    if job.file.exists():
        raise rj.Refused(f"job {job_id} already exists")
    with job.lock():
        if job.data is not None:                       # the same id won the lock after a quick refusal of the first start
            raise rj.Refused(f"job {job_id} already exists")
        job.data = {"job": job_id, "kind": "issue", "state": NEW, "created_at": deps.clock(), "max_usd": cap,
                    "inputs": {"repo": path, "repo_name": repo, "commit": commit, "environment": env, **({"from_findings": built} if built else {})},
                    "conversation": [{"from": "human", "at": deps.clock(), "text": message.strip(), **({"built": "from_findings"} if built else {})}],
                    "stages": {}, "log": []}
        job.note(deps, "created", by=os.environ.get("USER"), **({"via": via} if via else {}))
        try:
            try:
                _pin_environment(job, cfg)
            except rj.Refused as e:
                job.move(ABANDONED, deps, reason=f"not started: {str(e)[:200]}")
                raise
            with rj.live(deps, rj.stage_config(cfg, float(s["turn"]["cap_usd"])), [s["role"]],
                         _screen(job, cfg, "first turn"), job=job):
                job.move(WRITING, deps, stage=_next_sid(job))
                _turn(job, cfg, deps)
        except rj.Refused:
            if job.data["state"] == NEW:
                job.move(ABANDONED, deps, reason="not started: not confirmed or no key")
            raise
    return job


def reply(job_id, message, *, cfg, deps, jobs_dir=rj.JOBS, via=None):
    """The human's next message, recorded before its turn starts, then the writer's next turn. Returns the job."""
    job = rj.open_job(job_id, jobs_dir)
    with job.lock():
        if job.data.get("kind") != "issue":
            raise rj.Refused(f"job {job.id} is not an issue job; nothing was started")
        code = _settle(job, jobs_dir, deps)
        if code is not None:                        # code review: never write on beside a live code job
            raise rj.Refused(f"job {job.id} was already handed to code job {code.id} (a start was cut off); "
                             "nothing was started")
        if job.data["state"] not in REPLYABLE:
            raise rj.Refused(f"job {job.id} is {job.data['state']}: a reply is taken when the writer waits for the human "
                             "(AWAITING_HUMAN) or its last turn failed (WRITE_FAILED)")
        why = message_problem(cfg, message, first=False)
        if why:
            raise rj.Refused(f"{why}; nothing was started")
        if via is not None and via not in rj.VIA:
            raise rj.Refused(f"via {via!r} is not one of {', '.join(rj.VIA)}; nothing was started")
        _preflight(cfg, job.data["max_usd"])
        s = _settings(cfg)
        left = rj.left_usd(job)
        if left + 1e-12 < float(s["turn"]["cap_usd"]):        # before the limits, the confirmation and the key
            raise rj.Refused(f"job {job.id}: ${left:.4f} of the job cap is left, less than one turn "
                             f"(${float(s['turn']['cap_usd']):.2f}); nothing was started")
        _pin_environment(job, cfg)
        with rj.live(deps, rj.stage_config(cfg, float(s["turn"]["cap_usd"])), [s["role"]],
                     _screen(job, cfg, "next turn"), job=job):
            job.data["conversation"].append({"from": "human", "at": deps.clock(), "text": message.strip()})
            job.move(WRITING, deps, stage=_next_sid(job), by=os.environ.get("USER"), **({"via": via} if via else {}))
            _turn(job, cfg, deps)
    return job


def resume(job, cfg, deps):
    """Continue the turn a crash interrupted (the caller holds the job's lock)."""
    if job.data["state"] != WRITING:
        raise rj.Refused(f"job {job.id} is {job.data['state']}: nothing to resume")
    s = _settings(cfg)
    _preflight(cfg, job.data["max_usd"])
    _pin_environment(job, cfg)
    with rj.live(deps, rj.stage_config(cfg, float(s["turn"]["cap_usd"])), [s["role"]],
                 _screen(job, cfg, "resume the turn"), job=job):
        _turn(job, cfg, deps)
    return job


def _turns(job):
    return sorted((k for k, v in job.data["stages"].items() if v["kind"] == "write"), key=lambda k: int(k[1:]))


def _next_sid(job):
    """The turn the job is in: the last one when it has not ended (a resume), else the next."""
    t = _turns(job)
    if t and job.data["stages"][t[-1]].get("status") is None:
        return t[-1]
    return f"w{len(t) + 1}"


def last_issue(job):
    """(text, sha256) of the job's last written issue, or (None, None)."""
    p = job.dir / ISSUE
    if not p.exists():
        return None, None
    raw = p.read_bytes()
    return raw.decode("utf-8"), hashlib.sha256(raw).hexdigest()


def _snapshot(run_dir, repo, commit):
    """The turn's read-only view: the frozen commit's tracked files, written once into <run>/source (a resume finds it).
    IntakeError for a commit that is not plain files (a symlink, a submodule)."""
    source = Path(run_dir) / "source"
    if not source.is_dir():
        part = Path(run_dir) / "source.part"
        if part.exists():
            shutil.rmtree(part)
        part.mkdir(parents=True)
        intake.write_tree(repo, commit, part, ())
        os.replace(part, source)
    return source


def _turn(job, cfg, deps):
    """The writer's turn wN under the job's lock: funded from what the job's ledgers leave, then its result."""
    s = _settings(cfg)
    sid = _next_sid(job)
    st = job.data["stages"].get(sid)
    if st is None:
        cap = round(float(s["turn"]["cap_usd"]), 6)
        left = rj.left_usd(job)
        if left + 1e-12 < cap:
            job.move(BLOCKED, deps, stage=sid, reason=f"budget: ${left:.4f} left for {sid}, its cap is ${cap:.2f}")
            return
        job.data["stages"][sid] = {"kind": "write", "run_id": f"{job.id}-{sid}", "cap_usd": cap,
                                   "started_at": deps.clock()}
        job.note(deps, "stage_started", stage=sid)
        st = job.data["stages"][sid]
    run_id = st["run_id"]
    again = (job.runs / run_id / "checkpoints.sqlite").exists()
    previous, _ = last_issue(job)
    i = job.data["inputs"]
    inputs = {"repo": i["repo_name"], "commit": i["commit"], "environment": i["environment"],
              "conversation": [{"from": m["from"], "text": m["text"]} for m in job.data["conversation"]],
              "previous_issue": previous, "notes": job.data.get("repo_notes"), "max_usd": st["cap_usd"]}
    try:
        source = _snapshot(job.runs / run_id, i["repo"], i["commit"])
    except (intake.IntakeError, OSError) as e:
        # Before any model call: a commit the copy refuses (a symlink, a submodule) would fail every resume the same way
        st.update(ended_at=deps.clock(), status=iw.BLOCKED, usd=0.0)
        job.move(BLOCKED, deps, stage=sid, reason=f"the repository cannot be copied: {e}")
        return
    deps.echo(rj.running(job, f"issue writer {sid}", run_id))
    scfg = rj.stage_config(cfg, st["cap_usd"])
    r = iw.run_writer(run_id=run_id, runs_dir=job.runs, cfg=scfg, inputs=inputs, resume=again, models=deps.models,
                      prepare=lambda run_dir: source, example_runner=deps.example_runner)
    deps.echo(f"{sid} finished: {r.get('status')} (${r.get('usd_billed', 0):.4f})")
    # The turn's end is ONE save (the move): the stage's status, the issue and the reply together. A crash before it
    # leaves the stage open, and a resume replays the run from its committed result, never buying a turn again.
    st.update(ended_at=deps.clock(), status=r.get("status"), usd=r.get("usd_billed"))
    if r.get("status") != iw.WRITTEN:
        job.move(BLOCKED if r.get("status") == iw.BLOCKED else WRITE_FAILED, deps, stage=sid,
                 reason=r.get("stop_reason"))
        return
    w = r["written"]
    if w.get("notes"):                              # the writer's notes for its later turns (amendment 2)
        job.data["repo_notes"] = w["notes"]
    if w["issue"] is None:                          # a reply only: the last issue (if any) stays the one to start
        job.data["conversation"].append({"from": "writer", "at": deps.clock(), "stage": sid, "text": w["reply"],
                                         "clashes": [], "questions": w["questions"]})
        job.move(AWAITING_HUMAN, deps, stage=sid)
        return
    _write(job.runs / run_id / ISSUE, w["issue"])
    _write(job.dir / ISSUE, w["issue"])
    sha = hashlib.sha256(w["issue"].encode("utf-8")).hexdigest()
    job.data["conversation"].append({"from": "writer", "at": deps.clock(), "stage": sid, "text": w["reply"],
                                     "issue_sha256": sha, "clashes": w["clashes"], "questions": w["questions"],
                                     **({"examples": w["examples"]} if w.get("examples") else {})})     # the card's data (T2)
    job.data["issue_sha256"] = sha
    job.move(AWAITING_HUMAN, deps, stage=sid)


def start(job_id, *, sha, cfg, deps, jobs_dir=rj.JOBS, via=None):
    """A code job from the job's last issue, the one the human saw (sha: 12+ hex of its sha256), on the frozen commit and
    the repository's environment, with issue_writer.code_max_usd. The code job's id is recorded before it is started,
    so a start cut off by a crash never starts a second one: the next start (or reply) settles it first. Returns
    (issue job, code job)."""
    job = rj.open_job(job_id, jobs_dir)
    with job.lock():
        if job.data.get("kind") != "issue":
            raise rj.Refused(f"job {job.id} is not an issue job; nothing was started")
        if job.data["state"] != AWAITING_HUMAN:
            raise rj.Refused(f"job {job.id} is {job.data['state']}: an issue is started when the writer waits for the "
                             "human (AWAITING_HUMAN)")
        if via is not None and via not in rj.VIA:
            raise rj.Refused(f"via {via!r} is not one of {', '.join(rj.VIA)}; nothing was started")
        text, seen = last_issue(job)
        if text is None or seen != job.data.get("issue_sha256"):
            raise rj.Refused(f"job {job.id}: the issue file is missing or is not the one the writer wrote; nothing was "
                             "started")
        sha = sha.strip().lower() if isinstance(sha, str) else sha
        if not isinstance(sha, str) or not rj.SHA_SEEN.fullmatch(sha) or not seen.startswith(sha):
            raise rj.Refused(f"the issue is {seen[:12]}, not the {sha!r} given: start the issue status shows (at least "
                             "its first 12 characters); nothing was started")
        try:
            cap = float(_settings(cfg)["code_max_usd"])
        except (KeyError, TypeError, ValueError):
            cap = math.nan
        if not (0 < cap <= CODE_MAX_USD):
            raise rj.Refused(f"issue_writer.code_max_usd must be a number more than 0 and at most "
                             f"${CODE_MAX_USD:.2f}; nothing was started")
        code = _settle(job, jobs_dir, deps)
        if code is not None:                        # a start cut off after its code job was made: that is the handoff
            return job, code
        code_id = rj.new_job_id()
        job.data["handoff"] = {"job": code_id, "issue_sha256": seen, "code_issue_sha256": _sha(text.strip()),
                               "at": deps.clock(), **({"via": via} if via else {})}
        job.save()
        i = job.data["inputs"]
        try:
            rj.start_code(repo=i["repo"], commit=i["commit"], issue=text, cfg=cfg, deps=deps, max_usd=cap,
                          jobs_dir=jobs_dir, job_id=code_id, environment=i["environment"], from_findings=i.get("from_findings"))
        except rj.Refused:
            _settle(job, jobs_dir, deps)            # made and then refused: handed off; made nothing (or nothing ran): forgot
            raise
        job.move(HANDED_OFF, deps, reason=f"code job {code_id}")
        return job, rj.open_job(code_id, jobs_dir)


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _handed(job, jobs_dir):
    """The code job a recorded handoff made: it exists, holds that handoff's issue on the job's frozen commit and
    repository, and has not ended without running a stage (ABANDONED or BLOCKED before its first stage, e.g. not
    confirmed or an intake that failed); else None."""
    h = job.data.get("handoff")
    if not h:
        return None
    try:
        code = rj.open_job(h["job"], jobs_dir)
    except rj.Refused:
        return None
    ci, i = code.data.get("inputs") or {}, job.data["inputs"]
    if (not isinstance(ci.get("issue"), str) or _sha(ci["issue"]) != h.get("code_issue_sha256")
            or ci.get("commit") != i["commit"] or ci.get("repo") != str(Path(i["repo"]).resolve())):
        return None
    if code.data.get("state") in (rj.ABANDONED, rj.BLOCKED) and not code.data.get("stages"):
        return None
    return code


def _settle(job, jobs_dir, deps):
    """A recorded handoff (a start a crash or a refusal cut off), under the job's lock: HANDED_OFF to its code job when
    that was made (returned), else the record is dropped (None)."""
    if not job.data.get("handoff"):
        return None
    code = _handed(job, jobs_dir)
    if code is None:
        job.data.pop("handoff")
        job.save()
        return None
    job.move(HANDED_OFF, deps, reason=f"code job {code.id}")
    return code


def moved(job):
    """How many commits the repository's HEAD is past the frozen commit (0 when it is that commit), or None when that
    cannot be told (the commit is not an ancestor any more, or git fails or is too slow)."""
    i = job.data["inputs"]
    try:
        intake.git(i["repo"], "merge-base", "--is-ancestor", i["commit"], "HEAD")
        return int(intake.git(i["repo"], "rev-list", "--count", f"{i['commit']}..HEAD").decode().strip())
    except (intake.IntakeError, ValueError, OSError, subprocess.SubprocessError):
        return None


def example_lines(info):
    """The lines for the examples of an issue the writer wrote (the card's data, T2): what each did on the frozen commit, the tier
    moves between submits, the reason for none, or the note that the environment has no runner. Text the code of an example
    printed is cleaned and labelled as data."""
    if not isinstance(info, dict):
        return []
    out = []
    if info.get("results"):
        out += eg.intake_lines(("results", info["results"]))
    if info.get("no_examples"):
        out.append(f"no examples: {iw.ex.clean(info['no_examples'], 160)} (the writer's reason)")
    if info.get("note"):
        out.append(f"examples: not run ({iw.ex.clean(info['note'], 160)})")
    out += [f"example {m['id']}: written as {m['from']}, sent again as {m['to']}" for m in info.get("tier_moves") or []
            if isinstance(m, dict)]
    return out


def status_lines(job):
    """The issue job for `argus status`: the last reply, the issue file, the clashes and questions, what comes next."""
    d = job.data
    out = [f"repository {d['inputs']['repo_name']} at {d['inputs']['commit'][:12]}, environment "
           f"{d['inputs']['environment']}; {len(_turns(job))} turn(s)"]
    writer = [m for m in d.get("conversation") or [] if m["from"] == "writer"]
    if writer:
        last = writer[-1]
        if d.get("issue_sha256"):
            out.append(f"issue {d['issue_sha256'][:12]}: {job.dir / ISSUE}")
        out.append(f"reply ({last['stage']}): {last['text']}")
        # the clashes of the issue a start would use: a reply without an issue after it names none of its own
        wrote = next((m for m in reversed(writer) if m.get("issue_sha256") == d.get("issue_sha256")), last)
        out += [f"clash: {c['file']}:{c['line']} {c['why']}" for c in wrote["clashes"]]
        out += example_lines(wrote.get("examples"))
        out += [f"question: {q}" for q in last["questions"]]
    if d["state"] == HANDED_OFF and d.get("handoff"):
        out.append(f"handed off to code job {d['handoff']['job']}: argus status {d['handoff']['job']}")
    elif d.get("handoff"):
        out.append(f"a start was cut off (code job {d['handoff']['job']}); the next start or reply settles it")
    if d["state"] == AWAITING_HUMAN:
        n = moved(job)
        if n is None or n > 0:
            out.append("the repository moved since this job was made: "
                       + (f"{n} commit(s)" if n is not None else "the frozen commit is no longer below HEAD")
                       + "; start still uses the frozen commit")
        if d.get("issue_sha256"):
            out.append(f"next: argus issue start {job.id} --sha {d['issue_sha256'][:12]}")
    if d["state"] in REPLYABLE:
        out.append(f"next: argus issue reply {job.id} --message-file <file>  |  argus abandon {job.id} \"<why>\"")
    return out
