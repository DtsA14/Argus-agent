# SPEC_INFLIGHT_402 (2026-12-06): an OpenRouter 402 "in-flight requests" is waited for, not a failed turn

Atha (2026-12-06): "Ok boleh bro" to the H28 proposal. Strict lane (`harness/llm.py`: the retry and charge decisions of every model call).

## 1. Evidence

Three PRD jobs in parallel on the PRD writer's role (`max_tokens` 64,000) with $0.18 of credit: two ended WRITE_FAILED within 0.3 s of a call, charged nothing, with the provider's own text "This request would exceed your available credits given your current in-flight requests. Retry after in-flight requests settle, or add credits." (HTTP 402, events of jobs j20261206_19000291 and ...391). OpenRouter holds the worst case of every call in flight against the credit; the credit was not used up. The harness treated every 402 as final and wrote "the credit limit of the API key, or the account balance, is used up (check both)". A job that stops there loses nothing paid (its steps are checkpointed) but needs a human to continue it.

## 2. The change (`harness/llm.py` only)

1. `INFLIGHT_MARK = "in-flight requests"` and `is_inflight_402(exc)`: HTTP status 402 AND the mark in the lower-cased text of the error. Nothing else is matched (a plain 402, "insufficient credits", a key limit: still final).
2. `is_transient(exc)` is true for it; `LLMCaller._rate_limited(exc)` is true for it (not on a free gateway model, as for a 429), so it gets the rate-limit kind: its own `llm.rate_limit_attempts` (4) and the long waits (`rate_limit_delay_s` 30, doubling, at most `rate_limit_max_delay_s` 120; a Retry-After header, when sent and sane, as for a 429). At most three waits of about 30, 60 and 120 s (jittered) before the call fails for good.
3. The charge is unchanged: a gateway 402 is refused before any model ran, nothing is billed (`GATEWAY_REFUSED`); a direct provider's stays worst case. The reservation of the failed attempt is released as for any transient error.
4. The sentence for HTTP 402 (`_PROVIDER_WHY`) says both things: "payment required: the credit limit of the API key, or the account balance, is used up, or the credits do not cover the calls in flight (add credits, or run fewer calls at once)". The provider's own text is still never shown.
5. After the attempts are used up the call fails as before (`LLMCallFailed`, "still failing after N attempts"), and every caller's `provider_failure_reason(402)` shows the new sentence.

## 3. Not in this spec

No waiting for a real empty balance (a 402 without the mark stays final); no automatic continuation of a failed job; no change to the charge, the reservation or the caps; no change to which calls run in parallel.

## 4. Tests and mutants

Fake errors with `status_code` 402 and the provider's text: is transient and rate-limited; retried with the long wait (the injected `sleep`), succeeds on the second attempt, charged nothing; exhausted after `rate_limit_attempts` and then `LLMCallFailed`; a 402 with other text, a 402 with no text, a 429, a 500 behave as before; "in-flight requests" in a 400 or 200 text is not matched; the free-gateway chain does not wait (as a 429); the reason sentence for 402 holds both causes and no provider text; the retry uses `Retry-After` when sent. Mutants: the mark matched without the status; the status matched without the mark; `is_transient` false for it; `_rate_limited` false (short waits); attempts counted with the other kind; the charge worst case for a gateway; the sentence reverted; the mark case-sensitive; any 402 transient.
