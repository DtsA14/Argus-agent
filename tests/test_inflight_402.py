"""SPEC_INFLIGHT_402: an OpenRouter 402 that says the credits do not cover the calls IN FLIGHT is waited for (its own attempts, the long waits), on a paid gateway model only; a plain
402 stays final. Scripted fake model and a fake sleep: no network, no waiting, no cost."""
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from test_rate_limit_retry import GATEWAY, MSGS, ledger, make, res  # noqa: E402

from harness.errors import LLMCallFailed  # noqa: E402
from harness.llm import INFLIGHT_MARK, is_inflight_402, provider_failure_reason  # noqa: E402
from models.fake import FakeHTTPError, reply  # noqa: E402
from models.registry import ConfigError  # noqa: E402
from runner import load_config  # noqa: E402

TEXT = ("Error code: 402 - {'error': {'message': 'This request would exceed your available credits given your current in-flight requests. "
        "Retry after in-flight requests settle, or add credits.', 'code': 402}}")


def inflight(retry_after=None):
    return FakeHTTPError(402, TEXT, retry_after=retry_after)


def test_the_error_is_recognised_by_status_and_phrase_only():
    assert is_inflight_402(inflight()) and is_inflight_402(FakeHTTPError(402, TEXT.upper())) and INFLIGHT_MARK == "in-flight requests"
    assert not is_inflight_402(FakeHTTPError(402, "payment required")) and not is_inflight_402(FakeHTTPError(402))
    assert not is_inflight_402(FakeHTTPError(402, "This request requires more credits, or fewer max_tokens. You requested up to 64000 tokens, but can only afford 5294"))
    for status in (400, 429, 500, 200):
        assert not is_inflight_402(FakeHTTPError(status, TEXT))
    assert not is_inflight_402(ValueError(TEXT))


def test_an_in_flight_402_waits_and_then_succeeds_and_charges_nothing(tmp_path):
    random.seed(1)
    caller, fake, waits, log = make(tmp_path, [inflight(), inflight(), reply(input_tokens=100, output_tokens=10)], model_ref=GATEWAY)
    r = res()
    caller.call(MSGS, r)
    assert len(fake.calls) == 3 and len(waits) == 2
    done = [e for e in ledger(log) if e["event"] == "llm_call"]
    assert [e["status"] for e in done] == ["transient_error", "transient_error", "ok"]
    for e in done[:2]:
        assert e["charged"] == "none" and e["usd_nano"] == 0 and e["tokens"] == 0 and e["http_status"] == 402 and e["delivery"] == "received"
    assert r.used_usd == pytest.approx(done[2]["usd"])


def test_the_waits_are_the_long_ones_five_of_them_and_bounded(tmp_path, monkeypatch):
    monkeypatch.setattr(random, "random", lambda: 0.999)
    caller, fake, waits, _ = make(tmp_path, [inflight()] * 5 + [reply()], model_ref=GATEWAY)
    caller.call(MSGS, res())
    assert len(waits) == 5 and len(fake.calls) == 6
    assert waits == [pytest.approx(min(120, 1.499 * 30 * 2 ** n)) for n in range(5)] and max(waits) <= 120


def test_the_lowest_jitter_still_gives_the_long_wait(tmp_path, monkeypatch):
    monkeypatch.setattr(random, "random", lambda: 0.0)
    caller, _, waits, _ = make(tmp_path, [inflight()] * 5 + [reply()], model_ref=GATEWAY)
    caller.call(MSGS, res())
    assert waits[0] == pytest.approx(15) and sum(waits) >= 345 - 1e-6


def test_after_the_attempts_it_fails_for_good_with_the_status(tmp_path):
    caller, fake, waits, _ = make(tmp_path, [inflight()] * 6, model_ref=GATEWAY)
    with pytest.raises(LLMCallFailed, match="still failing after 6 attempts"):
        caller.call(MSGS, res())
    assert len(fake.calls) == 6 and len(waits) == 5


def test_the_attempts_are_their_own_number(tmp_path):
    caller, fake, waits, _ = make(tmp_path, [inflight()] * 3 + [FakeHTTPError(429)] * 3 + [FakeHTTPError(500)] * 2 + [reply()], model_ref=GATEWAY)
    caller.call(MSGS, res())
    assert len(fake.calls) == 9 and len(waits) == 8          # 3 + 3 + 2 waits: none of the three kinds used up another's attempts


def test_the_worst_mixed_sequence_does_not_run_off_the_loop(tmp_path):
    caller, fake, _, _ = make(tmp_path, [inflight()] * 5 + [FakeHTTPError(429)] * 3 + [FakeHTTPError(500)] * 2 + [reply()], model_ref=GATEWAY)
    caller.call(MSGS, res())
    assert len(fake.calls) == 11


def test_retry_after_is_used_when_sent_and_bounded(tmp_path):
    caller, _, waits, _ = make(tmp_path, [inflight(retry_after=7), inflight(retry_after=9999), reply()], model_ref=GATEWAY)
    caller.call(MSGS, res())
    assert waits == [7.0, 120.0]


def test_a_plain_402_stays_final_after_one_call(tmp_path):
    caller, fake, waits, _ = make(tmp_path, [FakeHTTPError(402, "payment required"), reply()], model_ref=GATEWAY)
    with pytest.raises(LLMCallFailed):
        caller.call(MSGS, res())
    assert len(fake.calls) == 1 and waits == []


def test_a_direct_provider_in_flight_402_stays_final_and_charged_once(tmp_path):
    caller, fake, waits, log = make(tmp_path, [inflight(), reply()])
    assert caller.gateway is None
    with pytest.raises(LLMCallFailed):
        caller.call(MSGS, res())
    done = [e for e in ledger(log) if e["event"] == "llm_call"]
    assert len(fake.calls) == 1 and waits == [] and len(done) == 1 and done[0]["charged"] == "worst_case"


def test_a_free_gateway_model_fails_at_once_with_no_long_wait(tmp_path):
    caller, fake, waits, _ = make(tmp_path, [inflight(), reply()], model_ref="openrouter:nvidia/nemotron-3.5-lightning:free")
    with pytest.raises(LLMCallFailed):
        caller.call(MSGS, res())
    assert len(fake.calls) == 1 and waits == []


def test_the_reason_a_human_reads_names_both_causes_and_no_provider_text():
    text = provider_failure_reason(402)
    assert "credit limit of the API key" in text and "account balance" in text and "calls in flight" in text and "fewer calls at once" in text
    assert "settle" not in text and "request would exceed" not in text


@pytest.mark.parametrize("bad", [0, True, 1.5, -1, "6"])
def test_a_bad_inflight_setting_is_refused_before_anything_is_sent(tmp_path, bad):
    with pytest.raises(ConfigError, match="llm.inflight_attempts"):
        make(tmp_path, [reply()], inflight_attempts=bad)


def test_config_yaml_has_six_in_flight_attempts_and_the_rate_limit_defaults_are_unchanged():
    llm = load_config()["llm"]
    assert llm["inflight_attempts"] == 6
    assert (llm["rate_limit_delay_s"], llm["rate_limit_max_delay_s"], llm["rate_limit_attempts"]) == (30, 120, 4)
