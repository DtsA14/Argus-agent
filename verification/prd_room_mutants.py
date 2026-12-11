"""Mutants for SPEC_PRD_ROOM Rev 1 (the PRD room): each applied alone in a copy of the tree, the named tests run with -x; killed = a test failed (an
error or a skip is not a kill). A mutant is a list of (old, new) replacements in one file, each `old` present exactly once.
Usage: prd_room_mutants.py <tree> <python>"""
import subprocess
import sys
from pathlib import Path

WT, PY = Path(sys.argv[1]), sys.argv[2]
C, H, J = "router/cards.py", "router/chat.py", "router/chat_static/app.js"
TP = ["tests/test_prd_room.py"]
TU = ["tests/test_prd_room_ui.py", "tests/test_chat_ui.py"]
M = [
    ("route: outside the Sec-Fetch-Site gate", H, [('            if len(sites) > 1 or (sites and sites[0] not in ("same-origin", "none")):',
                                                    '            if not path.startswith("/api/prd-room/") and (len(sites) > 1 or (sites and sites[0] not in ("same-origin", "none"))):')], TP),
    ("journey: a CLOSED queue chosen (Disetujui done)", C, [('                if q is not None and q.get("state") == "CLOSED":\n                    continue',
                                                            '                if False:\n                    continue')], TP),
    ("board: a queue of another version mapped", C, [('same = (latest_shown is not None and latest_shown[2] and isinstance(sha, str)\n                            and sha == latest_shown[1].get("folder_sha"))',
                                                      "same = True")], TP),
    ("board: terpasang for any job", C, [('            if item.get("applied"):\n                status = "terpasang"', '            if item.get("job"):\n                status = "terpasang"')], TP),
    ("versions: renumbered after the cut", C, [("t, version = turns[pos], pos + 1", "t, version = turns[pos], pos - first + 1")], TP),
    ("conversation: not bounded", C, [('[-ROOM_CONV_MAX:]:', '[:]:')], TP),
    ("conversation: any sender", C, [('if isinstance(m, dict) and m.get("from") in ("human", "writer")][-ROOM_CONV_MAX:]', 'if isinstance(m, dict) and m.get("from")][-ROOM_CONV_MAX:]')], TP),
    ("conversation: cut before the scrub", C, [('            text = self.s(m.get("text"))                          # scrubbed whole, then cut (Rev 1 R5)\n            if len(text) > ROOM_TEXT_MAX:\n                text = text[:ROOM_TEXT_MAX] + ROOM_CUT',
                                                '            raw = m.get("text") if isinstance(m.get("text"), str) else ""\n            text = self.s(raw[:ROOM_TEXT_MAX]) + (ROOM_CUT if len(raw) > ROOM_TEXT_MAX else "")')], TP),
    ("text only: not honoured", C, [("            text_only = k2.job_text_only(data)\n            spent", "            text_only = False\n            spent")], TP),
    ("folder: a symlink followed", C, [('            dfd = _open_dir(f"prd-{turn}", jfd)\n        except OSError:\n            return None, "folder tidak terbaca", 0',
                                        '            dfd = os.open(f"prd-{turn}", os.O_RDONLY | os.O_DIRECTORY, dir_fd=jfd)\n        except OSError:\n            return None, "folder tidak terbaca", 0')], TP),
    ("route: 200 for a job that is not a PRD", C, [('            if data is None or data.get("kind") != "prd" or not isinstance(data.get("inputs"), dict):\n                return None\n            i = data["inputs"]\n            text_only',
                                                    '            if data is None or not isinstance(data.get("inputs"), dict):\n                return None\n            i = data["inputs"]\n            text_only')], TP),
    ("folder: TURN check dropped", C, [('        if not isinstance(turn, str) or not TURN.fullmatch(turn):\n            return None, "nama giliran tidak sah", 0',
                                        '        if not isinstance(turn, str):\n            return None, "nama giliran tidak sah", 0')], TP),
    ("waiting: the colon form only", C, [('r"[: ]", nxt)', 'r":", nxt)')], TP),
    ("waiting: item 1 matches item 12", C, [('re.match(r"item " + str(n) + r"[: ]", nxt)', 'nxt.startswith("item " + str(n))')], TP),
    ("board: stopped missing for a failed job", C, [('status, stopped = "dikerjakan", job_state in rq.FAILED', 'status, stopped = "dikerjakan", False')], TP),
    ("board: a CLOSED queue shown as belum_mulai", C, [('                issues = unknown("antrean ditutup")',
                                                        '                issues = [{"n": n, "title": t, "status": "belum_mulai", "stopped": False, "waiting_for": "antrean ditutup", "job": None, "job_state": None} for n, t in titles]')], TP),
    ("diff: over the raw issue file (examples block)", C, [('texts[f"issue-{n}.md"] = self.s(eg.without_block(raw))', 'texts[f"issue-{n}.md"] = self.s(raw)')], TP),
    ("budget: removed", C, [("            budget = ROOM_BYTES\n", "            budget = 10 ** 12\n")], TP),
    ("versions: superseded not set", C, [('superseded = bool(files.pop("__superseded__"))', 'files.pop("__superseded__"); superseded = False')], TP),
    ("versions: bound not set", C, [('                bound = rp.folder_sha(files) == t.get("folder_sha") if n_items else False\n                texts', '                bound = True\n                texts')], TP),
    # equivalent by construction, kept to show it: the texts that are diffed are built from PRD.md and issue-N.md by name, so the marker cannot reach a diff
    ("versions: the SUPERSEDED marker kept in the files (equivalent)", C, [('superseded = bool(files.pop("__superseded__"))', 'superseded = bool(files.get("__superseded__"))')], TP),
    ("diff: changed lines not bounded", C, [("left = ROOM_DIFF_MAX - total", "left = 10 ** 9 - total")], TP),
    ("diff: a too long file compared", C, [("        if len(a) > ROOM_DIFF_LINES_MAX or len(b) > ROOM_DIFF_LINES_MAX:", "        if False:")], TP),
    ("page: placeholder without (segera)", J, [('var b = el("button", "soon", label + " (segera)");', 'var b = el("button", "soon", label);')], TU),
    ("page: placeholder not disabled", J, [("    b.disabled = true;\n    return b;\n  }\n  function roomButton", "    return b;\n  }\n  function roomButton")], TU),
    ("page: a listener on a placeholder", J, [("    b.disabled = true;\n    return b;\n  }\n  function roomButton", '    b.disabled = true;\n    b.addEventListener("click", function () { drawRoom(); });\n    return b;\n  }\n  function roomButton')], TU),
    ("page: a placeholder that prepares", J, [("    b.disabled = true;\n    return b;\n  }\n  function roomButton", '    b.disabled = true;\n    b.onclick = function () { prepare({ job: room.id }); };\n    return b;\n  }\n  function roomButton')], TU),
    ("page: the version selector with one version", J, [("    if (vs.length >= 2) {", "    if (vs.length >= 1) {")], TU),
    ("page: cardSeq not checked", J, [('      if (seq !== cardSeq || mode !== "cards") { return; }\n      if (room.id !== id)', '      if (mode !== "cards") { return; }\n      if (room.id !== id)')], TU),
    ("page: the diff drawn with innerHTML", J, [('(f.hunks || []).forEach(function (h) { pre.appendChild(el("div", "dl " + (h.kind === "add" ? "add" : "del"), (h.kind === "add" ? "+ " : "− ") + h.text)); });',
                                                 '(f.hunks || []).forEach(function (h) { pre.innerHTML += "<div>" + h.text + "</div>"; });')], TU),
    ("page: openCard not set", J, [('    openCard = id;\n    openKind = "room";', '    openKind = "room";')], TU),
    ("page: room falls through to showPlan after a confirm", J, [('} else if (openKind === "room") { showRoom(openCard); } else { showPlan(openCard); }', '} else { showPlan(openCard); }')], TU),
    ("page: room code outside its markers", J, [("  // ---- /ROOM\n", ""), ("  function showRoom(id) {\n", "  // ---- /ROOM\n  function showRoom(id) {\n")], TU),
    ("page: the diff toggle draws no sign", J, [('(h.kind === "add" ? "+ " : "− ") + h.text', 'h.text')], TU),
    ("page: no fold for a long message", J, [("    var long = text.length > 300;", "    var long = false;")], TU),
    # the Opus review of the build (2026-12-11)
    ("diff: parsed from diff text, a '---' or '++x' line dropped", C, [("""        for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
            if op in ("replace", "delete"):                       # from the opcodes, never by parsing diff text: a "---" line is content
                hunks += [{"kind": "del", "text": x} for x in a[i1:i2]]
            if op in ("replace", "insert"):
                hunks += [{"kind": "add", "text": x} for x in b[j1:j2]]""",
        """        for line in difflib.unified_diff(a, b, n=0, lineterm=""):
            if line.startswith(("---", "+++", "@@")):
                continue
            if line[:1] in ("+", "-"):
                hunks.append({"kind": "add" if line[0] == "+" else "del", "text": line[1:]})""")], TP),
    ("diff: files still compared after the shown lines are used up", C, [("                    if total >= ROOM_DIFF_MAX:", "                    if False:")], TP),
    ("diff: no bound on the lines compared in one answer", C, [("                    if work + lines > ROOM_DIFF_WORK:", "                    if False:")], TP),
    ("queue: read unguarded (an error is a 404)", C, [('                q = self.queue(r["id"])', '                q = self._queue(r["id"])')], TP),
    ("queue: an unreadable queue not counted as approved", C, [('                    steps[1].update(done=True, detail="antrean " + qid)\n                    steps[2]["detail"] = ROOM_QUEUE_UNREAD',
                                                                '                    steps[2]["detail"] = ROOM_QUEUE_UNREAD')], TP),
    ("board: R1 without 'latest bound'", C, [("latest_shown is not None and latest_shown[2] and isinstance(sha, str)", "latest_shown is not None and isinstance(sha, str)")], TP),
    ("board: the latest turn's queue called another version", C, [('                    if not same and isinstance(sha, str) and turns and sha == turns[-1].get("folder_sha"):', "                    if False:")], TP),
    ("folder: any error called too big", C, [("ROOM_TOO_BIG if _bigger(dfd, name, left, limit) else", "ROOM_TOO_BIG if True else")], TP),
    ("title: from the raw file", C, [('"title": texts[f"issue-{n}.md"].split("\\n", 1)[0]', '"title": self.s(raw.split("\\n", 1)[0])')], TP),
    ("page: the mode not checked on a late answer", J, [('      if (seq !== cardSeq || mode !== "cards") { return; }\n      if (room.id !== id)', '      if (seq !== cardSeq) { return; }\n      if (room.id !== id)')], TU),
    ("page: the document folded", J, [('    box.appendChild(el("p", "msg", v.prd_md || ""));', '    roomText(box, "p" + v.version, v.prd_md || "");')], TU),
    ("page: the picked version kept after a new version", J, [("      else if (!room.data || room.data.latest !== d.latest) { room.version = null; room.diff = false; }", "")], TU),
]

if __name__ == "__main__":
    killed, survived = 0, []
    for name, f, reps, tests in M:
        p = WT / f
        orig = p.read_text()
        text = orig
        for old, new in reps:
            assert text.count(old) == 1, (name, old[:60], text.count(old))
            text = text.replace(old, new, 1)
        p.write_text(text)
        try:
            r = subprocess.run([PY, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", *tests], cwd=WT, capture_output=True, text=True, timeout=900)
        finally:
            p.write_text(orig)
        last = (r.stdout.strip().splitlines() or [""])[-1]
        k = "failed" in last
        killed += k
        if not k:
            survived.append(name)
        print(f"{'KILLED  ' if k else 'SURVIVED'} {name}: {last}", flush=True)
    print(f"{killed}/{len(M)} killed" + (f"; survived: {survived}" if survived else ""))
