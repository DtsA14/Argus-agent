"""SPEC_PRD_CHECKS_H8_H10 / PENDING H8: the path and /api checks of router/prd.py apply only to repositories on `prd_writer.viewer_repos`; a key that is absent checks every repository."""
import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_drafter as td  # noqa: E402
from test_prd_stage import Folder, qe  # noqa: E402,F401
from models.registry import ConfigError  # noqa: E402
from router import k2  # noqa: E402
from runner import load_config  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LINE = "Add `GET /kasir` and `GET /produk`, the cashier and product pages."


def folder(qe, tmp_path, viewer_repos="absent", items=None):
    pw = qe.cfg.setdefault("prd_writer", {})
    pw.pop("viewer_repos", None)
    if viewer_repos != "absent":
        pw["viewer_repos"] = viewer_repos
    return Folder(qe, tmp_path).write(texts=[f"{td.ISSUE}\n\n{LINE}", f"{td.ISSUE}\n\nitem 2"], items=items)


def blocks(fo):
    text, ok = fo.check()
    return [l for l in text.splitlines() if l.startswith("BLOCK")], ok, text


def test_without_the_key_every_repository_is_checked_as_before(qe, tmp_path):
    b, ok, _ = blocks(folder(qe, tmp_path))
    assert not ok and any("/kasir but it is not in this item's paths" in l for l in b)


def test_a_listed_repository_is_checked(qe, tmp_path):
    b, ok, _ = blocks(folder(qe, tmp_path, ["demo"]))
    assert not ok and any("/kasir but it is not in this item's paths" in l for l in b)


def test_a_repository_that_is_not_listed_needs_no_declared_paths_and_the_report_says_so(qe, tmp_path):
    b, ok, text = blocks(folder(qe, tmp_path, ["argus-viewer"]))
    assert ok and b == [] and "NOT checked" in text and "demo is not on prd_writer.viewer_repos" in text


def test_an_empty_list_means_no_repository_is_a_viewer_repository(qe, tmp_path):
    assert blocks(folder(qe, tmp_path, []))[1] is True


def test_for_an_unlisted_repository_declared_paths_are_not_judged_either(qe, tmp_path):
    fo = folder(qe, tmp_path, ["argus-viewer"], items=[{"n": 1, "paths": [{"side": "ledger", "path": "/api/x", "via_proxy": False}]}, {"n": 2}])
    assert blocks(fo)[1] is True


def test_for_an_unlisted_repository_the_fields_are_still_checked(qe, tmp_path):
    fo = folder(qe, tmp_path, ["argus-viewer"], items=[{"n": 1, "fields": ["JOB_FIELDS.repo"]}, {"n": 2}])
    b, ok, _ = blocks(fo)
    assert not ok and any("field JOB_FIELDS.repo" in l for l in b)


def test_for_an_unlisted_repository_the_item_shape_is_still_checked(qe, tmp_path):
    b, ok, _ = blocks(folder(qe, tmp_path, ["argus-viewer"], items=[{"n": 1, "bogus": 1}, {"n": 2}]))
    assert not ok and any("only the keys" in l for l in b)


def test_approve_follows_the_check_for_an_unlisted_repository(qe, tmp_path):
    fo = folder(qe, tmp_path, ["argus-viewer"])
    assert fo.approve() is not None


def test_a_malformed_key_at_runtime_checks_every_repository(qe, tmp_path):
    for i, bad in enumerate(("kasir", [1], {"a": 1}, None)):
        sub = tmp_path / f"m{i}"
        sub.mkdir()
        b, ok, _ = blocks(folder(qe, sub, bad))
        assert not ok, bad


def test_the_real_config_lists_the_viewer_repositories_and_loads():
    c = load_config(ROOT / "config.yaml")
    assert k2.viewer_repos(c) == ["argus-viewer", "argus-ledger"] and k2.problems(c) == []
    assert set(k2.viewer_repos(c)) <= set(c["issue_writer"]["repos"])


@pytest.mark.parametrize("bad,why", [("pos-kafe-x", "not a key of issue_writer.repos"), ("nope", "list of repository names")])
def test_load_refuses_an_unknown_name_and_a_non_list(tmp_path, bad, why):
    import yaml
    c = copy.deepcopy(load_config(ROOT / "config.yaml"))
    c["prd_writer"]["viewer_repos"] = ["pos-kafe-x"] if bad == "pos-kafe-x" else "nope"
    p = tmp_path / "c.yaml"
    p.write_text(yaml.safe_dump(c))
    with pytest.raises(ConfigError, match=why):
        load_config(p)


def test_a_non_string_entry_is_refused_at_load(tmp_path):
    import yaml
    c = copy.deepcopy(load_config(ROOT / "config.yaml"))
    c["prd_writer"]["viewer_repos"] = ["argus-viewer", 3]
    p = tmp_path / "c.yaml"
    p.write_text(yaml.safe_dump(c))
    with pytest.raises(ConfigError, match="list of repository names"):
        load_config(p)
