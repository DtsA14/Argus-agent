"""Mutants of SPEC_CHAT_SIDE_TOPICS (run once, after the review; the reviewer's list adapted to the code as built). Python mutants run the server tests; page mutants run
the tests that read the page files and the node smokes (the page pin test is left out: a changed page file would fail every server start for a reason that says nothing)."""
import subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
N, A, C, JS, CSS, HTML = "router/topic_notes.py", "router/chat_actions.py", "router/chat.py", "router/chat_static/app.js", "router/chat_static/app.css", "router/chat_static/index.html"
M = [
    ("N1 version true accepted", N, "or isinstance(v, bool) or v != 1", "or v != 1"),
    ("N2 recursion not caught", N, "except (ValueError, UnicodeDecodeError, RecursionError):", "except (ValueError, UnicodeDecodeError):"),
    ("N3 symlink followed on read", N, "os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW)", "os.open(self.path, os.O_RDONLY)"),
    ("N4 size not checked", N, "        if len(data) > SIZE_MAX:\n            return {}, True", "        if False:\n            return {}, True"),
    ("N5 damaged file overwritten", N, "            if damaged:\n                raise Damaged()", "            if False:\n                raise Damaged()"),
    ("N6 part mode left", N, "            os.fchmod(fd, 0o600)", "            pass"),
    ("N7 never replaced", N, "    os.replace(part, self.path)", "    pass"),
    ("N8 no lock", N, "fcntl.flock(lock, fcntl.LOCK_EX)", "pass"),
    ("N9 no prune", N, "                entries = {k: v for k, v in entries.items() if k == tid or exists(k)}", "                pass"),
    ("N10 empty entry kept", N, "            else:\n                entries.pop(tid, None)", "            else:\n                entries[tid] = cur"),
    ("N11 limit off by one", N, "if tid not in entries and len(entries) >= ENTRIES_MAX:", "if tid not in entries and len(entries) > ENTRIES_MAX:"),
    ("N12 unchanged reported changed", N, "            if cur == before:\n                return cur, False", "            if False:\n                return cur, False"),
    ("N13 stored title not checked", N, "if isinstance(t, str) and title_ok(t):", "if isinstance(t, str):"),
    ("N14 archived any truthy", N, 'if e.get("archived") is True:', 'if e.get("archived"):'),
    ("N15 key not an id", N, "if not isinstance(tid, str) or not UI_ID.fullmatch(tid) or not isinstance(e, dict):", "if not isinstance(tid, str) or not isinstance(e, dict):"),
    ("A1 topic checked from cache", A, "chain = self.topic_sessions(tid, fresh=True)\n        if not chain or chain[0]", "chain = self.topic_sessions(tid)\n        if not chain or chain[0]"),
    ("A2 non-root accepted", A, 'if not chain or chain[0]["id"] != tid:', "if not chain:"),
    ("A3 archived any int", A, 'if type(body["archived"]) is not bool:', 'if body["archived"] not in (True, False):'),
    ("A4 extra key accepted", A, "        if set(body) != keys:", "        if False:"),
    ("A5 Foreman title accepted", A, 'if t == "Foreman":', "if False:"),
    ("A6 scrub check dropped", A, "                bad = mr.title_problem(t)\n                if bad or scrub(t) != t:", "                bad = mr.title_problem(t)\n                if bad:"),
    ("A7 empty title does not clear", A, 'clear_title=not vals["title"]', "clear_title=False"),
    ("A8 damaged file found only at write", A, '        if self.notes.damaged():\n            raise Refusal(503, "notes"', '        if False:\n            raise Refusal(503, "notes"'),
    ("A9 view without archived", A, '"title": n.get("title", r.get("title")), "archived": n.get("archived") is True})', '"title": n.get("title", r.get("title"))})'),
    ("A10 view ignores the title", A, '"title": n.get("title", r.get("title")), "archived"', '"title": r.get("title"), "archived"'),
    ("A11 read_manager ignores the rename", A, 'scrub(self.topic_title(key, top["title"]))', 'scrub(top["title"])'),
    ("A12 read_manager keys on the session", A, 'key = sessions[0]["id"] if sessions and idx is not None and idx < TOPIC_WALK else top["id"]', "key = job_id"),
    ("A13 continue card ignores the rename", A, 'return self.topic_title(chain[0]["id"], mj.topic_of(info["data"], newest)["title"]), newest', 'return mj.topic_of(info["data"], newest)["title"], newest'),
    ("C1 write without the audit line", C, "        if not self._audit(a, **rec, attempt=kind):", "        if False:"),
    ("C2 title text in the audit", C, "rec.update(title_chars=", 'rec.update(title=vals["title"], title_chars='),
    ("C3 raw id in the audit", C, 'rec["topic"] = body["topic"][:AUDIT_STR] if UI_ID.fullmatch(body["topic"]) else "bad"', 'rec["topic"] = body["topic"][:AUDIT_STR]'),
    ("C4 archive falls to confirm", C, 'elif route in ("topic_rename", "topic_archive"):', 'elif route == "topic_rename":'),
    ("C5 list without the notes", C, "return self._json(200, a.topics_view())", "return self._json(200, a.topics())"),
    ("J1 archived topic picked", JS, "(t.topics || []).filter(function (x) { return !x.archived; }), pick = null;", "(t.topics || []), pick = null;"),
    ("J2 restore sends true", JS, "sideArchive(t, false); return;", "sideArchive(t, true); return;"),
    ("J3 archiving the open topic keeps it", JS, "if (flag && mgr.topic === t.id) { openNewTopic(); }", "if (false) { openNewTopic(); }"),
    ("J4 escape in the box reaches the drawer", JS, "e.preventDefault(); e.stopPropagation(); side.renaming = null;", "e.preventDefault(); side.renaming = null;"),
    ("J5 poll redraws under the person", JS, "if (!sideBusyDrawing()) { sideDraw(); }", "sideDraw();"),
    ("J6 main not inert", JS, 'document.querySelector("main").inert = true;', ""),
    ("J7 backdrop does nothing", JS, 'sideBack.addEventListener("click", closeSide);', ""),
    ("J8 focus not handed back", JS, "    sideBtn.focus();\n  }\n  function sideSave", "  }\n  function sideSave"),
    ("J9 a tap leaves the drawer open", JS, "function () { closeSide(); openTopic(t.id); }", "function () { openTopic(t.id); }"),
    ("J10 archived row can be opened", JS, "main.disabled = true;", ""),
    ("J11 title sent untrimmed", JS, "title: value.trim() }", "title: value }"),
    ("J12 new topic leaves the drawer open", JS, 'function () { closeSide(); openNewTopic(); });', "openNewTopic);"),
    ("J13 refusal not said", JS, 'sideSay(e && e.message ? String(e.message) : "Could not save");', 'sideSay("");'),
    ("J14 double save allowed", JS, "    if (side.busy) { return; }\n    side.busy = true;", "    side.busy = true;"),
    ("J15 More label over nothing", JS, 'document.getElementById("side-more").hidden = fold.hidden;', ""),
    ("J16 only one menu rule dropped", JS, "side.menu = side.menu === t.id ? null : t.id;", "side.menu = t.id;"),
    ("S1 reduced motion rule dropped", CSS, "@media (prefers-reduced-motion:reduce){#side,#side-backdrop{transition:none}}", ""),
    ("S2 hidden rule dropped", CSS, "#side[hidden],#side-backdrop[hidden]{display:none !important}", ""),
    ("H1 the Topics tab is back", HTML, '      <button type="button" data-tab="jobs"', '      <button type="button" data-tab="topics">Topics</button>\n      <button type="button" data-tab="jobs"'),
    ("H2 the drawer inside main", HTML, "  </main>\n  <div id=\"side-backdrop\" hidden></div>", "  <div id=\"side-backdrop\" hidden></div>\n  </main>"),
]
PY = ["tests/test_chat_topic_notes.py", "tests/test_chat_topics.py", "-q", "-x", "-p", "no:cacheprovider"]
UI = ["tests/test_chat_side_ui.py", "tests/test_chat_ui_node.py", "tests/test_chat_manager_ui.py", "tests/test_chat_ui.py", "tests/test_chat_nav.py", "-q", "-x", "-p", "no:cacheprovider"]
bad = 0
for name, f, old, new in M:
    p = ROOT / f
    src = p.read_text()
    if src.count(old) != 1:
        print(name, "SKIP: pattern count", src.count(old)); bad += 1; continue
    p.write_text(src.replace(old, new))
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", *(PY if f.endswith(".py") else UI)], cwd=ROOT, capture_output=True, text=True, timeout=600)
        killed = r.returncode != 0
    finally:
        p.write_text(src)
    print(name, "KILLED" if killed else "SURVIVED", flush=True); bad += 0 if killed else 1
print("survivors/skips:", bad)
