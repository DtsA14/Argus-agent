"""K2 step 1 PR 2b mutants: one-line changes to router/chat_actions.py and router/chat.py; each must fail tests/test_chat_prd_text_only.py (+ test_chat_prd_new). git checkout restores (commit first)."""
import subprocess
PY = ".venv-verify/bin/python"
TESTS = ["tests/test_chat_prd_text_only.py", "tests/test_chat_prd_new.py"]
CA, C = "router/chat_actions.py", "router/chat.py"
M = [
 ("both lists allowed", CA, "            if repo in repos:                      # load_config refuses this;", "            if False:                      # load_config refuses this;"),
 ("text-only not dispatched", CA, "        if repo in k2.text_only_repos(cfg):\n            if repo in repos:", "        if False:\n            if repo in repos:"),
 ("bind by card not params", CA, "if rp.get(\"commit\") else []", "if card.get(\"commit\") else []"),
 ("no rules-sha to cli", CA, "[\"--commit\", rp[\"commit\"], \"--rules-sha\", rp[\"rules_sha\"]]", "[\"--commit\", rp[\"commit\"]]"),
 ("rules_sha not in card", CA, "\"snapshot_sha256\": plan.snapshot_sha256, \"rules_sha\": plan.rules_sha,\n                \"message\": text,", "\"snapshot_sha256\": plan.snapshot_sha256,\n                \"message\": text,"),
 ("commit short in card", CA, "\"ref\": ref, \"branch\": branch, \"commit\": sha, \"counts\": counts,", "\"ref\": ref, \"branch\": branch, \"commit\": sha[:12], \"counts\": counts,"),
 ("commit not in card", CA, "\"ref\": ref, \"branch\": branch, \"commit\": sha, \"counts\": counts,", "\"ref\": ref, \"branch\": branch, \"counts\": counts,"),
 ("key need dropped", CA, "not complete\") from None\n        self._need_key(True)\n        try:\n            sha = ppr.resolve_commit(path, ref)", "not complete\") from None\n        try:\n            sha = ppr.resolve_commit(path, ref)"),
 ("held counts kept", CA, "held = sum(v for k, v in counts.items() if k != \"kept\")\n        card = {\"action\": \"prd_new\", \"title\": \"Ask the PRD writer (text only)\"", "held = sum(v for k, v in counts.items() if k == \"kept\")\n        card = {\"action\": \"prd_new\", \"title\": \"Ask the PRD writer (text only)\""),
 ("withheld unscrubbed", CA, "\"withheld\": [scrub(n)[:200] for n in (*plan.withheld_name, *plan.withheld_content)[:20]], \"snapshot_sha256\": plan.snapshot_sha256, \"rules_sha\"", "\"withheld\": [], \"snapshot_sha256\": plan.snapshot_sha256, \"rules_sha\""),
 ("preflight dropped", CA, "            cap = float(pj._settings(cfg)[\"max_usd\"])\n            pj._preflight(cfg, cap)\n            path, ref = pj._text_only_repo(cfg, repo)", "            cap = float(pj._settings(cfg)[\"max_usd\"])\n            path, ref = pj._text_only_repo(cfg, repo)"),
 ("provider generic", CA, "go to {ppr._provider(cfg, model)}; do not put secrets in the message. \"", "go to the model provider; do not put secrets in the message. \""),
 ("message cut", CA, "\"message\": text, \"model\": model, \"turn_cap_usd\": turn_cap, \"job_cap_usd\": cap,", "\"message\": text[:50], \"model\": model, \"turn_cap_usd\": turn_cap, \"job_cap_usd\": cap,"),
 ("text-only note dropped", CA, "Text only: this PRD is about Argus itself, so no queue, no code job and no install can come from it; Claude builds it through Atha\"}", "\"}"),
 ("message problem skipped", CA, "            why = pj.message_problem(cfg, text, first=True)\n            if why is None and scrub(text) != text:\n                why = \"the message holds a key-like string or invisible characters\"\n            if why:\n                raise Refusal(400, \"form\", why)\n            cap = float(pj._settings(cfg)[\"max_usd\"])\n            pj._preflight(cfg, cap)\n            path, ref", "            cap = float(pj._settings(cfg)[\"max_usd\"])\n            pj._preflight(cfg, cap)\n            path, ref"),
 ("audit line dropped", C, "            rec.update(repo=card[\"repo\"], commit=card[\"commit\"][:12])\n        if action == \"job_approve\":", "            pass\n        if action == \"job_approve\":"),
 ("audit commit full", C, "        if action == \"prd_new\" and card.get(\"counts\"):                    # SPEC_K2_STEP1 PR 2b: a PRD about a text-only repository: the audit says which repository and commit went to the provider\n            rec.update(repo=card[\"repo\"], commit=card[\"commit\"][:12])", "        if action == \"prd_new\" and card.get(\"counts\"):                    # SPEC_K2_STEP1 PR 2b: a PRD about a text-only repository: the audit says which repository and commit went to the provider\n            rec.update(repo=card[\"repo\"], commit=card[\"commit\"])"),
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
