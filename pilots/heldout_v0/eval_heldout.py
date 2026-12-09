"""Score one GLM draft of heldout_v0: its tests against BASE, FINAL (the code of that issue as applied, with the real defects) and LATEST (af3712a, after the fixes).
failed on FINAL and passed on LATEST = caught a real defect; failed on both = a suspect test. usage: eval_heldout.py <job id> <final commit>"""
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path
REPO = "/home/ubuntu/pos-kafe"; IMAGE = "0c58c92bd679"; JOBS = Path("/home/ubuntu/argus-experiments/heldout_v0/jobs")
SCR = "/tmp/claude-1001/-home-ubuntu/37449099-23e1-4076-bc9f-5c6e574ce18f/scratchpad"
job, final = sys.argv[1], sys.argv[2]
run = next(p for p in sorted((JOBS / job / "runs").iterdir()) if p.name.endswith("-d1"))
d = json.load(open(run / "draft.json")); jj = json.load(open(JOBS / job / "job.json"))
base = jj["inputs"]["commit"]
files = [(x["path"], x["content"]) for x in (d.get("new_tests") or []) + (d.get("changed_tests") or [])]
ev = [json.loads(l) for l in open(run / "events.jsonl") if l.strip().startswith("{")]
llm = [e for e in ev if e["event"] == "llm_call"]; ts = [e["ts"] for e in ev if "ts" in e]
print(json.dumps({"job": job, "span_s": round(ts[-1] - ts[0]), "calls": len(llm), "usd": round(sum((e.get("usd_reported_nano") if isinstance(e.get("usd_reported_nano"), int) else (e.get("usd_nano") or 0)) for e in llm) / 1e9, 4),
                  "files": [p for p, _ in files], "tools": (d.get("contract") or {}).get("tools")}))
def run_tree(commit):
    tmp = tempfile.mkdtemp(dir=SCR); t = f"{tmp}/t"
    subprocess.run(["git", "clone", "-q", REPO, t], check=True); subprocess.run(["git", "-C", t, "checkout", "-q", commit], check=True)
    for p, c in files:
        (Path(t) / p).parent.mkdir(parents=True, exist_ok=True); (Path(t) / p).write_text(c)
    r = subprocess.run(["docker", "run", "--rm", "--network", "none", "-e", "PATH=/usr/local/bin:/usr/bin:/bin", "-v", f"{t}:/ws:ro", "-w", "/ws", IMAGE, "python3", "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rf", *[p for p, _ in files]], capture_output=True, text=True, timeout=400)
    shutil.rmtree(tmp, ignore_errors=True)
    out = r.stdout
    failed = re.findall(r"^FAILED (\S+)", out, re.M)
    summ = (out.strip().splitlines() or [""])[-1]
    return failed, summ
res = {}
for name, c in (("BASE", base), ("FINAL", final), ("LATEST", "af3712a")):
    res[name] = run_tree(c); print(name, res[name][1])
ff, fl = set(res["FINAL"][0]), set(res["LATEST"][0])
print("caught (fail on FINAL, pass on LATEST):", sorted(ff - fl))
print("suspect (fail on both):", sorted(ff & fl))
print("only fail on LATEST:", sorted(fl - ff))
