#!/usr/bin/env python3
"""The sandbox images one `verify_at` run made are removed when it ends (docs/reviews/SPEC_VERIFY_AT_IMAGES.md).

  release_run_images.py snapshot FILE
      the ids of every image now (`docker images -a -q --no-trunc`), sorted, one a line, into FILE; docker missing or failing writes an empty file and exits 0.
  release_run_images.py release FILE --own WORKTREE [--repo DIR]
      the images that are not in FILE are the run's candidates. One is removed (plain `docker rmi <id>`, never -f) only when this run can be shown to have made it: its id is in the
      bare pin files `.sandbox_image*` of WORKTREE (the run's own worktree), or it has the root-filesystem layer of an `.sandbox_image_*.json` of WORKTREE (a reproducible build
      leaves the same layer each time, so the images a test of the run built are found too). It is never removed when it is protected (the bare pins of every OTHER worktree of the
      repository, the pins of every `jobs/*/build/out`, an image used by any container, running or stopped) or younger than 120 s. Prints one summary line; exits 3 with
      `images: REFUSED (<why>)` when it cannot be sure (snapshot missing or empty; `git worktree list`, a pin file or docker cannot be read). verify_at.sh calls it with `|| true`:
      a cleanup never changes a verdict.
Standard library only; docker and git are commands. Never touches tags, the network or any file."""
import argparse
import datetime
import glob
import json
import os
import re
import subprocess
import sys

MIN_AGE_S = 120
BARE_PIN = re.compile(r"^\.sandbox_image(_[A-Za-z0-9_]+)?$")        # `.sandbox_image`, `.sandbox_image_NAME`; never the .json or .check.json beside it
ID = re.compile(r"^sha256:[0-9a-f]{64}$")
REF = re.compile(r"^[^@\s]+@sha256:[0-9a-f]{64}$")                  # the live `.sandbox_image` is `python@sha256:...`, a repo digest
NAME = re.compile(r"^\.sandbox_image_([A-Za-z0-9_]+?)(\.json)?$")


class Refuse(Exception):
    pass


def run(args, cwd=None):
    try:
        p = subprocess.run(args, capture_output=True, text=True, cwd=cwd, timeout=120)
    except (OSError, subprocess.SubprocessError) as e:
        raise Refuse(f"{args[0]} {args[1] if len(args) > 1 else ''} did not run: {type(e).__name__}") from None
    if p.returncode != 0:
        raise Refuse(f"{' '.join(args[:3])} failed")
    return p.stdout


def image_ids():
    return {l.strip() for l in run(["docker", "images", "-a", "-q", "--no-trunc"]).splitlines() if l.strip()}


def worktrees(repo):
    out = run(["git", "-C", repo, "worktree", "list", "--porcelain"])
    paths = [l[len("worktree "):].strip() for l in out.splitlines() if l.startswith("worktree ")]
    if not paths:
        raise Refuse("git worktree list is empty")
    return paths


def resolve(text):
    """The image id a pin names: `sha256:<hex>` as it is, `name@sha256:<hex>` through docker; anything else (an empty or damaged file) names nothing."""
    text = text.strip()
    if ID.match(text):
        return text
    if REF.match(text):
        try:
            return run(["docker", "image", "inspect", "--format", "{{.Id}}", text]).strip() or None
        except Refuse:
            return None
    return None


def bare_pins(directory):
    """{file name: image id or None} of the bare pin files of one directory; a file that exists and cannot be read refuses the run."""
    out = {}
    for name in sorted(os.listdir(directory)) if os.path.isdir(directory) else []:
        if BARE_PIN.match(name) and os.path.isfile(os.path.join(directory, name)):
            try:
                out[name] = resolve(open(os.path.join(directory, name), encoding="utf-8").read())
            except OSError:
                raise Refuse(f"the pin {name} in {directory} cannot be read") from None
    return out


def json_fields(directory, keys):
    out = {}
    for path in sorted(glob.glob(os.path.join(directory, ".sandbox_image_*.json"))):
        if path.endswith(".check.json"):
            continue
        try:
            data = json.load(open(path, encoding="utf-8"))
        except (OSError, ValueError):
            continue                                             # damaged metadata protects nothing and proves nothing
        for k in keys:
            v = data.get(k) if isinstance(data, dict) else None
            if isinstance(v, str) and v:
                out.setdefault(os.path.basename(path), {})[k] = v
    return out


def age_seconds(created):
    """Seconds since an ISO 8601 `Created`; None when it cannot be read (then the image is treated as young)."""
    try:
        t = re.sub(r"(\.\d{1,6})\d*", r"\1", created.replace("Z", "+00:00"))
        return (datetime.datetime.now(datetime.timezone.utc) - datetime.datetime.fromisoformat(t)).total_seconds()
    except (ValueError, AttributeError):
        return None


def snapshot(path):
    try:
        ids = sorted(image_ids())
    except Refuse:
        ids = []
    with open(path, "w", encoding="utf-8") as f:
        f.write("".join(i + "\n" for i in ids))
    return 0


def release(snapfile, own, repo):
    try:
        before = {l.strip() for l in open(snapfile, encoding="utf-8").read().splitlines() if l.strip()}
    except OSError:
        raise Refuse("the snapshot cannot be read") from None
    if not before:
        raise Refuse("the snapshot is empty")
    own = os.path.realpath(own)
    roots = [os.path.realpath(p) for p in worktrees(repo)]
    protected = set()
    for root in roots:                                           # the run's own worktree protects nothing: its pins are the evidence of what the run made
        if root != own:
            protected |= {v for v in bare_pins(root).values() if v}
            protected |= {i for d in json_fields(root, ("image", "base")).values() for i in d.values() if ID.match(i)}
        for out in glob.glob(os.path.join(root, "jobs", "*", "build", "out")):          # a chat build: pinned here for minutes before it moves into the live checkout
            protected |= {v for v in bare_pins(out).values() if v}
    cids = run(["docker", "ps", "-a", "-q", "--no-trunc"]).split()
    if cids:
        protected |= {l.strip() for l in run(["docker", "inspect", "--format", "{{.Image}}", *cids]).splitlines() if l.strip()}
    now_ids = image_ids()
    new = sorted(now_ids - before)
    own_pins = bare_pins(own) if os.path.isdir(own) else {}
    own_by_id = {v: NAME.match(k).group(1) if NAME.match(k) else "base" for k, v in own_pins.items() if v}
    own_layers = {d["rootfs"]: NAME.match(k).group(1) for k, d in json_fields(own, ("rootfs",)).items() if NAME.match(k)} if os.path.isdir(own) else {}
    removed, kept = {}, {"protected": 0, "young": 0, "refused": 0, "not_this_run": 0}
    info = {}
    if new:
        for item in json.loads(run(["docker", "image", "inspect", *new])):
            info[item.get("Id", "")] = item
    for i in new:
        item = info.get(i) or {}
        layers = (item.get("RootFS") or {}).get("Layers") or []
        label = own_by_id.get(i) or next((own_layers[l] for l in layers if l in own_layers), None)
        if label is None:
            kept["not_this_run"] += 1
        elif i in protected:
            kept["protected"] += 1
        elif (age_seconds(item.get("Created", "")) or 0) < MIN_AGE_S:          # unreadable counts as young
            kept["young"] += 1
        else:
            try:
                run(["docker", "rmi", i])
                removed[label] = removed.get(label, 0) + 1
            except Refuse:
                kept["refused"] += 1                              # in use, or a child of another image: docker decides, never -f
    after = len(image_ids())
    names = ", ".join(f"{k} {v}" for k, v in sorted(removed.items()))
    print(f"verify_at: images removed {sum(removed.values())}{' (' + names + ')' if names else ''}, kept "
          f"{sum(kept.values())} [protected {kept['protected']}, young {kept['young']}, refused {kept['refused']}, not this run {kept['not_this_run']}]; "
          f"docker {len(before)}→{after}")
    return 0


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("snapshot").add_argument("file")
    r = sub.add_parser("release")
    r.add_argument("file")
    r.add_argument("--own", required=True)
    r.add_argument("--repo", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    o = ap.parse_args(argv)
    if o.cmd == "snapshot":
        return snapshot(o.file)
    try:
        return release(o.file, o.own, os.path.abspath(o.repo))
    except Refuse as e:
        print(f"verify_at: images REFUSED ({e}); nothing was removed")
        return 3


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
