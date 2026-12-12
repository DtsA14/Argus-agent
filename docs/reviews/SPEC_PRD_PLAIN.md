# SPEC_PRD_PLAIN: the PRD writer explains each issue in plain Indonesian, and the PRD room shows it first (Rev 0, 2026-12-12)

Status: Rev 0, strict lane (the PRD writer's tool schema, gate and prompt; the job record of a PRD turn; the room's answer and the pinned static page). Author: Claude. Decision: Atha 2026-12-12, PENDING F76. Atha asked for the PRD tab in plain language ("Lanjut yang di tab prd ubah dulu ke bahasa awam"), picked the option where the PRD writer writes the explanation, and approved the mockup "Ruang PRD bahasa awam" (https://claude.ai/artifact/HnCP35KL36HWhbHzKSwVs8, copy in the project files `argus-prd-room/mockup_bahasa_awam.dc.html`): "Ok cocok bro. Langsung kerjain aja". The Indonesian sentences in the mockup are examples written by the coordinator session, not model output.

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
