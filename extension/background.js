const READER_URL = "http://127.0.0.1:8765";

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

async function collectCookiesForUrls(urls) {
  const cookiesByDomain = {};
  const seenHosts = new Set();
  for (const rawUrl of urls) {
    try {
      const u = new URL(rawUrl);
      if (seenHosts.has(u.hostname)) continue;
      seenHosts.add(u.hostname);
      const cookies = await chrome.cookies.getAll({ url: rawUrl });
      if (cookies && cookies.length) {
        cookiesByDomain[u.hostname] = cookies.map(c => `${c.name}=${c.value}`).join("; ");
      }
    } catch {}
  }
  return cookiesByDomain;
}

// Executed inside a live browser tab — extracts HTML, linked thread URLs & last-page URL without DOMParser
function inspectXenforoTabInPage() {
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

function inspectLastPageLinksInPage() {
  const links = [];
  const seen = new Set();
  document.querySelectorAll("article.message .message-body .bbWrapper a[href]").forEach(a => {
    try {
      const abs = new URL(a.getAttribute("href"), location.href).href;
      if (!seen.has(abs)) {
        seen.add(abs);
        links.push(abs);
      }
    } catch {}
  });
  return links;
}

async function waitForTabComplete(tabId, timeoutMs = 10000) {
  await new Promise(resolve => {
    let done = false;
    const finish = () => {
      if (done) return;
      done = true;
      chrome.tabs.onUpdated.removeListener(onUpd);
      clearTimeout(timer);
      resolve();
    };
    const onUpd = (id, info) => {
      if (id === tabId && info.status === "complete") finish();
    };
    const timer = setTimeout(finish, timeoutMs);
    chrome.tabs.onUpdated.addListener(onUpd);
  });
}

async function captureXenforoTab(url, mode = "main") {
  let tmpTab = null;
  try {
    tmpTab = await chrome.tabs.create({ url, active: false });
    await waitForTabComplete(tmpTab.id, 10000);
    const res = await chrome.scripting.executeScript({
      target: { tabId: tmpTab.id },
      func: mode === "lastpage" ? inspectLastPageLinksInPage : inspectXenforoTabInPage
    });
    return res?.[0]?.result || null;
  } catch {
    return null;
  } finally {
    if (tmpTab && tmpTab.id) {
      try { await chrome.tabs.remove(tmpTab.id); } catch {}
    }
  }
}

function filterSameHostXenforoLinks(baseUrl, rawLinks, seenTids, onlyNewerTid = false) {
  const out = [];
  let baseHost = "";
  try { baseHost = new URL(baseUrl).hostname.toLowerCase(); } catch { return out; }
  const baseTidNum = Number(extractXenforoTid(baseUrl) || 0);
  for (const raw of rawLinks || []) {
    const norm = normalizeXenforoUrl(raw);
    if (!norm) continue;
    try {
      if (new URL(norm).hostname.toLowerCase() !== baseHost) continue;
    } catch { continue; }
    const tid = extractXenforoTid(norm);
    if (!tid || seenTids.has(tid)) continue;
    if (onlyNewerTid && Number(tid) <= baseTidNum) continue;
    out.push(norm);
  }
  return out;
}

/**
 * Shared XenForo Sequel Scanner used by BOTH:
 * 1) Extension Popup ("Links an InkVault senden")
 * 2) InkVault Desktop App ("Nach neuen Sequels suchen" via /ext-bridge)
 */
async function scanXenforoSequels(seedUrls, initialCaptures = {}, onProgress = null) {
  const tabHtmlByUrl = {};
  const seenTids = new Set();
  const queue = [];

  // Copy any already-captured HTML from open tabs
  for (const [u, cap] of Object.entries(initialCaptures || {})) {
    if (typeof cap === "string") {
      tabHtmlByUrl[u] = cap;
    } else if (cap && cap.html) {
      tabHtmlByUrl[u] = cap.html;
    }
  }

  // Enqueue seed URLs (either already captured from open tab or needing capture)
  for (const rawUrl of seedUrls || []) {
    const norm = normalizeXenforoUrl(rawUrl);
    const tid = extractXenforoTid(norm);
    if (norm && tid) {
      if (seenTids.has(tid)) continue;
      seenTids.add(tid);
      const cap = initialCaptures[rawUrl] || initialCaptures[norm];
      if (cap && typeof cap === "object" && Array.isArray(cap.links)) {
        const nextLinks = filterSameHostXenforoLinks(norm, cap.links, seenTids, false);
        for (const l of nextLinks) {
          const ltid = extractXenforoTid(l);
          if (ltid && !seenTids.has(ltid)) {
            seenTids.add(ltid);
            queue.push({ url: l, depth: 1 });
          }
        }
        // If no sequel link in first post of seed tab, also check its last page!
        if (!nextLinks.length && cap.lastPageUrl) {
          queue.push({ url: norm, depth: 1, checkLastPageOnly: cap.lastPageUrl });
        }
      } else {
        queue.push({ url: norm, depth: 0 });
      }
    } else if (rawUrl && !tabHtmlByUrl[rawUrl]) {
      // Non-XenForo URL: still capture HTML in background tab
      queue.push({ url: rawUrl, depth: 0, nonXenforo: true });
    }
  }

  const MAX_BG_TABS = 10;
  let scannedBg = 0;

  while (queue.length && scannedBg < MAX_BG_TABS) {
    const item = queue.shift();
    scannedBg++;
    const pct = Math.min(88, Math.max(12, Math.round((scannedBg / Math.min(MAX_BG_TABS, scannedBg + queue.length + 1)) * 88)));

    if (item.checkLastPageOnly) {
      if (onProgress) await onProgress(pct, `🔍 Prüfe letzte Seite auf weitere Bände (${scannedBg})…`);
      const lastLinks = await captureXenforoTab(item.checkLastPageOnly, "lastpage");
      const foundNext = filterSameHostXenforoLinks(item.url, lastLinks, seenTids, true);
      for (const nextLink of foundNext) {
        const ntid = extractXenforoTid(nextLink);
        if (ntid && !seenTids.has(ntid)) {
          seenTids.add(ntid);
          queue.push({ url: nextLink, depth: item.depth + 1 });
        }
      }
      continue;
    }

    if (onProgress) {
      const label = item.depth === 0
        ? `🔍 Lade Story im Hintergrund-Tab (${scannedBg})…`
        : `🔍 Lese Sequel ${scannedBg} im Hintergrund-Tab…`;
      await onProgress(pct, label);
    }

    const cap = await captureXenforoTab(item.url, "main");
    if (!cap || !cap.html) continue;
    tabHtmlByUrl[item.url] = cap.html;

    if (item.nonXenforo || item.depth >= 3) continue;

    let foundNext = filterSameHostXenforoLinks(item.url, cap.links, seenTids, false);
    if (!foundNext.length && cap.lastPageUrl && scannedBg < MAX_BG_TABS) {
      if (onProgress) await onProgress(Math.min(90, pct + 4), `🔍 Prüfe Ende von Band ${scannedBg} auf weitere Sequels…`);
      const lastLinks = await captureXenforoTab(cap.lastPageUrl, "lastpage");
      foundNext = filterSameHostXenforoLinks(item.url, lastLinks, seenTids, true);
    }

    for (const nextLink of foundNext) {
      const ntid = extractXenforoTid(nextLink);
      if (ntid && !seenTids.has(ntid)) {
        seenTids.add(ntid);
        queue.push({ url: nextLink, depth: item.depth + 1 });
      }
    }
  }

  const allUrls = [...new Set([...(seedUrls || []), ...Object.keys(tabHtmlByUrl)])];
  const cookiesByDomain = await collectCookiesForUrls(allUrls);
  return { tabHtmlByUrl, cookiesByDomain };
}

// ==================== PATH 1: MESSAGE FROM EXTENSION POPUP ====================
chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (!msg || msg.type !== "SCAN_XENFORO_POPUP") return false;
  (async () => {
    try {
      const res = await scanXenforoSequels(
        msg.seedUrls || [],
        msg.initialCaptures || {},
        async (pct, message) => {
          try {
            chrome.runtime.sendMessage({ type: "SCAN_PROGRESS", pct, message }).catch(() => {});
          } catch {}
        }
      );
      sendResponse({ ok: true, ...res });
    } catch (e) {
      sendResponse({ ok: false, error: String(e?.message || e) });
    }
  })();
  return true; // keep channel open for async response
});

// ==================== PATH 2: TRIGGER FROM INKVAUILT DESKTOP (/ext-bridge) ====================
const activeBridgeScans = new Set();

async function handleDesktopBridgeTab(tabId, url) {
  let scanId = "";
  try {
    const parsed = new URL(url);
    if (parsed.origin !== READER_URL || parsed.pathname !== "/ext-bridge") return;
    scanId = parsed.searchParams.get("scanId") || "";
  } catch {
    return;
  }
  if (!scanId || activeBridgeScans.has(scanId)) return;
  activeBridgeScans.add(scanId);

  const postProgress = async (pct, message, status = "scanning") => {
    try {
      await fetch(`${READER_URL}/api/ext/task/${encodeURIComponent(scanId)}/progress`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status, progress: pct, message })
      });
    } catch {}
  };

  try {
    const r = await fetch(`${READER_URL}/api/ext/task/${encodeURIComponent(scanId)}`);
    if (!r.ok) return;
    const task = await r.json();
    if (!task || !Array.isArray(task.urls) || !task.urls.length) return;

    await postProgress(10, "🔗 Browser-Extension verbunden — starte Sequel-Scan…", "scanning");

    const { tabHtmlByUrl, cookiesByDomain } = await scanXenforoSequels(
      task.urls,
      {},
      async (pct, message) => {
        await postProgress(pct, message, "scanning");
      }
    );

    await postProgress(92, "🔎 Werte gefundene Sequels in InkVault aus…", "scanning");
    await fetch(`${READER_URL}/api/ext/task/${encodeURIComponent(scanId)}/complete`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tabHtmlByUrl, cookiesByDomain })
    });
  } catch (e) {
    await postProgress(100, `Fehler: ${e?.message || e}`, "error");
  } finally {
    activeBridgeScans.delete(scanId);
    // Close the temporary bridge tab cleanly so the user's browser stays tidy
    setTimeout(() => {
      try { chrome.tabs.remove(tabId).catch(() => {}); } catch {}
    }, 600);
  }
}

chrome.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
  const u = changeInfo.url || tab?.url || "";
  if (u.startsWith(`${READER_URL}/ext-bridge`) && (changeInfo.status === "complete" || changeInfo.url)) {
    handleDesktopBridgeTab(tabId, u);
  }
});
