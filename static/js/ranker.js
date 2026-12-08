const { api, esc, $, $$, toast, ago } = BH;
BH.shell("openings");

const oid = BH.openingId();
const files = { sheets: [], resumes: [] };
let opening;

$("#backBtn").href = $("#backLink").href = `/openings/${oid}`;
$("#editJdLink").href = `/openings/${oid}#jd`;

function syncRole() {
  const hr = BH.role() === "HR";
  $("#interviewerNote").classList.toggle("hidden", hr);
}
window.addEventListener("rolechange", syncRole);

// ---------- drop zones ----------
$$(".drop").forEach((zone) => {
  const key = zone.dataset.input;
  const input = $("#" + key);
  const list = $("ul", zone);
  const draw = () => {
    list.innerHTML = files[key].map((f, i) => `<li>📄 ${esc(f.name)} <a href="#" data-rm="${i}">remove</a></li>`).join("");
  };
  const add = (fl) => { files[key].push(...fl); draw(); };
  zone.onclick = (e) => {
    const rm = e.target.closest("[data-rm]");
    if (rm) { e.preventDefault(); e.stopPropagation(); files[key].splice(Number(rm.dataset.rm), 1); draw(); return; }
    input.click();
  };
  input.onchange = () => { add([...input.files]); input.value = ""; };
  zone.ondragover = (e) => { e.preventDefault(); zone.classList.add("over"); };
  zone.ondragleave = () => zone.classList.remove("over");
  zone.ondrop = (e) => { e.preventDefault(); zone.classList.remove("over"); add([...e.dataTransfer.files]); };
});

// ---------- run ----------
$("#form").onsubmit = async (e) => {
  e.preventDefault();
  if (!files.sheets.length && !files.resumes.length) return toast("Add a candidate sheet or resumes first", true);
  if ($("#jd").value.trim().length < 50) return toast("Job description must be at least 50 characters", true);
  const fd = new FormData();
  files.sheets.forEach((f) => fd.append("sheet_files", f));
  files.resumes.forEach((f) => fd.append("resume_files", f));
  fd.append("jd_text", $("#jd").value);
  ["top_k", "shortlist", "w_llm", "w_embed", "w_academic"].forEach((k) => fd.append(k, $("#" + k).value));
  fd.append("speed", speed);
  $("#go").disabled = true;
  $("#results").innerHTML = "";
  resetDialog();
  openDialog();
  $("#pStage").textContent = "Uploading files…";
  try {
    const { job_id } = await api(`/api/openings/${oid}/rank`, { method: "POST", body: fd });
    sessionStorage.setItem("bh_job_" + oid, job_id);
    poll(job_id);
  } catch (err) {
    toast(err.message, true);
    $("#go").disabled = false;
    closeDialog();
  }
};

// ---------- speed ----------
let speed = localStorage.getItem("bh_speed") || "balanced";
let cfg = null;
function syncSpeed() {
  $$("#speedSeg [data-speed]").forEach((b) => b.classList.toggle("on", b.dataset.speed === speed));
  const m = cfg ? cfg.model : "", lite = cfg ? cfg.lite_model : "";
  $("#speedHint").textContent = !cfg || !cfg.gemini ? "Local scorer is used (no Gemini key), so speed settings don't apply."
    : speed === "fast" ? `${lite} reviews 6 resumes at a time. About 2–5 s per resume. Lighter judgement.`
    : speed === "balanced" ? `${m} with low thinking reviews 4 at a time. If it's busy, it falls back to ${lite}. Recommended.`
    : `${m} with full thinking reviews 3 at a time. Deepest review, about 30–60 s per resume when Gemini is busy.`;
}
$("#speedSeg").onclick = (e) => {
  const b = e.target.closest("[data-speed]");
  if (!b) return;
  speed = b.dataset.speed;
  localStorage.setItem("bh_speed", speed);
  syncSpeed();
};

// ---------- progress dialog ----------
let lastJob = null, pTab = "cands", followLog = true;
const fmtS = (s) => (s == null ? "" : s < 60 ? `${Math.round(s)}s` : `${Math.floor(s / 60)}m ${Math.round(s % 60)}s`);
const STATUS_LABEL = { queued: "Queued", reading: "Reading", read: "Text extracted", error: "Unreadable", embedding: "Embedding",
  queued_review: "Waiting for review", reviewing: "AI reviewing", reviewed: "Reviewed", skipped: "Below shortlist", ranked: "Ranked" };

function openDialog() { $("#progDlg").classList.remove("hidden"); $("#bgBar").classList.add("hidden"); }
function closeDialog() { $("#progDlg").classList.add("hidden"); }
function resetDialog() {
  lastJob = null;
  ["#pStages", "#pCands", "#pLog"].forEach((s) => ($(s).innerHTML = ""));
  $("#pBar").style.width = "0"; $("#pPct").textContent = "0%";
  $("#pResults").classList.add("hidden"); $("#pMin").classList.remove("hidden");
  $("#pTitle").textContent = "Ranking resumes"; $("#pFootNote").textContent = "You can minimise this. Ranking keeps running in the background.";
}
$("#pMin").onclick = () => { closeDialog(); if (lastJob && lastJob.status === "running") $("#bgBar").classList.remove("hidden"); };
$("#pClose").onclick = $("#pMin").onclick;
$("#showProg").onclick = openDialog;
$("#pTabs").onclick = (e) => {
  const t = e.target.closest("[data-ptab]");
  if (!t) return;
  pTab = t.dataset.ptab;
  $$("#pTabs .tab").forEach((x) => x.classList.toggle("on", x === t));
  $("#pCands").classList.toggle("hidden", pTab !== "cands");
  $("#pLog").classList.toggle("hidden", pTab !== "log");
};
$("#pLog").addEventListener("scroll", () => { const l = $("#pLog"); followLog = l.scrollTop + l.clientHeight >= l.scrollHeight - 20; });

function renderJob(j) {
  lastJob = j;
  const running = j.status === "running";
  $("#pTitle").textContent = running ? `Ranking ${j.items.length || ""} resume${j.items.length === 1 ? "" : "s"}…` : j.status === "done" ? "Ranking complete" : "Ranking failed";
  $("#pSub").textContent = `Speed: ${j.speed} · ${j.concurrency > 1 ? j.concurrency + " reviews in parallel" : ""}`;
  $("#pElapsed").textContent = "⏱ " + fmtS(j.elapsed);
  $("#pEta").classList.toggle("hidden", !(running && j.eta));
  if (j.eta) $("#pEta").textContent = "≈ " + fmtS(j.eta) + " left";
  $("#pStage").textContent = j.status === "error" ? "Error: " + j.error : j.stage;
  $("#pPct").textContent = j.progress + "%";
  $("#pBar").style.width = j.progress + "%";
  $("#bgStage").textContent = j.stage; $("#bgPct").textContent = j.progress + "%"; $("#bgFill").style.width = j.progress + "%";

  $("#pStages").innerHTML = j.stages.map((s) => `<div class="ps ${s.status}">
    <div class="h"><span class="ic">${s.status === "done" ? "✓" : s.status === "error" ? "✕" : ""}</span>${esc(s.label)}</div>
    <div class="d">${esc(s.detail || (s.status === "pending" ? "Waiting" : ""))}</div>
    <div class="s">${s.secs != null ? fmtS(s.secs) : ""}</div></div>`).join("");

  const counts = j.items.reduce((a, it) => ((a[it.status] = (a[it.status] || 0) + 1), a), {});
  $("#pCount").textContent = j.items.length ? `(${j.items.length})` : "";
  $("#pCands").innerHTML = j.items.length ? `<table class="t"><thead><tr><th>#</th><th>Candidate</th><th>Status</th><th>Semantic</th><th>Model</th><th>Time</th><th>Score / detail</th></tr></thead><tbody>
    ${[...j.items].sort((a, b) => (b.score ?? -1) - (a.score ?? -1) || a.i - b.i).map((it) => `<tr>
      <td class="muted">${it.i + 1}</td>
      <td><b>${esc(it.name)}</b><div class="small muted">${esc(it.file || "")}</div></td>
      <td><span class="st ${it.status}">${STATUS_LABEL[it.status] || it.status}</span></td>
      <td>${it.semantic ?? "—"}</td>
      <td class="small">${esc(it.model || "—")}</td>
      <td class="small muted">${it.secs != null ? it.secs + "s" : ""}</td>
      <td>${it.score != null ? BH.pill(it.score) + " " : ""}<span class="small muted">${esc(it.note || "")}</span></td></tr>`).join("")}</tbody></table>`
    : `<div class="empty" style="padding:24px">Reading candidate files…</div>`;

  $("#pLog").innerHTML = j.logs.map((l) => `<div class="ln ${l.level}"><span class="tm">${esc(l.t)}</span><span>${esc(l.msg)}</span></div>`).join("");
  if (followLog) $("#pLog").scrollTop = 1e9;

  if (!running) {
    $("#pMin").classList.add("hidden");
    $("#bgBar").classList.add("hidden");
    $("#pFootNote").textContent = j.status === "done"
      ? `${j.stats.scored} ranked of ${j.stats.total} in ${fmtS(j.elapsed)} · models: ${j.stats.model}`
      : `${counts.error || 0} unreadable · see processing log for details`;
    $("#pResults").classList.toggle("hidden", j.status !== "done");
  }
}

$("#pResults").onclick = () => { closeDialog(); $("#results").scrollIntoView({ behavior: "smooth" }); };

async function poll(id) {
  try {
    const j = await api(`/api/jobs/${id}`);
    renderJob(j);
    if (j.status === "running") return setTimeout(() => poll(id), 1000);
    sessionStorage.removeItem("bh_job_" + oid);
    $("#go").disabled = false;
    if (j.status === "error") return toast(j.error, true);
    files.sheets = []; files.resumes = [];
    $$(".drop ul").forEach((u) => (u.innerHTML = ""));
    toast("Ranking complete");
    history.replaceState(null, "", `?run=${id}`);
    showRun(id, j.stats);
  } catch (err) {
    toast(err.message, true);
    $("#go").disabled = false;
  }
}

// ---------- results ----------
async function showRun(runId, stats) {
  const cands = await api(`/api/openings/${oid}/candidates?run=${runId}`);
  const ranked = cands.filter((c) => c.final_score != null);
  if (!stats) {
    const d = await api(`/api/openings/${oid}/dashboard`);
    stats = (d.runs.find((r) => r.id === runId) || {}).stats || {};
  }
  const topK = stats.top_k || 10;
  const top = ranked.slice(0, topK);
  const tiles = [["Candidates parsed", stats.total ?? cands.length], ["Resumes read", stats.fetched ?? "—"], ["AI evaluated", stats.scored ?? ranked.length], ["Top picks", top.length]];
  $("#results").innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px">
      <h2>Results <span class="muted small" style="font-weight:500">· scored by ${esc(stats.model || "—")} · semantic: ${esc(stats.embedding || "—")}</span></h2>
      <div style="display:flex;gap:8px"><a class="btn" href="/api/openings/${oid}/export?run=${runId}">⤓ Download Excel</a>
      <a class="btn" href="/openings/${oid}#cands">Manage in pipeline →</a></div>
    </div>
    <div class="stats">${tiles.map(([k, v]) => `<div class="card stat"><div class="k">${k}</div><div class="v" data-count="${Number(v) || 0}">${v}</div></div>`).join("")}</div>
    <div id="cards"></div>
    ${ranked.length > topK ? `<details class="card card-b"><summary>Show ${ranked.length - topK} more ranked candidates</summary><div id="more" style="margin-top:12px"></div></details>` : ""}
    ${cands.length > ranked.length ? `<details class="card card-b" style="margin-top:12px"><summary>${cands.length - ranked.length} not ranked (unreadable, missing or below shortlist)</summary>
      <table class="t" style="margin-top:10px"><tbody>${cands.filter((c) => c.final_score == null).map((c) => `<tr><td>${esc(c.name)}</td><td class="muted">${esc(c.status)}</td></tr>`).join("")}</tbody></table></details>` : ""}`;
  $("#cards").innerHTML = top.map(card).join("");
  if ($("#more")) $("#more").innerHTML = ranked.slice(topK).map(card).join("");
  animateCounts();
}

function card(c) {
  return `<div class="card cand">
    ${BH.ring(c.final_score)}
    <div>
      <div style="display:flex;justify-content:space-between;gap:10px">
        <div><span class="rankno">#${c.rank}</span> <a href="/candidates/${c.id}" style="font-size:16px;font-weight:700;color:var(--ink)">${esc(c.name)}</a>
          <div class="small muted">${[c.branch, c.cgpa ? "CGPA " + c.cgpa : "", c.email, c.phone].filter(Boolean).map(esc).join(" · ")}</div></div>
        <div style="display:flex;gap:6px;align-items:flex-start"><span class="pill blue">${esc(c.stage)}</span>
          <a class="btn sm" href="/candidates/${c.id}">View profile →</a></div>
      </div>
      <p style="margin:8px 0 0">${esc(c.summary)}</p>
      <div class="subs"><span>Skills <b>${c.skills_score ?? "—"}</b></span><span>Projects <b>${c.projects_score ?? "—"}</b></span>
        <span>Education <b>${c.education_score ?? "—"}</b></span><span>Semantic <b>${c.semantic_score ?? "—"}</b></span></div>
      <div>${c.matched_skills.map((s) => `<span class="tag good">${esc(s)}</span>`).join("")}${c.missing_skills.map((s) => `<span class="tag bad">${esc(s)}</span>`).join("")}</div>
      <details><summary>Why this rank</summary>
        <p style="margin:6px 0"><b>Strengths:</b> ${esc(c.strengths)}</p><p style="margin:6px 0"><b>Concerns:</b> ${esc(c.concerns)}</p>
        ${c.has_resume ? `<a target="_blank" href="/api/candidates/${c.id}/resume">Open resume ↗</a>` : c.resume_link ? `<a target="_blank" rel="noopener" href="${esc(c.resume_link)}">Open resume ↗</a>` : ""}
      </details>
    </div></div>`;
}

function animateCounts() {
  $$("[data-count]").forEach((el) => {
    const end = Number(el.dataset.count);
    let n = 0;
    const step = Math.max(1, Math.ceil(end / 25));
    const t = setInterval(() => { n = Math.min(end, n + step); el.textContent = n; if (n >= end) clearInterval(t); }, 30);
  });
}

// ---------- init ----------
(async () => {
  try {
    const [c, o] = await Promise.all([api("/api/config"), api(`/api/openings/${oid}`)]);
    cfg = c;
    opening = o;
    syncSpeed();
    // reattach to a ranking still running from before a page refresh
    const pending = sessionStorage.getItem("bh_job_" + oid);
    if (pending) {
      api(`/api/jobs/${pending}`).then((j) => {
        if (j.status === "running") { $("#go").disabled = true; renderJob(j); $("#bgBar").classList.remove("hidden"); poll(pending); }
        else sessionStorage.removeItem("bh_job_" + oid);
      }).catch(() => sessionStorage.removeItem("bh_job_" + oid));
    }
    document.title = `Resume Ranker · ${o.title} · Beyond Hire`;
    $("#backLink").textContent = o.title;
    $("#engine").textContent = `${o.title} · ${cfg.gemini ? "AI scoring with " + cfg.model : "Local scoring engine"}`;
    $("#noKey").classList.toggle("hidden", cfg.gemini);
    $("#jd").value = o.description || "";
    [["w_llm", 0], ["w_embed", 1], ["w_academic", 2]].forEach(([k, i]) => ($("#" + k).value = cfg.weights[i]));
    syncRole();
    const run = new URLSearchParams(location.search).get("run");
    if (run) showRun(run);
    else {
      const d = await api(`/api/openings/${oid}/dashboard`);
      if (BH.role() !== "HR" && d.runs.length) showRun(d.runs[0].id, d.runs[0].stats);
    }
  } catch (e) { toast(e.message, true); }
})();
