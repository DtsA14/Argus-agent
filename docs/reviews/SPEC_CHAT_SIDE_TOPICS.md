# SPEC_CHAT_SIDE_TOPICS (2026-12-06): topics in a side panel, with rename and archive

Atha's request (2026-12-06, a screenshot of the Claude app's drawer): "topic mau gw pindahin ke side panel lagi ... mirip gini style dan konsepnya ... Topic bisa di-rename dan dihapus/archive".
Atha's two decisions (asked 2026-12-06): (1) "delete" is ARCHIVE only (hidden, recoverable, nothing removed from disk); (2) rename and archive are ONE TAP, no Prepare/Confirm card.
Strict lane: the page is pinned (STATIC_SHA256), and two new POST routes write a file. Order: this spec, an Opus read-only review, build, mutants once, precheck, verify_at, WebKit check, merge.

## 1. What changes for the person (the scenario)

1. A round button at the top left of the header (three lines) opens a drawer from the left (the Claude app's pattern). A backdrop, Escape, picking a topic, or the close button closes it.
2. The drawer, top to bottom: the title "Argus"; a search field (filters the shown titles on the page, nothing is sent); the label "Recents"; one row per topic that is not archived, newest first (title, then one small line: Open / Ended: continue / State unknown, and the time); the label "More" with "Archived (n)" that unfolds the archived rows; at the bottom a dark pill "New topic".
3. Each row has a "..." button. It opens a small menu: **Rename**, **Archive** (an archived row's menu says **Restore**). Rename turns the title into a text box in place: Enter saves, Escape cancels, an empty text restores the title the harness derived. Archive and Restore act at once; the row moves between the lists.
4. The bottom navigation loses the Topics tab: Chat | Jobs | Cost. The old Topics page is removed.
5. The topic open in the chat is the one whose row is marked (aria-current). Archiving the open topic leaves the chat on the "New topic" view; it never deletes or stops anything (a running foreman turn keeps running).
6. The foreman screen's heading shows the renamed title.

## 2. The store (one new file, owned by the chat)

`<chat state dir>/topic_meta.json`: `{"v": 1, "topics": {"<topic id>": {"title": "<text>" | absent, "archived": true | absent}}}`. A topic id is the id of the topic's root session (`topics()[i].id`, a UI_ID).
- The session `job.json` files are never touched: the harness's records stay as the harness wrote them. The rename and the archive flag live only here.
- Write: read, change one entry, write `topic_meta.json.part` (mode 0600), fsync, `os.replace`. Under a lock in the chat process (the server is single threaded per request; the lock guards a second process by `fcntl.flock` on a `.lock` file).
- Read never raises: a missing file is empty; an unreadable, non-object, wrong-version or oversized (> 256 KB) file is treated as empty AND a write is refused with 503 "the topic notes cannot be read" (a write over a damaged file would destroy what is there). A key that is not a UI_ID, a title that is not a string or fails the title rules, an `archived` that is not exactly `true`, are ignored one by one.
- Bounds (labelled): at most 200 entries (SAFETY: a refusal 409 "too many renamed or archived topics" when a new id would pass it; an entry with neither field is removed on write so the count is what is in use); a title is 1 to 80 characters after the same normalisation the chat uses for text (BOOKKEEPING: the drawer is narrow; 80 is a guess).
- A title passes `normalize`, `text_problem` and `scrub(title) == title` (no key-like string, no invisible characters, no control characters, no newline), the same rules as the New topic title; a refusal says which.

## 3. The two routes (the only new writes)

`POST /api/topics/rename` body exactly `{"topic": id, "title": str}`; `POST /api/topics/archive` body exactly `{"topic": id, "archived": true|false}` (a JSON boolean; `"true"` is refused).
- Every gate of `_post` first (Host, Origin, Sec-Fetch-Site, Content-Type, Content-Length, strict JSON); `POST_ROUTES` gains the two paths; any other path stays a 405.
- The topic must be in a FRESH `topics()` read (not the cache): `404 "no such topic"` otherwise. The id is also checked against UI_ID before any lookup.
- Rename with an empty (after normalisation) title removes the title override. Rename to the title it already has, and archive to the state it already has, are accepted and change nothing (200, `changed: false`), so a double tap is harmless.
- ONE audit line BEFORE the write (`attempt`) and one after (`ok`), with action `topic_rename` / `topic_archive`, the topic id, and for a rename only the title's length and sha256 (never the text), as the redraft note does. If the first line cannot be written, nothing is written (503 "the audit could not be written").
- Answer: `{"topic": id, "title": <the title now shown>, "archived": bool, "changed": bool}`. After a write the topics cache is dropped.
- No money, no job, no spawn, no key. These two routes never call the CLI.
- AGENTS.md's rule that a new capability enters with "a gate or a confirmation card" is amended by one sentence: the two topic-note routes are display bookkeeping that Atha allowed as one tap; their gate is the request gates above, the audit line, the bounds, and that they change no record of the harness.

## 4. `GET /api/topics` and the foreman view

- Each row gains `archived` (bool). The title of a row is the override when there is one, else the derived title as now. The list is still newest first and still capped at TOPICS_MAX (50), archived rows included (a topic archived long ago may fall off; Restore is only for the newest 50, a stated limit).
- `read_manager` (the session view) shows the same title for the topic its session belongs to (it resolves the topic root through the chain it already walks).
- The page's automatic pick ("the newest topic with an open session") skips archived topics. Opening an archived topic by Restore then tapping it works as for any topic.

## 5. The page

- index.html: remove the Topics tab and `#topics-page`; add `#side-open` in the header, `#side` (an `aside`, role "dialog", aria-modal "true", aria-label "Topics", hidden), `#side-backdrop`. app.css: the drawer from the left (86vw up to 20rem), a backdrop, a transition that is off under `prefers-reduced-motion`, rows at least 2.75rem high, the dark "New topic" pill at the bottom.
- app.js: the drawer replaces `drawTopics` and the Topics page. Focus goes to the close button on open and back to `#side-open` on close; Tab stays inside while it is open; Escape closes. A rename box has an aria-label "Rename topic"; the menu buttons have aria-labels with the title. Every text comes in with `textContent` (no innerHTML). The page never writes `ta.value =` (an existing test bans it).
- A failed save shows the server's refusal sentence in the drawer under the row and leaves the old title; nothing is applied optimistically.
- Archive and Rename do not use `prepare` or `confirm` and have no card.

## 6. Tests

- Store: missing, damaged, wrong version, oversized, bad entries ignored one by one, a write over a damaged file refused 503, atomic write (no `.part` left, mode 0600), an entry with neither field removed, the 200-entry limit, a double write the same, two writers do not lose each other's entry.
- Routes: each gate refuses (host, origin, cross-site, type, length, extra key, wrong type, `"true"` as a string), unknown topic 404, a topic id of a non-root session 404, rename empty clears, rename a key-like string refused, an invisible character refused, 80 and 81 characters, archive twice (`changed: false`), the audit line comes first and a failed audit writes nothing, the audit holds the title's sha and length and never the text, the topics cache is dropped, no CLI call (a spawner that fails the test if called).
- Merge: `GET /api/topics` shows the title and `archived`; `read_manager` shows the title; the automatic pick skips an archived topic (page logic, tested by a pin on the text and by the browser run).
- Page pins: no Topics tab, the three tabs, the drawer markup and labels, `textContent` only, no `prepare`/`confirm` near rename or archive, the two POST bodies exactly as in section 3, the old `drawTopics` and `topics-page` gone.
- Existing tests that pin the old Topics tab, the tab order, the app.js and index.html text are amended; each amendment is named in the PR.
- A real browser run (WebKit 26 and Chromium, a scratch chat server on a free port with a copy of real-shaped topics): open and close the drawer by button, backdrop and Escape; rename (Enter, Escape, empty); archive then restore; the open topic archived; a refusal shown; focus order; the phone width 390 px with no horizontal scroll.

## 7. Not in this spec

Real deletion of a topic or its sessions (Atha chose archive only). Reordering, pinning, folders. Search across the conversation text. A drawer on the Jobs and Cost pages (the drawer is reachable from the header on every page). A confirmation card for rename or archive.

## 8. Mutants (the reviewer extends the list; it is run once after the review)

Drop the fresh-read check (use the cache); accept a non-boolean `archived`; skip the extra-key check; write before the audit line; ignore a failed audit; log the title text; accept a title over 80 or with an invisible character; let a damaged file be overwritten; skip the lock; skip `os.replace` (write in place); keep the cache after a write; show archived rows in Recents; the automatic pick takes an archived topic; `read_manager` ignores the override; the Topics tab still present; `innerHTML` used for a title; the drawer without Escape or without the backdrop; Restore sends `archived: true`.

## Rev 1 (2026-12-06, after the Opus review: GO WITH CHANGES, sixteen edits, no redesign). This section wins over the text above.

1. **Title rules** are the New topic rules: `normalize`, then `mr.title_problem` (1 to **60** characters, no control, format or separator character), then `scrub(t) == t`. The 80 above is wrong; the limit is 60 (the page's input has `maxLength` 60). `text_problem` is not used.
2. **Concurrency.** The server is `ThreadingMixIn` but every handler runs under `_SERIAL`. The `flock` stays because two chat processes (8711 and a test server) can share one state directory.
3. **Write order, all under the flock:** read again (a damaged file is checked again), change the entry, open `topic_meta.json.part` with `O_WRONLY|O_CREAT|O_TRUNC|O_NOFOLLOW` and mode 0600 plus `fchmod` 0600, write, fsync the file, `os.replace`, fsync the directory. Reads use `O_NOFOLLOW` and read at most 256 KB + 1 bytes (a longer file is damaged). `json.loads` errors include `RecursionError`: catch it. `"v"` must be an `int` that is not a `bool` and equals 1. Entries ignored on read are dropped on the next write. On a write, entries whose id has no job directory are pruned (so the 200-entry limit does not end in a permanent 409); the limit stays as a safety bound.
4. **Path** is `self.state / "topic_meta.json"`, resolved when called, never the module-level `STATE`.
5. **Dispatch.** `_post` has two new explicit branches (`topic_rename`, `topic_archive`); nothing falls through to `_confirm`.
6. **Audit.** The cheap refusals (form, UI_ID, no such topic, damaged file 503, title, 409) come BEFORE the `attempt` line, as `_manager_turn` does. `rec["topic"]` is set only after the UI_ID check (otherwise `"bad"`). `rec` never holds the title (the refusal and error paths dump `rec`): the rename line carries `title_chars` and `title_sha256`. `rec["executed"] = True` after the write. A `changed: false` request writes its audit lines and no file.
7. **No cache.** `topics()` and its cache are unchanged. The GET route merges the file on a COPY of the rows, reading the file at each GET. No invalidation exists to forget.
8. **Topic check** is `chain = self.topic_sessions(id, fresh=True)` with `chain and chain[0]["id"] == id` (one id walk, not a scan of 400 jobs; it also refuses a non-root session).
9. **read_manager** shows the override. The key is `sessions[0]["id"]` when the walk back stopped before TOPIC_WALK, else `inputs.topic.id`. The Continue card's "Topic" row (`_continuation`) shows the override too. Stated limit: a topic of more than 20 sessions keys on `inputs.topic.id`.
10. **Stated limits.** `topics()` scans the newest 400 foreman sessions and shows 50 topics: a topic that falls out of either is not in the drawer (an archived one cannot be restored from it) and an override of a root that fell out is lost when its continuation becomes the root. A damaged `topic_meta.json` makes writes refuse with 503; the way out is to move the file aside by hand (the refusal says so).
11. `ta.value =` is not banned for the rename box: its input is filled with the current title. The ban of that text is scoped to the redraft step.
12. **No redraw under the person's hands.** `loadManager` polls and calls the topics draw. The drawer is drawn when it opens and after a write; while it is open no poll redraws it, and a rename box or a row menu is never destroyed by a poll.
13. **Load order.** `#new-topic` stays the id of the pill (the load-time `addEventListener` line keeps working) and `#topics` stays the id of the list; `loadTopics` keeps working with the new markup. No line that runs at load may read an id that no longer exists.
14. **setMode** loses its `"topics"` branches. The automatic pick skips archived rows in BOTH the open-topic filter and the `rows[0]` fallback; when all are archived the New-topic view shows. Archiving `mgr.topic` calls `openNewTopic()`. An archived row is not opened by a tap; its only action is Restore.
15. **Drawer mechanics.** `#side` and `#side-backdrop` sit outside `<main>`; `main.inert` is set while the drawer is open. Closed means `hidden`; opening removes `hidden` and adds `.open` on the next frame; closing under reduced motion does not wait for `transitionend`. Escape inside the rename box cancels the rename only (`stopPropagation`); one `keydown` listener on `document` handles the rest. Opening the drawer closes the "..." menu. The old words `close-panel`, `open-panel`, `panel`, `scrim` stay out of the page; `function closePanel() {}` stays (a test pins it). The drawer has no `<a>` and no inline style attribute. A title equal to "Foreman" is refused.
16. **AGENTS.md** is amended in both places that name the confirmation-card rule (the first line and the "one exception" paragraph).
17. **Accessibility additions.** `aria-expanded` and `aria-controls` on `#side-open`; at most one row menu open (`aria-haspopup`, `aria-expanded`, Escape closes it); the "..." button at least 2.75rem square; `overscroll-behavior: contain` on the drawer list; the search field has `maxlength` and an `aria-label`; refusals go to an `aria-live` node in the drawer.
18. **Existing tests to amend** (reviewer's list): test_chat_ui.py (POST paths, tab order, `#topics-page`, setMode and closePanel pins), test_chat_nav.py (tab tuples, svg count, `>+<`), test_chat_ui_node.py and tests/chat_ui_smoke_topics.js, tests/chat_ui_smoke_manager.js (`drawTopics` stub), test_chat_manager_ui.py (the `loadTopics`→`loadManager` region, `dropInstall` in openTopic/openNewTopic), the STATIC_SHA256 test.

## Result (2026-12-06, as built)

Built as Rev 1 says: `router/topic_notes.py` (the store), `Actions.topics_view/topic_note_check/topic_note_apply/topic_title`, two routes in `router/chat.py`, the drawer in `index.html`/`app.js`/`app.css`, the Topics tab and page removed. Tests: `tests/test_chat_topic_notes.py` (53), `tests/test_chat_side_ui.py` (10), the drawer's node smoke in `tests/chat_ui_smoke_topics.js` (4 tests) and the pick cases in `chat_ui_smoke_manager.js`; the old pins amended in test_chat_ui.py, test_chat_nav.py, test_chat_ui_node.py, test_chat_manager_ui.py. Mutants (`verification/chat_side_topics_mutants.py`, 53): 52 killed; A1 survives (the topic check reads the chain with `fresh=True`; without it the cached chain is the same in practice, since a root never stops being a root inside the 5 s the chain is kept): equivalent, kept as written. A real browser run on a scratch chat server (WebKit 26 and Chromium, 390 px): 27 checks each pass. Two deviations from the text above: the rename box and the row menu are redrawn only by the person's own taps (a poll skips them, as item 12 says), and an archived topic's title is shown disabled (not tappable) under "Archived", as item 14 says.
Not proven: the drawer on a real phone's Safari with the on-screen keyboard (WebKit on a desktop emulation was used), and the 200-entry limit and the 50-topic cap with real data.
