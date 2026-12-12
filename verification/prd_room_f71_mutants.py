"""Mutants for F71 (docs/reviews/SPEC_PRD_ROOM_F71.md Rev 1): each applied alone in a copy of the tree, the named tests run with -x; killed = a test
failed (an error or a skip is not a kill). The app.js pin in router/chat.py is repinned for each mutant, so no mutant is killed by the hash alone.
Usage: prd_room_f71_mutants.py <tree> <python>"""
import hashlib
import re
import subprocess
import sys
from pathlib import Path

WT, PY = Path(sys.argv[1]), sys.argv[2]
J = "router/chat_static/app.js"
TR = ["tests/test_prd_room_ui.py", "tests/test_prd_room_f71_ui.py"]          # the slice pins first: a mutant that breaks the harness is still caught by a pin
TM = ["tests/test_chat_manager_ui.py"]
TA = TR + TM + ["tests/test_chat_ui.py", "tests/test_chat_ui_node.py", "tests/test_chat_apply_reply.py"]
M = [
    ("Setujui shown for a text-only plan", [("return j.text_only !== true && j.state === \"AWAITING_HUMAN\" && !(d.queue", "return j.state === \"AWAITING_HUMAN\" && !(d.queue")], TR),
    ("Setujui shown for a running queue", [("&& !(d.queue && ROOM_RUNNING.indexOf(d.queue.state) >= 0);", ";")], TR),
    ("Setujui shown for a WRITE_FAILED plan", [("return j.text_only !== true && j.state === \"AWAITING_HUMAN\" && !(d.queue", "return j.text_only !== true && ROOM_REPLYABLE.indexOf(j.state) >= 0 && !(d.queue")], TR),
    ("the panel prepared on the first press (no own button)", [("      panel = el(\"div\", \"nav accept-panel\");\n", "      panel = el(\"div\", \"nav accept-panel\");\n      prepare({ action: \"plan_accept\", job: job });\n")], TR),
    ("the reply box shown for WRITING", [('ROOM_REPLYABLE = ["AWAITING_HUMAN", "WRITE_FAILED"];', 'ROOM_REPLYABLE = ["AWAITING_HUMAN", "WRITE_FAILED", "WRITING"];')], TR),
    ("the reply box shown with a queue", [("return ROOM_REPLYABLE.indexOf(j.state) >= 0 && (j.text_only === true || !d.queue);", "return ROOM_REPLYABLE.indexOf(j.state) >= 0;")], TR),
    ("the prefix alone enabled", [("b.disabled = t.length === 0 || (!!opts && /^Issue \\d+:$/.test(t));", "b.disabled = t.length === 0;")], TR),
    ("Ubah prepares by itself", [("if (room.reply && room.reply.prefill) { room.reply.prefill(n); } });", "if (room.reply && room.reply.prefill) { room.reply.prefill(n); } prepare({ action: \"prd_reply\", job: room.id, message: \"Issue \" + n + \": \" }); });")], TR),
    ("Ubah writes the title, not the number", [("if (ubah) { c.appendChild(roomUbah(it.n)); }\n      box.appendChild(c);", "if (ubah) { c.appendChild(roomUbah(it.title)); }\n      box.appendChild(c);")], TR),
    ("prefill takes a non-integer", [('if (typeof n !== "number" || !Number.isInteger(n) || n < 1) { return; }', "if (n === undefined) { return; }")], TR),
    ("Ubah on the board writes the title", [("if (ubah) { c.appendChild(roomUbah(it.n)); }\n    return c;", "if (ubah) { c.appendChild(roomUbah(it.title)); }\n    return c;")], TR),
    ("Ubah overwrites typed text", [('if (ta.value.trim() === "") { ta.value = "Issue " + n + ": "; }', 'ta.value = "Issue " + n + ": ";')], TR),
    ("Ubah on an older version", [("var ubah = roomCanReply(d) && v.version === d.latest;", "var ubah = roomCanReply(d);")], TR),
    ("the reply box not kept across a redraw", [("    if (!room.reply || room.replyKey !== key) {", "    if (true) {")], TR),
    ("the fresh reload keeps the reply box", [("if (room.id === id) { room.reply = null; room.replyKey = null; }", "if (room.id === id) { }")], TR),
    ("the panel not put back after a redraw", [("if (accept && acceptPanels[id]) { head.appendChild(acceptPanels[id]); }", "if (false) { head.appendChild(acceptPanels[id]); }")], TR),
    ("the panel put back while the button is hidden", [("if (accept && acceptPanels[id]) { head.appendChild(acceptPanels[id]); }", "if (acceptPanels[id]) { head.appendChild(acceptPanels[id]); }")], TR),
    ("the panel kept when the plan moved on", [("if (room.data && roomFacts(room.data) !== roomFacts(d)) { delete acceptPanels[id]; }", "")], TR),
    ("roomSoon(\"Setujui\") left in", [('if (accept) { nav.appendChild(acceptButton(id, "Setujui PRD")); }', 'if (accept) { nav.appendChild(acceptButton(id, "Setujui PRD")); } else { nav.appendChild(roomSoon("Setujui")); }')], TR),
    ("a third outside function called from the slice", [('nav.appendChild(roomButton("Kartu rencana (angka)", null, function () { showPlan(id); }));', 'nav.appendChild(roomButton("Kartu rencana (angka)", null, function () { showPlan(id); showDraft(id); }));')], TR),
    ("no plan card button in the room", [('    if (!(d.job && d.job.text_only === true)) { nav.appendChild(roomButton("Kartu rencana (angka)", null, function () { showPlan(id); })); }', "")], TR),
    ("the Setujui PRD label renamed", [('if (accept) { nav.appendChild(acceptButton(id, "Setujui PRD")); }', 'if (accept) { nav.appendChild(acceptButton(id, "Accept plan")); }')], TA),
    ("the foreman still shows a reply box on a PRD step", [('if (st.kind !== "prd" && st.writer && st.writer.can_reply', 'if (st.writer && st.writer.can_reply')], TM),
    ("the question line shown without a question", [('if (st.writer && (st.writer.questions || []).length && !(st.kind === "prd" && hasQueue[st.job]))', 'if (st.writer && !(st.kind === "prd" && hasQueue[st.job]))')], TM),
    ("the 'minta ubah' line with a queue", [('if (st.kind === "prd" && st.writer && st.writer.can_reply && !hasQueue[st.job])', 'if (st.kind === "prd" && st.writer && st.writer.can_reply)')], TM),
    ("the PENDING queue step without the room button", [('(st.kind === "queue" && st.act === "plan" && st.prd) ? st.prd : null;', "null;")], TM),
    ("the room button on a going queue too", [('(st.kind === "queue" && st.act === "plan" && st.prd) ? st.prd : null;', '(st.kind === "queue" && st.prd) ? st.prd : null;')], TM),
    ("the hint line dropped", [("if (hint) { rrow.appendChild(el(\"span\", \"note\", hint)); }", "")], TM),
    # the Opus review of the build (2026-12-12)
    ("the question line with a queue", [('if (st.writer && (st.writer.questions || []).length && !(st.kind === "prd" && hasQueue[st.job]))', 'if (st.writer && (st.writer.questions || []).length)')], TM),
    ("a new version keeps the old panel", [('d.queue ? d.queue.state : "", String(d.latest)].join("|"); }', 'd.queue ? d.queue.state : ""].join("|"); }')], TR),
    ("a new version keeps the old box", [('(d.job ? d.job.state : "") + "|" + String(d.latest);', '(d.job ? d.job.state : "");')], TR),
    ("Ubah from the board keeps the old version", [('room.tab = "prd"; room.version = null; room.diff = false; drawRoom();', 'room.tab = "prd"; drawRoom();')], TR),
    ("the approval sentence for a text-only plan", [('(d.job && d.job.text_only === true ? "" : " Persetujuan PRD lama tidak berlaku lagi.")', '" Persetujuan PRD lama tidak berlaku lagi."')], TR),
    ("Ubah in the diff view", [('roomDiff(box, entry); return; }', 'roomDiff(box, entry); }')], TR),
    # after the rebase onto F76 (SPEC_PRD_PLAIN): the plain cards
    ("the plain cards without Ubah", [("      if (ubah) { c.appendChild(roomUbah(it.n)); }                      // F71: Ubah starts the reply box with this issue's number", "")], TR),
    ("the plain cards' Ubah shown with a queue", [("if (v.plain === true) { roomPlain(v, box, ubah); return; }", "if (v.plain === true) { roomPlain(v, box, true); return; }")], TR),
    ("a PENDING queue still opens the plan card", [('if (st.act === "queue" && !doneG[gOf[idx]]) {', 'if ((st.act === "plan" || st.act === "queue") && !doneG[gOf[idx]]) {')], TM + ["tests/test_chat_ui.py"]),
]


def repin(text):
    h = hashlib.sha256(text.encode()).hexdigest()
    p = WT / "router/chat.py"
    src = p.read_text()
    p.write_text(re.sub(r'("app\.js": ")[0-9a-f]{64}', lambda m: m.group(1) + h, src, count=1))
    return src


if __name__ == "__main__":
    killed, survived = 0, []
    for name, reps, tests in M:
        p = WT / J
        orig = p.read_text()
        text = orig
        for old, new in reps:
            assert text.count(old) == 1, (name, old[:60], text.count(old))
            text = text.replace(old, new, 1)
        p.write_text(text)
        chat_orig = repin(text)
        try:
            r = subprocess.run([PY, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", *tests], cwd=WT, capture_output=True, text=True, timeout=900)
        finally:
            p.write_text(orig)
            (WT / "router/chat.py").write_text(chat_orig)
        last = (r.stdout.strip().splitlines() or [""])[-1]
        k = "failed" in last
        killed += k
        if not k:
            survived.append(name)
        print(f"{'KILLED  ' if k else 'SURVIVED'} {name}: {last}", flush=True)
    print(f"{killed}/{len(M)} killed" + (f"; survived: {survived}" if survived else ""))
