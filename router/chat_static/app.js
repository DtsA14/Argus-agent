"use strict";
// Argus chat, C1 read only and C2b issue mode (docs/reviews/SPEC_CHAT_APP.md). The only writes are POST /api/prepare (spends nothing)
// and POST /api/confirm with the token the server gave and nothing else; the server rebuilds the card and holds the argv. Every string from the server is put on the page with
// textContent; there is no HTML sink, no eval, no storage, no worker and no message listener (the build scan tests it).
(function () {
  var stream = document.getElementById("stream");
  var list = document.getElementById("threads");
  var summary = document.getElementById("summary");
  var skipped = document.getElementById("skipped");
  var query = document.getElementById("query");
  var threads = [];
  var current = null;
  var filter = "all";                                   // the panel's filter: all | waiting | research
  var groupOpen = Object.create(null);                                   // repo label -> the person's choice; absent: open when something waits, the job is open, or it is the first
  var KIND_LABEL = { code: "Code", prd: "PRD", research: "Research", issue: "Issue" };
  var waitingRows = [];                                 // what waits for the person (/api/waiting); the Decisions tab and the badge count it with the open jobs
  var waitingMeta = { capped: false, unknown: false, stale: false };
  var decideSeq = 0;
  var lastChat = "manager";                             // the mode the Chat tab returns to

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) { e.className = cls; }
    if (text !== undefined && text !== null) { e.textContent = String(text); }
    return e;
  }
  function clear(node) { while (node.firstChild) { node.removeChild(node.firstChild); } }
  function nJobs(n) { return n + (n === 1 ? " job" : " jobs"); }
  function usd(n) { return typeof n === "number" ? "$" + n.toFixed(4) : "-"; }
  function stateClass(s) {
    if (s === "APPLIED" || s === "DONE" || s === "REVIEW_READY") { return "ok"; }
    if (/FAILED|REJECTED|ABANDONED|INVALID/.test(String(s))) { return "bad"; }
    return "warn";
  }
  function get(path) {
    return fetch(path, { credentials: "omit", cache: "no-store", headers: { "Accept": "application/json" } })
      .then(function (r) { if (!r.ok) { throw new Error("HTTP " + r.status); } return r.json(); });
  }
  var VIEWER = "http://localhost:8710/jobs/";
  // The one link the page makes (SPEC_CHAT_APP 11.2, 11.7): the server's viewer URL, accepted only as the viewer's job page
  // for an id of plain characters; never built from text of a job, an issue or a report.
  function viewerLink(url) {
    if (typeof url !== "string" || url.indexOf(VIEWER) !== 0 || !/^[a-z0-9_]+$/.test(url.slice(VIEWER.length))) { return null; }
    var a = el("a", "link", "Open in viewer");
    a.rel = "noopener noreferrer";
    a.href = url;
    a.addEventListener("click", function (e) { e.stopPropagation(); });
    return a;
  }
  function jobCard(t, spent, compact) {
    var c = el("article", "card" + (compact ? " compact" : ""));
    c.appendChild(el("h2", t.title ? null : "mono", t.title || t.id));
    var row = el("div", "row");
    row.appendChild(el("span", "state " + stateClass(t.state), t.state));
    row.appendChild(el("span", null, (KIND_LABEL[t.kind] || t.kind) + (t.repo ? " · " + t.repo : "")));
    if (!compact) { row.appendChild(el("span", null, t.created_at)); }
    row.appendChild(el("span", null, spent !== undefined ? usd(spent) + " of " + usd(t.max_usd) : usd(t.stages_usd) + " in finished stages, limit " + usd(t.max_usd)));
    c.appendChild(row);
    if (!compact) {
      var link = viewerLink(t.viewer);
      if (link) { c.appendChild(link); }
    }
    return c;
  }
  var NO_REPO = "No repo";
  function waitingIds() {
    var w = {};
    (typeof decisionRows === "undefined" ? [] : decisionRows).forEach(function (d) { w[d.id] = true; });
    waitingRows.forEach(function (r) { if (r.job) { w[r.job] = true; } if (r.card === "plan") { w[r.id] = true; } });
    return w;
  }
  function jobButton(t) {
    var li = el("li");
    var b = el("button", "job");
    b.type = "button";
    b.appendChild(el("span", "jt", t.title || t.id));
    var sub = el("span", "js");
    sub.appendChild(el("span", "kt", t.kind || "job"));
    sub.appendChild(t.queued === true ? el("span", "state ok", "QUEUED") : el("span", "state " + stateClass(t.state), t.state));      // a plan a queue was made from: not waiting any more
    b.appendChild(sub);
    if (current === t.id) { b.setAttribute("aria-current", "true"); }
    b.addEventListener("click", function () { if (mode !== "status") { setMode("status"); } open(t.id); closePanel(); });
    li.appendChild(b);
    return li;
  }
  function renderList() {
    var q = query.value.trim().toLowerCase();
    var wait = waitingIds();
    var groups = Object.create(null), order = [];
    clear(list);
    threads.forEach(function (t) {
      var hay = [t.id, t.state, t.title, t.kind, t.repo].join(" ").toLowerCase();
      if (q && hay.indexOf(q) === -1) { return; }
      if (filter === "waiting" && !wait[t.id]) { return; }
      if (filter === "research" && t.kind !== "research") { return; }
      var g = t.repo || NO_REPO;
      if (!groups[g]) { groups[g] = []; order.push(g); }
      groups[g].push(t);
    });
    order.sort(function (x, y) { return (x === NO_REPO) - (y === NO_REPO); });      // the jobs without a repo last; the rest in the order the newest job put them
    order.forEach(function (g, i) {
      var items = groups[g];
      var n = items.filter(function (t) { return wait[t.id]; }).length;
      var isOpen = groupOpen[g] !== undefined ? groupOpen[g] : (n > 0 || i === 0 || items.some(function (t) { return t.id === current; }));
      var gl = el("li", "group");
      var h = el("button", "gh");
      h.type = "button";
      h.setAttribute("aria-expanded", isOpen ? "true" : "false");
      h.appendChild(el("span", "gn", g));
      if (n) { h.appendChild(el("span", "gw", n + " waiting")); } else { h.appendChild(el("span", "gc", nJobs(items.length))); }
      h.addEventListener("click", function () { groupOpen[g] = !isOpen; renderList(); });
      gl.appendChild(h);
      if (isOpen) {
        var inner = el("ul", "jobs");
        items.forEach(function (t) { inner.appendChild(jobButton(t)); });
        gl.appendChild(inner);
      }
      list.appendChild(gl);
    });
    if (!order.length) { list.appendChild(el("li", "muted", "No matching jobs.")); }
  }
  function renderOverview() {
    clear(stream);
    var q = query.value.trim().toLowerCase();
    var shown = threads.filter(function (t) { return !q || [t.id, t.state, t.title, t.kind].join(" ").toLowerCase().indexOf(q) !== -1; });
    if (!shown.length) { stream.appendChild(el("p", "muted", "No matching jobs.")); }
    shown.slice(0, 20).forEach(function (t) {
      var c = jobCard(t, undefined, true);
      c.addEventListener("click", function () { open(t.id); });
      stream.appendChild(c);
    });
  }
  // ---- the summary at the top of a job (SPEC_JOB_SUMMARY, F33): composed here from fields the read-only routes already give; no model, no action ----
  function cutText(v, n) {
    var t = String(v === undefined || v === null ? "" : v).replace(/\s+/g, " ").trim();
    return t.length > n ? t.slice(0, n - 1).trimEnd() + "…" : t;
  }
  var READER_WORDS = {
    ok: "Dua pembaca: ok. Dibaca oleh model, bukan bukti.",
    nit: "Dua pembaca: hanya catatan kecil. Dibaca oleh model, bukan bukti.",
    concerns: "Ada pembaca yang ragu. Baca catatannya di kartu pasang.",
    one: "Baru satu bacaan; ok butuh dua pembaca.",
    none: "Belum ada pembaca patch.",
    stale: "Catatan pembaca untuk patch lain.",
    error: "Catatan pembaca rusak atau tidak terbaca."
  };
  function summaryRows(job, f) {
    var rows = [], st = job.state, kind = job.kind;
    function add(label, text) { if (text) { rows.push([label, text]); } }
    if (!f || typeof f !== "object" || f.refused) { return [["Ringkasan", "Ringkasan tidak tersedia untuk job ini. Tabel tahap di bawah tetap benar."]]; }
    if (kind === "issue") {
      var first = f.issue && typeof f.issue.text === "string" ? f.issue.text : job.title;
      add("Permintaan", cutText(first, 200));
      var ex = f.examples && f.examples.summary, n = ex ? (Number(ex.after) || 0) + (Number(ex.whatif) || 0) : 0;
      if (st === "HANDED_OFF") { add("Hasil", "Sudah diserahkan ke job kode" + (typeof f.handoff === "string" ? " " + f.handoff : "") + "."); }
      else if (n > 0) { add("Hasil", "Penulis (model) menyusun issue dengan " + n + " contoh perilaku baru. Belum ada kode."); }
      else if (f.examples && typeof f.examples.no_examples === "string") { add("Hasil", "Issue tanpa contoh. Alasan penulis (model): " + cutText(f.examples.no_examples, 140)); }
      else { add("Hasil", "Issue belum punya contoh."); }
      if (st === "AWAITING_HUMAN") { add("Menunggu kamu", "Baca issue, lalu mulai job kode atau balas penulis."); }
    } else if (kind === "code") {
      var files = Array.isArray(f.files) ? f.files : [];
      add("Permintaan", cutText(f.purpose && f.purpose.title ? f.purpose.title : job.title, 200));
      var checks = Array.isArray(f.checks) ? f.checks : [], c = null;
      checks.forEach(function (x) { if (x && x.key === "c") { c = x; } });
      if (st === "REVIEW_READY" || st === "APPLIED") {
        add("Hasil", (files.length + (f.files_cut ? "+" : "") + " berkas disentuh. " + (c && c.ok === true ? "Paket review valid." : c && c.ok === false ? "Paket review tidak valid." : "")).trim());
        add("Pembaca patch", READER_WORDS[f.patch_read_kind]);
      } else if (st === "AGENT_RUNNING" || st === "DRAFTING") { add("Hasil", "Agen belum selesai (" + st + "). Belum ada patch."); }
      else { add("Hasil", "Belum ada paket review (" + st + ")."); }
      if (st === "REVIEW_READY") {
        var bad = null;
        checks.forEach(function (x) { if (!bad && x && x.ok === false) { bad = x; } });
        add("Menunggu kamu", f.open === true ? "Putuskan pasang atau tidak. Kartu pasang terbuka." : (bad && bad.key === "b" && Array.isArray(f.examples_failed) && f.examples_failed.length && checks.filter(function (x) { return x && x.ok === false; }).length === 1) ? "Kartu pasang tertutup hanya karena contoh yang gagal (b). Kamu bisa menerimanya sendiri di kartu pasang, dengan alasanmu." : "Kartu pasang masih tertutup" + (bad ? ". Belum terpenuhi: " + cutText(bad.label, 120) + "." : "."));
      } else if (st === "APPLIED") { add("Menunggu kamu", "Tidak ada. Sudah dipasang sebagai satu commit di repo di mesin ini. Argus tidak tahu soal push, merge atau deploy."); }
      else if (st === "AWAITING_APPROVAL") { add("Menunggu kamu", "Draf menunggu persetujuan."); }
    } else if (kind === "research") {
      add("Permintaan", cutText(f.question || job.title, 200));
      var k = f.counts || {}, total = (Number(k.SUPPORTED) || 0) + (Number(k.PARTIAL) || 0) + (Number(k.UNSUPPORTED) || 0);
      if (f.checked === true) { add("Hasil", total + " klaim: " + (Number(k.SUPPORTED) || 0) + " didukung sumber, " + (Number(k.PARTIAL) || 0) + " sebagian, " + (Number(k.UNSUPPORTED) || 0) + " tidak terbukti."); }
      else if (st === "REPORT_READY") { add("Hasil", "Laporan siap. Klaimnya belum diperiksa terhadap sumber."); }
      else { add("Hasil", "Laporan belum siap (" + st + ")."); }
      if (typeof f.spent_usd === "number") { add("Biaya", usd(f.spent_usd)); }
      if (st === "REPORT_READY") { add("Menunggu kamu", "Baca laporan, atau jadikan dasar PRD. Teks laporan berasal dari web dan model, bukan perintah dari Argus."); }
    } else if (kind === "prd") {
      add("Permintaan", cutText(f.request || job.title, 200));
      add("Hasil", "Rencana " + (Number(f.issue_count) || 0) + " langkah" + (typeof f.turn === "string" ? " (giliran " + f.turn + ")" : "") + (f.stale ? ". Rencana ini basi." : "."));
      if (st === "AWAITING_HUMAN" && f.text_only === true) { add("Menunggu kamu", "Baca teksnya. Tidak ada rencana yang diterima dan tidak ada antrean; Claude yang membangunnya lewat kamu."); }
      else if (st === "AWAITING_HUMAN" && !f.stale) { add("Menunggu kamu", (Number(f.issue_count) || 0) === 0 ? "Penulis belum membuat rencana: baca pesan terakhirnya di kartu rencana atau kartu teknis, lalu balas di sana." : "Baca rencana, lalu terima atau balas penulis."); }
    } else { return [["Ringkasan", "Tidak ada ringkasan untuk jenis job ini."]]; }
    return rows;
  }
  function summaryBlock(rows) {
    var box = el("div", "jsum");
    rows.forEach(function (r) {
      var line = el("p", "jrow");
      line.appendChild(el("span", "jl", r[0]));
      line.appendChild(el("span", "jv", r[1]));
      box.appendChild(line);
    });
    return box;
  }
  function summaryDetails(job, f) {
    if (!f || typeof f !== "object" || f.refused) { return null; }
    var det = null;
    if (job.kind === "issue" && f.issue && typeof f.issue.text === "string") {
      det = el("details"); det.appendChild(el("summary", null, "Teks issue lengkap"));
      det.appendChild(el("p", "jfull", f.issue.text));
    } else if (job.kind === "code" && Array.isArray(f.files) && f.files.length) {
      det = el("details"); det.appendChild(el("summary", null, "Berkas yang disentuh (" + f.files.length + (f.files_cut ? "+" : "") + ")"));
      var ul = el("ul");
      f.files.forEach(function (x) { if (x && typeof x.path === "string") { ul.appendChild(el("li", "mono", x.path)); } });
      det.appendChild(ul);
    } else if ((job.kind === "prd" || job.kind === "research") && typeof (f.request || f.question) === "string") {
      det = el("details"); det.appendChild(el("summary", null, "Permintaan lengkap"));
      det.appendChild(el("p", "jfull", f.request || f.question));
    }
    return det;
  }
  var SUMMARY_ROUTE = { issue: "/api/issues/", code: "/api/approve/code/", research: "/api/research/", prd: "/api/approve/prd/" };
  function loadSummary(job, host) {
    var route = SUMMARY_ROUTE[job.kind];
    function show(f) {
      if (current !== job.id) { return; }
      clear(host);
      host.appendChild(summaryBlock(summaryRows(job, f)));
      var det = summaryDetails(job, f);
      if (det) { host.appendChild(det); }
      if (job.kind === "code" && job.state === "REVIEW_READY" && f && !f.refused) {
        var b = el("button", "go", "Buka kartu pasang");
        b.type = "button";
        b.addEventListener("click", function () { setMode("cards"); showInstall(job.id); });
        host.appendChild(b);
      }
    }
    if (!route) { show({}); return; }
    get(route + encodeURIComponent(job.id)).then(show).catch(function () { show(null); });
  }
  function open(id) {
    current = id;
    renderList();
    get("/api/threads/" + encodeURIComponent(id)).then(function (d) {
      clear(stream);
      var c = jobCard(d.job, d.spent_usd);
      c.appendChild(el("p", "muted mono", d.job.id));
      var sumHost = el("div", "jsumhost");
      c.appendChild(sumHost);
      loadSummary(d.job, sumHost);
      var rows = Object.keys(d.job.stages || {}).sort();
      if (rows.length) {
        var tb = el("table");
        rows.forEach(function (k) {
          var s = d.job.stages[k];
          var tr = el("tr");
          [k, s.kind, s.status, s.usd === null || s.usd === undefined ? "-" : usd(s.usd)].forEach(function (v) { tr.appendChild(el("td", null, v)); });
          tb.appendChild(tr);
        });
        c.appendChild(tb);
      }
      if (d.job.kind === "issue" && (d.job.state === "AWAITING_HUMAN" || d.job.state === "WRITE_FAILED")) {     // navigation only: the issue page holds Reply and Prepare Start
        var oi = el("button", "go", "Open issue to reply or start");
        oi.type = "button";
        oi.addEventListener("click", function () { setMode("issue"); showIssue(d.job.id); });
        c.appendChild(oi);
      }
      stream.appendChild(c);
      var back = el("button", null, "All jobs");
      back.type = "button";
      back.addEventListener("click", function () { current = null; renderList(); renderOverview(); });
      stream.appendChild(back);
    }).catch(function () { clear(stream); stream.appendChild(el("p", "muted", "Cannot read this job.")); });
  }
  function load() {
    loadBudget();
    loadTopics();
    get("/api/threads").then(function (d) {
      threads = d.threads || [];
      skipped.textContent = d.skipped ? d.skipped + " jobs cannot be shown" : "";
      updateSummary();
      renderList();
      if (current === null && mode === "status") { renderOverview(); }
      if (mode === "cost") { renderCost(); loadCap(); }
    }).catch(function () { summary.textContent = "failed to load"; });
    if (!(mode === "decide" && openDecision === null)) { loadDecisions(false); }       // in the Keputusan list the guarded poll below does it, once
  }

  // ---- C2b: issue mode. The card is the server's, shown field by field as text; Confirm sends only the token. -------------
  var mode = "status";
  var issueForm = document.getElementById("issue-form");
  var repoSel = document.getElementById("repo");
  var message = document.getElementById("message");
  var issues = [];
  var openIssue = null;
  var busy = false;
  var slot = document.getElementById("slot");
  var pending = null;                                   // the one card that may be live; a new one settles and removes the old
  function post(path, body) {
    return fetch(path, { method: "POST", credentials: "omit", cache: "no-store",
      headers: { "Content-Type": "application/json", "Accept": "application/json" }, body: JSON.stringify(body) })
      .then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (j) {
          if (!r.ok) { var err = new Error(j && j.refused ? String(j.refused) : "HTTP " + r.status); err.answered = true; throw err; }
          return j;
        });
      });
  }
  var LABELS = [["repo", "Repo"], ["job", "Job"], ["state", "State"], ["environment", "Environment"], ["commit", "Commit"],
    ["turn", "Turn"], ["turn_cap_usd", "Turn limit"], ["job_cap_usd", "Job limit"], ["reason", "Reason"],
    ["profile", "Profile"], ["model", "Model"], ["stage_models", "Model"], ["stage_caps", "Stage limits"], ["web", "Web"], ["data_sent", "Data sent"],
    ["free_models", "Free models"], ["runs_code", "Example code"], ["kind", "Kind"], ["job_title", "Title"], ["sha12", "Draft"], ["spent_usd", "Cost"], ["cap_usd", "Limit"], ["queue_usd", "Queue money"], ["queue", "Queue"], ["item", "Issue no."], ["drafter_cap_usd", "Drafter limit"], ["agent_cap_usd", "Agent limit"], ["attempt_usd", "One agent attempt"], ["money", "Money note"], ["ttl_hours", "Session lasts (hours)"], ["max_turns", "Turns at most"], ["turn_note", "One turn"], ["confirms", "This confirmation covers"], ["source_note", "Where the text comes from"], ["topic_title", "Topic"], ["continues", "Continues session"], ["carried_note", "What is carried over"],
    ["billed_usd", "Already spent on readings"], ["remaining_usd", "Left for readings"], ["left_usd", "Job money left"], ["failure", "How it failed"], ["after", "Bound to stage"], ["redrafts_done", "Redrafts from the chat so far"], ["redrafts_max", "At most"], ["note_max", "Note at most (characters)"], ["agent_attempt_usd", "One agent attempt after it"], ["drafter_attempt_usd", "One drafter attempt"], ["readers", "Readers"], ["patch_read_kind", "Readings said"], ["ref", "Ref"], ["branch", "Branch now"], ["head", "HEAD now"], ["target_branch", "The commit goes to branch"]];
  var USD_KEYS = { turn_cap_usd: 1, job_cap_usd: 1, spent_usd: 1, cap_usd: 1, queue_usd: 1, drafter_cap_usd: 1, agent_cap_usd: 1, attempt_usd: 1, billed_usd: 1, remaining_usd: 1, left_usd: 1 };
  function fact(parent, label, value) {
    var p = el("p", "fact");
    p.appendChild(el("b", null, label + ": "));
    p.appendChild(document.createTextNode(String(value)));
    parent.appendChild(p);
  }
  function changeView(c, v) {                           // D3: the drafter's declaration (a model's, not proof) of what it will and will not change; text nodes only
    var w = v.will_change || {}, n = v.will_not_change || {};
    var a = el("div", "block change");
    a.appendChild(el("h3", null, "Will change (declared by the drafter)"));
    a.appendChild(el("p", "note", (w.files && w.files.length ? w.files.join(", ") : "no file named") + "."));
    a.appendChild(el("p", "note", (w.new_tests_n || 0) + " new test file(s); " + (w.changed_tests_n || 0) + " existing test file(s) changed."));
    c.appendChild(a);
    var b = el("div", "block nochange");
    b.appendChild(el("h3", null, "Will not change (declared by the drafter)"));
    b.appendChild(el("p", "note", n.protected && n.protected.length ? "The agent is blocked from writing: " + n.protected.join(", ") + "." : "No protected file is named in the draft."));
    b.appendChild(el("p", "note", n.existing_tests_unchanged ? "No existing test is changed." : "The draft changes existing tests: read them before you go on."));
    c.appendChild(b);
    if (v.for_human) { say(c, "model", "in plain words (written by the drafter, a model)", v.for_human, "say"); }
    c.appendChild(el("p", "note", "If this adds something you did not ask for (a new screen, a new option), say no and write it in the topic instead."));
  }
  var PLAIN = { manager_new: "Open a chat session with the foreman.", issue_new: "Start the issue writer: it reads the repository (read only) and writes the issue for you to check.",
                issue_start: "Start the code job: the drafter writes the tests and a plan. Nothing is changed in the repository yet.",
                job_approve: "Let the agent write the code from this draft. It only prepares a patch; nothing is installed.",
                queue_step: "Start the next issue of the queue: the drafter writes the tests and a plan. Nothing is changed in the repository yet.",
                draft_redraft: "A drafter writes the tests and the contract of this issue again, told your note as yours. Nothing is approved or applied; you decide on the new draft yourself.",
                draft_approve: "Let the agent write the code from this draft of the queue. It only prepares a patch; nothing is installed.", patch_read_run: "Have two models read the patch. They only read.",
                code_apply: "Install the patch into the repository as one commit on this machine. Nothing is pushed.",
                examples_read_run: "Two models (not people) read the numbers of the plan's examples, one after the other. They only read; nothing in the plan or the repository changes.",
                examples_accept: "Write down, in your own words, that you accept what the two readers said about the numbers. It changes nothing in the plan and spends nothing.",
                plan_accept: "Three things in a row: accept this plan, release the queue's money, start the drafter of issue 1. You still decide on every draft and every install yourself.",
                project_research_new: "A model reads a read-only copy of the project and answers your question with quotes from the files. It changes nothing and writes no code." };
  var CAP_KEY = { draft_redraft: "drafter_cap_usd", issue_new: "turn_cap_usd", issue_start: "job_cap_usd", job_approve: "agent_cap_usd", patch_read_run: "remaining_usd", examples_read_run: "remaining_usd", project_research_new: "job_cap_usd" };
  function renderCard(prep, done) {
    var card = prep.card;
    var applies = card.action === "prd_reply" || card.action === "patch_read_run" || card.action === "code_apply" || card.action === "examples_read_run" || card.action === "examples_accept";      // SPEC_CHAT_APPLY_REPLY: the plan page's reply and the install card's two buttons
    var c = el("article", "card");
    var tech = el("div", "tech");                       // F48: the technical rows go in a fold; the plain sentence, the flags, the blocks of the draft and the money stay on top
    c.appendChild(el("h2", null, card.title));
    if (PLAIN[card.action]) { c.appendChild(el("p", "note plain", PLAIN[card.action])); }
    var capv = card[CAP_KEY[card.action]];
    if (typeof capv === "number" && isFinite(capv) && capv > 0) { c.appendChild(el("p", "note plain", "At most " + usd(capv) + " can be spent on this step.")); }       // the one number that matters, outside the fold
    (card.flags || []).forEach(function (f) { say(c, "mesin", "machine flag", f, "say warn"); });      // the machine's marks come first, above every green line (T3 light)
    if (card.change_view) { changeView(c, card.change_view); }
    if (card.then_step) { say(c, "mesin", "then, by itself", "After the install, the drafter of issue " + String(card.then_step.item) + " starts by itself (at most " + usd(card.then_step.drafter_cap_usd) + "). Its draft still waits for you.", "say warn"); }          // F63 (SPEC_ACCEPT_PLAN 4): the card says what the confirm also starts
    if (card.readers) { fact(c, "Then, by itself", String(card.readers.note)); if (card.readers.auto === true) { fact(c, "Readers' money, at most", usd(card.readers.remaining_usd)); } }       // SPEC_AUTO_PATCH_READERS: the server's words, as text       // SPEC_FOREMAN_STEPS D3: the draft in plain blocks, to compare with what you asked for
    if (card.action === "code_apply" && Array.isArray(card.allow_failed) && card.allow_failed.length) {          // the confirm card says which failed examples are accepted, as text
      var fbox = el("div", "block");
      fbox.appendChild(el("h3", null, "You accept that these examples failed: " + card.allow_failed.join(", ")));
      (card.examples_failed || []).forEach(function (x) {
        say(fbox, "model", "example " + String(x.id) + " (" + String(x.tier) + "; written by the writer, a model)", String(x.says) + " The code returned: " + String(x.actual), "say");
      });
      if (card.allow_note) { fbox.appendChild(el("p", "note", String(card.allow_note))); }
      c.appendChild(fbox);
    }
    if (card.action === "examples_read_run") {              // SPEC_CHAT_EXAMPLES_READ: the items the run will read and the two models, as text
      fact(c, "Items to read", (card.items || []).join(", "));
      fact(tech, "Readers", (card.reader_ids || []).join(", then "));
      if (card.note) { c.appendChild(el("p", "note", String(card.note))); }
    }
    if (card.action === "examples_accept") {                // the notes are the readers' (models'), shown as text and labelled; the reason is the person's own
      (card.items || []).forEach(function (it) {
        var box = el("div", "block");
        box.appendChild(el("h3", null, "Issue " + String(it.n)));
        (it.concerns || []).forEach(function (cn) {
          say(box, "model", String(cn.verdict) + " by " + String(cn.reader_id) + " (written by a model; sources: " + ((cn.sources || []).join(", ") || "none") + ")", cn.note, "say");
        });
        fact(tech, "Issue " + String(it.n) + " bundle / concerns", String(it.bundle_sha256).slice(0, 12) + " / " + String(it.concerns_sha256).slice(0, 12));
        c.appendChild(box);
      });
      fact(c, "Your reason", String(card.reason || ""));
      if (card.label) { c.appendChild(el("p", "note", String(card.label))); }
      if (card.note) { c.appendChild(el("p", "note", String(card.note))); }
    }
    LABELS.forEach(function (kv) {
      var v = card[kv[0]];
      if (v === undefined || v === null || v === "") { return; }
      if (kv[0] === "sha12" && card.action === "project_research_new") { return; }
      fact(tech, kv[1], USD_KEYS[kv[0]] ? usd(v) : v);
    });
    if (card.counts && typeof card.counts === "object") { fact(tech, "The copy", Object.keys(card.counts).map(function (k) { return k + " " + String(card.counts[k]); }).join(", ")); }
    if (card.withheld && card.withheld.length) { fact(tech, "Left out by name or content (first ones)", card.withheld.join(", ")); }
    if (card.snapshot_sha256) { fact(tech, "Copy digest", String(card.snapshot_sha256).slice(0, 12)); }
    if (card.source) { fact(tech, "Started from", "the foreman's proposal" + (card.source.edited ? ", edited by you" : ", as written")); }
    if (card.issue_title) { fact(tech, "Issue title", card.issue_title); }
    if (card.folder_sha) { fact(tech, "Folder sha", String(card.folder_sha).slice(0, 12)); }
    if (card.draft_sha) { fact(tech, "Draft sha", String(card.draft_sha).slice(0, 12)); }
    if (card.writable) { fact(tech, "Files it may touch (written by a model)", card.writable.join(", ")); }
    (card.validations || []).forEach(function (v) { fact(tech, "Check " + v.id + " (written by a model)", (v.must_pass || []).join(", ") || "no test name"); });
    if (card.changed_tests_n) { say(c, "mesin", "machine flag", "This draft changes existing tests: " + card.changed_tests.join(", ") + (card.changed_tests_n > card.changed_tests.length ? " and " + (card.changed_tests_n - card.changed_tests.length) + " more" : ""), "say warn"); }
    if (card.summary_note) { say(c, "mesin", "machine flag", "The plan summary is not available for this draft; its content can be read in the terminal (DRAFT_REVIEW.md).", "say warn"); }
    if (card.plan) {
      var more = el("details", "more");
      more.appendChild(el("summary", null, "Text by the writer (a model), not proof: plan, risks, notes"));
      [["plan", card.plan.steps], ["planned files", card.plan.files], ["risks", card.plan.risks], ["warnings", card.warnings], ["not proven automatically", card.unverifiable]].forEach(function (kv) {
        (kv[1] || []).forEach(function (s) { say(more, "model", kv[0] + " (written by a model)", s, "say"); });
      });
      if (card.baseline_note) { say(more, "mesin", "machine flag", card.baseline_note, "say warn"); }
      c.appendChild(more);
    }
    if (card.refs === "unreadable") { say(c, "mesin", "machine flag", "The reference repos cannot be read from this job's record.", "say warn"); }
    else if (card.refs && card.refs.length) { say(c, "mesin", "reference repos (read by the writer, read only)", card.refs.map(function (r) { return r.name + "@" + r.commit12; }).join(", "), "say"); }
    if (card.request) {
      say(c, card.request_by === "chat" ? "atha" : "tak", card.request_by === "chat" ? "first request, started from the chat (recorded via the UI)" : "first request, from the terminal (a person or a Claude session, not recorded)", card.request + (card.request_cut ? " … (cut)" : ""), "say");
      if (card.request_count > 1) { c.appendChild(el("p", "note", (card.request_count - 1) + " replies from the terminal are not shown on this card.")); }
    }
    if (card.item_text) { var it = el("details", "more"); it.appendChild(el("summary", null, "The issue text (written by a model)")); say(it, "model", card.action === "job_approve" ? "issue text (written by a model, from the issue writer)" : "issue text (written by a model, from the PRD writer)", card.item_text, "say"); c.appendChild(it); }
    if (card.summary) {
      var sum = el("details", "more");
      sum.appendChild(el("summary", null, "Writer's summary (written by a model, not proof)"));
      say(sum, "model", "writer's summary (written by a model)", card.summary, "say");
      c.appendChild(sum);
    }
    (card.issues || []).forEach(function (i) { fact(tech, "Issue " + i.n, i.title + (i.warning ? " (no example of new behaviour)" : "")); });
    if (applies) {
      (card.files || []).forEach(function (f) { fact(tech, "File", f.path + ((f.marks || []).length ? " (machine flag: " + f.marks.join("; ") + ")" : "")); });
      if (card.detached_note) { say(c, "mesin", "machine flag", card.detached_note, "say warn"); }
      if (card.note) { c.appendChild(el("p", "note", card.note)); }
      if (card.declaration) { c.appendChild(el("p", "note", card.declaration + ".")); }
    }
    if (card.message) { c.appendChild(el("p", "msg human", card.message)); }
    if (card.action === "draft_redraft" && card.human_note) { say(c, "atha", "your note (the drafter is told exactly this, as yours)", card.human_note, "say"); }
    if (card.issue_text) { var ix = el("details", "more"); ix.appendChild(el("summary", null, "The full issue text (written by a model)")); ix.appendChild(el("p", "msg", card.issue_text)); c.appendChild(ix); }
    if (tech.children.length) { var td = el("details", "more"); td.appendChild(el("summary", null, "Technical details")); td.appendChild(tech); c.appendChild(td); }
    c.appendChild(el("p", "note", "Cost exposure counted: " + usd(prep.exposure_usd) + ". Nothing runs before Confirm."));
    var row = el("div", "actions");
    var ok = el("button", "go", "Confirm");
    ok.type = "button";
    ok.disabled = true;                                 // armed after the server's minimum delay; never the default of a key press
    var no = el("button", null, "Cancel");
    no.type = "button";
    var armed = setTimeout(function () { ok.disabled = false; }, Math.ceil((prep.min_delay_s || 1) * 1000) + 300);
    var expire = setTimeout(function () { ok.disabled = true; c.appendChild(el("p", "note", "Card expired: prepare it again.")); }, ((prep.expires_s || 300) - 5) * 1000);
    function settle() { clearTimeout(armed); clearTimeout(expire); ok.disabled = true; no.disabled = true; }
    no.addEventListener("click", function () { removeCard(c); });
    c.settle = settle;
    c.confirmNow = function () { if (!ok.disabled) { ok.click(); } };
    ok.addEventListener("click", function () {
      if (ok.disabled) { return; }
      ok.disabled = true;
      c.sent = true;
      no.disabled = true;                               // once sent, the server may run it: no Batal that only looks like one
      post("/api/confirm", { token: prep.token }).then(function (r) {
        c.sent = false;
        c.done = true;                                  // F49: a card that has been answered no longer blocks the next card that comes by itself
        settle();
        if (card.action === "manager_new") { removeCard(c); done(r); return; }          // 2026-12-09 (Atha: "pop up ini ilangin aja. Ganggu"): the foreman view says "The session is starting." by itself; this Started card for a new session only got in the way
        clear(c);
        c.appendChild(el("h2", null, "Started"));
        if (r.job) { fact(c, "Job", r.job); }
        if (card.action === "plan_accept") { acceptResult(c, r); }
        c.appendChild(el("p", "note", card.action === "plan_accept" ? "You decide on each draft yourself, and on each install." : card.action === "queue_go" ? "Queue money is released up to the limit on the card. Nothing runs yet; start the first issue from the queue card in the Queue tab." : card.action === "prd_reply" ? "The writer is writing the plan again (one turn). It appears on the plan card and in the PRD room; an approval of the old plan no longer counts." : card.action === "patch_read_run" ? "The two readers are running (a few minutes). Their notes appear on the install card." : card.action === "examples_read_run" ? "The two number readers are running (a few minutes). When they finish, press the accept button again (Setujui PRD in the PRD room): it opens, or it offers to accept their concerns." : card.action === "examples_accept" ? "Your acceptance is recorded for the items on the card. Press the accept button again (Setujui PRD in the PRD room)." : card.action === "code_apply" ? "The command is running. It makes one commit in the repository on this machine: nothing is pushed or deployed. The job state shows on the install card." : card.action === "job_approve" ? "The code agent is running (5 to 17 minutes). Nothing is applied. When it finishes, the job shows in Decisions with an Open install card button." : card.draft_sha ? "The code agent is running (5 to 17 minutes). The result appears on the queue card; the install card then offers the readers and the install." : (card.queue && card.item) ? "The drafter is writing tests and the contract (a few minutes). The draft appears on the queue card; you still confirm it yourself." : card.action === "prd_new" && card.counts ? "The PRD about Argus is being written (one turn, text only). It appears in the Queue tab as text: there is no plan to accept and no queue." : card.action === "prd_new" ? "The PRD is being written (one turn). The result appears in the Queue tab. A refusal before the job is made (queue waiting, repo changed) shows only in the terminal. Running the queue is still done from the terminal." : card.action === "project_research_new" ? "The reader is reading a read-only copy of the project (a few minutes). The answer appears in the project list." : card.action === "research_new" ? "The result is in the research list." : (card.action.indexOf("job_") === 0 ? "Decision recorded; the job state is in the Decisions tab." : "The result is in the issue list.")));
        var close = el("button", null, "Close");
        close.type = "button";
        close.addEventListener("click", function () { removeCard(c); });
        c.appendChild(close);
        done(r);
      }).catch(function (e) {
        c.sent = false;
        settle();
        if (e.answered) {
          c.appendChild(el("p", "note", "Refused: " + e.message));
          no.disabled = false;
        } else {                                        // no answer: the server may have run it; do not prepare the same thing again blind
          c.appendChild(el("p", "note", "Status unknown, it may already be running. Check the " + (applies ? "card" : card.action === "prd_new" ? "Queue tab" : card.action === "manager_new" ? "Foreman view" : card.action === "research_new" ? "research list" : card.action === "project_research_new" ? "project list" : (card.action.indexOf("job_") === 0 ? "Decisions tab" : "issue list")) + " before trying again."));
          no.disabled = false;
          if (card.action === "plan_accept" && mode === "manager") { fastReload(); }          // a lost answer: read the steps again, they say where it got to
          else if (card.action === "plan_accept" && mode === "cards" && openKind === "room" && openCard !== null) { showRoom(openCard); }          // F71: the room reads where it got to
          if (applies) { if (mode === "cards" && openCard !== null) { if (openKind === "install") { showInstall(openCard); } else if (openKind === "plan") { showPlan(openCard); } else if (openKind === "room") { showRoom(openCard); } } else if (mode === "manager") { dropInstall(); mgr.seq++; loadManager(); } }
          else if (card.action === "research_new") { loadResearch(); }
          else if (card.action === "project_research_new") { loadPread(); }
          else if (card.action === "manager_new") { mgr.expect = 12; if (mode === "manager") { loadManager(); } }
          else if (card.action.indexOf("job_") === 0) { loadDecisions(); }
          else {
            loadIssues();
            if (mode === "issue" && openIssue !== null) { showIssue(openIssue, true); }
          }
        }
      });
    });
    row.appendChild(ok);
    row.appendChild(no);
    c.appendChild(row);
    return c;
  }
  function removeCard(c) {                              // a button acts on its own card, never on whichever card is current
    c.settle();
    if (c.parentNode) { c.parentNode.removeChild(c); }
    if (pending === c) { pending = null; }
  }
  function cardOnScreen() { return !!pending && !pending.done; }      // a card still waiting for its Confirm; the Started note of a finished one does not count
  function dropPending() {
    if (pending && pending.sent) { return; }               // a confirm is on its way: the card stays until the server answers
    if (pending) { pending.settle(); if (pending.parentNode) { pending.parentNode.removeChild(pending); } pending = null; }
  }
  function showNote(text) {
    dropPending();
    var c = el("article", "card");
    c.appendChild(el("p", "note", text));
    c.settle = function () {};
    pending = c;
    slot.appendChild(c);
  }
  var ONE_TAP_MAX_USD = 0.5;                              // F56: the most one turn of a writer may cost for its start to need no second tap
  function oneTapSafe(card) {                           // a writer's start by one tap only when its card is clean (no machine flag) and one turn is small; any other card waits for its own Confirm
    if (card && (card.one_tap === false || (card.source && card.source.evidence === true))) { return false; }      // SPEC_FOREMAN_READ_CONTEXT 3: the foreman had text from a project's files in its context: the person reads this card, whatever the route
    if (card && card.action === "project_research_new") {        // SPEC_FOREMAN_READ_ROUTE: a reading started from a foreman proposal, and only when no file was left out as a secret and both caps are small
      var cp = card.counts;
      return !!card.source && card.source.from === "manager" && !!cp && cp.withheld_name === 0 && cp.withheld_content === 0 && typeof card.turn_cap_usd === "number" && card.turn_cap_usd > 0 && card.turn_cap_usd <= ONE_TAP_MAX_USD && typeof card.job_cap_usd === "number" && card.job_cap_usd > 0 && card.job_cap_usd <= ONE_TAP_MAX_USD;
    }
    return !!card && (card.action === "issue_new" || card.action === "prd_new") && !card.counts && card.text_only !== true && !(card.flags && card.flags.length) && typeof card.turn_cap_usd === "number" && card.turn_cap_usd > 0 && card.turn_cap_usd <= ONE_TAP_MAX_USD;
  }
  function autoSafe(card) {                            // SPEC_FOREMAN_AUTO_READ: only the card the server vouched for (auto_ok, the source says explicit), a read, a clean copy, small caps
    if (!card || card.auto_ok !== true || card.action !== "project_research_new" || !card.source || card.source.from !== "manager" || card.source.auto !== "explicit" || card.source.edited === true) { return false; }
    var cp = card.counts;
    return !!cp && cp.withheld_name === 0 && cp.withheld_content === 0 && !(card.flags && card.flags.length) && typeof card.turn_cap_usd === "number" && card.turn_cap_usd > 0 && card.turn_cap_usd <= ONE_TAP_MAX_USD
      && typeof card.job_cap_usd === "number" && card.job_cap_usd > 0 && card.job_cap_usd <= 0.3 + 1e-9;
  }
  function prepare(body, opts) {
    if (busy || (pending && pending.sent)) { return; }
    busy = true;
    if (fromProposal && (body.action === "research_new" || body.action === "prd_new" || body.action === "issue_new" || body.action === "project_research_new") && body.source_job === undefined) { body.source_job = fromProposal.job; body.source_turn = String(fromProposal.turn); }
    var ctx = { mode: mode, open: openIssue };
    post("/api/prepare", body).then(function (prep) {
      busy = false;
      if (pending && pending.sent) { return; }          // a confirm went out meanwhile: this card is not shown, its token lapses
      if (mode !== ctx.mode || openIssue !== ctx.open) { return; }     // the user moved on while it was prepared: the token just lapses
      dropPending();
      var c = renderCard(prep, function (r) {
        message.value = "";
        grow();
        fromProposal = null;                            // the source belongs to the one form it filled: a later form is the person's own
        if (mode === "manager") {
          if (body.action === "manager_new") { mgr.expect = 12; mgr.want = r.job || null; mgr.newTopic = false; loadManager(); }
          else if ((body.action === "issue_new" || body.action === "prd_new" || body.action === "project_research_new") && r.job) { fastReload(); }                    // F48: stay in the chat: the writer's steps come under the conversation       // the writer is working on it: go and watch it; the Started card stays on screen (setMode would drop it)
          if (body.action === "issue_start" || body.action === "job_approve" || body.action === "patch_read_run" || body.action === "examples_read_run" || body.action === "examples_accept" || body.action === "code_apply" || body.action === "issue_reply" || body.action === "prd_reply" || body.action === "plan_accept") { dropInstall(); fastReload(); }          // the step moved on: read the steps again (the next card comes by itself)
          return;                                         // research and PRD: the Started card says where it went
        }
        if (mode !== "manager" && (body.action === "prd_new" || body.action === "research_new" || body.action === "issue_new")) {          // F66: a direct request was sent: back to the foreman, the Started card stays
          var kept = c;
          setMode("manager");
          slot.appendChild(kept);
          pending = kept;
          return;
        }
        if (mode === "research") { loadResearch(); if (r.job) { showResearch(r.job); } return; }
        if (mode === "project") { loadPread(); if (r.job) { showPread(r.job); } return; }
        if (mode === "prd") { return; }
        if (mode === "cards" && openCard !== null) { if (openKind === "queue") { showCard("queue", openCard); } else if (openKind === "install") { showInstall(openCard); } else if (openKind === "draft") { showDraft(openCard); } else if (openKind === "room") { showRoom(openCard, true); } else { showPlan(openCard); } return; }
        if (mode === "decide") { if (openDecision !== null) { showDecision(openDecision); } else { loadDecisions(); } return; }
        loadIssues();
        if (r.job && mode === "issue") { showIssue(r.job, true); }
      });
      pending = c;
      slot.appendChild(c);
      c.scrollIntoView({ block: "nearest" });
      if (opts && opts.auto && autoSafe(prep.card)) {           // SPEC_FOREMAN_AUTO_READ: the countdown ran out without a Batal: the same card, token and digest are confirmed once the server's minimum delay has passed
        setTimeout(function () { if (pending === c && !c.sent && c.confirmNow) { c.confirmNow(); } }, Math.ceil((prep.min_delay_s || 1) * 1000) + 400);
      } else if (opts && opts.oneTap && oneTapSafe(prep.card)) {       // F56: the tap on the proposal's Start was the decision; the same card, token and digest are confirmed once the server's minimum delay has passed
        setTimeout(function () { if (pending === c && !c.sent && c.confirmNow) { c.confirmNow(); } }, Math.ceil((prep.min_delay_s || 1) * 1000) + 400);
      }
    }).catch(function (e) {
      busy = false;
      if (pending && pending.sent) { return; }
      showNote("Could not prepare: " + e.message);
    });
  }
  function issueCard(t) {
    var c = el("article", "card");
    c.appendChild(el("h2", null, t.title || t.id));
    var row = el("div", "row");
    row.appendChild(el("span", "state " + stateClass(t.state), t.state));
    row.appendChild(el("span", null, t.repo));
    c.appendChild(row);
    c.addEventListener("click", function () { showIssue(t.id); });
    return c;
  }
  function renderIssues() {
    clear(stream);
    if (!issues.length) { stream.appendChild(el("p", "muted", "No issues yet. Write one below.")); }
    issues.slice(0, 20).forEach(function (t) { stream.appendChild(issueCard(t)); });
  }
  function act(label, build, cls) {
    var b = el("button", cls, label);
    b.type = "button";
    b.addEventListener("click", function () { prepare(build()); });
    return b;
  }
  function grow() {                                    // one line at first; it grows with the text up to the CSS limit and shrinks back when sent
    message.style.height = "auto";
    if (message.value !== "") { message.style.height = Math.min(message.scrollHeight, 112) + "px"; }
  }
  function formState() {
    document.getElementById("box").setAttribute("data-mode", mode);
    grow();
    var r = mode === "research", p = mode === "prd";
    var q = mode === "project";
    var f = mode === "manager";
    message.maxLength = f ? 2000 : 6000;
    if (q) { message.maxLength = 2000; }                // the server refuses a foreman message over 2000 characters
    repoSel.hidden = r || (!p && openIssue !== null) || f;
    var what = f ? "Send to the foreman" : q ? "Prepare project question" : r ? "Prepare research" : (p ? "Prepare PRD" : (openIssue !== null ? "Prepare reply" : "Prepare new issue"));
    document.getElementById("prepare").setAttribute("aria-label", what);
    document.getElementById("type-label").textContent = f ? "Foreman" : q ? "Project question" : r ? "Research" : (p ? "PRD" : (openIssue !== null ? "Reply to this issue" : "New issue"));
    message.placeholder = f ? "Message the foreman" : q ? "Ask about the project (20 to 2000 characters)" : r ? "Write the research question (20 to 2000 characters)" : (p ? "Write the PRD request: what changes and why" : "Write a message");
  }
  function showIssue(id, keep, tries) {                 // keep: the card on screen is this issue's own result or status; tries: reads left
    if (!keep && id !== openIssue) { dropPending(); }
    if (!keep) { fromProposal = null; }                // the person opened an issue: a form typed later is their own
    var left = tries === undefined ? (keep ? 3 : 0) : tries;     // a job just started may not be readable yet: read again a few times
    get("/api/issues/" + encodeURIComponent(id)).then(function (d) {
      if (mode === "prd") { return; }                   // the user moved to the PRD form while this was read: draw nothing
      openIssue = id;
      formState();
      clear(stream);
      var c = el("article", "card");
      c.appendChild(el("h2", "mono", d.id));
      var row = el("div", "row");
      row.appendChild(el("span", "state " + stateClass(d.state), d.state));
      row.appendChild(el("span", null, d.repo));
      row.appendChild(el("span", null, "turn " + d.turn));
      c.appendChild(row);
      if (d.busy) { c.appendChild(el("p", "note", "The writer is still working.")); }
      (d.conversation || []).forEach(function (m) {
        c.appendChild(el("p", "msg " + (m.from === "human" ? "human" : ""), (m.from === "human" ? "You: " : "Writer: ") + m.text));
        (m.questions || []).forEach(function (q) { c.appendChild(el("p", "msg", "? " + q)); });
      });
      if (d.issue) { c.appendChild(el("h2", null, "Issue")); c.appendChild(el("p", "msg", d.issue.text)); }
      if (d.examples) { c.appendChild(el("h2", null, "Examples")); c.appendChild(exampleBlock(d.examples)); }
      if (d.last_run) { c.appendChild(el("p", "muted", d.last_run.line)); }
      var link = viewerLink(d.handoff ? VIEWER + d.handoff : null);
      if (link) { c.appendChild(link); }
      var acts = el("div", "actions");
      if (!d.busy) {
        acts.appendChild(act("Reply", function () { return { action: "issue_reply", job: d.id, message: message.value }; }));
        if (d.issue) { acts.appendChild(act("Prepare Start", function () { return { action: "issue_start", job: d.id }; }, "go")); }
        acts.appendChild(act("Abandon", function () { return { action: "issue_abandon", job: d.id, reason: message.value }; }));
      }
      c.appendChild(acts);
      stream.appendChild(c);
      var back = el("button", null, "All issues");
      back.type = "button";
      back.addEventListener("click", function () { dropPending(); openIssue = null; fromProposal = null; formState(); renderIssues(); });
      stream.appendChild(back);
    }).catch(function () {
      if (left > 0) { setTimeout(function () { if (openIssue === id || mode === "issue") { showIssue(id, keep, left - 1); } }, 1500); return; }
      clear(stream); stream.appendChild(el("p", "muted", "Cannot read this issue."));
    });
  }
  function loadIssues() {
    get("/api/issues").then(function (d) {
      issues = d.issues || [];
      if (mode === "project") { return; }               // the project list fills the select in this mode
      var keep = repoSel.value;
      clear(repoSel);
      ((mode === "prd" && d.prd_repos) || d.repos || []).forEach(function (r) { var o = el("option", null, r); o.value = r; repoSel.appendChild(o); });
      if (keep) { repoSel.value = keep; }
      if (mode === "issue" && openIssue === null) { renderIssues(); }
    }).catch(function () { summary.textContent = "failed to load issues"; });
  }
  // ---- C3: research mode. A report is text from the web and a model: it goes on the page as text under the server's banner. ----------
  var researchJobs = [];
  var openResearch = null;
  var researchSeq = 0;                                  // a draw belongs to the last request: an older answer draws nothing
  var researchLive = false;                             // the open job can still change, so the poll redraws it
  function researchCard(t) {
    var c = el("article", "card");
    c.appendChild(el("h2", null, t.title || t.id));
    var row = el("div", "row");
    row.appendChild(el("span", "state " + stateClass(t.state), t.state));
    if (t.busy) { row.appendChild(el("span", null, "running")); }
    c.appendChild(row);
    c.addEventListener("click", function () { showResearch(t.id); });
    return c;
  }
  function renderResearchList() {
    clear(stream);
    if (!researchJobs.length) { stream.appendChild(el("p", "muted", "No research yet. Write a question below.")); }
    researchJobs.slice(0, 20).forEach(function (t) { stream.appendChild(researchCard(t)); });
  }
  function loadResearch() {
    get("/api/research").then(function (d) {
      researchJobs = d.research || [];
      if (mode === "research" && openResearch === null) { renderResearchList(); }
    }).catch(function () { summary.textContent = "failed to load research"; });
  }
  var SECTIONS_MAX = 40;
  function reportSections(text) {                       // 3e: the report cut into its own parts for folding. Only the places a line starts with "## " are used, never what the line says: nothing is read for a label.
    var out = [{ title: "Report header", body: [] }];
    String(text).split("\n").forEach(function (ln) {
      if (ln.slice(0, 3) === "## " && out.length < SECTIONS_MAX) { out.push({ title: ln.slice(3, 123).trim(), body: [] }); }
      else { out[out.length - 1].body.push(ln); }
    });
    return out.map(function (x) { return { title: x.title, text: x.body.join("\n").trim() }; }).filter(function (x, i) { return x.text !== "" || i > 0; });
  }
  function showResearch(id) {
    var my = ++researchSeq;
    openResearch = id;
    get("/api/research/" + encodeURIComponent(id)).then(function (d) {
      if (mode !== "research" || my !== researchSeq) { return; }
      researchLive = !!(d.busy || d.state === "starting" || d.stalled);
      clear(stream);
      var c = el("article", "card");
      c.appendChild(el("h2", "mono", d.id));
      var row = el("div", "row");
      row.appendChild(el("span", "state " + stateClass(d.state), d.state));
      if (d.busy) { row.appendChild(el("span", null, "running")); }
      if (typeof d.spent_usd === "number" || d.spent_usd === null) { row.appendChild(el("span", null, usd(d.spent_usd) + " of " + usd(d.cap_usd))); }
      c.appendChild(row);
      if (d.state === "starting") { c.appendChild(el("p", "note", "The research is starting.")); }
      if (d.state === "refused") { c.appendChild(el("p", "note", "Refused before it started: " + d.line)); }
      if (d.stalled) { c.appendChild(el("p", "note", "No process from this chat is running it: it is running from the terminal or has stalled. Check argus status " + d.id + ".")); }
      if (d.question) { c.appendChild(el("p", "msg human", "Question: " + d.question)); }
      if (d.report) {
        var n = d.counts || {};
        var tally = " " + (n.SUPPORTED || 0) + " supported, " + (n.PARTIAL || 0) + " partial, " + (n.UNSUPPORTED || 0) + " unsupported.";
        c.appendChild(el("p", "note", d.checked ? "Checked by e1 (it only marks claims):" + tally : "Not checked by e1."));
        c.appendChild(el("p", "note", d.banner));
        if (d.report.withheld) { c.appendChild(el("p", "note", d.report.withheld)); }
        else {
          if (d.report.cut) { c.appendChild(el("p", "note", "Cut: sources at the end may be missing.")); }
          say(c, "model", "report text (written by a model from web pages; not proof)", "", "say");
          var secs = reportSections(d.report.text);
          if (!secs.length) { c.appendChild(el("p", "note", "The report file is empty.")); }
          secs.forEach(function (sec, i) {
            var det = el("details", "more");
            if (i === (secs[0].title === "Report header" ? 1 : 0)) { det.open = true; }      // the first section after the header (the summary comes first): by position only
            det.appendChild(el("summary", null, sec.title));
            det.appendChild(el("pre", "report", sec.text));
            c.appendChild(det);
          });
        }
      }
      var link = viewerLink(d.state === "starting" || d.state === "refused" ? null : VIEWER + d.id);
      if (link) { c.appendChild(link); }
      stream.appendChild(c);
      var back = el("button", null, "All research");
      back.type = "button";
      back.addEventListener("click", function () { researchSeq++; openResearch = null; renderResearchList(); loadResearch(); });
      stream.appendChild(back);
    }).catch(function () { clear(stream); stream.appendChild(el("p", "muted", "Cannot read this research.")); });
  }
  // ---- F67: project research. The answer is text from a model about files in a project: it goes on the page as text under the server's banner; the quotes were checked by the harness against the files, the answer was not. ----
  var preadJobs = [], preadRepos = [];
  var openPread = null;
  var PRD_FILL_MAX = 4000;                              // the PRD text limit of the server (prd_writer.message_max), in code points
  var preadSeq = 0;                                     // a draw belongs to the last request: an older answer draws nothing
  var preadLive = false;                                // the open job can still change, so the poll redraws it
  function preadCard(t) {
    var c = el("article", "card");
    c.appendChild(el("h2", null, t.title || t.id));
    var row = el("div", "row");
    row.appendChild(el("span", "state " + stateClass(t.state), t.state));
    if (t.repo) { row.appendChild(el("span", null, t.repo)); }
    if (t.busy) { row.appendChild(el("span", null, "running")); }
    c.appendChild(row);
    c.addEventListener("click", function () { showPread(t.id); });
    return c;
  }
  function renderPreadList() {
    clear(stream);
    if (!preadJobs.length) { stream.appendChild(el("p", "muted", "No project question yet. Choose the project and write a question below.")); }
    preadJobs.slice(0, 20).forEach(function (t) { stream.appendChild(preadCard(t)); });
  }
  function loadPread() {
    get("/api/pread").then(function (d) {
      preadJobs = d.pread || [];
      preadRepos = d.repos || [];
      if (mode === "project") {
        var keep = repoSel.value;
        clear(repoSel);
        preadRepos.forEach(function (r) { var o = el("option", null, r); o.value = r; repoSel.appendChild(o); });
        if (keep && preadRepos.indexOf(keep) !== -1) { repoSel.value = keep; }
        if (openPread === null) { renderPreadList(); }
      }
    }).catch(function () { summary.textContent = "failed to load project questions"; if (mode === "project" && openPread === null) { clear(stream); stream.appendChild(el("p", "muted", "Cannot read the project questions. Try Refresh.")); } });
  }
  function preadLines(a, b) { return typeof a === "number" ? "lines " + a + (typeof b === "number" && b !== a ? "-" + b : "") : "lines unknown"; }
  function showPread(id) {
    var my = ++preadSeq;
    openPread = id;
    get("/api/pread/" + encodeURIComponent(id)).then(function (d) {
      if (mode !== "project" || my !== preadSeq) { return; }
      preadLive = !!(d.busy || d.state === "starting" || d.state === "NEW" || d.state === "READING");
      clear(stream);
      var c = el("article", "card");
      c.appendChild(el("h2", "mono", d.id));
      var row = el("div", "row");
      row.appendChild(el("span", "state " + stateClass(d.state), d.state));
      if (d.repo) { row.appendChild(el("span", null, d.repo + (d.commit ? " @ " + String(d.commit).slice(0, 12) : ""))); }
      if (d.busy) { row.appendChild(el("span", null, "running")); }
      if (typeof d.spent_usd === "number" || d.spent_usd === null) { row.appendChild(el("span", null, usd(d.spent_usd) + " of " + usd(d.cap_usd))); }
      c.appendChild(row);
      if (d.state === "starting") { c.appendChild(el("p", "note", "The reader is starting.")); }
      if (d.state === "refused") { c.appendChild(el("p", "note", "Refused before it started: " + d.line)); }
      if (d.question) { c.appendChild(el("p", "msg human", "Question: " + d.question)); }
      var rp = d.report;
      if (rp) {
        c.appendChild(el("p", "note", d.banner));
        if (rp.withheld) { c.appendChild(el("p", "note", rp.withheld)); }
        else {
          if (rp.answer) { say(c, "model", "answer (written by a model; not proof)", rp.answer, "say"); }
          var fs = rp.findings || [];
          c.appendChild(el("p", "note", fs.length + " quotes, each checked by the harness against the files it read." + (rp.dropped ? " " + rp.dropped + " dropped (not found in the files)." : "") + (rp.narrowed ? " " + rp.narrowed + " cut to the lines that hold the quote." : "")));
          fs.forEach(function (f) {
            var det = el("details", "more");
            det.appendChild(el("summary", "mono", f.file + " (" + preadLines(f.start_line, f.end_line) + ")"));
            det.appendChild(el("pre", "report", f.quote));
            if (f.note) { det.appendChild(el("p", "note", "Note by the model: " + f.note)); }
            c.appendChild(det);
          });
          (rp.unknown || []).forEach(function (u) { say(c, "model", "not found out (written by a model)", u, "say"); });
        }
      }
      if (d.last_run && d.last_run.code !== 0 && d.last_run.line) { c.appendChild(el("p", "note", "Last run: " + d.last_run.line)); }
      stream.appendChild(c);
      var back = el("button", null, "All project questions");
      back.type = "button";
      back.addEventListener("click", function () { preadSeq++; openPread = null; renderPreadList(); loadPread(); });
      stream.appendChild(back);
    }).catch(function () { if (mode !== "project" || my !== preadSeq) { return; } clear(stream); stream.appendChild(el("p", "muted", "Cannot read this project question.")); });
  }
  // ---- C4: decisions. Reject and abandon of a job through the same prepare and confirm; no draft is accepted here. ------------------------
  var decisionRows = [];
  var openDecision = null;                              // a job opened from the Decide link: its card replaces the list
  function decideCard(r) {
    var c = el("article", "card");
    c.appendChild(el("h2", null, r.title || r.id));
    var row = el("div", "row");
    row.appendChild(el("span", "state " + stateClass(r.state), r.state));
    if (r.kind) { row.appendChild(el("span", null, r.kind)); }
    if (typeof r.spent_usd === "number") { row.appendChild(el("span", null, usd(r.spent_usd) + " of " + usd(r.cap_usd))); }
    c.appendChild(row);
    c.appendChild(el("p", "muted mono", r.id));
    var ready = r.state === "REVIEW_READY" && r.kind === "code";      // the agent is done: what waits for the person is the patch, not the draft
    c.appendChild(el("p", "note", ready ? "The agent has finished. Read the patch on the install card before deciding." : r.sha12 ? "Draft " + r.sha12 + ". Read the draft in the viewer before deciding." : "No draft yet."));
    if (r.draft_problem) { c.appendChild(el("p", "note", "The draft cannot be read: " + r.draft_problem)); }
    if (r.busy) { c.appendChild(el("p", "note", "This chat is still running something on this job.")); }
    var link = viewerLink(VIEWER + r.id);
    if (link) { c.appendChild(link); }
    var acts = el("div", "actions");
    if (ready) {                                          // navigation only: the install card is read first, its own buttons prepare and confirm
      var open = el("button", "go", "Open install card");
      open.type = "button";
      open.addEventListener("click", function () { setMode("cards"); showInstall(r.id); });
      acts.appendChild(open);
    }
    if (!r.busy && r.allowed && r.allowed.length) {
      var why = el("input", "reason");                  // the reason is in the card, above its buttons, never in a shared box
      why.type = "text";
      why.maxLength = 300;
      why.autocomplete = "off";
      why.placeholder = "Reason (required for Reject)";
      why.setAttribute("aria-label", "Reason");
      c.appendChild(why);
      var hint = el("p", "note");
      hint.setAttribute("role", "status");
      c.appendChild(hint);
      var decide = function (label, action, needReason) {
        var b = el("button", null, label);
        b.type = "button";
        b.addEventListener("click", function () {
          if (needReason && why.value.trim() === "") { hint.textContent = "Fill in the reason in the field above the button first."; return; }
          hint.textContent = "";
          prepare({ action: action, job: r.id, sha: r.sha12 || "", reason: why.value });
        });
        acts.appendChild(b);
      };
      if (r.allowed.indexOf("approve") !== -1) {         // SPEC_CHAT_JOB_APPROVE: the job and the draft sha the person was shown, nothing else
        var ap = el("button", "go", "Approve draft");
        ap.type = "button";
        ap.disabled = !r.sha12;
        ap.addEventListener("click", function () { hint.textContent = ""; prepare({ action: "job_approve", job: r.id, sha: r.sha12 }); });
        acts.appendChild(ap);
      }
      if (r.allowed.indexOf("reject") !== -1) { decide("Reject", "job_reject", true); }
      if (r.allowed.indexOf("abandon") !== -1) { decide("Abandon", "job_abandon", false); }
    }
    c.appendChild(acts);
    return c;
  }
  function reasonTyped() {                              // the poll must not wipe a reason that is being typed
    return Array.prototype.some.call(document.querySelectorAll("#stream input.reason, #stream input.accept-in"), function (i) {
      if (i.type === "checkbox") { return i.checked !== i.defaultChecked || i === document.activeElement; }          // F60: a ticked acknowledgement or a changed auto-next tick is typed too
      return i.value.trim() !== "" || i === document.activeElement;
    });
  }
  // SPEC_CHAT_UI3B: what waits for the person. The label is fixed here; a tap opens the card that already holds the button (the Queue tab), nothing is prepared from this list.
  function waitLabel(r) {
    if (r.action === "prd_approve") { return "Plan ready for your decision"; }
    if (r.action === "queue_go") { return "Queue waits for your go (money)"; }
    var n = typeof r.item === "number" ? "issue " + r.item : "the next issue";
    if (r.action === "queue_step") { return "Start " + n + " (drafter)"; }
    return "Draft of " + n + " is ready for you";
  }
  function waitingCard(r) {
    var c = el("article", "card compact waiting");
    c.appendChild(el("h2", null, waitLabel(r)));
    var row = el("div", "row");
    if (r.repo) { row.appendChild(el("span", null, r.repo)); }
    if (r.title && r.title !== r.repo) { row.appendChild(el("span", null, r.title)); }     // a queue's title is its repository's name: not twice
    c.appendChild(row);
    c.addEventListener("click", function () {
      setMode("cards");
      if (r.card === "plan") { showPlan(r.id); } else { showCard("queue", r.id); }
    });
    return c;
  }
  function waitingJobs() {                              // the code jobs behind the draft rows: they are also open jobs, and count once
    var w = {};
    waitingRows.forEach(function (r) { if (r.job) { w[r.job] = true; } });
    return w;
  }
  function openJobs() {
    var w = waitingJobs();
    return decisionRows.filter(function (d) { return !w[d.id]; });
  }
  function needCount() { return waitingRows.length + openJobs().length; }
  function renderDecisions() {
    clear(stream);
    var rows = openJobs();
    if (waitingRows.length) {
      stream.appendChild(el("h2", "sec-title", "Waiting for you"));
      waitingRows.forEach(function (r) { stream.appendChild(waitingCard(r)); });
    }
    if (waitingMeta.unknown) { stream.appendChild(el("p", "note", "The daily cap could not be computed: the queue's go and the steps of queues whose go was more than 24 hours ago are not listed.")); }
    if (waitingMeta.capped) { stream.appendChild(el("p", "note", "Not everything was checked: this list may be incomplete.")); }
    if (waitingMeta.stale) { stream.appendChild(el("p", "note", "Could not refresh this list: the rows shown may be out of date.")); }
    if (rows.length) {
      stream.appendChild(el("h2", "sec-title", "Open jobs"));
      rows.forEach(function (r) { stream.appendChild(decideCard(r)); });
    }
    if (!waitingRows.length && !rows.length) { stream.appendChild(el("p", "muted", "Nothing is waiting for you.")); }
  }
  function loadDecisions(rerender) {                    // rerender false: the poll in load() only refreshes the rows, the badge and the panel; the guarded poll and setMode draw the page
    var seq = ++decideSeq;
    var w = get("/api/waiting").catch(function () { return null; });
    get("/api/decisions").then(function (d) {
      return w.then(function (wd) { return [d, wd]; });
    }).then(function (both) {
      if (seq !== decideSeq) { return; }                // an older answer
      decisionRows = both[0].decisions || [];
      if (both[1]) {
        waitingRows = both[1].waiting || [];
        waitingMeta = { capped: !!both[1].capped, unknown: !!both[1].cap_unknown, stale: false };
      } else {
        waitingMeta = { capped: waitingMeta.capped, unknown: waitingMeta.unknown, stale: true };   // the list could not be read: the rows stay as they were and the page says they may be out of date
      }
      updateBadge();
      renderList();
      if (rerender !== false && mode === "decide" && openDecision === null) { renderDecisions(); }
    }).catch(function () { if (rerender !== false) { summary.textContent = "failed to load decisions"; } });
  }
  function showDecision(id) {                           // the Decide link of the viewer: opens a card, chooses and prepares nothing
    openDecision = id;
    get("/api/decisions/" + encodeURIComponent(id)).then(function (d) {
      if (mode !== "decide" || openDecision !== id) { return; }
      if (d.kind === "issue") { setMode("issue"); showIssue(id); return; }
      clear(stream);
      stream.appendChild(decideCard(d));
      var back = el("button", null, "All decisions");
      back.type = "button";
      back.addEventListener("click", function () { openDecision = null; renderDecisions(); loadDecisions(); });
      stream.appendChild(back);
    }).catch(function () { clear(stream); stream.appendChild(el("p", "muted", "Cannot read this job.")); });
  }
  // ---- T3: the plan card and the install card (SPEC_KARTU_SETUJU), read only. Presentation only: every field is the server's, put on the page as text, in
  // sections that are questions; who speaks is a label (atha, model, mesin, pembaca). Nothing here chooses a colour from a number or a class of the test.
  var TIER_TITLE = { same: "What must not change", whatif: "If ... then", after: "What changes" };
  var DOMAIN_LABEL = "";
  function who(kind, text) { return el("span", "who " + kind, text); }
  function say(parent, kind, label, text, cls) {        // a line with its speaker: the text is data
    var p = el("p", cls || "say");
    p.appendChild(who(kind, label));
    p.appendChild(document.createTextNode(String(text)));
    parent.appendChild(p);
    return p;
  }
  function who_(r) { return r && typeof r === "object" && r.kind && r.id ? r.kind + " " + r.id : ""; }   // a reader that is not {kind, id} is not named
  function sec(card, title) {
    var s = el("section", "sec");
    s.appendChild(el("h3", null, title));
    card.appendChild(s);
    return s;
  }
  function kv(parent, k, v, cls) {
    var r = el("div", "kv" + (cls ? " " + cls : ""));
    r.appendChild(el("span", "k", k));
    r.appendChild(el("span", "v", v));
    parent.appendChild(r);
  }
  function cardHead(card, title, d, extra) {
    var top = el("div", "kind");
    top.appendChild(el("b", null, title));
    top.appendChild(el("span", "state " + stateClass(d.state), String(d.state)));
    card.appendChild(top);
    var row = el("div", "row");
    row.appendChild(el("span", "mono", d.id));
    if (d.repo) { row.appendChild(el("span", null, d.repo)); }
    (extra || []).forEach(function (x) { row.appendChild(el("span", x.cls || null, x.text)); });
    card.appendChild(row);
  }
  function planExample(e) {
    var d = el("div", "ex2");
    var head = el("p", "small");
    head.appendChild(el("span", "tier", TIER_TITLE[e.tier] || e.tier));
    head.appendChild(document.createTextNode(" " + e.id));
    d.appendChild(head);
    if (e.says) { say(d, "model", MODEL, e.says); }
    if (!e.showable) { d.appendChild(el("p", "note", e.why || "this example cannot be shown as numbers")); }
    if (e.call) { kv(d, "function", e.call); }
    (e.assumptions || []).forEach(function (a) { kv(d, "Assume", a.name + " = " + a.shown); });
    (e.inputs || []).forEach(function (i) { kv(d, "input " + i.name, i.shown); });
    if (e.output && e.output.raises) { kv(d, "output", e.output.shown); }
    else if (e.output) { e.output.forEach(function (o) { kv(d, "output" + (o.label ? " " + o.label : ""), o.shown); }); }
    if (e.proof) { say(d, "mesin", "machine", e.proof.wording, "say proof"); }
    return d;
  }
  function planReading(card, r) {                       // the domain reader's note: a model's statement, with the server's label
    var box = el("div", "reader");
    if (!DOMAIN_LABEL) { box.appendChild(el("p", "note", "reading not shown: the label 'not proof, not a human' is missing")); card.appendChild(box); return; }
    if (r.fresh) {
      var by = who_(r.reader) ? " (" + who_(r.reader) + (who_(r.reader2) ? " and " + who_(r.reader2) : "") + ")" : "";
      say(box, "pembaca", "number reader", ((r.reader_kinds || []).join() === "argus" ? "Read by two models of Argus, " : (r.reader_kinds || []).join() === "argus,claude" ? "Read by a Claude session and a model of Argus, " : "Read by Claude, ") + r.at + ": " + (r.verdict === "ok" ? "matches the request" : "something is doubtful") + " (" + (r.sources || []).join("; ") + ")" + by, r.verdict === "ok" ? "say" : "say warn");
      modelLine(box, r.note);
      if (r.note2) { modelLine(box, (who_(r.reader2) ? who_(r.reader2) + ": " : "") + r.note2); }
      box.appendChild(el("p", "small", r.label || DOMAIN_LABEL));
    } else {
      box.appendChild(el("p", "note", r.why));
    }
    card.appendChild(box);
  }
  function countLine(it) {                              // only the counts the server sends (calls, same, whatif, after); nothing from the examples is tallied
    var c = it.counts;
    return c ? c.calls + " examples (unchanged " + c.same + ", if-then " + c.whatif + ", changed " + c.after + ")" : null;
  }
  function planItem(it, dim) {
    var c = el("div", "issue" + (dim ? " stale" : ""));
    c.appendChild(el("h4", null, "Issue " + it.n));
    if (it.title) { say(c, "model", MODEL, it.title, "say"); }
    if (it.warning) { c.appendChild(el("p", "note", it.warning)); }
    if (it.no_examples) { modelLine(c, "no examples: " + it.no_examples); }
    if (it.why) { c.appendChild(el("p", "small", it.why)); }
    if (it.examples && it.examples.withheld) { c.appendChild(el("p", "note", "examples withheld by the harness")); return c; }
    var line = countLine(it);
    if (line) { c.appendChild(el("p", "sum", line)); }
    ["same", "whatif", "after"].forEach(function (tier) {
      (it.examples || []).filter(function (e) { return e.tier === tier; }).forEach(function (e) { c.appendChild(planExample(e)); });
    });
    if (it.domain_read) { planReading(c, it.domain_read); }
    return c;
  }
  function cardButtons(extra) {
    var wrap = el("div", "nav");
    (extra || []).forEach(function (x) {
      var b = el("button", null, x.text);
      b.type = "button";
      b.addEventListener("click", x.fn);
      wrap.appendChild(b);
    });
    var back = el("button", null, "All cards");
    back.type = "button";
    back.addEventListener("click", function () { cardSeq++; openCard = null; renderCards(); loadCards(); });
    wrap.appendChild(back);
    return wrap;
  }
  function planActions(id, t4) {                        // SPEC_CHAT_T4A: the server says which button the builders would let through; the second button is a placeholder for now (Atha)
    var box = el("div", "nav");
    if (!t4) { return box; }
    if (t4.action === "prd_approve") {
      var b = el("button", "go", "Make queue (no money)");
      b.type = "button";
      b.addEventListener("click", function () { prepare({ action: "prd_approve", job: id }); });
      box.appendChild(b);
      box.appendChild(el("p", "small", "No money is spent: this creates a queue that still waits for the money go."));
    } else if (t4.action === "queue_go") {                // SPEC_CHAT_T4A: the money. The page sends the job id, the acknowledgement the server names and the typed reason, nothing else
      var needs = t4.needs || [], ackItems = t4.ack_items || [], tick = null, why = null;
      var p = el("button", "go", "Run queue (money is spent)");
      p.type = "button";
      if (needs.indexOf("ack") >= 0) {
        var lab = el("label", "small");
        tick = el("input");
        tick.type = "checkbox";
        lab.appendChild(tick);
        lab.appendChild(document.createTextNode(" I accept: issue " + ackItems.join(", ") + " has no example of new behaviour, so the machine cannot check its numbers."));
        box.appendChild(lab);
      }
      if (needs.indexOf("reason") >= 0) {
        why = el("input", "reason");
        why.type = "text";
        why.maxLength = 500;
        why.autocomplete = "off";
        why.placeholder = "Your reason for what the flags above ask (10 to 500 characters)";
        why.setAttribute("aria-label", "Reason");
        box.appendChild(why);
      }
      var ready = function () { p.disabled = (tick !== null && !tick.checked) || (why !== null && why.value.trim().length < 10); };
      if (tick) { tick.addEventListener("change", ready); }
      if (why) { why.addEventListener("input", ready); }
      ready();
      p.addEventListener("click", function () {
        if (p.disabled) { return; }
        var body = { action: "queue_go", job: id };
        if (tick) { body.ack = ackItems.join(","); }
        if (why) { body.reason = why.value.trim(); }
        prepare(body);
      });
      box.appendChild(p);
      box.appendChild(el("p", "small", "Releases money for the whole queue, up to the limit shown on the next card. Nothing runs yet; the first issue is started from the queue card."));
    } else if (t4.why) {
      box.appendChild(el("p", "note", t4.why));
    }
    return box;
  }
  // SPEC_CHAT_APPLY_REPLY PR3. The page sends the job id and what the person typed or ticked, nothing else; no field is ever filled from the card, the writer, a reader or the foreman.
  function replyBox(id, d) {
    var box = el("div", "nav");
    if (d.state !== "AWAITING_HUMAN" && d.state !== "WRITE_FAILED") { return box; }
    var ta = el("textarea", "reply");
    ta.rows = 3;
    ta.placeholder = "Reply to the plan writer (a model)";
    ta.setAttribute("aria-label", "Reply to the plan writer");
    var b = el("button", null, "Prepare reply");
    b.type = "button";
    b.disabled = true;
    ta.addEventListener("input", function () { b.disabled = ta.value.trim().length === 0; });
    b.addEventListener("click", function () { if (!b.disabled) { prepare({ action: "prd_reply", job: id, message: ta.value }); } });
    box.appendChild(ta);
    box.appendChild(b);
    box.appendChild(el("p", "small", "The writer writes the plan again (one turn, a small cost). An approval of the old plan stops counting."));
    return box;
  }
  function installActions(id, d, alive) {                // alive(): whether the page still shows this drawing (the card view's guard or the topic's token)
    var box = el("div", "nav");
    var a = d.apply || {};
    if (a.started) { say(box, "mesin", "machine flag", "An install of this patch was started (" + a.started + ") and the job was never marked applied. Look at the repository before pressing again: the command checks it and records the commit if it is already there.", "say warn"); }
    if (a.action === "patch_read_run") {
      var r = el("button", "go", "Run the two patch readers (money is spent)");
      r.type = "button";
      r.addEventListener("click", function () { prepare({ action: "patch_read_run", job: id }); });
      box.appendChild(r);
      box.appendChild(el("p", "small", "Two different models read the patch. What they say is not proof. The next card shows the limit."));
    } else if (a.action === "code_apply") {
      var det = el("details", "more");
      det.open = true;
      det.appendChild(el("summary", null, "The whole patch (text; read it before you install)"));
      var slot_ = el("div", "diffslot");
      slot_.appendChild(el("p", "note", "Loading the patch…"));
      det.appendChild(slot_);
      box.appendChild(det);
      var lab = el("label", "small");
      var tick = el("input");
      tick.type = "checkbox";
      tick.disabled = true;
      lab.appendChild(tick);
      lab.appendChild(document.createTextNode(" I have read the patch " + d.patch_sha12 + ". This is my statement, not a proof."));
      box.appendChild(lab);
      var why = null, allowTick = null, allowIds = Array.isArray(a.needs_allow) ? a.needs_allow : [];
      if (allowIds.length) {                                  // SPEC_CHAT_ALLOW_FAILED_EXAMPLES: the examples of the issue that failed on the patched code, the person's tick, and (below) their own reason
        var fx = el("div", "block");
        fx.appendChild(el("h3", null, "Examples that failed on the patched code"));
        (Array.isArray(d.examples_failed) ? d.examples_failed : []).forEach(function (x) {
          say(fx, "model", "example " + String(x.id) + " (" + String(x.tier) + "; written by the writer, a model)", String(x.says) + " The code returned: " + String(x.actual), "say");
        });
        fx.appendChild(el("p", "note", "Either the patch or the example is wrong, and you decide which. Nothing else is skipped: every other condition still stands."));
        box.appendChild(fx);
        var alab = el("label", "small");
        allowTick = el("input");
        allowTick.type = "checkbox";
        alab.appendChild(allowTick);
        alab.appendChild(document.createTextNode(" I accept that " + allowIds.join(", ") + " failed. This is my statement; the server cannot see this tick."));
        box.appendChild(alab);
      }
      if (a.needs_reason) {
        why = el("input", "reason");
        why.type = "text";
        why.maxLength = 500;
        why.autocomplete = "off";
        why.placeholder = allowIds.length ? "Why do you accept the failed example(s)? (10 to 500 characters)" : "A reader said concerns. Why do you accept it? (10 to 500 characters)";
        why.setAttribute("aria-label", "Reason");
        box.appendChild(why);
      }
      var p = el("button", "go", "Prepare install into the repository");
      p.type = "button";
      var shown = false;
      var ready = function () { p.disabled = !shown || !tick.checked || (allowTick !== null && !allowTick.checked) || (why !== null && why.value.trim().length < 10); };
      tick.addEventListener("change", ready);
      if (allowTick) { allowTick.addEventListener("change", ready); }
      if (why) { why.addEventListener("input", ready); }
      ready();
      p.addEventListener("click", function () {
        if (p.disabled) { return; }
        var body = { action: "code_apply", job: id, sha: d.patch_sha12 };
        if (why) { body.reason = why.value.trim(); }
        if (allowTick) { body.allow = allowIds.join(","); }
        prepare(body);
      });
      box.appendChild(p);
      box.appendChild(el("p", "small", "One commit in the repository on this machine. Not pushed, not deployed. If the repository is on its main branch, the commit goes to a new branch argus/<job> and the checkout stays on that branch afterwards. The next card shows the branch and the files."));
      get("/api/diff/" + encodeURIComponent(id)).then(function (x) {
        if (!alive()) { return; }
        clear(slot_);
        if (typeof x.text === "string" && x.sha12 === d.patch_sha12) {
          slot_.appendChild(diffBlock(x.text));
          shown = true;
          tick.disabled = false;
          ready();
        } else {
          slot_.appendChild(el("p", "note", x.text === null || x.text === undefined ? (x.why || "The patch cannot be shown whole here.") : "The patch changed since the card was read: open the card again."));
        }
      }).catch(function () {
        if (!alive()) { return; }
        clear(slot_);
        slot_.appendChild(el("p", "note", "The patch cannot be read now."));
      });
    } else if (a.why) {
      box.appendChild(el("p", "note", a.why));
    }
    return box;
  }
  function showPlan(id) {
    var seq = ++cardSeq;
    openCard = id;
    openKind = "plan";
    get("/api/approve/prd/" + encodeURIComponent(id)).then(function (d) {
      if (seq !== cardSeq || mode !== "cards") { return; }
      clear(stream);
      DOMAIN_LABEL = d.domain_read_label || "";
      var dim = !!(d.stale || d.superseded);
      var card = el("article", "card plan" + (dim ? " stale" : ""));
      cardHead(card, "Plan card", d, (d.turn ? [{ text: "turn " + d.turn }] : []));
      if (d.stale) { card.appendChild(el("p", "note", "Result is on an old commit: the repo has moved on since this folder was written.")); }
      if (d.superseded) { card.appendChild(el("p", "note", "This folder has been replaced by a later turn.")); }
      if (d.why) { card.appendChild(el("p", "note", d.why)); }
      var s1 = sec(card, "1. What was asked?");
      if (d.request) {
        say(s1, d.request_by === "chat" ? "atha" : "tak", d.request_by === "chat" ? "request, started from the chat (recorded via the UI):" : "request (author not recorded):", d.request, "say");
        if (d.request_truncated) { s1.appendChild(el("p", "note", "request cut")); }
      } else { s1.appendChild(el("p", "note", "request not recorded")); }
      var s2 = sec(card, "2. What will be done?");
      if (d.summary) { say(s2, "model", MODEL, d.summary, "say"); }
      else {
        if (d.summary_why) { s2.appendChild(el("p", "note", d.summary_why)); }
        if (d.writer_reply) { say(s2, "model", "last message of the plan writer (a model; no plan is bound to it)", d.writer_reply, "say"); }       // a turn with no folder: the writer asked the human something
      }
      s2.appendChild(el("p", "small", d.issue_count + " issue"));
      var s3 = sec(card, "3. The result, in numbers");
      if (d.defects) { s3.appendChild(el("p", "note", d.defects + " examples cannot be shown as numbers (defective card)")); }
      (d.items || []).forEach(function (it) { s3.appendChild(planItem(it, dim)); });
      var s4 = sec(card, "4. What is the cost limit?");
      if (d.cost) {
        var ref = d.cost.reference && d.cost.reference.median !== null && d.cost.reference.median !== undefined ? "; reference: median " + usd(d.cost.reference.median) + " of " + d.cost.reference.n + " " + d.cost.reference.of : "; reference: not enough data";
        if (!d.cost.ratio_text) { s4.appendChild(el("p", "say", "Limit ratio: not enough data from earlier jobs.")); }
        if (d.cost.ratio_text) { say(s4, "mesin", "machine", "Requested limit " + d.cost.ratio_text + " (1 = usual; the limit is a fence, not an estimate of cost).", "say big"); }
        s4.appendChild(el("p", "small", "job cost " + usd(d.cost.spent) + "; queue limit for " + d.issue_count + " issues " + usd(d.cost.proposed) + (d.cost.proposed_each !== null && d.cost.proposed_each !== undefined ? " (" + usd(d.cost.proposed_each) + " per issue)" : "") + ref + " (reference: one job)"));
      }
      var s5 = sec(card, "5. What has nobody checked?");
      s5.appendChild(el("p", "say", d.fixed_line));
      stream.appendChild(card);
      stream.appendChild(planActions(id, d.t4));
      stream.appendChild(replyBox(id, d));
      stream.appendChild(cardButtons([{ text: "Technical card", fn: function () { showCard("prd", id); } }]));
    }).catch(function () {
      if (seq !== cardSeq || mode !== "cards") { return; }
      clear(stream);
      stream.appendChild(el("p", "muted", "The plan card cannot be read."));
      stream.appendChild(cardButtons());
    });
  }
  function readerKind(x) { return x.verdict === "ok" ? "ok" : (x.verdict === "concerns" && x.severity === "nit") ? "nit" : "doubt"; }   // from the reader's verdict field only, never its note
  function readersLine(rs) {                             // F77: one sentence on the readers together, in Indonesian, built from their verdicts only
    var ks = rs.map(readerKind);
    var all = function (v) { return ks.every(function (k) { return k === v; }); };
    if (rs.length < 2) { return "Baru satu pembaca yang membaca patch ini."; }
    if (all("ok")) { return "Kedua pembaca tidak menemukan masalah."; }
    if (all("doubt")) { return "Kedua pembaca ragu: baca kata mereka sebelum memasang."; }
    return "Kedua pembaca tidak sepenuhnya sepakat: baca kata pembaca yang ragu, lalu putuskan.";
  }
  function installReader(box, title, r, label, extra) {          // F64: plain sentences first (built from the readers' verdicts, never from a model's words); what a doubtful reader said, as its own words; everything technical in a fold. F77: the plain sentences are Indonesian
    box.appendChild(el("h4", null, title));
    if (!r) { box.appendChild(el("p", "note", "Belum ada catatan pembaca.")); return; }
    var rs = r.second ? [r, r.second] : [r];
    rs.forEach(function (x, i) {
      var k = readerKind(x);
      say(box, "pembaca", "pembaca patch " + (i + 1), k === "ok" ? "Pembaca " + (i + 1) + " tidak menemukan masalah." : k === "nit" ? "Pembaca " + (i + 1) + " punya catatan kecil." : "Pembaca " + (i + 1) + " ragu dengan patch ini.", k === "doubt" ? "say warn" : "say");
      if (k !== "ok") { modelLine(box, x.note); }                              // what a reader flagged is what you decide on: its own words, labelled
    });
    var ks = rs.map(readerKind);
    box.appendChild(el("p", ks.every(function (k) { return k === "ok"; }) && rs.length === 2 ? "say" : "say warn", readersLine(rs)));
    box.appendChild(el("p", "small", "Ini pernyataan model: bukan bukti, dan tidak dibaca manusia."));
    var more = el("details", "more");
    more.appendChild(el("summary", null, "Rincian teknis pembacaan"));
    rs.forEach(function (x, n) {
      var by = who_(x.reader) ? " (" + who_(x.reader) + ")" : "";
      var nit = x.verdict === "concerns" && x.severity === "nit";
      var who = (x.reader && x.reader.kind === "argus") ? "Model" : "Claude";
      say(more, "pembaca", "patch reader " + (n + 1), who + ", " + x.at + ": " + (x.verdict === "ok" ? "ok" : nit ? "minor note (nit)" : "something is doubtful") + by, x.verdict === "ok" || nit ? "say" : "say warn");
      modelLine(more, x.note);
    });
    more.appendChild(el("p", "small", label));
    if (extra) { extra(more); }
    box.appendChild(more);
  }
  // SPEC_CHAT_UI3D: the detail of a job's last draft. Read only: GET only, text nodes only. The diff lines carry their own + and - so colour is never the only mark;
  // the writer's words are labelled model text; what the machine checked (the old text's hash) is labelled machine.
  function diffBlock(text) {
    var box = el("div", "diff");
    String(text).split("\n").forEach(function (ln, i) {
      var head = i < 2 && (ln.indexOf("--- ") === 0 || ln.indexOf("+++ ") === 0);       // only the two header lines: a changed line that starts with ++ is still a changed line
      var k = head ? "hdr" : (ln.charAt(0) === "+" ? "add" : (ln.charAt(0) === "-" ? "del" : (ln.charAt(0) === "@" ? "hunk" : "ctx")));
      box.appendChild(el("div", "dl " + k, ln === "" ? " " : ln));
    });
    return box;
  }
  function showDraft(job) {
    var seq = ++cardSeq;
    openCard = job;
    openKind = "draft";
    get("/api/draft/" + encodeURIComponent(job)).then(function (d) {
      if (seq !== cardSeq || mode !== "cards") { return; }
      clear(stream);
      var c = el("article", "card");
      c.appendChild(el("h2", null, "Draft details"));
      fact(c, "Job", d.job);
      fact(c, "Draft sha", d.draft_sha12);
      fact(c, "State", d.state);
      var s2 = sec(c, "Existing tests this draft changes");
      if (d.tests_ok === false) { s2.appendChild(el("p", "note", "The list of changed tests cannot be read.")); }
      else if (!d.tests_n) { s2.appendChild(el("p", "muted", "None: the draft only adds new tests.")); }
      (d.tests || []).forEach(function (t) {
        var box = el("div", "ex2");
        box.appendChild(el("p", "mono", t.path || "(path not shown)"));
        if (t.diff !== null && t.diff !== undefined) {
          if (t.before === "matches") { say(box, "mesin", "old text matches the recorded hash", "", "small"); }
          else if (t.before === "differs") { say(box, "mesin", "warning", "the old text does NOT match the recorded hash: this diff may not be against the version the drafter saw", "say warn"); }
          else { say(box, "mesin", "no recorded hash to check the old text against", "", "small"); }
          if (t.diff === "") { box.appendChild(el("p", "muted", "No difference between the old text and the new text.")); }
          else { box.appendChild(diffBlock(t.diff)); }
          if (t.diff_cut) { box.appendChild(el("p", "note", "The diff is cut here: it is longer than the page shows.")); }
        }
        if (t.note) { box.appendChild(el("p", "note", t.note)); }
        (t.removed || []).forEach(function (n) { say(box, "model", "removed (written by a model)", n.node + ": " + n.reason, "say"); });
        (t.modified || []).forEach(function (n) { say(box, "model", "modified (written by a model)", n.node + ": " + n.reason, "say"); });
        s2.appendChild(box);
      });
      if (d.tests_n > (d.tests || []).length) { s2.appendChild(el("p", "note", "Only the first " + d.tests.length + " of " + d.tests_n + " files are shown.")); }
      if (d.summary_note) { s2.appendChild(el("p", "note", "The writer's plan is not available for this draft.")); }
      var s1 = el("details", "more");                      // the list can be long: folded, after the diff the person came for
      s1.appendChild(el("summary", null, "May write " + (d.writable || []).length + " files, must pass " + (d.must_pass || []).length + " tests"));
      (d.writable || []).forEach(function (w) { say(s1, "mesin", "may write", w, "say"); });
      (d.must_pass || []).forEach(function (w) { say(s1, "mesin", "must pass", w, "say"); });
      c.appendChild(s1);
      var s3 = sec(c, "The writer's text (written by a model, not proof)");
      var pl = d.plan || {};
      [["step", pl.steps], ["file", pl.files], ["risk", pl.risks], ["warning", d.warnings], ["not proven by the machine", d.unverifiable]].forEach(function (kv) {
        (kv[1] || []).forEach(function (x) { say(s3, "model", kv[0] + " (written by a model)", x, "say"); });
      });
      stream.appendChild(c);
      stream.appendChild(cardButtons());
    }).catch(function () {
      if (seq !== cardSeq || mode !== "cards") { return; }
      clear(stream);
      stream.appendChild(el("p", "muted", "The draft details cannot be read."));
      stream.appendChild(cardButtons());
    });
  }
  function showInstall(id) {
    var seq = ++cardSeq;
    openCard = id;
    openKind = "install";
    get("/api/approve/code/" + encodeURIComponent(id)).then(function (d) {
      if (seq !== cardSeq || mode !== "cards") { return; }
      clear(stream);
      DOMAIN_LABEL = d.domain_read_label || "";
      stream.appendChild(drawInstall(d));
      stream.appendChild(installActions(id, d, function () { return seq === cardSeq && mode === "cards"; }));
      stream.appendChild(cardButtons());
    }).catch(function () {
      if (seq !== cardSeq || mode !== "cards") { return; }
      clear(stream);
      stream.appendChild(el("p", "muted", "The install card cannot be read."));
      stream.appendChild(cardButtons());
    });
  }
  function installPlain(d) {                             // F77: a plain Indonesian summary on top of the install card, built ONLY from machine fields the server already sends (open, checks' ok/key/label, files' marks, the readers' verdicts, cost); never from a model's words or a check's `why`; no request
    var box = el("section", "sec plain");
    box.appendChild(el("h3", null, "Ringkasan"));
    var checks = Array.isArray(d.checks) ? d.checks : [];
    var no = checks.filter(function (c) { return c && c.ok === false; });
    var allow = d.apply && Array.isArray(d.apply.needs_allow) && d.apply.needs_allow.length;
    var na = checks.filter(function (c) { return c && c.ok !== true && c.ok !== false; }).length;
    if (d.open && !no.length) { say(box, "mesin", "syarat", "Tidak ada syarat yang menutup pasang: " + (checks.length - na) + " terpenuhi" + (na ? ", " + na + " tidak berlaku" : "") + ". Ini bukan jaminan aman.", "say"); }
    else if (allow) { say(box, "mesin", "syarat", "Pasang tertutup hanya karena contoh yang gagal (b). Kamu bisa menerimanya sendiri di bawah, dengan alasanmu.", "say warn"); }
    else if (no.length) { say(box, "mesin", "syarat", "Belum bisa dipasang: " + no.length + " syarat tidak terpenuhi.", "say warn"); }
    else { say(box, "mesin", "syarat", "Belum bisa dipasang: ada syarat yang tidak terpenuhi.", "say warn"); }
    no.forEach(function (c) { box.appendChild(el("p", "cond bad", "(" + c.key + ") " + c.label)); });
    var files = Array.isArray(d.files) ? d.files : [];
    var flagged = files.filter(function (f) { return f && Array.isArray(f.marks) && f.marks.length; }).length;
    if (!files.length) { say(box, "mesin", "file", "Daftar file tidak bisa dibaca.", "say warn"); }
    else { say(box, "mesin", "file", "Mengubah " + files.length + " file" + (d.files_cut ? " (dan " + d.files_cut + " file lagi yang tidak ditampilkan)" : "") + "; " + (flagged ? flagged + " ditandai mesin, lihat bagian 3." : "tidak ada yang ditandai mesin."), flagged ? "say warn" : "say"); }
    var r = d.patch_read;
    if (!r) { say(box, "pembaca", "pembaca", "Belum ada pembaca yang membaca patch ini.", "say warn"); }
    else {
      var rs = r.second ? [r, r.second] : [r];
      var good = rs.length === 2 && rs.every(function (x) { return readerKind(x) === "ok"; });
      say(box, "pembaca", "pembaca", readersLine(rs) + (good ? "" : " Kata mereka ada di bagian 5."), good ? "say" : "say warn");
    }
    var cost = d.cost;
    if (cost && typeof cost.spent === "number") {
      var over = typeof cost.cap === "number" && cost.spent > cost.cap;
      say(box, "mesin", "biaya", "Job ini sudah memakai " + usd(cost.spent) + (typeof cost.cap === "number" ? " dari batas " + usd(cost.cap) + (over ? ": melewati batas." : ".") : "; batasnya tidak tercatat."), over ? "say warn" : "say");
    }
    box.appendChild(el("p", "small", "Ringkasan ini dirangkai dari data mesin, bukan dari kata-kata model. Rinciannya ada di bagian 1 sampai 7."));
    return box;
  }
  function drawInstall(d) {                              // F47 phase E: the seven sections of the install card, as one element; shared by the card view and the topic's steps
    var card = el("article", "card install");
    cardHead(card, "Install card", d, d.patch_sha12 ? [{ text: "patch " + d.patch_sha12, cls: "mono" }] : []);
    card.appendChild(installPlain(d));
    card.appendChild(el("p", d.open ? "say" : "note", d.open ? "No condition is closed (conditions that are not applicable or are not recorded are named in the list). This is not a guarantee of safety." : (d.apply && Array.isArray(d.apply.needs_allow) && d.apply.needs_allow.length ? "Install is closed only by the examples that failed (b): you can accept those yourself below, with your reason." : "Install is closed: a condition is not met.")));
    var s1 = sec(card, "1. What is the purpose?");
    say(s1, /model/.test(String(d.purpose.by)) ? "model" : "tak", d.purpose.by, d.purpose.title, "say");
    if (d.purpose.text) { modelLine(s1, d.purpose.text); }
    var s2 = sec(card, "2. Result of the change, in numbers");
    if (d.item) { s2.appendChild(planItem(d.item, false)); }
    var s3 = sec(card, "3. Which files does it touch?");
    var files = d.files || [];
    var flagged = files.filter(function (f) { return f.marks.length; }).length;
    s3.appendChild(el("p", "sum", files.length + " files, " + flagged + " flagged by the machine"));
    files.forEach(function (f) {
      var p = el("p", f.marks.length ? "file flagged" : "file");
      p.appendChild(el("span", "mono", f.path));
      if (f.marks.length) { p.appendChild(who("mesin", "machine")); p.appendChild(document.createTextNode(" " + f.marks.join("; "))); }
      s3.appendChild(p);
    });
    if (!files.length) { s3.appendChild(el("p", "note", "the file list cannot be read")); }
    if (d.files_cut) { s3.appendChild(el("p", "note", d.files_cut + " more files not shown")); }
    if (d.scope_note) { s3.appendChild(el("p", "note", d.scope_note)); }
    var s4 = sec(card, "4. Install conditions");
    var checks = d.checks || [];
    var n = { ya: 0, tidak: 0, na: 0 };
    checks.forEach(function (c) { if (c.ok === true) { n.ya++; } else if (c.ok === false) { n.tidak++; } else { n.na++; } });
    s4.appendChild(el("p", "sum", checks.length + " conditions: " + n.ya + " yes, " + n.tidak + " NO, " + n.na + " not applicable"));
    checks.forEach(function (c) {
      s4.appendChild(el("p", c.ok === false ? "cond bad" : "cond", "(" + c.key + ") " + (c.ok === true ? "yes" : c.ok === false ? "NO" : "not applicable") + ": " + c.label + (c.why ? " - " + c.why : "")));
    });
    var s5 = sec(card, "5. Who reads the patch?");
    installReader(s5, "Patch reader", d.patch_read, d.patch_read_label, function (more) {
      more.appendChild(el("p", "small", d.patch_reader_tested ? "patch reader has been tested" : "patch reader has not been tested"));
      more.appendChild(el("p", "small", d.domain_reader_tested ? "number reader has been tested" : "number reader has not been tested"));
      if (d.approval) { more.appendChild(el("p", "small", "draft decision: " + d.approval.at + " by " + d.approval.by + " (" + d.approval.note + ")")); }
    });
    var s6 = sec(card, "6. What does it cost?");
    if (d.cost) {
      s6.appendChild(el("p", "say", "job cost " + usd(d.cost.spent) + "; job limit " + usd(d.cost.cap) + (d.cost.reference && d.cost.reference.cap_median !== null && d.cost.reference.cap_median !== undefined ? "; usual job limit (median) " + usd(d.cost.reference.cap_median) : "")));
    }
    var s7 = sec(card, "7. What has nobody checked?");
    s7.appendChild(el("p", "say", d.fixed_line));
    return card;
  }
  // ---- T2: read-only cards (docs/reviews/SPEC_CHAT_CARDS.md). Every string is put on the page as text; model text carries its tag, and the
  // status line is built from the machine's fields only (id, tier, status, where). No button, no storage, no request but GET. ----------------
  var cardRows = [];
  var cardSeq = 0;
  var openKind = null;                                  // "queue" when the card on screen is a queue's, else the plan or a PRD card
  var openCard = null;                                  // the id of the card on screen, null on the list
  var MODEL = "written by a model";
  var PASS_NOTE = "pass: the example code reported a match in the sandbox; that code is written by a model and can fake it. Not proof that the rule in the prose is right.";
  function statusClass(s) { return s === "pass" ? "ok" : (s === "fail" || s === "error" || s === "invalid" ? "bad" : "warn"); }
  function modelLine(parent, text, cls) {
    var p = el("p", cls || "small");
    p.appendChild(el("span", "tag", MODEL + ": "));
    p.appendChild(document.createTextNode(String(text)));
    parent.appendChild(p);
  }
  function resultLines(parent, title, part) {
    if (!part) { return; }
    var h = el("p", "small", title + ": " + part.kind + (part.why ? " (" + part.why + ")" : ""));
    parent.appendChild(h);
    (part.results || []).forEach(function (r) { parent.appendChild(statusLine(r, null)); });
  }
  function statusLine(r, call) {
    var d = el("div", "ex");
    var s = el("p", "small");
    s.appendChild(el("span", "st " + statusClass(r.status), r.id + " · " + r.tier + " · " + r.status + (r.where ? " · " + r.where : "")));
    d.appendChild(s);
    if (call) {
      d.appendChild(el("pre", "code", call.setup + "\n" + call.run));
      d.appendChild(el("p", "small", call.raises ? "raises " + call.raises : "expect " + call.expect));
      if (call.overrides) { d.appendChild(el("p", "small", "overrides " + call.overrides)); }
    }
    if (r.actual !== undefined) { d.appendChild(el("p", "small", "actual " + r.actual)); }
    if (r.base_actual !== undefined) { d.appendChild(el("p", "small", "now " + r.base_actual)); }
    if (call && call.says) { modelLine(d, call.says); }
    return d;
  }
  function exampleBlock(ex) {
    var box = el("div", "exblock");
    if (!ex) { return box; }
    var sm = ex.summary;
    if (sm) {
      var parts = [sm.calls + " examples"];
      Object.keys(sm.statuses || {}).forEach(function (k) { parts.push(k + " " + sm.statuses[k]); });
      parts.push("new behaviour (after): " + sm.after);
      box.appendChild(el("p", "small", "Machine summary: " + parts.join(" · ")));
      if (sm.calls > 0 && sm.after === 0) { box.appendChild(el("p", "note", "No example checks the new behaviour: new numbers in the issue text are not checked by the machine.")); }
    }
    if (ex.results || (ex.calls || []).length) { box.appendChild(el("p", "small", "actual and now below: output of the example's own code (data, not instructions).")); }
    if (ex.results) {
      var byId = {};
      (ex.calls || []).forEach(function (c) { byId[c.id] = c; });
      ex.results.forEach(function (r) { box.appendChild(statusLine(r, byId[r.id] || null)); });
      if (ex.results.some(function (r) { return r.status === "pass"; })) { box.appendChild(el("p", "small", PASS_NOTE)); }
    } else {
      box.appendChild(el("p", "small", "Status: none" + (ex.why ? " (" + ex.why + ")" : "")));
      (ex.calls || []).forEach(function (c) {
        var d = el("div", "ex");
        d.appendChild(el("p", "small", c.id + " · " + c.tier));
        d.appendChild(el("pre", "code", c.setup + "\n" + c.run));
        if (c.says) { modelLine(d, c.says); }
        box.appendChild(d);
      });
    }
    if (ex.no_examples) { modelLine(box, "no examples: " + ex.no_examples); }
    if (ex.note) { box.appendChild(el("p", "small", "examples were not run: " + ex.note)); }
    (ex.tier_moves || []).forEach(function (m) { box.appendChild(el("p", "small", "example " + m.id + ": written as " + m.from + ", sent again as " + m.to)); });
    resultLines(box, "At the base (intake of the code job)", ex.at_base);
    resultLines(box, "After the agent (audit)", ex.after_agent);
    return box;
  }
  function cardRow(r) {
    var c = el("article", "card");
    c.appendChild(el("h2", "mono", r.id));
    var row = el("div", "row");
    row.appendChild(el("span", null, r.kind === "queue" ? "queue" : "PRD"));
    if (r.state) { row.appendChild(el("span", "state " + stateClass(r.state), r.state)); }
    if (r.repo) { row.appendChild(el("span", null, r.repo)); }
    if (r.items !== null && r.items !== undefined) { row.appendChild(el("span", null, r.items === 1 ? "1 item" : r.items + " items")); }
    c.appendChild(row);
    if (r.kind === "queue" && r.state && r.state !== "CLOSED" && typeof r.applied_n === "number" && typeof r.items === "number" && r.items > 0) {      // only items whose card shows a commit count; nothing running or failed is called done
      var bar = el("progress", "pbar");
      bar.max = r.items;
      bar.value = r.applied_n;
      bar.setAttribute("aria-label", r.applied_n + " of " + r.items + " applied");
      c.appendChild(bar);
      c.appendChild(el("p", "small", r.applied_n + " of " + r.items + " applied"));
    }
    if (r.title) { c.appendChild(el("p", "small", r.title)); }                  // the human's own first message (queues: the repo's name)
    if (r.why) { c.appendChild(el("p", "note", r.why)); }
    if (!r.why) { c.addEventListener("click", function () { showCard(r.kind, r.id); }); }
    return c;
  }
  function renderCards() {
    clear(stream);
    if (!cardRows.length) { stream.appendChild(el("p", "muted", "No PRD or queue yet.")); }
    cardRows.forEach(function (r) { stream.appendChild(cardRow(r)); });
  }
  function loadCards() {
    var seq = ++cardSeq;
    get("/api/cards").then(function (d) {
      if (seq !== cardSeq) { return; }
      cardRows = d.rows || [];
      if (mode === "cards") { renderCards(); }
    }).catch(function () { summary.textContent = "failed to load cards"; });
  }
  function itemCard(it, dim) {
    var c = el("article", "card" + (dim ? " stale" : ""));
    c.appendChild(el("h2", null, "Issue " + it.n));
    if (it.title && !it.text) { modelLine(c, it.title, "msg"); }          // the text starts with the title: it is not shown twice
    if (it.text) { var body = el("p", "msg", it.text); c.appendChild(el("span", "tag", MODEL + ":")); c.appendChild(body); }
    (it.touches || []).forEach(function (t) { modelLine(c, "touches " + t); });
    (it.creates || []).forEach(function (t) { modelLine(c, "creates " + t); });
    (it.clashes || []).forEach(function (k) { modelLine(c, "clashes with " + k.file + ":" + k.line + " " + k.why); });
    if (it.examples) { c.appendChild(el("h2", null, "Examples")); c.appendChild(exampleBlock(it.examples)); }
    return c;
  }
  function stepActions(id, t4b) {                      // SPEC_CHAT_T4B: the server says which button the builders would let through (queues approved from the chat only)
    var box = el("div", "nav");
    if (!t4b) { return box; }
    if (t4b.action === "queue_step" || t4b.action === "draft_approve") {
      var b = el("button", "go", t4b.action === "queue_step" ? "Start issue " + t4b.item : "Accept draft of issue " + t4b.item);
      b.type = "button";
      b.addEventListener("click", function () { prepare({ action: t4b.action, queue: id }); });
      box.appendChild(b);
      box.appendChild(el("p", "small", t4b.action === "queue_step" ? "The drafter writes tests and the contract. Nothing is applied yet; you still confirm the draft yourself." : "The next card shows the draft; its tests and contract are model text. The install card offers the readers and the install."));
    } else if (t4b.action === "draft_redraft") {      // SPEC_CHAT_REDRAFT: the note is typed here, empty at the start, never filled in for the person
      var ta = el("textarea", "reply");
      ta.rows = 4;
      ta.placeholder = "What did the draft get wrong? Your own words.";
      ta.setAttribute("aria-label", "Your note for the drafter");
      var rb = el("button", "go", "Redraft issue " + t4b.item + " with this note");
      rb.type = "button";
      rb.disabled = true;
      ta.addEventListener("input", function () { rb.disabled = ta.value.trim().length === 0; });
      rb.addEventListener("click", function () { if (!rb.disabled) { prepare({ action: "draft_redraft", queue: id, note: ta.value }); } });
      box.appendChild(el("p", "note", "The agent failed and the draft may be the problem. Write what it got wrong: a drafter writes the draft again, told your note. You still approve the new draft yourself."));
      box.appendChild(ta);
      box.appendChild(rb);
    } else if (t4b.why) {
      box.appendChild(el("p", "note", t4b.why));
    }
    return box;
  }
  function showCard(kind, id) {
    var seq = ++cardSeq;
    openCard = id;
    openKind = kind;
    get("/api/cards/" + kind + "/" + encodeURIComponent(id)).then(function (d) {
      if (seq !== cardSeq || mode !== "cards") { return; }
      clear(stream);
      var head = el("article", "card" + (d.stale || d.superseded ? " stale" : ""));
      head.appendChild(el("h2", "mono", d.id));
      var row = el("div", "row");
      row.appendChild(el("span", "state " + stateClass(d.state), String(d.state)));
      if (d.repo) { row.appendChild(el("span", null, d.repo)); }
      if (d.turn) { row.appendChild(el("span", null, "turn " + d.turn)); }
      if (d.folder_sha12) { row.appendChild(el("span", "mono", d.folder_sha12)); }
      head.appendChild(row);
      if (d.stale) { head.appendChild(el("p", "note", "Result is on an old commit: the repo has moved on since this folder was written.")); }
      if (d.superseded) { head.appendChild(el("p", "note", "This folder has been replaced by a later turn.")); }
      if (d.why) { head.appendChild(el("p", "note", d.why)); }
      if (d.next) { head.appendChild(el("p", "msg", d.next)); }
      if (d.closed) { head.appendChild(el("p", "small", "closing note: " + d.closed)); }
      if (d.prd_md) { head.appendChild(el("span", "tag", MODEL + ": PRD")); head.appendChild(el("p", "msg", d.prd_md)); }
      if (d.writer_reply) { head.appendChild(el("span", "tag", MODEL + ": last message of the writer")); head.appendChild(el("p", "msg", d.writer_reply)); }
      (d.questions || []).forEach(function (q) { modelLine(head, "? " + q); });
      (d.warnings || []).forEach(function (w) { head.appendChild(el("p", "note", w)); });
      if (d.money) { head.appendChild(el("p", "small", "job cost " + usd(d.money.spent) + " of " + usd(d.money.job_cap) + (d.money.queue_usd !== null && d.money.queue_usd !== undefined ? "; queue proposed " + usd(d.money.queue_usd) : ""))); }
      (d.queues || []).forEach(function (q) { head.appendChild(el("p", "small", "queue " + q)); });
      if (kind === "prd") {
        var plan = el("button", null, "Plan card (numbers)");
        plan.type = "button";
        plan.addEventListener("click", function () { showPlan(id); });
        head.appendChild(plan);
        var roomBtn = el("button", null, "Buka Ruang PRD");
        roomBtn.type = "button";
        roomBtn.addEventListener("click", function () { showRoom(id); });
        head.appendChild(roomBtn);
      }
      stream.appendChild(head);
      if (kind === "prd") { stream.appendChild(replyBox(id, d)); }                       // the reply box is on this card too, not only inside the plan card
      (d.items || []).forEach(function (it) {
        if (kind === "queue") {
          var q = el("article", "card");
          q.appendChild(el("h2", null, "Item " + it.n));
          if (it.title) { modelLine(q, it.title, "msg"); }
          var r2 = el("div", "row");
          r2.appendChild(el("span", null, it.job ? it.job : "no job yet"));
          if (it.job_state) { r2.appendChild(el("span", "state " + stateClass(it.job_state), it.job_state)); }
          if (it.applied) { r2.appendChild(el("span", "mono", "applied " + it.applied)); }
          if (!it.text_matches) { r2.appendChild(el("span", "note", "the issue file changed")); }
          q.appendChild(r2);
          if (it.job && (it.job_state === "AWAITING_APPROVAL" || it.job_state === "REVIEW_READY" || it.job_state === "APPLIED")) {
            var det = el("button", null, "Draft details");
            det.type = "button";
            det.addEventListener("click", function () { showDraft(it.job); });
            q.appendChild(det);
          }
          if (it.job && it.job_state === "REVIEW_READY") {
            var inst = el("button", null, "Install card (numbers)");
            inst.type = "button";
            inst.addEventListener("click", function () { showInstall(it.job); });
            q.appendChild(inst);
          }
          if (it.examples) { q.appendChild(exampleBlock(it.examples)); }
          stream.appendChild(q);
        } else { stream.appendChild(itemCard(it, d.stale || d.superseded)); }
      });
      if (kind === "queue") { stream.appendChild(stepActions(id, d.t4b)); }
      var back = el("button", null, "All cards");
      back.type = "button";
      back.addEventListener("click", function () { cardSeq++; openCard = null; renderCards(); loadCards(); });
      stream.appendChild(back);
    }).catch(function () {
      if (seq !== cardSeq || mode !== "cards") { return; }                      // an older answer, or the user moved to another page
      clear(stream);
      stream.appendChild(el("p", "muted", "Cannot read this card."));
      var back = el("button", null, "All cards");
      back.type = "button";
      back.addEventListener("click", function () { cardSeq++; openCard = null; renderCards(); loadCards(); });
      stream.appendChild(back);
    });
  }
  function updateSummary() {                            // the line under the title: how many jobs, and how many items wait for the person (the same number as the badge)
    summary.textContent = nJobs(threads.length) + (needCount() ? " · " + needCount() + " waiting" : "");
    var spent = 0;
    threads.forEach(function (t) { spent += typeof t.stages_usd === "number" ? t.stages_usd : 0; });
    document.getElementById("panel-cost").textContent = "Recorded stage cost: " + usd(spent);
  }
  function setChrome() {                              // the box sits above the tab bar in the Chat tab only; the "+" menu closes with every move
    var inChat = mode === "status" || mode === "issue" || mode === "prd" || mode === "research" || mode === "project" || mode === "manager";
    document.getElementById("dock").hidden = !inChat || mode === "status";          // F66: a job card opened from a list has no box of its own (it used to turn into "New issue")
    closeMenu();
  }
  function closeMenu() {
    document.getElementById("plus-menu").hidden = true;
    document.getElementById("plus").setAttribute("aria-expanded", "false");
    document.getElementById("more-menu").hidden = true;
    document.getElementById("more").setAttribute("aria-expanded", "false");
  }
  function closePanel() { }                           // F53: no side panel any more; the calls stay, there is nothing to close
  function updateBadge() {                              // the number of jobs that wait for a decision, from the same list the Keputusan tab shows
    var b = document.getElementById("decide-badge"), n = needCount();
    b.hidden = n === 0;
    b.textContent = n > 9 ? "9+" : String(n);
    updateSummary();
    b.setAttribute("aria-label", n + (n === 1 ? " item" : " items") + " waiting for you");
  }
  // SPEC_BUDGET_V2 part 1: the meters of ACTUAL spend (daily and monthly, WIB), read only; they gate nothing. Unknown is never shown as zero; every word is a text node.
  var budgetInfo = null, budgetSeq = 0;
  function budgetChipText(b) {
    if (!b || b.off || !b.day) { return ""; }
    if (b.day.unknown || typeof b.day.spent_usd !== "number") { return "Today ?"; }
    return "Today " + usd2(b.day.spent_usd) + " of " + usd2(b.day.limit_usd);
  }
  function drawBudgetChip() {
    var chip = document.getElementById("budget-chip"), t = budgetChipText(budgetInfo);
    chip.textContent = t;
    chip.hidden = t === "";
    chip.className = "muted" + (budgetInfo && budgetInfo.day && budgetInfo.day.warn ? " warn" : "");
  }
  function loadBudget() {
    var seq = ++budgetSeq;
    get("/api/budget").then(function (d) { if (seq === budgetSeq) { budgetInfo = d; drawBudgetChip(); if (mode === "cost") { renderCost(); } } })
      .catch(function () { if (seq === budgetSeq) { budgetInfo = { off: true }; drawBudgetChip(); } });
  }
  function budgetWindow(card, title, w) {
    if (!w) { return; }
    if (w.unknown || typeof w.spent_usd !== "number") {
      fact(card, title, "unknown");
      card.appendChild(el("p", "note", "The spend of this " + (title === "Today" ? "day" : "month") + " cannot be computed (" + String(w.unknown && w.unknown.reason) + (w.unknown && w.unknown.job ? ", " + String(w.unknown.job) : "") + "). It is not zero."));
      return;
    }
    fact(card, title, usd2(w.spent_usd) + " of " + usd2(w.limit_usd));
    var bar = el("progress", "pbar" + (w.warn ? " warn" : ""));
    bar.max = w.limit_usd;
    bar.value = Math.min(w.spent_usd, w.limit_usd);
    bar.setAttribute("aria-label", title + ": " + usd2(w.spent_usd) + " of " + usd2(w.limit_usd));
    card.appendChild(bar);
    groupLine(card, "By platform", w.by_platform);
    groupLine(card, "By source", w.by_source);
  }
  function groupLine(card, label, groups) {            // "By platform: OpenRouter $0.15 · DeepSeek $0.07": text only; under half a cent is "under $0.01"
    if (!groups || typeof groups !== "object") { return; }
    var parts = Object.keys(groups).map(function (k) {
      var n = groups[k];
      return String(k) + " " + (typeof n !== "number" ? "?" : (n < 5000000 ? "under $0.01" : usd2(n / 1e9)));
    });
    if (parts.length) { card.appendChild(el("p", "small", label + ": " + parts.join(" · "))); }
  }
  function budgetCard() {
    var c = el("article", "card");
    c.appendChild(el("h2", null, "Spent (daily and monthly budget)"));
    if (budgetInfo === null) { c.appendChild(el("p", "muted", "Loading…")); return c; }
    if (budgetInfo.off) { c.appendChild(el("p", "note", "The budget meters are off.")); return c; }
    budgetWindow(c, "Today", budgetInfo.day);
    budgetWindow(c, "This month", budgetInfo.month);
    var gone = (budgetInfo.sources || []).filter(function (x) { return x && x.missing; }).map(function (x) { return String(x.label); });
    if (gone.length) { c.appendChild(el("p", "small", "Not found: " + gone.join(", "))); }
    c.appendChild(el("p", "note", "Counts " + String(budgetInfo.note || "") + ". It shows what the ledgers recorded; it does not stop anything yet."));
    return c;
  }
  var capInfo = null;                                    // {cap_usd, booked_usd, unknown} from /api/cap; null until read; {failed: true} when it could not be read
  var DAY_MS = 24 * 3600 * 1000;
  function usd2(n) { return "$" + n.toFixed(2); }
  var capSeq = 0;
  function loadCap() {
    var seq = ++capSeq;
    get("/api/cap").then(function (d) { if (seq === capSeq) { capInfo = d; if (mode === "cost") { renderCost(); } } })
      .catch(function () { if (seq === capSeq) { capInfo = { failed: true }; if (mode === "cost") { renderCost(); } } });
  }
  var JOB_TIME = /^j(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})_[0-9a-f]{4}$/;
  function recentJob(t) {                               // the time written in the job's id (UTC), not a field of the file: a forged or local-time date cannot move a job into or out of the window
    var m = JOB_TIME.exec(String(t.id));
    if (!m) { return false; }
    var ms = Date.UTC(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +m[6]), age = Date.now() - ms;
    return age >= 0 && age <= DAY_MS;
  }
  function renderCost() {                               // two different numbers: what the cap counts (booked, from the server) and what the jobs recorded (from the job list). Never merged, unknown never shown as zero.
    clear(stream);
    var booked = el("article", "card");
    booked.appendChild(el("h2", null, "Booked against the daily cap"));
    if (capInfo === null) {
      booked.appendChild(el("p", "muted", "Loading…"));
    } else if (capInfo.failed || capInfo.unknown || typeof capInfo.booked_usd !== "number" || typeof capInfo.cap_usd !== "number") {
      booked.appendChild(el("p", "note", "The daily cap could not be computed right now."));
    } else {
      fact(booked, "Booked (last 24 hours)", usd2(capInfo.booked_usd) + " of " + usd2(capInfo.cap_usd));
      if (capInfo.cap_usd > 0) {
        var bar = el("progress", "pbar");
        bar.max = capInfo.cap_usd;
        bar.value = Math.min(capInfo.booked_usd, capInfo.cap_usd);
        bar.setAttribute("aria-label", usd2(capInfo.booked_usd) + " of " + usd2(capInfo.cap_usd) + " booked");
        booked.appendChild(bar);
      }
      fact(booked, "Left", usd2(Math.max(0, capInfo.cap_usd - capInfo.booked_usd)));
    }
    booked.appendChild(el("p", "note", "The cap counts the full limit of every job, start, reply and queue started from this chat in the last 24 hours, not what they spent. A request whose own limit is more than Left is refused."));
    stream.appendChild(booked);
    stream.appendChild(budgetCard());
    var day = threads.filter(recentJob), dayTotal = 0, dayBy = Object.create(null), dayUnknown = 0;
    day.forEach(function (t) {
      if (t.stages_unknown) { dayUnknown++; }
      var u = typeof t.stages_usd === "number" ? t.stages_usd : 0;
      dayTotal += u;
      var k = KIND_LABEL[t.kind] || "Other";
      dayBy[k] = (dayBy[k] || 0) + u;
    });
    var spent = el("article", "card");
    spent.appendChild(el("h2", null, "Recorded in the last 24 hours"));
    fact(spent, "Total (" + nJobs(day.length) + " created)", usd(dayTotal));
    Object.keys(dayBy).sort().forEach(function (k) { fact(spent, k, usd(dayBy[k])); });
    if (dayUnknown) { spent.appendChild(el("p", "note", nJobs(dayUnknown) + (dayUnknown === 1 ? " has" : " have") + " a stage with no cost figure: not counted, not zero.")); }
    spent.appendChild(el("p", "note", "Stage costs written in the job files of jobs created in the last 24 hours. Money still being spent by a running stage is not in it yet."));
    if (threads.length >= 100) { spent.appendChild(el("p", "note", "The list holds only the newest 100 jobs: this total may be incomplete.")); }       // LIST_MAX of the server
    stream.appendChild(spent);
    var total = 0, by = Object.create(null), unknown = 0;
    threads.forEach(function (t) {
      if (t.stages_unknown) { unknown++; }
      var u = typeof t.stages_usd === "number" ? t.stages_usd : 0;
      total += u;
      var k = KIND_LABEL[t.kind] || "Other";
      by[k] = (by[k] || 0) + u;
    });
    var c = el("article", "card");
    c.appendChild(el("h2", null, "Recorded stage cost"));
    fact(c, "Total (" + nJobs(threads.length) + " in the list)", usd(total));
    Object.keys(by).sort().forEach(function (k) { fact(c, k, usd(by[k])); });
    if (unknown) { c.appendChild(el("p", "note", nJobs(unknown) + (unknown === 1 ? " has" : " have") + " a stage with no cost figure: not counted, not zero.")); }
    c.appendChild(el("p", "note", "Only stage figures recorded in the job list (the newest only)."));
    stream.appendChild(c);
    var rows = threads.filter(function (t) { return typeof t.stages_usd === "number" && t.stages_usd > 0; })
      .sort(function (x, y) { return y.stages_usd - x.stages_usd; }).slice(0, 15);
    if (rows.length) {
      var d = el("article", "card");
      d.appendChild(el("h2", null, "Per job"));
      rows.forEach(function (t) {
        var kv = el("div", "kv cost");
        kv.appendChild(el("span", "k", (t.repo ? t.repo + ": " : "") + (t.title || t.id)));
        kv.appendChild(el("span", "v", usd(t.stages_usd)));
        d.appendChild(kv);
      });
      stream.appendChild(d);
    }
  }
  // ---- ROOM: the PRD room (docs/reviews/SPEC_PRD_ROOM.md Rev 1). It reads one GET of /api/prd-room/<id>, every value from it put on the page as text; it writes nothing itself.
  // F71 (docs/reviews/SPEC_PRD_ROOM_F71.md): Setujui PRD and the reply box are the page's existing doors (acceptButton, issueReplyBox), each a prepare and a confirmed card; the Desain tab is a placeholder (F72).
  // F82 (Atha 2026-12-12, mockup "Ruang PRD tata letak baru"): a short Indonesian header with the technical facts folded; the writer's questions in their own box; the issues in plain words,
  // their technical text always folded; the reply box and Setujui PRD at the bottom; the board tab is "Progres" and shows only once the PRD has a queue (any state, Make queue included).
  var room = { id: null, data: null, tab: "prd", version: null, diff: false, open: {}, reply: null, replyKey: null };
  var ROOM_RUNNING = ["WAITING", "STOPPED", "DONE"], ROOM_REPLYABLE = ["AWAITING_HUMAN", "WRITE_FAILED"];
  var ROOM_FOLD = 160;                                     // Rev 2 (F75): the request and older turns fold past this many characters
  var ROOM_COLS = [["belum_mulai", "Belum mulai"], ["dikerjakan", "Dikerjakan"], ["terpasang", "Terpasang"]];
  var ROOM_MODEL = "ditulis model";                        // F82: the one Indonesian mark of model text in the room, once per block (not on every card)
  var ROOM_NO_PLAIN = "Penjelasan bahasa awam belum ada.";
  var ROOM_PRD_WORDS = { NEW: "Belum mulai", WRITING: "Penulis PRD sedang menulis", AWAITING_HUMAN: "Menunggu kamu", WRITE_FAILED: "Penulisan PRD gagal", BLOCKED: "Terhalang", ABANDONED: "Dibatalkan" };
  var ROOM_QUEUE_WORDS = { PENDING: "Antrean belum jalan", WAITING: "Sedang dikerjakan", STOPPED: "Antrean berhenti", DONE: "Selesai" };
  var ROOM_JOB_WORDS = { NEW: "Belum mulai", DRAFTING: "Rencana kode sedang ditulis", DRAFT_FAILED: "Rencana kode gagal ditulis", AWAITING_APPROVAL: "Rencana kode menunggu kamu",
    AGENT_RUNNING: "Kodenya sedang ditulis", AGENT_FAILED: "Penulisan kode gagal", REVIEW_READY: "Siap dipasang, menunggu kamu", REVIEW_INVALID: "Hasilnya tidak lolos pemeriksaan",
    REJECTED: "Ditolak", BLOCKED: "Terhalang", ABANDONED: "Dibatalkan", APPLIED: "Sudah terpasang" };
  function roomWord(map, key) { return Object.prototype.hasOwnProperty.call(map, key) ? map[key] : null; }     // a known state's fixed words; anything else stays in the fold only
  function roomSoon(label) {
    var b = el("button", "soon", label + " (segera)");
    b.type = "button";
    b.disabled = true;
    return b;
  }
  function roomButton(label, pressed, fn) {
    var b = el("button", null, label);
    b.type = "button";
    if (pressed !== null) { b.setAttribute("aria-pressed", pressed ? "true" : "false"); }
    b.addEventListener("click", fn);
    return b;
  }
  function roomText(parent, key, text, limit) {            // limit 0: shown whole, never folded
    var whole = room.open[key] === true;
    var long = limit > 0 && text.length > limit;
    parent.appendChild(el("p", "msg", long && !whole ? text.slice(0, limit) + "…" : text));
    if (long) {
      var b = roomButton(whole ? "Ringkas" : "Tampilkan semua", null, function () { room.open[key] = !whole; drawRoom(); });
      b.setAttribute("aria-expanded", whole ? "true" : "false");
      parent.appendChild(b);
    }
  }
  function roomCanAccept(d) {                             // an AWAITING_HUMAN plan that is not text only and whose queue is not running (a CLOSED queue comes as null and allows it, as the server does; Rev 1 R11); the server judges the rest
    var j = d.job || {};
    return j.text_only !== true && j.state === "AWAITING_HUMAN" && !(d.queue && ROOM_RUNNING.indexOf(d.queue.state) >= 0);
  }
  function roomCanReply(d) {                              // Rev 1 R3: a reply of a plan with a queue is always refused by the server (an open queue, or HEAD moved after DONE)
    var j = d.job || {};
    return ROOM_REPLYABLE.indexOf(j.state) >= 0 && (j.text_only === true || !d.queue);
  }
  function roomHasBoard(d) { return !!d.queue && !(d.job && d.job.text_only === true); }      // F82: the Progres tab exists once the PRD has a queue that is not CLOSED (Make queue's PENDING too)
  function roomReplyBox(d) {                              // kept across redraws for the same job and state, so what was typed stays
    var key = room.id + "|" + (d.job ? d.job.state : "") + "|" + String(d.latest);       // a new version or state gives a fresh box
    if (!room.reply || room.replyKey !== key) {
      room.reply = issueReplyBox(room.id, [], "prd_reply", { label: ["Jawab penulis PRD atau minta ubah", "Penulis PRD menulis ulang PRD (satu giliran, ada biaya kecil)." + (d.job && d.job.text_only === true ? "" : " Persetujuan PRD lama tidak berlaku lagi.")],
        placeholder: "Tulis jawaban atau apa yang mau diubah", aria: "Balasan ke penulis PRD", button: "Siapkan balasan" });
      room.replyKey = key;
    }
    return room.reply;
  }
  function roomUbah(n) {                                  // sends nothing: the PRD tab, the box started with "Issue n: " when empty (n is the answer's issue number); the focus is not moved (the page moves it only in the drawer)
    return roomButton("Ubah", null, function () { room.tab = "prd"; room.version = null; room.diff = false; drawRoom(); if (room.reply && room.reply.prefill) { room.reply.prefill(n); } });
  }
  function roomFacts(d) { return [d.job ? d.job.state : "", d.queue ? d.queue.id : "", d.queue ? d.queue.state : "", String(d.latest)].join("|"); }      // a new version counts too: the panel's acks were built from the old one
  function roomJourney(j) {
    var ol = el("ol", "journey");
    (j.steps || []).forEach(function (s, k) {
      var li = el("li", (s.done ? "done" : "todo") + (k === j.current ? " now" : ""), (s.done ? "✓ " : "○ ") + s.label);
      if (k === j.current) { li.setAttribute("aria-current", "step"); }
      if (s.detail) { li.appendChild(el("span", "small", " · " + s.detail)); }
      ol.appendChild(li);
    });
    return ol;
  }
  function roomProgress(j, box) {                         // F82: the journey as one line of words ("Sudah: ... Berikutnya: ..."), with a bar that only repeats it (aria-hidden)
    var steps = j.steps || [];
    if (!steps.length) { return; }
    var bar = el("div", "roombar");
    bar.setAttribute("aria-hidden", "true");
    steps.forEach(function (s, k) { bar.appendChild(el("span", s.done ? "done" : (k === j.current ? "now" : "todo"))); });
    box.appendChild(bar);
    var done = steps.filter(function (s) { return s.done; });
    var next = steps[j.current] && !steps[j.current].done ? steps[j.current] : null;
    var line = (done.length ? "Sudah: " + done[done.length - 1].label + "." : "Belum ada langkah yang selesai.") + (next ? " Berikutnya: " + next.label + "." : " Semua langkah selesai.");
    box.appendChild(el("p", "msg roomstep", "Langkah " + done.length + " dari " + steps.length + ". " + line));
  }
  function roomStatus(d) {                                // [words, raw]: the queue's state once there is one, else the PRD job's; unknown states keep their raw name
    if (roomHasBoard(d)) {
      var qs = d.queue.state;
      return [qs === null || qs === undefined ? "Status antrean tidak terbaca" : (roomWord(ROOM_QUEUE_WORDS, qs) || String(qs)), String(qs)];
    }
    var js = d.job ? d.job.state : "";
    return [roomWord(ROOM_PRD_WORDS, js) || String(js), String(js)];
  }
  function roomLastAsk(d) {                               // F82: the questions of the writer's turn when it is the newest message (an answered turn is followed by the human's reply)
    var conv = d.conversation || [];
    var last = conv[conv.length - 1];
    return last && last.from === "writer" ? (last.questions || []) : [];
  }
  function roomTalk(d, box) {                             // Rev 2 (F75): no Chat tab; the request (folded) and the PRD writer's latest summary (open) sit on top of the PRD tab
    var conv = d.conversation || [];
    if (!conv.length) { return; }
    var last = -1;
    conv.forEach(function (m, k) { if (m.from === "writer") { last = k; } });
    var asked = roomLastAsk(d).length > 0;
    var talk = el("div", "roomtalk");
    conv.forEach(function (m, k) {
      var b = el("div", "bubble " + (m.from === "human" ? "human" : "writer"));
      b.appendChild(el("span", "tag", (m.from === "human" ? "permintaan kamu" : "ringkasan penulis PRD, " + ROOM_MODEL) + (m.at ? " · " + m.at : "")));
      var key = "c" + m.from + "|" + (m.at || k);           // keyed by the message, not its place in the sliding window
      roomText(b, key, m.text || "", k === last ? 0 : ROOM_FOLD);
      if (k === last && asked) { b.appendChild(el("p", "small", "Pertanyaannya ada di kotak di bawah.")); }           // F82: the newest questions have their own box
      else if (k === last || room.open[key] === true) { (m.questions || []).forEach(function (q) { b.appendChild(el("p", "small", "? " + q)); }); }
      talk.appendChild(b);
    });
    box.appendChild(talk);
  }
  function roomAsk(d, box) {                              // F82: the writer's open questions as their own box, before the issues
    var qs = roomLastAsk(d);
    if (!qs.length) { return; }
    var c = el("article", "card roomask");
    c.appendChild(el("h2", null, "Penulis PRD bertanya (" + qs.length + ")"));
    var ol = el("ol", "roomasks");
    qs.forEach(function (q) { ol.appendChild(el("li", null, q)); });
    c.appendChild(ol);
    if (roomCanReply(d)) {
      var line = el("div", "nav");
      line.appendChild(roomButton("Jawab di bawah", null, function () { if (room.reply && room.reply.scrollIntoView) { room.reply.scrollIntoView({ block: "center" }); } }));
      c.appendChild(line);
    }
    box.appendChild(c);
  }
  function roomDiff(parent, entry) {
    if (!entry || !(entry.files || []).length) { parent.appendChild(el("p", "small", "Tidak ada baris yang berubah.")); return; }
    entry.files.forEach(function (f) {
      parent.appendChild(el("p", "small mono", f.file + (f.cut ? " (dipotong)" : "") + (f.why ? " · " + f.why : "")));
      var pre = el("div", "diff");
      (f.hunks || []).forEach(function (h) { pre.appendChild(el("div", "dl " + (h.kind === "add" ? "add" : "del"), (h.kind === "add" ? "+ " : "− ") + h.text)); });
      parent.appendChild(pre);
    });
  }
  function roomPrd(d, box) {
    var vs = (d.versions || []);
    if (!vs.length) { box.appendChild(el("p", "note", d.why || "Belum ada versi yang terbaca.")); return; }
    var want = room.version !== null ? room.version : d.latest;
    var v = vs.filter(function (x) { return x.version === want; })[0] || vs[vs.length - 1];
    if (vs.length >= 2) {
      var sel = el("select", "roomver");
      sel.setAttribute("aria-label", "Versi PRD");
      vs.forEach(function (x) {
        var o = el("option", null, "Versi " + x.version + " (" + x.turn + ")" + (x.version === d.latest ? " · terbaru" : ""));
        o.value = String(x.version);
        if (x.version === v.version) { o.selected = true; }
        sel.appendChild(o);
      });
      sel.addEventListener("change", function () { room.version = Number(sel.value); room.diff = false; drawRoom(); });
      box.appendChild(sel);
    }
    if (v.why) { box.appendChild(el("p", "note", "Versi " + v.version + ": " + v.why)); return; }
    if (v.superseded) { box.appendChild(el("p", "note", "Folder ini sudah diganti giliran lain.")); }
    if (v.stale) { box.appendChild(el("p", "note", "Ditulis di commit lama: repo sudah bergerak sejak folder ini ditulis.")); }
    if (!v.bound) { box.appendChild(el("p", "note", "Berkas folder tidak sama dengan yang dicatat giliran ini.")); }
    var entry = (d.diffs || []).filter(function (x) { return x.version === v.version; })[0];
    if (entry) {
      box.appendChild(roomButton("Bandingkan dengan versi sebelumnya", room.diff, function () { room.diff = !room.diff; drawRoom(); }));
      if (room.diff) { box.appendChild(el("p", "small", "Versi " + entry.version + " dibanding versi " + entry.against + ": + baris baru, − baris hilang.")); roomDiff(box, entry); return; }
    }
    var ubah = roomCanReply(d) && v.version === d.latest;               // F71 Rev 1 R7: only on the newest readable version (the writer rewrites the newest)
    roomPlain(v, box, ubah);                                             // F82: every version takes the plain view; an issue without the writer's explanation says so in one line
  }
  function roomFold(parent, key, label, fill) {             // SPEC_PRD_PLAIN D: folded until pressed; what it opens is shown whole
    var open = room.open[key] === true;
    var b = roomButton(label, null, function () { room.open[key] = !open; drawRoom(); });
    b.setAttribute("aria-expanded", open ? "true" : "false");
    parent.appendChild(b);
    if (open) { var inner = el("div", "roomfold"); fill(inner); parent.appendChild(inner); }
  }
  function roomPlain(v, box, ubah) {                              // the writer's plain Indonesian per issue first; the technical English text the agent works from always behind folds (F82)
    var items = v.items || [];
    box.appendChild(el("h2", null, "Yang akan dikerjakan (" + items.length + ")"));
    box.appendChild(el("p", "note", "Penjelasan dari penulis PRD (" + ROOM_MODEL + "). Yang dikerjakan agen adalah detail teknisnya."));
    items.forEach(function (it) {
      var p = it.plain || null;
      var c = el("article", "card plain");
      if (p) {
        c.appendChild(el("h3", null, it.n + ". " + p.title));            // under the section heading (build review 6)
        c.appendChild(el("p", "msg", p.text));
        c.appendChild(el("p", "msg plainline", p.label + ": " + p.line));
      } else {
        c.appendChild(el("h3", null, "Issue " + it.n));
        c.appendChild(el("p", "note", ROOM_NO_PLAIN));
      }
      roomFold(c, "t|" + v.version + "|" + it.n, p ? "Detail teknis" : "Teks teknis (bahasa Inggris)", function (inner) {
        inner.appendChild(el("p", "msg", it.text || it.title || ""));
      });
      if (ubah) { c.appendChild(roomUbah(it.n)); }                      // F71: Ubah starts the reply box with this issue's number
      box.appendChild(c);
    });
    roomFold(box, "p|" + v.version, "PRD lengkap (teks teknis, bahasa Inggris)", function (inner) {
      inner.appendChild(el("p", "msg", v.prd_md || ""));
    });
  }
  function roomPlainTitles(d) {                            // F82: n -> the writer's plain title on the newest version (the board's issues are the newest's)
    var out = {};
    var v = (d.versions || []).filter(function (x) { return x.version === d.latest; })[0];
    ((v && !v.why && v.items) || []).forEach(function (it) { if (it.plain && it.plain.title) { out[it.n] = it.plain.title; } });
    return out;
  }
  function roomIssueCard(it, plainTitle) {
    var c = el("article", "card" + (it.stopped ? " stale" : ""));
    c.appendChild(el("h3", null, plainTitle ? it.n + ". " + plainTitle : "Issue " + it.n));
    var word = it.status === "terpasang" ? "Sudah terpasang" : roomWord(ROOM_JOB_WORDS, it.job_state);
    if (word) { c.appendChild(el("p", "msg state " + stateClass(it.job_state || ""), word)); }
    if (it.stopped) { c.appendChild(el("p", "note", "Berhenti")); }
    if (it.waiting_for) { c.appendChild(el("p", "small", "Menunggu: " + it.waiting_for)); }
    roomFold(c, "b|" + it.n, "Detail teknis", function (inner) {
      if (it.title) { inner.appendChild(el("p", "small", it.title)); }
      inner.appendChild(el("p", "small mono", (it.job || "belum ada job") + (it.job_state ? " · " + it.job_state : "")));
    });
    return c;
  }
  function roomBoard(d, box) {
    var all = d.issues || [], titles = roomPlainTitles(d);
    if (!all.length) { box.appendChild(el("p", "muted", "Belum ada issue.")); return; }
    var unknown = all.filter(function (it) { return it.status === "tidak_diketahui"; });
    if (unknown.length) {
      var u = el("div", "roomcol");
      u.appendChild(el("h3", null, "Status tidak diketahui"));
      unknown.forEach(function (it) { u.appendChild(roomIssueCard(it, titles[it.n])); });
      box.appendChild(u);
    }
    var cols = el("div", "roomcols");
    ROOM_COLS.forEach(function (pair) {
      var col = el("div", "roomcol");
      var mine = all.filter(function (it) { return it.status === pair[0]; });
      col.appendChild(el("h3", null, pair[1] + " (" + mine.length + ")"));
      mine.forEach(function (it) { col.appendChild(roomIssueCard(it, titles[it.n])); });
      cols.appendChild(col);
    });
    box.appendChild(cols);
  }
  function roomHead(d, id) {                              // F82: what the PRD is about and where it stands, in words; the job's own facts and the plan card behind one fold
    var head = el("article", "card roomhead");
    var top = el("div", "row roomtop");
    top.appendChild(el("h2", null, "Ruang PRD"));
    top.appendChild(roomButton("Muat ulang", null, function () { showRoom(id); }));
    head.appendChild(top);
    var st = roomStatus(d);
    var row = el("div", "row");
    if (d.job && d.job.repo) { row.appendChild(el("span", null, d.job.repo)); }
    row.appendChild(el("span", "state " + stateClass(st[1]), st[0]));
    head.appendChild(row);
    if (d.journey) { roomProgress(d.journey, head); }
    roomFold(head, "head", "Detail teknis job", function (inner) {
      inner.appendChild(el("p", "small mono", "Ruang PRD · " + id));
      if (d.job) {
        inner.appendChild(el("p", "small", "status " + String(d.job.state) + " · biaya " + usd(d.job.spent) + " dari " + usd(d.job.job_cap)));
      }
      if (d.queue) { inner.appendChild(el("p", "small", "antrean " + d.queue.id + (d.queue.state ? " · " + d.queue.state : ""))); }
      if (d.journey) { inner.appendChild(roomJourney(d.journey)); }
      inner.appendChild(el("p", "small", "Status dibaca dari berkas: bisa tertinggal satu muat ulang, dan HEAD repo tidak diperiksa."));
      if (!(d.job && d.job.text_only === true)) {                     // Rev 1 R9: the readers' notes and the numbers (and Make queue) stay one tap away inside the fold
        var nav = el("div", "nav");
        nav.appendChild(roomButton("Kartu rencana (angka)", null, function () { showPlan(id); }));
        inner.appendChild(nav);
      }
    });
    return head;
  }
  function roomAccept(d, id) {                            // F82: Setujui PRD after the reading, in its own card; an open panel (and what was typed in it) comes back only beside its button (Rev 1 R4)
    var accept = roomCanAccept(d);
    if (!accept) { delete acceptPanels[id]; return null; }
    var c = el("article", "card roomaccept");
    c.appendChild(el("h2", null, "Sudah cocok?"));
    var open = roomCanReply(d) ? roomLastAsk(d).length : 0;
    if (open) { c.appendChild(el("p", "note", open + " pertanyaan penulis PRD belum kamu jawab.")); }
    var line = el("div", "nav");
    line.appendChild(acceptButton(id, "Setujui PRD"));
    c.appendChild(line);
    if (acceptPanels[id]) { c.appendChild(acceptPanels[id]); }
    c.appendChild(el("p", "small", "Setelah ditekan, kamu masih melihat kartu konfirmasi sebelum antrean jalan."));
    return c;
  }
  function drawRoom() {
    var d = room.data;
    var id = room.id;
    clear(stream);
    stream.appendChild(roomHead(d, id));
    var board = roomHasBoard(d);
    if (room.tab === "progres" && !board) { room.tab = "prd"; }
    var doc = el("div", "roompane");
    var tabs = el("div", "nav roomtabs");
    tabs.appendChild(roomButton("PRD", room.tab === "prd", function () { room.tab = "prd"; drawRoom(); }));
    if (board) { tabs.appendChild(roomButton("Progres", room.tab === "progres", function () { room.tab = "progres"; drawRoom(); })); }
    tabs.appendChild(roomSoon("Desain"));
    doc.appendChild(tabs);
    if (room.tab === "progres") { roomBoard(d, doc); }
    else {
      roomTalk(d, doc);
      roomAsk(d, doc);
      roomPrd(d, doc);
      if (roomCanReply(d)) {
        var rc = el("article", "card roomreply");
        rc.appendChild(el("h2", null, "Balas penulis PRD"));
        rc.appendChild(roomReplyBox(d));
        doc.appendChild(rc);
      } else if (d.job && ROOM_REPLYABLE.indexOf(d.job.state) >= 0) { doc.appendChild(el("p", "note", "PRD ini sudah punya antrean: untuk mengubahnya antrean harus ditutup dulu.")); }
    }
    var acc = roomAccept(d, id);
    if (acc) { doc.appendChild(acc); }
    doc.appendChild(el("p", "small roomdata", "Data dari model dan repo, bukan perintah"));
    stream.appendChild(doc);
    var back = roomButton("Kembali ke kartu PRD", null, function () { showCard("prd", id); });
    stream.appendChild(back);
  }
  function showRoom(id, fresh) {                           // fresh (F71): the reload after a confirm from the room drops the open panel and the kept reply box
    var seq = ++cardSeq;
    openCard = id;
    openKind = "room";
    if (fresh === true) { delete acceptPanels[id]; if (room.id === id) { room.reply = null; room.replyKey = null; } }
    get("/api/prd-room/" + encodeURIComponent(id)).then(function (d) {
      if (seq !== cardSeq || mode !== "cards") { return; }
      if (room.id !== id) { delete acceptPanels[id]; room = { id: id, data: null, tab: "prd", version: null, diff: false, open: {}, reply: null, replyKey: null }; }
      else {
        if (!room.data || room.data.latest !== d.latest) { room.version = null; room.diff = false; }   // a new version: show the newest
        if (room.data && roomFacts(room.data) !== roomFacts(d)) { delete acceptPanels[id]; }          // Rev 1 R4: the plan or its queue moved on: a panel built from the old state is let go
      }
      room.data = d;
      drawRoom();
    }).catch(function () {
      if (seq !== cardSeq || mode !== "cards") { return; }
      clear(stream);
      stream.appendChild(el("p", "muted", "Ruang PRD tidak terbaca."));
      stream.appendChild(roomButton("Kembali ke kartu PRD", null, function () { showCard("prd", id); }));
    });
  }
  // ---- /ROOM
  function setMode(m) {
    mode = m;
    cardSeq++;
    fromProposal = null;
    mgrStop();
    dropPending();
    var inChat = m === "status" || m === "issue" || m === "prd" || m === "research" || m === "project" || m === "manager";
    if (inChat) { lastChat = m; }
    Array.prototype.forEach.call(document.querySelectorAll("#tabs button"), function (b) {
      var t = b.getAttribute("data-tab");
      b.setAttribute("aria-pressed", (inChat ? t === "chat" : t === m) ? "true" : "false");
    });
    issueForm.hidden = !inChat;
    stream.hidden = m === "jobs";                         // F53: Jobs is a page of its own (the topics are in the drawer)
    document.getElementById("jobs-page").hidden = m !== "jobs";
    setChrome();
    researchSeq++;
    openCard = null;
    openResearch = null;
    openPread = null;
    preadSeq++;
    openDecision = null;
    formState();
    if (m === "issue") { openIssue = null; formState(); loadIssues(); renderIssues(); }
    else if (m === "prd") { openIssue = null; formState(); loadIssues(); clear(stream); stream.appendChild(el("p", "muted", "Write a request for the PRD writer below. One turn; the result appears in the Queue tab.")); }
    else if (m === "research") { loadResearch(); renderResearchList(); }
    else if (m === "project") { openIssue = null; clear(repoSel); formState(); loadPread(); renderPreadList(); }
    else if (m === "manager") { openIssue = null; formState(); loadManager(); }
    else if (m === "decide") { loadDecisions(); renderDecisions(); }
    else if (m === "cards") { loadCards(); renderCards(); }
    else if (m === "cost") { capInfo = null; renderCost(); loadCap(); }
    else if (m === "jobs") { load(); }
    else { renderOverview(); }
  }
  Array.prototype.forEach.call(document.querySelectorAll("#plus-menu button[data-mode]"), function (b) {
    b.addEventListener("click", function () { setMode(b.getAttribute("data-mode")); });
  });
  var directModes = false;                              // F66: the "+" menu offers the foreman only; PRD and Research (direct) show while this switch is on; kept in the page only (the chat page keeps nothing in the browser), off after a reload
  function directOn() { return directModes === true; }
  function drawDirect() {
    var on = directOn(), sw = document.getElementById("plus-direct");
    sw.setAttribute("aria-checked", on ? "true" : "false");
    sw.textContent = "Direct modes: " + (on ? "on" : "off");
    Array.prototype.forEach.call(document.querySelectorAll("#plus-menu .more-type"), function (x) { x.hidden = !on; });
  }
  document.getElementById("plus-direct").addEventListener("click", function () {
    directModes = !directModes;
    drawDirect();
  });
  drawDirect();
  document.getElementById("more").addEventListener("click", function () {
    var menu = document.getElementById("more-menu"), now = menu.hidden;
    closeMenu();
    menu.hidden = !now;
    this.setAttribute("aria-expanded", now ? "true" : "false");
  });
  document.getElementById("refresh").addEventListener("click", function () { closeMenu(); load(); });
  document.getElementById("plus").addEventListener("click", function () {
    var menu = document.getElementById("plus-menu"), now = menu.hidden;
    menu.hidden = !now;
    this.setAttribute("aria-expanded", now ? "true" : "false");
  });
  Array.prototype.forEach.call(document.querySelectorAll("#tabs button"), function (b) {
    b.addEventListener("click", function () { var t = b.getAttribute("data-tab"); setMode(t === "chat" ? "manager" : t); });          // F66: the Chat tab is the foreman, whatever was open before
  });
  Array.prototype.forEach.call(document.querySelectorAll("#filters button"), function (b) {
    b.addEventListener("click", function () {
      filter = b.getAttribute("data-filter");
      Array.prototype.forEach.call(document.querySelectorAll("#filters button"), function (x) { x.setAttribute("aria-pressed", x === b ? "true" : "false"); });
      renderList();
    });
  });
  message.addEventListener("input", grow);
  issueForm.addEventListener("submit", function (e) {
    e.preventDefault();
    if (mode === "manager") { sendTurn(); return; }
    if (mode === "decide") { return; }
    if (mode === "research") { prepare({ action: "research_new", message: message.value }); }
    else if (mode === "project") { prepare({ action: "project_research_new", repo: repoSel.value, message: message.value }); }
    else if (mode === "prd") { prepare({ action: "prd_new", repo: repoSel.value, message: message.value }); }
    else if (openIssue !== null) { prepare({ action: "issue_reply", job: openIssue, message: message.value }); }
    else { prepare({ action: "issue_new", repo: repoSel.value, message: message.value }); }
  });
  query.addEventListener("input", function () { renderList(); if (current === null) { renderOverview(); } });
  document.getElementById("composer").addEventListener("submit", function (e) { e.preventDefault(); });
  document.getElementById("menu-queue").addEventListener("click", function () { setMode("cards"); });
  document.getElementById("menu-decide").addEventListener("click", function () { setMode("decide"); });
  document.getElementById("new-topic").addEventListener("click", function () { closeSide(); openNewTopic(); });
  // ---- P3: the foreman (SPEC_CHAT_MANAGER_P1, P2b). A session is one confirmation; its turns are POST /api/manager/turn with the session and the message, nothing else.
  // The foreman's words and its proposals are text from a model: put on the page as text, labelled, never as a card. A proposal is not a start: its button only
  // PREPARES (the same card, the same Confirm as a typed form), and says where the text came from.
  var mgr = { job: null, data: null, seq: 0, epoch: 0, sending: false, stuck: false, timer: null, left: 0, before: 0, expect: 0, retry: null, topic: null, want: null, newTopic: false };      // topic: the topic shown; want: the session just confirmed, to pick when it appears
  var fromProposal = null;                              // {job, turn}: the form was filled from a proposal; every move of the mode clears it
  function scheduleProgress(m) {                         // F50: while a step runs, read the steps every 5 s (only while the tab is shown and the Foreman view is open)
    if (mgr.prog) { clearTimeout(mgr.prog); mgr.prog = null; }
    if (anyProgress(m) && mode === "manager" && !document.hidden) { mgr.prog = setTimeout(function () { mgr.prog = null; if (mode === "manager" && !(pending && pending.sent)) { loadManager(); } }, 5000); }
  }
  function mgrStop() {
    if (mgr.prog) { clearTimeout(mgr.prog); mgr.prog = null; }
    mgr.sig = null;
    dropInstall();
    mgr.seq++;
    mgr.epoch++;
    mgr.stuck = false;
    if (mgr.timer) { clearTimeout(mgr.timer); mgr.timer = null; }
    if (mgr.retry) { clearTimeout(mgr.retry); mgr.retry = null; }
    mgr.left = 0;
  }
  function timeLeft(s) {
    if (typeof s !== "number") { return "unknown"; }
    var m = Math.floor(s / 60);
    return Math.floor(m / 60) + " h " + (m % 60) + " min";
  }
  // ---- SPEC_CHAT_SIDE_TOPICS: the topics drawer. A row opens its topic; "..." gives Rename and Archive (an archived row: Restore). Rename and archive are one tap: no card, no token; the two POSTs carry
  // exactly {topic, title} and {topic, archived}. The page applies nothing before the server answers; a refusal shows under the list. A poll never redraws a rename box or an open row menu.
  var side = { open: false, query: "", folded: true, menu: null, renaming: null, busy: false };
  var sideEl = document.getElementById("side"), sideBack = document.getElementById("side-backdrop"), sideBtn = document.getElementById("side-open"), sideNote = document.getElementById("side-note");
  function sideSay(text) { sideNote.textContent = text || ""; }
  function topicRows() { return (topicsInfo && topicsInfo.topics) || []; }
  function openSide() {
    if (side.open) { return; }
    closeMenu();
    side.open = true;
    side.menu = null;
    side.renaming = null;
    sideSay("");
    sideEl.hidden = false;
    sideBack.hidden = false;
    document.querySelector("main").inert = true;
    sideBtn.setAttribute("aria-expanded", "true");
    sideDraw();
    loadTopics();
    window.requestAnimationFrame(function () { sideEl.classList.add("open"); sideBack.classList.add("open"); });
    document.getElementById("side-close").focus();
  }
  function closeSide() {
    if (!side.open) { return; }
    side.open = false;
    side.menu = null;
    side.renaming = null;
    sideEl.classList.remove("open");
    sideBack.classList.remove("open");
    sideEl.hidden = true;                                 // at once: nothing waits for a transition, so reduced motion needs no case
    sideBack.hidden = true;
    document.querySelector("main").inert = false;
    sideBtn.setAttribute("aria-expanded", "false");
    sideBtn.focus();
  }
  function sideSave(path, body, then) {
    if (side.busy) { return; }
    side.busy = true;
    sideSay("");
    post(path, body).then(function () {
      side.busy = false;
      side.menu = null;
      side.renaming = null;
      if (then) { then(); }
      loadTopics();
    }).catch(function (e) {
      side.busy = false;
      sideSay(e && e.message ? String(e.message) : "Could not save");
    });
  }
  function sideRename(t, value) {
    sideSave("/api/topics/rename", { topic: t.id, title: value.trim() }, function () { if (mode === "manager" && mgr.topic === t.id) { loadManager(); } });
  }
  function sideArchive(t, flag) {
    sideSave("/api/topics/archive", { topic: t.id, archived: flag }, function () { if (flag && mgr.topic === t.id) { openNewTopic(); } });
  }
  function sideRow(t, archived) {
    var li = el("li", "srow"), title = String(t.title);
    if (!archived && side.renaming === t.id) {
      var box = el("input", "srename");
      box.type = "text";
      box.maxLength = 60;
      box.autocomplete = "off";
      box.value = title;
      box.setAttribute("aria-label", "Rename topic");
      box.addEventListener("keydown", function (e) {
        if (e.key === "Enter") { e.preventDefault(); sideRename(t, box.value); }
        else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); side.renaming = null; sideDraw(); }
      });
      li.appendChild(box);
      var ok = el("button", "sgo", "Save");
      ok.type = "button";
      ok.addEventListener("click", function () { sideRename(t, box.value); });
      var no = el("button", "sno", "Cancel");
      no.type = "button";
      no.addEventListener("click", function () { side.renaming = null; sideDraw(); });
      li.appendChild(ok);
      li.appendChild(no);
      window.setTimeout(function () { box.focus(); box.select(); }, 0);
      return li;
    }
    var main = el("button", "sbtn");
    main.type = "button";
    main.appendChild(el("span", "jt", title));
    if (!archived) {
      var sub = el("span", "js"), st = topicState(t), w = whenText(t.updated_at);
      sub.appendChild(el("span", "state " + st[1], st[0]));
      if (w) { sub.appendChild(el("span", null, " · " + w)); }
      main.appendChild(sub);
      if (mgr.topic === t.id) { main.setAttribute("aria-current", "true"); }
      main.addEventListener("click", function () { closeSide(); openTopic(t.id); });
    } else {
      main.disabled = true;                               // an archived topic is not opened; its one action is Restore
    }
    li.appendChild(main);
    var more = el("button", "smore", archived ? "Restore" : "⋯");
    more.type = "button";
    more.setAttribute("aria-label", (archived ? "Restore " : "Options for ") + title);
    if (!archived) { more.setAttribute("aria-haspopup", "menu"); more.setAttribute("aria-expanded", side.menu === t.id ? "true" : "false"); }
    more.addEventListener("click", function () {
      if (archived) { sideArchive(t, false); return; }
      side.menu = side.menu === t.id ? null : t.id;
      sideDraw();
    });
    li.appendChild(more);
    if (!archived && side.menu === t.id) {
      var menu = el("div", "smenu");
      menu.setAttribute("role", "menu");
      var rn = el("button", null, "Rename");
      rn.type = "button";
      rn.setAttribute("role", "menuitem");
      rn.addEventListener("click", function () { side.menu = null; side.renaming = t.id; sideDraw(); });
      var ar = el("button", null, "Archive");
      ar.type = "button";
      ar.setAttribute("role", "menuitem");
      ar.addEventListener("click", function () { sideArchive(t, true); });
      menu.appendChild(rn);
      menu.appendChild(ar);
      li.appendChild(menu);
    }
    return li;
  }
  function sideDraw() {
    var ul = document.getElementById("topics"), ula = document.getElementById("topics-archived"), empty = document.getElementById("topics-empty"), fold = document.getElementById("side-archived");
    var q = side.query.trim().toLowerCase();
    var rows = topicRows().filter(function (t) { return !q || String(t.title).toLowerCase().indexOf(q) !== -1; });
    var live = rows.filter(function (t) { return !t.archived; }), gone = rows.filter(function (t) { return t.archived; });
    clear(ul);
    clear(ula);
    live.forEach(function (t) { ul.appendChild(sideRow(t, false)); });
    gone.forEach(function (t) { ula.appendChild(sideRow(t, true)); });
    empty.hidden = !topicsInfo || topicRows().length > 0;
    fold.textContent = "Archived (" + gone.length + ")";
    fold.setAttribute("aria-expanded", side.folded ? "false" : "true");
    fold.hidden = topicRows().every(function (t) { return !t.archived; });
    ula.hidden = side.folded || fold.hidden;
    document.getElementById("side-more").hidden = fold.hidden;                // no "More" label over nothing
  }
  function sideBusyDrawing() { return side.open && (side.renaming !== null || side.menu !== null); }
  sideBtn.addEventListener("click", openSide);
  sideBack.addEventListener("click", closeSide);
  document.getElementById("side-close").addEventListener("click", closeSide);
  document.getElementById("side-archived").addEventListener("click", function () { side.folded = !side.folded; sideDraw(); });
  document.getElementById("side-search").addEventListener("input", function () { side.query = this.value; sideDraw(); });
  document.addEventListener("keydown", function (e) {
    if (!side.open) { return; }
    if (e.key === "Escape") {
      if (side.menu !== null) { side.menu = null; sideDraw(); } else { closeSide(); }
    } else if (e.key === "Tab") {                         // keep the focus inside the drawer
      var f = Array.prototype.filter.call(sideEl.querySelectorAll("button,input"), function (x) { return !x.disabled && !x.hidden && x.offsetParent !== null; });
      if (!f.length) { return; }
      var first = f[0], last = f[f.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  });
  // SPEC_FOREMAN_TOPICS C2: the topics come from the server (a name and a chain of sessions); the page shows the chosen one, else the newest with an open session, else the newest.
  var topicsInfo = null;
  function loadTopics() {
    get("/api/topics").then(function (t) { topicsInfo = t; drawTopics(); }).catch(function () { });
  }
  function topicState(t) {
    var c = t && t.latest ? t.latest.can_take_turn : null;
    return c === true ? ["Open", "ok"] : c === false ? ["Ended: continue", "warn"] : ["State unknown", ""];
  }
  function openTopic(id) {
    closePanel();
    dropInstall();
    mgr.topic = id;
    mgr.want = null;
    mgr.newTopic = false;
    if (mode === "manager") { loadManager(); } else { setMode("manager"); }
  }
  function openNewTopic() {
    closePanel();
    dropInstall();
    mgr.newTopic = true;
    mgr.topic = null;
    mgr.want = null;
    mgr.job = null;
    mgr.data = null;
    if (mode === "manager") { renderManager(); } else { setMode("manager"); }
  }
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  function whenText(iso) {                               // F53: "today 16:23" or "29 Nov 16:23" from the server's own timestamp; "" when it cannot be read
    var d = new Date(String(iso || ""));
    if (isNaN(d.getTime())) { return ""; }
    var hh = ("0" + d.getHours()).slice(-2) + ":" + ("0" + d.getMinutes()).slice(-2), now = new Date();
    if (d.getFullYear() === now.getFullYear() && d.getMonth() === now.getMonth() && d.getDate() === now.getDate()) { return "today " + hh; }
    return d.getDate() + " " + MONTHS[d.getMonth()] + " " + hh;
  }
  function drawTopics() {                                // the drawer's list; a poll leaves a rename box and an open row menu alone
    if (!sideBusyDrawing()) { sideDraw(); }
  }
  function loadManager() {
    var my = ++mgr.seq;
    get("/api/topics").then(function (t) {
      if (mode !== "manager" || my !== mgr.seq) { return; }
      topicsInfo = t;
      drawTopics();
      var rows = (t.topics || []).filter(function (x) { return !x.archived; }), pick = null;
      if (mgr.want) {                                   // a session was just confirmed: show the topic whose newest session it is, when it appears
        pick = rows.filter(function (x) { return x.latest && x.latest.id === mgr.want; })[0] || null;
        if (pick) { mgr.want = null; }
      } else if (mgr.topic) {
        pick = rows.filter(function (x) { return x.id === mgr.topic; })[0] || null;
      }
      if (!pick && !mgr.want && !mgr.newTopic) {
        pick = rows.filter(function (x) { return x.latest && x.latest.can_take_turn === true; })[0] || rows[0] || null;
      }
      if (!pick) {
        mgr.job = null;
        mgr.data = null;
        renderManager();
        if (mgr.expect > 0) { mgr.expect--; if (mgr.retry) { clearTimeout(mgr.retry); } mgr.retry = setTimeout(loadManager, 2000); if (mgr.expect === 0) { mgr.want = null; } }
        return;
      }
      mgr.expect = 0;
      mgr.newTopic = false;
      if (mgr.topic !== pick.id || mgr.job !== pick.latest.id) { mgr.stuck = false; }
      mgr.topic = pick.id;
      mgr.job = pick.latest.id;
      return get("/api/manager/" + encodeURIComponent(pick.latest.id)).then(function (m) {
        if (mode !== "manager" || my !== mgr.seq) { return; }
        var sig = progressSig(m);
        if (sig !== null && sig === mgr.sig && anyProgress(m) && updateProgress(m)) { mgr.data = m; scheduleProgress(m); return; }       // F50: only the live numbers changed: no redraw (scroll, typed text and open folds stay)
        mgr.sig = sig;
        mgr.data = m;
        renderManager();
        scheduleProgress(m);
      });
    }).catch(function () { if (mode === "manager" && my === mgr.seq) { clear(stream); stream.appendChild(el("p", "muted", "Cannot read the foreman session.")); } });
  }
  var LIST_ITEM = /^\s*([-*\u2022]|\d+[.)])\s+/;
  function inlineFmt(p, text) {                          // F49: **bold** and `code` as elements; everything else is a text node (a model's text is never parsed as markup)
    var re = /(\*\*[^*\n]+\*\*|`[^`\n]+`)/g, last = 0, m;
    while ((m = re.exec(text)) !== null) {
      if (m.index > last) { p.appendChild(document.createTextNode(text.slice(last, m.index))); }
      var tok = m[0];
      p.appendChild(tok.charAt(0) === "*" ? el("strong", null, tok.slice(2, -2)) : el("code", null, tok.slice(1, -1)));
      last = m.index + tok.length;
    }
    if (last < text.length) { p.appendChild(document.createTextNode(text.slice(last))); }
  }
  function formatText(parent, text, cls) {               // F49: a model's reply laid out neatly: paragraphs on blank lines, line breaks kept, "- " or "1. " lists (also right after a lead-in line), **bold**, `code`, "#" headings as bold lines
    String(text).replace(/\r/g, "").split(/\n{2,}/).forEach(function (blk) {
      var runs = [];                                        // consecutive list lines make one list, consecutive other lines one paragraph
      blk.split("\n").filter(function (l) { return l.trim() !== ""; }).forEach(function (l) {
        var isItem = LIST_ITEM.test(l), last = runs[runs.length - 1];
        if (last && last.item === isItem) { last.lines.push(l); } else { runs.push({ item: isItem, lines: [l] }); }
      });
      runs.forEach(function (r) {
        if (r.item) {
          var numbered = /^\s*\d/.test(r.lines[0]);
          var list = el(numbered ? "ol" : "ul", cls);
          r.lines.forEach(function (l) {
            var li = el("li");
            var nm = numbered ? /^\s*(\d{1,3})[.)]/.exec(l) : null;
            if (nm) { li.value = Number(nm[1]); }          // items separated by a blank line are one list each: keep the number the text gave them
            inlineFmt(li, l.replace(LIST_ITEM, ""));
            list.appendChild(li);
          });
          parent.appendChild(list);
          return;
        }
        var p = el("p", cls);
        r.lines.forEach(function (l, i) {
          if (i) { p.appendChild(el("br")); }
          var h = /^#{1,3}\s+(.*)$/.exec(l);
          if (h) { p.appendChild(el("strong", null, h[1])); } else { inlineFmt(p, l); }
        });
        parent.appendChild(p);
      });
    });
  }
  function proposalBody(e, over) {                      // F48: the one body a proposal's Prepare sends (a button, or by itself for the newest proposal); null when the page may not prepare it. over: the repository and the text the person chose in the editor
    var p = e.propose, body;
    if (!p) { return null; }
    var repo = over && over.repo ? over.repo : p.repo, text = over && typeof over.message === "string" ? over.message : p.text;
    if (p.route === "issue" && repo) { body = { action: "issue_new", repo: repo, message: text }; }
    else if (p.route === "prd" && repo) { body = { action: "prd_new", repo: repo, message: text }; }
    else if (p.route === "research") { body = { action: "research_new", message: text }; }
    else if (p.route === "read" && repo) { body = { action: "project_research_new", repo: repo, message: text }; }          // SPEC_FOREMAN_READ_ROUTE: the project question's own card; the server builds and checks it
    else { return null; }
    body.source_job = mgr.data && mgr.data.job ? mgr.data.job : mgr.job;          // the session the entry was read from (review of the spec: mgr.job can already name the next session while the data is the old one)
    body.source_turn = String(e.n);
    if (e.auto === "explicit" && !over && p.route === "read") { body.auto = "explicit"; }          // SPEC_FOREMAN_AUTO_READ: the server checks the stored turn (flag, as written, newest, fresh, once)
    return body;
  }
  function proposalEditor(e) {                           // F53: "Edit first" inside the topic: the proposal's text in a box; "Prepare with my changes" asks for the same card with your text (the server sees the change)
    var box = el("div", "nav");
    box.hidden = true;
    var area = el("textarea", "reply");
    area.rows = 7;
    area.maxLength = 6000;
    area.value = String(e.propose.text);
    area.setAttribute("aria-label", "The request, to change");
    var sel = null;
    if ((e.propose.route === "issue" || e.propose.route === "prd") && !e.propose.repo) {           // the foreman named no repository: choose one here
      sel = el("select", "repo-pick");
      sel.setAttribute("aria-label", "Repository");
      var ph = el("option", null, "Pilih repo");
      ph.value = "";
      sel.appendChild(ph);
      Array.prototype.forEach.call(repoSel.options, function (o) { var op = el("option", null, o.value); op.value = o.value; sel.appendChild(op); });
      box.appendChild(sel);
    }
    var go = el("button", "go", e.propose.route === "research" ? "Siapkan dengan ubahan gue" : "Mulai dengan ubahan gue");
    go.type = "button";
    var ready = function () { go.disabled = area.value.trim().length === 0 || (sel !== null && !sel.value); };
    area.addEventListener("input", ready);
    if (sel) { sel.addEventListener("change", ready); }
    ready();
    go.addEventListener("click", function () {
      if (go.disabled) { return; }
      var pb = proposalBody(e, { repo: sel ? sel.value : null, message: area.value });
      if (pb) { prepare(pb, e.propose.route === "research" ? undefined : { oneTap: true }); }
    });
    box.appendChild(area);
    box.appendChild(go);
    return box;
  }
  var autoState = {};                                    // SPEC_FOREMAN_AUTO_READ: session:turn -> {left, timer, cancelled, started, line}; kept across redraws so a poll never restarts a countdown
  var AUTO_SECONDS = 4;
  var AFFIRM_WORDS = { ya: 1, iya: 1, yup: 1, yap: 1, gas: 1, oke: 1, ok: 1, okay: 1, boleh: 1, lanjut: 1, mulai: 1, baca: 1 };
  function isAffirmation(text) {                         // exactly one short word of consent, case and punctuation ignored: "ya", "Iya!", "gas."; anything longer is an ordinary message
    var t = String(text).toLowerCase().replace(/[^0-9a-z\u00c0-\u024f]+/g, " ").trim();
    return String(text).length <= 20 && Object.prototype.hasOwnProperty.call(AFFIRM_WORDS, t);
  }
  function autoLine(n) { return n > 0 ? "Mulai dalam " + n + " dtk\u2026" : "Memulai\u2026"; }
  function autoKey(e) { return (mgr.data && mgr.data.job ? mgr.data.job : mgr.job) + ":" + e.n; }
  function newestEntry() { var c = mgr.data && mgr.data.conversation ? mgr.data.conversation : []; return c.length ? c[c.length - 1] : null; }
  function startAuto(e) {                                // the countdown ran out: the same prepare and confirm the Start tap uses, with the proposal as written
    var st = autoState[autoKey(e)];
    if (!st || st.cancelled || st.started) { return; }
    st.started = true;
    var pb = proposalBody(e);
    if (pb && pb.auto === "explicit") { prepare(pb, { auto: true }); }
  }
  function autoCountdown(e, box) {                       // returns true when the box shows the countdown (the offer buttons are then not drawn)
    var key = autoKey(e), st = autoState[key], n = newestEntry();
    if (!n || n.n !== e.n || e.auto !== "explicit" || (st && (st.cancelled || st.started))) { return false; }
    if (!st) {
      st = autoState[key] = { left: AUTO_SECONDS, timer: null, cancelled: false, started: false, line: null };
      st.timer = setInterval(function () {
        st.left--;
        if (st.line) { st.line.textContent = autoLine(st.left); }
        if (st.left <= 0) { clearInterval(st.timer); st.timer = null; if (!document.hidden) { startAuto(e); } }
      }, 1000);
    }
    if (st.left <= 0 && !st.timer && !document.hidden) { startAuto(e); return false; }          // a tab that was hidden at zero starts on its next draw (the server refuses anything older than ten minutes)
    box.appendChild(el("p", "note", "Gue baca repo-nya otomatis karena lu minta cek repo (baca saja, maks $0,30)."));
    st.line = el("p", "note autocount", autoLine(st.left));
    box.appendChild(st.line);
    var row = el("div", "actions");
    var stop = el("button", null, "Batal");
    stop.type = "button";
    stop.addEventListener("click", function () { st.cancelled = true; if (st.timer) { clearInterval(st.timer); st.timer = null; } renderManager(); });          // back to the offer: Mulai, Ubah dulu
    var now = el("button", "go", "Mulai sekarang");
    now.type = "button";
    now.addEventListener("click", function () { if (st.timer) { clearInterval(st.timer); st.timer = null; } st.left = 0; startAuto(e); });
    row.appendChild(stop);
    row.appendChild(now);
    box.appendChild(row);
    return true;
  }
  function proposalBox(e) {
    var p = e.propose;
    var b = el("div", "proposal inline");                // 2026-12-09 (Atha: "kartu dalam bentuk teks dalam chat ... biar terasa nyambung"): the proposal is the tail of the foreman's own message, in the foreman's language; the buttons are still the only way to start anything
    if (e.used) {                                       // D5: the server says this proposal was already confirmed; nothing is offered a second time
      var what = e.used.action === "issue_new" ? "penulis issue" : e.used.action === "prd_new" ? "penulis PRD" : e.used.action === "project_research_new" ? "pembaca proyek" : "riset";
      b.appendChild(el("p", "note", "Sudah dimulai: " + what + " (job " + e.used.job + "). Langkahnya ada di bawah."));
      return b;
    }
    if (p.route === "ask") { b.appendChild(el("p", "note", "Foreman menunggu jawaban lu.")); return b; }
    if (p.route !== "research" && p.route !== "prd" && p.route !== "issue" && p.route !== "read") { b.appendChild(el("p", "note", "Foreman nggak melihat jalur di Argus untuk ini.")); return b; }
    var kind = p.route === "prd" ? "PRD" : p.route === "issue" ? "Issue" : p.route === "read" ? "Pertanyaan proyek" : "Riset";
    var title = (p.route === "prd" || p.route === "issue" || p.route === "read") ? kind + (p.repo ? " di " + p.repo : " (repo belum disebut: pilih lewat Ubah dulu)") : kind;
    b.appendChild(el("div", "what", title));
    b.appendChild(el("p", "msg", "\u201c" + p.text + "\u201d"));
    say(b, "model", "alasan (ditulis model)", p.why, "say");
    if (p.route === "read" && p.repo && autoCountdown(e, b)) { return b; }
    if (p.route === "issue") {                          // SPEC_FOREMAN_ISSUE_PREPARE: Prepare asks for the card of issue_new, with the source; the person reads it and confirms it
      b.appendChild(el("p", "note", "Mulai langsung menjalankan penulis issue. Kartu untuk dicek baru muncul kalau ada yang perlu perhatian lu. Ubah dulu = ubah teksnya di sini."));
      var irow = el("div", "actions");
      var igo = el("button", "go", "Mulai");
      igo.type = "button";
      igo.disabled = !p.repo;
      igo.addEventListener("click", function () { var pb = proposalBody(e); if (pb) { prepare(pb, { oneTap: true }); } });
      var fill = el("button", null, "Ubah dulu");
      fill.type = "button";
      var ied = proposalEditor(e);
      fill.addEventListener("click", function () { ied.hidden = !ied.hidden; });
      irow.appendChild(igo);
      irow.appendChild(fill);
      b.appendChild(irow);
      b.appendChild(ied);
      return b;
    }
    b.appendChild(el("p", "note", p.route === "research" ? "Belum ada yang dimulai. Siapkan menampilkan kartu; lu baca dan konfirmasi sendiri." : p.route === "read" ? "Mulai membaca salinan repo yang dibekukan, hanya baca (berkas rahasia dibuang; sampai $0,30). Kartu untuk dicek muncul kalau ada berkas yang dibuang. Jawabannya muncul di Langkah berikutnya." : "Mulai langsung menjalankan penulis. Kartu untuk dicek baru muncul kalau ada yang perlu perhatian lu."));
    var row = el("div", "actions");
    var ready = p.route === "research" || !!p.repo;
    var go = el("button", "go", p.route === "research" ? "Siapkan" : "Mulai");
    go.type = "button";
    go.disabled = !ready;
    go.addEventListener("click", function () { var pb = proposalBody(e); if (pb) { prepare(pb, p.route === "research" ? undefined : { oneTap: true }); } });
    var edit = el("button", null, "Ubah dulu");
    edit.type = "button";
    var red = proposalEditor(e);
    edit.addEventListener("click", function () { red.hidden = !red.hidden; });
    row.appendChild(go);
    row.appendChild(edit);
    b.appendChild(row);
    if (p.route === "read" && p.repo) { b.appendChild(el("p", "small", "atau balas ya")); }          // a typed yes starts the newest unused reading proposal (see sendTurn)
    b.appendChild(red);
    return b;
  }
  var stepSeen = {};
  var proposalSeen = {};                                  // session:turn already shown as a card by itself (each prepare is an audit line): once, never again by itself                                      // job|act|state already shown as a card by itself: once per state, never again by itself (each prepare is an audit line)
  var stepStates = {};                                    // job -> the state last seen, for the banner
  var STEP_BODY = { issue_start: function (st) { return { action: "issue_start", job: st.job }; }, patch_read_run: function (st) { return { action: "patch_read_run", job: st.job }; },
                    job_approve: function (st) { return st.sha12 ? { action: "job_approve", job: st.job, sha: st.sha12 } : null; } };
  function stepKey(st) { return st.job + "|" + st.act + "|" + st.state; }
  function showStepCard(st) { var f = STEP_BODY[st.act]; var body = f ? f(st) : null; if (body) { stepSeen[stepKey(st)] = true; prepare(body); } }
  var installNode = null, installJob = null, installState = null, installTok = 0, installWanted = null;     // F47 phase E: the one install card drawn under a step; kept across redraws of the view
  function dropInstall() { installNode = null; installJob = null; installState = null; installTok++; replyNodes = {}; }
  function fastReload() {                                // after a confirm: read the steps now and again a few times while the new job gets going (a poll is 30 s)
    mgr.seq++;
    loadManager();
    [3000, 9000, 20000].forEach(function (ms) { setTimeout(function () { if (mode === "manager" && !(pending && pending.sent)) { loadManager(); } }, ms); });
  }
  function pickInstall(items) {                         // the install step shown inline: the one the person asked for, else the first
    var inst = items.filter(function (st) { return st.act === "install"; });
    var want = inst.filter(function (st) { return st.job === installWanted; })[0];
    return (want || inst[0] || { job: null }).job;
  }
  function installBox(st) {
    if (installNode && installJob === st.job && installState === st.state) { return installNode; }      // the same step: the node is re-attached as it is (tick, reason, patch text)
    dropInstall();
    var tok = installTok;
    installJob = st.job;
    installState = st.state;
    var det = el("details", "more install-inline");
    det.appendChild(el("summary", null, "Install card of job " + st.job + " (read it before you install)"));
    var body = el("div", "install-body");
    body.appendChild(el("p", "note", "Loading the install card…"));
    det.appendChild(body);
    installNode = det;
    var alive = function () { return mode === "manager" && installTok === tok; };
    get("/api/approve/code/" + encodeURIComponent(st.job)).then(function (d) {
      if (!alive()) { return; }
      clear(body);
      DOMAIN_LABEL = d.domain_read_label || "";
      body.appendChild(drawInstall(d));
      body.appendChild(installActions(st.job, d, alive));
    }).catch(function () {
      if (!alive()) { return; }
      clear(body);
      body.appendChild(el("p", "note", "The install card cannot be read now."));
    });
    return det;
  }
  var progressNodes = {};                                 // F50: job -> the progress line on screen, so a poll can change its text without drawing the view again
  function progressSig(m) {                               // everything that makes the view different except the live numbers (progress lines, cost, time left)
    try {
      return JSON.stringify([m.state, m.busy, m.can_take_turn, m.conversation, (m.topic_steps || []).map(function (st) { return [st.job, st.kind, st.state, st.act, st.text, st.sha12, st.writer, st.issue, !!st.progress]; })]);
    } catch (e) { return null; }
  }
  function updateProgress(m) {                            // true when every progress line on the new data has its node and was changed in place
    var ok = true;
    (m.topic_steps || []).forEach(function (st) {
      if (!st.progress) { return; }
      var node = progressNodes[st.job];
      if (!node) { ok = false; return; }
      clear(node);
      node.appendChild(document.createTextNode(String(st.progress.line)));
    });
    return ok;
  }
  function anyProgress(m) { return (m.topic_steps || []).some(function (st) { return !!st.progress; }); }
  var STEP_LABEL = { issue_start: "Start the code job", job_approve: "Send the draft to the agent", patch_read_run: "Read the patch with two models" };
  var replyNodes = {};                                    // F50: job|state|act -> its reply box, re-attached at a redraw so what was typed stays
  function issueReplyBox(job, extra, action, opts) {     // action: issue_reply (the issue writer) or prd_reply (the PRD writer); the body is the job and the typed message, nothing else                          // F48: the reply to the issue writer, inside the topic; it only asks for the card of `issue_reply` (a typed message), the card is confirmed as before
    var box = el("div", "nav");                           // opts (F71, the PRD room): {label (a line or a list of lines), placeholder, aria, button}; then box.prefill(n) may start an empty box with "Issue n: " (n an integer, never model text)
    if (opts && opts.label) { [].concat(opts.label).forEach(function (t) { box.appendChild(el("p", "note", t)); }); }
    var ta = el("textarea", "reply");
    ta.rows = 3;
    ta.placeholder = (opts && opts.placeholder) || "Answer or correct the writer";
    ta.setAttribute("aria-label", (opts && opts.aria) || "Reply to the issue writer");
    var b = el("button", null, (opts && opts.button) || "Prepare reply");
    b.type = "button";
    b.disabled = true;
    var check = function () { var t = ta.value.trim(); b.disabled = t.length === 0 || (!!opts && /^Issue \d+:$/.test(t)); };      // F71: a prefix alone is never prepared
    ta.addEventListener("input", check);
    if (opts) {
      box.prefill = function (n) {
        if (typeof n !== "number" || !Number.isInteger(n) || n < 1) { return; }
        if (ta.value.trim() === "") { ta.value = "Issue " + n + ": "; }
        check();
      };
    }
    b.addEventListener("click", function () { if (!b.disabled) { prepare({ action: action === "prd_reply" ? "prd_reply" : "issue_reply", job: job, message: ta.value }); } });
    var line = el("div", "actions");
    line.appendChild(b);
    (Array.isArray(extra) ? extra : (extra ? [extra] : [])).forEach(function (x) { line.appendChild(x); });      // F49: the step's own button sits beside "Prepare reply"
    box.appendChild(ta);
    box.appendChild(line);
    return box;
  }
  var acceptPanels = {};                                  // F60: PRD job -> its accept panel, kept at a redraw so a tick or a reason that was typed stays
  function acceptResult(c, r) {                           // the server's own words about where the three commands got to: fixed sentences, the reason as text
    var steps = [["accepted", "The plan was accepted."], ["released", "The queue's money was released."], ["started", "The drafter of issue 1 started (a few minutes)."]];
    steps.forEach(function (x) { c.appendChild(el("p", "note", (r[x[0]] === true ? "Done: " : "Not done: ") + x[1])); });
    if (r.stopped_at) { c.appendChild(el("p", "note banner", "It stopped at the \"" + String(r.stopped_at) + "\" command" + (r.why ? ": " + String(r.why) : "") + ". Press the button again to continue from there.")); }
  }
  function buildAcceptPanel(panel, job, acc) {            // acc: the server's `accept` state; the page sends the job, what was ticked or typed and the auto-next choice, nothing else
    clear(panel);
    if (acc && acc.action === "examples_read_run") {        // SPEC_CHAT_EXAMPLES_READ 5: the numbers have no two agreeing readings yet: the button prepares the card with the money
      panel.appendChild(el("p", "note", String(acc.why || "")));
      var rbtn = el("button", "go", "Prepare the number readers");
      rbtn.type = "button";
      rbtn.addEventListener("click", function () { prepare({ action: "examples_read_run", job: job }); });
      panel.appendChild(rbtn);
      return;
    }
    if (acc && acc.action === "examples_accept") {          // the readers' concerns that qualify: the person ticks the items, ticks that they read the concerns, and writes their own reason
      panel.appendChild(el("p", "note", String(acc.why || "")));
      panel.appendChild(el("p", "note", "The two readers (models, not people) found concerns. Read their notes on the plan above, then accept them in your own words, or change the issues instead."));
      var boxes = [];
      (acc.items || []).forEach(function (n) {
        var il = el("label", "small");
        var ib = el("input", "accept-in");
        ib.type = "checkbox";
        ib.checked = true;
        ib.defaultChecked = true;
        ib.value = String(n);
        boxes.push(ib);
        il.appendChild(ib);
        il.appendChild(document.createTextNode(" Accept the concerns of issue " + String(n)));
        panel.appendChild(il);
      });
      var rl = el("label", "small");
      var rtick = el("input", "accept-in");
      rtick.type = "checkbox";
      rl.appendChild(rtick);
      rl.appendChild(document.createTextNode(" I read the concerns of the issues I ticked."));          // page side only: the server cannot see this tick, the card says so
      panel.appendChild(rl);
      var rwhy = el("input", "reason accept-in");
      rwhy.type = "text";
      rwhy.maxLength = 500;
      rwhy.autocomplete = "off";
      rwhy.placeholder = "Your reason, in your own words (10 to 500 characters)";
      rwhy.setAttribute("aria-label", "Reason");
      panel.appendChild(rwhy);
      var rgo = el("button", "go", "Prepare the card");
      rgo.type = "button";
      var picked = function () { return boxes.filter(function (b) { return b.checked; }).map(function (b) { return b.value; }); };
      var rready = function () { rgo.disabled = !rtick.checked || rwhy.value.trim().length < 10 || picked().length === 0; };
      rtick.addEventListener("change", rready);
      rwhy.addEventListener("input", rready);
      boxes.forEach(function (b) { b.addEventListener("change", rready); });
      rready();
      rgo.addEventListener("click", function () {
        if (rgo.disabled) { return; }
        prepare({ action: "examples_accept", job: job, items: picked().join(","), reason: rwhy.value.trim() });
      });
      panel.appendChild(rgo);
      return;
    }
    if (!acc || acc.action !== "plan_accept") { panel.appendChild(el("p", "note", (acc && acc.why) || "The plan cannot be accepted now.")); return; }
    var stage = acc.stage || [];
    panel.appendChild(el("p", "note", "This will: " + (stage.indexOf("plan") >= 0 ? "accept the plan, " : "") + "release the queue's money, start the drafter of issue 1. You see all of it on the next card before anything runs."));
    var needs = acc.needs || [], ackItems = acc.ack_items || [], tick = null, why = null;
    if (needs.indexOf("ack") >= 0) {
      var lab = el("label", "small");
      tick = el("input", "accept-in");
      tick.type = "checkbox";
      lab.appendChild(tick);
      lab.appendChild(document.createTextNode(" I accept: issue " + ackItems.join(", ") + " has no example of new behaviour, so the machine cannot check its numbers."));
      panel.appendChild(lab);
    }
    if (needs.indexOf("reason") >= 0) {
      why = el("input", "reason accept-in");
      why.type = "text";
      why.maxLength = 500;
      why.autocomplete = "off";
      why.placeholder = "Your reason for what the flags above ask (10 to 500 characters)";
      why.setAttribute("aria-label", "Reason");
      panel.appendChild(why);
    }
    var autoLab = el("label", "small");
    var auto = el("input", "accept-in");
    auto.type = "checkbox";
    auto.checked = true;
    auto.defaultChecked = true;
    autoLab.appendChild(auto);
    autoLab.appendChild(document.createTextNode(" Start the next issue by itself after each install I confirm here. I still decide on every draft."));
    panel.appendChild(autoLab);
    var go = el("button", "go", "Prepare the card");
    go.type = "button";
    var ready = function () { go.disabled = (tick !== null && !tick.checked) || (why !== null && why.value.trim().length < 10); };
    if (tick) { tick.addEventListener("change", ready); }
    if (why) { why.addEventListener("input", ready); }
    ready();
    go.addEventListener("click", function () {
      if (go.disabled) { return; }
      var body = { action: "plan_accept", job: job, auto_next: auto.checked ? "1" : "0" };
      if (tick) { body.ack = ackItems.join(","); }
      if (why) { body.reason = why.value.trim(); }
      prepare(body);
    });
    panel.appendChild(go);
  }
  function acceptButton(job, label) {                     // F71: the PRD room's Setujui PRD (it was the topic's accept button, F60): asks the server whether the three commands may run now (the same builders and the daily cap), then shows what it needs
    var b = el("button", "go", label);
    b.type = "button";
    b.addEventListener("click", function () {
      var panel = acceptPanels[job];
      if (panel && panel.parentNode) { panel.parentNode.removeChild(panel); delete acceptPanels[job]; return; }
      panel = el("div", "nav accept-panel");
      panel.appendChild(el("p", "note", "Checking..."));
      acceptPanels[job] = panel;
      var line = b.parentNode;
      if (line && line.parentNode) { line.parentNode.insertBefore(panel, line.nextSibling); }
      get(SUMMARY_ROUTE.prd + encodeURIComponent(job)).then(function (d) { buildAcceptPanel(panel, job, d && d.accept); }).catch(function () { clear(panel); panel.appendChild(el("p", "note", "The plan could not be read. Try again.")); });
    });
    return b;
  }
  var PRD_ASK = "\n\nPermintaan PRD (tulis di sini apa yang harus diubah dan kenapa): ";
  function preadPrdText(d, rp) {                          // F80: the fill-in of the PRD form from a finished reading: the question, the reader's summary (or its answer), then a line for the person's own request (H38: a reading alone is no work request); cut to the server's PRD limit by code points, the request line kept
    var sum = typeof rp.summary === "string" && rp.summary !== "";
    var head = Array.from("Pertanyaan ke proyek: " + d.question + "\n\n" + (sum ? "Ringkasan pembaca" : "Jawaban pembaca") + " (tulisan model, belum dicek manusia):\n");
    var tail = Array.from(PRD_ASK);
    var body = Array.from(sum ? rp.summary : rp.answer).slice(0, Math.max(0, PRD_FILL_MAX - head.length - tail.length));
    return head.concat(body, tail).slice(0, PRD_FILL_MAX).join("");
  }
  function preadPrdButton(d) {                            // F80 (Atha 2026-12-12, moved here from the project question screen): only a fill-in of the PRD form; nothing is sent, nothing starts, no source is recorded; the server's prd_ok decides whether it shows
    var rp = d && d.report;
    if (!d || d.prd_ok !== true || !rp || rp.withheld || typeof rp.answer !== "string" || rp.answer === "") { return null; }
    var b = el("button", null, "Jadikan bahan PRD");
    b.type = "button";
    b.addEventListener("click", function () {
      var text = preadPrdText(d, rp);
      setMode("prd");
      clear(repoSel);                                     // the PRD list arrives later; until then the select holds the reading's repo, and the list keeps it (loadIssues keeps the chosen value)
      var o = el("option", null, d.repo);
      o.value = d.repo;
      repoSel.appendChild(o);
      repoSel.value = d.repo;
      message.value = text;
      grow();
      var back = el("button", null, "Kembali ke chat foreman");
      back.type = "button";
      back.addEventListener("click", function () { setMode("manager"); });
      stream.appendChild(back);
      showNote("Diisi dari jawaban pembaca proyek " + d.id + ". Ini bacaan model, bukan bukti. Tulis permintaanmu di baris terakhir, ubah bila perlu, lalu tekan Prepare.");
    });
    return b;
  }
  var inlineReads = {};                                   // a finished reading never changes: its view is fetched once per page load
  function preadInline(row, st) {                         // 2026-12-09 (Atha: "jawaban langsung di chat, ga perlu buka dulu"): the answer of a finished reading is drawn under its step, as text, labelled
    var box = el("div", "ans");
    row.appendChild(box);
    function full(d) {
      var fr = el("div", "actions");
      var pb = preadPrdButton(d);
      if (pb) { fr.appendChild(pb); }
      var fb = el("button", null, "Buka layar penuh");
      fb.type = "button";
      fb.addEventListener("click", function () { setMode("project"); showPread(st.job); });
      fr.appendChild(fb);
      box.appendChild(fr);
    }
    function draw(d) {
      var rp = d && d.report;
      if (!rp) { box.appendChild(el("p", "note", "Jawabannya belum bisa ditampilkan di sini.")); full(); return; }
      box.appendChild(el("p", "note", d.banner));
      if (rp.withheld) { box.appendChild(el("p", "note", rp.withheld)); full(); return; }
      if (rp.summary) {                                     // Atha 2026-12-09: the reader's own chat-style summary leads; the code checked that it names every numbered point of the answer
        var sp = el("p", "say");
        sp.appendChild(who("model", "ringkasan pembaca (tulisan model; kutipan diperiksa mesin)"));
        box.appendChild(sp);
        formatText(box, rp.summary, "say");
        if (rp.summary_missing && rp.summary_missing.length) { box.appendChild(el("p", "small", "Ringkasan ini mungkin melewatkan: " + rp.summary_missing.join(", ") + ". Jawaban lengkap ada di lipatan.")); }
        if (rp.answer) {
          var fa = el("details", "more");
          fa.appendChild(el("summary", null, "Jawaban lengkap pembaca"));
          formatText(fa, rp.answer, "say");
          box.appendChild(fa);
        }
      } else if (rp.answer) {
        var lp = el("p", "say");
        lp.appendChild(who("model", "jawaban pembaca (tulisan model; bukan bukti)"));
        box.appendChild(lp);
        formatText(box, rp.answer, "say");                  // paragraphs, lists and bold laid out as the foreman's replies are; every character stays a text node
      }
      var fs = rp.findings || [];
      if (rp.salvaged) { box.appendChild(el("p", "small", "Kiriman terakhir pembaca tidak terpakai; ini laporan dari kiriman ke-" + rp.salvaged + ".")); }
      if (fs.length) {
        var ev = el("details", "more");
        ev.appendChild(el("summary", null, "Bukti: " + fs.length + " kutipan, tiap kutipan diperiksa mesin" + (rp.dropped ? " (" + rp.dropped + " dibuang: tidak ditemukan di berkas)" : "")));
        fs.forEach(function (f) {
          var det = el("details", "more");
          det.appendChild(el("summary", "mono", f.file + " (" + preadLines(f.start_line, f.end_line) + ")"));
          det.appendChild(el("pre", "report", f.quote));
          if (f.note) { det.appendChild(el("p", "note", "Catatan model: " + f.note)); }
          ev.appendChild(det);
        });
        box.appendChild(ev);
      }
      if ((rp.unknown || []).length) {
        var un = el("details", "more");
        un.appendChild(el("summary", null, "Yang belum terjawab oleh kode: " + rp.unknown.length));
        rp.unknown.forEach(function (u) { say(un, "model", "belum diketahui (tulisan model)", u, "say"); });
        box.appendChild(un);
      }
      full(d);
    }
    if (inlineReads[st.job]) { draw(inlineReads[st.job]); return; }
    get("/api/pread/" + encodeURIComponent(st.job)).then(function (d) { if (d && d.report) { inlineReads[st.job] = d; } draw(d); }).catch(function () { box.appendChild(el("p", "note", "Jawabannya belum bisa dibaca.")); full(); });
  }
  function openRoomButton(id) {                           // F74: a PRD step opens its PRD room in one tap (the room is one read-only GET; no foreman route, no new body)
    var b = el("button", null, "Buka Ruang PRD");
    b.type = "button";
    b.addEventListener("click", function () { setMode("cards"); showRoom(id); });
    return b;
  }
  function stepRoomHint(st, hasQueue) {                      // F71 (Rev 1 R6): one line beside "Buka Ruang PRD" saying what waits there; the page's own fixed words
    if (st.writer && (st.writer.questions || []).length && !(st.kind === "prd" && hasQueue[st.job])) { return "Penulis PRD bertanya, jawab di Ruang PRD."; }      // with a queue the room has no box to answer in
    if (st.kind === "prd" && st.state === "WRITE_FAILED") { return "Penulis PRD gagal menulis; balas di Ruang PRD untuk mencoba lagi."; }
    if (st.kind === "prd" && st.act === "plan") { return "Setujui atau minta ubah di Ruang PRD."; }
    if (st.kind === "queue" && st.act === "plan") { return "Setujui di Ruang PRD."; }
    if (st.kind === "prd" && st.writer && st.writer.can_reply && !hasQueue[st.job]) { return "Jawab atau minta ubah di Ruang PRD."; }
    return null;
  }
  function topicStepsBox(items, banner) {                 // SPEC_FOREMAN_STEPS D1 and F48: the steps of this topic in one box, oldest chain first (the fallback place, and a test entry)
    return stepsGroupBox(topicStepGroups(items).reverse(), "Steps of this topic", banner);
  }
  function stepsGroupBox(groups, heading, banner) {       // a box of chains, in the order given; a chain whose queue is DONE is folded (F62)
    var box = el("div", "nextsteps");
    if (heading) { box.appendChild(el("h3", null, heading)); }
    if (banner) { box.appendChild(el("p", "note banner", banner)); }
    var fin = groups.filter(function (g) { return g.done; }), live = groups.filter(function (g) { return !g.done; });
    if (fin.length) {
      var fd = el("details", "more finished");
      fd.appendChild(el("summary", null, "Finished (" + fin.length + ")"));
      fin.forEach(function (g) { g.rows.forEach(function (r) { fd.appendChild(r); }); });
      box.appendChild(fd);
    }
    live.forEach(function (g) { g.rows.forEach(function (r) { box.appendChild(r); }); });
    return box;
  }
  function topicStepGroups(items) {                       // the steps drawn as rows, cut into chains: [{chain, source, done, rows}], in the server's order (newest chain first)
    var instJob = pickInstall(items);
    progressNodes = {};
    var keepReply = {};
    var hasQueue = {};                                     // F71: a PRD with a queue step in the list (its reply would be refused while the queue is open)
    items.forEach(function (q) { if (q.kind === "queue" && q.prd) { hasQueue[q.prd] = true; } });
    var gOf = [], gi = -1, doneG = {}, groups = [];       // the server sends one chain per started job (a PRD with its queues and their issues; an issue or its code job; a reading), newest first; `chain` names it
    items.forEach(function (s0, i) {                       // a new chain at every step that is not a queue or a queue's issue, or whose chain id changes (before: only a PRD began one, so a reading or an issue was put in the PRD's group)
      var prev = i > 0 ? items[i - 1] : null;
      if (!prev || (s0.chain ? s0.chain !== prev.chain : (s0.kind !== "queue" && s0.kind !== "item"))) { gi++; groups[gi] = { chain: s0.chain || s0.job, source: s0.source || null, done: false, rows: [] }; }
      gOf[i] = gi;
      if (s0.kind === "queue" && s0.state === "DONE") { doneG[gi] = true; groups[gi].done = true; }
    });
    items.forEach(function (st, idx) {
      var row = el("div", "step");
      row.appendChild(el("p", "step-title", st.kind === "code" ? "Code job" : st.kind === "prd" ? "PRD writer" : st.kind === "queue" ? "Queue" : st.kind === "item" ? "Queue issue " + (typeof st.n === "number" ? st.n : "") : st.kind === "project_research" ? "Project question" + (st.repo ? " · " + st.repo : "") : "Issue writer"));        // F49: who it is; the model's words below carry no label of their own
      row.appendChild(el("p", "note", st.text));
      if (st.kind === "project_research" && st.title) { row.appendChild(el("p", "note", st.title)); }
      if (st.open === "project") { preadInline(row, st); }          // a finished reading: its answer is drawn right here (before 2026-12-09 a button opened the Project question view)
      if (st.progress) { var pl = el("p", "progress", String(st.progress.line)); progressNodes[st.job] = pl; row.appendChild(pl); }          // F50: what the run is doing now
      if (st.writer) {
        if (st.writer.say) { formatText(row, st.writer.say, "say"); }
        (st.writer.questions || []).forEach(function (q) { formatText(row, q, "say"); });
      }
      var goBtn = null;
      if (STEP_BODY[st.act]) { goBtn = el("button", "go", STEP_LABEL[st.act]); goBtn.type = "button"; goBtn.addEventListener("click", function () { showStepCard(st); }); }
      if (st.kind !== "prd" && st.writer && st.writer.can_reply && !doneG[gOf[idx]]) {          // F71: the PRD writer is answered and its plan accepted in the PRD room; here only the issue writer keeps its box
        var rk = st.job + "|" + st.state + "|" + st.act;
        keepReply[rk] = true;
        if (!replyNodes[rk]) { replyNodes[rk] = issueReplyBox(st.job, [goBtn].filter(Boolean), "issue_reply"); }
        row.appendChild(replyNodes[rk]);
      }
      else if (goBtn) { var arow = el("div", "actions"); arow.appendChild(goBtn); row.appendChild(arow); }
      if ((st.next === "queue_step" || st.next === "draft_approve") && typeof st.next_n === "number" && !doneG[gOf[idx]]) {          // F65: the queue card's one button, here; the body is the queue id and nothing else, the card that comes is the queue card's own
        var nb = el("button", "go", st.next === "queue_step" ? "Start issue " + st.next_n : "Accept draft of issue " + st.next_n);
        nb.type = "button";
        nb.addEventListener("click", function () { prepare({ action: st.next, queue: st.kind === "queue" ? st.job : st.queue }); });
        var nrow = el("div", "actions");
        nrow.appendChild(nb);
        row.appendChild(nrow);
      }
      var roomId = st.kind === "prd" ? st.job : (st.kind === "queue" && st.act === "plan" && st.prd) ? st.prd : null;        // F74, F71: the PRD step, and a queue step that still waits for the plan, open the PRD room (accept and answer are there)
      if (st.act === "queue" && !doneG[gOf[idx]]) {         // F54, first stage: the queue's forms are the Queue view's own; the step opens that card (the card's buttons are unchanged)
        var lk = el("button", null, "Open the queue card");
        lk.type = "button";
        lk.addEventListener("click", function () { setMode("cards"); showCard("queue", st.job); });
        var lrow = el("div", "actions");
        lrow.appendChild(lk);
        row.appendChild(lrow);
      }
      if (roomId) {
        var rrow = el("div", "actions");
        rrow.appendChild(openRoomButton(roomId));
        var hint = stepRoomHint(st, hasQueue);
        if (hint) { rrow.appendChild(el("span", "note", hint)); }
        row.appendChild(rrow);
      }
      if (st.act === "install") {
        if (st.job === instJob) { row.appendChild(installBox(st)); }
        else { var ib = el("button", null, "Show the install card"); ib.type = "button"; ib.addEventListener("click", function () { installWanted = st.job; dropInstall(); renderManager(); }); row.appendChild(ib); }
      }
      var det = el("details", "more");
      det.appendChild(el("summary", null, "Details"));
      det.appendChild(el("p", "small", (st.kind === "code" ? "Code job " : "Issue job ") + st.job + " · " + st.state + (typeof st.usd === "number" ? " · cost so far " + usd(st.usd) : "")));
      row.appendChild(det);
      groups[gOf[idx]].rows.push(row);
    });
    Object.keys(replyNodes).forEach(function (k) { if (!keepReply[k]) { delete replyNodes[k]; } });      // a reply box of a step that is gone or has moved on is let go
    return groups;
  }
  function placeSteps(d, groups) {                        // where each chain is drawn: under the foreman turn whose proposal started it, so the chat reads in the order things happened
    var turns = {}, under = {}, early = [], late = [];
    (d.conversation || []).forEach(function (e) { if (e.from === "manager" && typeof e.n === "number") { turns[e.n] = true; } });
    groups.forEach(function (g) {                         // `groups` oldest first
      var src = g.source;
      if (src && src.session === d.job && typeof src.turn === "number" && turns[src.turn]) { (under[src.turn] = under[src.turn] || []).push(g); }
      else if (src && typeof src.session === "string" && src.session !== d.job) { early.push(g); }      // started in an earlier session of the topic: before this session's turns
      else { late.push(g); }                              // no turn to hang it on: after the conversation, as before
    });
    return { under: under, early: early, late: late };
  }
  function stepsAfterRender(items) {                      // the banner and the one automatic card; only while the tab is visible and nothing else is on screen
    var banner = null, first = null;
    items.forEach(function (st) {
      var was = stepStates[st.job];
      if (was !== undefined && was !== st.state && st.act) { banner = "A step is waiting for you: " + st.text; }
      else if (was !== undefined && was !== st.state && st.open === "project") { banner = "Pembacaan selesai: jawabannya ada di bawah pertanyaannya."; }
      stepStates[st.job] = st.state;
      if (!first && st.act && STEP_BODY[st.act] && STEP_BODY[st.act](st)) { first = st; }
    });
    var waiting = items.some(function (st) { return st.act; });
    try { document.title = waiting ? "(!) Argus" : "Argus"; } catch (e) { }
    return { banner: banner, first: first };
  }
  function nextStepsBox(items) {                        // P4: what the jobs this session started are doing; the harness's sentences, not the foreman's. A button only moves you to the place.
    var b = el("div", "proposal");
    b.appendChild(el("h3", null, "Next steps (from the harness, not the foreman)"));
    items.forEach(function (n) {
      var p = el("p", "fact");
      p.appendChild(el("b", null, (n.kind === "prd" ? "PRD" : n.kind === "project_research" ? "Project question" : "Research") + " · " + n.state + (typeof n.usd === "number" ? " · " + usd(n.usd) : "") + ": "));
      p.appendChild(document.createTextNode(String(n.text)));
      b.appendChild(p);
      if (n.hint === "research") {
        var r = el("button", null, "Open the report");
        r.type = "button";
        r.addEventListener("click", function () { setMode("research"); showResearch(n.job); });
        var ra = el("div", "actions");
        ra.appendChild(r);
        b.appendChild(ra);
      } else if (n.hint === "queue") {
        var q = el("button", null, "Open the Queue tab");
        q.type = "button";
        q.addEventListener("click", function () { setMode("cards"); });
        var qa = el("div", "actions");
        qa.appendChild(q);
        b.appendChild(qa);
      }
    });
    return b;
  }
  function continueCard(d) {                          // SPEC_FOREMAN_TOPICS C2: the card of mockup screen 3; Prepare asks the server for the card, it builds nothing itself
    var card = el("div", "proposal");
    card.appendChild(el("h3", null, "Continue this topic?"));
    card.appendChild(el("p", "note", "The last session has ended. Your messages and the steps of this topic are kept. Confirming opens a new foreman session in the same topic, with the summary and the last turns of this one carried over as data."));
    card.appendChild(act("Continue topic", function () { return { action: "manager_new", topic: d.topic.id }; }, "go"));
    return card;
  }
  function newTopicCard() {                           // a new topic: a title of your own (optional); one confirmation opens its first session
    var card = el("div", "proposal");
    card.appendChild(el("h3", null, "New topic"));
    var t = el("input", "reason");
    t.type = "text";
    t.maxLength = 60;
    t.autocomplete = "off";
    t.placeholder = "Topic title (optional)";
    t.setAttribute("aria-label", "Topic title");
    card.appendChild(t);
    var b = el("button", "go", "Prepare");
    b.type = "button";
    b.addEventListener("click", function () { var v = t.value.trim(); prepare(v ? { action: "manager_new", title: v } : { action: "manager_new" }); });
    card.appendChild(b);
    return card;
  }
  function renderManager() {
    clear(stream);
    var d = mgr.data;
    var c = el("article", "card flat");                 // no card around the talk: text on the page, so the chat is longer
    c.appendChild(el("h2", null, d && d.topic && d.topic.title ? String(d.topic.title) : "Foreman"));
    if (!mgr.job || !d) {
      c.appendChild(el("p", "note", mgr.expect > 0 ? "The session is starting." : "Think an idea through with the foreman, a model. It can propose research or a PRD, but it starts nothing: you prepare, read and confirm. One confirmation covers the whole session, up to its limit."));
      if (mgr.expect <= 0) { c.appendChild(newTopicCard()); }
      stream.appendChild(c);
      return;
    }
    var row = el("div", "row");
    row.appendChild(el("span", "state " + stateClass(d.state), d.state));
    row.appendChild(el("span", null, "left " + (typeof d.max_usd === "number" && typeof d.spent_usd === "number" ? usd(Math.max(0, d.max_usd - d.spent_usd)) + " of " + usd(d.max_usd) : "unknown")));
    row.appendChild(el("span", null, "time left " + timeLeft(d.expires_in_s)));
    if (d.topic && Array.isArray(d.topic.sessions) && d.topic.sessions.length > 1) { row.appendChild(el("span", null, d.topic.sessions.length + " sessions")); }
    c.appendChild(row);
    if (d.busy) { c.appendChild(el("p", "note", "The foreman is answering.")); }
    var auto = null, banner = null;
    var place = { under: {}, early: [], late: [] }, waitingN = 0, stepJobs = {};
    if (Array.isArray(d.topic_steps) && d.topic_steps.length) {
      var sa = stepsAfterRender(d.topic_steps);
      place = placeSteps(d, topicStepGroups(d.topic_steps).reverse());      // each chain under the turn that started it (D5 drew them all after the whole conversation, so later talk came above earlier jobs)
      banner = sa.banner;
      auto = sa.first;
      waitingN = d.topic_steps.filter(function (st) { return st.act; }).length;
      d.topic_steps.forEach(function (st) { stepJobs[st.job] = true; });
    }
    var nextUnder = {}, nextTop = [];                     // P4's harness lines: a job that is also a step is shown once, as the step; the rest under the turn that started it, else at the top as before
    (Array.isArray(d.next_steps) ? d.next_steps : []).forEach(function (ns) {
      if (stepJobs[ns.job] && ns.state !== "REFUSED") { return; }
      var at = (d.conversation || []).filter(function (e) { return e.from === "manager" && e.used && e.used.job === ns.job; })[0];
      if (at) { (nextUnder[at.n] = nextUnder[at.n] || []).push(ns); } else { nextTop.push(ns); }
    });
    if (nextTop.length) { c.appendChild(nextStepsBox(nextTop)); }
    if (waitingN) { row.appendChild(el("span", "state warn", waitingN + (waitingN === 1 ? " step waits for you" : " steps wait for you"))); }
    var turns = (d.conversation || []).filter(function (e) { return e.from === "human"; }).length;
    var over = d.can_take_turn === false;               // the server's own answer (one rule for the chat, the CLI and this page): a refused turn (mgr.stuck) is only a note, a new session would be refused for the same cause
    if (!(d.conversation || []).length) { c.appendChild(el("p", "muted", "Say something below.")); }
    var earlyDone = false;
    function drawEarly() { if (!earlyDone) { earlyDone = true; if (place.early.length) { c.appendChild(stepsGroupBox(place.early, "Steps from the earlier sessions", null)); } } }
    (d.conversation || []).forEach(function (e) {
      if (e.from !== "summary") { drawEarly(); }          // the earlier sessions' steps come after the carried summary, before this session's first turn
      if (e.from === "human") { c.appendChild(el("p", "msg human mine", e.text)); return; }          // your turn: a bubble on the right; the foreman answers on the left, with its label
      if (e.from === "summary") {                       // SPEC_FOREMAN_MEMORY: older turns folded by the code into a summary the model wrote: text in a closed fold, never a foreman turn, never a proposal
        var fold = el("details", "fold");
        fold.appendChild(el("summary", null, e.carried ? "Carried over from the earlier session (by a model and by you)" : "Summary so far (written by a model, used as data)"));
        fold.appendChild(el("p", "note", String(e.text)));
        c.appendChild(fold);
        return;
      }
      formatText(c, e.say, "say foreman");                          // the card is titled "Foreman"; F49: laid out as paragraphs and lists, every character still a text node. Proposals keep their own labels
      if (e.error) { c.appendChild(el("p", "note", "This turn failed: " + e.error)); }
      if (e.propose) { c.appendChild(proposalBox(e)); }
      if (nextUnder[e.n]) { c.appendChild(nextStepsBox(nextUnder[e.n])); }
      if (place.under[e.n]) { c.appendChild(stepsGroupBox(place.under[e.n], null, null)); }          // the job this turn started, right under it
    });
    drawEarly();
    if (place.late.length) { c.appendChild(stepsGroupBox(place.late, "Steps of this topic", banner)); }
    else if (banner) { c.appendChild(el("p", "note banner", banner)); }          // the banner stays at the end, where the person is reading
    if (mgr.stuck && !over) { c.appendChild(el("p", "note", "The last turn was refused (the capability sheet, the key or the configuration). Starting another session would be refused for the same cause.")); }
    if (d.can_take_turn === null || d.can_take_turn === undefined) { c.appendChild(el("p", "note", "The page cannot tell whether this session can take another turn.")); }
    if (over && !d.busy) { c.appendChild(continueCard(d)); }                          // the topic stays: one confirmation opens a new session in it, with the earlier one carried over
    stream.appendChild(c);
    if (auto && mode === "manager" && !document.hidden && !stepSeen[stepKey(auto)] && !cardOnScreen() && !busy) { showStepCard(auto); }
    var lastE = (d.conversation || [])[(d.conversation || []).length - 1];       // F48: the newest proposal (and only that one, and only while it is the last thing said) gets its card by itself, once
    var pbody = lastE && lastE.from === "manager" && !lastE.used && !lastE.evidence && lastE.propose && lastE.propose.route === "research" ? proposalBody(lastE) : null;       // F56: a writer starts by the tap on Start; only research still gets its card by itself
    if (pbody && mode === "manager" && !document.hidden && !proposalSeen[mgr.job + ":" + lastE.n] && !cardOnScreen() && !busy && !d.busy) { proposalSeen[mgr.job + ":" + lastE.n] = true; prepare(pbody); }       // the card of the first waiting step, once per state, only while the tab is shown
  }
  function pollManager() {                              // after a turn is sent: read the session every 2 s until the answer is in, or 2 minutes
    var answered = (mgr.data && mgr.data.conversation ? mgr.data.conversation : []).some(function (e) { return e.from === "manager" && e.n >= mgr.before; });       // a turn adds two entries, or three after a summary: wait for the foreman's own
    mgr.left--;
    if (mgr.left <= 0 || (mgr.data && !mgr.data.busy && answered)) { mgr.timer = null; return; }
    loadManager();
    mgr.timer = setTimeout(pollManager, 2000);
  }
  function typedYes(text) {                              // SPEC_FOREMAN_AUTO_READ B: "ya" while the newest foreman entry holds an unused reading proposal starts it like the Start tap; it is not sent to the foreman
    if (!isAffirmation(text) || !mgr.data || mgr.data.state !== "OPEN") { return false; }
    var n = newestEntry();
    if (!n || n.from !== "manager" || n.used || !n.propose || n.propose.route !== "read" || !n.propose.repo) { return false; }
    var st = autoState[autoKey(n)];
    if (st && st.started) { return false; }
    if (st) { st.cancelled = true; if (st.timer) { clearInterval(st.timer); st.timer = null; } }          // the typed word replaces the countdown: never both
    var pb = proposalBody(n, {});                          // `over` given: no `auto` in the body, the ordinary one-tap path (a card that needs a Confirm stays a card)
    if (!pb) { return false; }
    message.value = "";
    grow();
    prepare(pb, { oneTap: true });
    return true;
  }
  function sendTurn() {
    var text = message.value;
    if (typedYes(text)) { return; }
    if (!mgr.job || !mgr.data || mgr.data.state !== "OPEN") { showNote("There is no open foreman session: prepare one first."); return; }
    if (mgr.data.busy || mgr.timer || mgr.sending) { showNote("The foreman is still answering."); return; }
    if (!text.trim()) { return; }
    var job = mgr.job, epoch = mgr.epoch;
    mgr.sending = true;
    mgr.before = (mgr.data.conversation || []).length;
    post("/api/manager/turn", { session: job, message: text }).then(function () {
      mgr.sending = false;
      if (mode !== "manager" || epoch !== mgr.epoch) { return; }        // the person moved on while it was sent: nothing is drawn, the box is theirs
      message.value = "";
      grow();
      mgr.left = 60;
      pollManager();
    }).catch(function (e) {
      mgr.sending = false;
      if (mode !== "manager" || epoch !== mgr.epoch) { return; }
      if (e.answered) { mgr.stuck = true; renderManager(); }            // refused: expired, used up or busy; the card then offers a new session
      showNote("Could not send: " + e.message);
    });
  }
  issueForm.hidden = false;                           // the page opens in the Chat tab: the box is there from the start
  setChrome();
  formState();
  loadIssues();                                       // the repositories the box offers
  var deep = /^\/jobs\/(j[0-9]{8}_[0-9]{6}_[0-9a-f]{4})$/.exec(location.pathname);
  if (deep) { setMode("decide"); showDecision(deep[1]); }
  else { setMode("manager"); }                        // the Chat tab opens on the foreman; tapping the Chat tab again shows the job overview
  load();
  setInterval(function () {
    if (document.hidden) { return; }
    load();
    if (mode === "decide" && openDecision === null && !(pending && pending.sent) && !reasonTyped()) { loadDecisions(); }
    if (mode === "cards" && openCard === null) { loadCards(); }
    if (mode === "manager" && !(pending && pending.sent)) { loadManager(); }
    if (mode === "project" && !(pending && pending.sent)) { if (openPread === null) { loadPread(); } else if (preadLive) { showPread(openPread); } }
    if (mode === "research" && !(pending && pending.sent)) { if (openResearch === null) { loadResearch(); } else if (researchLive) { showResearch(openResearch); } }
  }, 30000);
})();
