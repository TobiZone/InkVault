const READER_URL = "http://127.0.0.1:8765";

const tabListEl = document.getElementById("tab-list");
const statusEl = document.getElementById("status");
const optDiscover = document.getElementById("opt-discover");
const optInstant = document.getElementById("opt-instant");
const optCombine = document.getElementById("opt-combine");
const sendUrlsBtn = document.getElementById("send-urls-btn");
const sendHtmlBtn = document.getElementById("send-html-btn");

let loadedTabs = [];

function setStatus(msg, cls = "") {
  statusEl.textContent = msg;
  statusEl.className = "status " + cls;
}

async function initTabs() {
  const tabs = await chrome.tabs.query({ currentWindow: true });
  loadedTabs = tabs.filter(t => t.url && (t.url.startsWith("http://") || t.url.startsWith("https://")) && !t.url.startsWith(READER_URL));
  tabListEl.innerHTML = "";

  if (!loadedTabs.length) {
    tabListEl.textContent = "Keine Webseiten-Tabs in diesem Fenster gefunden.";
    return;
  }

  loadedTabs.forEach((tab, idx) => {
    const label = document.createElement("label");
    label.className = "tab-row";
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = !!tab.active;
    cb.dataset.idx = String(idx);

    const span = document.createElement("span");
    span.className = "tab-title";
    span.textContent = tab.title || tab.url;
    span.title = tab.url;

    label.appendChild(cb);
    label.appendChild(span);
    tabListEl.appendChild(label);
  });
}

function getSelectedTabs() {
  const cbs = tabListEl.querySelectorAll("input[type='checkbox']:checked");
  return Array.from(cbs).map(cb => loadedTabs[Number(cb.dataset.idx)]).filter(Boolean);
}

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
    } catch (e) {}
  }
  return cookiesByDomain;
}

async function postToInkVault(payload) {
  let res;
  try {
    res = await fetch(`${READER_URL}/api/import/queue-from-extension`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
  } catch (e) {
    throw new Error("InkVault läuft gerade nicht — bitte zuerst die InkVault-App starten!");
  }
  const data = await res.json();
  if (!res.ok || data.error) {
    throw new Error(data.error || `InkVault-Fehler (${res.status})`);
  }
  return data;
}

sendUrlsBtn.addEventListener("click", async () => {
  const selected = getSelectedTabs();
  if (!selected.length) return setStatus("Bitte mindestens einen Tab auswählen.", "err");
  setStatus("Sammle Session & sende an InkVault...");
  try {
    const cookiesByDomain = await collectCookiesForTabs(selected);
    const data = await postToInkVault({
      urls: selected.map(t => t.url),
      cookiesByDomain,
      discoverRelated: optDiscover.checked,
      instantImport: optInstant.checked,
      combineAsSingleBook: optCombine.checked
    });
    if (data.instant) {
      setStatus("⚡ Sofort-Import in InkVault gestartet!", "ok");
    } else {
      setStatus("✅ An InkVault gesendet! Wechsel kurz ins InkVault-Fenster.", "ok");
    }
  } catch (e) {
    setStatus(e.message, "err");
  }
});

sendHtmlBtn.addEventListener("click", async () => {
  const selected = getSelectedTabs();
  if (!selected.length) return setStatus("Bitte mindestens einen Tab auswählen.", "err");
  setStatus("Lese geladenes HTML aus den Tabs...");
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
    const data = await postToInkVault({
      capturedItems,
      discoverRelated: false,
      instantImport: optInstant.checked,
      combineAsSingleBook: optCombine.checked || capturedItems.length > 1
    });
    if (data.instant) {
      setStatus("⚡ Sofort-Import aus Browser-HTML gestartet!", "ok");
    } else {
      setStatus("✅ HTML an InkVault übertragen! Wechsel ins InkVault-Fenster.", "ok");
    }
  } catch (e) {
    setStatus(e.message, "err");
  }
});

initTabs();
