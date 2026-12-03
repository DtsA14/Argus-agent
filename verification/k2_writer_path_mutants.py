"""K2 step 1 PR 2a mutants: one-line changes to router/prd_job.py and scripts/argus.py; each must fail tests/test_k2_writer_path.py (+ test_prd_writer). git checkout restores (commit first)."""
import subprocess
PY = ".venv-verify/bin/python"
TESTS = ["tests/test_k2_writer_path.py", "tests/test_prd_writer.py"]
J, A, PR = "router/prd_job.py", "scripts/argus.py", "router/project_research.py"
M = [
 ("check_mode off", J, "    i = job.data[\"inputs\"]\n    name = i[\"repo_name\"]\n    listed = name in k2.text_only_repos(cfg)\n", "    return\n    i = job.data[\"inputs\"]\n    name = i[\"repo_name\"]\n    listed = name in k2.text_only_repos(cfg)\n"),
 ("check_mode path/ref off", J, "        if i[\"repo\"] != path or i[\"ref\"] != ref:", "        if False:"),
 ("runner = deps runner", J, "example_runner=_no_code_runs if text_only else deps.example_runner)", "example_runner=deps.example_runner)"),
 ("runner None", J, "example_runner=_no_code_runs if text_only else deps.example_runner)", "example_runner=None if text_only else deps.example_runner)"),
 ("sentinel stays in cfg", J, "        ((scfg.get(\"sandbox\") or {}).get(\"environments\") or {}).pop(k2.SENTINEL_ENV, None)\n", ""),
 ("plain copy always", J, "source = _text_only_source(job, sid, run_id) if text_only else ri._snapshot(job.runs / run_id, i[\"repo\"], i[\"commit\"])", "source = ri._snapshot(job.runs / run_id, i[\"repo\"], i[\"commit\"])"),
 ("plan compare off", J, "if snap.get(\"commit\") == i[\"commit\"] and plan.snapshot_sha256 != snap.get(\"snapshot_sha256\"):", "if False:"),
 ("rebase snapshot not stored", J, "    if snap.get(\"commit\") != i[\"commit\"]:\n        job.data[\"snapshot\"] = plan.public()\n        job.save()\n", ""),
 ("key after plan (new)", J, "        _preread_key(cfg, deps, jobs_dir, path)         # the key's value is registered before the copy is planned: a file that holds it is withheld\n        try:\n            plan = sp.plan_snapshot(path, commit)\n        except (intake.IntakeError, OSError) as e:\n            raise rj.Refused(f\"repository {repo}: {e}; nothing was started\") from e\n",
  "        try:\n            plan = sp.plan_snapshot(path, commit)\n        except (intake.IntakeError, OSError) as e:\n            raise rj.Refused(f\"repository {repo}: {e}; nothing was started\") from e\n        _preread_key(cfg, deps, jobs_dir, path)\n"),
 ("commit check off", J, "        if commit is not None and commit != sha:", "        if False:"),
 ("rules check off", J, "        if rules_sha is not None and rules_sha != sp.RULES_SHA:", "        if False:"),
 ("ordinary repo takes --commit", J, "        if commit is not None or rules_sha is not None:\n            raise rj.Refused(\"--commit and --rules-sha belong to a text-only repository; nothing was started\")\n", ""),
 ("valid: environment allowed", J, "(not text_only or (\"environment\" not in i and _snapshot_ok(d.get(\"snapshot\"), i[\"commit\"])))", "(not text_only or _snapshot_ok(d.get(\"snapshot\"), i[\"commit\"]))"),
 ("valid: snapshot commit unchecked", J, "isinstance(snap, dict) and snap.get(\"commit\") == commit and", "isinstance(snap, dict) and"),
 ("valid: counts unchecked", J, "            and isinstance(snap.get(\"counts\"), dict) and all(type(snap[\"counts\"].get(k)) is int for k in (\"kept\", \"withheld_name\", \"withheld_content\", \"binary\", \"large\")))", "            )"),
 ("max_usd not 0", J, "    if text_only:\n        return 0\n", "    if text_only:\n        return 1\n"),
 ("check without text_only (finish)", J, "found, parsed = rp.check(files, cfg=cfg, queues_dir=queues_dir, jobs_dir=jobs_dir, text_only=text_only)\n        blocks = [t for level, t in found if level == rp.BLOCK]\n        if not blocks:", "found, parsed = rp.check(files, cfg=cfg, queues_dir=queues_dir, jobs_dir=jobs_dir)\n        blocks = [t for level, t in found if level == rp.BLOCK]\n        if not blocks:"),
 ("reply: repo_state for all", J, "        if not text_only:\n            _repo_state(cfg, i[\"repo_name\"], commit, queues_dir, Path(jobs_dir))\n", "        _repo_state(cfg, i[\"repo_name\"], commit, queues_dir, Path(jobs_dir))\n"),
 ("new: repo_state for all", J, "        commit = sha\n", "        commit = sha\n        _repo_state(cfg, repo, commit, queues_dir, jobs_dir)\n"),
 ("resume: no mode check", J, "    _valid(job)\n    _check_mode(job, cfg)\n    s = _settings(cfg)\n    queues", "    _valid(job)\n    s = _settings(cfg)\n    queues"),
 ("reply: no mode check", J, "        _valid(job)\n        _check_mode(job, cfg)\n        if job.data[\"state\"] not in REPLYABLE:", "        _valid(job)\n        if job.data[\"state\"] not in REPLYABLE:"),
 ("rebase resolves HEAD", J, "commit = (ppr.resolve_commit(i[\"repo\"], i[\"ref\"]) if text_only", "commit = (ppr.resolve_commit(i[\"repo\"], \"HEAD\") if text_only"),
 ("rebase plan not in live", J, "                if text_only:                       # the key is registered by now (live): the new commit and its plan are stored together, before the job moves\n                    try:\n                        job.data[\"snapshot\"] = sp.plan_snapshot(i[\"repo\"], commit).public()\n                    except (intake.IntakeError, OSError) as e:\n                        raise rj.Refused(f\"repository {i['repo_name']}: {e}; nothing was started\") from e\n", ""),
 ("pin environment for text-only", J, "                if not text_only:\n                    ri._pin_environment(job, cfg)\n            except rj.Refused as e:", "                ri._pin_environment(job, cfg)\n            except rj.Refused as e:"),
 ("bad ref allowed", J, "    if not ppr.REF.fullmatch(ref) or ref.startswith(\"-\"):", "    if False:"),
 ("flag not True-only", J, "    return (job.data.get(\"inputs\") or {}).get(\"text_only\") is True", "    return bool((job.data.get(\"inputs\") or {}).get(\"text_only\"))"),
 ("blocked on refuse off", J, "    except (intake.IntakeError, OSError, rj.Refused) as e:\n        st.update(ended_at=deps.clock(), status=iw.BLOCKED, usd=0.0)", "    except (intake.IntakeError, OSError) as e:\n        st.update(ended_at=deps.clock(), status=iw.BLOCKED, usd=0.0)"),
 ("cli drops commit", A, "queues_dir=o.queues_dir, job_id=o.job_id, refs=o.ref, via=o.via,\n                                 commit=o.commit, rules_sha=o.rules_sha)", "queues_dir=o.queues_dir, job_id=o.job_id, refs=o.ref, via=o.via)"),
 ("preread role default", PR, "[role or _settings(cfg)[\"role\"]]", "[_settings(cfg)[\"role\"]]"),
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
