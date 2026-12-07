"""Mutants of SPEC_WORKSPACE_GC (run once, after the review; the reviewer's list adapted to the code as built)."""
import subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
G = "scripts/gc_workspace.py"
M = [
    ("M1 rmi with -f", G, 'if sh(["docker", "rmi", i], check=False).returncode == 0:', 'if sh(["docker", "rmi", "-f", i], check=False).returncode == 0:'),
    ("M2 a name-only match", G, "elif any(tip == o or ancestor(tip, o) for o in merged.get(name, ())):", "elif name in merged:"),
    ("M3 an empty gh list is complete", G, "        if not data:\n            gh_ok = False", "        if False:\n            gh_ok = False"),
    ("M4 no bundle", G, '    if sh(args, check=False).returncode != 0 or sh(["git", "-C", repo, "bundle", "verify", bundle], check=False).returncode != 0:', '    if False:'),
    ("M5 the bundle is not verified", G, ' or sh(["git", "-C", repo, "bundle", "verify", bundle], check=False).returncode != 0:', ':'),
    ("M6 the names file after the deletion", G, '    with open(names, "w", encoding="utf-8") as f:                        # before the first deletion\n        f.write("".join(f"{n} {t}\\n" for n, t, _ in cands))\n', ''),
    ("M7 only the invoking checkout is read for pins", G, '    roots = [os.path.realpath(p) for p in rri.worktrees(repo)]', '    roots = [os.path.realpath(repo)]'),
    ("M8 job.json is not scanned", G, 'add(sha_scan(glob.glob(os.path.join(r, "jobs", "*", "job.json"))), "recorded by a job")', 'pass'),
    ("M9 environments/*/base not read", G, 'for base in glob.glob(os.path.join(r, "environments", "*", "base")):', 'for base in []:'),
    ("M10 docker ps without -a", G, 'cids = sh(["docker", "ps", "-a", "-q", "--no-trunc"]).stdout.split()', 'cids = sh(["docker", "ps", "-q", "--no-trunc"]).stdout.split()'),
    ("M11 no age rule", G, "and (rri.age_seconds(info.get(i, {}).get(\"Created\", \"\")) or 0) >= min_age_days * 86400]", "]"),
    ("M12 no re-read between batches", G, 'prot = protected_images(repo, home, set(rri.image_ids()), ip["tagged_ids"])       # re-read: a pin written meanwhile protects', 'prot = ip["protected"]'),
    ("M13 a bare apply deletes both kinds", G, '    if o.mode == "apply" and not (o.branches or o.images):\n        print("apply needs --branches and/or --images")\n        return 2', '    if o.mode == "apply" and not (o.branches or o.images):\n        o.branches = o.images = True'),
    ("M14 the verification is skipped", G, '    for i in ip["protected"]:\n        if sh(["docker", "image", "inspect", i], check=False).returncode != 0:', '    for i in []:\n        if sh(["docker", "image", "inspect", i], check=False).returncode != 0:'),
    ("M15 tagged images are candidates", G, 'cand = [i for i in ids if i not in tagged and i not in prot and', 'cand = [i for i in ids if i not in prot and'),
    ("M16 an ahead branch is deleted", G, '        elif name in merged:\n            kept.append((name, "ahead of its merged PR head"))', '        elif name in merged:\n            cands.append((name, tip, "ahead"))'),
    ("M17 self and ancestors are not excluded", G, "        if n in mine or not argv:", "        if not argv:"),
    ("M18 zero-gain images first", G, "order = sorted(cand, key=lambda i: (-gain[i], i))", "order = sorted(cand, key=lambda i: (gain[i], i))"),
    ("M19 the size is summed per image", G, "freed = sum(layer_size.get(l, 0) for l, h in holders.items() if h and h <= cset)", "freed = sum(sizes.get(i, 0) for i in cand)"),
    ("M20 a checked-out branch is deleted", G, '        elif name in checked:\n            kept.append((name, f"checked out in {checked[name]}"))', '        elif False:\n            pass'),
    ("M21 a gh truncation is not warned", G, "        if len(data) >= limit:", "        if False:"),
    ("M22 the backup pin directory is not read", G, '    dirs.append(os.path.join(home, ".argus-image-backup"))', '    pass'),
    ("M23 the process guard ignores -m pytest", G, ' or (len(argv) > 2 and "-m" in argv[:4] and "pytest" in argv[:5]):', ':'),
    ("M24 an unreadable environments base is ignored", G, '                raise rri.Refuse(f"{base} cannot be read") from None', '                continue'),
]
TESTS = ["tests/test_gc_workspace.py", "-q", "-x", "-p", "no:cacheprovider"]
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
