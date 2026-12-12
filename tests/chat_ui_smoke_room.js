// SPEC_PRD_ROOM Rev 1: the real room code of app.js (the slice between "// ---- ROOM" and "// ---- /ROOM"), run in node on a tiny DOM whose nodes record their
// listeners per event, their attributes and `disabled`, on a room answer shaped as the server sends it.
const fs = require("fs"), vm = require("vm");
const src = fs.readFileSync(process.argv[2], "utf8");
const start = src.indexOf("  // ---- ROOM:"), end = src.indexOf("  // ---- /ROOM");
if (start < 0 || end < 0) throw new Error("no ROOM markers");
function grab(name) {
  const i = src.indexOf("function " + name + "(");
  if (i < 0) throw new Error("no function " + name);
  let d = 0, j = src.indexOf("{", i);
  for (let k = j; k < src.length; k++) { if (src[k] === "{") d++; else if (src[k] === "}") { d--; if (d === 0) return src.slice(i, k + 1); } }
}
const helpers = `
function Node(tag) { this.tag = tag; this.children = []; this.className = ""; this.text = null; this.listeners = {}; this.attrs = {}; this.type = ""; this.disabled = false; this.value = ""; this.selected = false; }
Node.prototype.appendChild = function (c) { this.children.push(c); return c; };
Node.prototype.addEventListener = function (e, f) { (this.listeners[e] = this.listeners[e] || []).push(f); };
Node.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); };
Node.prototype.getAttribute = function (k) { return k in this.attrs ? this.attrs[k] : null; };
Node.prototype.fire = function (e) { (this.listeners[e] || []).forEach(function (f) { f({}); }); };
Object.defineProperty(Node.prototype, "textContent", { get: function () { return this.text; }, set: function (v) { this.text = String(v); } });
function html(n) { if (n.tag === "#text") return n.text; var a = Object.keys(n.attrs).sort().map(function (k) { return " " + k + "=" + n.attrs[k]; }).join(""); return "<" + n.tag + (n.className ? "." + n.className : "") + a + (n.disabled ? " disabled" : "") + ">" + (n.text !== null ? n.text : "") + n.children.map(html).join("") + "</" + n.tag + ">"; }
function walk(n, pred, out) { out = out || []; if (pred(n)) out.push(n); n.children.forEach(function (c) { walk(c, pred, out); }); return out; }
function texts(n) { return walk(n, function () { return true; }).map(function (x) { return x.text || ""; }).join("|"); }
function el(tag, cls, text) { var e = new Node(tag); if (cls) e.className = cls; if (text !== undefined && text !== null) e.text = String(text); return e; }
var document = { createTextNode: function (t) { var n = new Node("#text"); n.text = String(t); return n; }, createElement: function (t) { return new Node(t); } };
function clear(node) { node.children = []; }
function usd(n) { return typeof n === "number" ? "$" + n.toFixed(4) : "-"; }
function stateClass(s) { return /FAILED|REJECTED/.test(String(s)) ? "bad" : "warn"; }
var MODEL = "written by a model";
var stream = new Node("section"), mode = "cards", cardSeq = 0, openCard = null, openKind = null;
var calls = { get: [], fetch: 0, prepare: 0, post: 0, showCard: [] };
var answer = null, deferred = null;
function get(path) { calls.get.push(path); return { then: function (f) { if (deferred === "hold") { deferred = function () { f(answer); }; } else { f(answer); } return { catch: function () {} }; } }; }
function fetch() { calls.fetch++; } function prepare() { calls.prepare++; } function post() { calls.post++; }
function showCard(kind, id) { calls.showCard.push(kind + ":" + id); }
var acceptPanels = {};                                  // F71: the room puts an open accept panel back beside its button (none here: the fixture's queue is STOPPED)
function showPlan(id) { calls.showCard.push("plan:" + id); }
function acceptButton(job, label) { var b = el("button", "go", label); b.type = "button"; return b; }          // F71: stand-ins for the two doors (their own tests are in chat_ui_smoke_room_f71.js)
function issueReplyBox() { var b = el("div", "nav"); b.appendChild(el("textarea", "reply")); return b; }
`;
const code = helpers + src.slice(start, end);
const ctx = vm.createContext({ Math, String, Number, Array, JSON, Object });
vm.runInContext(code, ctx);
const run = (s) => vm.runInContext(s, ctx);
const PJ = "j20261211_173646_9864";
const LONG = "a".repeat(440) + " akhir";
const DATA = {
  id: PJ, data_only: true, job: { id: PJ, state: "AWAITING_HUMAN", repo: "argus-agent", text_only: false, spent: 0.845, job_cap: 2 },
  journey: { steps: [{ key: "ditulis", label: "PRD ditulis", done: true, detail: "$0.8450" }, { key: "disetujui", label: "Disetujui", done: true, detail: "antrean q1" },
                     { key: "jalan", label: "Antrean jalan", done: false, detail: null }, { key: "terpasang", label: "Terpasang", done: false, detail: null }], current: 2 },
  conversation: [{ from: "human", at: "2026-12-11T10:00:00Z", text: "bikin ruang <img src=x onerror=alert(1)></script> " + "m".repeat(200) + " ujungminta", questions: [] },
                 { from: "writer", at: "2026-12-11T10:05:00Z", text: LONG, questions: ["pakai tab?"] }],
  versions: [{ version: 1, turn: "w1", folder_sha12: "aaaaaaaaaaaa", commit12: "c", superseded: true, stale: false, bound: true, prd_md: "PRD satu", items: [{ n: 1, title: "Satu", text: "Satu\n\nteks lama" }] },
             { version: 2, turn: "w2", folder_sha12: "bbbbbbbbbbbb", commit12: "c", superseded: false, stale: false, bound: true, prd_md: "PRD dua <script>x</script>", items: [{ n: 1, title: "Satu", text: "Satu\n\nteks baru" }, { n: 2, title: "Dua", text: "Dua" }] }],
  diffs: [{ version: 2, against: 1, files: [{ file: "issue-1.md", hunks: [{ kind: "del", text: "teks lama" }, { kind: "add", text: "teks baru" }], cut: false, why: null }] }],
  latest: 2,
  issues: [{ n: 1, title: "Satu", status: "terpasang", stopped: false, waiting_for: null, job: "j1", job_state: "APPLIED" },
           { n: 2, title: "Dua", status: "dikerjakan", stopped: true, waiting_for: "item 2: job j2 REJECTED", job: "j2", job_state: "REJECTED" },
           { n: 3, title: "Tiga", status: "belum_mulai", stopped: false, waiting_for: null, job: null, job_state: null }],
  queues: ["q1"], queue: { id: "q1", state: "STOPPED", next: "item 2: job j2 REJECTED", same_version: true }, why: null };
const out = {};
function buttons() { return run("walk(stream, function (n) { return n.tag === 'button'; })"); }
out.missing = [];
function press(label) { const b = buttons().filter((n) => n.text === label); if (b.length !== 1) { out.missing.push(label + " x" + b.length); return; } b[0].fire("click"); }
run("answer = " + JSON.stringify(DATA) + "; showRoom(" + JSON.stringify(PJ) + ");");
out.state = run("openCard + '|' + openKind + '|' + cardSeq");
out.gets = run("calls.get.slice()");
out.doc = run("html(stream)");
out.headFolded = run("walk(stream, function (n) { return n.className === 'journey'; }).length");      // F82: the journey list sits in the header fold
out.head = run("html(walk(stream, function (n) { return n.className === 'card roomhead'; })[0])");
press("Detail teknis job");
out.headOpen = run("html(walk(stream, function (n) { return n.className === 'card roomhead'; })[0])");
const steps = run("walk(stream, function (n) { return n.tag === 'li' && /journey/.test(n.className) === false && n.className !== ''; })");
out.steps = steps.map((n) => n.text + "#" + n.className + "#" + (n.attrs["aria-current"] || ""));
press("Detail teknis job");
out.pressed = buttons().filter((b) => b.attrs["aria-pressed"]).map((b) => b.text + "=" + b.attrs["aria-pressed"]);
const soon = buttons().filter((b) => / \(segera\)$/.test(b.text));
out.soon = soon.map((b) => b.text + "|" + b.disabled + "|" + Object.keys(b.listeners).length);
soon.forEach((b) => b.fire("click"));
out.afterSoon = run("JSON.stringify({ get: calls.get.length, fetch: calls.fetch, prepare: calls.prepare, post: calls.post })");
out.selects = run("walk(stream, function (n) { return n.tag === 'select'; }).length");
out.img = run("walk(stream, function (n) { return n.tag === 'img' || n.tag === 'script'; }).length");
press("Bandingkan dengan versi sebelumnya");
out.diff = run("html(stream)");
press("Bandingkan dengan versi sebelumnya");
run("var s = walk(stream, function (n) { return n.tag === 'select'; })[0]; s.value = '1'; s.fire('change');");
out.v1 = run("html(stream)");
out.v1diffButton = buttons().filter((b) => b.text === "Bandingkan dengan versi sebelumnya").length;
// Rev 2 (F75): no Chat or Dokumen button; the request (folded) and the writer's latest summary (open) sit on top of the PRD tab
out.paneButtons = buttons().filter((b) => b.text === "Chat" || b.text === "Dokumen").length;
out.talk = run("html(stream)");
press("Tampilkan semua");
out.talkOpen = run("html(stream)");
press("Ringkas");
out.talkClosed = run("html(stream)");
press("Progres");
out.board = run("html(stream)");
out.boardCols = run("walk(stream, function (n) { return n.className === 'roomcol'; }).map(function (c) { return texts(c); })");
press("Muat ulang");
out.reloadGets = run("calls.get.length");
press("Kembali ke kartu PRD");
out.back = run("calls.showCard.slice()");
// a late answer for another card draws nothing
run("deferred = 'hold'; clear(stream); showRoom('j20261211_000000_0000'); cardSeq++; deferred();");
out.late = run("stream.children.length");
// one version: no selector, no diff button
run("deferred = null; answer = " + JSON.stringify({ ...DATA, versions: [DATA.versions[0]], diffs: [], latest: 1 }) + "; showRoom('j20261211_000000_0001');");
out.oneSelects = run("walk(stream, function (n) { return n.tag === 'select'; }).length");
out.oneDiff = buttons().filter((b) => b.text === "Bandingkan dengan versi sebelumnya").length;
// unknown statuses get their own list
run("answer = " + JSON.stringify({ ...DATA, issues: [{ n: 1, title: "Satu", status: "tidak_diketahui", stopped: false, waiting_for: "antrean dari versi lain", job: null, job_state: null }] }) + "; showRoom('j20261211_000000_0002');");
press("Progres");
out.unknown = run("html(stream)");
// a late answer after the user left the cards mode draws nothing
run("deferred = 'hold'; clear(stream); showRoom('j20261211_000000_0003'); mode = 'chat'; deferred(); mode = 'cards';");
out.lateMode = run("stream.children.length");
// the document is shown whole, never folded (Rev 0 C); only the conversation folds; no conversation draws no talk block
run("deferred = null; answer = " + JSON.stringify({ ...DATA, conversation: [], versions: [{ ...DATA.versions[0], prd_md: "p".repeat(500) + " ujung", items: [{ n: 1, title: "Satu", text: "i".repeat(500) + " ekor" }] }], diffs: [], latest: 1 }) + "; showRoom('j20261211_000000_0004');");
out.docLong = run("html(stream)");
press("Teks teknis (bahasa Inggris)"); press("PRD lengkap (teks teknis, bahasa Inggris)");
out.docLongOpen = run("html(stream)");
// a new version on a reload shows the newest, not the version picked before it
run("answer = " + JSON.stringify(DATA) + "; showRoom('j20261211_000000_0005');");
run("var s = walk(stream, function (n) { return n.tag === 'select'; })[0]; s.value = '1'; s.fire('change');");
const v3 = { ...DATA.versions[1], version: 3, turn: "w3", prd_md: "PRD tiga" };
run("answer = " + JSON.stringify({ ...DATA, versions: [...DATA.versions, v3], latest: 3 }) + "; showRoom('j20261211_000000_0005');");
press("PRD lengkap (teks teknis, bahasa Inggris)");
out.newest = run("html(stream)");
// a redone PRD: the latest writer turn open with its questions, the older turns and both requests folded, older questions hidden until opened
const REDONE = [{ from: "human", at: "t1", text: "minta satu " + "x".repeat(200), questions: [] },
  { from: "writer", at: "t2", text: "ringkasan lama " + "y".repeat(200) + " ekorlama", questions: ["tanya lama?"] },
  { from: "human", at: "t3", text: "ubah dua", questions: [] },
  { from: "writer", at: "t4", text: "ringkasan baru " + "z".repeat(400) + " ekorbaru", questions: ["tanya baru?"] }];
run("answer = " + JSON.stringify({ ...DATA, conversation: REDONE }) + "; showRoom('j20261211_000000_0006');");
out.redone = run("html(stream)");
out.redoneFolds = buttons().filter((b) => b.text === "Tampilkan semua").length;
const olderOpen = buttons().filter((b) => b.text === "Tampilkan semua")[1];
if (olderOpen) { olderOpen.fire("click"); }
out.redoneOlderOpen = run("html(stream)");
// SPEC_PRD_PLAIN D: a bound version whose every item has the writer's plain explanation shows it first; the technical texts sit behind folds
const PL = (t, x, l, ln) => ({ title: t, text: x, label: l, line: ln });
const PV = { ...DATA.versions[1], plain: true, items: [
  { n: 1, title: "Satu", text: "Satu\n\nteks baru " + "q".repeat(300) + " ekorteknis", plain: PL("Tombol tema <img src=x onerror=alert(1)>", "Kamu bisa ganti tema.", "Kamu akan lihat", "Tombol di atas.") },
  { n: 2, title: "Dua", text: "Dua", plain: PL("Simpan pilihan", "Pilihanmu diingat.", "Kenapa perlu", "Biar tidak hilang.") }] };
run("answer = " + JSON.stringify({ ...DATA, versions: [DATA.versions[0], PV] }) + "; showRoom('j20261211_000000_0007');");
out.plainDoc = run("html(stream)");
out.plainImg = run("walk(stream, function (n) { return n.tag === 'img' || n.tag === 'script'; }).length");
out.plainCards = run("walk(stream, function (n) { return n.className === 'card plain'; }).length");
out.plainUbah = buttons().filter((b) => /^Ubah/.test(b.text)).length;          // F71: the fixture's queue is STOPPED, so no Ubah
out.plainFolds = buttons().filter((b) => b.attrs["aria-expanded"]).map((b) => b.text + "=" + b.attrs["aria-expanded"]);
buttons().filter((b) => b.text === "Detail teknis")[0].fire("click");
out.plainOpen = run("html(stream)");
buttons().filter((b) => b.text === "Detail teknis")[0].fire("click");
out.plainClosed = run("html(stream)");
press("PRD lengkap (teks teknis, bahasa Inggris)");
out.plainPrdOpen = run("html(stream)");
out.plainPrdUbah = buttons().filter((b) => /^Ubah/.test(b.text)).length;
press("PRD lengkap (teks teknis, bahasa Inggris)");
press("Bandingkan dengan versi sebelumnya");
out.plainDiff = run("html(stream)");
press("Bandingkan dengan versi sebelumnya");
// plain false (an old PRD, an unbound folder): today's view, even when items carry a plain
run("answer = " + JSON.stringify({ ...DATA, versions: [DATA.versions[0], { ...PV, plain: false }] }) + "; showRoom('j20261211_000000_0008');");
out.plainFalse = run("html(stream)");
// F82: the Progres tab: hidden without a queue (and for a text-only PRD), shown from Make queue on, with the writer's plain titles and plain status words
const tabs = {};
[["none", null], ["pending", "PENDING"], ["waiting", "WAITING"], ["stopped", "STOPPED"], ["done", "DONE"], ["unread", null]].forEach(function (pair, i) {
  const q = pair[0] === "none" ? null : { id: "q1", state: pair[1], next: null, same_version: true };
  run("answer = " + JSON.stringify({ ...DATA, queue: q }) + "; showRoom('j20261211_000000_01" + i + "');");
  tabs[pair[0]] = [buttons().filter((b) => b.text === "Progres").length, run("html(walk(stream, function (n) { return n.className === 'card roomhead'; })[0])").split("<span.state")[1].split("</span>")[0]];
});
run("answer = " + JSON.stringify({ ...DATA, job: { ...DATA.job, text_only: true } }) + "; showRoom('j20261211_000000_0200');");
tabs.textOnly = [buttons().filter((b) => b.text === "Progres").length];
out.tabs = tabs;
const ALLNEW = DATA.issues.map((it) => ({ ...it, status: "belum_mulai", stopped: false, waiting_for: null, job: null, job_state: null }));
run("answer = " + JSON.stringify({ ...DATA, versions: [DATA.versions[0], PV], issues: ALLNEW, queue: { id: "q1", state: "PENDING", next: null, same_version: true } }) + "; showRoom('j20261211_000000_0201');");
press("Progres");
out.pendingBoard = run("walk(stream, function (n) { return n.className === 'roomcol'; }).map(function (c) { return texts(c); })");
run("answer = " + JSON.stringify({ ...DATA, versions: [DATA.versions[0], PV] }) + "; showRoom('j20261211_000000_0202');");
press("Progres");
out.plainBoard = run("html(stream)");
out.plainBoardUbah = buttons().filter((b) => b.text === "Ubah").length;
buttons().filter((b) => b.text === "Detail teknis")[1].fire("click");
out.plainBoardOpen = run("html(stream)");
// F82: the questions box: the newest writer turn's questions in their own box above the issues; answered (a human turn after it) means no box
run("answer = " + JSON.stringify({ ...DATA, queue: null }) + "; showRoom('j20261211_000000_0203');");
out.ask = run("html(stream)");
run("answer = " + JSON.stringify({ ...DATA, queue: null, conversation: [...DATA.conversation, { from: "human", at: "t9", text: "pakai tab", questions: [] }] }) + "; showRoom('j20261211_000000_0204');");
out.answered = run("html(stream)");
console.log(JSON.stringify(out));
