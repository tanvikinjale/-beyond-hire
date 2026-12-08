const { api, esc, $, $$, toast, statusBadge, ago, STAGES, STAGE_COLORS } = BH;
BH.shell("openings");

let openings = [];
let filter = "all";

async function load() {
  openings = await api("/api/openings");
  render();
}

function render() {
  const q = $("#q").value.toLowerCase().trim();
  const open = openings.filter((o) => o.status === "Open");
  const sum = (k) => openings.reduce((a, o) => a + (o.pipeline[k] || 0), 0);
  const pipeline = Object.fromEntries(STAGES.map((s) => [s, sum(s)]));
  const totalCands = openings.reduce((a, o) => a + o.candidates, 0);
  const active = totalCands - pipeline.Hired - pipeline.Rejected;
  const hold = openings.filter((o) => o.status === "On hold").length;
  const closed = openings.filter((o) => o.status === "Closed").length;
  $("#today").textContent = new Date().toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" });
  $("#openPill").textContent = `${open.length} open role${open.length === 1 ? "" : "s"}`;
  $("#countNote").textContent = `${openings.length} total`;
  $("#hero").innerHTML = BH.hero({
    label: "Active candidates ↗",
    big: active.toLocaleString(),
    sub: `In the pipeline right now, spread across <b>${open.length}</b> open role${open.length === 1 ? "" : "s"}`,
    mini: [
      ["Positions to fill", open.reduce((a, o) => a + (o.positions || 0), 0), `${pipeline.Hired} hired so far`],
      ["In interview", pipeline.Interview + pipeline.Offer, `${pipeline.Offer} at offer stage`],
    ],
    stripTitle: `Where the ${totalCands} candidates are`,
    stripSub: "From first screen to hire, across every opening",
    pipeline,
    foot: `<span class="pill green">${open.length} open</span>${hold ? `<span class="pill amber">${hold} on hold</span>` : ""}${closed ? `<span class="pill">${closed} closed</span>` : ""}
      <span>${pipeline.Shortlisted} waiting on shortlist review</span><span class="right">Ranker: resume-ranker pipeline</span>`,
  });

  const rows = openings.filter((o) =>
    (filter === "all" || o.status === filter) &&
    (!q || [o.title, o.department, o.location, o.skills].join(" ").toLowerCase().includes(q)));

  if (!rows.length) {
    $("#list").innerHTML = `<div class="card empty" style="grid-column:1/-1"><div class="big">${openings.length ? "No openings match" : "No openings yet"}</div>
      ${openings.length ? "Try a different search or filter." : BH.role() === "HR" ? "Click <b>Add opening</b> to create your first role." : "HR hasn't posted any roles yet."}</div>`;
    return;
  }
  $("#list").innerHTML = rows.map((o) => {
    const total = o.candidates || 0;
    const seg = STAGES.filter((s) => o.pipeline[s]).map((s) =>
      `<span title="${s}: ${o.pipeline[s]}" style="width:${(100 * o.pipeline[s]) / total}%;background:${STAGE_COLORS[s]}"></span>`).join("");
    return `<a class="card opening" href="/openings/${o.id}">
      <div style="display:flex;gap:12px;align-items:flex-start">
        <div class="ico-box">${esc((o.department || o.title).trim()[0] || "•").toUpperCase()}</div>
        <div style="flex:1;min-width:0"><h2>${esc(o.title)}</h2><div class="muted small">${esc(o.department || "—")}</div></div>${statusBadge(o.status)}
      </div>
      <div class="meta">
        ${o.location ? `<span>📍 ${esc(o.location)}</span>` : ""}<span>💼 ${esc(o.employment_type)}</span>
        ${o.experience ? `<span>⏱ ${esc(o.experience)}</span>` : ""}<span>👥 ${o.positions} position${o.positions > 1 ? "s" : ""}</span>
      </div>
      <div>
        <div class="bar">${seg}</div>
        <div class="small muted" style="margin-top:6px">${total} candidate${total === 1 ? "" : "s"} · ${o.pipeline.Shortlisted} shortlisted · ${o.pipeline.Interview} interviewing</div>
      </div>
      <div class="foot"><span class="small muted">Posted ${ago(o.created_at)}</span><span class="small" style="font-weight:600;color:var(--brand)">View →</span></div>
    </a>`;
  }).join("");
}

$("#q").oninput = render;
$("#filters").onclick = (e) => {
  const b = e.target.closest("[data-f]");
  if (!b) return;
  filter = b.dataset.f;
  $$("#filters .chip-f").forEach((x) => x.classList.toggle("on", x === b));
  render();
};
window.addEventListener("rolechange", render);

const params = new URLSearchParams(location.search);
if (params.get("q")) $("#q").value = params.get("q");

$("#addBtn").onclick = () => {
  const node = $("#formTpl").content.firstElementChild.cloneNode(true);
  document.body.appendChild(node);
  const form = $("form", node);
  const close = () => node.remove();
  $$("[data-x]", node).forEach((b) => (b.onclick = close));
  node.addEventListener("mousedown", (e) => e.target === node && close());
  $("#jdUpload", node).onclick = (e) => { e.preventDefault(); $("#jdFile", node).click(); };
  $("#jdFile", node).onchange = async (e) => {
    const f = e.target.files[0];
    if (!f) return;
    const fd = new FormData();
    fd.append("file", f);
    const btn = $("#jdUpload", node);
    btn.disabled = true;
    try {
      const { text } = await api("/api/extract-text", { method: "POST", body: fd });
      form.description.value = text;
      $("#jdFileName", node).textContent = "✓ " + f.name;
      toast("Job description imported");
    } catch (err) { toast(err.message, true); }
    btn.disabled = false;
    e.target.value = "";
  };
  $("#jdGenerate", node).onclick = async () => {
    const btn = $("#jdGenerate", node);
    const body = Object.fromEntries(new FormData(form));
    if (!body.title.trim()) { form.title.focus(); return toast("Enter a job title first", true); }
    body.positions = Number(body.positions) || 1;
    const before = form.description.value;
    btn.disabled = true; btn.classList.add("loading");
    btn.lastChild.textContent = "Generating…";
    form.description.classList.add("generating");
    try {
      const { text, engine } = await api("/api/generate-jd", { method: "POST", json: body });
      form.description.value = text;
      const note = $("#jdFileName", node);
      note.innerHTML = `✓ ${engine === "template" ? "Drafted from template" : "Generated with AI"}${before.trim() ? ' · <a href="#" data-undo>Undo</a>' : ""}`;
      const undo = $("[data-undo]", note);
      if (undo) undo.onclick = (e) => { e.preventDefault(); form.description.value = before; note.textContent = ""; };
      toast(engine === "template" ? "Drafted from template (Gemini unavailable)" : "Job description generated. Review and edit before saving");
    } catch (err) { toast(err.message, true); }
    btn.disabled = false; btn.classList.remove("loading");
    btn.lastChild.textContent = "Generate with AI";
    form.description.classList.remove("generating");
  };
  form.title.focus();
  form.onsubmit = async (e) => {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(form));
    body.positions = Number(body.positions) || 1;
    try {
      const o = await api("/api/openings", { method: "POST", json: body });
      location.href = `/openings/${o.id}`;
    } catch (err) { toast(err.message, true); }
  };
};

load().catch((e) => toast(e.message, true));
