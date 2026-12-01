// F66: the real directOn() and drawDirect() of app.js on stubs: PRD and Research (direct modes) show only while the in-page switch is on (nothing is kept in the browser).
const fs = require("fs"), vm = require("vm");
const src = fs.readFileSync(process.argv[2], "utf8");
function grab(name) {
  const i = src.indexOf("function " + name + "(");
  if (i < 0) throw new Error("no function " + name);
  let d = 0, j = src.indexOf("{", i);
  for (let k = j; k < src.length; k++) { if (src[k] === "{") d++; else if (src[k] === "}") { d--; if (d === 0) return src.slice(i, k + 1); } }
}
const helpers = `
var directModes = false;
var sw = { attrs: {}, textContent: "", setAttribute: function (k, v) { this.attrs[k] = v; } };
var items = [{ hidden: true }, { hidden: true }];
var document = { getElementById: function () { return sw; }, querySelectorAll: function () { return items; } };
`;
const ctx = vm.createContext({ Array, Object, JSON });
vm.runInContext(helpers + grab("directOn") + grab("drawDirect"), ctx);
const run = (s) => vm.runInContext(s, ctx);
const out = {};
run("drawDirect();");
out.off = { text: run("sw.textContent"), checked: run("sw.attrs['aria-checked']"), hidden: run("items.map(function (x) { return x.hidden; })") };
run("directModes = true; drawDirect();");
out.on = { text: run("sw.textContent"), checked: run("sw.attrs['aria-checked']"), hidden: run("items.map(function (x) { return x.hidden; })") };
run("directModes = 'yes'; drawDirect();");
out.junk = run("items.map(function (x) { return x.hidden; })");
console.log(JSON.stringify(out));
