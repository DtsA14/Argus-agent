// F80: the real preadPrdText, preadPrdButton and preadInline of app.js, run in node on a tiny DOM with the reading's view as the server sends it (GET /api/pread/<id>).
// Prints one JSON object: for each case the inline box's html, and for the clicked cases what the form holds afterwards and every call the page made.
const fs = require("fs"), vm = require("vm");
const src = fs.readFileSync(process.argv[2], "utf8");
function grab(name) {
  const i = src.indexOf("function " + name + "(");
  if (i < 0) throw new Error("no function " + name);
  let d = 0, j = src.indexOf("{", i);
  for (let k = j; k < src.length; k++) { if (src[k] === "{") d++; else if (src[k] === "}") { d--; if (d === 0) return src.slice(i, k + 1); } }
}
function grabVar(name) {
  const i = src.indexOf("var " + name + " = ");
  if (i < 0) throw new Error("no var " + name);
  return src.slice(i, src.indexOf(";", i) + 1);
}
const helpers = `
function Node(tag) { this.tag = tag; this.children = []; this.className = ""; this.text = null; this.on = {}; this.value = ""; }
Node.prototype.appendChild = function (c) { this.children.push(c); return c; };
Node.prototype.addEventListener = function (ev, f) { this.on[ev] = f; };
function html(n) { if (n.tag === "#text") return n.text; return "<" + n.tag + (n.className ? "." + n.className : "") + ">" + (n.text !== null ? n.text : "") + n.children.map(html).join("") + "</" + n.tag + ">"; }
function el(tag, cls, text) { var e = new Node(tag); if (cls) e.className = cls; if (text !== undefined && text !== null) e.text = String(text); return e; }
function clear(n) { n.children = []; }
var document = { createTextNode: function (t) { return { tag: "#text", text: String(t), children: [] }; } };
function who(kind, text) { return el("span", "who " + kind, text); }
function say(parent, kind, label, text, cls) { var p = el("p", cls || "say"); p.appendChild(who(kind, label)); p.appendChild(document.createTextNode(String(text))); parent.appendChild(p); return p; }
function formatText(parent, text, cls) { var p = el("p", cls); p.appendChild(document.createTextNode(String(text))); parent.appendChild(p); }
function preadLines(a, b) { return "lines " + a + "-" + b; }
var calls = [];
var repoSel = new Node("select"), message = new Node("textarea"), stream = new Node("div"), notes = [];
function setMode(m) { calls.push("setMode:" + m); clear(stream); stream.appendChild(el("p", "muted", "mode " + m)); }
function showPread(id) { calls.push("showPread:" + id); }
function grow() { calls.push("grow"); }
function showNote(t) { notes.push(t); }
function post() { calls.push("POST"); throw new Error("post"); }
function prepare() { calls.push("PREPARE"); throw new Error("prepare"); }
var VIEW = null;
function get(url) { calls.push("GET:" + url); return { then: function (f) { f(VIEW); return { catch: function () {} }; } }; }
var inlineReads = {};
function findButton(n, label) { if (n.tag === "button" && n.text === label) return n; for (var i = 0; i < n.children.length; i++) { var r = findButton(n.children[i], label); if (r) return r; } return null; }
`;
const code = helpers + grabVar("PRD_FILL_MAX") + "\n" + grabVar("PRD_ASK") + "\n" + ["preadPrdText", "preadPrdButton", "preadInline"].map(grab).join("\n");
const ctx = vm.createContext({ Math, String, Array, JSON, Object });
vm.runInContext(code, ctx);
const run = (s) => vm.runInContext(s, ctx);

const base = (over, rep) => Object.assign({ id: "j20261212_100000_ab12", state: "REPORT_READY", repo: "bulking-app", question: "Bagaimana data makan disimpan?", banner: "BANNER", prd_ok: true,
  report: Object.assign({ answer: "JAWABAN <b>lengkap</b>", summary: "RINGKASAN singkat", findings: [], unknown: [] }, rep || {}) }, over || {});
const cases = {
  summary: base(),
  answer_only: base({}, { summary: null }),
  long: base({}, { summary: "x".repeat(5000) }),
  long_astral: base({}, { summary: "\u{1F600}".repeat(5000) }),
  not_ok: base({ prd_ok: false }),
  ok_string: base({ prd_ok: "true" }),
  withheld: base({}, { withheld: "WITHHELD" }),
  no_answer: base({}, { answer: "" }),
};
const out = {};
let n = 0;
for (const [name, d] of Object.entries(cases)) {
  n++;
  out[name] = JSON.parse(run(`(function () {
    calls = []; notes = []; inlineReads = {}; clear(stream); clear(repoSel); message.value = ""; repoSel.value = "";
    VIEW = ${JSON.stringify(d)};
    var row = el("div");
    preadInline(row, { job: "job${n}", open: "project" });
    var r = { box: html(row), calls: calls.slice() };
    var b = findButton(row, "Jadikan bahan PRD");
    r.button = !!b;
    if (b) {
      calls = [];
      b.on.click();
      r.after = calls.slice();
      r.text = message.value;
      r.len = Array.from(message.value).length;
      r.repo = repoSel.value;
      r.options = repoSel.children.map(function (o) { return o.value; });
      r.notes = notes.slice();
      r.stream = html(stream);
      var back = findButton(stream, "Kembali ke chat foreman");
      r.back = !!back;
      if (back) { calls = []; back.on.click(); r.back_calls = calls.slice(); }
    }
    return JSON.stringify(r);
  })()`));
}
console.log(JSON.stringify(out));
