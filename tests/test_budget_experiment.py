"""The budget experiment (docs/reviews/DESIGN_BUDGET_45K.md): the two arms differ only in attempt_tokens, the contract
copies only in their id and run cap, and the harness's own admission gives both arms the same attempts except in the
pathological case the design names."""
import copy
import json
import tempfile
from pathlib import Path

import pytest
import yaml

from evals import runner as ev

ROOT = Path(__file__).resolve().parent.parent
EXP = ROOT / "evals" / "budget_v1"
NANO = 1_000_000_000


def config(name):
    return yaml.safe_load((EXP / f"config_{name}.yaml").read_text(encoding="utf-8"))


def without(c, *paths):
    c = copy.deepcopy(c)
    for section, key in paths:
        del c[section][key]
    return c


def test_the_arms_differ_from_config_yaml_only_in_attempt_tokens_and_the_run_cap():
    base = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    # Keys added to config.yaml after the experiment ran; the arms' configs are kept as they were run.
    # sandbox.environments: M6 W1 (named sandbox environments, unused by these arms' contracts).
    del base["sandbox"]["environments"]
    del base["code_task"]["profiles"]          # M6 W5 (budget profiles, unused by these arms' contracts)
    del base["code_task"]["feedback_error_excerpt"]   # D2 (the arms ran before it; absent means on if they are re-run)
    del base["code_task"]["auto_validate"]            # D3 (the arms ran before it; absent means off, as they ran)
    del base["code_task"]["auto_validate_max"]
    del base["code_task"]["context_notice_at"]         # SPEC_AGENT_CONTEXT_RETRY (absent means off, as they ran)
    del base["code_task"]["max_input_tokens_by_model"]  # (only for profiles with max_input_tokens; these arms had none)
    del base["code_task"]["max_output_tokens_by_model"]  # SPEC_AGENT_OUTPUT_BUDGET (only USD profiles; these arms had none)
    base["tools"]["coder"] = [t for t in base["tools"]["coder"] if t != "report_conflict"]   # SPEC_REPORT_CONFLICT (the arms ran before it)
    del base["drafter"], base["roles"]["drafter"], base["tools"]["drafter"]   # W2b (a role and section they never used)
    del base["router"]                                                      # router v0 (never used by these arms)
    del base["gateway_models"], base["gateway"], base["providers"]["openrouter"]   # SPEC_GATEWAY_PROVIDER (never used)
    for role in ("free_planner", "free_worker", "free_checker", "or_deepseek", "or_deepseek_checker"):        # its research roles (PR 2)
        del base["roles"][role]
    for model in [m for m in base["prices"] if m.startswith("openrouter:")]:
        del base["prices"][model]
    del base["providers"]["gemini"]                                                  # SPEC_GEMINI_NATIVE_PROVIDER (never used by these arms)
    for model in [m for m in base["prices"] if m.startswith("gemini:")]:
        del base["prices"][model]
    del base["web"]                       # SPEC_WEB_TOOLS (ReadDocs; granted only at approve, never to these arms)
    del base["research"], base["roles"]["researcher"], base["tools"]["researcher"]   # SPEC_RESEARCH_STAGE (never used)
    del base["research_job"]              # SPEC_RESEARCH_JOB (argus research, never used by these arms)
    del base["web_research"]              # SPEC_RESEARCH_JOB (paid DeepSeek Search/Fetch, never used by these arms)
    del base["code_judge"], base["roles"]["code_judge"]   # SPEC_JUDGE (argus judge, never used by these arms)
    del base["issue_writer"], base["roles"]["issue_writer"], base["tools"]["issue_writer"]   # SPEC_ISSUE_WRITER (never used)
    del base["roles"]["issue_writer_flash"], base["tools"]["issue_writer_flash"]            # SPEC_ISSUE_WRITER_FLASH (the issue writer's own role, never used)
    del base["roles"]["prd_writer_flash"], base["tools"]["prd_writer_flash"]                # SPEC_PRD_LIMITS_36K (the PRD writer's own role, never used)
    del base["project_research"], base["roles"]["project_reader"], base["tools"]["project_reader"]   # SPEC_PROJECT_RESEARCH (F67, never used by these arms)
    del base["prd_writer"]                # SPEC_PRD_WRITER 5 (the PRD writer's limits, never used by these arms)
    del base["control"]                   # SPEC_ISSUE_WRITER 6 (the control service's limits, never used by these arms)
    del base["chat"]                      # SPEC_CHAT_T4A 10 item 5 (the chat's daily cap, never used by these arms)
    del base["roles"]["manager"]          # SPEC_CHAT_MANAGER_P1 (the chat's foreman, never used by these arms)
    base["roles"]["coder"] = config("30k")["roles"]["coder"]   # the coder moved to DeepSeek on 2026-10-23; the arms ran Sonnet
    # D5: llm.prompt_cache added after the arms ran (absent means off); cache prices corrected and write rates added
    # after them. Their runs had no cache reads or writes, so their costs are the same under either table; every other
    # rate must still be the one they ran with.
    del base["llm"]["prompt_cache"]
    for k in ("rate_limit_delay_s", "rate_limit_max_delay_s", "rate_limit_attempts", "inflight_attempts"):   # SPEC_RATE_LIMIT_RETRY (after)
        del base["llm"][k]
    del base["env_packages"]                                                         # SPEC_CHAT_PACKAGES (after): the package request's limits; no arm ran with them
    arm_prices = config("30k")["prices"]
    for model, p in base["prices"].items():
        rest = lambda q: {k: v for k, v in q.items() if not k.startswith("cache_") and k != "long_context_above"}  # noqa: E731
        assert rest(p) == rest(arm_prices[model]), model
    base["prices"] = arm_prices
    keys = [("code_task", "attempt_tokens"), ("budget", "max_usd")]
    for name, tokens in (("30k", 30000), ("45k", 45000)):
        c = config(name)
        assert c["code_task"]["attempt_tokens"] == tokens and c["budget"]["max_usd"] == 1.0
        assert without(c, *keys) == without(base, *keys), name
    assert without(config("30k"), keys[0]) == without(config("45k"), keys[0])     # the single variable


def test_the_contract_copies_differ_only_in_id_and_run_cap():
    for k in "abc":
        orig = json.loads((ROOT / f"fixtures/contracts/ledger_terms_{k}.json").read_text(encoding="utf-8"))
        cap1 = json.loads((ROOT / f"fixtures/contracts/ledger_cap1_{k}.json").read_text(encoding="utf-8"))
        assert cap1["contract"] == f"ledger_cap1_{k}" and cap1["limits"]["max_usd"] == 1.0
        for c in (orig, cap1):
            c.pop("contract")
            c["limits"].pop("max_usd")
        assert cap1 == orig, k


def test_the_manifest_reuses_the_search_v1_scripts_and_keeps_labels_out_of_the_contracts():
    m = ev.load_manifest(EXP / "manifest.json")
    s = {t["id"][-1]: t for t in ev.load_manifest(ROOT / "evals/search_v1/manifest.json")["tasks"]}
    assert [t["id"] for t in m["tasks"]] == ["ledger_cap1_a", "ledger_cap1_b", "ledger_cap1_c"]
    for t in m["tasks"]:
        assert t["reference"] == s[t["id"][-1]]["reference"] and t["wrong"] == s[t["id"][-1]]["wrong"]
        text = (ROOT / t["contract"]).read_text(encoding="utf-8")
        for word in (t["category"], "expected", "reference", "wrong"):
            assert word not in text
    assert ev.benchmark_hash(EXP / "manifest.json") != ev.benchmark_hash(ROOT / "evals/search_v1/manifest.json")


# ---- admission with the harness's own functions (design section 3) ----------------------------------------------

def lim(name):
    from codetask.run import settings
    c = config(name)
    c["roles"]["coder"]["model"] = "anthropic:claude-sonnet-5-5"
    contract = json.loads((ROOT / "fixtures/contracts/ledger_cap1_a.json").read_text(encoding="utf-8"))
    return settings(c, contract)


def admitted(limits, spends):
    """Is one more attempt admitted after earlier attempts that spent `spends` (USD) by the ledger?"""
    from codetask.run import admission
    from harness.events import EventLog
    with tempfile.TemporaryDirectory() as t:
        log = EventLog(Path(t) / "e.jsonl")
        for i, usd in enumerate(spends):
            log.emit("llm_call_started", call_id=f"c{i}", node="agent", task="x", iteration=i, step=0,
                     worst_tokens=1, worst_usd_nano=round(usd * NANO))
            log.emit("llm_call", call_id=f"c{i}", status="ok", node="agent", task="x", iteration=i, step=0,
                     tokens=1000, usd_nano=round(usd * NANO))
        return admission(log, limits) is None


@pytest.mark.parametrize("name,reservation,edge", [("30k", 0.30, 0.70), ("45k", 0.45, 0.55)])
def test_one_more_attempt_is_admitted_exactly_while_the_actual_spend_fits(name, reservation, edge):
    limits = lim(name)
    assert limits["attempt_usd"] == pytest.approx(reservation) and limits["max_usd"] == 1.0
    assert admitted(limits, [edge]) and not admitted(limits, [edge + 0.01])
    assert admitted(limits, [edge / 2, edge / 2])                  # spend, not earlier reservations, is what counts


def test_both_arms_get_three_attempts_at_a_plausible_spend_and_only_the_pathological_45k_case_loses_the_third():
    plausible = {"30k": 30000 * (0.95 * 2 + 0.05 * 10) / 1e6, "45k": 45000 * (0.95 * 2 + 0.05 * 10) / 1e6}
    for name in ("30k", "45k"):
        assert admitted(lim(name), [plausible[name]] * 2), name
    assert admitted(lim("30k"), [0.30, 0.30])                      # pathological: all billed at the output price
    assert not admitted(lim("45k"), [0.45, 0.45])
