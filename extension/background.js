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
    const covEl = document.querySelector(".g_thumb img, img.book-cover, meta[property='og:image']");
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

  // 4. Universal fallback for any other website
  const title = (document.querySelector("h1")?.textContent || document.title || href).trim();
  const cands = Array.from(document.querySelectorAll("article, main, .chapter-content, .entry-content, .post-content, #chapter-content, .storytext"));
  const best = cands.length
    ? cands.reduce((a, b) => ((b.innerText || "").length > (a.innerText || "").length ? b : a))
    : document.body;
  return {
    site: "generic",
    url: href,
    title,
    author: host.replace(/^www\./, ""),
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

    const el = doc.querySelector("article, main, .chapter-content, .entry-content, .post-content") || doc.body;
    return { ok: !!el, html: el ? el.innerHTML : "" };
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

async function fetchBrowserBookFromTab(tab, onProgress = null) {
  const planRes = await chrome.scripting.executeScript({
    target: { tabId: tab.id },
    func: extractBrowserBookPlanInPage
  });
  const plan = planRes?.[0]?.result;
  if (!plan || !Array.isArray(plan.chapters) || !plan.chapters.length) {
    return null;
  }

  const coverDataUrl = plan.coverUrl ? await fetchCoverAsDataUrl(plan.coverUrl) : "";
  const chaptersOut = [];
  let author = plan.author || "";
  let realAuthorFound = false;
  const total = plan.chapters.length;
  const baseDelayMs = plan.site === "ffn" ? 1350 : (plan.site === "reddit" ? 650 : 800);
  let delayMs = baseDelayMs;
  let okStreak = 0;
  let stoppedReason = "";

  for (let i = 0; i < total; i++) {
    const ch = plan.chapters[i];
    const pct = Math.min(94, Math.max(8, Math.round(((i + 1) / total) * 92)));
    if (onProgress) {
      await onProgress(pct, `📖 Lade Kapitel ${i + 1}/${total}: ${(ch.title || "").slice(0, 34)}…`);
    }
    if (ch.html) {
      chaptersOut.push({ title: ch.title || `Kapitel ${i + 1}`, html: ch.html });
      continue;
    }

    let d = null;
    let attempts = 0;
    while (attempts < 5) {
      attempts++;
      const res = await chrome.scripting.executeScript({
        target: { tabId: tab.id },
        func: fetchSingleChapterInPage,
        args: [ch.url, plan.site]
      });
      d = res?.[0]?.result;
      if (d && d.status === 429 && attempts < 5) {
        okStreak = 0;
        const waitSec = attempts === 1 ? 8 : (attempts === 2 ? 15 : 25);
        delayMs = Math.min(3000, delayMs + 350);
        for (let s = waitSec; s > 0; s--) {
          if (onProgress) {
            await onProgress(pct, `⏳ Rate-Limit (429) bei Kap. ${i + 1}/${total} — weiter in ${s}s…`);
          }
          await new Promise(r => setTimeout(r, 1000));
        }
        continue;
      }
      break;
    }

    if (d && d.ok && d.html) {
      okStreak++;
      if (okStreak >= 3 && delayMs > baseDelayMs) {
        delayMs = Math.max(baseDelayMs, delayMs - 150);
      }
      if (d.author && (plan.site === "reddit" || !author || author === "Reddit")) {
        if (!realAuthorFound) {
          author = d.author;
          realAuthorFound = true;
        }
      }
      chaptersOut.push({ title: d.title || ch.title || `Kapitel ${i + 1}`, html: d.html });
    } else if (d && (d.status === 403 || d.status === 429 || d.blocked)) {
      stoppedReason = `Seite hat bei Kapitel ${i + 1}/${total} gestoppt (${d.status || "Schutz/Prüfung"}). ${chaptersOut.length} Kapitel übernommen.`;
      break;
    } else if (d && d.locked) {
      continue;
    }
    if (i < total - 1) {
      await new Promise(r => setTimeout(r, delayMs));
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

// ==================== PATH 1: SMART POPUP REQUEST ====================
chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (!msg) return false;

  if (msg.type === "SMART_SEND_TABS") {
    // Respond immediately so MV3 never times out during long multi-chapter browser fetches!
    sendResponse({ ok: true, started: true });

    (async () => {
      const notify = (type, extra = {}) => {
        try {
          chrome.runtime.sendMessage({ type, ...extra }).catch(() => {});
        } catch {}
      };
      const notifyProgress = async (pct, message) => {
        notify("SCAN_PROGRESS", { pct, message });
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
          for (const [u, cap] of Object.entries(initialCaptures)) {
            if (cap?.html) tabHtmlByUrl[u] = cap.html;
          }
          let cookiesByDomain = await collectCookiesForUrls(nativeTabs.map(t => t.url));

          if (discover) {
            const xfSeeds = nativeTabs.filter(t => {
              try { return XENFORO_HOSTS.has(new URL(t.url).hostname.toLowerCase()); } catch { return false; }
            });
            if (xfSeeds.length) {
              const scanRes = await scanXenforoSequels(xfSeeds.map(t => t.url), initialCaptures, notifyProgress);
              Object.assign(tabHtmlByUrl, scanRes.tabHtmlByUrl || {});
              cookiesByDomain = { ...cookiesByDomain, ...(scanRes.cookiesByDomain || {}) };
            }
          }

          payload = {
            urls: nativeTabs.map(t => t.url),
            cookiesByDomain,
            tabHtmlByUrl,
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
          const cookiesByDomain = await collectCookiesForUrls(tabs.map(t => t.url));
          payload = {
            urls: browserBooks.map(b => b.url),
            browserBooks,
            cookiesByDomain,
            discoverRelated: false,
            instantImport: instant,
            combineAsSingleBook: combine
          };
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
          notify("SMART_SEND_ERROR", { error: "InkVault läuft gerade nicht — bitte zuerst die InkVault-App starten!" });
          return;
        }
        const data = await res.json();
        if (!res.ok || data.error) {
          notify("SMART_SEND_ERROR", { error: data.error || `InkVault-Fehler (${res.status})` });
          return;
        }

        const chCount = (payload.browserBooks || []).reduce((s, b) => s + (b.chapters?.length || 0), 0);
        notify("SMART_SEND_DONE", { mode, note, chCount, data });
      } catch (e) {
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
