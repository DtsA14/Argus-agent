"""F67 PR 4b mutants: one-line changes to the project question page and list route; each must make a test fail. Run in the repo, restores with git checkout."""
import re, subprocess, sys
PY = ".venv-verify/bin/python"
TESTS = ["tests/test_chat_project_page.py", "tests/test_chat_project_research.py"]
JS, CA, CH = "router/chat_static/app.js", "router/chat_actions.py", "router/chat.py"
M = [
 ("route renamed", CH, 'path == "/api/pread":', 'path == "/api/preads":'),
 ("list oldest first", CA, "for n in names:\n            if scanned >= RESEARCH_SCAN_MAX or len(out) >= RESEARCH_LIST_MAX:\n                break\n            scanned += 1\n            got = self._read_pread(n, False)", "for n in names[::-1]:\n            if scanned >= RESEARCH_SCAN_MAX or len(out) >= RESEARCH_LIST_MAX:\n                break\n            scanned += 1\n            got = self._read_pread(n, False)"),
 ("list max +1", CA, "len(out) >= RESEARCH_LIST_MAX:\n                break\n            scanned += 1\n            got = self._read_pread(n, False)", "len(out) > RESEARCH_LIST_MAX:\n                break\n            scanned += 1\n            got = self._read_pread(n, False)"),
 ("repos from issue_writer", CA, '(self.cfg.get("project_research") or {}).get("repos") or {}))\n        except (Refusal, AttributeError, TypeError):\n            repos = []\n        return {"pread"', '(self.cfg.get("issue_writer") or {}).get("repos") or {}))\n        except (Refusal, AttributeError, TypeError):\n            repos = []\n        return {"pread"'),
 ("title not scrubbed", CA, "scrub(q.strip().splitlines()[0])[:80] if isinstance(q, str) and q.strip() else n\n            out.append({\"id\": n, \"state\": d.get(\"state\"), \"title\": first, \"repo\"", "q.strip().splitlines()[0][:80] if isinstance(q, str) and q.strip() else n\n            out.append({\"id\": n, \"state\": d.get(\"state\"), \"title\": first, \"repo\""),
 ("list reads report", CA, "got = self._read_pread(n, False)", "got = self._read_pread(n, True)"),
 ("busy dropped", CA, '"repo": self._text_field(d["inputs"].get("repo_name"), 80), "busy": self.spawner.busy(n)}', '"repo": self._text_field(d["inputs"].get("repo_name"), 80)}'),
 ("stale draw drawn", JS, 'if (mode !== "project" || my !== preadSeq) { return; }\n      preadLive', 'if (mode !== "project") { return; }\n      preadLive'),
 ("setMode no bump", JS, "    openPread = null;\n    preadSeq++;\n", "    openPread = null;\n"),
 ("quote shows note", JS, 'el("pre", "report", f.quote)', 'el("pre", "report", f.note)'),
 ("banner after answer", JS, "c.appendChild(el(\"p\", \"note\", d.banner));\n        if (rp.withheld)", "if (rp.withheld)"),
 ("READING not live", JS, ' || d.state === "READING")', ')'),
 ("dock hidden in project", JS, 'mode === "research" || mode === "project" || mode === "manager";\n    document.getElementById("dock")', 'mode === "research" || mode === "manager";\n    document.getElementById("dock")'),
 ("issue list refills select", JS, '      if (mode === "project") { return; }               // the project list fills the select in this mode\n', ''),
 ("keep not checked", JS, "if (keep && preadRepos.indexOf(keep) !== -1)", "if (keep)"),
 ("submit sends no repo", JS, 'prepare({ action: "project_research_new", repo: repoSel.value, message: message.value })', 'prepare({ action: "project_research_new", message: message.value })'),
 ("maxlength not set", JS, "    if (q) { message.maxLength = 2000; }", ""),
]
import hashlib
def pin():
    t = open(CH).read()
    for n in ("app.js", "index.html"):
        h = hashlib.sha256(open("router/chat_static/" + n, "rb").read()).hexdigest()
        t = re.sub(r'("%s": ")[0-9a-f]{64}' % re.escape(n), r"\g<1>" + h, t)
    open(CH, "w").write(t)
killed, surv = 0, []
for i, (name, f, old, new) in enumerate(M):
    s = open(f).read()
    if s.count(old) != 1:
        print(i, name, "BAD (count %d)" % s.count(old)); surv.append(name + " BAD"); continue
    open(f, "w").write(s.replace(old, new))
    if f == JS: pin()
    r = subprocess.run([PY, "-m", "pytest", *TESTS, "-q", "-x"], capture_output=True, text=True)
    ok = r.returncode != 0
    subprocess.run(["git", "checkout", "--", f, CH])
    print(i, name, "killed" if ok else "SURVIVED", flush=True)
    killed += ok
    if not ok: surv.append(name)
print("RESULT", killed, "killed of", len(M), "; survived:", surv)
print("done")
