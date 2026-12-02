import subprocess, sys, time, os
WT = "/home/ubuntu/wt-snap-mut"
PY = "/home/ubuntu/pilot3a_live/.venv-verify/bin/python"
T = ["tests/test_snapshot_plan.py"]
SP, IN = "codetask/snapshot_plan.py", "acceptance/intake.py"
M = [  # (name, file, old, new, tests)
 ("name match not lowered", SP, "fnmatch.fnmatchcase(part.lower(), pat)", "fnmatch.fnmatchcase(part, pat)", T),
 ("name match basename only", SP, 'for part in path.split("/") for pat', 'for part in path.split("/")[-1:] for pat', T),
 ("name match lowers last only", SP, "fnmatch.fnmatchcase(part.lower(), pat) for part in path.split(\"/\")", "fnmatch.fnmatchcase(part if part != path.split('/')[-1] else part.lower(), pat) for part in path.split(\"/\")", T),
 ("drop .env*", SP, '(".env*", "*.env", ', '("*.env", ', T),
 ("drop secret*", SP, '"credentials*", "secret*", ', '"credentials*", ', T),
 ("drop credentials*", SP, '"credentials*", "secret*"', '"secret*"', T),
 ("drop __pycache__", SP, '".gnupg", "__pycache__")', '".gnupg")', T),
 ("sk generic 20 -> 40", SP, 'rb"sk-[A-Za-z0-9_-]{20,}"', 'rb"sk-[A-Za-z0-9_-]{40,}"', T),
 ("drop ghp", SP, 'rb"gh[opsu]_[A-Za-z0-9]{30,}",', '', T),
 ("drop AIza", SP, 'rb"AIza[0-9A-Za-z_-]{35}", ', '', T),
 ("drop AKIA", SP, 'rb"AKIA[0-9A-Z]{16}", ', '', T),
 ("drop PEM", SP, 'rb"-----BEGIN [A-Z ]*PRIVATE KEY( BLOCK)?-----", ', '', T),
 ("drop db url", SP, ',\n    rb"(?<![a-z0-9+.-])[a-z][a-z0-9+.-]{1,20}://[^/\\s:@]{1,100}:[^/\\s@]{6,200}@"))', '))', T),
 ("registered value unchecked", SP, ' or any(v.encode("utf-8") in body for v in registered)', '', T),
 ("scan head only", SP, "_holds_secret(body, registered) else", "_holds_secret(body[:100000], registered) else", T),
 ("binary window 7", SP, 'b"\\0" in body[:BINARY_HEAD]', 'b"\\0" in body[:7]', T),
 ("binary window 8001", SP, 'b"\\0" in body[:BINARY_HEAD]', 'b"\\0" in body[:8001]', T),
 ("large >=", SP, "if sizes[s] > MAX_FILE:\n            continue", "if sizes[s] >= MAX_FILE:\n            continue", T),
 ("large reads", SP, "readable = sorted({s for s, p in rest if sizes[s] <= MAX_FILE})", "readable = sorted({s for s, p in rest})", T),
 ("large list >=", SP, "large = [p for s, p in rest if sizes[s] > MAX_FILE]", "large = [p for s, p in rest if sizes[s] >= MAX_FILE]", T),
 ("odd check ignores symlinks", SP, "    if odd:\n        raise intake.IntakeError(f\"not regular", "    if False:\n        raise intake.IntakeError(f\"not regular", T),
 ("odd check hits withheld", SP, ") and not name_withheld(p)]", ")]", T),
 ("chunk never resets", SP, "            yield cur\n            cur, total = [], 0", "            yield cur\n            cur, total = [], total", T),
 ("chunk last dropped", SP, "    if cur:\n        yield cur", "    if False:\n        yield cur", T),
 ("cache key without registered", SP, 'RULES_SHA, hashlib.sha256("\\0".join(registered).encode()).hexdigest())', 'RULES_SHA, "")', T),
 ("cache key unresolved commit", SP, "    commit = intake.git(repo, \"rev-parse\", \"--verify\", f\"{commit}^{{commit}}\", clean=True).decode().strip()\n", "", T),
 ("no cache", SP, "    if hit is not None:\n        return hit", "    if False:\n        return hit", T),
 ("verdict filter dropped", SP, "(kept if v == \"ok\" else binary if v == \"binary\" else content).append(p)", "kept.append(p)", T),
 ("digest without blob", SP, 'f"{p}\\0{blob_of[p]}\\n"', 'f"{p}\\n"', T),
 ("commit check removed", SP, 'if not FULL_SHA.fullmatch(commit or "") or plan.commit != commit:', "if False:", T),
 ("ref accepted by copy", SP, 'if not FULL_SHA.fullmatch(commit or "") or plan.commit != commit:', "if plan.commit != commit and False:", T),
 ("leftover part kept", SP, "        if part.exists():\n            shutil.rmtree(part)\n", "", T),
 ("copy without rename", SP, "        os.replace(part, source)\n", "        source = part\n", T),
 ("copy all (only None)", SP, "only=dict(plan.kept_blobs), clean=True)", "only=None, clean=True)", T),
 ("names cap 1", SP, "NAMES_SHOWN = 200", "NAMES_SHOWN = 1", T),
 ("no lock on evict", SP, "    with _cache_lock:\n        while len(_cache) >= 8:\n            _cache.pop(next(iter(_cache)), None)", "    if True:\n        while len(_cache) >= 8:\n            _cache.pop(next(iter(_cache)))", T),
 ("rules version out of sha", SP, "MAX_FILE, BINARY_HEAD, RULES_VERSION]).encode()", "MAX_FILE, BINARY_HEAD]).encode()", T),
 ("only: wrong blob accepted", IN, "bad = sorted(p for p, sha in only.items() if by_path.get(p) != sha)", "bad = sorted(p for p, sha in only.items() if p not in by_path)", T),
 ("only: exclude mixes", IN, 'if exclude:\n            raise IntakeError("only and exclude do not mix")', "if False:\n            raise IntakeError('x')", T),
 ("only: empty means all", IN, "    if only is not None:\n        if exclude:", "    if only:\n        if exclude:", T),
 ("only: extras written", IN, "keep = [(m, k, s, p) for m, k, s, p in entries if p in only]", "keep = [(m, k, s, p) for m, k, s, p in entries if p in only or p.startswith('.')]", T),
]
only = sys.argv[1:]
res = []
for i, (name, f, old, new, tests) in enumerate(M):
    if only and str(i) not in only: continue
    path = os.path.join(WT, f)
    src = open(path).read()
    if src.count(old) != 1:
        print(f"{i} {name}: PATTERN COUNT {src.count(old)}", flush=True); res.append((name, "BADPATTERN")); continue
    open(path, "w").write(src.replace(old, new))
    t0 = time.time()
    try:
        r = subprocess.run(["bash", "-c", f"ulimit -v 6000000; cd {WT} && timeout 200 {PY} -m pytest {' '.join(tests)} -q -x -p no:cacheprovider 2>&1 | tail -3"], capture_output=True, text=True, timeout=260)
        out = r.stdout
        verdict = "SURVIVED" if " passed" in out and " failed" not in out and "error" not in out.lower() else "killed"
    except subprocess.TimeoutExpired:
        verdict = "killed(timeout)"
    finally:
        open(path, "w").write(src)
    print(f"{i} {name}: {verdict} ({time.time()-t0:.0f}s)", flush=True)
    res.append((name, verdict))
print("RESULT", sum(1 for _, v in res if v.startswith("killed")), "killed of", len(res), "; survived:", [n for n, v in res if v == "SURVIVED"], "; bad:", [n for n, v in res if v == "BADPATTERN"])
