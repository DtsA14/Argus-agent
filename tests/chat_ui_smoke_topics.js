// F53 and SPEC_CHAT_SIDE_TOPICS: the real whenText, topicState, drawTopics and the drawer's row, rename and archive code of app.js on a tiny DOM: one row per topic, a title as the server gave it (a text node), the state, the time, the menu, the rename box, the two POST bodies, the archived list, the empty note.
const fs = require("fs"), vm = require("vm");
const src = fs.readFileSync(process.argv[2], "utf8");
function grab(name) {
  const i = src.indexOf("function " + name + "(");
  if (i < 0) throw new Error("no function " + name);
  let d = 0, j = src.indexOf("{", i);
  for (let k = j; k < src.length; k++) { if (src[k] === "{") d++; else if (src[k] === "}") { d--; if (d === 0) return src.slice(i, k + 1); } }
}
const months = src.match(/  var MONTHS = .*;\n/)[0];
const helpers = `
function Node(tag) { this.tag = tag; this.children = []; this.className = ""; this.text = null; this.listeners = {}; this.hidden = false; this.type = ""; this.attrs = {}; this.value = ""; this.disabled = false; }
Node.prototype.appendChild = function (c) { this.children.push(c); return c; };
Node.prototype.addEventListener = function (e, f) { this.listeners[e] = f; };
Node.prototype.setAttribute = function (k, v) { this.attrs[k] = v; };
Node.prototype.focus = function () {}; Node.prototype.select = function () {};
function html(n) { if (n.tag === "#text") return n.text; return "<" + n.tag + (n.className ? "." + n.className : "") + ">" + (n.text !== null ? n.text : "") + n.children.map(html).join("") + "</" + n.tag + ">"; }
function el(tag, cls, text) { var e = new Node(tag); if (cls) e.className = cls; if (text !== undefined && text !== null) e.text = String(text); return e; }
function clear(node) { node.children = []; node.text = null; }
var ul = new Node("ul"), ula = new Node("ul"), empty = new Node("p"), fold = new Node("button"), noteNode = new Node("p");
var nodes = { "topics": ul, "topics-archived": ula, "topics-empty": empty, "side-archived": fold };
var document = { getElementById: function (id) { return nodes[id] || new Node("x"); } };
var window = { setTimeout: function () { return 0; } };
var topicsInfo = null, mode = "manager", mgr = { topic: null }, opened = [], calls = [], log = [], said = [];
var side = { open: true, query: "", folded: true, menu: null, renaming: null, busy: false };
function openTopic(id) { opened.push(id); }
function closeSide() { log.push("close"); }
function openNewTopic() { log.push("new"); }
function loadTopics() { log.push("load"); }
function loadManager() { log.push("manager"); }
function sideSay(t) { said.push(t); }
function post(path, body) { calls.push([path, body]); return { then: function (f) { f(); return { catch: function () {} }; } }; }
`;
const names = ["whenText", "topicState", "topicRows", "drawTopics", "sideBusyDrawing", "sideSave", "sideRename", "sideArchive", "sideRow", "sideDraw"];
const code = helpers + months + names.map(grab).join("\n");
const ctx = vm.createContext({ Date, isNaN, String, Array, Math });
vm.runInContext(code, ctx);
const run = (s) => { const v = vm.runInContext(s, ctx); return v === undefined ? null : JSON.parse(JSON.stringify(v)); };       // a copy: later steps change the arrays
const out = {};
const pad = (n) => ("0" + n).slice(-2);
const today = new Date(), earlier = new Date(2026, 10, 29, 16, 23);
const iso = (d) => d.toISOString();
out.when = [run("whenText(" + JSON.stringify(iso(today)) + ")"), run("whenText(" + JSON.stringify(iso(earlier)) + ")"), run("whenText('nonsense')"), run("whenText(null)"), run("whenText(undefined)")];
out.todayExpected = "today " + pad(today.getHours()) + ":" + pad(today.getMinutes());
out.earlierExpected = "29 Nov " + pad(earlier.getHours()) + ":" + pad(earlier.getMinutes());
out.states = [run("topicState({ latest: { can_take_turn: true } })"), run("topicState({ latest: { can_take_turn: false } })"), run("topicState({ latest: { can_take_turn: null } })"), run("topicState({ latest: {} })"), run("topicState(null)")];
run("topicsInfo = null; drawTopics();"); out.beforeLoad = [run("ul.children.length"), run("empty.hidden")];
run("topicsInfo = { topics: [] }; drawTopics();"); out.none = [run("ul.children.length"), run("empty.hidden"), run("fold.hidden")];
const topics = [{ id: "jT1", title: "Tambah <b>opsi</b> yang panjang sekali dan terpotong…", sessions: 3, updated_at: iso(earlier), latest: { id: "jT3", can_take_turn: true } },
                { id: "jT2", title: "Topik kedua", sessions: 1, updated_at: iso(today), latest: { id: "jT2", can_take_turn: false } },
                { id: "jT5", title: "Sudah selesai", archived: true, sessions: 1, updated_at: "x", latest: { id: "jT5", can_take_turn: false } }];
run("topicsInfo = { topics: " + JSON.stringify(topics) + " }; drawTopics();");
out.rows = [run("ul.children.length"), run("empty.hidden"), run("html(ul)")];
out.archived = [run("ula.children.length"), run("fold.hidden"), run("ula.hidden"), run("fold.textContent"), run("html(ula)")];
const rowBtn = (i, j) => vm.runInContext("ul.children[" + i + "].children[" + j + "]", ctx);
rowBtn(0, 0).listeners.click(); rowBtn(1, 0).listeners.click();
out.opened = [run("opened"), run("log")];
// the "..." menu: one open at a time, Rename and Archive, the aria state
run("log.length = 0"); rowBtn(0, 1).listeners.click();
out.menu = [run("side.menu"), run("ul.children[0].children.length"), run("html(ul.children[0].children[2])"), run("ul.children[0].children[1].attrs['aria-expanded']"), run("ul.children[0].children[1].attrs['aria-haspopup']")];
rowBtn(1, 1).listeners.click();
out.menuMoved = [run("side.menu"), run("ul.children[0].children.length"), run("ul.children[1].children.length")];
// a poll while a menu is open leaves it alone
run("drawTopics()"); out.pollKeepsMenu = run("ul.children[1].children.length");
// Rename: the box holds the title, Escape cancels only the rename, Enter sends exactly {topic, title}
vm.runInContext("ul.children[1].children[2].children[0].listeners.click()", ctx);
out.renaming = [run("side.renaming"), run("ul.children[1].children[0].tag"), run("ul.children[1].children[0].value"), run("ul.children[1].children[0].attrs['aria-label']"), run("ul.children[1].children[0].maxLength")];
run("drawTopics()"); out.pollKeepsBox = run("ul.children[1].children[0].tag");
let stopped = 0;
vm.runInContext("ul.children[1].children[0]", ctx).listeners.keydown({ key: "Escape", preventDefault() {}, stopPropagation() { stopped++; } });
out.escape = [stopped, run("side.renaming"), run("ul.children[1].children[0].tag")];
rowBtn(1, 1).listeners.click(); vm.runInContext("ul.children[1].children[2].children[0].listeners.click()", ctx);
const box = vm.runInContext("ul.children[1].children[0]", ctx);
box.value = "  Nama baru  ";
box.listeners.keydown({ key: "Enter", preventDefault() {}, stopPropagation() {} });
out.rename = [run("calls"), run("side.renaming"), run("side.menu"), run("log")];
// Archive: the open topic goes to the new-topic view; another one does not
run("calls.length = 0; log.length = 0; mgr.topic = 'jT1'");
rowBtn(0, 1).listeners.click(); vm.runInContext("ul.children[0].children[2].children[1].listeners.click()", ctx);
out.archive = [run("calls"), run("log")];
run("calls.length = 0; log.length = 0; mgr.topic = 'jT1'");
rowBtn(1, 1).listeners.click(); vm.runInContext("ul.children[1].children[2].children[1].listeners.click()", ctx);
out.archiveOther = [run("calls"), run("log")];
// Restore sends archived:false and the archived row cannot be opened
run("calls.length = 0; side.folded = false; drawTopics()");
out.restore = [run("ula.hidden"), run("ula.children[0].children[0].disabled"), run("ula.children[0].children[1].text")];
vm.runInContext("ula.children[0].children[1]", ctx).listeners.click();
out.restoreCall = run("calls");
// the search
run("side.query = 'kedua'; drawTopics()"); out.search = [run("ul.children.length"), run("ula.children.length")];
run("side.query = ''; side.renaming = null; side.menu = null");
// a refusal is said and nothing is applied
run("post = function (p, b) { calls.push([p, b]); return { then: function (f) { return { catch: function (g) { g(new Error('the title holds text the harness cleans away')); } }; } }; }; calls.length = 0; said.length = 0; side.busy = false");
run("sideRename({ id: 'jT2' }, 'x')");
out.refused = [run("said"), run("side.busy"), run("calls.length")];
console.log(JSON.stringify(out));
