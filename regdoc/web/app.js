import { open } from "./stage.js";

const $ = (s) => document.querySelector(s);
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const SRC = { bm25: "Keyword", vector: "Meaning", graph: "Cross-reference", exact: "Named section" };
const MODE_LABEL = { "bm25": "Keyword search only", "vector": "Semantic search only", "hybrid": "Keyword + semantic",
  "hybrid+graph": "Keyword + semantic + cross-references", "hybrid+graph+rerank": "All of the above, reranked" };
let stats = null, scene = null;

async function api(path, opts) {
  const r = await fetch(path, opts);
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(body.detail || `Request failed (${r.status})`);
  return body;
}

async function boot() {
  try {
    stats = await api("/api/stats");
    $("#corpus").textContent = `${stats.documents.map(d => d.title).join(", ")}. Every answer quotes its source, or says there isn't one.`;
    const sel = $("#mode");
    stats.modes.forEach(m => { const o = el("option", null, MODE_LABEL[m] || m); o.value = m; sel.append(o); });
    sel.value = "hybrid+graph+rerank";
  } catch (e) { setStatus(e.message, true); }
  try {
    const s = await api("/api/samples");
    if (s.length) {
      const box = $("#samples"); box.append(el("h2", null, "Try a question"));
      s.slice(0, 5).forEach(q => { const b = el("button", null, q); b.type = "button"; b.onclick = () => { $("#q").value = q; ask(q); }; box.append(b); });
    }
  } catch (_) {}
  try {
    const [map, { build }] = await Promise.all([api("/api/map"), import("./scene.js")]);
    stats.sections = Object.fromEntries(map.map((s) => [s.id, s.doc_id]));
    scene = open($("#stage"), (host) => build(host, map, readSection));
  } catch (e) { console.info("3D scene unavailable:", e.message); $("#stage").hidden = true; }
}

function setStatus(msg, err, busy) { const s = $("#status"); s.textContent = msg || ""; s.className = "status" + (err ? " err" : "") + (busy ? " busy" : ""); }

$("#ask-form").addEventListener("submit", (e) => { e.preventDefault(); ask($("#q").value); });

let asking = 0;  // id of the latest question: a slower, older answer must not overwrite a newer one
async function ask(q) {
  q = q.trim(); if (!q) return;
  const mine = ++asking;
  $("#go").disabled = true; setStatus("Searching the regulations", false, true); $("#reader").hidden = true; scene?.ask();
  try {
    const a = await api("/api/ask", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: q, mode: $("#mode").value }) });
    if (mine !== asking) return;
    render(a); scene?.answer(a);
    setStatus(a.abstained ? "No supporting text found in the indexed regulations."
      : `Answer ready, quoting ${a.citations.length} ${a.citations.length === 1 ? "source" : "sources"}.`);
  } catch (e) { if (mine === asking) { setStatus(e.message, true); scene?.fail(); } }
  finally { if (mine === asking) $("#go").disabled = false; }
}

function render(a) {
  $("#result").hidden = false;
  const ans = $("#answer"); ans.replaceChildren();
  const byN = Object.fromEntries(a.citations.map(c => [c.n, c]));
  if (a.abstained) {
    ans.append(el("div", "stamp", "No supporting text found"));
    const p = el("p", "nearest", "The indexed regulations don't answer this. ");
    const near = [...new Map(a.retrieved.slice(0, 3).map(r => [r.chunk.id, r.chunk])).values()];
    if (near.length) {
      p.append("Closest sections: ");
      near.forEach((c, i) => { const b = el("button", null, c.section); b.type = "button"; b.className = "textual"; b.onclick = () => readSection(c.doc_id, c.sec_id); p.append(b, i < near.length - 1 ? ", " : "."); });
    }
    ans.append(p);
  } else {
    a.answer.split(/(?<=\])\s+/).forEach((part) => {
      const m = part.match(/^(.*?)((?:\s*\[\d+\])+)\s*$/s);
      const para = el("p"), q = el("span", "quote", (m ? m[1] : part).trim()); para.append(q);
      (m ? m[2].match(/\d+/g) : []).forEach(n => {
        const s = el("sup"); const link = el("a", null, n); link.href = "#src-" + n; link.dataset.n = n;
        link.addEventListener("mouseenter", () => hi(n, true)); link.addEventListener("mouseleave", () => hi(n, false));
        link.addEventListener("focus", () => hi(n, true)); link.addEventListener("blur", () => hi(n, false));
        link.setAttribute("aria-label", `Source ${n}`);
        s.append(link); para.append(s);
      });
      ans.append(para);
    });
  }
  renderTrail(a); renderMeters(a); renderSources(a, byN); renderLedger(a);
}

const sectionOf = {}; // citation number -> section, so pointing at a source finds its page in the scene
function hi(n, on) { scene?.point(on ? sectionOf[n] : null); document.querySelectorAll(`[data-n="${n}"], #src-${n}`).forEach(x => x.classList.toggle("on", on)); }

function renderTrail(a) {
  const t = $("#trail"); t.replaceChildren();
  const cited = new Set(a.citations.map(c => c.section.replace("§ ", "")));
  const secs = new Map(a.retrieved.map(p => [p.chunk.sec_id, p.chunk]));
  const hops = [];
  secs.forEach((c, id) => c.refs.forEach(r => { if (secs.has(r) && (cited.has(id) || cited.has(r))) hops.push([c, secs.get(r)]); }));
  t.hidden = !hops.length; if (!hops.length) return;
  t.append(el("h3", null, "Cross-references followed"));
  hops.forEach(([from, to]) => {
    const h = el("span", "hop");
    h.append(el("span", "sec", from.section), el("span", "arrow", "→"), el("span", "sec", to.section));
    h.title = `${from.section} cites ${to.section}`; t.append(h);
  });
}

function renderMeters(a) {
  const m = $("#meters"); m.replaceChildren();
  [["Evidence match", a.evidence_score], ["Answer support", a.abstained ? 0 : a.support]].forEach(([label, v]) => {
    const row = el("div", "meter"); const bar = el("i"); const fill = el("b"); fill.style.width = Math.round(Math.min(1, v) * 100) + "%"; bar.append(fill);
    const o = el("output", null, v.toFixed(2)); row.append(el("span", null, label), bar, o); m.append(row);
  });
}

function renderSources(a, byN) {
  const box = $("#sources"); box.replaceChildren(); box.hidden = !a.citations.length; if (!a.citations.length) return;
  box.append(el("h3", null, "Sources"));
  const chunks = Object.fromEntries(a.retrieved.map(p => [p.chunk.id, p.chunk]));
  a.citations.forEach(c => {
    const ch = chunks[c.chunk_id]; sectionOf[c.n] = c.section.replace("§ ", ""); const s = el("section", "src"); s.id = "src-" + c.n; s.dataset.n = c.n;
    const head = el("div", "src-head"); head.append(el("span", "num", c.n), el("span", "src-title", `${c.section} ${c.heading}`));
    s.append(head, el("div", "src-doc", c.doc_title));
    const txt = el("p", "src-text"); const full = ch ? ch.text : c.quote; const i = full.indexOf(c.quote.slice(0, 60));
    if (i >= 0) { const end = Math.min(full.length, i + c.quote.length); txt.append(full.slice(0, i), Object.assign(el("mark"), { textContent: full.slice(i, end) }), full.slice(end)); }
    else txt.append(Object.assign(el("mark"), { textContent: c.quote }));
    s.append(txt);
    const act = el("div", "src-actions");
    const more = el("button", "textual", "Show full text"); more.type = "button"; more.onclick = () => { txt.classList.toggle("open"); more.textContent = txt.classList.contains("open") ? "Show less" : "Show full text"; };
    act.append(more); s.append(act);
    if (ch && ch.refs.length) s.append(sectionLinks("Cites", ch.refs));
    s.addEventListener("mouseenter", () => hi(c.n, true)); s.addEventListener("mouseleave", () => hi(c.n, false));
    box.append(s);
  });
}

function renderLedger(a) {
  const L = $("#ledger"); L.replaceChildren(); L.append(el("h3", null, "How these passages were found"));
  const lg = el("div", "legend"); Object.entries(SRC).forEach(([k, v]) => { const s = el("span"); s.append(Object.assign(el("i", "s-" + k)), v); lg.append(s); }); L.append(lg);
  const cited = new Set(a.citations.map(c => c.chunk_id));
  const tb = el("table"); const th = el("tr"); ["Rank", "Passage", "Found by", "Score", ""].forEach(h => th.append(el("th", null, h)));
  tb.append(th);
  a.retrieved.forEach((p, i) => {
    const r = el("tr"); r.append(el("td", "r", String(i + 1)));
    const t = el("td"); t.append(`${p.chunk.section} ${p.chunk.heading}`); r.append(t);
    const bar = el("td"); const b = el("div", "bar"); const parts = Object.entries(p.sources).filter(([k]) => SRC[k]); const tot = parts.reduce((s, [, v]) => s + v, 0) || 1;
    parts.forEach(([k, v]) => { const sp = el("span", "s-" + k); sp.style.width = (v / tot * 100) + "%"; sp.title = `${SRC[k]}: ${(v / tot * 100).toFixed(0)}%`; b.append(sp); });
    bar.append(b); r.append(bar, el("td", "r", p.score.toFixed(3)));
    r.append(Object.assign(el("td", "cited"), { textContent: cited.has(p.chunk.id) ? "cited" : "" })); tb.append(r);
  });
  L.append(tb);
  const t = a.timings_ms || {}; L.append(el("p", "timing", `Retrieval ${t.retrieve ?? "?"} ms, answer ${t.answer ?? "?"} ms. Mode: ${a.mode}.`));
}

// A row of section numbers. Those in the index open; the rest point outside these three parts and stay text.
function sectionLinks(lead, ids) {
  const row = el("div", "src-links", lead + " ");
  ids.forEach((id, i) => {
    const known = stats?.sections?.[id];
    if (known) { const b = el("button", "textual", "§ " + id); b.type = "button"; b.onclick = () => readSection(known, id); row.append(b); } else row.append("§ " + id);
    if (i < ids.length - 1) row.append(", ");
  });
  return row;
}

async function readSection(doc, sec) {
  try {
    const s = await api(`/api/section/${encodeURIComponent(doc)}/${encodeURIComponent(sec)}`), box = $("#reader");
    const close = el("button", "textual", "Close"); close.type = "button"; close.onclick = () => { box.hidden = true; $("#q").focus(); };
    const text = el("div", "reader-text"); s.text.split("\n").filter(Boolean).forEach((line) => text.append(el("p", null, line)));
    box.replaceChildren(el("h2", null, `${s.section} ${s.heading}`), el("p", "src-doc", s.doc_title), text);
    if (s.cites.length) box.append(sectionLinks("Cites", s.cites));
    if (s.cited_by.length) box.append(sectionLinks("Cited by", s.cited_by));
    box.append(close); box.hidden = false; box.focus({ preventScroll: true }); box.scrollIntoView({ block: "nearest" }); scene?.open(sec);
  } catch (e) { setStatus(e.message, true); }
}

// ---- views ----
function show(which) {
  document.body.dataset.view = which; $("#view-ask").hidden = which !== "ask"; $("#view-eval").hidden = which !== "eval";
  $("#tab-ask").setAttribute("aria-current", which === "ask" ? "page" : "false"); $("#tab-eval").setAttribute("aria-current", which === "eval" ? "page" : "false");
  if (which === "eval") loadEval();
}
$("#tab-ask").onclick = () => show("ask"); $("#tab-eval").onclick = () => show("eval");

async function loadEval() {
  const box = $("#eval-body"); box.replaceChildren();
  let d; try { d = await api("/api/eval"); } catch (e) { box.append(el("p", null, e.message)); return; }
  box.append(el("h1", null, "Does each stage earn its place?"));
  box.append(el("p", null, `${d.n_questions} labelled questions (${d.n_answerable} answerable, ${d.n_unanswerable} not) over ${d.corpus}. Each row adds one stage to the one above it. Embedder: ${d.embedder}. Abstention is scored on a held-out half; its threshold was fitted on the other half.`));
  const cols = [["Method", null], ["Found the section (top 6)", "recall_at_k"], ["Ranked it first", "mrr"], ["Multi-hop", "multihop"], ["Cited the right section", "citation_hit"], ["Refused out-of-scope", "abstain_recall"], ["Refused a valid question", "false_abstain"], ["p95 ms", null]];
  const tb = el("table"); const h = el("tr"); cols.forEach(([t]) => h.append(el("th", null, t))); tb.append(h);
  const best = Math.max(...d.rows.map(r => r.recall_at_k));
  d.rows.forEach(r => {
    const tr = el("tr", r.mode === "hybrid+graph+rerank" ? "best" : ""); tr.append(el("td", null, MODE_LABEL[r.mode] || r.mode));
    cols.slice(1, -1).forEach(([, key]) => {
      const v = key === "multihop" ? (r.recall_by_type.multihop || 0) : r[key]; const td = el("td");
      td.append(Object.assign(el("span", "v"), { textContent: v.toFixed(2) })); const i = el("i"); i.style.width = Math.round(v * 56) + "px"; td.append(i); tr.append(td);
    });
    tr.append(el("td", null, r.p95_ms.toFixed(0))); tb.append(tr);
  });
  const wrap = el("div", "scroll-x"); wrap.tabIndex = 0; wrap.setAttribute("role", "region"); wrap.setAttribute("aria-label", "Evaluation results"); wrap.append(tb);
  box.append(wrap);
  box.append(el("p", null, "Lower is better for \"Refused a valid question\". The highlighted row is the configuration this site runs."));
}

boot();
