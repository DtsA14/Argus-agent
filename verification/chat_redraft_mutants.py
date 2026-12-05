"""Mutants of SPEC_CHAT_REDRAFT (run once, after the review; the reviewer's list adapted to the code as built)."""
import subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
T, J, A, C = "router/chat_t4b.py", "router/job.py", "router/chat_actions.py", "router/chat.py"
M = [
    ("M1 unrecorded apply passes", T, 'if info is not None and info.get("applied"):', 'if info is not None and info.get("job_state") == "APPLIED":'),
    ("M2 terminal queue allowed", T, 'if ap.get("via") != "ui":', 'if False:'),
    ("M3 closed queue allowed", T, 'if q.get("closed"):', 'if False:'),
    ("M4 shared refusal skipped", T, 'why = rj.ui_redraft_refusal(job)\n        if why:\n            raise self._no(409, "gate", why[:300])', 'why = None\n        if why:\n            raise self._no(409, "gate", why[:300])'),
    ("M5 drafter money unchecked", T, 'if cap < need:\n                raise self._no(409, "money", f"${left:.4f} of the job cap is left: one drafter attempt', 'if cap < 0:\n                raise self._no(409, "money", f"${left:.4f} of the job cap is left: one drafter attempt'),
    ("M6 sandbox stop allowed", T, 'rj._last_conflict(job)[0] == "sandbox_unavailable"', 'rj._last_conflict(job)[0] == "x"'),
    ("M7 text_problem skipped", T, 'why = iw.text_problem(note, "the note", card["note_max"])', 'why = None'),
    ("M8 limit is always 1000", T, 'iw.text_problem(note, "the note", card["note_max"])', 'iw.text_problem(note, "the note", rj.NOTE_MAX)'),
    ("M9 invisible check skipped", T, 'if EXTRA_INVISIBLE.search(note) or any(hidden(c) for c in note):', 'if False:'),
    ("M10 secret check skipped", T, 'sd.clean_text(note.encode("utf-8"))', 'pass'),
    ("M11 note allowed for any action", A, 'if "note" in params and action != "draft_redraft":', 'if False:'),
    ("M12 no exposure outside the window", T, 'return float(card["left_usd"]) if card.get("outside_window") else 0.0', 'return 0.0'),
    ("M13 audit net ignores the redraft", T, '"job_approve", "draft_approve", "draft_redraft") and r.get("attempt") == "confirm"', '"job_approve", "draft_approve") and r.get("attempt") == "confirm"'),
    ("M14 note in argv", T, '"--note-file", str(note_file)', '"--note", rp["note"]'),
    ("M15 no stage binding in argv", T, '"--after", rp["after"], ', ''),
    ("M16 command ignores the stage", J, 'if after is not None and after != anchor:', 'if False:'),
    ("M17 actor without via", J, 'actor=actor(via), **({"via": via} if via else {})', 'actor=actor(), **({"via": via} if via else {})'),
    ("M18 audit holds the text", C, 'rec.update(note_sha256=hashlib.sha256(card["human_note"].encode()).hexdigest(), note_chars=len(card["human_note"]), after=card["after"])', 'rec.update(note=card["human_note"], after=card["after"])'),
    ("M19 busy job allowed", T, '        self._busy(f)\n        try:\n            job = rj.open_job(job_id, a.jobs_dir)', '        try:\n            job = rj.open_job(job_id, a.jobs_dir)'),
    ("M20 button never offered", T, 'if e.gate == "state":                               # a STOPPED queue', 'if False:                               # a STOPPED queue'),
    ("M21 job cap above the queue's allowed", T, 'if float(job.data["max_usd"]) > float(q["job_cap_usd"]) + 1e-9:', 'if False:'),
    ("M22 three chat redrafts", J, 'UI_REDRAFTS_MAX = 2 ', 'UI_REDRAFTS_MAX = 3 '),
    ("M23 any job kind", J, '    if job.data.get("kind") != "code":\n        return None\n    if st == AGENT_FAILED:', '    if st == AGENT_FAILED:'),
    ("M24 failed drafter of anyone's redraft", J, 'return sid if sid and mine else None', 'return sid'),
    ("M25 note not needed from the chat", J, 'if via is not None and note is None:', 'if False:'),
    ("M26 steered flag missing", T, 'if job.data.get("human_steered"):', 'if False:'),
    ("M27 worst case instead of observed", T, 'if left - seen < agent_need:', 'if left - need < agent_need:'),
    ("M28 limit ignores a conflict", J, '    if job.data.get("approval") and _draft_test_conflict_note(job) is not None:\n        return NOTE_MAX - len', '    if False:\n        return NOTE_MAX - len'),
    ("M29 stage kept after the move", T, '"after": r["anchor"]', '"after": "a1"'),
    ("M30 foreman source accepted", T, 'if set(params) - ({"queue", "note"} if redraft else {"queue"}):', 'if set(params) - ({"queue", "note", "source_job", "source_turn"} if redraft else {"queue"}):'),
]
TESTS = ["tests/test_chat_redraft.py", "-q", "-x", "-p", "no:cacheprovider"]
bad = 0
for name, f, old, new in M:
    p = ROOT / f
    src = p.read_text()
    if src.count(old) != 1:
        print(name, "SKIP: pattern count", src.count(old)); bad += 1; continue
    p.write_text(src.replace(old, new))
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", *TESTS], cwd=ROOT, capture_output=True, text=True, timeout=600)
        killed = r.returncode != 0
    finally:
        p.write_text(src)
    print(name, "KILLED" if killed else "SURVIVED"); bad += 0 if killed else 1
print("survivors/skips:", bad)
