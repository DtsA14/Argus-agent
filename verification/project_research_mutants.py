import subprocess, sys, time, os
WT = "/home/ubuntu/wt-pr3-mut"
PY = "/home/ubuntu/pilot3a_live/.venv-verify/bin/python"
T = ["tests/test_project_research.py"]
P, J, A, C = "router/project_research.py", "router/job.py", "scripts/argus.py", "config.yaml"
M = [  # (name, file, old, new)
 ("preread key removed", P, "    _preread_key(cfg, deps, jobs_dir, path)\n    why = question_problem", "    why = question_problem"),
 ("preread forbidden dirs dropped", P, "forbidden = list(deps.key_forbidden) + [Path(jobs_dir), repo_path]", "forbidden = list(deps.key_forbidden)"),
 ("digest check removed on fresh", P, "        if plan.snapshot_sha256 != job.data[\"snapshot\"][\"snapshot_sha256\"]:", "        if False:"),
 ("fresh mismatch not abandoned", P, "            if fresh:\n                st.update(ended_at=deps.clock(), status=pr.BLOCKED, usd=0.0)\n                job.move(ABANDONED", "            if False:\n                st.update(ended_at=deps.clock(), status=pr.BLOCKED, usd=0.0)\n                job.move(ABANDONED"),
 ("mismatch not refused at resume", P, "        if plan.snapshot_sha256 != job.data[\"snapshot\"][\"snapshot_sha256\"]:\n            if fresh:", "        if plan.snapshot_sha256 != job.data[\"snapshot\"][\"snapshot_sha256\"] and fresh:\n            if fresh:"),
 ("replan always (S2)", P, "    if not finished and not source.is_dir():", "    if not finished:"),
 ("copy before the yes", P, "            with rj.live(deps, rj.stage_config(cfg, float(s[\"turn\"][\"cap_usd\"])), [s[\"role\"]], _screen(job, cfg, \"a new question\"), job=job):\n                _run(job, cfg, deps, fresh=True)", "            sp.make_source(Path(jobs_dir) / job_id / 'runs' / f'{job_id}-r1', path, sha, plan)\n            with rj.live(deps, rj.stage_config(cfg, float(s[\"turn\"][\"cap_usd\"])), [s[\"role\"]], _screen(job, cfg, \"a new question\"), job=job):\n                _run(job, cfg, deps, fresh=True)"),
 ("no abandon on refused NEW", P, "            if job.data[\"state\"] == NEW:\n                job.move(ABANDONED, deps, reason=\"not started: not confirmed or no key\")", "            if False:\n                job.move(ABANDONED, deps, reason=\"not started: not confirmed or no key\")"),
 ("moved commit accepted", P, "    if commit is not None and commit != sha:", "    if False:"),
 ("short sha accepted", P, "    if commit is not None and not sp.FULL_SHA.fullmatch(commit):", "    if commit is not None and not commit:"),
 ("unregistered repo as path", P, "    if not isinstance(name, str) or name not in repos:\n        raise rj.Refused(f\"project {name!r} is not one of", "    if False:\n        raise rj.Refused(f\"project {name!r} is not one of"),
 ("ref ignored", P, "    ref = str(r.get(\"ref\") or \"HEAD\")", "    ref = \"HEAD\""),
 ("option-like ref allowed", P, " or ref.startswith(\"-\")", ""),
 ("question not stripped", P, "len(text.strip()) < QUESTION_MIN", "len(text) < QUESTION_MIN"),
 ("question key pattern off", P, "    if any(p.search(raw) for p in sp.CONTENT_PATTERNS) or any(v.encode(\"utf-8\") in raw for v in redact.registered()):", "    if any(v.encode(\"utf-8\") in raw for v in redact.registered()):"),
 ("question registered off", P, " or any(v.encode(\"utf-8\") in raw for v in redact.registered()):", ":"),
 ("question not rechecked", P, "    why = question_problem(cfg, question)                   # again", "    why = None                   # again"),
 ("turn<=cap check off", P, "turn <= cap + 1e-12", "True"),
 ("ri preflight off", P, "    ri._preflight(cfg, cap, SECTION)\n", ""),
 ("yes without key allowed", P, "    if deps.assume_yes and not rj.key_files(deps.key_file):", "    if False:"),
 ("left check off", P, "        if left + 1e-12 < cap:\n            job.move(BLOCKED", "        if False:\n            job.move(BLOCKED"),
 ("READING move unguarded", P, "        if job.data[\"state\"] == NEW:                       # a crash", "        if True:                       # a crash"),
 ("blocked mapped to failed", P, "job.move(BLOCKED if r.get(\"status\") == pr.BLOCKED else FAILED", "job.move(FAILED"),
 ("copy kept after failure", P, "    if r.get(\"status\") != pr.REPORTED:\n        _drop_copy(job)\n", "    if r.get(\"status\") != pr.REPORTED:\n"),
 ("copy kept after report", P, "    _write_report(job, r)\n    _drop_copy(job)\n", "    _write_report(job, r)\n"),
 ("finished ignored", P, "    finished = (run_dir / \"result.json\").exists()", "    finished = False"),
 ("again false", P, "    again = (run_dir / \"checkpoints.sqlite\").exists()", "    again = False"),
 ("again true", P, "    again = (run_dir / \"checkpoints.sqlite\").exists()", "    again = True"),
 ("cannot copy at resume goes blocked", P, "    if not fresh:\n        raise rj.Refused(f\"job {job.id}: the project's copy cannot be made again", "    if False:\n        raise rj.Refused(f\"job {job.id}: the project's copy cannot be made again"),
 ("cannot copy fresh goes failed", P, "    job.move(BLOCKED, deps, stage=STAGE, reason=f\"the repository cannot be copied", "    job.move(FAILED, deps, stage=STAGE, reason=f\"the repository cannot be copied"),
 ("cannot copy usd kept", P, "status=pr.BLOCKED, usd=0.0)\n    job.move(BLOCKED, deps, stage=STAGE, reason=f\"the repository", "status=pr.BLOCKED)\n    job.move(BLOCKED, deps, stage=STAGE, reason=f\"the repository"),
 ("report not scrubbed", P, "    written = scrub_value(r[\"written\"])", "    written = r[\"written\"]"),
 ("sha not stored", P, "    job.data[\"report_sha256\"] = hashlib.sha256(md.encode(\"utf-8\")).hexdigest()\n", ""),
 ("report state check off", P, "    if d[\"state\"] != REPORT_READY:\n        raise rj.Refused(f\"job {job.id} is {d['state']}: only a finished", "    if False:\n        raise rj.Refused(f\"job {job.id} is {d['state']}: only a finished"),
 ("report sha check off", P, "    if hashlib.sha256(raw).hexdigest() != d.get(\"report_sha256\"):", "    if False:"),
 ("report kind check off", P, "    if d.get(\"kind\") != \"project_research\":\n        raise rj.Refused(f\"job {job.id} is not a project", "    if False:\n        raise rj.Refused(f\"job {job.id} is not a project"),
 ("status answer 3000", P, "' '.join(answer.split())[:300]", "' '.join(answer.split())[:3000]"),
 ("status label dropped", P, "the model's text: ", "text: "),
 ("provider upstream dropped", P, "    if isinstance(up, (list, tuple)) and up:", "    if False:"),
 ("screen privacy line dropped", P, "; nothing else leaves the machine\"", "\""),
 ("job.py move branch", J, "        elif self.data.get(\"kind\") == \"project_research\":   # SPEC_PROJECT_RESEARCH: a question about a project (router/project_research.py)\n            from router.project_research import LEGAL as legal\n", ""),
 ("job.py resume branch", J, "        if job.data.get(\"kind\") == \"project_research\":\n            from router import project_research\n            return job, project_research.resume(job, cfg, deps)\n", ""),
 ("job.py abandon drop", J, "            project_research._drop_copy(job)\n", "            pass\n"),
 ("job.py status branch", J, "    if d.get(\"kind\") == \"project_research\":\n        from router import project_research\n        head = [", "    if False:\n        from router import project_research\n        head = ["),
 ("legal READING->NEW", P, "(READING, BLOCKED)} |", "(READING, BLOCKED), (READING, NEW)} |"),
 ("legal no abandon of ready", P, "{(s, ABANDONED) for s in (NEW, READING, REPORT_READY, FAILED, BLOCKED)}", "{(s, ABANDONED) for s in (NEW, READING, FAILED, BLOCKED)}"),
 ("cli report without clean", A, "                    print(rj.clean(line))                       # text from project files", "                    print(line)                       # text from project files"),
 ("cli utf8 not caught", A, "            except UnicodeDecodeError:\n                raise rj.Refused(\"the question file is not UTF-8", "            except KeyError:\n                raise rj.Refused(\"the question file is not UTF-8"),
 ("config tool run_example", C, "  project_reader: [list_files, search_files, read_file]", "  project_reader: [list_files, search_files, read_file, run_example]"),
 ("config fallback", C, "preflight).\n    max_output_tokens: 16384", "preflight).\n    fallback_models: [\"openrouter:nvidia/nemotron-3.5-lightning:free\"]\n    max_output_tokens: 16384"),
 ("config turn cap 0.25", C, "  turn: {cap_usd: 0.30, attempt_tokens: 2000000, max_input_tokens: 90000, max_steps: 20, max_submits: 4}", "  turn: {cap_usd: 0.25, attempt_tokens: 2000000, max_input_tokens: 90000, max_steps: 20, max_submits: 4}"),
 ("config input limit back to 40000", C, "  turn: {cap_usd: 0.30, attempt_tokens: 2000000, max_input_tokens: 90000, max_steps: 20, max_submits: 4}", "  turn: {cap_usd: 0.30, attempt_tokens: 2000000, max_input_tokens: 40000, max_steps: 20, max_submits: 4}"),
 ("config tokens ceiling back to 1200000", C, "  turn: {cap_usd: 0.30, attempt_tokens: 2000000, max_input_tokens: 90000, max_steps: 20, max_submits: 4}", "  turn: {cap_usd: 0.30, attempt_tokens: 1200000, max_input_tokens: 90000, max_steps: 20, max_submits: 4}"),
 ("config reader is Haiku again with the wide limit", C, "  project_reader:\n    model: \"openrouter:deepseek/deepseek-v4.1-flash-1017\"", "  project_reader:\n    model: \"openrouter:anthropic/claude-haiku-5.5\""),
 ("config argus in issue writer", C, "    bulking-app: {path: \"~/bulking-app\", environment: bulking_node22}", "    argus-agent: {path: \"~/Argus-agent\", environment: pwa_node22}\n    bulking-app: {path: \"~/bulking-app\", environment: bulking_node22}"),
 ("config output room 8192", C, "preflight).\n    max_output_tokens: 16384", "preflight).\n    max_output_tokens: 8192"),
]
only = sys.argv[1:]
res = []
for i, (name, f, old, new) in enumerate(M):
    if only and str(i) not in only: continue
    path = os.path.join(WT, f)
    src = open(path).read()
    if src.count(old) != 1:
        print(f"{i} {name}: PATTERN COUNT {src.count(old)}", flush=True); res.append((name, "BADPATTERN")); continue
    open(path, "w").write(src.replace(old, new))
    t0 = time.time()
    try:
        r = subprocess.run(["bash", "-c", f"ulimit -v 6000000; cd {WT} && timeout 200 {PY} -m pytest {' '.join(T)} -q -x -p no:cacheprovider 2>&1 | tail -3"], capture_output=True, text=True, timeout=260)
        out = r.stdout
        verdict = "SURVIVED" if " passed" in out and " failed" not in out and "error" not in out.lower() and "KeyboardInterrupt" not in out else "killed"
    except subprocess.TimeoutExpired:
        verdict = "killed(timeout)"
    finally:
        open(path, "w").write(src)
    print(f"{i} {name}: {verdict} ({time.time()-t0:.0f}s)", flush=True)
    res.append((name, verdict))
print("RESULT", sum(1 for _, v in res if v.startswith("killed")), "killed of", len(res), "; survived:", [n for n, v in res if v == "SURVIVED"], "; bad:", [n for n, v in res if v == "BADPATTERN"])
