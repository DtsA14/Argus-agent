"""Mutants of SPEC_ISSUE_WRITER_FLASH (run once, after the review; the reviewer's list adapted to the code as built)."""
import subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
C, IW, PW, EP = "config.yaml", "codetask/issue_writer.py", "codetask/prd_writer.py", "router/env_propose.py"
FLASH = 'model: "openrouter:deepseek/deepseek-v4.1-flash-1017"\n    max_output_tokens: 32000\n    timeout_s: 180\n    params: {extra_body: {reasoning: {effort: low}}}'
M = [
    ("M1 the section keeps the old role", C, "  role: issue_writer_flash   # 2026-12-06", "  role: issue_writer   # 2026-12-06"),
    ("M2 the new role is Haiku", C, "  issue_writer_flash:\n    " + FLASH, "  issue_writer_flash:\n    " + FLASH.replace("openrouter:deepseek/deepseek-v4.1-flash-1017", "openrouter:anthropic/claude-haiku-5.5")),
    ("M3 no tools entry", C, "  issue_writer_flash: [list_files, search_files, read_file, run_example]   # the same tools as issue_writer (SPEC_ISSUE_WRITER_FLASH)\n", ""),
    ("M4 no run_example for the new role", C, "  issue_writer_flash: [list_files, search_files, read_file, run_example]", "  issue_writer_flash: [list_files, search_files, read_file]"),
    ("M5 the input limit back to 40000", C, "max_input_tokens: 150000, max_steps: 20, max_submits: 6}\n  code_max_usd", "max_input_tokens: 40000, max_steps: 20, max_submits: 6}\n  code_max_usd"),
    ("M6 effort medium", C, "  issue_writer_flash:\n    " + FLASH, "  issue_writer_flash:\n    " + FLASH.replace("effort: low", "effort: medium")),
    ("M7 effort param removed", C, "  issue_writer_flash:\n    " + FLASH, "  issue_writer_flash:\n    " + FLASH.replace("\n    params: {extra_body: {reasoning: {effort: low}}}", "")),
    ("M8 a free fallback", C, "  issue_writer_flash:\n    " + FLASH, "  issue_writer_flash:\n    " + FLASH + "\n    fallback_models: [\"openrouter:nvidia/nemotron-3.5-lightning:free\"]"),
    ("M9 the PRD writer moves", C, "prd_writer:\n  role: issue_writer\n", "prd_writer:\n  role: issue_writer_flash\n"),
    ("M10 the environment proposer moves", EP, 'ROLE = "issue_writer"', 'ROLE = "issue_writer_flash"'),
    ("M11 the prompt bullet is gone", IW, '"- Never write that data, an API field, a function or a behaviour EXISTS unless you read it in the files of the repository. "', '"- "'),
    ("M12 the prompt asks for no question", IW, "and ask the human ONE question about it in `questions` before you rely on it.", "and go on."),
    ("M13 the PRD writer gets the issue writer's prompt", PW, 'return SYSTEM + "\\n" + iw.NO_RUNNER_RULES', 'return iw.SYSTEM + "\\n" + iw.NO_RUNNER_RULES'),
    ("M14 settings reads the literal role", IW, 'ref = ModelRef.parse(cfg["roles"][iw["role"]]["model"])', 'ref = ModelRef.parse(cfg["roles"]["issue_writer"]["model"])'),
    ("M15 the input limit is 1500000", C, "max_input_tokens: 150000, max_steps: 20, max_submits: 6}\n  code_max_usd", "max_input_tokens: 1500000, max_steps: 20, max_submits: 6}\n  code_max_usd"),
    ("M16 the output room is 8192", C, "  issue_writer_flash:\n    " + FLASH, "  issue_writer_flash:\n    " + FLASH.replace("max_output_tokens: 32000", "max_output_tokens: 8192")),
]
TESTS = ["tests/test_issue_writer.py", "tests/test_example_prd.py", "tests/test_prd_writer.py", "tests/test_example_writer.py", "tests/test_gateway.py", "-q", "-x", "-p", "no:cacheprovider"]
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
