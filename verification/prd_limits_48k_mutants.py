"""Mutants of SPEC_PRD_LIMITS_48K (run once, after the review; the reviewer's list adapted to the code as built)."""
import subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
PW, IW = "codetask/prd_writer.py", "codetask/issue_writer.py"
M = [
    ("M1 TOTAL_MAX back to 36000", PW, "TOTAL_MAX = 48000 ", "TOTAL_MAX = 36000 "),
    ("M2 TOTAL_MAX 60000", PW, "TOTAL_MAX = 48000 ", "TOTAL_MAX = 60000 "),
    ("M3 the total check is >=", PW, "    if total > TOTAL_MAX:", "    if total >= TOTAL_MAX:"),
    ("M4 the aim is the limit", PW, "AIM_MAX = TOTAL_MAX * 9 // 10 ", "AIM_MAX = TOTAL_MAX "),
    ("M5 the cut is the excess", PW, "(cut {floor}about {total - AIM_MAX})", "(cut {floor}about {over})"),
    ("M6 the item cut uses the limit", PW, "(cut about {len(text) - aim})", "(cut about {item_max})"),
    ("M7 the examples part is always 0", PW, "return len(base) + 1, len(fin) - len(mid), len(mid) - len(base)", "return len(base) + 1, 0, len(mid) - len(base)"),
    ("M8 the clashes part is always 0", PW, "return len(base) + 1, len(fin) - len(mid), len(mid) - len(base)", "return len(base) + 1, len(fin) - len(mid), 0"),
    ("M9 the text part is the stored issue", PW, "return len(base) + 1, len(fin) - len(mid), len(mid) - len(base)", "return len(res['issue']), len(fin) - len(mid), len(mid) - len(base)"),
    ("M10 the block is stripped even when examples are not checked", PW, "        if had_examples_check:\n            s = iw.eg.without_block(s)", "        if True:\n            s = iw.eg.without_block(s)"),
    ("M11 the text part misses the newline", PW, "return len(base) + 1,", "return len(base),"),
    ("M12 the breakdown holds the issue title", PW, 'return "" if parts is None else f"(text {parts[0]}, examples {parts[1]}, clashes {parts[2]})"', 'return "" if parts is None else f"(text {parts[0]}, examples {parts[1]}, clashes {parts[2]}) {parts}"'),
    ("M13 the item aim is the limit", PW, "over, aim = len(text) - item_max, item_max - item_max // 20", "over, aim = len(text) - item_max, item_max"),
    ("M14 the item aim is a tenth", PW, "item_max - item_max // 20", "item_max - item_max // 10"),
    ("M15 the prompt drops the aim", PW, "aim for {AIM_MAX} or less. ", ""),
    ("M16 the prompt drops 'counted as stored'", PW, "characters counted as stored (each examples block and clash list included: an example repeats its whole setup); ", "characters; "),
    ("M17 an unmeasured item gets a row with a breakdown", PW, 'else f"item {k}: not measured (refused above)"', 'else f"item {k}: 0 (text 0, examples 0, clashes 0)"'),
    ("M18 a floor total is not marked", PW, 'floor = "at least " if partial else ""', 'floor = ""'),
    ("M19 the memo version of SubmitPRD is not bumped", PW, '"SubmitPRD": "4", "RunExample": "1"}', '"SubmitPRD": "3", "RunExample": "1"}'),
    ("M20 the runner environments keep the old version", IW, '"SubmitPRD": f"3:{tv}"', '"SubmitPRD": f"2:{tv}"'),
]
TESTS = ["tests/test_prd_writer.py", "tests/test_example_prd.py", "tests/test_prd_writer_base.py", "-q", "-x", "-p", "no:cacheprovider"]
bad = 0
only = set(sys.argv[1:])
for name, f, old, new in M:
    if only and name.split()[0] not in only:
        continue
    p = ROOT / f
    src = p.read_text()
    if src.count(old) != 1:
        print(name, "SKIP: pattern count", src.count(old), flush=True); bad += 1; continue
    p.write_text(src.replace(old, new))
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", *TESTS], cwd=ROOT, capture_output=True, text=True, timeout=900)
        killed = r.returncode != 0
    finally:
        p.write_text(src)
    print(name, "KILLED" if killed else "SURVIVED", flush=True); bad += 0 if killed else 1
print("survivors/skips:", bad)
