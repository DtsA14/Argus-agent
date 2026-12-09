"""Score one drafter run of the hy4_drafter_v0 test: process metrics from its events, and the quality of its tests against four trees:
GOOD (the real issue 6, d90f01d: the draft's tests must pass), BASE (d6b107b: they must fail), LD1 and DD2 (two patches of the effort test whose neutral tests failed:
a good draft's tests catch them). usage: python eval_draft.py <jobs dir> <job id>   (run with the Argus venv python, -I)"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
REPO = "/home/ubuntu/pos-kafe"
GOOD, BASE = "d90f01d5b287a4483d9ca4c3d33a8a1e43834c0e", "d6b107bf0dbcb760c596b5750c657cd1a75f5c86"
EXP = Path("/home/ubuntu/argus-experiments/effort_v0/jobs")
BAD = {"LD1": EXP / "j20261209_044924_f1be/runs/j20261209_044924_f1be-a1/review/changes.patch",
       "DD2": EXP / "j20261209_045825_50ae/runs/j20261209_045825_50ae-a1/review/changes.patch"}
IMAGE = "0c58c92bd679"
SCR = "/tmp/claude-1001/-home-ubuntu/37449099-23e1-4076-bc9f-5c6e574ce18f/scratchpad"


def process(jobs, job):
    d = Path(jobs) / job / "runs"
    run = next(p for p in sorted(d.iterdir()) if p.name.endswith("-d1"))
    ev = [json.loads(l) for l in open(run / "events.jsonl") if l.strip().startswith("{")]
    llm = [e for e in ev if e["event"] == "llm_call"]
    ts = [e["ts"] for e in ev if "ts" in e]
    usd = sum((e.get("usd_reported_nano") if isinstance(e.get("usd_reported_nano"), int) else (e.get("usd_nano") or 0)) for e in llm) / 1e9
    sub = [e for e in ev if e["event"] == "draft_submitted"]
    res = json.load(open(run / "result.json")) if (run / "result.json").exists() else {}
    return run, {"status": res.get("status"), "span_s": round(ts[-1] - ts[0]), "calls": len(llm), "usd": round(usd, 4), "submits": len(sub),
                 "submits_ok": sum(1 for s in sub if s.get("ok")), "out_tok": sum(e.get("output_tokens") or 0 for e in llm),
                 "reason_tok": sum(e.get("reasoning_tokens") or 0 for e in llm)}


def tree(tmp, name, commit, patch=None):
    t = f"{tmp}/{name}"
    subprocess.run(["git", "clone", "-q", REPO, t], check=True)
    subprocess.run(["git", "-C", t, "checkout", "-q", commit], check=True)
    if patch:
        # the defective implementations: only their source changes (their own tests are replaced by the draft's)
        subprocess.run(["git", "-C", t, "apply", "--whitespace=nowarn", "--include=src/*", str(patch)], check=True)
    return t


def pytest(t, files):
    r = subprocess.run(["docker", "run", "--rm", "--network", "none", "-e", "PATH=/usr/local/bin:/usr/bin:/bin", "-v", f"{t}:/ws:ro", "-w", "/ws", IMAGE,
                        "python3", "-m", "pytest", "-q", "-p", "no:cacheprovider", *files], capture_output=True, text=True, timeout=400)
    last = (r.stdout.strip().splitlines() or [""])[-1]
    return last


def main(jobs, job):
    run, out = process(jobs, job)
    out["job"] = job
    draft_p = run / "draft.json"
    if not draft_p.exists():
        out["draft"] = "none"; print(json.dumps(out)); return
    d = json.load(open(draft_p))
    files = [(x["path"], x["content"]) for x in (d.get("new_tests") or []) + (d.get("changed_tests") or [])]
    out["test_files"] = [p for p, _ in files]
    out["tools"] = (d.get("contract") or {}).get("tools")
    tmp = tempfile.mkdtemp(dir=SCR)
    try:
        for name, commit, patch in (("GOOD", GOOD, None), ("BASE", BASE, None), ("LD1", BASE, BAD["LD1"]), ("DD2", BASE, BAD["DD2"])):
            t = tree(tmp, name, commit, patch)
            for p, c in files:
                (Path(t) / p).parent.mkdir(parents=True, exist_ok=True)
                (Path(t) / p).write_text(c)
            out[name] = pytest(t, [p for p, _ in files])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(json.dumps(out))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
