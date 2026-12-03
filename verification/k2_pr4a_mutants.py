"""K2 step 1 PR 4a mutants: one-line changes; each must fail the two test files. git checkout restores (commit first)."""
import subprocess
PY = ".venv-verify/bin/python"
TESTS = ["tests/test_chat_apply_reply.py", "tests/test_k2_chat_side.py"]
A, P, S, J = "router/chat_apply.py", "router/prd_job.py", "router/chat_steps.py", "router/chat_static/app.js"
RC = 'a.runs_code(cfg, i.get("environment"))'
M = [
 ("text-only still checks the queue", A, "            if not text_only:\n                pj._repo_state(", "            if True:\n                pj._repo_state("),
 ("no mode check", A, "            pj._check_mode(SimpleNamespace(data=d, id=job_id), cfg)", "            pass"),
 ("never text only", A, 'text_only = isinstance(i, dict) and i.get("text_only") is True', "text_only = False"),
 ("always text only", A, 'text_only = isinstance(i, dict) and i.get("text_only") is True', "text_only = True"),
 ("any truthy flag", A, 'i.get("text_only") is True', 'i.get("text_only")'),
 ("flag always on the card", A, "**({\"text_only\": True} if text_only else " + RC + ")}", '"text_only": text_only, **' + RC + "}"),
 ("code warning on a text-only card", A, "**({\"text_only\": True} if text_only else " + RC + ")}", "**({\"text_only\": True, **" + RC + "} if text_only else " + RC + ")}"),
 ("plan wording on a text-only card", A, "Nothing is queued and nothing runs on Argus\" if text_only", "the plan is replaced, an approval lapses\" if text_only"),
 ("mode check ignores the path", P, 'if i["repo"] != path or i["ref"] != ref:', 'if i["ref"] != ref:'),
 ("mode check ignores the ref", P, 'if i["repo"] != path or i["ref"] != ref:', 'if i["repo"] != path:'),
 ("reply box forced off again", S, '                step["writer"] = self._words(d.get("conversation"))', '                step["writer"] = self._words(d.get("conversation"))\n                if text_only and isinstance(step["writer"], dict):\n                    step["writer"]["can_reply"] = False'),
 ("plan step back", S, 'and not text_only else None}', 'else None}'),
 ("page hides the reply box", J, 'if (d.state !== "AWAITING_HUMAN" && d.state !== "WRITE_FAILED") { return box; }', 'if ((d.state !== "AWAITING_HUMAN" && d.state !== "WRITE_FAILED") || d.text_only === true) { return box; }'),
 ("repo_ok no realpath", A, "mine = os.path.realpath(str(i.get(\"repo\")))", "mine = os.path.abspath(str(i.get(\"repo\")))"),
 ("repo_ok no subdirectory", A, "if mine == ROOT_REAL or mine.startswith(ROOT_REAL + os.sep):", "if mine == ROOT_REAL:"),
 ("reply rebases", A, '"reply", "--message-file", str(message)) + ["--", rp["job"]]', '"reply", "--rebase", "--message-file", str(message)) + ["--", rp["job"]]'),
]
killed, surv = 0, []
for i, (name, f, old, new) in enumerate(M):
    s = open(f).read()
    if s.count(old) != 1:
        print(i, name, "BAD count", s.count(old), flush=True); surv.append(name + " BAD"); continue
    open(f, "w").write(s.replace(old, new))
    r = subprocess.run([PY, "-m", "pytest", *TESTS, "-q", "-x", "-p", "no:cacheprovider"], capture_output=True, text=True)
    subprocess.run(["git", "checkout", "--", f])
    ok = r.returncode != 0
    print(i, name, "killed" if ok else "SURVIVED", flush=True)
    killed += ok
    if not ok: surv.append(name)
print("RESULT", killed, "killed of", len(M), "; survived:", surv)
print("done")
