"""`argus examples-read-run <job> (--item N | --all)`: the number reader of a PRD item is a pair of Argus's own models (docs/reviews/SPEC_EXAMPLES_READ_RUN.md Rev 2).

The first reader is Tencent Hy4 Flash, the second DeepSeek V4.1 Flash 1017 (the patch reader's pair), both at the provider's default reasoning effort. Each is given the bundle of
`examples_read.bundle` (the TEMPLATE is unchanged, byte for byte) and, as a system message, `examples_read.READ_INSTRUCTION`; the reply must be one JSON object
{verdict, sources, note}. The readings are written through `examples_read.record` (reader kind `argus`, the id `argus:<model>`, the hash of the instruction), which is the only writer of such a note:
the `examples-read` CLI has no kind flag. Every call goes through LLMCaller (a reservation before sending, an entry in the ledger before and after, integer nano-dollars) and the cap is
TOTAL for the turn's readings (`examples_read_ledger_<turn>.jsonl` in the job directory): a call starts only if the money already billed plus its worst case fits.
A reply that is not usable (not the asked JSON, cut at the output limit, an error) is not a reading: nothing is written. A reader whose reply is cut or is not the asked JSON is asked ONCE more
(never after a verdict, never after a failed call). The models' text is data: it reaches only `record`, never a confirmation or a token.
This ledger is not in the PRD card's cost and a terminal run is not in the chat's daily cap; the summary says so."""
import fcntl
import json
import os
from contextlib import contextmanager

from langchain_core.messages import HumanMessage, SystemMessage

from harness.errors import LLMCallFailed, ReservationExhausted
from harness.events import EventLog
from harness.llm import LLMCaller, is_truncated, reconcile_ledger
from router import examples_read as er
from router import job as rj
from router import patch_trial as pt
from router import t3b_run as tr
from router.cards import ITEMS_MAX as ER_ITEMS_MAX

FIRST, SECOND = "hy4flash", "ds1017"                  # names of router.patch_trial.MODELS: the patch reader's pair
MAX_OUTPUT, CAP_USD = 16000, 0.20
EFFORT = {"ds1017": "low"}              # the second reader reasons at effort low (trial 2026-12-09: 12 of 12 defects, 62 percent fewer reasoning tokens, no cut reply; Hy4 ignores the setting, so it stays at its default)
ROLE = pt.ROLE


def reader_id(name):
    return f"argus:{pt.MODELS[name][0].split(':', 1)[1]}"


def ledger_name(turn):
    return f"examples_read_ledger_{turn}.jsonl"


def parse(text):
    """(verdict, sources, note) from a reply in which EVERY JSON object is of the asked shape and all of them agree on the verdict and on the set of sources, else None.
    An answer quoted from the data (a fenced `{"verdict": "ok"}`) cannot hide behind the real one: two answers that disagree are not an answer. Any `reader` or `kind` the model
    supplies is ignored."""
    dec = json.JSONDecoder()
    found, i = [], 0
    while True:
        i = text.find("{", i)
        if i < 0:
            break
        try:
            d, end = dec.raw_decode(text, i)
        except ValueError:
            i += 1
            continue
        i = end
        if isinstance(d, dict) and "verdict" in d and not (d.get("verdict") in er.VERDICTS and isinstance(d.get("sources"), list) and all(isinstance(s, str) for s in d["sources"])
                                                           and isinstance(d.get("note"), str) and d["note"].strip()):
            return None                                           # an object that claims a verdict in the wrong shape voids the reply: a full `ok` quoted from the data cannot take its place
        if isinstance(d, dict) and d.get("verdict") in er.VERDICTS and isinstance(d.get("sources"), list) and all(isinstance(s, str) for s in d["sources"]) \
                and isinstance(d.get("note"), str) and d["note"].strip():
            found.append((d["verdict"], tuple(sorted(set(d["sources"]))), d["note"]))
    if not found or len({(v, s) for v, s, _ in found}) != 1:
        return None
    verdict, sources, note = found[0]
    return verdict, list(sources), note


@contextmanager
def _one_run_at_a_time(job_id, jobs_dir):
    job = rj.open_job(job_id, jobs_dir)
    fd = os.open(job.dir / ".examples_read_run.lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise rj.JobBusy(f"job {job_id} already has a number reading running; nothing was started") from None
        yield
    finally:
        os.close(fd)


def _slots(jobs_dir, job_id, item):
    """(first entry or None, second entry or None, bundle info): the entries that are valid and fresh as the file is now; stale or damaged entries count as empty. A note file that is
    damaged or too large as a whole is Refused BEFORE any money is spent (`record` would refuse every write into it)."""
    _, info = er.bundle(jobs_dir, job_id, item)
    raw, kind = er._read_file(rj.open_job(job_id, jobs_dir).dir, f"examples_read_{info['turn']}.json")
    if kind == "error" or (raw is not None and (len(raw) > er.FILE_MAX or er._entries(raw) is None)):
        raise rj.Refused(f"job {job_id}: the note file of this turn is damaged or too large: move it away first; nothing was read")
    entries = er._entries(raw) if raw is not None else None
    out = []
    for key in (str(item), er.second_key(item)):
        e = (entries or {}).get(key)
        out.append(e if isinstance(e, dict) and er._entry_ok(e) and er._fresh(e, item, info) else None)
    return out[0], out[1], info


def decide(first, second, name_first, name_second):
    """(readers to ask, why): [] when both slots are fresh; [second] when a fresh first slot is by the first model or by another reader whose id differs; otherwise both.
    A slot that would be written while it holds a fresh `concerns` is refused here, before paying: `record` never overwrites one (it closes the numbers until the bundle changes)."""
    if first is not None and second is not None:
        return [], "both slots are fresh: nothing is read again"
    ask, why = [name_first, name_second], ""
    if first is not None:
        rid_first = er._rid(first)
        if first["reader"]["kind"] == "argus" and rid_first == reader_id(name_first).casefold():
            ask, why = [name_second], "the first reading stands: only the second reader is asked"
        elif first["reader"]["kind"] == "claude" and rid_first not in (None, reader_id(name_second).casefold()):
            ask, why = [name_second], f"the first reading is by {first['reader'].get('id')}: only the second model is asked"
    written = [first, second] if len(ask) == 2 else [second]
    for slot in written:
        if slot is not None and slot["verdict"] == "concerns":
            raise rj.Refused("a fresh `concerns` of this very bundle is not written over: it closes the numbers until the bundle changes (fix the issue, then read again); nothing was read")
    return ask, why


def run(job_id, *, item=None, all_items=False, cfg, deps, jobs_dir=rj.JOBS, cap_usd=CAP_USD, max_output=MAX_OUTPUT, first=FIRST, second=SECOND, models=None, via=None):
    """Read the numbers of one item (or of all) with the pair; returns a summary dict. `models` is for tests: {name: scripted chat model}."""
    if via is not None and via not in rj.VIA:
        raise rj.Refused(f"via {via!r} is not one of {', '.join(rj.VIA)}; nothing was started")
    if first == second:
        raise rj.Refused("the first and the second reader are the same model; nothing was started")
    if first not in pt.MODELS or second not in pt.MODELS or reader_id(first) != er.ARGUS_FIRST or reader_id(second) != er.ARGUS_SECOND:
        raise rj.Refused("the readers are the pair that passed the trial: hy4flash, then ds1017; nothing was started")
    if (item is None) == (not all_items):
        raise rj.Refused("name one item (--item N) or all of them (--all); nothing was started")
    if not (isinstance(cap_usd, (int, float)) and 0 < cap_usd <= 2) or not (isinstance(max_output, int) and 500 <= max_output <= 100000):
        raise rj.Refused("--cap-usd is above 0 and at most 2; --max-output is 500 to 100000")
    with _one_run_at_a_time(job_id, jobs_dir):
        numbers = [item] if item is not None else _item_numbers(job_id, jobs_dir)
        out = []
        for n in numbers:
            try:
                s = _run(job_id, item=n, cfg=cfg, deps=deps, jobs_dir=jobs_dir, cap_usd=cap_usd, max_output=max_output, first=first, second=second, models=models, via=via)
            except er.NoExamples as e:                                  # an item with no examples has nothing to read; the others go on
                if item is not None:
                    raise
                out.append({"job": job_id, "item": n, "skipped": str(e), "readings": [], "final": None, "billed_usd": 0.0, "stopped": None})
                continue
            out.append(s)
            if s["stopped"] and not str(s["stopped"]).startswith("both slots"):        # --all stops at any stop but "already read": a cap, a failed call, a refusal, an unusable reply
                break
        return out[0] if item is not None else {"job": job_id, "items": out}


def _item_numbers(job_id, jobs_dir):
    """The item numbers of the last turn of the PRD job (1..n), for --all."""
    data = rj.open_job(job_id, jobs_dir).data
    turns = [x for x in data.get("prd_turns") or [] if isinstance(x, dict)]
    n = turns[-1].get("items") if turns else None
    if data.get("kind") != "prd" or not (isinstance(n, int) and not isinstance(n, bool) and 0 < n <= ER_ITEMS_MAX):
        raise rj.Refused(f"job {job_id}: it is not a PRD job with a folder; nothing was started")
    return list(range(1, n + 1))


def _run(job_id, *, item, cfg, deps, jobs_dir, cap_usd, max_output, first, second, models, via):
    job = rj.open_job(job_id, jobs_dir)
    summary = {"job": job_id, "item": item, "readings": [], "final": None, "billed_usd": 0.0, "stopped": None, "instruction_sha256": er.INSTRUCTION_SHA256, "effort": {reader_id(n): EFFORT.get(n) or "provider default" for n in (first, second)},
               "template_sha256": er.TEMPLATE_SHA256,
               "note": "billed_usd is the total of this turn's ledger, not only this run; this ledger is not in the PRD card's cost and a terminal run is not in the chat's daily cap"}
    slot1, slot2, info = _slots(jobs_dir, job_id, item)
    ask, why = decide(slot1, slot2, first, second)
    if not ask:
        summary["stopped"] = why
        summary["final"] = er.status(jobs_dir, job_id, item)[0]
        return summary
    if why:
        summary["decided"] = why
    text, binfo = er.bundle(jobs_dir, job_id, item)
    plan = []
    for name in ask:
        cfg_n, ref = pt._prepare(cfg, name, cap_usd, max_output, EFFORT.get(name))
        plan.append((name, cfg_n, ref, tr.worst_usd(cfg_n, ref, len(er.READ_INSTRUCTION) + len(text), max_output)))
    msg = "\n".join([f"number reading of {job_id} item {item} by {', then '.join(reader_id(n) for n in ask)}" + (" (both read, whatever the first says)" if len(ask) == 2 else " (the other slot stands)") + f"; the readings are notes of the PRD job (examples_read_{binfo['turn']}.json)",
                     f"worst case per call up to ${max(p[3] for p in plan):.4f}; cap TOTAL for this turn's readings ${cap_usd:.2f}",
                     f"what leaves the machine: the request verbatim, the PRD, the issue and the repo documents ({', '.join(binfo['docs']) or 'none'}) go to the upstreams of the two models, private repositories included",
                     f"reasoning effort: " + ", ".join(f"{reader_id(n)} {EFFORT.get(n) or 'provider default'}" for n in ask) + f"; template {er.TEMPLATE_SHA256[:12]}; instruction {er.INSTRUCTION_SHA256[:12]}; ledger {job.dir / ledger_name(binfo['turn'])}"])
    with rj.live(deps, plan[0][1], [ROLE], msg):
        with job.lock():                                              # who started this reading, in the job log: written only once the run is confirmed
            job.note(deps, "examples_read_run", item=item, cap_usd=cap_usd, actor=rj.actor(via), **({"via": via} if via else {}))
        log = EventLog(job.dir / ledger_name(binfo["turn"]))
        for name, cfg_n, ref, worst in plan:
            caller = LLMCaller(cfg_n, ROLE, log, model=(models or {}).get(name))
            stop = False
            for step in (0, 1):                                       # a cut or non-JSON reply is asked ONCE more; every call has its own cap check and reservation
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
                    reply = caller.call([SystemMessage(er.READ_INSTRUCTION), HumanMessage(text)], res,
                                        meta={"node": "examples_reader", "task": f"{job_id}-{item}", "iteration": 1 if name == first else 2, "step": step})
                except (LLMCallFailed, ReservationExhausted) as e:
                    summary["readings"].append({"reader": reader_id(name), "usable": False, "why": f"call failed: {type(e).__name__}"})
                    summary["stopped"] = f"a call failed ({type(e).__name__}): stopped"
                    stop = True
                    break
                got = None
                if is_truncated(reply):
                    why_not = "the reply was cut at the output limit"
                else:
                    why_not = "the reply is not the asked JSON"
                    got = parse(tr.text_of(reply))
                if got is None:
                    summary["readings"].append({"reader": reader_id(name), "usable": False, "why": why_not, **({"retried": True} if step == 0 else {})})
                    if step == 0:
                        continue
                    summary["stopped"] = f"no usable reply from {reader_id(name)}: stopped"
                    stop = True
                    break
                verdict, sources, note = got
                try:
                    er.record(job_id, item, verdict, binfo["bundle_sha256"], reader_id(name), sources, note, deps=deps, jobs_dir=jobs_dir,
                              second=(name == second), kind="argus", instruction_sha256=er.INSTRUCTION_SHA256)
                except rj.Refused as e:                               # stale bundle, a source the bundle does not hold, an ok on the writer's text alone: the reading is not written
                    summary["readings"].append({"reader": reader_id(name), "usable": False, "why": f"not written: {str(e).split(': ', 1)[-1].split('; nothing')[0]}"})
                    summary["stopped"] = "a reading was refused by the note path: stopped"
                    stop = True
                    break
                summary["readings"].append({"reader": reader_id(name), "usable": True, "verdict": verdict})
                break
            if stop:
                break
        summary["billed_usd"] = reconcile_ledger(log.read())[1]["usd"]
    summary["final"] = er.status(jobs_dir, job_id, item)[0]
    return summary
