# SPEC_FOREMAN_APPLY: Apply in the topic's chat (F47 phase E), Rev 0

Status: draft for review (2026-11-29). Lane: strict for the one server change (a new `act` value), light for the page; the decision rule is "no new authority": every control used here already exists in the Decisions install card.

## 1. The scenario

Atha's job `--top` reached REVIEW_READY by itself: the two patch readers ran after the agent (D2), one said `concerns`, one `ok`. In the topic the step says "The readers have read the patch: open it in Decisions, then apply it or not." He had to leave the chat, open Decisions, find the install card, read the patch, tick "I have read the patch", type a reason for the concern, press Prepare install, press Confirm. That is the last place where the single chat breaks.

Target for E: the same install card and the same Apply controls appear inside the topic, under the step, and nothing else changes. Taps: unchanged for Apply (tick, reason, Prepare install, Confirm) but no more screens.

## 2. What exists (read from the code)

- The install card is `GET /api/approve/code/<id>` (read only) drawn by `showInstall` (app.js:1165): seven sections (purpose, numbers, files, conditions, readers, cost, "what nobody checked"), then `installActions(id, d, seq)` (app.js:972).
- `installActions` offers, by `d.apply.action`: `patch_read_run` (the readers button), or `code_apply`: the whole patch as text (`GET /api/diff/<id>`, shown whole or not at all), a tick "I have read the patch <sha12>" enabled only after the patch is shown, a typed reason (10 to 500 characters) when `d.apply.needs_reason`, and "Prepare install into the repository" which sends `{action: "code_apply", job, sha: patch_sha12[, reason]}`. The server builds the confirm card (`build_apply`, chat_apply.py:286) and refuses a changed patch (sha), failing checks, concerns without a reason, a dirty tree, and so on. The confirm runs `argus apply --read-sha ... --reader argus --via ui`.
- Both functions guard their async answers with `seq !== cardSeq || mode !== "cards"` and write into `stream`.
- D's steps carry `act`; for REVIEW_READY with final readings D sets `act: None` and the sentence "open it in Decisions" (chat_steps.py `_readers_text`).
- The page re-renders the Foreman view from `GET /api/manager/<id>` on a 30 second poll while the tab is shown (`loadManager` then `renderManager`, which clears `stream`).

## 3. Design

**3.1 One server change.** In `_readers_text` (chat_steps.py), a REVIEW_READY step whose readings are final gets `act: "install"` (today `None`), and its sentence becomes "The readers have read the patch: read it below, then apply it or not." The value `install` is not a prepare body: the page does not look it up in `STEP_BODY`. The server adds no endpoint and no action.

**3.2 The page draws the existing install card inside the step.** For `act === "install"` the steps box shows an open `<details>` "Install card" holding the output of the same drawing code as `showInstall`: the sections and `installActions`. To share it without copying, `showInstall` is split: `drawInstall(d)` returns the card element and `installActions(id, d, alive)` takes a function `alive()` instead of `seq`; `showInstall` passes `function () { return seq === cardSeq && mode === "cards"; }` and the topic passes `function () { return mode === "manager" && installOpen === id; }`. The `prepare({ action: "code_apply", job, sha[, reason] })` call stays in one place.

**3.3 The poll must not wipe what the person is doing.** `renderManager` clears the view on every poll; an inline install card with a ticked box and a typed reason would be lost. So `loadManager` computes a signature of the fields that matter (`state`, `busy`, `conversation`, `topic_steps`, `can_take_turn`; not `expires_in_s` or the spend) and skips `renderManager` when it equals the last drawn one while an install card is open. A changed signature (a step moved on) redraws and the install card is drawn fresh (its tick and reason are lost, which is right: the patch or the readings changed).

**3.4 After the confirm.** The existing `done` callback of `prepare` for `manager` mode adds `code_apply` to the actions after which the steps are read again (`mgr.seq++; loadManager()`); the step then reads APPLIED ("The patch was applied.") and the install card is gone.

**3.5 What does not change (rules).**
1. No new action or authority: Apply is the same `code_apply` with the same card, digest, token, sha check, concerns reason, key and CLI flags; the foreman and the page cannot start it, the person must tick, type the reason and press Confirm.
2. The patch is shown whole or not at all; "I have read" is enabled only after it was shown.
3. The page does not decide `needs_reason` or the checks: `GET /api/approve/code/<id>` does.
4. At most one install card is drawn at a time in a topic (the first REVIEW_READY step with final readings); other such steps show the sentence and a "Show the install card" button.
5. The install card is fetched when the step is opened, never on a poll when its signature did not change.
6. A step that is not REVIEW_READY with final readings never shows the card (an APPLIED job shows no Apply).

## 4. Tests and mutants (outline)

Server: a REVIEW_READY step with final readings has `act == "install"` and the new sentence; without final readings it still has `patch_read_run`; while the readers run it has none; an unreadable install card keeps the plain sentence. Page (node): the install block is drawn once per open step; `alive` is false after the person leaves the topic; the poll with an unchanged signature does not redraw (the ticked box survives), a changed signature does; after `code_apply` confirm the steps are read again; `STEP_BODY` has no `install`; the `code_apply` prepare appears once in the page and its body is exactly `{action, job, sha[, reason]}`. Mutants: `act` set for a state other than REVIEW_READY or without final readings; the signature includes `expires_in_s`; the poll redraws while the card is open; the reason field not shown when `needs_reason`; the tick enabled before the patch is shown; the body carries something else; two install cards drawn.

## 5. Open questions for the reviewer

1. Does splitting `showInstall`/`installActions` break the existing pins in tests/test_chat_ui.py (pinned slices by function name, the `prepare({ action: "code_apply" ...` count) and the Decisions flow?
2. Which other re-render paths clear the Foreman view while an install card is open (sendTurn, pollManager, setMode, the budget chip refresh, a confirm card arriving in `slot`)?
3. Is the 30 second signature skip enough, or does the page also need to keep the typed reason across a redraw?

---

# Rev 1 (2026-11-29): after the Opus review (NO-GO on Rev 0, nine findings accepted)

1. **3.3 is replaced: the node is kept, not a signature.** `renderManager` keeps the inline install node: when the step with the same job and state is drawn again, the existing node (tick, reason, diff, focus) is re-attached, not rebuilt or refetched. The node is dropped (`dropInstall()`) when that step's state or act changes, when the topic or the mode changes (`openTopic`, `openNewTopic`, `setMode`), and after a `code_apply` or `patch_read_run` confirm and on the status-unknown path of the confirm, each followed by `mgr.seq++; loadManager()`. This also covers `pollManager` (every 2 s during a turn) and the direct `renderManager()` of the send path.
2. **3.4:** the `done` callback list gets `code_apply` (and the existing three); it calls `dropInstall()` first, so the steps redraw in full and the step reads APPLIED when it is.
3. **Busy (Medium).** REVIEW_READY while `spawner.busy(code_id)` and not the automatic readers: the sentence is "A run is going on for this job (the readers or the install). Wait for it to end." with `act: None`, so no Prepare stays on screen during an install.
4. **The sentence does not promise Apply.** READ_DONE becomes "The readers have read the patch: the install card is below." The card (`d.apply`) says whether Install is offered or why not; it is shown even when its checks fail. The word "apply" must not appear in `app.js` text or comments (tests/test_chat_t4b.py bans it except for the pinned names).
5. **Per-drawing token (Medium).** `installTok = ++installSeq; alive = function () { return mode === "manager" && installTok === tok; }`; `drawInstall` sets no `openCard`, `openKind` or `cardSeq`; `showInstall` keeps them and its two `seq/cardSeq` guards and passes its own `alive`.
6. **Split.** `drawInstall(d)` (the seven sections) lies between `showInstall` and `// ---- T2` (tests/test_approve_code.py slices there); `installActions(id, d, alive)`. Tests to change: tests/test_chat_apply_reply.py:747 (the call), tests/chat_ui_smoke_apply.js (the third argument becomes a function; add a case where `alive()` is false), tests/test_approve_code.py:358 (the slice keeps its strings), tests/test_chat_ui.py:274 (the `done` condition), tests/test_chat_readers.py:210-214 (the sentence and `act`), tests/chat_ui_smoke_manager.js (stubs for what `topicStepsBox` now calls). Traps that must stay green: test_chat_t4b.py:571-574, test_chat_ui.py:75 (24 `action:`), test_chat_ui_cards.py:72-76, test_chat_manager_ui.py:224 (no literal `"<details"`: use `el("details")`).
7. **Beyond FINALS_MAX** steps keep today's `act`; "Show the install card" appears only on `act === "install"` steps; one inline card at a time (the first install step, or the one the person asked for).
8. **Phone.** The inline `<details>` is closed by default with the job id in its summary; `act: "install"` counts as a waiting step (title "(!)", header count): pinned by a test.
