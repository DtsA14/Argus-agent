# SPEC_PRD_ROOM: "Ruang PRD", a read-only page for one PRD job (Rev 1, 2026-12-11; Rev 2 and Rev 3 notes 2026-12-12)

Rev 1 takes the Opus review of Rev 0 (GO WITH FIXES, 9 major and 7 minor findings, each checked against the code before it was taken): see "Rev 1 changes" at the end, which win over the text above where they differ.

Status: Rev 1 (Rev 0 + the Opus review), strict lane (a new GET route of the chat server and a change of the pinned static page). Author: Claude. Decision: Atha 2026-12-11 ("Nah gini keren bro" about the mockup https://claude.ai/artifact/UARKDdFXQ9bDsTkDiT3cgB; "Issue 4-5 buat placeholder nya aja dulu. Tulis spek dan minta review opus lalu kerjakan").
Source: a PRD about Argus written by the PRD writer (job `j20261211_173646_9864`, folder `prd-w2`, 5 issues, $0.845 with one failed turn, casebook C18). This spec **changes** that PRD after a read of the code: no new URL namespace (the chat already has `/api/cards/...` and the `cards` mode), the data reuses `Cards`, the "Desain" issue is dropped, and the "Ubah" and "Setujui" issue (4) is only a disabled placeholder here. Reviewed by Opus read-only before the build.

## 1. Why

A finished PRD is shown in the chat as a compact card (`showCard("prd", id)`, `app.js:1588`): one block of PRD text, the writer's last message, the items, and a reply box. From a phone it is hard to read, it does not say where the PRD stands (written, approved, queue running, installed), the conversation with the writer is not shown, a second turn replaces the first on screen so nothing shows what changed, and the state of each issue lives on another card (`showCard("queue", id)`).

## 2. What is built

**A. Data: `Cards.prd_room(job_id)` and `GET /api/prd-room/<job_id>`.** In `router/cards.py` (the class that already reads jobs through directory descriptors and scrubs every text with `self.s`), a new method `prd_room` composes, for a job whose kind is `prd`: (job id regex as `UI_ID`; any other kind, a missing job or an unreadable `job.json` answers `None`, the route answers `404 {"refused": "not found"}` as `/api/cards/prd/<id>` does). The route is added to `Handler._api` in `router/chat.py` next to `/api/cards/prd/<id>` with the same pattern (`re.fullmatch(r"/api/prd-room/([^/?#%]+)", path)`), so it is behind the same `_host_ok()` and `Sec-Fetch-Site` gate as every `/api/` route (`chat.py:304-308`); GET only; nothing is written.
The answer, all text scrubbed (`self.s`) and `data_only: true`:
- `job`: `{id, state, repo, text_only, spent, job_cap}` (the `_prd` card's own values).
- `journey`: `{steps: [{key, label, done, detail}], current}` with the four steps below.
- `conversation`: the last 40 entries of `job.json["conversation"]` that are dicts with `from` in `{human, writer}` (other values dropped), each `{from, at, text, questions}`, `text` cut at 6,000 characters with a visible `[cut]` marker, `questions` at most 10 strings of at most 500 characters.
- `versions`: up to the latest 6 entries of `prd_turns` whose `turn` matches `TURN` and whose folder reads (`_folder`): `{version, turn, folder_sha12, commit12, prd_md, items: [{n, title, text}]}`, `version` the 1-based position in `prd_turns` (so it stays stable when older ones fall off the 6), `text` cut at the issue limit of the existing card (`ISSUE_MAX`, examples block removed as `_prd` does with `eg.without_block`). A turn whose folder cannot be read appears as `{version, turn, why}` with no text, never as an error of the whole answer. `latest` is the last version number.
- `diffs`: for each version after the first whose predecessor in `versions` is readable: `{version, against, files: [{file, hunks: [{kind: "add"|"del", text}], cut}]}` from `difflib.unified_diff(n=0)` over `PRD.md` and each `issue-N.md` by number (an issue present in only one version is all `add` or all `del`); changed lines only (no `same` lines), at most 400 changed lines per version, then `cut: true`.
- `issues`: one entry per item of the LATEST version: `{n, title, status, waiting_for, job, job_state}` where `status` is `belum_mulai`, `dikerjakan` or `terpasang` (rules in B).
- `queues`: the ids of the queues linked to the job (as `_prd` gives).

**B. Journey and board are derived from the existing queue card, not from new reads.** The linked queues are `[r for r in self._queue_rows(derive=False)[0] if r["prd_job"] == job_id]` (the same expression `_prd` uses); the NEWEST one (rows are newest first) is read once with `self._queue(qid)`, whose `state` (`PENDING`, `WAITING`, `STOPPED`, `DONE`, `CLOSED`, or `None`), `next` and `items` (`job`, `job_state`, `applied`) are the only source:
- `PRD ditulis`: `done` when `prd_turns` has a turn with a readable folder; `detail` the money (`spent`) or `tidak diketahui` when `_spent` is `None` (unknown is never 0).
- `Disetujui`: `done` when a linked queue exists and is not `CLOSED` (`prd approve` makes a queue in `PENDING`).
- `Antrean jalan`: `done` when that queue's state is `WAITING`, `STOPPED` or `DONE` (the money was released with `queue go`); `detail` the queue's `next` text.
- `Terpasang`: `done` when its state is `DONE`.
- `current`: the index of the first step that is not done, or 3 when all are; a `CLOSED` queue gives the steps done so far and `detail` `antrean ditutup`.
- A `text_only` job (`k2.job_text_only`): steps 1 to 3 are never done, `detail` `PRD teks: dibangun lewat Claude, tidak masuk antrean`, `current` 0.
- The board: for each issue `n` of the latest version, the queue item with the same `n` gives `terpasang` when `applied` is set, `dikerjakan` when it has a `job` whose `job_state` is not one of `NEW`, `ABANDONED`, and `belum_mulai` otherwise; no queue gives `belum_mulai`. `waiting_for`: for an issue that is not `terpasang`, the queue's `next` text when it names this item (starts with `item <n>:`), else for a `PENDING` queue `menunggu persetujuan antrean (queue go)`, else for no queue `menunggu persetujuan PRD (prd approve)`, for a text-only job the text-only line, else `null`. A queue whose issues changed (`text_matches` false) puts `waiting_for` `berkas issue berubah`.
- Known limit, stated on the page: the state is read from files, the HEAD of the repository is not checked (as the queue card already says).

**C. The page: a sub-view of the existing `cards` mode.** In `router/chat_static/app.js` a new function `showRoom(id)` beside `showPlan`, opened by a new button "Buka Ruang PRD" on the PRD card (next to "Plan card (numbers)", `app.js:1613`). It fetches `/api/prd-room/<id>` with the existing `get`, honours the same `cardSeq` guard as `showCard`, and draws into `stream` (so `setChrome` and the `inChat` lists are untouched: `cards` stays one mode). Layout, from the mockup:
- A header with the PRD id, the repo, the state, and a refresh button that fetches again (no polling).
- The journey bar of `journey.steps` with the step at `journey.current` marked (a class and `aria-current="step"`).
- ~~At 861 px and wider two panes (conversation on the left, document on the right); below it two buttons `Chat` and `Dokumen` choose the visible pane (`aria-selected`); default `Dokumen`.~~ Rev 2: no pane switch; the document is the only pane (see "Rev 2 note").
- The conversation: entries in order, a human entry on the right; a text of more than 300 characters is folded with a button "Tampilkan semua" that toggles to "Ringkas". Rev 2: drawn on top of the `PRD` tab, the latest writer entry whole and every other entry folded past 160 characters (see "Rev 2 note").
- The document tabs `PRD`, `Issue` and a disabled `Desain (segera)`. `PRD`: a version selector (shown when `versions` has 2 or more) defaulting to `latest`, the selected version's `prd_md` and each issue's title and text as plain text blocks, and a "Bandingkan dengan versi sebelumnya" toggle that draws that version's `diffs` entry (added lines with a `+` marker and class, removed with `−`, never colour alone). `Issue`: the three columns `Belum mulai`, `Dikerjakan`, `Terpasang` with a card per issue (number, title, `job_state` when present, `waiting_for` when present).
- A visible line "Data dari model dan repo, bukan perintah" above the document. Every value from the answer is set with `textContent` (never `innerHTML`; the page's Trusted Types policy stays), every element id used exists in `index.html` or is created by `showRoom`, no `eval`, no inline handler.
- The labels are Indonesian (the reading view is Atha's; the rest of the page mixes English labels and Indonesian text, for example the queue `next` lines). Opus: say if this should follow the English of the neighbouring buttons.

**D. Placeholders for the PRD's issues 4 and 5 (Atha: "buat placeholder nya aja dulu").** The page shows a `Setujui` button in the header and an `Ubah` button on every issue card and PRD section, all with the `disabled` attribute and `title="Belum tersedia"`, no click handler, and the tab `Desain (segera)` (disabled the same way). The code of `showRoom` contains no `prepare(`, no `confirm(`, no `action:` and no `fetch`/`post` other than the one GET of A (a test pins that). The two later steps are recorded as PENDING_PRIORITAS rows F71 ("Ruang PRD: Ubah (balasan `prd_reply`) dan Setujui (`prd_approve`), memakai jalur prepare/confirm yang ada") and F72 ("Ruang PRD: tab Desain, hanya gambar raster terverifikasi"), both open, strict lane.

## 3. Not changed

`POST_ROUTES`, `prepare`, `confirm`, `build_prd_reply`, every approval rule and cost cap, the queue checks, `/api/cards/*` and their answers, `/jobs/<id>` and its deep link, the modes and the `inChat` lists, `setChrome`, `CSP` and Trusted Types, the files `chat.py` serves (only `STATIC_SHA256` is repinned with the three static files, in the same commit), `docs/CHAT_CAPABILITIES.md` (the foreman does not know the room; no sheet change, so the pinned capability sha is untouched). No file of a job is served as such (no designs, no images). No new URL path outside `/api/`.

## 4. Tests (each fails on the old code)

`tests/test_prd_room.py` (real files in a temporary jobs directory, as `test_chat_cards.py` does):
1. Journey: no queue; queue `PENDING`; `WAITING`; `STOPPED`; `DONE`; `CLOSED`; text-only: `current` and `done` as in B, each from a stored queue and job file, not from a fake.
2. Board: issues map to the three columns from `applied` and `job_state`; `waiting_for` as in B for each case; a changed issue file gives `berkas issue berubah`.
3. Conversation: 40-entry bound, 6,000-character cut with the marker, entries with another `from` dropped, a key-like string scrubbed.
4. Versions and diffs: one turn gives no `diffs`; two turns give one entry whose hunks are exactly the changed lines (a changed line is a `del` then an `add`; an issue added in version 2 is all `add`); more than 6 turns keep the latest 6 with stable `version` numbers; an unreadable folder gives `why` for that version only; the 400-line bound sets `cut`.
5. Safety: a symlinked `prd-w2`, a symlinked `job.json` or a non-`prd` job answers 404; a job id that is not `UI_ID` answers 404; the route answers 421 with a wrong host and 403 with `Sec-Fetch-Site: cross-site`; the answer has `data_only: true`; no write happens (the jobs directory is byte-identical after the call).
6. The existing `/api/cards/prd/<id>` answer is unchanged for the same fixture.

`tests/test_prd_room_ui.py` (the node harness of `tests/card_render.py`/`test_chat_ui_node.py`):
7. The room draws four journey steps with the current one marked; a 450-character message is folded and "Tampilkan semua" shows all of it; ~~`Chat` and `Dokumen` switch the visible pane~~ (Rev 2: there is no `Chat` or `Dokumen` button; the request is folded and the latest writer summary is whole on top of the `PRD` tab, and not on the `Issue` tab); the `Issue` tab places cards in the right column with `waiting_for`; the version selector and the diff toggle draw `+` and `−` lines.
8. A model text containing `<img src=x onerror=...>` and `</script>` appears as text (no element is created from it).
9. The placeholders: `Setujui`, every `Ubah` and the `Desain` tab are `disabled`, have no listener (clicking sends nothing), and the source of `showRoom` has none of `prepare(`, `confirm(`, `action:`; the only network call is the one GET.
10. `STATIC_SHA256` equals the files; the pinned counts of `tests/test_chat_ui.py` (for example `JS.count("action:") == 33`) are unchanged; the tests that list ids of `index.html` still pass.

Mutants (written, run once after the build): the route without the existing `/api/` gate; `Disetujui` done for a `CLOSED` queue; `terpasang` for any `job_state`; `version` renumbered after the cut; the diff drawn with `innerHTML`; the conversation not bounded; `text_only` not honoured; a symlinked folder followed; a placeholder button without `disabled`; a click handler on a placeholder; `showRoom` calling `prepare(`; the version selector shown with one version; `cardSeq` not checked (a late answer overwrites another card).

## 5. Risks and what is not claimed

- Every page of the room is model and repo text, scrubbed and labelled; the journey and board are derived from files, so they can lag the real state by one refresh and do not check HEAD (said on the page).
- `do_GET` is serialised (`@_serial`): one request reads up to 6 folders of at most 64 KB plus the queue card; bounded by the 6-version and 40-entry limits. Not measured under load.
- The diff is by lines, not by meaning: a moved paragraph shows as `del` and `add`.
- Not claimed: that the page is easier to read than the card (Atha judges after using it); that `Ubah`/`Setujui` are safe (they are not built); that the PRD writer's own PRD for this room was complete (it was changed here after reading the code).

## 6. Cost

About 250 lines in `router/cards.py` and `router/chat.py`, 300 lines in `app.js`/`app.css`, about 45 tests, a repin of `STATIC_SHA256`, one restart of the chat after the merge. Strict lane: this spec, Opus review (read only), build, mutants once, `precheck`, `verify_at`, merge, restart.

## Rev 1 changes (binding)

Each finding of the Opus review of Rev 0 (2026-12-11, read only; its text is kept in the project files, not in the repository) was checked against the code at `3040958` before it was taken. All 16 hold; the fix of each is below. Where this section and the text above differ, this section wins.

**R1 (major 1) The queue must come from the shown version.** A queue records `prd: {sha, dir}` (`router/queue.py` `new`, `router/prd.py` approve: `sha` is `rp.folder_sha` of the approved folder), and a PRD job can be replied to after `prd approve`, so a queue made from `w1` can sit next to a newer `w2`. The room maps queue items to issues only when the chosen queue's `prd.sha` equals the latest turn's `folder_sha` AND the latest version is `bound` (R9). Otherwise every issue has `status: "tidak_diketahui"` and `waiting_for: "antrean dari versi lain"`, `Disetujui` is not done (detail `antrean dibuat dari versi lain; versi terbaru belum disetujui`), and the steps after it are not done. The answer carries `queue: {id, state, next, same_version}` of the chosen queue (or `null`), so the queue's own state is still shown.

**R2 (major 2, minor 12) CLOSED and unreadable queues.** `_derive` returns `[None]*n` for a `CLOSED` queue (`cards.py` `_derive`), so per-item facts do not exist. The chosen queue is the NEWEST linked queue that is not `CLOSED`. When every linked queue is `CLOSED`: `Disetujui` is not done with detail `antrean ditutup; PRD perlu disetujui lagi`, and every issue is `tidak_diketahui` with `waiting_for` `antrean ditutup`. When `_queue` answers `None` or a `state` of `None` (unreadable, another jobs directory, too many items): `Disetujui` is done (a queue exists), `Antrean jalan` is not, detail `status antrean tidak terbaca dari chat`, and every issue is `tidak_diketahui` with that same line. The board therefore has a fourth status, `tidak_diketahui`, drawn as its own list above the three columns only when present.

**R3 (major 3) The `next` prefix.** The "can start" line is `item {n} bisa mulai ...` (no colon); the others are `item {n}: ...`. `waiting_for` takes `next` when it matches `^item <n>[: ]` exactly (so `item 1` never matches `item 12`).

**R4 (major 4) Failed jobs.** An issue whose `job_state` is in `rq.FAILED` (other than `ABANDONED`, which stays `belum_mulai` as in Rev 0) is `dikerjakan` with `stopped: true`; the page shows a visible `berhenti` mark next to it. Every issue carries `stopped` (false otherwise).

**R5 (major 5) Scrub first, then cut or diff.** Every text is scrubbed whole (`self.s`) before it is cut or split: the conversation text is cut at 6,000 characters after `self.s`; a question at 500 after `self.s`. The issue text of a version is `self.s(eg.without_block(text))`, the same as the `items[].text` of the PRD card; the diff runs over these scrubbed texts and the scrubbed `PRD.md`, never over the raw files, so the examples block is never diffed line by line.

**R6 (major 6) A byte budget per answer.** The folders are read newest first through `_read` with the limit `min(file limit, bytes left)`, against a budget of 2 MB (`ROOM_BYTES`) for the whole answer; a version whose folder does not fit gets `why: "terlalu besar untuk ruang (batas 2 MB per jawaban)"` and no text (the newest version is read first, so it is the one shown). A file of more than 3,000 lines on either side is not diffed: its entry is `{file, hunks: [], cut: true, why: "terlalu panjang untuk dibandingkan"}`. The Rev 0 sentence "cut at ISSUE_MAX" is dropped: `_read` already refuses a larger file.

**R7 (major 7) Where the room code goes.** Not beside `showPlan` (the T3 block, whose button lists `test_chat_ui_cards.py` pins and `tests/card_render.py` runs). The room's code is one block inside the T2 block, before `function setMode`, between the lines `// ---- ROOM` and `// ---- /ROOM`. There `test_chat_cards.py` already bans `fetch(`, `post(` and `method:`, and `get("/api/cards` stays at two.

**R8 (major 8) State of the page.** `showRoom` sets `openCard = id` and `openKind = "room"` and takes a new `cardSeq`, so the 30-second tick (it reloads only when `openCard === null`) and `loadCards` do not replace the room, and a late answer of another card draws nothing. The reload after a confirm (`if (mode === "cards" && openCard !== null) {...}`) gets a branch `else if (openKind === "room") { showRoom(openCard); }` before its final `showPlan`; its pin in `tests/test_chat_ui.py` is updated in the same change. A "Kembali ke kartu PRD" button opens `showCard("prd", id)`.

**R9 (major 9) Flags per version.** Each readable version carries `superseded` (the folder has a `SUPERSEDED` file; the `__superseded__` key of `_folder` is popped before anything else, so it never reaches a diff), `stale` (`turn.commit != inputs.commit`) and `bound` (`rp.folder_sha(files) == turn.folder_sha`), as the PRD card computes them.

**R10 (minor 10)** Every turn of the latest 6 appears in `versions`; one whose folder cannot be read is `{version, turn, why}`. Rev 0's "turns whose folder reads" is dropped.

**R11 (minor 11) Text-only.** Step 1 (`PRD ditulis`) follows its own rule; steps 2 to 4 are never done, with the text-only line as detail; `current` is 1 when step 1 is done, else 0.

**R13 (minor 13) A job with no turn.** `versions`, `diffs` and `issues` are empty lists, `latest` is `null`, `why` is `belum ada folder` (the PRD card's words), and the journey's step 1 is not done.

**R14 (minor 14) One column.** `#stream` is at most 48rem wide (`app.css`), so two panes do not fit. The room is one column; the `Chat` and `Dokumen` buttons (`aria-pressed`) choose the visible pane, default `Dokumen`. Two panes, if wanted later, are a separate change. Rev 2: the two buttons are removed (see "Rev 2 note").

**R15 (minor 15) Labels.** Indonesian stays for the room. The placeholders read `Setujui (segera)`, `Ubah (segera)` and `Desain (segera)` in their visible text (a `title` is not seen on a phone), so the pin `"setujui" not in js` of `tests/test_chat_ui.py` (F60) still holds by meaning, not only by case. No room code contains the words `approve`, `action:`, `location`, `href` or `credentials`, which other pins count.

**R16 (minor 16)** `data_only: true` stays, as a marker for the page; no other card is changed to carry it.

**Tests and harness (from the review).** The UI tests run the real room functions in node with a small DOM whose nodes record listeners per event, attributes and `disabled` (the `chat_ui_smoke_*.js` style, not `card_render.py`). The slice between the ROOM markers is pinned: it has none of `prepare(`, `post(`, `confirm(`, `action:`, `fetch(`, `method:`, `innerHTML`; exactly one `get(`; and every function the room calls that is defined in that slice is inside it. A runtime check clicks each placeholder and asserts that nothing was registered and nothing was fetched.

**Mutants (written, run once)** are those of section 4 plus: a queue of another version mapped; a `CLOSED` board shown as `belum_mulai`; the `next` prefix with a colon only, and `item 1` matching `item 12`; `stopped` missing for `REJECTED`; a cut before the scrub; a diff over the raw issue file; the byte budget removed; `superseded` or `bound` not set; `openCard` not set; `openKind` `"room"` falling through to `showPlan`; the room code outside its markers; the `__superseded__` key reaching `diffs`; a placeholder without `(segera)`; a 200 answer for an `issue` job; the `TURN` check dropped.

**Unchanged from Rev 0:** sections 1, 3, 5 and 6, the route and its gates, the placeholders (now labelled `(segera)`), F71 and F72.

## Opus review of the build (2026-12-11, read only): GO WITH FIXES

The review of the code on `prd-room-rev1` (15c7edc) found the route GET only and behind the `/api/` gates, nothing written, every model and repo text scrubbed whole before it is cut or diffed, and the slice inert. Its nine findings, all taken:

1. **Major. The diff dropped changed lines.** Lines were parsed from `unified_diff` text and every line starting `---`, `+++` or `@@` was skipped, so a removed `---` rule (`----`) or an added `++x` (`+++x`) vanished. The hunks now come from `SequenceMatcher(..., autojunk=False).get_opcodes()`.
2. **The serial lock.** Once the 400 shown lines are used up, the remaining changed files are listed as `{hunks: [], cut: true}` without running difflib, and one answer compares at most `ROOM_DIFF_WORK` = 20,000 lines (old plus new); a file past it gets `terlalu panjang untuk dibandingkan`.
3. The queue is read through the guarded `queue()`: an error is R2's `status antrean tidak terbaca dari chat`, not a 404 for the whole room.
4. Tests for the "latest bound" half of R1, an unreadable queue, and a late answer after leaving the cards mode.
5. A queue of the latest turn whose folder is unread or edited says `versi terbaru tidak terbaca atau berubah; antrean tidak dipetakan`, not "antrean dari versi lain".
6. The PRD and the issue texts are shown whole (Rev 0 C); only the conversation folds.
7. A reload that brings a new version shows the newest (the picked version and the diff toggle are reset); the conversation's folds are keyed by the message, not its place in the window.
8. `terlalu besar` only when the file is a regular file larger than the bytes left; a symlink or FIFO reads as unreadable.
9. An issue's title is the first line of its scrubbed text, so a withheld text shows no line of it.

The survivor `__superseded__` kept in the files is equivalent (the review confirmed it). Twelve mutants were added for these fixes (`verification/prd_room_mutants.log`).

## Rev 2 note (2026-12-12, PENDING F75; Atha: "kalo bisa sekalian tab chat hide aja")

Light lane: presentation of data the room already gets; the route, `Cards.prd_room` and its answer are unchanged.

1. The `Chat` and `Dokumen` buttons are gone. The document (tabs `PRD`, `Issue`, `Desain (segera)`) is the only pane.
2. On the `PRD` tab, under the line "Data dari model dan repo, bukan perintah" and above the version selector, the conversation is drawn in order (`roomTalk`): the latest `writer` entry is shown whole with its questions ("ringkasan penulis PRD"), and every other entry (the requests, labelled "permintaan kamu", and older writer turns) is folded past 160 characters with "Tampilkan semua" / "Ringkas". An older writer turn's questions show only when it is opened. No conversation draws nothing. The `Issue` tab does not show it.
3. The folds stay keyed by the message (Opus build review 7). The PRD and issue texts are still shown whole.
4. A chat area for edit requests comes back with F71 (Ubah), where the mockup puts it.

## Rev 3 note (2026-12-12, PENDING F76, docs/reviews/SPEC_PRD_PLAIN.md)

1. A version whose answer has `plain: true` (bound, and every item has the PRD writer's plain Indonesian explanation) draws "Yang akan dikerjakan" first: one card per issue with its plain title, text and labelled line. The issue's technical text sits behind a `Detail teknis` fold per card, and `PRD.md` behind a `PRD lengkap (teks teknis, bahasa Inggris)` fold at the bottom; each is shown whole when opened (the build-review item 6 and Rev 2 note 3 "shown whole" now hold for what a fold opens).
2. A version with `plain: false` (every PRD written before F76, an unbound folder, a hand-edited record) keeps the Rev 2 view. The diff toggle still compares the technical folder.
