"""SPEC_GEMINI_TOOLS Rev 0: tools and thought signatures on the native endpoint. An httpx mock transport answers; no network, no key, no cost."""
import copy
import json
import sys
from pathlib import Path
from typing import List, Optional

import httpx
import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from harness import llm as hl  # noqa: E402
from harness.steps import message_from_json, message_to_json  # noqa: E402
from models.gemini import GeminiChat, to_contents  # noqa: E402

KEY = "AQ.Ab8RN6testkeyvalue1234567890"
SIG1, SIG2 = "c2lnbmF0dXJlLW9uZQ==" * 20, "c2lnbmF0dXJlLXR3bw==" * 20


@tool
def ReadFile(path: str, start: Optional[int] = None) -> str:
    """Read a file of the repository."""
    return ""


class Row(BaseModel):
    name: str
    note: Optional[str] = None


class Submit(BaseModel):
    """Submit the draft."""
    rows: List[Row]
    reason: Optional[str] = None


def reply(parts, **extra):
    return {"candidates": [{"content": {"role": "model", "parts": parts}, "finishReason": "STOP"}],
            "usageMetadata": {"promptTokenCount": 50, "candidatesTokenCount": 10, "thoughtsTokenCount": 40}, **extra}


def model(handler, **kw):
    seen = []

    def h(request):
        seen.append(json.loads(request.content))
        return handler(seen[-1], len(seen))
    kw.setdefault("thinking_level", "low")
    return GeminiChat(model_name="gemini-4-hydrogen", api_key=KEY, transport=httpx.MockTransport(h), **kw), seen


def answers(*datas):
    return lambda body, n: httpx.Response(200, json=datas[min(n, len(datas)) - 1])


CALL1 = {"functionCall": {"name": "ReadFile", "args": {"path": "a.py"}}, "thoughtSignature": SIG1}
CALL2 = {"functionCall": {"name": "ReadFile", "args": {"path": "b.py"}}}


# ---- the request: declarations and tool_choice -------------------------------------------------------------------------------------------------

def test_the_tools_go_as_function_declarations_with_the_full_json_schema():
    m, seen = model(answers(reply([{"text": "hi"}])))
    m.bind_tools([ReadFile, Submit]).invoke([HumanMessage("go")], max_tokens=100)
    [decls] = seen[0]["tools"]
    by = {d["name"]: d for d in decls["functionDeclarations"]}
    assert set(by) == {"ReadFile", "Submit"} and by["ReadFile"]["description"] == "Read a file of the repository."
    schema = by["Submit"]["parametersJsonSchema"]
    assert schema["properties"]["rows"]["type"] == "array" and set(schema["properties"]["rows"]["items"]["properties"]) == {"name", "note"}      # LangChain inlines the definitions: no $ref
    assert "$ref" not in json.dumps(schema) and "$defs" not in schema and "toolConfig" not in seen[0]
    assert "parameters" not in by["ReadFile"] and by["ReadFile"]["parametersJsonSchema"]["required"] == ["path"]


@pytest.mark.parametrize("choice, config", [
    (None, None), ("auto", None), ("any", {"functionCallingConfig": {"mode": "ANY"}}), ("required", {"functionCallingConfig": {"mode": "ANY"}}),
    ("none", {"functionCallingConfig": {"mode": "NONE"}}), ("ReadFile", {"functionCallingConfig": {"mode": "ANY", "allowedFunctionNames": ["ReadFile"]}})])
def test_tool_choice_becomes_a_tool_config(choice, config):
    m, seen = model(answers(reply([{"text": "hi"}])))
    m.bind_tools([ReadFile], tool_choice=choice).invoke([HumanMessage("go")], max_tokens=100)
    assert seen[0].get("toolConfig") == config


@pytest.mark.parametrize("choice", ["Nope", 3, {"type": "function"}])
def test_an_unknown_tool_choice_is_refused_before_anything_is_sent(choice):
    m, seen = model(answers(reply([{"text": "hi"}])))
    with pytest.raises(ValueError, match="tool_choice"):
        m.bind_tools([ReadFile], tool_choice=choice)
    assert seen == []


def test_the_unbound_model_sends_no_tools_and_binding_does_not_change_it():
    m, seen = model(answers(reply([{"text": "hi"}])))
    m.bind_tools([ReadFile])
    m.invoke([HumanMessage("go")], max_tokens=100)
    assert "tools" not in seen[0] and m.declarations is None


# ---- the reply ---------------------------------------------------------------------------------------------------------------------------------

def test_a_function_call_is_a_tool_call_with_a_deterministic_id_and_the_parts_are_kept_with_the_signature():
    m, _ = model(answers(reply([CALL1, CALL2])))
    r1 = m.bind_tools([ReadFile]).invoke([HumanMessage("go")], max_tokens=100)
    r2 = m.bind_tools([ReadFile]).invoke([HumanMessage("go")], max_tokens=100)
    assert [c["name"] for c in r1.tool_calls] == ["ReadFile", "ReadFile"] and [c["args"] for c in r1.tool_calls] == [{"path": "a.py"}, {"path": "b.py"}]
    ids = [c["id"] for c in r1.tool_calls]
    assert ids == [c["id"] for c in r2.tool_calls] and len(set(ids)) == 2 and ids[0].startswith("gemini_0_") and ids[1].startswith("gemini_1_")
    assert r1.additional_kwargs["gemini_parts"] == [CALL1, CALL2] and r1.response_metadata["finish_reason"] == "stop" and r1.content == ""


def test_the_id_google_sends_is_the_id_used():
    m, _ = model(answers(reply([{"functionCall": {"name": "ReadFile", "args": {}, "id": "g-77"}}])))
    assert m.bind_tools([ReadFile]).invoke([HumanMessage("go")], max_tokens=100).tool_calls[0]["id"] == "g-77"


def test_text_beside_a_call_stays_the_content_and_a_plain_text_reply_is_as_in_stage_one():
    m, _ = model(answers(reply([{"text": "let me look"}, CALL1])))
    r = m.bind_tools([ReadFile]).invoke([HumanMessage("go")], max_tokens=100)
    assert r.content == "let me look" and len(r.tool_calls) == 1
    m, _ = model(answers(reply([{"text": "done"}])))
    r = m.invoke([HumanMessage("go")], max_tokens=100)
    assert r.content == "done" and r.tool_calls == [] and r.additional_kwargs == {}


def test_a_signature_on_a_text_part_is_kept_too():
    m, _ = model(answers(reply([{"text": "done", "thoughtSignature": SIG1}])))
    assert m.invoke([HumanMessage("go")], max_tokens=100).additional_kwargs["gemini_parts"] == [{"text": "done", "thoughtSignature": SIG1}]


@pytest.mark.parametrize("fc", [{"name": "ReadFile", "args": "path=a"}, {"name": "ReadFile", "args": [1]}, {"args": {}}, {"name": 5, "args": {}}])
def test_a_function_call_that_is_not_a_name_and_an_object_is_an_invalid_tool_call(fc):
    m, _ = model(answers(reply([{"functionCall": fc}])))
    r = m.bind_tools([ReadFile]).invoke([HumanMessage("go")], max_tokens=100)
    assert r.tool_calls == [] and len(r.invalid_tool_calls) == 1 and r.invalid_tool_calls[0]["id"].startswith("gemini_0_")


# ---- the round trip: the signature comes back unchanged ----------------------------------------------------------------------------------------

def needs_signature(body, n):
    """A server that answers 400 when an earlier model turn with a function call lacks its signature, as Google does."""
    if n == 1:
        return httpx.Response(200, json=reply([CALL1, CALL2]))
    for c in body["contents"]:
        if c["role"] == "model" and any("functionCall" in p for p in c["parts"]) and not any("thoughtSignature" in p for p in c["parts"]):
            return httpx.Response(400, json={"error": "missing thought signature"})
    return httpx.Response(200, json=reply([{"text": "all read"}]))


def test_the_second_request_carries_the_parts_google_sent_and_the_results_in_one_user_turn():
    m, seen = model(needs_signature)
    bound = m.bind_tools([ReadFile])
    msgs = [SystemMessage("s"), HumanMessage("read both")]
    r1 = bound.invoke(msgs, max_tokens=100)
    msgs += [r1] + [ToolMessage(content=f"body of {c['args']['path']}", tool_call_id=c["id"]) for c in r1.tool_calls]
    r2 = bound.invoke(msgs, max_tokens=100)
    assert r2.content == "all read"
    contents = seen[1]["contents"]
    assert [c["role"] for c in contents] == ["user", "model", "user"]
    assert contents[1]["parts"] == [CALL1, CALL2]                                          # verbatim, the signature included
    assert contents[2]["parts"] == [{"functionResponse": {"name": "ReadFile", "response": {"result": "body of a.py"}}},
                                    {"functionResponse": {"name": "ReadFile", "response": {"result": "body of b.py"}}}]


def test_the_memo_round_trip_sends_the_same_request():
    m, seen = model(needs_signature)
    bound = m.bind_tools([ReadFile])
    r1 = bound.invoke([HumanMessage("read both")], max_tokens=100)
    back = message_from_json(json.loads(json.dumps(message_to_json(r1), sort_keys=True)))
    assert back.additional_kwargs["gemini_parts"] == [CALL1, CALL2] and back.tool_calls == [{**c, "type": "tool_call"} for c in r1.tool_calls]
    results = [ToolMessage(content="x", tool_call_id=c["id"]) for c in r1.tool_calls]
    live = to_contents([HumanMessage("read both"), r1] + results)
    replayed = to_contents([HumanMessage("read both"), back] + results)
    assert live == replayed and live[1][1]["parts"] == [CALL1, CALL2]


def test_a_message_without_the_parts_is_sent_as_plain_function_calls_and_the_lost_signature_is_what_google_would_refuse():
    lost = AIMessage(content="", tool_calls=[{"name": "ReadFile", "args": {"path": "a.py"}, "id": "t1"}])
    _s, contents = to_contents([HumanMessage("go"), lost, ToolMessage(content="r", tool_call_id="t1")])
    assert contents[1] == {"role": "model", "parts": [{"functionCall": {"name": "ReadFile", "args": {"path": "a.py"}}}]}
    assert contents[2]["parts"] == [{"functionResponse": {"name": "ReadFile", "response": {"result": "r"}}}]


def test_a_tool_result_of_a_call_nobody_made_and_an_invalid_call_are_refused():
    with pytest.raises(ValueError, match="no earlier assistant message made"):
        to_contents([HumanMessage("go"), ToolMessage(content="r", tool_call_id="ghost")])
    bad = AIMessage(content="", invalid_tool_calls=[{"name": "f", "args": "{", "id": "i1", "error": "x", "type": "invalid_tool_call"}])
    with pytest.raises(ValueError, match="invalid tool call"):
        to_contents([HumanMessage("go"), bad])


def test_a_human_text_after_the_results_joins_their_user_turn_and_two_texts_still_merge():
    r1 = AIMessage(content="", tool_calls=[{"name": "ReadFile", "args": {}, "id": "t1"}], additional_kwargs={"gemini_parts": [CALL1]})
    _s, contents = to_contents([HumanMessage("go"), r1, ToolMessage(content="r", tool_call_id="t1"), HumanMessage("now the next"), HumanMessage("and")])
    assert contents[2]["parts"] == [{"functionResponse": {"name": "ReadFile", "response": {"result": "r"}}}, {"text": "now the next\n\nand"}]


# ---- the harness: memo and counter -------------------------------------------------------------------------------------------------------------

def test_the_memo_json_has_the_parts_only_when_there_are_some():
    plain = AIMessage(content="hi")
    assert "gemini_parts" not in message_to_json(plain) and message_from_json(message_to_json(plain)).additional_kwargs == {}
    both = AIMessage(content="", additional_kwargs={"reasoning_content": "why", "gemini_parts": [CALL1]})
    back = message_from_json(message_to_json(both))
    assert back.additional_kwargs == {"reasoning_content": "why", "gemini_parts": [CALL1]}


def test_the_counter_counts_the_signatures_and_the_prompt_hash_does_not():
    r1 = AIMessage(content="", tool_calls=[{"name": "ReadFile", "args": {}, "id": "t1"}], additional_kwargs={"gemini_parts": [CALL1]})
    bare = AIMessage(content="", tool_calls=[{"name": "ReadFile", "args": {}, "id": "t1"}])
    assert len(hl._sent_text(r1)) == len(hl._sent_text(bare)) + len(SIG1)
    assert hl.prompt_hash([r1], None) == hl.prompt_hash([bare], None)
    m, _ = model(answers(reply([{"text": "x"}])))
    count, exact = hl.provider_counter(m, 1.0)
    msgs = [HumanMessage("go"), r1, ToolMessage(content="r", tool_call_id="t1")]
    _s, contents = to_contents(msgs)
    chars = sum(len(json.dumps(p, ensure_ascii=False)) for c in contents for p in c["parts"])
    assert (count(msgs, [ReadFile]) - 1 - 8 * len(msgs) + 1) * 3 >= len(SIG1)
    assert chars > len(SIG1)


# ---- the live check command, against a mock ---------------------------------------------------------------------------------------------------

def test_the_live_check_runs_a_two_step_round_trip_through_the_harness_and_books_the_cost(tmp_path):
    from router import gemini_check as gc
    from router import job as rj
    from runner import load_config
    sig = {"functionCall": {"name": "list_notes", "args": {}}, "thoughtSignature": SIG1}
    both = [{"functionCall": {"name": "read_note", "args": {"name": "alpha"}}, "thoughtSignature": SIG2}, {"functionCall": {"name": "read_note", "args": {"name": "beta"}}}]

    def handler(body, n):
        if n == 1:
            return httpx.Response(200, json=reply([sig]))
        if n == 2:
            assert body["contents"][1]["parts"] == [sig]                         # the signature went back through the memo's JSON
            return httpx.Response(200, json=reply(both))
        assert body["contents"][3]["parts"] == both and len(body["contents"][4]["parts"]) == 2
        return httpx.Response(200, json=reply([{"text": "alpha's door is open, beta's is locked."}]))
    m, seen = model(handler)
    deps = rj.Deps(confirm=lambda text: True, get_key=lambda: KEY, isatty=lambda: True, echo=lambda *a, **k: None)
    out = gc.run(tmp_path / "c", cfg=load_config(), deps=deps, thinking_level="low", model=m)
    assert out["answer"].startswith("alpha") and out["stopped"] is None and len(out["steps"]) == 3 and len(seen) == 3
    assert [s["signature_parts"] for s in out["steps"]] == [1, 1, 0] and out["steps"][2]["tool_calls"] == []
    assert out["billed_usd"] == pytest.approx(3 * (50 * 1.50 + 50 * 7.50) / 1e6)


def test_an_unsigned_function_call_keeps_its_parts_too_and_an_unknown_bind_argument_is_refused():
    m, _ = model(answers(reply([CALL2])))
    r = m.bind_tools([ReadFile]).invoke([HumanMessage("go")], max_tokens=100)
    assert r.additional_kwargs["gemini_parts"] == [CALL2]
    with pytest.raises(ValueError, match="unknown arguments"):
        m.bind_tools([ReadFile], strict=True)
