// SPEC_PRD_ROOM_F71: the real room slice of app.js with the page's two existing doors it now uses (acceptButton + buildAcceptPanel, issueReplyBox), run in node
// on a tiny DOM that tracks parents; prepare and get are recorded, nothing is sent anywhere.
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
function Node(tag) { this.tag = tag; this.children = []; this.className = ""; this.text = null; this.listeners = {}; this.attrs = {}; this.type = ""; this.disabled = false; this.value = ""; this.selected = false; this.checked = false; this.defaultChecked = false; this.parentNode = null; this.focused = 0; }
Node.prototype.appendChild = function (c) { if (c.parentNode) { c.parentNode.removeChild(c); } c.parentNode = this; this.children.push(c); return c; };
Node.prototype.removeChild = function (c) { var i = this.children.indexOf(c); if (i >= 0) { this.children.splice(i, 1); } c.parentNode = null; return c; };
Node.prototype.insertBefore = function (c, ref) { if (c.parentNode) { c.parentNode.removeChild(c); } var i = ref ? this.children.indexOf(ref) : -1; c.parentNode = this; if (i < 0) { this.children.push(c); } else { this.children.splice(i, 0, c); } return c; };
Object.defineProperty(Node.prototype, "nextSibling", { get: function () { if (!this.parentNode) return null; var s = this.parentNode.children; return s[s.indexOf(this) + 1] || null; } });
Object.defineProperty(Node.prototype, "firstChild", { get: function () { return this.children[0] || null; } });
Node.prototype.addEventListener = function (e, f) { (this.listeners[e] = this.listeners[e] || []).push(f); };
Node.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); };
Node.prototype.focus = function () { this.focused++; };
Node.prototype.scrollIntoView = function () { this.scrolled = (this.scrolled || 0) + 1; };
Node.prototype.fire = function (e) { (this.listeners[e] || []).forEach(function (f) { f({}); }); };
Object.defineProperty(Node.prototype, "textContent", { get: function () { return this.text; }, set: function (v) { this.text = String(v); } });
function html(n) { if (n.tag === "#text") return n.text; return "<" + n.tag + (n.className ? "." + n.className : "") + (n.disabled ? " disabled" : "") + ">" + (n.text !== null ? n.text : "") + n.children.map(html).join("") + "</" + n.tag + ">"; }
function walk(n, pred, out) { out = out || []; if (pred(n)) out.push(n); n.children.forEach(function (c) { walk(c, pred, out); }); return out; }
function el(tag, cls, text) { var e = new Node(tag); if (cls) e.className = cls; if (text !== undefined && text !== null) e.text = String(text); return e; }
var document = { createTextNode: function (t) { var n = new Node("#text"); n.text = String(t); return n; } };
function clear(node) { node.children.forEach(function (c) { c.parentNode = null; }); node.children = []; }
function usd(n) { return typeof n === "number" ? "$" + n.toFixed(4) : "-"; }
function stateClass(s) { return "warn"; }
var MODEL = "written by a model";
var SUMMARY_ROUTE = { prd: "/api/approve/prd/" };
var acceptPanels = {};
var stream = new Node("section"), mode = "cards", cardSeq = 0, openCard = null, openKind = null;
var calls = { get: [], prepared: [], showCard: [], showPlan: [] };
var answer = null, accept = null;
function get(path) { calls.get.push(path); var a = path.indexOf("/api/approve/prd/") === 0 ? { accept: accept } : answer; return { then: function (f) { f(a); return { catch: function () {} }; } }; }
function prepare(b) { calls.prepared.push(JSON.stringify(b)); }
function showCard(kind, id) { calls.showCard.push(kind + ":" + id); }
function showPlan(id) { calls.showPlan.push(id); }
`;
const code = helpers + ["issueReplyBox", "acceptButton", "buildAcceptPanel", "acceptResult"].map(grab).join("\n") + "\n" + src.slice(start, end);
const ctx = vm.createContext({ Math, String, Number, Array, JSON, Object });
vm.runInContext(code, ctx);
const run = (s) => vm.runInContext(s, ctx);
const PJ = "j20261212_010000_f710";
const V1 = { version: 1, turn: "w1", folder_sha12: "a", commit12: "c", superseded: true, stale: false, bound: true, prd_md: "PRD satu", items: [{ n: 1, title: "Satu", text: "Satu lama" }] };
const V2 = { version: 2, turn: "w2", folder_sha12: "b", commit12: "c", superseded: false, stale: false, bound: true, prd_md: "PRD dua", items: [{ n: 1, title: "Satu", text: "Satu" }, { n: 2, title: "Dua", text: "Dua" }] };
const BASE = { id: PJ, data_only: true, job: { id: PJ, state: "AWAITING_HUMAN", repo: "pos-kafe", text_only: false, spent: 0.3, job_cap: 2 },
  journey: { steps: [], current: 1 }, conversation: [{ from: "writer", at: "t1", text: "Ini rencananya", questions: ["Boleh?"] }],
  versions: [V1, V2], diffs: [], latest: 2,
  issues: [{ n: 1, title: "Satu", status: "belum_mulai", stopped: false, waiting_for: null, job: null, job_state: null },
           { n: 2, title: "Dua", status: "belum_mulai", stopped: false, waiting_for: null, job: null, job_state: null },
           { n: 3, title: "Tiga", status: "belum_mulai", stopped: false, waiting_for: null, job: null, job_state: null }],
  queues: [], queue: null, why: null };
const ACC = { action: "plan_accept", why: null, stage: ["plan", "go", "step"], needs: [], ack_items: [] };
const out = { missing: [] };
const btns = () => run("walk(stream, function (n) { return n.tag === 'button'; })");
const btn = (label) => btns().filter((b) => b.text === label);
function press(label, k) { const b = btn(label); if (b.length <= (k || 0)) { out.missing.push(label); return; } b[k || 0].fire("click"); }
const ta = () => run("walk(stream, function (n) { return n.tag === 'textarea'; })")[0];
const panels = () => run("walk(stream, function (n) { return n.className === 'nav accept-panel'; })");
function show(d, id, fresh) { run("answer = " + JSON.stringify(d) + "; showRoom(" + JSON.stringify(id || PJ) + (fresh ? ", true" : "") + ");"); }
run("accept = " + JSON.stringify(ACC) + ";");

// A. a plan that waits, no queue
show(BASE);
out.setujui = btn("Setujui PRD").length;
out.planFolded = btn("Kartu rencana (angka)").length;                // F82: the plan card sits inside the header's Detail teknis job fold
press("Detail teknis job");
out.plan = btn("Kartu rencana (angka)").length;
press("Detail teknis job");
out.progresNoQueue = btn("Progres").length;                         // F82: no queue, no Progres tab
out.soon = btns().filter((b) => / \(segera\)$/.test(b.text)).map((b) => b.text + "|" + b.disabled + "|" + Object.keys(b.listeners).length);
out.prepBefore = run("calls.prepared.length");
press("Setujui PRD");
out.acceptGets = run("calls.get.filter(function (p) { return p.indexOf('/api/approve/prd/') === 0; })");
out.panelsOpen = panels().length;
out.prepAfterOpen = run("calls.prepared.length");
press("Prepare the card");
out.acceptBody = run("calls.prepared.slice()"); run("calls.prepared.length = 0;");
const p0 = panels()[0];
run("drawRoom();");
out.panelKept = panels().length === 1 && panels()[0] === p0;
out.panelInHead = run("(function () { var p = walk(stream, function (n) { return n.className === 'nav accept-panel'; })[0]; return p && p.parentNode ? p.parentNode.tag : null; })()");
press("Setujui PRD");
out.panelsClosed = panels().length;
press("Detail teknis job");
press("Kartu rencana (angka)");
out.showPlan = run("calls.showPlan.slice()");
// the reply box
const t0 = ta();
out.replyBtn = btn("Siapkan balasan").map((b) => b.disabled);
out.replyLabel = run("html(stream)").includes("Jawab penulis PRD atau minta ubah") && t0.placeholder === "Tulis jawaban atau apa yang mau diubah";
t0.value = "ubah judul"; t0.fire("input");
out.replyEnabled = btn("Siapkan balasan")[0].disabled;
press("Siapkan balasan");
out.replyBody = run("calls.prepared.slice()"); run("calls.prepared.length = 0;");
run("drawRoom();");
out.replyKept = ta() === t0 && ta().value === "ubah judul";
const H = run("html(stream)");                                       // F82: the questions box, the issues, the reply box, then Setujui PRD
out.order = ["Penulis PRD bertanya (1)", "Yang akan dikerjakan (2)", "PRD lengkap (teks teknis, bahasa Inggris)", "Balas penulis PRD", "Sudah cocok?", "Setujui PRD", "Data dari model dan repo", "Kembali ke kartu PRD"].map((x) => H.indexOf(x));
out.openAsk = H.includes("<p.note>1 pertanyaan penulis PRD belum kamu jawab.</p>");
press("Jawab di bawah");
out.jumped = [run("room.reply.scrolled || 0"), run("calls.prepared.length")];
// Ubah on the PRD tab: issue 2
out.ubahPrd = btn("Ubah").length;
t0.value = ""; t0.fire("input");
press("Ubah", 1);
out.prefixed = [ta().value, btn("Siapkan balasan")[0].disabled, run("calls.prepared.length"), ta().focused > 0];
ta().value = "Issue 2: judulnya lebih pendek"; ta().fire("input");
out.prefixedMore = btn("Siapkan balasan")[0].disabled;
press("Ubah", 0);
out.notOverwritten = ta().value;
// prefill takes integers only
ta().value = ""; run("room.reply.prefill('2'); room.reply.prefill(2.5); room.reply.prefill(0); room.reply.prefill(null);");
out.prefillOdd = ta().value;
// an older version has no Ubah
run("var s = walk(stream, function (n) { return n.tag === 'select'; })[0]; s.value = '1'; s.fire('change');");
out.ubahOld = btn("Ubah").length;
run("room.tab = 'progres'; drawRoom();");                          // F82: a Progres tab left over without a queue falls back to PRD
out.tabFallback = [run("room.tab"), btn("Progres").length];

// B. when the two doors show
const cases = {
  textOnly: { ...BASE, job: { ...BASE.job, text_only: true } },
  writing: { ...BASE, job: { ...BASE.job, state: "WRITING" } },
  failedNoVersion: { ...BASE, job: { ...BASE.job, state: "WRITE_FAILED" }, versions: [], latest: null, why: "belum ada folder" },
  waiting: { ...BASE, queue: { id: "q1", state: "WAITING", next: null, same_version: true } },
  stopped: { ...BASE, queue: { id: "q1", state: "STOPPED", next: null, same_version: true } },
  done: { ...BASE, queue: { id: "q1", state: "DONE", next: null, same_version: true } },
  pending: { ...BASE, queue: { id: "q1", state: "PENDING", next: null, same_version: true } },
  pendingOther: { ...BASE, queue: { id: "q1", state: "PENDING", next: null, same_version: false } },
  unread: { ...BASE, queue: { id: "q1", state: null, next: null, same_version: null } } };
out.cases = {};
Object.keys(cases).forEach(function (k, i) {
  show(cases[k], "j20261212_010000_c00" + i);
  press("Detail teknis job");
  out.cases[k] = [btn("Setujui PRD").length, run("walk(stream, function (n) { return n.tag === 'textarea'; }).length"), btn("Ubah").length, btn("Kartu rencana (angka)").length,
                  run("html(stream)").includes("PRD ini sudah punya antrean"), btn("Progres").length];
});

// C. the panel's lifetime
show(BASE, "j20261212_010000_d001");
press("Setujui PRD");
show(BASE, "j20261212_010000_d001");                                  // the same facts: a reload keeps it
out.keptOnSameReload = panels().length;
show({ ...BASE, queue: { id: "q9", state: "WAITING", next: null, same_version: true } }, "j20261212_010000_d001");
out.goneWhenMoved = [panels().length, run("acceptPanels['j20261212_010000_d001'] === undefined")];
show(BASE, "j20261212_010000_d002");
press("Setujui PRD");
const t1 = ta(); t1.value = "terkirim"; t1.fire("input");
show(BASE, "j20261212_010000_d002", true);                           // the reload after a confirm from the room
out.fresh = [panels().length, ta() !== t1, ta().value];
show(BASE, "j20261212_010000_d003");
press("Setujui PRD");
show({ ...BASE, job: { ...BASE.job, state: "WRITING" } }, "j20261212_010000_d003");
out.goneWhenHidden = [panels().length, run("acceptPanels['j20261212_010000_d003'] === undefined")];
const PLN = (t) => ({ title: t, text: "teks " + t, label: "Kamu akan lihat", line: "garis " + t });
show({ ...BASE, versions: [V1, { ...V2, plain: true, items: V2.items.map((it) => ({ ...it, plain: PLN(it.title) })) }] }, "j20261212_010000_e005");   // SPEC_PRD_PLAIN: the plain cards carry the live Ubah, the PRD lengkap fold none
out.plainUbah = btn("Ubah").length;
press("PRD lengkap (teks teknis, bahasa Inggris)");
out.plainUbahOpen = btn("Ubah").length;
press("Ubah", 1);
out.plainPrefix = ta().value;
show(BASE, "j20261212_010000_d004");
press("Setujui PRD");
show({ ...BASE, queue: { id: "q8", state: "PENDING", next: null, same_version: true } }, "j20261212_010000_d004");   // a queue was made elsewhere: the button stays, the old panel goes
out.goneWhenQueued = [btn("Setujui PRD").length, panels().length, run("acceptPanels['j20261212_010000_d004'] === undefined")];
show(BASE, "j20261212_010000_d005");
press("Setujui PRD");
show({ ...BASE, job: { ...BASE.job, text_only: true } }, "j20261212_010000_d005");                                   // the same facts, but the button is hidden: the panel never shows without it
out.goneWithItsButton = [btn("Setujui PRD").length, panels().length, run("acceptPanels['j20261212_010000_d005'] === undefined")];
show({ ...BASE, diffs: [{ version: 2, against: 1, files: [] }] }, "j20261212_010000_e001");
press("Bandingkan dengan versi sebelumnya");
out.ubahInDiff = btn("Ubah").length;
show({ ...BASE, versions: [V1, { ...V2, why: "folder tidak terbaca" }] }, "j20261212_010000_e002");
out.ubahWhy = btn("Ubah").length;
show(BASE, "j20261212_010000_d006");
press("Setujui PRD");
const t6 = ta(); t6.value = "lama"; t6.fire("input");
const V3 = { ...V2, version: 3, turn: "w3", prd_md: "PRD tiga" };
show({ ...BASE, versions: [V1, V2, V3], latest: 3 }, "j20261212_010000_d006");        // the writer wrote a new version while the room was away: a panel and a box of the old one go
out.newVersion = [btn("Setujui PRD").length, panels().length, ta() !== t6, ta().value];
show({ ...BASE, job: { ...BASE.job, text_only: true } }, "j20261212_010000_e003");
out.textOnlyLabel = [run("html(stream)").includes("Penulis PRD menulis ulang PRD (satu giliran, ada biaya kecil)."), run("html(stream)").includes("Persetujuan PRD lama")];
show(BASE, "j20261212_010000_e004");
out.label = [run("html(stream)").includes("<p.note>Jawab penulis PRD atau minta ubah</p>"), run("html(stream)").includes("<p.note>Penulis PRD menulis ulang PRD (satu giliran, ada biaya kecil). Persetujuan PRD lama tidak berlaku lagi.</p>")];
console.log(JSON.stringify(out));
