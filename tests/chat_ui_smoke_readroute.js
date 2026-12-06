// SPEC_FOREMAN_READ_ROUTE: the real oneTapSafe and proposalBody of app.js on stub data: a reading started from a foreman proposal by one tap only when the card has a manager source, no file left out as a secret and small caps.
const fs = require("fs"), vm = require("vm");
const src = fs.readFileSync(process.argv[2], "utf8");
function grab(name) {
  const i = src.indexOf("function " + name + "(");
  if (i < 0) throw new Error("no function " + name);
  let d = 0, j = src.indexOf("{", i);
  for (let k = j; k < src.length; k++) { if (src[k] === "{") d++; else if (src[k] === "}") { d--; if (d === 0) return src.slice(i, k + 1); } }
}
const cap = src.match(/  var ONE_TAP_MAX_USD = [^;]*;/)[0];
const code = "var mgr = { job: 'j20261206_000000_aaaa' };\n" + cap + grab("oneTapSafe") + "\n" + grab("proposalBody");
const ctx = vm.createContext({ Object, Number });
vm.runInContext(code, ctx);
const run = (s) => JSON.parse(JSON.stringify(vm.runInContext(s, ctx)));
const base = { action: "project_research_new", source: { from: "manager", job: "j20261206_000000_aaaa", turn: 1, edited: false }, counts: { kept: 20, withheld_name: 0, withheld_content: 0, binary: 1, large: 2 }, turn_cap_usd: 0.3, job_cap_usd: 0.3 };
const card = (over) => "oneTapSafe(" + JSON.stringify(Object.assign({}, base, over)) + ")";
const out = {};
out.clean = run(card({}));
out.noSource = run(card({ source: undefined }));
out.otherSource = run(card({ source: { from: "someone" } }));
out.withheldName = run(card({ counts: Object.assign({}, base.counts, { withheld_name: 1 }) }));
out.withheldContent = run(card({ counts: Object.assign({}, base.counts, { withheld_content: 2 }) }));
out.noCounts = run(card({ counts: undefined }));
out.stringCounts = run(card({ counts: Object.assign({}, base.counts, { withheld_name: "0" }) }));
out.turnCapHigh = run(card({ turn_cap_usd: 0.51 }));
out.jobCapHigh = run(card({ job_cap_usd: 0.51 }));
out.turnCapZero = run(card({ turn_cap_usd: 0 }));
out.capAtLimit = run(card({ turn_cap_usd: 0.5, job_cap_usd: 0.5 }));
out.capString = run(card({ turn_cap_usd: "0.3" }));
out.evidenceRead = run(card({ source: { from: "manager", job: "j20261206_000000_aaaa", turn: 1, edited: false, evidence: true } }));
out.oneTapFalseRead = run(card({ one_tap: false }));
out.evidenceWriter = run("oneTapSafe({ action: 'prd_new', turn_cap_usd: 0.1, source: { from: 'manager', evidence: true } })");
out.oneTapFalseWriter = run("oneTapSafe({ action: 'issue_new', turn_cap_usd: 0.1, one_tap: false })");
out.evidenceFalseWriter = run("oneTapSafe({ action: 'issue_new', turn_cap_usd: 0.1, source: { from: 'manager', evidence: false } })");
out.nullCard = run("oneTapSafe(null)");
out.writerStill = run("oneTapSafe({ action: 'prd_new', turn_cap_usd: 0.1 })");
out.writerWithCounts = run("oneTapSafe({ action: 'prd_new', turn_cap_usd: 0.1, counts: {} })");
out.other = run("oneTapSafe({ action: 'research_new', turn_cap_usd: 0.1 })");
const P = (route, repo) => "proposalBody({ n: 4, propose: { route: '" + route + "', repo: " + (repo ? "'" + repo + "'" : "null") + ", text: 'Apa yang kurang?' } })";
out.bodyRead = run(P("read", "pos-kafe"));
out.bodyReadNoRepo = run(P("read", null));
out.bodyEdit = run("proposalBody({ n: 4, propose: { route: 'read', repo: 'pos-kafe', text: 'a' } }, { repo: 'athena', message: 'b' })");
out.bodyResearch = run(P("research", null));
console.log(JSON.stringify(out));
