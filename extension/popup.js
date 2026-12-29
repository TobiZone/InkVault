const READER_URL = "http://127.0.0.1:8765";

const tabListEl = document.getElementById("tab-list");
const tabSearchEl = document.getElementById("tab-search");
const statusEl = document.getElementById("status");
const statusEtaEl = document.getElementById("status-eta");
const progTrackEl = document.getElementById("prog-track");
const progFillEl = document.getElementById("prog-fill");
const connBadgeEl = document.getElementById("conn-badge");
const existingBannerEl = document.getElementById("existing-banner");
const existingTitleEl = document.getElementById("existing-title");
const existingUpdateBtn = document.getElementById("existing-update-btn");

const optDiscover = document.getElementById("opt-discover");
const optInstant = document.getElementById("opt-instant");
const optCombine = document.getElementById("opt-combine");
const sendUrlsBtn = document.getElementById("send-urls-btn");
const stopJobBtn = document.getElementById("stop-job-btn");
const copyLogBtn = document.getElementById("copy-log-btn");

if (copyLogBtn) {
  let copyResetTimer = null;
  copyLogBtn.addEventListener("click", async () => {
    try {
      const data = await chrome.storage.local.get("inkvault_last_log");
      const txt = data?.inkvault_last_log || "Noch kein Log vorhanden.";
      await navigator.clipboard.writeText(txt);
      copyLogBtn.textContent = "✓ Log kopiert";
      copyLogBtn.classList.add("copied-ok");
      setStatus("📋 Letztes Debug-Log in Zwischenablage kopiert!", "ok");
      if (copyResetTimer) clearTimeout(copyResetTimer);
      copyResetTimer = setTimeout(() => {
        copyLogBtn.textContent = "📋";
        copyLogBtn.classList.remove("copied-ok");
      }, 2200);
    } catch (e) {
      setStatus("⚠ Log konnte nicht kopiert werden.", "err");
    }
  });
}

function setRunningUi(running) {
  sendUrlsBtn.disabled = running;
  stopJobBtn.classList.toggle("hidden", !running);
}

stopJobBtn.addEventListener("click", async () => {
  stopJobBtn.disabled = true;
  setStatus("⏹ Breche ab…");
  try {
    await chrome.runtime.sendMessage({ type: "STOP_ACTIVE_JOB" });
  } catch {}
  setTimeout(() => { stopJobBtn.disabled = false; }, 1000);
});

let loadedTabs = [];
let selectedTabIds = new Set();
let existingMatchBook = null;

const STORY_SITES = [
  { re: /archiveofourown\.org/i, label: "AO3", cls: "ao3" },
  { re: /forums\.spacebattles\.com/i, label: "SB", cls: "sb" },
  { re: /forums\.sufficientvelocity\.com/i, label: "SV", cls: "sb" },
  { re: /forum\.questionablequesting\.com/i, label: "QQ", cls: "sb" },
  { re: /royalroad\.com/i, label: "RR", cls: "rr" },
  { re: /fanfiction\.net/i, label: "FFN", cls: "" },
  { re: /reddit\.com/i, label: "Reddit", cls: "reddit" },
  { re: /scribblehub\.com/i, label: "SH", cls: "" },
  { re: /wattpad\.com/i, label: "Wattpad", cls: "" },
  { re: /webnovel\.com/i, label: "WN", cls: "" },
  { re: /fiction\.live/i, label: "FL", cls: "" },
];

function detectStorySite(url) {
  for (const s of STORY_SITES) {
    if (s.re.test(url || "")) return s;
  }
  return null;
}

function normalizeUrl(u) {
  try {
    const parsed = new URL(u);
    return (parsed.hostname.replace(/^www\./, "") + parsed.pathname.replace(/\/+$/, "")).toLowerCase();
  } catch {
    return String(u || "").trim().toLowerCase();
  }
}

function setStatus(msg, cls = "") {
  statusEl.textContent = msg;
  statusEl.className = "status " + cls;
}

function setEta(etaText = "") {
  if (!statusEtaEl) return;
  if (etaText) {
    statusEtaEl.textContent = `⏱ ${etaText}`;
    statusEtaEl.classList.remove("hidden");
  } else {
    statusEtaEl.textContent = "";
    statusEtaEl.classList.add("hidden");
  }
}

function setProgress(pct) {
  if (pct === null) {
    progTrackEl.classList.add("hidden");
    progFillEl.style.width = "0%";
  } else {
    progTrackEl.classList.remove("hidden");
    progFillEl.style.width = `${Math.max(5, Math.min(100, pct))}%`;
  }
}

// Persist toggle preferences
async function loadPrefs() {
  try {
    const data = await chrome.storage.local.get(["optDiscover", "optInstant", "optCombine"]);
    if (typeof data.optDiscover === "boolean") optDiscover.checked = data.optDiscover;
    if (typeof data.optInstant === "boolean") optInstant.checked = data.optInstant;
    if (typeof data.optCombine === "boolean") optCombine.checked = data.optCombine;
  } catch {}
}

function savePrefs() {
  try {
    chrome.storage.local.set({
      optDiscover: optDiscover.checked,
      optInstant: optInstant.checked,
      optCombine: optCombine.checked,
    });
  } catch {}
}

[optDiscover, optInstant, optCombine].forEach(el => el.addEventListener("change", savePrefs));

// Check live InkVault desktop connection & duplicate/update match for active tab
async function checkInkVaultConnection(activeTab) {
  try {
    let ver = "";
    let mode = "";
    const ctrl = new AbortController();
    const t = setTimeout(() => ctrl.abort(), 3500);
    const r = await fetch(`${READER_URL}/api/ping`, { signal: ctrl.signal });
    clearTimeout(t);
    if (r.ok) {
      const d = await r.json();
      ver = d.version || "";
      mode = d.library_mode || "";
    }

    // Fetch books (also serves as fallback ping for older InkVault versions)
    const br = await fetch(`${READER_URL}/api/books`);
    if (!br.ok) throw new Error("offline");
    const bd = await br.json();
    ver = ver || bd.app_version || "";
    mode = mode || bd.library_mode || "";
    const books = bd.books || [];

    connBadgeEl.textContent = ver ? `● InkVault v${ver}` : "● Verbunden";
    connBadgeEl.className = "conn-badge ok";
    connBadgeEl.title = `${books.length} Bücher (${mode === "standalone" ? "Eigenständig" : "Calibre"})`;

    // Check if active tab is already in library by sourceUrl
    if (activeTab && activeTab.url) {
      const activeNorm = normalizeUrl(activeTab.url);
      const match = books.find(b => {
        if (!b.sourceUrl) return false;
        const bn = normalizeUrl(b.sourceUrl);
        return bn === activeNorm || activeNorm.startsWith(bn) || bn.startsWith(activeNorm);
      });
      if (match) {
        existingMatchBook = match;
        existingTitleEl.textContent = match.title;
        existingBannerEl.classList.remove("hidden");
      }
    }
  } catch {
    connBadgeEl.textContent = "● Offline";
    connBadgeEl.className = "conn-badge err";
    connBadgeEl.title = "InkVault Desktop läuft gerade nicht";
  }
}

function renderTabList() {
  const q = (tabSearchEl.value || "").trim().toLowerCase();
  const visible = loadedTabs.filter(t => {
    if (!q) return true;
    return (t.title || "").toLowerCase().includes(q) || (t.url || "").toLowerCase().includes(q);
  });

  tabListEl.innerHTML = "";
  if (!visible.length) {
    tabListEl.innerHTML = `<div style="color:#8a8a9e;font-size:12px;padding:10px 4px;">Keine passenden Tabs gefunden.</div>`;
    return;
  }

  for (const tab of visible) {
    const site = detectStorySite(tab.url);
    const label = document.createElement("label");
    label.className = "tab-row" + (site ? " is-story" : "");

    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = selectedTabIds.has(tab.id);
    cb.addEventListener("change", () => {
      if (cb.checked) selectedTabIds.add(tab.id);
      else selectedTabIds.delete(tab.id);
    });

    label.appendChild(cb);

    if (tab.favIconUrl && tab.favIconUrl.startsWith("http")) {
      const img = document.createElement("img");
      img.className = "tab-fav";
      img.src = tab.favIconUrl;
      img.onerror = () => img.remove();
      label.appendChild(img);
    }

    const span = document.createElement("span");
    span.className = "tab-title";
    span.textContent = tab.title || tab.url;
    span.title = tab.url;
    label.appendChild(span);

    if (site) {
      const badge = document.createElement("span");
      badge.className = "site-badge " + site.cls;
      badge.textContent = site.label;
      label.appendChild(badge);
    }

    tabListEl.appendChild(label);
  }
}

async function initTabs() {
  await loadPrefs();
  const tabs = await chrome.tabs.query({ currentWindow: true });
  loadedTabs = tabs.filter(
    t => t.url && (t.url.startsWith("http://") || t.url.startsWith("https://")) && !t.url.startsWith(READER_URL)
  );
  const activeTab = loadedTabs.find(t => t.active) || null;
  selectedTabIds = new Set(activeTab ? [activeTab.id] : []);
  renderTabList();
  checkInkVaultConnection(activeTab);
}

function getSelectedTabs() {
  return loadedTabs.filter(t => selectedTabIds.has(t.id));
}

tabSearchEl.addEventListener("input", renderTabList);
document.getElementById("sel-stories-btn").addEventListener("click", () => {
  selectedTabIds = new Set(loadedTabs.filter(t => detectStorySite(t.url)).map(t => t.id));
  renderTabList();
  setStatus(`${selectedTabIds.size} Story-Tab(s) ausgewählt.`);
});
document.getElementById("sel-active-btn").addEventListener("click", () => {
  const act = loadedTabs.find(t => t.active);
  selectedTabIds = new Set(act ? [act.id] : []);
  renderTabList();
});
document.getElementById("sel-all-btn").addEventListener("click", () => {
  selectedTabIds = new Set(loadedTabs.map(t => t.id));
  renderTabList();
});
document.getElementById("sel-none-btn").addEventListener("click", () => {
  selectedTabIds.clear();
  renderTabList();
});

async function collectCookiesForTabs(tabs) {
  const cookiesByDomain = {};
  const seenHosts = new Set();
  for (const tab of tabs) {
    try {
      const u = new URL(tab.url);
      if (seenHosts.has(u.hostname)) continue;
      seenHosts.add(u.hostname);
      const cookies = await chrome.cookies.getAll({ url: tab.url });
      if (cookies && cookies.length) {
        cookiesByDomain[u.hostname] = cookies.map(c => `${c.name}=${c.value}`).join("; ");
      }
    } catch {}
  }
  return cookiesByDomain;
}

async function postToInkVault(endpoint, payload) {
  let res;
  try {
    res = await fetch(`${READER_URL}${endpoint}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
  } catch {
    throw new Error("InkVault läuft gerade nicht — bitte zuerst die InkVault-App starten!");
  }
  const data = await res.json();
  if (!res.ok || data.error) {
    throw new Error(data.error || `InkVault-Fehler (${res.status})`);
  }
  if (connBadgeEl.classList.contains("err")) {
    connBadgeEl.textContent = "● Verbunden";
    connBadgeEl.className = "conn-badge ok";
  }
  return data;
}

function pollJobLive(jobId, successLabel) {
  setProgress(15);
  const timer = setInterval(async () => {
    try {
      const r = await fetch(`${READER_URL}/api/import/status/${jobId}`);
      const job = await r.json();
      const total = Math.max(1, Number(job.total || 1));
      const done = Number(job.completed || 0);
      const pct = job.status === "running" ? Math.min(92, Math.max(18, Math.round((done / total) * 100))) : 100;
      setProgress(pct);
      const lastLog = (job.logs || []).slice(-1)[0] || "";
      if (job.status === "running") {
        setStatus(`⏳ ${lastLog || `Verarbeite (${done}/${total})…`}`);
      } else {
        clearInterval(timer);
        const totalOk = (job.addedBookIds || []).length + (job.updatedBookIds || []).length;
        if (job.status === "error" || (job.errors && job.errors.length && totalOk === 0)) {
          setStatus(`⚠ ${(job.errors || [])[0] || "Import mit Fehlern beendet."}`, "err");
        } else {
          setStatus(`✅ ${successLabel}`, "ok");
        }
        setTimeout(() => setProgress(null), 1800);
      }
    } catch {
      clearInterval(timer);
      setProgress(null);
    }
  }, 900);
}

existingUpdateBtn.addEventListener("click", async () => {
  if (!existingMatchBook) return;
  existingUpdateBtn.disabled = true;
  setStatus(`Prüfe „${existingMatchBook.title}“ auf neue Kapitel…`);
  try {
    const activeTab = loadedTabs.find(t => t.active);
    const cookiesByDomain = activeTab ? await collectCookiesForTabs([activeTab]) : {};
    const data = await postToInkVault(`/api/book/${existingMatchBook.id}/update`, {
      sourceUrl: existingMatchBook.sourceUrl || (activeTab ? activeTab.url : ""),
      title: existingMatchBook.title,
      cookiesByDomain
    });
    if (data.jobId) {
      pollJobLive(data.jobId, `„${existingMatchBook.title}“ aktualisiert!`);
    } else {
      setStatus("✅ Kapitel-Update gestartet!", "ok");
    }
  } catch (e) {
    const msg = String(e?.message || e);
    if (msg.includes("Receiving end does not exist") || msg.includes("Could not establish connection")) {
      setStatus("Bitte die InkVault-Extension einmal unter opera://extensions oder chrome://extensions neu laden (↻).", "err");
    } else {
      setStatus(msg, "err");
    }
  } finally {
    setTimeout(() => { existingUpdateBtn.disabled = false; }, 1500);
  }
});

chrome.runtime.onMessage.addListener((msg) => {
  if (!msg) return;
  if (msg.type === "SCAN_PROGRESS") {
    setRunningUi(true);
    if (msg.message) setStatus(msg.message);
    if (typeof msg.pct === "number") setProgress(msg.pct);
    setEta(msg.eta || "");
  } else if (msg.type === "SMART_SEND_DONE") {
    setProgress(null);
    setEta("");
    setRunningUi(false);
    const data = msg.data || {};
    if (data.instant && data.jobId) {
      setStatus("⚡ Sofort-Import läuft in InkVault…");
      pollJobLive(data.jobId, "Fertig in InkVault importiert!");
    } else if (msg.mode === "browser_fallback") {
      setStatus(`✅ ${msg.chCount || 1} Kapitel per Browser-Fallback an InkVault gesendet!${msg.note ? " " + msg.note : ""}`, "ok");
    } else {
      setStatus("✅ An InkVault gesendet! Wechsel kurz ins InkVault-Fenster.", "ok");
    }
  } else if (msg.type === "SMART_SEND_ERROR") {
    setProgress(null);
    setEta("");
    setRunningUi(false);
    setStatus(msg.error || "Fehler beim Übertragen an InkVault.", "err");
  }
});

// Executed inside an already-open tab to extract HTML, linked thread URLs & last-page URL
function inspectOpenTabInPage() {
  const html = document.documentElement.outerHTML;
  const links = [];
  const seen = new Set();
  const containers = [
    document.querySelector("article.message .message-body .bbWrapper"),
    document.querySelector("article.message .message-signature"),
    document.querySelector(".threadmarkListingHeader")
  ].filter(Boolean);
  for (const c of containers) {
    c.querySelectorAll("a[href]").forEach(a => {
      try {
        const abs = new URL(a.getAttribute("href"), location.href).href;
        if (!seen.has(abs)) {
          seen.add(abs);
          links.push(abs);
        }
      } catch {}
    });
  }
  let lastPageUrl = "";
  const lastPage = document.querySelector(".pageNav-main .pageNav-page:last-child a[href]");
  if (lastPage) {
    try {
      lastPageUrl = new URL(lastPage.getAttribute("href"), location.href).href;
    } catch {}
  }
  return { html, links, lastPageUrl };
}

sendUrlsBtn.addEventListener("click", async () => {
  const selected = getSelectedTabs();
  if (!selected.length) return setStatus("Bitte mindestens einen Tab auswählen.", "err");
  setRunningUi(true);
  setStatus("Analysiere ausgewählte Tabs & Browser-Session…");
  setProgress(8);
  try {
    const initialCaptures = {};
    for (const tab of selected) {
      try {
        const res = await chrome.scripting.executeScript({
          target: { tabId: tab.id },
          func: inspectOpenTabInPage
        });
        if (res?.[0]?.result?.html) {
          initialCaptures[tab.url] = res[0].result;
        }
      } catch {}
    }

    const smartRes = await chrome.runtime.sendMessage({
      type: "SMART_SEND_TABS",
      tabs: selected.map(t => ({ id: t.id, url: t.url, title: t.title, cookieStoreId: t.cookieStoreId })),
      initialCaptures,
      discoverRelated: optDiscover.checked,
      instantImport: optInstant.checked,
      combineAsSingleBook: optCombine.checked
    });

    if (!smartRes || !smartRes.started) {
      throw new Error("Bitte die InkVault-Extension einmal unter opera://extensions oder chrome://extensions neu laden (↻).");
    }
  } catch (e) {
    setProgress(null);
    setRunningUi(false);
    const msg = String(e?.message || e);
    if (msg.includes("Receiving end does not exist") || msg.includes("Could not establish connection")) {
      setStatus("Bitte die InkVault-Extension einmal unter opera://extensions oder chrome://extensions neu laden (↻).", "err");
    } else {
      setStatus(msg, "err");
    }
  }
});

initTabs();
// Live 3s connection heartbeat while popup is open (switches Offline <-> Online automatically!)
setInterval(async () => {
  try {
    const ctrl = new AbortController();
    const t = setTimeout(() => ctrl.abort(), 1800);
    const r = await fetch(`${READER_URL}/api/ping`, { signal: ctrl.signal });
    clearTimeout(t);
    if (r.ok) {
      const d = await r.json();
      const ver = d.version || "";
      connBadgeEl.textContent = ver ? `● InkVault v${ver}` : "● Verbunden";
      connBadgeEl.className = "conn-badge ok";
      return;
    }
    throw new Error("offline");
  } catch {
    connBadgeEl.textContent = "● Offline";
    connBadgeEl.className = "conn-badge err";
    connBadgeEl.title = "InkVault Desktop läuft gerade nicht";
  }
}, 3000);
// Restore live progress & Stop button if a background download is currently running!
chrome.runtime.sendMessage({ type: "GET_ACTIVE_STATE" }).then(r => {
  if (r?.ok && r.state?.running) {
    setRunningUi(true);
    if (r.state.message) setStatus(r.state.message);
    if (typeof r.state.pct === "number") setProgress(r.state.pct);
    if (r.state.eta) setEta(r.state.eta);
  }
}).catch(() => {});

// Auto EN translation for non-German browser languages
if (!(navigator.language || "en").toLowerCase().startsWith("de")) {
  const EXT_EN = {
    "⬇ An InkVault senden": "⬇ Send to InkVault",
    "⏹ Stopp": "⏹ Stop",
    "● Verbunden": "● Connected",
    "⚡ 1-Klick Sofort-Import (ohne Vorschau)": "⚡ 1-Click Instant Import (skip preview)",
    "Ausgewählte Tabs in 1 EPUB bündeln": "Combine selected tabs into 1 EPUB",
    "Automatisch nach Sequels / Folgebänden suchen": "Auto-discover sequels / next volumes",
    "Nur Story-Tabs": "Story tabs only",
    "Alle": "All",
    "Keine": "None",
    "Tabs filtern…": "Filter tabs…"
  };
  const applyExtEn = () => {
    const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    let n;
    while ((n = w.nextNode())) {
      const t = (n.nodeValue || "").trim();
      if (t && EXT_EN[t]) n.nodeValue = n.nodeValue.replace(t, EXT_EN[t]);
    }
    document.querySelectorAll("input[placeholder]").forEach(el => {
      if (EXT_EN[el.placeholder]) el.placeholder = EXT_EN[el.placeholder];
    });
  };
  applyExtEn();
  new MutationObserver(() => requestAnimationFrame(applyExtEn)).observe(document.body, { childList: true, subtree: true, characterData: true });
}
