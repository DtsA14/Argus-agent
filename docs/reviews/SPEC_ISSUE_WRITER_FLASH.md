# SPEC_ISSUE_WRITER_FLASH (2026-12-06): DeepSeek V4.1 Flash with low reasoning effort writes the issues

Atha (2026-12-06), after pilots/issue_writer_models_v2 (RESULT.md Rev 1) and being told the pre-registered rule (cost at most 2x and time at most 3x Haiku's) is NOT met: "Ganti ke DeepSeek + kalimat + effort rendah". The rule's limits are Claude's numbers; the decision to accept the difference (about $0.022 and 93 s against $0.0048 and 21 s per turn) is Atha's, recorded here. Strict lane (a role, a provider for repository files, the writer's prompt).

## 1. Evidence (the pilot; one conversation, three jobs per condition, n too small for statistics)

DeepSeek 1017 + one added sentence in the writer's prompt + `reasoning: {effort: low}`: flags the unconfirmed API data 3 of 3 (Haiku 3 of 3, DeepSeek with the old prompt 0 of 3), finds 5, 6 and 7 of the 7 real clashes with old tests (Haiku 0 to 2), no failed turn, 60 to 131 s and $0.015 to $0.033 per w2 turn (Haiku 16 to 27 s and $0.004 to $0.006). The sentence did not harm Haiku (3 of 3).

## 2. The change

1. **A new role `issue_writer_flash`** in `config.yaml` `roles`: `model: openrouter:deepseek/deepseek-v4.1-flash-1017`, `max_output_tokens: 32000`, `timeout_s: 180`, `params: {extra_body: {reasoning: {effort: low}}}`; no `fallback_models`. `tools.issue_writer_flash` is the same list as `tools.issue_writer` (list_files, search_files, read_file, run_example).
2. `issue_writer.role` becomes `issue_writer_flash`; `issue_writer.turn.max_input_tokens` becomes 150000 (the pilot's value; Haiku's tier no longer applies to this section).
3. **Unchanged, on purpose:** the role `issue_writer` stays Haiku 5.5 (low effort); `prd_writer.role` stays `issue_writer` and `router/env_propose.py` keeps `ROLE = "issue_writer"`. The PRD writer and the environment proposer are NOT moved: the pilot measured the issue writer only.
4. **The prompt:** `codetask/issue_writer.py` `SYSTEM` gets the sentence of the pilot as a bullet after "Keep to what the human asked": "Never write that data, an API field, a function or a behaviour EXISTS unless you read it in the files of the repository. When the change depends on something you could not find (a field the server must send, a function that is not there), say in the issue that it must be added or is not yet confirmed, and ask the human ONE question about it in `questions` before you rely on it." (If the PRD writer builds its prompt from `SYSTEM` it gets the sentence too; the Opus review says whether that is so and whether it matters.)
5. **Data flow:** the files of the repository the issue writer reads now go to the pinned upstreams of the DeepSeek model (Morph and DeepInfra, fp8, `data_collection: deny`) instead of Anthropic, as the drafter's and the project reader's already do. AGENTS.md says so with Atha's words.

## 3. What it costs and what it changes for the person

A writer turn takes about 1 to 2 minutes (was 20 seconds) and costs about two cents (was half a cent). The turn cap ($0.10) and the job cap are unchanged; the chat's progress line for a writing issue exists (F50). The money bound per call is the same preflight (about $0.064 worst case at 150,000 input tokens with the margin: below the $0.10 turn cap). The foreman's one-tap limit and the exposure sums use the caps, which do not change.

## 4. Rollback and measurement

Rollback is two lines together: `issue_writer.role: issue_writer` and `issue_writer.turn.max_input_tokens: 40000` (Haiku above 40,000 is refused in preflight). After the merge and restart: two issues through the real config on pos-kafe (one started from the chat), checked by hand for the data-flagging and the clashes; a FAILED turn, a WRITE_FAILED, or an issue that states as fact something the files do not hold is a reason to roll back.

## 5. Tests and mutants

Config pins (the role, its tools entry, `issue_writer.role`, the input limit, `prd_writer.role` still `issue_writer`, `env_propose.ROLE`, priced and gateway-pinned, no fallback, the real config's preflight for the issue writer passes and for the PRD writer too); the prompt sentence pinned; every test that reads `roles.issue_writer` for the issue writer's model (the chat's issue card, `route_eval`'s role) amended; the verification mutants of the issue writer rewritten if they quote the config text. Mutants: the role line, the tools entry, the input limit, the effort param, `prd_writer.role` moved, the prompt sentence.
