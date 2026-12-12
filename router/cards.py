"""Read-only cards for the chat (docs/reviews/SPEC_CHAT_CARDS.md rev 1, T2): a PRD job, a queue, and the examples of an issue, with the
status of every example as the machine recorded it.

Nothing here writes, starts a process, calls a model or runs git. Every file is read one name at a time through a directory file
descriptor, never through a symlink, never a FIFO, never past its limit. A status is shown only when the file it was computed for is the
file read now (the sha of the issue, the sha of the folder, the digest of the examples); otherwise `results` is None and no status is
shown at all. Every string goes through the chat's own `scrub`; a JSON value is written as one scrubbed string; a key pattern anywhere in a
card withholds its examples.

Origin of a field: `mesin` (a value the harness validated), `model` (text or code a model wrote), `keluaran-kode` (what the code of an
example printed). The cards say which (the page marks `model` text); `pass` only says the example's own code reported a match in the
sandbox, and that code is written by a model and can forge it (SPEC_EXAMPLE_GATE 5).
"""
import difflib
import hashlib
import json
import os
import re
import stat
from pathlib import Path

from codetask import examples as ex
from codetask import prd_writer as pw
from router import example_gate as eg
from router import k2
from router import prd as rp
from router import queue as rq
from router import stage_data as sd
from harness.llm import to_nano

UI_ID = re.compile(r"j[0-9]{8}_[0-9]{6}_[0-9a-f]{4}")
TURN = re.compile(r"w[0-9]{1,3}")
JOB_JSON_MAX = 4 * 1024 * 1024
DOC_MAX = 64 * 1024                  # PRD.md, issues.json, an examples file
QUEUE_MAX = 100 * 1024
QUEUE_ITEMS_MAX = 20
ISSUE_MAX = sd.TEXT_MAX
SCAN_JOBS, SCAN_QUEUES, ROWS_MAX, SCAN_BYTES = 200, 200, 50, 32 * 1024 * 1024
WRITER_REPLY_MAX = 1500             # characters of the writer's last message on a card (a reply is at most 1200: issue_writer.REPLY_MAX)
ITEMS_MAX = 15                    # equals queue.QUEUE_MAX_ITEMS: a card shows every item a queue may hold
DERIVE_ROWS = ROWS_MAX            # the rows of the list whose queue state is derived (each derive reads the jobs of the queue)
NOT_RUN = "not_run"
NOT_RUN_WHY = "dijalankan saat job code item ini mulai"
KINDS = ("none", "stale", "pending", "error", "skipped", "results")
ROOM_BYTES = 2 * 1024 * 1024        # the PRD room: bytes of folders read for one answer (SPEC_PRD_ROOM Rev 1 R6)
ROOM_VERSIONS_MAX, ROOM_CONV_MAX, ROOM_TEXT_MAX, ROOM_QUESTION_MAX, ROOM_DIFF_MAX, ROOM_DIFF_LINES_MAX = 6, 40, 6000, 500, 400, 3000
ROOM_CUT = " [cut]"
ROOM_TOO_BIG = "terlalu besar untuk ruang (batas 2 MB per jawaban)"
ROOM_TEXT_ONLY = "PRD teks: dibangun lewat Claude, tidak masuk antrean"
ROOM_WAIT_PRD = "menunggu persetujuan PRD (prd approve)"
ROOM_WAIT_GO = "menunggu persetujuan antrean (queue go)"
ROOM_QUEUE_UNREAD = "status antrean tidak terbaca dari chat"
ROOM_LATEST_UNMAPPED = "versi terbaru tidak terbaca atau berubah; antrean tidak dipetakan"
ROOM_DIFF_WORK = 20_000          # lines (old + new) difflib may compare in one answer: the room is built under the chat's serial lock
ROOM_DIFF_LONG = "terlalu panjang untuk dibandingkan"
OPEN_DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
OPEN_FILE = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK


def _open_dir(name, dir_fd=None):
    """A directory by name: every name below a base directory is opened with O_NOFOLLOW; the base directory itself (the jobs or queues
    directory the operator named) may be a link, as the other chat reads allow."""
    return os.open(name, OPEN_DIR if dir_fd is not None else OPEN_DIR & ~os.O_NOFOLLOW, dir_fd=dir_fd)


def _read(dir_fd, name, limit):
    """The bytes of regular file `name` in dir_fd: never through a symlink, never a FIFO (O_NONBLOCK, then fstat), at most `limit`
    bytes; FileNotFoundError when it is not there, OSError for anything else wrong with it."""
    fd = os.open(name, OPEN_FILE, dir_fd=dir_fd)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise OSError(f"{name} is not a regular file")
        if st.st_size > limit:
            raise OSError(f"{name} is larger than {limit} bytes")
        with os.fdopen(fd, "rb", closefd=False) as f:
            raw = f.read(limit + 1)
        if len(raw) > limit:
            raise OSError(f"{name} grew past {limit} bytes")
        return raw
    finally:
        os.close(fd)


def _bigger(dir_fd, name, left, limit):
    """True when `name` is a regular file that fits its own limit but not the bytes left of the room's budget (Rev 1 R6)."""
    try:
        st = os.stat(name, dir_fd=dir_fd, follow_symlinks=False)
    except OSError:
        return False
    return stat.S_ISREG(st.st_mode) and left < st.st_size <= limit


def _exists(dir_fd, name):
    try:
        os.stat(name, dir_fd=dir_fd, follow_symlinks=False)
        return True
    except OSError:
        return False


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


class Cards:
    def __init__(self, jobs_dir, queues_dir, scrub):
        self.jobs_dir, self.queues_dir, self.scrub = Path(jobs_dir), Path(queues_dir), scrub

    # ---- strings and JSON values ------------------------------------------------------------------------------------------

    def s(self, v):
        return self.scrub(v) if isinstance(v, str) else ""

    def j(self, v):
        """A JSON value written as one scrubbed string (an `actual`, an `expect`, the overrides)."""
        try:
            return self.scrub(json.dumps(v, sort_keys=True, ensure_ascii=False))
        except (TypeError, ValueError, RecursionError):
            return ""

    # ---- opening ------------------------------------------------------------------------------------------------------------

    def _job_dir(self, job_id):
        """(sfd, jfd) of a job directory, or None; the caller closes both."""
        if not isinstance(job_id, str) or not UI_ID.fullmatch(job_id):
            return None
        try:
            sfd = _open_dir(str(self.jobs_dir))
        except OSError:
            return None
        try:
            return sfd, _open_dir(job_id, sfd)
        except OSError:
            os.close(sfd)
            return None

    def _job_json(self, jfd):
        try:
            data = json.loads(_read(jfd, "job.json", JOB_JSON_MAX))
        except (OSError, ValueError, RecursionError):
            return None
        return data if isinstance(data, dict) else None

    def read_job(self, job_id, kind):
        """job.json of job `job_id` when it is a job of `kind` with an `inputs` object, else None."""
        d = self._job_dir(job_id)
        if d is None:
            return None
        try:
            data = self._job_json(d[1])
        finally:
            for fd in d:
                os.close(fd)
        if data is None or data.get("kind") != kind or not isinstance(data.get("inputs"), dict):
            return None
        return data

    # ---- examples -----------------------------------------------------------------------------------------------------------

    def _calls(self, text):
        """(calls, examples) of the argus-examples block of an issue text: what the code job will read."""
        present, parsed, problems = eg.extract(text)
        if not present or problems:
            return [], []
        return [{"id": e["id"], "tier": e["tier"], "setup": self.s(e["setup"]), "run": self.s(e["run"]),
                 **({"expect": self.j(e["expect"])} if "expect" in e else {"raises": self.s(e["raises"])}),
                 **({"overrides": self.j(e["overrides"])} if e.get("overrides") else {}), "says": self.s(e["says"])}
                for e in parsed], parsed

    def _result_rows(self, results, where):
        out = []
        for r in results:
            row = {"id": r["id"], "tier": r["tier"], "status": r["status"], "where": where}
            for k in ("actual", "base_actual"):
                if k in r:
                    row[k] = self.j(r[k])
            out.append(row)
        return out

    def examples(self, text, stored, bound):
        """The examples card of one issue. text: the issue text read now (None: not readable). stored: what the writer's turn kept
        ({examples, results, no_examples, note, tier_moves}) or None. bound: the file read now is the one the stored results belong to."""
        card = {"calls": [], "results": None, "why": None, "no_examples": None, "note": None, "tier_moves": [], "summary": None}
        if text is None:
            card["why"] = "teks issue tidak terbaca"
            return card
        calls, parsed = self._calls(text)
        card["calls"] = calls
        if self._leaks(calls):
            return {"withheld": True}
        card["summary"] = self._summary(calls, None)

        def not_run():                  # an item the writer did not run (a PRD item after the first): its code job will
            card["why"] = NOT_RUN_WHY
            card["results"] = [{"id": c["id"], "tier": c["tier"], "status": NOT_RUN, "where": "belum"} for c in calls]
            card["summary"] = self._summary(calls, card["results"])
        if not isinstance(stored, dict):
            if not calls:
                card["why"] = "tanpa contoh"
            else:
                not_run()
            return card
        if stored.get("absent"):
            card["why"] = "dari sebelum gerbang contoh"
            return card
        card["no_examples"] = self.s(stored["no_examples"]) if isinstance(stored.get("no_examples"), str) else None
        card["note"] = eg.RUNNER_NOTE if stored.get("note") else None
        moves = stored.get("tier_moves") if isinstance(stored.get("tier_moves"), list) else []
        card["tier_moves"] = [{"id": m["id"], "from": m["from"], "to": m["to"]} for m in moves
                              if isinstance(m, dict) and isinstance(m.get("id"), str) and ex.ID.fullmatch(m["id"])
                              and m.get("from") in ex.TIERS and m.get("to") in ex.TIERS]
        results = stored.get("results")
        if not isinstance(results, list) or not results:
            if calls and not card["note"]:
                not_run()
            return card
        ids = [c["id"] for c in calls]
        same = eg.digest(parsed) == eg.digest(stored.get("examples") if isinstance(stored.get("examples"), list) else [])
        clean = [eg._result(r, set(ids)) for r in results]
        tiers = {c["id"]: c["tier"] for c in calls}
        if not bound or not same:
            card["why"] = "berkas tidak cocok dengan hasil"
        elif (any(r is None for r in clean) or sorted(r["id"] for r in clean) != sorted(ids)
              or any(r["tier"] != tiers[r["id"]] for r in clean)):
            card["why"] = "id tidak cocok"
        else:
            card["results"] = self._result_rows(clean, "penulis")
            card["summary"] = self._summary(calls, card["results"])
        return card

    @staticmethod
    def _summary(calls, results):
        """Counts only, from machine fields (the tier of each call, the status of each result): how many examples, how many check the new
        behaviour (tier `after`), and the statuses. `after` = 0 is the line a reader needs: a rule with a new number and no `after` example
        has a number the machine did not check."""
        statuses = {}
        for r in results or []:
            statuses[r["status"]] = statuses.get(r["status"], 0) + 1
        return {"calls": len(calls), "after": sum(1 for c in calls if c["tier"] == "after"),
                "whatif": sum(1 for c in calls if c["tier"] == "whatif"), "statuses": statuses}

    @staticmethod
    def _leaks(calls):
        """A key pattern in the text of the calls, also when it is split between `setup` and `run` (the separators of code removed)."""
        for c in calls:
            joined = "".join(str(c.get(k, "")) for k in ("setup", "run", "expect", "raises", "overrides", "says"))
            for text in (joined, re.sub(r"[\s\"'+]", "", joined)):
                if sd.KEY.search(text.encode("utf-8", "replace")):
                    return True
        return False

    def code_results(self, code_job_id, parsed):
        """{at_base, after_agent} of a code job from its two files, each {kind, why, results}: nothing is read when there is no job."""
        out = {"at_base": None, "after_agent": None}
        d = self._job_dir(code_job_id) if code_job_id else None
        if d is None or not parsed:
            return out
        sfd, jfd = d
        try:
            data = self._job_json(jfd)
            if data is None or data.get("kind") != "code":
                return out
            snap = (data.get("intake") or {}).get("snapshot_sha256")
            if isinstance(snap, str):
                out["at_base"] = self._stored(jfd, eg.INTAKE_FILE, eg.intake_key(snap, parsed), parsed, "intake")
            sids = sorted((k for k, st in (data.get("stages") or {}).items() if isinstance(st, dict) and st.get("kind") == "agent"
                           and re.fullmatch(r"a[0-9]{1,3}", k)), key=lambda k: int(k[1:]))
            if sids:
                patch = (((data["stages"][sids[-1]]).get("review")) or {}).get("patch_sha256")
                if isinstance(patch, str):
                    out["after_agent"] = self._stored(jfd, f"examples_audit_{sids[-1]}.json", eg.audit_key(patch, parsed), parsed,
                                                      "audit")
        finally:
            os.close(jfd)
            os.close(sfd)
        return out

    def _stored(self, jfd, name, key, parsed, where):
        try:
            raw = _read(jfd, name, DOC_MAX)
        except FileNotFoundError:
            return {"kind": "none", "why": None, "results": None}
        except OSError:
            return {"kind": "error", "why": None, "results": None}
        try:
            text = raw.decode("utf-8")                    # strict, as eg.load reads the file: bad bytes are an error, never a result
        except UnicodeDecodeError:
            return {"kind": "error", "why": None, "results": None}
        kind, val = eg.parse_stored(text, key, parsed)
        return {"kind": kind, "why": self.s(val) if isinstance(val, str) else None,
                "results": self._result_rows(val, where) if kind == "results" else None}

    def withhold_keys(self, card):
        """A key pattern anywhere in the card (a key split across `setup` and `run`) withholds every examples field of it (and the failed examples of an install card: SPEC_CHAT_ALLOW_FAILED_EXAMPLES Rev 1, 1)."""
        if not sd.KEY.search(json.dumps(card, ensure_ascii=False).encode("utf-8")):
            return card

        def strip(o):
            if isinstance(o, dict):
                return {k: ({"withheld": True} if k in ("examples", "examples_failed") else strip(v)) for k, v in o.items()}
            if isinstance(o, list):
                return [strip(v) for v in o]
            return o
        return strip(card)

    # ---- the issue job's examples (a field of GET /api/issues/<job>) ---------------------------------------------------------

    def issue_examples(self, data, issue_raw):
        try:
            return self._issue_examples(data, issue_raw)
        except Exception:
            return None

    def _issue_examples(self, data, issue_raw):
        """The examples card of an issue job: the writer's message whose issue_sha256 is the job's (never conversation[-1]), bound to the
        issue file; None when the job has no issue yet. Sent on to the code job's results once the job is handed off."""
        want = data.get("issue_sha256")
        if not isinstance(want, str) or issue_raw is None:
            return None
        msg = next((m for m in reversed(data.get("conversation") or []) if isinstance(m, dict) and m.get("from") == "writer"
                    and m.get("issue_sha256") == want), None)
        if msg is None:
            return None
        text = issue_raw.decode("utf-8", "replace")
        card = self.examples(text, msg.get("examples") if msg.get("examples") else {"absent": True}, _sha(issue_raw) == want)
        handoff = (data.get("handoff") or {}).get("job")
        if isinstance(handoff, str):
            card.update(self.code_results(handoff, self._calls(text)[1]))
        return card

    # ---- PRD jobs -------------------------------------------------------------------------------------------------------------

    def _folder(self, jfd, turn, items):
        """({name: bytes}, why) of the folder prd-<turn>: PRD.md, issues.json and issue-1..N.md, read here, or (None, why)."""
        if not isinstance(turn, str) or not TURN.fullmatch(turn):
            return None, "nama giliran tidak sah"
        try:
            dfd = _open_dir(f"prd-{turn}", jfd)
        except OSError:
            return None, "folder tidak terbaca"
        try:
            files = {"PRD.md": _read(dfd, "PRD.md", DOC_MAX), "issues.json": _read(dfd, "issues.json", DOC_MAX)}
            for n in range(1, min(items, ITEMS_MAX) + 1):
                files[f"issue-{n}.md"] = _read(dfd, f"issue-{n}.md", ISSUE_MAX)
            files["__superseded__"] = b"1" if _exists(dfd, "SUPERSEDED") else b""
        except OSError:
            return None, "berkas folder tidak terbaca atau terlalu besar"
        finally:
            os.close(dfd)
        return files, None

    def prd(self, job_id):
        try:
            return self._prd(job_id)
        except Exception:
            return None

    def _prd(self, job_id):
        d = self._job_dir(job_id)
        if d is None:
            return None
        sfd, jfd = d
        try:
            data = self._job_json(jfd)
            if data is None or data.get("kind") != "prd" or not isinstance(data.get("inputs"), dict):
                return None
            i = data["inputs"]
            turns = [t for t in data.get("prd_turns") or [] if isinstance(t, dict)]
            card = {"id": job_id, "state": self.s(data.get("state")), "repo": self.s(i.get("repo_name")),
                    "inputs_commit12": self.s(str(i.get("commit"))[:12]), "turn": None, "commit12": None, "stale": None,
                    "superseded": None, "folder_sha12": None, "prd_md": None, "items": [], "warnings": [], "questions": [],
                    "text_only": k2.job_text_only(data), "money": {"job_cap": data.get("max_usd") if isinstance(data.get("max_usd"), (int, float)) else None,
                              "spent": self._spent(data), "queue_usd": None}, "queues": [], "why": None}
            writer = [m for m in data.get("conversation") or [] if isinstance(m, dict) and m.get("from") == "writer"]
            if writer and isinstance(writer[-1].get("questions"), list):
                card["questions"] = [self.s(q) for q in writer[-1]["questions"][:10]]
            card["writer_reply"] = self.s(writer[-1]["text"])[:WRITER_REPLY_MAX] if writer and isinstance(writer[-1].get("text"), str) and writer[-1]["text"].strip() else None      # a turn with no folder (a question to the human) is only here
            if not turns:
                card["why"] = "belum ada folder"
                return card
            t = turns[-1]
            n_items = t["items"] if isinstance(t.get("items"), int) and 0 < t["items"] <= ITEMS_MAX else 0
            card.update(turn=self.s(t.get("turn")), commit12=self.s(str(t.get("commit"))[:12]),
                        stale=t.get("commit") != i.get("commit"), folder_sha12=self.s(str(t.get("folder_sha"))[:12]),
                        warnings=[self.s(w) for w in (t.get("warnings") or [])[:20]])
            card["money"]["queue_usd"] = t.get("max_usd") if isinstance(t.get("max_usd"), (int, float)) else None
            files, why = self._folder(jfd, t.get("turn"), n_items)
            if files is None:
                card["why"] = why
                return card
            card["superseded"] = bool(files.pop("__superseded__"))
            bound = rp.folder_sha(files) == t.get("folder_sha") if n_items else False
            card["prd_md"] = self.s(files["PRD.md"].decode("utf-8", "replace"))
            per_item = t.get("examples") if isinstance(t.get("examples"), list) else [None] * n_items
            for n in range(1, n_items + 1):
                raw = files.get(f"issue-{n}.md")
                text = raw.decode("utf-8", "replace") if raw is not None else None
                stored = per_item[n - 1] if n - 1 < len(per_item) and per_item[n - 1] else None
                ex_card = self.examples(text, stored if stored is not None else ({"absent": True} if "examples" not in t else None), bound)
                touches = (t.get("touches") or [])[n - 1] if n - 1 < len(t.get("touches") or []) else []
                creates = (t.get("creates") or [])[n - 1] if n - 1 < len(t.get("creates") or []) else []
                clashes = (t.get("clashes") or [])[n - 1] if n - 1 < len(t.get("clashes") or []) else []
                card["items"].append({
                    "n": n, "title": self.s((text or "").split("\n", 1)[0]) if text is not None else "",
                    "text": self.s(eg.without_block(text)) if text is not None else "",
                    "touches": [self.s(x) for x in touches if isinstance(x, str)][:8],
                    "creates": [self.s(x) for x in creates if isinstance(x, str)][:8],
                    "clashes": [{"file": self.s(c.get("file")), "line": c.get("line") if isinstance(c.get("line"), int) else 0,
                                 "why": self.s(c.get("why"))} for c in clashes if isinstance(c, dict)][:10],
                    "examples": ex_card})
            card["queues"] = [r["id"] for r in self._queue_rows(derive=False)[0] if r.get("prd_job") == job_id]
            return self.withhold_keys(card)
        finally:
            os.close(jfd)
            os.close(sfd)

    @staticmethod
    def _spent(data):
        """What the finished stages of the job recorded (None when any stage has no number yet: unknown is never 0). Not the ledger."""
        stages = data.get("stages")
        if not isinstance(stages, dict):
            return None
        total = 0.0
        for st in stages.values():
            if not isinstance(st, dict) or not isinstance(st.get("usd"), (int, float)) or isinstance(st["usd"], bool):
                return None
            total += st["usd"]
        return round(total, 6)

    # ---- the PRD room (docs/reviews/SPEC_PRD_ROOM.md Rev 1): one read-only answer for one PRD job ---------------------------------

    def _room_folder(self, jfd, turn, items, budget):
        """(files, why, used) of prd-<turn> as _folder reads it, each file read with the limit min(its own limit, the bytes left of the
        answer's budget) (Rev 1 R6): a folder that does not fit is refused whole, never read in part."""
        if not isinstance(turn, str) or not TURN.fullmatch(turn):
            return None, "nama giliran tidak sah", 0
        try:
            dfd = _open_dir(f"prd-{turn}", jfd)
        except OSError:
            return None, "folder tidak terbaca", 0
        used = 0
        try:
            names = [("PRD.md", DOC_MAX), ("issues.json", DOC_MAX)] + [(f"issue-{n}.md", ISSUE_MAX) for n in range(1, min(items, ITEMS_MAX) + 1)]
            files = {}
            for name, limit in names:
                left = budget - used
                if left <= 0:
                    return None, ROOM_TOO_BIG, 0
                try:
                    files[name] = _read(dfd, name, min(limit, left))
                except FileNotFoundError:
                    return None, "berkas folder tidak terbaca atau terlalu besar", 0
                except OSError:
                    return None, ROOM_TOO_BIG if _bigger(dfd, name, left, limit) else "berkas folder tidak terbaca atau terlalu besar", 0
                used += len(files[name])
            files["__superseded__"] = b"1" if _exists(dfd, "SUPERSEDED") else b""
        finally:
            os.close(dfd)
        return files, None, used

    def _room_conversation(self, data):
        out = []
        for m in [m for m in data.get("conversation") or [] if isinstance(m, dict) and m.get("from") in ("human", "writer")][-ROOM_CONV_MAX:]:
            text = self.s(m.get("text"))                          # scrubbed whole, then cut (Rev 1 R5)
            if len(text) > ROOM_TEXT_MAX:
                text = text[:ROOM_TEXT_MAX] + ROOM_CUT
            qs = m.get("questions") if m.get("from") == "writer" and isinstance(m.get("questions"), list) else []
            out.append({"from": m["from"], "at": self.s(m.get("at")), "text": text,
                        "questions": [self.s(q)[:ROOM_QUESTION_MAX] for q in qs if isinstance(q, str)][:10]})
        return out

    @staticmethod
    def _room_diff(old, new):
        """{hunks, cut, why} of the changed lines between two scrubbed texts (None: the file is absent in that version)."""
        a = old.split("\n") if old is not None else []
        b = new.split("\n") if new is not None else []
        if len(a) > ROOM_DIFF_LINES_MAX or len(b) > ROOM_DIFF_LINES_MAX:
            return {"hunks": [], "cut": True, "why": ROOM_DIFF_LONG}
        hunks = []
        for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
            if op in ("replace", "delete"):                       # from the opcodes, never by parsing diff text: a "---" line is content
                hunks += [{"kind": "del", "text": x} for x in a[i1:i2]]
            if op in ("replace", "insert"):
                hunks += [{"kind": "add", "text": x} for x in b[j1:j2]]
        return {"hunks": hunks, "cut": False, "why": None}

    def _room_issue(self, n, title, item, q):
        """One card of the board from the queue card's item (Rev 0 B, Rev 1 R3 and R4)."""
        status, stopped, job_state = "belum_mulai", False, None
        if item is not None:
            job_state = item.get("job_state") or None
            if item.get("applied"):
                status = "terpasang"
            elif item.get("job") and job_state not in ("NEW", "ABANDONED"):
                status, stopped = "dikerjakan", job_state in rq.FAILED
        waiting = None
        if status != "terpasang":
            nxt = q.get("next") or ""
            if re.match(r"item " + str(n) + r"[: ]", nxt):
                waiting = nxt
            elif q.get("state") == "PENDING":
                waiting = ROOM_WAIT_GO
            if item is not None and item.get("text_matches") is False:
                waiting = "berkas issue berubah"
        return {"n": n, "title": title, "status": status, "stopped": stopped, "waiting_for": waiting,
                "job": item.get("job") if item else None, "job_state": job_state}

    def _room_plain(self, t, n_items, bound):
        """Per item {title, text, label, line} | None from the turn record's `plain` (SPEC_PRD_PLAIN C, R5): only a list of exactly n_items entries of a bound
        version; each text scrubbed, then cut to the writer's limit (job.json can be edited by hand); a label outside the writer's tuple or an empty text is None."""
        raw = t.get("plain")
        if not bound or not isinstance(raw, list) or len(raw) != n_items:
            return [None] * n_items
        out = []
        for e in raw:
            ok = isinstance(e, dict) and e.get("label") in pw.PLAIN_LABELS and all(isinstance(e.get(k), str) and e[k].strip() for k in ("title", "text", "line"))
            if not ok:
                out.append(None)
                continue
            got = {"label": e["label"]}
            for key, hi in (("title", pw.PLAIN_TITLE_MAX), ("text", pw.PLAIN_TEXT_MAX), ("line", pw.PLAIN_LINE_MAX)):
                v = self.s(e[key].strip())
                got[key] = v[:hi] + ROOM_CUT if len(v) > hi else v
            out.append({k: got[k] for k in pw.PLAIN_KEYS})
        return out

    def prd_room(self, job_id):
        try:
            return self._prd_room(job_id)
        except Exception:
            return None

    def _prd_room(self, job_id):
        d = self._job_dir(job_id)
        if d is None:
            return None
        sfd, jfd = d
        try:
            data = self._job_json(jfd)
            if data is None or data.get("kind") != "prd" or not isinstance(data.get("inputs"), dict):
                return None
            i = data["inputs"]
            text_only = k2.job_text_only(data)
            spent = self._spent(data)
            turns = [t for t in data.get("prd_turns") or [] if isinstance(t, dict)]
            room = {"id": job_id, "data_only": True,
                    "job": {"id": job_id, "state": self.s(data.get("state")), "repo": self.s(i.get("repo_name")), "text_only": text_only,
                            "spent": spent, "job_cap": data.get("max_usd") if isinstance(data.get("max_usd"), (int, float)) and not isinstance(data.get("max_usd"), bool) else None},
                    "conversation": self._room_conversation(data), "versions": [], "diffs": [], "issues": [], "latest": None,
                    "queues": [], "queue": None, "why": None}
            shown = {}                                             # version -> (files as scrubbed texts, turn) of a readable version
            budget = ROOM_BYTES
            first = max(len(turns) - ROOM_VERSIONS_MAX, 0)
            entries = []
            for pos in range(len(turns) - 1, first - 1, -1):        # newest first: the budget goes to the newest version (Rev 1 R6)
                t, version = turns[pos], pos + 1
                n_items = t["items"] if isinstance(t.get("items"), int) and not isinstance(t.get("items"), bool) and 0 < t["items"] <= ITEMS_MAX else 0
                files, why, used = self._room_folder(jfd, t.get("turn"), n_items, budget)
                if files is None:
                    entries.append({"version": version, "turn": self.s(t.get("turn")), "why": why})
                    continue
                budget -= used
                superseded = bool(files.pop("__superseded__"))
                bound = rp.folder_sha(files) == t.get("folder_sha") if n_items else False
                texts = {"PRD.md": self.s(files["PRD.md"].decode("utf-8", "replace"))}
                items = []
                for n in range(1, n_items + 1):
                    raw = files[f"issue-{n}.md"].decode("utf-8", "replace")
                    texts[f"issue-{n}.md"] = self.s(eg.without_block(raw))            # scrubbed whole, never the raw file (Rev 1 R5)
                    items.append({"n": n, "title": texts[f"issue-{n}.md"].split("\n", 1)[0], "text": texts[f"issue-{n}.md"]})
                for it, p in zip(items, self._room_plain(t, n_items, bound)):
                    it["plain"] = p
                shown[version] = (texts, t, bound, items)
                entries.append({"version": version, "turn": self.s(t.get("turn")), "folder_sha12": self.s(str(t.get("folder_sha"))[:12]),
                                "commit12": self.s(str(t.get("commit"))[:12]), "superseded": superseded, "stale": t.get("commit") != i.get("commit"),
                                "bound": bound, "plain": bool(items) and all(it["plain"] is not None for it in items),
                                "prd_md": texts["PRD.md"], "items": items})
            room["versions"] = sorted(entries, key=lambda e: e["version"])
            room["latest"] = len(turns) if turns else None
            if not turns:
                room["why"] = "belum ada folder"
            work = 0                                               # lines handed to difflib in this answer (ROOM_DIFF_WORK)
            for v in sorted(shown):
                if v - 1 not in shown:
                    continue
                old, new = shown[v - 1][0], shown[v][0]
                names = ["PRD.md"] + sorted({k for k in list(old) + list(new) if k.startswith("issue-")}, key=lambda k: int(k[6:-3]))
                files_out, total = [], 0
                for name in names:
                    a, b = old.get(name), new.get(name)
                    if a == b:
                        continue
                    lines = (a or "").count("\n") + (b or "").count("\n") + 2
                    if max((a or "").count("\n"), (b or "").count("\n")) + 1 > ROOM_DIFF_LINES_MAX:
                        lines = 0                                  # _room_diff refuses it without difflib
                    if total >= ROOM_DIFF_MAX:                     # the shown lines are used up: no more difflib under the lock
                        files_out.append({"file": name, "hunks": [], "cut": True, "why": None})
                        continue
                    if work + lines > ROOM_DIFF_WORK:
                        files_out.append({"file": name, "hunks": [], "cut": True, "why": ROOM_DIFF_LONG})
                        continue
                    work += lines
                    got = self._room_diff(a, b)
                    if not got["hunks"] and not got["cut"]:
                        continue
                    left = ROOM_DIFF_MAX - total
                    if len(got["hunks"]) > left:
                        got["hunks"], got["cut"] = got["hunks"][:max(left, 0)], True
                    total += len(got["hunks"])
                    files_out.append({"file": name, **got})
                room["diffs"].append({"version": v, "against": v - 1, "files": files_out})
            rows = [r for r in self._queue_rows(derive=False)[0] if r.get("prd_job") == job_id]
            room["queues"] = [r["id"] for r in rows]
            room["journey"], room["issues"], room["queue"] = self._room_state(job_id, turns, shown, rows, text_only, spent)
            return room
        finally:
            os.close(jfd)
            os.close(sfd)

    def _room_state(self, job_id, turns, shown, rows, text_only, spent):
        """(journey, issues, queue) of the room from the newest linked queue that is not CLOSED, read once with _queue (Rev 0 B, Rev 1 R1 and R2)."""
        latest = len(turns) if turns else None
        latest_shown = shown.get(latest) if latest is not None else None
        written = bool(shown)
        steps = [{"key": "ditulis", "label": "PRD ditulis", "done": written,
                  "detail": (f"${spent:.4f}" if spent is not None else "biaya tidak diketahui") if written else "belum ada folder yang terbaca"},
                 {"key": "disetujui", "label": "Disetujui", "done": False, "detail": None},
                 {"key": "jalan", "label": "Antrean jalan", "done": False, "detail": None},
                 {"key": "terpasang", "label": "Terpasang", "done": False, "detail": None}]
        titles = [(it["n"], it["title"]) for it in latest_shown[3]] if latest_shown else []
        queue, issues = None, []

        def unknown(line):
            return [{"n": n, "title": t, "status": "tidak_diketahui", "stopped": False, "waiting_for": line, "job": None, "job_state": None} for n, t in titles]
        if text_only:
            for s in steps[1:]:
                s["detail"] = ROOM_TEXT_ONLY
            issues = [{"n": n, "title": t, "status": "belum_mulai", "stopped": False, "waiting_for": ROOM_TEXT_ONLY, "job": None, "job_state": None} for n, t in titles]
        elif not rows:
            steps[1]["detail"] = ROOM_WAIT_PRD
            issues = [{"n": n, "title": t, "status": "belum_mulai", "stopped": False, "waiting_for": ROOM_WAIT_PRD, "job": None, "job_state": None} for n, t in titles]
        else:
            chosen = None
            for r in rows:                                          # newest first; a CLOSED queue has no per-item facts (Rev 1 R2)
                q = self.queue(r["id"])                                # guarded: an unreadable queue is R2's "tidak terbaca", not a 404
                if q is not None and q.get("state") == "CLOSED":
                    continue
                chosen = (r["id"], q)
                break
            if chosen is None:
                steps[1]["detail"] = "antrean ditutup; PRD perlu disetujui lagi"
                issues = unknown("antrean ditutup")
            else:
                qid, q = chosen
                if q is None or q.get("state") is None:
                    queue = {"id": qid, "state": None, "next": None, "same_version": None}
                    steps[1].update(done=True, detail="antrean " + qid)
                    steps[2]["detail"] = ROOM_QUEUE_UNREAD
                    issues = unknown(ROOM_QUEUE_UNREAD)
                else:
                    sha = self._queue_prd_sha(qid)
                    same = (latest_shown is not None and latest_shown[2] and isinstance(sha, str)
                            and sha == latest_shown[1].get("folder_sha"))
                    queue = {"id": qid, "state": q["state"], "next": q.get("next"), "same_version": same}
                    if not same and isinstance(sha, str) and turns and sha == turns[-1].get("folder_sha"):
                        steps[1]["detail"] = ROOM_LATEST_UNMAPPED           # the queue is of the latest turn, but its folder is unread or edited
                        issues = unknown(ROOM_LATEST_UNMAPPED)
                    elif not same:
                        steps[1]["detail"] = "antrean dibuat dari versi lain; versi terbaru belum disetujui"
                        issues = unknown("antrean dari versi lain")
                    else:
                        st = q["state"]
                        steps[1].update(done=True, detail="antrean " + qid)
                        steps[2].update(done=st in ("WAITING", "STOPPED", "DONE"), detail=q.get("next") or None)
                        steps[3]["done"] = st == "DONE"
                        by_n = {it.get("n"): it for it in q.get("items") or [] if isinstance(it, dict)}
                        issues = [self._room_issue(n, t, by_n.get(n), q) for n, t in titles]
        if text_only:
            current = 1 if written else 0
        else:
            current = next((k for k, s in enumerate(steps) if not s["done"]), 3)
        return {"steps": steps, "current": current}, issues, queue

    def _queue_prd_sha(self, qid):
        """The `prd.sha` a queue recorded (the folder it was made from), or None."""
        qfd = self._queues_fd()
        if qfd is None:
            return None
        try:
            got = self._queue_json(qfd, qid)
            if got is None:
                return None
            os.close(got[1])
            sha = (got[0].get("prd") or {}).get("sha")
            return sha if isinstance(sha, str) else None
        finally:
            os.close(qfd)

    # ---- queues -----------------------------------------------------------------------------------------------------------------

    def _queues_fd(self):
        try:
            return _open_dir(str(self.queues_dir))
        except OSError:
            return None

    def _queue_json(self, qfd, qid):
        """(q, qdir_fd) of queue qid, or None; the caller closes the directory."""
        if not isinstance(qid, str) or not rq.QUEUE_ID.fullmatch(qid):
            return None
        try:
            dfd = _open_dir(qid, qfd)
        except OSError:
            return None
        try:
            q = json.loads(_read(dfd, "queue.json", QUEUE_MAX))
        except (OSError, ValueError, RecursionError):
            os.close(dfd)
            return None
        if not rq.shape_ok(q, qid):
            os.close(dfd)
            return None
        return q, dfd

    def _same_jobs_dir(self, q):
        try:
            return os.path.realpath(q["jobs_dir"]) == os.path.realpath(self.jobs_dir)
        except (OSError, ValueError, KeyError):
            return False

    def _prd_job_of(self, q):
        """The PRD job a queue was made from: the parent directory name of q.prd.dir when its grandparent is the chat's jobs dir; the
        directory itself is never opened."""
        p = (q.get("prd") or {}).get("dir")
        if not isinstance(p, str):
            return None
        path = Path(p)
        if UI_ID.fullmatch(path.parent.name) and os.path.realpath(path.parent.parent) == os.path.realpath(self.jobs_dir):
            return path.parent.name
        return None

    def _queue_rows(self, derive=True):
        """([row], truncated) of the queues of the queues directory, newest first."""
        qfd = self._queues_fd()
        if qfd is None:
            return [], False
        rows, truncated = [], False
        try:
            names = sorted((n for n in os.listdir(qfd) if rq.QUEUE_ID.fullmatch(n)), reverse=True)
            if len(names) > SCAN_QUEUES:
                names, truncated = names[:SCAN_QUEUES], True
            for qid in names:
                got = self._queue_json(qfd, qid)
                if got is None:
                    continue
                q, dfd = got
                os.close(dfd)
                ok = self._same_jobs_dir(q)
                state, applied_n = None, None
                if ok and derive and len(rows) < DERIVE_ROWS:
                    try:
                        d = self._derive(q)
                        state = d[0]
                        if state is not None:                                                               # no state (too many items): no count either, never "0 of N"
                            applied_n = sum(1 for f in d[2] if isinstance(f, dict) and f.get("applied"))       # SPEC_CHAT_UI3B 3: the items whose commit the card shows
                    except Exception:
                        state = None
                rows.append({"id": qid, "kind": "queue", "title": self.s(q["name"]), "state": state, "repo": self.s(q["name"]),
                             "at": _queue_time(qid), "items": len(q["items"]) if ok else None, "applied_n": applied_n,
                             **({} if ok else {"why": "jobs dir lain"}), "prd_job": self._prd_job_of(q) if ok else None})
        finally:
            os.close(qfd)
        return rows, truncated

    def _item_job(self, job_id):
        """(job.json dict or None, status): status "missing" (no such job directory), "bad" (there, but unreadable, too large, not a code
        job or without an inputs object: `rq.derive` would open it and stop on it), or "ok"."""
        if not isinstance(job_id, str) or not job_id:
            return None, "missing"
        if not UI_ID.fullmatch(job_id):
            return None, "bad"
        d = self._job_dir(job_id)
        if d is None:
            try:
                present = os.path.lexists(self.jobs_dir / job_id)
            except OSError:
                present = True
            return None, "bad" if present else "missing"
        try:
            data = self._job_json(d[1])
        finally:
            for fd in d:
                os.close(fd)
        if data is None or data.get("kind") != "code" or not isinstance(data.get("inputs"), dict):
            return None, "bad"
        return data, "ok"

    def _committed(self, job):
        """Nano-dollars a started job holds of the queue's money, as the chat can tell it without the ledger (job.json; the queue's own count reads the
        ledger): what its stages recorded when no step of the queue can spend on it again (rq.SPENT_ONLY: APPLIED, ABANDONED, ...), else its whole
        cap; a stage with no recorded cost counts as the cap."""
        cap = to_nano(job.get("max_usd")) if isinstance(job.get("max_usd"), (int, float)) and not isinstance(job.get("max_usd"), bool) else 0
        if job.get("state") in rq.SPENT_ONLY:
            spent = self._spent(job)
            return to_nano(spent) if spent is not None else cap
        return cap

    def _used_all_steps(self, job_id):
        """True when the last agent stage of the job ended its last attempt at `max_steps` (result.json read through descriptors, as the other chat reads); anything wrong is False."""
        data, status = self._item_job(job_id)
        if status != "ok":
            return False
        d = self._job_dir(job_id)
        if d is None:
            return False
        try:
            sids = sorted((k for k, v in (data.get("stages") or {}).items() if isinstance(v, dict) and v.get("kind") == "agent" and re.fullmatch(r"a[0-9]{1,3}", k)), key=lambda k: int(k[1:]))
            run_id = data["stages"][sids[-1]]["run_id"]
            if not isinstance(run_id, str) or not re.fullmatch(r"j[0-9]{8}_[0-9]{6}_[0-9a-f]{4}-a[0-9]{1,3}", run_id):
                return False
            runs = _open_dir("runs", d[1])
            try:
                run = _open_dir(run_id, runs)
                try:
                    return rq.ended_at_max_steps(json.loads(_read(run, "result.json", JOB_JSON_MAX)))
                finally:
                    os.close(run)
            finally:
                os.close(runs)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError):
            return False
        finally:
            for fd in d:
                os.close(fd)

    def _stopped_hint(self, q, item, job, st):
        """What the human does about a job that stopped the queue: one fixed sentence per cause (ids are scrubbed; commands are for the terminal, the chat runs none)."""
        j = self.s(job.get("job"))
        if st == "REJECTED":
            if len(item.get("retries") or []) < rq.MAX_RETRIES:
                return f"Coba lagi dengan temuan pembaca: argus queue retry {self.s(q.get('id'))} --item {item['n']} (di terminal)"
            return "Retry habis: ulangi issue ini dari PRD"
        if st == "AGENT_FAILED":
            chat = " Atau, kalau drafnya yang salah: tulis catatan lo di kolom bawah dan redraft (dari chat)." if (q.get("approved") or {}).get("via") == "ui" else ""     # SPEC_CHAT_REDRAFT: the button is offered only for such a queue
            if self._used_all_steps(job.get("job")):               # PENDING H11: `queue retry` is refused for it
                return "Agen kehabisan langkah (max_steps): pecah issue ini di PRD, lalu argus queue close (di terminal); retry ditolak." + chat
            if len(item.get("retries") or []) < rq.MAX_RETRIES:
                return f"Coba lagi dengan job baru (job agen yang gagal ditutup, tanpa temuan): argus queue retry {self.s(q.get('id'))} --item {item['n']} (di terminal)." + chat
            return "Retry habis: ulangi issue ini dari PRD." + chat
        return f"Lihat: argus status {j} (di terminal)"

    def _derive(self, q):
        """(state, next, per-item facts) of a queue as `rq.derive` would say it, computed here: the item jobs are read through file
        descriptors from the chat's jobs directory, nothing runs git, so the HEAD of the repository is not checked (the card says so), and
        the money is counted from job.json, not from the ledger. The CLI lines `derive` returns as `actions` are not produced."""
        n_items = len(q["items"])
        if n_items > QUEUE_ITEMS_MAX:
            return None, "terlalu banyak item untuk kartu", [None] * n_items
        if q.get("closed"):
            return "CLOSED", "antrean ditutup", [None] * n_items
        if not q.get("approved"):
            return "PENDING", "menunggu persetujuan antrean (di terminal)", [None] * n_items
        facts, commit, state, nxt, committed = [], q["base_commit"], None, "", 0
        for it in q["items"]:                                   # what the retired attempts of a retried item spent stays spent (`argus queue retry`)
            for r in it.get("retries") or []:
                data, st = self._item_job(r.get("job")) if isinstance(r, dict) else (None, "missing")
                spent = self._spent(data) if st == "ok" else None
                committed += to_nano(spent) if spent is not None else int((r or {}).get("spent_nano", 0)) if isinstance(r, dict) else 0
        for item in q["items"]:
            job, status = self._item_job(item.get("job")) if item.get("job") else (None, "missing")
            info = {"job": item.get("job") if status == "ok" else None, "job_state": None, "applied": None, "spent": None, "bound": False}
            if status == "ok":
                i = job.get("inputs") or {}
                info.update(job_state=self.s(job.get("state")), spent=self._spent(job))
                info["bound"] = (isinstance(i.get("issue"), str) and _sha(i["issue"].encode("utf-8")) == item["issue_sha256"]
                                 and i.get("commit") == commit and i.get("repo") == q["repo"])
            facts.append(info)
            if state is not None:
                continue
            if status == "bad":
                state, nxt = "STOPPED", f"item {item['n']}: job tidak terbaca atau bukan job code. Lihat: argus status <job> (di terminal)"
                continue
            if status == "ok" and not info["bound"]:
                state, nxt = "STOPPED", f"item {item['n']}: job {self.s(job.get('job'))} bukan issue antrean ini di commit ini. Lihat: argus status {self.s(job.get('job'))} (di terminal)"
                continue
            if status == "missing" or (not job.get("stages") and job.get("state") in ("NEW", "ABANDONED", "BLOCKED")):
                if status == "ok" and job.get("state") == "BLOCKED":
                    state, nxt = "STOPPED", f"item {item['n']}: job {self.s(job.get('job'))} BLOCKED sebelum tahap pertama. Lihat: argus status {self.s(job.get('job'))} (di terminal)"
                    continue
                left = to_nano(q["max_usd"]) - committed
                cap = to_nano(q["job_cap_usd"])
                if cap > left:
                    state, nxt = "STOPPED", (f"item {item['n']}: uang antrean (${q['max_usd']:.2f}) tersisa ${left / 1e9:.4f}, satu job butuh ${cap / 1e9:.2f}. "
                                             "Tidak ada perintah yang menambah uang antrean: tutup antrean ini dan buat antrean baru untuk issue yang tersisa (di terminal)")
                else:
                    state, nxt = "WAITING", f"item {item['n']} bisa mulai (HEAD tidak diperiksa dari chat; uang dihitung dari job.json)"
                continue
            committed += self._committed(job)
            st = job.get("state")
            if st == "APPLIED":
                commit_new, as_is = None, None
                for e in reversed(job.get("log") or []):
                    if isinstance(e, dict) and e.get("what") == "state" and e.get("new") == "APPLIED":
                        commit_new, as_is = e.get("commit"), e.get("as_is")
                        break
                if not isinstance(commit_new, str) or as_is is not True:
                    state, nxt = "STOPPED", f"item {item['n']}: APPLIED tetapi commitnya tidak tercatat sebagai patch. Lihat: argus status {self.s(job.get('job'))} (di terminal)"
                else:
                    info["applied"] = self.s(commit_new[:12])
                    commit = commit_new
                continue
            if st in rq.FAILED:
                state, nxt = "STOPPED", f"item {item['n']}: job {self.s(job.get('job'))} {self.s(st)}. " + self._stopped_hint(q, item, job, st)
            elif st == "AWAITING_APPROVAL":
                state, nxt = "WAITING", f"item {item['n']}: draf menunggu approve"
            elif st == "REVIEW_READY":
                state, nxt = "WAITING", f"item {item['n']}: paket review menunggu dibaca dan di-apply"
            else:
                state, nxt = "WAITING", f"item {item['n']}: job {self.s(job.get('job'))} {self.s(st)}"
        return (state or "DONE"), nxt, facts

    def queue(self, qid):
        try:
            return self._queue(qid)
        except Exception:
            return None

    def _queue(self, qid):
        qfd = self._queues_fd()
        if qfd is None:
            return None
        try:
            got = self._queue_json(qfd, qid)
            if got is None:
                return None
            q, dfd = got
            try:
                ok = self._same_jobs_dir(q)
                card = {"id": qid, "state": None, "repo": self.s(q["name"]), "jobs_dir_ok": ok, "items": None, "next": None,
                        "closed": self.s((q.get("closed") or {}).get("note")) if q.get("closed") else None,
                        "why": None if ok else "jobs dir lain"}
                if not ok:
                    return card
                state, nxt, facts = self._derive(q)
                card.update(state=state, next=self.s(nxt), items=[])
                if len(q["items"]) > QUEUE_ITEMS_MAX:
                    card.update(items=None, why="terlalu banyak item untuk kartu")
                    return card
                for item, info in zip(q["items"], facts):
                    n = item["n"]
                    text, matches = None, False
                    if isinstance(n, int) and 1 <= n <= ITEMS_MAX:
                        try:
                            raw = _read(dfd, f"issue-{n}.md", ISSUE_MAX)
                            text, matches = raw.decode("utf-8", "replace"), _sha(raw) == item["issue_sha256"]
                        except OSError:
                            pass
                    shown = text if matches else None
                    calls, parsed = self._calls(shown) if shown is not None else ([], [])
                    ex_card = {"calls": calls, "results": None,
                               "why": NOT_RUN_WHY if not info or not info.get("job") else None, "status": None}
                    if shown is None:
                        ex_card["why"] = "berkas berubah"
                    code = self.code_results(info.get("job") if info and info.get("bound") else None, parsed)
                    ex_card.update(code)
                    if not info or not info.get("job"):
                        ex_card["results"] = [{"id": c["id"], "tier": c["tier"], "status": NOT_RUN, "where": "belum"} for c in calls]
                    card["items"].append({
                        "n": n if isinstance(n, int) else 0, "title": self.s(shown.split("\n", 1)[0]) if shown is not None else "",
                        "text_matches": matches, "job": info.get("job") if info else None,
                        "job_state": info.get("job_state") if info else None, "applied": info.get("applied") if info else None,
                        "spent": info.get("spent") if info else None, "examples": ex_card})
                return self.withhold_keys(card)
            finally:
                os.close(dfd)
        finally:
            os.close(qfd)

    # ---- the list -----------------------------------------------------------------------------------------------------------------

    def listing(self, queue_rows=None):
        try:
            return self._listing(queue_rows)
        except Exception:
            return {"rows": [], "truncated": True}

    def _listing(self, queue_rows=None):
        rows, truncated, spent = [], False, 0
        try:
            sfd = _open_dir(str(self.jobs_dir))
        except OSError:
            sfd = None
        if sfd is not None:
            try:
                names = sorted((n for n in os.listdir(sfd) if UI_ID.fullmatch(n)), reverse=True)
                if len(names) > SCAN_JOBS:
                    names, truncated = names[:SCAN_JOBS], True
                for jid in names:
                    try:
                        jfd = _open_dir(jid, sfd)
                    except OSError:
                        continue
                    try:
                        raw = _read(jfd, "job.json", JOB_JSON_MAX)
                        spent += len(raw)
                        if spent > SCAN_BYTES:
                            truncated = True
                            break
                        data = json.loads(raw)
                    except (OSError, ValueError, RecursionError):
                        continue
                    finally:
                        os.close(jfd)
                    if not isinstance(data, dict) or data.get("kind") != "prd" or not isinstance(data.get("inputs"), dict):
                        continue
                    conv = [m for m in data.get("conversation") or [] if isinstance(m, dict) and m.get("from") == "human"]
                    first = (conv[0].get("text") if conv and isinstance(conv[0].get("text"), str) else "").split("\n", 1)[0]
                    turns = [t for t in data.get("prd_turns") or [] if isinstance(t, dict)]
                    rows.append({"id": jid, "kind": "prd", "title": self.s(first[:100] + ("…" if len(first) > 100 else "")), "state": self.s(data.get("state")),
                                 "repo": self.s(data["inputs"].get("repo_name")), "at": self.s(data.get("created_at")), "text_only": k2.job_text_only(data),
                                 "items": turns[-1].get("items") if turns and isinstance(turns[-1].get("items"), int) else None})
            finally:
                os.close(sfd)
        qrows, qtrunc = queue_rows if queue_rows is not None else self._queue_rows()
        rows += [{k: v for k, v in r.items() if k != "prd_job"} for r in qrows]
        rows.sort(key=lambda r: (r["at"] or "", r["id"]), reverse=True)
        return {"rows": rows[:ROWS_MAX], "truncated": truncated or qtrunc or len(rows) > ROWS_MAX}


def _queue_time(qid):
    """The creation time written in a queue id (q20261117T044144Z-ab12) as an ISO timestamp, for the list's order."""
    m = re.fullmatch(r"q([0-9]{4})([0-9]{2})([0-9]{2})T([0-9]{2})([0-9]{2})([0-9]{2})Z-[0-9a-f]{4}", qid)
    return "{}-{}-{}T{}:{}:{}Z".format(*m.groups()) if m else ""
