// F56: the real prepare() and oneTapSafe() of app.js on stubs: a writer's Start confirms its own card once the server's delay has passed, but only when the card is clean and one turn is small.
const fs = require("fs"), vm = require("vm");
const src = fs.readFileSync(process.argv[2], "utf8");
function grab(name) {
  const i = src.indexOf("function " + name + "(");
  if (i < 0) throw new Error("no function " + name);
  let d = 0, j = src.indexOf("{", i);
  for (let k = j; k < src.length; k++) { if (src[k] === "{") d++; else if (src[k] === "}") { d--; if (d === 0) return src.slice(i, k + 1); } }
}
const maxLine = src.match(/  var ONE_TAP_MAX_USD = [^\n]*\n/)[0];
const helpers = `
var busy = false, pending = null, mode = "manager", openIssue = null, fromProposal = null, message = { value: "" }, slot = { appendChild: function (c) { this.last = c; } };
var timers = [], confirms = 0, preps = [], answer = null, cardNode = null;
function setTimeout(f, ms) { timers.push({ f: f, ms: ms }); return timers.length; }
function clearTimeout() {}
function grow() {}
function dropPending() { pending = null; }
function showNote() {}
function post(path, body) { preps.push(body); return Promise.resolve(answer); }
function renderCard(prep, done) { cardNode = { sent: false, confirmNow: function () { confirms++; }, scrollIntoView: function () {}, card: prep.card }; return cardNode; }
function fastReload() {}
function loadManager() {}
`;
const ctx = vm.createContext({ Math, Promise, Object, Array, JSON });
vm.runInContext(helpers + maxLine + grab("oneTapSafe") + "\n" + grab("prepare"), ctx);
const run = (s) => vm.runInContext(s, ctx);
const out = {};
const card = (o) => Object.assign({ action: "prd_new", flags: [], turn_cap_usd: 0.2 }, o);
const settle = () => new Promise((r) => setImmediate(r));
(async () => {
  async function go(prep, opts) {
    run("timers.length = 0; confirms = 0; busy = false; pending = null;");
    run("answer = " + JSON.stringify(prep) + ";");
    run("prepare({ action: " + JSON.stringify((prep.card || {}).action || "prd_new") + " }" + (opts ? ", " + JSON.stringify(opts) : "") + ");");
    await settle(); await settle();
    return { timers: run("timers.map(function (t) { return t.ms; })"), confirms: run("confirms") };
  }
  const base = (c, extra) => Object.assign({ card: c, min_delay_s: 1, expires_s: 300, token: "t" }, extra || {});
  out.safeSafe = run("[oneTapSafe(" + JSON.stringify(card()) + "), oneTapSafe(" + JSON.stringify(card({ action: "issue_new" })) + "), oneTapSafe(" + JSON.stringify(card({ turn_cap_usd: 0.5 })) + ")]");
  out.safeNot = ["research_new", "queue_go", "job_approve", "code_apply", "manager_new"].map((a) => run("oneTapSafe(" + JSON.stringify(card({ action: a })) + ")"))
    .concat([run("oneTapSafe(" + JSON.stringify(card({ flags: ["machine flag"] })) + ")"), run("oneTapSafe(" + JSON.stringify(card({ turn_cap_usd: 0.51 })) + ")"), run("oneTapSafe(" + JSON.stringify(card({ turn_cap_usd: 0 })) + ")"),
             run("oneTapSafe(" + JSON.stringify(card({ turn_cap_usd: undefined })) + ")"), run("oneTapSafe(" + JSON.stringify(card({ turn_cap_usd: "0.2" })) + ")"), run("oneTapSafe(null)"), run("oneTapSafe(undefined)")]);
  out.tap = await go(base(card()), { oneTap: true });
  out.tapDelay = await go(base(card(), { min_delay_s: 2.5 }), { oneTap: true });
  out.noTap = await go(base(card()));
  out.flagged = await go(base(card({ flags: ["x"] })), { oneTap: true });
  out.big = await go(base(card({ turn_cap_usd: 3 })), { oneTap: true });
  out.research = await go(base(card({ action: "research_new" })), { oneTap: true });
  // the timer does nothing when the card on screen is another one, or when a confirm is already on its way
  run("timers.length = 0; confirms = 0; busy = false; pending = null; answer = " + JSON.stringify(base(card())) + "; prepare({ action: 'prd_new' }, { oneTap: true });");
  await settle(); await settle();
  run("pending = { other: true };"); run("timers[0].f();"); out.otherCard = run("confirms");
  run("pending = cardNode; cardNode.sent = true;"); run("timers[0].f();"); out.sentAlready = run("confirms");
  run("cardNode.sent = false; pending = cardNode;"); run("timers[0].f();"); out.fires = run("confirms");
  console.log(JSON.stringify(out));
})();
