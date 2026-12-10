"""SPEC_PROVIDER_KEY_ENV: a provider's own key file named in the environment (ARGUS_KEY_FILE_<PROVIDER>), for the chat's one-file stages. Fake keys, no network."""
import copy
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from router import job as rj  # noqa: E402
from runner import load_config  # noqa: E402

GEM = "AQ.Ab8RN6testkeyvalue1234567890"
OR = "sk-or-v1-" + "a" * 40
DS = "sk-" + "b" * 40
KEYS_GEM = [("gemini", "GEMINI_API_KEY", "gemini", "AQ.")]
KEYS_BOTH = [("gemini", "GEMINI_API_KEY", "gemini", "AQ."), ("openrouter", "OPENROUTER_API_KEY", "openai_compatible", "sk-or-")]


def kf(tmp_path, name, key):
    p = tmp_path / name
    p.write_text(key + "\n")
    p.chmod(0o600)
    return str(p)


# ---- the resolution --------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("files, keys, env, want", [
    (None, KEYS_GEM, {"ARGUS_KEY_FILE_GEMINI": "/g"}, None),                                    # no file at all: the typed-key path is untouched
    ("/one", KEYS_GEM, {}, "/one"),                                                              # no env: as before
    ("/one", KEYS_GEM, {"ARGUS_KEY_FILE_GEMINI": "/g"}, {"gemini": "/g"}),                      # the stage needs only gemini: its own file, the chat's file unused
    ("/one", KEYS_BOTH, {"ARGUS_KEY_FILE_GEMINI": "/g"}, {"gemini": "/g", "openrouter": "/one"}),  # two providers: the env one and the single path for the one left
    ("/one", KEYS_BOTH, {"ARGUS_KEY_FILE_GEMINI": "/g", "ARGUS_KEY_FILE_OPENROUTER": "/o"}, {"gemini": "/g", "openrouter": "/o"}),
    ("/one", KEYS_BOTH, {"ARGUS_KEY_FILE_DEEPSEEK": "/d"}, "/one"),                              # an env file of a provider the stage does not need changes nothing
    ("/one", KEYS_BOTH, {}, "/one"),                                                             # still ambiguous: the later refusal stands
    ({"gemini": "/x", "openrouter": "/y"}, KEYS_BOTH, {"ARGUS_KEY_FILE_GEMINI": "/g"}, {"gemini": "/x", "openrouter": "/y"}),      # the named form is exact
    ("/one", KEYS_GEM, {"ARGUS_KEY_FILE_GEMINI": ""}, "/one"),                                   # an empty variable is no variable
    ("/one", [], {"ARGUS_KEY_FILE_GEMINI": "/g"}, "/one"),                                       # a stage with no key
])
def test_the_files_a_stage_gets(files, keys, env, want):
    assert rj.provider_key_files(files, keys, env) == want


def test_three_providers_and_two_without_a_file_stay_ambiguous():
    keys = KEYS_BOTH + [("deepseek", "DEEPSEEK_API_KEY", "deepseek", "sk-")]
    assert rj.provider_key_files("/one", keys, {"ARGUS_KEY_FILE_GEMINI": "/g"}) == "/one"
    assert rj.provider_key_files("/one", keys, {"ARGUS_KEY_FILE_GEMINI": "/g", "ARGUS_KEY_FILE_DEEPSEEK": "/d"}) == \
        {"gemini": "/g", "deepseek": "/d", "openrouter": "/one"}


# ---- through live() ------------------------------------------------------------------------------------------------------------------------------

def cfg_with(role, model):
    c = copy.deepcopy(load_config())
    c["roles"][role]["model"] = model
    return c


def deps(path):
    return rj.Deps(confirm=lambda text: True, isatty=lambda: True, clock=lambda: "2026-12-10T00:00:00Z", echo=lambda s: None, key_file=path, assume_yes=True)


def test_a_gemini_stage_given_the_chats_one_file_uses_the_gemini_file_from_the_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("ARGUS_KEY_FILE_GEMINI", kf(tmp_path, "g", GEM))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    c = cfg_with("drafter", "gemini:gemini-4-hydrogen")
    with rj.live(deps(kf(tmp_path, "o", OR)), c, ["drafter"], "screen"):
        assert os.environ["GEMINI_API_KEY"] == GEM
    assert "GEMINI_API_KEY" not in os.environ


def test_without_the_environment_the_chats_other_key_never_goes_to_gemini(tmp_path, monkeypatch):
    monkeypatch.delenv("ARGUS_KEY_FILE_GEMINI", raising=False)
    c = cfg_with("drafter", "gemini:gemini-4-hydrogen")
    with pytest.raises(rj.Refused, match="does not look like one gemini key"):
        with rj.live(deps(kf(tmp_path, "o", OR)), c, ["drafter"], "screen"):
            pass
    assert "GEMINI_API_KEY" not in os.environ


def test_a_stage_of_two_providers_takes_the_environment_file_for_one_and_the_chats_file_for_the_other(tmp_path, monkeypatch):
    monkeypatch.setenv("ARGUS_KEY_FILE_GEMINI", kf(tmp_path, "g", GEM))
    for v in ("GEMINI_API_KEY", "OPENROUTER_API_KEY"):
        monkeypatch.delenv(v, raising=False)
    c = cfg_with("drafter", "gemini:gemini-4-hydrogen")
    c["roles"]["coder"]["model"] = "openrouter:deepseek/deepseek-v4.1-flash-1017"
    with rj.live(deps(kf(tmp_path, "o", OR)), c, ["drafter", "coder"], "screen"):
        assert (os.environ["GEMINI_API_KEY"], os.environ["OPENROUTER_API_KEY"]) == (GEM, OR)
    assert "GEMINI_API_KEY" not in os.environ and "OPENROUTER_API_KEY" not in os.environ


def test_the_environment_file_is_checked_like_any_key_file(tmp_path, monkeypatch):
    p = Path(kf(tmp_path, "g", GEM))
    p.chmod(0o644)
    monkeypatch.setenv("ARGUS_KEY_FILE_GEMINI", str(p))
    c = cfg_with("drafter", "gemini:gemini-4-hydrogen")
    with pytest.raises(rj.Refused, match="can be read by others"):
        with rj.live(deps(kf(tmp_path, "o", OR)), c, ["drafter"], "screen"):
            pass


def test_a_stage_that_does_not_use_gemini_ignores_the_variable(tmp_path, monkeypatch):
    monkeypatch.setenv("ARGUS_KEY_FILE_GEMINI", "/nonexistent")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    c = cfg_with("coder", "openrouter:deepseek/deepseek-v4.1-flash-1017")
    with rj.live(deps(kf(tmp_path, "o", OR)), c, ["coder"], "screen"):
        assert os.environ["OPENROUTER_API_KEY"] == OR
