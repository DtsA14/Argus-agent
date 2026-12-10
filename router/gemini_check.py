"""SPEC_GEMINI_TOOLS, the live check: one harmless tool round trip through the harness (LLMCaller, tools, the memo's JSON) with the native Gemini provider. No repository data goes out: the task and the two
tools are made up here. It shows whether the model calls tools, whether a thought signature came and went back, what the call cost. Run by `argus.py gemini-tools-check --key-file gemini=PATH --yes`."""
import copy
import json

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool

from harness.errors import LLMCallFailed, ReservationExhausted
from harness.events import EventLog
from harness.llm import LLMCaller, Reservation, reconcile_ledger
from harness.steps import message_from_json, message_to_json
from models.registry import ModelRef
from router import job as rj
from router import patch_trial as pt

NOTES = {"alpha": "the blue door is open", "beta": "the red door is locked"}


@tool
def list_notes() -> str:
    """List the names of the notes."""
    return json.dumps(sorted(NOTES))


@tool
def read_note(name: str) -> str:
    """Read one note by its name."""
    return NOTES.get(name, "no such note")


TOOLS = {"list_notes": list_notes, "read_note": read_note}
TASK = ("Use the tools. First list the notes, then read BOTH notes (you may ask for both in one step), then answer in one sentence which door is open and which is locked. "
        "Do not answer before you have read both.")


def run(root, *, cfg, deps, thinking_level="low", cap_usd=0.10, max_output=4000, max_steps=6, model=None):
    from pathlib import Path
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    cfg, ref = pt._prepare(cfg, "gemini4h", cap_usd, max_output, thinking_level)
    out = {"model": str(ref), "thinking_level": thinking_level, "steps": [], "answer": None, "stopped": None, "billed_usd": 0.0}
    text = f"gemini tools check, {ref}, thinking {thinking_level}: up to {max_steps} calls, output limit {max_output} each, cap ${cap_usd:.2f}; a made-up task, no repository data"
    with rj.live(deps, cfg, [pt.ROLE], text):
        log = EventLog(root / "ledger.jsonl")
        caller = LLMCaller(cfg, pt.ROLE, log, model=model)
        msgs = [SystemMessage("You are a careful assistant that uses the tools it is given."), HumanMessage(TASK)]
        for step in range(max_steps):
            res = Reservation(tokens=60_000, usd=cap_usd)
            try:
                reply = caller.call(msgs, res, tools=list(TOOLS.values()), meta={"node": "gemini_check", "task": "check", "iteration": 1, "step": step})
            except (LLMCallFailed, ReservationExhausted) as e:
                out["stopped"] = f"call failed: {type(e).__name__}: {str(e)[:160]}"
                break
            reply = message_from_json(json.loads(json.dumps(message_to_json(reply), sort_keys=True)))      # what a resumed run would send
            parts = (reply.additional_kwargs or {}).get("gemini_parts") or []
            out["steps"].append({"tool_calls": [c["name"] + json.dumps(c["args"]) for c in reply.tool_calls], "signature_parts": sum(1 for p in parts if "thoughtSignature" in p),
                                 "usage": dict(reply.usage_metadata or {}), "text": str(reply.content)[:200]})
            msgs.append(reply)
            if not reply.tool_calls:
                out["answer"] = str(reply.content)
                break
            for c in reply.tool_calls:
                msgs.append(ToolMessage(content=str(TOOLS[c["name"]].invoke(c["args"])) if c["name"] in TOOLS else "no such tool", tool_call_id=c["id"]))
        else:
            out["stopped"] = f"no answer in {max_steps} steps"
    out["billed_usd"] = round(reconcile_ledger(log.read())[1]["usd"], 6)
    return out
