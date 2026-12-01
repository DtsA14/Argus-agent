// F66: the real directOn() and drawDirect() of app.js on stubs: PRD and Research (direct modes) show only when the per-device switch is on; a storage that throws means off.
const fs = require("fs"), vm = require("vm");
const src = fs.readFileSync(process.argv[2], "utf8");
function grab(name) {
  const i = src.indexOf("function " + name + "(");
  if (i < 0) throw new Error("no function " + name);
  let d = 0, j = src.indexOf("{", i);
  for (let k = j; k < src.length; k++) { if (src[k] === "{") d++; else if (src[k] === "}") { d--; if (d === 0) return src.slice(i, k + 1); } }
}
const keyLine = src.match(/  var DIRECT_KEY = "[^"]*";/)[0];
const helpers = `
var store = {}, broken = false;
var window = { localStorage: { getItem: function (k) { if (broken) { throw new Error("blocked"); } return k in store ? store[k] : null; }, setItem: function (k, v) { if (broken) { throw new Error("blocked"); } store[k] = v; } } };
var sw = { attrs: {}, textContent: "", setAttribute: function (k, v) { this.attrs[k] = v; } };
var items = [{ hidden: true }, { hidden: true }];
var document = { getElementById: function () { return sw; }, querySelectorAll: function () { return items; } };
`;
const ctx = vm.createContext({ Array, Object, JSON });
vm.runInContext(helpers + keyLine + grab("directOn") + grab("drawDirect"), ctx);
const run = (s) => vm.runInContext(s, ctx);
const out = {};
run("drawDirect();");
out.off = { text: run("sw.textContent"), checked: run("sw.attrs['aria-checked']"), hidden: run("items.map(function (x) { return x.hidden; })") };
run("store[DIRECT_KEY] = '1'; drawDirect();");
out.on = { text: run("sw.textContent"), checked: run("sw.attrs['aria-checked']"), hidden: run("items.map(function (x) { return x.hidden; })") };
run("broken = true; drawDirect();");
out.broken = { text: run("sw.textContent"), hidden: run("items.map(function (x) { return x.hidden; })") };
run("broken = false; store[DIRECT_KEY] = 'yes'; drawDirect();");
out.junk = run("items.map(function (x) { return x.hidden; })");
console.log(JSON.stringify(out));
