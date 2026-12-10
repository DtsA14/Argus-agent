"""The coder runs at reasoning effort low and the drafter at the default (Atha 2026-12-09, after the 8-job test in docs/HANDOFF_2026-12-09_pos_kafe.md)."""
from runner import load_config


def test_coder_reasoning_effort_is_low_and_the_drafter_keeps_the_default():
    roles = load_config()["roles"]
    assert roles["coder"]["params"] == {"extra_body": {"reasoning": {"effort": "low"}}}
    assert roles["drafter"]["params"] == {"thinking_level": "medium"}           # 2026-12-10 (Atha): the drafter is Gemini 4 Hydrogen at medium
    assert roles["coder"]["model"] == "openrouter:deepseek/deepseek-v4.1-flash-1017" and roles["drafter"]["model"] == "gemini:gemini-4-hydrogen"
