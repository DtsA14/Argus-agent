"""SPEC_GEMINI_NATIVE_PROVIDER Rev 1: Google's native generateContent, text only. An httpx mock transport answers; no network, no key, no cost."""
import copy
import json
import sys
from pathlib import Path

import httpx
import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from harness import llm as hl  # noqa: E402
from harness import redact  # noqa: E402
from harness.events import EventLog  # noqa: E402
from harness.llm import LLMCaller, Reservation, is_transient, http_status  # noqa: E402
from models import registry as reg  # noqa: E402
from models.gemini import GeminiChat, GeminiConnectionError, to_contents  # noqa: E402
from runner import load_config  # noqa: E402

KEY = "AQ.Ab8RN6testkeyvalue1234567890"
OK = {"candidates": [{"content": {"parts": [{"text": "ok"}]}, "finishReason": "STOP"}],
      "usageMetadata": {"promptTokenCount": 8, "candidatesTokenCount": 15, "thoughtsTokenCount": 296, "totalTokenCount": 319}, "modelVersion": "gemini-4-hydrogen"}
MSGS = [SystemMessage("be brief"), HumanMessage("say ok")]


def chat(handler, **kw):
    seen = []

    def h(request):
        seen.append(request)
        return handler(request)
    kw.setdefault("thinking_level", "low")
    return GeminiChat(model_name="gemini-4-hydrogen", api_key=KEY, transport=httpx.MockTransport(h), **kw), seen


def json_reply(data, status=200, headers=None):
    return lambda request: httpx.Response(status, json=data, headers=headers or {})


# ---- the request -------------------------------------------------------------------------------------------------------------------------------

def test_the_request_goes_to_the_native_endpoint_with_the_key_in_the_header_only():
    m, seen = chat(json_reply(OK))
    m.invoke(MSGS, max_tokens=500)
    [r] = seen
    assert r.method == "POST" and str(r.url) == "https://generativelanguage.googleapis.com/v1beta/models/gemini-4-hydrogen:generateContent"
    assert r.headers["x-goog-api-key"] == KEY and KEY not in str(r.url) and "key=" not in str(r.url) and "authorization" not in {k.lower() for k in r.headers}
    body = json.loads(r.content)
    assert body["contents"] == [{"role": "user", "parts": [{"text": "say ok"}]}] and body["systemInstruction"] == {"parts": [{"text": "be brief"}]}
    assert body["generationConfig"] == {"maxOutputTokens": 500, "thinkingConfig": {"thinkingLevel": "low"}}
    assert KEY not in r.content.decode()


def test_temperature_and_the_thinking_level_follow_the_role_and_the_max_tokens_kwarg_decides_the_cap():
    m, seen = chat(json_reply(OK), thinking_level="medium", temperature=0.2)
    m.invoke(MSGS, max_tokens=123)
    gen = json.loads(seen[0].content)["generationConfig"]
    assert gen == {"maxOutputTokens": 123, "thinkingConfig": {"thinkingLevel": "medium"}, "temperature": 0.2}


def test_a_call_without_max_tokens_is_refused_before_anything_is_sent():
    m, seen = chat(json_reply(OK))
    for kw in ({}, {"max_tokens": 0}, {"max_tokens": True}, {"max_tokens": "9"}):
        with pytest.raises(ValueError, match="max_tokens"):
            m.invoke(MSGS, **kw)
    assert seen == []


def test_system_messages_are_joined_and_consecutive_turns_of_one_role_are_merged():
    system, contents = to_contents([SystemMessage("one"), SystemMessage("two"), HumanMessage("a"), HumanMessage("b"), AIMessage("c"), HumanMessage("d")])
    assert system == "one\n\ntwo"
    assert contents == [{"role": "user", "parts": [{"text": "a\n\nb"}]}, {"role": "model", "parts": [{"text": "c"}]}, {"role": "user", "parts": [{"text": "d"}]}]


def test_text_blocks_count_and_a_cache_marker_is_ignored():
    _s, contents = to_contents([HumanMessage(content=[{"type": "text", "text": "x", "cache_control": {"type": "ephemeral"}}, {"type": "text", "text": "y"}])])
    assert contents[0]["parts"][0]["text"] == "xy"


@pytest.mark.parametrize("msgs, why", [
    ([HumanMessage("a"), ToolMessage(content="r", tool_call_id="t1")], "ToolMessage"),
    ([HumanMessage("a"), AIMessage(content="", tool_calls=[{"name": "f", "args": {}, "id": "t1"}])], "no tools"),
    ([HumanMessage("a"), SystemMessage("late")], "must come before"),
    ([SystemMessage("only")], "no user or assistant"),
    ([], "no user or assistant"),
    ([HumanMessage("  ")], "empty"),
    ([SystemMessage(" "), HumanMessage("a")], "empty"),
    ([HumanMessage(content=[{"type": "image_url", "image_url": {"url": "x"}}])], "text only"),
])
def test_a_conversation_the_model_cannot_take_is_refused_before_anything_is_sent(msgs, why):
    m, seen = chat(json_reply(OK))
    with pytest.raises(ValueError, match=why):
        m.invoke(msgs, max_tokens=100)
    assert seen == []


def test_tools_are_not_supported_in_stage_one():
    m, _ = chat(json_reply(OK))
    with pytest.raises(NotImplementedError, match="text-only"):
        m.bind_tools([])


# ---- the reply ---------------------------------------------------------------------------------------------------------------------------------

def test_the_text_is_every_part_that_is_not_a_thought():
    data = {"candidates": [{"content": {"parts": [{"text": "hidden", "thought": True}, {"text": "he"}, {"text": "llo"}]}, "finishReason": "STOP"}]}
    m, _ = chat(json_reply(data))
    r = m.invoke(MSGS, max_tokens=100)
    assert r.content == "hello" and r.response_metadata["finish_reason"] == "stop"


@pytest.mark.parametrize("finish, want, truncated", [("STOP", "stop", False), ("MAX_TOKENS", "length", True), ("SAFETY", "safety", False), (None, "stop", False)])
def test_the_finish_reason_is_mapped_and_a_cut_reply_is_truncated(finish, want, truncated):
    cand = {"content": {"parts": [{"text": "x"}]}, **({"finishReason": finish} if finish else {})}
    m, _ = chat(json_reply({"candidates": [cand]}))
    r = m.invoke(MSGS, max_tokens=100)
    assert r.response_metadata["finish_reason"] == want and hl.is_truncated(r) is truncated


def test_the_thinking_tokens_are_added_to_the_output_and_the_cache_read_is_kept():
    data = {**OK, "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 15, "thoughtsTokenCount": 296, "cachedContentTokenCount": 40, "totalTokenCount": 411}}
    m, _ = chat(json_reply(data))
    u = m.invoke(MSGS, max_tokens=1000).usage_metadata
    assert u["input_tokens"] == 100 and u["output_tokens"] == 311 and u["total_tokens"] == 411
    assert u["input_token_details"]["cache_read"] == 40 and u["output_token_details"]["reasoning"] == 296


def test_the_cost_of_the_measured_reply_includes_the_thinking_at_the_output_price():
    cfg = load_config()
    ref = reg.ModelRef.parse("gemini:gemini-4-hydrogen")
    m, _ = chat(json_reply(OK))
    msg = m.invoke(MSGS, max_tokens=1000)
    assert reg.message_cost(cfg, ref, msg) == pytest.approx((8 * 1.50 + (15 + 296) * 7.50) / 1e6)


def test_a_reply_that_passed_the_cap_it_was_sent_is_marked():
    m, _ = chat(json_reply(OK))                              # 15 + 296 = 311 output tokens
    assert m.invoke(MSGS, max_tokens=300).response_metadata["output_over_cap"] is True
    assert "output_over_cap" not in m.invoke(MSGS, max_tokens=311).response_metadata


@pytest.mark.parametrize("data", [{"promptFeedback": {"blockReason": "SAFETY"}}, {"candidates": []}, {}])
def test_a_blocked_prompt_is_an_empty_reply_with_its_own_finish_reason(data):
    m, _ = chat(json_reply(data))
    r = m.invoke(MSGS, max_tokens=100)
    assert r.content == "" and r.response_metadata["finish_reason"] == "content_filter"


@pytest.mark.parametrize("cand", [{"finishReason": "SAFETY"}, {"content": {}, "finishReason": "SAFETY"}, {"content": {"parts": []}, "finishReason": "OTHER"}])
def test_a_candidate_with_no_text_is_an_empty_reply(cand):
    m, _ = chat(json_reply({"candidates": [cand]}))
    r = m.invoke(MSGS, max_tokens=100)
    assert r.content == "" and r.response_metadata["finish_reason"] == cand["finishReason"].lower()


def test_a_reply_without_usage_carries_none():
    m, _ = chat(json_reply({"candidates": [{"content": {"parts": [{"text": "x"}]}, "finishReason": "STOP"}]}))
    assert not getattr(m.invoke(MSGS, max_tokens=100), "usage_metadata", None)


# ---- errors ------------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("status, transient", [(400, False), (401, False), (403, False), (404, False), (429, True), (500, True), (503, True)])
def test_an_http_error_is_final_or_transient_by_its_status_and_leaks_neither_the_body_nor_the_key(status, transient):
    body = {"error": {"message": f"echo {KEY} and secret words", "status": "X"}}
    m, _ = chat(json_reply(body, status=status, headers={"retry-after": "7"}))
    with pytest.raises(httpx.HTTPStatusError) as e:
        m.invoke(MSGS, max_tokens=100)
    exc = e.value
    assert http_status(exc) == status and is_transient(exc) is transient
    assert str(exc) == f"Gemini HTTP {status}" and KEY not in repr(exc) and "secret words" not in repr(exc)
    assert exc.response.content == b"" and "x-goog-api-key" not in {k.lower() for k in exc.request.headers} and KEY not in str(exc.request.url)
    assert hl.retry_after_seconds(exc) == 7.0


def test_an_error_without_retry_after_has_none():
    m, _ = chat(json_reply({}, status=429))
    with pytest.raises(httpx.HTTPStatusError) as e:
        m.invoke(MSGS, max_tokens=100)
    assert hl.retry_after_seconds(e.value) is None


def test_a_timeout_propagates_and_is_transient_by_its_name():
    def boom(request):
        raise httpx.ReadTimeout("slow", request=request)
    m, _ = chat(boom)
    with pytest.raises(httpx.ReadTimeout) as e:
        m.invoke(MSGS, max_tokens=100)
    assert is_transient(e.value) is True


@pytest.mark.parametrize("err", [httpx.ConnectError, httpx.ReadError, httpx.RemoteProtocolError, httpx.WriteError])
def test_a_dropped_connection_is_wrapped_so_that_it_is_transient_and_the_cause_is_kept(err):
    def boom(request):
        raise err("peer closed", request=request)
    m, _ = chat(boom)
    with pytest.raises(GeminiConnectionError) as e:
        m.invoke(MSGS, max_tokens=100)
    assert is_transient(e.value) is True and isinstance(e.value.__cause__, err) and KEY not in str(e.value)
    assert is_transient(err("x")) is False                  # the harness alone would call it final: the wrapper is what makes it worth another attempt


# ---- the key -----------------------------------------------------------------------------------------------------------------------------------

def test_the_key_is_in_no_representation_of_the_model():
    m, _ = chat(json_reply(OK))
    everything = " ".join([repr(m), str(m), str(m.model_dump()), repr(m._identifying_params), str(m._get_invocation_params()), str(m.lc_secrets)])
    assert KEY not in everything and m.api_key.get_secret_value() == KEY


# ---- the registry and the config ---------------------------------------------------------------------------------------------------------------

def cfg_with(role_params):
    cfg = copy.deepcopy(load_config())
    cfg["roles"]["gemini_probe"] = {"model": "gemini:gemini-4-hydrogen", "max_output_tokens": 4000, "timeout_s": 90, "params": role_params}
    return cfg


def test_the_registry_builds_a_gemini_chat_from_the_provider_and_the_role(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", KEY)
    m = reg.build_chat_model(cfg_with({"thinking_level": "high", "temperature": 0.1}), "gemini_probe")
    assert isinstance(m, GeminiChat) and m.model_name == "gemini-4-hydrogen" and m.thinking_level == "high" and m.temperature == 0.1 and m.timeout == 90.0
    assert m.base_url == "https://generativelanguage.googleapis.com/v1beta" and redact.scrub(f"x {KEY} y") != f"x {KEY} y"


def test_a_missing_key_is_a_missing_api_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(reg.MissingApiKey):
        reg.build_chat_model(cfg_with({"thinking_level": "low"}), "gemini_probe")


@pytest.mark.parametrize("params, why", [({}, "thinking_level"), ({"thinking_level": "turbo"}, "thinking_level"), ({"thinking_level": None}, "thinking_level"),
                                         ({"thinking_level": "low", "reasoning_effort": "low"}, "reasoning_effort"), ({"thinking_level": "low", "max_output_tokens": 9}, "max_output_tokens"),
                                         ({"thinking_level": "low", "extra_body": {}}, "extra_body")])
def test_an_unknown_param_or_a_missing_thinking_level_is_a_config_error(monkeypatch, params, why):
    monkeypatch.setenv("GEMINI_API_KEY", KEY)
    with pytest.raises(reg.ConfigError, match=why):
        reg.build_chat_model(cfg_with(params), "gemini_probe")


def test_listing_models_is_not_supported_for_this_provider():
    with pytest.raises(NotImplementedError):
        reg.list_models(load_config(), "gemini")


def test_the_live_config_has_the_provider_and_the_price_and_no_role_uses_them():
    cfg = load_config()
    assert cfg["providers"]["gemini"] == {"kind": "gemini", "api_key_env": "GEMINI_API_KEY", "key_prefix": "AQ.", "base_url": "https://generativelanguage.googleapis.com/v1beta"}
    assert cfg["prices"]["gemini:gemini-4-hydrogen"] == {"input": 1.50, "output": 7.50, "cache_read": 0.075}
    assert not [r for r, v in cfg["roles"].items() if str(v.get("model", "")).startswith("gemini:")]


def test_the_heuristic_counts_every_string_of_the_request_the_model_builds():
    m, _ = chat(json_reply(OK))
    msgs = [SystemMessage("s" * 300), HumanMessage("h" * 600), AIMessage("a" * 90), HumanMessage("u" * 30)]
    body = m._request_body(msgs, max_tokens=100)
    chars = sum(len(p["text"]) for c in body["contents"] for p in c["parts"]) + sum(len(p["text"]) for p in body["systemInstruction"]["parts"])
    count, exact = hl.provider_counter(m, 1.0)
    assert not exact
    counted = (count(msgs, None) - 1 - 8 * len(msgs) + 1) * 3
    assert counted >= chars


# ---- through the harness ------------------------------------------------------------------------------------------------------------------------

def caller(tmp_path, model, **llm):
    cfg = copy.deepcopy(load_config())
    cfg["llm"].update({"base_delay": 0, **llm})
    cfg["roles"]["worker"]["model"] = "gemini:gemini-4-hydrogen"
    log = EventLog(tmp_path / "e.jsonl")
    return LLMCaller(cfg, "worker", log, model=model, counter=lambda m, t: 100, sleep=lambda s: None), tmp_path / "e.jsonl"


def logged(path):
    return [json.loads(x) for x in Path(path).read_text().splitlines()]


def test_the_harness_books_the_measured_reply_at_its_real_cost_thinking_included(tmp_path):
    m, _ = chat(json_reply(OK))
    c, log = caller(tmp_path, m)
    res = Reservation(tokens=10**6, usd=1.0)
    c.call([HumanMessage("say ok")], res)
    (e,) = [x for x in logged(log) if x["event"] == "llm_call"]
    assert e["status"] == "ok" and e["charged"] == "actual" and e["output_tokens"] == 311
    assert e["usd"] == pytest.approx((8 * 1.50 + 311 * 7.50) / 1e6)


def test_the_harness_charges_a_reply_without_usage_at_the_worst_case(tmp_path):
    m, seen = chat(json_reply({"candidates": [{"content": {"parts": [{"text": "x"}]}, "finishReason": "STOP"}]}))
    c, log = caller(tmp_path, m)
    c.call([HumanMessage("say ok")], Reservation(tokens=10**6, usd=1.0))
    (e,) = [x for x in logged(log) if x["event"] == "llm_call"]
    assert e["charged"] == "worst_case_no_usage" and json.loads(seen[0].content)["generationConfig"]["maxOutputTokens"] == e["max_tokens"]


def test_the_harness_retries_a_dropped_connection_and_the_key_is_not_in_the_log(tmp_path):
    state = {"n": 0}

    def flaky(request):
        state["n"] += 1
        if state["n"] == 1:
            raise httpx.ConnectError("reset", request=request)
        return httpx.Response(200, json=OK)
    m, _ = chat(flaky)
    c, log = caller(tmp_path, m)
    c.call([HumanMessage("say ok")], Reservation(tokens=10**6, usd=1.0))
    assert state["n"] == 2 and KEY not in Path(log).read_text()
