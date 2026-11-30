// F53: the real whenText, topicState and drawTopics of app.js on a tiny DOM: one row per topic, a title as the server gave it (a text node), the state as a label, the time, the sessions, the empty note.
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
function Node(tag) { this.tag = tag; this.children = []; this.className = ""; this.text = null; this.listeners = {}; this.hidden = false; this.type = ""; this.attrs = {}; }
Node.prototype.appendChild = function (c) { this.children.push(c); return c; };
Node.prototype.addEventListener = function (e, f) { this.listeners[e] = f; };
Node.prototype.setAttribute = function (k, v) { this.attrs[k] = v; };
function html(n) { if (n.tag === "#text") return n.text; return "<" + n.tag + (n.className ? "." + n.className : "") + ">" + (n.text !== null ? n.text : "") + n.children.map(html).join("") + "</" + n.tag + ">"; }
function el(tag, cls, text) { var e = new Node(tag); if (cls) e.className = cls; if (text !== undefined && text !== null) e.text = String(text); return e; }
function clear(node) { node.children = []; node.text = null; }
var ul = new Node("ul"), empty = new Node("p"), opened = [];
var document = { getElementById: function (id) { return id === "topics" ? ul : empty; } };
var topicsInfo = null, mode = "topics", mgr = { topic: null };
function openTopic(id) { opened.push(id); }
`;
const code = helpers + months + grab("whenText") + "\n" + grab("topicState") + "\n" + grab("drawTopics");
const ctx = vm.createContext({ Date, isNaN, String, Array, Math });
vm.runInContext(code, ctx);
const run = (s) => vm.runInContext(s, ctx);
const out = {};
const pad = (n) => ("0" + n).slice(-2);
const today = new Date(), earlier = new Date(2026, 10, 29, 16, 23);
const iso = (d) => d.toISOString();
out.when = [run("whenText(" + JSON.stringify(iso(today)) + ")"), run("whenText(" + JSON.stringify(iso(earlier)) + ")"), run("whenText('nonsense')"), run("whenText(null)"), run("whenText(undefined)")];
out.todayExpected = "today " + pad(today.getHours()) + ":" + pad(today.getMinutes());
out.earlierExpected = "29 Nov " + pad(earlier.getHours()) + ":" + pad(earlier.getMinutes());
out.states = [run("topicState({ latest: { can_take_turn: true } })"), run("topicState({ latest: { can_take_turn: false } })"), run("topicState({ latest: { can_take_turn: null } })"), run("topicState({})"), run("topicState(null)")];
run("topicsInfo = null; drawTopics();"); out.beforeLoad = [run("ul.children.length"), run("empty.hidden")];
run("topicsInfo = { topics: [] }; drawTopics();"); out.none = [run("ul.children.length"), run("empty.hidden")];
const topics = [{ id: "jT1", title: "Tambah <b>opsi</b> yang panjang sekali dan terpotong…", sessions: 3, updated_at: iso(earlier), latest: { id: "jT3", can_take_turn: true } },
                { id: "jT2", title: "Topik kedua", sessions: 1, updated_at: iso(today), latest: { id: "jT2", can_take_turn: false } }, { id: "jT4", title: "Tanpa waktu", sessions: 1, updated_at: "x", latest: { id: "jT4", can_take_turn: null } }];
run("topicsInfo = { topics: " + JSON.stringify(topics) + " }; drawTopics();");
out.rows = [run("ul.children.length"), run("empty.hidden"), run("html(ul)")];
const btn = (i) => vm.runInContext("ul.children[" + i + "].children[0]", ctx);
btn(0).listeners.click(); btn(1).listeners.click();
out.opened = run("opened");
out.noRealMore = run("ul.children.length");
console.log(JSON.stringify(out));
