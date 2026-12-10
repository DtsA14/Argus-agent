"""The Gemini provider (SPEC_GEMINI_NATIVE_PROVIDER Rev 1, and SPEC_GEMINI_TOOLS Rev 0 for tools and thought signatures): Google's native `generateContent` endpoint.

The OpenAI-compatible endpoint cannot be used: AI Studio keys now start with `AQ.` and that endpoint answers them 400 `Invalid Auth key`; the native endpoint takes them in the header
`x-goog-api-key`. The key is a SecretStr (never in repr, dict, the URL or an exception), the errors carry only the status (no request headers, no Google body), and the thinking
tokens (`thoughtsTokenCount`, reported apart from the candidates' tokens and billed as output) are added to the output tokens so that the cost is not undercounted."""
import hashlib
import json
from typing import Any, List, Optional

import httpx
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.utils.function_calling import convert_to_openai_function
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field, SecretStr

BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
THINKING_LEVELS = ("minimal", "low", "medium", "high", "xhigh")
FINISH = {"STOP": "stop", "MAX_TOKENS": "length"}


class GeminiConnectionError(ConnectionError):
    """A transport failure that is not a timeout: its class name holds "connection", which is how the harness (harness/llm.py `is_transient`) knows it is worth another attempt."""


def _text_of(message):
    """The text of one message: a string, or a list of blocks of which only the text ones count (a cache marker is ignored). Anything else is refused."""
    c = message.content
    if isinstance(c, str):
        return c
    out = []
    for b in c:
        if isinstance(b, str):
            out.append(b)
        elif isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str):
            out.append(b["text"])
        else:
            raise ValueError("the gemini provider takes text only (a message holds a block that is not text)")
    return "".join(out)


def _model_parts(m):
    """The parts of an assistant message: the parts Google sent, as they came (their thought signatures must come back unchanged), or, for a message of another origin, its text and its
    tool calls as plain parts. An invalid tool call has no counterpart here and is refused."""
    stored = (getattr(m, "additional_kwargs", None) or {}).get("gemini_parts")
    if isinstance(stored, list) and stored:
        return [dict(p) if isinstance(p, dict) else p for p in stored]
    if getattr(m, "invalid_tool_calls", None):
        raise ValueError("an assistant message with an invalid tool call cannot be sent to the gemini provider")
    parts = []
    text = _text_of(m)
    if text.strip():
        parts.append({"text": text})
    for tc in getattr(m, "tool_calls", None) or []:
        parts.append({"functionCall": {"name": tc["name"], "args": tc.get("args") or {}}})
    return parts


def to_contents(messages: List[BaseMessage]):
    """(system text or None, contents) for the request. System messages must come first; consecutive messages of one role are merged into one turn (text into one text part, other parts
    appended); an assistant message with tool calls is sent as the parts Google sent; a tool message is a `functionResponse` part named after the earlier call of its id (an id nobody called is
    refused); empty text and a conversation with no turn are refused (ValueError, before anything is sent)."""
    system, turns, seen_turn, names = [], [], False, {}

    def add(role, parts):
        if turns and turns[-1]["role"] == role:
            last = turns[-1]["parts"]
            if len(parts) == 1 and set(parts[0]) == {"text"} and last and set(last[-1]) == {"text"}:
                last[-1]["text"] += "\n\n" + parts[0]["text"]
            else:
                last.extend(parts)
        else:
            turns.append({"role": role, "parts": list(parts)})

    for m in messages:
        if isinstance(m, SystemMessage):
            if seen_turn:
                raise ValueError("a system message must come before every other message")
            text = _text_of(m)
            if not text.strip():
                raise ValueError("a system message is empty")
            system.append(text)
            continue
        if isinstance(m, HumanMessage):
            text = _text_of(m)
            if not text.strip():
                raise ValueError("a message is empty")
            seen_turn = True
            add("user", [{"text": text}])
        elif isinstance(m, AIMessage):
            for tc in getattr(m, "tool_calls", None) or []:
                names[tc.get("id")] = tc["name"]
            parts = _model_parts(m)
            if not parts:
                raise ValueError("a message is empty")
            seen_turn = True
            add("model", parts)
        elif isinstance(m, ToolMessage):
            name = names.get(m.tool_call_id)
            if name is None:
                raise ValueError(f"a ToolMessage answers a tool call ({m.tool_call_id!r}) that no earlier assistant message made")
            seen_turn = True
            add("user", [{"functionResponse": {"name": name, "response": {"result": _text_of(m)}}}])
        else:
            raise ValueError(f"the gemini provider takes human, assistant, tool and system messages only, not {type(m).__name__}")
    if not turns:
        raise ValueError("there is no user or assistant message to send")
    return ("\n\n".join(system) if system else None), turns


class GeminiChat(BaseChatModel):
    model_name: str
    api_key: SecretStr = Field(repr=False)
    base_url: str = BASE_URL
    thinking_level: str
    temperature: Optional[float] = None
    timeout: float = 120.0
    transport: Any = Field(default=None, exclude=True, repr=False)         # tests: an httpx transport that answers without a network
    declarations: Optional[List[dict]] = None                              # SPEC_GEMINI_TOOLS: the tools of a bind_tools copy, as functionDeclarations
    tool_config: Optional[dict] = None

    @property
    def _llm_type(self):
        return "gemini"

    @property
    def lc_secrets(self):
        return {"api_key": "GEMINI_API_KEY"}

    @property
    def _identifying_params(self):
        return {"model_name": self.model_name, "thinking_level": self.thinking_level}

    def _url(self):
        return f"{self.base_url.rstrip('/')}/models/{self.model_name}:generateContent"

    def bind_tools(self, tools, tool_choice=None, **kwargs):
        """A copy of this model that offers `tools` (SPEC_GEMINI_TOOLS 1). `tool_choice`: None or "auto" lets the model decide, "any"/"required" makes it call one, "none" forbids a call, a tool name
        forces that tool; anything else is a ValueError. The full JSON schema goes as `parametersJsonSchema`."""
        if kwargs:
            raise ValueError(f"bind_tools: unknown arguments {sorted(kwargs)}")
        decls = []
        for t in tools:
            f = convert_to_openai_function(t)
            d = {"name": f["name"], "description": f.get("description") or ""}
            if f.get("parameters"):
                d["parametersJsonSchema"] = f["parameters"]
            decls.append(d)
        names = [d["name"] for d in decls]
        if tool_choice in (None, "auto"):
            config = None
        elif tool_choice in ("any", "required"):
            config = {"functionCallingConfig": {"mode": "ANY"}}
        elif tool_choice == "none":
            config = {"functionCallingConfig": {"mode": "NONE"}}
        elif isinstance(tool_choice, str) and tool_choice in names:
            config = {"functionCallingConfig": {"mode": "ANY", "allowedFunctionNames": [tool_choice]}}
        else:
            raise ValueError(f"bind_tools: tool_choice {tool_choice!r} is not auto, any, required, none or the name of an offered tool")
        return self.model_copy(update={"declarations": decls or None, "tool_config": config})

    def _request_body(self, messages, **kwargs):
        """The JSON the call would send (pure: nothing is sent, no key in it)."""
        system, contents = to_contents(messages)
        max_tokens = kwargs.get("max_tokens")
        if not (isinstance(max_tokens, int) and not isinstance(max_tokens, bool) and max_tokens > 0):
            raise ValueError("a call to the gemini provider needs max_tokens (the harness always passes one)")
        gen = {"maxOutputTokens": max_tokens, "thinkingConfig": {"thinkingLevel": self.thinking_level}}
        if self.temperature is not None:
            gen["temperature"] = self.temperature
        body = {"contents": contents, "generationConfig": gen}
        if self.declarations:
            body["tools"] = [{"functionDeclarations": self.declarations}]
            if self.tool_config:
                body["toolConfig"] = self.tool_config
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        return body

    def _status_error(self, response):
        """A final HTTP error that holds the status and a `retry-after`, and nothing else of Google's answer or of our request (no headers, no body, no key)."""
        bare_request = httpx.Request("POST", self._url())
        headers = {"retry-after": response.headers["retry-after"]} if "retry-after" in response.headers else {}
        bare = httpx.Response(response.status_code, headers=headers, request=bare_request)
        return httpx.HTTPStatusError(f"Gemini HTTP {response.status_code}", request=bare_request, response=bare)

    def _generate(self, messages: List[BaseMessage], stop: Optional[List[str]] = None, run_manager: Any = None, **kwargs: Any) -> ChatResult:
        body = self._request_body(messages, **kwargs)
        headers = {"x-goog-api-key": self.api_key.get_secret_value(), "Content-Type": "application/json"}
        try:
            with httpx.Client(timeout=self.timeout, transport=self.transport) as client:
                response = client.post(self._url(), headers=headers, json=body)
        except httpx.TimeoutException:
            raise
        except httpx.TransportError as e:
            raise GeminiConnectionError(f"Gemini connection failed ({type(e).__name__})") from e
        if response.status_code >= 400:
            raise self._status_error(response)
        return self._result(response.json(), body["generationConfig"]["maxOutputTokens"])

    @staticmethod
    def _result(data, max_tokens):
        cands = data.get("candidates") or []
        cand = cands[0] if cands and isinstance(cands[0], dict) else None
        parts = ((cand or {}).get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if isinstance(p, dict) and not p.get("thought") and isinstance(p.get("text"), str))
        calls, invalid, keep = [], [], False
        for n, p in enumerate(parts):
            if not isinstance(p, dict):
                continue
            if "thoughtSignature" in p:
                keep = True
            fc = p.get("functionCall")
            if not isinstance(fc, dict):
                continue
            keep = True
            name = fc.get("name") if isinstance(fc.get("name"), str) else ""
            args = fc.get("args", {})
            cid = fc.get("id") if isinstance(fc.get("id"), str) and fc.get("id") else \
                f"gemini_{len(calls) + len(invalid)}_" + hashlib.sha256(json.dumps([name, args], sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:8]
            if isinstance(args, dict) and name:
                calls.append({"name": name, "args": args, "id": cid, "type": "tool_call"})
            else:
                invalid.append({"name": name or None, "args": json.dumps(args, ensure_ascii=False, default=str), "id": cid, "error": "the function call is not a name and an object of arguments",
                                "type": "invalid_tool_call"})
        if cand is None:
            finish = "content_filter"                                   # a blocked prompt: an empty reply, nothing invented
        else:
            raw = cand.get("finishReason")
            finish = FINISH.get(raw) or (str(raw).lower() if raw else "stop")
        meta = {"finish_reason": finish, "model_name": data.get("modelVersion")}
        usage = data.get("usageMetadata")
        kw = {}
        if isinstance(usage, dict):
            tin = int(usage.get("promptTokenCount") or 0)
            thoughts = int(usage.get("thoughtsTokenCount") or 0)
            tout = int(usage.get("candidatesTokenCount") or 0) + thoughts          # the thinking is output on the bill
            cached = int(usage.get("cachedContentTokenCount") or 0)
            kw["usage_metadata"] = {"input_tokens": tin, "output_tokens": tout, "total_tokens": tin + tout,
                                    "input_token_details": {"cache_read": cached}, "output_token_details": {"reasoning": thoughts}}
            if tout > max_tokens:
                meta["output_over_cap"] = True                           # SPEC Rev 1, 6: candidates + thoughts passed the cap that was sent
        if calls:
            kw["tool_calls"] = calls
        if invalid:
            kw["invalid_tool_calls"] = invalid
        if keep:                                                          # SPEC_GEMINI_TOOLS 3: the parts as they came, signatures included; a plain text reply stays as in stage 1
            kw["additional_kwargs"] = {"gemini_parts": [p for p in parts if isinstance(p, dict)]}
        message = AIMessage(content=text, response_metadata=meta, **kw)
        return ChatResult(generations=[ChatGeneration(message=message)])
