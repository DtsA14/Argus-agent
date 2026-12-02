# First run (2026-12-02): 39 of 45 killed. Survivors: "only ends covered" (killed after test_every_line_of_the_range_must_be_read...); four equivalent or
# unreachable: "whole = start only" (an end_line-only read never equals the whole text: its answer has a header), "seen keys: all cov counted" and
# "search gives coverage" (no-ops: a SearchFiles call has no `path` argument, and the ghost key has no record), and "gate content not cleaned" / "target not
# cleaned" (a lone surrogate in a model's tool arguments raises in harness/steps.py and harness/llm.py before the gate: unreachable through the loop until the shared core is fixed).
import subprocess, sys, time, os
WT = "/home/ubuntu/wt-pr2-mut"
PY = "/home/ubuntu/pilot3a_live/.venv-verify/bin/python"
T = ["tests/test_project_reader.py"]
F = "codetask/project_reader.py"
M = [  # (name, old, new)
 ("whole-read equality removed", "        if content == text:\n            n = len(text.splitlines())", "        if True:\n            n = len(text.splitlines())"),
 ("line count by newlines", "n = len(text.splitlines())\n            return (path, 1, n)", "n = text.count(chr(10)) + 1\n            return (path, 1, n)"),
 ("header checked before whole", "    whole = not args.get(\"start_line\") and not args.get(\"end_line\")\n    if whole:", "    whole = False\n    if whole:"),
 ("header last = group 3", "return path, int(m.group(1)), int(m.group(2))", "return path, int(m.group(1)), int(m.group(3))"),
 ("whole = start only", "whole = not args.get(\"start_line\") and not args.get(\"end_line\")", "whole = not args.get(\"start_line\")"),
 ("seen keys: all cov counted", "        for k in list(self.seen):\n            rec = self._m.get(COV + k)", "        for k in list(self.seen) + ['cov:ghost']:\n            rec = self._m.get(COV + k)"),
 ("seen not noted on replay", "        if v is not None and isinstance(key, str):\n            self.seen.add(key)\n        return v", "        return v"),
 ("coverage range off by one", "update(range(int(rec[1]), int(rec[2]) + 1))", "update(range(int(rec[1]), int(rec[2])))"),
 ("search gives coverage", "            if name == \"ReadFile\":\n                shown = shown_range(jail, args, content)", "            if name in (\"ReadFile\", \"SearchFiles\"):\n                shown = shown_range(jail, args, content)"),
 ("cov not put in memo", "                memo.put(COV + key, list(shown) if shown else [])", "                pass"),
 ("bool lines allowed", "return isinstance(v, int) and not isinstance(v, bool)", "return isinstance(v, int)"),
 ("extra keys in finding", "if not isinstance(f, dict) or set(f) != FINDING_KEYS:", "if not isinstance(f, dict) or not FINDING_KEYS <= set(f):"),
 ("extra top keys", "    extra = set(args) - TOP_KEYS\n    if extra or ", "    extra = set()\n    if extra or "),
 ("findings bound +1", "len(findings) > FINDINGS_MAX:", "len(findings) > FINDINGS_MAX + 1:"),
 ("unknown count unbounded", "or len(unknown) > UNKNOWN_COUNT:", ":"),
 ("unknown multiline ok", "f\"unknown[{i}]\", UNKNOWN_MAX, newlines=False)", "f\"unknown[{i}]\", UNKNOWN_MAX)"),
 ("note unchecked", "        why = iw.text_problem(f[\"note\"], f\"finding {i + 1} note\", NOTE_MAX, newlines=False)\n        if why:\n            out.append(why)\n", ""),
 ("no-finding rule off", "    if not out and not findings and not unknown:", "    if False:"),
 ("file text check off", "        elif norm_text_problem(f[\"file\"]):", "        elif False:"),
 ("path not normalised", "    path = norm_path(jail, f[\"file\"])\n    if path is None:\n        return f\"file", "    path = f[\"file\"]\n    if path is None:\n        return f\"file"),
 ("span +1", "if b - a + 1 > SPAN_MAX:", "if b - a + 1 > SPAN_MAX + 1:"),
 ("quote max off", "    if len(quote) > QUOTE_MAX:", "    if False:"),
 ("quote min -1", "if len(\"\".join(quote.split())) < QUOTE_MIN:", "if len(\"\".join(quote.split())) < QUOTE_MIN - 1:"),
 ("past-end off", "    if b > len(lines):", "    if False:"),
 ("only ends covered", "missing = [i for i in range(a, b + 1) if i not in seen]", "missing = [i for i in (a, b) if i not in seen]"),
 ("no squash", "    nq = squash(quote)", "    nq = quote"),
 ("casefold", "    nq = squash(quote)\n    span = lambda x, y: squash(\"\\n\".join(lines[x - 1:y]))", "    nq = squash(quote).lower()\n    span = lambda x, y: squash(\"\\n\".join(lines[x - 1:y])).lower()"),
 ("minimal from below off", " or nq in span(a, b - 1)):", "):"),
 ("minimal from above off", "(nq in span(a + 1, b) or ", "(False or "),
 ("last ignores step", "    last = last or n >= max_submits", "    last = n >= max_submits"),
 ("last = n > max", "    last = last or n >= max_submits", "    last = last or n > max_submits"),
 ("malformed at last rejected", "        if last:\n            return {\"content\": \"Stopped: the report is malformed", "        if False:\n            return {\"content\": \"Stopped: the report is malformed"),
 ("never drop", "    if not last:\n        return _rejected([f\"finding", "    if True:\n        return _rejected([f\"finding"),
 ("empty after drop accepted", "    if not kept and not unknown:", "    if False:"),
 ("dropped count zero", "\"unknown\": list(unknown), \"dropped\": len(bad)}", "\"unknown\": list(unknown), \"dropped\": 0}"),
 ("tool list +WriteFile", "tools=[ListFiles, SearchFiles, ReadFile, SubmitReport]", "tools=[ListFiles, SearchFiles, ReadFile, WriteFile, SubmitReport]"),
 ("tool list -ReadFile", "tools=[ListFiles, SearchFiles, ReadFile, SubmitReport]", "tools=[ListFiles, SearchFiles, SubmitReport]"),
 ("failed branch off", "        if a[\"end\"] == \"submitted\" and a[\"result\"].get(\"failed\"):", "        if False:"),
 ("other ends reported", "        return {**out, \"status\": FAILED, \"stop_reason\": a[\"end\"]}", "        return {**out, \"status\": REPORTED, \"stop_reason\": a[\"end\"], \"written\": {}}"),
 ("budget check off", "        if lim[\"attempt_usd\"] <= 0:", "        if False:"),
 ("gate content not cleaned", "            record[\"content\"] = clean_reply(record[\"content\"])\n", ""),
 ("target not cleaned", "target=clean_reply(target[:TARGET_MAX])", "target=target[:TARGET_MAX]"),
 ("fence dropped in report", "fence(f[\"quote\"])", "f[\"quote\"]"),
 ("not-a-proof line dropped", " \"A model's reading, not a proof.\"", " \"\""),
 ("FAILED named as writer's", 'REPORTED, FAILED, BLOCKED, FAILED_BUDGET = "REPORTED", "READ_FAILED"', 'REPORTED, FAILED, BLOCKED, FAILED_BUDGET = "REPORTED", "WRITE_FAILED"'),
]
only = sys.argv[1:]
res = []
for i, (name, old, new) in enumerate(M):
    if only and str(i) not in only: continue
    path = os.path.join(WT, F)
    src = open(path).read()
    if src.count(old) != 1:
        print(f"{i} {name}: PATTERN COUNT {src.count(old)}", flush=True); res.append((name, "BADPATTERN")); continue
    open(path, "w").write(src.replace(old, new))
    t0 = time.time()
    try:
        r = subprocess.run(["bash", "-c", f"ulimit -v 6000000; cd {WT} && timeout 200 {PY} -m pytest {' '.join(T)} -q -x -p no:cacheprovider 2>&1 | tail -3"], capture_output=True, text=True, timeout=260)
        out = r.stdout
        verdict = "SURVIVED" if " passed" in out and " failed" not in out and "error" not in out.lower() else "killed"
    except subprocess.TimeoutExpired:
        verdict = "killed(timeout)"
    finally:
        open(path, "w").write(src)
    print(f"{i} {name}: {verdict} ({time.time()-t0:.0f}s)", flush=True)
    res.append((name, verdict))
print("RESULT", sum(1 for _, v in res if v.startswith("killed")), "killed of", len(res), "; survived:", [n for n, v in res if v == "SURVIVED"], "; bad:", [n for n, v in res if v == "BADPATTERN"])
