const { api, esc, $, $$, toast, STAGES, STAGE_COLORS } = BH;
BH.shell("openings");

const cid = Number(location.pathname.split("/")[2]);
const FLOW = ["New", "Shortlisted", "Interview", "Offer", "Hired"];
let c = null;

const fmt = (iso) => new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
const fmtDay = (iso) => new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
const initials = BH.initials;
const stageBadge = (s) => `<span class="pill" style="background:color-mix(in srgb, ${STAGE_COLORS[s]} 18%, transparent);color:color-mix(in srgb, ${STAGE_COLORS[s]} 70%, white);border-color:color-mix(in srgb, ${STAGE_COLORS[s]} 30%, transparent)">${esc(s)}</span>`;

// ---------- identity for comments ----------
function syncMe() {
  $("#meRole").textContent = `Posting as ${BH.me()} · ${BH.role()}`;
  $("#meAvatar").textContent = initials(BH.me());
}

async function load() {
  c = await api(`/api/candidates/${cid}`);
  render();
}

function reachedDates() {
  // last time each stage was entered
  const d = {};
  for (const e of c.events) if (e.to_stage) d[e.to_stage] = e.created_at;
  return d;
}

function render() {
  document.title = `${c.name} · Beyond Hire`;
  $("#name").textContent = c.name;
  $("#openingLink").textContent = c.opening ? c.opening.title : "Opening";
  $("#openingLink").href = `/openings/${c.opening_id}#cands`;
  $("#stageBadge").innerHTML = stageBadge(c.stage);
  $("#rankPill").innerHTML = c.rank ? `<span class="pill blue">Rank #${c.rank}</span>` : "";
  $("#contact").innerHTML = [c.email && `✉ ${esc(c.email)}`, c.phone && `☏ ${esc(c.phone)}`, c.branch && esc(c.branch), c.cgpa && `CGPA ${c.cgpa}`].filter(Boolean).join(" &nbsp;·&nbsp; ");
  $("#posNote").textContent = `${c.position} of ${c.of}`;
  $("#prevBtn").classList.toggle("hidden", !c.prev_id); $("#prevBtn").href = `/candidates/${c.prev_id}`;
  $("#nextBtn").classList.toggle("hidden", !c.next_id); $("#nextBtn").href = `/candidates/${c.next_id}`;
  const resumeHref = c.has_resume ? `/api/candidates/${c.id}/resume` : (c.resume_link || "").startsWith("http") ? c.resume_link : "";
  $("#resumeBtn").classList.toggle("hidden", !resumeHref);
  $("#resumeBtn").href = resumeHref || "#";

  // ---- stepper ----
  const reached = reachedDates();
  const rejected = c.stage === "Rejected";
  const curIdx = rejected ? FLOW.indexOf(lastFlowStage()) : FLOW.indexOf(c.stage);
  $("#stepper").innerHTML = FLOW.map((s, i) => {
    const state = i < curIdx ? "done" : i === curIdx ? (rejected ? "stopped" : "current") : "todo";
    return `<div class="step ${state}" style="--c:${STAGE_COLORS[s]}">
      <div class="bubble">${state === "done" ? "✓" : i + 1}</div>
      <div class="lbl">${s}</div>
      <div class="date">${reached[s] && state !== "todo" ? fmtDay(reached[s]) : state === "todo" ? "Pending" : "—"}</div>
    </div>`;
  }).join("") + (rejected ? `<div class="step rejected" style="--c:${STAGE_COLORS.Rejected}"><div class="bubble">✕</div><div class="lbl">Rejected</div><div class="date">${reached.Rejected ? fmtDay(reached.Rejected) : ""}</div></div>` : "");
  const first = c.events[0];
  const days = first ? Math.max(0, Math.floor((Date.now() - new Date(first.created_at)) / 86400000)) : 0;
  $("#daysPill").textContent = `${days} day${days === 1 ? "" : "s"} in process`;
  $("#progressSub").textContent = first ? `Added ${fmtDay(first.created_at)} · last update ${fmt(c.events[c.events.length - 1].created_at)}` : "";
  $("#stageSel").innerHTML = STAGES.map((s) => `<option ${s === c.stage ? "selected" : ""}>${s}</option>`).join("");
  const nxt = FLOW[FLOW.indexOf(c.stage) + 1];
  if (nxt) $("#stageSel").value = nxt;

  // ---- comments ----
  $("#commentCount").textContent = c.comments.length ? `(${c.comments.length})` : "";
  $("#comments").innerHTML = c.comments.length ? c.comments.map((m) => `
    <div class="comment">
      <div class="avatar sm" style="background:${m.role === "Interviewer" ? "linear-gradient(135deg,#8b5cf6,#436ee5)" : ""}">${esc(initials(m.author))}</div>
      <div style="flex:1;min-width:0">
        <div class="c-head"><b>${esc(m.author)}</b>${m.role && m.role !== m.author ? `<span class="pill" style="padding:1px 8px;font-size:10.5px">${esc(m.role)}</span>` : ""}
          ${m.stage ? `<span class="small muted">during ${esc(m.stage)}</span>` : ""}<span class="small muted" style="margin-left:auto" title="${esc(m.created_at)}">${fmt(m.created_at)}</span>
          ${BH.role() === "HR" || m.user_id === BH.user.id ? `<button class="btn ghost sm del" data-del="${m.id}" title="Delete comment">✕</button>` : ""}</div>
        <div class="c-body">${esc(m.body)}</div>
      </div>
    </div>`).join("") : `<div class="empty" style="padding:24px">No comments yet. Be the first to add feedback.</div>`;
  $$("[data-del]").forEach((b) => (b.onclick = async () => {
    await api(`/api/comments/${b.dataset.del}`, { method: "DELETE" });
    toast("Comment deleted");
    load();
  }));

  // ---- timeline (events + comments, newest first) ----
  const items = [
    ...c.events.map((e) => ({ at: e.created_at, kind: e.kind, e })),
    // skip comments that are just the note attached to a stage change (already shown on that event)
    ...c.comments.filter((m) => !c.events.some((e) => e.kind === "stage" && e.note && e.note === m.body && e.created_at === m.created_at))
      .map((m) => ({ at: m.created_at, kind: "comment", m })),
  ].sort((a, b) => b.at.localeCompare(a.at));
  $("#timeline").innerHTML = items.map((it) => {
    if (it.kind === "comment") return `<div class="tl" style="--c:#94a3b8"><i></i><div><b>${esc(it.m.author)}</b> commented
      <div class="small muted">${fmt(it.at)}</div><div class="tl-note">“${esc(it.m.body.length > 160 ? it.m.body.slice(0, 160) + "…" : it.m.body)}”</div></div></div>`;
    const e = it.e;
    if (e.kind === "created") return `<div class="tl" style="--c:${STAGE_COLORS.New}"><i></i><div><b>Added to ${esc(c.opening ? c.opening.title : "opening")}</b> by ${esc(e.actor || "—")}
      <div class="small muted">${fmt(it.at)}</div>${e.note ? `<div class="tl-note">${esc(e.note)}</div>` : ""}</div></div>`;
    return `<div class="tl" style="--c:${STAGE_COLORS[e.to_stage] || "#94a3b8"}"><i></i><div>Moved ${e.from_stage ? `from <b>${esc(e.from_stage)}</b> ` : ""}to <b>${esc(e.to_stage)}</b>${e.actor ? ` by ${esc(e.actor)}` : ""}
      <div class="small muted">${fmt(it.at)}</div>${e.note ? `<div class="tl-note">${esc(e.note)}</div>` : ""}</div></div>`;
  }).join("");

  // ---- score card ----
  $("#scoreCard").innerHTML = c.final_score != null ? `
    <div class="card-h"><h2>Resume ranker</h2><span class="small muted">${esc(c.scored_by || "")}</span></div>
    <div class="card-b">
      <div style="display:flex;gap:18px;align-items:center">${BH.ring(c.final_score, 84)}<p style="margin:0;color:var(--ink-2)">${esc(c.summary)}</p></div>
      <div class="scorebars">${[["Skills", c.skills_score], ["Projects / Exp", c.projects_score], ["Education", c.education_score], ["Semantic", c.semantic_score], ["AI fit", c.llm_score]].map(([k, v]) =>
        `<div class="sb"><span>${k}</span><div class="progress"><div style="width:${v ?? 0}%"></div></div><b>${v ?? "—"}</b></div>`).join("")}</div>
      ${c.matched_skills.length ? `<div class="f" style="margin-top:16px">Matched skills</div>${c.matched_skills.map((s) => `<span class="tag good">${esc(s)}</span>`).join("")}` : ""}
      ${c.missing_skills.length ? `<div class="f" style="margin-top:10px">Missing skills</div>${c.missing_skills.map((s) => `<span class="tag bad">${esc(s)}</span>`).join("")}` : ""}
      ${c.strengths ? `<div class="f" style="margin-top:14px">Strengths</div><p style="margin:0;color:var(--ink-2)">${esc(c.strengths)}</p>` : ""}
      ${c.concerns ? `<div class="f" style="margin-top:12px">Concerns</div><p style="margin:0;color:var(--ink-2)">${esc(c.concerns)}</p>` : ""}
    </div>` : `<div class="card-h"><h2>Resume ranker</h2></div><div class="card-b"><div class="notice" style="margin:0">${esc(c.status || "Not scored")}</div></div>`;

  // ---- details ----
  const kv = [["Email", c.email], ["Phone", c.phone], ["Branch", c.branch], ["CGPA", c.cgpa], ["BE %", c.be_percent],
    ["Opening", c.opening && c.opening.title], ["Source file", c.source_file], ["Added", first && fmtDay(first.created_at)]];
  $("#details").innerHTML = kv.filter(([, v]) => v != null && v !== "").map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join("");
}

function lastFlowStage() {
  let last = "New";
  for (const e of c.events) if (FLOW.includes(e.to_stage)) last = e.to_stage;
  return last;
}

$("#moveBtn").onclick = async () => {
  const stage = $("#stageSel").value;
  if (stage === c.stage) return toast(`Already in ${stage}`, true);
  try {
    await api(`/api/candidates/${cid}`, { method: "PATCH", json: { stage, note: $("#stageNote").value } });
    $("#stageNote").value = "";
    toast(`Moved to ${stage}`);
    load();
    BH.loadSideOpenings();
  } catch (e) { toast(e.message, true); }
};

$("#commentForm").onsubmit = async (e) => {
  e.preventDefault();
  const body = $("#commentBody").value.trim();
  if (!body) return;
  try {
    await api(`/api/candidates/${cid}/comments`, { method: "POST", json: { body } });
    $("#commentBody").value = "";
    toast("Comment posted");
    load();
  } catch (err) { toast(err.message, true); }
};
$("#commentBody").addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) $("#commentForm").requestSubmit(); });

syncMe();
load().catch((e) => toast(e.message, true));
