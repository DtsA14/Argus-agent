# SPEC_GEMINI_TOOLS, Rev 0 (2026-12-10) - stage 2 of the Gemini provider

Light lane (Atha, 2026-12-10: "Ok versi ringan"): no separate Opus review; the risk is in the memo and the replay, so those carry the tests and the mutants. The adapter is dormant (no role uses it) until a config PR says so.

**Why:** Atha wants Gemini 4 Hydrogen as the drafter and the issue writer. Both work through tools (ReadFile, SearchFiles, SubmitDraft...). Stage 1 refuses tools (`bind_tools` raises).

## What changes

1. **`GeminiChat.bind_tools(tools, tool_choice=None)`** returns a copy that sends `tools: [{"functionDeclarations": [...]}]` (each from `convert_to_openai_function(t)`: name, description, and `parameters` sent as `parametersJsonSchema`, the full JSON schema) and a `toolConfig` from `tool_choice`: none -> omitted (AUTO), "auto" -> AUTO, "any"/"required" -> ANY, "none" -> NONE, a tool name -> ANY with `allowedFunctionNames`; anything else is a ValueError before sending.
2. **A reply with function calls** becomes an `AIMessage` with `tool_calls` (`name`, `args`, `id`). The id is Google's `id` when it sends one, else `gemini_<index>_<sha8 of name+args>` (deterministic: a replay gets the same id). Arguments that are not an object go to `invalid_tool_calls`. `finish_reason` stays "stop".
3. **Thought signatures.** The reply's `parts` are kept verbatim in `additional_kwargs["gemini_parts"]` when any part is a function call or carries a `thoughtSignature` (a plain text reply is exactly as in stage 1). When that message is sent back, those parts are sent as they came (Google: the signature must come back unchanged, or a later call answers 400). A reply that came from another provider has no `gemini_parts`: its tool calls go out as plain `functionCall` parts.
4. **Tool results.** A `ToolMessage` becomes a `functionResponse` part `{name, response: {result: <text>}}` (name from the earlier call of the same id; an id with no earlier call is refused) in a user turn; consecutive results and a following human text merge into one user turn; parts of one role merge by extending the part list.
5. **The memo.** `harness/steps.py` `message_to_json`/`message_from_json` carry `gemini_parts` as they carry DeepSeek's `reasoning_content`, so a resumed run sends the same signatures. `harness/llm.py` `_sent_text` counts the signature strings (they are sent and are not in `_text`); `prompt_hash` and memo keys are unchanged.
6. **Not changed:** the key handling, the errors (status only), usage mapping, `thinking_level`, `bind_tools` for no tools (the harness calls it only with tools).

## Tests and mutants

Scripted `httpx.MockTransport`: declarations and toolConfig; a call parsed with and without Google's id; parallel calls (signature only on the first part); a round trip whose second request carries the signature verbatim; a request that would 400 without it (the mock checks); memo round trip (`message_to_json` then `from_json`, same request bytes); a text reply unchanged; invalid args; unknown tool_choice; a tool result with no earlier call; the counter covers the signature. Mutants: drop `gemini_parts` from the memo; send reconstructed parts instead of the stored ones; id not deterministic; wrong role for results; unmerged consecutive results; tool_choice map; signature not counted.

## Live check (needs the key, Atha's rule: only the provider-prefixed `--key-file` form)

`argus.py gemini-tools-check`: one round trip with a harmless two-tool task (no repository data): the reply's tool calls, whether a signature came, the second call's answer, the usage and the cost. Run by me with `--key-file gemini=...`; costs about a cent.

## Out of scope

Parallel-call ordering rules beyond the above, streaming, explicit caching, wiring any role (a config PR after the pilot).
