"""SPEC_GATE_H_ACCEPTED Rev 1 (PENDING H57): gate (h) of the install card stays open when the examples cannot be shown as numbers but the person accepted the number readers' concerns in
writing, and only then. The domain-reader chain and the accepted bundle are stood in for; the card is the real one."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_approve_code as tac  # noqa: E402
from router import approve_code as ac  # noqa: E402
from router import examples_read as er  # noqa: E402

svc = tac.svc
REASON = "angka tata letak adalah pilihan desain penulis, tidak ada angka yang salah"
CLOSED = "ada contoh yang tidak bisa ditampilkan sebagai angka: kartu cacat"


def accepted(reason=REASON, **over):
    return {"applicable": True, "ok": True, "kind": "accepted", "why": "x", "rec": None, "prd_job": "jprd", "item": 1, "accepted": {"reason": reason}, **over}


def card_of(ids, showable=False):
    return [{"id": i, "tier": "after", "showable": showable, "why": "not showable"} for i in ids]


@pytest.fixture
def world(svc, monkeypatch):
    """A card whose item has one example outside the grammar (e4, tier after); the chain and the accepted bundle are set by each test."""
    state = {"chain": accepted(), "cards": card_of(["e4"]), "gathers": 0}
    monkeypatch.setattr(er, "chain", lambda job, jobs_dir, queues_dir=None: state["chain"])

    def gather(jobs_dir, job_id, item):
        state["gathers"] += 1
        if isinstance(state["cards"], Exception):
            raise state["cards"]
        return {"cards": state["cards"]}
    monkeypatch.setattr(er, "gather", gather)
    state["svc"] = svc
    return state


def h_of(world, **kw):
    c = tac.good(world["svc"], examples=kw.pop("examples", (tac.SAME, tac.ODD_AFTER)), **kw)
    return tac.checks(c)["h"], c


def test_an_acceptance_in_writing_opens_h_with_the_reason_and_the_label_in_its_words(world):
    k, c = h_of(world)
    assert k["ok"] is None and k["why"].startswith("tidak berlaku: contoh tidak bisa ditampilkan sebagai angka; keberatan pembaca angka diterima secara tertulis")
    assert REASON in k["why"] and er.ACCEPT_LABEL in k["why"] and "bukan ok dari pembaca" in k["why"]
    assert all(v["ok"] is not False for key, v in tac.checks(c).items() if key == "h")


def test_the_card_is_open_when_nothing_else_is_wrong_and_h_was_the_only_closed_gate(world):
    k, c = h_of(world)
    closed = [key for key, v in tac.checks(c).items() if v["ok"] is False]
    assert c["open"] is (not closed) and "h" not in closed


@pytest.mark.parametrize("chain", [
    {"kind": "ok"}, {"kind": "concerns", "ok": False}, {"kind": "stale", "ok": False}, {"kind": "tidak_terbaca", "ok": False}, {"ok": False}, {"applicable": False},
    {"applicable": False, "kind": "tidak_berlaku"}, {"kind": "accepted", "applicable": False}, {"kind": "accepted", "ok": False}, {"kind": "accepted", "ok": 1}])
def test_anything_but_an_acceptance_in_writing_keeps_h_closed(world, chain):
    world["chain"] = accepted(**chain)
    k, c = h_of(world)
    assert k["ok"] is False and k["why"] == CLOSED and c["open"] is False


def test_an_example_that_was_showable_in_the_accepted_bundle_but_not_on_the_final_tree_keeps_h_closed(world):
    world["cards"] = card_of(["e4"], showable=True)                      # what the human accepted could be shown; the final tree cannot: a defect nobody accepted
    k, _c = h_of(world)
    assert k["ok"] is False and k["why"] == CLOSED and world["gathers"] >= 1


@pytest.mark.parametrize("cards", [[], card_of(["e9"]), [{"id": "e4"}], [None, "x"], RuntimeError("boom"), OSError("gone")])
def test_a_bundle_that_cannot_be_read_or_does_not_name_the_example_fails_closed(world, cards):
    world["cards"] = cards
    k, _c = h_of(world)
    assert k["ok"] is False and k["why"] == CLOSED


SECOND = {"id": "e6", "tier": "whatif", "says": "odd too", "setup": "x = 1", "run": "x", "expect": 1, "overrides": {"src.shop.LIMIT": 1}}


def test_every_unshowable_example_must_have_been_unshowable_in_the_bundle(world):
    world["cards"] = card_of(["e4"])                                    # e6 is missing from the bundle's unshowable set
    k, _c = h_of(world, examples=(tac.SAME, tac.ODD_AFTER, SECOND))
    assert k["ok"] is False and k["why"] == CLOSED


def test_when_the_bundle_names_every_unshowable_example_h_opens(world):
    world["cards"] = card_of(["e4", "e6"])
    k, _c = h_of(world, examples=(tac.SAME, tac.ODD_AFTER, SECOND))
    assert k["ok"] is None


def test_an_unknown_tier_is_never_accepted_even_when_the_bundle_also_could_not_show_it(monkeypatch):
    cls = ac.Install
    monkeypatch.setattr(er, "gather", lambda jobs_dir, job_id, item: {"cards": [{"id": "e4", "tier": "weird", "showable": False}]})
    assert cls._accepted_unshowable(accepted(), [{"id": "e4", "tier": "weird", "showable": False}], "/nowhere") is False
    assert cls._accepted_unshowable(accepted(), [{"id": "e4", "tier": "after", "showable": False}], "/nowhere") is True          # the same bundle, a real tier: accepted
    assert cls._accepted_unshowable(accepted(), [{"id": "e4", "tier": "same", "showable": False}], "/nowhere") is False          # `same` never reaches here, but is not accepted if it did


def test_no_bundle_to_read_and_no_chain_mean_closed():
    cls = ac.Install
    assert cls._accepted_unshowable(accepted(), [{"id": "e4", "tier": "after", "showable": False}], "/nowhere") is False
    assert cls._accepted_unshowable({}, [{"id": "e4", "tier": "after"}], "/nowhere") is False


def test_an_unreadable_examples_block_still_closes_h_even_when_accepted(world):
    text = tac.issue_text(tac.SAME, tac.AFTER).replace("```argus-examples", "```argus-examples json")
    k, c = h_of(world, text=text, examples=(tac.SAME, tac.AFTER))
    assert k["ok"] is False and k["why"] == CLOSED and c["open"] is False


def test_an_unshowable_same_example_beside_the_unshowable_new_one_adds_its_suffix(world):
    k, _c = h_of(world, examples=(tac.ODD_SAME, tac.ODD_AFTER))
    assert k["ok"] is None and k["why"].endswith("1 " + tac.SUFFIX)


def test_nothing_unshowable_nothing_changes_even_with_an_acceptance(world):
    k, _c = h_of(world, examples=(tac.SAME, tac.AFTER))
    assert k["ok"] is True and k["why"] == "ada contoh perilaku baru"


def test_a_long_reason_is_cut_and_shown_as_text(world):
    world["chain"] = accepted(reason="r" * 500)
    k, _c = h_of(world)
    why = k["why"]
    assert "r" * 100 in why and "r" * 401 not in why and er.ACCEPT_LABEL in why


def test_two_ok_readings_with_an_unshowable_example_stay_closed_as_before(world):
    world["chain"] = accepted(kind="ok", accepted=None)
    k, c = h_of(world)
    assert k["ok"] is False and k["why"] == CLOSED
