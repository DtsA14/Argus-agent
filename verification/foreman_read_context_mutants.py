"""Mutants of SPEC_FOREMAN_READ_CONTEXT (PR 2; run once, after the review; the reviewer's list adapted to the code as built). `new` may be a function of the source."""
import re, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
MJ, MR, CA, CH, JS, RE = "router/manager_job.py", "router/manager_route.py", "router/chat_actions.py", "router/chat.py", "router/chat_static/app.js", "router/route_eval.py"
def drop_line(marker):
    return lambda src: "\n".join(l for l in src.split("\n") if marker not in l)
M = [
    ("M1 duplicates accepted", MJ, " or len(set(value)) != len(value)", ""),
    ("M2 more than five accepted", MJ, "len(value) > READABLE_MAX", "len(value) > 50"),
    ("M3 an unknown name accepted", MJ, "unknown = sorted(x for x in value if x not in known)", "unknown = []"),
    ("M4 an empty list needs the section", MJ, "    if value:\n        try:\n            known = ppr.repos(cfg)", "    if True:\n        try:\n            known = ppr.repos(cfg)"),
    ("M5 the session does not freeze the list", MJ, '"readable_repos": list(m["readable_repos"]), **extra_inputs}', '"readable_repos": [], **extra_inputs}'),
    ("M6 the session's frozen list is ignored", MJ, 'allowed = frozen & set(m["readable_repos"]) & set(ppr.repos(cfg))', 'allowed = set(m["readable_repos"]) & set(ppr.repos(cfg))'),
    ("M7 a revocation does not reach open sessions", MJ, 'allowed = frozen & set(m["readable_repos"]) & set(ppr.repos(cfg))', 'allowed = frozen & set(ppr.repos(cfg))'),
    ("M8 any state is a finished reading", MR, 'job.get("state") != "REPORT_READY" or not isinstance(report, dict)', 'not isinstance(report, dict)'),
    ("M9 the quote goes in", MR, '"note": _one_line(f["note"], READ_NOTE_MAX)[0]})', '"note": _one_line(f["note"], READ_NOTE_MAX)[0], "quote": f.get("quote")})'),
    ("M10 the unknowns are left out", MR, '"evidence": evidence, "unknown": unknown,', '"evidence": evidence, "unknown": [],'),
    ("M11 the answer is not cut", MR, "_one_line(report[\"answer\"], READ_ANSWER_MAX)", "_one_line(report[\"answer\"], READ_ANSWER_MAX * 10)"),
    ("M12 the evidence is not cut", MR, "if len(evidence) >= READ_EVIDENCE_MAX:", "if len(evidence) >= 99:"),
    ("M13 three readings", MR, "READ_PARTS_MAX = 2 ", "READ_PARTS_MAX = 3 "),
    ("M14 the line is not bounded", MR, "while len(_line(part)) > READ_LINE_MAX:", "while False:"),
    ("M15 control characters stay", MR, 'c in "\\n\\t " or unicodedata.category(c)[0] != "C" and unicodedata.category(c) not in ("Zl", "Zp")', "True"),
    ("M16 the line is not frame-safe", MR, "return frame_safe(json.dumps(part, ensure_ascii=False, sort_keys=True))", "return json.dumps(part, ensure_ascii=False, sort_keys=True)"),
    ("M17 the repair tag is not inert", MR, "capability_sheet|problem)", "capability_sheet)"),
    ("M18 the prompt is not rebuilt inside live", MJ, None, drop_line("# again, now that the key is registered")),
    ("M19 the prompt is not scrubbed", MJ, "return scrub_value(mr.user_prompt(", "return (mr.user_prompt("),
    ("M20 the bounds do not count the block", MJ, "+ 4096 + mr.READ_BLOCK_MAX", "+ 4096"),
    ("M21 a part does not set the flag", MJ, "if evidenced(d, parts):", "if False:"),
    ("M22 the flag clears", MJ, 'return bool(parts) or inp.get("evidence") is True or any(isinstance(e, dict) and e.get("evidence") is True for e in data.get("conversation") or [])', "return bool(parts)"),
    ("M23 a continuation drops the flag", MJ, '**({"evidence": True} if evidenced(pd) else {})}', "}"),
    ("M24 the commit is not checked", MR, ' \\\n            or not FULL_SHA.fullmatch(inp["commit"])', ""),
    ("M25 a symlink is followed", MJ, "os.open(path, os.O_RDONLY | os.O_NOFOLLOW)", "os.open(path, os.O_RDONLY)"),
    ("M26 the size is not limited", MJ, "    if len(raw) > READ_FILE_BYTES:\n        return None", "    if False:\n        return None"),
    ("M27 the job named in the file is not checked", MJ, 'if job is not None and job.get("job") == it["job"] else None', "if job is not None else None"),
    ("M28 the instruction does not say answer yourself", MR, "answer it yourself in ", "answer it in "),
    ("M29 the card text for a list is the old one", CA, "        if not names:\n            return \"no repository content is sent\"", "        if True:\n            return \"no repository content is sent\""),
    ("M30 the card text for an empty list is the new one", CA, "        if not names:\n            return \"no repository content is sent\"", "        if False:\n            return \"no repository content is sent\""),
    ("M31 the live text ignores the list", MJ, '("no repository content is sent" if not d["inputs"].get("readable_repos") else', '("no repository content is sent" if True else'),
    ("M32 the continuation note ignores the flag", CA, "if self._evidenced(continues):", "if False:"),
    ("M33 the source drops the flag", CA, '"edited": edited, **({"evidence": True} if e.get("evidence") is True else {})}, rest', '"edited": edited}, rest'),
    ("M34 the card is not one_tap false", CA, '**({"one_tap": False} if src.get("evidence") else {})}', "}"),
    ("M35 the note is the plain one", CA, '"source_note": SOURCE_NOTE_EVIDENCE if src.get("evidence") else SOURCE_NOTE,', '"source_note": SOURCE_NOTE,'),
    ("M36 the audit lacks the flag", CH, ', evidence=card["source"].get("evidence") is True)', ")"),
    ("M37 read_manager drops the flag", CA, '**({"evidence": True} if e.get("evidence") is True else {}), "at": e.get("at"),', '"at": e.get("at"),'),
    ("M38 one tap ignores the source flag", JS, "card.one_tap === false || (card.source && card.source.evidence === true)", "card.one_tap === false"),
    ("M39 one tap ignores one_tap false", JS, "card.one_tap === false || (card.source && card.source.evidence === true)", "(card.source && card.source.evidence === true)"),
    ("M40 the card by itself ignores the flag", JS, "!lastE.used && !lastE.evidence &&", "!lastE.used &&"),
    ("M41 route_eval builds its own context", RE, 'mr.turn_context(c.get("steps"), c.get("parts"), c.get("context"))', 'c.get("context")'),
]
TESTS = ["tests/test_foreman_read_context.py", "tests/test_manager_job.py", "tests/test_manager_route.py", "tests/test_chat_manager.py", "tests/test_chat_manager_proposal.py",
         "tests/test_foreman_read_route.py", "tests/test_chat_ui_node.py", "tests/test_route_eval.py", "-q", "-x", "-p", "no:cacheprovider"]
bad = 0
only = set(sys.argv[1:])
for name, f, old, new in M:
    if only and name.split()[0] not in only:
        continue
    p = ROOT / f
    src = p.read_text()
    if old is None:
        mut = new(src)
        if mut == src:
            print(name, "SKIP: no change", flush=True); bad += 1; continue
    else:
        if src.count(old) != 1:
            print(name, "SKIP: pattern count", src.count(old), flush=True); bad += 1; continue
        mut = src.replace(old, new)
    p.write_text(mut)
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", *TESTS], cwd=ROOT, capture_output=True, text=True, timeout=600)
        killed = r.returncode != 0
    finally:
        p.write_text(src)
    print(name, "KILLED" if killed else "SURVIVED", flush=True); bad += 0 if killed else 1
print("survivors/skips:", bad)
