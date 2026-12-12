# SPEC_PRD_ROOM_F71: "Setujui PRD" and "Ubah" in the PRD room; the PRD writer's buttons leave the foreman's steps (Rev 1, 2026-12-12)

Status: Rev 1 (Rev 0 + the Opus review; "Rev 1 changes" at the end win over the text above), strict lane (the page gets two doors to actions that spend money: the plan's acceptance with the queue's money, and a writer turn). Author: Claude. Opus review before the build.
Decision: Atha 2026-12-12 ("Sambil kerjain f71 bisa bro dan sembunyiin tombol2 prd writer dari foreman?"; on the question where the writer's questions are answered: "Ok, pindah ke ruang", with one line in the foreman's step so a question is not missed).
Closes PENDING_PRIORITAS F71. Builds on SPEC_PRD_ROOM (Rev 1 and its Rev 2 note, F75) and F74; that file is not edited here (another change owns it), this file is the room's next revision for these two buttons and wins over SPEC_PRD_ROOM 2D and the room-slice pins where they differ.

## 1. Why

Today the PRD writer's step in the foreman's topic carries the plan's decisions: an answer box with "Prepare reply" (`prd_reply`), "Accept plan" (`plan_accept`: `prd_approve` + `queue go` + the first `queue_step`), "Open the plan card" and "Buka Ruang PRD". The room, where the PRD and its issues are actually readable, has only disabled placeholders `Setujui (segera)` and `Ubah (segera)`. Atha reads the PRD in the room and then has to go back to the chat to answer or accept it. The writer's questions usually need the PRD open to be answered, so answering belongs in the room too.

## 2. What is built (page only; `router/chat_static/app.js`, `app.css` if needed, `STATIC_SHA256` repinned)

**A. No server change.** `POST_ROUTES`, `prepare`, `confirm`, `build_prd_reply`, `chat_accept.py` (`plan_accept`, its `state`, its builders and its three commands), the daily cap, `/api/prd-room/<id>`, `Cards.prd_room` and every answer are unchanged. The room reaches the two actions only through page functions that already exist and already go through prepare and a confirm bound to the card: `acceptButton`/`buildAcceptPanel` (SPEC_ACCEPT_PLAN Rev 1, F60) and `issueReplyBox` (F48, the `prd_reply` body `{action, job, message}`). No new body, no new action name, no new field: `JS.count("action:") == 33` stays.

**B. "Setujui PRD" in the room's header.** `acceptButton` is changed from `acceptButton(st)` to `acceptButton(job, label)` (same body: it toggles a panel under its own row, reads `GET /api/approve/prd/<job>` for the server's `accept` state, and `buildAcceptPanel` draws what the server allows: the `plan_accept` panel with its tick, reason and auto-next, or the readers' card `examples_read_run`, or the concerns' `examples_accept`, or the server's reason when nothing may run). The room calls `acceptButton(id, "Setujui PRD")` and puts it in the header's button row in place of the placeholder, shown only when all hold (the same facts the foreman used, read from the room's answer):
- `d.job.text_only` is not true (a PRD about Argus has no plan to accept);
- `d.job.state === "AWAITING_HUMAN"`;
- the room's chosen queue is not running: `d.queue` is `null`, or its `state` is not one of `WAITING`, `STOPPED`, `DONE`.
The server stays the judge: a queue of another version, a `CLOSED` queue, missing readings or a cap are answered by `accept.state` and shown as text in the panel, as in the foreman today. A redraw of the room (tabs, folds, version) keeps an open panel and what was typed in it: the panel lives in `acceptPanels[job]` and `drawRoom` puts it back under the header row when it exists. Pressing the button again closes it. After the card is confirmed, the existing reload (`openKind === "room"` → `showRoom(openCard)`, SPEC_PRD_ROOM R8) reads the room again.

**C. "Ubah": one box on the PRD tab.** The `Chat` tab does not come back (Atha chose the room for answering; F75 put the conversation on top of the `PRD` tab). Under the conversation (`roomTalk`) and above the version selector, when `d.job.state` is `AWAITING_HUMAN` or `WRITE_FAILED` (`prd_job.REPLYABLE`), the room shows `issueReplyBox(id, [], "prd_reply", opts)` with Indonesian labels: a heading line "Jawab penulis PRD atau minta ubah", the placeholder "Tulis jawaban atau apa yang mau diubah", the button "Siapkan balasan", and the line "Penulis PRD menulis ulang PRD (satu giliran, ada biaya kecil). Persetujuan PRD lama tidak berlaku lagi." The body is the existing one, `{action: "prd_reply", job, message}` with `message` exactly the box's value; the card shows the message, the turn cap and the money before anything runs. `issueReplyBox` takes an optional fourth argument `opts` (`{label, placeholder, aria}`); without it the foreman's issue writer box is unchanged. The box is kept across redraws in `room.reply` keyed by `id|state` (so a tab switch or a fold does not lose the text, and a new state gives a fresh box). The box is drawn even when no version is readable (a `WRITE_FAILED` job with no folder can still be answered).

**D. "Ubah" buttons on the issues.** Each issue card on the `PRD` tab and each card on the `Issue` tab gets a live button "Ubah" when the box of C is shown (otherwise none). It sends nothing: it switches to the `PRD` tab, and when the box is empty writes `Issue N: ` (the issue's number from the answer, an integer; never model text) at its start, redraws, and focuses the box. The person types the rest; the send button stays disabled while the box holds only whitespace or only `Issue N:` (an `^Issue \d+:$` test after trim), so a prefix alone is never prepared. The PRD-level `Ubah` placeholder above the issues is dropped (the box is right above it). The `Desain (segera)` tab stays a disabled placeholder (F72).

**E. The foreman's steps (`topicStepsBox`).** For a step `kind === "prd"`, and for a step `kind === "queue"` with `act === "plan"` (a queue made but not yet released, whose money was released from the plan):
- no "Accept plan" button, no answer box, no "Prepare reply", no "Open the plan card";
- one row with "Buka Ruang PRD" (the room of `st.job` for the PRD step, of `st.prd` for the queue step; F74's `openRoomButton`, which only switches mode and opens the room);
- a line beside it in the same row, only when it applies: "Penulis PRD bertanya, jawab di Ruang PRD." when the step's `writer.questions` is not empty; else "Setujui atau minta ubah di Ruang PRD." when `act === "plan"`. The writer's own words (`writer.say`, `writer.questions`) stay shown above it as now (text only).
The queue steps with `act === "queue"` (its "Open the queue card"), the queue's next button (F65: "Start issue N", "Accept draft of issue N"), the install box and every issue-writer step are unchanged. `acceptPanels` is no longer touched by `topicStepsBox` (no accept button there any more), and the reply boxes it keeps are the issue writer's only. The PRD card (`showCard("prd")`, its reply box) and the plan card (`showPlan`, "Make queue (no money)", "Run queue") keep their buttons: the Queue menu path is unchanged.

**F. What the foreman says.** `docs/CHAT_CAPABILITIES.md` (hash-locked) is unchanged: the foreman proposes none of these routes, and the room is reached by the step's button. No new sentence is added to the server's step text (`chat_steps.py`), so no server test changes; the two lines of E are the page's own fixed text.

## 3. Not changed

Everything in 2A; the room's GET and its single `get(` inside the ROOM slice; the modes and `setChrome`; CSP and Trusted Types; the T2 block's bans (`post(`, `fetch(`, `method:`, `innerHTML`); the PRD card and the plan card; `chat_steps.py`; `CHAT_CAPABILITIES.md`; the model text in the room stays plain text (SPEC_PRD_ROOM C, SPEC_CHAT_APP C3).

## 4. The room slice, re-pinned

The ROOM slice still has none of `prepare(`, `post(`, `confirm(`, `action:`, `fetch(`, `method:`, `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `eval(`, `new Function`, `document.write`, storage, `href`, `location`, `credentials`, `approve`, `Approve`, `setInterval`, `setTimeout`, and exactly one `get(`. What changes: it now calls exactly two functions defined outside it that act, `acceptButton(` once and `issueReplyBox(` once (a test pins the names and the counts, so a third door is a failing test), and `roomSoon(` is called only for `Desain`. Outside the slice, `acceptButton(` is called only from the slice (the foreman no longer calls it), and `issueReplyBox(` keeps its issue-writer call.

## 5. Tests (each fails on the old code)

`tests/test_prd_room_ui.py` and `tests/chat_ui_smoke_room.js` (the room on its tiny DOM; `acceptButton`, `buildAcceptPanel`, `issueReplyBox` grabbed from `app.js` with `prepare` and `get` recorded):
1. An `AWAITING_HUMAN` PRD with no queue: one "Setujui PRD" button; pressing it reads `/api/approve/prd/<id>` once, draws the panel from an `accept` of `plan_accept`, and its "Prepare the card" sends exactly `{action: "plan_accept", job, auto_next: "1"}`; pressing "Setujui PRD" again closes the panel. Nothing is prepared before the panel's own button.
2. No "Setujui PRD" for: `text_only`; a state other than `AWAITING_HUMAN` (`WRITING`, `WRITE_FAILED`); a queue in `WAITING`, `STOPPED` or `DONE`. Shown for a `PENDING` queue.
3. The reply box: shown for `AWAITING_HUMAN` and `WRITE_FAILED` (also with no version), absent for `WRITING`; disabled until text is typed; sends exactly `{action: "prd_reply", job, message}` with the typed text; Indonesian labels; kept (same node, same text) across a tab switch and a fold; a new state gives a new box.
4. "Ubah" on issue 2 (PRD tab and Issue tab): switches to the PRD tab, the box reads `Issue 2: `, the button stays disabled with only the prefix, is enabled after more text, nothing is prepared by the Ubah press itself; a box that already holds text is not changed by Ubah. No "Ubah" when the box is not shown.
5. The panel survives a redraw: open it, type a reason, switch tabs: the same panel node with the same text is under the header.
6. Placeholders: only `Desain (segera)` remains, disabled, no listener; clicking it sends nothing.
7. The slice pins of section 4.

`tests/test_chat_manager_ui.py` and `tests/chat_ui_smoke_manager.js` (the foreman's steps):
8. A PRD step at the plan with a question: no textarea, no "Prepare reply", no "Accept plan", no "Open the plan card"; one row "Buka Ruang PRD" with "Penulis PRD bertanya, jawab di Ruang PRD."; the writer's words are still shown. Without a question: the line "Setujui atau minta ubah di Ruang PRD.". A PENDING queue step: "Buka Ruang PRD" opening the room of its PRD, no accept, no plan link. A WAITING queue step keeps "Open the queue card"; F65's next button stays; an issue writer step keeps its box and "Prepare reply".
9. Pins updated in the same change, each with its reason: `test_chat_ui.py` (`"Accept plan"` count and the `el("button", "go", ...)` pin: the label is now an argument), `test_chat_manager_ui.py` (`prdLinks`, the F54/F74 room button pins, the `prd_reply` body from the topic: it now comes from the room), `test_prd_room_ui.py` (the three doors of `showRoom` unchanged; the placeholders list).
10. `STATIC_SHA256` equals the files.

Mutants (written, run once): Setujui shown for `text_only`; for a running queue; the panel prepared without its own button (accept on the first press); the reply box shown for `WRITING`; the prefix alone enabled; Ubah preparing by itself; Ubah writing model text (the title) instead of the number; Ubah overwriting typed text; the box not kept across a redraw; the panel not put back after a redraw; the foreman still showing "Accept plan" for a PRD step; the question line shown without a question; the queue PENDING step without the room button; `roomSoon("Setujui")` left in; a third outside function called from the slice.

## 6. Risks and what is not claimed

- Moving the answer box away from the chat means a question of the writer is seen in the foreman's step (its words stay there) but answered one tap away; the line of E names where.
- The page's conditions for showing "Setujui PRD" can lag the files by one refresh (the room does not poll); the server re-checks at prepare and at confirm, so a stale button costs one refused panel, never an action.
- Not claimed: that answering from the room is easier (Atha judges after use); anything about the plain-language PRD tab (another change).
- Overlap: another change edits the room's PRD tab rendering in the same slice; whichever merges second rebases.

## 7. Cost

About 80 changed lines in `app.js`, about 25 tests, a repin, one chat restart after the merge. Strict lane: this spec, Opus review, build, mutants once, `precheck`, Opus build review, draft PR; `verify_at` on Atha's VM before the merge.

## Rev 1 changes (binding; Opus review of Rev 0, 2026-12-12: GO WITH FIXES, 5 major and 6 minor, each checked against the code before it was taken)

**R1 (major 1) The prefix is written in one place, from a number only.** `issueReplyBox(job, extra, action, opts)`: when `opts` is given the returned box carries `box.prefill(n)`, which does nothing unless `Number.isInteger(n) && n >= 1`, writes `ta.value = "Issue " + n + ": ";` only when the box is empty after trim, re-runs the enable check (setting `.value` fires no `input` event) and focuses the box when it can. With `opts`, the send button is disabled while the trimmed text is empty or matches `^Issue \d+:$`; without `opts` the old rule (empty only) holds. The pin of `tests/test_chat_apply_reply.py` ("the page never fills the reply ... from model or foreman text") is amended to allow exactly that one assignment and no other; SPEC_CHAT_APPLY_REPLY's rule still holds by meaning (the number is the server's issue index, `cards.py`, never model text; the card shows the whole message before the confirm).

**R2 (major 2) An explicit pin for the live approval label.** `tests/test_chat_ui.py`'s `"setujui" not in js` stays (no lowercase use), and a new pin says `"Setujui PRD"` appears exactly once in `app.js`, inside the ROOM slice, as `acceptButton(id, "Setujui PRD")`; `"Accept plan"` appears nowhere (the label is an argument now).

**R3 (major 3) No reply where the server always refuses.** `build_prd_reply` runs `_repo_state` (`rq.validate_new`): an unfinished queue on the repository (or a DONE one, whose HEAD moved) refuses every reply of a PRD that is not text-only. So the reply box and the `Ubah` buttons show only when the job is `REPLYABLE` AND (`d.job.text_only` OR `d.queue` is `null`). Otherwise, for a `REPLYABLE` job, the room shows one line: "PRD ini sudah punya antrean: untuk mengubahnya antrean harus ditutup dulu." (A queue of another PRD on the same repository still refuses at prepare; the panel shows the server's reason.) The PENDING queue step's line in the foreman names Setujui only (R6).

**R4 (major 4) The accept panel's lifetime.** `drawRoom` puts `acceptPanels[id]` back under the header row only when it draws the "Setujui PRD" button, and deletes it otherwise. `showRoom` deletes it when `job.state`, `queue.id` or `queue.state` differ from the previous answer of the same room. A reload after a confirm from the room (`showRoom(openCard, true)`, the second argument "fresh") drops the panel and the kept reply box (R10) before reading again.

**R5 (major 5) Pins the spec forgot, updated with their reasons:** `tests/test_chat_ui_node.py` (F61's `running[...]` lines: the foreman offers no accept button any more, so no `running` map); `tests/test_chat_manager_ui.py` (the plan/queue link row: it is now the queue link only, `act === "queue"`; `var roomId` covers a PENDING queue step; the room button's count); `tests/test_chat_apply_reply.py` (R1). `running`, `keepAccept` and `accBtn` leave `topicStepsBox`.

**R6 (minor 6) The foreman's line, in this order:** the step has questions → "Penulis PRD bertanya, jawab di Ruang PRD."; a PRD step in `WRITE_FAILED` → "Penulis PRD gagal menulis; balas di Ruang PRD untuk mencoba lagi."; a PRD step with `act === "plan"` (`AWAITING_HUMAN`) → "Setujui atau minta ubah di Ruang PRD."; a queue step with `act === "plan"` → "Setujui di Ruang PRD."; another PRD step whose writer `can_reply` and that has no queue step in the list (a text-only PRD) → "Jawab atau minta ubah di Ruang PRD."; else no line.

**R7 (minor 7) Ubah only on the newest readable version.** On the `PRD` tab the issue `Ubah` buttons show only when the shown version is `d.latest`, has no `why`, and the diff view is off. The `Issue` tab's cards come from the latest version already.

**R8 (minor 8) A lost confirm answer reloads the room too.** In `renderCard`'s "status unknown" path: the `applies` branch gets `else if (openKind === "room") { showRoom(openCard); }`, and `plan_accept` reloads the room in the cards mode as it reloads the steps in the manager mode. The Started texts that named only the plan card name the room too ("on the plan card and in the PRD room"; "press the accept button again (Setujui PRD in the PRD room)").

**R9 (minor 9) The numbers stay one tap away.** Beside "Setujui PRD" the room shows "Kartu rencana (angka)" (`showPlan(id)`), so the readers' notes that the concerns panel asks to read are reachable, and the foreman's lost plan link for a PENDING queue has its place in the room.

**R10 (minor 10)** After a confirm from the room the kept reply box is dropped (R4), so the sent text does not come back with a second prepare one tap away.

**R11 (minor 11)** The slice's count of `acceptButton(` excludes the definition (which is outside the slice). Test 2 adds a queue whose `state` is `null` (shown: the server judges) and a PENDING queue with `same_version: false` (shown: the server judges). When every linked queue is `CLOSED` the room's `queue` is `null` and "Setujui PRD" shows, where F61 hid the foreman's button; the server allows it (a closed queue is not an unfinished one), so the room follows the server, not the old foreman condition. Mutants added: the box shown with a queue; the panel put back while the button is hidden; `Ubah` on an older version; the `"Setujui PRD"` pin removed; `prefill` taking a non-integer; the fresh reload keeping the reply box.

The outside calls of `showRoom` become five (the confirm reload, the lost-answer reloads for `applies` and `plan_accept`, the PRD card's button, F74's button); the pin lists them.

## Build notes (Rev 1, found while building)

- **No focus move.** D and R1 said the box is focused after Ubah. `tests/test_chat_ui.py` pins that only the topics drawer ever calls `.focus(` (so nothing can put a keyboard's Enter on a Confirm). The build keeps that pin: Ubah switches to the PRD tab and starts the empty box with `Issue N: `, and the person taps the box themselves.
- **The F61 pin moves to the room.** `tests/test_chat_ui_node.py` pinned the topic's `running[...]` check; with no accept button on a step, it now pins `roomCanAccept` (no Setujui PRD while the linked queue is WAITING, STOPPED or DONE) and that `acceptButton(` has one caller.
- **Foreman pins.** `tests/test_chat_manager_ui.py` and its smoke now pin: no reply box, no "Prepare reply", "Accept plan" or plan-card link on a PRD or PENDING queue step; one room button each, with the R6 line; a WAITING or STOPPED queue keeps "Open the queue card" and the F65 button.

## Opus build review (2026-12-12): GO WITH FIXES, 6 minor, all taken

1. The foreman's question line is not shown for a PRD that has a queue (the room has no box then); the smoke's PRD step is now `act: null`, as the server gives it once a queue exists.
2. `roomFacts` and the reply box's key include `d.latest`: a new version lets go of an open panel and of the typed text.
3. Ubah from the Issue tab goes back to the newest version and out of the diff view (the board's numbers are the newest's).
4. The box shows the two lines of C ("Jawab penulis PRD atau minta ubah" and the cost line); "Persetujuan PRD lama tidak berlaku lagi." is left out for a text-only plan (it has no approval). `opts.button` names the button ("Siapkan balasan").
5. Comments brought up to date (the slice header, `roomCanAccept`, `issueReplyBox`'s opts, the extra buttons).
6. Tests added: no Ubah in the diff view or on an unreadable newest version; the board's Ubah resets the version; a new version drops the panel and box; the box's lines. Mutants 35/35 (`verification/prd_room_f71_mutants.log`).

## Stacked on F76 (2026-12-12, Atha: "Ok, rebase dulu")

The branch is rebased onto `prd-plain-f76` (PR #998, SPEC_PRD_PLAIN). Where the room shows a plain version, each plain card carries the live `Ubah` (newest version, `roomCanReply`, the same `roomUbah(it.n)`), and the `PRD lengkap` fold has none, as the plain view of the technical PRD has no PRD-level Ubah either (F71 dropped it). SPEC_PRD_PLAIN's placeholder count (9: five `roomSoon("Ubah")`) is replaced by F71's: `roomSoon` is used for `Desain` only. The slice's outside-call pin lists `fill`, the callback parameter of F76's `roomFold`. Mutants: F71 37/37 on the stack; F76's page mutants M10-M16 7/7.
