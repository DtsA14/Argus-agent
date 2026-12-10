// F60 (SPEC_ACCEPT_PLAN): the real buildAcceptPanel(), acceptButton() guard (reasonTyped) and acceptResult() of app.js on stubs: the panel sends the job, what was ticked or typed and the
// auto-next choice and nothing else; the button waits for the tick and the reason the server names; a ticked box or a changed auto-next tick counts as typed.
const fs = require("fs"), vm = require("vm");
const src = fs.readFileSync(process.argv[2], "utf8");
function grab(name) {
  const i = src.indexOf("function " + name + "(");
  if (i < 0) throw new Error("no function " + name);
  let d = 0, j = src.indexOf("{", i);
  for (let k = j; k < src.length; k++) { if (src[k] === "{") d++; else if (src[k] === "}") { d--; if (d === 0) return src.slice(i, k + 1); } }
}
const helpers = `
function Node(tag, cls, text) { this.tag = tag; this.className = cls || ""; this.textContent = text || ""; this.children = []; this.listeners = {}; this.checked = false; this.defaultChecked = false; this.value = ""; this.disabled = false; this.attrs = {}; this.parentNode = null; }
Object.defineProperty(Node.prototype, "firstChild", { get: function () { return this.children[0] || null; } });
Node.prototype.appendChild = function (c) { c.parentNode = this; this.children.push(c); return c; };
Node.prototype.removeChild = function (c) { this.children.splice(this.children.indexOf(c), 1); c.parentNode = null; return c; };
Node.prototype.addEventListener = function (n, f) { this.listeners[n] = f; };
Node.prototype.setAttribute = function (k, v) { this.attrs[k] = v; };
function el(tag, cls, text) { return new Node(tag, cls, text); }
function clear(n) { while (n.firstChild) { n.removeChild(n.firstChild); } }
var document = { createTextNode: function (t) { return new Node("#text", "", t); }, activeElement: null, all: [], querySelectorAll: function () { return this.all; } };
var sent = [];
function prepare(b) { sent.push(b); }
function all(n, out) { out = out || []; out.push(n); n.children.forEach(function (c) { all(c, out); }); return out; }
`;
const ctx = vm.createContext({ Math, Promise, Object, Array, JSON });
vm.runInContext(helpers + grab("buildAcceptPanel"), ctx);
const run = (s) => vm.runInContext(s, ctx);
const out = {};
const panel = (acc) => { run("var P = el('div'); buildAcceptPanel(P, 'j1', " + JSON.stringify(acc) + ");"); };
const buttons = () => run("all(P).filter(function (n) { return n.tag === 'button'; })");

// the readers: the server's sentence and ONE button that prepares the card with the job and nothing else
panel({ action: "examples_read_run", why: "the numbers of issue 1 have no two agreeing readings", stage: [], needs: [], ack_items: [] });
out.read = { text: run("P.children[0].textContent"), buttons: run("all(P).filter(function (n) { return n.tag === 'button'; }).length") };
run("var rb = all(P).filter(function (n) { return n.tag === 'button'; })[0]; rb.listeners.click();");
out.readSent = run("sent.slice()");

// the concerns: items ticked by default, the person's own tick and reason (10+ characters) before the button works, and the body is job + items + reason only
panel({ action: "examples_accept", why: "concerns", items: [1, 3], stage: [], needs: [], ack_items: [] });
run("sent.length = 0; var ins = all(P).filter(function (n) { return n.tag === 'input'; }); var go = all(P).filter(function (n) { return n.tag === 'button'; })[0];");
out.acceptInputs = run("ins.length");
out.acceptDefaults = run("ins.slice(0, 2).map(function (i) { return i.checked; })");
out.acceptStart = run("go.disabled");
run("ins[2].checked = true; ins[2].listeners.change();");
out.afterTick = run("go.disabled");
run("ins[3].value = 'short'; ins[3].listeners.input();");
out.shortReason = run("go.disabled");
run("ins[3].value = '  alasan yang cukup panjang  '; ins[3].listeners.input();");
out.ready = run("go.disabled");
run("go.listeners.click();");
out.sentBoth = run("sent.slice()");
run("sent.length = 0; ins[1].checked = false; ins[1].listeners.change(); go.listeners.click();");
out.sentOne = run("sent.slice()");
run("sent.length = 0; ins[0].checked = false; ins[0].listeners.change();");
out.noneTicked = run("go.disabled");
run("go.listeners.click();");
out.sentWhenNoneTicked = run("sent.length");
run("ins[0].checked = true; ins[2].checked = false; ins[2].listeners.change();");
out.untickedRead = run("go.disabled");

// the plan_accept branch is untouched for plan_accept and a refusal still shows only its sentence
panel({ action: null, why: "busy" });
out.refused = { text: run("P.children.map(function (c) { return c.textContent; })"), buttons: run("all(P).filter(function (n) { return n.tag === 'button'; }).length") };
console.log(JSON.stringify(out));
