const READER_URL = "http://127.0.0.1:8765";

const XENFORO_HOSTS = new Set([
  "forums.spacebattles.com",
  "forums.sufficientvelocity.com",
  "forum.questionablequesting.com"
]);

const NATIVE_INKVAULT_HOSTS = new Set([
  "forums.spacebattles.com",
  "forums.sufficientvelocity.com",
  "forum.questionablequesting.com",
  "archiveofourown.org",
  "www.royalroad.com",
  "royalroad.com",
  "www.scribblehub.com",
  "scribblehub.com",
  "www.fimfiction.net",
  "www.alternatehistory.com"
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

async function collectCookiesForUrls(urls, tabs = []) {
  const cookiesByDomain = {};
  const seenHosts = new Set();
  const storeByHost = {};
  for (const t of tabs || []) {
    try {
      if (t?.url && t?.cookieStoreId) {
        storeByHost[new URL(t.url).hostname] = t.cookieStoreId;
      }
    } catch {}
  }
  for (const rawUrl of urls) {
    try {
      const u = new URL(rawUrl);
      if (seenHosts.has(u.hostname)) continue;
      seenHosts.add(u.hostname);
      const storeId = storeByHost[u.hostname];
      let cookies = [];
      if (storeId) {
        try {
          cookies = await chrome.cookies.getAll({ url: rawUrl, storeId });
        } catch {}
      }
      if (!cookies || !cookies.length) {
        cookies = await chrome.cookies.getAll({ url: rawUrl });
      }
      if (cookies && cookies.length) {
        cookiesByDomain[u.hostname] = cookies.map(c => `${c.name}=${c.value}`).join("; ");
      }
    } catch {}
  }
  return cookiesByDomain;
}

// Universal CORS-free Service-Worker fetcher using the user's real browser session cookies.
// Works across all Chromium browsers (Chrome, Edge, Brave, Opera, Opera GX, Vivaldi) for any login-protected site.
async function fetchUrlViaServiceWorker(url, { asBase64 = false, maxRetries = 3, timeoutMs = 30000, isCancelled = null } = {}) {
  for (let attempt = 0; attempt < maxRetries; attempt++) {
    if (isCancelled && isCancelled()) return { ok: false, cancelled: true, status: 0 };
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeoutMs);
    try {
      const resp = await fetch(url, {
        credentials: "include",
        redirect: "follow",
        signal: ctrl.signal
      });
      clearTimeout(timer);
      if ((resp.status === 429 || resp.status === 503 || resp.status === 502) && attempt < maxRetries - 1) {
        const ra = parseInt(resp.headers.get("Retry-After") || "0", 10);
        const waitMs = Math.min(15000, Math.max(2500, (ra > 0 ? ra * 1000 : (attempt + 1) * 4000)));
        extLog(`SW fetch ${resp.status} for ${url} — retry in ${Math.round(waitMs / 1000)}s`);
        const steps = Math.ceil(waitMs / 250);
        for (let s = 0; s < steps; s++) {
          if (isCancelled && isCancelled()) return { ok: false, cancelled: true, status: resp.status };
          await new Promise(r => setTimeout(r, 250));
        }
        continue;
      }
      if (!resp.ok) {
        return { ok: false, status: resp.status, finalUrl: resp.url || url };
      }
      if (asBase64) {
        const buf = await resp.arrayBuffer();
        const bytes = new Uint8Array(buf);
        let bin = "";
        const chunk = 0x8000;
        for (let i = 0; i < bytes.length; i += chunk) {
          bin += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
        }
        return { ok: true, status: resp.status, finalUrl: resp.url || url, data: btoa(bin), size: bytes.length };
      } else {
        const text = await resp.text();
        return { ok: true, status: resp.status, finalUrl: resp.url || url, data: text, size: text.length };
      }
    } catch (err) {
      clearTimeout(timer);
      if (attempt < maxRetries - 1 && !(isCancelled && isCancelled())) {
        extLog(`SW fetch error for ${url}: ${err?.message || err} — retrying`);
        await new Promise(r => setTimeout(r, 2000 * (attempt + 1)));
        continue;
      }
      return { ok: false, status: 0, error: String(err?.message || err) };
    }
  }
  return { ok: false, status: 0 };
}

function findAo3DownloadLinkInHtml(htmlText) {
  if (!htmlText) return null;
  const epubM = htmlText.match(/href=["']([^"']*\/downloads\/[^"']*\.epub[^"']*)["']/i);
  if (epubM && epubM[1]) {
    try {
      const href = new URL(epubM[1].replace(/&amp;/g, "&"), "https://archiveofourown.org").href;
      return { type: "epub", href };
    } catch {}
  }
  const htmlM = htmlText.match(/href=["']([^"']*\/downloads\/[^"']*\.html[^"']*)["']/i);
  if (htmlM && htmlM[1]) {
    try {
      const href = new URL(htmlM[1].replace(/&amp;/g, "&"), "https://archiveofourown.org").href;
      return { type: "html", href };
    } catch {}
  }
  return null;
}

// Fetch official AO3 EPUB (or HTML fallback when AO3 disables EPUB) directly in the MV3 Service Worker (CORS-free!)
async function fetchAo3DownloadViaServiceWorker(workUrl, existingHtml = "", isCancelled = null) {
  try {
    let dl = findAo3DownloadLinkInHtml(existingHtml);
    if (!dl) {
      const wm = String(workUrl || "").match(/\/works\/(\d+)/i);
      const fetchUrl = wm ? `https://archiveofourown.org/works/${wm[1]}?view_adult=true` : workUrl;
      const pageRes = await fetchUrlViaServiceWorker(fetchUrl, { asBase64: false, maxRetries: 3, timeoutMs: 25000, isCancelled });
      if (!pageRes.ok || !pageRes.data) {
        extLog(`AO3 page fetch failed (${pageRes.status || pageRes.error || "err"}) for ${fetchUrl}`);
        return null;
      }
      dl = findAo3DownloadLinkInHtml(pageRes.data);
    }
    if (!dl || !dl.href) {
      extLog(`AO3 no download link found for ${workUrl}`);
      return null;
    }
    const dlRes = await fetchUrlViaServiceWorker(dl.href, {
      asBase64: dl.type === "epub",
      maxRetries: 3,
      timeoutMs: 45000,
      isCancelled
    });
    if (!dlRes.ok || !dlRes.data) {
      extLog(`AO3 ${dl.type} download failed (${dlRes.status || dlRes.error || "err"}) for ${dl.href}`);
      return null;
    }
    if (dl.type === "epub" && dlRes.size < 1000) return null;
    if (dl.type === "html" && dlRes.size < 500) return null;
    extLog(`AO3 ${dl.type} preloaded OK (${dlRes.size} bytes) for ${workUrl}`);
    return { type: dl.type, data: dlRes.data, url: dl.href };
  } catch (e) {
    extLog(`AO3 SW download exception: ${e?.message || e}`);
    return null;
  }
}

// Executed inside a live XenForo tab — extracts HTML, linked thread URLs & last-page URL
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

async function scanXenforoSequels(seedUrls, initialCaptures = {}, onProgress = null) {
  const tabHtmlByUrl = {};
  const seenTids = new Set();
  const queue = [];

  for (const [u, cap] of Object.entries(initialCaptures || {})) {
    if (typeof cap === "string") tabHtmlByUrl[u] = cap;
    else if (cap && cap.html) tabHtmlByUrl[u] = cap.html;
  }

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
        if (!nextLinks.length && cap.lastPageUrl) {
          queue.push({ url: norm, depth: 1, checkLastPageOnly: cap.lastPageUrl });
        }
      } else {
        queue.push({ url: norm, depth: 0 });
      }
    } else if (rawUrl && !tabHtmlByUrl[rawUrl]) {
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

// ==================== WEBTOEPUB-STYLE BROWSER CHAPTER FETCHER (FALLBACK) ====================
// Executed inside the user's open tab: extracts metadata + full chapter URL plan from live DOM
function extractBrowserBookPlanInPage() {
  const host = location.hostname.toLowerCase();
  const href = location.href;

  // 1. FanFiction.net
  if (host.includes("fanfiction.net")) {
    const titleEl = document.querySelector("#profile_top b.xcontrast_txt, #content b");
    const authorEl = document.querySelector("#profile_top a.xcontrast_txt[href*='/u/']");
    const title = (titleEl?.textContent || document.title || "").replace(/\s*\|.*$/, "").trim();
    const author = (authorEl?.textContent || "FanFiction.net").trim();
    const coverImg = document.querySelector("#profile_top img.cimage, #img_large img.cimage");
    let coverUrl = "";
    if (coverImg) {
      const rawSrc = coverImg.getAttribute("data-original") || coverImg.getAttribute("src") || "";
      if (rawSrc && !rawSrc.startsWith("data:")) {
        try { coverUrl = new URL(rawSrc, location.href).href; } catch {}
      }
    }
    const m = location.pathname.match(/\/s\/(\d+)/);
    const storyId = m ? m[1] : "";
    const curChMatch = location.pathname.match(/\/s\/\d+\/(\d+)/);
    const curChNum = curChMatch ? Number(curChMatch[1]) : 1;
    const storyEl = document.querySelector("#storytext, .storytext");
    const curHtml = storyEl ? storyEl.innerHTML : "";
    const sel = document.querySelector("#chap_select");
    const chapters = [];
    if (sel && storyId) {
      Array.from(sel.options).forEach(opt => {
        const num = Number(opt.value);
        if (!num) return;
        const chUrl = `${location.origin}/s/${storyId}/${num}/`;
        chapters.push({
          num,
          title: (opt.textContent || `Kapitel ${num}`).trim(),
          url: chUrl,
          html: num === curChNum ? curHtml : ""
        });
      });
    } else if (curHtml) {
      chapters.push({ num: 1, title: title || "Kapitel 1", url: href, html: curHtml });
    }
    return { site: "ffn", url: href, title, author, coverUrl, chapters };
  }

  // 2. Reddit (Wiki index or single post — supports new Reddit Shadow DOM & redd.it short links!)
  if (host.includes("reddit.com")) {
    const collectAllLinks = (rootNode) => {
      const out = [];
      const walk = (node) => {
        if (!node) return;
        if (node.querySelectorAll) {
          node.querySelectorAll("a[href]").forEach(a => out.push(a));
          node.querySelectorAll("*").forEach(el => {
            if (el.shadowRoot) walk(el.shadowRoot);
          });
        }
      };
      walk(rootNode);
      return out;
    };

    const isWiki = location.pathname.includes("/wiki/");
    const chapters = [];
    if (isWiki) {
      const seen = new Set();
      const root = document.querySelector(".wiki-page-content, shreddit-wiki-page, [data-testid='wiki-page']") || document.body;
      let allAnchors = collectAllLinks(root);
      if (allAnchors.length < 2 && root !== document.body) {
        allAnchors = collectAllLinks(document.body);
      }
      let wikiAuthor = "";
      for (const a of allAnchors) {
        const rawHref = a.getAttribute("href") || "";
        if (!wikiAuthor && (/\/u\/|\/user\//i.test(rawHref))) {
          const cand = (a.textContent || "").replace(/^\/?u\//i, "").trim();
          if (cand && cand.length < 40 && !cand.toLowerCase().includes("automoderator")) wikiAuthor = cand;
        }
        try {
          const abs = new URL(rawHref, location.origin).href.split("?")[0].split("#")[0].replace(/\/+$/, "");
          let postId = "";
          let normPostUrl = "";
          const cm = abs.match(/reddit\.com(?:\/r\/[^/]+)?\/comments\/([a-z0-9]+)/i);
          if (cm) {
            postId = cm[1].toLowerCase();
            normPostUrl = abs.replace(/^https?:\/\/(?:old|np|m|www)\.reddit\.com/i, location.origin);
          } else {
            const rm = abs.match(/^https?:\/\/redd\.it\/([a-z0-9]+)/i);
            if (rm) {
              postId = rm[1].toLowerCase();
              normPostUrl = `${location.origin}/comments/${postId}`;
            }
          }
          if (!postId || seen.has(postId)) continue;
          seen.add(postId);
          chapters.push({
            num: chapters.length + 1,
            title: (a.textContent || `Kapitel ${chapters.length + 1}`).replace(/\s+/g, " ").trim(),
            url: normPostUrl,
            html: ""
          });
        } catch {}
      }
      if (chapters.length) {
        const headingEls = Array.from(root.querySelectorAll("h2, h3, h1"));
        const goodH = headingEls.find(el => {
          const t = (el.textContent || "").replace(/\s+/g, " ").trim();
          return t && !/^r\//i.test(t) && t.length <= 120;
        });
        let wikiTitle = goodH ? goodH.textContent.replace(/\s+/g, " ").trim() : "";
        if (!wikiTitle) {
          wikiTitle = (document.title || "")
            .replace(/^r\/[^:\-|]+\s*(?:Wiki)?\s*[:\-|]\s*/i, "")
            .replace(/\s*(?:Series\s*Guide|Wiki)\s*$/i, "")
            .replace(/\s*[:|-]\s*(?:r\/)?[A-Za-z0-9_]+\s*$/i, "")
            .trim();
        }
        if (!wikiTitle || /^r\//i.test(wikiTitle)) {
          const slug = location.pathname.replace(/\/+$/, "").split("/").pop() || "Reddit Serie";
          wikiTitle = decodeURIComponent(slug).replace(/[_-]+/g, " ").replace(/\b\w/g, c => c.toUpperCase());
        }
        return { site: "reddit", url: href, title: wikiTitle, author: wikiAuthor || "Reddit", coverUrl: "", chapters };
      }
    }
    const postTitle = (document.querySelector("h1[slot='title'], h1, a.title")?.textContent || document.title || "").trim();
    const postAuthor = (document.querySelector("a[href*='/user/'], a[href*='/u/'], .author")?.textContent || "Reddit").replace(/^\/?u\//i, "").trim();
    const bodyEl = document.querySelector("shreddit-post [slot='text-body'], [data-click-id='text'], .usertext-body .md, .expando .md");
    if (bodyEl) {
      chapters.push({ num: 1, title: postTitle || "Post", url: href, html: bodyEl.innerHTML });
    }
    return { site: "reddit", url: href, title: postTitle, author: postAuthor, coverUrl: "", chapters };
  }

  // 3. Webnovel.com (TOC / catalog page or open chapter)
  if (host.includes("webnovel.com")) {
    const title = (document.querySelector("h1, .g_h1, .book-name, .cha-tit h1")?.textContent || document.title || "").replace(/\s*-\s*WebNovel.*$/i, "").trim();
    const author = (document.querySelector("a[href*='/profile/'], .c_s a")?.textContent || "Webnovel").trim();
    const covEl = document.querySelector(".g_thumb img, img.book-cover") || document.querySelector("meta[property='og:image']");
    let coverUrl = "";
    if (covEl) {
      const raw = covEl.getAttribute("src") || covEl.getAttribute("content") || "";
      if (raw && !raw.startsWith("data:")) {
        try { coverUrl = new URL(raw, location.href).href; } catch {}
      }
    }
    const chapters = [];
    const seen = new Set();
    document.querySelectorAll(".volume-item a[href*='/book/'], .j_catalog_list a[href*='/book/'], .chapter-list a[href*='/book/']").forEach(a => {
      if (a.querySelector(".icon-lock, ._lock, .lock, svg[class*='lock']") || a.classList.contains("_lock")) return;
      try {
        const abs = new URL(a.getAttribute("href"), location.origin).href.split("?")[0];
        if (seen.has(abs)) return;
        seen.add(abs);
        chapters.push({
          num: chapters.length + 1,
          title: (a.textContent || `Kapitel ${chapters.length + 1}`).replace(/\s+/g, " ").trim(),
          url: abs,
          html: ""
        });
      } catch {}
    });
    if (!chapters.length) {
      const chBody = document.querySelector(".cha-words, .chapter_content, .cha-content");
      if (chBody) {
        chapters.push({ num: 1, title: title || "Kapitel 1", url: href, html: chBody.innerHTML });
      }
    }
    return { site: "webnovel", url: href, title, author, coverUrl, chapters };
  }

  // 4. Universal Webnovel Extractor (works on virtually any novel site: TOC list OR Chapter 1 -> Next chain!)
  const title = (document.querySelector("h1, .novel-title, .book-title, .entry-title")?.textContent || document.title || href)
    .replace(/\s*[-|–—]\s*[^-|–—]{2,35}$/, "")
    .trim();
  const authEl = document.querySelector("[rel='author'], .author a, .author-name, a[href*='/author/'], meta[name='author']");
  const author = (authEl?.getAttribute?.("content") || authEl?.textContent || host.replace(/^www\./, "")).trim();

  // Universal cover detection — ALWAYS search body <img> BEFORE <head> meta[property='og:image'] (querySelector uses DOM order!)
  let coverUrl = "";
  const extractImgSrc = (el) => {
    if (!el) return "";
    const raw = el.getAttribute("data-src") || el.getAttribute("data-lazy-src") || el.getAttribute("src") || el.getAttribute("content") || "";
    if (!raw || raw.startsWith("data:")) return "";
    try { return new URL(raw, location.href).href; } catch { return ""; }
  };
  // 1. Explicit book-cover containers (never combined with <head> meta!)
  const explicitCov = document.querySelector(".summary_image img, .book-cover img, .novel-cover img, .fic-header img, .cover img, img[class*='cover' i], img[alt*='cover' i]");
  coverUrl = extractImgSrc(explicitCov);
  // 2. Portrait / title-matching <img> in body (excluding logos, avatars, sliders & related carousels)
  if (!coverUrl) {
    const titleLow = (title || "").toLowerCase().trim();
    const bodyImgs = Array.from(document.querySelectorAll("body img")).filter(img => {
      if (img.closest("header, nav, footer, .logo, [class*='logo' i], [class*='slider' i], [class*='carousel' i], [class*='related' i], [class*='avatar' i]")) return false;
      const src = extractImgSrc(img);
      if (!src || /logo|icon|avatar|badge|emoji/i.test(src)) return false;
      return true;
    });
    const titleMatch = titleLow.length >= 3
      ? bodyImgs.find(img => (img.getAttribute("alt") || "").toLowerCase().includes(titleLow))
      : null;
    const portraitMatch = bodyImgs.find(img => {
      const w = img.naturalWidth || Number(img.getAttribute("width") || 0);
      const h = img.naturalHeight || Number(img.getAttribute("height") || 0);
      return w >= 120 && h > w * 1.05;
    });
    coverUrl = extractImgSrc(titleMatch || portraitMatch);
  }
  // 3. Last-resort fallback: og:image (often landscape social banner)
  if (!coverUrl) {
    coverUrl = extractImgSrc(document.querySelector("meta[property='og:image']"));
  }

  // Helper: check if a chapter card/link is locked/paid (never bypass paywalls)
  const isLockedLink = (a) => {
    const checkNode = (el) => {
      if (!el) return false;
      const txt = (el.innerText || el.textContent || "").replace(/\s+/g, " ").trim();
      if (/\bfree\s+in\s+\d/i.test(txt)) return true; // e.g. "Free in 8h", "Free in 2 days" -> NOT free yet!
      const isStandaloneFree = /\bfree\b/i.test(txt) && !/\bfree\s+in\b/i.test(txt);
      if (/\b(locked|vip|premium|coins?|paid|unlock|early\s+access)\b/i.test(txt) && !isStandaloneFree) return true;
      if (el.querySelector(".lock, .icon-lock, ._lock, .fa-lock, [class*='lock' i], [aria-label*='lock' i], svg[data-icon='lock']")) return true;
      return false;
    };
    if (checkNode(a)) return true;
    const parent = a.closest("li, .chapter-item, .chap-item, [class*='chapter']");
    if (parent && parent !== a && (parent.innerText || "").length < 180 && checkNode(parent)) return true;
    return false;
  };

  // Mode A: Detect a Table-of-Contents / Chapter List on the current page
  const tocChapters = [];
  const seenToc = new Set();
  let lockedTocCount = 0;
  const basePath = location.pathname.replace(/\/+$/, "");
  const allLinks = Array.from(document.querySelectorAll("a[href]"));
  for (const a of allLinks) {
    if (a.closest("aside, .sidebar, [class*='related' i], [class*='slider' i], [class*='carousel' i], [class*='recommend' i]")) continue;
    const rawHref = a.getAttribute("href") || "";
    if (!rawHref || rawHref.startsWith("#") || rawHref.startsWith("javascript:")) continue;
    let abs = "";
    try {
      const u = new URL(rawHref, location.href);
      if (u.origin !== location.origin) continue;
      abs = u.href.split("#")[0];
    } catch { continue; }
    if (abs === href.split("#")[0] || seenToc.has(abs)) continue;

    const cleanTxt = (a.innerText || a.textContent || "").replace(/\s+/g, " ").trim();
    const pathLow = new URL(abs).pathname.toLowerCase();
    const looksLikeChText = /^(?:ch(?:apter|\.)?|kapitel|ep(?:isode|\.)?|part|prolog(?:ue)?|epilog(?:ue)?|vol(?:ume)?\.?\s*\d+\s*ch)/i.test(cleanTxt);
    const looksLikeChUrl = /(?:\/chapter|\/ch[-_\/]?\d|\/ep[-_\/]?\d|\/c\d+)/i.test(pathLow) || (basePath.length > 4 && pathLow.startsWith(basePath.toLowerCase() + "/") && /\d/.test(pathLow.slice(basePath.length)));

    if (!looksLikeChText && !looksLikeChUrl) continue;
    if (/^(home|browse|search|login|sign\s*up|register|bookmark|continue\s*reading|read\s*now|read\s*first|read\s*last|start\s*reading|latest\s*:|newest\s*:|first\s+chapter|last\s+chapter)/i.test(cleanTxt)) continue;
    if (isLockedLink(a)) { lockedTocCount++; continue; }

    seenToc.add(abs);
    const chTitle = cleanTxt.replace(/\bFree\b/gi, "").replace(/\s+/g, " ").trim() || `Kapitel ${tocChapters.length + 1}`;
    tocChapters.push({ num: tocChapters.length + 1, title: chTitle, url: abs, html: "" });
  }

  const hasPaginationToPage1 = !!document.querySelector('.pagination [data-page="1"], [class*="paginat" i] [data-page="1"], nav [data-page="1"]');
  if (lockedTocCount < 2) {
    document.querySelectorAll(".wp-manga-chapter, .chapter-item, .chap-item, li[class*='chapter' i], div[class*='chapter-item' i]").forEach(el => {
      const t = (el.innerText || el.textContent || "").replace(/\s+/g, " ").trim();
      if (t.length < 180 && /\b(free\s+in\s+\d|locked|vip|premium|coins?|unlock)\b/i.test(t)) lockedTocCount++;
    });
  }

  if (tocChapters.length >= 2 || lockedTocCount >= 2 || hasPaginationToPage1) {
    // Auto-reverse if newest-first (e.g., Chapter 182 ... Chapter 1)
    if (tocChapters.length >= 2) {
      const firstNum = Number((tocChapters[0].title.match(/(\d+)/) || [])[1] || 0);
      const lastNum = Number((tocChapters[tocChapters.length - 1].title.match(/(\d+)/) || [])[1] || 0);
      if (firstNum > lastNum && lastNum > 0) {
        tocChapters.reverse();
        tocChapters.forEach((c, idx) => { c.num = idx + 1; });
      }
    }
    // Detect additional TOC pagination pages (e.g. ?page=1, ?page=2, /page/2)
    const tocPageUrls = [];
    const seenPages = new Set([href.split("#")[0]]);
    for (const a of allLinks) {
      const rawH = a.getAttribute("href") || "";
      if (!rawH || rawH.startsWith("#")) continue;
      let absP = "";
      try {
        const u = new URL(rawH, location.href);
        if (u.origin !== location.origin) continue;
        absP = u.href.split("#")[0];
      } catch { continue; }
      if (seenPages.has(absP)) continue;
      const pTxt = (a.innerText || a.textContent || "").trim();
      const isPageLink = (/^\d{1,3}$/.test(pTxt) && Number(pTxt) >= 1 && Number(pTxt) <= 25)
        && (absP.includes("page=") || absP.includes("/page/") || absP.includes("p="));
      if (isPageLink) {
        seenPages.add(absP);
        tocPageUrls.push({ pageNum: Number(pTxt), url: absP });
      }
    }
    tocPageUrls.sort((a, b) => a.pageNum - b.pageNum);
    return {
      site: "generic_toc",
      url: href,
      title,
      author,
      coverUrl,
      lockedCount: lockedTocCount,
      tocPageUrls: tocPageUrls.slice(0, 15).map(x => x.url),
      chapters: tocChapters
    };
  }

  // Mode B: On a single chapter page -> grab clean body AND detect "Next Chapter" link for auto-following!
  const cands = Array.from(document.querySelectorAll("#chapter-content, .chapter-content, .chapter-c, .reading-content, .chapter-inner, .cha-words, .entry-content, .post-content, .storytext, article, main"));
  const best = cands.length
    ? cands.reduce((a, b) => ((b.innerText || "").length > (a.innerText || "").length ? b : a))
    : document.body;
  let nextUrl = "";
  const nextEl = document.querySelector("a[rel='next'][href], a.next_page[href], a[id*='next_chap' i][href], a[class*='next-chap' i][href], a[class*='btn-next' i][href]")
    || allLinks.find(a => {
      const t = (a.innerText || a.textContent || "").replace(/\s+/g, " ").trim();
      return /^(next(\s+chapter|\s+chap\.?|\s+ep\.?)?|nächstes(\s+kapitel)?|next\s*[›»→]|→|»)$/i.test(t);
    });
  if (nextEl && nextEl.getAttribute("href") && !isLockedLink(nextEl)) {
    try {
      const nu = new URL(nextEl.getAttribute("href"), location.href);
      if (nu.origin === location.origin && nu.href.split("#")[0] !== href.split("#")[0]) {
        nextUrl = nu.href.split("#")[0];
      }
    } catch {}
  }

  return {
    site: nextUrl ? "generic_next" : "generic",
    url: href,
    title,
    author,
    coverUrl,
    nextUrl,
    chapters: [{ num: 1, title, url: href, html: best ? best.innerHTML : "" }]
  };
}

// Executed inside the user's open tab: fetches ONE chapter same-origin using the user's own browser session
async function fetchSingleChapterInPage(chapterUrl, site) {
  try {
    if (site === "reddit") {
      // 1. Try Reddit JSON API same-origin
      try {
        const jsonUrl = chapterUrl.replace(/\/+$/, "") + ".json";
        const r = await fetch(jsonUrl, { credentials: "include" });
        if (r.ok) {
          const data = await r.json();
          const post = data?.[0]?.data?.children?.[0]?.data;
          if (post) {
            const tmp = document.createElement("textarea");
            tmp.innerHTML = post.selftext_html || "";
            const decoded = tmp.value || (post.selftext ? `<p>${post.selftext.replace(/\n\n+/g, "</p><p>")}</p>` : "");
            if (decoded) return { ok: true, html: decoded, title: post.title || "", author: post.author || "" };
          }
        }
      } catch {}
      // 2. Fallback: fetch normal HTML page same-origin (works even when .json is blocked!)
      const hr = await fetch(chapterUrl, { credentials: "include" });
      if (!hr.ok) return { ok: false, status: hr.status };
      const htxt = await hr.text();
      const hdoc = new DOMParser().parseFromString(htxt, "text/html");
      const postEl = hdoc.querySelector("shreddit-post [slot='text-body'], [id$='-post-rtjson-content'], [data-click-id='text'], .usertext-body .md, .expando .md, .md");
      if (!postEl) return { ok: false, status: 404 };
      const pTitle = (hdoc.querySelector("shreddit-post")?.getAttribute("post-title") || hdoc.querySelector("h1[slot='title'], h1")?.textContent || "").trim();
      const pAuth = (hdoc.querySelector("shreddit-post")?.getAttribute("author") || "").trim();
      return { ok: true, html: postEl.innerHTML, title: pTitle, author: pAuth };
    }

    const r = await fetch(chapterUrl, { credentials: "include" });
    if (!r.ok) return { ok: false, status: r.status };
    const text = await r.text();
    const doc = new DOMParser().parseFromString(text, "text/html");

    if (site === "ffn") {
      const el = doc.querySelector("#storytext, .storytext");
      if (!el) return { ok: false, status: 403, blocked: true };
      return { ok: true, html: el.innerHTML };
    }

    if (site === "webnovel") {
      const el = doc.querySelector(".cha-words, .chapter_content, .cha-content");
      if (!el) return { ok: false, status: 403, locked: true };
      return { ok: true, html: el.innerHTML };
    }

    // Universal clean chapter extraction + next-chapter detection
    // Prefer dedicated chapter-body containers FIRST (before broad <article>/<main> which often include comments!)
    const strictCands = Array.from(doc.querySelectorAll("#chapter-content, .chapter-content, .chapter-c, .reading-content, .chapter-inner, .cha-words, .storytext"));
    const broadCands = Array.from(doc.querySelectorAll(".entry-content, .post-content, article, main"));
    const pickBest = (list) => list.length ? list.reduce((a, b) => ((b.textContent || "").length > (a.textContent || "").length ? b : a)) : null;
    let el = pickBest(strictCands);
    if (!el || (el.textContent || "").trim().length < 200) {
      el = pickBest(broadCands) || el || doc.body;
    }
    if (!el) return { ok: false, status: 404 };
    // Convert XenForo / forum spoilers into standard <details><summary> BEFORE stripping buttons
    el.querySelectorAll(".bbCodeSpoiler").forEach(sp => {
      try {
        const btn = sp.querySelector(".bbCodeSpoiler-button, button");
        const content = sp.querySelector(".bbCodeSpoiler-content, .bbCodeBlock-content");
        if (!content) return;
        const det = doc.createElement("details");
        det.className = "iv-spoiler";
        const sum = doc.createElement("summary");
        sum.textContent = (btn?.textContent || "Spoiler").replace(/\s+/g, " ").trim();
        det.appendChild(sum);
        const body = doc.createElement("div");
        body.className = "iv-spoiler-body";
        body.innerHTML = content.innerHTML;
        det.appendChild(body);
        sp.replaceWith(det);
      } catch {}
    });
    // Resolve lazy/relative <img> URLs to absolute URLs so importer embeds them offline into the EPUB
    el.querySelectorAll("img").forEach(img => {
      const raw = (img.getAttribute("data-src") || img.getAttribute("data-lazy-src") || img.getAttribute("data-original") || img.getAttribute("src") || "").trim();
      if (!raw || raw.startsWith("data:")) return;
      try {
        img.setAttribute("src", new URL(raw, chapterUrl).href);
      } catch {}
    });
    el.querySelectorAll("script, style, nav, header, footer, aside, form, textarea, input, select, button, iframe, .ads, .advertisement, .comments, #comments, #respond, .comment-respond, .comments-area, .comment-list, [id*='comment' i], [class*='comment-form' i], [class*='comment-respond' i], .chapter-discussion, .discussion, .sharedaddy, .jp-relatedposts, .related-posts").forEach(n => n.remove());
    // Strip trailing "Chapter Discussion" / "Leave a Reply" headings if present outside form containers
    el.querySelectorAll("h1, h2, h3, h4, h5, p, div").forEach(n => {
      const t = (n.textContent || "").replace(/\s+/g, " ").trim();
      if (/^(chapter\s+discussion\b|leave\s+a\s+reply\b|cancel\s+reply\b)/i.test(t) && t.length < 120) {
        n.remove();
      }
    });
    const cleanText = (el.textContent || "").replace(/\s+/g, " ").trim();
    const txtLen = cleanText.length;
    const looksPaywalled = txtLen < 160 || (
      txtLen < 900 && /\b(unlock\s+this\s+chapter|buy\s+coins|purchase\s+coins|vip\s+chapter|sign\s+in\s+to\s+unlock|subscribe\s+to\s+read|locked\s+chapter|premium\s+chapter|patreon\s+exclusive)\b/i.test(cleanText)
    );
    if (looksPaywalled) return { ok: false, status: 403, locked: true };

    const chTitle = (doc.querySelector("h1, h2.chapter-title, .chr-title, .chapter-title")?.textContent || "").replace(/\s+/g, " ").trim();
    let nextUrl = "";
    if (site === "generic_next") {
      const links = Array.from(doc.querySelectorAll("a[href]"));
      const nextEl = doc.querySelector("a[rel='next'][href], a.next_page[href], a[id*='next_chap' i][href], a[class*='next-chap' i][href], a[class*='btn-next' i][href]")
        || links.find(a => /^(next(\s+chapter|\s+chap\.?|\s+ep\.?)?|nächstes(\s+kapitel)?|next\s*[›»→]|→|»)$/i.test((a.textContent || "").replace(/\s+/g, " ").trim()));
      if (nextEl && nextEl.getAttribute("href")) {
        try {
          const base = new URL(chapterUrl);
          const nu = new URL(nextEl.getAttribute("href"), chapterUrl);
          if (nu.origin === base.origin && nu.href.split("#")[0] !== chapterUrl.split("#")[0]) {
            nextUrl = nu.href.split("#")[0];
          }
        } catch {}
      }
    }
    return { ok: true, html: el.innerHTML, title: chTitle, nextUrl };
  } catch (e) {
    return { ok: false, error: String(e?.message || e) };
  }
}

async function fetchCoverAsDataUrl(coverUrl) {
  if (!coverUrl) return "";
  try {
    const r = await fetch(coverUrl, { credentials: "include" });
    if (!r.ok) return "";
    const blob = await r.blob();
    if (!blob || blob.size < 400 || blob.size > 4_000_000) return "";
    const buf = await blob.arrayBuffer();
    const bytes = new Uint8Array(buf);
    let bin = "";
    for (let i = 0; i < bytes.length; i += 8192) {
      bin += String.fromCharCode(...bytes.subarray(i, i + 8192));
    }
    return `data:${blob.type || "image/jpeg"};base64,${btoa(bin)}`;
  } catch {
    return "";
  }
}

// Executed inside tab: fetches an additional TOC pagination page and extracts free chapter links
async function fetchExtraTocPageInPage(pageUrl, basePath) {
  try {
    const r = await fetch(pageUrl, { credentials: "include" });
    if (!r.ok) return { ok: false, chapters: [] };
    const html = await r.text();
    const doc = new DOMParser().parseFromString(html, "text/html");
    const isLockedLink = (a) => {
      const checkNode = (el) => {
        if (!el) return false;
        const txt = (el.textContent || "").replace(/\s+/g, " ").trim();
        if (/\bfree\s+in\s+\d/i.test(txt)) return true;
        const isStandaloneFree = /\bfree\b/i.test(txt) && !/\bfree\s+in\b/i.test(txt);
        if (/\b(locked|vip|premium|coins?|paid|unlock|early\s+access)\b/i.test(txt) && !isStandaloneFree) return true;
        if (el.querySelector(".lock, .icon-lock, ._lock, .fa-lock, [class*='lock' i], [aria-label*='lock' i], svg[data-icon='lock']")) return true;
        return false;
      };
      if (checkNode(a)) return true;
      const parent = a.closest("li, .chapter-item, .chap-item, [class*='chapter']");
      if (parent && parent !== a && (parent.textContent || "").length < 180 && checkNode(parent)) return true;
      return false;
    };
    const out = [];
    const seen = new Set();
    const pageOrigin = new URL(pageUrl).origin;
    for (const a of doc.querySelectorAll("a[href]")) {
      const rawHref = a.getAttribute("href") || "";
      if (!rawHref || rawHref.startsWith("#") || rawHref.startsWith("javascript:")) continue;
      let abs = "";
      try {
        const u = new URL(rawHref, pageUrl);
        if (u.origin !== pageOrigin) continue;
        abs = u.href.split("#")[0];
      } catch { continue; }
      if (seen.has(abs)) continue;
      const cleanTxt = (a.textContent || "").replace(/\s+/g, " ").trim();
      const pathLow = new URL(abs).pathname.toLowerCase();
      const looksLikeChText = /^(?:ch(?:apter|\.)?|kapitel|ep(?:isode|\.)?|part|prolog(?:ue)?|epilog(?:ue)?|vol(?:ume)?\.?\s*\d+\s*ch)/i.test(cleanTxt);
      const looksLikeChUrl = /(?:\/chapter|\/ch[-_\/]?\d|\/ep[-_\/]?\d|\/c\d+)/i.test(pathLow) || (basePath.length > 4 && pathLow.startsWith(basePath.toLowerCase() + "/") && /\d/.test(pathLow.slice(basePath.length)));
      if (!looksLikeChText && !looksLikeChUrl) continue;
      if (/^(home|browse|search|login|sign\s*up|register|bookmark|continue\s*reading|read\s*now|read\s*first|read\s*last|start\s*reading|latest\s*:|newest\s*:|first\s+chapter|last\s+chapter)/i.test(cleanTxt)) continue;
      if (isLockedLink(a)) continue;
      seen.add(abs);
      const chTitle = cleanTxt.replace(/\bFree\b/gi, "").replace(/\s+/g, " ").trim() || `Kapitel`;
      out.push({ title: chTitle, url: abs, html: "" });
    }
    return { ok: true, chapters: out };
  } catch {
    return { ok: false, chapters: [] };
  }
}

// Executed inside live tab: handles client-side / JS-rendered TOC pagination (e.g. React/Next/Vue page 2, 3...)
async function clickNextTocPageInPage(targetPageNum, prevUrlsArr, basePath) {
  try {
    const prevSet = new Set(prevUrlsArr || []);
    const targetTxt = String(targetPageNum);
    const isLockedLink = (a) => {
      const checkNode = (el) => {
        if (!el) return false;
        const txt = (el.innerText || el.textContent || "").replace(/\s+/g, " ").trim();
        if (/\bfree\s+in\s+\d/i.test(txt)) return true;
        const isStandaloneFree = /\bfree\b/i.test(txt) && !/\bfree\s+in\b/i.test(txt);
        if (/\b(locked|vip|premium|coins?|paid|unlock|early\s+access)\b/i.test(txt) && !isStandaloneFree) return true;
        if (el.querySelector(".lock, .icon-lock, ._lock, .fa-lock, [class*='lock' i], [aria-label*='lock' i], svg[data-icon='lock']")) return true;
        return false;
      };
      if (checkNode(a)) return true;
      const parent = a.closest("li, .chapter-item, .chap-item, [class*='chapter']");
      if (parent && parent !== a && (parent.innerText || "").length < 180 && checkNode(parent)) return true;
      return false;
    };

    const scrapeVisibleChapters = () => {
      const out = [];
      const seen = new Set();
      let lockedCount = 0;
      const pageHref = location.href.split("#")[0];
      for (const a of document.querySelectorAll("a[href]")) {
        const rawHref = a.getAttribute("href") || "";
        if (!rawHref || rawHref.startsWith("#") || rawHref.startsWith("javascript:")) continue;
        let abs = "";
        try {
          const u = new URL(rawHref, location.href);
          if (u.origin !== location.origin) continue;
          abs = u.href.split("#")[0];
        } catch { continue; }
        if (abs === pageHref || seen.has(abs)) continue;
        const cleanTxt = (a.innerText || a.textContent || "").replace(/\s+/g, " ").trim();
        const pathLow = new URL(abs).pathname.toLowerCase();
        const looksLikeChText = /^(?:ch(?:apter|\.)?|kapitel|ep(?:isode|\.)?|part|prolog(?:ue)?|epilog(?:ue)?|vol(?:ume)?\.?\s*\d+\s*ch)/i.test(cleanTxt);
        const looksLikeChUrl = /(?:\/chapter|\/ch[-_\/]?\d|\/ep[-_\/]?\d|\/c\d+)/i.test(pathLow) || (basePath.length > 4 && pathLow.startsWith(basePath.toLowerCase() + "/") && /\d/.test(pathLow.slice(basePath.length)));
        if (!looksLikeChText && !looksLikeChUrl) continue;
        if (/^(home|browse|search|login|sign\s*up|register|bookmark|continue\s*reading|read\s*now|read\s*first|read\s*last|start\s*reading|latest\s*:|newest\s*:|first\s+chapter|last\s+chapter)/i.test(cleanTxt)) continue;
        if (isLockedLink(a)) { lockedCount++; continue; }
        seen.add(abs);
        const chTitle = cleanTxt.replace(/\bFree\b/gi, "").replace(/\s+/g, " ").trim() || "Kapitel";
        out.push({ title: chTitle, url: abs, html: "" });
      }
      return { chapters: out, lockedCount };
    };

    // Measure the vertical position of the chapter links so we pick the pagination bar RIGHT next to the chapters (NOT Related Series carousel dots!)
    let lastChapY = null;
    for (const a of document.querySelectorAll("a[href]")) {
      const t = (a.innerText || a.textContent || "").replace(/\s+/g, " ").trim();
      if (/^(?:ch(?:apter|\.)?|kapitel|ep(?:isode|\.)?)\s*\d+/i.test(t)) {
        const r = a.getBoundingClientRect();
        if (r.height > 0 && (lastChapY === null || r.bottom > lastChapY)) lastChapY = r.bottom;
      }
    }

    // Priority 1: Exact [data-page="N"] inside pagination bar (WordPress Madara, Bcat, NovelFull, Vue/React)
    const dataPageHits = Array.from(document.querySelectorAll(`.pagination [data-page="${targetTxt}"], [class*="paginat" i] [data-page="${targetTxt}"], nav [data-page="${targetTxt}"]`))
      .filter(el => {
        if (el.disabled || el.getAttribute("aria-disabled") === "true") return false;
        const t = (el.innerText || el.textContent || "").replace(/\s+/g, " ").trim();
        return t === targetTxt;
      });

    // Priority 2: Generic pagination control for targetPageNum (excluding coin badges / chapter cards / carousel dots)
    const candidates = dataPageHits.length ? dataPageHits : Array.from(document.querySelectorAll("button, a, [role='button'], li, span, div"))
      .filter(el => {
        if (el.disabled || el.getAttribute("aria-disabled") === "true") return false;
        if (el.children.length > 0 && el.querySelector("button, a, span, div")) return false;
        if (el.closest("[class*='slick-dot' i], [class*='swiper' i], [class*='carousel' i], [class*='slider' i], [class*='related' i], .wp-manga-chapter, .chapter-item, .coin, [class*='coin' i]")) return false;
        const t = (el.innerText || el.textContent || "").replace(/\s+/g, " ").trim();
        if (t !== targetTxt) return false;
        const rect = el.getBoundingClientRect();
        if (rect.width < 10 || rect.height < 12 || rect.width > 90 || rect.height > 60) return false;
        const p1 = el.parentElement;
        if (!p1) return false;
        const p1Txt = (p1.innerText || "").replace(/\s+/g, " ").trim();
        const container = (p1Txt.length <= 4 && p1.parentElement) ? p1.parentElement : p1;
        const cTxt = (container.innerText || "").replace(/\s+/g, " ").trim();
        if (cTxt.length > 160) return false;
        return /\b1\b/.test(cTxt) && (/\b2\b/.test(cTxt) || /\b3\b/.test(cTxt) || /[›»>]|next/i.test(cTxt));
      });

    if (!candidates.length) return { ok: false, clicked: false, chapters: [], debug: { target: targetTxt, candCount: 0, lastChapY } };
    // Pick the candidate closest vertically to the bottom of the chapter list!
    let btn = candidates[0];
    if (lastChapY !== null && candidates.length > 1) {
      btn = candidates.reduce((best, cur) => {
        const db = Math.abs(best.getBoundingClientRect().top - lastChapY);
        const dc = Math.abs(cur.getBoundingClientRect().top - lastChapY);
        return dc < db ? cur : best;
      });
    }
    const anchor = btn.tagName === "A" ? btn : btn.closest("a[href]");
    const rawLinkHref = anchor ? (anchor.getAttribute("href") || "") : "";
    const hasDataPage = !!(btn.getAttribute("data-page") || anchor?.getAttribute("data-page"));
    let isRealSameNovelHref = false;
    if (anchor && rawLinkHref && !hasDataPage && !rawLinkHref.startsWith("#") && !rawLinkHref.startsWith("javascript:")) {
      try {
        const tu = new URL(rawLinkHref, location.href);
        // Only fetch directly if href stays on this novel's path (NOT dummy "/?t=2" homepage links!)
        if (tu.origin === location.origin && tu.pathname.toLowerCase().startsWith(basePath.toLowerCase())) {
          isRealSameNovelHref = true;
        }
      } catch {}
    }
    const dbg = {
      target: targetTxt,
      candCount: candidates.length,
      dataPageMatch: dataPageHits.length > 0,
      lastChapY: lastChapY !== null ? Math.round(lastChapY) : null,
      pickedTag: btn.tagName,
      pickedTop: Math.round(btn.getBoundingClientRect().top),
      pickedHref: rawLinkHref,
      usedFetch: false
    };

    // If the pagination item is a real same-novel <a href="..."> link (not a JS data-page link), fetch directly!
    if (isRealSameNovelHref) {
      dbg.usedFetch = true;
      try {
        const targetUrl = new URL(rawLinkHref, location.href).href;
        const r = await fetch(targetUrl, { credentials: "include" });
        if (r.ok) {
          const html = await r.text();
          const doc = new DOMParser().parseFromString(html, "text/html");
          const out = [];
          const seen = new Set();
          let lockedCount = 0;
          const pageOrigin = new URL(targetUrl).origin;
          const curPageNoHash = targetUrl.split("#")[0];
          for (const a of doc.querySelectorAll("a[href]")) {
            const rh = a.getAttribute("href") || "";
            if (!rh || rh.startsWith("#") || rh.startsWith("javascript:")) continue;
            let abs = "";
            try {
              const u = new URL(rh, targetUrl);
              if (u.origin !== pageOrigin) continue;
              abs = u.href.split("#")[0];
            } catch { continue; }
            if (abs === curPageNoHash || seen.has(abs)) continue;
            const cleanTxt = (a.textContent || "").replace(/\s+/g, " ").trim();
            const pathLow = new URL(abs).pathname.toLowerCase();
            const looksLikeChText = /^(?:ch(?:apter|\.)?|kapitel|ep(?:isode|\.)?|part|prolog(?:ue)?|epilog(?:ue)?|vol(?:ume)?\.?\s*\d+\s*ch)/i.test(cleanTxt);
            const looksLikeChUrl = /(?:\/chapter|\/ch[-_\/]?\d|\/ep[-_\/]?\d|\/c\d+)/i.test(pathLow) || (basePath.length > 4 && pathLow.startsWith(basePath.toLowerCase() + "/") && /\d/.test(pathLow.slice(basePath.length)));
            if (!looksLikeChText && !looksLikeChUrl) continue;
            if (/^(home|browse|search|login|sign\s*up|register|bookmark|continue\s*reading|read\s*now|read\s*first|read\s*last|start\s*reading|latest\s*:|newest\s*:|first\s+chapter|last\s+chapter)/i.test(cleanTxt)) continue;
            if (isLockedLink(a)) { lockedCount++; continue; }
            seen.add(abs);
            const chTitle = cleanTxt.replace(/\bFree\b/gi, "").replace(/\s+/g, " ").trim() || "Kapitel";
            out.push({ title: chTitle, url: abs, html: "" });
          }
          if (out.length > 0 || lockedCount > 0) {
            return { ok: true, clicked: true, chapters: out, freshCount: out.filter(c => !prevSet.has(c.url)).length, lockedCount, debug: dbg };
          }
        }
      } catch {}
    }

    btn.scrollIntoView({ block: "center", behavior: "instant" });
    btn.click();

    // Poll until chapter URLs actually change (SPA / AJAX render)
    for (let attempt = 0; attempt < 22; attempt++) {
      await new Promise(r => setTimeout(r, 150));
      const snap = scrapeVisibleChapters();
      const fresh = snap.chapters.filter(c => !prevSet.has(c.url));
      if (fresh.length > 0 || (snap.lockedCount > 0 && snap.chapters.length === 0)) {
        return { ok: true, clicked: true, chapters: snap.chapters, freshCount: fresh.length, lockedCount: snap.lockedCount, debug: dbg };
      }
    }
    const finalSnap = scrapeVisibleChapters();
    return { ok: true, clicked: true, chapters: finalSnap.chapters, freshCount: 0, lockedCount: finalSnap.lockedCount, debug: dbg };
  } catch (err) {
    return { ok: false, clicked: false, chapters: [], debug: { error: String(err?.message || err) } };
  }
}

// Persistent active-job state + rotating single-run temp log (overwritten on each new run!)
let activeJobState = { running: false, cancelled: false, pct: 0, message: "", eta: "" };
let activeLogLines = [];

function extLog(msg, reset = false) {
  const ts = new Date().toISOString().slice(11, 19);
  const line = `[${ts}] ${msg}`;
  if (reset) activeLogLines = [line];
  else activeLogLines.push(line);
  if (activeLogLines.length > 400) activeLogLines = activeLogLines.slice(-400);
  try {
    chrome.storage.local.set({ inkvault_last_log: activeLogLines.join("\n") }).catch?.(() => {});
  } catch {}
  try {
    fetch(`${READER_URL}/api/ext/log`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ reset, line })
    }).catch(() => {});
  } catch {}
}

async function fetchSingleChapterSafe(tabId, chapterUrl, site) {
  // Prefer executing in the live tab; if user navigated/reloaded/closed the tab, fall back to direct fetch in background.js!
  try {
    const res = await chrome.scripting.executeScript({
      target: { tabId },
      func: fetchSingleChapterInPage,
      args: [chapterUrl, site]
    });
    if (res?.[0]?.result) return res[0].result;
  } catch {}
  try {
    const r = await fetch(chapterUrl, { credentials: "include" });
    if (!r.ok) return { ok: false, status: r.status };
    const txt = await r.text();
    const stripped = txt.replace(/<script[\s\S]*?<\/script>/gi, "").replace(/<style[\s\S]*?<\/style>/gi, "");
    const plainLen = stripped.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim().length;
    if (plainLen < 160) return { ok: false, status: 403, locked: true };
    return { ok: true, html: stripped };
  } catch (e) {
    return { ok: false, error: String(e?.message || e) };
  }
}

async function fetchBrowserBookFromTab(tab, onProgress = null, options = {}) {
  const isCancelled = () => !!activeJobState.cancelled || (typeof options?.isCancelled === "function" && !!options.isCancelled());
  if (isCancelled()) return null;
  const planRes = await chrome.scripting.executeScript({
    target: { tabId: tab.id },
    func: extractBrowserBookPlanInPage
  });
  const plan = planRes?.[0]?.result;
  if (!plan || !Array.isArray(plan.chapters) || (!plan.chapters.length && plan.site !== "generic_toc")) {
    extLog(`PLAN_EMPTY url=${tab.url}`);
    return null;
  }
  extLog(`PLAN site=${plan.site} initialChapters=${plan.chapters.length} lockedOnPage=${plan.lockedCount || 0} tocPageUrls=${(plan.tocPageUrls || []).length} url=${plan.url}`);
  if (plan.tocPageUrls && plan.tocPageUrls.length) {
    extLog(`TOC_URLS ${plan.tocPageUrls.join(", ")}`);
  }

  // If generic_toc has extra pagination pages (Page 1, 2, 3...), collect all FREE chapters regardless of which page user started on!
  if (plan.site === "generic_toc") {
    const seenUrls = new Set(plan.chapters.map(c => c.url));
    const basePath = new URL(plan.url).pathname.replace(/\/+$/, "");
    if (Array.isArray(plan.tocPageUrls) && plan.tocPageUrls.length) {
      // SSR URL-based pagination (?page=1, ?page=2, /page/2, ...)
      for (let pi = 0; pi < plan.tocPageUrls.length; pi++) {
        if (isCancelled()) break;
        if (onProgress) await onProgress(6, `🔎 Prüfe Inhaltsverzeichnis (${pi + 1}/${plan.tocPageUrls.length})…`);
        try {
          const pr = await chrome.scripting.executeScript({
            target: { tabId: tab.id },
            func: fetchExtraTocPageInPage,
            args: [plan.tocPageUrls[pi], basePath]
          });
          const allOnPage = pr?.[0]?.result?.chapters || [];
          if (!allOnPage.length) break; // No free chapters left on this page -> stop cleanly!
          for (const c of allOnPage) {
            if (!seenUrls.has(c.url)) {
              seenUrls.add(c.url);
              plan.chapters.push({ num: plan.chapters.length + 1, title: c.title, url: c.url, html: "" });
            }
          }
        } catch { break; }
        await new Promise(r => setTimeout(r, 300));
      }
    } else {
      // SPA / JS-rendered pagination (e.g. React/Vue/Next.js buttons: 1, 2, 3, ...)
      // Always try Page 1 first if user might have started on Page 2, 3, ...
      let consecutiveEmpty = 0;
      for (let pageNum = 1; pageNum <= 15; pageNum++) {
        if (isCancelled()) break;
        if (onProgress) await onProgress(6, `🔎 Prüfe Inhaltsverzeichnis Seite ${pageNum}…`);
        try {
          const pr = await chrome.scripting.executeScript({
            target: { tabId: tab.id },
            func: clickNextTocPageInPage,
            args: [pageNum, Array.from(seenUrls), basePath]
          });
          const res = pr?.[0]?.result;
          extLog(`SPA_PAGE ${pageNum}: clicked=${res?.clicked} total=${res?.chapters?.length || 0} fresh=${res?.freshCount || 0} locked=${res?.lockedCount || 0} dbg=${JSON.stringify(res?.debug || {})}`);
          if (!res || !res.clicked) {
            if (pageNum > 1) break;
            continue;
          }
          const allOnPage = res.chapters || [];
          if (allOnPage.length === 0) {
            extLog(`SPA_STOP page=${pageNum} reason=0_free_chapters`);
            // Page has only paid/locked chapters -> stop cleanly!
            break;
          }
          let addedHere = 0;
          for (const c of allOnPage) {
            if (!seenUrls.has(c.url)) {
              seenUrls.add(c.url);
              plan.chapters.push({ num: plan.chapters.length + 1, title: c.title, url: c.url, html: "" });
              addedHere++;
            }
          }
          if (onProgress && addedHere > 0) {
            await onProgress(6, `🔎 Seite ${pageNum}: +${addedHere} freie Kapitel (gesamt ${plan.chapters.length})…`);
          }
          // If we're past Page 2 and a page added 0 new chapters, stop
          if (pageNum >= 3 && addedHere === 0) {
            consecutiveEmpty++;
            if (consecutiveEmpty >= 1) break;
          } else {
            consecutiveEmpty = 0;
          }
        } catch {
          // If clicking the pagination button triggered a full page navigation, wait for load & scrape the new page!
          try {
            for (let w = 0; w < 20; w++) {
              await new Promise(r => setTimeout(r, 250));
              const tInfo = await chrome.tabs.get(tab.id);
              if (tInfo && tInfo.status === "complete") break;
            }
            const reRes = await chrome.scripting.executeScript({
              target: { tabId: tab.id },
              func: extractBrowserBookPlanInPage
            });
            const reChaps = reRes?.[0]?.result?.chapters || [];
            if (!reChaps.length) break;
            for (const c of reChaps) {
              if (!seenUrls.has(c.url)) {
                seenUrls.add(c.url);
                plan.chapters.push({ num: plan.chapters.length + 1, title: c.title, url: c.url, html: "" });
              }
            }
          } catch { break; }
        }
        await new Promise(r => setTimeout(r, 250));
      }
    }
    // Filter out foreign "Related Novels" / sidebar links when the majority of chapters live under this novel's basePath!
    if (basePath.length > 4 && plan.chapters.length >= 3) {
      const prefix = basePath.toLowerCase() + "/";
      const sameNovel = plan.chapters.filter(c => {
        try { return new URL(c.url).pathname.toLowerCase().startsWith(prefix); } catch { return false; }
      });
      if (sameNovel.length >= Math.max(2, Math.floor(plan.chapters.length * 0.6))) {
        const dropped = plan.chapters.length - sameNovel.length;
        if (dropped > 0) extLog(`FILTER_FOREIGN_LINKS dropped=${dropped} kept=${sameNovel.length} prefix=${prefix}`);
        plan.chapters = sameNovel;
      }
    }
    // Sort numbered chapters cleanly (Chapter 1, 2, ..., 182) so starting on Page 2 still produces 1 -> 182!
    const numOf = (t) => {
      const m = (t || "").match(/(?:ch(?:apter|\.)?|kapitel|ep(?:isode|\.)?|part)\s*(\d+(?:\.\d+)?)/i) || (t || "").match(/(\d+(?:\.\d+)?)/);
      return m ? parseFloat(m[1]) : null;
    };
    const numberedCount = plan.chapters.filter(c => numOf(c.title) !== null).length;
    if (plan.chapters.length >= 2 && numberedCount >= plan.chapters.length * 0.75) {
      plan.chapters.sort((a, b) => {
        const na = numOf(a.title);
        const nb = numOf(b.title);
        if (na === null && nb === null) return 0;
        if (na === null) return 1;
        if (nb === null) return -1;
        return na - nb;
      });
      plan.chapters.forEach((c, idx) => { c.num = idx + 1; });
    }
  }

  if (isCancelled()) return null;

  // Always fetch the latest cover (even when there are 0 new chapters!)
  const coverDataUrl = plan.coverUrl ? await fetchCoverAsDataUrl(plan.coverUrl) : "";
  const existingCount = Number(options?.existingCount || 0);
  const existingTitles = Array.isArray(options?.existingTitles) ? options.existingTitles : [];
  const totalRemoteChapters = plan.chapters.length;
  const isIncremental = existingCount > 0 && plan.site !== "generic_next";

  // Incremental delta update: skip already-imported chapters, fetch only genuinely new ones!
  let chaptersToFetch = plan.chapters;
  if (isIncremental) {
    const normTitle = (t) => String(t || "").toLowerCase().replace(/\bfree\b/g, "").replace(/[^a-z0-9]+/g, " ").trim();
    const existingTitleSet = new Set(existingTitles.map(normTitle).filter(Boolean));
    if (totalRemoteChapters <= existingCount) {
      chaptersToFetch = [];
    } else {
      chaptersToFetch = plan.chapters.slice(existingCount).filter(c => {
        const nt = normTitle(c.title);
        return !nt || !existingTitleSet.has(nt);
      });
    }
    extLog(`INCREMENTAL existing=${existingCount} remote=${totalRemoteChapters} toFetch=${chaptersToFetch.length} cover=${coverDataUrl ? "yes" : "no"}`);
    if (chaptersToFetch.length === 0) {
      if (onProgress) {
        await onProgress(94, `✓ Keine neuen Kapitel (${totalRemoteChapters}/${totalRemoteChapters}) — prüfe Cover…`);
      }
      return {
        url: plan.url,
        title: plan.title || tab.title || plan.url,
        author: plan.author || "",
        coverDataUrl,
        chapters: [],
        incremental: true,
        totalRemoteChapters,
        newChaptersCount: 0,
        note: ""
      };
    }
    if (onProgress) {
      await onProgress(12, `✨ ${chaptersToFetch.length} neue Kapitel gefunden (überspringe ${existingCount} vorhandene)…`);
    }
  }

  const chaptersOut = [];
  let author = plan.author || "";
  let realAuthorFound = false;
  const total = chaptersToFetch.length;
  // Tiered adaptive speed: 500ms -> 750ms -> 1000ms -> 1250ms on 429/503, auto-resets to base after 20 clean chapters!
  const delayTiers = plan.site === "ffn"
    ? [650, 950, 1250, 1600]
    : (plan.site === "reddit" ? [400, 700, 1000, 1250] : [500, 750, 1000, 1250]);
  let delayTier = 0;
  let delayMs = delayTiers[delayTier];
  let okStreak = 0;
  let skippedLocked = 0;
  let stoppedReason = "";

  // Special Mode B: Universal "Next Chapter ->" chain follower when starting directly on Chapter 1
  if (plan.site === "generic_next" && plan.nextUrl) {
    const visited = new Set([plan.url.split("#")[0]]);
    if (plan.chapters[0]?.html) {
      chaptersOut.push({ title: plan.chapters[0].title || "Kapitel 1", html: plan.chapters[0].html });
    }
    let nextUrl = plan.nextUrl;
    const MAX_CHAIN = 200;
    while (nextUrl && chaptersOut.length < MAX_CHAIN) {
      if (isCancelled()) { stoppedReason = `Abgebrochen (${chaptersOut.length} Kapitel).`; break; }
      const cleanNext = nextUrl.split("#")[0];
      if (visited.has(cleanNext)) break;
      visited.add(cleanNext);
      const pct = Math.min(93, Math.round(12 + 80 * (1 - 1 / (1 + chaptersOut.length / 18))));
      if (onProgress) {
        await onProgress(pct, `📖 Folge „Nächstes Kapitel“ (${chaptersOut.length + 1})…`);
      }
      await new Promise(r => setTimeout(r, delayMs));
      const d = await fetchSingleChapterSafe(tab.id, cleanNext, "generic_next");
      if (d && d.ok && d.html) {
        chaptersOut.push({ title: d.title || `Kapitel ${chaptersOut.length + 1}`, html: d.html });
        nextUrl = d.nextUrl || "";
      } else {
        if (d && (d.status === 403 || d.status === 429 || d.locked)) {
          stoppedReason = `Bei Kapitel ${chaptersOut.length + 1} gestoppt (${d.locked ? "gesperrt/Paywall" : d.status}). ${chaptersOut.length} Kapitel übernommen.`;
        }
        break;
      }
    }
    if (!chaptersOut.length) return null;
    return {
      url: plan.url,
      title: plan.title || tab.title || plan.url,
      author: author || plan.author || "",
      coverDataUrl,
      chapters: chaptersOut,
      note: stoppedReason
    };
  }

  const fetchStartedAt = Date.now();
  const formatEta = (doneCount) => {
    if (doneCount < 2 || total <= doneCount) return "";
    const elapsedMs = Date.now() - fetchStartedAt;
    const avgMs = elapsedMs / doneCount;
    const remSec = Math.max(1, Math.round(((total - doneCount) * avgMs) / 1000));
    return remSec >= 60 ? `~${Math.floor(remSec / 60)}m ${String(remSec % 60).padStart(2, "0")}s` : `~${remSec}s`;
  };

  for (let i = 0; i < total; i++) {
    if (isCancelled()) {
      stoppedReason = `⏹ Gestoppt bei Kapitel ${i}/${total}.`;
      break;
    }
    const ch = chaptersToFetch[i];
    const pct = Math.min(94, Math.max(8, Math.round(((i + 1) / total) * 92)));
    const etaText = formatEta(i);
    if (onProgress) {
      const prefix = isIncremental ? "📖 Lade neues Kapitel" : "📖 Lade Kapitel";
      await onProgress(pct, `${prefix} ${i + 1}/${total}: ${(ch.title || "").slice(0, 28)}…`, etaText);
    }
    if (ch.html) {
      chaptersOut.push({ title: ch.title || `Kapitel ${i + 1}`, html: ch.html });
      continue;
    }

    let d = null;
    let attempts = 0;
    const reqStartedAt = Date.now();
    while (attempts < 5) {
      if (isCancelled()) break;
      attempts++;
      d = await fetchSingleChapterSafe(tab.id, ch.url, plan.site);
      if (d && (d.status === 429 || d.status === 503) && attempts < 5) {
        // Step up one delay tier (500 -> 750 -> 1000 -> 1250ms) and reset clean-chapter streak
        if (attempts === 1 && delayTier < delayTiers.length - 1) {
          delayTier++;
        }
        delayMs = delayTiers[delayTier];
        okStreak = 0;
        const waitSec = attempts === 1 ? 8 : (attempts === 2 ? 15 : 25);
        extLog(`RATE_LIMIT status=${d.status} ch=${i + 1}/${total} tier=${delayTier} delayMs=${delayMs} wait=${waitSec}s`);
        for (let s = waitSec; s > 0; s--) {
          if (isCancelled()) break;
          if (onProgress) {
            await onProgress(pct, `⏳ Rate-Limit (${d.status}) bei Kap. ${i + 1}/${total} (${delayMs}ms) — weiter in ${s}s…`);
          }
          await new Promise(r => setTimeout(r, 1000));
        }
        continue;
      }
      break;
    }

    if (isCancelled()) {
      stoppedReason = `⏹ Gestoppt bei Kapitel ${i}/${total}.`;
      break;
    }

    if (d && d.ok && d.html) {
      okStreak++;
      if (delayTier > 0 && okStreak >= 20) {
        delayTier = 0;
        delayMs = delayTiers[0];
        okStreak = 0;
        extLog(`SPEED_RESTORED tier=0 delayMs=${delayMs} after 20 clean chapters at ch=${i + 1}/${total}`);
      }
      if (d.author && (plan.site === "reddit" || !author || author === "Reddit")) {
        if (!realAuthorFound) {
          author = d.author;
          realAuthorFound = true;
        }
      }
      chaptersOut.push({ title: d.title || ch.title || `Kapitel ${i + 1}`, html: d.html });
    } else if (d && d.locked) {
      skippedLocked++;
      continue;
    } else if (d && (d.status === 403 || d.status === 429 || d.blocked)) {
      stoppedReason = `Seite hat bei Kapitel ${i + 1}/${total} gestoppt (${d.status || "Schutz/Prüfung"}). ${chaptersOut.length} Kapitel übernommen.`;
      break;
    }
    if (i < total - 1) {
      const remainingWait = Math.max(100, delayMs - (Date.now() - reqStartedAt));
      await new Promise(r => setTimeout(r, remainingWait));
    }
  }

  if (skippedLocked > 0 && !stoppedReason) {
    stoppedReason = `(${skippedLocked} gesperrte/Paid-Kapitel sauber übersprungen)`;
  }
  if (!chaptersOut.length && !isIncremental) return null;
  return {
    url: plan.url,
    title: plan.title || tab.title || plan.url,
    author: author || plan.author || "",
    coverDataUrl,
    chapters: chaptersOut,
    incremental: isIncremental,
    totalRemoteChapters,
    newChaptersCount: chaptersOut.length,
    note: stoppedReason
  };
}

// ==================== PATH 1: SMART POPUP REQUEST ====================
chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (!msg) return false;

  if (msg.type === "GET_ACTIVE_STATE") {
    sendResponse({ ok: true, state: activeJobState });
    return false;
  }

  if (msg.type === "STOP_ACTIVE_JOB") {
    activeJobState.cancelled = true;
    activeJobState.message = "⏹ Stoppe Vorgang…";
    extLog("USER_CLICKED_STOP");
    sendResponse({ ok: true });
    return false;
  }

  if (msg.type === "SMART_SEND_TABS") {
    activeJobState = { running: true, cancelled: false, pct: 5, message: "Starte Analyse…" };
    extLog(`=== NEW RUN (v2.4.0) tabs=${(msg.tabs || []).length} ===`, true);
    sendResponse({ ok: true, started: true });

    (async () => {
      const notify = (type, extra = {}) => {
        try {
          chrome.runtime.sendMessage({ type, ...extra }).catch(() => {});
        } catch {}
      };
      const notifyProgress = async (pct, message, eta = "") => {
        activeJobState.pct = pct;
        activeJobState.message = message;
        activeJobState.eta = eta || "";
        notify("SCAN_PROGRESS", { pct, message, eta: activeJobState.eta });
      };

      try {
        const tabs = msg.tabs || [];
        const discover = !!msg.discoverRelated;
        const instant = !!msg.instantImport;
        const combine = !!msg.combineAsSingleBook;
        const initialCaptures = msg.initialCaptures || {};

        const nativeTabs = [];
        const browserFallbackTabs = [];
        for (const t of tabs) {
          let host = "";
          try { host = new URL(t.url).hostname.toLowerCase(); } catch {}
          if (NATIVE_INKVAULT_HOSTS.has(host)) nativeTabs.push(t);
          else browserFallbackTabs.push(t);
        }

        let payload = null;
        let mode = "native";
        let note = "";

        if (nativeTabs.length && !browserFallbackTabs.length) {
          let tabHtmlByUrl = {};
          let ao3DownloadsByUrl = {};
          for (const [u, cap] of Object.entries(initialCaptures)) {
            if (cap?.html) tabHtmlByUrl[u] = cap.html;
          }
          let cookiesByDomain = await collectCookiesForUrls(nativeTabs.map(t => t.url), nativeTabs);

          if (discover) {
            const xfSeeds = nativeTabs.filter(t => {
              try { return XENFORO_HOSTS.has(new URL(t.url).hostname.toLowerCase()); } catch { return false; }
            });
            if (xfSeeds.length) {
              const scanRes = await scanXenforoSequels(xfSeeds.map(t => t.url), initialCaptures, notifyProgress);
              Object.assign(tabHtmlByUrl, scanRes.tabHtmlByUrl || {});
              cookiesByDomain = { ...cookiesByDomain, ...(scanRes.cookiesByDomain || {}) };
            }
            // AO3 Series fetch directly in the user's browser session (avoids AO3 429 on Python requests!)
            const ao3Tabs = nativeTabs.filter(t => {
              try { return new URL(t.url).hostname.toLowerCase().includes("archiveofourown.org"); } catch { return false; }
            });
            for (const at of ao3Tabs) {
              const rawHtml = tabHtmlByUrl[at.url] || "";
              const sm = rawHtml.match(/href=["'](\/series\/\d+[^"']*)["']/i);
              if (sm && sm[1]) {
                const seriesUrl = `https://archiveofourown.org${sm[1]}`;
                if (!tabHtmlByUrl[seriesUrl]) {
                  try {
                    await notifyProgress(45, "🔎 Lade AO3-Serie über Browser-Session…");
                    const sRes = await fetchUrlViaServiceWorker(seriesUrl, { asBase64: false, maxRetries: 3, timeoutMs: 25000 });
                    if (sRes.ok && sRes.data) tabHtmlByUrl[seriesUrl] = sRes.data;
                  } catch {}
                }
              }
            }
          }

          // Preload official AO3 EPUB (or HTML fallback) directly via the MV3 Service Worker (CORS-free, real cookies!)
          const ao3NativeTabs = nativeTabs.filter(t => {
            try { return new URL(t.url).hostname.toLowerCase().includes("archiveofourown.org"); } catch { return false; }
          });
          if (ao3NativeTabs.length) {
            const ao3WorkQueue = [];
            const seenWorkIds = new Set();
            const addAo3Work = (workUrl, preHtml = "") => {
              const wm = String(workUrl || "").match(/\/works\/(\d+)/i);
              if (!wm) return;
              const wid = wm[1];
              if (seenWorkIds.has(wid)) return;
              seenWorkIds.add(wid);
              ao3WorkQueue.push({ workId: wid, url: `https://archiveofourown.org/works/${wid}`, preHtml });
            };
            for (const at of ao3NativeTabs) {
              const rawHtml = tabHtmlByUrl[at.url] || "";
              addAo3Work(at.url, rawHtml);
              if (discover) {
                const sm = rawHtml.match(/href=["'](\/series\/\d+[^"']*)["']/i);
                const seriesHtml = (sm && sm[1] && tabHtmlByUrl[`https://archiveofourown.org${sm[1]}`]) || (at.url.includes("/series/") ? rawHtml : "");
                if (seriesHtml) {
                  const reWorks = /href=["'](\/works\/\d+)["']/gi;
                  let m;
                  while ((m = reWorks.exec(seriesHtml)) !== null && ao3WorkQueue.length < 15) {
                    addAo3Work(`https://archiveofourown.org${m[1]}`, "");
                  }
                }
              }
            }
            for (let i = 0; i < ao3WorkQueue.length; i++) {
              if (activeJobState.cancelled) break;
              const item = ao3WorkQueue[i];
              const pct = Math.min(92, 50 + Math.round(((i + 1) / Math.max(1, ao3WorkQueue.length)) * 40));
              await notifyProgress(pct, `📖 Lade AO3-Werk ${i + 1}/${ao3WorkQueue.length} über Browser-Session…`);
              const dl = await fetchAo3DownloadViaServiceWorker(item.url, item.preHtml, () => !!activeJobState.cancelled);
              if (dl && dl.data) {
                ao3DownloadsByUrl[item.url] = dl;
              }
              if (i < ao3WorkQueue.length - 1 && !activeJobState.cancelled) {
                await new Promise(r => setTimeout(r, 1500));
              }
            }
          }

          payload = {
            urls: nativeTabs.map(t => t.url),
            cookiesByDomain,
            tabHtmlByUrl,
            ao3DownloadsByUrl,
            discoverRelated: discover,
            instantImport: instant,
            combineAsSingleBook: combine
          };
        } else {
          mode = "browser_fallback";
          const browserBooks = [];
          const notes = [];
          for (let idx = 0; idx < tabs.length; idx++) {
            const t = tabs[idx];
            await notifyProgress(8, `📖 Analysiere Tab ${idx + 1}/${tabs.length} im Browser…`);
            const book = await fetchBrowserBookFromTab(t, notifyProgress);
            if (book) {
              browserBooks.push(book);
              if (book.note) notes.push(book.note);
            }
          }

          if (!browserBooks.length) {
            notify("SMART_SEND_ERROR", { error: "Konnte auf diesem Tab keinen Story-Text finden. Bitte Kapitel oder Inhaltsverzeichnis öffnen." });
            return;
          }

          note = notes.join(" ");
          const cookiesByDomain = await collectCookiesForUrls(tabs.map(t => t.url), tabs);
          payload = {
            urls: browserBooks.map(b => b.url),
            browserBooks,
            cookiesByDomain,
            discoverRelated: false,
            instantImport: instant,
            combineAsSingleBook: combine
          };
        }

        if (activeJobState.cancelled) {
          activeJobState = { running: false, cancelled: false, pct: 0, message: "" };
          notify("SMART_SEND_ERROR", { error: "⏹ Vorgang abgebrochen." });
          return;
        }

        await notifyProgress(96, "Übertrage an InkVault…");
        let res;
        try {
          res = await fetch(`${READER_URL}/api/import/queue-from-extension`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
          });
        } catch {
          activeJobState = { running: false, cancelled: false, pct: 0, message: "" };
          notify("SMART_SEND_ERROR", { error: "InkVault läuft gerade nicht — bitte zuerst die InkVault-App starten!" });
          return;
        }
        const data = await res.json();
        activeJobState = { running: false, cancelled: false, pct: 0, message: "" };
        if (!res.ok || data.error) {
          notify("SMART_SEND_ERROR", { error: data.error || `InkVault-Fehler (${res.status})` });
          return;
        }

        const chCount = (payload.browserBooks || []).reduce((s, b) => s + (b.chapters?.length || 0), 0);
        notify("SMART_SEND_DONE", { mode, note, chCount, data });
      } catch (e) {
        activeJobState = { running: false, cancelled: false, pct: 0, message: "" };
        notify("SMART_SEND_ERROR", { error: String(e?.message || e) });
      }
    })();
    return false;
  }

  if (msg.type === "SCAN_XENFORO_POPUP") {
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
    return true;
  }

  return false;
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

  let bridgeCancelled = false;
  const checkCancelled = () => bridgeCancelled || !!activeJobState.cancelled;
  const cancelPoll = setInterval(async () => {
    try {
      const cr = await fetch(`${READER_URL}/api/ext/task/${encodeURIComponent(scanId)}`);
      if (!cr.ok) { bridgeCancelled = true; return; }
      const cd = await cr.json();
      if (cd && (cd.cancelled || cd.status === "cancelled")) bridgeCancelled = true;
    } catch {}
  }, 900);

  const postProgress = async (pct, message, status = "scanning") => {
    try {
      const pr = await fetch(`${READER_URL}/api/ext/task/${encodeURIComponent(scanId)}/progress`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status, progress: pct, message })
      });
      if (!pr.ok) { bridgeCancelled = true; return; }
      const pd = await pr.json().catch(() => null);
      if (pd && pd.cancelled) bridgeCancelled = true;
    } catch {}
  };

  try {
    const r = await fetch(`${READER_URL}/api/ext/task/${encodeURIComponent(scanId)}`);
    if (!r.ok) return;
    const task = await r.json();
    if (!task || task.cancelled || !Array.isArray(task.urls) || !task.urls.length) return;

    // Mode 0: Universal CORS-free Service-Worker fetch for ANY login-protected website (AO3, SB, SV, QQ, RR, etc.)
    if (task.action === "fetch_url" || task.action === "fetch_ao3") {
      const targetUrl = String(task.urls[0] || "");
      activeJobState = { running: true, cancelled: false, pct: 15, message: "Lade über eingeloggte Browser-Session…" };
      extLog(`=== ${task.action.toUpperCase()} (v2.4.0) url=${targetUrl} ===`, true);
      try {
        await postProgress(20, "🔐 Lade über Browser-Session (CORS-frei)…", "scanning");
        if (task.action === "fetch_ao3" || targetUrl.includes("archiveofourown.org/works/")) {
          const dl = await fetchAo3DownloadViaServiceWorker(targetUrl, "", checkCancelled);
          if (checkCancelled()) return;
          if (dl && dl.data) {
            await postProgress(95, `📦 Sende AO3-${dl.type.toUpperCase()} an InkVault…`, "scanning");
            await fetch(`${READER_URL}/api/ext/task/${encodeURIComponent(scanId)}/complete`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ ao3Download: dl })
            });
          } else {
            await fetch(`${READER_URL}/api/ext/task/${encodeURIComponent(scanId)}/complete`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ error: "AO3-Download über Browser-Session fehlgeschlagen (nicht eingeloggt oder AO3 überlastet)." })
            });
          }
        } else {
          const res = await fetchUrlViaServiceWorker(targetUrl, {
            asBase64: !!task.asBase64,
            maxRetries: 3,
            timeoutMs: 30000,
            isCancelled: checkCancelled
          });
          if (checkCancelled()) return;
          const cookiesByDomain = await collectCookiesForUrls([targetUrl]);
          await fetch(`${READER_URL}/api/ext/task/${encodeURIComponent(scanId)}/complete`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(
              res.ok
                ? { ok: true, status: res.status, finalUrl: res.finalUrl, data: res.data, cookiesByDomain }
                : { error: `HTTP ${res.status || res.error || "Fehler"}`, cookiesByDomain }
            )
          });
        }
      } catch (err) {
        if (!checkCancelled()) {
          await fetch(`${READER_URL}/api/ext/task/${encodeURIComponent(scanId)}/complete`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ error: String(err?.message || err) })
          }).catch(() => {});
        }
      } finally {
        activeJobState = { running: false, cancelled: false, pct: 0, message: "" };
      }
      return;
    }

    // Mode 1: Chapter-Update fallback (opens 1 temporary background tab, never touches saved/existing tabs!)
    if (task.action === "update_book") {
      let tempTab = null;
      activeJobState = { running: true, cancelled: false, pct: 8, message: "Prüfe Story auf neue Kapitel…" };
      extLog(`=== UPDATE_BOOK (v2.4.0) existing=${task.existingCount || 0} url=${task.urls[0]} ===`, true);
      try {
        await postProgress(8, "🌐 Öffne Story-Seite im Hintergrund-Tab (gespeicherte Tabs bleiben unberührt)…", "scanning");
        if (checkCancelled()) return;
        tempTab = await chrome.tabs.create({ url: task.urls[0], active: false });
        // Wait for page load + brief settle for AJAX chapter lists (e.g. Madara/BcatNovel)
        for (let w = 0; w < 48; w++) {
          if (checkCancelled()) return;
          await new Promise(res => setTimeout(res, 250));
          try {
            const tInfo = await chrome.tabs.get(tempTab.id);
            if (tInfo && tInfo.status === "complete") break;
          } catch { break; }
        }
        for (let s = 0; s < 9; s++) {
          if (checkCancelled()) return;
          await new Promise(res => setTimeout(res, 200));
        }
        if (checkCancelled()) return;
        const liveTab = await chrome.tabs.get(tempTab.id);
        await postProgress(12, "📖 Prüfe Kapitelverzeichnis & Cover über Browser-Extension…", "scanning");
        const book = await fetchBrowserBookFromTab(
          liveTab,
          async (pct, message) => {
            activeJobState.pct = pct;
            activeJobState.message = message;
            await postProgress(pct, message, "scanning");
          },
          {
            existingCount: Number(task.existingCount || 0),
            existingTitles: Array.isArray(task.existingTitles) ? task.existingTitles : [],
            isCancelled: checkCancelled
          }
        );
        if (checkCancelled()) return;
        if (!book || (!book.incremental && (!book.chapters || !book.chapters.length))) {
          await fetch(`${READER_URL}/api/ext/task/${encodeURIComponent(scanId)}/complete`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ error: "Konnte keine Kapitel auf der Seite finden." })
          });
        } else {
          const msgDone = book.incremental && (!book.chapters || !book.chapters.length)
            ? "📦 Keine neuen Kapitel — sende Cover-Check an InkVault…"
            : `📦 Sende ${book.chapters.length} ${book.incremental ? "neue " : ""}Kapitel an InkVault…`;
          await postProgress(96, msgDone, "scanning");
          await fetch(`${READER_URL}/api/ext/task/${encodeURIComponent(scanId)}/complete`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ browserBook: book })
          });
        }
      } catch (err) {
        if (!checkCancelled()) {
          await fetch(`${READER_URL}/api/ext/task/${encodeURIComponent(scanId)}/complete`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ error: String(err?.message || err) })
          }).catch(() => {});
        }
      } finally {
        activeJobState = { running: false, cancelled: false, pct: 0, message: "" };
        if (tempTab?.id) {
          try { await chrome.tabs.remove(tempTab.id).catch(() => {}); } catch {}
        }
      }
      return;
    }

    // Mode 2: XenForo Sequel Scan
    await postProgress(10, "🔗 Browser-Extension verbunden — starte Sequel-Scan…", "scanning");

    const { tabHtmlByUrl, cookiesByDomain } = await scanXenforoSequels(
      task.urls,
      {},
      async (pct, message) => {
        await postProgress(pct, message, "scanning");
      }
    );

    if (checkCancelled()) return;
    await postProgress(92, "🔎 Werte gefundene Sequels in InkVault aus…", "scanning");
    await fetch(`${READER_URL}/api/ext/task/${encodeURIComponent(scanId)}/complete`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tabHtmlByUrl, cookiesByDomain })
    });
  } catch (e) {
    if (!checkCancelled()) await postProgress(100, `Fehler: ${e?.message || e}`, "error");
  } finally {
    clearInterval(cancelPoll);
    activeBridgeScans.delete(scanId);
    const closeDelay = checkCancelled() ? 50 : 600;
    setTimeout(() => {
      try { chrome.tabs.remove(tabId).catch(() => {}); } catch {}
    }, closeDelay);
  }
}

chrome.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
  const u = changeInfo.url || tab?.url || "";
  if (u.startsWith(`${READER_URL}/ext-bridge`) && (changeInfo.status === "complete" || changeInfo.url)) {
    handleDesktopBridgeTab(tabId, u);
  }
});
