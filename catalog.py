import html
import re
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup

CATALOG_UA = "InkVault/1.8.0 (AMOLED E-Book Reader)"
DANGEROUS_EXTS = (".exe", ".bat", ".cmd", ".ps1", ".vbs", ".vbe", ".dll", ".scr", ".msi", ".com", ".pif", ".sh", ".jar", ".app")
MAX_EPUB_FILES = 3000
MAX_EPUB_UNCOMPRESSED = 250 * 1024 * 1024  # 250 MB


def _get(url: str, timeout: int = 12) -> requests.Response:
    return requests.get(
        url,
        headers={"User-Agent": CATALOG_UA, "Accept-Language": "de,en;q=0.9"},
        timeout=timeout,
        allow_redirects=True,
    )


def search_gutenberg(query: str, page: int = 1, limit: int = 24) -> dict[str, Any]:
    q = (query or "").strip()
    start_idx = max(1, (max(1, int(page)) - 1) * limit + 1)
    if q:
        url = f"https://www.gutenberg.org/ebooks/search.opds/?query={urllib.parse.quote(q)}&start_index={start_idx}"
    else:
        url = f"https://www.gutenberg.org/ebooks/search.opds/?sort_order=downloads&start_index={start_idx}"
    r = _get(url, timeout=12)
    r.raise_for_status()
    root = ET.fromstring(r.content)
    ns = {"a": "http://www.w3.org/2005/Atom"}
    results: list[dict[str, Any]] = []
    has_next = any((l.attrib.get("rel") or "").lower() == "next" for l in root.findall("a:link", ns))
    for entry in root.findall("a:entry", ns):
        entry_id = entry.findtext("a:id", "", ns) or ""
        m = re.search(r"/ebooks/(\d+)", entry_id)
        if not m:
            for lnk in entry.findall("a:link", ns):
                hm = re.search(r"/ebooks/(\d+)", lnk.attrib.get("href", ""))
                if hm:
                    m = hm
                    break
        if not m:
            continue
        gid = m.group(1)
        title = (entry.findtext("a:title", "", ns) or "").strip()
        if not title:
            continue
        author = (entry.findtext("a:content", "", ns) or "").strip()
        auth_el = entry.find("a:author/a:name", ns)
        if auth_el is not None and auth_el.text:
            author = auth_el.text.strip()
        results.append(
            {
                "id": f"gut_{gid}",
                "source": "gutenberg",
                "sourceLabel": "Project Gutenberg",
                "title": title,
                "author": author or "Project Gutenberg",
                "coverUrl": f"https://www.gutenberg.org/cache/epub/{gid}/pg{gid}.cover.medium.jpg",
                "downloadUrl": f"https://www.gutenberg.org/ebooks/{gid}.epub3.images",
                "fallbackUrl": f"https://www.gutenberg.org/ebooks/{gid}.epub.images",
                "infoUrl": f"https://www.gutenberg.org/ebooks/{gid}",
                "badge": "EPUB · Gratis",
            }
        )
        if len(results) >= limit:
            break
    return {"items": results, "hasMore": has_next or len(results) >= limit}


def search_standard_ebooks(query: str, page: int = 1, limit: int = 24) -> dict[str, Any]:
    q = (query or "").strip()
    p = max(1, int(page))
    if q:
        url = f"https://standardebooks.org/ebooks?query={urllib.parse.quote(q)}&page={p}"
    else:
        url = f"https://standardebooks.org/ebooks?sort=newest&page={p}"
    r = _get(url, timeout=12)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "lxml")
    results: list[dict[str, Any]] = []
    for li in soup.select("ol.ebooks-list > li"):
        title_a = li.select_one("p a[href*='/ebooks/'], a[property='schema:url']")
        if not title_a:
            continue
        href = title_a.get("href", "")
        page_url = urllib.parse.urljoin("https://standardebooks.org", href)
        title = title_a.get_text(" ", strip=True)
        auth_el = li.select_one("p.author a, [property='schema:author']")
        author = auth_el.get_text(" ", strip=True) if auth_el else "Standard Ebooks"
        img = li.select_one("img")
        cover_url = urllib.parse.urljoin("https://standardebooks.org", img["src"]) if (img and img.get("src")) else ""
        slug_parts = [pt for pt in href.strip("/").split("/") if pt and pt != "ebooks"]
        dl_url = f"{page_url.rstrip('/')}/downloads/{'_'.join(slug_parts)}.epub" if slug_parts else page_url
        results.append(
            {
                "id": f"se_{'_'.join(slug_parts)}",
                "source": "standard_ebooks",
                "sourceLabel": "Standard Ebooks",
                "title": title,
                "author": author,
                "coverUrl": cover_url,
                "downloadUrl": dl_url,
                "fallbackUrl": page_url,
                "infoUrl": page_url,
                "badge": "EPUB · Kuratiert",
            }
        )
        if len(results) >= limit:
            break
    has_next = bool(soup.select_one("a[rel='next']"))
    return {"items": results, "hasMore": has_next}


def search_archive_org(query: str, page: int = 1, limit: int = 24) -> dict[str, Any]:
    q = (query or "").strip()
    p = max(1, int(page))
    if not q:
        search_q = "mediatype:texts AND format:EPUB AND subject:(fiction OR fantasy OR science fiction)"
    else:
        safe_q = re.sub(r"[\"()]+", " ", q).strip()
        search_q = f"mediatype:texts AND format:EPUB AND ({safe_q})"
    url = (
        "https://archive.org/advancedsearch.php?"
        + urllib.parse.urlencode(
            {
                "q": search_q,
                "fl[]": ["identifier", "title", "creator", "language"],
                "sort[]": "downloads desc",
                "rows": str(limit),
                "page": str(p),
                "output": "json",
            },
            doseq=True,
        )
    )
    r = _get(url, timeout=14)
    r.raise_for_status()
    resp_obj = r.json().get("response") or {}
    docs = resp_obj.get("docs") or []
    num_found = int(resp_obj.get("numFound") or 0)
    results: list[dict[str, Any]] = []
    for d in docs:
        ident = str(d.get("identifier") or "").strip()
        if not ident:
            continue
        title = d.get("title")
        if isinstance(title, list):
            title = title[0] if title else ident
        creator = d.get("creator")
        if isinstance(creator, list):
            creator = ", ".join(str(x) for x in creator[:2])
        results.append(
            {
                "id": f"ia_{ident}",
                "source": "archive_org",
                "sourceLabel": "Internet Archive",
                "identifier": ident,
                "title": str(title or ident).strip(),
                "author": str(creator or "Internet Archive").strip(),
                "coverUrl": f"https://archive.org/services/img/{urllib.parse.quote(ident)}",
                "downloadUrl": f"archive://{ident}",
                "infoUrl": f"https://archive.org/details/{urllib.parse.quote(ident)}",
                "badge": "EPUB · Archive",
                "expandable": True,
            }
        )
    return {"items": results, "hasMore": (p * limit) < num_found and len(results) > 0}


def list_archive_epubs(identifier: str) -> list[dict[str, Any]]:
    """List every individual .epub file inside an Internet Archive item/collection."""
    ident = (identifier or "").strip()
    if not ident:
        return []
    r = _get(f"https://archive.org/metadata/{urllib.parse.quote(ident)}", timeout=14)
    r.raise_for_status()
    meta = r.json()
    default_author = (meta.get("metadata") or {}).get("creator") or "Internet Archive"
    if isinstance(default_author, list):
        default_author = ", ".join(str(x) for x in default_author[:2])
    files = meta.get("files") or []
    epubs: list[dict[str, Any]] = []
    for f in files:
        name = str(f.get("name") or "")
        if not name.lower().endswith(".epub"):
            continue
        clean_title = Path(name).stem.replace("_", " ").replace("-", " ").strip()
        clean_title = re.sub(r"\s+", " ", clean_title)
        size = int(f.get("size") or 0)
        epubs.append(
            {
                "name": name,
                "title": clean_title or name,
                "author": str(default_author),
                "size": size,
                "downloadUrl": f"https://archive.org/download/{urllib.parse.quote(ident)}/{urllib.parse.quote(name)}",
            }
        )
    epubs.sort(key=lambda x: x["title"].lower())
    return epubs


def search_opds_feed(feed_url: str, query: str = "", limit: int = 25) -> list[dict[str, Any]]:
    url = (feed_url or "").strip()
    if not url:
        return []
    if query and "{searchTerms}" in url:
        url = url.replace("{searchTerms}", urllib.parse.quote(query))
    r = _get(url, timeout=14)
    r.raise_for_status()
    root = ET.fromstring(r.content)
    ns = {"a": "http://www.w3.org/2005/Atom"}
    q_low = (query or "").strip().lower()
    results: list[dict[str, Any]] = []
    for idx, entry in enumerate(root.findall("a:entry", ns)):
        title = (entry.findtext("a:title", "", ns) or "").strip()
        auth_el = entry.find("a:author/a:name", ns)
        author = (auth_el.text or "").strip() if auth_el is not None else "OPDS"
        if q_low and "{searchTerms}" not in feed_url:
            if q_low not in title.lower() and q_low not in author.lower():
                continue
        epub_href = ""
        cover_href = ""
        for lnk in entry.findall("a:link", ns):
            ltype = (lnk.attrib.get("type") or "").lower()
            lrel = (lnk.attrib.get("rel") or "").lower()
            href = lnk.attrib.get("href") or ""
            if not href:
                continue
            abs_href = urllib.parse.urljoin(url, href)
            if "epub" in ltype and not epub_href:
                epub_href = abs_href
            elif ("image" in ltype or "image" in lrel) and not cover_href:
                cover_href = abs_href
        if not epub_href:
            continue
        results.append(
            {
                "id": f"opds_{idx}_{abs(hash(epub_href)) % 100000}",
                "source": "opds",
                "sourceLabel": urllib.parse.urlparse(url).hostname or "OPDS",
                "title": title or "OPDS Buch",
                "author": author or "Unbekannt",
                "coverUrl": cover_href,
                "downloadUrl": epub_href,
                "infoUrl": url,
                "badge": "EPUB · OPDS",
            }
        )
        if len(results) >= limit:
            break
    return results


def sanitize_and_verify_epub(epub_path: Path) -> dict[str, Any]:
    """
    Security & Malware check for downloaded EPUB files:
    - Verifies valid ZIP archive
    - Blocks ZIP-bombs (max file count & max uncompressed size)
    - Blocks path traversal (../)
    - Blocks embedded executable/script files (.exe, .bat, .ps1, .dll, etc.)
    - Strips <script> tags, on*= event handlers & javascript: URIs from HTML/XHTML/SVG
    """
    if not epub_path.exists() or epub_path.stat().st_size < 200:
        raise ValueError("Heruntergeladene Datei ist leer oder ungültig.")

    if not zipfile.is_zipfile(epub_path):
        raise ValueError("Sicherheitscheck fehlgeschlagen: Datei ist keine gültige EPUB/ZIP-Datei.")

    stripped_scripts = 0
    total_uncompressed = 0
    clean_tmp = epub_path.with_suffix(".clean.epub")

    with zipfile.ZipFile(epub_path, "r") as zin:
        infos = zin.infolist()
        if len(infos) > MAX_EPUB_FILES:
            raise ValueError(f"Sicherheitscheck: Zu viele Dateien im Archiv ({len(infos)} > {MAX_EPUB_FILES}).")

        for info in infos:
            fname = info.filename.replace("\\", "/")
            if fname.startswith("/") or ".." in fname.split("/"):
                raise ValueError(f"Sicherheitscheck: Ungültiger Pfad im Archiv ({fname}).")
            if fname.lower().endswith(DANGEROUS_EXTS):
                raise ValueError(f"Sicherheitscheck: Verdächtige Datei im Archiv blockiert ({fname}).")
            total_uncompressed += max(0, int(info.file_size))
            if total_uncompressed > MAX_EPUB_UNCOMPRESSED:
                raise ValueError("Sicherheitscheck: EPUB überschreitet das maximale Größenlimit (ZIP-Bomb-Schutz).")

        with zipfile.ZipFile(clean_tmp, "w", compression=zipfile.ZIP_DEFLATED) as zout:
            for info in infos:
                data = zin.read(info.filename)
                low = info.filename.lower()
                if low.endswith((".xhtml", ".html", ".htm", ".svg")):
                    try:
                        txt = data.decode("utf-8", errors="replace")
                        cleaned = re.sub(r"<script\b[^>]*>[\s\S]*?</script>", "", txt, flags=re.I)
                        cleaned = re.sub(r"\s+on[a-z]+\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+)", "", cleaned, flags=re.I)
                        cleaned = re.sub(r"javascript\s*:", "blocked:", cleaned, flags=re.I)
                        if cleaned != txt:
                            stripped_scripts += 1
                            data = cleaned.encode("utf-8")
                    except Exception:
                        pass
                if info.filename == "mimetype":
                    zout.writestr(info, data, compress_type=zipfile.ZIP_STORED)
                else:
                    zout.writestr(info, data)

    clean_tmp.replace(epub_path)
    return {
        "safe": True,
        "filesChecked": len(infos),
        "uncompressedBytes": total_uncompressed,
        "strippedScripts": stripped_scripts,
    }


def download_and_verify_catalog_epub(
    download_url: str,
    out_dir: Path,
    fallback_url: str = "",
    title: str = "book",
) -> tuple[Path, dict[str, Any]]:
    real_url = (download_url or "").strip()

    # Resolve Internet Archive identifier -> actual .epub file URL
    if real_url.startswith("archive://"):
        ident = real_url.replace("archive://", "", 1).strip()
        meta_r = _get(f"https://archive.org/metadata/{urllib.parse.quote(ident)}", timeout=14)
        meta_r.raise_for_status()
        files = meta_r.json().get("files") or []
        epub_f = next((f for f in files if str(f.get("name", "")).lower().endswith(".epub")), None)
        if not epub_f:
            raise RuntimeError("Für diesen Internet-Archive-Eintrag ist keine freie EPUB-Datei verfügbar (evtl. nur Ausleihe).")
        real_url = f"https://archive.org/download/{urllib.parse.quote(ident)}/{urllib.parse.quote(epub_f['name'])}"

    safe_stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", title or "book")[:50].strip("_") or "book"
    dest = out_dir / f"{safe_stem}.epub"

    def _download(u: str) -> bool:
        r = _get(u, timeout=45)
        if not r.ok or len(r.content) < 500:
            return False
        # Verify ZIP magic bytes (PK..)
        if not r.content[:2] == b"PK":
            return False
        dest.write_bytes(r.content)
        return True

    ok = _download(real_url)
    if not ok and fallback_url:
        # For Standard Ebooks fallback page, extract actual .epub link if direct slug differed
        if "standardebooks.org" in fallback_url and not fallback_url.endswith(".epub"):
            pr = _get(fallback_url, timeout=14)
            if pr.ok:
                ps = BeautifulSoup(pr.text, "lxml")
                a = ps.select_one("a[href$='.epub']")
                if a and a.get("href"):
                    ok = _download(urllib.parse.urljoin("https://standardebooks.org", a["href"]))
        else:
            ok = _download(fallback_url)

    if not ok:
        raise RuntimeError("EPUB konnte von dieser Quelle nicht heruntergeladen werden.")

    report = sanitize_and_verify_epub(dest)
    return dest, report
