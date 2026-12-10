"""SPEC_ACCEPT_PLAN (Rev 1): `plan_accept`, one card for `prd_approve` + `queue_go` + the first `queue_step`.

Every gate is the old action's own: the three builders (`Plan.build_approve`, `Plan.build_go`, `Steps.build_step`) and the three CLI commands run unchanged; this module only orders
them, binds what the queue takes from the config (the card cannot show the queue before the plan is approved), and reports where it stopped. The client sends the PRD job, the
ack and the reason when a machine flag asks for them, and `auto_next` ("1" or "0"); the folder, the queue, the shas and the money are read from the harness.
"""
import hashlib
import os

from router import issue as ri
from router import job as rj
from router import k2
from router import prd_job as pj
from router import queue as rq
from router.cards import UI_ID

PARAMS = {"job", "ack", "reason", "auto_next"}
STAGE_FULL = ("plan", "go", "step")
STAGE_GO = ("go", "step")


class PlanAccept:
    def __init__(self, a, refusal):
        self.a, self.Refusal = a, refusal

    def _no(self, status, gate, why):
        return self.Refusal(status, gate, why)

    # ---- what is true now, before any human input --------------------------------------------------------------------

    def facts(self, job_id):
        """(f, q, stage, cf, need_ack, need_reason, ratio_text): the plan, its queue (None before the first command) and what the machine will ask of the human.
        Refuses with the gate words of the old cards; a stage that is not startable is a 409."""
        a, plans = self.a, self.a.plans
        f = plans.facts(job_id)
        if k2.job_text_only(f["data"], a.cfg):                                  # its own refusal, not only the one in `plans.facts` or `plans.refuse_text_only`
            raise self._no(409, "text_only", k2.REFUSAL)
        if f["data"].get("state") != pj.AWAITING_HUMAN:
            raise self._no(409, "state", f"job {f['job']} is {f['data'].get('state')}: a plan is accepted when the writer waits for the human")
        if a.spawner.busy(f["job"]):
            raise self._no(409, "busy", "the writer is still working on this job")
        q, _ok = plans.queue_of(f)
        if q is None:
            plans.build_approve({"job": job_id})                        # the refusals of the approve card (a queue of this plan, an unfinished queue on the repository)
            cf = plans.card_facts(f)
            bad = [i["n"] for i in cf["items"] if i["read"] not in ("ok", "tidak_berlaku", "accepted")]
            if bad:                                                      # M8, before the plan is approved: never approve what the money step would refuse
                raise self._no(409, "read", "the numbers of issue " + ", ".join(map(str, bad)) + " have no two agreeing readings (`ok`) yet, or cannot be read; if both readers' concerns are fine with you, run the number readers or accept their concerns in writing with the buttons below (or in the terminal: argus examples-accept)")
            need_ack = [i["n"] for i in cf["items"] if i["warning"]]
            each = float(f["turn"]["max_usd"]) / f["n"]
            need_reason, ratio_text = plans.reasons_needed(cf, each)       # the same call as `go_facts`: a clash list asks for a reason here too (SPEC_LOOSEN_GATE)
            return f, None, STAGE_FULL, cf, need_ack, need_reason, ratio_text
        if q.get("approved"):
            raise self._no(409, "queue", f"queue {q['id']} is already approved: the next step is the queue's own card")
        f2, q2, cf, need_ack, need_reason, ratio_text = plans.go_facts(job_id)       # M8, ack, shape, list sha: the money step's own gates
        return f2, q2, STAGE_GO, cf, need_ack, need_reason, ratio_text

    def drafter_cap(self, q_cap):
        """The drafter's cap the first step will use, by the formula of `Steps.build_step` (the card binds it: a config edit between the card and the confirm changes it)."""
        from codetask.drafter import drafter_settings
        cfg = self.a.cfg
        try:
            cap = round(min(float((cfg.get("router") or {}).get("draft_max_usd", 0.75)), float(q_cap)), 6)
            need = drafter_settings(rj.stage_config(cfg, 1e9))["attempt_usd"]
        except (KeyError, TypeError, ValueError):
            raise self._no(409, "config", "the drafter's budget cannot be read from the config") from None
        if cap < need:
            raise self._no(409, "money", f"the job cap leaves ${cap:.4f} for the drafter, one attempt needs ${need:.2f}")
        return cap

    def config_parts(self, repo_name):
        """What the queue will take from the config at command 1: (job cap, environment, repository realpath). The card binds them."""
        cfg = self.a.cfg
        try:
            path, environment = ri.repo_of(cfg, repo_name)
            cap = float(ri._settings(cfg)["code_max_usd"])
        except (KeyError, TypeError, ValueError, rj.Refused) as e:
            raise self._no(409, "config", f"the queue's settings cannot be read from the config ({type(e).__name__})") from None
        return cap, environment, os.path.realpath(path)

    # ---- the card ----------------------------------------------------------------------------------------------------

    def build(self, params):
        a, plans = self.a, self.a.plans
        if set(params) - PARAMS or "job" not in params:
            raise self._no(400, "form", "accepting a plan takes the PRD job, the acknowledgement, a reason and the auto-next choice, and nothing else")
        auto = params.get("auto_next", "0")
        if auto not in ("0", "1"):
            raise self._no(400, "form", "auto_next is 1 or 0")
        f, q, stage, cf, need_ack, need_reason, ratio_text = self.facts(params["job"])
        a._need_key(False)                                              # the drafter of the third command
        ack, reason = plans.human_inputs(params, need_ack, need_reason, ratio_text, cf)
        t = f["turn"]
        repo_name = f["data"]["inputs"].get("repo_name")
        if q is not None:                                               # the queue exists: bind what IT holds (a terminal `prd approve` may have made it under another config), as `queue_go` does
            job_cap, environment, repo_real = float(q["job_cap_usd"]), q.get("environment"), os.path.realpath(q["repo"])
        else:
            job_cap, environment, repo_real = self.config_parts(repo_name)
        card = {"action": "plan_accept", "title": "Accept the plan (approve, release the money, start issue 1)", "job": f["job"], "repo": repo_name, "stage": list(stage),
                "commit": str(t.get("commit"))[:12], "flags": plans.flags(cf, ratio_text, need_ack, bool(need_reason)), **plans.request_fields(cf),
                "summary": cf["summary"], "issues": cf["items"], "queue_usd": float(t["max_usd"]), "job_cap_usd": job_cap,
                "drafter_cap_usd": self.drafter_cap(job_cap), "environment": environment, "repo_sha256": hashlib.sha256(repo_real.encode()).hexdigest(),
                "folder_sha": t["folder_sha"], "ratio_text": ratio_text, "ack": ack or None, "reason": reason if need_reason else None,
                "auto_next": auto == "1", "queue": q["id"] if q else None, "list_sha": rq.list_sha(q) if q else None,
                "money": "approves the plan, then approves up to this much for the queue, then starts the drafter of issue 1 (up to the drafter cap); you still approve every draft and every install yourself",
                "auto_next_note": "after each install you confirm in the chat, the next issue's drafter starts by itself (never a draft approval)" if auto == "1" else None}
        return card, {"job": f["job"], "stage": list(stage), "ack": ack or None, "reason": reason if need_reason else None, "auto_next": auto == "1"}

    def state(self, job_id):
        """{action, why, needs, ack_items, stage}: the button the plan step offers now, from the same builders (and the daily cap). Never raises."""
        try:
            f, q, stage, cf, need_ack, need_reason, ratio_text = self.facts(job_id)
            self.a._need_key(False)
            cap, _env, _repo = self.config_parts(f["data"]["inputs"].get("repo_name")) if q is None else (float(q["job_cap_usd"]), None, None)
            self.drafter_cap(cap)                                       # what prepare would refuse for the config or the drafter's money, the page does not offer
            money = float(f["turn"]["max_usd"])
            self.a.check_cap({"action": "plan_accept", "queue_usd": money})
            return {"action": "plan_accept", "why": None, "stage": list(stage), "needs": (["ack"] if need_ack else []) + (["reason"] if need_reason else []),
                    "ack_items": [int(n) for n in need_ack]}
        except self.Refusal as e:
            offer = self.a.apply_reply.examples_offer(job_id, e.why) if e.gate == "read" else None       # SPEC_CHAT_EXAMPLES_READ 5: the readers first, else the concerns that qualify
            if offer:
                return {**offer, "stage": [], "needs": [], "ack_items": []}
            return {"action": None, "why": e.why, "stage": [], "needs": [], "ack_items": []}
        except Exception:
            return {"action": None, "why": "the plan's files cannot be read for a button", "stage": [], "needs": [], "ack_items": []}

    @staticmethod
    def exposure_of(card):
        return float(card["queue_usd"])

    # ---- run ---------------------------------------------------------------------------------------------------------

    def _stop(self, out, at, why):
        out.update(stopped_at=at, why=(why or "")[:300])
        return out

    def execute(self, card, rp):
        """The three commands in the card's stage order. Nothing here raises once the first command ran: the body says where it stopped. A refusal of the first command raises."""
        a, plans = self.a, self.a.plans
        stage = tuple(rp["stage"])
        out = {"job": rp["job"], "queue": card.get("queue"), "accepted": "plan" not in stage, "released": False, "started": False, "stopped_at": None, "why": None}
        f = plans.facts(rp["job"])
        if "plan" in stage:
            c1 = {"action": "prd_approve", "job": rp["job"]}
            plans.execute("prd_approve", c1, {"job": rp["job"], "dir": f["folder"], "sha": card["folder_sha"]})        # a Refusal here: nothing was changed
            out["accepted"] = True
        try:
            q, _ok = plans.queue_of(plans.facts(rp["job"]))
            if q is None:
                return self._stop(out, "go", "the queue made from the plan cannot be found")
            out["queue"] = q["id"]
            p = q.get("prd") or {}
            job_cap, environment = card["job_cap_usd"], card["environment"]
            same = (p.get("sha") == card["folder_sha"] and os.path.realpath(p.get("dir") or "") == f["folder"]
                    and rq_nano(q["max_usd"]) == rq_nano(card["queue_usd"]) and len(q["items"]) == len(card["issues"])
                    and rq_nano(q["job_cap_usd"]) == rq_nano(job_cap) and q.get("environment") == environment
                    and hashlib.sha256(os.path.realpath(q["repo"]).encode()).hexdigest() == card["repo_sha256"]
                    and os.path.realpath(q["jobs_dir"]) == os.path.realpath(a.jobs_dir) and str(q["base_commit"]).startswith(card["commit"]) and q["name"] == card["repo"])
            if not same:
                return self._stop(out, "go", "the queue made from the plan is not the one the card showed: nothing was released")
            if card.get("list_sha") is not None and rq.list_sha(q) != card["list_sha"]:
                return self._stop(out, "go", "the queue's list changed since the card was shown: nothing was released")
            params = {"job": rp["job"], **({"ack": rp["ack"]} if rp.get("ack") else {}), **({"reason": rp["reason"]} if rp.get("reason") else {})}
            go_card, go_rp = plans.build_go(params)
            if go_rp["sha"] != rq.list_sha(q):                       # the list the money step would approve is the list checked above (it covers repo, name, commit, money, caps, environment, jobs_dir, issues, prd)
                return self._stop(out, "go", "the queue changed while it was being checked: nothing was released")
            if (go_card["queue"] != q["id"] or rq_nano(go_card["queue_usd"]) != rq_nano(card["queue_usd"]) or rq_nano(go_card["job_cap_usd"]) != rq_nano(job_cap)
                    or go_card["issues"] != card["issues"] or go_card["flags"] != card["flags"]):
                return self._stop(out, "go", "the money step would show something other than the card: nothing was released")
            go_rp["auto_next"] = bool(rp.get("auto_next"))
            try:                                                         # the line the daily cap's audit net reads: before the money is released, and its failure stops the run
                a.audit(action="plan_accept", attempt="go", job=rp["job"], queue=q["id"], usd=float(card["queue_usd"]), auto_next=bool(rp.get("auto_next")),
                        ack=rp.get("ack"), **({"reason_sha256": hashlib.sha256(rp["reason"].encode()).hexdigest()} if rp.get("reason") else {}))
            except OSError:
                return self._stop(out, "go", "the audit could not be written: nothing was released")
            plans.execute("queue_go", go_card, go_rp)                    # appends the money to the pending list as soon as it returns
            out["released"] = True
        except self.Refusal as e:
            if a.last_exit == "timeout":                                 # `queue go` was cut: the CLI may have approved before it was cut (its money is in the pending list); never say "not released"
                out["released"] = None
                return self._stop(out, "go", "unknown: the money command was cut; the queue card says whether it went through")
            return self._stop(out, "go", e.why)
        except Exception as e:                                           # nothing raises after command 1
            return self._stop(out, "go", f"{type(e).__name__}")
        try:
            step_card, step_rp = a.steps.build_step({"queue": out["queue"]})
            if rq_nano(step_card["job_cap_usd"]) != rq_nano(card["job_cap_usd"]) or rq_nano(step_card["drafter_cap_usd"]) != rq_nano(card["drafter_cap_usd"]):
                return self._stop(out, "step", "the drafter's cap is not the one the card showed: nothing was started")
            a.steps.execute("queue_step", step_card, step_rp)
            out["started"] = True
        except self.Refusal as e:
            return self._stop(out, "step", e.why)
        except Exception as e:
            return self._stop(out, "step", f"{type(e).__name__}")
        return out


def rq_nano(x):
    from harness.llm import to_nano
    return to_nano(x)


def plans_ratio():
    from router.chat_plan import RATIO_REASON
    return RATIO_REASON
