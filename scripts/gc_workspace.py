#!/usr/bin/env python3
"""The workspace garbage collector (docs/reviews/SPEC_WORKSPACE_GC.md): local branches that are merged and sandbox images nobody can use.

  gc_workspace.py [report]                     reads; deletes nothing; prints the report and writes ~/backups/gc/report-<UTC>.txt and latest.txt
  gc_workspace.py apply --branches             deletes the candidate branches (after a verified bundle and the list of names)
  gc_workspace.py apply --images [--max N] [--batch N] [--all-duplicates]
                                               removes candidate images, largest gain first, in batches, plain `docker rmi` (never -f), the protected set re-read before each batch
`apply` with neither flag refuses. Worktrees and tagged images are never deleted by this script. No remote operation, no `rm`, no prune, no tag change.
A branch is a candidate when its tip equals or is an ancestor of a merged PR head with the same name (or is in origin/main); an image when it is untagged, older than 7 days, and
not protected (a pin of any worktree or of jobs/*/build/out, a sha256 in any job.json or staging record, an environments/*/base digest, an image of any container, a tagged image).
Standard library; git, gh and docker are commands. Reading anything it must trust failing makes that part REFUSED: nothing is a candidate."""
import argparse
import datetime
import glob
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import release_run_images as rri  # noqa: E402  (pin readers, image ids, worktrees, the Refuse error)

MIN_AGE_DAYS = 7
GH_LIMIT = 1500
BATCH = 20
SHA = re.compile(r"sha256:[0-9a-f]{64}")
GUARDED = ("verify_at.sh", "verify.sh", "precheck.sh", "build_argus_sandbox_image.sh", "pin_sandbox_image.sh")
UNITS = {"kB": 1e3, "KB": 1e3, "MB": 1e6, "GB": 1e9, "TB": 1e12, "B": 1}


def sh(args, cwd=None, check=True):
    p = subprocess.run(args, capture_output=True, text=True, cwd=cwd, timeout=300)
    if check and p.returncode != 0:
        raise rri.Refuse(f"{' '.join(args[:3])} failed")
    return p


def parse_size(text):
    m = re.match(r"^([0-9.]+)\s*([kKMGT]?B)$", text.strip())
    return float(m.group(1)) * UNITS[m.group(2)] if m else 0.0


def gb(n):
    return f"{n / 1e9:.2f} GB"


# ---- branches -----------------------------------------------------------------------------------------------------------------------------

def branch_plan(repo, limit=GH_LIMIT):
    """(candidates [(name, tip, why)], kept [(name, why)], notes). Nothing is a candidate when gh fails or prints nothing."""
    notes = []
    refs = [l.split() for l in sh(["git", "-C", repo, "for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads/"]).stdout.splitlines() if l.strip()]
    checked = {}
    cur = None
    for l in sh(["git", "-C", repo, "worktree", "list", "--porcelain"]).stdout.splitlines():
        if l.startswith("worktree "):
            cur = l[9:].strip()
        elif l.startswith("branch refs/heads/"):
            checked[l[len("branch refs/heads/"):].strip()] = cur
    merged = {}
    gh_ok = True
    try:
        p = sh(["gh", "pr", "list", "--state", "merged", "--limit", str(limit), "--json", "headRefName,headRefOid"], cwd=repo)
        data = json.loads(p.stdout or "[]")
        if not data:
            gh_ok = False
            notes.append("gh printed no merged PRs: no branch is a candidate")
        if len(data) >= limit:
            notes.append(f"gh returned {len(data)} merged PRs, as many as --limit: older ones are not seen, their branches are kept")
        for d in data:
            merged.setdefault(d["headRefName"], set()).add(d["headRefOid"])
    except (rri.Refuse, ValueError, KeyError, OSError, subprocess.SubprocessError):
        gh_ok = False
        notes.append("gh is unavailable: no branch is a candidate")

    def ancestor(a, b):
        return sh(["git", "-C", repo, "merge-base", "--is-ancestor", a, b], check=False).returncode == 0

    cands, kept = [], []
    for name, tip in sorted(refs):
        if name == "main":
            kept.append((name, "main"))
        elif name in checked:
            kept.append((name, f"checked out in {checked[name]}"))
        elif not gh_ok:
            kept.append((name, "gh unavailable"))
        elif any(tip == o or ancestor(tip, o) for o in merged.get(name, ())):
            cands.append((name, tip, "equal to or an ancestor of a merged PR head"))
        elif ancestor(tip, "origin/main"):
            cands.append((name, tip, "already in origin/main"))
        elif name in merged:
            kept.append((name, "ahead of its merged PR head"))
        else:
            kept.append((name, "no merged PR and not in origin/main"))
    return cands, kept, notes


# ---- images -------------------------------------------------------------------------------------------------------------------------------

def sha_scan(paths):
    out = set()
    for p in paths:
        try:
            out |= set(SHA.findall(open(p, encoding="utf-8", errors="replace").read()))
        except OSError:
            continue
    return out


def protected_images(repo, home, all_ids, tagged):
    """{image id: reason}. Raises Refuse when a source that must be read cannot be."""
    prot = {}

    def add(ids, why):
        for i in ids:
            if i and i in all_ids:
                prot.setdefault(i, why)
    roots = [os.path.realpath(p) for p in rri.worktrees(repo)]
    dirs = [d for r in roots for d in [r, *glob.glob(os.path.join(r, "jobs", "*", "build", "out"))]]
    dirs.append(os.path.join(home, ".argus-image-backup"))
    for d in dirs:
        add({v for v in rri.bare_pins(d).values() if v}, f"pin in {d}")
        for fields in rri.json_fields(d, ("image", "base")).values():
            add({v for v in fields.values() if rri.ID.match(v)}, f"build metadata in {d}")
    for r in roots:
        add(sha_scan(glob.glob(os.path.join(r, "jobs", "*", "job.json"))), "recorded by a job")
        for base in glob.glob(os.path.join(r, "environments", "*", "base")):
            try:
                ref = open(base, encoding="utf-8").read().strip()
            except OSError:
                raise rri.Refuse(f"{base} cannot be read") from None
            add({rri.resolve(ref)}, "base of an environment")
        stage = os.path.join(r, "router", "stage.py")
        for m in re.finditer(r'V0_IMAGE\s*=\s*"(sha256:[0-9a-f]{64})"', open(stage, encoding="utf-8").read() if os.path.isfile(stage) else ""):
            add({m.group(1)}, "V0_IMAGE of the staging code")
    add(sha_scan(glob.glob(os.path.join(home, "argus-staging", "*.jsonl"))), "staging record")
    cids = sh(["docker", "ps", "-a", "-q", "--no-trunc"]).stdout.split()
    if cids:
        add({l.strip() for l in sh(["docker", "inspect", "--format", "{{.Image}}", *cids]).stdout.splitlines() if l.strip()}, "used by a container")
    add(tagged, "tagged")
    return prot


def image_plan(repo, home, min_age_days=MIN_AGE_DAYS):
    """The image part of the report: dict with the totals, the protected map, the candidates (largest gain first) and the estimate."""
    ids = sorted(rri.image_ids())
    info = {}
    for k in range(0, len(ids), 100):
        for item in json.loads(sh(["docker", "image", "inspect", *ids[k:k + 100]]).stdout):
            info[item["Id"]] = item
    sizes = {}
    for l in sh(["docker", "image", "ls", "-a", "--no-trunc", "--format", "{{.ID}} {{.Size}}"]).stdout.splitlines():
        parts = l.split()
        if len(parts) == 2:
            sizes[parts[0]] = parse_size(parts[1])
    tagged = {i for i, it in info.items() if it.get("RepoTags")}
    prot = protected_images(repo, home, set(ids), tagged)
    cand = [i for i in ids if i not in tagged and i not in prot and (rri.age_seconds(info.get(i, {}).get("Created", "")) or 0) >= min_age_days * 86400]
    holders, layer_size = {}, {}
    for i in ids:
        layers = (info.get(i, {}).get("RootFS") or {}).get("Layers") or []
        for l in layers:
            holders.setdefault(l, set()).add(i)
        if len(layers) == 1:
            layer_size[layers[0]] = max(layer_size.get(layers[0], 0), sizes.get(i, 0))
    cset = set(cand)
    gain = {}
    for i in cand:
        g = 0.0
        for l in (info.get(i, {}).get("RootFS") or {}).get("Layers") or []:
            h = holders.get(l, set())
            if h <= cset:                                           # every image holding this layer is a candidate: it is really freed when they all go
                g += layer_size.get(l, 0) / len(h)
        gain[i] = g
    order = sorted(cand, key=lambda i: (-gain[i], i))
    freed = sum(layer_size.get(l, 0) for l, h in holders.items() if h and h <= cset)
    return {"total": len(ids), "tagged": len(tagged), "untagged": len(ids) - len(tagged), "protected": prot, "candidates": order, "gain": gain, "estimate": freed,
            "young": len([i for i in ids if i not in tagged and i not in prot]) - len(cand), "tagged_list": sorted((sizes.get(i, 0), (info[i].get("RepoTags") or ["?"])[0], i) for i in tagged),
            "tagged_ids": tagged}


# ---- process guard ------------------------------------------------------------------------------------------------------------------------

def busy_processes(proc_root="/proc"):
    """[(pid, command)] of the runs that must not overlap a deletion: matched by the basename of argv[0] or argv[1], or `-m pytest`; this process and its ancestors never count."""
    mine = set()
    pid = os.getpid()
    while pid and pid not in mine:
        mine.add(pid)
        try:
            pid = int(re.search(r"^PPid:\s*(\d+)", open(os.path.join(proc_root, str(pid), "status")).read(), re.M).group(1))
        except (OSError, AttributeError, ValueError):
            break
    out = []
    for d in glob.glob(os.path.join(proc_root, "[0-9]*")):
        try:
            argv = open(os.path.join(d, "cmdline"), "rb").read().split(b"\0")
        except OSError:
            continue
        argv = [a.decode("utf-8", "replace") for a in argv if a]
        n = int(os.path.basename(d))
        if n in mine or not argv:
            continue
        names = [os.path.basename(a) for a in argv[:2]]
        if any(x in GUARDED or (x.startswith("build_env_") and x.endswith(".sh")) for x in names) or (len(argv) > 2 and "-m" in argv[:4] and "pytest" in argv[:5]):
            out.append((n, " ".join(argv)[:100]))
    return out


# ---- report -------------------------------------------------------------------------------------------------------------------------------

def build_report(repo, home, with_images=True):
    lines, plan = [], {}
    wts = rri.worktrees(repo)
    cands, kept, notes = branch_plan(repo)
    plan["branches"] = cands
    ip = None
    inotes = []
    if with_images and shutil.which("docker"):
        try:
            ip = image_plan(repo, home)
        except rri.Refuse as e:
            inotes.append(f"image part REFUSED ({e}): nothing is a candidate")
    plan["images"] = ip
    du = shutil.disk_usage(home)
    attention = []
    if ip and ip["untagged"] > 150:
        attention.append(f"{ip['untagged']} untagged images")
    if du.free / du.total < 0.15:
        attention.append(f"free disk {du.free / du.total:.0%}")
    if cands or (ip and ip["candidates"]):
        attention.append("there is something to apply")
    lines.append(f"gc_workspace report {datetime.datetime.now(datetime.timezone.utc):%Y-%m-%dT%H:%M:%SZ}")
    lines.append(f"summary: free disk {gb(du.free)} of {gb(du.total)}; apply would delete {len(cands)} branches" + (f", {len(ip['candidates'])} images (about {gb(ip['estimate'])} by the estimate)" if ip else ", no images (docker not usable)"))
    lines.append("ATTENTION: " + ("; ".join(attention) if attention else "none"))
    lines.append("")
    lines.append(f"worktrees ({len(wts)}; never removed by this script):")
    for w in wts:
        lines.append(f"  {w}")
    lines.append("")
    lines.append(f"branches: {len(cands)} candidates, {len(kept)} kept")
    lines += [f"  note: {n}" for n in notes]
    lines += [f"  delete {n} {t[:8]} ({w})" for n, t, w in cands]
    reasons = {}
    for n, w in kept:
        reasons.setdefault(w, []).append(n)
    for w, names in sorted(reasons.items()):
        lines.append(f"  kept [{w}]: {len(names)}: {', '.join(names[:12])}{' ...' if len(names) > 12 else ''}")
    lines.append("")
    if ip is None:
        lines.append("images: " + ("; ".join(inotes) if inotes else "docker not usable"))
    else:
        lines.append(f"images: {ip['total']} (tagged {ip['tagged']}, untagged {ip['untagged']}); protected {len(ip['protected'])}; candidates {len(ip['candidates'])}; "
                     f"younger than {MIN_AGE_DAYS} days and unprotected {ip['young']}; estimate of the gain {gb(ip['estimate'])} (layers only candidates hold)")
        zero = [i for i in ip["candidates"] if ip["gain"][i] <= 0]
        lines.append(f"  with a gain: {len(ip['candidates']) - len(zero)}; no gain (duplicates of a layer another image holds): {len(zero)}, removed only with --all-duplicates")
        by = {}
        for i, why in ip["protected"].items():
            by.setdefault(why.split(" in ")[0], []).append(i)
        for why, v in sorted(by.items()):
            lines.append(f"  protected [{why}]: {len(v)}")
        lines.append("  tagged images (listed, never removed by this script):")
        for size, tag, i in sorted(ip["tagged_list"], reverse=True):
            lines.append(f"    {tag} {gb(size)} {i[7:19]}")
        lines.append("  first candidates by gain: " + ", ".join(f"{i[7:19]} {gb(ip['gain'][i])}" for i in ip["candidates"][:5]))
    return "\n".join(lines) + "\n", plan


def write_report(text, backup):
    os.makedirs(backup, exist_ok=True)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    for name in (f"report-{stamp}.txt", "latest.txt"):
        with open(os.path.join(backup, name), "w", encoding="utf-8") as f:
            f.write(text)
    return stamp


# ---- apply --------------------------------------------------------------------------------------------------------------------------------

def apply_branches(repo, cands, backup, stamp):
    if not cands:
        print("branches: nothing to delete")
        return 0
    bundle = os.path.join(backup, f"branches-{stamp}.bundle")
    names = os.path.join(backup, f"deleted-branches-{stamp}.txt")
    args = ["git", "-C", repo, "bundle", "create", bundle, *[f"refs/heads/{n}" for n, _, _ in cands], "^origin/main"]
    if sh(args, check=False).returncode != 0 or sh(["git", "-C", repo, "bundle", "verify", bundle], check=False).returncode != 0:
        print("branches: the bundle could not be made or verified: no branch was deleted")
        return 4
    with open(names, "w", encoding="utf-8") as f:                        # before the first deletion
        f.write("".join(f"{n} {t}\n" for n, t, _ in cands))
    checked = {l[len("branch refs/heads/"):].strip() for l in sh(["git", "-C", repo, "worktree", "list", "--porcelain"]).stdout.splitlines() if l.startswith("branch refs/heads/")}
    done = 0
    for n, t, _ in cands:
        if n in checked:
            continue
        if sh(["git", "-C", repo, "branch", "-D", n], check=False).returncode == 0:
            done += 1
    print(f"branches: deleted {done} of {len(cands)} (bundle {bundle}, names {names})")
    return 0


def apply_images(repo, home, ip, max_n, batch, all_dups, backup):
    todo = [i for i in ip["candidates"] if all_dups or ip["gain"][i] > 0]
    if max_n:
        todo = todo[:max_n]
    removed = refused = 0
    for k in range(0, len(todo), batch):
        before = (shutil.disk_usage(home).free, len(rri.image_ids()))
        prot = protected_images(repo, home, set(rri.image_ids()), ip["tagged_ids"])       # re-read: a pin written meanwhile protects
        for i in todo[k:k + batch]:
            if i in prot:
                continue
            if sh(["docker", "rmi", i], check=False).returncode == 0:
                removed += 1
            else:
                refused += 1
        after = (shutil.disk_usage(home).free, len(rri.image_ids()))
        print(f"images: batch {k // batch + 1}: images {before[1]}→{after[1]}, free disk {gb(before[0])}→{gb(after[0])} (gain {gb(after[0] - before[0])}; docker may release disk late)")
    print(f"images: removed {removed}, refused by docker {refused}")
    ok = True
    for i in ip["protected"]:
        if sh(["docker", "image", "inspect", i], check=False).returncode != 0:
            print(f"GC VERIFY FAILED: protected image {i[:19]} is gone")
            ok = False
    tagged_now = len([l for l in sh(["docker", "images", "--format", "{{.Repository}}:{{.Tag}}"]).stdout.split() if l and not l.startswith("<none>")])
    if tagged_now != ip["tagged"]:
        print(f"GC VERIFY FAILED: the tagged images are {tagged_now}, they were {ip['tagged']}")
        ok = False
    return 0 if ok else 4


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("mode", nargs="?", default="report", choices=["report", "apply"])
    ap.add_argument("--branches", action="store_true")
    ap.add_argument("--images", action="store_true")
    ap.add_argument("--max", type=int, default=0)
    ap.add_argument("--batch", type=int, default=BATCH)
    ap.add_argument("--all-duplicates", action="store_true")
    ap.add_argument("--repo", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    ap.add_argument("--home", default=os.path.expanduser("~"))
    ap.add_argument("--backup-dir", default=None)
    ap.add_argument("--proc-root", default="/proc")
    o = ap.parse_args(argv)
    repo, home = os.path.abspath(o.repo), o.home
    backup = o.backup_dir or os.path.join(home, "backups", "gc")
    if o.mode == "apply" and not (o.branches or o.images):
        print("apply needs --branches and/or --images")
        return 2
    try:
        text, plan = build_report(repo, home, with_images=(o.mode == "report" or o.images))
    except rri.Refuse as e:
        print(f"gc_workspace: REFUSED ({e})")
        return 3
    stamp = write_report(text, backup)
    print(text, end="")
    if o.mode == "report":
        return 0
    busy = busy_processes(o.proc_root)
    if busy:
        print("apply refused: a verification or build is running: " + "; ".join(f"pid {p} {c}" for p, c in busy))
        return 3
    rc = 0
    if o.branches:
        rc = max(rc, apply_branches(repo, plan["branches"], backup, stamp))
    if o.images:
        if plan["images"] is None:
            print("images: no plan (docker not usable or REFUSED): nothing removed")
            return 3
        rc = max(rc, apply_images(repo, home, plan["images"], o.max, o.batch, o.all_duplicates, backup))
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
