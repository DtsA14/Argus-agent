"""`argus patch-read-run <job>`: the patch reader of an Argus job is a pair of models of Argus's own (docs/reviews/SPEC_KARTU_SETUJU.md 13.5), not a Claude session.

The first reader is Tencent Hy4 Flash, the second DeepSeek V4.1 Flash 1017; BOTH always read (since 2026-11-19). The patch is `ok` only when both said `ok`; a `concerns` of either closes it,
unless every `concerns` is an explicit `nit` of the two Argus readers (SPEC_PATCH_READER_SEVERITY: the pair is then `nit` and applies like `ok`). Each is given the fixed template of router/patch_read.py, the issue of the job, the files the patch
touches and the patch, as data, and nothing else; the reply must be one JSON object {verdict, note, severity (only with concerns)}. Every call goes through LLMCaller (a reservation before sending, an
entry in the ledger before and after, integer nano-dollars) and the cap of the run (`--cap-usd`) is TOTAL for the job's patch readings: the ledger sits in the job
directory (`patch_read_ledger.jsonl`) and a call starts only if the money already billed plus its worst case fits. The readings are written through
`patch_read.record` (reader kind `argus`, id `argus:<model>`), so the card and `argus apply` read them like any note; the only thing added to the job's log is one `patch_read_run` note (who started the reading: SPEC_CHAT_APPLY_REPLY 12 F2).

The card says what this is: statements of two models, not a proof that the patch was read, and not a human. The pair counts as TESTED only for these two models and
this template (`verification/reader_tests.json`, written by `python -m router.patch_trial write-tests` after a passing trial).
A reply that is not usable (not the asked JSON, cut at the output limit, an error) is not a reading: nothing is written and the run says so.
SPEC_READER_NO_VERDICT_RETRY: a reader whose reply is cut or is not the asked JSON is asked ONCE more (never after a verdict, never after a failed call); a reader is asked at most twice, each call under the same total cap."""
import fcntl
import hashlib
import json
import os
import re
from contextlib import contextmanager
from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage

from harness.errors import LLMCallFailed, ReservationExhausted
from harness.events import EventLog
from harness.llm import LLMCaller, is_truncated, reconcile_ledger
from router import job as rj
from router import patch_context as pc
from router import patch_read as pr
from router import patch_trial as pt
from router import t3b_run as tr

LEDGER = "patch_read_ledger.jsonl"
FIRST, SECOND = "hy4flash", "ds1017"                 # names of router.patch_trial.MODELS: the pair that passed the trial
FILES_MAX = 40
DIFF_FILE = re.compile(r"^\+\+\+ b/(.+)$", re.M)


def reader_id(name):
    return f"argus:{pt.MODELS[name][0]}"


def package(job_id, jobs_dir):
    """(job, sid, sha, patch text, issue): the patch the review recorded, checked like `record` checks it; Refused otherwise."""
    job = rj.open_job(job_id, jobs_dir)
    if job.data["state"] != rj.REVIEW_READY:
        raise rj.Refused(f"job {job_id}: it is {job.data['state']}: only a job with a review package to apply is read")
    sid, stage = rj.last_agent(job)
    review = (stage or {}).get("review") or {}
    if not (isinstance(sid, str) and pr.SID.fullmatch(sid) and review.get("dir")):
        raise rj.Refused(f"job {job_id}: there is no review package")
    rdir = Path(review["dir"])
    try:
        raw = (rdir / "changes.patch").read_bytes()
        prov = json.loads((rdir / "provenance.json").read_text(encoding="utf-8"))
        text = raw.decode("utf-8")
    except (OSError, ValueError) as e:
        raise rj.Refused(f"job {job_id}: the review package cannot be read ({type(e).__name__})")
    sha = hashlib.sha256(raw).hexdigest()
    if review.get("patch_sha256") != sha or (prov.get("patch") or {}).get("sha256") != sha:
        raise rj.Refused(f"job {job_id}: the patch on disk is not the one the review recorded")
    issue = (job.data.get("inputs") or {}).get("issue")
    if not isinstance(issue, str) or not issue.strip():
        raise rj.Refused(f"job {job_id}: the job has no issue text to read the patch against")
    return job, sid, sha, text, issue


def earlier_findings(job):
    """The findings of the patch readers on the rejected job a `queue retry` replaced (SPEC_READER_EARLIER_FINDINGS): the note of the FIRST drafter stage `d1`, only when it
    came from the readers (`note_by == "reader"` and `reader_steered`); "" for every other job, and for anything damaged. A later stage (a redraft's conflict or human note) is never read."""
    try:
        d1 = (job.data.get("stages") or {}).get("d1")
        note = d1.get("note") if isinstance(d1, dict) else None
        if job.data.get("reader_steered") is True and isinstance(d1, dict) and d1.get("note_by") == "reader" and isinstance(note, str) and note.strip():
            return note.strip()
    except Exception:           # advisory: a damaged job reads as a job with no earlier findings
        pass
    return ""


def bundle(job_id, jobs_dir, info=None):
    """(bundle text, sid, sha). `info`, when a dict, is filled with what the context holds (SPEC_READER_CONTEXT: the files the patch leans on, read at the job's base commit)."""
    job, sid, sha, text, issue = package(job_id, jobs_dir)
    inputs = job.data.get("inputs") or {}
    repo, commit = inputs.get("repo"), inputs.get("commit")
    globs = (job.data.get("protected_repo") or {}).get("globs") or []
    context, cinfo = pc.build(repo, commit, text, globs) if isinstance(repo, str) and isinstance(commit, str) and repo and commit else ("", {"shown": [], "not_shown": [], "not_shown_total": 0, "skipped": 0, "sha256": None, "absent": "no repo or commit in the job inputs"})
    if info is not None:
        info.update(cinfo)
    earlier = earlier_findings(job)
    if info is not None:
        info["earlier"] = {"count": earlier.count("\n- ") + 1 if earlier else 0, "sha256": hashlib.sha256(earlier.encode("utf-8")).hexdigest() if earlier else None}
    files = sorted(dict.fromkeys(DIFF_FILE.findall(text)))
    touches = ", ".join(files[:FILES_MAX]) + (f" (and {len(files) - FILES_MAX} more)" if len(files) > FILES_MAX else "") if files else "(none found in the patch)"
    return pr.render(issue, touches, "the job is REVIEW_READY: a review package exists; passing examples do not prove the patch is clean", text, context, earlier), sid, sha


@contextmanager
def _one_run_at_a_time(job_id, jobs_dir):
    """One patch reading of a job at a time, across processes (the chat and a terminal): the reader holds no job lock during its model calls (`patch_read.record`
    takes it for each write), so the ledger check "billed so far + worst case fits" is not atomic without this one (SPEC_CHAT_APPLY_REPLY 12 F14)."""
    job = rj.open_job(job_id, jobs_dir)
    fd = os.open(job.dir / ".patch_read_run.lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise rj.JobBusy(f"job {job_id} already has a patch reading running; nothing was started") from None
        yield
    finally:
        os.close(fd)


def run(job_id, *, cfg, deps, jobs_dir=rj.JOBS, cap_usd=0.20, max_output=100000, first=FIRST, second=SECOND, models=None, via=None, auto=False):
    """Read the patch of the job with the pair; returns a summary dict. `models` is for tests: {name: scripted chat model}. via: where it was started ("ui": the chat);
    the job log says who ran it."""
    if via is not None and via not in rj.VIA:
        raise rj.Refused(f"via {via!r} is not one of {', '.join(rj.VIA)}; nothing was started")
    with _one_run_at_a_time(job_id, jobs_dir):
        return _run(job_id, cfg=cfg, deps=deps, jobs_dir=jobs_dir, cap_usd=cap_usd, max_output=max_output, first=first, second=second, models=models, via=via, auto=auto)


def _run(job_id, *, cfg, deps, jobs_dir, cap_usd, max_output, first, second, models, via, auto=False):
    if not (isinstance(cap_usd, (int, float)) and 0 < cap_usd <= 2) or not (isinstance(max_output, int) and 500 <= max_output <= 100000):
        raise rj.Refused("--cap-usd is above 0 and at most 2; --max-output is 500 to 100000")
    cinfo = {}
    text, sid, sha = bundle(job_id, jobs_dir, cinfo)
    job = rj.open_job(job_id, jobs_dir)
    summary = {"job": job_id, "sha12": sha[:12], "readings": [], "final": None, "billed_usd": 0.0, "stopped": None, "template_sha256": pr.TEMPLATE_SHA256}
    if cinfo.get("failed"):
        summary["context_failed"] = cinfo["failed"]                 # a person sees that the readers had no context because of an error, not because there was nothing to show
    kind0, rec0 = pr.load(job.dir, sid, sha)
    resume = (kind0 in ("one", "concerns") and isinstance(rec0, dict) and rec0["reader"].get("kind") == "argus"
              and rec0["reader"].get("id") == reader_id(first) and "second" not in rec0)      # the first reading stands (ok or concerns): only the second is asked
    if kind0 in ("ok", "nit") or (kind0 == "concerns" and not resume):
        summary["final"] = kind0
        summary["stopped"] = f"the patch already has a final reading ({kind0}); nothing is read again"
        return summary
    plan = []
    for n, name in enumerate((first, second)):
        if n == 0 and resume:
            continue
        cfg_n, ref = pt._prepare(cfg, name, cap_usd, max_output, None)
        plan.append((name, cfg_n, ref, tr.worst_usd(cfg_n, ref, len(pr.INSTRUCTION) + len(text), max_output)))
    msg = "\n".join([f"patch reading of {job_id} ({sha[:12]}) by {reader_id(first)}, then {reader_id(second)} (both read, whatever the first says); the readings are notes of the job (patch_read_<sid>.json)",
                     f"worst case per call up to ${max(p[3] for p in plan):.4f}; cap TOTAL for this job's patch readings ${cap_usd:.2f}",
                     f"template {pr.TEMPLATE_SHA256[:12]}; ledger {job.dir / LEDGER}"])
    with rj.live(deps, plan[0][1], [pt.ROLE], msg):
        with job.lock():                                      # who started this reading, in the job log: written only once the run is confirmed (`live` can still refuse or be answered N); the readings are notes written under the lock, one by one
            if job.data["state"] != rj.REVIEW_READY:
                raise rj.Refused(f"job {job_id} is {job.data['state']}: only a REVIEW_READY job's patch is read; nothing was read")
            job.note(deps, "patch_read_run", sha12=sha[:12], cap_usd=cap_usd, actor=rj.actor(via), **({"via": via} if via else {}), **({"auto": True} if auto else {}))
        log = EventLog(job.dir / LEDGER)
        log.emit("patch_context", sha12=sha[:12], **{k: v for k, v in cinfo.items() if k != "earlier"})            # SPEC_READER_CONTEXT: what the readers were shown beside the diff (a failure shows as `failed`)
        if (cinfo.get("earlier") or {}).get("count"):
            log.emit("patch_findings", sha12=sha[:12], **cinfo["earlier"])      # what the readers were shown of the earlier attempt (count and hash, not the text)
        verdicts = []
        for name, cfg_n, ref, worst in plan:
            n = 1 if name == second else 0
            caller = LLMCaller(cfg_n, pt.ROLE, log, model=(models or {}).get(name))
            stop = False
            for step in (0, 1):                                    # SPEC_READER_NO_VERDICT_RETRY: a reader whose reply is cut or is not the asked JSON is asked ONCE more (step 1); every call has its own cap check and its own reservation
                totals = reconcile_ledger(log.read())[1]
                if not totals["usd_complete"]:
                    summary["stopped"] = "the ledger is not complete (a call without a price): stopped"
                    stop = True
                    break
                if totals["usd"] + worst > cap_usd:
                    summary["stopped"] = f"cost cap: billed ${totals['usd']:.6f} + worst case ${worst:.6f} > ${cap_usd:.2f}"
                    stop = True
                    break
                res = tr.reservation(len(text), max_output, worst)
                try:
                    reply = caller.call([SystemMessage(pr.INSTRUCTION), HumanMessage(text)], res,
                                        meta={"node": "patch_reader", "task": f"{job_id}-{sid}", "iteration": n + 1, "step": step})
                except (LLMCallFailed, ReservationExhausted) as e:        # a provider refusal, a timeout, a limit: not "no verdict", so not asked again
                    summary["readings"].append({"reader": reader_id(name), "usable": False, "why": f"call failed: {type(e).__name__}"})
                    stop = True
                    break
                got = None
                if is_truncated(reply):
                    why = "the reply was cut at the output limit"
                else:
                    why = "the reply is not the asked JSON"
                    got = pt.parse(tr.text_of(reply))
                if got is None:
                    summary["readings"].append({"reader": reader_id(name), "usable": False, "why": why, **({"retried": True} if step == 0 else {})})
                    if step == 0:
                        continue
                    stop = True
                    break
                verdict, note, severity = got
                try:
                    pr.record(job_id, sha, verdict, note, "argus", reader_id(name), deps=deps, jobs_dir=jobs_dir, second=(n == 1), severity=severity)
                except rj.Refused as e:                           # the job changed while the model read (a manual note, a new patch): the reading is not written
                    summary["readings"].append({"reader": reader_id(name), "usable": False, "why": f"not written: {str(e).split(': ', 1)[-1].split('; nothing')[0]}"})
                    stop = True
                    break
                summary["readings"].append({"reader": reader_id(name), "usable": True, "verdict": verdict, **({"severity": severity} if severity else {})})
                verdicts.append(verdict)                           # a `concerns` of the first reader does not stop the second: both readers' findings are wanted in one note
                break
            if stop:
                break
        summary["billed_usd"] = reconcile_ledger(log.read())[1]["usd"]
    kind, _ = pr.load(job.dir, sid, sha)
    summary["final"] = kind
    return summary
