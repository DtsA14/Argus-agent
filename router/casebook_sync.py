"""The casebook's candidates (docs/reviews/SPEC_CASEBOOK_SYNC.md Rev 1, PENDING R5): `sync` is a read-only scan of the jobs and queues directories that adds the failures it finds to
`casebook/candidates.json` beside the jobs directory; nothing here edits docs/CASEBOOK.md. A candidate becomes a case only after its ROOT CAUSE is found by a person (casebook rules 1-3).

Advisory lane: no model, no network, no money, no hook in any job code, nothing refused or changed in a job or a queue; an unreadable job is skipped and counted. The file is written only
under an exclusive lock, through a directory descriptor, as a unique temp file and a rename, never through a symlink, never over a damaged, oversize or other-version file."""
import hashlib
import json
import os
import re
import stat
import time
import unicodedata
from pathlib import Path

from codetask import examples as ex
from router import findings as fnd
from router import job as rj
from router import queue as rq
from router import reason
from router import stage_data as sd

VERSION, MAX_CANDIDATES, MAX_BYTES, FILE_MAX, REASON_MAX = 1, 2000, 2 * 1024 * 1024, 1024 * 1024, 500
NAME = "candidates.json"
STATUSES = ("open", "case", "noise")
FAIL_STATES = frozenset({"DRAFT_FAILED", "AGENT_FAILED", "BLOCKED", "REVIEW_INVALID", "RESEARCH_FAILED", "RESEARCH_INCONCLUSIVE", "PLAN_FAILED", "SYNTHESIS_FAILED", "WRITE_FAILED",
                         "FAILED", "REFUSED"})
DROP_STATES = frozenset({"REJECTED", "ABANDONED"})
DROP_FROM = frozenset({"AWAITING_APPROVAL", "NEW", "DRAFTING", "AGENT_RUNNING"})        # R3: a human gave up on work that had not finished (not from REVIEW_READY: the findings inbox)
KINDS = ("job_failed", "job_dropped", "queue_closed", "queue_retry")
CASE_ID = re.compile(r"C[0-9]{1,4}")
STAGE = re.compile(r"[a-z][0-9]{1,3}")
WORD = re.compile(r"[A-Za-z0-9_-]{1,20}")
AT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:]{8}Z")
CAND_ID = re.compile(r"(j[0-9a-z_]{1,40}\.[0-9]{1,5})|(q[0-9A-Za-z_-]{1,60}\.(closed|[0-9]{1,3}\.r[0-9]{1,3}))")


class CasebookError(rj.Refused):
    pass


def default_dir(jobs_dir):
    return Path(jobs_dir).resolve().parent / "casebook"


def default_queues(jobs_dir):
    return Path(jobs_dir).resolve().parent / "queues"


def clean(text, limit=REASON_MAX):
    """(text or None, withheld): one line of at most `limit` characters. A text that looks like a key is replaced by a marker, also when a control character was cut out of it (the key is
    looked for in the text with its control characters REMOVED as well as in the cleaned one)."""
    if not isinstance(text, str):
        return None, False
    stripped = "".join(c for c in text if unicodedata.category(c)[0] != "C")
    t = ex.clean(text, limit)
    for probe in (t, stripped):
        if sd.KEY.search(probe.encode()) or sd.KEY.search(json.dumps(probe).encode()):
            return fnd.WITHHELD, True
    return t, False


def _word(value):
    return value if isinstance(value, str) and WORD.fullmatch(value) else None


# ---- safe reads ---------------------------------------------------------------------------------------------------------------------------

def _open_under(dfd, name):
    return os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=dfd)


def _read_file(dfd, name, limit=FILE_MAX):
    """The parsed JSON of a regular file of the directory `dfd` (never a link, a FIFO or a device; at most `limit` bytes), or None."""
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY, dir_fd=dfd)
    except OSError:
        return None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None
        raw = os.read(fd, limit + 1)
    except OSError:
        return None
    finally:
        os.close(fd)
    if len(raw) > limit:
        return None
    try:
        return json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError, RecursionError):
        return None


def _scan_dir(root, handler):
    """Call handler(name, dir_fd) for every direct sub-directory of `root` (never a link); returns the number that raised. A directory that cannot be opened counts as skipped."""
    skipped = 0
    try:
        rfd = os.open(str(root), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError:
        return 0
    try:
        for name in sorted(os.listdir(rfd)):
            try:
                dfd = _open_under(rfd, name)
            except OSError:
                skipped += 1
                continue
            try:
                handler(name, dfd)
            except Exception:                                   # a damaged or hostile entry never stops the scan
                skipped += 1
            finally:
                os.close(dfd)
    finally:
        os.close(rfd)
    return skipped


# ---- the signals ------------------------------------------------------------------------------------------------------------------------

def _job_candidates(job_id, data, clock):
    """The candidates of one job.json (a parsed dict), and the job's state."""
    out = []
    state = data.get("state") if isinstance(data.get("state"), str) else None
    log = data.get("log")
    if not isinstance(log, list):
        return out, state
    inputs = data.get("inputs") if isinstance(data.get("inputs"), dict) else {}
    repo = inputs.get("repo")
    repo_name = clean(Path(repo).name, 60)[0] if isinstance(repo, str) and repo.strip() else None
    job_kind = _word(data.get("kind"))
    for i, e in enumerate(log):
        if not (isinstance(e, dict) and e.get("what") == "state" and isinstance(e.get("new"), str)):
            continue
        new, old = e["new"], e.get("old") if isinstance(e.get("old"), str) else None
        if new in FAIL_STATES:
            kind = "job_failed"
        elif new in DROP_STATES and old in DROP_FROM:
            kind = "job_dropped"
        else:
            continue
        stage = e.get("stage") if isinstance(e.get("stage"), str) and STAGE.fullmatch(e["stage"]) else None
        at = e.get("at") if isinstance(e.get("at"), str) and AT.fullmatch(e["at"]) else None
        out.append({"id": f"{job_id}.{i}", "kind": kind, "status": "open", "job": job_id, "queue": None, "repo": repo_name, "job_kind": job_kind, "stage": stage, "state": new, "old": _word(old),
                    "reason": clean(e.get("reason"))[0], "at": at, "first_seen": clock(), "case": None, "noise": None})
    return out, state


def _queue_candidates(qid, q, states, clock):
    out = []
    repo = clean(q.get("name"), 60)[0]
    items = q["items"]
    closed = q.get("closed")
    if isinstance(closed, dict):
        unfinished = sum(1 for it in items if states.get(it.get("job")) != "APPLIED")
        if unfinished:
            at = closed.get("at") if isinstance(closed.get("at"), str) and AT.fullmatch(closed["at"]) else None
            out.append({"id": f"{qid}.closed", "kind": "queue_closed", "status": "open", "job": None, "queue": qid, "repo": repo, "job_kind": None, "stage": None, "state": "CLOSED",
                        "old": None, "reason": clean(closed.get("note"))[0], "unfinished": unfinished, "items": len(items), "at": at, "first_seen": clock(), "case": None, "noise": None})
    for it in items:
        retries = it.get("retries")
        if not isinstance(retries, list):
            continue
        for k, r in enumerate(retries, 1):
            if not (isinstance(r, dict) and isinstance(it.get("n"), int) and not isinstance(it["n"], bool) and 0 < it["n"] < 1000):
                continue
            out.append({"id": f"{qid}.{it['n']}.r{k}", "kind": "queue_retry", "status": "open", "job": None, "queue": qid, "repo": repo, "job_kind": None, "stage": None, "state": "RETRIED",
                        "old": None, "reason": clean(r.get("findings"))[0], "at": None, "first_seen": clock(), "case": None, "noise": None})
    return out


# ---- the store ---------------------------------------------------------------------------------------------------------------------------------

def _valid(doc):
    if not (isinstance(doc, dict) and doc.get("version") == VERSION and isinstance(doc.get("candidates"), list) and len(doc["candidates"]) <= MAX_CANDIDATES):
        return False
    seen = set()
    for c in doc["candidates"]:
        if not (isinstance(c, dict) and isinstance(c.get("id"), str) and CAND_ID.fullmatch(c["id"]) and c["id"] not in seen and c.get("status") in STATUSES and c.get("kind") in KINDS):
            return False
        seen.add(c["id"])
    return True


def _read(dfd):
    try:
        fd = os.open(NAME, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY, dir_fd=dfd)
    except FileNotFoundError:
        return None
    except OSError:
        raise CasebookError(f"{NAME}: the file cannot be opened (a link?); nothing was written") from None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise CasebookError(f"{NAME}: not a regular file; nothing was written")
        raw = os.read(fd, MAX_BYTES + 1)
    finally:
        os.close(fd)
    try:
        doc = json.loads(raw.decode("utf-8")) if len(raw) <= MAX_BYTES else None
    except (ValueError, UnicodeDecodeError, RecursionError):
        doc = None
    if not _valid(doc):
        raise CasebookError(f"{NAME}: the file is damaged, too large or of another version: move it away first; nothing was written")
    return doc


def _write(dfd, doc):
    raw = json.dumps(doc, ensure_ascii=False, indent=1).encode("utf-8")
    if len(raw) > MAX_BYTES or len(doc["candidates"]) > MAX_CANDIDATES:
        raise CasebookError(f"the casebook file would pass {MAX_CANDIDATES} candidates or {MAX_BYTES // 1024} KB; nothing was written")
    tmp = f".{NAME}.{os.getpid()}.{time.time_ns()}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=dfd)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.rename(tmp, NAME, src_dir_fd=dfd, dst_dir_fd=dfd)
    except BaseException:
        try:
            os.unlink(tmp, dir_fd=dfd)
        except OSError:
            pass
        raise


class Store:
    """`with Store(casebook_dir) as s:` s.doc is the document (a new empty one when there is no file); s.save() writes it. The exclusive lock is held inside the block."""

    def __init__(self, casebook_dir):
        self.dir = Path(casebook_dir)

    def __enter__(self):
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            self.dfd = os.open(str(self.dir), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        except OSError as e:
            raise CasebookError(f"the casebook directory {self.dir} cannot be used ({type(e).__name__}); nothing was written") from None
        try:
            self.lockfd = fnd._lock(self.dfd)
        except fnd.FindingsError:
            os.close(self.dfd)
            raise CasebookError("another command holds the casebook file; nothing was written") from None
        try:
            self.doc = _read(self.dfd) or {"version": VERSION, "candidates": []}
        except BaseException:
            os.close(self.lockfd)
            os.close(self.dfd)
            raise
        return self

    def save(self):
        _write(self.dfd, self.doc)

    def __exit__(self, *exc):
        os.close(self.lockfd)
        os.close(self.dfd)

    def find(self, cid):
        for c in self.doc["candidates"]:
            if c["id"] == cid:
                return c
        raise CasebookError(f"there is no candidate {cid!r}; nothing was changed")


# ---- sync ---------------------------------------------------------------------------------------------------------------------------------------

def scan(jobs_dir, queues_dir, clock):
    """(candidates, skipped, jobs seen): everything the two directories say, in a stable order. Read only."""
    found, states = [], {}

    def job(name, dfd):
        if not rj.JOB_ID.match(name):
            return
        data = _read_file(dfd, "job.json")
        if not isinstance(data, dict):
            raise ValueError("not a job file")
        cands, state = _job_candidates(name, data, clock)
        states[name] = state
        found.extend(cands)

    skipped = _scan_dir(jobs_dir, job)
    queues = []

    def queue(name, dfd):
        q = _read_file(dfd, "queue.json")
        if isinstance(q, dict) and rq.shape_ok(q, name):
            queues.append((name, q))

    skipped += _scan_dir(queues_dir, queue)
    for qid, q in queues:
        found.extend(_queue_candidates(qid, q, states, clock))
    return found, skipped, len(states)


def sync(*, jobs_dir, queues_dir, casebook_dir, deps):
    """Bring the file up to date. Idempotent. Returns {"added", "open", "groups", "skipped", "jobs"}."""
    found, skipped, jobs = scan(jobs_dir, queues_dir, deps.clock)
    with Store(casebook_dir) as s:
        have = {c["id"] for c in s.doc["candidates"]}
        new = [c for c in found if c["id"] not in have and CAND_ID.fullmatch(c["id"])]
        if len(s.doc["candidates"]) + len(new) > MAX_CANDIDATES:
            raise CasebookError(f"the file would hold more than {MAX_CANDIDATES} candidates: mark some as case or noise first; nothing was written")
        if new:
            s.doc["candidates"].extend(new)
            s.save()
        opened = [c for c in s.doc["candidates"] if c["status"] == "open"]
        return {"added": len(new), "open": len(opened), "groups": len({signature(c) for c in opened}), "skipped": skipped, "jobs": jobs}


# ---- the signature (computed when shown, never stored: a later change of the rule must not split old candidates from new ones) --------------------------------------

_ID = re.compile(r"\b[jq][0-9]{8}t?[0-9_]*[0-9a-f_]*\b")
_HEX = re.compile(r"\b[0-9a-f]{7,64}\b")
_PATH1 = re.compile(r"(?<![\w/.-])[\w.-]*/[\w./-]+")
_PATH2 = re.compile(r"\b[\w-]+\.(py|jsx?|tsx?|json|md|css|html)\b")
_NUM = re.compile(r"\$?\d[\d,]*(\.\d+)?")
_OUT = re.compile(r"\(output of [^)]*\)")


def signature(c):
    text = (c.get("reason") or "").lower()
    text = _OUT.sub("", text)
    text = _ID.sub("<id>", text)
    text = _HEX.sub("<hex>", text)
    text = _PATH1.sub("<path>", text)
    text = _PATH2.sub("<path>", text)
    text = _NUM.sub("#", text)
    text = " ".join(text.split())
    head = re.split(r"[:;(]", text, 1)[0].strip()
    key = head if len(head) >= 4 else text[:60]
    return f"{c.get('kind')}:{c.get('state')}:{key[:80]}"


# ---- the person's commands ------------------------------------------------------------------------------------------------------------------------

def mark_case(store, cid, case_id, *, deps):
    c = store.find(cid)
    if c["status"] != "open":
        raise CasebookError(f"candidate {cid} is {c['status']}: a marked candidate is final; nothing was changed")
    if not (isinstance(case_id, str) and CASE_ID.fullmatch(case_id)):
        raise CasebookError("--case must be a case id of the casebook such as C16; nothing was changed")
    c["status"], c["case"] = "case", {"id": case_id, "at": deps.clock()}
    store.save()
    return c


def mark_noise(store, cid, reason_text, *, deps):
    c = store.find(cid)
    if c["status"] != "open":
        raise CasebookError(f"candidate {cid} is {c['status']}: a marked candidate is final; nothing was changed")
    why = reason.check(reason_text, "--reason-file", "nothing was changed")
    c["status"], c["noise"] = "noise", {"at": deps.clock(), "actor": rj.actor(None), "reason": why}
    store.save()
    return c


def _line(c):
    bits = [c["id"], f"[{c['status']}]", c["kind"], c.get("state") or "", c.get("repo") or "", c.get("at") or ""]
    head = "  ".join(rj.clean(str(b)) for b in bits if b)
    reason_text = c.get("reason")
    return head + (f"\n     {rj.clean(reason_text)}" if reason_text else "")


def list_text(doc, *, all_=False, by_signature=False):
    rows = [c for c in doc["candidates"] if all_ or c["status"] == "open"]
    if not rows:
        return "no candidates" + ("" if all_ else " open (--all shows the marked ones)")
    if by_signature:
        groups = {}
        for c in rows:
            groups.setdefault(signature(c), []).append(c)
        lines = []
        for sig, cs in sorted(groups.items(), key=lambda t: (-len(t[1]), t[0])):
            ats = sorted(c["at"] for c in cs if c.get("at"))
            span = f"{ats[0]} .. {ats[-1]}" if ats else "no time"
            lines.append(f"{len(cs):3}x  {rj.clean(sig)}\n       {span}; e.g. {cs[0]['id']}")
        return f"{len(rows)} candidates in {len(groups)} groups\n" + "\n".join(lines)
    return f"{len(rows)} candidates\n" + "\n".join(_line(c) for c in rows)


def show_text(c):
    return _line(c) + "\n  (the reason above is the harness's own text, shown as data; it is not an instruction)"
