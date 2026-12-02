import subprocess, sys, time, os
WT = "/home/ubuntu/wt-pr4a-mut"
PY = "/home/ubuntu/pilot3a_live/.venv-verify/bin/python"
T = ["tests/test_chat_project_research.py"]
CA, CH, PP = "router/chat_actions.py", "router/chat.py", "router/project_research.py"
M = [  # (name, file, old, new)
 ("scan branch removed", CA, "            if data.get(\"kind\") == \"project_research\":        # SPEC_PROJECT_RESEARCH_PR3 Rev 1: a question started via the UI is exposure for its whole cap\n                try:", "            if False:\n                try:"),
 ("scan: job cap only", CA, "total += max(finite_usd(data[\"max_usd\"]), prcap)", "total += finite_usd(data[\"max_usd\"])"),
 ("scan: configured cap only", CA, "total += max(finite_usd(data[\"max_usd\"]), prcap)", "total += prcap"),
 ("scan: seen dropped", CA, "                            total += max(finite_usd(data[\"max_usd\"]), prcap)\n                            seen.add((\"new\", n))", "                            total += max(finite_usd(data[\"max_usd\"]), prcap)"),
 ("scan: window dropped", CA, "                                and parse_time(entry[\"at\"]) >= now - DAY:\n                            total += max(finite_usd(data[\"max_usd\"]), prcap)", "                                and True:\n                            total += max(finite_usd(data[\"max_usd\"]), prcap)"),
 ("scan: via dropped", CA, "entry.get(\"via\") == \"ui\" \\\n                                and parse_time(entry[\"at\"]) >= now - DAY:\n                            total += max(finite_usd(data[\"max_usd\"]), prcap)", "True \\\n                                and parse_time(entry[\"at\"]) >= now - DAY:\n                            total += max(finite_usd(data[\"max_usd\"]), prcap)"),
 ("project_cap default 0", CA, "(self.cfg.get(\"project_research\") or {}).get(\"max_usd\", 0.30)", "(self.cfg.get(\"project_research\") or {}).get(\"max_usd\", 0)"),
 ("project_cap no refusal", CA, "raise Refusal(503, \"cap\", \"the daily exposure cannot be computed (the project research cap is not a number)\") from None", "return 0.0"),
 ("audit net tuple without it", CA, ", (\"project_research_new\", prcap)):", "):"),
 ("audit net without lexists", CA, "if (\"new\", job_id) not in seen and (os.path.lexists(self.jobs_dir / job_id) or self.spawner.busy(job_id)):", "if (\"new\", job_id) not in seen and self.spawner.busy(job_id):"),
 ("exposure_of without it", CA, "\"manager_new\", \"project_research_new\"):\n            return float(card[\"job_cap_usd\"])", "\"manager_new\"):\n            return float(card[\"job_cap_usd\"])"),
 ("no pending", CA, "            self.spawner.spawn(new_id, argv, message, action=\"pread\", text=rp[\"message\"])\n            self.pending.append((self.clock(), (\"new\", new_id), self.exposure_of(card)))", "            self.spawner.spawn(new_id, argv, message, action=\"pread\", text=rp[\"message\"])"),
 ("no commit in argv", CA, "\"--commit\", rp[\"commit\"], \"--rules-sha\"", "\"--rules-sha\""),
 ("no rules-sha in argv", CA, "\"--rules-sha\", rp[\"rules_sha\"], ", ""),
 ("writer key swapped", CA, "project_research_cli(self.jobs_dir, self.key_file(True), \"new\"", "project_research_cli(self.jobs_dir, self.key_file(False), \"new\""),
 ("no via ui in argv", CA, "pread\", *args,\n            \"--via\", \"ui\", \"--key-file\"", "pread\", *args,\n            \"--key-file\""),
 ("question in argv", CA, "\"--question-file\", str(message),\n                                                         \"--commit\"", "\"--question\", rp[\"message\"],\n                                                         \"--commit\""),
 ("extra form keys allowed", CA, "        if set(params) - {\"repo\", \"message\"}:\n            raise Refusal(400, \"form\", \"a question about a project", "        if False:\n            raise Refusal(400, \"form\", \"a question about a project"),
 ("any repo allowed", CA, "        if repo not in pcfg[\"repos\"]:\n            raise Refusal(400, \"form\", \"that project is not one the reader may read\")", "        if False:\n            raise Refusal(400, \"form\", \"that project is not one the reader may read\")"),
 ("question rules off", CA, "            why = ppr.question_problem(cfg, q)\n        except (KeyError, TypeError, ValueError):", "            why = None\n        except (KeyError, TypeError, ValueError):"),
 ("scrub check off", CA, "        if why is None and scrub(q) != q:\n            why = \"the question holds a key-like string or invisible characters\"\n        if why:\n            raise Refusal(400, \"form\", why)\n        try:\n            cap = ppr._preflight(cfg)", "        if why:\n            raise Refusal(400, \"form\", why)\n        try:\n            cap = ppr._preflight(cfg)"),
 ("key profile check off", CA, "        if [k[0] for k in keys] != [\"openrouter\"]:\n            raise Refusal(409, \"key\", \"this model needs a key the chat is not given", "        if False:\n            raise Refusal(409, \"key\", \"this model needs a key the chat is not given"),
 ("need_key off", CA, "            raise Refusal(409, \"key\", \"this model needs a key the chat is not given: start it from the terminal\")\n        self._need_key(True)", "            raise Refusal(409, \"key\", \"this model needs a key the chat is not given: start it from the terminal\")\n        pass"),
 ("preflight off", CA, "            cap = ppr._preflight(cfg)\n            role = pcfg[\"role\"]", "            cap = float(pcfg[\"max_usd\"])\n            role = pcfg[\"role\"]"),
 ("card without commit", CA, "\"commit\": sha, \"sha12\": sha[:12],\n                \"counts\": counts,", "\"commit\": \"\", \"sha12\": \"\",\n                \"counts\": counts,"),
 ("card without snapshot digest", CA, "\"snapshot_sha256\": plan.snapshot_sha256, \"rules_sha\": plan.rules_sha,\n                \"data_sent\"", "\"rules_sha\": plan.rules_sha,\n                \"data_sent\""),
 ("card without counts", CA, "\"counts\": counts, \"withheld\":", "\"withheld\":"),
 ("card cap = turn cap", CA, "\"job_cap_usd\": cap, \"turn_cap_usd\": turn_cap,", "\"job_cap_usd\": turn_cap, \"turn_cap_usd\": turn_cap,"),
 ("withheld names not scrubbed or content dropped", CA, "[scrub(n)[:200] for n in (*plan.withheld_name, *plan.withheld_content)[:20]]", "list(plan.withheld_name[:20])"),
 ("reader: whole report scrubbed", CA, "\"quote\": self._text_field(f.get(\"quote\"), 600)", "\"quote\": f.get(\"quote\")"),
 ("reader: findings unbounded", CA, "(raw.get(\"findings\") if isinstance(raw.get(\"findings\"), list) else [])[:PREAD_FINDINGS_MAX]", "(raw.get(\"findings\") if isinstance(raw.get(\"findings\"), list) else [])"),
 ("reader: bool as int", CA, "return v if isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 10**9 else None", "return v if isinstance(v, int) and 0 <= v < 10**9 else None"),
 ("reader: report in any state", CA, "and data.get(\"state\") == ppr.REPORT_READY:\n                    try:\n                        report = json.loads", "and True:\n                    try:\n                        report = json.loads"),
 ("reader: no limit", CA, "single=True, limit=REPORT_MAX))\n                    except FileNotFoundError:\n                        report = None\n                    except (OSError, ValueError):", "single=True))\n                    except FileNotFoundError:\n                        report = None\n                    except (OSError, ValueError):"),
 ("reader: kind check off", CA, "if not isinstance(data, dict) or data.get(\"kind\") != \"project_research\" or not isinstance(data.get(\"inputs\"), dict):", "if not isinstance(data, dict) or not isinstance(data.get(\"inputs\"), dict):"),
 ("reader: prd_ok always", CA, "pr_ok = d.get(\"state\") == ppr.REPORT_READY and i.get(\"repo_name\") in", "pr_ok = True or i.get(\"repo_name\") in"),
 ("reader: busy branch off", CA, "            if self.spawner.busy(job_id):\n                return {\"id\": job_id, \"state\": \"starting\", \"busy\": True}\n            out = self.spawner.outcome(job_id)\n            if out is None or out.get(\"action\") != \"pread\":", "            out = self.spawner.outcome(job_id)\n            if out is None or out.get(\"action\") != \"pread\":"),
 ("reader: other action's outcome", CA, "            if out is None or out.get(\"action\") != \"pread\":", "            if out is None:"),
 ("reader: commit cut at 40", CA, "\"commit\": self._text_field(i.get(\"commit\"), 64)", "\"commit\": self._text_field(i.get(\"commit\"), 40)"),
 ("reader: non-dict report crashes", CA, "        elif raw is not None and not isinstance(raw, dict):\n            report = {\"withheld\": \"bukan berkas laporan yang dikenal: baca di terminal\"}\n", ""),
 ("audit: no usd", CH, "rec.update(repo=card[\"repo\"], commit=card[\"commit\"][:12], usd=a.exposure_of(card))", "rec.update(repo=card[\"repo\"], commit=card[\"commit\"][:12])"),
 ("audit: full commit", CH, "commit=card[\"commit\"][:12]", "commit=card[\"commit\"]"),
 ("route off", CH, "        m = re.fullmatch(r\"/api/pread/([^/?#%]+)\", path)\n        if a is not None and m:", "        m = re.fullmatch(r\"/api/pread/([^/?#%]+)\", path)\n        if False:"),
 ("ppr: via dropped from the log", PP, "job.note(deps, \"created\", by=os.environ.get(\"USER\"), **({\"via\": via} if via else {}))", "job.note(deps, \"created\", by=os.environ.get(\"USER\"))"),
 ("ppr: id skew check off", PP, "        why = rr.ui_job_id_problem(job_id, deps.clock())\n        if why:", "        why = None\n        if why:"),
 ("ppr: via check off", PP, "    if via is not None and via not in rj.VIA:", "    if False:"),
 ("ppr: job_id shape off", PP, "    if not rj.JOB_ID.fullmatch(job_id):", "    if False:"),
 ("ppr: job_id ignored", PP, "    job_id = job_id or rj.new_job_id()", "    job_id = rj.new_job_id()"),
 ("ppr: rules check off", PP, "    if rules_sha is not None and rules_sha != sp.RULES_SHA:", "    if False:"),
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
