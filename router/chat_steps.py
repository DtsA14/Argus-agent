"""SPEC_FOREMAN_STEPS (F47 phase D1, Rev 1): the steps of a topic, from the harness only.

A topic's steps are the issue jobs the chat confirmed from a proposal of one of its foreman sessions (the audit's `issue_new` confirm line with `source_job` in the topic's
sessions) and, through the issue's checked handoff (`issue._handed`), the code job each one started. Every step carries the job id, a kind, its state, its recorded stage cost, one
FIXED sentence from the tables below (never a model's words, never a refusal's own text), and `act`: the one card the page may ask for when the person opens the step. `act` comes
from a fixed per-state table; the card's own builder still decides (it refuses what it refuses), so a wrong `act` can only produce a refusal, never an action. This module adds no
action, runs no builder, and the foreman never sees these steps (`next_steps` and its jobs file are unchanged: a kind other than research or prd refuses a foreman turn).
"""
import json
import math
import os

from router import issue as ri
from router import job as rj
from router import k2
from router.cards import UI_ID
from router.chat_progress import Progress
from router.manager_route import STATE_SHAPE

TOPIC_STEPS_MAX = 12
AUDIT_NET_BYTES = 1 << 20
SHA12_LEN = 12

ISSUE_SENTENCE = {
    ri.WRITING: "The writer is working on the issue.",
    ri.AWAITING_HUMAN: "The issue waits for you: reply to the writer, or start the code job.",
    ri.WRITE_FAILED: "The writer failed. You can reply to try again.",
    ri.HANDED_OFF: "The code job was started from this issue.",
    rj.ABANDONED: "This issue was abandoned.",
    rj.BLOCKED: "This issue is blocked.",
}
CODE_SENTENCE = {
    rj.NEW: "The code job is starting.",
    rj.DRAFTING: "The drafter is writing the tests and the plan.",
    rj.DRAFT_FAILED: "The draft failed. It can be retried from the terminal.",
    rj.AWAITING_APPROVAL: "The draft waits for you: read it, then approve it or not.",
    rj.AGENT_RUNNING: "The agent is writing the code.",
    rj.AGENT_FAILED: "The agent failed. It can be retried from the terminal.",
    rj.REVIEW_READY: "The patch is ready: read it with the readers, then apply it.",
    rj.REVIEW_INVALID: "The review package is not valid. Nothing can be applied from it.",
    rj.APPLIED: "The patch was applied.",
    rj.REJECTED: "This job was rejected.",
    rj.ABANDONED: "This job was abandoned.",
    rj.BLOCKED: "This job is blocked.",
}
AGENT_WITH_READERS = "The agent is writing the code. The two patch readers follow by themselves."
READERS_READING = "The two patch readers are reading the patch (about 1.5 minutes)."
READ_DONE = "The readers have read the patch: the install card is below."
RUN_GOING = "A run is going on for this job (the readers or the install). Wait for it to end."
FINALS_MAX = 3                                      # install cards read per list (each reads the patch file): the rest keep the plain sentence
PRD_SENTENCE = {
    "NEW": "The PRD writer is starting.",
    "WRITING": "The PRD writer is working on the plan.",
    "AWAITING_HUMAN": "The plan is ready: read it, then accept it or answer the writer.",
    "WRITE_FAILED": "The PRD writer failed. You can reply to try again.",
    rj.ABANDONED: "This PRD was abandoned.",
    rj.BLOCKED: "This PRD is blocked.",
}
PRD_ACCEPTED_SENTENCE = "The plan is accepted: a queue was made from it. Follow the queue below."
TEXT_ONLY_SENTENCE = "The PRD about Argus is written as text. Read it; there is no plan to accept and no queue. Claude builds it through you."
QUEUE_SENTENCE = {
    "PENDING": "The plan is accepted and the queue exists. The money is not released yet: open the plan card.",
    "WAITING": "The queue is going, one issue at a time. Open the queue card for the next step.",
    "STOPPED": "The queue stopped at an issue. Open the queue card to see why.",
    "DONE": "Every issue of the queue is done.",
    "CLOSED": "This queue was closed.",
    None: "The queue's state cannot be shown here: open the queue card.",
}
QUEUE_NOT_UI = "This queue was approved from the terminal: its steps stay in the terminal."
ITEM_NEXT = "Not started yet. It is next: open the queue card to start it."
ITEM_LATER = "Not started yet. It waits for the issues before it."
ITEM_DRAFT = "The draft waits for you: read it, then accept it or open the queue card."
ITEM_NOT_BOUND = "This job is not an issue of this queue at this commit: open the queue card."
ITEM_FAILED = "This issue stopped. The queue card says what to do: if the draft was the problem it offers a redraft with your note; anything else is done from the terminal."
QUEUES_PER_PRD, ITEM_STEPS_MAX, QUEUE_ID_LEN = 3, 8, 64
CUT_OFF = "The start of the code job was cut off. Start it again from the terminal or abandon the issue."
READING_SENTENCE = {
    "NEW": "The reading is starting.",
    "READING": "The project reader is reading a frozen, read-only copy of the repository (1 to 3 minutes).",
    "REPORT_READY": "The reading is done. Its answer is ready to open.",
    "FAILED": "The reading failed. Nothing was changed; ask again if you still want it.",
    rj.BLOCKED: "The reading was blocked (the budget or the copy). Nothing was changed.",
    rj.ABANDONED: "This reading was abandoned.",
}
STARTING = "The issue is starting."
STARTING_CODE = "The code job is being started: its draft is being written."
UNKNOWN = "This step is in a state this page does not know."
# the card the page may ask for when the step is opened (the first one the builder lets through; the builder decides)
ACT_ISSUE = {ri.AWAITING_HUMAN: "issue_start", ri.WRITE_FAILED: "reply"}
ACT_CODE = {rj.AWAITING_APPROVAL: "job_approve", rj.REVIEW_READY: "patch_read_run"}


TITLE_MAX, WRITER_MAX, QUESTIONS_MAX, QUESTION_MAX = 80, 1200, 5, 300


def _scrub(text, n):
    from router.chat_actions import scrub
    return scrub(str(text))[:n]


def _usd(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x >= 0 else None


class TopicSteps:
    def __init__(self, a):
        self.a = a
        self.prog = Progress(a)

    CHAIN_ACTIONS = ("issue_new", "prd_new", "project_research_new")

    def issue_jobs(self, sessions):
        return [j for act, j, _src in self.chain_jobs(sessions) if act == "issue_new"]

    def chain_jobs(self, sessions):
        """(action, job, source) of the jobs (newest first, at most TOPIC_STEPS_MAX, each once) confirmed from one of `sessions`, read from the last 1 MiB of the chat's own audit. `source` is
        {"session", "turn"}: the foreman session and the turn whose proposal the confirm came from (the turn is None when the line has no usable one); the page draws the step under that turn."""
        try:
            with open(self.a.audit_path, "rb") as f:
                f.seek(0, os.SEEK_END)
                f.seek(max(0, f.tell() - AUDIT_NET_BYTES))
                raw = f.read()
        except OSError:
            return []
        seen, out = set(), []
        for line in reversed(raw.decode("utf-8", "replace").splitlines()):
            try:
                if not any(x in line for x in sessions):
                    continue
                r = json.loads(line)
                if not (r.get("ok") == "confirm" and r.get("action") in self.CHAIN_ACTIONS and r.get("source_job") in sessions):
                    continue
                job = r.get("job")
                if not isinstance(job, str) or not UI_ID.fullmatch(job) or job in seen:
                    continue
                seen.add(job)
                turn = r.get("source_turn")
                turn = turn if isinstance(turn, int) and not isinstance(turn, bool) and turn >= 0 else None
                out.append((r["action"], job, {"session": r["source_job"], "turn": turn}))
                if len(out) >= TOPIC_STEPS_MAX:
                    break
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
        return out

    USED_ACTIONS = ("research_new", "prd_new", "issue_new", "project_research_new")

    def proposal_uses(self, session):
        """SPEC_FOREMAN_STEPS D5: which proposals of this session were already confirmed: {turn (text): {"action", "job"}} from the chat's own audit (a `confirm` line of a research, PRD or issue
        start whose `source_job` is this session and whose `source_turn` is the proposal's turn). The page then shows the proposal as started instead of offering it again. The action is one of
        three fixed names and the job a UI id; nothing else of the line is passed."""
        try:
            with open(self.a.audit_path, "rb") as f:
                f.seek(0, os.SEEK_END)
                f.seek(max(0, f.tell() - AUDIT_NET_BYTES))
                raw = f.read()
        except OSError:
            return {}
        out = {}
        for line in raw.decode("utf-8", "replace").splitlines():
            try:
                if session not in line:
                    continue
                r = json.loads(line)
                job, turn = r.get("job"), r.get("source_turn")
                if (r.get("ok") == "confirm" and r.get("action") in self.USED_ACTIONS and r.get("source_job") == session and isinstance(job, str) and UI_ID.fullmatch(job)
                        and isinstance(turn, (str, int)) and not isinstance(turn, bool)):
                    out[str(turn)] = {"action": r["action"], "job": job}
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
        return out

    def steps(self, session):
        a = self.a
        sessions = [x["id"] for x in a.topic_sessions(session)] or [session]
        out, listed = [], set()
        self.finals = 0
        self.items_left = ITEM_STEPS_MAX
        for action, job_id, src in self.chain_jobs(sessions):
            try:
                step = self._one(job_id, listed) if action == "issue_new" else self._reading(job_id) if action == "project_research_new" else self._prd(job_id, listed)
            except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError, rj.Refused, RecursionError):
                step = None                                                # one hostile job file costs its own step, not the list
            if step:
                for s in step:                                             # every step of the chain names it and the turn it was started from: the page keeps a chain together, under that turn
                    s["chain"], s["source"] = job_id, dict(src)
                out.extend(step)
        return out[:TOPIC_STEPS_MAX]

    def _reading(self, job_id):
        """SPEC_FOREMAN_READ_ROUTE: a project reading the foreman proposed, as a step of the topic, drawn under the conversation where the person reads. A fixed sentence per state; the
        repository name and the question (a label, the person's own words or the foreman's) as text; never the answer: that is opened in the Project question view."""
        a = self.a
        got = a._read_data(job_id, ledgers=False)
        if got is None:
            return [{"job": job_id, "kind": "project_research", "state": "STARTING", "usd": None, "text": READING_SENTENCE["NEW"], "act": None}]
        d, usd = got
        if d.get("kind") != "project_research":
            return None
        state = d.get("state")
        state = state if isinstance(state, str) and STATE_SHAPE.fullmatch(state) else "UNKNOWN"
        inp = d.get("inputs") if isinstance(d.get("inputs"), dict) else {}
        q = inp.get("question") if isinstance(inp.get("question"), str) else ""
        return [{"job": job_id, "kind": "project_research", "state": state, "usd": _usd(usd), "text": READING_SENTENCE.get(state, UNKNOWN), "act": None,
                 "open": "project" if state == "REPORT_READY" else None, "repo": a._text_field(inp.get("repo_name"), 80), "title": a._text_field(" ".join(q.split()), 120)}]

    def _one(self, issue_id, listed):
        a = self.a
        got = a._read_data(issue_id, ledgers=False)
        if got is None:
            return [{"job": issue_id, "kind": "issue", "state": "STARTING", "usd": None, "text": STARTING, "act": None}]
        d, usd = got
        if d.get("kind") != "issue":
            return None
        state = d.get("state")
        state = state if isinstance(state, str) and STATE_SHAPE.fullmatch(state) else "UNKNOWN"
        step = {"job": issue_id, "kind": "issue", "state": state, "usd": _usd(usd), "text": ISSUE_SENTENCE.get(state, UNKNOWN), "act": ACT_ISSUE.get(state)}
        if state == ri.WRITING:
            pr = self.prog.writer(issue_id, d)
            if pr:
                step["progress"] = pr                                     # F50: counted from the run's events, no model text
        title, writer = self._issue_facts(issue_id, state)
        step["title"] = title
        if writer:
            step["writer"] = writer                                       # F48: the writer's last message and questions (a model's words, shown as text and labelled by the page)
        if state not in (ri.AWAITING_HUMAN, ri.HANDED_OFF) or not d.get("handoff"):
            return [step]
        # a recorded handoff: the issue moves to HANDED_OFF only when `issue start` ends, which is after the code job's draft is written, so an issue that still says AWAITING_HUMAN
        # with a handoff is either being started right now (its code job is already a step: the checked handoff finds it) or cut off
        code = ri._handed(rj.open_job(issue_id, a.jobs_dir), a.jobs_dir)  # the checked handoff, never the raw field
        if code is None:
            step["text"], step["act"] = (STARTING_CODE, None) if a.spawner.busy(issue_id) else (CUT_OFF, None)
            return [step]
        if code.id in listed:
            return None
        listed.add(code.id)
        cd = code.data
        cstate = cd.get("state")
        cstate = cstate if isinstance(cstate, str) and STATE_SHAPE.fullmatch(cstate) else "UNKNOWN"
        cgot = a._read_data(code.id, ledgers=False)
        cstep = {"job": code.id, "kind": "code", "state": cstate, "usd": _usd(cgot[1]) if cgot else None, "issue": issue_id, "title": step["title"],
                 "text": CODE_SENTENCE.get(cstate, UNKNOWN), "act": ACT_CODE.get(cstate)}
        if cstate in (rj.DRAFTING, rj.AGENT_RUNNING):
            pr = self.prog.code(code.id, cd, cstate)
            if pr:
                cstep["progress"] = pr
        self._readers_text(code.id, cstate, cstep)
        if cstate == rj.REVIEW_READY and cstep["text"] == READERS_READING:
            pr = self.prog.readers(code.id)
            if pr:
                cstep["progress"] = pr
        if cstep["act"] == "job_approve":
            sha = a._sha(code.id, cd)                                     # the draft's sha12, taken from the draft by the same reader the card uses
            if isinstance(sha, str) and len(sha) == SHA12_LEN:
                cstep["sha12"] = sha
            else:
                cstep["act"] = None
        return [cstep]

    def _issue_facts(self, issue_id, state):
        """F48: (title, writer) of an issue job for the plain summary: the title is the first line of its issue text (a model's words, scrubbed and cut; None when there is none) and `writer` is
        the writer's last message with its questions while the issue waits for the person (`can_reply`: the job takes a reply). Never raises."""
        try:
            v = self.a.read_issue(issue_id)
            if v is None:
                return None, None
            text = v.issue_text or ""
            first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
            title = _scrub(first.lstrip("# ").strip(), TITLE_MAX) or None
            if state not in (ri.AWAITING_HUMAN, ri.WRITE_FAILED):
                return title, None
            return title, self._words(v.data.get("conversation"))
        except Exception:
            return None, None

    @staticmethod
    def _words(conversation):
        """The writer's last message and its questions from a conversation list, scrubbed and cut (a model's words)."""
        last = next((e for e in reversed(conversation or []) if isinstance(e, dict) and e.get("from") == "writer"), None)
        qs = [_scrub(q, QUESTION_MAX) for q in ((last or {}).get("questions") or []) if isinstance(q, str)][:QUESTIONS_MAX]
        say = _scrub((last or {}).get("text") or "", WRITER_MAX) if last else ""
        return {"say": say, "questions": qs, "can_reply": True}

    def _prd(self, prd_id, listed):
        """F54: the PRD job of a topic as a step, its queues (the ones made from it) and the issues of the newest queue that started a job; all from files, never from a card's state."""
        a = self.a
        got = a._read_data(prd_id, ledgers=False)
        if got is None:
            return [{"job": prd_id, "kind": "prd", "state": "STARTING", "usd": None, "text": PRD_SENTENCE["NEW"], "act": None}]
        d, usd = got
        if d.get("kind") != "prd":
            return None
        state = d.get("state")
        state = state if isinstance(state, str) and STATE_SHAPE.fullmatch(state) else "UNKNOWN"
        text_only = k2.job_text_only(d)                                  # SPEC_K2_STEP1 R4: a PRD about Argus has no plan to accept and no queue: the step offers no button
        step = {"job": prd_id, "kind": "prd", "state": state, "usd": _usd(usd), "text": TEXT_ONLY_SENTENCE if text_only and state == ri.AWAITING_HUMAN else PRD_SENTENCE.get(state, UNKNOWN),
                "act": "plan" if state in (ri.AWAITING_HUMAN, ri.WRITE_FAILED) and not text_only else None}
        if state == ri.WRITING:
            pr = self.prog.writer(prd_id, d)
            if pr:
                step["progress"] = pr
        if state in (ri.AWAITING_HUMAN, ri.WRITE_FAILED):
            try:
                step["writer"] = self._words(d.get("conversation"))
            except Exception:
                pass
        queues = self._queues_of(prd_id, listed)
        if queues and state == ri.AWAITING_HUMAN and not text_only:      # a queue was made from the plan: the plan waits for no decision (the queue step carries its own button)
            step["act"], step["text"] = None, PRD_ACCEPTED_SENTENCE
        return [step, *queues]

    def _queues_of(self, prd_id, listed):
        """The queues made from this PRD job (the exact link of the plan card: `cards._prd_job_of`, the same jobs directory), newest first, at most QUEUES_PER_PRD; the newest one's started issues follow its step."""
        c = self.a.cards
        try:
            rows, _cut = c._queue_rows(derive=False)
        except Exception:
            return []
        ids = [r["id"] for r in rows if r.get("prd_job") == prd_id][:QUEUES_PER_PRD]
        out = []
        qfd = c._queues_fd()
        if qfd is None:
            return []
        try:
            for n, qid in enumerate(ids):
                try:
                    got = c._queue_json(qfd, qid)
                    if got is None:
                        continue
                    q, dfd = got
                    os.close(dfd)
                    if not c._same_jobs_dir(q):
                        continue
                    state, _nxt, facts = c._derive(q)
                    out.extend(self._queue_steps(prd_id, qid, q, state, facts, listed, expand=(n == 0)))
                except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError, RecursionError, rj.Refused):
                    continue
        finally:
            os.close(qfd)
        return out

    def _queue_steps(self, prd_id, qid, q, state, facts, listed, expand):
        ap = q.get("approved") if isinstance(q.get("approved"), dict) else None
        ui = bool(ap and ap.get("via") == "ui")
        n_items = len(q.get("items") or [])
        applied = sum(1 for f in facts if isinstance(f, dict) and f.get("applied"))
        text = QUEUE_SENTENCE.get(state, QUEUE_SENTENCE[None])
        if ap and not ui and state in ("WAITING", "STOPPED", "DONE"):
            text = QUEUE_NOT_UI
        elif state in ("WAITING", "STOPPED", "DONE") and n_items:
            text += f" {applied} of {n_items} issues applied."
        act = None
        if state == "PENDING":
            act = "plan"                                                  # the money is released on the plan card of the PRD job
        elif ui and state == "STOPPED":
            act = "queue"
        elif ui and state == "WAITING":                                   # only when the queue card has something to do now: the next issue has no job yet, or its draft waits
            nxt = next((info for item, info in zip(q.get("items") or [], facts) if not (isinstance(info, dict) and info.get("applied"))), None)
            if not isinstance(nxt, dict) or not nxt.get("job") or nxt.get("job_state") == rj.AWAITING_APPROVAL:
                act = "queue"
        nxt_n = nxt_kind = None                                           # F65: the one thing the queue card would offer now, named for a button in the topic; the server still builds and refuses the real card
        if ui and state == "WAITING":
            first = next(((item, info) for item, info in zip(q.get("items") or [], facts) if not (isinstance(info, dict) and info.get("applied"))), None)
            if first is not None and isinstance(first[1], dict) and isinstance(first[0].get("n"), int):
                if not first[1].get("job"):
                    nxt_n, nxt_kind = first[0]["n"], "queue_step"
                elif first[1].get("job_state") == rj.AWAITING_APPROVAL and first[1].get("bound"):
                    nxt_n, nxt_kind = first[0]["n"], "draft_approve"
        out = [{"job": qid, "kind": "queue", "state": state if isinstance(state, str) else "UNKNOWN", "usd": None, "text": text, "act": act, "prd": prd_id, "items": n_items,
                **({"next": nxt_kind, "next_n": nxt_n} if nxt_kind == "queue_step" else {})}]
        if not (expand and state in ("WAITING", "STOPPED", "DONE")):
            return out
        for item, info in zip(q.get("items") or [], facts):
            if not isinstance(info, dict) or not info.get("job") or self.items_left <= 0:
                continue
            code_id = info["job"]
            if code_id in listed:
                continue
            listed.add(code_id)
            self.items_left -= 1
            st = self._item_step(qid, item, info)
            if nxt_kind == "draft_approve" and item.get("n") == nxt_n and st.get("job") == info.get("job"):
                st["next"], st["next_n"] = nxt_kind, nxt_n
            out.append(st)
        return out

    def _item_step(self, qid, item, info):
        a = self.a
        code_id = info["job"]
        cstate = info.get("job_state")
        cstate = cstate if isinstance(cstate, str) and STATE_SHAPE.fullmatch(cstate) else "UNKNOWN"
        cstep = {"job": code_id, "kind": "item", "queue": qid, "n": item.get("n"), "state": cstate, "usd": _usd(info.get("spent")), "text": CODE_SENTENCE.get(cstate, UNKNOWN), "act": None}
        if not info.get("bound"):
            cstep["text"] = ITEM_NOT_BOUND
            return cstep
        if cstate == rj.AWAITING_APPROVAL:
            cstep["text"] = ITEM_DRAFT
        elif cstate in (rj.DRAFT_FAILED, rj.AGENT_FAILED, rj.REJECTED, rj.BLOCKED, rj.ABANDONED, rj.REVIEW_INVALID):
            cstep["text"] = ITEM_FAILED
        got = a._read_data(code_id, ledgers=False)
        if cstate in (rj.DRAFTING, rj.AGENT_RUNNING) and got:
            pr = self.prog.code(code_id, got[0], cstate)
            if pr:
                cstep["progress"] = pr
        if cstate == rj.REVIEW_READY:
            cstep["act"] = ACT_CODE.get(cstate)                          # patch_read_run, as the readers of a standalone job; _readers_text turns it into the install card when the readings are final
            self._readers_text(code_id, cstate, cstep, run_key=qid)
            if cstep["text"] == READERS_READING:
                pr = self.prog.readers(code_id)
                if pr:
                    cstep["progress"] = pr
        elif cstate == rj.AGENT_RUNNING:
            try:
                if a.spawner.readers_running(qid):
                    cstep["text"] = AGENT_WITH_READERS                    # F59: the approval of this item's draft started the two readers behind the agent
            except Exception:
                pass
        return cstep

    def _readers_text(self, code_id, cstate, cstep, run_key=None):
        """SPEC_AUTO_PATCH_READERS 3.7: the sentence of a step while the readers follow the agent by themselves, and once they are done. The flag is the running child's own (a restart kills the
        child and the flag with it, which is correct); the final readings are decided by the card's own rule, for at most FINALS_MAX jobs per list; any trouble keeps the plain sentence."""
        a = self.a
        try:
            key = run_key or code_id                                      # a queue item's approval runs under the queue's id, a standalone job's under its own
            running = a.spawner.readers_running(key)
            if cstate == rj.AGENT_RUNNING and running:
                cstep["text"] = AGENT_WITH_READERS
            elif cstate == rj.REVIEW_READY and running:
                cstep["text"], cstep["act"] = READERS_READING, None
            elif cstate == rj.REVIEW_READY and (a.spawner.busy(key) or a.spawner.busy(code_id)):        # SPEC_FOREMAN_APPLY rev 1 item 3: no card is offered while a run (the readers by hand, or the install) is going
                cstep["text"], cstep["act"] = RUN_GOING, None
            elif cstate == rj.REVIEW_READY and self.finals < FINALS_MAX:
                self.finals += 1
                card, _raw, _disk = a.apply_reply._install(code_id)
                if a.apply_reply.final_readings(card):
                    cstep["text"], cstep["act"] = READ_DONE, "install"      # the page draws the install card under the step; the card itself says whether the install is offered
        except Exception:
            pass
