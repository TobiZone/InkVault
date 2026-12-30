import html
import json
import os
import posixpath
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import requests
from bs4 import BeautifulSoup
from ebooklib import epub

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

XENFORO_HOSTS = {
    "forums.spacebattles.com",
    "forums.sufficientvelocity.com",
    "forum.questionablequesting.com",
}

FFF_SUPPORTED_HOSTS = {
    "forums.spacebattles.com",
    "forums.sufficientvelocity.com",
    "forum.questionablequesting.com",
    "archiveofourown.org",
    "www.fanfiction.net",
    "fanfiction.net",
    "m.fanfiction.net",
    "www.royalroad.com",
    "royalroad.com",
    "www.scribblehub.com",
    "scribblehub.com",
    "www.fictionpress.com",
    "www.fimfiction.net",
    "www.alternatehistory.com",
}

JOBS_LOCK = threading.Lock()
JOBS: dict[str, dict[str, Any]] = {}
JOB_CANCEL_EVENTS: dict[str, threading.Event] = {}


class JobCancelledError(RuntimeError):
    pass


def cancel_job(job_id: str) -> bool:
    with JOBS_LOCK:
        ev = JOB_CANCEL_EVENTS.get(job_id)
        job = JOBS.get(job_id)
        if ev:
            ev.set()
        if job and job.get("status") == "running":
            job["cancelled"] = True
            job["logs"].append("⏹ Stopp angefordert — breche laufenden Vorgang ab…")
            return True
    return False


def _decode_data_url_bytes(data_url: str) -> bytes | None:
    if not data_url or not isinstance(data_url, str):
        return None
    try:
        import base64

        raw = data_url.strip()
        if "," in raw:
            raw = raw.split(",", 1)[1]
        data = base64.b64decode(raw)
        return data if len(data) >= 400 else None
    except Exception:
        return None


def _extract_epub_cover_bytes(epub_path: Path) -> bytes | None:
    import posixpath
    import xml.etree.ElementTree as ET
    import zipfile

    try:
        with zipfile.ZipFile(epub_path, "r") as zf:
            names = set(zf.namelist())
            opf_path = None
            if "META-INF/container.xml" in names:
                c_root = ET.fromstring(zf.read("META-INF/container.xml"))
                for el in c_root.iter():
                    if el.tag.endswith("rootfile") and el.attrib.get("full-path"):
                        opf_path = el.attrib["full-path"]
                        break
            if opf_path and opf_path in names:
                opf_dir = posixpath.dirname(opf_path)
                opf_root = ET.fromstring(zf.read(opf_path))
                cover_id = ""
                manifest_hrefs: dict[str, str] = {}
                for el in opf_root.iter():
                    tag = el.tag.split("}", 1)[-1]
                    if tag == "meta" and (el.attrib.get("name") or "").lower() == "cover":
                        cover_id = el.attrib.get("content") or ""
                    elif tag == "item":
                        iid = el.attrib.get("id") or ""
                        href = el.attrib.get("href") or ""
                        props = (el.attrib.get("properties") or "").split()
                        if iid and href:
                            full = posixpath.normpath(posixpath.join(opf_dir, urllib.parse.unquote(href))).lstrip("/")
                            manifest_hrefs[iid] = full
                            if "cover-image" in props and full in names:
                                data = zf.read(full)
                                if len(data) >= 400:
                                    return data
                if cover_id and cover_id in manifest_hrefs and manifest_hrefs[cover_id] in names:
                    data = zf.read(manifest_hrefs[cover_id])
                    if len(data) >= 400:
                        return data
            for n in zf.namelist():
                low = n.lower()
                if "cover" in low and low.endswith((".jpg", ".jpeg", ".png", ".webp")):
                    data = zf.read(n)
                    if len(data) >= 400:
                        return data
    except Exception:
        pass
    return None


def _extract_existing_epub_chapters(epub_path: Path) -> tuple[list[tuple[str, str]], bytes | None]:
    """Read existing chapters [(title, body_html), ...] and embedded cover from an EPUB for incremental updates."""
    import posixpath
    import xml.etree.ElementTree as ET
    import zipfile

    chapters: list[tuple[str, str]] = []
    cover_bytes = _extract_epub_cover_bytes(epub_path)
    try:
        with zipfile.ZipFile(epub_path, "r") as zf:
            names = set(zf.namelist())
            if "META-INF/container.xml" not in names:
                return [], cover_bytes
            c_root = ET.fromstring(zf.read("META-INF/container.xml"))
            opf_path = None
            for el in c_root.iter():
                if el.tag.endswith("rootfile") and el.attrib.get("full-path"):
                    opf_path = el.attrib["full-path"]
                    break
            if not opf_path or opf_path not in names:
                return [], cover_bytes
            opf_dir = posixpath.dirname(opf_path)
            opf_root = ET.fromstring(zf.read(opf_path))

            manifest: dict[str, tuple[str, str]] = {}
            spine_ids: list[str] = []
            for elem in opf_root:
                tag = elem.tag.split("}", 1)[-1]
                if tag == "manifest":
                    for it in elem:
                        if it.tag.split("}", 1)[-1] == "item":
                            iid = it.attrib.get("id", "")
                            href = it.attrib.get("href", "")
                            props = it.attrib.get("properties", "")
                            if iid and href:
                                full = posixpath.normpath(posixpath.join(opf_dir, urllib.parse.unquote(href))).lstrip("/")
                                manifest[iid] = (full, props)
                elif tag == "spine":
                    for ref in elem:
                        if ref.tag.split("}", 1)[-1] == "itemref":
                            idref = ref.attrib.get("idref", "")
                            if idref and idref in manifest:
                                spine_ids.append(idref)

            for iid in spine_ids:
                full_href, props = manifest[iid]
                if "nav" in props.split():
                    continue
                base_low = posixpath.basename(full_href).lower()
                if base_low in ("nav.xhtml", "toc.xhtml", "cover.xhtml", "titlepage.xhtml"):
                    continue
                if full_href not in names:
                    continue
                raw_html = zf.read(full_href).decode("utf-8", errors="replace")
                soup = BeautifulSoup(raw_html, "lxml")
                body = soup.body or soup
                ch_title = ""
                h1 = body.find("h1")
                if h1:
                    ch_title = h1.get_text(" ", strip=True)
                    h1.decompose()
                elif soup.title and soup.title.string:
                    ch_title = soup.title.string.strip()
                body_inner = body.decode_contents() if hasattr(body, "decode_contents") else str(body)
                if not ch_title and len(re.sub(r"<[^>]+>", "", body_inner).strip()) < 20:
                    continue
                chapters.append((ch_title or f"Kapitel {len(chapters) + 1}", body_inner))
    except Exception:
        return [], cover_bytes
    return chapters, cover_bytes


def _normalize_cover_to_jpeg(raw_bytes: bytes) -> bytes:
    """Convert any image format (WebP, PNG, GIF, RGBA, etc.) into clean RGB JPEG bytes."""
    if not raw_bytes:
        return raw_bytes
    try:
        import io
        from PIL import Image

        with Image.open(io.BytesIO(raw_bytes)) as img:
            if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
                bg = Image.new("RGB", img.size, (255, 255, 255))
                rgba = img.convert("RGBA")
                bg.paste(rgba, mask=rgba.split()[3])
                rgb = bg
            elif img.mode != "RGB":
                rgb = img.convert("RGB")
            else:
                rgb = img
            out = io.BytesIO()
            rgb.save(out, format="JPEG", quality=92, optimize=True)
            return out.getvalue()
    except Exception:
        return raw_bytes


def _update_book_cover_in_library(
    book_id: int,
    epub_path: Path,
    lib_path: Path,
    library_mode: str,
    cover_bytes: bytes | None,
) -> bool:
    """Write updated cover to Calibre or Standalone library. Returns True if cover was newly written/changed."""
    if not cover_bytes or len(cover_bytes) < 400:
        return False
    cover_bytes = _normalize_cover_to_jpeg(cover_bytes)
    try:
        if library_mode == "standalone":
            covers_dir = lib_path / "covers"
            covers_dir.mkdir(parents=True, exist_ok=True)
            cover_name = f"{book_id}_cover.jpg"
            cover_dest = covers_dir / cover_name
            if cover_dest.exists():
                try:
                    if cover_dest.read_bytes() == cover_bytes:
                        return False
                except Exception:
                    pass
            cover_dest.write_bytes(cover_bytes)
            db_file = lib_path / "inkvault_library.json"
            if db_file.exists():
                db = json.loads(db_file.read_text(encoding="utf-8"))
                for b in db.get("books", []):
                    if int(b.get("id", -1)) == int(book_id):
                        b["cover"] = cover_name
                        break
                db_file.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")
            return True

        cover_dest = epub_path.parent / "cover.jpg"
        if cover_dest.exists():
            try:
                if cover_dest.read_bytes() == cover_bytes:
                    return False
            except Exception:
                pass
        cover_dest.write_bytes(cover_bytes)
        try:
            calibredb = find_calibredb()
            subprocess.run(
                [calibredb, "set_metadata", "--with-library", str(lib_path), str(book_id), "--cover", str(cover_dest)],
                capture_output=True,
                text=True,
                timeout=30,
                creationflags=NO_WINDOW,
            )
        except Exception:
            pass
        return True
    except Exception:
        return False


def find_calibredb() -> str:
    found = shutil.which("calibredb")
    if found:
        return found
    candidates = [
        r"C:\Program Files\Calibre2\calibredb.exe",
        r"C:\Program Files (x86)\Calibre2\calibredb.exe",
        "/Applications/calibre.app/Contents/MacOS/calibredb",
        "/usr/bin/calibredb",
        "/usr/local/bin/calibredb",
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    raise FileNotFoundError(
        "calibredb nicht gefunden. Bitte sicherstellen, dass Calibre installiert ist."
    )


def find_ebook_convert() -> str:
    found = shutil.which("ebook-convert")
    if found:
        return found
    candidates = [
        r"C:\Program Files\Calibre2\ebook-convert.exe",
        r"C:\Program Files (x86)\Calibre2\ebook-convert.exe",
        "/Applications/calibre.app/Contents/MacOS/ebook-convert",
        "/usr/bin/ebook-convert",
        "/usr/local/bin/ebook-convert",
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    raise FileNotFoundError(
        "ebook-convert (Calibre) nicht gefunden. Für MOBI/AZW3-Import wird Calibre benötigt."
    )


def make_session(cookies_by_domain: dict[str, str] | None = None, url: str = "") -> requests.Session:
    sess = requests.Session()
    sess.headers.update(
        {
            "User-Agent": USER_AGENT,
            "Accept-Language": "en-US,en;q=0.9,de;q=0.8",
        }
    )
    if cookies_by_domain and url:
        host = urllib.parse.urlparse(url).hostname or ""
        for domain_key, cookie_header in cookies_by_domain.items():
            dk = domain_key.lstrip(".").lower()
            if host.lower() == dk or host.lower().endswith("." + dk):
                if cookie_header:
                    sess.headers["Cookie"] = cookie_header
                    break
    return sess


def normalize_url(url: str) -> str:
    if not url:
        return ""
    u = url.strip().split("#", 1)[0]
    xf = normalize_xenforo_thread_url(u)
    return (xf or u).rstrip("/").lower()


def normalize_xenforo_thread_url(url: str) -> str | None:
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    if host not in XENFORO_HOSTS:
        return None
    m = re.search(r"/threads/([^/]+\.\d+)", parsed.path)
    if not m:
        m2 = re.search(r"/threads/(\d+)", parsed.path)
        if not m2:
            return None
        return f"https://{host}/threads/{m2.group(1)}/"
    return f"https://{host}/threads/{m.group(1)}/"


def extract_xenforo_thread_id(url: str) -> str | None:
    m = re.search(r"/threads/(?:[^/]+\.)?(\d+)", url)
    return m.group(1) if m else None


def parse_iso_date(raw: str) -> str:
    if not raw:
        return ""
    raw = raw.strip()
    m = re.search(r"(\d{4}-\d{2}-\d{2})", raw)
    if m:
        return m.group(1)
    for fmt in ("%b %d, %Y", "%B %d, %Y", "%d %b %Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(raw, fmt).strftime("%Y-%m-%d")
        except Exception:
            pass
    return ""


def clean_xenforo_title(title: str) -> str:
    title = re.sub(r"\s*\|\s*(SpaceBattles|Sufficient Velocity|Questionable Questing).*$", "", title, flags=re.I)
    title = re.sub(r"^\s*\[[^\]]+\]\s*", "", title).strip()
    return title.strip()


def parse_xenforo_thread_html(final_canon: str, html_text: str) -> dict[str, Any]:
    soup = BeautifulSoup(html_text, "lxml")

    h1 = soup.select_one("h1.p-title-value")
    if h1:
        for sp in h1.select(".label, .label-append"):
            sp.decompose()
        title = h1.get_text(" ", strip=True)
    else:
        title = clean_xenforo_title(soup.title.get_text(" ", strip=True) if soup.title else final_canon)

    author = ""
    author_el = soup.select_one(".p-description .username, article.message .message-name .username, article.message[data-author]")
    if author_el:
        author = author_el.get("data-author") or author_el.get_text(strip=True)

    date_str = ""
    time_el = soup.select_one(".p-description time[datetime], article.message time[datetime]")
    if time_el:
        date_str = parse_iso_date(time_el.get("datetime") or time_el.get_text(strip=True))

    first_body = soup.select_one("article.message .message-body .bbWrapper")
    first_sig = soup.select_one("article.message .message-signature")
    linked_threads: list[str] = []
    linked_titles: dict[str, str] = {}
    host = (urllib.parse.urlparse(final_canon).hostname or "").lower()
    seen_ids = {extract_xenforo_thread_id(final_canon)}
    for container in (first_body, first_sig):
        if not container:
            continue
        for a in container.find_all("a", href=True):
            href = urllib.parse.urljoin(final_canon, a["href"])
            norm = normalize_xenforo_thread_url(href)
            if not norm:
                continue
            if (urllib.parse.urlparse(norm).hostname or "").lower() != host:
                continue
            tid = extract_xenforo_thread_id(norm)
            if tid and tid not in seen_ids:
                seen_ids.add(tid)
                linked_threads.append(norm)
                ltxt = a.get_text(" ", strip=True)
                if ltxt and len(ltxt) > 1:
                    linked_titles[norm] = ltxt

    # Also check threadmark index / last threadmark link if present on the page
    last_tm_url = ""
    tm_links = soup.select(".threadmarkListingHeader-extraInfo a[href*='post-'], a.threadmark-latest[href], .threadmarks-nav a[href*='threadmarks']")
    if tm_links:
        last_tm_url = urllib.parse.urljoin(final_canon, tm_links[-1]["href"])

    return {
        "url": final_canon,
        "title": title or final_canon,
        "author": author,
        "date": date_str,
        "platform": urllib.parse.urlparse(final_canon).hostname or "forum",
        "linked_threads": linked_threads,
        "linked_titles": linked_titles,
        "last_tm_url": last_tm_url,
    }


def fetch_xenforo_thread_meta(
    url: str,
    sess: requests.Session,
    tab_html_by_tid: dict[str, str] | None = None,
) -> dict[str, Any]:
    canon_url = normalize_xenforo_thread_url(url) or url
    tid = extract_xenforo_thread_id(canon_url)
    if tab_html_by_tid and tid and tid in tab_html_by_tid:
        return parse_xenforo_thread_html(canon_url, tab_html_by_tid[tid])
    resp = sess.get(canon_url, timeout=20, allow_redirects=True)
    resp.raise_for_status()
    final_canon = normalize_xenforo_thread_url(resp.url) or canon_url
    return parse_xenforo_thread_html(final_canon, resp.text)


def infer_series_name(titles: list[str]) -> str:
    if not titles:
        return ""
    if len(titles) == 1:
        return titles[0]
    cleaned = [re.split(r"\s*[:\-\(\[]\s*", t)[0].strip() for t in titles if t.strip()]
    if cleaned:
        counts: dict[str, int] = {}
        for c in cleaned:
            counts[c] = counts.get(c, 0) + 1
        best, best_cnt = max(counts.items(), key=lambda kv: (kv[1], len(kv[0])))
        if best_cnt >= 2 and len(best) >= 3:
            return best
    word_lists = [t.split() for t in titles if t.strip()]
    common: list[str] = []
    for words in zip(*word_lists):
        if len(set(w.lower() for w in words)) == 1:
            common.append(words[0])
        else:
            break
    if len(common) >= 2:
        return " ".join(common).rstrip(":-–— ")
    return cleaned[0] if cleaned else titles[0]


def scan_ao3(
    url: str,
    sess: requests.Session,
    tab_html_by_url: dict[str, str] | None = None,
    discover_related: bool = True,
) -> dict[str, Any]:
    html_text = ""
    final_url = url
    if tab_html_by_url:
        norm_target = normalize_url(url)
        for raw_u, raw_h in tab_html_by_url.items():
            if raw_h and (raw_u == url or normalize_url(raw_u) == norm_target):
                html_text = raw_h
                break

    if not html_text:
        last_err: Exception | None = None
        for attempt in range(2):
            try:
                resp = sess.get(url, timeout=25, allow_redirects=True)
                if resp.status_code == 429 and attempt == 0:
                    retry_after = min(8, max(2, int(resp.headers.get("Retry-After") or 4)))
                    time.sleep(retry_after)
                    continue
                resp.raise_for_status()
                html_text = resp.text
                final_url = resp.url
                break
            except Exception as e:
                last_err = e
                break
        if not html_text:
            return {
                "seriesName": "",
                "items": [
                    {
                        "url": url,
                        "title": url,
                        "author": "",
                        "date": "",
                        "seriesIndex": 1,
                        "platform": "AO3",
                        "selected": True,
                        "error": str(last_err or "AO3 nicht erreichbar"),
                    }
                ],
                "note": "AO3 hat beim Scan Rate-Limit gemeldet (429) – du kannst den Link trotzdem direkt importieren oder über die Browser-Extension senden.",
            }

    soup = BeautifulSoup(html_text, "lxml")

    dl_link = soup.select_one("li.download a[href$='.epub'], a[href*='/downloads/'][href*='.epub']")
    direct_epub_url = urllib.parse.urljoin("https://archiveofourown.org", dl_link["href"]) if (dl_link and dl_link.get("href")) else ""

    series_url = None
    series_name = ""
    if discover_related:
        if "/series/" in final_url:
            series_url = final_url
        else:
            series_link = soup.select_one("dd.series a[href*='/series/'], span.series a[href*='/series/']")
            if series_link:
                series_url = urllib.parse.urljoin("https://archiveofourown.org", series_link["href"])
                series_name = series_link.get_text(strip=True)

    items: list[dict[str, Any]] = []
    if series_url:
        try:
            if series_url == final_url:
                s_html = html_text
            else:
                s_html = ""
                if tab_html_by_url:
                    norm_s = normalize_url(series_url)
                    for raw_u, raw_h in tab_html_by_url.items():
                        if raw_h and (raw_u == series_url or normalize_url(raw_u) == norm_s):
                            s_html = raw_h
                            break
                if not s_html:
                    s_resp = sess.get(series_url, timeout=6)
                    s_resp.raise_for_status()
                    s_html = s_resp.text
            s_soup = BeautifulSoup(s_html, "lxml")
            h2 = s_soup.select_one("h2.heading")
            if h2:
                series_name = h2.get_text(" ", strip=True)
            for idx, li in enumerate(s_soup.select("ul.series.work.index li.work"), start=1):
                a = li.select_one("h4.heading a[href*='/works/']")
                if not a:
                    continue
                w_url = urllib.parse.urljoin("https://archiveofourown.org", a["href"])
                w_title = a.get_text(strip=True)
                auth_el = li.select_one("a[rel='author']")
                w_author = auth_el.get_text(strip=True) if auth_el else ""
                date_el = li.select_one("p.datetime")
                w_date = parse_iso_date(date_el.get_text(strip=True)) if date_el else ""
                items.append(
                    {
                        "url": w_url,
                        "title": w_title,
                        "author": w_author,
                        "date": w_date,
                        "seriesIndex": idx,
                        "platform": "AO3",
                        "selected": True,
                    }
                )
        except Exception:
            pass

    if not items:
        h2 = soup.select_one("h2.title")
        title = h2.get_text(strip=True) if h2 else (soup.title.get_text(strip=True) if soup.title else url)
        auth_el = soup.select_one("a[rel='author']")
        author = auth_el.get_text(strip=True) if auth_el else ""
        date_el = soup.select_one("dd.published")
        w_date = parse_iso_date(date_el.get_text(strip=True)) if date_el else ""
        items.append(
            {
                "url": final_url,
                "title": title,
                "author": author,
                "date": w_date,
                "seriesIndex": 1,
                "platform": "AO3",
                "selected": True,
                "ao3EpubUrl": direct_epub_url,
            }
        )

    return {
        "seriesName": series_name,
        "items": items,
        "note": f"AO3-Reihe erkannt ({len(items)} Teile)." if len(items) > 1 else "Einzelnes AO3-Werk erkannt.",
    }


def scan_xenforo(
    urls: list[str],
    sess: requests.Session,
    discover_related: bool = True,
    tab_html_by_url: dict[str, str] | None = None,
) -> dict[str, Any]:
    tab_html_by_tid: dict[str, str] = {}
    extra_tab_urls: list[str] = []
    for raw_u, raw_h in (tab_html_by_url or {}).items():
        t_id = extract_xenforo_thread_id(raw_u)
        if t_id and raw_h:
            tab_html_by_tid[t_id] = raw_h
            norm_extra = normalize_xenforo_thread_url(raw_u)
            if norm_extra:
                extra_tab_urls.append(norm_extra)

    visited: dict[str, dict[str, Any]] = {}
    hint_titles: dict[str, str] = {}
    queue: list[tuple[str, int]] = []
    for u in urls:
        norm = normalize_xenforo_thread_url(u)
        if norm:
            queue.append((norm, 0))
    if discover_related:
        for eu in extra_tab_urls:
            queue.append((eu, 1))

    primary_author = ""
    max_threads = 12

    while queue and len(visited) < max_threads:
        curr_url, depth = queue.pop(0)
        tid = extract_xenforo_thread_id(curr_url)
        if not tid or tid in visited:
            continue
        try:
            meta = fetch_xenforo_thread_meta(curr_url, sess, tab_html_by_tid=tab_html_by_tid)
        except Exception as e:
            visited[tid] = {
                "url": curr_url,
                "title": hint_titles.get(curr_url) or curr_url,
                "author": primary_author if depth > 0 else "",
                "date": "",
                "platform": urllib.parse.urlparse(curr_url).hostname or "forum",
                "error": str(e),
            }
            continue

        if depth == 0 and not primary_author and meta.get("author"):
            primary_author = meta["author"].strip().lower()

        if depth > 0 and primary_author:
            if (meta.get("author") or "").strip().lower() != primary_author:
                continue

        visited[tid] = meta

        if discover_related and depth < 3:
            l_titles = meta.get("linked_titles") or {}
            for link in meta.get("linked_threads", []):
                ltid = extract_xenforo_thread_id(link)
                if ltid and ltid not in visited:
                    if link in l_titles:
                        hint_titles[link] = l_titles[link]
                    queue.append((link, depth + 1))
            if tid not in tab_html_by_tid:
                time.sleep(0.25)

    def sort_key(item: dict[str, Any]):
        d = item.get("date") or "9999-99-99"
        tid_num = int(extract_xenforo_thread_id(item["url"]) or 0)
        return (d, tid_num)

    ordered = sorted(visited.values(), key=sort_key)
    items = []
    for idx, it in enumerate(ordered, start=1):
        items.append(
            {
                "url": it["url"],
                "title": it["title"],
                "author": it.get("author", ""),
                "date": it.get("date", ""),
                "seriesIndex": idx,
                "platform": it.get("platform", "forum"),
                "selected": True,
                "error": it.get("error", ""),
            }
        )

    series_name = infer_series_name([i["title"] for i in items]) if len(items) > 1 else ""
    note = (
        f"{len(items)} zusammenhängende Threads vom selben Autor chronologisch sortiert."
        if len(items) > 1
        else "1 Thread erkannt."
    )
    return {"seriesName": series_name, "items": items, "note": note}


def scan_generic(urls: list[str], cookies_by_domain: dict[str, str] | None = None) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    for idx, u in enumerate(urls, start=1):
        sess = make_session(cookies_by_domain, u)
        title = u
        date_str = ""
        author = ""
        host = (urllib.parse.urlparse(u).hostname or "web").replace("www.", "")
        try:
            resp = sess.get(u, timeout=15, allow_redirects=True)
            if resp.ok:
                soup = BeautifulSoup(resp.text, "lxml")
                if soup.title and soup.title.string:
                    title = soup.title.string.strip()
                og_t = soup.select_one("meta[property='og:title']")
                if og_t and og_t.get("content"):
                    title = og_t["content"].strip()
                auth_m = soup.select_one("meta[name='author']")
                if auth_m and auth_m.get("content"):
                    author = auth_m["content"].strip()
                t_el = soup.select_one("time[datetime], meta[property='article:published_time']")
                if t_el:
                    date_str = parse_iso_date(t_el.get("datetime") or t_el.get("content") or "")
        except Exception:
            pass
        items.append(
            {
                "url": u,
                "title": title,
                "author": author,
                "date": date_str,
                "seriesIndex": idx,
                "platform": host,
                "selected": True,
            }
        )

    series_name = infer_series_name([i["title"] for i in items]) if len(items) > 1 else ""
    return {
        "seriesName": series_name,
        "items": items,
        "note": f"{len(items)} Link(s) bereit zum Import.",
    }


def scan_urls(
    raw_urls: list[str],
    discover_related: bool = True,
    cookies_by_domain: dict[str, str] | None = None,
    tab_html_by_url: dict[str, str] | None = None,
) -> dict[str, Any]:
    urls = [u.strip() for u in raw_urls if isinstance(u, str) and u.strip().startswith(("http://", "https://"))]
    if not urls:
        raise ValueError("Bitte mindestens eine gültige URL (http:// oder https://) angeben.")

    first_host = (urllib.parse.urlparse(urls[0]).hostname or "").lower()

    if len(urls) == 1 and "archiveofourown.org" in first_host:
        sess = make_session(cookies_by_domain, urls[0])
        return scan_ao3(urls[0], sess, tab_html_by_url=tab_html_by_url, discover_related=discover_related)

    if all((urllib.parse.urlparse(u).hostname or "").lower() in XENFORO_HOSTS for u in urls):
        sess = make_session(cookies_by_domain, urls[0])
        return scan_xenforo(urls, sess, discover_related=discover_related, tab_html_by_url=tab_html_by_url)

    return scan_generic(urls, cookies_by_domain=cookies_by_domain)


def extract_chapters_from_html(raw_html: str, base_url: str) -> tuple[str, list[tuple[str, str]]]:
    """Extract (book_title, [(chapter_title, chapter_html), ...]) from captured HTML.
    Splits XenForo (SpaceBattles / SV / QQ) threadmarked posts into separate chapters automatically."""
    soup = BeautifulSoup(raw_html, "lxml")
    title = ""
    h1 = soup.find("h1")
    if h1 and h1.get_text(strip=True):
        for sp in h1.select(".label, .label-append"):
            sp.decompose()
        title = h1.get_text(" ", strip=True)
    elif soup.title and soup.title.string:
        title = soup.title.string.strip()

    for tag in soup.select("script, style, nav, header, footer, aside, form, iframe, noscript, .comments, #comments, .message-signature, .reactionsBar, .message-footer"):
        tag.decompose()

    xf_posts = soup.select("article.message")
    if xf_posts:
        op_author = (xf_posts[0].get("data-author") or "").strip().lower()
        story_posts = [p for p in xf_posts if p.select_one(".threadmarkLabel, .message-cell--threadmark-header")]
        if not story_posts and op_author:
            story_posts = [p for p in xf_posts if (p.get("data-author") or "").strip().lower() == op_author]
        if not story_posts:
            story_posts = [xf_posts[0]]
        chapters: list[tuple[str, str]] = []
        for idx, p in enumerate(story_posts, start=1):
            tm_lbl = p.select_one(".threadmarkLabel")
            body = p.select_one(".message-body .bbWrapper")
            if body:
                for el in body.find_all(True):
                    if "style" in el.attrs:
                        del el.attrs["style"]
                ch_t = (tm_lbl.get_text(" ", strip=True) if tm_lbl else "") or f"Kapitel {idx}"
                chapters.append((ch_t, str(body)))
        if chapters:
            return clean_xenforo_title(title) or base_url, chapters

    t, body = extract_clean_article_html(raw_html, base_url)
    return t, [(t, body)]


def extract_clean_article_html(raw_html: str, base_url: str) -> tuple[str, str]:
    soup = BeautifulSoup(raw_html, "lxml")
    title = ""
    h1 = soup.find("h1")
    if h1 and h1.get_text(strip=True):
        for sp in h1.select(".label, .label-append"):
            sp.decompose()
        title = h1.get_text(" ", strip=True)
    elif soup.title and soup.title.string:
        title = soup.title.string.strip()

    for tag in soup.select("script, style, nav, header, footer, aside, form, iframe, noscript, .comments, #comments, .message-signature, .reactionsBar, .message-footer"):
        tag.decompose()

    # XenForo (SpaceBattles / SV / QQ): keep only story posts (threadmarked or OP), strip reader comments & forum chrome
    xf_posts = soup.select("article.message")
    if xf_posts:
        op_author = (xf_posts[0].get("data-author") or "").strip().lower()
        story_posts = [p for p in xf_posts if p.select_one(".threadmarkLabel, .message-cell--threadmark-header")]
        if not story_posts and op_author:
            story_posts = [p for p in xf_posts if (p.get("data-author") or "").strip().lower() == op_author]
        if not story_posts:
            story_posts = [xf_posts[0]]
        parts = []
        for p in story_posts:
            tm_lbl = p.select_one(".threadmarkLabel")
            body = p.select_one(".message-body .bbWrapper")
            if body:
                for el in body.find_all(True):
                    if "style" in el.attrs:
                        del el.attrs["style"]
                if tm_lbl and tm_lbl.get_text(strip=True):
                    parts.append(f"<h2>{html.escape(tm_lbl.get_text(' ', strip=True))}</h2>")
                parts.append(str(body))
        if parts:
            return clean_xenforo_title(title) or base_url, "\n<hr/>\n".join(parts)

    # Dedicated clean extractors for Reddit, FanFiction.net, Webnovel
    host = (urllib.parse.urlparse(base_url or "").hostname or "").lower()
    if "reddit.com" in host:
        rb = soup.select_one("shreddit-post [slot='text-body'], [data-click-id='text'], .usertext-body .md, .expando .md")
        if rb:
            for el in rb.find_all(True):
                if "style" in el.attrs:
                    del el.attrs["style"]
            rt = soup.select_one("h1[slot='title'], h1, a.title")
            clean_t = rt.get_text(" ", strip=True) if rt else title
            return clean_t or base_url, str(rb)

    if "fanfiction.net" in host:
        fb = soup.select_one("#storytext, .storytext")
        if fb:
            for el in fb.find_all(True):
                if "style" in el.attrs:
                    del el.attrs["style"]
            ft = soup.select_one("#profile_top b.xcontrast_txt")
            clean_t = ft.get_text(" ", strip=True) if ft else title
            return clean_t or base_url, str(fb)

    if "webnovel.com" in host:
        wb = soup.select_one(".cha-words, .chapter_content, .cha-content")
        if wb:
            for el in wb.find_all(True):
                if "style" in el.attrs:
                    del el.attrs["style"]
            return title or base_url, str(wb)

    candidates = soup.select("article, main, .chapter-content, .entry-content, .post-content, .storytext, #chapter-content")
    if candidates:
        best = max(candidates, key=lambda el: len(el.get_text(" ", strip=True)))
    else:
        best = soup.body or soup

    for el in best.find_all(True):
        if "style" in el.attrs:
            del el.attrs["style"]

    return title or base_url, str(best)


def _download_image_bytes(
    url: str,
    cookies_by_domain: dict[str, str] | None = None,
) -> tuple[bytes, str, str] | None:
    """Safely download an external image URL. Returns (bytes, ext, mime) or None."""
    if not url or not url.startswith(("http://", "https://")):
        return None
    try:
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
        }
        host = (urllib.parse.urlparse(url).hostname or "").lower()
        if cookies_by_domain:
            for dom, ck in cookies_by_domain.items():
                if dom and (host == dom or host.endswith("." + dom)):
                    headers["Cookie"] = ck
                    break
        resp = requests.get(url, headers=headers, timeout=10, stream=True)
        if not resp.ok:
            return None
        chunks = []
        total = 0
        for chunk in resp.iter_content(chunk_size=32768):
            if not chunk:
                continue
            total += len(chunk)
            if total > 8 * 1024 * 1024:
                return None
            chunks.append(chunk)
        raw = b"".join(chunks)
        if len(raw) < 120:
            return None
        ct = (resp.headers.get("Content-Type") or "").lower().split(";")[0].strip()
        if raw[:8] == b"\x89PNG\r\n\x1a\n":
            return raw, "png", "image/png"
        if raw[:3] == b"\xff\xd8\xff":
            return raw, "jpg", "image/jpeg"
        if raw[:6] in (b"GIF87a", b"GIF89a"):
            return raw, "gif", "image/gif"
        if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
            jpg = _normalize_cover_to_jpeg(raw)
            return jpg, "jpg", "image/jpeg"
        if ct.startswith("image/"):
            jpg = _normalize_cover_to_jpeg(raw)
            return jpg, "jpg", "image/jpeg"
        return None
    except Exception:
        return None


def _embed_external_images_in_epub(
    epub_path: Path,
    cookies_by_domain: dict[str, str] | None = None,
    on_log: Callable[[str], None] | None = None,
) -> Path:
    """Download external http(s) <img src> images inside an EPUB (e.g. AO3) and embed them offline."""
    import zipfile as _zf
    try:
        with _zf.ZipFile(epub_path, "r") as zin:
            names = zin.namelist()
            opf_name = next((n for n in names if n.lower().endswith(".opf")), None)
            if not opf_name:
                return epub_path
            xhtml_names = [n for n in names if n.lower().endswith((".xhtml", ".html", ".htm"))]
            url_map: dict[str, tuple[str, bytes, str]] = {}
            img_pattern = re.compile(r'(<img\b[^>]*?\bsrc\s*=\s*)(["\'])(https?://[^"\']+)\2', re.IGNORECASE)
            found_urls: list[str] = []
            seen_u: set[str] = set()
            for xn in xhtml_names:
                txt = zin.read(xn).decode("utf-8", errors="replace")
                for m in img_pattern.finditer(txt):
                    u = html.unescape(m.group(3)).strip()
                    if u and u not in seen_u and len(found_urls) < 60:
                        seen_u.add(u)
                        found_urls.append(u)
            if not found_urls:
                return epub_path
            if on_log:
                on_log(f"  ↳ Bette {len(found_urls)} Kapitel-Bild(er) offline in EPUB ein…")
            opf_dir = posixpath.dirname(opf_name)
            for idx, u in enumerate(found_urls, start=1):
                res = _download_image_bytes(u, cookies_by_domain=cookies_by_domain)
                if not res:
                    continue
                data, ext, mime = res
                rel_from_opf = f"images/inkvault_ext_{idx:03d}.{ext}"
                zip_target = posixpath.join(opf_dir, rel_from_opf) if opf_dir else rel_from_opf
                url_map[u] = (zip_target, data, mime)
            if not url_map:
                return epub_path

            tmp_out = epub_path.with_suffix(".imgtmp.epub")
            with _zf.ZipFile(tmp_out, "w", compression=_zf.ZIP_DEFLATED) as zout:
                for info in zin.infolist():
                    raw = zin.read(info.filename)
                    if info.filename in xhtml_names:
                        txt = raw.decode("utf-8", errors="replace")
                        ch_dir = posixpath.dirname(info.filename)
                        def _repl(m):
                            u = html.unescape(m.group(3)).strip()
                            if u not in url_map:
                                return m.group(0)
                            target_zip = url_map[u][0]
                            rel = posixpath.relpath(target_zip, ch_dir) if ch_dir else target_zip
                            return f"{m.group(1)}{m.group(2)}{rel}{m.group(2)}"
                        raw = img_pattern.sub(_repl, txt).encode("utf-8")
                    elif info.filename == opf_name:
                        txt = raw.decode("utf-8", errors="replace")
                        add_items = []
                        for i_idx, (_, (zpath, _, mime)) in enumerate(url_map.items(), start=1):
                            rel_href = posixpath.relpath(zpath, opf_dir) if opf_dir else zpath
                            add_items.append(f'    <item id="iv_ext_img_{i_idx}" href="{rel_href}" media-type="{mime}"/>')
                        if "</manifest>" in txt:
                            txt = txt.replace("</manifest>", "\n" + "\n".join(add_items) + "\n  </manifest>", 1)
                        raw = txt.encode("utf-8")
                    if info.filename == "mimetype":
                        zout.writestr(info, raw, compress_type=_zf.ZIP_STORED)
                    else:
                        zout.writestr(info.filename, raw)
                for zpath, data, _ in url_map.values():
                    zout.writestr(zpath, data)
        tmp_out.replace(epub_path)
    except Exception:
        pass
    return epub_path


def build_epub_from_chapters(
    out_path: Path,
    title: str,
    author: str,
    chapters: list[tuple[str, str]],
    cover_bytes: bytes | None = None,
) -> Path:
    book = epub.EpubBook()
    book.set_identifier(str(uuid.uuid4()))
    book.set_title(title or "Unbenanntes Buch")
    book.set_language("en")
    book.add_author(author or "Unbekannt")

    if cover_bytes and len(cover_bytes) >= 400:
        try:
            ext = "png" if cover_bytes[:8] == b"\x89PNG\r\n\x1a\n" else "jpg"
            book.set_cover(f"cover.{ext}", cover_bytes)
        except Exception:
            pass

    img_url_to_href: dict[str, str] = {}
    img_counter = 0
    img_pattern = re.compile(r'(<img\b[^>]*?\bsrc\s*=\s*)(["\'])(https?://[^"\']+)\2', re.IGNORECASE)

    def _embed_chapter_imgs(ch_html: str) -> str:
        nonlocal img_counter
        def _repl(m):
            nonlocal img_counter
            u = html.unescape(m.group(3)).strip()
            if u in img_url_to_href:
                return f'{m.group(1)}{m.group(2)}{img_url_to_href[u]}{m.group(2)}'
            if img_counter >= 80:
                return m.group(0)
            dl = _download_image_bytes(u)
            if not dl:
                return m.group(0)
            data, ext, mime = dl
            img_counter += 1
            href = f"images/chimg_{img_counter:03d}.{ext}"
            book.add_item(epub.EpubItem(uid=f"chimg_{img_counter}", file_name=href, media_type=mime, content=data))
            img_url_to_href[u] = href
            return f'{m.group(1)}{m.group(2)}{href}{m.group(2)}'
        return img_pattern.sub(_repl, ch_html or "")

    epub_chapters = []
    for idx, (ch_title, ch_html) in enumerate(chapters, start=1):
        c = epub.EpubHtml(
            title=ch_title or f"Kapitel {idx}",
            file_name=f"chap_{idx:04d}.xhtml",
            lang="en",
        )
        safe_title = html.escape(ch_title or f"Kapitel {idx}")
        c.content = f"<html><body><h1>{safe_title}</h1>{_embed_chapter_imgs(ch_html)}</body></html>"
        book.add_item(c)
        epub_chapters.append(c)

    book.toc = tuple(epub_chapters)
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())
    book.spine = list(epub_chapters)

    epub.write_epub(str(out_path), book)
    return out_path


def download_reddit_series_to_epub(
    url: str,
    out_path: Path,
    title: str,
    author: str,
    sess: requests.Session,
    log_fn,
) -> Path:
    old_url = url.replace("www.reddit.com", "old.reddit.com")
    resp = sess.get(old_url, timeout=20)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "lxml")

    post_links: list[tuple[str, str]] = []
    seen = set()
    wiki_body = soup.select_one(".wiki-page-content") or soup
    for a in wiki_body.find_all("a", href=True):
        href = urllib.parse.urljoin("https://www.reddit.com", a["href"])
        if "/comments/" in href and "reddit.com" in href:
            clean = href.split("?", 1)[0].rstrip("/")
            if clean not in seen:
                seen.add(clean)
                post_links.append((a.get_text(" ", strip=True) or f"Kapitel {len(post_links) + 1}", clean))

    if not post_links:
        post_links = [(title, url.split("?", 1)[0].rstrip("/"))]

    chapters: list[tuple[str, str]] = []
    for idx, (ch_label, post_url) in enumerate(post_links, start=1):
        log_fn(f"Lade Reddit-Kapitel {idx}/{len(post_links)}: {ch_label}")
        json_url = post_url.replace("old.reddit.com", "www.reddit.com") + ".json"
        r = sess.get(json_url, timeout=20)
        if r.ok:
            data = r.json()
            post_data = data[0]["data"]["children"][0]["data"]
            ch_t = post_data.get("title") or ch_label
            if not author and post_data.get("author"):
                author = post_data["author"]
            body_html = html.unescape(post_data.get("selftext_html") or "")
            if not body_html:
                body_html = "<p>" + html.escape(post_data.get("selftext") or "").replace("\n\n", "</p><p>") + "</p>"
            chapters.append((ch_t, body_html))
        time.sleep(0.6)

    if not chapters:
        raise RuntimeError("Keine Kapitel auf der Reddit-Seite gefunden.")
    return build_epub_from_chapters(out_path, title, author or "r/HFY", chapters)


_FFF_LOCK = threading.Lock()


def _run_fanficfare_inprocess(
    args: list[str],
    cwd: Path,
    on_log: Callable[[str], None] | None = None,
    on_progress: Callable[[int, int, str], None] | None = None,
    cookies_by_domain: dict[str, str] | None = None,
    cancel_event: threading.Event | None = None,
) -> str:
    """Run FanFicFare CLI in-process with live chapter/page progress hooks, instant cancel & optional browser cookies."""
    import io
    from fanficfare import cli as fff_cli
    from fanficfare.adapters.base_adapter import BaseSiteAdapter
    try:
        from fanficfare.adapters.base_xenforo2forum_adapter import BaseXenForo2ForumAdapter
    except Exception:
        BaseXenForo2ForumAdapter = None

    with _FFF_LOCK:
        old_cwd = os.getcwd()
        old_out, old_err, old_in = sys.stdout, sys.stderr, sys.stdin
        buf_out, buf_err, buf_in = io.StringIO(), io.StringIO(), io.StringIO("")

        orig_extract = BaseSiteAdapter.doExtractChapterUrlsAndMetadata
        orig_get_ch = BaseSiteAdapter.getChapterTextNum
        orig_xf2_get_ch = BaseXenForo2ForumAdapter.getChapterTextNum if BaseXenForo2ForumAdapter else None
        orig_get_req = BaseSiteAdapter.get_request

        state = {"chapters_started": False, "last_req_log": 0.0, "req_count": 0, "cookies_applied": False, "total_pages": 0}

        def _check_cancel():
            if cancel_event and cancel_event.is_set():
                raise JobCancelledError("Vom Nutzer gestoppt.")

        def _inject_browser_cookies(adapter_self, url_str: str):
            if not cookies_by_domain or state["cookies_applied"]:
                return
            try:
                parsed_u = urllib.parse.urlparse(str(url_str))
                host = (parsed_u.hostname or "").lower()
                is_https = (parsed_u.scheme or "").lower() == "https"
                cfg = adapter_self.get_configuration() if hasattr(adapter_self, "get_configuration") else getattr(adapter_self, "configuration", None)
                fetcher = cfg.get_fetcher() if (cfg and hasattr(cfg, "get_fetcher")) else None
                if not fetcher:
                    return
                cj = fetcher.get_cookiejar() if hasattr(fetcher, "get_cookiejar") else getattr(fetcher, "cookiejar", None)
                if cj is None:
                    return
                from http.cookiejar import Cookie
                for domain_key, cookie_header in cookies_by_domain.items():
                    dk = domain_key.lstrip(".").lower()
                    if host == dk or host.endswith("." + dk):
                        for part in str(cookie_header).split(";"):
                            if "=" not in part:
                                continue
                            k, v = part.strip().split("=", 1)
                            if not k:
                                continue
                            c = Cookie(
                                version=0, name=k.strip(), value=v.strip(),
                                port=None, port_specified=False,
                                domain=domain_key, domain_specified=True,
                                domain_initial_dot=domain_key.startswith("."),
                                path="/", path_specified=True,
                                secure=is_https, expires=None, discard=True,
                                comment=None, comment_url=None, rest={}, rfc2109=False,
                            )
                            cj.set_cookie(c)
                        # Ensure the requests session picks up the updated cookiejar immediately
                        if hasattr(fetcher, "get_requests_session"):
                            rs = fetcher.get_requests_session()
                            if rs is not None:
                                rs.cookies = cj
                        state["cookies_applied"] = True
                        break
            except Exception:
                pass

        def hooked_extract(self, get_cover=True):
            _check_cancel()
            _inject_browser_cookies(self, getattr(self, "url", ""))
            if on_log:
                on_log("  ↳ Lade Story-Metadaten & Kapitelverzeichnis…")
            if on_progress:
                on_progress(0, 0, "Lade Metadaten…")
            res = orig_extract(self, get_cover=get_cover)
            _check_cancel()
            try:
                total_ch = int(self.num_chapters() or 0)
                if total_ch > 0:
                    if on_log:
                        on_log(f"  ↳ {total_ch} Kapitel gefunden — starte Download…")
                    if on_progress:
                        on_progress(0, total_ch, f"Kapitel 0/{total_ch}")
            except Exception:
                pass
            return res

        def _report_chapter_progress(self, index):
            _check_cancel()
            state["chapters_started"] = True
            total_ch = 0
            ch_title = ""
            try:
                total_ch = int(self.num_chapters() or 0)
                ch_list = getattr(self, "chapterUrls", None) or getattr(self, "chapterInfos", None) or []
                if 0 <= index < len(ch_list):
                    ch_title = str(ch_list[index].get("title") or "").strip()
            except Exception:
                pass
            ch_num = int(index) + 1
            lbl = f"Kapitel {ch_num}/{total_ch}" if total_ch else f"Kapitel {ch_num}"
            if on_progress:
                on_progress(ch_num, total_ch, lbl)
            if on_log:
                suffix = f": {ch_title[:68]}" if ch_title else ""
                on_log(f"  ↳ {lbl}{suffix}")

        def hooked_get_ch(self, url, index):
            _report_chapter_progress(self, index)
            return orig_get_ch(self, url, index)

        def hooked_xf2_get_ch(self, url, index):
            _report_chapter_progress(self, index)
            return orig_xf2_get_ch(self, url, index)

        def hooked_get_req(self, url, referer=None, usecache=True):
            _check_cancel()
            _inject_browser_cookies(self, url)
            state["req_count"] += 1
            url_str = str(url)
            now = time.time()
            pm = re.search(r"/page-(\d+)", url_str)
            cur_page = int(pm.group(1)) if pm else state["req_count"]
            if not state["chapters_started"] and (now - state["last_req_log"] >= 0.45 or pm):
                state["last_req_log"] = now
                try:
                    p = urllib.parse.urlparse(url_str)
                    short = (p.path or "/").strip("/")
                    cat_m = re.search(r"threadmark_category=(\d+)", p.query or "")
                    if cat_m:
                        short = f"{short} [Kat. {cat_m.group(1)}]"
                    if len(short) > 64:
                        short = "…" + short[-61:]
                    tot_p = state["total_pages"]
                    if on_log:
                        if tot_p and pm and not cat_m:
                            on_log(f"  ↳ Lade Seite {cur_page}/{tot_p}: {short}")
                        else:
                            on_log(f"  ↳ Lade Seite ({state['req_count']}): {short}")
                    if on_progress:
                        if tot_p and pm and not cat_m:
                            on_progress(min(cur_page, tot_p), tot_p, f"Seite {cur_page}/{tot_p}")
                        else:
                            on_progress(state["req_count"], 0, f"Lade Seite {state['req_count']}…")
                except Exception:
                    pass
            resp = orig_get_req(self, url, referer=referer, usecache=usecache)
            _check_cancel()
            # Detect exact total reader pages on XenForo (SpaceBattles / SV / QQ) for true 0-100% progress
            if not state["total_pages"] and isinstance(resp, str) and "/page-" in resp:
                try:
                    pg_nums = [int(x) for x in re.findall(r"/reader/page-(\d+)", resp)]
                    if not pg_nums:
                        pg_nums = [int(x) for x in re.findall(r"pageNav-page[^>]*>[^<]*<a[^>]*>(\d+)<", resp)]
                    if pg_nums:
                        mx = max(pg_nums)
                        if 1 < mx <= 500:
                            state["total_pages"] = mx
                            if on_progress and not state["chapters_started"]:
                                on_progress(min(cur_page, mx), mx, f"Seite {min(cur_page, mx)}/{mx}")
                except Exception:
                    pass
            return resp

        try:
            BaseSiteAdapter.doExtractChapterUrlsAndMetadata = hooked_extract
            BaseSiteAdapter.getChapterTextNum = hooked_get_ch
            if BaseXenForo2ForumAdapter and orig_xf2_get_ch:
                BaseXenForo2ForumAdapter.getChapterTextNum = hooked_xf2_get_ch
            BaseSiteAdapter.get_request = hooked_get_req
            os.chdir(str(cwd))
            sys.stdout = buf_out
            sys.stderr = buf_err
            sys.stdin = buf_in
            fff_cli.main(args)
            _check_cancel()
            if on_progress:
                on_progress(95, 100, "Erstelle EPUB…")
            if on_log:
                on_log("  ↳ Erstelle EPUB-Datei…")
            return (buf_err.getvalue() + "\n" + buf_out.getvalue()).strip()
        except JobCancelledError:
            raise
        except SystemExit as se:
            if se.code not in (0, None):
                out_txt = (buf_err.getvalue() + "\n" + buf_out.getvalue()).strip()
                detail = f": {out_txt[-350:]}" if out_txt else ""
                raise RuntimeError(f"FanFicFare beendet mit Code {se.code}{detail}")
            return (buf_err.getvalue() + "\n" + buf_out.getvalue()).strip()
        finally:
            BaseSiteAdapter.doExtractChapterUrlsAndMetadata = orig_extract
            BaseSiteAdapter.getChapterTextNum = orig_get_ch
            if BaseXenForo2ForumAdapter and orig_xf2_get_ch:
                BaseXenForo2ForumAdapter.getChapterTextNum = orig_xf2_get_ch
            BaseSiteAdapter.get_request = orig_get_req
            sys.stdout, sys.stderr, sys.stdin = old_out, old_err, old_in
            try:
                os.chdir(old_cwd if Path(old_cwd).exists() else str(Path.home()))
            except Exception:
                pass


def is_ao3_download_html(raw_html: str) -> bool:
    """Detect whether raw HTML is an official Archive of Our Own (AO3) downloaded work HTML."""
    if not raw_html or len(raw_html) < 200:
        return False
    head = raw_html[:6000].lower()
    return (
        ("archiveofourown.org" in head or "archive of our own" in head)
        and ('id="preface"' in raw_html or 'id="chapters"' in raw_html or 'class="userstuff"' in raw_html)
    )


def parse_ao3_download_html(
    raw_html: str,
    fallback_title: str = "",
    fallback_author: str = "",
) -> tuple[str, str, list[tuple[str, str]]]:
    """Parse official AO3 downloaded HTML into clean (title, author, [(ch_title, ch_html), ...])."""
    soup = BeautifulSoup(raw_html, "lxml")

    title = ""
    preface = soup.select_one("#preface")
    if preface:
        h1 = preface.select_one(".meta h1, h1")
        if h1:
            title = h1.get_text(" ", strip=True)
    if not title:
        h1 = soup.select_one("h1")
        if h1:
            title = h1.get_text(" ", strip=True)
    if not title:
        title = fallback_title or "AO3 Story"

    authors: list[str] = []
    if preface:
        for a in preface.select(".byline a[rel='author'], .byline a"):
            txt = a.get_text(" ", strip=True)
            if txt and txt not in authors:
                authors.append(txt)
    if not authors:
        for a in soup.select("a[rel='author']"):
            txt = a.get_text(" ", strip=True)
            if txt and txt not in authors:
                authors.append(txt)
    author = ", ".join(authors) if authors else (fallback_author or "AO3")

    chapters: list[tuple[str, str]] = []
    chap_root = soup.select_one("#chapters")
    if chap_root:
        # Remove landmark accessibility headings ("Chapter Text", "Notes", etc.)
        for lm in chap_root.select("h3.landmark, .landmark.heading"):
            lm.decompose()

        # Walk direct children of #chapters: AO3 alternates <div class="meta group"> and <div class="userstuff">
        cur_title = ""
        cur_parts: list[str] = []
        children = [c for c in chap_root.children if getattr(c, "name", None)]
        for child in children:
            classes = set(child.get("class") or [])
            if "meta" in classes and ("group" in classes or child.find(["h2", "h3"])):
                if cur_parts:
                    chapters.append((cur_title or f"Kapitel {len(chapters) + 1}", "\n".join(cur_parts)))
                    cur_parts = []
                h = child.select_one("h2.heading, h2, h3.heading, h3")
                cur_title = h.get_text(" ", strip=True) if h else f"Kapitel {len(chapters) + 1}"
                # Include chapter summary/notes if present inside the meta block
                for note_blk in child.select(".userstuff"):
                    inner = note_blk.decode_contents().strip()
                    if inner:
                        cur_parts.append(f'<blockquote class="ao3-note">{inner}</blockquote>')
            elif "userstuff" in classes:
                inner = child.decode_contents().strip()
                if inner:
                    cur_parts.append(inner)
            elif child.find(class_="userstuff"):
                # Nested chapter wrapper
                h = child.select_one("h2.heading, h2, h3.title, h3")
                if h and cur_parts:
                    chapters.append((cur_title or f"Kapitel {len(chapters) + 1}", "\n".join(cur_parts)))
                    cur_parts = []
                if h:
                    cur_title = h.get_text(" ", strip=True)
                for us in child.select(".userstuff"):
                    inner = us.decode_contents().strip()
                    if inner:
                        cur_parts.append(inner)

        if cur_parts:
            chapters.append((cur_title or title or f"Kapitel {len(chapters) + 1}", "\n".join(cur_parts)))

    if not chapters:
        all_us = soup.select(".userstuff")
        if all_us:
            combined = "\n".join(u.decode_contents().strip() for u in all_us if u.decode_contents().strip())
            if combined:
                chapters.append((title, combined))

    return title, author, chapters


def extract_ao3_series_from_html(raw_html: str) -> tuple[str, int | None]:
    """Extract (series_name, series_index) from AO3 HTML (both downloaded <dt>Series:</dt><dd> and live <dd class='series'>)."""
    if not raw_html:
        return "", None
    try:
        soup = BeautifulSoup(raw_html[:35000], "lxml")
        dd = soup.select_one("#preface dd.series, dl.tags dd.series, dd.series")
        if not dd:
            for dt in soup.select("#preface dt, dl.tags dt, dt"):
                if dt.get_text(" ", strip=True).lower().rstrip(":") in ("series", "serie"):
                    sib = dt.find_next_sibling("dd")
                    if sib:
                        dd = sib
                        break
        if not dd:
            for cand in soup.select("#preface dd, dl.tags dd"):
                if cand.select_one("a[href*='/series/']"):
                    dd = cand
                    break
        if not dd:
            return "", None
        first_link = dd.select_one("a[href*='/series/'], a")
        series_name = first_link.get_text(" ", strip=True) if first_link else ""
        full_txt = dd.get_text(" ", strip=True)
        # Matches "Part 1 of Series Name" or "Teil 2 von Series Name"
        m = re.search(r"(?:Part|Teil)\s+(\d+)\s+(?:of|von)\s+", full_txt, flags=re.I)
        series_index = int(m.group(1)) if m else None
        if not series_name and m:
            rest = full_txt[m.end():].split(",")[0].strip()
            series_name = rest
        return series_name, series_index
    except Exception:
        return "", None


def _canonical_ao3_work_url(url: str) -> str:
    m = re.search(r"/works/(\d+)", str(url or ""), flags=re.I)
    return f"https://archiveofourown.org/works/{m.group(1)}" if m else ""


def download_ao3_official_epub(
    url: str,
    out_dir: Path,
    cookies_by_domain: dict[str, str] | None = None,
    on_log: Callable[[str], None] | None = None,
    on_progress: Callable[[int, int, str], None] | None = None,
    direct_epub_url: str = "",
    ao3_preloaded: dict[str, Any] | None = None,
    cancel_event: threading.Event | None = None,
) -> Path | None:
    """Download official EPUB (or HTML fallback) from AO3 — supports browser-preloaded files, login-locked & adult works."""
    def _wait_or_cancel(sec: int):
        if cancel_event:
            if cancel_event.wait(sec):
                raise JobCancelledError("Vom Nutzer gestoppt.")
        else:
            time.sleep(sec)

    try:
        if cancel_event and cancel_event.is_set():
            raise JobCancelledError("Vom Nutzer gestoppt.")

        # 1. Fast path: Browser extension already downloaded EPUB or HTML directly inside the user's logged-in session!
        if isinstance(ao3_preloaded, dict) and ao3_preloaded.get("data"):
            ptype = str(ao3_preloaded.get("type") or "").lower()
            if ptype == "epub":
                import base64
                raw_bytes = base64.b64decode(str(ao3_preloaded["data"]))
                if len(raw_bytes) >= 1000:
                    if on_log:
                        on_log("  ↳ Nutze offizielles AO3-EPUB direkt aus Browser-Session…")
                    if on_progress:
                        on_progress(2, 3, "AO3-EPUB aus Browser…")
                    out_epub = out_dir / "ao3_story.epub"
                    out_epub.write_bytes(raw_bytes)
                    if on_progress:
                        on_progress(3, 3, "AO3-EPUB fertig")
                    return out_epub
            elif ptype == "html":
                raw_html = str(ao3_preloaded["data"])
                if on_log:
                    on_log("  ↳ Nutze offiziellen AO3-HTML-Download aus Browser-Session (konvertiere in EPUB)…")
                if on_progress:
                    on_progress(2, 3, "Konvertiere AO3-HTML…")
                ao3_title, ao3_author, ao3_chs = parse_ao3_download_html(raw_html)
                if ao3_chs:
                    out_epub = out_dir / "ao3_story.epub"
                    build_epub_from_chapters(
                        out_epub,
                        ao3_title,
                        ao3_author,
                        ao3_chs,
                    )
                    if on_progress:
                        on_progress(3, 3, f"AO3-EPUB fertig ({len(ao3_chs)} Kapitel)")
                    return out_epub

        sess = make_session(cookies_by_domain, url)
        epub_url = (direct_epub_url or "").strip()
        html_dl_url = ""
        if not epub_url:
            if on_log:
                on_log("  ↳ Prüfe offiziellen AO3-Download (inkl. Login-Session)…")
            if on_progress:
                on_progress(1, 3, "AO3-Seite laden…")
            canon_work = _canonical_ao3_work_url(url)
            fetch_url = f"{canon_work}?view_adult=true" if canon_work else url
            r = None
            for attempt in range(3):
                if cancel_event and cancel_event.is_set():
                    raise JobCancelledError("Vom Nutzer gestoppt.")
                r = sess.get(fetch_url, timeout=25, allow_redirects=True)
                if r.status_code == 429 and attempt < 2:
                    wait_s = min(12, max(4, int(r.headers.get("Retry-After") or (5 * (attempt + 1)))))
                    if on_log:
                        on_log(f"  ↳ AO3 Rate-Limit (429) — warte {wait_s}s…")
                    _wait_or_cancel(wait_s)
                    continue
                break
            if not r or not r.ok:
                if on_log:
                    st = getattr(r, "status_code", "Timeout/Netzwerk")
                    on_log(f"  ↳ AO3-Werkseite nicht abrufbar (Status: {st})")
                return None
            soup = BeautifulSoup(r.text, "lxml")
            dl_epub = soup.select_one("li.download a[href$='.epub'], a[href*='/downloads/'][href*='.epub']")
            if dl_epub and dl_epub.get("href"):
                epub_url = urllib.parse.urljoin("https://archiveofourown.org", dl_epub["href"])
            else:
                dl_html = soup.select_one("li.download a[href$='.html'], a[href*='/downloads/'][href*='.html']")
                if dl_html and dl_html.get("href"):
                    html_dl_url = urllib.parse.urljoin("https://archiveofourown.org", dl_html["href"])
                else:
                    if on_log:
                        on_log("  ↳ Kein AO3-Download-Link auf der Seite gefunden (evtl. Login erforderlich)")
                    return None

        target_dl = epub_url or html_dl_url
        is_html_dl = not bool(epub_url)
        if on_log:
            on_log("  ↳ Lade offiziellen AO3-HTML-Download…" if is_html_dl else "  ↳ Lade offizielle AO3-EPUB-Datei…")
        if on_progress:
            on_progress(2, 3, "Lade AO3-HTML…" if is_html_dl else "Lade AO3-EPUB…")
        er = None
        for attempt in range(3):
            if cancel_event and cancel_event.is_set():
                raise JobCancelledError("Vom Nutzer gestoppt.")
            er = sess.get(target_dl, timeout=45, allow_redirects=True)
            if er.status_code in (429, 502, 503) and attempt < 2:
                wait_s = min(15, max(4, int(er.headers.get("Retry-After") or (5 * (attempt + 1)))))
                if on_log:
                    on_log(f"  ↳ AO3 Server-Limit ({er.status_code}) beim Download — warte {wait_s}s…")
                _wait_or_cancel(wait_s)
                continue
            break
        if not er or not er.ok or len(er.content) < 500:
            if on_log:
                st = getattr(er, "status_code", "Timeout/Netzwerk")
                on_log(f"  ↳ AO3-Download fehlgeschlagen (Status: {st}, Größe: {len(er.content) if er else 0} B)")
            return None
        out_epub = out_dir / "ao3_story.epub"
        if is_html_dl:
            ao3_title, ao3_author, ao3_chs = parse_ao3_download_html(er.text)
            if not ao3_chs:
                if on_log:
                    on_log("  ↳ AO3-HTML enthielt keine lesbaren Kapitel (evtl. Login-Seite)")
                return None
            build_epub_from_chapters(
                out_epub,
                ao3_title,
                ao3_author,
                ao3_chs,
            )
            if on_progress:
                on_progress(3, 3, f"AO3-EPUB fertig ({len(ao3_chs)} Kapitel)")
            return out_epub
        if len(er.content) < 1000:
            return None
        out_epub.write_bytes(er.content)
        if on_progress:
            on_progress(3, 3, "AO3-EPUB fertig")
        return out_epub
    except JobCancelledError:
        raise
    except Exception as exc:
        if on_log:
            on_log(f"  ↳ AO3-Download-Fehler: {type(exc).__name__}: {str(exc)[:140]}")
        return None


def download_with_fanficfare(
    url: str,
    out_dir: Path,
    on_log: Callable[[str], None] | None = None,
    on_progress: Callable[[int, int, str], None] | None = None,
    cookies_by_domain: dict[str, str] | None = None,
    direct_epub_url: str = "",
    ao3_preloaded: dict[str, Any] | None = None,
    cancel_event: threading.Event | None = None,
    browser_session_fetch_fn: Callable[..., dict[str, Any]] | None = None,
) -> Path:
    if cancel_event and cancel_event.is_set():
        raise JobCancelledError("Vom Nutzer gestoppt.")
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    if host == "archiveofourown.org" and "/works/" in url:
        ao3_epub = download_ao3_official_epub(
            url,
            out_dir,
            cookies_by_domain=cookies_by_domain,
            on_log=on_log,
            on_progress=on_progress,
            direct_epub_url=direct_epub_url,
            ao3_preloaded=ao3_preloaded,
            cancel_event=cancel_event,
        )
        if ao3_epub and ao3_epub.exists():
            return _embed_external_images_in_epub(ao3_epub, cookies_by_domain=cookies_by_domain, on_log=on_log)
        # Universal Browser-Session fallback for AO3 (CORS-free MV3 Service Worker!)
        if browser_session_fetch_fn and not ao3_preloaded:
            if on_log:
                on_log("  ↳ Starte CORS-freien Browser-Session-Fallback über Extension…")
            ext_res = browser_session_fetch_fn(
                url,
                action="fetch_ao3",
                on_log=on_log,
                on_progress=on_progress,
                cancel_event=cancel_event,
            )
            ao3_dl = (ext_res or {}).get("ao3Download")
            if ao3_dl and ao3_dl.get("data"):
                ao3_epub2 = download_ao3_official_epub(
                    url,
                    out_dir,
                    cookies_by_domain=cookies_by_domain,
                    on_log=on_log,
                    on_progress=on_progress,
                    ao3_preloaded=ao3_dl,
                    cancel_event=cancel_event,
                )
                if ao3_epub2 and ao3_epub2.exists():
                    return _embed_external_images_in_epub(ao3_epub2, cookies_by_domain=cookies_by_domain, on_log=on_log)
    fff_out = _run_fanficfare_inprocess(
        ["-f", "epub", "--non-interactive", "-o", "is_adult=true", "-o", "include_images=true", "-o", "image_max_size=1200,1600", url],
        out_dir,
        on_log=on_log,
        on_progress=on_progress,
        cookies_by_domain=cookies_by_domain,
        cancel_event=cancel_event,
    )
    epubs = sorted(out_dir.glob("*.epub"), key=lambda p: p.stat().st_mtime, reverse=True)
    # Universal Browser-Session cookie fallback for ANY login/403/Cloudflare-protected site
    if not epubs and browser_session_fetch_fn and fff_out:
        low_out = fff_out.lower()
        needs_browser_session = any(k in low_out for k in ("login", "403", "forbidden", "restricted", "cloudflare", "token_dispenser"))
        if needs_browser_session:
            if on_log:
                on_log("  ↳ Login/Zugriffsschutz erkannt — hole aktive Browser-Session über Extension…")
            ext_res = browser_session_fetch_fn(
                url,
                action="fetch_url",
                on_log=on_log,
                on_progress=on_progress,
                cancel_event=cancel_event,
            )
            fresh_cookies = (ext_res or {}).get("cookiesByDomain") or {}
            if fresh_cookies:
                merged_cookies = {**(cookies_by_domain or {}), **fresh_cookies}
                fff_out = _run_fanficfare_inprocess(
                    ["-f", "epub", "--non-interactive", "-o", "is_adult=true", "-o", "include_images=true", "-o", "image_max_size=1200,1600", url],
                    out_dir,
                    on_log=on_log,
                    on_progress=on_progress,
                    cookies_by_domain=merged_cookies,
                    cancel_event=cancel_event,
                )
                epubs = sorted(out_dir.glob("*.epub"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not epubs:
        hint = ""
        if fff_out:
            low = fff_out.lower()
            if "login" in low or "token_dispenser" in low or "restricted" in low:
                hint = " (Login erforderlich — bitte im Browser auf der Seite anmelden und über die Browser-Extension senden)"
            elif "429" in low or "too many requests" in low:
                hint = " (Rate-Limit 429 — bitte kurz warten und erneut versuchen)"
            else:
                last_lines = [ln.strip() for ln in fff_out.splitlines() if ln.strip()]
                if last_lines:
                    hint = f": {last_lines[-1][:220]}"
        raise RuntimeError(f"FanFicFare hat keine EPUB-Datei erzeugt{hint}.")
    return epubs[0]


def update_epub_with_fanficfare(
    existing_epub: Path,
    out_dir: Path,
    source_url: str = "",
    on_log: Callable[[str], None] | None = None,
    on_progress: Callable[[int, int, str], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> Path:
    work_epub = out_dir / existing_epub.name
    shutil.copy2(existing_epub, work_epub)
    try:
        _run_fanficfare_inprocess(
            ["-u", "--non-interactive", "-o", "is_adult=true", "-o", "include_images=true", "-o", "image_max_size=1200,1600", str(work_epub)],
            out_dir,
            on_log=on_log,
            on_progress=on_progress,
            cancel_event=cancel_event,
        )
        return work_epub
    except JobCancelledError:
        raise
    except Exception:
        if source_url:
            if on_log:
                on_log("  ↳ Fallback: Lade Story komplett neu…")
            return download_with_fanficfare(source_url, out_dir, on_log=on_log, on_progress=on_progress, cancel_event=cancel_event)
        raise


def find_existing_book_in_calibre(
    lib_path: Path,
    title: str,
    url: str,
    source_urls_map: dict[str, str] | None = None,
) -> int | None:
    norm_u = normalize_url(url)
    if norm_u and source_urls_map:
        for bid_str, saved_u in source_urls_map.items():
            if normalize_url(saved_u) == norm_u:
                try:
                    return int(bid_str)
                except ValueError:
                    pass
    if not title or title.startswith(("http://", "https://")):
        return None
    db_file = lib_path / "metadata.db"
    if not db_file.exists():
        return None
    norm_t = re.sub(r"\s+", " ", title).strip().lower()
    uri = db_file.as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=3.0)
    try:
        rows = conn.execute("SELECT id, title FROM books").fetchall()
        for bid, btitle in rows:
            if re.sub(r"\s+", " ", btitle or "").strip().lower() == norm_t:
                return int(bid)
    finally:
        conn.close()
    return None


def _epub_has_real_cover(epub_path: Path) -> bool:
    """Return True only if the EPUB actually contains an embedded image file used as a cover."""
    import zipfile

    try:
        with zipfile.ZipFile(epub_path, "r") as zf:
            img_exts = (".jpg", ".jpeg", ".png", ".webp", ".gif")
            names = [n for n in zf.namelist() if n.lower().endswith(img_exts)]
            return len(names) > 0
    except Exception:
        return False


def _strip_calibre_fake_cover(lib_path: Path, book_id: int | None):
    """Delete Calibre's ugly auto-rendered white TOC cover.jpg so InkVault shows its sleek dark fallback."""
    if not book_id:
        return
    try:
        db_file = lib_path / "metadata.db"
        if not db_file.exists():
            return
        conn = sqlite3.connect(db_file.as_uri() + "?mode=ro", uri=True, timeout=3.0)
        try:
            row = conn.execute("SELECT path FROM books WHERE id = ?", (int(book_id),)).fetchone()
        finally:
            conn.close()
        if row and row[0]:
            cov = lib_path / row[0] / "cover.jpg"
            if cov.exists():
                cov.unlink(missing_ok=True)
    except Exception:
        pass


def import_epub_into_calibre(
    epub_path: Path,
    lib_path: Path,
    series_name: str = "",
    series_index: float | int | None = None,
    title_override: str = "",
    author_override: str = "",
    replace_book_id: int | None = None,
) -> int | None:
    calibredb = find_calibredb()
    if replace_book_id is not None:
        cmd = [
            calibredb,
            "add_format",
            "--with-library",
            str(lib_path),
            str(replace_book_id),
            str(epub_path),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, creationflags=NO_WINDOW)
        out = (proc.stdout or "") + "\n" + (proc.stderr or "")
        if proc.returncode != 0:
            low = out.lower()
            if "another calibre program" in low or "wird derzeit ausgef" in low or "calibre-hauptprogramm" in low or "running" in low:
                raise RuntimeError("Calibre-Desktop-App ist noch offen und blockiert die Datenbank. Bitte Calibre kurz schließen.")
            raise RuntimeError(f"calibredb add_format Fehler: {out.strip()[-400:]}")
        return replace_book_id

    cmd = [
        calibredb,
        "add",
        "--with-library",
        str(lib_path),
        "--duplicates",
    ]
    if series_name.strip():
        cmd.extend(["--series", series_name.strip()])
        if series_index is not None:
            cmd.extend(["--series-index", str(series_index)])
    if title_override.strip():
        cmd.extend(["--title", title_override.strip()])
    if author_override.strip():
        cmd.extend(["--authors", author_override.strip()])
    cmd.append(str(epub_path))

    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, creationflags=NO_WINDOW)
    out = (proc.stdout or "") + "\n" + (proc.stderr or "")
    if proc.returncode != 0:
        low = out.lower()
        if "another calibre program" in low or "wird derzeit ausgef" in low or "calibre-hauptprogramm" in low or "running" in low:
            raise RuntimeError("Calibre-Desktop-App ist noch offen und blockiert die Datenbank. Bitte Calibre kurz schließen.")
        raise RuntimeError(f"calibredb Fehler: {out.strip()[-400:]}")

    m = re.search(r"(?:Added book ids|Hinzugefügte Buch-IDs|book ids|Buch-IDs?)\s*:\s*(\d+)", out, flags=re.I)
    new_bid: int | None = int(m.group(1)) if m else None
    if new_bid is None:
        # Fallback: read newest book ID from Calibre metadata.db (handles any locale)
        try:
            db_file = lib_path / "metadata.db"
            if db_file.exists():
                conn = sqlite3.connect(db_file.as_uri() + "?mode=ro", uri=True, timeout=3.0)
                try:
                    row = conn.execute("SELECT MAX(id) FROM books").fetchone()
                    if row and row[0]:
                        new_bid = int(row[0])
                finally:
                    conn.close()
        except Exception:
            pass
    if new_bid and not _epub_has_real_cover(epub_path):
        _strip_calibre_fake_cover(lib_path, new_bid)
    return new_bid


def _extract_epub_basic_meta(epub_path: Path) -> tuple[str, str]:
    """Read title and author directly from an EPUB OPF if needed for standalone library."""
    import xml.etree.ElementTree as ET
    import zipfile

    title = epub_path.stem
    author = "Unbekannt"
    try:
        with zipfile.ZipFile(epub_path, "r") as zf:
            c_root = ET.fromstring(zf.read("META-INF/container.xml"))
            opf_path = None
            for el in c_root.iter():
                if el.tag.endswith("rootfile"):
                    opf_path = el.attrib.get("full-path")
                    if opf_path:
                        break
            if opf_path:
                opf_root = ET.fromstring(zf.read(opf_path))
                for el in opf_root.iter():
                    tag = el.tag.split("}", 1)[-1]
                    if tag == "title" and el.text and el.text.strip():
                        title = el.text.strip()
                    elif tag == "creator" and el.text and el.text.strip():
                        author = el.text.strip()
    except Exception:
        pass
    return title, author


def import_epub_into_standalone(
    epub_path: Path,
    standalone_dir: Path,
    series_name: str = "",
    series_index: float | int | None = None,
    title_override: str = "",
    author_override: str = "",
    replace_book_id: int | None = None,
) -> int:
    standalone_dir.mkdir(parents=True, exist_ok=True)
    books_dir = standalone_dir / "books"
    books_dir.mkdir(parents=True, exist_ok=True)
    db_file = standalone_dir / "inkvault_library.json"

    if db_file.exists():
        try:
            db = json.loads(db_file.read_text(encoding="utf-8"))
        except Exception:
            db = {"next_id": 1, "books": []}
    else:
        db = {"next_id": 1, "books": []}

    meta_title, meta_author = _extract_epub_basic_meta(epub_path)
    final_title = title_override.strip() or meta_title
    final_author = author_override.strip() or meta_author

    if replace_book_id is not None:
        existing = next((b for b in db["books"] if b["id"] == replace_book_id), None)
        if existing:
            dest = books_dir / existing["file"]
            shutil.copy2(epub_path, dest)
            existing["file_size"] = dest.stat().st_size
            if series_name.strip():
                existing["series"] = series_name.strip()
                existing["series_index"] = series_index
            db_file.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")
            return replace_book_id

    # Duplicate check by normalized title
    norm_t = re.sub(r"\s+", " ", final_title).strip().lower()
    existing = next(
        (b for b in db["books"] if re.sub(r"\s+", " ", b.get("title", "")).strip().lower() == norm_t),
        None,
    )
    if existing:
        dest = books_dir / existing["file"]
        shutil.copy2(epub_path, dest)
        existing["file_size"] = dest.stat().st_size
        db_file.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")
        return existing["id"]

    new_id = int(db.get("next_id", 1))
    db["next_id"] = new_id + 1
    safe_stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", final_title)[:60].strip("_") or f"book_{new_id}"
    fname = f"{new_id}_{safe_stem}.epub"
    dest = books_dir / fname
    shutil.copy2(epub_path, dest)

    db["books"].append(
        {
            "id": new_id,
            "title": final_title,
            "authors": final_author,
            "series": series_name.strip(),
            "series_index": series_index if series_name.strip() else None,
            "file": fname,
            "cover": "",
            "file_size": dest.stat().st_size,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
    )
    db_file.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")
    return new_id


def start_import_job(
    items: list[dict[str, Any]],
    lib_path: Path,
    series_name: str = "",
    combine_as_single_book: bool = False,
    single_book_title: str = "",
    cookies_by_domain: dict[str, str] | None = None,
    ao3_downloads_by_url: dict[str, Any] | None = None,
    source_urls_map: dict[str, str] | None = None,
    on_book_imported: Callable[[int, str], None] | None = None,
    library_mode: str = "calibre",
    browser_session_fetch_fn: Callable[..., dict[str, Any]] | None = None,
) -> str:
    job_id = str(uuid.uuid4())[:8]
    cancel_ev = threading.Event()
    job = {
        "id": job_id,
        "status": "running",
        "cancelled": False,
        "total": len(items),
        "completed": 0,
        "subDone": 0,
        "subTotal": 0,
        "subLabel": "",
        "currentTitle": "",
        "logs": [],
        "addedBookIds": [],
        "updatedBookIds": [],
        "errors": [],
    }
    with JOBS_LOCK:
        JOBS[job_id] = job
        JOB_CANCEL_EVENTS[job_id] = cancel_ev

    def log(msg: str):
        with JOBS_LOCK:
            job["logs"].append(msg)
            if len(job["logs"]) > 200:
                job["logs"] = job["logs"][-200:]

    def set_sub(done_n: int, total_n: int, lbl: str):
        with JOBS_LOCK:
            job["subDone"] = int(done_n)
            job["subTotal"] = int(total_n)
            job["subLabel"] = str(lbl or "")

    def worker():
        tmp_root = Path(tempfile.mkdtemp(prefix="inkvault_import_"))
        try:
            if combine_as_single_book:
                chapters: list[tuple[str, str]] = []
                inferred_author = ""
                for idx, item in enumerate(items, start=1):
                    if cancel_ev.is_set():
                        raise JobCancelledError("Vom Nutzer gestoppt.")
                    with JOBS_LOCK:
                        job["currentTitle"] = item.get("title") or item.get("url") or f"Kapitel {idx}"
                    if item.get("capturedHtml"):
                        t, chs = extract_chapters_from_html(item["capturedHtml"], item.get("url", ""))
                        chapters.extend(chs)
                    else:
                        u = item["url"]
                        log(f"Lade Kapitel {idx}/{len(items)}: {u}")
                        sess = make_session(cookies_by_domain, u)
                        r = sess.get(u, timeout=20)
                        r.raise_for_status()
                        t, body = extract_clean_article_html(r.text, u)
                        chapters.append((item.get("title") or t, body))
                        if not inferred_author and item.get("author"):
                            inferred_author = item["author"]
                    with JOBS_LOCK:
                        job["completed"] = idx

                book_title = single_book_title.strip() or series_name.strip() or (items[0].get("title") if items else "Web-Import")
                out_epub = tmp_root / "combined.epub"
                log(f"Erstelle EPUB: {book_title} ({len(chapters)} Kapitel)...")
                build_epub_from_chapters(out_epub, book_title, inferred_author or "Web", chapters)
                if library_mode == "standalone":
                    log("Speichere in eigenständiger InkVault-Bibliothek...")
                    bid = import_epub_into_standalone(
                        out_epub,
                        lib_path,
                        series_name=series_name,
                        series_index=1 if series_name else None,
                        title_override=book_title,
                    )
                    existing_id = None
                else:
                    existing_id = find_existing_book_in_calibre(lib_path, book_title, items[0].get("url", ""), source_urls_map)
                    if existing_id:
                        log(f"Buch existiert bereits (ID {existing_id}) – aktualisiere bestehende EPUB...")
                    else:
                        log("Importiere in Calibre...")
                    bid = import_epub_into_calibre(
                        out_epub,
                        lib_path,
                        series_name=series_name,
                        series_index=1 if series_name else None,
                        title_override=book_title,
                        replace_book_id=existing_id,
                    )
                with JOBS_LOCK:
                    if bid:
                        (job["updatedBookIds"] if existing_id else job["addedBookIds"]).append(bid)
                if bid and on_book_imported and items:
                    on_book_imported(bid, items[0].get("url", ""))
                log(f"Fertig! Buch in Calibre {'aktualisiert' if existing_id else 'hinzugefügt'} (ID {bid}).")
            else:
                ao3_map: dict[str, Any] = {}
                for raw_u, raw_dl in (ao3_downloads_by_url or {}).items():
                    canon = _canonical_ao3_work_url(raw_u) or raw_u
                    if canon and raw_dl:
                        ao3_map[canon] = raw_dl

                for idx, item in enumerate(items, start=1):
                    if cancel_ev.is_set():
                        raise JobCancelledError("Vom Nutzer gestoppt.")
                    u = item.get("url", "").strip()
                    title = item.get("title", "").strip()
                    author = item.get("author", "").strip()
                    s_idx = item.get("seriesIndex", idx)
                    with JOBS_LOCK:
                        job["currentTitle"] = title or u
                        job["subDone"] = 0
                        job["subTotal"] = 0
                        job["subLabel"] = ""

                    item_dir = tmp_root / f"item_{idx}"
                    item_dir.mkdir(parents=True, exist_ok=True)
                    try:
                        host = (urllib.parse.urlparse(u).hostname or "").lower()
                        existing_id = find_existing_book_in_calibre(lib_path, title, u, source_urls_map)

                        if item.get("chapters"):
                            chs = [(str(c.get("title") or f"Kapitel {i+1}"), str(c.get("html") or "")) for i, c in enumerate(item["chapters"])]
                            cov_bytes = None
                            cov_b64 = str(item.get("coverDataUrl") or "").strip()
                            if cov_b64:
                                try:
                                    import base64
                                    if "," in cov_b64:
                                        cov_b64 = cov_b64.split(",", 1)[1]
                                    cov_bytes = base64.b64decode(cov_b64)
                                except Exception:
                                    cov_bytes = None
                            log(f"[{idx}/{len(items)}] Packe {len(chs)} Browser-Kapitel als EPUB: {title or u}")
                            set_sub(len(chs), len(chs), f"{len(chs)} Kapitel")
                            epub_file = build_epub_from_chapters(
                                item_dir / "browser_book.epub",
                                clean_xenforo_title(title) or title or host,
                                author or host,
                                chs,
                                cover_bytes=cov_bytes,
                            )
                        elif item.get("capturedHtml"):
                            log(f"[{idx}/{len(items)}] Erstelle EPUB aus Browser-Tab: {title or u}")
                            t, chs = extract_chapters_from_html(item["capturedHtml"], u)
                            epub_file = build_epub_from_chapters(
                                item_dir / "captured.epub",
                                clean_xenforo_title(title) or t,
                                author or host,
                                chs,
                            )
                        elif "reddit.com" in host:
                            log(f"[{idx}/{len(items)}] Lade Reddit-Serie/Post: {title or u}")
                            sess = make_session(cookies_by_domain, u)
                            epub_file = download_reddit_series_to_epub(
                                u,
                                item_dir / "reddit.epub",
                                title or "Reddit Story",
                                author,
                                sess,
                                log,
                            )
                        elif host in FFF_SUPPORTED_HOSTS:
                            log(f"[{idx}/{len(items)}] Lade per FanFicFare: {title or u}")
                            set_sub(0, 0, "Verbinde…")
                            ao3_pre = ao3_map.get(_canonical_ao3_work_url(u)) if "archiveofourown.org" in host else None
                            epub_file = download_with_fanficfare(
                                u,
                                item_dir,
                                on_log=log,
                                on_progress=set_sub,
                                cookies_by_domain=cookies_by_domain,
                                direct_epub_url=str(item.get("ao3EpubUrl") or ""),
                                ao3_preloaded=ao3_pre,
                                cancel_event=cancel_ev,
                                browser_session_fetch_fn=browser_session_fetch_fn,
                            )
                        else:
                            log(f"[{idx}/{len(items)}] Lade per Universal-Extractor: {title or u}")
                            sess = make_session(cookies_by_domain, u)
                            r = sess.get(u, timeout=20)
                            r.raise_for_status()
                            t, body = extract_clean_article_html(r.text, u)
                            epub_file = build_epub_from_chapters(
                                item_dir / "web.epub",
                                title or t,
                                author or host,
                                [(title or t, body)],
                            )

                        use_title = "" if (host in FFF_SUPPORTED_HOSTS and not item.get("capturedHtml")) else title
                        use_author = "" if (host in FFF_SUPPORTED_HOSTS and not item.get("capturedHtml")) else author
                        if library_mode == "standalone":
                            set_sub(97, 100, "Speichere in Bibliothek…")
                            log(f"[{idx}/{len(items)}] Speichere in eigenständiger InkVault-Bibliothek...")
                            bid = import_epub_into_standalone(
                                epub_file,
                                lib_path,
                                series_name=series_name,
                                series_index=s_idx if series_name else None,
                                title_override=use_title,
                                author_override=use_author,
                            )
                            existing_id = None
                        else:
                            set_sub(97, 100, "Importiere in Calibre…")
                            if existing_id:
                                log(f"[{idx}/{len(items)}] Duplikat-Schutz: Aktualisiere bestehende EPUB (ID {existing_id})...")
                            else:
                                log(f"[{idx}/{len(items)}] Importiere in Calibre ({series_name + f' #{s_idx}' if series_name else 'Einzelbuch'})...")
                            bid = import_epub_into_calibre(
                                epub_file,
                                lib_path,
                                series_name=series_name,
                                series_index=s_idx if series_name else None,
                                title_override=use_title,
                                author_override=use_author,
                                replace_book_id=existing_id,
                            )
                        with JOBS_LOCK:
                            if bid:
                                (job["updatedBookIds"] if existing_id else job["addedBookIds"]).append(bid)
                        if bid and on_book_imported and u:
                            on_book_imported(bid, u)
                        log(f"[{idx}/{len(items)}] Erfolgreich {'aktualisiert' if existing_id else 'importiert'} (ID {bid}).")
                    except JobCancelledError:
                        raise
                    except Exception as e:
                        err_msg = f"{title or u}: {e}"
                        log(f"FEHLER bei {err_msg}")
                        with JOBS_LOCK:
                            job["errors"].append(err_msg)
                    finally:
                        with JOBS_LOCK:
                            job["completed"] = idx

            with JOBS_LOCK:
                ok_count = len(job["addedBookIds"]) + len(job["updatedBookIds"])
                job["status"] = "done" if not job["errors"] else ("partial" if ok_count else "error")
        except JobCancelledError:
            with JOBS_LOCK:
                job["cancelled"] = True
                job["status"] = "cancelled"
            log("⏹ Vorgang abgebrochen.")
        except Exception as e:
            with JOBS_LOCK:
                job["errors"].append(str(e))
                job["status"] = "error"
            log(f"FEHLER: {e}")
        finally:
            shutil.rmtree(tmp_root, ignore_errors=True)
            with JOBS_LOCK:
                JOB_CANCEL_EVENTS.pop(job_id, None)

    t = threading.Thread(target=worker, daemon=True)
    t.start()
    return job_id


NATIVE_FFF_HOSTS = {
    "forums.spacebattles.com",
    "forums.sufficientvelocity.com",
    "forum.questionablequesting.com",
    "www.royalroad.com",
    "royalroad.com",
    "archiveofourown.org",
    "www.scribblehub.com",
    "scribblehub.com",
    "www.wattpad.com",
    "wattpad.com",
    "fiction.live",
}


def _is_native_fff_url(url: str) -> bool:
    try:
        host = (urllib.parse.urlparse(url).hostname or "").lower()
        return host in NATIVE_FFF_HOSTS
    except Exception:
        return False


def _update_single_book_with_fallback(
    epub_path: Path,
    tmp_dir: Path,
    source_url: str,
    book_title: str,
    on_log=None,
    on_progress=None,
    browser_fetch_fn=None,
    cancel_event: threading.Event | None = None,
    force_full_refresh: bool = False,
) -> tuple[Path | None, bytes | None, str]:
    """Update a book via FanFicFare, automatically falling back to the Browser-Extension bridge when needed.
    Returns (updated_epub_or_None_if_unchanged, new_cover_bytes, summary_note)."""
    def _do_browser_update() -> tuple[Path | None, bytes | None, str]:
        if not browser_fetch_fn or not source_url:
            raise RuntimeError("Kein Browser-Extension-Fallback verfügbar.")
        if cancel_event and cancel_event.is_set():
            raise JobCancelledError("Vom Nutzer gestoppt.")
        if force_full_refresh:
            existing_chapters, existing_cover = [], _extract_epub_cover_bytes(epub_path)
        else:
            existing_chapters, existing_cover = _extract_existing_epub_chapters(epub_path)
        existing_titles = [t for t, _ in existing_chapters]
        existing_count = len(existing_chapters)
        if on_log:
            on_log(
                f"🌐 Prüfe Story über Browser-Extension ({existing_count} bestehende Kapitel erkannt, nur 1 Hintergrund-Tab)…"
                if existing_count > 0
                else "🌐 Starte sicheren Browser-Extension-Fallback (öffnet nur 1 Hintergrund-Tab, bestehende Tabs bleiben unberührt)…"
            )
        b = browser_fetch_fn(
            source_url,
            on_log=on_log,
            on_progress=on_progress,
            existing_count=existing_count,
            existing_titles=existing_titles,
            cancel_event=cancel_event,
        )
        if cancel_event and cancel_event.is_set():
            raise JobCancelledError("Vom Nutzer gestoppt.")

        cov_bytes = _decode_data_url_bytes(str(b.get("coverDataUrl") or ""))
        chapters_raw = b.get("chapters") or []
        is_incremental = bool(b.get("incremental"))
        total_remote = int(b.get("totalRemoteChapters") or (existing_count + len(chapters_raw)))

        if is_incremental and existing_count > 0:
            if not chapters_raw:
                # No new chapters — still check/update cover!
                cover_changed = bool(cov_bytes and cov_bytes != existing_cover)
                if cover_changed:
                    out_epub = tmp_dir / "browser_cover_updated.epub"
                    build_epub_from_chapters(
                        out_path=out_epub,
                        title=str(b.get("title") or book_title or epub_path.stem),
                        author=str(b.get("author") or ""),
                        chapters=existing_chapters,
                        cover_bytes=cov_bytes,
                    )
                    if on_log:
                        on_log(f"✓ Keine neuen Kapitel ({existing_count}/{total_remote}) — Cover wird aktualisiert!")
                    return out_epub, cov_bytes, "cover_only"
                if on_log:
                    on_log(f"✓ Keine neuen Kapitel ({existing_count}/{total_remote}) — prüfe Bibliotheks-Cover…")
                return None, cov_bytes, "up_to_date"

            new_tuples = [
                (str(c.get("title") or f"Kapitel {existing_count + i + 1}"), str(c.get("html") or ""))
                for i, c in enumerate(chapters_raw)
            ]
            merged_chapters = existing_chapters + new_tuples
            out_epub = tmp_dir / "browser_updated.epub"
            build_epub_from_chapters(
                out_path=out_epub,
                title=str(b.get("title") or book_title or epub_path.stem),
                author=str(b.get("author") or ""),
                chapters=merged_chapters,
                cover_bytes=cov_bytes or existing_cover,
            )
            if on_log:
                on_log(f"✅ {len(new_tuples)} neue Kapitel hinzugefügt (gesamt {len(merged_chapters)}).")
            return out_epub, cov_bytes, f"+{len(new_tuples)} Kapitel"

        if not chapters_raw:
            raise RuntimeError("Browser-Extension konnte keine Kapitel laden.")
        ch_tuples = [(str(c.get("title") or f"Kapitel {i+1}"), str(c.get("html") or "")) for i, c in enumerate(chapters_raw)]
        out_epub = tmp_dir / "browser_updated.epub"
        build_epub_from_chapters(
            out_path=out_epub,
            title=str(b.get("title") or book_title or epub_path.stem),
            author=str(b.get("author") or ""),
            chapters=ch_tuples,
            cover_bytes=cov_bytes or existing_cover,
        )
        if on_log:
            on_log(f"✅ {len(ch_tuples)} Kapitel über Browser-Extension geladen.")
        return out_epub, cov_bytes, f"{len(ch_tuples)} Kapitel"

    if source_url and not _is_native_fff_url(source_url) and browser_fetch_fn:
        return _do_browser_update()

    try:
        if cancel_event and cancel_event.is_set():
            raise JobCancelledError("Vom Nutzer gestoppt.")
        if force_full_refresh and source_url:
            if on_log:
                on_log("Lade alle Kapitel vollständig neu (inkl. Bilder & Spoiler)…")
            updated = download_with_fanficfare(source_url, tmp_dir, on_log=on_log, on_progress=on_progress, cancel_event=cancel_event)
            fff_cov = _extract_epub_cover_bytes(updated)
            return updated, fff_cov, "full_refresh"
        if on_log:
            on_log("Aktualisiere bestehende EPUB per FanFicFare (-u)...")
        updated = update_epub_with_fanficfare(epub_path, tmp_dir, source_url=source_url, on_log=on_log, on_progress=on_progress, cancel_event=cancel_event)
        fff_cov = _extract_epub_cover_bytes(updated)
        return updated, fff_cov, "updated"
    except JobCancelledError:
        raise
    except Exception as fff_err:
        if source_url and browser_fetch_fn:
            if on_log:
                on_log(f"⚠ FanFicFare blockiert/nicht unterstützt ({fff_err}) — wechsle automatisch auf Browser-Extension…")
            return _do_browser_update()
        raise


def start_update_book_job(
    book_id: int,
    epub_path: Path,
    lib_path: Path,
    source_url: str = "",
    book_title: str = "",
    library_mode: str = "calibre",
    browser_fetch_fn=None,
    before_replace_fn=None,
    force_full_refresh: bool = False,
) -> str:
    job_id = str(uuid.uuid4())[:8]
    cancel_ev = threading.Event()
    job = {
        "id": job_id,
        "status": "running",
        "cancelled": False,
        "total": 1,
        "completed": 0,
        "subDone": 0,
        "subTotal": 0,
        "subLabel": "",
        "currentTitle": book_title or epub_path.stem,
        "logs": [f"Prüfe auf neue Kapitel für „{book_title or epub_path.stem}“..."],
        "addedBookIds": [],
        "updatedBookIds": [],
        "errors": [],
    }
    with JOBS_LOCK:
        JOBS[job_id] = job
        JOB_CANCEL_EVENTS[job_id] = cancel_ev

    def log(msg: str):
        with JOBS_LOCK:
            job["logs"].append(msg)
            if len(job["logs"]) > 200:
                job["logs"] = job["logs"][-200:]

    def set_sub(done_n: int, total_n: int, lbl: str):
        with JOBS_LOCK:
            job["subDone"] = int(done_n)
            job["subTotal"] = int(total_n)
            job["subLabel"] = str(lbl or "")

    def worker():
        tmp_root = Path(tempfile.mkdtemp(prefix="inkvault_update_"))
        try:
            updated_epub, new_cover_bytes, note = _update_single_book_with_fallback(
                epub_path=epub_path,
                tmp_dir=tmp_root,
                source_url=source_url,
                book_title=book_title,
                on_log=log,
                on_progress=set_sub,
                browser_fetch_fn=browser_fetch_fn,
                cancel_event=cancel_ev,
                force_full_refresh=force_full_refresh,
            )
            if updated_epub is not None:
                if before_replace_fn:
                    try:
                        before_replace_fn(book_id)
                    except Exception:
                        pass
                if library_mode == "standalone":
                    log("Ersetze EPUB in-place in der eigenständigen InkVault-Bibliothek...")
                    import_epub_into_standalone(updated_epub, lib_path, replace_book_id=book_id)
                else:
                    log("Ersetze EPUB in-place in Calibre (Leseposition bleibt erhalten)...")
                    import_epub_into_calibre(updated_epub, lib_path, replace_book_id=book_id)
            if before_replace_fn and new_cover_bytes:
                try:
                    before_replace_fn(book_id)
                except Exception:
                    pass
            cov_updated = _update_book_cover_in_library(book_id, epub_path, lib_path, library_mode, new_cover_bytes)
            with JOBS_LOCK:
                job["updatedBookIds"].append(book_id)
                job["completed"] = 1
                job["status"] = "done"
            if updated_epub is None and cov_updated:
                log("Fertig! Keine neuen Kapitel — Cover wurde erfolgreich aktualisiert.")
            elif updated_epub is None:
                log("Fertig! Bereits auf dem neuesten Stand (keine neuen Kapitel, Cover aktuell).")
            elif note == "cover_only":
                log("Fertig! Cover wurde erfolgreich aktualisiert.")
            else:
                log("Fertig! Bestehende EPUB erfolgreich aktualisiert.")
        except JobCancelledError:
            with JOBS_LOCK:
                job["cancelled"] = True
                job["status"] = "cancelled"
            log("⏹ Vorgang abgebrochen.")
        except Exception as e:
            with JOBS_LOCK:
                job["errors"].append(str(e))
                job["completed"] = 1
                job["status"] = "error"
            log(f"FEHLER beim Update: {e}")
        finally:
            shutil.rmtree(tmp_root, ignore_errors=True)

    t = threading.Thread(target=worker, daemon=True)
    t.start()
    return job_id


def get_job(job_id: str) -> dict[str, Any] | None:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        return dict(job) if job else None


def start_update_all_job(
    targets: list[dict[str, Any]],
    lib_path: Path,
    library_mode: str = "calibre",
    browser_fetch_fn=None,
    before_replace_fn=None,
    force_full_refresh: bool = False,
) -> str:
    job_id = str(uuid.uuid4())[:8]
    cancel_ev = threading.Event()
    job = {
        "id": job_id,
        "status": "running",
        "cancelled": False,
        "total": len(targets),
        "completed": 0,
        "subDone": 0,
        "subTotal": 0,
        "subLabel": "",
        "currentTitle": "",
        "logs": [f"Prüfe {len(targets)} Story(s) auf neue Kapitel..."],
        "addedBookIds": [],
        "updatedBookIds": [],
        "errors": [],
    }
    with JOBS_LOCK:
        JOBS[job_id] = job
        JOB_CANCEL_EVENTS[job_id] = cancel_ev

    def log(msg: str):
        with JOBS_LOCK:
            job["logs"].append(msg)
            if len(job["logs"]) > 200:
                job["logs"] = job["logs"][-200:]

    def set_sub(done_n: int, total_n: int, lbl: str):
        with JOBS_LOCK:
            job["subDone"] = int(done_n)
            job["subTotal"] = int(total_n)
            job["subLabel"] = str(lbl or "")

    def worker():
        tmp_root = Path(tempfile.mkdtemp(prefix="inkvault_upall_"))
        try:
            for idx, t in enumerate(targets, start=1):
                if cancel_ev.is_set():
                    with JOBS_LOCK:
                        job["cancelled"] = True
                        job["status"] = "cancelled"
                    log("⏹ Vorgang abgebrochen.")
                    return
                bid = int(t["bookId"])
                title = t.get("title") or f"Buch #{bid}"
                src_url = t.get("sourceUrl") or ""
                epub_path = Path(t["epubPath"])
                with JOBS_LOCK:
                    job["currentTitle"] = title
                    job["subDone"] = 0
                    job["subTotal"] = 0
                    job["subLabel"] = "Prüfe…"
                log(f"[{idx}/{len(targets)}] Prüfe „{title}“...")
                try:
                    item_dir = tmp_root / f"item_{idx}"
                    item_dir.mkdir(parents=True, exist_ok=True)
                    updated_epub, new_cover_bytes, note = _update_single_book_with_fallback(
                        epub_path=epub_path,
                        tmp_dir=item_dir,
                        source_url=src_url,
                        book_title=title,
                        on_log=log,
                        on_progress=set_sub,
                        browser_fetch_fn=browser_fetch_fn,
                        cancel_event=cancel_ev,
                        force_full_refresh=force_full_refresh,
                    )
                    if updated_epub is not None:
                        if before_replace_fn:
                            try:
                                before_replace_fn(bid)
                            except Exception:
                                pass
                        if library_mode == "standalone":
                            import_epub_into_standalone(updated_epub, lib_path, replace_book_id=bid)
                        else:
                            import_epub_into_calibre(updated_epub, lib_path, replace_book_id=bid)
                    if before_replace_fn and new_cover_bytes:
                        try:
                            before_replace_fn(bid)
                        except Exception:
                            pass
                    cov_updated = _update_book_cover_in_library(bid, epub_path, lib_path, library_mode, new_cover_bytes)
                    with JOBS_LOCK:
                        job["updatedBookIds"].append(bid)
                    if updated_epub is None and cov_updated:
                        log(f"[{idx}/{len(targets)}] ✅ „{title}“ — keine neuen Kapitel, Cover aktualisiert.")
                    elif updated_epub is None:
                        log(f"[{idx}/{len(targets)}] ✓ „{title}“ ist bereits aktuell.")
                    elif note == "cover_only":
                        log(f"[{idx}/{len(targets)}] ✅ „{title}“ — Cover aktualisiert.")
                    else:
                        log(f"[{idx}/{len(targets)}] ✅ „{title}“ aktualisiert ({note}).")
                except JobCancelledError:
                    with JOBS_LOCK:
                        job["cancelled"] = True
                        job["status"] = "cancelled"
                    log("⏹ Vorgang abgebrochen.")
                    return
                except Exception as e:
                    err_msg = f"{title}: {e}"
                    log(f"[{idx}/{len(targets)}] Fehler: {e}")
                    with JOBS_LOCK:
                        job["errors"].append(err_msg)
                finally:
                    with JOBS_LOCK:
                        job["completed"] = idx

            with JOBS_LOCK:
                ok_cnt = len(job["updatedBookIds"])
                job["status"] = "done" if not job["errors"] else ("partial" if ok_cnt else "error")
        finally:
            shutil.rmtree(tmp_root, ignore_errors=True)

    threading.Thread(target=worker, daemon=True).start()
    return job_id


SUPPORTED_LOCAL_EXTS = {".epub", ".fb2", ".txt", ".html", ".htm", ".md", ".pdf", ".mobi", ".azw3"}


def _extract_basic_meta(file_path: Path) -> tuple[str, str, bytes | None]:
    """Extract (title, author, cover_bytes) for EPUB, FB2, HTML, PDF, TXT, MD."""
    ext = file_path.suffix.lower()
    title = file_path.stem.replace("_", " ").strip()
    author = "Unbekannt"
    cover_bytes: bytes | None = None

    try:
        if ext == ".epub":
            t, a, c = _extract_epub_meta(file_path)
            return t or title, a or author, c
        if ext == ".fb2":
            import base64
            import xml.etree.ElementTree as ET

            root = ET.fromstring(file_path.read_bytes())
            for elem in root.iter():
                tag = elem.tag.split("}", 1)[-1]
                if tag == "book-title" and elem.text and elem.text.strip():
                    title = elem.text.strip()
                elif tag == "author":
                    parts = [
                        (sub.text or "").strip()
                        for sub in elem
                        if sub.tag.split("}", 1)[-1] in ("first-name", "middle-name", "last-name")
                        and (sub.text or "").strip()
                    ]
                    if parts:
                        author = " ".join(parts)
                elif tag == "binary" and cover_bytes is None and elem.text:
                    ctype = (elem.attrib.get("content-type") or "").lower()
                    if "image" in ctype:
                        try:
                            cover_bytes = base64.b64decode(elem.text.strip())
                        except Exception:
                            pass
        elif ext in (".html", ".htm"):
            soup = BeautifulSoup(file_path.read_text(encoding="utf-8", errors="replace"), "lxml")
            if soup.title and soup.title.get_text(strip=True):
                title = soup.title.get_text(strip=True)
            else:
                h1 = soup.find("h1")
                if h1 and h1.get_text(strip=True):
                    title = h1.get_text(strip=True)
            meta_a = soup.find("meta", attrs={"name": re.compile(r"author", re.I)})
            if meta_a and meta_a.get("content"):
                author = meta_a["content"].strip()
        elif ext == ".md":
            for line in file_path.read_text(encoding="utf-8", errors="replace").splitlines()[:30]:
                if line.startswith("# "):
                    title = line[2:].strip()
                    break
        elif ext == ".pdf":
            from pypdf import PdfReader

            pr = PdfReader(str(file_path))
            if pr.metadata:
                if pr.metadata.title and str(pr.metadata.title).strip():
                    title = str(pr.metadata.title).strip()
                if pr.metadata.author and str(pr.metadata.author).strip():
                    author = str(pr.metadata.author).strip()
            if pr.pages:
                try:
                    for p_img in pr.pages[0].images:
                        if getattr(p_img, "data", None) and len(p_img.data) > 2000:
                            cover_bytes = p_img.data
                            break
                except Exception:
                    pass
    except Exception:
        pass
    return title, author, cover_bytes


def import_local_file(
    src_path: Path,
    lib_path: Path,
    library_mode: str = "calibre",
    title_override: str = "",
    author_override: str = "",
) -> dict[str, Any]:
    """Import a local ebook file (EPUB, FB2, TXT, HTML, MD, PDF, MOBI, AZW3) into Calibre or Standalone."""
    src_path = Path(src_path)
    if not src_path.exists():
        raise FileNotFoundError(f"Datei nicht gefunden: {src_path}")
    ext = src_path.suffix.lower()
    if ext not in SUPPORTED_LOCAL_EXTS:
        raise ValueError(f"Format {ext} wird nicht unterstützt.")

    tmp_dir: Path | None = None
    work_file = src_path
    try:
        # Convert Kindle MOBI/AZW3 to EPUB via Calibre ebook-convert
        if ext in (".mobi", ".azw3"):
            conv = find_ebook_convert()
            tmp_dir = Path(tempfile.mkdtemp(prefix="inkvault_conv_"))
            out_epub = tmp_dir / f"{src_path.stem}.epub"
            res = subprocess.run(
                [conv, str(src_path), str(out_epub)],
                capture_output=True,
                text=True,
                timeout=180,
                creationflags=NO_WINDOW,
            )
            if res.returncode != 0 or not out_epub.exists():
                raise RuntimeError(f"Konvertierung fehlgeschlagen: {(res.stderr or res.stdout).strip()[:300]}")
            work_file = out_epub
            ext = ".epub"

        detected_series = ""
        detected_series_index: int | None = None

        # Convert HTML/HTM into clean multi-chapter EPUB (especially AO3 HTML downloads, and prevents Calibre storing as invisible ZIP!)
        if ext in (".html", ".htm"):
            tmp_dir = tmp_dir or Path(tempfile.mkdtemp(prefix="inkvault_html_"))
            raw_html = src_path.read_text(encoding="utf-8", errors="replace")
            if is_ao3_download_html(raw_html):
                h_title, h_author, h_chs = parse_ao3_download_html(
                    raw_html,
                    fallback_title=title_override or src_path.stem,
                    fallback_author=author_override or "AO3",
                )
                detected_series, detected_series_index = extract_ao3_series_from_html(raw_html)
            else:
                h_title, h_body = extract_clean_article_html(raw_html, src_path.name)
                h_title = title_override or h_title or src_path.stem
                h_author = author_override or "Unbekannt"
                h_chs = [(h_title, h_body)]
            if h_chs:
                out_epub = tmp_dir / f"{src_path.stem}.epub"
                build_epub_from_chapters(out_epub, title_override or h_title, author_override or h_author, h_chs)
                work_file = out_epub
                ext = ".epub"

        # If Markdown into Calibre, wrap cleanly into EPUB so Calibre indexes & displays it reliably
        if ext == ".md" and library_mode == "calibre":
            tmp_dir = tmp_dir or Path(tempfile.mkdtemp(prefix="inkvault_md_"))
            raw_md = src_path.read_text(encoding="utf-8", errors="replace")
            md_title = title_override or src_path.stem
            lines = raw_md.splitlines()
            html_parts = []
            for ln in lines:
                s = ln.strip()
                if s.startswith("### "):
                    html_parts.append(f"<h3>{html.escape(s[4:])}</h3>")
                elif s.startswith("## "):
                    html_parts.append(f"<h2>{html.escape(s[3:])}</h2>")
                elif s.startswith("# "):
                    if md_title == src_path.stem:
                        md_title = s[2:].strip()
                    html_parts.append(f"<h1>{html.escape(s[2:])}</h1>")
                elif s in ("---", "***", "___"):
                    html_parts.append("<hr/>")
                elif s:
                    html_parts.append(f"<p>{html.escape(s)}</p>")
            out_epub = tmp_dir / f"{src_path.stem}.epub"
            build_epub_from_chapters(out_epub, md_title, author_override or "Unbekannt", [(md_title, "\n".join(html_parts))])
            work_file = out_epub
            ext = ".epub"

        meta_title, meta_author, cover_bytes = _extract_basic_meta(work_file)
        final_title = (title_override or meta_title or work_file.stem).strip()
        final_author = (author_override or meta_author or "Unbekannt").strip()

        if library_mode == "standalone":
            lib_path.mkdir(parents=True, exist_ok=True)
            books_dir = lib_path / "books"
            covers_dir = lib_path / "covers"
            books_dir.mkdir(parents=True, exist_ok=True)
            covers_dir.mkdir(parents=True, exist_ok=True)
            db_file = lib_path / "inkvault_library.json"
            if db_file.exists():
                db = json.loads(db_file.read_text(encoding="utf-8"))
            else:
                db = {"next_id": 1, "books": []}

            new_id = int(db.get("next_id", 1))
            db["next_id"] = new_id + 1
            safe_stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", final_title)[:60].strip("_") or f"book_{new_id}"
            fname = f"{new_id}_{safe_stem}{ext}"
            dest = books_dir / fname
            shutil.copy2(work_file, dest)

            cover_name = ""
            if cover_bytes:
                cover_name = f"{new_id}_cover.jpg"
                (covers_dir / cover_name).write_bytes(cover_bytes)

            db["books"].append(
                {
                    "id": new_id,
                    "title": final_title,
                    "authors": final_author,
                    "series": detected_series,
                    "series_index": detected_series_index,
                    "file": fname,
                    "format": ext.lstrip(".").upper(),
                    "cover": cover_name,
                    "file_size": dest.stat().st_size,
                    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                }
            )
            db_file.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")
            return {"ok": True, "id": new_id, "title": final_title, "format": ext.lstrip(".").upper(), "series": detected_series, "series_index": detected_series_index}

        # Calibre mode
        bid = import_epub_into_calibre(
            work_file,
            lib_path,
            series_name=detected_series,
            series_index=detected_series_index,
            title_override=final_title if ext != ".epub" else title_override,
            author_override=final_author if ext != ".epub" else author_override,
        )
        return {"ok": True, "id": bid, "title": final_title, "format": ext.lstrip(".").upper(), "series": detected_series, "series_index": detected_series_index}
    finally:
        if tmp_dir and tmp_dir.exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)
