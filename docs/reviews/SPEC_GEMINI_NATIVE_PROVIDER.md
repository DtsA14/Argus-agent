# SPEC_GEMINI_NATIVE_PROVIDER, Rev 0 (2026-12-10)

Request (Atha, 2026-12-10: "Jalur B", he has a paid-tier key). The `openai_compatible` kind cannot be used: AI Studio now issues keys that start with `AQ.`, and Google's OpenAI-compatible endpoint answers them `400 Invalid Auth key` (forum reports; also seen on Atha's own key, which answers 200 on the native endpoint with `x-goog-api-key`). The native `generateContent` endpoint works with the key (Atha's AI Studio quickstart, model gemini-3.8-flash, and later a status loop: 200 for gemini-3.8-flash and gemini-4-hydrogen). Facts measured on that run: `usageMetadata` has `promptTokenCount`, `candidatesTokenCount`, `thoughtsTokenCount` and `totalTokenCount`; the thinking tokens are reported SEPARATELY from the candidates' tokens, and Google bills them as output (the pricing page: "Output price (including thinking tokens)": $1.50 in / $7.50 out per 1M for gemini-4-hydrogen, cache $0.075).

## 1. What it is

A new provider kind `gemini` (stage 1: TEXT ONLY, no tools), the chat model `models/gemini.py: GeminiChat` (a LangChain `BaseChatModel`), registered in `models/registry.py`. Stage 1 is enough for the roles that only answer in text or JSON: the patch readers and the number readers (the harness calls them with `model.invoke(messages, max_tokens=cap)`, no tools: harness/llm.py:591). Tools, function calling and thought signatures are stage 2 (drafter and coder), not here.

## 2. The request

`POST {base_url}/models/{model}:generateContent`, `base_url` default `https://generativelanguage.googleapis.com/v1beta`; headers `x-goog-api-key: <key>` and `Content-Type: application/json`; the key is read with `_api_key(ref, pcfg)` (it registers the value with the redactor) from the provider's `api_key_env`, and is NEVER put in the URL, the exception text, the repr or the event log. Body: `contents` (user and model turns; text blocks only), `systemInstruction` (the system messages joined) when there is one, `generationConfig`: `maxOutputTokens` (the call's `max_tokens` kwarg, else the role's `max_output_tokens`), `temperature` when the role sets it, `thinkingConfig: {thinkingLevel}` when the role sets `thinking_level` (`minimal`, `low`, `medium`, `high`, `xhigh` as the model accepts). A message the model cannot take (a tool message, an assistant message with tool calls, a non-text block) is a `ValueError` before anything is sent; `bind_tools` raises `NotImplementedError("the gemini provider is text-only")`.

## 3. The reply

Text = the `text` of every part of the first candidate that is not a thought part (`thought: true`), joined. `finishReason` `STOP` -> `finish_reason: "stop"`; `MAX_TOKENS` -> `"length"` (so `harness.llm.is_truncated` is true); any other value lower-cased. No candidate (a blocked prompt: `promptFeedback.blockReason`) -> an empty reply with `finish_reason: "content_filter"` (the callers already ask again once on an unusable reply; nothing is invented). `usage_metadata`: `input_tokens = promptTokenCount`, `output_tokens = candidatesTokenCount + thoughtsTokenCount` (the thinking is output on the bill), `total_tokens`, `input_token_details.cache_read = cachedContentTokenCount`, `output_token_details.reasoning = thoughtsTokenCount`. A reply without `usageMetadata` carries no usage (the harness then has no cost: its existing rule for an unpriced or unmetered call applies).

## 4. Errors, timeouts, retries

An HTTP status of 400 or more raises `httpx.HTTPStatusError` whose text is only "Gemini HTTP <status>" (never Google's body: it can carry anything); the harness already reads `exc.status_code` / `exc.response.status_code` / `retry-after` (harness/llm.py:239-280), so 429 and 5xx are transient and 401, 403, 404 get their fixed sentences. A timeout (`httpx.TimeoutException`) and a connection error propagate as they are (the harness classifies them by name). No retry inside the model (`max_retries` is accepted and ignored, as for the other providers: harness/llm.py retries and bills).

## 5. Config and registry

`providers.gemini: {kind: gemini, api_key_env: GEMINI_API_KEY, key_prefix: "AQ", base_url: ...}`; `prices."gemini:gemini-4-hydrogen": {input: 1.50, output: 7.50, cache_read: 0.075}` (Google's pricing page, paid tier, standard; no length tiers and no promotion listed for this model) and `prices."gemini:gemini-3.8-flash"` once its price is read from Google's page. Role params accepted: `thinking_level`, `temperature`, `max_output_tokens`, `max_retries`, `timeout`; any other key is a `ConfigError` (a typo must not be ignored silently). This change adds the PROVIDER and the PRICES only: no role uses them (the dormant config changes nothing live). Wiring a role (patch reader, number reader) is a separate step, decided by Atha after a measurement.

## 6. Data

Only the provider's own paid-tier terms keep prompts out of Google's training: the key must come from a project with an active billing account (Atha confirmed "berbayar"; the free tier uses prompts and responses to improve Google's products and lets humans read them). Nothing of a repository is sent by this change: the tests use a mock transport, and the first live use is a measured pilot on a chosen role.

## 7. Tests (strict lane: spec review, build, mutants once, precheck, verify_at)

With `httpx.MockTransport` (no network): the request (URL, the header, no key anywhere else, body fields, `max_tokens` kwarg wins over the role's value, system messages joined, thinking level); the reply (text of several parts, thought parts left out, finish reasons including `length` -> truncated, an empty candidate list, usage with thoughts added to the output and cache read, a reply without usage); errors (400/401/403/404/429/500: status readable by `http_status`, transient classification by `is_transient`, the text has neither the body nor the key; a `ReadTimeout` is transient by name); refusals (tool message, assistant with tool calls, non-text block, `bind_tools`); cost (`message_cost` for the measured usage: 8 prompt, 15 candidates, 296 thoughts at $1.50/$7.50); registry (`build_chat_model` makes a `GeminiChat`, a missing key is `MissingApiKey`, an unknown param is `ConfigError`, the key is not in `repr` or `str` of the model, the redactor hides it); the config loads with the provider and the price.

## 8. Not in this change

Tools and thought signatures (stage 2); streaming; explicit caching; wiring any role; the Vertex endpoint; images and audio input.
