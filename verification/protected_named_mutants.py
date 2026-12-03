"""Protected-named warning mutants: one-line changes; each must fail tests/test_protected_named.py. git checkout restores (commit first)."""
import subprocess
PY = ".venv-verify/bin/python"
TESTS = ["tests/test_protected_named.py"]
D, C, S = "acceptance/draft.py", "codetask/drafter.py", "router/stage_data.py"
M = [
 ("no own-test exclusion", D, " or name in own or not _inside(name):", " or not _inside(name):"),
 ("trailing dot kept", D, 'w.rstrip(".") for w in', 'w for w in'),
 ("no is_file", D, "ct.matches(name, globs) and (root / name).is_file() and not", "ct.matches(name, globs) and not"),
 ("no glob match", D, "ok = ct.matches(name, globs) and (root", "ok = (root"),
 ("no dedup", D, "name in out or name in own", "name in own"),
 ("no cap", D, "            if len(out) == NAMED_MAX:\n                break\n", ""),
 ("plan ignored", D, "for name in [*(draft.get(\"plan\") or {}).get(\"files\", []), *words]:", "for name in [*words]:"),
 ("issue first", D, "[*(draft.get(\"plan\") or {}).get(\"files\", []), *words]", "[*words, *(draft.get(\"plan\") or {}).get(\"files\", [])]"),
 ("changed tests not own", D, 'for key in ("new_tests", "changed_tests")', 'for key in ("new_tests",)'),
 ("oserror uncaught", D, "        except OSError:\n            ok = False\n", "        except ZeroDivisionError:\n            ok = False\n"),
 ("links followed", D, " and not any((root / part).is_symlink() for part in _parents(name))", ""),
 ("dotdot allowed", D, 'p not in ("", "..", ".")', 'p not in ("", ".")'),
 ("absolute allowed", D, "bool(name) and not name.startswith(\"/\") and", "bool(name) and"),
 ("long part allowed", D, " and len(p.encode(\"utf-8\", \"replace\")) <= 255", ""),
 ("dot start not allowed", D, 'r"[A-Za-z0-9_.][A-Za-z0-9_./@+', 'r"[A-Za-z0-9_][A-Za-z0-9_./@+'),
 ("dot-slash kept", D, 'name = name[2:] if isinstance(name, str) and name.startswith("./") else name', "pass"),
 ("key set late", D, '    report["protected_named"] = protected_named(draft, issue, base.get("protected"), base_dir)\n    problems = intake.check(base, base_dir)', '    problems = intake.check(base, base_dir)'),
 ("warn no cap", C, "for n in names[:dr.NAMED_MAX] if", "for n in names if"),
 ("warn empty name ok", C, "0 < len(n) <= 200", "len(n) <= 200"),
 ("warn no cell", C, "`{cell(n, 200)}`", "`{n}`"),
 ("review: no line", C, " + protected_warnings(report)\n        out += ([\"\", \"**Warnings:**\"", "\n        out += ([\"\", \"**Warnings:**\""),
 ("summary: no line", S, " + cd.protected_warnings(report)", ""),
 ("list not checked", C, "    if not isinstance(names, list):\n        return []", "    if names is None:\n        return []"),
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
