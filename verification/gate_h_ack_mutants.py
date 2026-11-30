"""Mutants for SPEC_GATE_H_ACK (F58, rev 1). Applied alone; killed = a test FAILED. Throwaway worktree.
Usage: <this> <worktree> <python> [name-part ...]"""
import os
import subprocess
import sys
from pathlib import Path

WT, PY = Path(sys.argv[1]), sys.argv[2]
ONLY = sys.argv[3:]
E, A, Q, G, P = "router/examples_read.py", "router/approve_code.py", "router/queue.py", "scripts/argus.py", "router/chat_plan.py"
T = ["tests/test_gate_h_ack.py", "tests/test_approve_code.py", "tests/test_examples_read.py", "tests/test_chat_plan.py"]
M = [
    ("the via is not checked", E, [('ap.get("via") == "ui" and ap.get("sha") == rq.list_sha(q)', 'ap.get("sha") == rq.list_sha(q)')]),
    ("the list sha is not checked", E, [('ap.get("via") == "ui" and ap.get("sha") == rq.list_sha(q) and not q.get("closed")', 'ap.get("via") == "ui" and not q.get("closed")')]),
    ("a closed queue is acknowledged", E, [('ap.get("sha") == rq.list_sha(q) and not q.get("closed")):', 'ap.get("sha") == rq.list_sha(q)):')]),
    ("a queue without a PRD is acknowledged", E, [('if not (q.get("prd") and isinstance(ap, dict)', 'if not (isinstance(ap, dict)')]),
    ("every item is acknowledged", E, [("and n in listed\n        return", "\n        return")]),
    ("the list is ignored for a legacy queue", E, [('return "ack_items" not in ap and q.get("id") in LEGACY_ACKED', 'return q.get("id") in LEGACY_ACKED')]),
    ("any queue is legacy", E, [('return "ack_items" not in ap and q.get("id") in LEGACY_ACKED', 'return "ack_items" not in ap')]),
    ("the legacy list is matched by prefix", E, [('q.get("id") in LEGACY_ACKED', 'str(q.get("id"))[:12] in tuple(x[:12] for x in LEGACY_ACKED)')]),
    ("a crash is not caught", E, [("    except Exception:\n        return False\n\n\ndef _chain_result", "    except ZeroDivisionError:\n        return False\n\n\ndef _chain_result")]),
    ("the acknowledgement is computed before the binding", E, [('    acked["v"] = _chat_acked(q, it)                        # after the binding above: only an item whose issue is the approved one can be acknowledged\n    acked["n"] = it.get("n")\n    present', '    present')]),
    ("the no-examples return forgets the flag", E, [('"the queue item\'s issue has no examples block", chat_acked=acked["v"], chat_acked_item=acked["n"])', '"the queue item\'s issue has no examples block")')]),
    ("h gives true for an acknowledged item", A, [('checks["h"] = _chk("h", None, "tidak berlaku: issue antrean tanpa contoh perilaku baru; Anda menerimanya', 'checks["h"] = _chk("h", True, "tidak berlaku: issue antrean tanpa contoh perilaku baru; Anda menerimanya')]),
    ("the acknowledgement comes before the defect branch", A, [("            if item.get(\"unreadable\") or bad:\n                checks[\"h\"] = _chk(\"h\", False, \"ada contoh yang tidak bisa ditampilkan sebagai angka: kartu cacat\")\n            elif counts", "            if res.get(\"chat_acked\") is True and isinstance(item.get(\"examples\"), list):\n                checks[\"h\"] = _chk(\"h\", None, \"x\")\n            elif item.get(\"unreadable\") or bad:\n                checks[\"h\"] = _chk(\"h\", False, \"ada contoh yang tidak bisa ditampilkan sebagai angka: kartu cacat\")\n            elif counts")]),
    ("a withheld block uses the acknowledgement", A, [('elif res.get("chat_acked") is True and isinstance(item.get("examples"), list):', 'elif res.get("chat_acked") is True:')]),
    ("the acknowledgement text is missing", A, [('(antrean disetujui dari chat, issue " + str(res.get("chat_acked_item")) + " tercatat)" + extra)', '(antrean disetujui dari chat)" + extra)')]),
    ("go accepts an out of range list", Q, [("if not all(isinstance(x, int) and not isinstance(x, bool) and 1 <= x <= n_items for x in ack) or len(set(ack)) != len(ack):", "if not all(isinstance(x, int) for x in ack):")]),
    ("go accepts duplicates", Q, [("or len(set(ack)) != len(ack):", "or False:")]),
    ("go does not store the list", Q, [('**({"ack_items": acked} if acked else {})}', '}')]),
    ("go stores the unsorted list", Q, [("    return sorted(ack)", "    return ack")]),
    ("the command line stores the raw text", G, [("        return [int(x) for x in text.split(\",\")]", "        return text")]),
    ("the chat does not pass the tick", P, [('            if rp_.get("ack"):\n                tail += ["--ack-items", str(rp_["ack"])]', '            if False:\n                tail += ["--ack-items", str(rp_["ack"])]')]),
]
killed = ran = 0
for name, f, edits in M:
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
