"""The two step buttons of the chat (docs/reviews/SPEC_CHAT_T4B.md, rev 1): `queue_step` (= `argus queue step Q --item N --via ui`: one drafter run for the next item
of a queue the chat itself approved) and `draft_approve` (= `argus approve JOB --sha DRAFTSHA --via ui`: the human approves the draft, the agent starts). The client sends
only the queue id; the item, the job, the sha, the money and every argument are read from the harness here, through directory descriptors, and the card shows them. The CLI
keeps its own gates (sha, check, lock, HEAD, `dr.check`). Apply, reject, abandon and retry are not here. `draft_redraft` (SPEC_CHAT_REDRAFT, = `argus redraft JOB --note-file F --via ui --after STAGE`):
the human redrafts the item of a queue the chat approved whose agent failed, with a note of their own; it approves nothing, `draft_approve` takes over.
"""
import hashlib
import json
import os
import re
import calendar
import stat
import time
from types import SimpleNamespace

from router import examples_read as er
from router import issue as ri
from router import job as rj
from router import queue as rq
from router.cards import ISSUE_MAX, UI_ID, _read

DAY = 24 * 3600
AUDIT_NET_BYTES = 1 << 20
ACTIONS = ("queue_step", "draft_approve", "job_approve", "draft_redraft")


from router.chat_apply import READS_PER_DAY  # noqa: E402


class Steps:
    """The two actions for one Actions (router.chat_actions): `a` gives the cards, the jobs and queues directories, the clock, the spawner, the config and the audit."""

    def __init__(self, a, refusal):
        self.a, self.Refusal = a, refusal

    def _no(self, status, gate, why):
        return self.Refusal(status, gate, why)

    # ---- reading the queue and its next item ------------------------------------------------------------------------

    def facts(self, params, redraft=False):
        """The queue the chat approved, its next item and what waits at it, or a Refusal. kind: "start" (no job yet: `queue_step`) or "approve" (the draft waits: `draft_approve`);
        redraft=True (SPEC_CHAT_REDRAFT): the only kind it returns is "redraft", for the item the STOPPED queue stopped at when that item's job failed (the rest refuses as before)."""
        if set(params) - ({"queue", "note"} if redraft else {"queue"}):
            raise self._no(400, "form", "this step takes the queue and nothing else" if not redraft else "a redraft takes the queue and the note and nothing else")
        qid = params.get("queue")
        c = self.a.cards
        if not isinstance(qid, str) or not rq.QUEUE_ID.fullmatch(qid):
            raise self._no(404, "path", "no such queue")
        qfd = c._queues_fd()
        if qfd is None:
            raise self._no(404, "path", "no such queue")
        try:
            got = c._queue_json(qfd, qid)
            if got is None:
                raise self._no(404, "path", "no such queue, or it cannot be read")
            q, dfd = got
            try:
                texts = {}
                for item in q["items"]:
                    try:
                        raw = _read(dfd, f"issue-{item['n']}.md", ISSUE_MAX)
                    except OSError:
                        raise self._no(409, "queue", "an issue file of the queue cannot be read") from None
                    if hashlib.sha256(raw).hexdigest() != item["issue_sha256"]:
                        raise self._no(409, "queue", "an issue file of the queue changed since the list was approved")
                    texts[item["n"]] = raw.decode("utf-8", "replace")
            finally:
                os.close(dfd)
        finally:
            os.close(qfd)
        if not c._same_jobs_dir(q):
            raise self._no(409, "queue", "the queue belongs to another jobs directory")
        if q.get("closed"):
            raise self._no(409, "queue", "the queue is closed")
        ap = q.get("approved")
        if not isinstance(ap, dict):
            raise self._no(409, "queue", "the queue is not approved")
        if ap.get("via") != "ui":
            raise self._no(409, "queue", "the queue was not approved from the chat: its steps stay in the terminal (so its money is in the daily cap)")
        try:
            if ap.get("sha") != rq.list_sha(q):
                raise self._no(409, "queue", "the list changed since it was approved")
            at = self.a_parse(ap["at"])
        except (KeyError, TypeError, ValueError):
            raise self._no(409, "queue", "the queue's approval cannot be read") from None
        if not 0 < float(q["job_cap_usd"]) <= ri.CODE_MAX_USD:
            raise self._no(409, "queue", "the queue's job cap is more than the code cap allows")
        state, _nxt, _facts = c._derive(q)
        if redraft:
            return self._redraft_item(q, texts, at, state, _facts)
        if state != "WAITING":
            raise self._no(409, "state", f"the queue is {state}: nothing here can be started or approved")
        for item in q["items"]:                                     # the first item that is not applied is the one `derive` stopped at
            job, status = c._item_job(item.get("job")) if item.get("job") else (None, "missing")
            if status == "ok" and job.get("state") == "APPLIED":
                continue
            if status == "missing" or (status == "ok" and not job.get("stages") and job.get("state") in ("NEW", "ABANDONED")):
                return {"q": q, "item": item, "kind": "start", "job": None, "text": texts[item["n"]], "at": at}
            if status == "ok" and job.get("state") == "AWAITING_APPROVAL":
                return {"q": q, "item": item, "kind": "approve", "job": item["job"], "text": texts[item["n"]], "at": at}
            raise self._no(409, "state", f"item {item['n']} is not waiting for a start or a draft approval")
        raise self._no(409, "state", "every item is done")

    def _redraft_item(self, q, texts, at, state, derived):
        """The item a STOPPED queue stopped at, for a redraft: every earlier item has a recorded commit (`applied`, not only the state APPLIED: an APPLIED job without a commit also stops
        the queue), this one has a bound job (the queue's issue, commit and repository) in AGENT_FAILED or DRAFT_FAILED. Anything else refuses."""
        c = self.a.cards
        if state != "STOPPED":
            raise self._no(409, "state", f"the queue is {state}: only a stopped queue has an item to redraft")
        for idx, item in enumerate(q["items"]):
            info = derived[idx]
            if info is not None and info.get("applied"):
                continue
            job, status = c._item_job(item.get("job")) if item.get("job") else (None, "missing")
            if status != "ok" or not info or not info.get("bound") or job.get("state") not in ("AGENT_FAILED", "DRAFT_FAILED"):
                raise self._no(409, "state", f"item {item['n']} is not an item whose job failed: there is nothing to redraft from here")
            return {"q": q, "item": item, "kind": "redraft", "job": item["job"], "text": texts[item["n"]], "at": at}
        raise self._no(409, "state", "every item is done")

    def a_parse(self, s):
        from router.chat_actions import parse_time
        return parse_time(s)

    def _busy(self, f):
        sp, qid = self.a.spawner, f["q"]["id"]
        if sp.busy(qid) or (f["job"] and sp.busy(f["job"])):
            raise self._no(409, "busy", "a step of this queue is still running")
        item = f["item"]
        if f["kind"] == "start" and item.get("job"):
            if sp.busy(item["job"]):
                raise self._no(409, "busy", "a step of this queue is still running")

    # ---- the cards ------------------------------------------------------------------------------------------------------

    def build_step(self, params):
        from router.chat_actions import scrub
        f = self.facts(params)
        if f["kind"] != "start":
            raise self._no(409, "state", f"item {f['item']['n']} has a draft waiting: approve it, there is nothing to start")
        self._busy(f)
        a = self.a
        a._need_key(False)
        q, item = f["q"], f["item"]
        cfg = a.cfg
        try:
            from codetask.drafter import drafter_settings
            cap = round(min(float((cfg.get("router") or {}).get("draft_max_usd", 0.75)), float(q["job_cap_usd"])), 6)
            need = drafter_settings(rj.stage_config(cfg, 1e9))["attempt_usd"]
        except (KeyError, TypeError, ValueError):
            raise self._no(409, "config", "the drafter's budget cannot be read from the config") from None
        if cap < need:
            raise self._no(409, "money", f"the job cap leaves ${cap:.4f} for the drafter, one attempt needs ${need:.2f}")
        in_window = f["at"] >= a.clock() - DAY
        retry = bool(item.get("retries")) and bool(item.get("retry_note"))
        flags = ["this item is a retry: the patch readers' findings go to its drafter as data"] if retry else []
        if not in_window:
            flags.append("the queue was approved more than 24 hours ago: this step counts one whole job cap in the daily cap")
        card = {"action": "queue_step", "title": "Start the issue (a drafter run)", "queue": q["id"], "item": item["n"], "job": None, "repo": scrub(str(q["name"])),
                "commit": str(q["base_commit"])[:12], "item_text": scrub(f["text"]), "flags": flags, "job_cap_usd": float(q["job_cap_usd"]),
                "queue_usd": float(q["max_usd"]), "list_sha": rq.list_sha(q), "approved_sha": q["approved"]["sha"], "outside_window": not in_window,
                "retry": retry, "drafter_cap_usd": cap,
                "money": "a drafter writes the tests and the contract; nothing is applied. You still approve the draft yourself. HEAD is checked by the command, not by this card"}
        return card, {"queue": q["id"], "item": item["n"]}

    def build_approve(self, params):
        from router.chat_actions import scrub
        f = self.facts(params)
        if f["kind"] != "approve":
            raise self._no(409, "state", f"item {f['item']['n']} has no draft waiting for approval")
        self._busy(f)
        a = self.a
        a._need_key(False)
        q, item = f["q"], f["item"]
        job_id = f["job"]
        if not UI_ID.fullmatch(job_id):
            raise self._no(409, "state", "the item's job is not one this button can read")
        df = self.draft_facts(job_id)
        st, path, seen, profile, want, cap, need, flags, valid, writable, extra = (df[k] for k in ("st", "path", "seen", "profile", "want", "cap", "need", "flags", "valid", "writable", "extra"))
        card = {"action": "draft_approve", "title": "Approve the draft (the agent starts)", "queue": q["id"], "item": item["n"], "job": job_id, "repo": scrub(str(q["name"])),
                "item_text": scrub(f["text"]), "draft_sha": seen, "draft_run": st["run_id"], "writable": writable, "validations": valid, "profile": profile,
                "agent_cap_usd": cap, "attempt_usd": float(need), "flags": flags, "list_sha": rq.list_sha(q), "approved_sha": q["approved"]["sha"],
                "retry": bool(item.get("retries")) and bool(item.get("retry_note")), "agent_max_usd_config": want,
                "money": "the agent runs inside the job cap the queue already holds; no new money. Tests and the contract are the drafter's (a model's), shown as it wrote them. "
                         "The command re-checks the draft in the sandbox (`dr.check`) and the repository's HEAD; this card does not",
                **extra}
        card["readers"] = readers = self.readers_plan(job_id)                          # F59 (SPEC_AUTO_PATCH_READERS for queue items): the readers follow the agent by themselves
        return card, {"queue": q["id"], "job": job_id, "sha": seen, "item": item["n"], "readers_cap": readers["cap_usd"] if readers["auto"] else None}

    def draft_facts(self, job_id):
        """What both draft approvals read about a job waiting in AWAITING_APPROVAL and refuse on (SPEC_CHAT_JOB_APPROVE rev 1 item 8: moved out of `build_approve`, same order and
        same refusals): the last draft through descriptors-safe paths, whether it was approved, the conflict, the environment, the agent's money, what the card shows."""
        from router.chat_actions import scrub
        a = self.a
        root = os.path.realpath(a.jobs_dir)
        if os.path.realpath(os.path.join(root, job_id)) != os.path.join(root, job_id):
            raise self._no(409, "state", "the job directory is reached through a link")
        try:
            job = rj.open_job(job_id, a.jobs_dir)
        except rj.Refused as e:
            raise self._no(409, "state", str(e)[:200]) from None
        if job.data.get("state") != rj.AWAITING_APPROVAL:                # stricter than the CLI, which also takes DRAFT_FAILED
            raise self._no(409, "state", f"job {job_id} is {job.data.get('state')}, not AWAITING_APPROVAL")
        cfg = a.cfg
        try:
            st, path = rj._last_draft(job)
            if os.path.realpath(path) != os.path.join(root, job_id, "runs", st["run_id"], "draft.json"):
                raise self._no(409, "folder", "the draft is reached through a link")
            raw = _read_file(path)
            draft = json.loads(raw)
            seen = rj.draft_sha_of(draft)
            if (job.data.get("approval") or {}).get("draft_sha256") == seen:
                raise self._no(409, "state", "this draft was already approved and its agent has run")
            refusal = rj._conflict_refusal(job, draft, "approved")
            if refusal:
                raise self._no(409, "gate", str(refusal)[:300])
            why = rj.environment_changed(job, cfg)
            if why:
                raise self._no(409, "environment", why[:300])
            from codetask import run as ctrun
            c = draft["contract"]
            profile = c.get("budget_profile")
            by_profile = (cfg.get("router") or {}).get("agent_max_usd") or {}
            want = float(by_profile.get(profile, by_profile.get("default", 0.5)))
            cap = round(min(want, rj.left_usd(job)), 6)
            acfg = rj.stage_config(ctrun.apply_profile(cfg, profile) if profile else cfg, cap)
            need = ctrun.settings(acfg)["attempt_usd"]
            if cap < need:
                raise self._no(409, "money", f"${cap:.4f} of the job cap is left for the agent, one attempt needs ${need:.2f}: approving would block the job")
            advisories = [scrub(x)[:400] for x in (*rj.changed_lines(job, draft), *rj.leak_lines(job, draft))]
            valid = [{"id": scrub(str(v.get("id"))), "must_pass": [scrub(str(t)) for t in (v.get("must_pass") or [])][:50]} for v in c["validation"]][:20]
            writable = [scrub(str(w)) for w in c["scope"]["writable"]][:50]
        except self.Refusal:
            raise
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError, rj.Refused) as e:
            raise self._no(409, "folder", f"the draft cannot be read for this card ({type(e).__name__})") from None
        flags = list(advisories)
        if job.data.get("human_steered"):                                        # SPEC_CHAT_REDRAFT: a note of a human steered this draft; it may widen what the issue asked
            flags.append("this draft was written after a note of yours (a redraft): check that it still does what the issue asked and no more")
        if profile in (None, "default"):
            flags.append("budget profile: default")
        extra = self._summary(draft, path, seen)
        return {"st": st, "path": path, "seen": seen, "profile": profile, "want": want, "cap": cap, "need": need, "flags": flags, "valid": valid, "writable": writable, "extra": extra, "draft": draft}

    # ---- job_approve (SPEC_CHAT_JOB_APPROVE rev 1): the draft approval of a standalone code job ---------------------------------------------------------

    SHA12 = re.compile(r"[0-9a-f]{12}")

    def _booked(self, job_id):
        """Whether this code job's start is still inside the daily cap's booking: an issue job whose `handoff` names it, made via the UI, less than 24 hours ago (the test the cap's scan
        uses, over the same names). Anything that cannot be read is "not booked": the card then counts the agent's cap itself."""
        a = self.a
        now = a.clock()
        try:
            names = sorted((n for n in os.listdir(a.jobs_dir) if UI_ID.fullmatch(n)), reverse=True)
        except OSError:
            return False
        for n in names:
            try:
                named = calendar.timegm(time.strptime(n[1:16], "%Y%m%d_%H%M%S"))
            except ValueError:
                continue
            if named < now - 2 * DAY:
                break                                              # newest first: the rest are older than the scan looks
            got = a._read_data(n, ledgers=False)
            if got is None or got[0].get("kind") != "issue":
                continue
            h = got[0].get("handoff")
            try:
                if isinstance(h, dict) and h.get("job") == job_id and h.get("via") == "ui" and self.a_parse(h["at"]) >= now - DAY:
                    return True
            except (KeyError, TypeError, ValueError):
                continue
        return False

    def build_job_approve(self, params):
        from router.chat_actions import scrub
        if set(params) != {"job", "sha"}:
            raise self._no(400, "form", "this approval takes the job and the draft sha and nothing else")
        job_id, sha = params["job"], params["sha"]
        if not UI_ID.fullmatch(job_id or ""):
            raise self._no(404, "path", "no such job")
        if not self.SHA12.fullmatch(sha or ""):
            raise self._no(400, "form", "the draft sha must be 12 hex characters")
        a = self.a
        got = a._read_data(job_id, ledgers=False)
        if got is None:
            raise self._no(404, "path", "no such job")
        data = got[0]
        if data.get("kind") != "code":
            raise self._no(409, "kind", "only a code job's draft is approved here")
        res = er.chain(SimpleNamespace(id=job_id, data=data), a.jobs_dir, a.cards.queues_dir)
        if res.get("standalone") is not True:
            raise self._no(409, "queue", "this job is an item of a queue, or its queue cannot be read: approve it from the queue card, or from the terminal")
        if a.spawner.busy(job_id):
            raise self._no(409, "busy", "a run of this service is still working on this job")
        a._need_key(False)
        df = self.draft_facts(job_id)
        live = a._sha(job_id, data)
        if sha != live or df["seen"][:12] != live:
            raise self._no(409, "draft", "the draft changed since you read it: open the job again")
        outside = not self._booked(job_id)
        inputs = data.get("inputs") if isinstance(data.get("inputs"), dict) else {}
        text = inputs.get("issue") if isinstance(inputs.get("issue"), str) else ""
        card = {"action": "job_approve", "title": "Approve the draft (the agent starts)", "job": job_id, "sha12": live, "repo": scrub(str(inputs.get("repo_name") or "")),
                "item_text": scrub(text)[:ISSUE_MAX], "draft_sha": df["seen"], "draft_run": df["st"]["run_id"], "writable": df["writable"], "validations": df["valid"],
                "profile": df["profile"], "agent_cap_usd": df["cap"], "attempt_usd": float(df["need"]), "flags": df["flags"], "agent_max_usd_config": df["want"],
                "outside_window": outside,
                "money": ("the agent runs inside the job's own cap, which its start already booked in the daily cap" if not outside else
                          "the agent's cap is counted in the daily cap now: this job's start is not inside the 24 hours the cap books") +
                         ". Tests and the contract are the drafter's (a model's), shown as it wrote them. The command re-checks the draft in the sandbox (`dr.check`) and the repository's HEAD; this card does not. "
                         "Nothing is applied, pushed, merged or deployed",
                **df["extra"]}
        card["change_view"] = self.change_view(df["draft"], df["extra"])         # SPEC_FOREMAN_STEPS D3: the draft in three plain blocks, for this card only (the queue card is unchanged)
        card["readers"] = readers = self.readers_plan(job_id)                      # SPEC_AUTO_PATCH_READERS 3.3: what runs by itself after the agent, and its money
        return card, {"job": job_id, "sha": df["seen"], "readers_cap": readers["cap_usd"] if readers["auto"] else None}

    def readers_plan(self, job_id):
        """SPEC_AUTO_PATCH_READERS 3.3: whether the two patch readers will follow the agent by themselves, with the TOTAL cap the manual card would pass (`read_cap()`) and the money they can
        still spend (`remaining_usd` = cap minus what the job's readings ledger billed). `auto` is false, with a fixed reason, when there is no reader key or it is not the approve's own key
        (the child has one `--key-file`), when the ledger cannot be read or the cap is spent, or when the job's readings of the last 24 hours reached the limit (an automatic run counts one)."""
        ar = self.a.apply_reply
        out = {"auto": False, "cap_usd": None, "remaining_usd": 0.0, "reason": None}
        try:
            cap = ar.read_cap()
            rk, ck = ar.reader_key(), self.a.key_file(False)
            if not rk:
                out["reason"] = "the readers have no key"
            elif str(rk) != str(ck):
                out["reason"] = "the readers have their own key, so they cannot run inside the approval"
            elif ar.reads_today(job_id, self.a.clock()) >= READS_PER_DAY:
                out["reason"] = "the readers were already run twice for this job in the last 24 hours"
            else:
                billed, complete = ar._billed(job_id)
                if not complete:
                    out["reason"] = "the readings' ledger is not complete"
                elif cap - billed <= 1e-9:
                    out["reason"] = "the cap of this job's patch readings is spent"
                else:
                    out.update(auto=True, cap_usd=cap, remaining_usd=round(cap - billed, 6))
        except Exception:                                        # a card that cannot say it will run them says they will not
            out.update(auto=False, cap_usd=None, remaining_usd=0.0, reason="the readers' cap cannot be computed")
        out["note"] = ("after the agent finishes with a valid review package the two patch readers run by themselves (they only read; applying stays yours)" if out["auto"]
                       else "the patch readers do not run by themselves: " + (out["reason"] or "") + "; run them from the install card")
        return out

    CHANGE_FILES_MAX, FOR_HUMAN_CHARS = 50, 600

    def change_view(self, draft, extra):
        """SPEC_FOREMAN_STEPS D3: what the draft says it will change and will not change, so the person can compare it with what they asked for. Everything comes from the draft file
        (`scope.writable`, `scope.protected`, `new_tests`, `changed_tests`, `for_human`), scrubbed and cut; the two blocks are the drafter's DECLARATION (a model's), never a proof, and
        `existing_tests_unchanged` is true only when the draft changes no existing test (its own `changed_tests` is empty). Never raises: a field that cannot be read is left out."""
        from router.chat_actions import scrub
        out = {"will_change": {"files": [], "new_tests_n": 0, "changed_tests_n": extra.get("changed_tests_n", 0)}, "will_not_change": {"protected": [], "existing_tests_unchanged": False},
               "for_human": None}
        try:
            sc = draft["contract"]["scope"]
            out["will_change"]["files"] = [scrub(str(x))[:200] for x in (sc.get("writable") or [])][:self.CHANGE_FILES_MAX]
            out["will_not_change"]["protected"] = [scrub(str(x))[:200] for x in (sc.get("protected") or [])][:self.CHANGE_FILES_MAX]
        except (KeyError, TypeError, AttributeError):
            pass
        try:
            nt = draft.get("new_tests")
            out["will_change"]["new_tests_n"] = len(nt) if isinstance(nt, list) else 0
            out["will_not_change"]["existing_tests_unchanged"] = not (draft.get("changed_tests") or [])
            fh = draft.get("for_human")
            out["for_human"] = scrub(fh)[:self.FOR_HUMAN_CHARS] if isinstance(fh, str) else None
        except (TypeError, AttributeError):
            pass
        return out

    def execute_job(self, card, rp):
        import sys
        from router.control import ARGUS
        a = self.a
        key = a.key_file(False)
        base = [sys.executable, str(ARGUS), "--jobs-dir", str(a.jobs_dir), "--queues-dir", str(a.cards.queues_dir)]
        tail = ["approve", rp["job"], "--sha", rp["sha"], "--via", "ui", "--key-file", str(key), "--yes"]
        if rp.get("readers_cap"):                              # SPEC_AUTO_PATCH_READERS: only the cap the card showed, never a client's
            tail += ["--then-read-cap-usd", repr(float(rp["readers_cap"]))]
        a.spawner.spawn(rp["job"], a.with_config(base + tail), None, action="job_approve", readers_auto=bool(rp.get("readers_cap")))
        return {"job": rp["job"], "started": True}

    SUMMARY_MAX = 1_000_000

    def _summary(self, draft, path, seen):
        """What the card adds (SPEC_CHAT_UI1 F17): the paths of the existing tests the draft changes (from the draft itself) and,
        from check_report.json of the same run, the plan, risks, warnings and the writer's unverifiable notes. All model text. Never
        raises: a report that is missing, linked, large, mismatched or hostile gives `summary_note` and the button stays."""
        from router.chat_actions import scrub
        out = {"changed_tests": [], "changed_tests_n": 0}
        try:
            ct = [x.get("path") for x in (draft.get("changed_tests") or []) if isinstance(x, dict) and isinstance(x.get("path"), str)]
            out["changed_tests"], out["changed_tests_n"] = [scrub(x)[:200] for x in ct[:40]], len(ct)
        except (AttributeError, TypeError):
            pass
        try:
            raw = _read_file(os.path.join(os.path.dirname(path), "check_report.json"))
            if len(raw) > self.SUMMARY_MAX:
                raise ValueError("large")
            rep = json.loads(raw)
            if not isinstance(rep, dict) or rep.get("draft_sha256") != seen:
                raise ValueError("report is not this draft's")
            from router import stage_data as sd
            s = sd.draft_summary(draft, rep, {})
            if sd._has_key(s):
                raise ValueError("key-like text")
            cut = lambda xs, n=500: [scrub(str(x))[:n] for x in (xs or [])][:50]
            out["plan"] = {k: cut(s["plan"].get(k), 300) for k in ("files", "steps", "risks")}
            out["warnings"], out["unverifiable"] = cut(s.get("warnings")), cut(s.get("unverifiable"))
            if not (rep.get("baseline") or {}):
                out["baseline_note"] = "no baseline recorded"
        except Exception:                                    # a hostile report must not take the card (and its button) away
            out["summary_note"] = "summary unavailable"
        return out

    # ---- the draft's detail page (SPEC_CHAT_UI3D) ---------------------------------------------------------------------------------

    TEST_FILES_MAX, TEXT_MAX, DIFF_CHARS, DIFF_LINES_IN = 5, 256 * 1024, 60_000, 5000
    PATH_OK = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.\-/]{0,198}")

    def draft_detail(self, job_id):
        """The detail of a job's last draft for the Draft page, or None when there is no readable draft. Read only; never raises. The draft is found as the card finds it
        (the last DRAFTED stage, its run id of the one shape a run has, its run directory not reached through a link); the existing tests it changes are shown as a diff of
        the intake's version (the run's frozen `source/`, read one name at a time without following a link) against the draft's new text, with the removed and modified notes
        the writer gave. Everything the writer wrote is model text, scrubbed and cut; a file that cannot be read is `unavailable` for that test only; a text that is too long
        gets no diff (difflib is quadratic in lines); a text that looks like a key is withheld by the scrubber."""
        from acceptance import changed as ch
        from router.chat_actions import scrub
        a = self.a
        try:
            if not UI_ID.fullmatch(job_id or ""):
                return None
            root = os.path.realpath(a.jobs_dir)
            if os.path.realpath(os.path.join(root, job_id)) != os.path.join(root, job_id):
                return None
            job = rj.open_job(job_id, a.jobs_dir)
            st, path = rj._last_draft(job)
            run_id = st["run_id"]
            if not (isinstance(run_id, str) and re.fullmatch(re.escape(job_id) + r"-[A-Za-z0-9_]{1,40}", run_id)):          # an absolute or odd run id is no run of this job
                return None
            run_dir = os.path.join(root, job_id, "runs", run_id)
            if os.path.realpath(path) != os.path.join(run_dir, "draft.json"):
                return None
            draft = json.loads(_read_file(path))
            seen = rj.draft_sha_of(draft)
            c = draft["contract"]
            out = {"job": job_id, "draft_sha": seen, "draft_sha12": seen[:12], "state": scrub(str(job.data.get("state")))[:40],
                   "writable": [scrub(str(w))[:200] for w in list(c["scope"]["writable"])[:50]],
                   "must_pass": [scrub(str(t))[:300] for t in [t for v in list(c["validation"])[:50] if isinstance(v, dict) for t in list(v.get("must_pass") or [])[:50]][:50]],
                   "tests": [], "tests_n": 0, "tests_ok": True}
        except Exception:
            return None
        out.update({k: v for k, v in self._summary(draft, path, seen).items() if k not in ("changed_tests", "changed_tests_n")})
        report = None
        try:
            rep = json.loads(_read_file(os.path.join(os.path.dirname(path), "check_report.json")))
            report = rep if isinstance(rep, dict) and rep.get("draft_sha256") == seen else None
        except Exception:
            report = None
        raw_list = draft.get("changed_tests")
        if raw_list is not None and not isinstance(raw_list, list):
            out["tests_ok"] = False                                    # the page must not say "only new tests" about a field it cannot read
            raw_list = []
        entries = [x for x in (raw_list or []) if isinstance(x, dict)]
        out["tests_n"] = len(entries)
        for x in entries[:self.TEST_FILES_MAX]:
            item = {"path": None, "diff": None, "diff_cut": False, "note": None, "before": "no_record", "removed": [], "modified": []}
            out["tests"].append(item)
            try:
                p = x.get("path")
                if not (isinstance(p, str) and self.PATH_OK.fullmatch(p) and ".." not in p.split("/")):
                    item["note"] = "the path is not shown"
                    continue
                item["path"] = scrub(p)[:200]
                for k in ("removed", "modified"):
                    notes = x.get(k) if isinstance(x.get(k), list) else []
                    item[k] = [{"node": scrub(str(n.get("node")))[:200], "reason": scrub(str(n.get("reason")))[:500]} for n in notes[:50] if isinstance(n, dict)]
                new = x.get("content")
                if not isinstance(new, str) or len(new.encode("utf-8", "replace")) > self.TEXT_MAX:
                    item["note"] = "the new text is too large to show"
                    continue
                raw = _read_below(os.path.join(run_dir, "source"), p.split("/"), self.TEXT_MAX)
                old = raw.decode("utf-8", "replace")
                want = (((report or {}).get("changed") or {}).get(p) or {}).get("before")
                if isinstance(want, str):
                    item["before"] = "matches" if hashlib.sha256(raw).hexdigest() == want else "differs"
                if old.count("\n") > self.DIFF_LINES_IN or new.count("\n") > self.DIFF_LINES_IN:
                    item["note"] = "the text is too long to diff here"
                    continue
                text = scrub(ch.unified(p, old, new))
                if len(text) > self.DIFF_CHARS:
                    text, item["diff_cut"] = text[:self.DIFF_CHARS].rsplit("\n", 1)[0], True
                item["diff"] = text
            except Exception:
                item["diff"], item["note"] = None, "unavailable"
        return out

    # ---- draft_redraft (SPEC_CHAT_REDRAFT) ----------------------------------------------------------------------------------

    def redraft_facts(self, f):
        """Every gate of a redraft except the note (the queue card's state() and build_redraft both call it, so the page never offers what prepare refuses): the job through a safe path,
        the shared rules of router.job (ui_redraft_refusal: the state, the stage it is bound to, the chat's two redrafts, a stop that says the draft is not the problem), the environment,
        the sandbox, the job cap against the queue's, and the money for a new draft AND an agent attempt after it. Returns the facts the card shows."""
        from codetask import run as ctrun
        from codetask.drafter import drafter_settings
        from router.chat_actions import scrub
        a, q, job_id = self.a, f["q"], f["job"]
        if not isinstance(job_id, str) or not UI_ID.fullmatch(job_id):
            raise self._no(409, "state", "the item's job is not one this button can read")
        root = os.path.realpath(a.jobs_dir)
        if os.path.realpath(os.path.join(root, job_id)) != os.path.join(root, job_id):
            raise self._no(409, "state", "the job directory is reached through a link")
        self._busy(f)
        try:
            job = rj.open_job(job_id, a.jobs_dir)
        except rj.Refused as e:
            raise self._no(409, "state", str(e)[:200]) from None
        why = rj.ui_redraft_refusal(job)
        if why:
            raise self._no(409, "gate", why[:300])
        anchor = rj.ui_redraft_anchor(job)
        cfg = a.cfg
        try:
            why = rj.environment_changed(job, cfg)
            if why:
                raise self._no(409, "environment", why[:300])
            if job.data["state"] == rj.AGENT_FAILED and rj._last_conflict(job)[0] == "sandbox_unavailable":
                raise self._no(409, "gate", "the agent's run ended BLOCKED/sandbox_unavailable: wait until the sandbox is back (a new draft would fail the same way)")
            if float(job.data["max_usd"]) > float(q["job_cap_usd"]) + 1e-9:
                raise self._no(409, "money", "the job's cap is more than the queue's job cap")
            left = rj.left_usd(job)
            cap = round(min(float((cfg.get("router") or {}).get("draft_max_usd", 0.75)), left), 6)
            need = float(drafter_settings(rj.stage_config(cfg, 1e9))["attempt_usd"])
            if cap < need:
                raise self._no(409, "money", f"${left:.4f} of the job cap is left: one drafter attempt needs ${need:.2f}, a redraft would end BLOCKED")
            profile = None
            try:
                st, path = rj._last_draft(job)
                if os.path.realpath(path) != os.path.join(root, job_id, "runs", st["run_id"], "draft.json"):
                    raise self._no(409, "folder", "the draft is reached through a link")
                profile = json.loads(_read_file(path))["contract"].get("budget_profile")
            except rj.Refused:
                pass                                              # no accepted draft yet (a drafter that failed first): the default profile
            agent_need = float(ctrun.settings(rj.stage_config(ctrun.apply_profile(cfg, profile) if profile else cfg, max(left, 0.0)))["attempt_usd"])
            seen = max([float(x.get("usd") or 0.0) for x in job.data["stages"].values() if x.get("kind") == "draft"] or [0.0])     # what a drafter stage of this job really cost: its cap ($0.70 an attempt) is the worst case, the command only warns about that
            if left - seen < agent_need:
                raise self._no(409, "money", f"${left:.4f} of the job cap is left: even at what the last draft cost (${seen:.4f}) one agent attempt (${agent_need:.2f}) would not fit after it; the chat's redraft would strand the job")
            failure = scrub(rj._agent_result(job))[:300] if job.data["state"] == rj.AGENT_FAILED else scrub(str((rj._why(job) or {}).get("reason") or ""))[:300]
            done = len([e for e in job.data.get("log") or [] if e.get("what") == "redraft" and e.get("via") == "ui"])
            warn = rj._agent_room_warning(job, cfg)
            limit = rj.redraft_note_limit(job)
        except self.Refusal:
            raise
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError, rj.Refused) as e:
            raise self._no(409, "folder", f"the job cannot be read for this card ({type(e).__name__})") from None
        return {"job": job, "anchor": anchor, "left": left, "cap": cap, "need": need, "agent_need": agent_need, "failure": failure, "done": done, "limit": limit, "warn": warn}

    def _redraft_card(self, f):
        from router.chat_actions import scrub
        r = self.redraft_facts(f)
        q, item, a = f["q"], f["item"], self.a
        in_window = f["at"] >= a.clock() - DAY
        flags = []
        if r["warn"]:
            flags.append(scrub(r["warn"])[:300])
        if r["job"].data.get("human_steered"):
            flags.append("this job was already steered by a note")
        if not in_window:
            flags.append("the queue was approved more than 24 hours ago: this step counts what is left of the job cap in the daily cap")
        return {"action": "draft_redraft", "title": "Redraft the issue with your note (a drafter run)", "queue": q["id"], "item": item["n"], "job": f["job"], "repo": scrub(str(q["name"])),
                "item_text": scrub(f["text"]), "job_state": r["job"].data["state"], "failure": r["failure"], "after": r["anchor"], "drafter_cap_usd": r["cap"], "drafter_attempt_usd": r["need"],
                "agent_attempt_usd": r["agent_need"], "left_usd": round(r["left"], 6), "redrafts_done": r["done"], "redrafts_max": rj.UI_REDRAFTS_MAX, "note_max": r["limit"], "flags": flags,
                "list_sha": rq.list_sha(q), "approved_sha": q["approved"]["sha"], "outside_window": not in_window,
                "money": "a drafter writes the tests and the contract again, told your note as yours; it comes out of the job cap the queue already holds. Nothing is approved or applied: you approve the new draft yourself"}

    def build_redraft(self, params):
        from codetask import issue_writer as iw
        from router.chat_actions import EXTRA_INVISIBLE, hidden, normalize
        from router import stage_data as sd
        f = self.facts(params, redraft=True)
        a = self.a
        a._need_key(False)
        card = self._redraft_card(f)
        note = normalize(params.get("note") or "")
        if not note:
            raise self._no(400, "form", "a redraft needs a note of your own: what the draft got wrong")
        why = iw.text_problem(note, "the note", card["note_max"])
        if why:
            raise self._no(400, "form", why)
        if EXTRA_INVISIBLE.search(note) or any(hidden(c) for c in note):
            raise self._no(400, "form", "the note has an invisible character")
        try:
            sd.clean_text(note.encode("utf-8"))
        except sd.Excluded:
            raise self._no(400, "form", "the note looks like a key or a secret: it was not sent") from None
        shown = rj.clean(note).strip()                  # exactly what the drafter is told (the command cleans it the same way)
        if not shown or len(shown) > card["note_max"]:
            raise self._no(400, "form", f"the note has {len(shown)} characters after cleaning, the most is {card['note_max']}")
        return {**card, "human_note": shown}, {"queue": f["q"]["id"], "job": f["job"], "after": card["after"], "item": f["item"]["n"], "note": shown}

    # ---- the state of the button, for the queue card ----------------------------------------------------------------------

    def state(self, qid, with_job=False):
        """{action, item, why}: the button the queue card offers now, from the same builders the actions use (and the daily cap), so the page never offers what prepare refuses.
        Never raises. A queue the chat did not approve, a closed or pending one: no button and no sentence (the card already says its state)."""
        try:
            f = self.facts({"queue": qid})
            build, name = (self.build_step, "queue_step") if f["kind"] == "start" else (self.build_approve, "draft_approve")
            card, _ = build({"queue": qid})
            self.a.check_cap(card)
            return {"action": name, "item": card["item"], "why": None, **({"job": card.get("job")} if with_job else {})}
        except self.Refusal as e:
            if e.gate == "state":                               # a STOPPED queue whose item's job failed: the redraft button (SPEC_CHAT_REDRAFT)
                try:
                    f = self.facts({"queue": qid}, redraft=True)
                    card = self._redraft_card(f)
                    self.a.check_cap(card)
                    return {"action": "draft_redraft", "item": card["item"], "why": None, **({"job": card.get("job")} if with_job else {})}
                except self.Refusal as e2:
                    return {"action": None, "item": None, "why": None if e2.gate in ("queue", "path", "form") else (e.why if e2.gate == "state" else e2.why)}
                except Exception:
                    return {"action": None, "item": None, "why": None}
            return {"action": None, "item": None, "why": None if e.gate in ("queue", "path", "form") else e.why}
        except Exception:                                       # a file that does not have the shape: nothing is offered, the card is still shown
            return {"action": None, "item": None, "why": None}

    # ---- run ------------------------------------------------------------------------------------------------------------

    def execute(self, action, card, rp):
        import sys
        from router.control import ARGUS
        a = self.a
        key = a.key_file(False)
        base = [sys.executable, str(ARGUS), "--jobs-dir", str(a.jobs_dir), "--queues-dir", str(a.cards.queues_dir)]
        if action == "draft_redraft":                            # the note goes by a 0600 file (the spawner removes it when the run ends): no argv text, nothing a leading dash can break
            note_file = a.spawner.message_file(rp["note"])
            tail = ["redraft", rp["job"], "--note-file", str(note_file), "--via", "ui", "--after", rp["after"], "--key-file", str(key), "--yes"]
            a.spawner.spawn(rp["queue"], a.with_config(base + tail), note_file, action=action)
            return {"queue": rp["queue"], "job": rp["job"], "started": True}
        if action == "queue_step":
            tail = ["queue", "step", rp["queue"], "--item", str(rp["item"]), "--via", "ui", "--key-file", str(key), "--yes"]
        else:
            tail = ["approve", rp["job"], "--sha", rp["sha"], "--via", "ui", "--key-file", str(key), "--yes"]
            if rp.get("readers_cap"):                          # only the cap the card showed, never a client's
                tail += ["--then-read-cap-usd", repr(float(rp["readers_cap"]))]
        a.spawner.spawn(rp["queue"], a.with_config(base + tail), None, action=action, readers_auto=bool(rp.get("readers_cap")) and action == "draft_approve")
        return {"queue": rp["queue"], "job": rp.get("job"), "started": True}

    # ---- exposure (SPEC_CHAT_T4B 5, K4 = A): a step of a queue whose approval is outside the 24 hours counts one job cap -------------------------------------

    def exposure_of(self, card):
        if card["action"] == "queue_step" and card.get("outside_window"):
            return float(card["job_cap_usd"])
        if card["action"] == "draft_redraft":                   # inside the queue's 24 hours the job cap is already counted; outside, the redraft revives what is left of it, and the next draft_approve adds 0
            return float(card["left_usd"]) if card.get("outside_window") else 0.0
        if card["action"] == "draft_approve":                   # F59: the queue's approval holds the job cap; the readers' money is not in it
            r = card.get("readers") if isinstance(card.get("readers"), dict) else {}
            return float(r.get("remaining_usd") or 0.0) if r.get("auto") is True else 0.0
        if card["action"] == "job_approve":
            agent = float(card["agent_cap_usd"]) if card.get("outside_window") else 0.0
            r = card.get("readers") if isinstance(card.get("readers"), dict) else {}
            return agent + (float(r.get("remaining_usd") or 0.0) if r.get("auto") is True else 0.0)      # SPEC_AUTO_PATCH_READERS 3.4: the readers' money counts whatever the booking says
        return 0.0

    def audited(self, now):
        """The usd of the steps this chat confirmed in the last 24 hours (the net: nothing else records them), from its audit file: the `attempt` line, written before the run starts
        and whose failure stops it (chat.py _confirm), never the `ok` line after it."""
        from router.chat_actions import finite_usd, parse_time
        try:
            with open(self.a.audit_path, "rb") as f:
                f.seek(0, os.SEEK_END)
                f.seek(max(0, f.tell() - AUDIT_NET_BYTES))
                raw = f.read()
        except FileNotFoundError:
            return 0.0
        except OSError:
            raise self._no(503, "cap", "the daily exposure cannot be computed (the audit cannot be read)") from None
        total = 0.0
        for line in raw.decode("utf-8", "replace").splitlines():
            try:
                r = json.loads(line)
                if r.get("action") in ("queue_step", "job_approve", "draft_approve", "draft_redraft") and r.get("attempt") == "confirm" and parse_time(r["at"]) >= now - DAY:
                    try:
                        total += finite_usd(r.get("usd") or 0)
                    except ValueError:                             # a confirmed step whose money cannot be read must not be skipped: that undercounts (F25)
                        raise self._no(503, "cap", "the daily exposure cannot be computed (a confirmed queue_step or job_approve line of the audit has no valid amount)") from None
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
        return total


def _read_bytes(path, limit=4 * 1024 * 1024):
    """A regular file, never a link, a FIFO or a device, at most `limit` bytes, as bytes."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise OSError("not a regular file")
        data = f.read(limit + 1)
    if len(data) > limit:
        raise OSError("too large")
    return data


def _read_below(dirpath, parts, limit):
    """The bytes of the regular file `parts` under the directory `dirpath`, opened one name at a time from a directory descriptor with O_NOFOLLOW: a link at any
    level (the directory itself, a middle directory, the file) is an OSError, never followed, and there is no gap between a check and the open."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(dirpath, flags)
    try:
        for name in parts[:-1]:
            nxt = os.open(name, flags, dir_fd=fd)
            os.close(fd)
            fd = nxt
        ffd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    finally:
        os.close(fd)
    with os.fdopen(ffd, "rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise OSError("not a regular file")
        data = f.read(limit + 1)
    if len(data) > limit:
        raise OSError("too large")
    return data


def _read_file(path, limit=4 * 1024 * 1024):
    """The same, as text (utf-8)."""
    return _read_bytes(path, limit).decode("utf-8")
