const READER_URL = "http://127.0.0.1:8765";

const tabListEl = document.getElementById("tab-list");
const tabSearchEl = document.getElementById("tab-search");
const statusEl = document.getElementById("status");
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
const sendHtmlBtn = document.getElementById("send-html-btn");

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
    setStatus(e.message, "err");
  } finally {
    setTimeout(() => { existingUpdateBtn.disabled = false; }, 1500);
  }
});

const XENFORO_HOSTS = new Set([
  "forums.spacebattles.com",
  "forums.sufficientvelocity.com",
  "forum.questionablequesting.com"
]);

function normalizeXenforoUrl(u) {
  try {
    const p = new URL(u);
    if (!XENFORO_HOSTS.has(p.hostname.toLowerCase())) return null;
    const m = p.pathname.match(/\/threads\/([^/]+\.\d+)/i);
    if (!m) return null;
    return `${p.protocol}//${p.hostname}/threads/${m[1]}/`;
  } catch {
    return null;
  }
}

function extractXenforoTid(u) {
  const m = String(u || "").match(/\/threads\/[^/]+\.(\d+)/i);
  return m ? m[1] : null;
}

function extractXenforoSequelLinks(baseUrl, htmlStr) {
  const links = [];
  try {
    const doc = new DOMParser().parseFromString(htmlStr, "text/html");
    const baseHost = new URL(baseUrl).hostname.toLowerCase();
    const baseTid = extractXenforoTid(baseUrl);
    const seen = new Set(baseTid ? [baseTid] : []);
    // Scan first post body + author signature + any threadmark header links
    const containers = [
      doc.querySelector("article.message .message-body .bbWrapper"),
      doc.querySelector("article.message .message-signature"),
      doc.querySelector(".threadmarkListingHeader"),
    ].filter(Boolean);
    for (const c of containers) {
      c.querySelectorAll("a[href]").forEach(a => {
        try {
          const abs = new URL(a.getAttribute("href"), baseUrl).href;
          const norm = normalizeXenforoUrl(abs);
          if (!norm || new URL(norm).hostname.toLowerCase() !== baseHost) return;
          const tid = extractXenforoTid(norm);
          if (tid && !seen.has(tid)) {
            seen.add(tid);
            links.push(norm);
          }
        } catch {}
      });
    }
  } catch {}
  return links;
}

function extractLastThreadmarkUrl(baseUrl, htmlStr) {
  try {
    const doc = new DOMParser().parseFromString(htmlStr, "text/html");
    // SpaceBattles/XenForo "Latest threadmark" or "Threadmarks" page link
    const el = doc.querySelector("a[href*='reader'], a[href*='threadmarks']");
    if (!el) return "";
    // Prefer direct "last" page if pagination exists
    const lastPage = doc.querySelector(".pageNav-main .pageNav-page:last-child a[href]");
    if (lastPage) return new URL(lastPage.getAttribute("href"), baseUrl).href;
    return "";
  } catch {
    return "";
  }
}

async function captureUrlInBackgroundTab(url) {
  let tmpTab = null;
  try {
    tmpTab = await chrome.tabs.create({ url, active: false });
    await new Promise(resolve => {
      let done = false;
      const finish = () => {
        if (done) return;
        done = true;
        chrome.tabs.onUpdated.removeListener(onUpd);
        clearTimeout(timer);
        resolve();
      };
      const onUpd = (tabId, info) => {
        if (tabId === tmpTab.id && info.status === "complete") finish();
      };
      const timer = setTimeout(finish, 9500);
      chrome.tabs.onUpdated.addListener(onUpd);
    });
    const res = await chrome.scripting.executeScript({
      target: { tabId: tmpTab.id },
      func: () => document.documentElement.outerHTML
    });
    return res?.[0]?.result || "";
  } catch {
    return "";
  } finally {
    if (tmpTab && tmpTab.id) {
      try { await chrome.tabs.remove(tmpTab.id); } catch {}
    }
  }
}

sendUrlsBtn.addEventListener("click", async () => {
  const selected = getSelectedTabs();
  if (!selected.length) return setStatus("Bitte mindestens einen Tab auswählen.", "err");
  sendUrlsBtn.disabled = true;
  setStatus("Sammle Session & Tab-Infos für InkVault…");
  try {
    const cookiesByDomain = await collectCookiesForTabs(selected);
    const tabHtmlByUrl = {};
    for (const tab of selected) {
      try {
        const res = await chrome.scripting.executeScript({
          target: { tabId: tab.id },
          func: () => document.documentElement.outerHTML
        });
        if (res?.[0]?.result) tabHtmlByUrl[tab.url] = res[0].result;
      } catch {}
    }

    // For XenForo (SpaceBattles / SV / QQ) with sequel discovery enabled:
    // Load linked sequel threads cleanly via brief background tabs in the user's own browser
    if (optDiscover.checked) {
      const seenTids = new Set();
      const queue = [];
      for (const tab of selected) {
        const norm = normalizeXenforoUrl(tab.url);
        const tid = extractXenforoTid(norm);
        if (norm && tid && tabHtmlByUrl[tab.url]) {
          seenTids.add(tid);
          for (const link of extractXenforoSequelLinks(norm, tabHtmlByUrl[tab.url])) {
            const ltid = extractXenforoTid(link);
            if (ltid && !seenTids.has(ltid)) {
              seenTids.add(ltid);
              queue.push({ url: link, depth: 1 });
            }
          }
        }
      }
      const MAX_BG_SEQUELS = 8;
      let scannedBg = 0;
      while (queue.length && scannedBg < MAX_BG_SEQUELS) {
        const { url, depth } = queue.shift();
        scannedBg++;
        setStatus(`🔍 Lese Sequel ${scannedBg} im Hintergrund-Tab…`);
        setProgress(Math.round((scannedBg / Math.min(MAX_BG_SEQUELS, scannedBg + queue.length)) * 85));
        const seqHtml = await captureUrlInBackgroundTab(url);
        if (seqHtml) {
          tabHtmlByUrl[url] = seqHtml;
          if (depth < 3) {
            let foundNext = extractXenforoSequelLinks(url, seqHtml).filter(l => !seenTids.has(extractXenforoTid(l)));
            // If no newer sequel in first post/signature, check the thread's last page (epilogue / author note)
            if (!foundNext.length && scannedBg < MAX_BG_SEQUELS) {
              const lastPg = extractLastThreadmarkUrl(url, seqHtml);
              if (lastPg) {
                setStatus(`🔍 Prüfe Ende von Sequel ${scannedBg} auf weitere Bände…`);
                const lastHtml = await captureUrlInBackgroundTab(lastPg);
                if (lastHtml) {
                  // Scan all posts on last page for same-host thread links
                  const ldoc = new DOMParser().parseFromString(lastHtml, "text/html");
                  const baseHost = new URL(url).hostname.toLowerCase();
                  ldoc.querySelectorAll("article.message .message-body .bbWrapper a[href]").forEach(a => {
                    try {
                      const abs = new URL(a.getAttribute("href"), lastPg).href;
                      const norm = normalizeXenforoUrl(abs);
                      const ntid = extractXenforoTid(norm);
                      if (norm && ntid && new URL(norm).hostname.toLowerCase() === baseHost && !seenTids.has(ntid) && Number(ntid) > Number(extractXenforoTid(url) || 0)) {
                        foundNext.push(norm);
                      }
                    } catch {}
                  });
                }
              }
            }
            for (const nextLink of foundNext) {
              const ntid = extractXenforoTid(nextLink);
              if (ntid && !seenTids.has(ntid)) {
                seenTids.add(ntid);
                queue.push({ url: nextLink, depth: depth + 1 });
              }
            }
          }
        }
      }
      setProgress(null);
    }

    const data = await postToInkVault("/api/import/queue-from-extension", {
      urls: selected.map(t => t.url),
      cookiesByDomain,
      tabHtmlByUrl,
      discoverRelated: optDiscover.checked,
      instantImport: optInstant.checked,
      combineAsSingleBook: optCombine.checked
    });
    if (data.instant && data.jobId) {
      setStatus("⚡ Sofort-Import läuft in InkVault…");
      pollJobLive(data.jobId, "Fertig in InkVault importiert!");
    } else {
      setStatus("✅ An InkVault gesendet! Wechsel kurz ins InkVault-Fenster.", "ok");
    }
  } catch (e) {
    setStatus(e.message, "err");
  } finally {
    sendUrlsBtn.disabled = false;
  }
});

sendHtmlBtn.addEventListener("click", async () => {
  const selected = getSelectedTabs();
  if (!selected.length) return setStatus("Bitte mindestens einen Tab auswählen.", "err");
  sendHtmlBtn.disabled = true;
  setStatus("Lese geladenes HTML aus den Tabs…");
  try {
    const capturedItems = [];
    for (const tab of selected) {
      const results = await chrome.scripting.executeScript({
        target: { tabId: tab.id },
        func: () => ({ title: document.title, html: document.documentElement.outerHTML })
      });
      if (results?.[0]?.result) {
        capturedItems.push({
          url: tab.url,
          title: results[0].result.title || tab.title,
          html: results[0].result.html
        });
      }
    }
    const data = await postToInkVault("/api/import/queue-from-extension", {
      capturedItems,
      discoverRelated: false,
      instantImport: optInstant.checked,
      combineAsSingleBook: optCombine.checked || capturedItems.length > 1
    });
    if (data.instant && data.jobId) {
      setStatus("⚡ HTML-Sofort-Import läuft…");
      pollJobLive(data.jobId, "HTML-Buch erfolgreich importiert!");
    } else {
      setStatus("✅ HTML an InkVault übertragen! Wechsel ins InkVault-Fenster.", "ok");
    }
  } catch (e) {
    setStatus(e.message, "err");
  } finally {
    sendHtmlBtn.disabled = false;
  }
});

initTabs();
