// F77: the real installPlain, readerKind, readersLine and installReader of app.js, run in node on a tiny DOM and on install cards shaped like the server's.
// Prints one JSON object: for each case the summary's (and the readers' box's) html, so the test can check the sentences and that no model text reaches the summary.
const fs = require("fs"), vm = require("vm");
const src = fs.readFileSync(process.argv[2], "utf8");
function grab(name) {
  const i = src.indexOf("function " + name + "(");
  if (i < 0) throw new Error("no function " + name);
  let d = 0, j = src.indexOf("{", i);
  for (let k = j; k < src.length; k++) { if (src[k] === "{") d++; else if (src[k] === "}") { d--; if (d === 0) return src.slice(i, k + 1); } }
}
const helpers = `
function Node(tag) { this.tag = tag; this.children = []; this.className = ""; this.text = null; }
Node.prototype.appendChild = function (c) { this.children.push(c); return c; };
function html(n) { if (n.tag === "#text") return n.text; return "<" + n.tag + (n.className ? "." + n.className : "") + ">" + (n.text !== null ? n.text : "") + n.children.map(html).join("") + "</" + n.tag + ">"; }
function el(tag, cls, text) { var e = new Node(tag); if (cls) e.className = cls; if (text !== undefined && text !== null) e.text = String(text); return e; }
var document = { createTextNode: function (t) { return { tag: "#text", text: String(t), children: [] }; } };
function usd(n) { return typeof n === "number" ? "$" + n.toFixed(4) : "-"; }
function who(kind, text) { return el("span", "who " + kind, text); }
function say(parent, kind, label, text, cls) { var p = el("p", cls || "say"); p.appendChild(who(kind, label)); p.appendChild(document.createTextNode(String(text))); parent.appendChild(p); return p; }
function who_(r) { return r && typeof r === "object" && r.kind && r.id ? r.kind + " " + r.id : ""; }
var MODEL = "written by a model";
function modelLine(parent, text, cls) { var p = el("p", cls || "small"); p.appendChild(el("span", "tag", MODEL + ": ")); p.appendChild(document.createTextNode(String(text))); parent.appendChild(p); }
`;
const code = helpers + ["readerKind", "readersLine", "installReader", "installPlain"].map(grab).join("\n");
const ctx = vm.createContext({ Math, String, Array, JSON, Object });
vm.runInContext(code, ctx);
const run = (s) => vm.runInContext(s, ctx);

const chk = (key, ok, why) => ({ key, label: "label " + key, ok, why });
const okChecks = [chk("a", true, "WHY-A"), chk("b", true, "WHY-B"), chk("h", null, "WHY-H <img src=x onerror=alert(1)>")];
const okRead = { verdict: "ok", reader: { kind: "argus", id: "r1" }, at: "t1", note: "NOTE-ONE <b>x</b>", second: { verdict: "ok", reader: { kind: "argus", id: "r2" }, at: "t2", note: "NOTE-TWO" } };
const cases = {
  open: { open: true, checks: okChecks, files: [{ path: "a.py", marks: [] }, { path: "b.py", marks: [] }], patch_read: okRead, cost: { spent: 0.1234, cap: 0.5 } },
  closed: { open: false, checks: [chk("a", true, "x"), chk("f", false, "WHY-F model words"), chk("g", false, "WHY-G")], files: [{ path: "a.py", marks: ["dilindungi repo (.argus/protected)"] }, { path: "b.py", marks: [] }], files_cut: 3,
            patch_read: { verdict: "concerns", severity: "major", note: "DOUBT-NOTE", reader: { kind: "argus", id: "r1" }, at: "t", second: { verdict: "ok", note: "N2", reader: { kind: "argus", id: "r2" }, at: "t" } }, cost: { spent: 0.9, cap: 0.5 } },
  allow: { open: false, checks: [chk("b", false, "WHY-B")], apply: { needs_allow: ["e1"] }, files: [{ path: "a.py", marks: [] }], patch_read: { verdict: "concerns", severity: "nit", note: "NIT-NOTE", reader: {}, at: "t" }, cost: { spent: 0.2, cap: null } },
  empty: { open: false, checks: [], files: [], patch_read: null },
};
const out = {};
for (const [name, d] of Object.entries(cases)) {
  out[name] = run("html(installPlain(" + JSON.stringify(d) + "))");
}
for (const name of ["open", "closed", "allow"]) {
  out["reader:" + name] = run("(function () { var b = el('div'); installReader(b, 'Patch reader', " + JSON.stringify(cases[name].patch_read) + ", 'LABEL', null); return html(b); })()");
}
out["reader:none"] = run("(function () { var b = el('div'); installReader(b, 'Patch reader', null, 'LABEL', null); return html(b); })()");
console.log(JSON.stringify(out));
