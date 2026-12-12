"""Mutants of SPEC_PRD_PLAIN (F76; run once after the build, the spec's list (section 4 and R10) adapted to the code as built)."""
import subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
PW, IW, PJ, CA, JS = "codetask/prd_writer.py", "codetask/issue_writer.py", "router/prd_job.py", "router/cards.py", "router/chat_static/app.js"
PY = ["tests/test_prd_writer.py", "tests/test_example_prd.py", "tests/test_example_writer.py", "tests/test_prd_room.py"]
UI = ["tests/test_prd_room_ui.py"]                 # the page mutants: only the room's page tests (a changed app.js no longer matches its pin, which other tests would catch for the wrong reason)
M = [
    ("M1 a missing plain is not reported", PW, [('        soft.append(f"{where} is missing: send {{title, text, label, line}} on every item" if p is None else f"{where} must be an object {{title, text, label, line}}")',
                                                 '        soft.append(f"{where} must be an object {{title, text, label, line}}") if p is not None else None')], PY),
    ("M2 any label is accepted", PW, [("    if label not in PLAIN_LABELS:", "    if label is None:"),
                                      ('"label": PLAIN_LABELS[PLAIN_LABELS.index(label)]', '"label": label')], PY),
    ("M3 the backtick rule off", PW, [('        if not why and "`" in v:', "        if False:")], PY),
    ("M4 newlines allowed in plain", PW, [('why = iw.text_problem(v, f"{where}.{key}", hi, newlines=False)', 'why = iw.text_problem(v, f"{where}.{key}", hi)')], PY),
    ("M5 plain written into the folder", PW, [('        files[f"issue-{n}.md"] = it["issue"].encode("utf-8")', '        files[f"issue-{n}.md"] = (it["issue"] + json.dumps(it.get("plain") or "")).encode("utf-8")')], PY),
    ("M6 the turn record drops plain", PJ, [('            "plain": [it.get("plain") for it in w["items"]],', '            "plain": [None for it in w["items"]],')], PY),
    ("M7 the room ignores bound", CA, [("        if not bound or not isinstance(raw, list) or len(raw) != n_items:", "        if not isinstance(raw, list) or len(raw) != n_items:")], PY),
    ("M8 the room keeps a longer list", CA, [("or len(raw) != n_items:", "or len(raw) < n_items:")], PY),
    ("M9 the room skips the scrub", CA, [("                v = self.s(e[key].strip())", "                v = e[key].strip()")], PY),
    ("M10 the page shows the plain view for plain false", JS, [("    if (v.plain === true) { roomPlain(v, box); return; }", "    if ((v.items || []).length && v.items[0].plain) { roomPlain(v, box); return; }")], UI),
    ("M11 the folds open by default", JS, [("    var open = room.open[key] === true;\n    var b = roomButton(label", "    var open = room.open[key] !== false;\n    var b = roomButton(label")], UI),
    ("M12 PRD lengkap open by default", JS, [('    roomFold(box, "p|" + v.version,', '    if (room.open["p|" + v.version] === undefined) { room.open["p|" + v.version] = true; }\n    roomFold(box, "p|" + v.version,')], UI),
    ("M13 the soft rule off: a plain slip refuses the submit", PW, [("    if problems:\n        return problems, None\n    if plain_total", "    if problems or soft:\n        return problems + soft, None\n    if plain_total")], PY),
    ("M14 plain slips are not told beside a refusal", PW, [('*[f"- {p}" for p in problems], *also]', '*[f"- {p}" for p in problems]]')], PY),
    ("M15 the total cap off", PW, [("    if plain_total > PLAIN_TOTAL_MAX:               # R1/R2", "    if False:               # R1/R2")], PY),
    ("M16 the plain view in diff mode", JS, [("    var entry = (d.diffs || []).filter(function (x) { return x.version === v.version; })[0];\n    if (entry) {\n      box.appendChild(roomButton(\"Bandingkan",
                                               "    if (v.plain === true) { roomPlain(v, box); return; }\n    var entry = (d.diffs || []).filter(function (x) { return x.version === v.version; })[0];\n    if (entry) {\n      box.appendChild(roomButton(\"Bandingkan")], UI),
    ("M17 the room skips the cut", CA, [("                got[key] = v[:hi] + ROOM_CUT if len(v) > hi else v", "                got[key] = v")], PY),
    ("M18 the memo version of SubmitPRD is not bumped", PW, [('"SubmitPRD": "5", "RunExample": "1"}', '"SubmitPRD": "4", "RunExample": "1"}')], PY),
    ("M19 the runner environments keep the old version", IW, [('"SubmitPRD": f"4:{tv}"', '"SubmitPRD": f"3:{tv}"')], PY),
    ("M20 a label with a colon is refused", PW, [('label = p["label"].strip().rstrip(":").strip()', 'label = p["label"].strip()')], PY),
    ("M21 a version is plain when any item has one", CA, [('"plain": bool(items) and all(it["plain"] is not None for it in items)', '"plain": bool(items) and any(it["plain"] is not None for it in items)')], PY),
    ("M22 the prompt drops the plain rule", PW, [('    "Every item also carries `plain`: a short explanation of that issue', '    "Items may carry `plain`: a short explanation of that issue')], PY),
    ("M24 the title takes the text's limit", PW, [('(("title", PLAIN_TITLE_MAX), ("text", PLAIN_TEXT_MAX), ("line", PLAIN_LINE_MAX)):\n        v = p[key]', '(("title", PLAIN_TEXT_MAX), ("text", PLAIN_TEXT_MAX), ("line", PLAIN_LINE_MAX)):\n        v = p[key]')], PY),
    ("M25 the line takes the text's limit", PW, [('(("title", PLAIN_TITLE_MAX), ("text", PLAIN_TEXT_MAX), ("line", PLAIN_LINE_MAX)):\n        v = p[key]', '(("title", PLAIN_TITLE_MAX), ("text", PLAIN_TEXT_MAX), ("line", PLAIN_TEXT_MAX)):\n        v = p[key]')], PY),
    ("M26 the room's label check off", CA, [('ok = isinstance(e, dict) and e.get("label") in pw.PLAIN_LABELS and', 'ok = isinstance(e, dict) and isinstance(e.get("label"), str) and')], PY),
    ("M27 the room keeps a blank text", CA, [('all(isinstance(e.get(k), str) and e[k].strip() for k in ("title", "text", "line"))', 'all(isinstance(e.get(k), str) for k in ("title", "text", "line"))')], PY),
    ("M28 plain slips count as rejection kinds", PW, [("                kinds = [classify(p) for p in problems]", "                kinds = [classify(p) for p in problems + soft]")], PY),
    ("M29 a plain slip drops the item from the result", PW, [('        out.append({"issue": text, "plain": plains[k],', '        if plains[k] is None:\n            continue\n        out.append({"issue": text, "plain": plains[k],')], PY),
    ("M23 a submit over the plain cap still keeps the plain", PW, [("        for o in out:\n            o[\"plain\"] = None", "        for o in out:\n            pass")], PY),
]
bad = 0
only = set(sys.argv[1:])
for name, f, pairs, tests in M:
    if only and name.split()[0] not in only:
        continue
    p = ROOT / f
    src = p.read_text()
    new = src
    counts = [new.count(old) for old, _ in pairs]
    if counts != [1] * len(pairs):
        print(name, "SKIP: pattern count", counts, flush=True); bad += 1; continue
    for old, rep in pairs:
        new = new.replace(old, rep)
    p.write_text(new)
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", *tests, "-q", "-x", "-p", "no:cacheprovider"], cwd=ROOT, capture_output=True, text=True, timeout=1200)
        killed = r.returncode != 0
    finally:
        p.write_text(src)
    print(name, "KILLED" if killed else "SURVIVED", flush=True); bad += 0 if killed else 1
print("survivors/skips:", bad)
