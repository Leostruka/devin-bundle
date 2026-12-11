/* devin-bundle // atlas — terminal interactions */
(() => {
const D = window.DATA || {};
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => s.replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

/* ---------------- tabs / router ---------------- */
const SECTIONS = ["boot","manual","skills","agents","hooks","scripts","adr","docs","issues","changelog","apps"];
const TAB_COUNT = () => ({
  skills: D.counts?.skills, agents: D.counts?.agents, scripts: D.counts?.scripts,
  adr: D.counts?.adrs, docs: D.counts?.docs, apps: D.counts?.apps, manual: D.counts?.manual,
  issues: (D.issues||[]).reduce((n,g) => n + (g.count - g.resolved), 0) || null,
  hooks: (D.hooks||[]).reduce((n,e) => n + e.hooks.length, 0) || null,
});
const tabCount = TAB_COUNT();
const tabs = $("#tabs");
tabs.innerHTML = SECTIONS.map(s =>
  `<button role="tab" data-sec="${s}" aria-selected="${s==="boot"}">~/${s}${tabCount[s] ? `<span class="tn">${tabCount[s]}</span>` : ""}</button>`).join("");

let _linking = false;
/* lazy section render: heavy grids/tables build on first visit, not on load */
const _rendered = {};
const _renderers = {}; // populated below

function go(sec){
  if(!SECTIONS.includes(sec)) sec = "boot";
  if(!_rendered[sec]){ _rendered[sec] = 1; _renderers[sec]?.(); }
  _linking = true;
  SECTIONS.forEach(s => {
    $("#view-"+s).hidden = s !== sec;
    $(`button[data-sec="${s}"]`).setAttribute("aria-selected", s===sec);
  });
  location.hash = sec === "boot" ? "" : sec;
  curSec = sec;
  const rp = $("#repl-path"); if(rp) rp.textContent = (sec === "boot" ? "~" : "~/" + sec) + "$";
  if(sec === "adr" && !$("#adr-body").innerHTML) openDoc("adr", 0);
  if(sec === "docs" && !$("#docs-body").innerHTML) openDoc("docs", 0);
  if(sec === "manual" && !$("#manual-body").innerHTML) openDoc("manual", 0);
  if(sec !== "boot") document.title = `devin-bundle // atlas — ${sec}`;
  window.scrollTo(0,0);
  _linking = false;
}
tabs.addEventListener("click", e => { const b = e.target.closest("button"); if(b) go(b.dataset.sec); });
addEventListener("hashchange", () => go(location.hash.slice(1) || "boot"));

/* ---------------- boot sequence ---------------- */
const LINES = [
  ["dim","$ devin doctor --verbose"],
  ["ok",`  pass  custom subagent profiles   ${D.counts?.agents ?? "?"} profile(s) loaded`],
  ["ok","  pass  otel exporter environment  no unsupported variables"],
  ["ok","  pass  otel export                off"],
  ["dim",""],
  ["dim","$ cat manifest.json | jq '.skill_count, .agent_count'"],
  ["",`${D.counts?.skills ?? "?"}`],
  ["",`${D.counts?.agents ?? "?"}`],
  ["dim",""],
  ["dim","$ ./install.ps1 -Force"],
  ["ok","  [+] skills        " + `${D.counts?.skills ?? "?"} synced   live=bundle`],
  ["ok","  [+] agents        " + `${D.counts?.agents ?? "?"} profiles`],
  ["ok","  [+] hooks         " + `${(D.hooks||[]).reduce((n,e)=>n+e.hooks.length,0)} hooks rendered from hooks.v1.json`],
  ["ok","  [+] scripts       " + `${D.counts?.scripts ?? "?"} hook scripts`],
  ["warn","  [~] credentials.toml  use -RestoreSecrets to install"],
  ["dim",""],
  ["dim","$ ls .devin/adr | wc -l && ls .devin/docs | wc -l"],
  ["",`${D.counts?.adrs ?? "?"}`],
  ["",`${D.counts?.docs ?? "?"}`],
  ["dim",""],
  ["",`bundle v${D.version ?? "?"} — atlas ready. cd <section> to explore.`],
  ["dim",`built ${D.generated_at ?? "?"}${D.git_sha ? " @ " + D.git_sha : ""}`],
];

const LOGO_DEVIN = ` ____            _          ____                  _ _
|  _ \\  _____   _(_)_ __    | __ ) _   _ _ __   __| | | ___
| | | |/ _ \\ \\ / / | '_ \\   |  _ \\| | | | '_ \\ / _\` | |/ _ \\
| |_| |  __/\\ V /| | | | |  | |_) | |_| | | | | (_| | |  __/
|____/ \\___| \\_/ |_|_| |_|  |____/ \\__,_|_| |_|\\__,_|_|\\___|`;
const LOGO_LEO = ` _        _____   ___   ____   _____  ____   _   _  _  __   _
| |      | ____| / _ \\ / ___| |_   _||  _ \\ | | | || |/ /  / \\
| |      |  _|  | | | |\\___ \\   | |  | |_) || | | || ' /  / _ \\
| |___   | |___ | |_| | ___) |  | |  |  _ < | |_| || . \\ / ___ \\
|_____|  |_____| \\___/ |____/   |_|  |_| \\_\\ \\___/ |_|\\_\\/_/   \\_\\`;

const NOISE = "\\|/-_<>[]{}=+*#%&";
function scrambleSwap(pre, from, to){
  const a = from.split("\n"), b = to.split("\n");
  const rows = Math.max(a.length, b.length);
  const out = [];
  for(let r = 0; r < rows; r++){
    const fa = a[r] || "", fb = b[r] || "";
    const len = Math.max(fa.length, fb.length);
    out.push({fa: fa.padEnd(len), fb: fb.padEnd(len)});
  }
  let frame = 0;
  const frames = 14;
  const tick = () => {
    frame++;
    const prog = frame / frames;
    pre.textContent = out.map(({fa, fb}) =>
      [...fa].map((ca, i) => {
        const reveal = (i / fa.length) < prog * 1.15;
        if(reveal) return fb[i];
        if(fb[i] === " " && ca === " ") return " ";
        return NOISE[(Math.random() * NOISE.length) | 0];
      }).join("")
    ).join("\n");
    if(frame < frames) setTimeout(tick, 40);
    else pre.textContent = to;
  };
  tick();
}
function logoSwap(){
  const pre = $(".logo");
  if(!pre) return;
  let cur = LOGO_DEVIN, showDevin = true;
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  setInterval(() => {
    const next = showDevin ? LOGO_LEO : LOGO_DEVIN;
    if(reduced) pre.textContent = next;
    else scrambleSwap(pre, cur, next);
    cur = next; showDevin = !showDevin;
  }, 5000);
}

function boot(){
  const el = $("#bootlog");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const seen = sessionStorage.getItem("atlas-booted");
  sessionStorage.setItem("atlas-booted","1");
  if(reduced || seen){
    el.innerHTML = LINES.map(([c,t]) => `<span class="${c}">${esc(t) || " "}</span>`).join("\n");
    el.innerHTML += `<div class="dim"><button id="replay" class="lnk">[replay boot]</button></div>`;
    $("#replay")?.addEventListener("click", () => {
      sessionStorage.removeItem("atlas-booted"); el.innerHTML = ""; boot();
    });
    logoSwap();
    return;
  }
  let li = 0, ci = 0, cur;
  const cursor = '<span class="cursor"></span>';
  function step(){
    if(li >= LINES.length){ el.innerHTML += cursor; setTimeout(logoSwap, 4000); return; }
    const [cls, txt] = LINES[li];
    if(!cur){ cur = document.createElement("div"); cur.className = cls; el.appendChild(cur); }
    if(txt === ""){ el.removeChild(cur); el.innerHTML += "<br>"; cur=null; li++; step(); return; }
    cur.textContent = txt.slice(0, ++ci);
    if(ci >= txt.length){ cur=null; ci=0; li++; setTimeout(step, txt.startsWith("$")?60:22); }
    else setTimeout(step, txt.startsWith("$")?18:4);
  }
  step();
}

/* ---------------- skills ---------------- */
const grid = $("#skill-grid");
function skillCard(s){
  return `<button class="card" data-open="skill" data-name="${esc(s.dir)}">
    <span class="cname">${esc(s.name)}</span>
    <span class="cdesc">${esc(s.desc||"")}</span>
    <span class="cmeta"><span class="tag">${s.lines}L</span>${s.vendor?'<span class="tag cy">'+esc(s.vendor)+"</span>":""}</span>
  </button>`;
}
let skillSort = "az";
let _grepT = null;
_renderers.skills = () => {
  grid.innerHTML = (D.skills||[]).map(skillCard).join("");
  $("#skill-count").textContent = `${(D.skills||[]).length} match(es)`;
  $("#skill-q").addEventListener("input", e => {
    clearTimeout(_grepT);
    _grepT = setTimeout(() => {
      const q = e.target.value.trim().toLowerCase();
      let n = 0;
      const rx = q ? new RegExp("("+q.replace(/[.*+?^${}()|[\]\\]/g,"\\$&")+")","ig") : null;
      $$(".card", grid).forEach(c => {
        const s = (D.skills||[]).find(x => x.dir === c.dataset.name);
        const hit = !q || (s.name+" "+s.desc).toLowerCase().includes(q);
        c.style.display = hit ? "" : "none"; if(hit) n++;
        c.querySelector(".cdesc").innerHTML = s && rx ? esc(s.desc||"").replace(rx, "<mark>$1</mark>") : esc(s?.desc||"");
        c.querySelector(".cname").innerHTML = s && rx ? esc(s.name).replace(rx, "<mark>$1</mark>") : esc(s?.name||"");
      });
      $("#skill-count").textContent = `${n} match(es)`;
      $$("#skill-chips button").forEach(b => b.classList.toggle("on", b.dataset.q === q));
    }, 90);
  });
  $("#skill-sort").addEventListener("click", () => {
    skillSort = skillSort === "az" ? "size" : "az";
    $("#skill-sort").textContent = skillSort === "az" ? "az↓" : "sz↓";
    const cards = $$(".card", grid);
    cards.sort((a,b) => {
      const sa = (D.skills||[]).find(x => x.dir === a.dataset.name);
      const sb = (D.skills||[]).find(x => x.dir === b.dataset.name);
      return skillSort === "az" ? sa.name.localeCompare(sb.name) : sb.lines - sa.lines;
    });
    cards.forEach(c => grid.appendChild(c));
  });
  $("#skill-chips").addEventListener("click", e => {
    const b = e.target.closest("button"); if(!b) return;
    const q = $("#skill-q"); q.value = b.dataset.q;
    q.dispatchEvent(new Event("input")); q.focus();
  });
};

/* ---------------- agents ---------------- */
_renderers.agents = () => {
  $("#agent-grid").innerHTML = (D.agents||[]).map(a => `
    <button class="card" data-open="agent" data-name="${esc(a.name)}">
      <span class="cname">${esc(a.name)}</span>
      <span class="cdesc">${esc(a.desc||"")}</span>
      <span class="cmeta">${a.model?`<span class="tag am">${esc(a.model)}</span>`:""}</span>
    </button>`).join("");
};

/* ---------------- apps ---------------- */
_renderers.apps = () => {
  $("#app-grid").innerHTML = (D.apps||[]).map(a => `
    <button class="card" data-open="app" data-name="${esc(a.name)}">
      <span class="cname">${esc(a.name)}</span>
      <span class="cdesc">${esc(a.intent||"")}</span>
      <span class="cmeta">${a.schedule?`<span class="tag am">${esc(a.schedule)}</span>`:""}</span>
    </button>`).join("") || `<div class="dim">no apps under .devin/apps/</div>`;
};

/* ---------------- hooks ---------------- */
_renderers.hooks = () => {
  $("#hooks-flow").innerHTML = (D.hooks||[]).map(ev => `
    <div class="evt"><h3>${esc(ev.event)}</h3><div class="lane">
      ${ev.hooks.map(h => `<div class="hkrow">
        <span class="match">${esc(h.matcher)}</span><span class="arrow">-&gt;</span>
        <span class="cmd">${esc(h.script)}
          <span class="badge to">${h.timeout ?? "?"}s</span>
          ${h.fail_closed?'<span class="badge fc">fail_closed</span>':""}
        </span></div>`).join("")}
    </div></div>`).join("");
};

/* ---------------- scripts ---------------- */
_renderers.scripts = () => {
  $("#script-list").innerHTML = (D.scripts||[]).map(s => `
    <div class="srow"><div class="sf">${s.raw_ref ? `<a href="raw/${esc(s.raw_ref)}" target="_blank" rel="noopener">${esc(s.file)}</a>` : esc(s.file)}</div>
      <div class="sd">${esc(s.doc||"")}</div>
      <div class="sl">${s.lines} lines</div></div>`).join("");
};

/* ---------------- readers (adr / docs) ---------------- */
async function openDoc(kind, i){
  const list = kind === "adr" ? D.adrs : kind === "manual" ? D.manual : D.docs;
  const body = $(`#${kind}-body`), idx = $(`#${kind}-index`);
  if(!list || !list.length){ body.innerHTML = "<p>empty</p>"; return; }
  i = Math.max(0, Math.min(i, list.length-1));
  const d = list[i];
  idx.innerHTML = list.map((x,j) =>
    `<button aria-current="${j===i}" data-kind="${kind}" data-i="${j}">${esc(x.title)}</button>`).join("");
  const meta = `<p style="color:var(--dim);font-size:.8em">${esc(d.file)}${d.raw_ref ? ` · <a href="raw/${esc(d.raw_ref)}" target="_blank" rel="noopener">raw</a>` : ""}</p>`;
  body.innerHTML = meta + `<p class="dim">loading…</p>`;
  const html = await htmlOf(d);
  body.innerHTML = meta + html;
  if(d.has_mermaid) mermaidRun(body);
  body.scrollTop = 0;
}
document.addEventListener("click", e => {
  const b = e.target.closest("#adr-index button, #docs-index button, #manual-index button");
  if(b) openDoc(b.dataset.kind, +b.dataset.i);
});

/* ---------------- changelog ---------------- */
_renderers.changelog = async () => {
  const rows = await Promise.all((D.changelog||[]).map(async r => `
    <div class="rel"><span class="rv">${esc(r.version)}</span>
      <span class="rd">${esc(r.date)}</span>
      <span class="rentries">${r.entries} entr(ies)</span>
      <div class="doc">${await htmlOf(r)}</div></div>`));
  $("#changelog-log").innerHTML = rows.join("");
};

/* ---------------- issues board ---------------- */
let _issueFilter = "all";
function _issueRow(i){
  return `<tr><td class="mono">${i.url ? `<a href="${esc(i.url)}" target="_blank" rel="noopener">${esc(i.file.replace(/\.md$/,""))}</a>` : esc(i.file.replace(/\.md$/,""))}</td>
    <td>${esc(i.title)}</td>
    <td>${i.priority ? `<span class="pri p${esc(i.priority)}">${esc(i.priority)}</span>` : ""}</td>
    <td><span class="st ${i.status==="resolved"?"ok":"op"}">${esc(i.status)||"?"}</span></td>
    <td class="dim">${i.answered?"answered":""}</td></tr>`;
}
function _issueBoard(){
  const groups = (D.issues||[]).map(g => {
    const items = _issueFilter === "all" ? g.items
      : g.items.filter(i => _issueFilter === "resolved" ? i.status === "resolved" : i.status !== "resolved");
    return {...g, items};
  }).filter(g => g.items.length);
  $("#issues-board").innerHTML = groups.map(g => `
    <div class="rel"><span class="rv">${esc(g.group)}</span>
      <span class="rd">${g.resolved}/${g.count} resolved</span>
      <table class="tbl"><tbody>${g.items.map(_issueRow).join("")}</tbody></table></div>`).join("") ||
    `<div class="dim">no issues match filter '${esc(_issueFilter)}'</div>`;
  $$("#issue-chips button").forEach(b => b.classList.toggle("on", b.dataset.f === _issueFilter));
}
_renderers.issues = () => {
  const bar = $("#issue-chips");
  if(bar && !bar.innerHTML){
    bar.innerHTML = ["all","open","resolved"].map(f =>
      `<button data-f="${f}" class="${f==="all"?"on":""}">${f}</button>`).join("");
    bar.addEventListener("click", e => {
      const b = e.target.closest("button"); if(!b) return;
      _issueFilter = b.dataset.f; _issueBoard();
    });
  }
  _issueBoard();
};

/* ---------------- mermaid lazy-load (2MB CDN only when needed) ---------------- */
let _mermaidP = null;
function mermaidReady(){
  if(window.mermaid) return Promise.resolve();
  if(!_mermaidP){
    _mermaidP = new Promise((res, rej) => {
      const s = document.createElement("script");
      s.src = "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js";
      s.onload = res; s.onerror = rej;
      document.head.appendChild(s);
    }).catch(() => { _mermaidP = null; });
  }
  return _mermaidP;
}
function mermaidRun(container){
  const nodes = $$("pre.mermaid", container);
  if(!nodes.length) return;
  mermaidReady().then(() => { try{ mermaid.run({nodes}); }catch(e){} });
}

/* ---------------- modal pager ---------------- */
const modal = $("#modal");
const _htmlCache = new Map();
async function fetchHtml(ref){
  if(!ref) return "";
  if(!_htmlCache.has(ref)){
    _htmlCache.set(ref, fetch("data/"+ref+".html").then(r => r.ok ? r.text() : "<p>failed to load "+esc(ref)+"</p>").catch(() => "<p>failed to load "+esc(ref)+"</p>"));
  }
  return _htmlCache.get(ref);
}
async function htmlOf(it){ return it ? (it.html ?? await fetchHtml(it.html_ref)) : ""; }
let _modalReturnFocus = null;
function openModal(title, html, link, raw){
  _modalReturnFocus = document.activeElement;
  $("#modal-title").textContent = title;
  $("#modal-body").innerHTML = html;
  modal.hidden = false;
  if(link && !_linking){
    _modalHash = link; history.replaceState(null,"",`#${link}`);
  }
  _modalLink = link || null;
  $("#modal-link").style.visibility = link ? "visible" : "hidden";
  const ra = $("#modal-raw");
  if(ra){ if(raw){ ra.href = `raw/${raw}`; ra.style.visibility = "visible"; }
          else ra.style.visibility = "hidden"; }
  $("#modal-close").focus();
  $("#modal-body").scrollTop = 0;
  mermaidRun($("#modal-body"));
}
let _modalHash = null, _modalLink = null;
$("#modal-link").addEventListener("click", async () => {
  if(!_modalLink) return;
  const b = $("#modal-link");
  try{
    await navigator.clipboard.writeText(location.origin + location.pathname + "#" + _modalLink);
    b.textContent = "[copied!]";
  }catch{ b.textContent = "[err]"; }
  setTimeout(() => { b.textContent = "[link]"; }, 1600);
});
function closeModal(){
  modal.hidden = true;
  if(_modalReturnFocus && _modalReturnFocus.focus){ _modalReturnFocus.focus(); _modalReturnFocus = null; }
  if(_modalHash){
    _modalHash = null;
    _linking = true;
    history.replaceState(null,"",curSec === "boot" ? "#" : `#${curSec}`);
    _linking = false;
  }
}
document.addEventListener("click", e => {
  const c = e.target.closest("[data-open]");
  if(c){
    const kind = c.dataset.open, name = c.dataset.name;
    if(kind === "skill"){
      const s = (D.skills||[]).find(x => x.dir === name);
      if(s) htmlOf(s).then(h => openModal(`skills/${s.dir}/SKILL.md`, h, `skill/${s.dir}`, s.raw_ref));
    } else if(kind === "agent"){
      const a = (D.agents||[]).find(x => x.name === name);
      if(a) htmlOf(a).then(h => openModal(`agents/${a.name}.md`, h, `agent/${a.name}`, a.raw_ref));
    } else if(kind === "app"){
      const ap = (D.apps||[]).find(x => x.name === name);
      if(ap) htmlOf(ap).then(h => openModal(ap.file, h, `app/${ap.name}`, ap.raw_ref));
    }
  }
  if(e.target === modal || e.target.id === "modal-close") closeModal();
  if(e.target === $("#palette")) $("#palette").hidden = true;
});

/* ---------------- command palette ---------------- */
const pal = $("#palette"), palIn = $("#pal-input"), palRes = $("#pal-results");
const COMMANDS = [
  ...SECTIONS.map(s => ({label:`cd ${s}`, run:()=>go(s)})),
  ...(D.skills||[]).map(s => ({label:`open ${s.name}`, sub:s.desc?.slice(0,70),
    run:()=>{ htmlOf(s).then(h => openModal(`skills/${s.dir}/SKILL.md`, h, `skill/${s.dir}`, s.raw_ref)); }})),
  ...(D.agents||[]).map(a => ({label:`open agent ${a.name}`, sub:a.desc?.slice(0,70),
    run:()=>{ htmlOf(a).then(h => openModal(`agents/${a.name}.md`, h, `agent/${a.name}`, a.raw_ref)); }})),
  ...(D.apps||[]).map(a => ({label:`open app ${a.name}`, sub:a.intent?.slice(0,70),
    run:()=>{ htmlOf(a).then(h => openModal(a.file, h, `app/${a.name}`)); }})),
  {label:"help", sub:"sections: "+SECTIONS.join(", "), run:()=>palIn.value="cd "},
];
function palShow(v){
  pal.hidden = false; palIn.value = v||""; palIn.focus(); palFilter();
}
function fuzzy(q, s){
  let i = 0, score = 0, streak = 0;
  for(const ch of s){
    if(ch === q[i]){ i++; score += 1 + streak * 2; streak++; }
    else streak = 0;
    if(i >= q.length) return score + (s.length - q.length > 20 ? 0 : 2);
  }
  return i >= q.length ? score : -1;
}
function palFilter(){
  const q = palIn.value.trim().toLowerCase().replace(/^(cd|open)\s+/,"");
  const hits = (q
    ? COMMANDS.map(c => ({c, s: Math.max(fuzzy(q, c.label.toLowerCase()), fuzzy(q, (c.sub||"").toLowerCase()) - 2)}))
        .filter(x => x.s >= 0).sort((a,b) => b.s - a.s).map(x => x.c)
    : COMMANDS).slice(0,14);
  palRes.innerHTML = hits.map((c,i) =>
    `<button data-i="${COMMANDS.indexOf(c)}" class="${i===0?"sel":""}">
      ${esc(c.label)}${c.sub?`<span class="sub">${esc(c.sub)}</span>`:""}</button>`).join("")
    || `<button class="sel">no match — try: skills, hooks, open &lt;name&gt;</button>`;
}
palIn.addEventListener("input", palFilter);
palRes.addEventListener("click", e => {
  const b = e.target.closest("button[data-i]");
  if(b){ COMMANDS[+b.dataset.i].run(); pal.hidden = true; }
});
palIn.addEventListener("keydown", e => {
  if(e.key === "Enter"){
    const b = $("#pal-results button[data-i]");
    if(b){ COMMANDS[+b.dataset.i].run(); pal.hidden = true; }
  }
});

/* ---------------- repl ---------------- */
const repl = $("#repl"), replOut = $("#repl-out"), replPath = $("#repl-path");
const hist = []; let histIdx = -1;
let curSec = "boot";

function rprint(lines){
  replOut.hidden = false;
  for(const [cls, txt] of lines){
    const d = document.createElement("div");
    if(cls) d.className = cls;
    d.textContent = txt === "" ? " " : txt;
    replOut.appendChild(d);
  }
  while(replOut.childElementCount > 200) replOut.firstChild.remove();
  replOut.scrollTop = replOut.scrollHeight;
}
const recho = t => rprint([["r-cmd", `visitor@devin-bundle:${curSec === "boot" ? "~" : "~/" + curSec}$ ${t}`]]);

const DOCTOR_LINES = () => [
  ["r-cmd",`pass  custom subagent profiles   ${D.counts?.agents ?? "?"} profile(s) loaded`],
  ["r-cmd","pass  otel exporter environment   no unsupported variables"],
  ["r-cmd","pass  otel export                 off"],
];
const INSTALL_LINES = () => [
  ["r-cmd",`  [+] skills        ${D.counts?.skills ?? "?"} synced   live=bundle`],
  ["r-cmd",`  [+] agents        ${D.counts?.agents ?? "?"} profiles`],
  ["r-cmd",`  [+] hooks         ${(D.hooks||[]).reduce((n,e)=>n+e.hooks.length,0)} hooks rendered from hooks.v1.json`],
  ["r-cmd",`  [+] scripts       ${D.counts?.scripts ?? "?"} hook scripts`],
  ["r-cmd",`  [+] apps          ${D.counts?.apps ?? 0} registered   .devin/apps/`],
  ["r-amber","  [~] credentials.toml  use -RestoreSecrets to install"],
];

function findThing(q){
  q = (q||"").toLowerCase();
  if(!q) return null;
  const s = (D.skills||[]).find(x => x.dir.toLowerCase()===q || x.name.toLowerCase()===q)
        || (D.skills||[]).find(x => x.dir.toLowerCase().startsWith(q) || x.name.toLowerCase().startsWith(q))
        || (D.skills||[]).find(x => x.dir.toLowerCase().includes(q));
  if(s) return {kind:"skill", s};
  const a = (D.agents||[]).find(x => x.name.toLowerCase()===q)
        || (D.agents||[]).find(x => x.name.toLowerCase().startsWith(q));
  if(a) return {kind:"agent", a};
  const ap = (D.apps||[]).find(x => x.name.toLowerCase()===q)
        || (D.apps||[]).find(x => x.name.toLowerCase().startsWith(q));
  if(ap) return {kind:"app", ap};
  for(const kind of ["adrs","docs"]){
    const list = D[kind]||[];
    const i = list.findIndex(x => x.title.toLowerCase().includes(q) || x.file.toLowerCase().includes(q));
    if(i >= 0) return {kind: kind === "adrs" ? "adr" : "docs", i};
  }
  return null;
}
function openThing(t){
  if(!t) return false;
  if(t.kind === "skill") htmlOf(t.s).then(h => openModal(`skills/${t.s.dir}/SKILL.md`, h, `skill/${t.s.dir}`, t.s.raw_ref));
  else if(t.kind === "agent") htmlOf(t.a).then(h => openModal(`agents/${t.a.name}.md`, h, `agent/${t.a.name}`, t.a.raw_ref));
  else if(t.kind === "app") htmlOf(t.ap).then(h => openModal(t.ap.file, h, `app/${t.ap.name}`, t.ap.raw_ref));
  else if(t.kind === "manual"){ go("manual"); openDoc("manual", t.i); }
  else { go(t.kind === "adr" ? "adr" : "docs"); openDoc(t.kind, t.i); }
  return true;
}

const REPL_HELP = [
  ["","help                    this list"],
  ["","cd <section>            "+SECTIONS.join(" ")],
  ["","ls [section]            list sections or items in a section"],
  ["","cat|open <name>         open a skill, agent, app, adr, or doc"],
  ["","grep <pattern>          filter skills and jump there"],
  ["","doctor                  re-run the boot health check"],
  ["","install                 print the -Force install summary"],
  ["","version                 bundle version"],
  ["","pwd                     current section path"],
  ["","history                 command history"],
  ["","stats                   bundle vitals table"],
  ["","issues                  open GitHub issues/PRs + local ledgers"],
  ["","clear                   clear this scrollback"],
  ["",":q                      try it"],
];

function replRun(raw){
  const line = raw.trim();
  if(!line) return;
  recho(line);
  hist.push(line); histIdx = hist.length;
  const [cmd, ...rest] = line.split(/\s+/);
  const arg = rest.join(" ");
  const c = cmd.toLowerCase();
  const secs = SECTIONS;
  if(c === "help" || c === "?"){ rprint(REPL_HELP); return; }
  if(c === "cd"){
    if(!arg || arg === "~" || arg === ".."){ go("boot"); return; }
    const t = secs.find(s => s === arg) || secs.find(s => s.startsWith(arg));
    if(t) go(t);
    else rprint([["r-err",`cd: no such section: ${arg}`]]);
    return;
  }
  if(secs.includes(c)){ go(c); return; }
  if(c === "ls"){
    if(!arg){
      rprint(secs.map(s => ["r-cyan", `${s}/`]));
      return;
    }
    const t = secs.find(s => s === arg || s.startsWith(arg));
    if(!t){ rprint([["r-err",`ls: no such section: ${arg}`]]); return; }
    if(t === "skills") rprint((D.skills||[]).map(s => ["", s.dir]));
    else if(t === "agents") rprint((D.agents||[]).map(a => ["", a.name]));
    else if(t === "apps") rprint((D.apps||[]).map(a => ["", a.name]));
    else if(t === "manual") rprint((D.manual||[]).map(x => ["", `${x.axis}. ${x.title}`]));
    else if(t === "adr" || t === "docs") rprint((D[t === "adr" ? "adrs" : "docs"]||[]).map(x => ["", x.file]));
    else if(t === "scripts") rprint((D.scripts||[]).map(x => ["", x.file]));
    else if(t === "hooks") rprint((D.hooks||[]).map(e => ["", `${e.event}  (${e.hooks.length} hooks)`]));
    else rprint([["r-dim","nothing to list; it is a rendered view"]]);
    return;
  }
  if(c === "cat" || c === "open"){
    if(!arg){ rprint([["r-err",`${c}: missing operand`]]); return; }
    if(!openThing(findThing(arg))) rprint([["r-err",`${c}: no match: ${arg}`]]);
    return;
  }
  if(c === "grep"){
    if(!arg){ rprint([["r-err","grep: missing pattern"]]); return; }
    go("skills");
    const q = $("#skill-q");
    q.value = arg; q.dispatchEvent(new Event("input"));
    return;
  }
  if(c === "doctor"){ rprint(DOCTOR_LINES()); return; }
  if(c === "install"){ rprint(INSTALL_LINES()); return; }
  if(c === "version" || c === "--version"){
    rprint([["",`devin-bundle v${D.version ?? "?"} · ${D.counts?.skills ?? "?"} skills · ${D.counts?.agents ?? "?"} agents`]]);
    return;
  }
  if(c === "pwd"){ rprint([["",`~/atlas${curSec === "boot" ? "" : "/" + curSec}`]]); return; }
  if(c === "stats"){
    const hookN = (D.hooks||[]).reduce((n,e) => n + e.hooks.length, 0);
    const open = (D.issues||[]).reduce((n,g) => n + (g.count - g.resolved), 0);
    rprint([
      ["r-cyan",`devin-bundle v${D.version ?? "?"}`],
      ["",`  skills ${D.counts?.skills ?? "?"}   agents ${D.counts?.agents ?? "?"}   hooks ${hookN}   scripts ${D.counts?.scripts ?? "?"}`],
      ["",`  adrs ${D.counts?.adrs ?? "?"}      docs ${D.counts?.docs ?? "?"}     apps ${D.counts?.apps ?? 0}    open issues ${open}`],
      ["r-dim",`  built ${D.generated_at ?? "?"}${D.git_sha ? " @ " + D.git_sha : ""}`],
    ]);
    return;
  }
  if(c === "issues"){
    const rows = [];
    for(const g of D.issues||[]){
      rows.push(["r-cyan", `${g.group}  (${g.count - g.resolved} open / ${g.count} total)`]);
      for(const i of g.items.filter(x => x.status !== "resolved").slice(0, 12))
        rows.push(["", `  ${i.file.replace(/\.md$/,"")}  ${i.title}${i.priority ? "  [" + i.priority + "]" : ""}`]);
    }
    rprint(rows.length ? rows : [["r-dim","no open issues"]]);
    return;
  }
  if(c === "history"){ rprint(hist.map((h,i) => ["r-dim",`  ${i+1}  ${h}`])); return; }
  if(c === "matrix"){ matrixRain(); rprint([["r-ok","wake up, neo."]]); return; }
  if(c === "sudo"){ rprint([["r-dim","visitor is not in the sudoers file. this incident will be reported."]]); return; }
  if(c === "clear"){ replOut.innerHTML = ""; replOut.hidden = true; return; }
  if(c === ":q" || c === "exit" || c === "quit"){
    rprint([["r-dim","no escape. there is only the bundle."]]);
    go("boot"); return;
  }
  if(c === "man"){ rprint(REPL_HELP); return; }
  const cand = [...REPL_HELP.map(l=>l[1].split(/\s+/)[0]), ...secs];
  const sug = cand.find(x => x.startsWith(c)) || cand.find(x => x.includes(c));
  rprint([["r-err",`sh: ${cmd}: command not found`]]
    .concat(sug ? [["r-dim",`did you mean '${sug}'?`]] : []));
}

repl.addEventListener("keydown", e => {
  if(e.key === "Escape"){ repl.blur(); e.preventDefault(); }
  else if(e.key === "Enter"){ replRun(repl.value); repl.value = ""; }
  else if(e.key === "ArrowUp"){ if(histIdx > 0){ repl.value = hist[--histIdx]; } e.preventDefault(); }
  else if(e.key === "ArrowDown"){
    histIdx = Math.min(histIdx+1, hist.length);
    repl.value = hist[histIdx] ?? "";
    e.preventDefault();
  }
  else if(e.key === "Tab"){
    e.preventDefault();
    const v = repl.value, parts = v.split(/\s+/);
    if(parts.length <= 1){
      const names = ["help","cd","ls","cat","open","grep","doctor","install","version","pwd","history","matrix","sudo","clear",":q",...SECTIONS];
      const m = names.filter(n => n.startsWith(v));
      if(m.length === 1) repl.value = m[0] + " ";
      else if(m.length) rprint([["r-dim", m.join("   ")]]);
    } else if(parts[0] === "cd"){
      const m = SECTIONS.filter(s => s.startsWith(parts[1] || ""));
      if(m.length === 1) repl.value = `cd ${m[0]}`;
      else if(m.length) rprint([["r-dim", m.join("   ")]]);
    } else if(["cat","open"].includes(parts[0])){
      const q = parts[1] || "";
      const m = (D.skills||[]).map(s => s.dir).filter(n => n.startsWith(q));
      if(m.length === 1) repl.value = `${parts[0]} ${m[0]}`;
      else if(m.length && m.length <= 12) rprint([["r-dim", m.join("   ")]]);
    }
  }
});

/* ---------------- keys ---------------- */
document.addEventListener("keydown", e => {
  const typing = /input|textarea/i.test(e.target.tagName);
  if((e.key === "/" && !typing) || (e.ctrlKey && e.key.toLowerCase() === "k")){
    e.preventDefault(); palShow(); return;
  }
  if(e.key === "Escape"){ pal.hidden = true; closeModal(); return; }
  if(e.key === "q" && !typing && !modal.hidden){ closeModal(); return; }
  if(typing || !modal.hidden || !pal.hidden) return;
  if((curSec === "adr" || curSec === "docs" || curSec === "manual") && ["[","]","j","k","ArrowLeft","ArrowRight"].includes(e.key)){
    const list = D[curSec === "adr" ? "adrs" : curSec === "manual" ? "manual" : "docs"] || [];
    const idx = [...$(`#${curSec}-index`).children].findIndex(b => b.getAttribute("aria-current") === "true");
    const dir = ["[","k","ArrowLeft"].includes(e.key) ? -1 : 1;
    const next = Math.max(0, Math.min(list.length - 1, (idx < 0 ? 0 : idx) + dir));
    openDoc(curSec, next); e.preventDefault(); return;
  }
  const n = +e.key;
  if(e.key === "0" && SECTIONS.length >= 10){ go(SECTIONS[SECTIONS.length-1]); return; }
  if(n >= 1 && n <= SECTIONS.length){ go(SECTIONS[n-1]); return; }
  // type-anywhere: printable chars drop into the repl like a real terminal
  if(e.key.length === 1 && !e.ctrlKey && !e.altKey && !e.metaKey){
    repl.focus();
    repl.value += e.key;
    e.preventDefault();
  }
});

/* ---------------- hero find ---------------- */
const HERO = (() => {
  const q = $("#hero-q"), out = $("#hero-results");
  if(!q || !out) return;
  const corpus = [
    ...(D.skills||[]).map(s => ({k:"skill", n:s.dir, d:s.desc, run:()=>htmlOf(s).then(h => openModal(`skills/${s.dir}/SKILL.md`, h, `skill/${s.dir}`, s.raw_ref))})),
    ...(D.agents||[]).map(a => ({k:"agent", n:a.name, d:a.desc, run:()=>htmlOf(a).then(h => openModal(`agents/${a.name}.md`, h, `agent/${a.name}`, a.raw_ref))})),
    ...(D.apps||[]).map(a => ({k:"app", n:a.name, d:a.intent, run:()=>htmlOf(a).then(h => openModal(a.file, h, `app/${a.name}`))})),
    ...(D.adrs||[]).map((x,i) => ({k:"adr", n:x.title, d:x.file, run:()=>{go("adr");openDoc("adr",i);}})),
    ...(D.docs||[]).map((x,i) => ({k:"doc", n:x.title, d:x.file, run:()=>{go("docs");openDoc("docs",i);}})),
    ...(D.manual||[]).map((x,i) => ({k:"manual", n:x.title, d:x.file, run:()=>{go("manual");openDoc("manual",i);}})),
    ...(D.scripts||[]).map(s => ({k:"script", n:s.file, d:s.doc, run:()=>go("scripts")})),
  ];
  const render = () => {
    const v = q.value.trim().toLowerCase();
    if(v.length < 2){ out.innerHTML = ""; return; }
    const hits = corpus.filter(c =>
      c.n.toLowerCase().includes(v) || (c.d||"").toLowerCase().includes(v)).slice(0,8);
    out.innerHTML = hits.map((c,i) =>
      `<button class="hcard" data-i="${corpus.indexOf(c)}"><span class="hk">${c.k}</span><span class="hn">${esc(c.n)}</span><span class="hd">${esc((c.d||"").slice(0,110))}</span></button>`).join("")
      || `<div class="hnone">no match for '${esc(v)}' — try the palette (<kbd>/</kbd>)</div>`;
  };
  q.addEventListener("input", render);
  q.addEventListener("keydown", e => {
    if(e.key === "Enter"){ const b = $(".hcard", out); if(b) corpus[+b.dataset.i].run(); }
  });
  out.addEventListener("click", e => {
    const b = e.target.closest(".hcard"); if(b) corpus[+b.dataset.i].run();
  });
})();

/* ---------------- copy CTA ---------------- */
$("#cta-copy")?.addEventListener("click", async () => {
  const b = $("#cta-copy");
  try{
    await navigator.clipboard.writeText($("#cta-cmd").textContent);
    b.textContent = "[copied!]"; b.classList.add("copied");
  }catch{ b.textContent = "[select+ctrl-c]"; }
  setTimeout(() => { b.textContent = "[copy]"; b.classList.remove("copied"); }, 1600);
});

/* ---------------- init ---------------- */
$("#tb-version").innerHTML = `v<b>${esc(D.version||"?")}</b> · ${D.counts?.skills??"?"} skills · ${D.counts?.agents??"?"} agents · built ${esc(D.generated_at||"?")}${D.git_sha ? "@" + esc(D.git_sha) : ""}`;

/* theme toggle: phosphor -> amber -> mono (persisted) */
const THEMES = [["","◐ phosphor"],["amber","◑ amber"],["mono","◒ mono"]];
{
  const html = document.documentElement, btn = $("#theme-toggle");
  let ti = Math.max(0, THEMES.findIndex(t => t[0] === localStorage.getItem("atlas-theme")));
  const apply = () => {
    const [v,label] = THEMES[ti];
    v ? html.setAttribute("data-theme", v) : html.removeAttribute("data-theme");
    btn.textContent = label; localStorage.setItem("atlas-theme", v);
  };
  apply();
  btn.addEventListener("click", () => { ti = (ti+1) % THEMES.length; apply(); });
}
/* easter egg: matrix rain overlay, ~4s, respects reduced-motion */
function matrixRain(){
  if(matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const cv = document.createElement("canvas");
  cv.id = "matrix-rain"; document.body.appendChild(cv);
  const ctx = cv.getContext("2d");
  cv.width = innerWidth; cv.height = innerHeight;
  const cols = Math.floor(cv.width/14), drops = Array(cols).fill(0).map(() => Math.random()*-40|0);
  const chars = "devin-bundle01<>/#$";
  const acc = getComputedStyle(document.documentElement).getPropertyValue("--green").trim() || "#33ff66";
  const t0 = performance.now();
  (function frame(t){
    ctx.fillStyle = "rgba(0,0,0,.14)"; ctx.fillRect(0,0,cv.width,cv.height);
    ctx.fillStyle = acc; ctx.font = "14px monospace";
    drops.forEach((y,i) => {
      ctx.fillText(chars[Math.random()*chars.length|0], i*14, y*14);
      drops[i] = y*14 > cv.height && Math.random() > .97 ? 0 : y+1;
    });
    if(t - t0 < 3800) requestAnimationFrame(frame); else cv.remove();
  })(t0);
}

const _h = location.hash.slice(1);
if(/^(skill|agent|app|adr|doc|manual)\//.test(_h)){
  const [kind, name] = _h.split("/", 2);
  _linking = true;
  if(kind === "skill"){ const s = (D.skills||[]).find(x => x.dir === name || x.name === name);
    if(s){ go("skills"); _linking = true; htmlOf(s).then(h => openModal(`skills/${s.dir}/SKILL.md`, h)); _modalHash = _h; } else go("skills"); }
  else if(kind === "agent"){ const a = (D.agents||[]).find(x => x.name === name);
    if(a){ go("agents"); _linking = true; htmlOf(a).then(h => openModal(`agents/${a.name}.md`, h)); _modalHash = _h; } else go("agents"); }
  else if(kind === "app"){ const ap = (D.apps||[]).find(x => x.name === name);
    if(ap){ go("apps"); _linking = true; htmlOf(ap).then(h => openModal(ap.file, h)); _modalHash = _h; } else go("apps"); }
  else if(kind === "manual"){
    const i = (D.manual||[]).findIndex(x =>
      x.title.toLowerCase().includes(name.toLowerCase()) || String(x.axis) === name);
    go("manual"); if(i >= 0) openDoc("manual", i);
  }
  else if(kind === "adr" || kind === "doc"){
    const k = kind === "adr" ? "adr" : "docs";
    const i = (D[k === "adr" ? "adrs" : "docs"]||[]).findIndex(x =>
      x.title.toLowerCase().includes(name.toLowerCase()) || x.file.includes(name));
    go(k); if(i >= 0) openDoc(k, i);
  }
  _linking = false;
} else {
  go(_h || "boot");
}
boot();
if("serviceWorker" in navigator &&
   (location.protocol === "https:" || location.hostname === "localhost")){
  navigator.serviceWorker.register("sw.js").catch(() => {});
}
})();
