"""Mutants of SPEC_PROJECT_RESEARCH_ALL_REPOS (run once, after the review)."""
import subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
P, A = "router/project_research.py", "router/chat_actions.py"
M = [
    ("M1 issue_writer repos skipped", P, "    if isinstance(base, dict):\n        for n, r in base.items():", "    if False:\n        for n, r in base.items():"),
    ("M2 issue_writer wins over the readers own", P, "    for n, r in own.items():\n        out[n] = r", "    for n, r in own.items():\n        out.setdefault(n, r)"),
    ("M3 whole issue_writer entry copied", P, 'out[n] = {"path": r["path"]}', "out[n] = r"),
    ("M4 ref copied as None", P, 'out[n] = {"path": r["path"]}', 'out[n] = {"path": r["path"], "ref": r.get("ref")}'),
    ("M5 ref copied when present", P, 'out[n] = {"path": r["path"]}', 'out[n] = {"path": r["path"], **({"ref": r["ref"]} if "ref" in r else {})}'),
    ("M6 path type not checked", P, 'and isinstance(r.get("path"), str):', ":"),
    ("M7 entry type not checked", P, "isinstance(n, str) and isinstance(r, dict) and", "isinstance(n, str) and"),
    ("M8 section type not checked", P, "    if isinstance(base, dict):", "    if base:"),
    ("M9 name type not checked", P, "if isinstance(n, str) and isinstance(r, dict)", "if isinstance(r, dict)"),
    ("M10 builder checks the old list", A, 'if repo not in ppr.repos(cfg):', 'if repo not in pcfg["repos"]:'),
    ("M11 list shows the old names", A, "repos = sorted(str(r) for r in ppr.repos(self.cfg))", 'repos = sorted(str(r) for r in ((self.cfg.get("project_research") or {}).get("repos") or {}))'),
    ("M12 a missing section raises", A, "except (Refusal, AttributeError, TypeError, rj.Refused):\n            repos = []", "except (Refusal, AttributeError, TypeError):\n            repos = []"),
    ("M13 repo_of reads the old list", P, "    known = repos(cfg)\n", '    known = _settings(cfg).get("repos") or {}\n'),
    ("M14 default ref main", P, 'ref = str(r.get("ref") or "HEAD")', 'ref = str(r.get("ref") or "main")'),
    ("M15 ref check dropped", P, '    if not REF.fullmatch(ref) or ref.startswith("-"):', "    if False:"),
    ("M16 unsorted list", A, "repos = sorted(str(r) for r in ppr.repos(self.cfg))", "repos = [str(r) for r in ppr.repos(self.cfg)]"),
]
TESTS = ["tests/test_project_research.py", "tests/test_chat_project_research.py", "-q", "-x", "-p", "no:cacheprovider"]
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
    print(name, "KILLED" if killed else "SURVIVED", flush=True); bad += 0 if killed else 1
print("survivors/skips:", bad)
