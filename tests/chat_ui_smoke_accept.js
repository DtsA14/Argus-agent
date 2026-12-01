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
vm.runInContext(helpers + grab("buildAcceptPanel") + "\n" + grab("acceptResult") + "\n" + grab("reasonTyped"), ctx);
const run = (s) => vm.runInContext(s, ctx);
const out = {};
const panel = (acc) => { run("var P = el('div'); buildAcceptPanel(P, 'j1', " + JSON.stringify(acc) + ");"); };
const find = (pred) => run("all(P).filter(" + pred + ")");

// nothing to accept: the server's reason is shown, no button
panel({ action: null, why: "queue q1 is already approved" });
out.refused = { text: run("P.children.map(function (c) { return c.textContent; })"), buttons: run("all(P).filter(function (n) { return n.tag === 'button'; }).length") };

// needs an ack and a reason: the button waits
panel({ action: "plan_accept", stage: ["plan", "go", "step"], needs: ["ack", "reason"], ack_items: [1, 2] });
run("var go = all(P).filter(function (n) { return n.tag === 'button'; })[0]; var boxes = all(P).filter(function (n) { return n.tag === 'input'; });");
out.initial = { disabled: run("go.disabled"), inputs: run("boxes.length"), autoDefault: run("boxes[boxes.length - 1].checked") };
run("boxes[0].checked = true; boxes[0].listeners.change();");
out.afterTick = run("go.disabled");
run("boxes[1].value = 'too short'; boxes[1].listeners.input();");
out.shortReason = run("go.disabled");
run("boxes[1].value = '  a long enough reason  '; boxes[1].listeners.input();");
out.ready = run("go.disabled");
run("go.listeners.click();");
out.sentOn = run("sent.slice()");
run("sent.length = 0; boxes[2].checked = false; go.listeners.click();");
out.sentOff = run("sent.slice()");
run("sent.length = 0; go.disabled = true; go.listeners.click();");
out.sentWhileDisabled = run("sent.length");

// a plan with nothing to tick: the button is armed at once and the body has no ack or reason
panel({ action: "plan_accept", stage: ["go", "step"], needs: [], ack_items: [] });
run("go = all(P).filter(function (n) { return n.tag === 'button'; })[0]; sent.length = 0; go.listeners.click();");
out.plain = run("sent.slice()");
out.plainText = run("P.children[0].textContent");

// the typing guard: a ticked ack box and a changed auto-next tick count as typed; untouched defaults and a plain unfocused empty text do not
run("var a = el('input','accept-in'); a.type = 'checkbox'; var t = el('input','accept-in'); t.type = 'checkbox'; t.defaultChecked = true; t.checked = true; var r = el('input','reason'); r.type = 'text'; document.all = [a, t, r];");
out.untouched = run("reasonTyped()");
run("a.checked = true;"); out.ticked = run("reasonTyped()");
run("a.checked = false; t.checked = false;"); out.changedAuto = run("reasonTyped()");
run("t.checked = true; r.value = 'x';"); out.typed = run("reasonTyped()");

// the result sentences
run("var R = el('div'); acceptResult(R, { accepted: true, released: true, started: false, stopped_at: 'step', why: 'busy' });");
out.result = run("R.children.map(function (c) { return c.textContent; })");
console.log(JSON.stringify(out));
