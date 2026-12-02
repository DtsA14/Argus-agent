# Design: project research (research layer, source = the project)

Status: **design only, 2026-12-02. No code. Atha said "proyek dulu" (project first, web later).**
Not a spec yet: it says what exists, what is missing, and what the first build would be. The strict-lane spec follows after Atha reads this.

## 1. The three layers (Atha's plan, 2026-12-02)

| Layer | Today | Status |
|---|---|---|
| Assistant | the foreman (chat manager), the only door since F66 | in use, little tried on the phone |
| Coding agent | PRD -> queue -> drafter -> human install; Accept plan | proven on bulking-app and ledger-cli |
| Research agent | `argus research` (web only) | built 2026-11-03/04, little real use |

Rules shared by all layers: money only through `harness/llm.py`; every spend behind a card the human confirms; research and the assistant never change code.

## 2. What exists that project research can reuse

- **Frozen read-only snapshot** of a repository (`acceptance/intake.py`): one commit, files written from the git tree, symlinks refused, `exclude` list, hash record checked before a run. The model sees `<run>/source`, never the live working tree.
- **Read tools** `ListFiles`, `SearchFiles`, `ReadFile` (`codetask/tools.py`, line ranges, size caps) used by the issue writer, PRD writer and drafter.
- **Stage and tool loop** (`research/loop.py`): `run_stage`, `tool_loop`, memo per step, fallbacks, `durability="sync"`.
- **Citation gates** of the web research stage (G1 the source was really fetched, G2 the quote appears verbatim in what the model was shown). The same idea fits a file: the quote must exist in the file at those lines.
- **Chat card path and route (F31)**: the foreman may already propose `research` with `repo` null or a registered repo (`router/manager_route.py` `proposal_problems`), card `research_new` -> confirm -> job; `ROUTE_ACTION`, topic steps, research -> PRD chain. The `repo` is accepted but the job ignores it (web only), and the capability sheet says research is for facts "outside the repo".
- **The writers already read the project**: issue writer and PRD writer use the read tools and gates on a frozen snapshot; the issue writer has a reply-only mode (no issue, <= 1200 chars, no file names). That is the closest thing to project research that runs today.

## 3. What is missing

1. A research job whose source is a repository snapshot, not the web. Today the job ignores the proposal's `repo`; SPEC_RESEARCH_JOB section 2 says "no repo, no commit, no environment".
2. A way to say *which* project and commit the question is about (the card must show it).
3. A rule for secrets inside a snapshot (see 4.3).
4. A report shape with `file:line` evidence and the same "reader said, not proof" label as the web report.
5. A separate cap line (per run, per day) for the research layer.

## 4. Proposed first build ("project research v0")

1. **Job kind** `research` gets `source: "project"` next to the web source. One stage loop with the three read tools and a `SubmitAnswer` tool. No web tools in this mode at all (not "off by config": the tools are not in the list).
2. **Input**: question (20..2000 chars, cleaned as an issue), project name, commit (default: the project's current intake commit). The card shows project, commit, file count, model, cap, and "nothing leaves the machine except the prompts to the model provider".
3. **Secrets**: the snapshot is a git tree, so untracked `.env` files are never in it. A tracked file that looks like a secret (`.env*`, `*.pem`, `id_*`, key-like names; the `protected` list `intake` already takes) is left out of the snapshot and the report says "N files withheld". The Claude key file rule stays: never shown.
4. **Report**: answer text + a list of findings, each with `file`, `lines`, a verbatim quote. The harness checks every quote against the snapshot (G2-style). A finding that fails the check is dropped and counted, never shown as fact. Header: "read from project X at commit Y; a model's reading, not a proof".
5. **Read-only**: no write tools, no sandbox run, no network. Answer length capped.
6. **Money**: one card = one run, cap per run (start small, about $0.30, to be agreed), flash-class model first, daily line separate from the coding cap. Same reserve-before-send rule as every other stage.
7. **Route and sheet**: the sheet text for `research` and the foreman instruction say when to pick project research (question about the repo) and when web research; `route_eval` cases added for both and re-measured (K3 rule), as F31 did for `issue`.
8. **Handoff**: the report page has "Use as PRD input" which opens a normal PRD card with the report attached as text. Nothing starts by itself.

The route plumbing exists, so v0 is smaller than a new job family: the job source, the report shape with verified quotes, the card line, the sheet and the eval.

## 5. Not in v0

Web source (second step: injection guard, privacy rule that only the typed question goes out), several projects in one question, follow-up questions in the same job, writing the report back into the repo, the assistant starting research on its own.

## 6. Questions for Atha before the spec

1. Default cap per run: $0.30 OK, or lower/higher?
2. Which projects first: bulking-app and ledger-cli (the two with intakes)? Argus itself too?
3. Should "Use as PRD input" be in v0 or later?

## 7. Process

New stage and new job source with money -> strict lane (spec, Opus review, mutants once, precheck, one verify_at). This note itself is docs: no gate.
