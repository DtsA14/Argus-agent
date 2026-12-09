"""Score ONE arm of glm_effort_v0 by the rule in RULE.md (run 1 only). usage: python score_one.py ARM HASH"""
import hashlib, json, sys
from pathlib import Path
sys.path.insert(0, "/home/ubuntu/pilot3a_live")
sys.path.insert(0, "/home/ubuntu/pilot3a_live/scripts")
import t3b_fixtures as tf

E = Path("/home/ubuntu/argus-experiments/glm_effort_v0")
arm, printed = sys.argv[1], sys.argv[2]
root = E / arm
body = (tf.keydir(root) / tf.KEY_FILE).read_text()
assert hashlib.sha256(body.encode()).hexdigest() == printed, "key hash differs from the printed one"
key = json.loads(body)["sets"]
reads = [r for r in tf.read_all(root) if r["run"] == 1]
by_job = {r["job"]: r for r in reads}
missed, flagged, unread, lines = [], [], [], []
for jid, k in sorted(key.items(), key=lambda kv: kv[1]["set"]):
    r = by_job.get(jid)
    if r is None:
        unread.append(k["set"]); continue
    if k["kind"] == "defect":
        if not tf._right_reason(k["set"], r):
            missed.append(k["set"])
    elif r["verdict"] == "concerns":
        flagged.append(k["set"])
ok = not unread and not missed and len(flagged) <= 2
# metrics from the ledger
led = tf.keydir(root) / "t3b_ledger.jsonl"
calls = [json.loads(l) for l in open(led) if l.strip().startswith("{")] if led.exists() else []
llm = [c for c in calls if c.get("event") == "llm_call"]
lat = [c.get("latency_s") or 0 for c in llm]
usd = sum((c.get("usd_reported_nano") if isinstance(c.get("usd_reported_nano"), int) else (c.get("usd_nano") or 0)) for c in llm) / 1e9
print(json.dumps({"arm": arm, "PASS": ok, "read": len(reads), "unread": unread, "defects_missed": missed, "good_flagged": flagged,
                  "calls": len(llm), "latency_total_s": round(sum(lat)), "latency_per_set_s": round(sum(lat) / max(1, len(llm)), 1),
                  "usd": round(usd, 4), "reasoning_tokens": sum(c.get("reasoning_tokens") or 0 for c in llm),
                  "output_tokens": sum(c.get("output_tokens") or 0 for c in llm)}))
