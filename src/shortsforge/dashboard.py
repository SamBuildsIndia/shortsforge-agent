"""Embedded web dashboard (single HTML page, no external CDN/assets).

Hindi + English labels throughout, so the tool is usable by Hindi-speaking
creators while still teaching standard English software terms.
"""

from __future__ import annotations

DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="hi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ShortsForge Agent — AI Video + Voice Planner</title>
<style>
  :root{--bg:#0f1220;--card:#1a1f36;--card2:#232a47;--text:#eef0ff;--muted:#a7add6;
        --accent:#ffb020;--accent2:#4cc9f0;--ok:#2ecc71;--warn:#ffb020;--err:#ff5c5c;
        --border:#313a63}
  *{box-sizing:border-box}
  body{margin:0;font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
       background:linear-gradient(160deg,#0f1220,#171c33 55%,#101527);color:var(--text)}
  header{padding:1.4rem 1.2rem .6rem;max-width:1180px;margin:auto}
  h1{margin:0;font-size:1.7rem} h1 .forge{color:var(--accent)}
  .tagline{color:var(--muted);margin:.35rem 0 0}
  main{max-width:1180px;margin:auto;padding:1rem 1.2rem 3rem;display:grid;gap:1rem}
  .card{background:var(--card);border:1px solid var(--border);border-radius:14px;padding:1rem 1.1rem}
  .card h2{margin:.1rem 0 .8rem;font-size:1.1rem}
  .card h2 .en{color:var(--muted);font-weight:500;font-size:.85rem}
  textarea{width:100%;min-height:210px;background:#0c0f1d;color:var(--text);
           border:1px solid var(--border);border-radius:10px;padding:.7rem;
           font-family:ui-monospace,Consolas,monospace;font-size:.85rem}
  .row{display:flex;flex-wrap:wrap;gap:.6rem;align-items:center;margin-top:.7rem}
  label{color:var(--muted);font-size:.9rem}
  select,input[type=number]{background:#0c0f1d;color:var(--text);border:1px solid var(--border);
           border-radius:8px;padding:.45rem .6rem}
  button{background:var(--card2);color:var(--text);border:1px solid var(--border);
         border-radius:9px;padding:.55rem 1rem;cursor:pointer;font-size:.95rem}
  button:hover{border-color:var(--accent2)}
  button.primary{background:var(--accent);color:#20160a;border-color:var(--accent);font-weight:700}
  button:disabled{opacity:.5;cursor:wait}
  .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:.7rem}
  .stat{background:var(--card2);border-radius:10px;padding:.7rem}
  .stat .v{font-size:1.35rem;font-weight:700}
  .stat .k{color:var(--muted);font-size:.8rem}
  .issue{padding:.45rem .7rem;border-radius:8px;margin:.35rem 0;font-size:.92rem}
  .issue.error{background:rgba(255,92,92,.14);border:1px solid var(--err)}
  .issue.warning{background:rgba(255,176,32,.12);border:1px solid var(--warn)}
  .issue.ok{background:rgba(46,204,113,.12);border:1px solid var(--ok)}
  .timeline{display:flex;gap:3px;margin:.6rem 0}
  .seg{background:linear-gradient(180deg,var(--accent2),#2b7fb8);border-radius:6px;
       min-height:44px;padding:.3rem .4rem;font-size:.72rem;color:#06121c;font-weight:600;
       overflow:hidden}
  table{width:100%;border-collapse:collapse;font-size:.9rem}
  th,td{text-align:left;padding:.45rem .5rem;border-bottom:1px solid var(--border);vertical-align:top}
  th{color:var(--muted);font-weight:600}
  pre{background:#0c0f1d;border:1px solid var(--border);border-radius:10px;padding:.7rem;
      white-space:pre-wrap;word-break:break-word;font-size:.82rem;max-height:320px;overflow:auto}
  .muted{color:var(--muted);font-size:.88rem}
  .hidden{display:none}
  .hist-item{display:flex;justify-content:space-between;gap:.6rem;align-items:center;
             padding:.5rem .2rem;border-bottom:1px solid var(--border)}
  .badge{display:inline-block;background:var(--card2);border:1px solid var(--border);
         border-radius:999px;padding:.1rem .55rem;font-size:.75rem;color:var(--muted)}
  @media(max-width:640px){h1{font-size:1.35rem}}
</style>
</head>
<body>
<header>
  <h1>Shorts<span class="forge">Forge</span> Agent</h1>
  <p class="tagline">AI video + voice Shorts planner — कहानी डालो, पूरा production plan पाओ
     (scenes, narration timing, subtitles, credits quota, prompts, upload pack).</p>
</header>
<main>
  <section class="card">
    <h2>1. कहानी / Story JSON</h2>
    <textarea id="story" spellcheck="false"
      placeholder='{"title":"...","language":"hi","hook":"...","characters":[...],"scenes":[{"narration":"...","visual":"...","duration":8,"motion":"true-motion"}]}'></textarea>
    <div class="row">
      <button id="loadSample" type="button">नमूना कहानी लोड करो · Load sample</button>
      <label>फ़ाइल चुनो · Upload .json/.md
        <input id="file" type="file" accept=".json,.md,.markdown,.txt">
      </label>
    </div>
    <div class="row">
      <label>Provider
        <select id="provider"></select>
      </label>
      <label>रोज़ के credits · Daily credits
        <input id="daily" type="number" min="0" step="1" placeholder="default">
      </label>
      <button id="validateBtn" type="button">जाँचो · Validate</button>
      <button id="planBtn" type="button" class="primary">Plan बनाओ · Build plan</button>
    </div>
    <p id="status" class="muted" role="status"></p>
  </section>

  <section class="card hidden" id="resultCard">
    <h2>2. नतीजा · Result <span class="en" id="resultTitle"></span></h2>
    <div class="grid" id="stats"></div>
    <div id="issues"></div>
    <h3>Timeline · दृश्य क्रम</h3>
    <div class="timeline" id="timeline"></div>
    <div style="overflow-x:auto"><table id="sceneTable"></table></div>
  </section>

  <section class="card hidden" id="quotaCard">
    <h2>3. Credits का हिसाब · Provider quota</h2>
    <div style="overflow-x:auto"><table id="quotaTable"></table></div>
    <p class="muted">ये planning estimates हैं — credits खर्च करने से पहले provider की site पर
       current pricing ज़रूर check करो. Providers are planning data, not live integrations.</p>
  </section>

  <section class="card hidden" id="promptCard">
    <h2>4. Generation prompts · हर scene का prompt</h2>
    <div id="prompts"></div>
  </section>

  <section class="card hidden" id="subCard">
    <h2>5. Subtitles · उपशीर्षक <span class="en" id="cueCount"></span></h2>
    <div style="overflow-x:auto"><table id="cueTable"></table></div>
    <div class="row">
      <button type="button" data-dl="srt">SRT download</button>
      <button type="button" data-dl="vtt">VTT download</button>
      <button type="button" data-dl="report">Report (.md) download</button>
      <button type="button" data-dl="plan">Plan JSON download</button>
    </div>
    <p class="muted" id="voiceNote"></p>
  </section>

  <section class="card hidden" id="uploadCard">
    <h2>6. Upload pack · शीर्षक, विवरण, hashtags</h2>
    <pre id="uploadPack"></pre>
  </section>

  <section class="card">
    <h2>पुराने projects · History <span class="en">(SQLite, सिर्फ़ इस computer पर · local only, no login)</span></h2>
    <div id="history"><p class="muted">लोड हो रहा है…</p></div>
  </section>
</main>
<script>
"use strict";
const $ = id => document.getElementById(id);
let lastPlan = null;

function esc(s){return String(s ?? "").replace(/[&<>"']/g,
  c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}
function setStatus(msg){ $("status").textContent = msg; }

async function api(path, options){
  const res = await fetch(path, options);
  let data = null;
  try { data = await res.json(); } catch(e) { /* non-JSON */ }
  if(!res.ok){
    const msg = data && data.error ? data.error.message : ("HTTP " + res.status);
    throw new Error(msg);
  }
  return data;
}
function payload(){
  const text = $("story").value.trim();
  if(!text) throw new Error("पहले कहानी का JSON डालो या sample load करो.");
  let body;
  if(text.startsWith("{")){
    try { body = {project: JSON.parse(text)}; }
    catch(e){ throw new Error("JSON सही नहीं है: " + e.message); }
  } else {
    body = {markdown: text};
  }
  body.provider = $("provider").value;
  const daily = $("daily").value;
  if(daily !== "") body.daily_credits = Number(daily);
  return body;
}
async function loadProviders(){
  const data = await api("/api/providers");
  $("provider").innerHTML = data.providers.map(p =>
    `<option value="${esc(p.id)}">${esc(p.name)} (${p.clip_seconds}s/clip)</option>`).join("");
}
async function loadSample(){
  const data = await api("/api/sample");
  $("story").value = JSON.stringify(data.project, null, 2);
  setStatus("नमूना कहानी लोड हो गई. अब Plan बनाओ दबाओ.");
}
function renderIssues(issues){
  if(!issues.length)
    return '<div class="issue ok">सब ठीक है · No errors or warnings. Plan clean hai.</div>';
  return issues.map(i =>
    `<div class="issue ${esc(i.level)}">[${esc(i.level)}] ` +
    `${i.scene_index < 0 ? "project" : "scene " + (i.scene_index + 1)}: ${esc(i.message)}</div>`
  ).join("");
}
function renderSummary(summary, issues){
  $("resultCard").classList.remove("hidden");
  $("resultTitle").textContent = "— " + summary.title;
  const stats = [
    [summary.scene_count, "Scenes · दृश्य"],
    [summary.total_seconds.toFixed(1) + "s", "Runtime · कुल समय"],
    [summary.language, "Language · भाषा"],
    [summary.error_count, "Errors · गलतियाँ"],
    [summary.warning_count, "Warnings · चेतावनी"],
    [summary.ok ? "Ready" : "Fix needed", "Status · स्थिति"],
  ];
  $("stats").innerHTML = stats.map(([v,k]) =>
    `<div class="stat"><div class="v">${esc(v)}</div><div class="k">${esc(k)}</div></div>`).join("");
  $("issues").innerHTML = renderIssues(issues);
}
function renderPlan(plan){
  lastPlan = plan;
  renderSummary(plan.summary, plan.issues);
  const total = plan.summary.total_seconds || 1;
  $("timeline").innerHTML = plan.scenes.map(s =>
    `<div class="seg" style="flex:${Math.max(s.duration/total*100,4)}" ` +
    `title="${esc(s.narration)}">${s.index+1}<br>${s.start.toFixed(0)}–${s.end.toFixed(0)}s</div>`
  ).join("");
  $("sceneTable").innerHTML =
    "<tr><th>#</th><th>समय · Time</th><th>Narration · आवाज़ की line</th>" +
    "<th>अनुमान · Est.</th><th>Visual</th><th>Speaker</th></tr>" +
    plan.scenes.map(s => `<tr><td>${s.index+1}</td><td>${s.start.toFixed(1)}–${s.end.toFixed(1)}s</td>` +
      `<td>${esc(s.narration)}</td><td>${s.estimated_narration_seconds.toFixed(1)}s / ${s.duration}s</td>` +
      `<td>${esc(s.visual)}</td><td>${esc(s.speaker)}</td></tr>`).join("");

  $("quotaCard").classList.remove("hidden");
  $("quotaTable").innerHTML =
    "<tr><th>Provider</th><th>Clips</th><th>Credits</th><th>आज · Today</th>" +
    "<th>बाद में · Later</th><th>दिन · Days</th><th>Watermark</th></tr>" +
    Object.values(plan.quotas).map(q =>
      `<tr${q.provider===plan.quota.provider?' style="outline:1px solid var(--accent)"':""}>` +
      `<td>${esc(q.provider_name)}</td><td>${q.clips_total}</td><td>${q.credits_total}</td>` +
      `<td>${q.clips_today}</td><td>${q.clips_later}</td>` +
      `<td>${q.days_needed || "—"}</td><td>${esc(q.watermark)}</td></tr>`).join("");

  $("promptCard").classList.remove("hidden");
  $("prompts").innerHTML = plan.scenes.map(s =>
    `<p class="muted">Scene ${s.index+1}</p><pre>${esc(s.generation_prompt)}</pre>`).join("");

  $("subCard").classList.remove("hidden");
  $("cueCount").textContent = "— " + plan.subtitles.cues.length + " cues";
  $("cueTable").innerHTML = "<tr><th>#</th><th>Start</th><th>End</th><th>Text</th></tr>" +
    plan.subtitles.cues.map(c =>
      `<tr><td>${c.index}</td><td>${c.start.toFixed(2)}s</td><td>${c.end.toFixed(2)}s</td>` +
      `<td>${esc(c.text)}</td></tr>`).join("");
  $("voiceNote").textContent = "Voice: " + plan.voice.note;

  const up = plan.upload_pack;
  $("uploadCard").classList.remove("hidden");
  $("uploadPack").textContent =
    up.title + "\n\n" + up.description + "\n\n" + up.hashtags.join(" ") +
    "\n\nPinned comment: " + up.pinned_comment + "\nDisclosure: " + up.ai_disclosure;
}
function download(name, text, type){
  const url = URL.createObjectURL(new Blob([text], {type: type || "text/plain"}));
  const a = document.createElement("a");
  a.href = url; a.download = name; a.click();
  URL.revokeObjectURL(url);
}
document.querySelectorAll("[data-dl]").forEach(btn => btn.addEventListener("click", () => {
  if(!lastPlan) return;
  const kind = btn.dataset.dl;
  if(kind === "srt") download("subtitles.srt", lastPlan.subtitles.srt);
  if(kind === "vtt") download("subtitles.vtt", lastPlan.subtitles.vtt, "text/vtt");
  if(kind === "report") download("report.md", lastPlan.report_md, "text/markdown");
  if(kind === "plan") download("plan.json", JSON.stringify(lastPlan, null, 2), "application/json");
}));

async function loadHistory(){
  try{
    const data = await api("/api/history");
    if(!data.projects.length){
      $("history").innerHTML = '<p class="muted">अभी कोई saved project नहीं है. Plan बनाते ही यहाँ save हो जाएगा.</p>';
      return;
    }
    $("history").innerHTML = data.projects.map(p =>
      `<div class="hist-item"><div><strong>${esc(p.title)}</strong> ` +
      `<span class="badge">${esc(p.language)}</span> <span class="badge">${p.scene_count} scenes</span> ` +
      `<span class="badge">${Number(p.total_seconds).toFixed(0)}s</span><br>` +
      `<span class="muted">#${p.id} · ${esc(p.provider)} · ${esc(p.created_at)}</span></div>` +
      `<div><button type="button" data-view="${p.id}">खोलो · Open</button> ` +
      `<button type="button" data-del="${p.id}">हटाओ · Delete</button></div></div>`).join("");
    document.querySelectorAll("[data-view]").forEach(b => b.addEventListener("click", async () => {
      const rec = await api("/api/history/" + b.dataset.view);
      $("story").value = JSON.stringify(rec.project, null, 2);
      renderPlan(rec.plan);
      setStatus("History से project खुल गया: " + rec.title);
      window.scrollTo({top:0, behavior:"smooth"});
    }));
    document.querySelectorAll("[data-del]").forEach(b => b.addEventListener("click", async () => {
      await api("/api/history/" + b.dataset.del, {method:"DELETE"});
      loadHistory();
    }));
  }catch(e){ $("history").innerHTML = '<p class="muted">History load नहीं हुई: ' + esc(e.message) + "</p>"; }
}

$("loadSample").addEventListener("click", () => loadSample().catch(e => setStatus(e.message)));
$("file").addEventListener("change", ev => {
  const f = ev.target.files[0];
  if(!f) return;
  f.text().then(t => { $("story").value = t; setStatus("फ़ाइल लोड हो गई: " + f.name); });
});
$("validateBtn").addEventListener("click", async () => {
  try{
    setStatus("जाँच चल रही है…");
    const data = await api("/api/validate", {method:"POST",
      headers:{"Content-Type":"application/json"}, body: JSON.stringify(payload())});
    renderSummary(data.summary, data.issues);
    setStatus(data.summary.ok ? "जाँच पूरी: कोई error नहीं." : "जाँच पूरी: errors ठीक करो.");
  }catch(e){ setStatus("Error: " + e.message); }
});
$("planBtn").addEventListener("click", async () => {
  const btn = $("planBtn"); btn.disabled = true;
  try{
    setStatus("Plan बन रहा है…");
    const data = await api("/api/plan", {method:"POST",
      headers:{"Content-Type":"application/json"}, body: JSON.stringify(payload())});
    renderPlan(data);
    setStatus(data.summary.ok
      ? "Plan तैयार है और history में save हो गया (id " + (data.history_id ?? "—") + ")."
      : "Plan बना, लेकिन पहले errors ठीक करो — history में save नहीं हुआ.");
    loadHistory();
  }catch(e){ setStatus("Error: " + e.message); }
  finally{ btn.disabled = false; }
});

loadProviders().then(loadSample).catch(e => setStatus(e.message));
loadHistory();
</script>
</body>
</html>
"""
