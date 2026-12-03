"""K2 step 1 PR 1 mutants: one-line changes to router/k2.py, router/prd.py, runner.py, chat; each must fail tests/test_k2_step1.py (+ test_prd_stage). git checkout restores."""
import subprocess
PY = ".venv-verify/bin/python"
TESTS = ["tests/test_k2_step1.py", "tests/test_prd_stage.py"]
K, P, R, CA, AR = "router/k2.py", "router/prd.py", "runner.py", "router/chat_actions.py", "scripts/argus.py"
M = [
 ("approve drops own refusal", P, "    why = text_only_problem(dir_, files, cfg)           # first: whatever the folder says about itself, and whatever job it came from\n    if why:\n        raise rj.Refused(why + \"; nothing was approved\")\n", ""),
 ("repo name check off", P, "if isinstance(repo, str) and repo in k2.text_only_repos(cfg):", "if False:"),
 ("sha before refusal", P, "    why = text_only_problem(dir_, files, cfg)           # first: whatever the folder says about itself, and whatever job it came from\n    if why:\n        raise rj.Refused(why + \"; nothing was approved\")\n    full = folder_sha(files)\n    sha = sha.strip().lower() if isinstance(sha, str) else sha\n", "    full = folder_sha(files)\n    sha = sha.strip().lower() if isinstance(sha, str) else sha\n    if not full.startswith(sha or 'x'):\n        raise rj.Refused('sha')\n    why = text_only_problem(dir_, files, cfg)\n    if why:\n        raise rj.Refused(why)\n"),
 ("approve passes text_only", P, "    f, parsed = check(files, cfg=cfg, queues_dir=queues_dir, jobs_dir=jobs_dir)\n    blocks", "    f, parsed = check(files, cfg=cfg, queues_dir=queues_dir, jobs_dir=jobs_dir, text_only=True)\n    blocks"),
 ("flag skips validate for all", P, "    elif is_text_only:\n        pass", "    elif text_only:\n        pass"),
 ("job parent unresolved", P, "Path(dir_).resolve().parent / \"job.json\"", "Path(dir_).parent / \"job.json\""),
 ("job key top only", P, "(isinstance(job.get(\"inputs\"), dict) and job[\"inputs\"].get(\"text_only\")) or job.get(\"text_only\")", "job.get(\"text_only\")"),
 ("job is True only", P, "job[\"inputs\"].get(\"text_only\")) or job.get(\"text_only\")", "job[\"inputs\"].get(\"text_only\") is True) or job.get(\"text_only\")"),
 ("parent of argus allowed", K, "or p in a.parents for a in roots", "for a in roots"),
 ("expanduser dropped", K, "os.path.realpath(os.path.expanduser(str(p)))", "os.path.realpath(str(p))"),
 ("git env kept", K, "env = {k: v for k, v in os.environ.items() if k not in GIT_ENV_DROP}", "env = dict(os.environ)"),
 ("cache ignores stamp", K, "key = (str(p), _stamp(p))", "key = (str(p), 0)"),
 ("common dir not joined", K, "got = _real(d if d.is_absolute() else Path(p) / d)", "got = _real(d)"),
 ("text-only paths not roots", K, "    roots |= {_real(v[\"path\"]) for v in text_only_repos(cfg).values()}\n", ""),
 ("load skips k2", R, "        bad = k2.problems(cfg)\n", "        bad = []\n"),
 ("sentinel check off", K, "    if isinstance(envs, dict) and SENTINEL_ENV in envs:", "    if False:"),
 ("both-lists check off", K, "    for name in sorted(set(iw) & set(to)):", "    for name in []:"),
 ("path type check dropped", K, "isinstance(v.get(\"path\"), str)", "True"),
 ("chat cfg 500", CA, "        except (OSError, ValueError, ConfigError):\n            raise Refusal(503, \"config\", \"the config cannot be read\") from None", "        except (OSError, ValueError):\n            raise Refusal(503, \"config\", \"the config cannot be read\") from None"),
 ("chat serve crash", AR, "except (OSError, ValueError, ConfigError) as e:             # the config cannot be read (or", "except (OSError, ValueError) as e:             # the config cannot be read (or"),
 ("unreadable common dir cached", K, "        return None                                     # not cached: git may come back", "        _CACHE[key] = None\n        return None"),
]
killed, surv = 0, []
for i, (name, f, old, new) in enumerate(M):
    s = open(f).read()
    if s.count(old) != 1:
        print(i, name, "BAD count", s.count(old), flush=True); surv.append(name + " BAD"); continue
    open(f, "w").write(s.replace(old, new))
    r = subprocess.run([PY, "-m", "pytest", *TESTS, "-q", "-x"], capture_output=True, text=True)
    subprocess.run(["git", "checkout", "--", f])
    ok = r.returncode != 0
    print(i, name, "killed" if ok else "SURVIVED", flush=True)
    killed += ok
    if not ok: surv.append(name)
print("RESULT", killed, "killed of", len(M), "; survived:", surv)
print("done")
