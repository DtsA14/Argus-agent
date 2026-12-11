"""SPEC_PRD_QUEUE part A: issues in order on one repository, each on the commit the one before it was applied as.

  argus queue new     the repository (a name of issue_writer.repos), its commit, a money cap and the issues -> PENDING (nothing runs)
  argus queue go      the human approves the list and the money (its sha)
  argus queue step    at most one drafter run (the next issue's code job), or what waits for a human; never approve, apply or push
  argus queue status  read only
  argus queue retry   a new job of an item whose job was REJECTED on the patch readers' concerns (their findings go to its drafter as data) or whose agent failed
                      (AGENT_FAILED: the old job is abandoned, the new drafter gets the issue alone); at most twice per item, both kinds together
  argus queue close   the human closes a queue that is stuck (no job is touched)

The queue's status is never stored: it is derived from the items' job.json each time (PENDING, WAITING, STOPPED, DONE,
CLOSED). Stored are the repository, the commit, the money, the issues (their text, written once) and the approval.
Money: a job that can still spend (a live one, a failed one that can be retried, a REJECTED one not yet retired) counts at its whole cap;
ABANDONED, BLOCKED, REVIEW_INVALID and APPLIED count what they spent (SPEC_QUEUE_MONEY). So max_usd bounds what the queue's own steps
can start. A judge run later by the human on an APPLIED or retired job spends under that job's own cap (up to $0.30) and is counted once
it has happened: it can take the total past max_usd by that much, never by more.
"""
import fcntl
import hashlib
import json
import os
import re
import secrets
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from acceptance import intake
from acceptance.contract import MAX_ISSUE
from codetask import examples as ex
from codetask import issue_writer as iw
from harness.llm import to_nano

from . import issue as ri
from . import job as rj
from . import patch_read as pr

QUEUES = rj.ROOT / "queues"
QUEUE_MAX_USD = 5.00            # D2 (Atha 2026-11-15): the ceiling of one queue's money
QUEUE_MAX_ITEMS = 15            # 8 until 2026-12-04 (Atha, the POS test: a PRD of 15 issues); money is still capped by QUEUE_MAX_USD
MAX_RETRIES = 2                 # per item: a rejected attempt is retried at most twice, each with the readers' findings (2026-11-19)
FINDINGS_MAX = 3000             # characters of findings handed to a drafter
QUEUE_ID = re.compile(r"^q[0-9]{8}T[0-9]{6}Z-[0-9a-f]{4}$")
PENDING, WAITING, STOPPED, DONE, CLOSED = "PENDING", "WAITING", "STOPPED", "DONE", "CLOSED"
RUNNING_NEXT = "NEXT"           # derive's answer when the next item can start (shown as WAITING for `step`)
FAILED = (rj.DRAFT_FAILED, rj.AGENT_FAILED, rj.REVIEW_INVALID, rj.BLOCKED, rj.REJECTED, rj.ABANDONED,
          rj.RESEARCH_INCONCLUSIVE, rj.RESEARCH_FAILED)
LIVE = (rj.NEW, rj.DRAFTING, rj.AWAITING_APPROVAL, rj.AGENT_RUNNING, rj.REVIEW_READY)
SPENT_ONLY = (rj.ABANDONED, rj.BLOCKED, rj.REVIEW_INVALID, rj.APPLIED)      # hold only what they spent: no step of the queue spends on them again (a human's judge is counted when it happens)


class Refused(rj.Refused):
    pass


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _dir(queues_dir, qid):
    if not isinstance(qid, str) or not QUEUE_ID.fullmatch(qid):
        raise Refused(f"{qid!r} is not a queue id")
    return Path(queues_dir) / qid


def _save(d, q):
    tmp = d / "queue.json.tmp"
    tmp.write_text(json.dumps(q, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, d / "queue.json")


@contextmanager
def _flock(path, what):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Refused(f"{what} is in use by another command; nothing was changed") from None
        yield
    finally:
        os.close(fd)


@contextmanager
def _locked(queues_dir, qid):
    """The queue under its exclusive lock (refused at once if another command holds it): (dir, queue)."""
    d = _dir(queues_dir, qid)
    if not (d / "queue.json").is_file():
        raise Refused(f"no queue {qid!r}")
    with _flock(d / ".lock", f"queue {qid}"):
        yield d, _load(d, qid)


def shape_ok(q, qid):
    """True when q has the shape of a queue.json of queue qid (the checks of `_load`, without any file): the chat reads queues too."""
    try:
        return (isinstance(q, dict) and q["id"] == qid and isinstance(q["max_usd"], (int, float)) and isinstance(q["job_cap_usd"], (int, float))
              and all(isinstance(q[k], str) for k in ("repo", "name", "base_commit", "jobs_dir"))
              and isinstance(q["items"], list) and q["items"]
              and all(isinstance(i, dict) and isinstance(i.get("issue_sha256"), str) and isinstance(i.get("n"), int) for i in q["items"])
              and (q.get("prd") is None or (isinstance(q["prd"], dict) and isinstance(q["prd"].get("sha"), str)
                                            and re.fullmatch(r"[0-9a-f]{64}", q["prd"]["sha"]) and isinstance(q["prd"].get("dir"), str)))
              and all(_retries_ok(i) for i in q["items"]))
    except (KeyError, TypeError):
        return False


def _retries_ok(item):
    """The fields `retry` adds to an item are outside the approved list: they are checked like the rest (a negative spend would add money, a missing list would reset the count)."""
    r, note = item.get("retries"), item.get("retry_note")
    return ((r is None or (isinstance(r, list) and len(r) <= MAX_RETRIES and all(
                isinstance(x, dict) and isinstance(x.get("job"), str) and isinstance(x.get("spent_nano"), int) and not isinstance(x.get("spent_nano"), bool)
                and x["spent_nano"] >= 0 and isinstance(x.get("findings"), str) for x in r)))
            and (note is None or (isinstance(note, str) and len(note) <= FINDINGS_MAX)))


def _load(d, qid):
    try:
        q = json.loads((d / "queue.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise Refused(f"no queue {qid!r}") from None
    ok = shape_ok(q, qid)
    if not ok:
        raise Refused(f"queue {qid}: queue.json is damaged; nothing was changed")
    return q


def list_sha(q):
    """What the human approves: the repository, the commit, the money, the caps and the issues in order."""
    return _sha(json.dumps({"repo": q["repo"], "name": q["name"], "commit": q["base_commit"], "max_usd_nano": to_nano(q["max_usd"]),
                            "job_cap_nano": to_nano(q["job_cap_usd"]), "environment": q["environment"], "jobs_dir": q["jobs_dir"],
                            "issues": [i["issue_sha256"] for i in q["items"]], **({"prd": q["prd"]} if q.get("prd") else {})}, sort_keys=True))


def _issue_text(d, item):
    """The issue text exactly as written at `new`; a file that changed is refused."""
    try:
        text = (d / f"issue-{item['n']}.md").read_text(encoding="utf-8")
    except OSError:
        raise Refused(f"issue {item['n']}: its file is missing") from None
    if _sha(text) != item["issue_sha256"]:
        raise Refused(f"issue {item['n']}: its file is not the one the queue was made with")
    return text


# ---- new, go, close -------------------------------------------------------------------------------------------------

def item_max(cfg):
    """The characters one issue of a queue may have: `prd_writer.item_max` when the config has it (1,000 to the contract's MAX_ISSUE; the PRD writer's gate reads the
    same number, router/prd_job.item_max), else the issue writer's `message_max` as before. One number, so an issue the writer may write is never refused by the queue."""
    section = cfg.get("prd_writer") if isinstance(cfg.get("prd_writer"), dict) else {}
    if "item_max" not in section:
        return int(ri._settings(cfg)["message_max"])
    v = section["item_max"]
    if isinstance(v, bool) or not isinstance(v, int) or not 1000 <= v <= MAX_ISSUE:
        raise Refused(f"prd_writer.item_max must be an integer from 1000 to {MAX_ISSUE}, not {v!r}; nothing was started")
    return v


def validate_new(*, repo, commit, max_usd, issues, cfg, queues_dir=QUEUES, jobs_dir=rj.JOBS):
    """Everything `new` checks before it writes, as one function (SPEC_PRD_STAGE 3 rule 1: `argus prd check` and `approve` use it too, so a
    check never passes what `new` refuses). Returns the facts `new` writes; raises Refused. Reads the repository and the other queues; writes nothing."""
    path, environment = ri.repo_of(cfg, repo)
    real = Path(path).resolve()
    if real == rj.ROOT.resolve():
        raise Refused("the queue never runs on the Argus checkout")
    try:
        cap = float(ri._settings(cfg)["code_max_usd"])
    except (KeyError, TypeError, ValueError):
        cap = float("nan")
    if not (0 < cap <= ri.CODE_MAX_USD):
        raise Refused(f"issue_writer.code_max_usd must be a number more than 0 and at most ${ri.CODE_MAX_USD:.2f}")
    try:
        money = float(max_usd)
    except (TypeError, ValueError):
        money = float("nan")
    if not (0 < money <= QUEUE_MAX_USD):
        raise Refused(f"--max-usd must be more than 0 and at most ${QUEUE_MAX_USD:.2f}")
    if money < cap:
        raise Refused(f"--max-usd ${money:.2f} is less than one job's cap ${cap:.2f}; nothing could start")
    if not isinstance(issues, list) or not 1 <= len(issues) <= QUEUE_MAX_ITEMS:
        raise Refused(f"a queue has 1 to {QUEUE_MAX_ITEMS} issues")
    texts = []
    for n, t in enumerate(issues, 1):
        problem = None if isinstance(t, str) and t.strip() else "is empty"
        problem = problem or iw.text_problem(t, "the message", item_max(cfg))
        if problem:
            raise Refused(f"issue {n}: {problem}")
        texts.append(t.strip())
    try:
        full = intake.git(str(real), "rev-parse", "--verify", f"{commit}^{{commit}}").decode().strip()
        here = intake.git(str(real), "rev-parse", "HEAD").decode().strip()
    except intake.IntakeError as e:
        raise Refused(f"the repository: {e}") from None
    if full != here:
        raise Refused(f"--commit is {full[:12]} but the repository's HEAD is {here[:12]}: `argus apply` needs HEAD on the commit")
    for other in _all(queues_dir):
        if other["repo"] == str(real) and derive(other)[0] not in (DONE, CLOSED):
            raise Refused(f"queue {other['id']} on this repository is not finished (status {derive(other)[0].replace(RUNNING_NEXT, WAITING)}): "
                          "two queues would race for the same HEAD")
    return {"real": real, "environment": environment, "cap": cap, "money": money, "texts": texts, "full": full}


def new(*, repo, commit, max_usd, issues, cfg, deps, queues_dir=QUEUES, jobs_dir=rj.JOBS, queue_id=None, prd=None):
    """A queue (PENDING). issues: the texts, in order. Nothing runs and no money is reserved before `go`. prd: {sha, dir} of the approved
    PRD folder it came from (SPEC_PRD_STAGE; provenance only, written with the queue)."""
    if prd is not None and not (isinstance(prd, dict) and isinstance(prd.get("sha"), str) and re.fullmatch(r"[0-9a-f]{64}", prd["sha"]) and isinstance(prd.get("dir"), str)):
        raise Refused("prd must be {sha: 64 hex, dir: text}")
    qid = queue_id or "q" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + secrets.token_hex(2)
    d = _dir(queues_dir, qid)
    with _flock(Path(queues_dir) / ".new.lock", "the queues directory"):     # two `new` on one repository race
        v = validate_new(repo=repo, commit=commit, max_usd=max_usd, issues=issues, cfg=cfg, queues_dir=queues_dir, jobs_dir=jobs_dir)
        if d.exists():
            raise Refused(f"queue {qid} already exists")
        d.mkdir(parents=True)
        for n, t in enumerate(v["texts"], 1):
            (d / f"issue-{n}.md").write_text(t, encoding="utf-8")
        q = {"id": qid, "repo": str(v["real"]), "name": repo, "environment": v["environment"], "base_commit": v["full"], "max_usd": v["money"],
             "job_cap_usd": v["cap"], "jobs_dir": str(Path(jobs_dir).resolve()), "created_at": deps.clock(),
             "items": [{"n": n, "issue_sha256": _sha(t), "job": None} for n, t in enumerate(v["texts"], 1)],
             "approved": None, "closed": None, **({"prd": prd} if prd else {})}
        _save(d, q)
    return q


def _all(queues_dir):
    out = []
    for p in sorted(Path(queues_dir).glob("q*/queue.json")) if Path(queues_dir).exists() else []:
        try:
            q = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(q, dict) and QUEUE_ID.fullmatch(str(q.get("id", ""))):
                out.append(q)
        except (OSError, ValueError):
            continue
    return out


def ack_items_ok(ack, n_items):
    """The sorted list of distinct item numbers 1..n_items of `ack` (a list of ints), or None when it is not that (SPEC_GATE_H_ACK: the issues the human accepted without an example of new behaviour)."""
    if not isinstance(ack, list) or not ack or len(ack) > n_items:
        return None
    if not all(isinstance(x, int) and not isinstance(x, bool) and 1 <= x <= n_items for x in ack) or len(set(ack)) != len(ack):
        return None
    return sorted(ack)


CLASH_ISSUES_SHOWN, CLASH_LINES_SHOWN, CLASH_LINE_MAX, CLASH_TEXT_MAX = 3, 3, 160, 1500


def clash_lines(n, clashes):
    """SPEC_LOOSEN_GATE: the shown lines of one issue's clash list (`clashes` from `issue_writer.clash_list`): at most CLASH_LINES_SHOWN, each cut and cleaned, then `and <k> more`."""
    out = []
    for c in clashes[:CLASH_LINES_SHOWN]:
        where = c["file"] + (f" line {c['line']}" if c["line"] else "")
        out.append(ex.clean(f"issue {n}: {where + ': ' if where else ''}{c['why']}", CLASH_LINE_MAX))
    if len(clashes) > CLASH_LINES_SHOWN:
        out.append(f"issue {n}: and {len(clashes) - CLASH_LINES_SHOWN} more")
    return out


def clash_items(texts):
    """SPEC_LOOSEN_GATE: the sorted numbers of the issues whose stored text carries a clash list (`texts`: `[(n, text)]`)."""
    return sorted(n for n, text in texts if iw.clash_list(text))


def clash_summary(texts):
    """SPEC_LOOSEN_GATE: the one text the terminal and the chat show for the clash lists of `texts`: at most CLASH_ISSUES_SHOWN issues and CLASH_LINES_SHOWN lines each, every
    line cut to CLASH_LINE_MAX characters with control characters turned into spaces (the `why` is model-written), the whole to CLASH_TEXT_MAX; "" when there is none."""
    items = [(n, iw.clash_list(text)) for n, text in texts]
    items = [(n, c) for n, c in items if c]
    shown = []
    for n, clashes in items[:CLASH_ISSUES_SHOWN]:
        shown += clash_lines(n, clashes)
    if len(items) > CLASH_ISSUES_SHOWN:
        shown.append(f"and {len(items) - CLASH_ISSUES_SHOWN} more issue(s) with a clash list")
    text = "; ".join(shown)
    return text if len(text) <= CLASH_TEXT_MAX else text[:CLASH_TEXT_MAX - 3] + "..."


def clash_refusal(texts, qid=None):
    """SPEC_LOOSEN_GATE: why `go` wants a reason of the human's own for these issues, with both ways out (the terminal's wording)."""
    which = ", ".join(str(n) for n in clash_items(texts))
    close = f"argus queue close {qid} first, then " if qid else ""
    return (f"issue {which} lists existing tests that contradict it ({clash_summary(texts)}). Either loosen them in the repository (one commit), then rewrite the "
            f"PRD at the new commit ({close}argus prd reply <job> --rebase, or a new PRD), or release the queue with your own reason (--reason-file) saying that the draft of the issue rewrites "
            "them (pytest) and you read the rewrite at the approval, or why they do not really break; nothing was approved")


def go(qid, *, sha, deps, queues_dir=QUEUES, via=None, reason=None, ack_items=None, auto_next=False):
    """The human approves the list and the money: sha is (12+ hex of) the list sha `new` printed. via: where it was decided (SPEC_CHAT_T4A 4: the chat's
    daily cap counts a queue approved via the UI); reason: the human's typed reason (SPEC_CHAT_T4A 3), stored with the approval; ack_items: the issues the human accepted
    although they have no example of new behaviour (the chat's `queue_go` ticks), stored as `approved.ack_items` (SPEC_GATE_H_ACK: the install card's (h) reads it)."""
    if via is not None and via not in rj.VIA:
        raise Refused(f"via {via!r} is not one of {', '.join(rj.VIA)}; nothing was approved")
    if auto_next and via != "ui":                      # SPEC_ACCEPT_PLAN 4: the consent of the Accept card, only from the chat
        raise Refused("--auto-next needs --via ui; nothing was approved")
    if reason is not None:
        from router import reason as reason_rule
        try:
            reason = reason_rule.check(reason, "--reason-file", "nothing was approved")
        except rj.Refused as e:
            raise Refused(str(e)) from None
    with _locked(queues_dir, qid) as (d, q):
        if q.get("closed"):
            raise Refused(f"queue {qid} is closed")
        if q.get("approved"):
            raise Refused(f"queue {qid} is already approved")
        want = list_sha(q)
        sha = sha.strip().lower() if isinstance(sha, str) else sha
        if not isinstance(sha, str) or not rj.SHA_SEEN.fullmatch(sha) or not want.startswith(sha):
            raise Refused(f"the list is {want[:12]}, not the {sha!r} given; nothing was approved")
        texts = [(item["n"], _issue_text(d, item)) for item in q["items"]]
        clash = clash_items(texts)
        if clash and reason is None:                  # SPEC_LOOSEN_GATE: a clash list the human has not answered with a reason of their own
            raise Refused(clash_refusal(texts, qid))
        acked = None
        if ack_items is not None:
            acked = ack_items_ok(ack_items, len(q["items"]))
            if acked is None:
                raise Refused(f"--ack-items must be distinct issue numbers from 1 to {len(q['items'])}; nothing was approved")
        q["approved"] = {"sha": want, "at": deps.clock(), "by": os.environ.get("USER"), "actor": rj.actor(via), **({"via": via} if via else {}),
                         **({"reason": reason} if reason else {}), **({"ack_items": acked} if acked else {}), **({"clash_items": clash} if clash else {}),
                         **({"auto_next": True} if auto_next else {})}
        _save(d, q)
        return q


def close(qid, note, *, deps, queues_dir=QUEUES):
    """The human closes a queue that is stuck. No job is changed; a closed queue never steps."""
    with _locked(queues_dir, qid) as (d, q):
        if q.get("closed"):
            raise Refused(f"queue {qid} is already closed")
        q["closed"] = {"at": deps.clock(), "note": note, "by": os.environ.get("USER"), "actor": rj.actor()}
        _save(d, q)
        return q


def ended_at_max_steps(result):
    """True for the parsed result.json of an agent run whose LAST attempt ended at `max_steps` (SPEC_QUEUE_REFUSE_MAX_STEPS_RETRY). A budget stop changes `status` but not `attempt`
    (codetask/run.py), so a FAILED_BUDGET run is not taken for one that used all its steps."""
    return isinstance(result, dict) and result.get("status") != "FAILED_BUDGET" and isinstance(result.get("attempt"), dict) and result["attempt"].get("end") == "max_steps"


def _used_all_steps(job):
    """True when the last agent stage of a failed job ended its last attempt at `max_steps` (PENDING H11), read from that stage's result.json; anything unreadable is False
    (the retry then goes on as before)."""
    try:
        _, st = rj.last_agent(job)
        return ended_at_max_steps(json.loads((job.runs / st["run_id"] / "result.json").read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return False


def retry(qid, n, *, deps, queues_dir=QUEUES, jobs_dir=rj.JOBS):
    """The human asks for a new job of an item whose job was REJECTED on the patch readers' findings (2026-11-19). The findings of the readers (what the
    note of the rejected patch holds, both readers') are kept in the item and handed to the next drafter as data, labelled as models' statements; the rejected
    job stays as it is, what it spent stays counted, and the next `step` starts the new job. At most MAX_RETRIES per item (both kinds together). Refused for any other state
    (a job rejected for another reason is redone from the PRD), for an item that is not the one the queue stopped at, and for a note with no findings.

    AGENT_FAILED (2026-11-24, SPEC_RETRY_AGENT_FAILED_AND_PRD_PROVIDER): the same, with no findings (the new drafter gets the issue and nothing else, and any note an earlier
    retry left on the item is cleared). Unlike a REJECTED job, a failed agent's job can still spend (`retry`, `redraft`, `resume` move it on), so the old job is ABANDONED here,
    under its own lock (a busy job refuses the retry), and from then on holds only what it spent. Refused after a confirmed test conflict and after an unavailable sandbox:
    the same issue would buy the same failure."""
    with _locked(queues_dir, qid) as (d, q):
        if q.get("closed"):
            raise Refused(f"queue {qid} is closed")
        if not q.get("approved") or q["approved"].get("sha") != list_sha(q):
            raise Refused(f"queue {qid} is not approved, or its list changed since; nothing was changed")
        if Path(jobs_dir).resolve() != Path(q["jobs_dir"]):
            raise Refused(f"queue {qid} belongs to the jobs directory {q['jobs_dir']}, not {Path(jobs_dir).resolve()}; nothing was changed")
        items = [i for i in q["items"] if i.get("n") == n]
        if len(items) != 1:
            raise Refused(f"queue {qid} has no item {n}; nothing was changed")
        item = items[0]
        status, detail, _, _, _ = derive(q)
        job = _open(item, jobs_dir) if item.get("job") else None
        state = job.data["state"] if job is not None else None
        if job is None or status != STOPPED or state not in (rj.REJECTED, rj.AGENT_FAILED) or not detail.startswith(f"item {n}: job {job.id} is {state}"):
            raise Refused(f"queue {qid}: item {n} is not the item the queue stopped at on a REJECTED or AGENT_FAILED job ({status}: {detail}); nothing was changed")
        if len(item.get("retries") or []) >= MAX_RETRIES:
            raise Refused(f"queue {qid}: item {n} was retried {MAX_RETRIES} times already: redo it from the PRD; nothing was changed")
        if state == rj.AGENT_FAILED:
            blocked, _ = rj._last_conflict(job)
            if blocked in ("test_conflict", "sandbox_unavailable"):
                raise Refused(f"queue {qid}: job {job.id} ended BLOCKED/{blocked}: a new job of the same issue would fail the same way "
                              f"({'name the file(s) in a revised PRD' if blocked == 'test_conflict' else 'wait until the sandbox is back'}); nothing was changed")
            if _used_all_steps(job):
                raise Refused(f"queue {qid}: job {job.id}'s last attempt used all its steps (max_steps) and a retry carries no new finding: the same issue would use them again "
                              f"(2026-12-05, POS: $0.22 spent twice on one issue); split the issue in the PRD (close the queue, write the smaller issues); nothing was changed")
            text = ""
        else:
            sid, stage = rj.last_agent(job)
            sha = ((stage or {}).get("review") or {}).get("patch_sha256")
            kind, rec = pr.load(job.dir, sid, sha) if isinstance(sid, str) and isinstance(sha, str) else ("none", None)
            found = pr.findings(rec, blockers_only=True) if kind == "concerns" and isinstance(rec, dict) else []          # nits never go to a drafter
            if not found:
                raise Refused(f"queue {qid}: job {job.id} was not rejected on a patch reader's concerns (its note is {kind}): there is nothing to hand to a new drafter; nothing was changed")
            text = "\n".join(f"- [{who}] {note}" for who, note in found)
            text = text if len(text) <= FINDINGS_MAX else text[:FINDINGS_MAX - 12] + " [cut]"
        spent = rj.spent_nano(job)
        if state == rj.AGENT_FAILED:        # last of the checks: a busy job (JobBusy) or a job that moved refuses here and nothing has changed
            rj.abandon(job.id, f"queue {qid}: item {n} is retried with a new job", deps=deps, jobs_dir=jobs_dir)
        item.setdefault("retries", []).append({"job": job.id, "spent_nano": max(spent, rj.spent_nano(job)), "findings": text, "at": deps.clock(), "by": os.environ.get("USER"), "actor": rj.actor()})
        item["retry_note"], item["job"] = (text or None), None
        _save(d, q)
        return q


# ---- the derived state --------------------------------------------------------------------------------------------

def _applied_commit(job):
    for e in reversed(job.data.get("log") or []):
        if e.get("what") == "state" and e.get("new") == rj.APPLIED:
            return e.get("commit"), e.get("as_is")
    return None, None


def _open(item, jobs_dir):
    try:
        return rj.open_job(item["job"], jobs_dir)
    except rj.Refused:
        return None


def _bound(job, q, item, commit):
    """The job holds this queue's issue on this commit of this repository."""
    i = job.data.get("inputs") or {}
    return (isinstance(i.get("issue"), str) and _sha(i["issue"]) == item["issue_sha256"] and i.get("commit") == commit
            and i.get("repo") == q["repo"])


def derive(q, *, jobs_dir=None):
    """(status, detail, actions, forget, next): the queue's status from the jobs, nothing written. forget: the items whose recorded
    job is to be forgotten (missing, or ended without a stage); `step` does it, `status` only reads past it.
    actions: the lines for the human; the item to start is the first without a job (a dict under 'next')."""
    if q.get("closed"):
        return CLOSED, q["closed"].get("note") or "", [], [], None
    if not q.get("approved"):
        return PENDING, f"approve with `argus queue go {q['id']} --sha {list_sha(q)[:12]}`", [], [], None
    jobs_dir = q["jobs_dir"]                            # the queue's own: a step on another jobs directory cannot see its jobs
    commit, forget = q["base_commit"], []
    committed = retired_nano(q)                         # what the retired attempts spent (read live from their jobs) stays spent
    for item in q["items"]:
        job = _open(item, jobs_dir) if item["job"] else None
        if job is not None and not _bound(job, q, item, commit):
            return STOPPED, f"item {item['n']}: job {job.id} is not this queue's issue on commit {commit[:12]}", [], forget, None
        if item["job"] and (job is None or (not job.data.get("stages") and job.data["state"] in (rj.NEW, rj.ABANDONED, rj.BLOCKED))):
            if job is not None and job.data["state"] == rj.BLOCKED:     # it would be made again at every step
                return STOPPED, f"item {item['n']}: job {job.id} is BLOCKED before its first stage", [f"argus status {job.id}"], forget, None
            forget.append(item)                         # recorded, but never started (missing, NEW, or abandoned before its first stage)
            job = None
        if job is None:
            return _next(q, item, commit, committed, jobs_dir, forget)
        state = job.data["state"]
        committed += committed_nano(job)
        if state == rj.APPLIED:
            nxt, as_is = _applied_commit(job)
            if not nxt or as_is is not True:
                return STOPPED, f"item {item['n']}: job {job.id} is APPLIED but its commit is not recorded as the patch (as_is {as_is})", [], forget, None
            commit = nxt
            continue
        if state in FAILED:
            why = ("the patch readers' findings go to its drafter" if state == rj.REJECTED else "the failed agent's job is abandoned; its drafter gets the issue alone")
            hint = ([f"argus queue retry {q['id']} --item {item['n']}   (a new job of this issue; {why})"]
                    if state in (rj.REJECTED, rj.AGENT_FAILED) and len(item.get("retries") or []) < MAX_RETRIES else [])
            if state == rj.AGENT_FAILED and _used_all_steps(job):          # PENDING H11: a retry is refused; the issue is too big for one agent run
                hint = [f"the agent used all its steps (max_steps) on this issue: a retry is refused; split the issue in the PRD, then argus queue close {q['id']} --note \"...\""]
            return STOPPED, f"item {item['n']}: job {job.id} is {state}", [f"argus status {job.id}", *hint], forget, None
        if state == rj.AWAITING_APPROVAL:
            sha = rj.draft_sha(rj._last_draft(job)[1])[:12]
            return WAITING, f"item {item['n']}: draft of {job.id} waits for approval", [f"argus approve {job.id} --sha {sha}"], forget, None
        if state == rj.REVIEW_READY:
            return WAITING, f"item {item['n']}: review package of {job.id} waits to be read and applied", \
                [f"argus status {job.id}   (patch sha)", f"argus apply {job.id} --read-sha <patch sha>"], forget, None
        return WAITING, f"item {item['n']}: job {job.id} is {state}", [f"argus resume {job.id}"], forget, None
    return DONE, "", [], forget, None


def retired_nano(q, jobs_dir=None):
    """What the retired attempts of the items (`retry`) spent, read from their jobs now (the number recorded at the retry only when a job cannot be opened).
    A retired job is REJECTED (a judge run on it later is a separate act of the human with the job's own cap) or ABANDONED by the retry (AGENT_FAILED): either holds no more of the queue's money than it spent."""
    total = 0
    for it in q["items"]:
        for r in it.get("retries") or []:
            job = _open({"job": r["job"]}, jobs_dir or q["jobs_dir"])
            total += rj.spent_nano(job) if job is not None else int(r["spent_nano"])
    return total


def committed_nano(job):
    """What the job holds of the queue's money: what it spent if it cannot spend again, else its whole cap (nano)."""
    return rj.spent_nano(job) if job.data["state"] in SPENT_ONLY else to_nano(job.data["max_usd"])


def _next(q, item, commit, committed, jobs_dir, forget):
    """The first item without a started job: the status and the item to start, or why not."""
    # the money of the later items is none yet; committed counts the started ones
    left = to_nano(q["max_usd"]) - committed
    cap = to_nano(q["job_cap_usd"])
    if cap > left:
        return STOPPED, f"item {item['n']}: the money (${q['max_usd']:.2f}) leaves ${left / 1e9:.4f}, one job needs ${cap / 1e9:.2f}", [], forget, None
    try:
        here = intake.git(q["repo"], "rev-parse", "HEAD").decode().strip()
    except intake.IntakeError as e:
        return STOPPED, f"item {item['n']}: the repository: {e}", [], forget, None
    if here != commit:
        return STOPPED, f"item {item['n']}: HEAD moved ({here[:12]}, expected {commit[:12]})", [], forget, None
    return RUNNING_NEXT, f"item {item['n']} is next", [], forget, {"item": item, "commit": commit}


def status_lines(q, *, jobs_dir=None):
    status, detail, actions, _, nxt = derive(q)
    status = WAITING if status == RUNNING_NEXT else status
    head = f"queue {q['id']} {status} on {q['name']} ({len(q['items'])} issues, up to ${q['max_usd']:.2f}, ${q['job_cap_usd']:.2f} per job)"
    lines = [head, *([detail] if detail else []), *[f"  {a}" for a in actions]]
    if nxt:
        lines.append(f"  argus queue step {q['id']}   (starts it: one drafter run)")
    return "\n".join(lines)


def status(qid, *, queues_dir=QUEUES, jobs_dir=None):
    return status_lines(_load(_dir(queues_dir, qid), qid))


# ---- step ---------------------------------------------------------------------------------------------------------

def step(qid, *, cfg, deps, queues_dir=QUEUES, jobs_dir=rj.JOBS, via=None, item_n=None, auto=False):
    """At most one drafter run. Returns the text for the human. Never approves, applies, pushes or merges.
    via: where the start was decided (SPEC_CHAT_T4B 6; recorded as the item's and the job's actor). item_n: the item number the human saw as next (SPEC_CHAT_T4B 3):
    refused, before anything is written, unless that is the item `derive` says is next now."""
    if via is not None and via not in rj.VIA:
        raise Refused(f"via {via!r} is not one of {', '.join(rj.VIA)}; nothing was started")
    if auto and (via != "ui" or item_n is None):       # SPEC_ACCEPT_PLAN 4: only the install card's `--then-step` starts a drafter by itself, and it names the item
        raise Refused("--auto needs --via ui and --item; nothing was started")
    with _locked(queues_dir, qid) as (d, q):
        if q.get("closed"):
            raise Refused(f"queue {qid} is closed")
        if not q.get("approved") or q["approved"].get("sha") != list_sha(q):
            raise Refused(f"queue {qid} is not approved, or its list changed since (approve with `argus queue go`); nothing was started")
        if Path(jobs_dir).resolve() != Path(q["jobs_dir"]):
            raise Refused(f"queue {qid} belongs to the jobs directory {q['jobs_dir']}, not {Path(jobs_dir).resolve()}; nothing was started")
        if not 0 < q["job_cap_usd"] <= ri.CODE_MAX_USD:
            raise Refused("the queue's job cap is more than issue_writer allows; nothing was started")
        for item in q["items"]:
            _issue_text(d, item)
        status, detail, actions, forget, nxt = derive(q)
        if item_n is not None and (nxt is None or nxt["item"]["n"] != item_n):
            raise Refused(f"queue {qid}: item {item_n} is not the next one ({'item ' + str(nxt['item']['n']) + ' is' if nxt else 'nothing is startable: ' + status}); nothing was started")
        for item in forget:                             # B1: a job that ended before its first stage is not the item's
            job = _open(item, jobs_dir)
            if job is not None and job.data["state"] == rj.NEW:
                rj.abandon(job.id, "queue: the start did not reach its first stage", deps=deps, jobs_dir=jobs_dir)
            item["job"] = None
        if forget:
            _save(d, q)
        if nxt is None:
            return status_lines(q)
        item = nxt["item"]
        job_id = rj.new_job_id()
        item["job"], item["at"] = job_id, deps.clock()  # recorded before the job exists: a start cut off never starts a second one
        item["actor"] = rj.actor(via)                   # the actor of THIS start: a retried item's next step overwrites the earlier one's
        item.pop("via", None)
        item.pop("auto", None)
        if via:
            item["via"] = via
        if auto:
            item["auto"] = True                         # started by the install of the item before it (`apply --then-step`), not by a tap
        _save(d, q)
        try:
            note = item.get("retry_note") if isinstance(item.get("retry_note"), str) and item.get("retry_note") else None
            rj.start_code(repo=q["repo"], commit=nxt["commit"], issue=_issue_text(d, item), cfg=cfg, deps=deps,
                          max_usd=q["job_cap_usd"], jobs_dir=jobs_dir, job_id=job_id,
                          environment=q["environment"], via=via, **({"note": note, "note_by": "reader"} if note else {}))
        except rj.Refused:
            raise                                       # the id stays recorded: the next step settles it (forget, abandon NEW)
        return status_lines(q)


# ---- auto-next (SPEC_ACCEPT_PLAN 4): the next issue starts by itself after a chat-confirmed install ------------------------------------------------------

AUTO_WINDOW = 24 * 3600


def _parse_utc(text):
    import calendar
    import time
    return calendar.timegm(time.strptime(text, "%Y-%m-%dT%H:%M:%SZ"))


def auto_next_after(q, job_id, now):
    """(next item number, None) when the install of job `job_id` may start the next issue of queue q by itself, else (None, why). Read only, no file, no clock but `now` (epoch
    seconds). Strict: `approved.auto_next is True` (never truthy), approved via ui, the list unchanged, not closed, inside 24 hours of the approval (outside it a step counts one
    job cap in the chat's daily cap), the job is an item's current job and the item after it exists."""
    try:
        ap = q.get("approved")
        if q.get("closed"):
            return None, "the queue is closed"
        if not isinstance(ap, dict) or ap.get("via") != "ui" or ap.get("auto_next") is not True:
            return None, "the queue was not approved with auto-next from the chat"
        if ap.get("sha") != list_sha(q):
            return None, "the queue's list changed since it was approved"
        if now - _parse_utc(ap["at"]) > AUTO_WINDOW:
            return None, "the queue was approved more than 24 hours ago"
        mine = [i for i in q["items"] if i.get("job") == job_id]
        if len(mine) != 1:
            return None, "the job is not the current job of one item of this queue"
        n = mine[0]["n"] + 1
        if not any(i["n"] == n for i in q["items"]):
            return None, "this was the last issue"
        return n, None
    except (KeyError, TypeError, ValueError, OverflowError):
        return None, "the queue's record cannot be read"


def find_item_queue(job_id, queues_dir=QUEUES):
    """The queue (as read from its file, no lock) one of whose items has `job_id` as its job, or None; a queue that cannot be read is skipped."""
    root = Path(queues_dir)
    try:
        names = sorted(n for n in os.listdir(root) if QUEUE_ID.fullmatch(n))
    except OSError:
        return None
    for name in names:
        try:
            q = _load(_dir(queues_dir, name), name)
        except (Refused, OSError, ValueError, KeyError, TypeError):
            continue
        if any(i.get("job") == job_id for i in q["items"]):
            return q
    return None


def step_after_apply(job_id, *, cfg, deps, queues_dir=QUEUES, jobs_dir=rj.JOBS, item=None):
    """After an install confirmed in the chat (`apply --then-step`): start the next issue's drafter, or say why not. Never raises; the install stands whatever happens here."""
    try:
        q = find_item_queue(job_id, queues_dir)
        if q is None:
            return "auto-next: not run (the job is not an item of a queue)"
        n, why = auto_next_after(q, job_id, _parse_utc(deps.clock()))
        if n is None:
            return f"auto-next: not run ({why})"
        if item is not None and item != n:
            return f"auto-next: not run (the card showed issue {item} as the next one, the queue says {n})"
        step(q["id"], cfg=cfg, deps=deps, queues_dir=queues_dir, jobs_dir=jobs_dir, via="ui", item_n=n, auto=True)
        return f"auto-next: issue {n} of queue {q['id']} started"
    except (Exception, KeyboardInterrupt) as e:
        return f"auto-next: not run ({type(e).__name__}: {str(e)[:200]})"
