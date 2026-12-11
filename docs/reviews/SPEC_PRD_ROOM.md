# SPEC_PRD_ROOM: "Ruang PRD", a read-only page for one PRD job (Rev 0, 2026-12-11)

Status: Rev 0, strict lane (a new GET route of the chat server and a change of the pinned static page). Author: Claude. Decision: Atha 2026-12-11 ("Nah gini keren bro" about the mockup https://claude.ai/artifact/UARKDdFXQ9bDsTkDiT3cgB; "Issue 4-5 buat placeholder nya aja dulu. Tulis spek dan minta review opus lalu kerjakan").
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
- At 861 px and wider two panes (conversation on the left, document on the right); below it two buttons `Chat` and `Dokumen` choose the visible pane (`aria-selected`); default `Dokumen`.
- The conversation: entries in order, a human entry on the right; a text of more than 300 characters is folded with a button "Tampilkan semua" that toggles to "Ringkas".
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
7. The room draws four journey steps with the current one marked; a 450-character message is folded and "Tampilkan semua" shows all of it; `Chat` and `Dokumen` switch the visible pane; the `Issue` tab places cards in the right column with `waiting_for`; the version selector and the diff toggle draw `+` and `−` lines.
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
