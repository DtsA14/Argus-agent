"""The coder runs at reasoning effort low and the drafter at the default (Atha 2026-12-09, after the 8-job test in docs/HANDOFF_2026-12-09_pos_kafe.md)."""
from runner import load_config


def test_coder_reasoning_effort_is_low_and_the_drafter_keeps_the_default():
    roles = load_config()["roles"]
    assert roles["coder"]["params"] == {"extra_body": {"reasoning": {"effort": "low"}}}
    assert "params" not in roles["drafter"]
    assert roles["coder"]["model"] == roles["drafter"]["model"] == "openrouter:deepseek/deepseek-v4.1-flash-1017"
