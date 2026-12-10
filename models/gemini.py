"""The Gemini provider (SPEC_GEMINI_NATIVE_PROVIDER Rev 1): Google's native `generateContent` endpoint, TEXT ONLY (stage 1: no tools, no thought signatures).

The OpenAI-compatible endpoint cannot be used: AI Studio keys now start with `AQ.` and that endpoint answers them 400 `Invalid Auth key`; the native endpoint takes them in the header
`x-goog-api-key`. The key is a SecretStr (never in repr, dict, the URL or an exception), the errors carry only the status (no request headers, no Google body), and the thinking
tokens (`thoughtsTokenCount`, reported apart from the candidates' tokens and billed as output) are added to the output tokens so that the cost is not undercounted."""
from typing import Any, List, Optional

import httpx
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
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


def to_contents(messages: List[BaseMessage]):
    """(system text or None, contents) for the request. System messages must come first; consecutive messages of one role are merged into one turn; a tool message, an assistant message
    with tool calls, empty text, and a conversation with no turn are refused (ValueError, before anything is sent)."""
    system, turns, seen_turn = [], [], False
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
            role = "user"
        elif isinstance(m, AIMessage):
            if getattr(m, "tool_calls", None) or getattr(m, "invalid_tool_calls", None):
                raise ValueError("the gemini provider has no tools (stage 1): an assistant message with tool calls is refused")
            role = "model"
        else:
            raise ValueError(f"the gemini provider takes human, assistant and system messages only, not {type(m).__name__}")
        text = _text_of(m)
        if not text.strip():
            raise ValueError("a message is empty")
        seen_turn = True
        if turns and turns[-1]["role"] == role:
            turns[-1]["parts"][0]["text"] += "\n\n" + text
        else:
            turns.append({"role": role, "parts": [{"text": text}]})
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

    def bind_tools(self, tools, **kwargs):
        raise NotImplementedError("the gemini provider is text-only (SPEC_GEMINI_NATIVE_PROVIDER stage 1): no tools")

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
        message = AIMessage(content=text, response_metadata=meta, **kw)
        return ChatResult(generations=[ChatGeneration(message=message)])
