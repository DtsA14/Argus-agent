"""SPEC_READER_NO_VERDICT_RETRY mutants: one change each; each must fail the test files below. git checkout restores (commit first)."""
import subprocess
PY = ".venv-verify/bin/python"
TESTS = ["tests/test_patch_read_run.py", "tests/test_chat_progress.py"]
R, C = "router/patch_read_run.py", "router/chat_progress.py"
M = [
 ("no retry", R, "for step in (0, 1):", "for step in (0,):"),
 ("three attempts", R, ["for step in (0, 1):", "                    if step == 0:\n                        continue"], ["for step in (0, 1, 2):", "                    if step < 2:\n                        continue"]),
 ("an unusable retry does not stop the run", R, "                    if step == 0:\n                        continue\n                    stop = True\n                    break", "                    if step == 0:\n                        continue\n                    break"),
 ("retry also after a verdict", R, "both readers' findings are wanted in one note\n                break\n", "both readers' findings are wanted in one note\n                continue\n"),
 ("retry a failed call", R, "\"why\": f\"call failed: {type(e).__name__}\"})\n                    stop = True\n                    break", "\"why\": f\"call failed: {type(e).__name__}\"})\n                    continue"),
 ("reuse the reservation", R, "                res = tr.reservation(len(text), max_output, worst)\n", "                res = res if step else tr.reservation(len(text), max_output, worst)\n"),
 ("no cap check on the retry", R, 'if totals["usd"] + worst > cap_usd:', 'if step == 0 and totals["usd"] + worst > cap_usd:'),
 ("cap stop ends only the inner loop", R, 'cap_usd:.2f}"\n                    stop = True\n                    break', 'cap_usd:.2f}"\n                    break'),
 ("retried flag missing", R, '**({"retried": True} if step == 0 else {})', '**({})'),
 ("retried flag on the last entry too", R, '**({"retried": True} if step == 0 else {})', '**({"retried": True})'),
 ("step is 0 on both calls", R, '"step": step}', '"step": 0}'),
 ("retry only a not-JSON reply", R, "                    if step == 0:\n                        continue", "                    if step == 0 and why.startswith(\"the reply is not\"):\n                        continue"),
 ("retry only a cut reply", R, "                    if step == 0:\n                        continue", "                    if step == 0 and why.startswith(\"the reply was\"):\n                        continue"),
 ("second= from the step", R, "second=(n == 1), severity=severity)", "second=(step == 1), severity=severity)"),
 ("progress: never in flight", C, "in_flight = len(started) > len(done)", "in_flight = False"),
 ("progress: reader count = call count", C, 'n_started = len({e["model"] for e in started}) if named else len(started)', "n_started = len(started)"),
]
killed, surv = 0, []
for i, (name, f, old, new) in enumerate(M):
    s = open(f).read()
    olds, news = (old, new) if isinstance(old, list) else ([old], [new])
    if any(s.count(o) != 1 for o in olds):
        print(i, name, "BAD count", [s.count(o) for o in olds], flush=True); surv.append(name + " BAD"); continue
    for o, n_ in zip(olds, news):
        s = s.replace(o, n_)
    open(f, "w").write(s)
    r = subprocess.run([PY, "-m", "pytest", *TESTS, "-q", "-x", "-p", "no:cacheprovider"], capture_output=True, text=True)
    subprocess.run(["git", "checkout", "--", f])
    ok = r.returncode != 0
    print(i, name, "killed" if ok else "SURVIVED", flush=True)
    killed += ok
    if not ok: surv.append(name)
print("RESULT", killed, "killed of", len(M), "; survived:", surv)
print("done")
