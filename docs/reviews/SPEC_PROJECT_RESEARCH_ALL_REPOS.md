# SPEC_PROJECT_RESEARCH_ALL_REPOS (2026-12-06): the project question may read every repository the PRD form offers

Atha (2026-12-06): "Defaultnya samain kayak jalur PRD aja bro untuk project question, tampilkan untuk semua repo". Before: `project_research.repos` was a separate short list (bulking-app, ledger-cli, argus-agent), so pos-kafe could not be asked about and the foreman said it had no route for "check the repo".

## Change
- `router/project_research.repos(cfg)`: every repository of `issue_writer.repos` (the list the issue and PRD forms use): its path only; the ref is HEAD, the commit the PRD writer reads too. The projects of `project_research.repos` keep their own path and ref and win on a name in both (argus-agent: ref main; bulking-app and ledger-cli: ref HEAD as listed).
- `repo_of` (the one function that turns a name into a path and a ref; never a path from the caller) reads that merged map. The chat's card builder (`build_project_research`) and the chat's project list (`/api/pread` `repos`) use it too. The CLI `argus pread new --repo` goes through `repo_of`, so it follows.
- A malformed `issue_writer` entry (not an object, no string path) is left out one by one. A `ref` in an `issue_writer` entry is never read (HEAD only).
- Nothing else changes: the question gates, the secret screen of the copy, the cap ($0.30), the one attempt, the confirmation card, the audit.

## What this widens (the thing to review)
The set of directories a reader job may snapshot and send to the model provider grows from three to every registered repository. Those repositories are already ones whose code the issue and PRD writers send to models (issue_writer.repos is their registry), and the same secret-screened snapshot (`codetask/snapshot_plan.py`) is used. The names stay a config decision: a repository exists for the reader only if it is in one of the two config lists.

## Tests
`tests/test_project_research.py` (the merge, the precedence, malformed entries, a ref never taken from an issue_writer entry, the refusal text), `tests/test_chat_project_research.py` (the card for a PRD-form repository, the list, the refusal of an unregistered name).

## Rev 1 (2026-12-06, after the Opus review: GO WITH CHANGES, five edits, no redesign)
- Scope: this fixes the Project-mode selector and `argus pread new`. The FOREMAN still has no project-question proposal (`router/manager_route.py` has no `project_research_new`, and `docs/CHAT_CAPABILITIES.md`, pinned by sha256, never mentions it): "ask the foreman to check a repo" still answers with a PRD. The person picks Project question in the box (+ menu, Direct modes on). A foreman route is a separate change (F67 PR 6). The sheet and its pin are untouched here.
- HEAD means what is checked out: while a code job of Argus works in a repository the reader may read that job's branch, not main. A checkout or commit between the card and the confirm changes the card's digest and the confirm refuses ("changed since prepared").
- A name in both lists must point to the same path (today bulking-app and ledger-cli do): the "write a PRD from this report" check looks the name up in `issue_writer.repos`. This supersedes SPEC_PROJECT_RESEARCH_PR3 section 1 on which repositories the question may name.
- `config.yaml`: the comment above `project_research` says so; no value changed.
