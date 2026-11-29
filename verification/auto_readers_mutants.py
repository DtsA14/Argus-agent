"""Mutants for SPEC_AUTO_PATCH_READERS (F47 phase D2, rev 1). Applied alone; killed = a test FAILED. Run in a throwaway worktree.
Usage: <this> <worktree> <python> [name-part ...]"""
import os
import subprocess
import sys
from pathlib import Path

WT, PY = Path(sys.argv[1]), sys.argv[2]
ONLY = sys.argv[3:]
G, P, B, C, AP, ST, W = "scripts/argus.py", "router/patch_read_run.py", "router/chat_t4b.py", "router/chat.py", "router/chat_apply.py", "router/chat_steps.py", "router/chat_static/app.js"
CLI = ["tests/test_approve_then_read.py"]
RUN = ["tests/test_patch_read_run.py", "-k", "auto"]
CHAT = ["tests/test_chat_readers.py", "tests/test_chat_job_approve.py"]
PAGE = ["tests/test_chat_manager_ui.py"]
M = [
    ("the readers run whatever the disk says", G, CLI, [('        if rj.open_job(o.job, o.jobs_dir).data.get("state") != rj.REVIEW_READY:', "        if False:")]),
    ("the state is taken from the approve not the disk", G, CLI, [('        if rj.open_job(o.job, o.jobs_dir).data.get("state") != rj.REVIEW_READY:', '        if job.data.get("state") != rj.REVIEW_READY:'), ("def _readers_after_approve(o, cfg, deps):", "def _readers_after_approve(o, cfg, deps, job=None):"),
                                                                 ("_readers_after_approve(o, cfg, deps)\n            elif", "_readers_after_approve(o, cfg, deps, job)\n            elif")] if False else [('        if rj.open_job(o.job, o.jobs_dir).data.get("state") != rj.REVIEW_READY:', '        if o.job is None:')]),
    ("a reader failure escapes", G, CLI, [("    except (Exception, KeyboardInterrupt) as e:        # the approve stands whatever the readers do", "    except rj.Refused as e:        # the approve stands whatever the readers do")]),
    ("a Ctrl-C in the readers escapes", G, CLI, [("    except (Exception, KeyboardInterrupt) as e:", "    except Exception as e:")]),
    ("the failure line starts with refused", G, CLI, [('print(f"readers: not run ({type(e).__name__})", file=sys.stderr)', 'print(f"refused: readers not run ({type(e).__name__})", file=sys.stderr)')]),
    ("the reader runs without the auto mark", G, CLI, [("via=\"ui\", auto=True)", "via=\"ui\")")]),
    ("the reader runs without via ui", G, CLI, [("via=\"ui\", auto=True)", "auto=True)")]),
    ("the cap is not passed", G, CLI, [("cap_usd=o.then_read_cap_usd, via=\"ui\"", "via=\"ui\"")]),
    ("the flag is accepted without via ui", G, CLI, [('if o.via != "ui" or not o.yes', "if not o.yes")]),
    ("the flag is accepted without yes", G, CLI, [("or not o.yes or not o.key_file", "or not o.key_file")]),
    ("the flag is accepted without a key file", G, CLI, [("or not o.key_file or not (0 < c <= 2)", "or not (0 < c <= 2)")]),
    ("a zero cap is accepted", G, CLI, [("not (0 < c <= 2)", "not (c <= 2)")]),
    ("a cap above two is accepted", G, CLI, [("not (0 < c <= 2)", "not (0 < c)")]),
    ("the auto mark is not written", P, RUN, [('**({"auto": True} if auto else {}))', ")")]),
    ("the mark is written on a plain run", P, RUN, [('**({"auto": True} if auto else {}))', '**({"auto": True}))')]),
    ("the flag is added when the readers do not follow", B, CHAT, [('"readers_cap": readers["cap_usd"] if readers["auto"] else None}', '"readers_cap": readers["cap_usd"] or 0.2}')]),
    ("the remaining money is passed as the cap", B, CHAT, [('"readers_cap": readers["cap_usd"] if readers["auto"] else None}', '"readers_cap": readers["remaining_usd"] if readers["auto"] else None}')]),
    ("the readers' money is not in the exposure", B, CHAT, [('            return agent + (float(r.get("remaining_usd") or 0.0) if r.get("auto") is True else 0.0)', "            return agent")]),
    ("the readers' money counts only outside the window", B, CHAT, [('            return agent + (float(r.get("remaining_usd") or 0.0) if r.get("auto") is True else 0.0)', '            return agent + (float(r.get("remaining_usd") or 0.0) if r.get("auto") is True and card.get("outside_window") else 0.0)')]),
    ("the reading limit is ignored", B, CHAT, [("            elif ar.reads_today(job_id, self.a.clock()) >= READS_PER_DAY:", "            elif False:")]),
    ("the billed money is ignored", B, CHAT, [("                    out.update(auto=True, cap_usd=cap, remaining_usd=round(cap - billed, 6))", "                    out.update(auto=True, cap_usd=cap, remaining_usd=cap)")]),
    ("a spent cap still runs", B, CHAT, [("                elif cap - billed <= 1e-9:", "                elif False:")]),
    ("an incomplete ledger still runs", B, CHAT, [("                if not complete:", "                if False:")]),
    ("another key still runs", B, CHAT, [("            elif str(rk) != str(ck):", "            elif False:")]),
    ("a failure to compute says it will run", B, CHAT, [('            out.update(auto=False, cap_usd=None, remaining_usd=0.0, reason="the readers\' cap cannot be computed")', "            out.update(auto=True, cap_usd=0.2, remaining_usd=0.2)")]),
    ("the audit line has no readers mark", C, CHAT, [("                rec.update(readers_auto=True, readers_cap_usd=r.get(\"cap_usd\"))", "                pass")]),
    ("the manual limit ignores an automatic approval", AP, CHAT, [('r.get("action") == "job_approve" and r.get("attempt") == "confirm" and r.get("readers_auto") is True', 'False and r.get("action") == "job_approve" and r.get("attempt") == "confirm" and r.get("readers_auto") is True')]),
    ("the manual limit counts any approval", AP, CHAT, [('and r.get("attempt") == "confirm" and r.get("readers_auto") is True and r.get("job") == job_id', 'and r.get("attempt") == "confirm" and r.get("job") == job_id')]),
    ("the manual limit counts an old approval", AP, CHAT, [('r.get("readers_auto") is True and r.get("job") == job_id and parse_time(r["at"]) >= now - DAY', 'r.get("readers_auto") is True and r.get("job") == job_id')]),
    ("the step says the readers follow when they do not", ST, CHAT, [("            if cstate == rj.AGENT_RUNNING and running:", "            if cstate == rj.AGENT_RUNNING:")]),
    ("the step offers a card while the readers read", ST, CHAT, [('                cstep["text"], cstep["act"] = READERS_READING, None', '                cstep["text"] = READERS_READING')]),
    ("final readings are not looked at", ST, CHAT, [("                if a.apply_reply.final_readings(card):", "                if False:")]),
    ("the install cards are not limited", ST, CHAT, [("            elif cstate == rj.REVIEW_READY and self.finals < FINALS_MAX:", "            elif cstate == rj.REVIEW_READY:")]),
    ("the card shows no readers line", W, PAGE, [('    if (card.readers) { fact(c, "Then, by itself", String(card.readers.note));', "    if (card.readers) { ")]),
]
killed = ran = 0
for name, f, T, edits in M:
    if ONLY and not any(o in name for o in ONLY):
        continue
    p = WT / f
    orig = p.read_text()
    text = orig
    if any(text.count(a) != 1 for a, _ in edits):
        print("STALE  ", name, [text.count(a) for a, _ in edits], flush=True)
        continue
    for a, b in edits:
        text = text.replace(a, b, 1)
    p.write_text(text)
    ran += 1
    try:
        r = subprocess.run([PY, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", "-n0", *T], cwd=WT, capture_output=True, text=True, timeout=400,
                           env={**os.environ, "PYTHONPATH": f"{WT}:{WT}/scripts:{WT}/tests"})
        dead = r.returncode != 0
    except subprocess.TimeoutExpired:
        dead = True
    finally:
        p.write_text(orig)
    killed += dead
    print("killed " if dead else "SURVIVED", name, flush=True)
print(f"{killed}/{ran} killed")
