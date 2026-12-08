const { api, esc, $, $$, toast, pill, statusBadge, fmtDate, ago, STAGES, STAGE_COLORS } = BH;
BH.shell("openings");

const oid = BH.openingId();
let opening = null;
let cands = [];

$("#rankBtn").href = `/openings/${oid}/ranker`;
$("#exportBtn").href = `/api/openings/${oid}/export`;
$("#stageFilter").innerHTML += STAGES.map((s) => `<option>${s}</option>`).join("");

// ---------- tabs ----------
function showTab(name) {
  $$("#tabs .tab").forEach((t) => t.classList.toggle("on", t.dataset.tab === name));
  ["dash", "jd", "cands"].forEach((n) => $(`#tab-${n}`).classList.toggle("hidden", n !== name));
  history.replaceState(null, "", `#${name}`);
}
$("#tabs").onclick = (e) => { const t = e.target.closest("[data-tab]"); if (t) showTab(t.dataset.tab); };
document.addEventListener("click", (e) => { const g = e.target.closest("[data-goto]"); if (g) showTab(g.dataset.goto); });

// ---------- header + JD ----------
function renderHeader() {
  const o = opening;
  document.title = `${o.title} · Beyond Hire`;
  $("#title").textContent = o.title;
  $("#crumb").textContent = o.title;
  $("#status").innerHTML = statusBadge(o.status);
  $("#statusSel").value = o.status;
  $("#sub").textContent = [o.department, o.location, o.employment_type, o.experience].filter(Boolean).join(" · ");
  $("#jdView").innerHTML = o.description ? esc(o.description)
    : `<div class="empty"><div class="big">No job description yet</div>The resume ranker needs a JD to score candidates.</div>`;
  const kv = [
    ["Department", o.department], ["Location", o.location], ["Type", o.employment_type], ["Experience", o.experience],
    ["Positions", o.positions], ["Hiring manager", o.hiring_manager], ["Interviewers", o.interviewers],
    ["Posted", fmtDate(o.created_at)], ["Updated", fmtDate(o.updated_at)],
  ];
  $("#details").innerHTML = `<dl class="kv">${kv.map(([k, v]) => `<dt>${k}</dt><dd>${esc(v || "—")}</dd>`).join("")}</dl>
    ${o.skills ? `<h3 style="margin:18px 0 8px">Key skills</h3>${o.skills.split(",").filter((s) => s.trim()).map((s) => `<span class="tag">${esc(s.trim())}</span>`).join("")}` : ""}`;
}

async function patchOpening(body) {
  opening = await api(`/api/openings/${oid}`, { method: "PATCH", json: body });
  renderHeader();
  toast("Opening updated");
}

$("#statusSel").onchange = (e) => {
  if (!opening || !e.isTrusted || e.target.value === opening.status) return; // ignore browser form-restore
  patchOpening({ status: e.target.value }).catch((err) => toast(err.message, true));
};
$("#delBtn").onclick = async () => {
  if (!confirm(`Delete "${opening.title}" and all its candidates? This cannot be undone.`)) return;
  await api(`/api/openings/${oid}`, { method: "DELETE" });
  location.href = "/";
};
$("#editJd").onclick = () => { $("#jdText").value = opening.description || ""; $("#jdView").classList.add("hidden"); $("#jdEdit").classList.remove("hidden"); };
$("#cancelJd").onclick = () => { $("#jdView").classList.remove("hidden"); $("#jdEdit").classList.add("hidden"); };
$("#saveJd").onclick = async () => {
  try { await patchOpening({ description: $("#jdText").value }); $("#cancelJd").onclick(); } catch (e) { toast(e.message, true); }
};

$("#editDetails").onclick = () => {
  const o = opening;
  const f = (name, label, val, type = "text") => `<div class="field"><label class="f">${label}</label><input name="${name}" type="${type}" value="${esc(val ?? "")}"></div>`;
  const wrap = document.createElement("div");
  wrap.className = "overlay";
  wrap.innerHTML = `<form class="card modal"><div class="card-h"><h2>Edit role details</h2><button type="button" class="btn ghost" data-x>✕</button></div>
    <div class="card-b">${f("title", "Job title", o.title)}
      <div class="grid2">${f("department", "Department", o.department)}${f("location", "Location", o.location)}
      ${f("employment_type", "Employment type", o.employment_type)}${f("experience", "Experience", o.experience)}
      ${f("positions", "Positions", o.positions, "number")}${f("hiring_manager", "Hiring manager", o.hiring_manager)}</div>
      ${f("interviewers", "Interviewers", o.interviewers)}${f("skills", "Key skills (comma separated)", o.skills)}
      <div style="display:flex;justify-content:flex-end;gap:8px"><button type="button" class="btn" data-x>Cancel</button><button class="btn primary">Save</button></div>
    </div></form>`;
  document.body.appendChild(wrap);
  $$("[data-x]", wrap).forEach((b) => (b.onclick = () => wrap.remove()));
  $("form", wrap).onsubmit = async (e) => {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.target));
    body.positions = Number(body.positions) || 1;
    try { await patchOpening(body); wrap.remove(); } catch (err) { toast(err.message, true); }
  };
};

// ---------- dashboard ----------
async function loadDashboard() {
  const d = await api(`/api/openings/${oid}/dashboard`);
  opening = d.opening;
  renderHeader();
  const p = d.pipeline;
  $("#hero").innerHTML = BH.hero({
    label: "Candidates ↗",
    big: d.total.toLocaleString(),
    sub: `<b>${d.scored}</b> ranked by the resume ranker · open for <b>${d.days_open}</b> day${d.days_open === 1 ? "" : "s"}`,
    mini: [
      ["Average score", d.avg_score ?? "—", "across ranked candidates"],
      ["Positions filled", `${p.Hired} / ${opening.positions}`, `${p.Offer} at offer stage`],
    ],
    stripTitle: `Where the ${d.total} candidates are`,
    stripSub: "From first screen to hire, for this opening",
    pipeline: p,
    foot: `${statusBadge(opening.status)}<span class="pill blue">${p.Shortlisted} shortlisted</span><span class="pill">${p.Interview} interviewing</span>
      ${d.runs[0] ? `<span>Last ranked ${ago(d.runs[0].created_at)}</span>` : "<span>Not ranked yet</span>"}
      <span class="right">${esc(opening.hiring_manager ? "Hiring manager: " + opening.hiring_manager : "")}</span>`,
  });
  $("#top").innerHTML = d.top.length
    ? `<table class="t"><thead><tr><th>Candidate</th><th>Score</th><th>Stage</th></tr></thead><tbody>${d.top.map((c) =>
        `<tr class="click" data-cid="${c.id}"><td><b>${esc(c.name)}</b><div class="small muted">${esc(c.summary || "")}</div></td><td>${pill(c.final_score)}</td><td>${esc(c.stage)}</td></tr>`).join("")}</tbody></table>`
    : `<div class="empty"><div class="big">No ranked candidates yet</div>${BH.role() === "HR" ? `<a class="btn primary" style="margin-top:10px" href="/openings/${oid}/ranker">Open Resume Ranker</a>` : "Waiting for HR to run the ranker."}</div>`;
  $("#runs").innerHTML = d.runs.length
    ? `<table class="t"><tbody>${d.runs.map((r) => `<tr><td><b>${r.stats.scored}</b> ranked of ${r.stats.total}<div class="small muted">${esc(r.stats.model)} · ${ago(r.created_at)}</div></td>
        <td style="text-align:right"><a class="btn sm" href="/openings/${oid}/ranker?run=${r.id}">Results</a></td></tr>`).join("")}</tbody></table>`
    : `<div class="empty">No runs yet</div>`;
  $$("#top [data-cid]").forEach((tr) => (tr.onclick = () => openCand(Number(tr.dataset.cid))));
}

// ---------- candidates ----------
async function loadCands() {
  cands = await api(`/api/openings/${oid}/candidates`);
  $("#candCount").textContent = cands.length ? `(${cands.length})` : "";
  renderCands();
}

function renderCands() {
  const q = $("#cq").value.toLowerCase().trim();
  const st = $("#stageFilter").value;
  const rows = cands.filter((c) => (!st || c.stage === st) &&
    (!q || [c.name, c.email, c.branch, c.summary, ...c.matched_skills].join(" ").toLowerCase().includes(q)));
  if (!rows.length) {
    $("#candTable").innerHTML = `<div class="empty"><div class="big">${cands.length ? "No candidates match" : "No candidates yet"}</div>${cands.length ? "" : "Run the Resume Ranker to import and score candidates."}</div>`;
    return;
  }
  $("#candTable").innerHTML = `<table class="t"><thead><tr><th>#</th><th>Candidate</th><th>Score</th><th>Skills</th><th>Projects</th><th>Semantic</th><th>Matched skills</th><th>Stage</th></tr></thead>
    <tbody>${rows.map((c) => `<tr class="click" data-cid="${c.id}">
      <td class="muted">${c.rank ?? "—"}</td>
      <td><b>${esc(c.name)}</b><div class="small muted">${esc(c.email || c.status || "")}</div></td>
      <td>${pill(c.final_score)}</td><td>${c.skills_score ?? "—"}</td><td>${c.projects_score ?? "—"}</td><td>${c.semantic_score ?? "—"}</td>
      <td>${c.matched_skills.slice(0, 3).map((s) => `<span class="tag good">${esc(s)}</span>`).join("")}</td>
      <td onclick="event.stopPropagation()">${BH.stageSelect(c)}</td></tr>`).join("")}</tbody></table>`;
  $$("#candTable [data-cid]").forEach((tr) => (tr.onclick = () => openCand(Number(tr.dataset.cid))));
  $$("#candTable [data-stage]").forEach((sel) => (sel.onchange = async () => {
    try {
      await api(`/api/candidates/${sel.dataset.stage}`, { method: "PATCH", json: { stage: sel.value } });
      cands.find((c) => c.id === Number(sel.dataset.stage)).stage = sel.value;
      toast(`Moved to ${sel.value}`);
      loadDashboard();
    } catch (e) { toast(e.message, true); }
  }));
}

function openCand(id) {
  location.href = `/candidates/${id}`;
}

window.addEventListener("hashchange", () => {
  const h = location.hash.slice(1);
  if (["dash", "jd", "cands"].includes(h)) showTab(h);
});
$("#cq").oninput = renderCands;
$("#stageFilter").onchange = renderCands;
window.addEventListener("rolechange", () => loadDashboard());

function refresh() {
  return Promise.all([loadDashboard(), loadCands()]).catch((e) => toast(e.message, true));
}
refresh().then(() => showTab((location.hash || "#dash").slice(1) in { dash: 1, jd: 1, cands: 1 } ? location.hash.slice(1) || "dash" : "dash"));
