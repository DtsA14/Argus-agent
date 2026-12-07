"""Mutants of SPEC_VERIFY_AT_IMAGES (run once, after the review; the reviewer's list adapted to the code as built)."""
import subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
H, V = "scripts/release_run_images.py", "scripts/verify_at.sh"
M = [
    ("M1 rmi with -f", H, 'run(["docker", "rmi", i])', 'run(["docker", "rmi", "-f", i])'),
    ("M2 no snapshot diff", H, "new = sorted(now_ids - before)", "new = sorted(now_ids)"),
    ("M3 the own worktree is protected too", H, "        if root != own:\n            protected |=", "        if True:\n            protected |="),
    ("M4 the layer rule dropped", H, "or next((own_layers[l] for l in layers if l in own_layers), None)", "or None"),
    ("M5 any layer accepted", H, "or next((own_layers[l] for l in layers if l in own_layers), None)", "or ('any' if layers else None)"),
    ("M6 other worktrees not read", H, "    roots = [os.path.realpath(p) for p in worktrees(repo)]", "    roots = [os.path.realpath(repo)] if False else []"),
    ("M7 jobs build pins not read", H, 'for out in glob.glob(os.path.join(root, "jobs", "*", "build", "out")):', 'for out in []:'),
    ("M8 docker ps without -a", H, 'run(["docker", "ps", "-a", "-q", "--no-trunc"])', 'run(["docker", "ps", "-q", "--no-trunc"])'),
    ("M9 the age rule removed", H, "elif (age_seconds(item.get(\"Created\", \"\")) or 0) < MIN_AGE_S:", "elif False:"),
    ("M10 stop at the first rmi refusal", H, "            except Refuse:\n                kept[\"refused\"] += 1", "            except Refuse:\n                kept[\"refused\"] += 1\n                break"),
    ("M11 an unreadable pin is ignored", H, '                raise Refuse(f"the pin {name} in {directory} cannot be read") from None', '                continue'),
    ("M12 an empty snapshot is all new", H, '    if not before:\n        raise Refuse("the snapshot is empty")', '    pass'),
    ("M13 the helper call has no || true", V, '--own "$wt" --repo "$root" || true', '--own "$wt" --repo "$root"'),
    ("M14 the release after the worktree removal", V, 'imgsnap=""\ncleanup() {', 'imgsnap=""\ncleanup_old() {'),
    ("M15 the KEEP switch ignored", V, 'if [ "${ARGUS_VERIFY_KEEP_IMAGES:-0}" = 1 ]; then', 'if false; then'),
    ("M16 a check.json read as build metadata", H, '        if path.endswith(".check.json"):\n            continue', '        pass'),
    ("M17 the snapshot after verify.sh (never taken)", V, '  python3 -I "$root/scripts/release_run_images.py" snapshot "$imgsnap" || true', '  true'),
    ("M18 repo digest pins refuse", H, "REF = re.compile(r\"^[^@\\s]+@sha256:[0-9a-f]{64}$\")", "REF = re.compile(r\"^$\")"),
]
TESTS = ["tests/test_release_run_images.py", "tests/test_verify_at.py", "-q", "-x", "-p", "no:cacheprovider"]
bad = 0
only = set(sys.argv[1:])
for name, f, old, new in M:
    if only and name.split()[0] not in only:
        continue
    p = ROOT / f
    src = p.read_text()
    if name.startswith("M14"):                         # the release moved after the worktree removal: swap the two blocks by renaming the trap function
        old2 = 'trap cleanup EXIT'
        new2 = 'cleanup() { git -C "$root" worktree remove --force "$wt" >/dev/null 2>&1 || rm -rf "$wt"; git -C "$root" worktree prune || true; if [ -n "$imgsnap" ] && [ -s "$imgsnap" ]; then python3 -I "$root/scripts/release_run_images.py" release "$imgsnap" --own "$wt" --repo "$root" || true; fi; }\ntrap cleanup EXIT'
        if src.count(old) != 1 or src.count(old2) != 1:
            print(name, "SKIP: pattern count", flush=True); bad += 1; continue
        mutated = src.replace(old2, new2)
    else:
        if src.count(old) != 1:
            print(name, "SKIP: pattern count", src.count(old), flush=True); bad += 1; continue
        mutated = src.replace(old, new)
    p.write_text(mutated)
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", *TESTS], cwd=ROOT, capture_output=True, text=True, timeout=900)
        killed = r.returncode != 0
    finally:
        p.write_text(src)
    print(name, "KILLED" if killed else "SURVIVED", flush=True); bad += 0 if killed else 1
print("survivors/skips:", bad)
