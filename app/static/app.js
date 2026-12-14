"use strict";
let TOKEN = null, USER = "";   // kept in memory only, never in browser storage
const $ = (id) => document.getElementById(id);
const h = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) k === "class" ? (e.className = v) : k.startsWith("on") ? e.addEventListener(k.slice(2), v) : e.setAttribute(k, v);
  for (const c of kids.flat()) if (c != null) e.append(c.nodeType ? c : document.createTextNode(String(c)));
  return e;
};
const badge = (a) => h("span", { class: "badge " + a }, a.replaceAll("_", " "));
const lab = (s) => s.replaceAll("_", " ").replace("Untargetede", "Untargeted");   // display only: fixes a typo in the dataset label
const when = (t) => new Date(t * 1000).toLocaleString();

async function api(path, opts = {}) {
  const r = await fetch(path, { ...opts, headers: { "Content-Type": "application/json", ...(TOKEN ? { Authorization: "Bearer " + TOKEN } : {}) } });
  if (r.status === 401 && TOKEN) { signOut(); throw new Error("Session expired. Sign in again."); }
  if (r.status === 429) throw new Error("Rate limit reached. Wait a moment.");
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || "Request failed (" + r.status + ")");
  return r.json();
}

async function signIn() {
  $("loginErr").textContent = "";
  try {
    const d = await api("/token", { method: "POST", body: JSON.stringify({ username: $("u").value, password: $("p").value }) });
    TOKEN = d.access_token; USER = $("u").value; $("p").value = "";
    $("login").hidden = true; $("app").hidden = false; $("who").hidden = false; $("whoName").textContent = USER;
    refreshAll();
  } catch (e) { $("loginErr").textContent = e.message; }
}
function signOut() { TOKEN = null; $("app").hidden = true; $("who").hidden = true; $("login").hidden = false; }

function tab(name) {
  document.querySelectorAll(".tabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === name));
  document.querySelectorAll(".tab").forEach((s) => (s.hidden = s.id !== "tab-" + name));
  if (name === "queue") loadQueue(); if (name === "audit") loadAudit();
}

async function loadStats() {
  const s = await api("/stats");
  const cell = (n, l) => h("div", { class: "stat" }, h("b", {}, n), h("span", {}, l));
  const pct = s.reviewed ? Math.round((100 * s.human_allowed) / s.reviewed) + "%" : "–";
  $("stats").replaceChildren(cell(s.total, "comments processed"), cell(s.allowed, "allowed"), cell(s.flagged, "flagged"), cell(s.escalated, "sent to a human"),
    cell(s.pending, "waiting for review"), cell(pct, "flags a human allowed"), cell(s.with_pii, "had personal data hidden"), cell(s.mean_ms + " ms", "mean pipeline time"));
  $("qn").textContent = s.pending;
}
const refreshAll = () => loadStats().catch(() => {});

function detail(s) {
  const d = s.detail || {};
  switch (s.stage) {
    case "redact": return d.pii_types.length ? "Hidden: " + [...new Set(d.pii_types)].join(", ") : "No personal data found";
    case "escalate": return d.matched ? "Self-harm phrase matched" : "No phrase matched";
    case "normalize": return "Text cleaned";
    case "classify": return lab(d.label) + " (" + Math.round(d.confidence * 100) + "%)";
    default: return d.action.replaceAll("_", " ");
  }
}
function showResult(r) {
  const total = r.stages.reduce((a, s) => a + s.ms, 0) || 1;
  const names = { redact: "1 · Hide personal data", escalate: "2 · Check self-harm rule", normalize: "3 · Normalise", classify: "4 · Classify", decide: "5 · Recommend" };
  $("pipe").replaceChildren(...r.stages.map((s) => h("div", { class: "step" + (s.stage === "escalate" && s.detail.matched ? " hit" : "") },
    h("h4", {}, names[s.stage]), h("p", {}, detail(s)), h("div", { class: "bar" }, h("i", { style: "width:" + Math.max(4, (100 * s.ms) / total) + "%" })), h("span", { class: "ms" }, s.ms + " ms"))));
  const parts = r.clean_text.split("[REDACTED_PII]"), seen = [];
  parts.forEach((t, i) => { seen.push(t); if (i < parts.length - 1) seen.push(h("mark", {}, "[hidden]")); });
  $("seen").replaceChildren(...seen); $("actionBadge").replaceChildren(badge(r.action));
  $("escNote").hidden = r.action !== "ESCALATE_TO_HUMAN"; $("result").hidden = false;
}
async function run() {
  $("runErr").textContent = ""; const text = $("text").value.trim(); if (!text) return;
  $("run").disabled = true;
  try { showResult(await api("/moderate", { method: "POST", body: JSON.stringify({ text, source: $("source").value }) })); refreshAll(); }
  catch (e) { $("runErr").textContent = e.message; } finally { $("run").disabled = false; }
}

async function loadQueue() {
  const items = await api("/queue"); const box = $("queue");
  if (!items.length) return box.replaceChildren(h("div", { class: "empty" }, "Nothing waiting. Flagged and escalated comments appear here."));
  box.replaceChildren(...items.map((it) => {
    const note = h("input", { placeholder: "Optional note (max 500 characters)", maxlength: "500", "aria-label": "Note" });
    const act = (f, label, cls = "") => h("button", { class: cls, onclick: async () => { try { await api("/review/" + it.id, { method: "POST", body: JSON.stringify({ final_action: f, note: note.value }) }); loadQueue(); refreshAll(); } catch (e) { alert(e.message); } } }, label);
    return h("div", { class: "item" + (it.action === "ESCALATE_TO_HUMAN" ? " esc" : "") },
      h("div", { class: "meta" }, badge(it.action), h("span", {}, "#" + it.id), h("span", {}, when(it.ts)), h("span", {}, it.source), h("span", {}, lab(it.label) + " · " + Math.round(it.confidence * 100) + "%"), JSON.parse(it.pii_types).length ? h("span", {}, "personal data hidden") : null),
      h("p", {}, it.clean_text), h("div", { class: "row" }, note, act("ALLOW", "Allow"), act("REMOVE", "Remove", "primary"), act("ESCALATE", "Escalate further")));
  }));
}

let AUDIT = [];
async function loadAudit() {
  AUDIT = await api("/audit?limit=500");
  const head = ["#", "Time", "Source", "Model label", "Recommended", "Human decision", "Reviewer", "Note", "Text seen"];
  const rows = AUDIT.map((r) => h("tr", {}, h("td", {}, r.id), h("td", {}, when(r.ts)), h("td", {}, r.source), h("td", {}, lab(r.label) + " (" + Math.round(r.confidence * 100) + "%)"),
    h("td", {}, badge(r.action)), h("td", {}, r.final_action ? badge(r.final_action) : r.action === "ALLOW" ? "–" : "pending"), h("td", {}, r.actor || "–"), h("td", {}, r.note || ""), h("td", { class: "t" }, r.clean_text)));
  $("auditTable").replaceChildren(h("thead", {}, h("tr", {}, head.map((x) => h("th", {}, x)))), h("tbody", {}, rows));
}
async function verify() {
  const v = await api("/audit/verify"); const o = $("verifyOut"); o.hidden = false;
  o.textContent = v.ok ? "Log intact: " + v.checked + " records verified. Head " + v.head.slice(0, 16) + "…  Record this value to detect later truncation." : "Tampering detected at record " + v.first_bad_id + ".";
}
const csvCell = (v) => { let s = String(v ?? ""); if (/^[=+\-@\t\r]/.test(s)) s = "'" + s; return '"' + s.replaceAll('"', '""') + '"'; };
function exportCsv() {
  const cols = ["id", "ts", "source", "label", "confidence", "action", "final_action", "actor", "note", "clean_text"];
  const body = [cols.join(","), ...AUDIT.map((r) => cols.map((c) => csvCell(c === "ts" ? new Date(r.ts * 1000).toISOString() : r[c])).join(","))].join("\n");
  const a = h("a", { href: URL.createObjectURL(new Blob(["\ufeff" + body], { type: "text/csv" })), download: "cyberguard_audit.csv" }); a.click();
}

$("loginBtn").onclick = signIn; $("p").addEventListener("keydown", (e) => e.key === "Enter" && signIn());
$("logout").onclick = signOut; $("run").onclick = run; $("refreshQ").onclick = loadQueue; $("refreshA").onclick = loadAudit;
$("verify").onclick = () => verify().catch((e) => ($("verifyOut").textContent = e.message)); $("csv").onclick = exportCsv;
document.querySelectorAll(".tabs button").forEach((b) => (b.onclick = () => tab(b.dataset.tab)));
