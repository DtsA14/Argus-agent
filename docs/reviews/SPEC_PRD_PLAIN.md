# SPEC_PRD_PLAIN: the PRD writer explains each issue in plain Indonesian, and the PRD room shows it first (Rev 1, 2026-12-12)

Rev 1 takes the Opus review of Rev 0 (GO WITH FIXES, 2 major and 8 minor findings, each checked against the code at `eb96e38`): see "Rev 1 changes" at the end, which win over the text above where they differ.

Status: Rev 1, strict lane (the PRD writer's tool schema, gate and prompt; the job record of a PRD turn; the room's answer and the pinned static page). Author: Claude. Decision: Atha 2026-12-12, PENDING F76. Atha asked for the PRD tab in plain language ("Lanjut yang di tab prd ubah dulu ke bahasa awam"), picked the option where the PRD writer writes the explanation, and approved the mockup "Ruang PRD bahasa awam" (https://claude.ai/artifact/HnCP35KL36HWhbHzKSwVs8, copy in the project files `argus-prd-room/mockup_bahasa_awam.dc.html`): "Ok cocok bro. Langsung kerjain aja". The Indonesian sentences in the mockup are examples written by the coordinator session, not model output.

Builds on SPEC_PRD_ROOM Rev 1 with its Rev 2 note (F75, main `f9fb740`): the room is one column, the request (folded) and the writer's latest summary (open) sit on top of the `PRD` tab.

## 1. Why

The `PRD` tab shows `PRD.md` and every `issue-N.md` as the writer wrote them: English, written for the coding agent (rules, paths, tests). Atha decides on a phone whether the PRD asks for the right thing and finds that text hard to read. The writer's `reply` is already plain Indonesian (`SubmitPRD.reply`, at most 1,200 characters), but it is one block about the whole PRD, not a line per issue.

## 2. What is built

**A. The writer submits a plain explanation per item.** In `codetask/prd_writer.py`:

1. `Item` gets a required field `plain`, an object with exactly four keys:
   - `title`: plain Indonesian, 1 to `PLAIN_TITLE_MAX` = 90 characters, one line: what the person gets from this issue, for example "Tombol ganti tema di bagian atas".
   - `text`: plain Indonesian, 1 to `PLAIN_TEXT_MAX` = 500 characters, one line (one short paragraph): what changes for the person who uses the app.
   - `label`: exactly one of `PLAIN_LABELS` = ("Kamu akan lihat", "Kenapa perlu", "Yang berubah").
   - `line`: plain Indonesian, 1 to `PLAIN_LINE_MAX` = 200 characters, one line: the sentence after the label.
2. `ITEM_KEYS` gains `plain`. `items_gate` checks each item's `plain` (in `_item_shape`, so a missing or malformed `plain` is a problem of that item, sent back like the others): an object with exactly those keys; each text through `iw.text_problem(..., newlines=False)` with its limit; `label` in `PLAIN_LABELS`; no backtick (`` ` ``) in `title`, `text` or `line` (code marks are the plainest sign of technical text; the rule is told in the prompt). A reply only (no items) has no items and so no `plain`.
3. The passed result's items carry `plain` (`{"title", "text", "label", "line"}`, each stripped). `folder_files` is unchanged: `plain` is **not** written into the folder, so `PRD.md`, `issues.json`, `issue-N.md`, `folder_sha`, `router/prd.py` (`read_folder`, `check`, `approve`) and the queue are untouched. What is approved and what the agents run stays the English folder.
4. The prompt (`SYSTEM`) gets one rule after the reply rule: every item carries `plain` for a reader who does not read code; it explains only what that item's issue says (it promises nothing the issue does not ask, names no file, function, path or test), in everyday Indonesian; the four keys and limits; which label fits (`Kamu akan lihat` for something visible, `Kenapa perlu` for work the person does not see, `Yang berubah` for a change to something that exists). The `SubmitPRD.items` and `Item.plain` field descriptions say the same in short.
5. `VERSIONS["SubmitPRD"]` goes from `"4"` to `"5"` (the tool's schema and gate changed). A turn resumed after the upgrade does not replay a submit accepted by the old gate: it is gated again and, lacking `plain`, refused once, and the writer submits again (a resume is rare: a crash in the middle of a turn).

**B. The turn record keeps it.** In `router/prd_job.py` `_turn`, the turn record (`job.data["prd_turns"]`, beside `touches`, `creates`, `clashes`, `examples`) gets `"plain": [it.get("plain") for it in w["items"]]`. A turn of a reply only writes no turn record (as today). Old turns have no `plain`.

**C. The room's answer.** In `router/cards.py` `_prd_room`, for each readable version: `plain` of the turn record is read only when it is a list with exactly `n_items` entries; each entry is kept when it is an object whose `title`, `text`, `line` are strings and whose `label` is in `PLAIN_LABELS` (the room imports the writer's tuple, never a copy), each text scrubbed with `self.s` and cut to its limit with `ROOM_CUT` when longer (job.json can be edited by hand); any other entry is `None`. Each item of `versions[].items` gets `"plain": {title, text, label, line} | None`, and each version gets `"plain": true` when the version is `bound` and every item's `plain` is not `None`, else `false`. An unbound folder (its files differ from what the turn recorded) shows the technical view, because the explanation was written for the recorded files.

**D. The page.** In the ROOM slice of `router/chat_static/app.js`, `roomPrd` for a version with `plain === true` (and not in diff mode) draws, under the version selector, the flags and the diff toggle, in place of today's PRD and issue blocks:

- a heading `Yang akan dikerjakan` and a note line `Penjelasan dari penulis PRD. Yang dikerjakan agen adalah detail teknisnya.`;
- per item a card: `<n>. <plain.title>` as its heading, the `MODEL` tag, `plain.text`, a line `<plain.label>: <plain.line>`, a fold button `Detail teknis` (`aria-expanded`, keyed `t|<version>|<n>`) that shows the issue's technical text whole (as today: the document is never cut), and the disabled `Ubah (segera)`;
- at the bottom a fold button `PRD lengkap (teks teknis, bahasa Inggris)` (keyed `p|<version>`) that shows the `MODEL: PRD` tag, `prd_md` whole and the disabled `Ubah (segera)`.

A version with `plain === false` (every PRD written before this change, an unbound folder, a hand-edited record) draws exactly today's view. The diff toggle still diffs the technical folder. The request and the writer's summary stay on top (F75), `Setujui (segera)` stays disabled (F71). Every value is set as text (`textContent`), as in SPEC_PRD_ROOM C and SPEC_CHAT_APP C3: no Markdown, no HTML. The mockup's line "Tidak perlu dibaca untuk menyetujui" is **not** taken: what is approved and run is the technical text, and the explanation is the model's account of it, so the page says which one the agent works from.

## 3. Not changed

`router/prd.py` and the folder format (names, bytes, `folder_sha`, the approval and the queue), `issues.json`, the issue writer (`codetask/issue_writer.py`, single issues), the PRD card (`/api/cards/prd/<id>`), the plan and queue cards, `POST_ROUTES`, prepare/confirm, every cap and approval rule, `docs/CHAT_CAPABILITIES.md` (the foreman does not read the room), the turn's money cap (`prd_writer.turn.cap_usd`) and `TOTAL_MAX` (the `plain` texts are not part of an issue's length), the `reply` and its limit.

## 4. Tests (each fails on the old code)

1. A submit whose items each carry a valid `plain` passes, and the result's items carry it stripped.
2. A missing `plain`, a non-object, an unknown or missing key, an empty or too-long text, a newline, a backtick, or a label outside `PLAIN_LABELS` is refused with a problem naming the item and the key; one bad item does not hide another's problem.
3. A reply only (no items) needs no `plain`.
4. `folder_files` and `folder_sha` are byte-identical with and without `plain` on the items.
5. `SYSTEM` carries the plain rule (the three labels, "does not read code", the limits) and `VERSIONS["SubmitPRD"] == "5"`.
6. A written turn records `plain` aligned with its items; the folder holds no `plain` text; a reply-only turn records nothing.
7. The room: a bound version whose turn has valid `plain` answers `plain: true` with each item's `plain`, scrubbed (a key-like string is redacted) and cut with the marker past a limit; a missing list, a list of another length, a bad label or a non-string text gives `None` for that item (or every item when the list is unusable) and `plain: false`; an unbound version answers `plain: false`.
8. The page, for `plain: true`: the heading, the note line, one card per item with `<n>. <title>`, the text and `<label>: <line>`; `Detail teknis` folded then whole and back; `PRD lengkap (teks teknis, bahasa Inggris)` folded then whole; model text with `<img ...>` and `</script>` stays text; for `plain: false` exactly today's view (the existing room tests keep passing); the diff toggle on a `plain: true` version still draws `+`/`−` lines.
9. The placeholders: every `Ubah` in the source is `roomSoon("Ubah")` (the pin of `tests/test_prd_room_ui.py` moves from 3 to 5), none has a listener, and the room's only network call is the one GET.
10. `STATIC_SHA256` equals the files.

Mutants (written, run once after the build): the gate accepts a missing `plain`; the gate accepts any label; the backtick rule off; `newlines=False` dropped for `text`; `plain` written into the folder; the turn record drops `plain`; the room ignores `bound`; the room keeps a list of another length; the room skips the scrub; the page shows the plain view for `plain: false`; `Detail teknis` open by default.

## 5. Risks and what is not claimed

- The explanation is the model's own account: it can leave out or soften what an issue does. The page says the agent works from the technical text, keeps that text one tap away per issue, and the gate only checks shape and length, not meaning. Not claimed: that the explanation is faithful.
- More output per submit means a little more room used: a refused submit stays in the conversation (about 1,000 to 2,000 characters more per submit of 3 to 6 issues; up to about 12,000 for 15).
- A new required key can cost a refused submit the first time a model leaves it out. The rule is in the prompt and in the field description.
- Old PRDs keep the technical view; they are not rewritten.

## 6. Cost

Per PRD: the `plain` texts are about 300 to 800 characters per issue, about 100 to 250 output tokens; for a 3 to 6 issue PRD about 600 to 1,500 tokens per submit. At Gemini 4 Hydrogen's $7.50 per million output tokens (`config.yaml` prices) that is about $0.005 to $0.011 per submit; with 2 to 3 submits per PRD and the extra input of earlier submits in the conversation ($1.50 per million), **about $0.01 to $0.04 per PRD** (the pomodoro PRD cost $0.10, the 5-issue Argus PRD $0.85). Not measured: the first real PRD after the merge gives the number (the turn's `usd` in job.json).

Build: about 80 lines in `codetask/prd_writer.py` and `router/prd_job.py`, 40 in `router/cards.py`, 60 in `app.js`, about 30 tests, a repin. Strict lane: this spec, Opus review (read only), build, mutants once, `precheck`, `verify_at`, merge, restart of the chat (the writer runs in `argus prd` processes, so a new PRD uses the new code once the VM is on the merge commit).

## Rev 1 changes (binding)

The Opus review of Rev 0 (2026-12-12, read only) found 2 major and 8 minor problems. Each was checked against the code at `eb96e38`; all hold. Where this section and the text above differ, this section wins.

**R1 (major 1) Output room.** A full 15-item submit is budgeted at 24,000 to 34,000 output tokens plus up to about 27,000 of reasoning inside `roles.prd_writer_flash.max_output_tokens` 64,000 (`prd_writer.py` `TOTAL_MAX` comment), so Rev 0's up to about 13,000 characters of `plain` could truncate a reply (`output_truncated`, money spent). The limits shrink to `PLAIN_TITLE_MAX` 80, `PLAIN_TEXT_MAX` 240, `PLAIN_LINE_MAX` 120, and all `plain` texts of a submit together are at most `PLAIN_TOTAL_MAX` 4,000 characters (about 1,500 to 2,000 tokens at the file's 2.0 to 2.75 characters a token). `TOTAL_MAX` and `AIM_MAX` stay; the `TOTAL_MAX` comment states the new worst case (plain included). Typical PRDs (3 to 6 issues) use 1,000 to 2,500 characters.

**R2 (major 2) Soft, not required.** A refused submit makes the writer send the whole PRD again (24,000 to 34,000 output tokens, about $0.19 to $0.26, and one of `max_submits` 6), so a slip in an explanation must never cost that. `plain` problems are **soft**: `items_gate` collects them apart from the other problems. When a submit has other problems, the `plain` problems are listed with them (the writer fixes both in the one resubmit it must make anyway). When `plain` problems are the only ones, the submit is accepted and each item whose `plain` is missing or wrong gets `plain: None` (and when the total passes `PLAIN_TOTAL_MAX`, every item gets `None`). Before checking: each text is stripped, and the label is stripped of spaces and a trailing colon, then compared exactly with `PLAIN_LABELS`; the stored label is the tuple's own value. The field stays in the schema and the prompt asks for it on every item.

**R3 (minor 3) Resume.** The first model step's memo key hashes the system prompt and the tool schemas (`harness/steps.py` `llm_step_key`), so a turn resumed after the upgrade asks the model again from its first step and pays again (no stored step matches); it is not "refused once". In an environment that runs examples, `ExampleSupport.versions` overrides the version of `SubmitPRD` with `"3:{tv}"` (`codetask/issue_writer.py`); it becomes `"4:{tv}"`, so `codetask/issue_writer.py` changes by that one string (the issue writer's own `SubmitIssue` is unchanged). The pins in `tests/test_prd_writer.py` and `tests/test_example_writer.py` move with it.

**R4 (minor 4) SPEC_PRD_ROOM.** Its build-review item 6 and its Rev 2 note item 3 say the PRD and issue texts are shown whole and only the conversation folds. A Rev 3 note in `SPEC_PRD_ROOM.md` says: on a version with `plain: true` the technical texts are behind the `Detail teknis` and `PRD lengkap` folds, and shown whole when opened; a version with `plain: false` keeps the old view.

**R5 (minor 5) The room answer.** When the version is not `bound`, every item's `plain` is `None` (so `plain: true` means exactly "bound and every item has one"). A text that is empty after stripping makes that entry `None`. The label is compared exactly and the tuple's own value is sent. `plain` comes from job.json, outside `ROOM_BYTES` (which counts folder bytes); it is bounded by the writer's limits (at most 6 versions × 4,000 characters, cut again in the room).

**R6 (minor 6) Revision turns.** `_previous` gives the writer the last folder's English texts only, so a revision turn writes `plain` afresh: an unchanged issue can get new wording while the diff (technical text only) shows nothing. Not claimed: that the wording stays stable across turns.

**R7 (minor 7) Fixtures.** Every submit fixture with items gains a `plain` where the test means a full submit (`tests/test_prd_writer.py` `item()`, `tests/test_example_prd.py`, the tests that import them), and the existing tests keep passing whether or not a fixture has one (R2 makes it soft). The new turn-record line is added after the `examples` line of `_turn` without changing that line (a mutant matches it byte for byte).

**R8 (minor 8) Cost, corrected.** Per issue `plain` is at most 440 characters (typical 250 to 400), about 90 to 220 tokens; a 3 to 6 issue PRD adds about 300 to 1,300 output tokens per submit, $0.002 to $0.010 at $7.50 per million, plus a little reasoning and the extra input of earlier submits at $1.50 per million: **about $0.01 to $0.03 per PRD** at 2 to 3 submits. A `plain` slip costs no resubmit (R2). Not measured; the first real PRD after the merge gives the number.

**R9 (minor 9) Schema.** `Plain` is a nested pydantic model (as `iw.Clash`), and `plain` comes right after `issue` in `Item` (the model explains what it just wrote).

**R10 (minor 10) More tests and mutants.** Tests: a submit refused for another problem lists the `plain` problems with it and still reports the measured lengths; a submit whose only problems are `plain` is accepted with `None` for the bad items; the total cap gives `None` for all; the label with a trailing colon is accepted and stored without it. Mutants added: a `plain` problem refuses the submit (soft rule off); a `plain` problem makes `_item_shape` return None; the total cap off; the room sends `plain` for an unbound version; the page draws the plain view in diff mode; `PRD lengkap` open by default; the room skips the cut. The smoke test gets its own `Ubah` count for a `plain: true` version (the `PRD lengkap` fold's `Ubah` shows only when open).
