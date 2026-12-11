"""SPEC_LOOSEN_GATE Rev 2 (H42): a queue whose issues still list tests a human must loosen first is released only with the human's own reason: `clash_list`, the one
text (`clash_summary`), `queue go`, the plan card, the plan accept's first stage and `prd check`. Real files in temporary directories; no model."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_chat_cards as tc  # noqa: E402
import test_chat_plan as tp  # noqa: E402
from test_chat_plan import svc  # noqa: E402,F401  (the plan buttons' service)
from test_queue import qe  # noqa: E402,F401  (the queue's helper)
from codetask import issue_writer as iw  # noqa: E402
from router import job as rj  # noqa: E402
from router import queue as rq  # noqa: E402

CL = [{"file": "tests/test_db.py", "line": 54, "why": "the exact column set of transactions: it gains a column"}]
PLAIN = "Title\n\nRules:\n- a rule\n\nEnvironment: demo"
GOOD = "the listed test only reads the old column and is not touched by this issue"


def clashy(text=PLAIN, clashes=CL):
    return iw.with_clashes(text, clashes)


# ---- clash_list ---------------------------------------------------------------------------------------------------------------

def test_clash_list_reads_back_what_with_clashes_writes_with_and_without_a_line():
    got = iw.clash_list(clashy(clashes=[{"file": "tests/a.py", "line": 7, "why": "x: y"}, {"file": "tests/b.py", "line": 0, "why": "no line"}]))
    assert got == [{"file": "tests/a.py", "line": 7, "why": "x: y"}, {"file": "tests/b.py", "line": 0, "why": "no line"}]     # a why with ": " stays whole


def test_clash_list_is_empty_for_everything_that_is_not_a_block():
    loosen = iw.OLD_CLASH_HEADING
    for text in (PLAIN, "", loosen, loosen + "\nnot a clash line", f"before {loosen} after\n- tests/a.py: x", f"```\n{loosen} \n- tests/a.py: x\n```", None, b"x", 5):
        assert iw.clash_list(text) == [], text


def test_an_unparsable_clash_line_keeps_its_text_and_still_counts():
    got = iw.clash_list(iw.OLD_CLASH_HEADING + "\n- just some words with no file")
    assert got == [{"file": "", "line": 0, "why": "just some words with no file"}]


def test_clash_list_does_not_depend_on_the_whitespace_around_the_whole_text():
    text = clashy()
    assert iw.clash_list("\n\n  " + text + "\n  ") != [] and iw.clash_list(text.strip()) == iw.clash_list(text)


# ---- clash_summary and clash_items --------------------------------------------------------------------------------------------

def test_the_summary_is_capped_cleaned_and_says_how_many_more():
    many = [{"file": f"tests/t{i}.py", "line": i + 1, "why": "w" * 60 + "\x1b[31m red"} for i in range(5)]
    texts = [(n, clashy(clashes=many)) for n in (1, 2, 3, 4)]
    s = rq.clash_summary(texts)
    assert s.count("issue 1:") == 4 and "issue 1: and 2 more" in s and "and 1 more issue(s) with a clash list" in s
    assert "issue 4:" not in s.replace("and 1 more issue(s)", "") and "\x1b" not in s and "\n" not in s
    assert rq.clash_summary([(1, PLAIN)]) == "" and rq.clash_items([(1, PLAIN), (3, clashy()), (2, clashy())]) == [2, 3]


def test_a_long_line_and_a_long_text_are_cut():
    long = [{"file": f"tests/t{i}.py", "line": i + 1, "why": "w" * 400} for i in range(3)]
    s = rq.clash_summary([(n, clashy(clashes=long)) for n in (1, 2, 3)])
    assert len(s) <= rq.CLASH_TEXT_MAX and s.endswith("...") and all(len(x) <= rq.CLASH_LINE_MAX for x in s[:-3].split("; ")[:-1])
    one = rq.clash_summary([(1, clashy(clashes=[{"file": "tests/a.py", "line": 1, "why": "w" * 400}]))])
    assert len(one) <= rq.CLASH_LINE_MAX and one.endswith("...")


def test_a_huge_line_number_is_a_line_that_does_not_parse_and_still_counts_never_no_clash():
    text = iw.OLD_CLASH_HEADING + "\n- tests/a.py line " + "9" * 5000 + ": a clash"
    got = iw.clash_list(text)
    assert len(got) == 1 and got[0]["file"] == "" and "tests/a.py line" in got[0]["why"]


def test_a_text_longer_than_the_cap_is_cut_and_loses_its_tail():
    many = [{"file": f"tests/t{i}.py", "line": i + 1, "why": "w" * 400} for i in range(5)]
    s = rq.clash_summary([(n, clashy(clashes=many)) for n in (1, 2, 3, 4)])
    assert len(s) == rq.CLASH_TEXT_MAX and s.endswith("...") and "and 1 more issue(s)" not in s


def test_the_clash_lines_of_the_card_facts_are_scrubbed(svc):
    key = "sk-ant-api03-" + "a" * 40
    tp.setup(svc, texts=[clashy(tc.issue_text(title="One"), [{"file": "tests/a.py", "line": 3, "why": f"a key {key} in the text"}]), tc.issue_text(title="Two")])
    plans = svc.actions.plans
    cf = plans.card_facts(plans.facts(tc.PJOB))
    assert cf["items"][0]["clash"] and key not in str(cf["items"])


# ---- queue go -----------------------------------------------------------------------------------------------------------------

def test_go_refuses_a_clash_list_without_a_reason_and_writes_nothing(qe):
    q = qe.new(issues=[PLAIN, clashy(), PLAIN])
    with pytest.raises(rj.Refused) as e:
        qe.go(q)
    msg = str(e.value)
    assert "issue 2 lists existing tests" in msg and "tests/test_db.py line 54" in msg and "--reason-file" in msg and f"argus queue close {q['id']}" in msg and "nothing was approved" in msg
    assert qe.q(q)["approved"] is None


def test_a_clash_line_that_does_not_parse_still_asks_for_the_reason_at_go(qe):
    odd = PLAIN.replace("\n\nEnvironment: demo", f"\n\n{iw.OLD_CLASH_HEADING}\n- just some words with no file\n\nEnvironment: demo")
    q = qe.new(issues=[odd, PLAIN])
    with pytest.raises(rj.Refused, match="issue 1 lists existing tests"):
        qe.go(q)


def test_go_approves_with_a_reason_and_records_which_issues_it_covered(qe):
    q = qe.new(issues=[PLAIN, clashy(), clashy()])
    done = rq.go(q["id"], sha=rq.list_sha(q)[:12], deps=qe.env.deps, queues_dir=qe.queues, reason=GOOD)
    assert done["approved"]["clash_items"] == [2, 3] and done["approved"]["reason"] == GOOD
    with pytest.raises(rj.Refused, match="already approved"):                    # the approved check still comes first
        rq.go(q["id"], sha=rq.list_sha(q)[:12], deps=qe.env.deps, queues_dir=qe.queues, reason=GOOD)


def test_go_wants_the_reason_rules_for_a_clash_reason_too(qe):
    q = qe.new(issues=[clashy(), PLAIN])
    for bad in ("short", "x" * 501):
        with pytest.raises(rj.Refused):
            rq.go(q["id"], sha=rq.list_sha(q)[:12], deps=qe.env.deps, queues_dir=qe.queues, reason=bad)
    assert qe.q(q)["approved"] is None


def test_a_queue_without_a_clash_list_is_approved_as_before_and_records_none(qe):
    done = qe.go(qe.new())
    assert "clash_items" not in done["approved"] and "reason" not in done["approved"]


def test_the_terminal_and_the_chat_use_the_same_function_for_the_text(qe):
    texts = [(1, clashy())]
    assert rq.clash_summary(texts) in rq.clash_refusal(texts, "q1")


# ---- the plan card, the buttons and the plan accept ----------------------------------------------------------------------------

CLASHY2 = [tc.issue_text(title="One"), clashy(tc.issue_text(title="Two"))]


def test_queue_go_asks_for_a_reason_on_a_clash_list_and_the_cost_line_does_not(svc):
    tp.setup(svc, texts=CLASHY2)                                          # 2.00 for 2 issues against 1.00: the usual cost
    status, out = tp.prep_go(svc, ack="1,2")
    assert status == 409 and "issue 2 lists existing tests" in out["refused"] and "type why you accept it" in out["refused"] and "the cost is" not in out["refused"]
    status, out = tp.prep_go(svc, ack="1,2", reason=GOOD)
    assert status == 200
    flags = out["card"]["flags"]
    assert any("contradict it" in f and "issue 2" in f for f in flags) and not any("a reason is required" in f for f in flags)
    assert out["card"]["issues"][0]["clash"] == [] and out["card"]["issues"][1]["clash"] and "test_db.py line 54" in out["card"]["issues"][1]["clash"][0]


def test_a_clash_list_and_a_high_cost_name_both_in_one_refusal_and_one_reason_covers_both(svc):
    tp.setup(svc, texts=CLASHY2[1:], max_usd=5.0)                         # 5.00 for 1 issue: 5x the usual 1.00
    status, out = tp.prep_go(svc, ack="1")
    assert status == 409 and "the cost is" in out["refused"] and "issue 2 lists" not in out["refused"] and "issue 1 lists existing tests" in out["refused"]
    status, out = tp.prep_go(svc, ack="1", reason=GOOD)
    assert status == 200 and any("a reason is required" in f for f in out["card"]["flags"]) and any("contradict it" in f for f in out["card"]["flags"])


def test_a_plan_without_a_clash_list_still_refuses_a_reason_it_does_not_need(svc):
    tp.setup(svc)
    assert tp.prep_go(svc, ack="1,2", reason=GOOD)[0] == 400


def test_the_button_state_offers_a_reason_for_a_clash_only_plan(svc):
    tp.setup(svc, texts=CLASHY2)
    st = svc.actions.plans.state(tc.PJOB)
    assert st["action"] == "queue_go" and "reason" in st["needs"] and "ack" in st["needs"]


def test_a_clash_text_the_writer_wrote_is_scrubbed_on_the_card(svc):
    key = "sk-ant-api03-" + "a" * 40
    tp.setup(svc, texts=[clashy(tc.issue_text(title="One"), [{"file": "tests/a.py", "line": 3, "why": f"a key {key} in the text"}]), tc.issue_text(title="Two")])
    out = tp.prep_go(svc, ack="1,2", reason=GOOD)[1]
    assert key not in str(out)


# ---- SPEC_CLASH_HEADING (H64): the new heading, the old one still read ---------------------------------------------------------

OLD = iw.OLD_CLASH_HEADING


def old_clashy(clashes=CL):
    """A stored issue as written before H64: the old heading, by hand."""
    lines = PLAIN.split("\n")
    block = [OLD] + [f"- {c['file']}" + (f" line {c['line']}" if c["line"] else "") + f": {c['why']}" for c in clashes]
    return "\n".join(lines[:-1] + [""] + block + [lines[-1]])


def test_with_clashes_writes_the_new_heading_and_never_the_old_one():
    text = clashy()
    assert iw.CLASH_HEADING in text.split("\n") and OLD not in text


def test_the_new_heading_is_one_line_of_at_most_300_characters_and_says_nothing_about_who_changes_the_tests():
    h = iw.CLASH_HEADING
    assert "\n" not in h and 0 < len(h) <= 300 and iw.HEADINGS == (h, iw.OLD_CLASH_HEADING) and h != iw.OLD_CLASH_HEADING
    assert "changed_tests" not in h and "human loosens" not in h and "first" not in h      # true for pytest and vitest alike


def test_an_issue_with_the_old_heading_is_read_as_before_and_one_with_the_new_heading_the_same_way():
    for text in (old_clashy(), clashy()):
        assert iw.clash_list(text) == CL
        assert OLD not in iw.without_clash_list(text) and iw.CLASH_HEADING not in iw.without_clash_list(text)
        assert iw.without_clash_list(text) == PLAIN


def test_a_text_with_both_headings_has_both_lists_and_loses_both():
    both = old_clashy([{"file": "tests/a.py", "line": 1, "why": "old"}]).replace("\nEnvironment: demo",
          "\n\n" + iw.CLASH_HEADING + "\n- tests/b.py line 2: new\nEnvironment: demo")
    assert [c["file"] for c in iw.clash_list(both)] == ["tests/a.py", "tests/b.py"]
    assert iw.without_clash_list(both) == PLAIN


def test_a_heading_sentence_that_is_not_a_whole_line_is_no_clash_list():
    for h in (iw.CLASH_HEADING, OLD):
        assert iw.clash_list(PLAIN + "\nsee: " + h + "\n- tests/a.py: x") == []
        assert iw.clash_list("```\n" + h + " \n- tests/a.py: x\n```") == []
        assert iw.clash_list(PLAIN + "\n" + h) == []                  # a heading with no `- ` line


def test_the_refusal_names_both_ways_out_and_no_longer_says_a_human_must_loosen_first():
    texts = [(1, PLAIN), (2, clashy())]
    assert rq.clash_items(texts) == [2] and rq.clash_items([(1, old_clashy())]) == [1]
    msg = rq.clash_refusal(texts, "q1")
    assert "contradict it" in msg and "must loosen first" not in msg
    assert "loosen them in the repository" in msg and "--reason-file" in msg and "the draft of the issue rewrites them" in msg
