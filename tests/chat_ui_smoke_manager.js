// P3: the real renderManager, proposalBox, sendTurn, pollManager and timeLeft of app.js, run in node on a tiny DOM and on the JSON the server sends.
const fs = require("fs"), vm = require("vm");
const src = fs.readFileSync(process.argv[2], "utf8");
function grab(name) {
  const i = src.indexOf("function " + name + "(");
  if (i < 0) throw new Error("no function " + name);
  let d = 0, j = src.indexOf("{", i);
  for (let k = j; k < src.length; k++) { if (src[k] === "{") d++; else if (src[k] === "}") { d--; if (d === 0) return src.slice(i, k + 1); } }
}
const helpers = `
function Node(tag) { this.tag = tag; this.children = []; this.className = ""; this.text = null; this.listeners = {}; this.attrs = {}; this.type = ""; this.disabled = false; }
Node.prototype.appendChild = function (c) { this.children.push(c); return c; };
Node.prototype.addEventListener = function (e, f) { this.listeners[e] = f; };
Node.prototype.setAttribute = function (k, v) { this.attrs[k] = v; };
function html(n) { if (n.tag === "#text") return n.text; return "<" + n.tag + (n.className ? "." + n.className : "") + (n.disabled ? "[disabled]" : "") + ">" + (n.text !== null ? n.text : "") + n.children.map(html).join("") + "</" + n.tag + ">"; }
function el(tag, cls, text) { var e = new Node(tag); if (cls) e.className = cls; if (text !== undefined && text !== null) e.text = String(text); return e; }
function clear(node) { node.children = []; node.text = null; }
function all(n) { var a = []; (function w(x) { a.push(x); (x.children || []).forEach(w); })(n); return a; }
function usd(n) { return typeof n === "number" ? "$" + n.toFixed(4) : "-"; }
function stateClass(s) { return /FAILED/.test(String(s)) ? "bad" : "warn"; }
function fact(c, k, v) { c.appendChild(el("p", "fact", k + ": " + v)); }
function who(kind, text) { return el("span", "who " + kind, text); }
function say(parent, kind, label, text, cls) { var p = el("p", cls || "say"); p.appendChild(who(kind, label)); p.appendChild({ tag: "#text", text: String(text), children: [] }); parent.appendChild(p); return p; }
function act(label, build, cls) { var b = el("button", cls, label); b.type = "button"; b.addEventListener("click", function () { prepare(build()); }); return b; }
var document = { hidden: true, title: "Argus", createTextNode: function (t) { return { tag: "#text", text: String(t), children: [] }; } };
var busy = false;
var stream = new Node("section"), notes = [], prepared = [], posted = [], modes = [], timers = [];
function grow() {}
var message = { value: "" }, repoSel = { value: "", hidden: false, options: [{ value: "ledger-cli" }, { value: "athena" }] };
var mode = "manager", fromProposal = null, pending = null;
var preparedOpts = [];
function prepare(b, o) { prepared.push(JSON.stringify(b)); preparedOpts.push(o ? JSON.stringify(o) : null); }
function showNote(t) { notes.push(t); }
function setMode(m) { modes.push(m); fromProposal = null; }
var shown = [], shownPlan = [], shownCard = [];
function showPlan(id) { shownPlan.push(id); }
function showCard(k, id) { shownCard.push([k, id]); }
var shownRoom = [];
function showRoom(id) { shownRoom.push(id); }
function showResearch(id) { shown.push(id); }
var postAnswer = null;
function post(path, body) { posted.push(path + " " + JSON.stringify(body)); return postAnswer || Promise.resolve({ job: "x", started: true }); }
var gets = 0, threadsAnswer = { threads: [] }, topicsAnswer = { topics: [] }, managerAnswer = null, topicsInfo = null;
var approveGets = [], approveResolvers = [], DOMAIN_LABEL = "";
function get(path) {
  gets++;
  if (path.indexOf("/api/approve/code/") === 0) { approveGets.push(path); return new Promise(function (r) { approveResolvers.push(r); }); }
  return Promise.resolve(path.indexOf("/api/topics") === 0 ? topicsAnswer : path.indexOf("/api/manager/") === 0 ? managerAnswer : threadsAnswer);
}
var drawn = [];
function drawInstall(d) { drawn.push(d.patch_sha12); var a = el("article", "card install"); a.appendChild(el("p", "note", "INSTALL " + d.patch_sha12)); return a; }
function installActions(id, d, alive) { var b = el("div", "nav"); b.alive = alive; b.appendChild(el("p", "note", "ACTIONS " + id)); return b; }
function drawTopics() {}
var queued = [];
function setTimeout(f, ms) { timers.push(ms); queued.push(f); return queued.length; }
function clearTimeout() {}
function setInterval(f, ms) { timers.push(ms); queued.push(f); return queued.length; }
function clearInterval() {}
var mgr = { job: null, data: null, seq: 0, epoch: 0, sending: false, stuck: false, timer: null, left: 0, before: 0, expect: 0, retry: null, topic: null, want: null, newTopic: false };
`;
const listItem = src.match(/  var LIST_ITEM = .*;\n/)[0] + src.match(/  var autoState = .*;.*\n/)[0] + src.match(/  var AUTO_SECONDS = .*;\n/)[0] + src.match(/  var AFFIRM_WORDS = .*;\n/)[0];
const stepVars = src.slice(src.indexOf("  var stepSeen = {};"), src.indexOf("  function topicStepsBox("));      // the real state, the three bodies, stepKey and showStepCard
const code = helpers + listItem + stepVars + ["openRoomButton", "stepRoomHint", "topicStepsBox", "stepsGroupBox", "topicStepGroups", "placeSteps", "stepsAfterRender", "changeView", "showIssue", "loadIssues", "proposalBody", "issueReplyBox", "fastReload", "formatText", "inlineFmt", "cardOnScreen", "proposalEditor", "scheduleProgress", "progressSig", "updateProgress", "anyProgress"].map((n) => { try { return grab(n); } catch (e) { return "function " + n + "() {}"; } }).join("\n") + ["timeLeft", "isAffirmation", "autoLine", "autoKey", "newestEntry", "startAuto", "autoCountdown", "typedYes", "proposalBox", "nextStepsBox", "continueCard", "newTopicCard", "renderManager", "sendTurn", "pollManager", "loadManager"].map(grab).join("\n");
const ctx = vm.createContext({ Math, String, Array, JSON, Object, Promise });
vm.runInContext(code, ctx);
const run = (s) => vm.runInContext(s, ctx);
const out = {};
const setTimeout2 = global.setTimeout;
const D = (over) => Object.assign({ job: "j20261126_023857_708b", state: "OPEN", max_usd: 0.2, spent_usd: 0.0004, expires_in_s: 43189, busy: false, conversation: [] }, over);
const P = { route: "prd", repo: "ledger-cli", text: "Tambah <b>ringkasan</b>", why: "alasan <i>x</i>" };
const CONV = [{ from: "human", n: 0, text: "ide <b>x</b>" }, { from: "manager", n: 1, source: "manager", say: "ok <script>", propose: P }, { from: "manager", n: 2, say: "tanya", propose: { route: "ask", repo: null, text: "", why: "" } },
  { from: "manager", n: 3, say: "tidak bisa", propose: { route: "none", repo: null, text: "", why: "" } }, { from: "manager", n: 4, say: "riset", propose: { route: "research", repo: null, text: "Bandingkan dua pustaka", why: "w" } },
  { from: "manager", n: 5, say: "gagal", error: "unusable", propose: null }];
run("mgr.job = null; mgr.data = null; mgr.expect = 0; renderManager();"); out.none = run("html(stream)");
run("mgr.expect = 5; renderManager();"); out.starting = run("html(stream)");
run("mgr.expect = 0; mgr.job = 'j20261126_023857_708b'; mgr.data = " + JSON.stringify(D({ conversation: CONV })) + "; renderManager();"); out.open = run("html(stream)");
run("mgr.data = " + JSON.stringify(D({ busy: true })) + "; renderManager();"); out.busy = run("html(stream)");
run("mgr.data = " + JSON.stringify(D({ state: "BLOCKED", max_usd: null })) + "; renderManager();"); out.blocked = run("html(stream)");
// the buttons of the proposal of turn 1 (prd) and of turn 4 (research)
run("mgr.data = " + JSON.stringify(D({ conversation: CONV })) + "; renderManager();");
const found = [];
(function walk(n) { if (n.tag === "button") found.push(n); n.children.forEach(walk); })(run("stream"));
out.buttons = found.map((b) => b.text + (b.disabled ? "[off]" : ""));
found.filter((b) => b.text === "Siapkan" || b.text === "Mulai").forEach((b) => b.listeners.click());
out.prepared = run("prepared");
out.preparedOpts = run("JSON.stringify(preparedOpts)");
// F53: Edit first opens the editor inside the topic (no move to a form); the changed text goes in the same card body, with the source
const walkPred = (root, pred) => { const a = []; (function w(n) { if (pred(n)) a.push(n); (n.children || []).forEach(w); })(root); return a; };
const prepE = run("prepared.length"), modesE = run("modes.length");
const editBtn = found.filter((b) => b.text === "Ubah dulu")[0];
const editorBox = () => walkPred(run("stream"), (n) => n.tag === "div" && n.className === "nav")[0];
out.editClosed = editorBox().hidden;
editBtn.listeners.click();
out.editOpen = editorBox().hidden;
const taE = walkPred(run("stream"), (n) => n.tag === "textarea")[0], goE = walkPred(run("stream"), (n) => n.tag === "button" && n.text === "Mulai dengan ubahan gue")[0];
out.editStart = [taE.value, goE.disabled, taE.maxLength];
taE.value = "  "; taE.listeners.input(); out.editBlank = goE.disabled; goE.listeners.click(); out.editBlankSent = run("prepared.length") - prepE;
taE.value = "Teks <b>yang diubah</b>"; taE.listeners.input(); goE.listeners.click();
out.editOpts = run("JSON.stringify(preparedOpts.slice(-1))"); out.editSent = run("prepared.slice(" + prepE + ")"); out.editNoMove = [run("modes.length") - modesE, run("fromProposal")];
run("prepared.length = " + prepE + ";");
// the no-repo prd proposal has its Prepare off
run("mgr.data = " + JSON.stringify(D({ conversation: [{ from: "manager", n: 1, say: "x", propose: Object.assign({}, P, { repo: null }) }] })) + "; renderManager();");
const f2 = []; (function walk(n) { if (n.tag === "button") f2.push(n); n.children.forEach(walk); })(run("stream"));
out.norepo = f2.map((b) => b.text + (b.disabled ? "[off]" : ""));
// F44 (SPEC_FOREMAN_ISSUE_PREPARE): an issue proposal has Prepare (with its source) and Edit first (the form filled, the source kept)
const ISSUE = { route: "issue", repo: "ledger-cli", text: "Tambah opsi --month <b>x</b>", why: "alasan <i>y</i>" };
const issueView = (pr) => { run("mgr.data = " + JSON.stringify(D({ conversation: [{ from: "manager", n: 1, say: "x", propose: pr }] })) + "; renderManager();"); const bs = []; (function walk(n) { if (n.tag === "button") bs.push(n); n.children.forEach(walk); })(run("stream")); return bs; };
const prepBefore = run("prepared.length");
run("modes.length = 0; notes.length = 0; message.value = ''; repoSel.value = ''; fromProposal = null;");
let ib = issueView(ISSUE);
out.issueButtons = ib.map((b) => b.text + (b.disabled ? "[off]" : "")); out.issueHtml = run("html(stream)");
ib.filter((b) => b.text === "Mulai")[0].listeners.click();
out.issueOpts = run("JSON.stringify(preparedOpts.slice(-1))");
out.issueBodies = run("prepared.slice(" + prepBefore + ")");
run("prepared.length = " + prepBefore + ";");
run("modes.length = 0; notes.length = 0; message.value = ''; repoSel.value = ''; fromProposal = null;");
ib = issueView(Object.assign({}, ISSUE, { repo: null })); out.issueNoRepo = ib.map((b) => b.text + (b.disabled ? "[off]" : "")); out.issueNoRepoHtml = run("html(stream)");
// no repository named: the editor has a repository box; Prepare with my changes stays off until one is chosen and there is text
const selE = walkPred(run("stream"), (n) => n.tag === "select")[0], goN = walkPred(run("stream"), (n) => n.tag === "button" && n.text === "Mulai dengan ubahan gue")[0];
out.pickOptions = selE.children.map((o) => o.text); out.pickOff = goN.disabled;
selE.value = "athena"; selE.listeners.change(); out.pickOn = goN.disabled;
goN.listeners.click(); out.pickSent = run("prepared.slice(" + prepBefore + ")"); run("prepared.length = " + prepBefore + ";");
out.issuePrepared = run("prepared.length") - prepBefore;
// P4: the next steps are the harness's sentences, as text, with a button that only moves the person
const NS = [{ job: "j20261126_052522_fcc7", kind: "research", state: "REPORT_READY", usd: 0.105, hint: "research", text: "The research is done. Read the report in the Research view. <b>x</b>" },
  { job: "j20261126_060000_aaaa", kind: "prd", state: "AWAITING_HUMAN", usd: 0, hint: "queue", text: "The PRD waits in the Queue tab." },
  { job: "j20261126_060100_aaaa", kind: "research", state: "RESEARCHING", usd: null, hint: "wait", text: "This research job is still going: RESEARCHING." }];
run("modes.length = 0; shown.length = 0; mgr.job = 'j20261126_023857_708b'; mgr.data = " + JSON.stringify(D({ next_steps: NS })) + "; renderManager();");
out.next = run("html(stream)");
const nb = []; (function walk(n) { if (n.tag === "button") nb.push(n); n.children.forEach(walk); })(run("stream"));
out.nextButtons = nb.map((b) => b.text);
nb.filter((b) => b.text === "Open the report")[0].listeners.click(); nb.filter((b) => b.text === "Open the Queue tab")[0].listeners.click();
out.nextClicks = run("JSON.stringify([modes, shown, prepared.length, posted.length])");
run("mgr.data = " + JSON.stringify(D({ next_steps: [] })) + "; renderManager();"); out.nextNone = run("html(stream)").includes("Next steps");
// F47-C2: the offer to continue the topic is the server's own answer (can_take_turn), not the page's derivation; a refused turn is only a note
const over = (o) => { run("mgr.stuck = false; mgr.job = 'j20261126_023857_708b'; mgr.data = " + JSON.stringify(D(o)) + "; renderManager();"); return run("html(stream)").includes("Continue this topic?"); };
out.over = { healthy: over({ can_take_turn: true }), ended: over({ can_take_turn: false }), unknown: over({ can_take_turn: null }), missing: over({}), busy: over({ can_take_turn: false, busy: true }),
  expiredButTrue: over({ expires_in_s: 0, can_take_turn: true }), poorButTrue: over({ spent_usd: 0.199, can_take_turn: true }) };
run("mgr.stuck = true;"); out.over.stuck = run("mgr.data = " + JSON.stringify(D({ can_take_turn: true })) + "; renderManager(); html(stream)").includes("Continue this topic?");
out.stuckNote = run("html(stream)").includes("The last turn was refused"); out.unknownNote = over({ can_take_turn: null }) === false && run("html(stream)").includes("cannot tell whether this session");
run("mgr.stuck = false;");
// the topic: its title, its sessions, the carried head's fold and the two cards' exact bodies
const TOPIC = { id: "jT1", title: "Ekspor <b>CSV</b>", legacy: false, sessions: [{ id: "jT1", state: "BLOCKED" }, { id: "jT2", state: "OPEN" }], newest: "jT2" };
run("mgr.stuck = false; mgr.job = 'jT2'; mgr.data = " + JSON.stringify(D({ topic: TOPIC, can_take_turn: false, conversation: [{ from: "summary", n: 0, text: "kepala", carried: true, covers: [0, 1] }, { from: "human", n: 1, text: "halo" }] })) + "; renderManager();");
out.topicHtml = run("html(stream)");
const bs0 = []; (function walk(n) { if (n.tag === "button") bs0.push(n); n.children.forEach(walk); })(run("stream"));
const prepBefore2 = run("prepared.length");
bs0.filter((b) => b.text === "Continue topic")[0].listeners.click();
out.continueBody = run("prepared.slice(" + prepBefore2 + ")"); run("prepared.length = " + prepBefore2 + ";");
run("mgr.job = null; mgr.data = null; mgr.expect = 0; renderManager();");
const walkAll = (root, tag) => { const a = []; (function w(n) { if (n.tag === tag) a.push(n); n.children.forEach(w); })(root); return a; };
const nt = walkAll(run("stream"), "input")[0], ntb = walkAll(run("stream"), "button").filter((b) => b.text === "Prepare")[0];
out.newTopicInput = [nt.maxLength, nt.attrs && nt.attrs["aria-label"]];
nt.value = "  Judul topik  "; ntb.listeners.click(); nt.value = "   "; ntb.listeners.click();
out.newTopicBodies = run("prepared.slice(" + prepBefore2 + ")"); run("prepared.length = " + prepBefore2 + ";");
// F47-A: a summary entry is a closed fold of text with its label, never a foreman entry and never a proposal
run("mgr.stuck = false; mgr.job = 'j20261126_023857_708b'; mgr.data = " + JSON.stringify(D({ conversation: [{ from: "human", n: 0, text: "halo" }, { from: "summary", n: 1, text: "Fakta: repo <b>ledger-cli</b>", covers: [0, 1] }, { from: "manager", n: 2, say: "oke", propose: null }] })) + "; renderManager();");
out.summaryHtml = run("html(stream)");
// sendTurn
run("posted.length = 0; notes.length = 0; mgr.job = null; mgr.data = null; message.value = 'halo'; sendTurn();"); out.sendNoSession = run("JSON.stringify([posted, notes])");
run("posted.length = 0; notes.length = 0; mgr.job = 'j20261126_023857_708b'; mgr.data = " + JSON.stringify(D({ busy: true })) + "; sendTurn();"); out.sendBusy = run("JSON.stringify([posted, notes])");
run("posted.length = 0; notes.length = 0; mgr.data = " + JSON.stringify(D({ state: "BLOCKED" })) + "; sendTurn();"); out.sendEnded = run("JSON.stringify([posted, notes])");
run("posted.length = 0; notes.length = 0; mgr.data = " + JSON.stringify(D()) + "; message.value = '   '; sendTurn();"); out.sendEmpty = run("JSON.stringify([posted, notes])");
run("posted.length = 0; notes.length = 0; message.value = 'halo mandor'; mgr.sending = false; mgr.timer = null; sendTurn();");
setTimeout(() => {
  out.sendOk = run("JSON.stringify([posted, notes, message.value, mgr.left, mgr.timer !== null])");
  out.timeLeft = run("[timeLeft(43189), timeLeft(60), timeLeft(null), timeLeft('x')].join('|')");
  run("posted.length = 0; notes.length = 0; mgr.job = 'j20261126_023857_708b'; mgr.data = " + JSON.stringify(D()) + "; message.value = 'halo lagi'; mgr.timer = null; mgr.sending = false; mgr.stuck = false; postAnswer = Promise.reject(Object.assign(new Error('the session is busy'), { answered: true })); sendTurn();");
  setTimeout(() => {
    out.sendRefused = run("JSON.stringify([posted, notes, message.value, mgr.stuck])");
    // leaving the mode while a turn is in flight: nothing is drawn, the box is the person's, no polling starts
    run("mgr.job = 'j20261126_023857_708b'; mgr.data = " + JSON.stringify(D()) + "; mgr.sending = false; mgr.timer = null; mgr.stuck = false; mode = 'manager'; message.value = 'tulis'; postAnswer = null; timers.length = 0; sendTurn(); mode = 'research'; mgr.epoch++; message.value = 'form lain';");
    setTimeout(() => {
      out.leave = run("JSON.stringify([message.value, mgr.timer, timers.length, mgr.sending])");
      // the poll stops at its bound, and when the answer is in; the session search is bounded
      run("mode = 'manager'; mgr.job = 'j'; mgr.data = " + JSON.stringify(D({ conversation: [{ from: "human", n: 0 }, { from: "manager", n: 1 }] })) + "; mgr.before = 0; mgr.left = 5; gets = 0; pollManager();"); out.pollDone = run("[gets, mgr.timer].join('|')");
      run("mgr.data = " + JSON.stringify(D({ conversation: [{ from: "human", n: 0 }] })) + "; mgr.before = 0; mgr.left = 3; gets = 0; queued.length = 0; pollManager();");
      for (let i = 0; i < 10 && run("queued.length"); i++) { run("queued.shift()")(); }
      out.pollBound = run("[gets, mgr.timer].join('|')");
      // after a compaction a turn adds THREE entries (summary, human, foreman): the poll waits for the foreman's own entry, not for a count
      run("mgr.data = " + JSON.stringify(D({ conversation: [{ from: "human", n: 0 }, { from: "manager", n: 1 }, { from: "summary", n: 2 }, { from: "human", n: 3 }] })) + "; mgr.before = 2; mgr.left = 5; gets = 0; queued.length = 0; mgr.timer = null; pollManager();");
      out.pollSummaryWaits = run("[gets, mgr.timer !== null].join('|')");
      run("mgr.data = " + JSON.stringify(D({ conversation: [{ from: "human", n: 0 }, { from: "manager", n: 1 }, { from: "summary", n: 2 }, { from: "human", n: 3 }, { from: "manager", n: 4 }] })) + "; mgr.before = 2; mgr.left = 5; gets = 0; queued.length = 0; mgr.timer = null; pollManager();");
      out.pollSummaryDone = run("[gets, mgr.timer].join('|')");
run("mode = 'manager'; mgr.job = 'j20261126_023857_708b'; notes.length = 0; posted.length = 0; mgr.sending = false; mgr.timer = null; mgr.epoch++; mgr.data = " + JSON.stringify(D()) + "; message.value = 'satu'; sendTurn(); sendTurn(); mgr.epoch++;"); out.double = run("JSON.stringify([posted.length, notes[notes.length - 1]])");
      run("mgr.left = 0; mgr.expect = 12; mgr.retry = null; mgr.seq = 0; gets = 0; queued.length = 0; loadManager();");
      let rounds = 0;
      (function step() { setTimeout2(() => { if (run("queued.length") && rounds < 40) { rounds++; run("queued.shift()")(); step(); } else { out.search = run("[gets, mgr.expect].join('|')"); scenarios(); } }, 5); })();
    }, 20);
  }, 20);
}, 20);

const STEP = (o) => Object.assign({ job: "jC1", kind: "code", state: "AWAITING_APPROVAL", usd: 0.05, text: "The draft waits for you.", act: "job_approve", sha12: "61e2d8a4e71f" }, o);
function stepScenarios() {
  const prepBefore = run("prepared.length"), notesBefore = run("notes.length");
  const draw = (items, banner) => { run("var __b = topicStepsBox(" + JSON.stringify(items) + ", " + JSON.stringify(banner || null) + ");"); return run("html(__b)"); };
  out.stepsHtml = draw([STEP(), STEP({ job: "jI1", kind: "issue", state: "WRITE_FAILED", act: "reply", usd: null, text: "x <b>y</b>", title: "Judul <i>x</i>", writer: { say: "w <b>1</b>", questions: ["q1", "q2"], can_reply: true } }), STEP({ job: "jI2", kind: "issue", state: "WRITING", act: null, text: "w" })], "A step is waiting for you: z");
  // the three bodies, exactly (the draft approval carries the sha the server gave, nothing else)
  run("stepSeen = {}; showStepCard(" + JSON.stringify(STEP()) + "); showStepCard(" + JSON.stringify(STEP({ act: "issue_start", job: "jI9", state: "AWAITING_HUMAN" })) + "); showStepCard(" + JSON.stringify(STEP({ act: "patch_read_run", state: "REVIEW_READY" })) + ");");
  out.stepBodies = run("prepared.slice(" + prepBefore + ")");
  run("prepared.length = " + prepBefore + ";");
  run("showStepCard(" + JSON.stringify(STEP({ sha12: undefined })) + "); showStepCard(" + JSON.stringify(STEP({ act: "reply" })) + "); showStepCard(" + JSON.stringify(STEP({ act: "sneaky" })) + ");");
  out.stepNoBody = run("prepared.slice(" + prepBefore + ")"); run("prepared.length = " + prepBefore + ";");
  // the banner only on a CHANGE of state of a step that has a card; the title follows what waits
  run("stepStates = {}; document.title = 'Argus';");
  out.bannerFirst = run("JSON.stringify(stepsAfterRender([" + JSON.stringify(STEP()) + "]))");
  out.bannerSame = run("JSON.stringify(stepsAfterRender([" + JSON.stringify(STEP()) + "]).banner)");
  out.bannerChanged = run("JSON.stringify(stepsAfterRender([" + JSON.stringify(STEP({ state: "REVIEW_READY", act: "patch_read_run" })) + "]).banner)");
  out.titleWaiting = run("document.title");
  out.bannerNoAct = run("JSON.stringify(stepsAfterRender([" + JSON.stringify(STEP({ state: "AGENT_RUNNING", act: null })) + "]).banner)");
  run("stepsAfterRender([" + JSON.stringify(STEP({ state: "APPLIED", act: null })) + "]);"); out.titleIdle = run("document.title");
  // the first waiting step is the one card shown by itself, and an action the page does not know is never picked
  out.autoPick = run("JSON.stringify(stepsAfterRender([" + JSON.stringify(STEP({ job: "jA", act: "sneaky" })) + "," + JSON.stringify(STEP({ job: "jB", sha12: undefined })) + "," + JSON.stringify(STEP({ job: "jC" })) + "]).first.job)");
  // renderManager: the card by itself once per state, not while hidden, not when another card is on screen
  const render = (extra) => { run("stream.children = []; mgr.job = 'jM'; mgr.stuck = false; mgr.data = " + JSON.stringify(D(Object.assign({ can_take_turn: true, topic_steps: [STEP()] }, extra))) + "; renderManager();"); return run("prepared.length"); };
  run("stepSeen = {}; pending = null; busy = false; document.hidden = false;");
  const n0 = run("prepared.length");
  out.auto1 = render() - n0; out.auto2 = render() - n0;                                  // the second render: already shown for this state
  run("stepSeen = {}; document.hidden = true;"); out.autoHidden = render() - n0 - 1;
  run("document.hidden = false; pending = {};"); out.autoPending = render() - n0 - 1;
  run("pending = null; busy = true;"); out.autoBusy = render() - n0 - 1;
  run("busy = false; mode = 'research';"); out.autoMode = render() - n0 - 1; run("mode = 'manager';");
  run("stepSeen = {}; document.hidden = false; pending = null; busy = false; mode = 'manager';");
  const m0 = render() ; out.autoOnce = [render() - m0, render({ topic_steps: [STEP({ state: "AWAITING_APPROVAL" })] }) - m0, render({ topic_steps: [STEP({ state: "REVIEW_READY" })] }) - m0];       // same state: none; the same action in the next state: one more
  run("mgr.data = " + JSON.stringify(D({ can_take_turn: true, topic_steps: [] })) + "; stream.children = []; renderManager();"); out.noStepsBox = !run("html(stream)").includes("Steps of this topic");
  // D5: a proposal already confirmed is shown as started, with no button; the steps are drawn under the conversation; the header counts the steps that wait
  const PR = { route: "issue", repo: "ledger-cli", text: "Tambah <b>--top</b>", why: "kecil" };
  const conv = (used) => [{ from: "human", n: 0, text: "halo" }, { from: "manager", n: 1, say: "oke", propose: PR, used: used }];
  run("stream.children = []; mgr.job = 'jM'; mgr.data = " + JSON.stringify(D({ can_take_turn: true, conversation: conv({ action: "issue_new", job: "jI7" }), topic_steps: [STEP(), STEP({ job: "jC2", act: null })] })) + "; renderManager();");
  out.usedHtml = run("html(stream)");
  run("stream.children = []; mgr.data = " + JSON.stringify(D({ can_take_turn: true, conversation: conv(null), topic_steps: [STEP()] })) + "; renderManager();");
  out.unusedHtml = run("html(stream)");
  for (const [k, a2, w] of [["usedPrd", "prd_new", "penulis PRD"], ["usedResearch", "research_new", "riset"]]) {
    run("stream.children = []; mgr.data = " + JSON.stringify(D({ can_take_turn: true, conversation: conv({ action: a2, job: "jX" }), topic_steps: [] })) + "; renderManager();");
    out[k] = run("html(stream)").includes("Sudah dimulai: " + w + " (job jX)");
  }
  run("stream.children = []; mgr.data = " + JSON.stringify(D({ can_take_turn: true, conversation: conv(null), topic_steps: [STEP(), STEP({ job: "jC3" })] })) + "; renderManager();");
  out.twoWait = run("html(stream)").includes("2 steps wait for you");
  run("stream.children = []; mgr.data = " + JSON.stringify(D({ can_take_turn: true, conversation: conv(null), topic_steps: [STEP({ act: null })] })) + "; renderManager();");
  out.noneWait = !run("html(stream)").includes("step waits for you") && !run("html(stream)").includes("steps wait for you");
  // the order of the chat (2026-12-12, Atha: "urutan job/chat nya ga bener"): each job under the foreman turn that started it, an earlier session's jobs before this session's turns,
  // a chain kept together, and a job that is both a harness line and a step shown once
  const SJ = "j20261126_023857_708b", OLD = "j20261125_010000_aaaa";
  const RDP = { route: "read", repo: "athena", text: "baca", why: "w" }, PRP = { route: "prd", repo: "athena", text: "rencana", why: "w" };
  const orderConv = [{ from: "summary", n: 0, text: "RINGKASAN", carried: true }, { from: "human", n: 1, text: "TANYA-SATU" }, { from: "manager", n: 2, say: "JAWAB-SATU", propose: RDP, used: { action: "project_research_new", job: "jR1" } },
    { from: "human", n: 3, text: "TANYA-DUA" }, { from: "manager", n: 4, say: "JAWAB-DUA", propose: PRP, used: { action: "prd_new", job: "jP1" } }, { from: "human", n: 5, text: "TANYA-TIGA" }, { from: "manager", n: 6, say: "JAWAB-TIGA" }];
  const orderSteps = [                                                                              // the server's order: newest chain first
    { job: "jP1", kind: "prd", state: "WRITING", act: null, text: "STEP-PRD", chain: "jP1", source: { session: SJ, turn: 4 } },
    { job: "q1", kind: "queue", state: "PENDING", act: null, text: "STEP-QUEUE", prd: "jP1", chain: "jP1", source: { session: SJ, turn: 4 } },
    { job: "jR1", kind: "project_research", state: "READING", act: null, text: "STEP-READ", chain: "jR1", source: { session: SJ, turn: 2 } },
    { job: "jI0", kind: "issue", state: "WRITING", act: null, text: "STEP-OLD", chain: "jI0", source: { session: OLD, turn: 3 } }];
  run("stream.children = []; mgr.job = '" + SJ + "'; mgr.data = " + JSON.stringify(D({ can_take_turn: true, conversation: orderConv, topic_steps: orderSteps,
    next_steps: [{ job: "jP1", kind: "prd", state: "WRITING", usd: null, hint: "queue", text: "HARNESS-PRD" }, { job: "jW1", kind: "research", state: "RUNNING", usd: null, hint: "research", text: "HARNESS-WEB" }] })) + "; renderManager();");
  out.orderHtml = run("html(stream)");
  // the groups: a reading and an issue are chains of their own, never put inside the PRD before them (and folded with it when its queue is done)
  out.groupHtml = draw([{ job: "jR9", kind: "project_research", state: "READING", act: null, text: "G-READ-NEW" }, { job: "jP9", kind: "prd", state: "AWAITING_HUMAN", act: null, text: "G-PRD" },
    { job: "q9", kind: "queue", state: "DONE", act: null, text: "G-QUEUE", prd: "jP9" }, { job: "jI9", kind: "issue", state: "WRITING", act: null, text: "G-ISSUE-OLD" }]);
  out.groupFold = run("html({ tag: 'x', className: '', text: null, children: __b.children.filter(function (c) { return c.className === 'more finished'; }) })");
  // F47 phase E: the install card under the step: drawn once, kept across redraws, dropped on a state change or a leave, ignored when answered late, one at a time
  const INST = (o) => STEP(Object.assign({ state: "REVIEW_READY", act: "install", sha12: undefined, text: "The readers have read the patch: the install card is below." }, o));
  const draw2 = (items) => { run("stream.children = []; mgr.job = 'jM'; mgr.data = " + JSON.stringify(D({ can_take_turn: true, conversation: [], topic_steps: items })) + "; renderManager();"); return run("html(stream)"); };
  const flush = () => new Promise((r) => setTimeout2(r, 5));
  (async () => {
    run("dropInstall(); approveGets.length = 0; approveResolvers.length = 0; drawn.length = 0; mode = 'manager'; stepSeen = {}; pending = null; busy = false;");
    const n1 = run("prepared.length");
    out.inst1 = draw2([INST()]);
    out.instGets1 = run("approveGets.length");
    out.instNoPrepare = run("prepared.length") - n1;                                         // an install step is no prepare body
    run("approveResolvers[0]({ patch_sha12: 'abc123abc123', domain_read_label: 'x' });"); await flush();
    out.instDrawn = run("drawn.join()");
    const node1 = run("installNode");
    out.inst2 = draw2([INST()]);                                                             // a redraw of the same step: the same node, no new fetch
    out.instGets2 = run("approveGets.length");
    out.instKept = run("html(stream)").includes("INSTALL abc123abc123");                    // the drawn card is still in the view after the redraw
    run("var __node = installNode;"); draw2([INST()]); out.instNodeIdentity = run("installNode === __node");
    draw2([INST({ state: "REVIEW_INVALID", act: "install" })]);                              // the state changed: a fresh node and a fresh fetch
    out.instGets3 = run("approveGets.length"); out.instRebuilt = run("installNode !== __node");
    draw2([INST({ state: "REVIEW_READY" })]); out.instGets4 = run("approveGets.length");
    run("dropInstall();"); draw2([INST()]); out.instGets5 = run("approveGets.length");       // a leave (setMode, openTopic, a confirm) drops it
    // a late answer after a drop draws nothing; the new drawing's own answer does
    const pend = run("approveResolvers.length");
    run("dropInstall();"); run("approveResolvers[" + (pend - 1) + "]({ patch_sha12: 'late00000000' });"); await flush();
    out.instLate = run("drawn.indexOf('late00000000') === -1");
    // the alive() the actions get: true while shown, false after a drop or a leave of the mode
    draw2([INST()]); const k = run("approveResolvers.length - 1"); run("approveResolvers[" + k + "]({ patch_sha12: 'live00000000' });"); await flush();
    out.instAlive = [run("(function () { var n = installNode; var a; (function w(x) { if (x.alive) a = x.alive; x.children.forEach(w); })(n); return a(); })()")];
    run("mode = 'decide';"); out.instAliveLeft = run("(function () { var a; (function w(x) { if (x.alive) a = x.alive; x.children.forEach(w); })(installNode); return a(); })()"); run("mode = 'manager';");
    // two install steps: the first inline, the other behind a button; the button makes it the inline one
    run("dropInstall(); approveGets.length = 0;");
    const two = draw2([INST({ job: "jA" }), INST({ job: "jB" })]);
    out.instTwo = [two.split("Install card of job ").length - 1, two.includes("Show the install card"), run("approveGets.join()")];
    const btn = []; (function walk(n) { if (n.tag === "button" && n.text === "Show the install card") btn.push(n); n.children.forEach(walk); })(run("stream")); btn[0].listeners.click();
    out.instTwoSwitched = [run("installJob"), run("approveGets.length")];
    // only an install step draws the card; an install step never auto-prepares
    run("dropInstall(); approveGets.length = 0;");
    out.instOther = (draw2([STEP({ act: "job_approve" }), STEP({ job: "jD", state: "APPLIED", act: null })]).includes("Install card of job"));
    out.instOtherGets = run("approveGets.length");
    out.instWaiting = [draw2([INST()]).includes("1 step waits for you"), run("document.title")];             // an install step counts as waiting: the header and the title say so
    run("prepared.length = " + n1 + ";");
    run("dropInstall();");
  // F50: the live line is changed in place while only the numbers change; a real change draws the view again; the reply box keeps what was typed; the poll is every 5 s only while something runs
  const PS = (line, o) => D(Object.assign({ can_take_turn: true, conversation: [], topic_steps: [STEP({ job: "jP", state: "DRAFTING", act: null, sha12: undefined, text: "The drafter is writing.", usd: 0.1, progress: { line: line } })] }, o || {}));
  run("topicsAnswer = " + JSON.stringify({ topics: [{ id: "jT", title: "t", sessions: 1, latest: { id: "jM", state: "OPEN", can_take_turn: true } }] }) + "; mode = 'manager'; document.hidden = false; mgr.topic = 'jT'; mgr.want = null; mgr.newTopic = false; mgr.sig = null; stream.children = []; pending = null; busy = false;");
  const load = async (data) => { run("managerAnswer = " + JSON.stringify(data) + "; timers.length = 0; loadManager();"); await flush(); await flush(); };
  await load(PS("Writing the tests and the plan. 10 s so far: looked at 1 files, 1 model calls."));
  out.pgFirst = run("html(stream)").includes("<p.progress>Writing the tests and the plan. 10 s so far: looked at 1 files, 1 model calls.</p>");
  run("var __pn = progressNodes.jP; var __st = stream.children[0];");
  out.pgTimer = run("timers.filter(function (x) { return x === 5000; }).length");
  await load(PS("Writing the tests and the plan. 15 s so far: looked at 3 files, 2 model calls.", { spent_usd: 0.15 }));
  out.pgInPlace = [run("progressNodes.jP === __pn"), run("stream.children[0] === __st"), run("html(stream)").includes("15 s so far: looked at 3 files"), !run("html(stream)").includes("10 s so far")];
  const redrawn = (data) => load(data).then(() => run("stream.children[0] !== __st"));
  out.pgRedrawOnState = await redrawn(D({ can_take_turn: true, conversation: [], topic_steps: [STEP({ job: "jP", state: "AGENT_RUNNING", act: null, sha12: undefined, text: "The agent writes.", progress: { line: "Writing the code. 1 s so far: 0 edits, tests run 0 times, 0 model calls." } })] }));
  run("__st = stream.children[0];");
  out.pgRedrawOnDone = await redrawn(D({ can_take_turn: true, conversation: [], topic_steps: [STEP({ job: "jP", state: "AWAITING_APPROVAL", sha12: "61e2d8a4e71f" })] }));
  out.pgNoTimerWhenDone = run("timers.filter(function (x) { return x === 5000; }).length");
  run("document.hidden = true;"); await load(PS("x")); out.pgNoTimerHidden = run("timers.filter(function (x) { return x === 5000; }).length"); run("document.hidden = false;");
  run("mgr.sig = null;");
  const WR = { say: "ok", questions: [], can_reply: true };
  const wsteps = [STEP({ job: "jI6", kind: "issue", state: "AWAITING_HUMAN", act: "issue_start", sha12: undefined, text: "x", writer: WR })];
  draw2(wsteps);
  run("var __ta1 = all(stream).filter(function (n) { return n.tag === 'textarea'; })[0]; __ta1.value = 'jawaban setengah jadi';");
  draw2(wsteps);
  out.replyKept = [run("all(stream).filter(function (n) { return n.tag === 'textarea'; })[0] === __ta1"), run("all(stream).filter(function (n) { return n.tag === 'textarea'; })[0].value")];
  draw2([STEP({ job: "jI6", kind: "issue", state: "AWAITING_HUMAN", act: "issue_start", sha12: undefined, text: "x", writer: WR }), STEP({ job: "jZ", kind: "issue", state: "WRITE_FAILED", act: "reply", sha12: undefined, text: "y", writer: WR })]);
  out.replyTwoBoxes = run("all(stream).filter(function (n) { return n.tag === 'textarea'; }).length");
  const two2 = [wsteps[0], STEP({ job: "jZ", kind: "issue", state: "WRITE_FAILED", act: "reply", sha12: undefined, text: "y", writer: WR })];
  draw2(two2); run("var __both = all(stream).filter(function (n) { return n.tag === 'textarea'; });"); draw2(two2);
  out.replyBothKept = [run("all(stream).filter(function (n) { return n.tag === 'textarea'; })[0] === __both[0]"), run("all(stream).filter(function (n) { return n.tag === 'textarea'; })[1] === __both[1]")];
  draw2([wsteps[0]]); draw2(two2);                                                           // the second step went away and came back: its box was let go
  out.replyLetGo = run("all(stream).filter(function (n) { return n.tag === 'textarea'; })[0] !== __both[0]");          // oldest chain first: jZ (the one that went away) is drawn first
  run("dropInstall();"); draw2(wsteps);
  out.replyDroppedOnLeave = run("all(stream).filter(function (n) { return n.tag === 'textarea'; })[0] !== __ta1");
  run("mgr.sig = null; timers.length = 0;");
  // F54, first stage: the PRD, its queue and the issues of the queue as steps; the money and approval forms stay on the Queue view's cards and the step only opens them
  const WRP = { say: "Ini rencananya.", questions: ["Boleh?"], can_reply: true };
  const prdSteps = [STEP({ job: "jPRD", kind: "prd", state: "AWAITING_HUMAN", act: null, sha12: undefined, text: "The plan is ready.", writer: WRP }),       // a PRD with a queue: the server gives act null
    STEP({ job: "qQ1", kind: "queue", state: "PENDING", act: "plan", prd: "jPRD", sha12: undefined, text: "The plan is accepted." }),
    STEP({ job: "qQ1", kind: "queue", state: "WAITING", act: "queue", prd: "jPRD", sha12: undefined, text: "The queue is going." }),
    STEP({ job: "jIT1", kind: "item", queue: "qQ1", n: 2, state: "AGENT_RUNNING", act: null, sha12: undefined, text: "The agent is writing the code.", progress: { line: "Writing the code." } })];
  out.prdHtml = draw2(prdSteps);
  const linkBtns = walkPred(run("stream"), (n) => n.tag === "button" && /^Open the (plan|queue) card$/.test(n.text));
  out.prdLinks = linkBtns.map((b) => b.text);
  const modesP = run("modes.length");
  linkBtns.forEach((b) => b.listeners.click());
  out.prdOpened = [run("JSON.stringify(modes.slice(" + modesP + "))"), run("JSON.stringify(shownPlan)"), run("JSON.stringify(shownCard)")];
  // F74, F71: the PRD step and the queue step that waits for the plan each get one room button, with a line saying what waits in the room; no PRD reply box, no accept button on a step
  const roomRows = () => walkPred(run("stream"), (n) => n.className === "actions" && n.children.some((c) => c.text === "Buka Ruang PRD")).map((n) => n.children.map((c) => c.text).join("|"));
  const roomBtns = walkPred(run("stream"), (n) => n.tag === "button" && n.text === "Buka Ruang PRD");
  out.roomBtns = roomBtns.length;
  out.roomRows = roomRows();
  out.prdBoxes = walkPred(run("stream"), (n) => n.tag === "textarea").length;
  out.prdOldButtons = walkPred(run("stream"), (n) => n.tag === "button" && /^(Prepare reply|Accept plan|Setujui PRD)$/.test(n.text)).length;
  const modesR = run("modes.length"), prepRm = run("prepared.length"), postRm = run("posted.length");
  roomBtns.forEach((b) => b.listeners.click());
  out.roomOpened = [run("JSON.stringify(modes.slice(" + modesR + "))"), run("JSON.stringify(shownRoom)"), run("prepared.length") - prepRm, run("posted.length") - postRm];
  run("modes.length = " + modesP + "; shownPlan.length = 0; shownCard.length = 0; shownRoom.length = 0;");
  // F71 (Rev 1 R6): which line stands beside the room button, case by case
  const P = (o) => STEP(Object.assign({ job: "jH", kind: "prd", state: "AWAITING_HUMAN", act: null, sha12: undefined, text: "x", writer: { say: "ok", questions: [], can_reply: true } }, o));
  out.roomHints = {
    asks: (draw2([P({ act: "plan", writer: { say: "?", questions: ["Satu?"], can_reply: true } })]), roomRows()),
    asksWithQueue: (draw2([P({ writer: { say: "?", questions: ["Satu?"], can_reply: true } }), STEP({ job: "qH", kind: "queue", state: "WAITING", act: "queue", prd: "jH", sha12: undefined, text: "y" })]), roomRows()),
    failed: (draw2([P({ state: "WRITE_FAILED", act: "plan", writer: { say: "", questions: [], can_reply: true } })]), roomRows()),
    plan: (draw2([P({ act: "plan" })]), roomRows()),
    reply: (draw2([P({})]), roomRows()),
    replyWithQueue: (draw2([P({}), STEP({ job: "qH", kind: "queue", state: "WAITING", act: "queue", prd: "jH", sha12: undefined, text: "y" })]), roomRows()),
    writing: (draw2([P({ state: "WRITING", writer: { say: "", questions: [], can_reply: false } })]), roomRows()),
    queuePlan: (draw2([STEP({ job: "qH", kind: "queue", state: "PENDING", act: "plan", prd: "jH", sha12: undefined, text: "y" })]), roomRows()),
    queueNoPrd: (draw2([STEP({ job: "qH", kind: "queue", state: "PENDING", act: "plan", sha12: undefined, text: "y" })]), roomRows()),
    queueGoing: (draw2([STEP({ job: "qH", kind: "queue", state: "WAITING", act: "queue", prd: "jH", sha12: undefined, text: "y" })]), roomRows()),
  };
  out.roomHintBoxes = (draw2([P({ act: "plan", writer: { say: "?", questions: ["Satu?"], can_reply: true } })]), walkPred(run("stream"), (n) => n.tag === "textarea").length);
  // F49: the step's own button sits beside "Prepare reply"; the labels name what the card does; a model's reply is laid out neatly and every character stays a text node
  const W2 = { say: "ok", questions: [], can_reply: true };
  out.sideBySide = draw2([STEP({ job: "jI5", kind: "issue", state: "AWAITING_HUMAN", act: "issue_start", sha12: undefined, text: "x", writer: W2 })]);
  out.labels = ["issue_start", "job_approve", "patch_read_run"].map((a2) => draw2([STEP({ act: a2 })]).includes("<button.go>" + { issue_start: "Start the code job", job_approve: "Send the draft to the agent", patch_read_run: "Read the patch with two models" }[a2] + "</button>"));
  const fmt = (t) => { run("var __f = el('section'); formatText(__f, " + JSON.stringify(t) + ", 'say foreman');"); return run("html(__f)"); };
  out.fmt = {
    paras: fmt("satu\n\ndua"), breaks: fmt("a\nb"), crlf: fmt("a\r\n\r\nb"), ul: fmt("- a\n- b"), ol: fmt("1. a\n2) b"), star: fmt("* a\n* b"), mixed: fmt("intro\n- a\n- b"),
    bold: fmt("ini **tebal** dan `kode`"), unmatched: fmt("a ** b `c"), tag: fmt("<b>x</b> & <script>1</script>"), head: fmt("# Judul\nisi"), empty: fmt("  \n\n  "), nested: fmt("**a `b` c**")
  };
  // a card that was answered no longer blocks the next card that comes by itself; one waiting for its Confirm does
  out.onScreen = [run("pending = null; cardOnScreen()"), run("pending = {}; cardOnScreen()"), run("pending = { done: true }; cardOnScreen()")]; run("pending = null;");
  // F48: the reply box sends exactly the reply body; a proposal's card comes by itself once, only for the newest unused proposal, only while shown and free
  run("posted.length = 0; var __rb = issueReplyBox('jI1'); var __ta = all(__rb).filter(function (n) { return n.tag === 'textarea'; })[0]; var __bt = all(__rb).filter(function (n) { return n.tag === 'button'; })[0];");
  out.replyOff = run("__bt.disabled");
  const prepR = run("prepared.length");
  run("__ta.value = '  '; __ta.listeners.input(); __bt.listeners.click();"); out.replyBlank = run("prepared.length") - prepR;
  run("__ta.value = 'pakai dua desimal'; __ta.listeners.input(); __bt.listeners.click();");
  out.replySent = run("prepared.slice(" + prepR + ")"); run("prepared.length = " + prepR + ";");
  const P1 = { route: "research", repo: null, text: "Bandingkan dua pustaka", why: "kecil" };       // F56: only research still gets its card by itself; a writer starts by the tap on Start
  const pconv = (extra) => [{ from: "human", n: 0, text: "halo" }, Object.assign({ from: "manager", n: 1, say: "oke", propose: P1, used: null }, extra || {})];
  const rend = (o) => { run("stream.children = []; mgr.job = 'jM'; mgr.data = " + JSON.stringify(D(Object.assign({ can_take_turn: true, topic_steps: [] }, o))) + "; renderManager();"); return run("prepared.length"); };
  run("proposalSeen = {}; stepSeen = {}; pending = null; busy = false; document.hidden = false; mode = 'manager';");
  const q0 = run("prepared.length");
  out.pAuto = [rend({ conversation: pconv() }) - q0, rend({ conversation: pconv() }) - q0];                  // once, then never again by itself
  out.pBody = run("prepared.slice(" + q0 + ")");
  run("proposalSeen = {}; document.hidden = true;"); out.pHidden = rend({ conversation: pconv() }) - q0 - 1;
  run("document.hidden = false; pending = {};"); out.pPending = rend({ conversation: pconv() }) - q0 - 1; run("pending = null;");
  run("busy = true;"); out.pBusy = rend({ conversation: pconv() }) - q0 - 1; run("busy = false;");
  out.pSessionBusy = rend({ busy: true, conversation: pconv() }) - q0 - 1;
  out.pUsed = rend({ conversation: pconv({ used: { action: "issue_new", job: "jI7" } }) }) - q0 - 1;
  out.pNoRepo = rend({ conversation: pconv({ propose: { route: "issue", repo: null, text: "x", why: "y" } }) }) - q0 - 1;
  out.pNotLast = rend({ conversation: pconv().concat([{ from: "human", n: 2, text: "ubah" }]) }) - q0 - 1;
  run("proposalSeen = {};");
  out.pResearch = rend({ conversation: pconv({ propose: { route: "issue", repo: "ledger-cli", text: "cari", why: "x" } }) }) - q0 - 1;
  out.pPrd = rend({ conversation: pconv({ propose: { route: "prd", repo: "ledger-cli", text: "rencana", why: "x" } }) }) - q0 - 1;
  out.pAsk = rend({ conversation: pconv({ propose: { route: "ask", repo: null, text: "?", why: "x" } }) }) - q0 - 1;
  run("prepared.length = " + q0 + "; proposalSeen = {}; document.hidden = true;");
  // fastReload: reads now and again later, never after the person left the mode
  run("gets = 0; queued.length = 0; mode = 'manager'; fastReload();");
  out.fast = [run("queued.length"), run("timers.slice(-3).join()")];
  // the card's three blocks are text and say what the drafter declared
  run("var __c = el('article', 'card'); changeView(__c, " + JSON.stringify({ will_change: { files: ["a.py", "<b>t.py</b>"], new_tests_n: 2, changed_tests_n: 0 }, will_not_change: { protected: ["README.md"], existing_tests_unchanged: true }, for_human: "Menambah opsi" }) + ");");
  out.viewHtml = run("html(__c)");
  run("var __d = el('article', 'card'); changeView(__d, " + JSON.stringify({ will_change: { files: [], new_tests_n: 0, changed_tests_n: 2 }, will_not_change: { protected: [], existing_tests_unchanged: false }, for_human: null }) + ");");
  out.viewHtml2 = run("html(__d)");
  run("prepared.length = " + prepBefore + "; notes.length = " + notesBefore + ";");        // earlier results hold these arrays by reference: leave them as they were
  console.log(JSON.stringify(out));
  })();
}
function scenarios() {                                  // which topic and session loadManager shows (the server's list, the person's choice, a session just confirmed)
  const topics = [{ id: "jT1", title: "Lama", sessions: 1, latest: { id: "jT1", state: "BLOCKED", can_take_turn: false } }, { id: "jT2", title: "Baru", sessions: 2, latest: { id: "jT3", state: "OPEN", can_take_turn: true } },
                  { id: "jT4", title: "Terbaru tapi habis", sessions: 1, latest: { id: "jT4", state: "BLOCKED", can_take_turn: false } }];
  const pick = (setup) => new Promise((resolve) => { run("mode = 'manager'; mgr.job = null; mgr.data = null; mgr.topic = null; mgr.want = null; mgr.newTopic = false; mgr.expect = 0; mgr.seq = 0; mgr.stuck = false; " + setup + "; loadManager();"); setTimeout2(() => resolve(run("JSON.stringify([mgr.topic, mgr.job, mgr.want, mgr.newTopic, mgr.expect])")), 15); });
  run("topicsAnswer = " + JSON.stringify({ topics }) + "; managerAnswer = " + JSON.stringify(D({ can_take_turn: true })));
  (async () => {
    out.pickDefault = await pick("");                                                   // no choice: the newest topic that can take a turn, not the newest
    out.pickChosen = await pick("mgr.topic = 'jT1'");                                  // the person chose one
    out.pickGone = await pick("mgr.topic = 'jNOPE'");                                  // a chosen topic that is no longer listed: the default again
    out.pickWant = await pick("mgr.want = 'jT3'; mgr.expect = 5");                      // a session just confirmed: the topic whose newest session it is
    out.pickWantLate = await pick("mgr.want = 'jLATER'; mgr.expect = 5");              // not listed yet: nothing is picked, it is waited for
    out.pickNew = await pick("mgr.newTopic = true");                                    // New topic: nothing is picked, the card shows
    out.newCard = run("html(stream)").includes("New topic");
    const arch = topics.map((x) => Object.assign({}, x, { archived: x.id === "jT2" }));                    // SPEC_CHAT_SIDE_TOPICS: the open topic jT2 is archived
    run("topicsAnswer = " + JSON.stringify({ topics: arch }) + ";");
    out.pickArchivedDefault = await pick("");                                           // an archived topic is not the automatic pick: the newest unarchived one
    out.pickArchivedChosen = await pick("mgr.topic = 'jT2'");                           // a chosen topic that was archived: the default again, never the archived one
    run("topicsAnswer = " + JSON.stringify({ topics: topics.map((x) => Object.assign({}, x, { archived: true })) }) + ";");
    out.pickAllArchived = await pick("");                                               // everything archived: nothing is picked and the New-topic view shows
    run("topicsAnswer = { topics: [] };");
    out.pickEmpty = await pick("");
    stepScenarios();
  })();
}
