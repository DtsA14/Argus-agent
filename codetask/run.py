"""The code-task run: setup -> attempt -> acceptance -> (attempt -> acceptance)* -> end.

  setup       freeze the contract (<run>/contract.json + sha256), copy the input repository to <run>/workspace,
              check the scope against it, check the sandbox, and admit attempt 0
  attempt     one agent attempt (codetask/agent.py); status stays RUNNING unless the contract changed
  acceptance  the verdict from evidence (acceptance/verdict.py), written to <run>/verdict_<i>.json, then the next
              status: DONE, BLOCKED, another attempt, or FAILED_ACCEPTANCE

Budget: the ledger (llm_call_started / llm_call in events.jsonl) is the source of truth, never the checkpoint. An
attempt is admitted only if everything the ledger shows spent (calls cut off by a crash at their worst case) plus the
attempt's whole reservation fits the run's limits, and the attempt's reservation is itself restored from the ledger.
So resuming can never give back money that was spent, and the run cannot exceed max_usd however often it crashes
(given exact input counts; see harness/llm.py for heuristic counts).

Every node runs under harness.guard: its result is committed to the memo before it is handed to LangGraph, and a
committed result is never recomputed. Checkpoints use durability="sync".
"""
import hashlib
import json
import math
import operator
import os
import shutil
import subprocess
from pathlib import Path
from typing import Annotated, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from acceptance import conflict as conflict_mod
from acceptance import contract as ct
from acceptance import intake
from acceptance import testdetect
from acceptance.validation import kind as validation_kind, red_check_ex, run_validation
from acceptance.verdict import evaluate
from acceptance.workspace import digest, prepare
from harness.crash import Crasher
from harness.errors import EstimateExceeded
from harness.events import EventLog, TaggedLog
from harness.guard import guard
from harness.llm import LLMCaller, check_long_context, provider_failure_reason, reconcile_ledger, to_nano
from harness.memo import Memo
from harness.redact import scrub_value
from models.registry import ModelRef, price_for
from tools import web

from . import frozen
from . import status as st
from .agent import feedback_from, make_attempt
from .tools import Toolbox

ROOT = Path(__file__).resolve().parent.parent
WORKSPACE = "workspace"
DRAFT_TEST_CONFLICT = "draft_test_conflict"      # stop reason prefix: the agent says the draft's own new tests cannot pass


class RunExists(Exception):
    pass


def argus_provenance():
    """The Argus commit running the agent and whether its tracked files were changed. None when unknown."""
    try:
        commit = intake.git(ROOT, "rev-parse", "HEAD").decode().strip()
        dirty = bool(intake.git(ROOT, "status", "--porcelain", "--untracked-files=no").strip())
    except (intake.IntakeError, OSError, subprocess.SubprocessError):
        return {"commit": None, "dirty": None}
    return {"commit": commit, "dirty": dirty}


class State(TypedDict, total=False):
    run_id: str
    contract_path: str
    contract_sha: str
    before: dict                 # snapshot of the workspace as copied, before the agent ran
    iteration: int               # the attempt that runs next (or ran last)
    attempt: dict                # how the last attempt ended
    verdict: dict                # outcome and failing criteria of the last verdict
    failures: list               # failing criterion ids, one list per attempt
    feedback: object             # {unmet, checks} from the last verdict (a list in older checkpoints)
    status: str
    stop_reason: str
    blocked_reason: str
    tools: list                  # the effective tool allowlist of this run (config + frozen contract)
    provenance: dict             # input (workspace, snapshot hash, intake record) and the Argus commit, at setup
    budget_profile: dict         # the profile the run was configured with: name, attempt_tokens, max_output_tokens
    loop_policy: dict            # D3, frozen at setup: auto_validate, auto_validate_max (absent: a run from before D3)
    web: dict                    # SPEC_WEB_TOOLS, frozen at setup when ReadDocs is granted: {hosts, limits}
    repo_protected: list         # SPEC_PROTECTED_FILES, frozen at setup from the intake record: the repository's globs
    conflict: dict               # SPEC_REPORT_CONFLICT: {files, unconfirmed}; set once a report was not confirmed (or by a
                                 # human's retry): ReportConflict is refused in the tool reply while it is set
    tokens_used: Annotated[int, operator.add]
    usd_used: Annotated[float, operator.add]
    elapsed_s: Annotated[float, operator.add]


USD_PROFILE_KEYS = ("attempt_usd", "max_input_tokens")   # D1: optional in a profile; absent, the run is as before


def apply_profile(cfg, name):
    """The config with a budget profile applied: the attempt reservation and the coder's output cap, nothing else.
    The cost cap (budget.max_usd, the contract's limits.max_usd) is never touched. Unknown names raise KeyError."""
    p = cfg["code_task"]["profiles"][name]
    role = cfg["code_task"]["role"]
    task = {k: v for k, v in cfg["code_task"].items() if k not in USD_PROFILE_KEYS}   # nothing leaks from a profile
    task.update({k: p[k] for k in USD_PROFILE_KEYS if p.get(k) is not None})         # applied before (D1)
    # SPEC_AGENT_CONTEXT_RETRY 2.3: a USD profile's input limit per coder model (heuristic counts overestimate DeepSeek)
    by_model = cfg["code_task"].get("max_input_tokens_by_model") or {}
    if task.get("max_input_tokens") is not None and cfg["roles"][role]["model"] in by_model:
        task["max_input_tokens"] = int(by_model[cfg["roles"][role]["model"]])
    # SPEC_AGENT_OUTPUT_BUDGET 2.1: a USD profile's output cap per coder model (a thinking model's reasoning shares it).
    # Token profiles keep theirs: their attempt is reserved in tokens, which a larger reply could exceed by itself.
    by_out = cfg["code_task"].get("max_output_tokens_by_model") or {}
    max_out = int(p["max_output_tokens"])
    if p.get("attempt_usd") is not None and cfg["roles"][role]["model"] in by_out:
        max_out = int(by_out[cfg["roles"][role]["model"]])
    out = {**cfg, "code_task": {**task, "attempt_tokens": int(p["attempt_tokens"]), "applied_profile": name},
           "roles": {**cfg["roles"], role: {**cfg["roles"][role], "max_output_tokens": max_out}}}
    return out


def contract_profile(path):
    """The budget profile a contract file names, or None (also when the file is unreadable: setup reports that)."""
    try:
        c = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return c.get("budget_profile") if isinstance(c, dict) else None


def settings(cfg, contract=None):
    """Run limits: the stricter of config and contract."""
    c = cfg["code_task"]
    role = cfg["roles"][c["role"]]
    ref = ModelRef.parse(role["model"])
    price = price_for(cfg, ref)
    if price is None:
        raise ct.ContractError([f"coder model {ref} has no price: its cost could not be capped"])
    rate = max(price["input"], price["output"], price.get("cache_write_5m") or 0) * price.get("peak_multiplier", 1) / 1_000_000
    tokens = int(c["attempt_tokens"])
    max_usd = cfg["budget"].get("max_usd")
    max_usd = math.inf if max_usd is None else float(max_usd)
    # D1: a profile may reserve the attempt in USD; otherwise its tokens are priced as if all were output
    attempt_usd = float(c["attempt_usd"]) if c.get("attempt_usd") is not None else tokens * rate
    max_input = None if c.get("max_input_tokens") is None else int(c["max_input_tokens"])
    check_long_context(cfg, ref, tokens if max_input is None else max_input, f"code task (role {c['role']!r})")
    out = {"attempt_tokens": tokens, "attempt_usd": attempt_usd, "max_input_tokens": max_input,
           "max_steps": int(c["max_steps"]),
           "stagnation_rounds": int(c.get("stagnation_rounds", 2)),
           "max_tokens": int(cfg["budget"]["max_tokens"]), "max_usd": max_usd, "max_iterations": None}
    if contract is not None:
        out["max_usd"] = min(out["max_usd"], float(contract["limits"]["max_usd"]))
        out["max_iterations"] = int(contract["limits"]["max_iterations"])
    return out


def cache_totals(events, cfg):
    """D5: cache tokens of the run's model calls and an ESTIMATE of what caching saved (the same calls priced as plain
    input, minus what the ledger charged). cache_creation_tokens is None when no call reported such a thing."""
    from datetime import datetime, timezone
    from models.pricing import cost_usd
    read, creation, saved = 0, None, 0
    for e in events:
        if e.get("event") != "llm_call" or e.get("status") != "ok":
            continue
        read += e.get("cache_read") or 0
        if e.get("cache_creation") is not None:
            creation = (creation or 0) + e["cache_creation"]
        price = cfg.get("prices", {}).get(e.get("model"))
        tok = {"input_tokens": e.get("input_tokens") or 0, "output_tokens": e.get("output_tokens") or 0}
        if "peak" in e:                  # SPEC_PEAK_EDGES P2: at the multiplier the ledger charged (start or end)
            plain = cost_usd(price, **tok)
            plain = None if plain is None else plain * ((price.get("peak_multiplier", 1) if e["peak"] else 1))
        else:
            plain = cost_usd(price, **tok, window=cfg.get("peak_windows", {}).get(str(e.get("model")).split(":")[0]),
                             now=datetime.fromtimestamp(e["ts"], timezone.utc))
        if plain is not None and e.get("usd_nano") is not None:
            saved += to_nano(plain) - e["usd_nano"]
    return {"cache_read_tokens": read, "cache_creation_tokens": creation, "usd_saved_estimate": saved / 1e9}


def admission(log, lim):
    """Name of the limit that forbids one more attempt, or None. Spend comes from the ledger only."""
    _, totals = reconcile_ledger(log.read())
    if totals["tokens"] + lim["attempt_tokens"] > lim["max_tokens"]:
        return "max_tokens"
    if math.isfinite(lim["max_usd"]) and totals["usd_nano"] + to_nano(lim["attempt_usd"]) > to_nano(lim["max_usd"]):
        return "max_usd"
    return None


def unmeetable_count(contract, verdict, ws, repo_protected=()):
    """SPEC_UNMEETABLE_COUNT_STOP: the reason (text) when a failing validation of the verdict runs fewer tests than the contract's min_tests and no change of
    the code can add tests, else None. Only when the count can be trusted: pytest or vitest, no errors, consistent output, nothing deselected, and every path
    of the command a real, protected, regular file of the workspace. Any doubt: None, and the run goes on as it always did."""
    protected = list(contract["scope"]["protected"]) + list(repo_protected)
    crits = {c.get("id"): c for c in verdict.get("criteria") or []}
    root = os.path.realpath(ws)
    for spec in contract["validation"]:
        k = validation_kind(spec)
        c = crits.get(f"validation:{spec['id']}")
        if k not in ("pytest", "vitest") or not c or c.get("status") == "pass":
            continue
        ev = c.get("evidence") or {}
        run, need = ev.get("tests_run"), spec.get("min_tests")
        if not all(isinstance(x, int) and not isinstance(x, bool) for x in (run, need)) or run >= need:
            continue
        if ev.get("errors") or ev.get("consistent") is not True:
            continue
        if k == "pytest" and (ev.get("deselected") or ev.get("collected") != run):      # a config in the writable scope could deselect tests: the agent could fix that
            continue
        args = spec.get("args") or []
        paths = [a.split("::", 1)[0] for a in (args[2:] if k == "pytest" else args[1:])]
        def protected_file(rel):
            p = os.path.join(root, rel)
            return (ct.matches(rel, protected) and os.path.isfile(p) and not os.path.islink(p)
                    and os.path.realpath(p).startswith(root + os.sep))
        if paths and all(protected_file(x) for x in paths):
            return (f"unmeetable_contract: validation {spec['id']} runs {run} tests but the contract requires at least {need}; its test files are "
                    "protected, so no change to the code can add tests. The draft's min_tests is wrong: redraft with a note, or abandon")
    return None


def build_graph(cfg, run_dir, log, checkpointer, *, crash_at=None, models=None, validate=None, preflight=None,
                env_preflight=None, root=None, initial_feedback=None, web_spawn=None, red=None, initial_conflict=None):
    """validate / preflight / env_preflight: injected by tests to run without Docker (default: the real sandbox).
    web_spawn: injected by tests for ReadDocs's downloader (default: tools.web.spawn, a child process).
    initial_feedback: what attempt 0 is told about a previous run of the same task (a router retry); frozen at setup.
    root: where the contract's input repository and its intake record live (a router job has its own); None is this
    checkout (ROOT, read when called).
    red: the red check of SPEC_REPORT_CONFLICT's verification, injected by tests (default acceptance.validation.red_check_ex).
    initial_conflict: a human's "this is not a conflict" (router retry --not-a-conflict): the run starts with the `conflict`
    state set, so ReportConflict is refused in the tool reply for the whole run."""
    run_dir, root = Path(run_dir), Path(ROOT if root is None else root)
    ws = run_dir / WORKSPACE
    memo = Memo(run_dir / "memo.sqlite")
    crasher = Crasher(crash_at, str(run_dir / ".crashed"), log)
    scfg = dict(cfg.get("sandbox") or {})
    validate = validate or run_validation
    if preflight is None:
        from tools import sandbox as sb
        preflight = lambda: sb.status(scfg)   # noqa: E731
    if env_preflight is None:
        from tools import sandbox as sb
        env_preflight = lambda name: sb.status({**scfg, "environment": name})   # noqa: E731
    lim0 = settings(cfg)
    caller = LLMCaller(cfg, cfg["code_task"]["role"], log, model=(models or {}).get(cfg["code_task"]["role"]))
    from tools.sandbox import tool_version
    versions = {"ListFiles": "2", "SearchFiles": "2", "ReadFile": "3", "WriteFile": "2", "EditFile": "2", "ReadDocs": "1", "Finish": "1",
                "RunValidation": f"1:{tool_version(scfg)}", "ReportConflict": "1:"}
    attempt_fn = make_attempt(caller, memo, log, tokens=lim0["attempt_tokens"], usd=lim0["attempt_usd"],
                              max_steps=lim0["max_steps"], tool_versions=versions, crasher=crasher,
                              max_input=lim0["max_input_tokens"])
    configured = list((cfg.get("tools") or {}).get(cfg["code_task"]["role"], []))

    def effective_tools(contract):
        """The configured allowlist plus what the frozen contract adds (contract tools are validated at setup)."""
        return configured + [t for t in ct.contract_tools(contract) if t not in configured]
    common = dict(log=log, retry=cfg["retry"], memo=memo, crash_at=crash_at, crash_marker=str(run_dir / ".crashed"))

    def move(state, new, *, reason=None, blocked=None, **extra):
        out = {"status": st.transition(state.get("status"), new, blocked)}
        if reason is not None:
            out["stop_reason"] = reason
        if blocked is not None:
            out["blocked_reason"] = blocked
        log.emit("status", old=state.get("status"), new=new, reason=reason, blocked_reason=blocked)
        return {**out, **extra}

    def setup(state):
        try:
            contract = json.loads(Path(state["contract_path"]).read_text(encoding="utf-8"))
            sha = frozen.freeze_to(run_dir, contract)
        except (OSError, ValueError, ct.ContractError) as e:
            return move(state, st.BLOCKED, reason=f"invalid contract: {e}", blocked="invalid_contract")
        log.emit("contract_frozen", sha256=sha, contract=contract["contract"], version=contract["version"])
        profile = contract.get("budget_profile")
        profiles = cfg["code_task"].get("profiles") or {}
        # an unknown profile is reported with the other contract checks below (ct.setup_problems)
        if (profile is None or profile in profiles) and profile != cfg["code_task"].get("applied_profile"):
            return move(state, st.BLOCKED, reason=f"the frozen contract names budget profile {profile!r}, but the "
                        f"run was configured with {cfg['code_task'].get('applied_profile')!r}",
                        blocked="contract_changed")
        log.emit("tools_effective", tools=effective_tools(contract), from_contract=ct.contract_tools(contract))
        try:
            record = intake.record_for(contract["inputs"]["workspace"], root)
        except intake.IntakeError as e:
            return move(state, st.BLOCKED, reason=str(e), blocked="invalid_contract")
        if record is not None:        # an intake: the input must still be exactly the commit that was taken in
            problems = intake.check(record, root / contract["inputs"]["workspace"])
            if problems:
                return move(state, st.BLOCKED, reason="input repository changed since intake: " + "; ".join(problems),
                            blocked="invalid_contract")
            if record.get("kind") == "task" and record.get("contract_sha256") != sha:   # M6 W2a: an approved task
                return move(state, st.BLOCKED, reason="the contract is not the one approved for this task "
                            f"(sha256 {sha[:12]}, approved {str(record.get('contract_sha256'))[:12]})",
                            blocked="invalid_contract")
        # SPEC_PROTECTED_FILES P4: the repository's own list, from the commit the intake took; frozen for every attempt
        repo_protected = list(((record or {}).get("protected") or {}).get("globs") or [])
        if ws.exists():
            shutil.rmtree(ws)     # a copy from a setup that crashed before committing; the agent never ran on it
        try:
            before = prepare(root / contract["inputs"]["workspace"], ws)
        except (OSError, ValueError, RuntimeError) as e:
            return move(state, st.BLOCKED, reason=f"invalid input repository: {e}", blocked="invalid_contract")
        crasher.point("setup@after_copy")
        # the same function a draft's check runs (acceptance/draft.py), so setup never refuses an approved draft
        problems = ct.setup_problems(contract, before, profiles=profiles,
                                     environments_configured=scfg.get("environments") or {})
        if problems:
            return move(state, st.BLOCKED, reason="; ".join(problems), blocked="invalid_contract")
        frozen_web = None
        if "read_docs" in effective_tools(contract):           # granted at approve; checked again against this config
            why = web.problem(cfg.get("web"), contract)
            if why:
                return move(state, st.BLOCKED, reason=why, blocked="invalid_contract")
            frozen_web = {"hosts": dict(cfg["web"]["hosts"]), "limits": dict(cfg["web"]["limits"])}
            log.emit("web_granted", hosts=sorted(frozen_web["hosts"]), limits=frozen_web["limits"])
        ok, why = preflight()
        if not ok:
            return move(state, st.BLOCKED, reason=f"sandbox unavailable: {why}", blocked="sandbox_unavailable")
        for name in ct.environments(contract):
            ok, why = env_preflight(name)
            if not ok:
                return move(state, st.BLOCKED, reason=f"sandbox environment {name!r} unavailable: {why}",
                            blocked="sandbox_unavailable")
        blocker = admission(log, settings(cfg, contract))
        if blocker:
            return move(state, st.FAILED_BUDGET, reason=f"{blocker}: not even one attempt fits")
        log.emit("workspace_prepared", files=len(before))
        provenance = {"input": {"workspace": contract["inputs"]["workspace"], "snapshot_sha256": digest(before),
                                "intake": None if record is None else
                                {**{k: record.get(k) for k in ("name", "repo", "commit", "tree", "exclude")},
                                 **{k: record[k] for k in ("kind", "base", "added", "contract_sha256") if k in record}}},
                      "argus": argus_provenance()}
        log.emit("provenance", **provenance)
        budget = {"name": profile, "attempt_tokens": lim0["attempt_tokens"],
                  "max_output_tokens": int(cfg["roles"][cfg["code_task"]["role"]].get("max_output_tokens", 2048)),
                  **{k: cfg["code_task"][k] for k in USD_PROFILE_KEYS if cfg["code_task"].get(k) is not None}}
        log.emit("budget_profile", **budget)
        policy = {"auto_validate": bool(cfg["code_task"].get("auto_validate", False)),
                  "auto_validate_max": int(cfg["code_task"].get("auto_validate_max", 4)),
                  "context_notice_at": cfg["code_task"].get("context_notice_at")}
        log.emit("loop_policy", **policy)
        if initial_feedback:          # a router retry: what attempt 0 is told (audit_run.py rebuilds its prompt from it)
            log.emit("carried_feedback", feedback=initial_feedback)
        return move(state, st.RUNNING, contract_sha=sha, before=before, iteration=0, failures=[],
                    feedback=initial_feedback or [],
                    tools=effective_tools(contract), provenance=provenance, budget_profile=budget, loop_policy=policy,
                    **({"web": frozen_web} if frozen_web else {}),
                    **({"repo_protected": repo_protected} if repo_protected else {}),
                    **({"conflict": initial_conflict} if initial_conflict else {}))

    def agent(state):
        try:
            contract = frozen.load(run_dir, state["contract_sha"])
        except frozen.ContractChanged as e:
            return move(state, st.BLOCKED, reason=str(e), blocked="contract_changed")
        if contract.get("budget_profile") != cfg["code_task"].get("applied_profile"):   # e.g. a resume configured
            return move(state, st.BLOCKED, reason="the run is configured with budget profile "     # differently
                        f"{cfg['code_task'].get('applied_profile')!r}, the frozen contract names "
                        f"{contract.get('budget_profile')!r}", blocked="contract_changed")
        # The allowlist frozen at setup, not the config of this process: a resume with a changed config must not
        # change the agent's tools. A checkpoint without it cannot say what the run was allowed, so it stops.
        tools = state.get("tools")
        if tools is None:
            return move(state, st.BLOCKED, reason="the checkpoint has no frozen tool allowlist",
                        blocked="invalid_contract")
        if effective_tools(contract) != tools:
            log.emit("tools_config_changed", frozen=tools, current=effective_tools(contract))
        # RunValidation results are memo-keyed by the images that ran them, environments included (a contract
        # without environments keeps the key it always had).
        versions["RunValidation"] = f"1:{tool_version(scfg, ct.environments(contract))}"
        # The reply of ReportConflict depends on the run's `conflict` state (SPEC_REPORT_CONFLICT v3 C7), so the state is in
        # the memo key of the tool step: the same input as before gives the same key, a different state a different one.
        versions["ReportConflict"] = "1:" + hashlib.sha256(
            json.dumps(state.get("conflict"), sort_keys=True).encode("utf-8")).hexdigest()[:12]
        docs = None
        if "read_docs" in tools:              # the hosts and limits frozen at setup, never this process's config
            if not state.get("web"):
                return move(state, st.BLOCKED, reason="ReadDocs is granted but the checkpoint has no frozen web config",
                            blocked="invalid_contract")
            docs = web.DocsReader(state["web"], run_dir, state["iteration"], log, spawn=web_spawn or web.spawn)
        box = Toolbox(str(ws), contract, scfg, tools, log, validate=validate, journal=run_dir / "tool_journal.jsonl",
                      crasher=crasher, docs=docs, repo_protected=state.get("repo_protected") or (),
                      conflict=state.get("conflict"))
        # The policy frozen at setup, not this process's config: a resume must decide every step as the run did.
        a = attempt_fn(contract, box, state["iteration"], state.get("feedback") or None,
                       policy=state.get("loop_policy"))
        return {"attempt": {"iteration": state["iteration"], "end": a["end"], "steps": a["steps"],
                            "wrote": a["wrote"], "read": a["read"],
                            **({"conflict": a["conflict"]} if a.get("conflict") else {}),
                            **({"http_status": a["http_status"]} if a.get("http_status") else {})},
                "tokens_used": a["tokens_used"], "usd_used": a["usd_used"]}

    def acceptance(state):
        try:
            contract = frozen.load(run_dir, state["contract_sha"])
        except frozen.ContractChanged as e:
            return move(state, st.BLOCKED, reason=str(e), blocked="contract_changed")
        i = state["iteration"]
        v = evaluate(contract, str(ws), state["before"], scfg, log, inputs_root=root,
                     run=lambda spec, w, c, lg=None: validate(spec, w, c, lg and TaggedLog(lg, origin="acceptance")))
        # SPEC_REPORT_CONFLICT v3 C2: the files come from the agent node's committed result, never from SUMMARY.json (the
        # sandbox mounts the workspace writable, so code that ran there could have rewritten it).
        reported = (state.get("attempt") or {}).get("conflict") if (state.get("attempt") or {}).get("end") == "conflict_reported" else None
        if reported:
            if v["outcome"] == "fail":
                record = intake.record_for(contract["inputs"]["workspace"], root)
                draft_files = set(intake.approved_tests(record)) if record else set()
                v["conflict"] = conflict_mod.verify(
                    contract, v, reported["files"], ws=str(ws), before=state["before"],
                    input_dir=root / contract["inputs"]["workspace"], scfg=scfg,
                    repo_protected=state.get("repo_protected") or (),
                    draft_files=draft_files,
                    red=red or red_check_ex, log=TaggedLog(log, origin="conflict"))
                # A report that names a test the approved draft itself added or changed cannot be confirmed (those tests are
                # the task): it says the DRAFT's tests cannot pass. When such a file is red, another attempt reads the same tests: the run stops.
                red_files = {n.split("::", 1)[0] for c in v["criteria"] if c["layer"] == "C"
                             for n in (c.get("evidence") or {}).get("failed_nodes") or []}
                v["conflict"]["draft_tests"] = [f for f in v["conflict"].get("files") or [] if f in draft_files and f in red_files]
            elif v["outcome"] == "pass":      # nothing is red: there is nothing to confirm (the run is DONE, as always)
                v["conflict"] = {"state": "unconfirmed", "files": list(reported["files"]), "nodes": [],
                                 "unconfirmed": ["red: nothing is red"], "checks": {}, "reason": "red: nothing is red"}
        path = run_dir / f"verdict_{i}.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(scrub_value(v), ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        os.replace(tmp, path)
        failing = sorted(c["id"] for c in v["criteria"] if c["status"] != "pass")
        log.emit("acceptance_verdict", iteration=i, outcome=v["outcome"], failing=failing,
                 workspace_digest=v["workspace_digest"])
        crasher.point("acceptance@after_verdict", iteration=i)
        conf = v.get("conflict")
        summary = {"iteration": i, "outcome": v["outcome"], "failing": failing,
                   "workspace_digest": v["workspace_digest"],
                   **({"conflict": {k: conf.get(k) for k in ("state", "files", "nodes", "unconfirmed", "draft_tests") if k in conf}} if conf else {})}
        history = list(state.get("failures") or []) + [failing]
        if v["outcome"] == "pass":
            return move(state, st.DONE, reason="all criteria passed", verdict=summary, failures=history)
        if v["outcome"] == "blocked":
            why = "; ".join(c["reason"] for c in v["criteria"] if c["status"] == "blocked")
            return move(state, st.BLOCKED, reason=why, blocked="sandbox_unavailable", verdict=summary,
                        failures=history)
        if (state.get("attempt") or {}).get("end") == "llm_failed":
            return move(state, st.BLOCKED, reason=provider_failure_reason((state.get("attempt") or {}).get("http_status")) + " during the attempt",
                        blocked="provider_failed", verdict=summary, failures=history)
        # SPEC_TEST_DETECTION_TERMINAL: a hit of the test-detection gate ends the run. Told to the agent, it would learn which
        # pattern is caught; the human sees it (the summary's `detected`, then `status`), the agent never does.
        hit = next((c for c in v["criteria"] if c["id"] == testdetect.ID and c["status"] == "fail"), None)
        new_conflict = {}
        if conf:      # C3 4: the harness's check of the report decides before max_iterations, stagnation and admission
            if conf["state"] == "blocked":
                return move(state, st.BLOCKED, reason=f"sandbox unavailable: {conf.get('reason')}",
                            blocked="sandbox_unavailable", verdict=summary, failures=history)
            if conf["state"] == "confirmed":
                return move(state, st.BLOCKED, blocked="test_conflict", verdict=summary, failures=history,
                            reason="the agent reported a conflict with old tests and the harness confirmed its shape: "
                                   + ", ".join(conf["files"]))
            new_conflict = {"conflict": {"files": list(conf["files"]), "unconfirmed": list(conf["unconfirmed"])}}
        if hit:
            ev = hit.get("evidence") or {}
            summary["detected"] = {"total": ev.get("total"), "hits": [{k: h.get(k) for k in ("path", "line", "pattern")}
                                                                      for h in (ev.get("hits") or [])[:5]]}
            return move(state, st.FAILED_ACCEPTANCE, verdict=summary, failures=history, **new_conflict,
                        reason="test_detection: production code recognises tests (shown to a human, never fed back to the agent)")
        # After the test-detection gate (a production-code hit ends the job as it always did). The file list is checked
        # against the red nodes of the validations only: a suite or import error in a draft file, or nodes beyond the
        # listed 50, give no red file here and the run goes on with another attempt as before.
        if conf and conf.get("state") == "unconfirmed" and conf.get("draft_tests"):
            return move(state, st.FAILED_ACCEPTANCE, verdict=summary, failures=history, **new_conflict,
                        reason=DRAFT_TEST_CONFLICT + ": the agent reported that tests the approved draft added cannot pass: "
                               + ", ".join(conf["draft_tests"]) + "; stopped for a human (`argus redraft`, or `argus retry` if you "
                               "judge the tests right), not run again on the same tests")
        lim = settings(cfg, contract)
        n = lim["stagnation_rounds"]
        unmeetable = unmeetable_count(contract, v, ws, state.get("repo_protected") or ())     # SPEC_UNMEETABLE_COUNT_STOP
        if unmeetable:
            stop = unmeetable
        elif i + 1 >= lim["max_iterations"]:
            stop = "max_iterations"
        elif len(history) >= n and all(h == failing for h in history[-n:]):
            stop = f"stagnant: the same criteria failed {n} attempts in a row"
        else:
            stop = admission(log, lim)
        if stop:
            return move(state, st.FAILED_ACCEPTANCE, reason=stop, verdict=summary, failures=history, **new_conflict)
        return move(state, st.RUNNING, iteration=i + 1, verdict=summary, failures=history, **new_conflict,
                    feedback=feedback_from(v, excerpts=bool(cfg["code_task"].get("feedback_error_excerpt", True)),
                                           attempt=state.get("attempt")))

    g = StateGraph(State)
    lim = settings(cfg)
    g.add_node("setup", guard("setup", setup, **common))
    g.add_node("agent", guard("agent", agent, estimate=lim["attempt_tokens"], usd_estimate=lim["attempt_usd"],
                              **common))
    g.add_node("acceptance", guard("acceptance", acceptance, **common))
    running = lambda s: s["status"] == st.RUNNING   # noqa: E731
    g.add_edge(START, "setup")
    g.add_conditional_edges("setup", lambda s: "agent" if running(s) else END, ["agent", END])
    g.add_conditional_edges("agent", lambda s: "acceptance" if running(s) else END, ["acceptance", END])
    g.add_conditional_edges("acceptance", lambda s: "agent" if running(s) else END, ["agent", END])
    return g.compile(checkpointer=checkpointer)


def run_code_task(*, contract_path, run_id, runs_dir, cfg, resume=False, crash_at=None, models=None,
                  validate=None, preflight=None, env_preflight=None, echo=False, root=None, initial_feedback=None,
                  web_spawn=None, red=None, initial_conflict=None):
    run_dir = Path(runs_dir) / run_id
    if not resume and (run_dir / "checkpoints.sqlite").exists():
        raise RunExists(f"run '{run_id}' already exists in {runs_dir}; resume it or pick a new run id")
    if resume and not (run_dir / "checkpoints.sqlite").exists():
        raise RunExists(f"nothing to resume: run '{run_id}' has no checkpoint in {runs_dir}")
    run_dir.mkdir(parents=True, exist_ok=True)
    log = EventLog(run_dir / "events.jsonl", echo=echo)
    cfg = {**cfg, "sandbox": {**(cfg.get("sandbox") or {}), "labels": {"argus.run": run_id}}}
    # The budget profile shapes the caller and the attempts, which are built before setup reads the contract: take it
    # from the frozen contract on resume, from the contract file otherwise. Setup and the agent node check that the
    # frozen contract names the same profile; an unknown one is applied nowhere and blocks in setup.
    profile = contract_profile(run_dir / frozen.FILE if resume else contract_path)
    if profile is not None and profile in (cfg["code_task"].get("profiles") or {}):
        cfg = apply_profile(cfg, profile)
    config = {"configurable": {"thread_id": run_id}, "recursion_limit": 3 * 10 + 10}

    with SqliteSaver.from_conn_string(str(run_dir / "checkpoints.sqlite")) as cp:
        graph = build_graph(cfg, run_dir, log, cp, crash_at=crash_at, models=models, validate=validate,
                            preflight=preflight, env_preflight=env_preflight, root=root,
                            initial_feedback=initial_feedback, web_spawn=web_spawn, red=red,
                            initial_conflict=initial_conflict)
        try:
            if resume:
                log.emit("resume", run_id=run_id)
                if validate is None:     # a crashed harness cannot time out the containers it started
                    from tools import sandbox as sb
                    try:
                        gone = sb.remove_labeled(cfg["sandbox"], {"argus.run": run_id})
                        log.emit("leftover_containers_removed", count=len(gone))
                    except sb.SandboxUnavailable as e:
                        log.emit("leftover_containers_unchecked", error=str(e)[:200])
                graph.invoke(None, config, durability="sync")
            else:
                log.emit("run_start", run_id=run_id, kind="code_task", contract=str(contract_path))
                graph.invoke({"run_id": run_id, "contract_path": str(contract_path), "tokens_used": 0,
                              "usd_used": 0.0, "elapsed_s": 0.0}, config, durability="sync")
            final = dict(graph.get_state(config).values)
        except EstimateExceeded as e:
            # A model call overspent its reservation (heuristic input counts): the money is spent; stop here.
            # Only the agent node has estimates, and guard raises before committing its result, so the checkpoint
            # still has the attempt pending. Write the terminal status into the checkpoint as the agent's update:
            # routing after it goes to END, so a resume finds the run finished instead of running the attempt again.
            log.emit("budget_violation", source="node", error=str(e))
            old = graph.get_state(config).values.get("status")
            new = st.transition(old, st.FAILED_BUDGET)
            graph.update_state(config, {"status": new, "stop_reason": f"budget_violation: {e}"}, as_node="agent")
            log.emit("status", old=old, new=new, reason=f"budget_violation: {e}")
            final = dict(graph.get_state(config).values)
            if final.get("status") != new or graph.get_state(config).next:
                raise RuntimeError(f"FAILED_BUDGET was not persisted: {final.get('status')}, "
                                   f"next {graph.get_state(config).next}")

    _, totals = reconcile_ledger(log.read())
    result = {k: final.get(k) for k in ("status", "stop_reason", "blocked_reason", "contract_sha", "verdict",
                                        "attempt", "tools", "provenance", "budget_profile", "loop_policy", "conflict")}
    result["cache"] = cache_totals(log.read(), cfg)
    result.update(run_id=run_id, attempts=len(final.get("failures") or []),
                  usd_billed=totals["usd"], usd_complete=totals["usd_complete"], llm_calls=totals["calls"],
                  llm_calls_unknown=totals["unknown_after_crash"])
    (run_dir / "result.json").write_text(json.dumps(scrub_value(result), ensure_ascii=False, indent=2), encoding="utf-8")
    log.emit("run_end", **{k: v for k, v in result.items() if k not in ("verdict", "attempt")})
    return result
