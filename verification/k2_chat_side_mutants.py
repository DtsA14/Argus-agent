"""K2 step 1 PR 3 mutants: one-line changes; each must fail tests/test_k2_chat_side.py (JS mutants too: they also break the app.js pin, so only this file is run). git checkout restores (commit first)."""
import subprocess
PY = ".venv-verify/bin/python"
TESTS = ["tests/test_k2_chat_side.py"]
K, P, A, S, CA, CD, AC, MR, JS = ("router/k2.py", "router/chat_plan.py", "router/chat_accept.py", "router/chat_steps.py", "router/chat_actions.py", "router/cards.py",
                                  "router/approve_cards.py", "router/manager_route.py", "router/chat_static/app.js")
M = [
 ("no top-level flag", K, 'or data.get("text_only"):', ':'),
 ("flag must be True", K, 'inputs.get("text_only")) or', 'inputs.get("text_only") is True) or'),
 ("no inputs flag", K, 'if (isinstance(inputs, dict) and inputs.get("text_only")) or', 'if False or'),
 ("repo name ignored", K, "return cfg is not None and isinstance(inputs, dict) and inputs.get(\"repo_name\") in text_only_repos(cfg)", "return False"),
 ("facts: no refusal", P, "            self.refuse_text_only(data)\n", "            pass\n"),
 ("approve: no own refusal", P, "        self.refuse_text_only(f[\"data\"])", "        pass"),
 ("helper never refuses", P, "        if k2.job_text_only(data, self.a.cfg):", "        if False:"),
 ("helper without config", P, "k2.job_text_only(data, self.a.cfg)", "k2.job_text_only(data)"),
 ("accept: no own refusal", A, "        if k2.job_text_only(f[\"data\"], a.cfg):", "        if False:"),
 ("accept: wrong gate", A, 'raise self._no(409, "text_only", k2.REFUSAL)', 'raise self._no(409, "state", k2.REFUSAL)'),
 ("accept: without config", A, 'k2.job_text_only(f["data"], a.cfg)', 'k2.job_text_only(f["data"])'),
 ("scan: text-only not skipped", CA, "\n                 and not r.get(\"text_only\")]", "]"),
 ("listing: flag false", CD, '"at": self.s(data.get("created_at")), "text_only": k2.job_text_only(data),', '"at": self.s(data.get("created_at")), "text_only": False,'),
 ("prd card: flag false", CD, '"text_only": k2.job_text_only(data), "money"', '"text_only": False, "money"'),
 ("plan card: flag false", AC, '"text_only": k2.job_text_only(data),', '"text_only": False,'),
 ("step: act stays plan", S, "and not text_only else None}", "else None}"),
 ("step: usual sentence", S, "TEXT_ONLY_SENTENCE if text_only and state == ri.AWAITING_HUMAN else PRD_SENTENCE.get(state, UNKNOWN)", "PRD_SENTENCE.get(state, UNKNOWN)"),
 ("step: reply stays", S, 'step["writer"]["can_reply"] = False', 'pass'),
 ("next_steps: usual state", CA, "                    state = mr.TEXT_ONLY_STATE\n", "                    pass\n"),
 ("hint: text-only is queue", MR, 'if kind == "prd" and state == TEXT_ONLY_STATE:', 'if False:'),
 ("prd repos: no text-only", CA, "        names = set(self._repo_names())\n        try:\n            names |= set(k2.text_only_repos(self.cfg))", "        names = set(self._repo_names())\n        try:\n            names |= set()"),
 ("issues repos: prd repos", CA, '"repos": self._repo_names(), "prd_repos"', '"repos": self._prd_repo_names(), "prd_repos"'),
 ("empty listing: no prd_repos", CA, '{"issues": [], "repos": [], "prd_repos": []}', '{"issues": [], "repos": []}'),
 ("prd_ok: no text-only", CA, " or i.get(\"repo_name\") in k2.text_only_repos(self.cfg))", ")"),
 ("one tap: counts allowed", JS, "&& !card.counts && card.text_only", "&& card.text_only"),
 ("one tap: marker allowed", JS, "card.text_only !== true && !(card.flags", "!(card.flags"),
 ("form: prd mode reads repos", JS, '((mode === "prd" && d.prd_repos) || d.repos || [])', '(d.repos || [])'),
 ("reply box stays", JS, '|| d.text_only === true) { return box; }', ') { return box; }'),
 ("summary says plan", JS, 'st === "AWAITING_HUMAN" && f.text_only === true', 'false'),
 ("note: usual", JS, 'card.action === "prd_new" && card.counts ?', 'false ?'),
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
