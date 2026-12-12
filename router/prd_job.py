"""A job of kind "prd" (docs/reviews/SPEC_PRD_WRITER.md section 4): a conversation with the PRD writer.

  argus prd new --repo NAME --message-file F     a job, the human's first message, then the writer's turn w1
  argus prd reply JOB --message-file F [--rebase]  the human's next message, then the next turn
  (status, abandon, resume are the ordinary `argus status|abandon|resume`; the folder is checked and approved by the
  ordinary `argus prd check|approve`, which this module never calls and never bypasses)

  NEW -> WRITING (wN) -> AWAITING_HUMAN -> WRITING (reply) -> ... ; WRITING -> WRITE_FAILED (a reply tries again)
  BLOCKED when a turn cannot be funded or the repository's state refuses it (a provider failure is WRITE_FAILED, 2026-11-24); every state but
  ABANDONED -> ABANDONED. There is no HANDED_OFF and no "approved": `argus prd approve` makes a queue from a folder and
  leaves the job as it is (it can still be replied to, until a queue is waiting on the repository).

Every turn's folder is jobs/<id>/prd-wN/ (PRD.md, issues.json, issue-N.md: the bytes the gate checked), written as
prd-wN.part and renamed, so a crash never leaves half a folder and a resume writes the same one. A folder a later turn or
an abandon replaces gets a file SUPERSEDED: `argus prd approve` refuses a folder with a file it does not know.
"""
import hashlib
import json
import os
import shutil
from pathlib import Path

from acceptance import intake
from codetask import issue_writer as iw
from codetask import prd_writer as pw
from codetask import snapshot_plan as sp

from . import issue as ri
from . import job as rj
from . import k2
from . import prd as rp
from . import prd_refs
from . import project_research as ppr
from . import queue as rq

NEW, WRITING, AWAITING_HUMAN, WRITE_FAILED = rj.NEW, ri.WRITING, ri.AWAITING_HUMAN, ri.WRITE_FAILED
BLOCKED, ABANDONED = rj.BLOCKED, rj.ABANDONED
SECTION = "prd_writer"          # the config section that holds the writer's role, caps and limits
LEGAL = {(NEW, WRITING), (NEW, BLOCKED), (WRITING, AWAITING_HUMAN), (WRITING, WRITE_FAILED), (WRITING, BLOCKED),
         (AWAITING_HUMAN, WRITING), (WRITE_FAILED, WRITING)} | \
        {(s, ABANDONED) for s in (NEW, WRITING, AWAITING_HUMAN, WRITE_FAILED, BLOCKED)}
REPLYABLE = (AWAITING_HUMAN, WRITE_FAILED)
MARK = "SUPERSEDED"


def _settings(cfg):
    return ri._settings(cfg, SECTION)


def item_max(cfg):
    """The characters one issue of a PRD may have (its text, the clash list the harness adds and the examples block): `prd_writer.item_max`, read by router/queue.item_max, the
    one number for the writer's gate and the queue's check (SPEC_PRD_LIMITS_36K)."""
    _settings(cfg)
    return rq.item_max(cfg)


def message_problem(cfg, text, first):
    return iw.text_problem(text, "the message", int(_settings(cfg)["message_max" if first else "reply_max"]))


def _preflight(cfg, cap):
    ri._preflight(cfg, cap, SECTION)


def _no_code_runs(*a, **k):
    raise rj.Refused("a text-only PRD runs no code, not even in the sandbox")


def is_text_only(job):
    """True for a job the writer runs on a repository of `prd_writer.text_only_repos` (SPEC_K2_STEP1 Rev 1 R1)."""
    return (job.data.get("inputs") or {}).get("text_only") is True


def _text_only_repo(cfg, name):
    """(path, ref) of a text-only repository, or Refused: never a path from the caller. (K2's config rules are checked once, by `runner.load_config`.)"""
    r = k2.text_only_repos(cfg).get(name)
    if r is None:
        raise rj.Refused(f"repository {name!r} is not one of the text-only repositories; nothing was started")
    ref = str(r.get("ref") or "HEAD")
    if not ppr.REF.fullmatch(ref) or ref.startswith("-"):
        raise rj.Refused(f"prd_writer.text_only_repos.{name}.ref {ref!r} is not a branch or commit name; nothing was started")
    return str(Path(r["path"]).expanduser()), ref


def _check_mode(job, cfg):
    """A job that names a text-only repository is a text-only job and a text-only job names one that is still listed: otherwise Refused (a flag dropped, or a
    config changed, never turns a text-only PRD into one with a queue or the other way round)."""
    i = job.data["inputs"]
    name = i["repo_name"]
    listed = name in k2.text_only_repos(cfg)
    if is_text_only(job) != listed:
        raise rj.Refused(f"job {job.id}: {name} is {'' if listed else 'not '}a text-only repository now, and the job says {'text only' if is_text_only(job) else 'an ordinary repository'}; nothing was started")
    if listed:
        path, ref = _text_only_repo(cfg, name)
        if i["repo"] != path or i["ref"] != ref:
            raise rj.Refused(f"job {job.id}: its repository path or ref is not the one the configuration names for {name}; nothing was started")


def _repo_state(cfg, repo_name, commit, queues_dir, jobs_dir):
    """The repository's side of a queue made from this PRD, checked with the queue's own validator and a placeholder issue,
    before any model call: HEAD is still the frozen commit, no unfinished queue on the repository, the config holds. Raises
    Refused. The model cannot fix any of this, so it is never sent to it (SPEC_PRD_WRITER 3.5)."""
    cap = float(ri._settings(cfg)["code_max_usd"])
    rq.validate_new(repo=repo_name, commit=commit, max_usd=cap, issues=["preflight"], cfg=cfg, queues_dir=queues_dir,
                    jobs_dir=jobs_dir)


def max_usd_for(cfg, n, text_only=False):
    """The queue's money a PRD of n issues proposes: n jobs' caps, at most the queue ceiling. The harness sets it. A text-only PRD makes no queue: 0."""
    if text_only:
        return 0
    return min(rq.QUEUE_MAX_USD, n * float(ri._settings(cfg)["code_max_usd"]))


def _snapshot_ok(snap, commit):
    """The snapshot a text-only job froze (plan.public()): its commit is the job's and its counts and sha have the shape `_screen` and the compare read."""
    return (isinstance(snap, dict) and snap.get("commit") == commit and isinstance(snap.get("snapshot_sha256"), str) and sp.FULL_SHA.fullmatch(snap["snapshot_sha256"]) is not None
            and isinstance(snap.get("counts"), dict) and all(type(snap["counts"].get(k)) is int for k in ("kept", "withheld_name", "withheld_content", "binary", "large")))


def _valid(job):
    """The job.json of a PRD job holds what this module writes, in the types it writes (SPEC_PRD_WRITER 4.7); a damaged one
    is Refused, never half-read. (No job kind checks its keys today: this one does.)"""
    d = job.data
    i = d.get("inputs")
    text_only = isinstance(i, dict) and i.get("text_only") is True
    keys = ("repo", "repo_name", "commit", "ref") if text_only else ("repo", "repo_name", "commit", "environment")
    ok = (isinstance(i, dict) and all(isinstance(i.get(k), str) for k in keys)
          and (not text_only or ("environment" not in i and _snapshot_ok(d.get("snapshot"), i["commit"])))
          and isinstance(d.get("conversation"), list) and isinstance(d.get("stages"), dict)
          and isinstance(d.get("prd_turns", []), list)
          and all(isinstance(t, dict) and isinstance(t.get("turn"), str) and isinstance(t.get("folder_sha"), str)
                  and isinstance(t.get("items"), int) for t in d.get("prd_turns", []))
          and (d.get("repo_notes") is None or isinstance(d.get("repo_notes"), str))
          and prd_refs.valid(d.get("refs")))
    if not ok:
        raise rj.Refused(f"job {job.id}: job.json is not a PRD job's (a key is missing or of the wrong type); nothing was started")


def screen_facts(cfg, environment):
    """The facts of the go-live screen that do not depend on a job: the model, the turn cap and whether example code runs in the
    sandbox. The terminal's screen (_screen) and the chat's card (SPEC_CHAT_MANAGER 13.8) both read them from here, so they cannot drift."""
    s = _settings(cfg)
    return {"model": cfg["roles"][s["role"]]["model"], "turn_cap": float(s["turn"]["cap_usd"]),
            "has_runner": bool(iw.has_runner(cfg, environment))}


def _screen(job, cfg, what):
    i = job.data["inputs"]
    if is_text_only(job):
        c = job.data["snapshot"]["counts"]
        s = _settings(cfg)
        held = sum(v for k, v in c.items() if k != "kept")
        return "\n".join([
            f"PRD writer: {what} for job {job.id}",
            f"repository {i['repo_name']} ({i['ref']}) at {i['commit'][:12]}: {c['kept']} files in a read-only copy, {held} left out; text only: no queue, no code job and no example code can come from this PRD",
            f"model {cfg['roles'][s['role']]['model']}; turn cap ${float(s['turn']['cap_usd']):.2f}; job cap ${job.data['max_usd']:.2f}, spent ${rj.spent_nano(job) / 1e9:.4f}",
            "the files of the copy and the conversation go to the model provider",
            *[f"reference repository {r['name']} at {r['commit'][:12]}: its README.md and file list go to the model provider too (read only)" for r in job.data.get("refs") or ()]])
    f = screen_facts(cfg, i["environment"])
    return "\n".join([
        f"PRD writer: {what} for job {job.id}",
        f"repository {i['repo_name']} at {i['commit'][:12]} (read-only copy), environment {i['environment']}",
        f"model {f['model']}; turn cap ${f['turn_cap']:.2f}; "
        f"job cap ${job.data['max_usd']:.2f}, spent ${rj.spent_nano(job) / 1e9:.4f}",
        "the repository's files and the conversation go to the model provider",
        *[f"reference repository {r['name']} at {r['commit'][:12]}: its README.md and file list go to the model provider too (read only)" for r in job.data.get("refs") or ()],
        *(["example code written by the model RUNS in the sandbox (RunExample and the gate of the first issue: no network, the "
           f"repository read-only, image {str(job.data.get('environment_image'))[:19]}); the turn is no longer read-only"]
          if f["has_runner"] else [])])


def _preread_key(cfg, deps, jobs_dir, path):
    ppr._preread_key(cfg, deps, jobs_dir, Path(path), role=_settings(cfg)["role"])


def new(*, repo, message, cfg, deps, jobs_dir=rj.JOBS, queues_dir=rq.QUEUES, job_id=None, refs=(), via=None, commit=None, rules_sha=None):
    """A new PRD job with the human's first message, then the writer's first turn. Returns the job. refs: names of registered repositories whose README and file list
    the writer reads as data (SPEC_PRD_REFS); read before anything is made, frozen in the job. via: where it was started (SPEC_CHAT_MANAGER 13.3):
    the chat's daily cap counts a job created via "ui", so an id given with it must be the exact shape of a harness id."""
    if via is not None and via not in rj.VIA:
        raise rj.Refused(f"via {via!r} is not one of {', '.join(rj.VIA)}; nothing was started")
    if via is not None and job_id is not None:
        from . import research as rr
        why = rr.ui_job_id_problem(job_id, deps.clock())
        if why:
            raise rj.Refused(f"{why}; nothing was started")
    s = _settings(cfg)
    text_only = repo in k2.text_only_repos(cfg)
    ref = plan = None
    if text_only:
        path, ref = _text_only_repo(cfg, repo)
        env = None
    else:
        path, env = ri.repo_of(cfg, repo)
        if commit is not None or rules_sha is not None:
            raise rj.Refused("--commit and --rules-sha belong to a text-only repository; nothing was started")
    why = message_problem(cfg, message, first=True)
    if why:
        raise rj.Refused(f"{why}; nothing was started")
    cap = float(s["max_usd"])
    _preflight(cfg, cap)
    if text_only:
        if rules_sha is not None and rules_sha != sp.RULES_SHA:
            raise rj.Refused("the card was made with other secret-screening rules than this command has (the program changed since the card); ask again; nothing was started")
        if commit is not None and not sp.FULL_SHA.fullmatch(commit):
            raise rj.Refused("--commit must be the full sha (40 lowercase hex characters), as the card shows it; nothing was started")
        try:
            sha = ppr.resolve_commit(path, ref)
        except intake.IntakeError as e:
            raise rj.Refused(f"repository {repo} ({ref}): {e}; nothing was started") from e
        if commit is not None and commit != sha:
            raise rj.Refused(f"repository {repo}: {ref} is {sha[:12]} now, not {commit[:12]} (it moved since the card); nothing was started")
        commit = sha
        _preread_key(cfg, deps, jobs_dir, path)         # the key's value is registered before the copy is planned: a file that holds it is withheld
        try:
            plan = sp.plan_snapshot(path, commit)
        except (intake.IntakeError, OSError) as e:
            raise rj.Refused(f"repository {repo}: {e}; nothing was started") from e
    else:
        try:
            commit = intake.git(path, "rev-parse", "--verify", "HEAD^{commit}").decode().strip()
        except intake.IntakeError as e:
            raise rj.Refused(f"repository {repo}: {e}; nothing was started") from e
        _repo_state(cfg, repo, commit, queues_dir, jobs_dir)
    ref_data = prd_refs.read_all(cfg, refs, target=repo)
    job_id = job_id or rj.new_job_id()
    if not rj.JOB_ID.fullmatch(job_id):               # fullmatch: JOB_ID's `$` accepts a trailing newline (SPEC_CHAT_APP 12.10 item 9)
        raise rj.Refused(f"{job_id!r} is not a job id")
    job = rj.Job(Path(jobs_dir) / job_id)
    if job.file.exists():
        raise rj.Refused(f"job {job_id} already exists")
    with job.lock():
        if job.data is not None:
            raise rj.Refused(f"job {job_id} already exists")
        job.data = {"job": job_id, "kind": "prd", "state": NEW, "created_at": deps.clock(), "max_usd": cap,
                    "inputs": ({"repo": path, "repo_name": repo, "commit": commit, "ref": ref, "text_only": True} if text_only
                               else {"repo": path, "repo_name": repo, "commit": commit, "environment": env}),
                    "conversation": [{"from": "human", "at": deps.clock(), "text": message.strip()}],
                    "stages": {}, "log": [], "prd_turns": [], "queues_dir": str(queues_dir), **({"refs": ref_data} if ref_data else {}),
                    **({"snapshot": plan.public()} if text_only else {})}
        job.note(deps, "created", by=os.environ.get("USER"), **({"via": via} if via else {}))
        try:
            try:
                if not text_only:
                    ri._pin_environment(job, cfg)
            except rj.Refused as e:
                job.move(ABANDONED, deps, reason=f"not started: {str(e)[:200]}")
                raise
            with rj.live(deps, rj.stage_config(cfg, float(s["turn"]["cap_usd"])), [s["role"]],
                         _screen(job, cfg, "first turn"), job=job):
                if text_only:                       # nothing has gone to the model yet: the plan made now, with a typed key registered, is the one the job freezes
                    try:
                        job.data["snapshot"] = sp.plan_snapshot(path, commit).public()
                    except (intake.IntakeError, OSError) as e:
                        raise rj.Refused(f"repository {repo}: {e}; nothing was started") from e
                job.move(WRITING, deps, stage=ri._next_sid(job))
                _turn(job, cfg, deps, queues_dir)
        except rj.Refused:
            if job.data["state"] == NEW:
                job.move(ABANDONED, deps, reason="not started: not confirmed or no key")
            raise
    return job


def reply(job_id, message, *, cfg, deps, jobs_dir=rj.JOBS, queues_dir=rq.QUEUES, rebase=False, via=None):
    """The human's next message, recorded before its turn starts, then the writer's next turn. rebase: the commit is frozen
    again at the repository's HEAD now, the notes (about the old commit) are dropped and the whole gate runs again."""
    if via is not None and via not in rj.VIA:
        raise rj.Refused(f"via {via!r} is not one of {', '.join(rj.VIA)}; nothing was started")
    job = rj.open_job(job_id, jobs_dir)
    with job.lock():
        if job.data.get("kind") != "prd":
            raise rj.Refused(f"job {job.id} is not a PRD job; nothing was started")
        _valid(job)
        _check_mode(job, cfg)
        if job.data["state"] not in REPLYABLE:
            raise rj.Refused(f"job {job.id} is {job.data['state']}: a reply is taken when the writer waits for the human "
                             "(AWAITING_HUMAN) or its last turn failed (WRITE_FAILED)")
        why = message_problem(cfg, message, first=False)
        if why:
            raise rj.Refused(f"{why}; nothing was started")
        _preflight(cfg, job.data["max_usd"])
        i = job.data["inputs"]
        commit = i["commit"]
        text_only = is_text_only(job)
        if text_only:
            _text_only_repo(cfg, i["repo_name"])
        if rebase:
            try:
                commit = (ppr.resolve_commit(i["repo"], i["ref"]) if text_only
                          else intake.git(i["repo"], "rev-parse", "--verify", "HEAD^{commit}").decode().strip())
            except intake.IntakeError as e:
                raise rj.Refused(f"repository {i['repo_name']}: {e}; nothing was started") from e
        if not text_only:
            _repo_state(cfg, i["repo_name"], commit, queues_dir, Path(jobs_dir))
        s = _settings(cfg)
        left = rj.left_usd(job)
        if left + 1e-12 < float(s["turn"]["cap_usd"]):
            raise rj.Refused(f"job {job.id}: ${left:.4f} of the job cap is left, less than one turn "
                             f"(${float(s['turn']['cap_usd']):.2f}); nothing was started")
        if not text_only:
            ri._pin_environment(job, cfg)
        else:
            _preread_key(cfg, deps, Path(jobs_dir), i["repo"])
        with rj.live(deps, rj.stage_config(cfg, float(s["turn"]["cap_usd"])), [s["role"]],
                     _screen(job, cfg, "next turn"), job=job):
            if rebase:
                if text_only:                       # the key is registered by now (live): the new commit and its plan are stored together, before the job moves
                    try:
                        job.data["snapshot"] = sp.plan_snapshot(i["repo"], commit).public()
                    except (intake.IntakeError, OSError) as e:
                        raise rj.Refused(f"repository {i['repo_name']}: {e}; nothing was started") from e
                i["commit"] = commit
                job.data["repo_notes"] = None
            job.data["conversation"].append({"from": "human", "at": deps.clock(), "text": message.strip()})
            job.move(WRITING, deps, stage=ri._next_sid(job), by=os.environ.get("USER"), actor=rj.actor(via), **({"via": via} if via else {}))
            if rebase:
                mark_superseded(job)            # the folders of the old commit can no longer be the one to check
            job.data["queues_dir"] = str(queues_dir)
            _turn(job, cfg, deps, queues_dir)
    return job


def resume(job, cfg, deps, queues_dir=None):
    """Continue the turn a crash interrupted (the caller holds the job's lock)."""
    if job.data["state"] != WRITING:
        raise rj.Refused(f"job {job.id}: {job.data['state']}: nothing to resume")
    _valid(job)
    _check_mode(job, cfg)
    s = _settings(cfg)
    queues = Path(queues_dir or job.data.get("queues_dir") or rq.QUEUES)     # the directory `new` and `reply` were given
    _preflight(cfg, job.data["max_usd"])
    i = job.data["inputs"]
    if is_text_only(job):
        _text_only_repo(cfg, i["repo_name"])
        _preread_key(cfg, deps, job.dir.parent, i["repo"])
    else:
        _repo_state(cfg, i["repo_name"], i["commit"], queues, job.dir.parent)    # before the key, the confirmation and the money
        ri._pin_environment(job, cfg)
    with rj.live(deps, rj.stage_config(cfg, float(s["turn"]["cap_usd"])), [s["role"]],
                 _screen(job, cfg, "resume the turn"), job=job):
        _turn(job, cfg, deps, queues)
    return job


def folder_of(job, sid):
    return job.dir / f"prd-{sid}"


def _write_folder(job, sid, files):
    """prd-<sid>/ from the checked bytes: written aside and renamed, so a crash leaves no half folder and a resume (which
    runs this again with the same bytes) leaves exactly one."""
    final, part = folder_of(job, sid), job.dir / f"prd-{sid}.part"
    for p in (part, final):
        if p.exists():
            shutil.rmtree(p)
    part.mkdir()
    for name, data in files.items():
        (part / name).write_bytes(data)
    os.replace(part, final)


def mark_superseded(job, keep=None):
    """A file SUPERSEDED in every folder of the job but `keep`: read_folder refuses a folder with a file it does not know,
    so `argus prd approve` refuses these (B1 itself is unchanged)."""
    for d in sorted(job.dir.glob("prd-w*")):
        if d.is_dir() and not d.name.endswith(".part") and d.name != (f"prd-{keep}" if keep else None) \
                and not (d / MARK).exists():
            (d / MARK).write_text("a later turn or an abandon replaced this folder: do not approve it\n")


def _previous(job):
    """{prd_md, issues} of the job's last folder, as the writer wrote it, or None."""
    turns = job.data.get("prd_turns") or []
    if not turns:
        return None
    d = folder_of(job, turns[-1]["turn"])
    try:
        n = turns[-1]["items"]
        return {"prd_md": (d / "PRD.md").read_text("utf-8"),
                "issues": [(d / f"issue-{k}.md").read_text("utf-8") for k in range(1, n + 1)],
                "stale": turns[-1].get("commit") != job.data["inputs"]["commit"]}
    except (OSError, UnicodeDecodeError):
        return None


def _text_only_source(job, sid, run_id):
    """<run>/source for a text-only job: the F67 plan, never the plain copy. The plan is made now (the key is registered by now: a typed key is only known inside `live`) and
    must be the plan the job froze for its commit (`new` and a rebase store it inside `live`, with the commit): a key value or a file changed since is Refused, nothing is sent."""
    i, snap = job.data["inputs"], job.data["snapshot"]
    plan = sp.plan_snapshot(i["repo"], i["commit"])
    if snap.get("commit") != i["commit"] or plan.snapshot_sha256 != snap.get("snapshot_sha256"):
        raise rj.Refused(f"job {job.id}: the copy of {i['repo_name']} is not the one this job froze (a key value or a file changed): `argus abandon` it and ask again; nothing was sent")
    return sp.make_source(job.runs / run_id, i["repo"], i["commit"], plan)


def _turn(job, cfg, deps, queues_dir):
    """The writer's turn wN under the job's lock: funded from what the job's ledgers leave, then its result."""
    s = _settings(cfg)
    sid = ri._next_sid(job)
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
    i = job.data["inputs"]
    text_only = is_text_only(job)
    inputs = {"repo": i["repo_name"], "commit": i["commit"], "environment": k2.SENTINEL_ENV if text_only else i["environment"],
              "conversation": [{"from": m["from"], "text": m["text"]} for m in job.data["conversation"]],
              "previous": _previous(job), "notes": job.data.get("repo_notes"), "max_usd": st["cap_usd"],
              **({"refs": job.data["refs"]} if job.data.get("refs") else {})}
    try:
        source = _text_only_source(job, sid, run_id) if text_only else ri._snapshot(job.runs / run_id, i["repo"], i["commit"])
    except (intake.IntakeError, OSError, rj.Refused) as e:
        st.update(ended_at=deps.clock(), status=iw.BLOCKED, usd=0.0)
        job.move(BLOCKED, deps, stage=sid, reason=f"the repository cannot be copied: {e}"[:300])
        return
    jobs_dir = job.dir.parent

    advised = set()                     # H10: a signature WARN goes to the writer ONCE per turn; the same finding on a later submit is accepted

    def finish(result):
        files = pw.folder_files(result, repo=i["repo_name"], commit=i["commit"],
                                max_usd=max_usd_for(cfg, len(result["items"]), text_only))
        found, parsed = rp.check(files, cfg=cfg, queues_dir=queues_dir, jobs_dir=jobs_dir, text_only=text_only)
        blocks = [t for level, t in found if level == rp.BLOCK]
        advice = [t for level, t in found if level == rp.WARN and rp.SIG_TAG in t and t not in advised]
        advised.update(advice)
        advice = [t + " (advice, not a block: if the issue means it as written, submit it again unchanged)" for t in advice]
        if not blocks:
            return advice, None
        if not text_only and (parsed is None or parsed["valid"] is None):
            try:
                _repo_state(cfg, i["repo_name"], i["commit"], queues_dir, jobs_dir)
            except rj.Refused as e:
                return [], str(e)
        return blocks + advice, None

    deps.echo(rj.running(job, f"PRD writer {sid}", run_id))
    scfg = rj.stage_config(cfg, st["cap_usd"])
    if text_only:                       # no code runs, whatever the config says: the sentinel is no environment of the sandbox
        scfg = json.loads(json.dumps(scfg))
        ((scfg.get("sandbox") or {}).get("environments") or {}).pop(k2.SENTINEL_ENV, None)
    r = pw.run_prd_writer(run_id=run_id, runs_dir=job.runs, cfg=scfg, inputs=inputs, resume=again, models=deps.models,
                          prepare=lambda run_dir: source, finish=finish,
                          item_max=item_max(cfg), example_runner=_no_code_runs if text_only else deps.example_runner)
    deps.echo(f"{sid} finished: {r.get('status')} (${r.get('usd_billed', 0):.4f})")
    st.update(ended_at=deps.clock(), status=r.get("status"), usd=r.get("usd_billed"), rejections=r.get("rejections") or {})
    if r.get("status") != iw.WRITTEN:
        job.move(BLOCKED if r.get("status") == iw.BLOCKED else WRITE_FAILED, deps, stage=sid,
                 reason=r.get("stop_reason"))
        return
    w = r["written"]
    if w.get("notes"):
        job.data["repo_notes"] = w["notes"]
    if not w["items"]:                              # a reply only: the last folder (if any) stays the one to check
        job.data["conversation"].append({"from": "writer", "at": deps.clock(), "stage": sid, "text": w["reply"],
                                         "questions": w["questions"]})
        job.move(AWAITING_HUMAN, deps, stage=sid)
        return
    files = pw.folder_files(w, repo=i["repo_name"], commit=i["commit"], max_usd=max_usd_for(cfg, len(w["items"]), text_only))
    found, _ = rp.check(files, cfg=cfg, queues_dir=queues_dir, jobs_dir=jobs_dir, text_only=text_only)
    blocks = [t for level, t in found if level == rp.BLOCK]
    if blocks:      # a replayed accept (resume) is not gated again: the folder is checked once more before it is written
        try:
            if not text_only:
                _repo_state(cfg, i["repo_name"], i["commit"], queues_dir, jobs_dir)
            job.move(WRITE_FAILED, deps, stage=sid, reason="the folder no longer passes the check: " + "; ".join(blocks)[:300])
        except rj.Refused as e:
            job.move(BLOCKED, deps, stage=sid, reason=str(e)[:300])
        return
    sha = rp.folder_sha(files)
    _write_folder(job, sid, files)
    turn = {"turn": sid, "folder_sha": sha, "commit": i["commit"], "items": len(w["items"]), "submits": r.get("submits"),
            "rejections": r.get("rejections") or {}, "max_usd": max_usd_for(cfg, len(w["items"]), text_only),
            "touches": [it["touches"] for it in w["items"]], "creates": [it["creates"] for it in w["items"]],
            "clashes": [it["clashes"] for it in w["items"]],
            "examples": [it.get("examples") for it in w["items"]],          # the cards' data (T2): per item, what each example did
            "plain": [it.get("plain") for it in w["items"]],                # SPEC_PRD_PLAIN: per item, the writer's explanation for the room (None where it slipped); never in the folder
            "warnings": [t for level, t in found if level == rp.WARN]}
    job.data["prd_turns"] = [t for t in job.data.get("prd_turns", []) if t["turn"] != sid] + [turn]
    mark_superseded(job, keep=sid)
    job.data["conversation"].append({"from": "writer", "at": deps.clock(), "stage": sid, "text": w["reply"],
                                     "folder_sha": sha, "questions": w["questions"]})
    job.move(AWAITING_HUMAN, deps, stage=sid)


def status_lines(job):
    """The PRD job for `argus status`: the last reply, the folder with the line that checks it, what the writer named."""
    d = job.data
    i = d.get("inputs") or {}
    text_only = i.get("text_only") is True
    out = [f"repository {i.get('repo_name')} at {str(i.get('commit'))[:12]}, " + ("text only (no queue, no code job; Claude builds it through Atha)" if text_only else f"environment {i.get('environment')}")
           + f"; {len(ri._turns(job))} turn(s)"]
    if d.get("refs"):
        out.append("references: " + ", ".join(f"{r['name']}@{r['commit'][:12]}" for r in d["refs"]))
    queues = Path(d.get("queues_dir") or rq.QUEUES)
    writer = [m for m in d.get("conversation") or [] if m["from"] == "writer"]
    if writer:
        out.append("last reply: " + writer[-1]["text"])
    turns = d.get("prd_turns") or []
    here = job.dir.resolve()
    if turns and turns[-1].get("commit") != i.get("commit"):
        out.append("no folder for this commit yet (the repository was rebased after the last folder): reply to write one")
    elif turns:
        t = turns[-1]
        folder = folder_of(job, t["turn"]).resolve()
        out += [f"folder {t['folder_sha'][:12]}: {folder} ({t['items']} issue(s), {t.get('submits')} submit(s); "
                f"rejections {t.get('rejections') or {}}); " + ("text only: no queue money" if text_only else f"proposed queue money ${t.get('max_usd', 0):.2f}"),
                f"read: {folder}/PRD.md and issue-1.md ... issue-{t['items']}.md",
                "this PRD cannot be approved or queued: it is text" if text_only else f"check it: argus prd check {folder}"]
        for n, (touch, make, clash) in enumerate(zip(t["touches"], t["creates"], t["clashes"]), 1):
            title = ""
            try:
                title = (folder / f"issue-{n}.md").read_text("utf-8").split("\n", 1)[0]
            except OSError:
                pass
            out.append(f"  issue {n} {title!r}: touches {touch}; creates {make}; {len(clash)} clash(es)"
                       + "".join(f"\n    clash {c['file']} line {c['line']}: {c['why']}" for c in clash)
                       + "".join(f"\n    {line}" for line in ri.example_lines((t.get("examples") or [None] * n)[n - 1])))
        out += [f"  warning: {w}" for w in t.get("warnings") or []]
    if turns:
        try:
            for q in rq._all(queues):
                p = (q.get("prd") or {}).get("dir")
                if p and Path(p).resolve().parent == here:
                    out.append(f"  queue {q['id']} was made from {Path(p).name}")
        except OSError:
            pass
    if writer and writer[-1].get("questions"):
        out += [f"question: {q}" for q in writer[-1]["questions"]]
    return out
