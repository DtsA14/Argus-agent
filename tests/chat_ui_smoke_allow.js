// Runs the real installActions and replyBox of app.js (SPEC_CHAT_APPLY_REPLY PR3) in node on a tiny DOM: which buttons exist, when they open, what they send.
const fs = require("fs"), vm = require("vm");
const src = fs.readFileSync(process.argv[2], "utf8");
function grab(name) {
  const i = src.indexOf("function " + name + "(");
  if (i < 0) throw new Error("no function " + name);
  let d = 0, j = src.indexOf("{", i);
  for (let k = j; k < src.length; k++) { if (src[k] === "{") d++; else if (src[k] === "}") { d--; if (d === 0) return src.slice(i, k + 1); } }
}
const helpers = `
function Node(tag) { this.tag = tag; this.children = []; this.className = ""; this.text = null; this.listeners = {}; this.disabled = false; this.type = ""; this.checked = false; this.value = ""; this.open = false; }
Node.prototype.appendChild = function (c) { this.children.push(c); return c; };
Node.prototype.addEventListener = function (e, f) { this.listeners[e] = f; };
Node.prototype.setAttribute = function () {};
function html(n) { if (n.tag === "#text") return n.text; return "<" + n.tag + (n.className ? "." + n.className : "") + (n.disabled ? "[off]" : "") + ">" + (n.text !== null ? n.text : "") + n.children.map(html).join("") + "</" + n.tag + ">"; }
function all(n, out) { out = out || []; out.push(n); n.children.forEach(function (c) { all(c, out); }); return out; }
var document = { createTextNode: function (t) { var n = new Node("#text"); n.text = String(t); return n; } };
function el(tag, cls, text) { var e = new Node(tag); if (cls) e.className = cls; if (text !== undefined && text !== null) e.text = String(text); return e; }
function clear(n) { n.children = []; }
var prepared = [], mode = "cards", cardSeq = 1;
function prepare(b) { prepared.push(b); }
var diffReply = null, diffThen = null;
function alive1() { return true; }
function aliveOff() { return false; }
function get() { return { then: function (f) { diffThen = f; return { catch: function () {} }; } }; }
function who() { return el("span"); }
function say(parent, w, label, text, cls) { parent.appendChild(el("p", cls, label + ": " + text)); }
`;
const code = helpers + `
var calls = [], VIEWER = "http://v/";
function setMode(m) { calls.push("mode:" + m); } function showInstall(id) { calls.push("install:" + id); }
function stateClass() { return ""; } function usd(n) { return "$" + n; } function viewerLink() { return null; } function reasonTyped() { return false; }
` + grab("decideCard") + "\n" + grab("diffBlock") + "\n" + grab("replyBox") + "\n" + grab("installActions");
const ctx = vm.createContext({ Math, String, Array, JSON, encodeURIComponent });
vm.runInContext(code, ctx);
const run = (s) => vm.runInContext(s, ctx);
const SHA = "a1b2c3d4e5f6";
const out = {};
const FX = [{ id: "e3", tier: "same", says: "the other three cards keep their ids", actual: "[\"kartu-kategori\", \"kartu-pengguna\"]" }];
function install(apply, examples) {
  run("prepared = []; diffThen = null; var d3 = { patch_sha12: '" + SHA + "', examples_failed: " + JSON.stringify(examples) + ", apply: " + JSON.stringify(apply) + " }; var box = installActions('j1', d3, alive1);");
  run("var boxes = all(box).filter(function (n) { return n.tag === 'input' && n.type === 'checkbox'; }); var why = all(box).filter(function (n) { return n.tag === 'input' && n.className === 'reason'; })[0]; var go = all(box).filter(function (n) { return n.tag === 'button'; })[0];");
  return {
    boxes: run("boxes.length"), has_reason: run("!!why"), text: run("html(box)"),
  };
}
// 1. nothing to allow: today's behaviour, one tick (the patch), no allow in the body
const plain = install({ action: "code_apply", why: null, started: null, needs_reason: false, needs_allow: [] }, []);
out.plain = { boxes: plain.boxes, has_reason: plain.has_reason, mentions_failed: /failed on the patched code/.test(plain.text) };
run("diffThen({ text: '--- a\\n+++ b\\n+added', sha12: '" + SHA + "', why: null }); boxes[0].checked = true; boxes[0].listeners.change(); go.listeners.click();");
out.plain_sent = JSON.parse(run("JSON.stringify(prepared)"));
// 2. failed examples: the examples as text, a second tick, a required reason; the body carries allow and reason
const allow = install({ action: "code_apply", why: null, started: null, needs_reason: true, needs_allow: ["e3"] }, FX);
out.allow = { boxes: allow.boxes, has_reason: allow.has_reason, shows_example: /example e3 \(same; written by the writer, a model\)/.test(allow.text) && /the other three cards keep their ids/.test(allow.text), shows_actual: /The code returned: \[/.test(allow.text),
              nothing_skipped: /every other condition still stands/.test(allow.text), placeholder_is_allow: false };
run("diffThen({ text: '--- a\\n+++ b\\n+added', sha12: '" + SHA + "', why: null });");
out.allow_start = run("go.disabled");
run("boxes[0].checked = true; boxes[0].listeners.change(); why.value = '  contoh e3 salah tulis oleh writer  '; why.listeners.input();");
out.no_allow_tick_go_off = run("go.disabled");
run("boxes[1].checked = true; boxes[1].listeners.change();");
out.all_ready_go_off = run("go.disabled");
run("why.value = '123456789'; why.listeners.input();");
out.reason_nine_go_off = run("go.disabled");
run("why.value = '  contoh e3 salah tulis oleh writer  '; why.listeners.input(); boxes[0].checked = false; boxes[0].listeners.change();");
out.patch_tick_off_go_off = run("go.disabled");
run("boxes[0].checked = true; boxes[0].listeners.change(); go.listeners.click();");
out.allow_sent = JSON.parse(run("JSON.stringify(prepared)"));
run("prepared = []; boxes[1].checked = false; boxes[1].listeners.change(); go.listeners.click();");
out.unticked_sent = run("prepared.length");
// 3. the examples that cannot be shown (withheld): the server offers no allow, so the page shows no second tick
const none = install({ action: "code_apply", why: null, started: null, needs_reason: true, needs_allow: [] }, { withheld: true });
out.withheld = { boxes: none.boxes };
console.log(JSON.stringify(out));
