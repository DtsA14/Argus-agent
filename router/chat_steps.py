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
from router.cards import UI_ID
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
CUT_OFF = "The start of the code job was cut off. Start it again from the terminal or abandon the issue."
STARTING = "The issue is starting."
UNKNOWN = "This step is in a state this page does not know."
# the card the page may ask for when the step is opened (the first one the builder lets through; the builder decides)
ACT_ISSUE = {ri.AWAITING_HUMAN: "issue_start", ri.WRITE_FAILED: "reply"}
ACT_CODE = {rj.AWAITING_APPROVAL: "job_approve", rj.REVIEW_READY: "patch_read_run"}


def _usd(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x >= 0 else None


class TopicSteps:
    def __init__(self, a):
        self.a = a

    def issue_jobs(self, sessions):
        """The issue jobs (newest first, at most TOPIC_STEPS_MAX, each once) confirmed from one of `sessions`, read from the last 1 MiB of the chat's own audit."""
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
                if not (r.get("ok") == "confirm" and r.get("action") == "issue_new" and r.get("source_job") in sessions):
                    continue
                job = r.get("job")
                if not isinstance(job, str) or not UI_ID.fullmatch(job) or job in seen:
                    continue
                seen.add(job)
                out.append(job)
                if len(out) >= TOPIC_STEPS_MAX:
                    break
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
        return out

    def steps(self, session):
        a = self.a
        sessions = [x["id"] for x in a.topic_sessions(session)] or [session]
        out, listed = [], set()
        for issue_id in self.issue_jobs(sessions):
            try:
                step = self._one(issue_id, listed)
            except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError, rj.Refused, RecursionError):
                step = None                                                # one hostile job file costs its own step, not the list
            if step:
                out.extend(step)
        return out[:TOPIC_STEPS_MAX]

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
        if state == ri.AWAITING_HUMAN and d.get("handoff"):               # a recorded handoff the start did not finish: not a start to offer again
            step["text"], step["act"] = CUT_OFF, None
        if state != ri.HANDED_OFF:
            return [step]
        code = ri._handed(rj.open_job(issue_id, a.jobs_dir), a.jobs_dir)  # the checked handoff, never the raw field
        if code is None:
            step["text"], step["act"] = CUT_OFF, None
            return [step]
        if code.id in listed:
            return None
        listed.add(code.id)
        cd = code.data
        cstate = cd.get("state")
        cstate = cstate if isinstance(cstate, str) and STATE_SHAPE.fullmatch(cstate) else "UNKNOWN"
        cgot = a._read_data(code.id, ledgers=False)
        cstep = {"job": code.id, "kind": "code", "state": cstate, "usd": _usd(cgot[1]) if cgot else None, "issue": issue_id,
                 "text": CODE_SENTENCE.get(cstate, UNKNOWN), "act": ACT_CODE.get(cstate)}
        if cstep["act"] == "job_approve":
            sha = a._sha(code.id, cd)                                     # the draft's sha12, taken from the draft by the same reader the card uses
            if isinstance(sha, str) and len(sha) == SHA12_LEN:
                cstep["sha12"] = sha
            else:
                cstep["act"] = None
        return [cstep]
