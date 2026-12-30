import html
import json
import mimetypes
import os
import posixpath
import re
import shutil
import sqlite3
import sys
import threading
import time
import urllib.parse
import uuid
import xml.etree.ElementTree as ET
import zipfile
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import catalog
import importer
import sync_server

# Support both normal Python execution and PyInstaller frozen bundle
if getattr(sys, "frozen", False):
    RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
else:
    RESOURCE_DIR = Path(__file__).resolve().parent


def _get_appdata_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", str(Path.home())))
        return base / "InkVault"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "InkVault"
    return Path.home() / ".config" / "InkVault"


APPDATA_DIR = _get_appdata_dir()
APPDATA_DIR.mkdir(parents=True, exist_ok=True)
STATE_FILE = APPDATA_DIR / "state.json"
EXT_LOG_FILE = APPDATA_DIR / "extension_last_run.log"
EXT_LOG_LOCK = threading.Lock()
LEGACY_STATE_FILE = Path.home() / ".gemini" / "antigravity" / "scratch" / "calibre-webnovel-reader" / "reader_state.json"

UI_FILE = RESOURCE_DIR / "ui.html"
ICON_PNG = RESOURCE_DIR / "assets" / "icon256.png"
MOBILE_DIR = RESOURCE_DIR / "mobile"
DEFAULT_LIBRARY = Path.home() / "Calibre-Bibliothek"
DEFAULT_STANDALONE_LIBRARY = Path.home() / "Documents" / "InkVault-Bibliothek"
DEFAULT_PORT = 8765
APP_VERSION = "2.4.1"
GITHUB_REPO = "TobiZone/InkVault"

SUPPORTED_FORMATS = ("EPUB", "FB2", "HTML", "HTM", "MD", "TXT", "PDF")
FORMAT_PRIORITY = {fmt: idx for idx, fmt in enumerate(SUPPORTED_FORMATS)}

UPDATE_STATE_LOCK = threading.Lock()
UPDATE_STATE: dict[str, Any] = {"status": "idle", "percent": 0, "message": "", "error": ""}

EXT_TASKS_LOCK = threading.Lock()
EXT_TASKS: dict[str, dict[str, Any]] = {}


def run_browser_extension_book_fetch(
    source_url: str,
    on_log=None,
    on_progress=None,
    port: int = DEFAULT_PORT,
    existing_count: int = 0,
    existing_titles: list[str] | None = None,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    """Opens 1 temporary /ext-bridge tab in the user's browser (safe for saved tabs!) so the extension updates a book."""
    import webbrowser

    if cancel_event and cancel_event.is_set():
        raise importer.JobCancelledError("Vom Nutzer gestoppt.")

    tid = str(uuid.uuid4())[:10]
    ev = threading.Event()
    with EXT_TASKS_LOCK:
        # Clean up stale finished/cancelled tasks older than 10 minutes
        now_ts = time.time()
        for old_k in [k for k, v in EXT_TASKS.items() if now_ts - float(v.get("createdAt") or 0) > 600]:
            EXT_TASKS.pop(old_k, None)
        EXT_TASKS[tid] = {
            "id": tid,
            "action": "update_book",
            "urls": [source_url],
            "existingCount": int(existing_count or 0),
            "existingTitles": list(existing_titles or []),
            "cancelled": False,
            "status": "waiting",
            "progress": 5,
            "message": "Öffne Browser-Extension…",
            "event": ev,
            "browserBook": None,
            "error": "",
            "createdAt": time.time(),
        }

    try:
        webbrowser.open(f"http://127.0.0.1:{port}/ext-bridge?scanId={tid}")
    except Exception as e:
        raise RuntimeError(f"Browser konnte nicht geöffnet werden: {e}")

    deadline = time.time() + 420  # up to 7 min for very large webnovels
    last_msg = ""
    while time.time() < deadline:
        if cancel_event and cancel_event.is_set():
            with EXT_TASKS_LOCK:
                t = EXT_TASKS.get(tid)
                if t:
                    t["cancelled"] = True
                    t["status"] = "cancelled"
                    t["message"] = "⏹ Vorgang gestoppt — schließe Browser-Tabs…"
            bring_app_to_front()
            raise importer.JobCancelledError("Vom Nutzer gestoppt.")
        if ev.wait(timeout=0.25):
            break
        with EXT_TASKS_LOCK:
            t = EXT_TASKS.get(tid) or {}
            msg = str(t.get("message") or "")
            prog = int(t.get("progress") or 0)
            is_canc = bool(t.get("cancelled"))
        if is_canc:
            bring_app_to_front()
            raise importer.JobCancelledError("Vom Nutzer gestoppt.")
        if msg and msg != last_msg:
            last_msg = msg
            if on_log:
                on_log(f"↳ {msg}")
        if on_progress and prog > 0:
            on_progress(prog, 100, msg)

    with EXT_TASKS_LOCK:
        task = EXT_TASKS.get(tid) or {}
        if not task.get("cancelled"):
            EXT_TASKS.pop(tid, None)

    if task.get("cancelled") or (cancel_event and cancel_event.is_set()):
        raise importer.JobCancelledError("Vom Nutzer gestoppt.")
    if not ev.is_set():
        raise RuntimeError("Zeitüberschreitung beim Warten auf die Browser-Extension (ist die InkVault-Extension im Standard-Browser installiert & aktiviert?).")
    if task.get("error"):
        raise RuntimeError(str(task["error"]))
    book = task.get("browserBook")
    if not book or (not book.get("chapters") and not book.get("incremental")):
        raise RuntimeError("Browser-Extension hat keine Kapitel zurückgeliefert.")
    return book


def run_browser_extension_session_fetch(
    source_url: str,
    action: str = "fetch_url",
    on_log=None,
    on_progress=None,
    port: int = DEFAULT_PORT,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    """Wake the browser extension Service Worker (CORS-free, real login cookies) for any login-protected URL."""
    import webbrowser

    if cancel_event and cancel_event.is_set():
        raise importer.JobCancelledError("Vom Nutzer gestoppt.")

    tid = str(uuid.uuid4())[:10]
    ev = threading.Event()
    with EXT_TASKS_LOCK:
        now_ts = time.time()
        for old_k in [k for k, v in EXT_TASKS.items() if now_ts - float(v.get("createdAt") or 0) > 600]:
            EXT_TASKS.pop(old_k, None)
        EXT_TASKS[tid] = {
            "id": tid,
            "action": action,
            "urls": [source_url],
            "cancelled": False,
            "status": "waiting",
            "progress": 10,
            "message": "Verbinde mit Browser-Session…",
            "event": ev,
            "result": None,
            "error": "",
            "createdAt": time.time(),
        }

    try:
        webbrowser.open(f"http://127.0.0.1:{port}/ext-bridge?scanId={tid}")
    except Exception as e:
        raise RuntimeError(f"Browser konnte nicht geöffnet werden: {e}")

    deadline = time.time() + 90
    last_msg = ""
    while time.time() < deadline:
        if cancel_event and cancel_event.is_set():
            with EXT_TASKS_LOCK:
                t = EXT_TASKS.get(tid)
                if t:
                    t["cancelled"] = True
                    t["status"] = "cancelled"
            bring_app_to_front()
            raise importer.JobCancelledError("Vom Nutzer gestoppt.")
        if ev.wait(timeout=0.25):
            break
        with EXT_TASKS_LOCK:
            t = EXT_TASKS.get(tid) or {}
            msg = str(t.get("message") or "")
            prog = int(t.get("progress") or 0)
            is_canc = bool(t.get("cancelled"))
        if is_canc:
            bring_app_to_front()
            raise importer.JobCancelledError("Vom Nutzer gestoppt.")
        if msg and msg != last_msg:
            last_msg = msg
            if on_log:
                on_log(f"  ↳ {msg}")
        if on_progress and prog > 0:
            on_progress(prog, 100, msg)

    with EXT_TASKS_LOCK:
        task = EXT_TASKS.get(tid) or {}
        if not task.get("cancelled"):
            EXT_TASKS.pop(tid, None)

    bring_app_to_front()
    if task.get("cancelled") or (cancel_event and cancel_event.is_set()):
        raise importer.JobCancelledError("Vom Nutzer gestoppt.")
    if not ev.is_set():
        return {"error": "Browser-Extension hat nicht geantwortet (ist die InkVault-Extension im Browser aktiviert?)."}
    if task.get("error"):
        return {"error": str(task["error"]), "cookiesByDomain": (task.get("result") or {}).get("cookiesByDomain") or {}}
    return task.get("result") or {}


def _discover_new_sequels(
    targets: list[dict[str, Any]],
    tab_html_by_url: dict[str, str] | None = None,
    cookies_by_domain: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    books = list_books()
    with STATE_LOCK:
        src_map = dict(APP_STATE.get("source_urls", {}))
    existing_tids = set()
    existing_urls = set()
    existing_titles = {re.sub(r"\s+", " ", b["title"]).strip().lower() for b in books}
    for u in src_map.values():
        if not u:
            continue
        existing_urls.add(u.strip().rstrip("/").lower())
        tid = importer.extract_xenforo_thread_id(u)
        if tid:
            existing_tids.add(tid)

    found_sequels = []
    seen_new = set()
    for t in targets:
        u = str(t.get("url") or "").strip()
        if not u:
            continue
        try:
            scan_res = importer.scan_urls(
                [u],
                discover_related=True,
                cookies_by_domain=cookies_by_domain or {},
                tab_html_by_url=tab_html_by_url or {},
            )
            for it in scan_res.get("items") or []:
                iu = (it.get("url") or "").strip()
                if not iu or it.get("error"):
                    continue
                norm_iu = iu.rstrip("/").lower()
                tid = importer.extract_xenforo_thread_id(iu)
                norm_t = re.sub(r"\s+", " ", it.get("title") or "").strip().lower()
                if norm_iu in existing_urls or (tid and tid in existing_tids) or norm_t in existing_titles:
                    continue
                key = tid or norm_iu
                if key in seen_new:
                    continue
                seen_new.add(key)
                found_sequels.append(
                    {
                        "url": iu,
                        "title": it.get("title") or iu,
                        "author": it.get("author") or t.get("authors") or "",
                        "series": t.get("series") or scan_res.get("seriesName") or "",
                        "fromBookTitle": t.get("title") or "",
                        "platform": it.get("platform") or "",
                    }
                )
        except Exception:
            continue
    return found_sequels


def _parse_ver(v: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", str(v or ""))
    return tuple(int(x) for x in nums[:4]) if nums else (0,)


_UPDATE_CACHE: dict[str, Any] = {"tag": "", "info": None}


def check_github_update() -> dict[str, Any]:
    import requests as _req

    # Lightweight HEAD check on github.com/releases/latest avoids GitHub's 60/hr API rate-limit!
    try:
        hr = _req.head(
            f"https://github.com/{GITHUB_REPO}/releases/latest",
            timeout=5,
            allow_redirects=False,
            headers={"User-Agent": f"InkVault/{APP_VERSION}"},
        )
        loc = hr.headers.get("Location") or ""
        m = re.search(r"/releases/tag/v?([^/?#]+)", loc)
        if m:
            head_tag = m.group(1).strip()
            if _parse_ver(head_tag) <= _parse_ver(APP_VERSION):
                return {
                    "ok": True,
                    "currentVersion": APP_VERSION,
                    "latestVersion": head_tag or APP_VERSION,
                    "updateAvailable": False,
                    "releaseUrl": f"https://github.com/{GITHUB_REPO}/releases/latest",
                    "notes": "",
                    "canAutoInstall": False,
                    "assetUrl": "",
                    "assetName": "",
                }
            if _UPDATE_CACHE.get("tag") == head_tag and _UPDATE_CACHE.get("info"):
                return dict(_UPDATE_CACHE["info"])
    except Exception:
        pass

    url = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
    r = _req.get(url, timeout=6, headers={"Accept": "application/vnd.github+json", "User-Agent": f"InkVault/{APP_VERSION}"})
    r.raise_for_status()
    rel = r.json()
    latest_tag = str(rel.get("tag_name") or "").lstrip("v").strip()
    is_newer = _parse_ver(latest_tag) > _parse_ver(APP_VERSION)
    assets = rel.get("assets") or []
    win_asset = next((a for a in assets if str(a.get("name", "")).lower() == "inkvault-setup.exe"), None)
    mac_asset = next((a for a in assets if str(a.get("name", "")).lower() == "inkvault-macos.zip"), None)
    chosen = win_asset if sys.platform == "win32" else mac_asset
    can_auto = bool(sys.platform == "win32" and getattr(sys, "frozen", False) and win_asset)
    info = {
        "ok": True,
        "currentVersion": APP_VERSION,
        "latestVersion": latest_tag or APP_VERSION,
        "updateAvailable": is_newer,
        "releaseUrl": rel.get("html_url") or f"https://github.com/{GITHUB_REPO}/releases/latest",
        "notes": rel.get("body") or "",
        "canAutoInstall": can_auto,
        "assetUrl": (chosen or {}).get("browser_download_url") or "",
        "assetName": (chosen or {}).get("name") or "",
    }
    if is_newer:
        _UPDATE_CACHE["tag"] = latest_tag
        _UPDATE_CACHE["info"] = info
    return info


def start_auto_update_install(asset_url: str) -> dict[str, Any]:
    import requests as _req
    import subprocess
    import tempfile

    if not asset_url:
        raise ValueError("Kein Download-Link für das Update vorhanden.")
    if not (sys.platform == "win32" and getattr(sys, "frozen", False)):
        raise RuntimeError("Automatisches In-Place-Update ist nur in der installierten Windows-App verfügbar.")

    install_dir = Path(sys.executable).resolve().parent

    with UPDATE_STATE_LOCK:
        if UPDATE_STATE.get("status") == "downloading":
            return dict(UPDATE_STATE)
        UPDATE_STATE.update({"status": "downloading", "percent": 0, "message": "Lade Update herunter…", "error": ""})

    def worker():
        try:
            tmp_exe = Path(tempfile.gettempdir()) / f"InkVault-Setup-Update-{int(time.time())}.exe"
            with _req.get(asset_url, stream=True, timeout=60, headers={"User-Agent": f"InkVault/{APP_VERSION}"}) as resp:
                resp.raise_for_status()
                total = int(resp.headers.get("Content-Length") or 0)
                done = 0
                with open(tmp_exe, "wb") as f:
                    for chunk in resp.iter_content(chunk_size=131072):
                        if not chunk:
                            continue
                        f.write(chunk)
                        done += len(chunk)
                        if total > 0:
                            pct = min(99, int(done * 100 / total))
                            with UPDATE_STATE_LOCK:
                                UPDATE_STATE["percent"] = pct
                                UPDATE_STATE["message"] = f"Lade Update herunter… {pct}%"

            with UPDATE_STATE_LOCK:
                UPDATE_STATE.update({"status": "installing", "percent": 100, "message": "Installiere Update & starte InkVault neu…"})

            stop_lan_sync()
            no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            subprocess.Popen(
                [str(tmp_exe), "--silent-update", str(install_dir)],
                creationflags=no_win,
                close_fds=True,
            )
            time.sleep(0.5)
            os._exit(0)
        except Exception as e:
            with UPDATE_STATE_LOCK:
                UPDATE_STATE.update({"status": "error", "error": str(e), "message": f"Update fehlgeschlagen: {e}"})

    threading.Thread(target=worker, daemon=True).start()
    return {"ok": True, "status": "downloading"}


_BRING_TO_FRONT_CB = None


def set_bring_to_front_callback(cb):
    global _BRING_TO_FRONT_CB
    _BRING_TO_FRONT_CB = cb


def bring_app_to_front():
    cb = _BRING_TO_FRONT_CB
    if cb:
        try:
            threading.Thread(target=cb, daemon=True).start()
        except Exception:
            pass


def stop_lan_sync():
    sync_server.LAN_SYNC.stop()

PENDING_IMPORT_LOCK = threading.Lock()
PENDING_IMPORT: dict | None = None

mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("font/woff2", ".woff2")


def ensure_standalone_dir(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "books").mkdir(parents=True, exist_ok=True)
    (folder / "covers").mkdir(parents=True, exist_ok=True)
    db_file = folder / "inkvault_library.json"
    if not db_file.exists():
        db_file.write_text(json.dumps({"next_id": 1, "books": []}, ensure_ascii=False, indent=2), encoding="utf-8")
    return folder


def load_state() -> dict:
    calibre_exists = (DEFAULT_LIBRARY / "metadata.db").exists()
    default = {
        "library_mode": "calibre" if calibre_exists else "standalone",
        "library_path": str(DEFAULT_LIBRARY if calibre_exists else DEFAULT_STANDALONE_LIBRARY),
        "settings": {
            "theme": "amoled",
            "fontFamily": "'Segoe UI', system-ui, sans-serif",
            "fontSize": 19,
            "maxWidth": 780,
            "lineHeight": 1.72,
            "paragraphSpacing": 0.9,
            "letterSpacing": 0,
            "wordSpacing": 0,
            "textAlign": "left",
            "pagePadding": 24,
            "fontWeight": 400,
            "bionicReading": False,
            "ttsRate": 1.0,
            "ttsPitch": 1.0,
            "ttsVoice": "",
            "autoScrollSpeed": 40,
        },
        "progress": {},
        "favorites": [],
        "bookmarks": {},
        "highlights": {},
        "collections": {},
        "custom_collections": ["Leseliste", "Pausiert", "Re-Read"],
        "source_urls": {},
        "tutorial_dismissed": False,
    }
    src_file = STATE_FILE if STATE_FILE.exists() else (LEGACY_STATE_FILE if LEGACY_STATE_FILE.exists() else None)
    if src_file:
        try:
            data = json.loads(src_file.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                if data.get("library_mode") in ("calibre", "standalone"):
                    default["library_mode"] = data["library_mode"]
                if isinstance(data.get("library_path"), str) and data["library_path"].strip():
                    default["library_path"] = data["library_path"]
                    if (Path(default["library_path"]) / "inkvault_library.json").exists() and not (Path(default["library_path"]) / "metadata.db").exists():
                        default["library_mode"] = "standalone"
                if isinstance(data.get("settings"), dict):
                    default["settings"].update(data["settings"])
                if isinstance(data.get("progress"), dict):
                    default["progress"] = data["progress"]
                if isinstance(data.get("favorites"), list):
                    default["favorites"] = [str(x) for x in data["favorites"]]
                if isinstance(data.get("bookmarks"), dict):
                    default["bookmarks"] = data["bookmarks"]
                if isinstance(data.get("highlights"), dict):
                    default["highlights"] = data["highlights"]
                if isinstance(data.get("collections"), dict):
                    default["collections"] = data["collections"]
                if isinstance(data.get("custom_collections"), list):
                    default["custom_collections"] = [str(x).strip() for x in data["custom_collections"] if str(x).strip()]
                if isinstance(data.get("source_urls"), dict):
                    default["source_urls"] = data["source_urls"]
                if isinstance(data.get("tutorial_dismissed"), bool):
                    default["tutorial_dismissed"] = data["tutorial_dismissed"]
        except Exception:
            pass
    if default["library_mode"] == "standalone":
        ensure_standalone_dir(Path(default["library_path"]))
    if not STATE_FILE.exists():
        try:
            STATE_FILE.write_text(json.dumps(default, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
    return default


STATE_LOCK = threading.Lock()
APP_STATE = load_state()


def save_state():
    with STATE_LOCK:
        tmp = STATE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(APP_STATE, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(STATE_FILE)


def get_library_mode() -> str:
    with STATE_LOCK:
        return APP_STATE.get("library_mode", "calibre")


def get_library_path() -> Path:
    with STATE_LOCK:
        return Path(APP_STATE.get("library_path", str(DEFAULT_LIBRARY)))


def open_calibre_db(lib_path: Path) -> sqlite3.Connection:
    db_file = lib_path / "metadata.db"
    if not db_file.exists():
        raise FileNotFoundError(f"metadata.db nicht gefunden in: {lib_path}")
    uri = db_file.as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=3.0)
    conn.row_factory = sqlite3.Row
    return conn


_CHAPTER_COUNT_CACHE: dict[tuple[str, float], int] = {}


def _get_book_chapter_count_fast(book_path: Path, prog: dict | None = None) -> int:
    """Return total chapter count for a book (cached by path+mtime, <1ms per EPUB spine read)."""
    if prog and int(prog.get("totalChapters") or 0) > 0:
        return int(prog["totalChapters"])
    try:
        st = book_path.stat()
        key = (str(book_path), st.st_mtime)
        if key in _CHAPTER_COUNT_CACHE:
            return _CHAPTER_COUNT_CACHE[key]
        cnt = 0
        if book_path.suffix.lower() == ".epub":
            with zipfile.ZipFile(book_path, "r") as zf:
                names = set(zf.namelist())
                if "META-INF/container.xml" in names:
                    c_root = ET.fromstring(zf.read("META-INF/container.xml"))
                    opf_path = None
                    for el in c_root.iter():
                        if strip_ns(el.tag) == "rootfile" and el.attrib.get("full-path"):
                            opf_path = el.attrib["full-path"]
                            break
                    if opf_path and opf_path in names:
                        opf_dir = posixpath.dirname(opf_path)
                        opf_root = ET.fromstring(zf.read(opf_path))
                        manifest: dict[str, str] = {}
                        for elem in opf_root:
                            tag = strip_ns(elem.tag)
                            if tag == "manifest":
                                for it in elem:
                                    if strip_ns(it.tag) == "item":
                                        iid = it.attrib.get("id", "")
                                        href = it.attrib.get("href", "")
                                        if iid and href:
                                            manifest[iid] = posixpath.normpath(posixpath.join(opf_dir, urllib.parse.unquote(href))).lstrip("/")
                            elif tag == "spine":
                                for ref in elem:
                                    if strip_ns(ref.tag) == "itemref":
                                        idref = ref.attrib.get("idref", "")
                                        href = manifest.get(idref, "")
                                        if href and (href in names or urllib.parse.unquote(href) in names):
                                            cnt += 1
        _CHAPTER_COUNT_CACHE[key] = cnt
        return cnt
    except Exception:
        return 0


def list_books_standalone(lib_path: Path) -> list[dict]:
    ensure_standalone_dir(lib_path)
    db_file = lib_path / "inkvault_library.json"
    data = json.loads(db_file.read_text(encoding="utf-8"))
    books_dir = lib_path / "books"
    covers_dir = lib_path / "covers"

    with STATE_LOCK:
        progress_map = dict(APP_STATE.get("progress", {}))
        favorites_set = set(str(x) for x in APP_STATE.get("favorites", []))
        bookmarks_map = dict(APP_STATE.get("bookmarks", {}))
        highlights_map = dict(APP_STATE.get("highlights", {}))
        collections_map = dict(APP_STATE.get("collections", {}))
        source_urls_map = dict(APP_STATE.get("source_urls", {}))

    books = []
    for b in data.get("books", []):
        epub_path = books_dir / b.get("file", "")
        if not epub_path.exists():
            continue
        bid = int(b["id"])
        bid_str = str(bid)
        cover_name = b.get("cover", "")
        cover_exists = bool(cover_name) and (covers_dir / cover_name).exists()
        prog = progress_map.get(bid_str, {})
        books.append(
            {
                "id": bid,
                "title": b.get("title") or epub_path.stem,
                "authors": b.get("authors") or "Unbekannt",
                "series": b.get("series") or "",
                "series_index": b.get("series_index"),
                "format": (b.get("format") or epub_path.suffix.lstrip(".") or "EPUB").upper(),
                "has_cover": cover_exists,
                "file_size": epub_path.stat().st_size,
                "totalChapters": _get_book_chapter_count_fast(epub_path, prog),
                "timestamp": b.get("timestamp") or "",
                "progress": prog,
                "favorite": bid_str in favorites_set,
                "bookmarkCount": len(bookmarks_map.get(bid_str, [])),
                "highlightCount": len(highlights_map.get(bid_str, [])),
                "collections": list(collections_map.get(bid_str, [])),
                "sourceUrl": source_urls_map.get(bid_str, ""),
            }
        )
    return books


def list_books() -> list[dict]:
    lib_path = get_library_path()
    if get_library_mode() == "standalone":
        return list_books_standalone(lib_path)
    conn = open_calibre_db(lib_path)
    try:
        cur = conn.cursor()
        fmt_placeholders = ",".join("?" for _ in SUPPORTED_FORMATS)
        rows = cur.execute(
            f"""
            SELECT
                b.id,
                b.title,
                b.author_sort,
                b.path,
                b.has_cover,
                b.timestamp,
                b.series_index,
                d.name AS file_stem,
                UPPER(d.format) AS fmt,
                d.uncompressed_size AS file_size
            FROM books b
            JOIN data d ON b.id = d.book
            WHERE UPPER(d.format) IN ({fmt_placeholders})
            ORDER BY b.id DESC
            """,
            SUPPORTED_FORMATS,
        ).fetchall()

        # Pick best supported format per book_id (EPUB > FB2 > HTML > MD > TXT > PDF)
        best_rows: dict[int, sqlite3.Row] = {}
        for r in rows:
            bid = r["id"]
            if bid not in best_rows:
                best_rows[bid] = r
            else:
                cur_prio = FORMAT_PRIORITY.get(best_rows[bid]["fmt"], 99)
                new_prio = FORMAT_PRIORITY.get(r["fmt"], 99)
                if new_prio < cur_prio:
                    best_rows[bid] = r
        rows = list(best_rows.values())

        author_map: dict[int, list[str]] = {}
        try:
            a_rows = cur.execute(
                """
                SELECT bal.book, a.name
                FROM books_authors_link bal
                JOIN authors a ON a.id = bal.author
                ORDER BY bal.id
                """
            ).fetchall()
            for r in a_rows:
                author_map.setdefault(r["book"], []).append(r["name"])
        except Exception:
            pass

        series_map: dict[int, str] = {}
        try:
            s_rows = cur.execute(
                """
                SELECT bsl.book, s.name
                FROM books_series_link bsl
                JOIN series s ON s.id = bsl.series
                """
            ).fetchall()
            for r in s_rows:
                series_map[r["book"]] = r["name"]
        except Exception:
            pass

        with STATE_LOCK:
            progress_map = dict(APP_STATE.get("progress", {}))
            favorites_set = set(str(x) for x in APP_STATE.get("favorites", []))
            bookmarks_map = dict(APP_STATE.get("bookmarks", {}))
            highlights_map = dict(APP_STATE.get("highlights", {}))
            collections_map = dict(APP_STATE.get("collections", {}))
            source_urls_map = dict(APP_STATE.get("source_urls", {}))

        books = []
        for r in rows:
            book_id = r["id"]
            book_dir = lib_path / Path(r["path"])
            fmt = (r["fmt"] or "EPUB").upper()
            ext = fmt.lower()
            book_path = book_dir / f"{r['file_stem']}.{ext}"
            if not book_path.exists():
                candidates = list(book_dir.glob(f"*.{ext}")) if book_dir.exists() else []
                if not candidates:
                    continue
                book_path = candidates[0]

            cover_exists = bool(r["has_cover"]) and (book_dir / "cover.jpg").exists()
            authors = ", ".join(author_map.get(book_id, [])) or r["author_sort"] or "Unbekannt"
            bid_str = str(book_id)
            prog = progress_map.get(bid_str, {})
            series_name = series_map.get(book_id, "")
            series_idx = r["series_index"] if series_name else None

            books.append(
                {
                    "id": book_id,
                    "title": r["title"],
                    "authors": authors,
                    "series": series_name,
                    "series_index": series_idx,
                    "format": fmt,
                    "has_cover": cover_exists,
                    "file_size": book_path.stat().st_size if book_path.exists() else (r["file_size"] or 0),
                    "totalChapters": _get_book_chapter_count_fast(book_path, prog),
                    "timestamp": r["timestamp"] or "",
                    "progress": prog,
                    "favorite": bid_str in favorites_set,
                    "bookmarkCount": len(bookmarks_map.get(bid_str, [])),
                    "highlightCount": len(highlights_map.get(bid_str, [])),
                    "collections": list(collections_map.get(bid_str, [])),
                    "sourceUrl": source_urls_map.get(bid_str, ""),
                }
            )
        return books
    finally:
        conn.close()


def find_next_book_in_series(book_id: int) -> dict | None:
    try:
        books = list_books()
    except Exception:
        return None
    current = next((b for b in books if b["id"] == book_id), None)
    if not current or not current.get("series"):
        return None
    s_name = current["series"].strip().lower()
    curr_idx = current.get("series_index")
    if curr_idx is None:
        return None
    candidates = [
        b
        for b in books
        if b["id"] != book_id
        and (b.get("series") or "").strip().lower() == s_name
        and b.get("series_index") is not None
        and b["series_index"] > curr_idx
    ]
    if not candidates:
        return None
    candidates.sort(key=lambda b: b["series_index"])
    nxt = candidates[0]
    return {
        "id": nxt["id"],
        "title": nxt["title"],
        "series": nxt["series"],
        "series_index": nxt["series_index"],
    }


def resolve_book_paths(book_id: int) -> tuple[Path, Path]:
    lib_path = get_library_path()
    if get_library_mode() == "standalone":
        db_file = lib_path / "inkvault_library.json"
        if not db_file.exists():
            raise FileNotFoundError("Eigenständige InkVault-Bibliothek nicht gefunden.")
        db = json.loads(db_file.read_text(encoding="utf-8"))
        entry = next((b for b in db.get("books", []) if int(b["id"]) == book_id), None)
        if not entry:
            raise FileNotFoundError(f"Buch ID {book_id} nicht gefunden")
        epub_path = lib_path / "books" / entry["file"]
        if not epub_path.exists():
            raise FileNotFoundError(f"EPUB-Datei für Buch {book_id} fehlt")
        cover_path = (lib_path / "covers" / entry["cover"]) if entry.get("cover") else (lib_path / "covers" / "__none__")
        return cover_path.parent, epub_path

    conn = open_calibre_db(lib_path)
    try:
        fmt_placeholders = ",".join("?" for _ in SUPPORTED_FORMATS)
        rows = conn.execute(
            f"""
            SELECT b.path, d.name AS file_stem, UPPER(d.format) AS fmt
            FROM books b
            JOIN data d ON b.id = d.book
            WHERE b.id = ? AND UPPER(d.format) IN ({fmt_placeholders})
            """,
            (book_id, *SUPPORTED_FORMATS),
        ).fetchall()
        if not rows:
            raise FileNotFoundError(f"Buch ID {book_id} nicht gefunden")
        rows.sort(key=lambda r: FORMAT_PRIORITY.get(r["fmt"], 99))
        row = rows[0]
        book_dir = lib_path / Path(row["path"])
        ext = (row["fmt"] or "EPUB").lower()
        book_path = book_dir / f"{row['file_stem']}.{ext}"
        if not book_path.exists():
            candidates = list(book_dir.glob(f"*.{ext}")) if book_dir.exists() else []
            if not candidates:
                raise FileNotFoundError(f"E-Book-Datei für Buch {book_id} fehlt")
            book_path = candidates[0]
        return book_dir, book_path
    finally:
        conn.close()


def strip_ns(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


class EpubBook:
    def __init__(self, book_id: int, epub_path: Path):
        self.book_id = book_id
        self.epub_path = epub_path
        self.mtime = epub_path.stat().st_mtime
        self.lock = threading.Lock()
        self.zf = zipfile.ZipFile(epub_path, "r")
        self.namelist_set = set(self.zf.namelist())
        self.opf_dir = ""
        self.title = epub_path.stem
        self.chapters: list[dict] = []
        self.href_to_index: dict[str, int] = {}
        self.toc: list[dict] = []
        self._parse_structure()

    def close(self):
        with self.lock:
            try:
                self.zf.close()
            except Exception:
                pass

    def _read_zip_bytes(self, zip_path: str) -> bytes:
        normalized = posixpath.normpath(zip_path).lstrip("/")
        if normalized in self.namelist_set:
            return self.zf.read(normalized)
        unquoted = urllib.parse.unquote(normalized)
        if unquoted in self.namelist_set:
            return self.zf.read(unquoted)
        raise KeyError(f"Asset nicht im EPUB: {zip_path}")

    def _resolve_path(self, base_dir: str, rel_href: str) -> str:
        clean = rel_href.split("#", 1)[0]
        clean = urllib.parse.unquote(clean)
        joined = posixpath.join(base_dir, clean) if base_dir else clean
        return posixpath.normpath(joined).lstrip("/")

    def _parse_structure(self):
        container_xml = self._read_zip_bytes("META-INF/container.xml")
        c_root = ET.fromstring(container_xml)
        opf_path = None
        for elem in c_root.iter():
            if strip_ns(elem.tag) == "rootfile":
                opf_path = elem.attrib.get("full-path")
                if opf_path:
                    break
        if not opf_path:
            raise ValueError("Kein OPF rootfile im EPUB gefunden")

        self.opf_dir = posixpath.dirname(opf_path)
        opf_root = ET.fromstring(self._read_zip_bytes(opf_path))

        manifest: dict[str, dict] = {}
        nav_href = None
        ncx_id = None
        spine_ids: list[str] = []

        for elem in opf_root:
            tag = strip_ns(elem.tag)
            if tag == "metadata":
                for m in elem.iter():
                    if strip_ns(m.tag) == "title" and m.text and m.text.strip():
                        self.title = m.text.strip()
                        break
            elif tag == "manifest":
                for item in elem:
                    if strip_ns(item.tag) == "item":
                        iid = item.attrib.get("id", "")
                        href = item.attrib.get("href", "")
                        props = item.attrib.get("properties", "")
                        media_type = item.attrib.get("media-type", "")
                        if iid and href:
                            full_href = self._resolve_path(self.opf_dir, href)
                            manifest[iid] = {
                                "href": full_href,
                                "media_type": media_type,
                                "properties": props,
                            }
                            if "nav" in props.split():
                                nav_href = full_href
            elif tag == "spine":
                ncx_id = elem.attrib.get("toc")
                for itemref in elem:
                    if strip_ns(itemref.tag) == "itemref":
                        idref = itemref.attrib.get("idref")
                        if idref and idref in manifest:
                            spine_ids.append(idref)

        for iid in spine_ids:
            href = manifest[iid]["href"]
            norm_href = posixpath.normpath(href).lstrip("/")
            if norm_href not in self.namelist_set and urllib.parse.unquote(norm_href) not in self.namelist_set:
                continue
            idx = len(self.chapters)
            self.chapters.append(
                {
                    "index": idx,
                    "href": href,
                    "title": f"Kapitel {idx + 1}",
                }
            )
            self.href_to_index[href] = idx

        toc_entries: list[dict] = []
        if nav_href:
            try:
                toc_entries = self._parse_nav_toc(nav_href)
            except Exception:
                toc_entries = []
        if not toc_entries and ncx_id and ncx_id in manifest:
            try:
                toc_entries = self._parse_ncx_toc(manifest[ncx_id]["href"])
            except Exception:
                toc_entries = []

        self.toc = toc_entries

        for entry in self.toc:
            cidx = entry.get("chapterIndex")
            if cidx is not None and 0 <= cidx < len(self.chapters):
                if self.chapters[cidx]["title"].startswith("Kapitel "):
                    self.chapters[cidx]["title"] = entry["title"]

    def _parse_ncx_toc(self, ncx_href: str) -> list[dict]:
        ncx_dir = posixpath.dirname(ncx_href)
        root = ET.fromstring(self._read_zip_bytes(ncx_href))
        entries: list[dict] = []

        def walk(node, depth: int):
            for child in node:
                if strip_ns(child.tag) == "navPoint":
                    label = ""
                    src = None
                    for sub in child:
                        st = strip_ns(sub.tag)
                        if st == "navLabel":
                            for t in sub.iter():
                                if strip_ns(t.tag) == "text" and t.text:
                                    label = t.text.strip()
                                    break
                        elif st == "content":
                            src = sub.attrib.get("src")
                    cidx = None
                    if src:
                        resolved = self._resolve_path(ncx_dir, src)
                        cidx = self.href_to_index.get(resolved)
                    if label:
                        entries.append({"title": label, "chapterIndex": cidx, "depth": depth})
                    walk(child, depth + 1)

        for elem in root:
            if strip_ns(elem.tag) == "navMap":
                walk(elem, 0)
                break
        return entries

    def _parse_nav_toc(self, nav_href: str) -> list[dict]:
        nav_dir = posixpath.dirname(nav_href)
        raw = self._read_zip_bytes(nav_href)
        root = ET.fromstring(raw)
        entries: list[dict] = []

        nav_node = None
        for elem in root.iter():
            if strip_ns(elem.tag) == "nav":
                for k, v in elem.attrib.items():
                    if k.endswith("type") and v == "toc":
                        nav_node = elem
                        break
                if nav_node is None:
                    nav_node = elem
            if nav_node is not None and any(k.endswith("type") and v == "toc" for k, v in nav_node.attrib.items()):
                break

        if nav_node is None:
            return []

        def walk_ol(ol_elem, depth: int):
            for li in ol_elem:
                if strip_ns(li.tag) != "li":
                    continue
                label = ""
                href = None
                nested_ol = None
                for child in li:
                    ct = strip_ns(child.tag)
                    if ct == "a":
                        label = "".join(child.itertext()).strip()
                        href = child.attrib.get("href")
                    elif ct == "span" and not label:
                        label = "".join(child.itertext()).strip()
                    elif ct == "ol":
                        nested_ol = child
                cidx = None
                if href:
                    resolved = self._resolve_path(nav_dir, href)
                    cidx = self.href_to_index.get(resolved)
                if label:
                    entries.append({"title": label, "chapterIndex": cidx, "depth": depth})
                if nested_ol is not None:
                    walk_ol(nested_ol, depth + 1)

        for child in nav_node:
            if strip_ns(child.tag) == "ol":
                walk_ol(child, 0)
                break
        return entries

    def get_chapter_html(self, index: int) -> dict:
        if index < 0 or index >= len(self.chapters):
            raise IndexError("Kapitel-Index außerhalb des Bereichs")
        ch = self.chapters[index]
        href = ch["href"]
        ch_dir = posixpath.dirname(href)

        with self.lock:
            raw_bytes = self._read_zip_bytes(href)

        text = raw_bytes.decode("utf-8", errors="replace")
        body_match = re.search(r"<body[^>]*>(.*)</body>", text, flags=re.IGNORECASE | re.DOTALL)
        body_html = body_match.group(1) if body_match else text

        body_html = re.sub(r"<script\b[^>]*>.*?</script>", "", body_html, flags=re.IGNORECASE | re.DOTALL)
        body_html = re.sub(r"<style\b[^>]*>.*?</style>", "", body_html, flags=re.IGNORECASE | re.DOTALL)
        body_html = re.sub(r"<form\b[^>]*>.*?</form>", "", body_html, flags=re.IGNORECASE | re.DOTALL)
        body_html = re.sub(r"<textarea\b[^>]*>.*?</textarea>", "", body_html, flags=re.IGNORECASE | re.DOTALL)
        body_html = re.sub(r"<input\b[^>]*>", "", body_html, flags=re.IGNORECASE)
        body_html = re.sub(r"<(?:h[1-6]|p|div)[^>]*>\s*(?:Chapter\s+Discussion[^<]*|Leave\s+a\s+Reply[^<]*(?:<a[^>]*>.*?</a>)?)\s*</(?:h[1-6]|p|div)>", "", body_html, flags=re.IGNORECASE | re.DOTALL)
        body_html = re.sub(r'\sstyle\s*=\s*"[^"]*"', "", body_html, flags=re.IGNORECASE)
        body_html = re.sub(r"\sstyle\s*=\s*'[^']*'", "", body_html, flags=re.IGNORECASE)

        def rewrite_src(m):
            attr = m.group(1)
            quote = m.group(2)
            val = m.group(3)
            if val.startswith(("http://", "https://", "data:", "/")):
                return m.group(0)
            resolved = self._resolve_path(ch_dir, val)
            url = f"/api/book/{self.book_id}/asset/{urllib.parse.quote(resolved)}"
            return f"{attr}={quote}{url}{quote}"

        body_html = re.sub(r'((?:src|xlink:href))\s*=\s*(["\'])([^"\']+)\2', rewrite_src, body_html, flags=re.IGNORECASE)

        def rewrite_link(m):
            quote = m.group(1)
            val = m.group(2)
            if val.startswith(("http://", "https://", "mailto:", "#")):
                return m.group(0)
            resolved = self._resolve_path(ch_dir, val)
            target_idx = self.href_to_index.get(resolved)
            if target_idx is not None:
                return f'href="#" data-chapter-jump="{target_idx}"'
            return m.group(0)

        body_html = re.sub(r'href\s*=\s*(["\'])([^"\']+)\1', rewrite_link, body_html, flags=re.IGNORECASE)

        title = ch["title"]
        if title.startswith("Kapitel "):
            h_match = re.search(r"<h[1-3][^>]*>(.*?)</h[1-3]>", body_html, flags=re.IGNORECASE | re.DOTALL)
            if h_match:
                clean_h = html.unescape(re.sub(r"<[^>]+>", "", h_match.group(1)).strip())
                if clean_h:
                    title = clean_h
                    ch["title"] = title

        return {
            "index": index,
            "title": title,
            "html": body_html,
            "totalChapters": len(self.chapters),
        }

    def search_text(self, query: str) -> dict:
        q = (query or "").strip()
        if len(q) < 2:
            return {"query": q, "totalMatches": 0, "chapters": []}

        pattern = re.compile(re.escape(q), re.IGNORECASE)
        results = []
        total = 0

        for ch in self.chapters:
            try:
                with self.lock:
                    raw_bytes = self._read_zip_bytes(ch["href"])
                raw_text = raw_bytes.decode("utf-8", errors="replace")
                body_match = re.search(r"<body[^>]*>(.*)</body>", raw_text, flags=re.IGNORECASE | re.DOTALL)
                inner = body_match.group(1) if body_match else raw_text
                plain = html.unescape(re.sub(r"<[^>]+>", " ", inner))
                plain = re.sub(r"\s+", " ", plain).strip()
                matches = list(pattern.finditer(plain))
                if not matches:
                    continue
                cnt = len(matches)
                total += cnt
                snippets = []
                for m in matches[:3]:
                    s = max(0, m.start() - 48)
                    e = min(len(plain), m.end() + 58)
                    prefix = "…" if s > 0 else ""
                    suffix = "…" if e < len(plain) else ""
                    snippets.append(prefix + plain[s:e].strip() + suffix)
                results.append(
                    {
                        "chapterIndex": ch["index"],
                        "chapterTitle": ch["title"],
                        "count": cnt,
                        "snippets": snippets,
                    }
                )
            except Exception:
                continue

        return {"query": q, "totalMatches": total, "chapters": results}

    def get_asset(self, asset_path: str) -> tuple[bytes, str]:
        with self.lock:
            data = self._read_zip_bytes(asset_path)
        ctype, _ = mimetypes.guess_type(asset_path)
        return data, ctype or "application/octet-stream"


class GenericBook:
    """Universal reader backend for FB2, TXT, HTML, MD, and PDF with the same API as EpubBook."""

    def __init__(self, book_id: int, file_path: Path):
        self.book_id = book_id
        self.epub_path = file_path
        self.mtime = file_path.stat().st_mtime
        self.title = file_path.stem
        self.chapters: list[dict] = []
        self.toc: list[dict] = []
        self._assets: dict[str, tuple[bytes, str]] = {}
        self._parse_file()

    def close(self):
        pass

    def _add_chapter(self, title: str, body_html: str):
        idx = len(self.chapters)
        clean_title = (title or f"Abschnitt {idx + 1}").strip()
        self.chapters.append({"index": idx, "title": clean_title, "html": body_html})
        self.toc.append({"title": clean_title, "chapterIndex": idx, "depth": 0})

    def _parse_file(self):
        ext = self.epub_path.suffix.lower()
        if ext == ".fb2":
            self._parse_fb2()
        elif ext in (".html", ".htm"):
            self._parse_html()
        elif ext == ".md":
            self._parse_md()
        elif ext == ".pdf":
            self._parse_pdf()
        else:
            self._parse_txt()
        if not self.chapters:
            self._add_chapter(self.title, "<p><em>Kein lesbarer Textinhalt gefunden.</em></p>")

    def _parse_fb2(self):
        import base64

        root = ET.fromstring(self.epub_path.read_bytes())
        for elem in root.iter():
            tag = strip_ns(elem.tag)
            if tag == "book-title" and elem.text and elem.text.strip():
                self.title = elem.text.strip()
            elif tag == "binary" and elem.text:
                bid = elem.attrib.get("id", "")
                ctype = elem.attrib.get("content-type", "image/jpeg")
                if bid:
                    try:
                        self._assets[bid] = (base64.b64decode(elem.text.strip()), ctype)
                    except Exception:
                        pass

        def render_fb2_node(node) -> str:
            tag = strip_ns(node.tag)
            if tag == "p":
                return f"<p>{html.escape(''.join(node.itertext()))}</p>"
            if tag == "empty-line":
                return "<br/>"
            if tag == "subtitle":
                return f"<h3>{html.escape(''.join(node.itertext()))}</h3>"
            if tag == "poem" or tag == "cite" or tag == "epigraph":
                inner = "".join(render_fb2_node(c) for c in node)
                return f"<blockquote>{inner}</blockquote>"
            if tag == "image":
                for k, v in node.attrib.items():
                    if k.endswith("href") and v:
                        ref = v.lstrip("#")
                        if ref in self._assets:
                            return f'<p><img src="/api/book/{self.book_id}/asset/{urllib.parse.quote(ref)}" /></p>'
                return ""
            return "".join(render_fb2_node(c) for c in node)

        for body in root:
            if strip_ns(body.tag) != "body":
                continue
            sections = [c for c in body if strip_ns(c.tag) == "section"]
            if not sections:
                self._add_chapter(self.title, render_fb2_node(body))
                continue
            for idx, sec in enumerate(sections):
                sec_title = f"Kapitel {idx + 1}"
                parts = []
                for child in sec:
                    ct = strip_ns(child.tag)
                    if ct == "title":
                        t = " ".join("".join(child.itertext()).split())
                        if t:
                            sec_title = t
                            parts.append(f"<h2>{html.escape(t)}</h2>")
                    else:
                        parts.append(render_fb2_node(child))
                self._add_chapter(sec_title, "\n".join(parts))

    def _parse_txt(self):
        text = self.epub_path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
        chap_re = re.compile(
            r"^(?:chapter|kapitel|part|teil|prologue|prolog|epilogue|epilog|interlude)\b[^\n]{0,80}$",
            re.IGNORECASE | re.MULTILINE,
        )
        matches = list(chap_re.finditer(text))
        if len(matches) >= 2:
            if matches[0].start() > 120:
                intro = text[: matches[0].start()].strip()
                if intro:
                    self._add_chapter("Vorwort", self._plain_to_html(intro))
            for i, m in enumerate(matches):
                end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
                heading = m.group(0).strip()
                body = text[m.end() : end].strip()
                self._add_chapter(heading, f"<h2>{html.escape(heading)}</h2>\n" + self._plain_to_html(body))
            return

        # Chunk long plain text into ~3500-word readable sections for smooth infinite scroll
        paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
        chunk: list[str] = []
        words = 0
        part_num = 1
        for p in paras:
            chunk.append(f"<p>{html.escape(p).replace(chr(10), '<br/>')}</p>")
            words += len(p.split())
            if words >= 3500:
                self._add_chapter(f"Teil {part_num}", "\n".join(chunk))
                chunk = []
                words = 0
                part_num += 1
        if chunk:
            lbl = self.title if part_num == 1 else f"Teil {part_num}"
            self._add_chapter(lbl, "\n".join(chunk))

    def _plain_to_html(self, txt: str) -> str:
        paras = [p.strip() for p in re.split(r"\n\s*\n", txt) if p.strip()]
        return "\n".join(f"<p>{html.escape(p).replace(chr(10), '<br/>')}</p>" for p in paras)

    def _parse_md(self):
        raw = self.epub_path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
        sections: list[tuple[str, list[str]]] = []
        curr_title = self.title
        curr_lines: list[str] = []
        for ln in raw.splitlines():
            if ln.startswith("# ") or ln.startswith("## "):
                if curr_lines:
                    sections.append((curr_title, curr_lines))
                    curr_lines = []
                curr_title = ln.lstrip("# ").strip() or curr_title
                if self.title == self.epub_path.stem and ln.startswith("# "):
                    self.title = curr_title
                curr_lines.append(ln)
            else:
                curr_lines.append(ln)
        if curr_lines:
            sections.append((curr_title, curr_lines))

        def md_inline(s: str) -> str:
            esc = html.escape(s)
            esc = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", esc)
            esc = re.sub(r"\*(.+?)\*", r"<em>\1</em>", esc)
            esc = re.sub(r"`(.+?)`", r"<code>\1</code>", esc)
            return esc

        for title, lines in sections:
            out = []
            for ln in lines:
                s = ln.strip()
                if not s:
                    continue
                if s.startswith("### "):
                    out.append(f"<h3>{md_inline(s[4:])}</h3>")
                elif s.startswith("## "):
                    out.append(f"<h2>{md_inline(s[3:])}</h2>")
                elif s.startswith("# "):
                    out.append(f"<h1>{md_inline(s[2:])}</h1>")
                elif s in ("---", "***", "___"):
                    out.append("<hr/>")
                elif s.startswith("> "):
                    out.append(f"<blockquote><p>{md_inline(s[2:])}</p></blockquote>")
                else:
                    out.append(f"<p>{md_inline(s)}</p>")
            self._add_chapter(title, "\n".join(out))

    def _parse_html(self):
        from bs4 import BeautifulSoup

        raw = self.epub_path.read_text(encoding="utf-8", errors="replace")
        soup = BeautifulSoup(raw, "lxml")
        if soup.title and soup.title.get_text(strip=True):
            self.title = soup.title.get_text(strip=True)
        for tag in soup.select("script, style, nav, iframe"):
            tag.decompose()
        body = soup.body or soup
        headings = body.find_all(["h1", "h2"])
        if len(headings) >= 2:
            html_str = str(body)
            parts = re.split(r"(?=<h[12]\b)", html_str, flags=re.IGNORECASE)
            idx = 1
            for p in parts:
                clean = p.strip()
                if len(re.sub(r"<[^>]+>", "", clean).strip()) < 20:
                    continue
                hm = re.search(r"<h[12][^>]*>(.*?)</h[12]>", clean, flags=re.I | re.S)
                t = html.unescape(re.sub(r"<[^>]+>", "", hm.group(1)).strip()) if hm else f"Abschnitt {idx}"
                self._add_chapter(t or f"Abschnitt {idx}", clean)
                idx += 1
        else:
            self._add_chapter(self.title, str(body))

    def _parse_pdf(self):
        from pypdf import PdfReader

        try:
            pr = PdfReader(str(self.epub_path))
            if getattr(pr, "is_encrypted", False):
                try:
                    pr.decrypt("")
                except Exception:
                    self._add_chapter(self.title, "<p><em>Diese PDF-Datei ist passwortgeschützt und kann nicht gelesen werden.</em></p>")
                    return
        except Exception as e:
            self._add_chapter(self.title, f"<p><em>PDF konnte nicht gelesen werden: {html.escape(str(e))}</em></p>")
            return
        if pr.metadata and pr.metadata.title and str(pr.metadata.title).strip():
            self.title = str(pr.metadata.title).strip()
        total_pages = len(pr.pages)
        group_size = 5
        for start in range(0, total_pages, group_size):
            end = min(total_pages, start + group_size)
            parts = []
            for p_idx in range(start, end):
                txt = (pr.pages[p_idx].extract_text() or "").strip()
                if txt:
                    parts.append(f"<p style='opacity:.45;font-size:.8em'>— Seite {p_idx + 1} —</p>")
                    parts.append(self._plain_to_html(txt))
            if parts:
                lbl = f"Seiten {start + 1}–{end}" if end - start > 1 else f"Seite {start + 1}"
                self._add_chapter(lbl, "\n".join(parts))

    def get_chapter_html(self, index: int) -> dict:
        if index < 0 or index >= len(self.chapters):
            raise IndexError("Kapitel-Index außerhalb des Bereichs")
        ch = self.chapters[index]
        return {
            "index": index,
            "title": ch["title"],
            "html": ch["html"],
            "totalChapters": len(self.chapters),
        }

    def search_text(self, query: str) -> dict:
        q = (query or "").strip()
        if len(q) < 2:
            return {"query": q, "totalMatches": 0, "chapters": []}
        pattern = re.compile(re.escape(q), re.IGNORECASE)
        results = []
        total = 0
        for ch in self.chapters:
            plain = html.unescape(re.sub(r"<[^>]+>", " ", ch["html"]))
            plain = re.sub(r"\s+", " ", plain).strip()
            matches = list(pattern.finditer(plain))
            if not matches:
                continue
            cnt = len(matches)
            total += cnt
            snippets = []
            for m in matches[:3]:
                s = max(0, m.start() - 48)
                e = min(len(plain), m.end() + 58)
                snippets.append(("…" if s > 0 else "") + plain[s:e].strip() + ("…" if e < len(plain) else ""))
            results.append(
                {
                    "chapterIndex": ch["index"],
                    "chapterTitle": ch["title"],
                    "count": cnt,
                    "snippets": snippets,
                }
            )
        return {"query": q, "totalMatches": total, "chapters": results}

    def get_asset(self, asset_path: str) -> tuple[bytes, str]:
        if asset_path in self._assets:
            return self._assets[asset_path]
        raise KeyError(f"Asset nicht gefunden: {asset_path}")


class EpubCache:
    def __init__(self, max_open: int = 3):
        self.max_open = max_open
        self.lock = threading.Lock()
        self.cache: OrderedDict[int, Any] = OrderedDict()

    def get(self, book_id: int):
        _, book_path = resolve_book_paths(book_id)
        mtime = book_path.stat().st_mtime
        with self.lock:
            existing = self.cache.get(book_id)
            if existing is not None:
                if existing.epub_path == book_path and existing.mtime == mtime:
                    self.cache.move_to_end(book_id)
                    return existing
                existing.close()
                del self.cache[book_id]

            if book_path.suffix.lower() == ".epub":
                book = EpubBook(book_id, book_path)
            else:
                book = GenericBook(book_id, book_path)
            self.cache[book_id] = book
            while len(self.cache) > self.max_open:
                _, oldest = self.cache.popitem(last=False)
                oldest.close()
            return book

    def invalidate(self, book_id: int):
        with self.lock:
            existing = self.cache.pop(book_id, None)
            if existing:
                existing.close()


EPUB_CACHE = EpubCache(max_open=3)


def _normalize_cover_to_jpeg(raw_bytes: bytes) -> bytes:
    """Convert any uploaded image (WebP, PNG, GIF, RGBA, etc.) into clean RGB JPEG bytes."""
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


def resolve_cover_file(book_id: int) -> Path | None:
    lib_path = get_library_path()
    if get_library_mode() == "standalone":
        db_file = lib_path / "inkvault_library.json"
        if not db_file.exists():
            return None
        db = json.loads(db_file.read_text(encoding="utf-8"))
        entry = next((b for b in db.get("books", []) if int(b["id"]) == book_id), None)
        if entry and entry.get("cover"):
            c = lib_path / "covers" / entry["cover"]
            if c.exists():
                return c
        return None
    book_dir, _ = resolve_book_paths(book_id)
    c = book_dir / "cover.jpg"
    return c if c.exists() else None


def _remap_state_ids(id_map: dict[str, str]):
    with STATE_LOCK:
        new_prog = {}
        for old_id, p in APP_STATE.get("progress", {}).items():
            new_prog[id_map.get(str(old_id), str(old_id))] = p
        APP_STATE["progress"] = new_prog

        APP_STATE["favorites"] = sorted({id_map.get(str(x), str(x)) for x in APP_STATE.get("favorites", [])})

        new_bm = {}
        for old_id, bms in APP_STATE.get("bookmarks", {}).items():
            new_bm[id_map.get(str(old_id), str(old_id))] = bms
        APP_STATE["bookmarks"] = new_bm

        new_hl = {}
        for old_id, hls in APP_STATE.get("highlights", {}).items():
            new_hl[id_map.get(str(old_id), str(old_id))] = hls
        APP_STATE["highlights"] = new_hl

        new_col = {}
        for old_id, cols in APP_STATE.get("collections", {}).items():
            new_col[id_map.get(str(old_id), str(old_id))] = cols
        APP_STATE["collections"] = new_col

        new_src = {}
        for old_id, u in APP_STATE.get("source_urls", {}).items():
            new_src[id_map.get(str(old_id), str(old_id))] = u
        APP_STATE["source_urls"] = new_src


def detach_from_calibre(target_standalone_dir: Path) -> dict:
    """Copy all books, covers, metadata & reading state from Calibre into a standalone InkVault folder."""
    if get_library_mode() != "calibre":
        raise RuntimeError("InkVault läuft bereits im eigenständigen Modus.")

    calibre_books = list_books()
    ensure_standalone_dir(target_standalone_dir)
    books_dir = target_standalone_dir / "books"
    covers_dir = target_standalone_dir / "covers"
    db_file = target_standalone_dir / "inkvault_library.json"

    new_db = {"next_id": 1, "books": []}
    id_map: dict[str, str] = {}
    copied = 0

    for b in calibre_books:
        old_id = b["id"]
        book_dir, epub_path = resolve_book_paths(old_id)
        new_id = new_db["next_id"]
        new_db["next_id"] += 1

        safe_stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", b["title"])[:60].strip("_") or f"book_{new_id}"
        ext = epub_path.suffix.lower() or ".epub"
        fname = f"{new_id}_{safe_stem}{ext}"
        dest_epub = books_dir / fname
        shutil.copy2(epub_path, dest_epub)

        cover_name = ""
        src_cover = book_dir / "cover.jpg"
        if src_cover.exists():
            cover_name = f"{new_id}_cover.jpg"
            shutil.copy2(src_cover, covers_dir / cover_name)

        new_db["books"].append(
            {
                "id": new_id,
                "title": b["title"],
                "format": (b.get("format") or ext.lstrip(".")).upper(),
                "authors": b["authors"],
                "series": b.get("series") or "",
                "series_index": b.get("series_index"),
                "file": fname,
                "cover": cover_name,
                "file_size": dest_epub.stat().st_size,
                "timestamp": b.get("timestamp") or "",
            }
        )
        id_map[str(old_id)] = str(new_id)
        copied += 1

    db_file.write_text(json.dumps(new_db, ensure_ascii=False, indent=2), encoding="utf-8")
    _remap_state_ids(id_map)

    with STATE_LOCK:
        APP_STATE["library_mode"] = "standalone"
        APP_STATE["library_path"] = str(target_standalone_dir)
    save_state()

    with EPUB_CACHE.lock:
        for bk in EPUB_CACHE.cache.values():
            bk.close()
        EPUB_CACHE.cache.clear()

    return {"ok": True, "copiedCount": copied, "libraryPath": str(target_standalone_dir)}


def merge_into_calibre(calibre_dir: Path, delete_standalone: bool = True) -> dict:
    """Import all standalone books into Calibre, transfer reading state, and remove the standalone folder."""
    if get_library_mode() != "standalone":
        raise RuntimeError("InkVault nutzt bereits eine Calibre-Bibliothek.")
    if not (calibre_dir / "metadata.db").exists():
        raise FileNotFoundError(f"Keine Calibre-Datenbank (metadata.db) in {calibre_dir} gefunden.")

    # Verify calibredb exists before touching anything
    importer.find_calibredb()

    old_standalone_dir = get_library_path()
    standalone_books = list_books_standalone(old_standalone_dir)
    id_map: dict[str, str] = {}
    imported = 0
    errors = []

    with STATE_LOCK:
        src_map = dict(APP_STATE.get("source_urls", {}))

    for b in standalone_books:
        old_id = b["id"]
        _, epub_path = resolve_book_paths(old_id)
        try:
            existing_id = importer.find_existing_book_in_calibre(
                calibre_dir, b["title"], src_map.get(str(old_id), ""), src_map
            )
            new_id = importer.import_epub_into_calibre(
                epub_path,
                calibre_dir,
                series_name=b.get("series") or "",
                series_index=b.get("series_index"),
                title_override=b["title"],
                author_override=b["authors"],
                replace_book_id=existing_id,
            )
            if new_id is not None:
                id_map[str(old_id)] = str(new_id)
                imported += 1
        except Exception as e:
            errors.append(f"{b['title']}: {e}")

    if errors:
        raise RuntimeError("Zusammenführung abgebrochen (alter Ordner wurde NICHT gelöscht):\n" + "\n".join(errors))

    _remap_state_ids(id_map)
    with STATE_LOCK:
        APP_STATE["library_mode"] = "calibre"
        APP_STATE["library_path"] = str(calibre_dir)
    save_state()

    with EPUB_CACHE.lock:
        for bk in EPUB_CACHE.cache.values():
            bk.close()
        EPUB_CACHE.cache.clear()

    deleted = False
    if delete_standalone and old_standalone_dir.exists() and old_standalone_dir.resolve() != calibre_dir.resolve():
        shutil.rmtree(old_standalone_dir, ignore_errors=True)
        deleted = True

    return {
        "ok": True,
        "importedCount": imported,
        "deletedStandalone": deleted,
        "libraryPath": str(calibre_dir),
    }


def export_smart_backup() -> dict:
    """Export all state + title metadata so restoring on another PC works even if Calibre book IDs differ."""
    title_by_id: dict[str, dict] = {}
    try:
        for b in list_books():
            title_by_id[str(b["id"])] = {"title": b["title"], "authors": b["authors"]}
    except Exception:
        pass

    with STATE_LOCK:
        return {
            "app": "InkVault",
            "version": 2,
            "exportedAt": int(time.time()),
            "settings": dict(APP_STATE.get("settings", {})),
            "progress": dict(APP_STATE.get("progress", {})),
            "favorites": list(APP_STATE.get("favorites", [])),
            "bookmarks": dict(APP_STATE.get("bookmarks", {})),
            "highlights": dict(APP_STATE.get("highlights", {})),
            "collections": dict(APP_STATE.get("collections", {})),
            "custom_collections": list(APP_STATE.get("custom_collections", [])),
            "source_urls": dict(APP_STATE.get("source_urls", {})),
            "bookCatalog": title_by_id,
        }


def import_smart_backup(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("Ungültige Backup-Datei.")

    # Map normalized book title -> local book_id for cross-PC matching
    local_books = list_books()
    local_by_id = {str(b["id"]): str(b["id"]) for b in local_books}
    local_by_title = {
        re.sub(r"\s+", " ", b["title"]).strip().lower(): str(b["id"])
        for b in local_books
    }
    catalog = payload.get("bookCatalog") or {}

    def map_id(old_id: str) -> str:
        old_id = str(old_id)
        if old_id in catalog:
            norm_t = re.sub(r"\s+", " ", catalog[old_id].get("title", "")).strip().lower()
            if norm_t in local_by_title:
                return local_by_title[norm_t]
        return local_by_id.get(old_id, old_id)

    matched = 0
    with STATE_LOCK:
        if isinstance(payload.get("settings"), dict):
            APP_STATE.setdefault("settings", {}).update(payload["settings"])

        if isinstance(payload.get("progress"), dict):
            for old_id, prog in payload["progress"].items():
                new_id = map_id(old_id)
                APP_STATE.setdefault("progress", {})[new_id] = prog
                matched += 1

        if isinstance(payload.get("favorites"), list):
            favs = set(str(x) for x in APP_STATE.get("favorites", []))
            for old_id in payload["favorites"]:
                favs.add(map_id(old_id))
            APP_STATE["favorites"] = sorted(favs)

        if isinstance(payload.get("bookmarks"), dict):
            for old_id, bms in payload["bookmarks"].items():
                new_id = map_id(old_id)
                APP_STATE.setdefault("bookmarks", {})[new_id] = bms

        if isinstance(payload.get("highlights"), dict):
            for old_id, hls in payload["highlights"].items():
                new_id = map_id(old_id)
                APP_STATE.setdefault("highlights", {})[new_id] = hls

        if isinstance(payload.get("collections"), dict):
            for old_id, cols in payload["collections"].items():
                new_id = map_id(old_id)
                APP_STATE.setdefault("collections", {})[new_id] = list(cols) if isinstance(cols, list) else []

        if isinstance(payload.get("custom_collections"), list):
            existing_cc = list(APP_STATE.get("custom_collections", []))
            for c in payload["custom_collections"]:
                cs = str(c).strip()
                if cs and cs not in existing_cc:
                    existing_cc.append(cs)
            APP_STATE["custom_collections"] = existing_cc

        if isinstance(payload.get("source_urls"), dict):
            for old_id, url in payload["source_urls"].items():
                new_id = map_id(old_id)
                APP_STATE.setdefault("source_urls", {})[new_id] = url

    save_state()
    return {"ok": True, "restoredProgressCount": matched}


class ReaderHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _send_cors_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def do_OPTIONS(self):
        self.send_response(204)
        self._send_cors_headers()
        self.end_headers()

    def _send_json(self, obj, status=200):
        payload = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self._send_cors_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def _send_bytes(self, data: bytes, content_type: str, status=200, cache_control="public, max-age=3600"):
        self.send_response(status)
        self._send_cors_headers()
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache_control)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        try:
            if path == "/" or path == "/index.html":
                self._send_bytes(UI_FILE.read_bytes(), "text/html; charset=utf-8", cache_control="no-store")
                return

            if path == "/favicon.png" and ICON_PNG.exists():
                self._send_bytes(ICON_PNG.read_bytes(), "image/png")
                return

            if path == "/api/ping":
                self._send_json(
                    {
                        "ok": True,
                        "app": "InkVault",
                        "version": APP_VERSION,
                        "library_mode": get_library_mode(),
                    }
                )
                return

            if path == "/api/books":
                books = list_books()
                with STATE_LOCK:
                    lib_path = APP_STATE.get("library_path", str(DEFAULT_LIBRARY))
                    lib_mode = APP_STATE.get("library_mode", "calibre")
                    settings = APP_STATE.get("settings", {})
                    custom_collections = list(APP_STATE.get("custom_collections", []))
                    tut_dismissed = bool(APP_STATE.get("tutorial_dismissed", False))
                try:
                    importer.find_calibredb()
                    calibre_cli_ok = True
                except Exception:
                    calibre_cli_ok = False
                self._send_json(
                    {
                        "app_version": APP_VERSION,
                        "library_path": lib_path,
                        "library_mode": lib_mode,
                        "default_calibre_path": str(DEFAULT_LIBRARY),
                        "default_standalone_path": str(DEFAULT_STANDALONE_LIBRARY),
                        "calibre_available": calibre_cli_ok,
                        "tutorial_dismissed": tut_dismissed,
                        "settings": settings,
                        "custom_collections": custom_collections,
                        "books": books,
                    }
                )
                return

            if path == "/api/update/check":
                try:
                    self._send_json(check_github_update())
                except Exception as e:
                    self._send_json({"ok": False, "currentVersion": APP_VERSION, "updateAvailable": False, "error": str(e)})
                return

            if path == "/api/update/progress":
                with UPDATE_STATE_LOCK:
                    self._send_json(dict(UPDATE_STATE))
                return

            if path == "/api/state":
                with STATE_LOCK:
                    self._send_json(APP_STATE)
                return

            if path == "/api/sync/lan/status":
                self._send_json(sync_server.LAN_SYNC.get_status())
                return

            if path == "/api/sync/lan/qr.svg":
                st = sync_server.LAN_SYNC.get_status()
                if not st.get("running") or not st.get("url"):
                    self._send_json({"error": "WLAN-Sync ist nicht aktiv"}, status=404)
                    return
                svg = sync_server.generate_qr_svg(st["url"])
                self._send_bytes(svg, "image/svg+xml", cache_control="no-store")
                return

            if path == "/api/backup/export":
                backup = export_smart_backup()
                payload = json.dumps(backup, ensure_ascii=False, indent=2).encode("utf-8")
                self.send_response(200)
                self._send_cors_headers()
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Disposition", 'attachment; filename="inkvault-backup.json"')
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return

            if path == "/api/import/pending":
                global PENDING_IMPORT
                with PENDING_IMPORT_LOCK:
                    data = PENDING_IMPORT
                    PENDING_IMPORT = None
                self._send_json({"pending": data})
                return

            m_job = re.fullmatch(r"/api/import/status/([a-zA-Z0-9_-]+)", path)
            if m_job:
                job = importer.get_job(m_job.group(1))
                if not job:
                    self._send_json({"error": "Import-Job nicht gefunden"}, status=404)
                else:
                    if job.get("status") in ("done", "partial"):
                        for uid in job.get("updatedBookIds", []):
                            EPUB_CACHE.invalidate(uid)
                    self._send_json(job)
                return

            if path == "/ext-bridge":
                scan_id = html.escape((qs.get("scanId") or [""])[0])
                bridge_html = f"""<!doctype html>
<html lang="de"><head><meta charset="utf-8"><title>InkVault Extension-Brücke</title>
<style>
  body {{ margin:0; background:#000; color:#e6e8f0; font-family:system-ui,-apple-system,sans-serif; display:grid; place-items:center; min-height:100vh; }}
  .card {{ background:#0d0e14; border:1px solid #232635; border-radius:16px; padding:28px 32px; max-width:440px; text-align:center; box-shadow:0 20px 60px rgba(0,0,0,.7); }}
  h1 {{ margin:0 0 10px; font-size:18px; color:#38bdf8; }}
  p {{ margin:0; font-size:13.5px; color:#9ba3b8; line-height:1.5; }}
  .warn {{ color:#fbbf24; margin-top:14px; display:none; }}
</style></head><body>
<div class="card">
  <h1>✨ InkVault Extension-Brücke aktiv</h1>
  <p id="msg">Verbinde mit der InkVault Browser-Extension…<br>Dieser Tab schließt sich automatisch, sobald der Vorgang fertig ist.</p>
  <p id="warn" class="warn">⚠ InkVault Browser-Extension nicht erkannt.<br>Bitte unter <code>opera://extensions</code> / <code>chrome://extensions</code> die InkVault-Extension neu laden.</p>
</div>
<script>
  const sid = "{scan_id}";
  setTimeout(async () => {{
    try {{
      const r = await fetch("/api/ext/task/" + encodeURIComponent(sid));
      const d = await r.json();
      if (d && d.status === "waiting_extension") {{
        document.getElementById("warn").style.display = "block";
      }}
    }} catch {{}}
  }}, 3500);
</script></body></html>"""
                self._send_bytes(bridge_html.encode("utf-8"), "text/html; charset=utf-8", cache_control="no-store")
                return

            m_ext_task = re.fullmatch(r"/api/ext/task/([a-zA-Z0-9_-]+)", path)
            if m_ext_task:
                tid = m_ext_task.group(1)
                with EXT_TASKS_LOCK:
                    task = EXT_TASKS.get(tid)
                    snap = {k: v for k, v in task.items() if k not in ("event", "browserBook")} if task else None
                if not snap:
                    self._send_json({"error": "Extension-Task nicht gefunden"}, status=404)
                else:
                    self._send_json(snap)
                return

            if path == "/api/catalog/search":
                source = (qs.get("source") or ["gutenberg"])[0].strip()
                q = (qs.get("q") or [""])[0].strip()
                feed_url = (qs.get("feedUrl") or [""])[0].strip()
                try:
                    page = max(1, int((qs.get("page") or ["1"])[0]))
                except ValueError:
                    page = 1
                if source == "gutenberg":
                    res = catalog.search_gutenberg(q, page=page)
                elif source == "standard_ebooks":
                    res = catalog.search_standard_ebooks(q, page=page)
                elif source == "archive_org":
                    res = catalog.search_archive_org(q, page=page)
                elif source == "opds":
                    res = {"items": catalog.search_opds_feed(feed_url, q), "hasMore": False}
                else:
                    res = catalog.search_gutenberg(q, page=page)
                self._send_json({"ok": True, "source": source, "page": page, "items": res["items"], "hasMore": bool(res.get("hasMore"))})
                return

            if path == "/api/catalog/archive-files":
                ident = (qs.get("id") or [""])[0].strip()
                epubs = catalog.list_archive_epubs(ident)
                self._send_json({"ok": True, "identifier": ident, "files": epubs})
                return

            if path == "/api/catalog/opds":
                with STATE_LOCK:
                    feeds = list(APP_STATE.get("opds_feeds") or [])
                self._send_json({"ok": True, "feeds": feeds})
                return

            m_cover = re.fullmatch(r"/api/cover/(\d+)", path)
            if m_cover:
                book_id = int(m_cover.group(1))
                cover_file = resolve_cover_file(book_id)
                if cover_file and cover_file.exists():
                    self._send_bytes(cover_file.read_bytes(), "image/jpeg", cache_control="no-cache")
                else:
                    self._send_json({"error": "Kein Cover vorhanden"}, status=404)
                return

            m_manifest = re.fullmatch(r"/api/book/(\d+)/manifest", path)
            if m_manifest:
                book_id = int(m_manifest.group(1))
                book = EPUB_CACHE.get(book_id)
                bid_str = str(book_id)
                with STATE_LOCK:
                    prog = APP_STATE.get("progress", {}).get(bid_str, {})
                    bms = list(APP_STATE.get("bookmarks", {}).get(bid_str, []))
                    hls = list(APP_STATE.get("highlights", {}).get(bid_str, []))
                    cols = list(APP_STATE.get("collections", {}).get(bid_str, []))
                    src_url = APP_STATE.get("source_urls", {}).get(bid_str, "")
                    is_fav = bid_str in set(str(x) for x in APP_STATE.get("favorites", []))
                next_book = find_next_book_in_series(book_id)
                self._send_json(
                    {
                        "id": book_id,
                        "title": book.title,
                        "totalChapters": len(book.chapters),
                        "chapters": [{"index": c["index"], "title": c["title"]} for c in book.chapters],
                        "toc": book.toc,
                        "progress": prog,
                        "bookmarks": bms,
                        "highlights": hls,
                        "collections": cols,
                        "sourceUrl": src_url,
                        "favorite": is_fav,
                        "nextBook": next_book,
                    }
                )
                return

            m_search = re.fullmatch(r"/api/book/(\d+)/search", path)
            if m_search:
                book_id = int(m_search.group(1))
                q = (qs.get("q") or [""])[0]
                book = EPUB_CACHE.get(book_id)
                self._send_json(book.search_text(q))
                return

            m_chapter = re.fullmatch(r"/api/book/(\d+)/chapter/(\d+)", path)
            if m_chapter:
                book_id = int(m_chapter.group(1))
                ch_idx = int(m_chapter.group(2))
                book = EPUB_CACHE.get(book_id)
                data = book.get_chapter_html(ch_idx)
                self._send_json(data)
                return

            m_asset = re.fullmatch(r"/api/book/(\d+)/asset/(.+)", path)
            if m_asset:
                book_id = int(m_asset.group(1))
                asset_rel = urllib.parse.unquote(m_asset.group(2))
                book = EPUB_CACHE.get(book_id)
                data, ctype = book.get_asset(asset_rel)
                self._send_bytes(data, ctype)
                return

            self._send_json({"error": "Not found"}, status=404)
        except FileNotFoundError as e:
            self._send_json({"error": str(e)}, status=404)
        except Exception as e:
            self._send_json({"error": str(e)}, status=500)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        try:
            if path == "/api/import/upload-file":
                import tempfile

                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 200 * 1024 * 1024:
                    self._send_json({"error": "Ungültige Dateigröße (max. 200 MB)."}, status=400)
                    return
                raw_bytes = self.rfile.read(length)
                fname = urllib.parse.unquote(self.headers.get("X-Filename") or "upload.epub")
                fname = os.path.basename(fname) or "upload.epub"
                tmp_dir = Path(tempfile.mkdtemp(prefix="inkvault_drop_"))
                try:
                    tmp_file = tmp_dir / fname
                    tmp_file.write_bytes(raw_bytes)
                    res = importer.import_local_file(
                        tmp_file,
                        get_library_path(),
                        library_mode=get_library_mode(),
                    )
                    self._send_json(res)
                finally:
                    shutil.rmtree(tmp_dir, ignore_errors=True)
                return

            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            body = json.loads(raw.decode("utf-8"))

            if path == "/api/update/install":
                asset_url = str(body.get("assetUrl") or "").strip()
                res = start_auto_update_install(asset_url)
                self._send_json(res)
                return

            if path == "/api/books/update-all":
                books = list_books()
                req_ids = body.get("bookIds")
                req_id_set = {int(x) for x in req_ids} if isinstance(req_ids, list) and req_ids else None
                targets = []
                for b in books:
                    if req_id_set is not None and int(b["id"]) not in req_id_set:
                        continue
                    if b.get("sourceUrl") and (b.get("format") or "EPUB").upper() == "EPUB":
                        try:
                            _, epub_path = resolve_book_paths(b["id"])
                            targets.append(
                                {
                                    "bookId": b["id"],
                                    "title": b["title"],
                                    "sourceUrl": b["sourceUrl"],
                                    "epubPath": str(epub_path),
                                }
                            )
                        except Exception:
                            continue
                if not targets:
                    self._send_json({"error": "Keine ausgewählten Bücher mit gespeicherter Quell-URL gefunden."}, status=400)
                    return
                job_id = importer.start_update_all_job(
                    targets=targets,
                    lib_path=get_library_path(),
                    library_mode=get_library_mode(),
                    before_replace_fn=EPUB_CACHE.invalidate,
                    force_full_refresh=bool(body.get("forceRefresh", False)),
                    browser_fetch_fn=lambda url, on_log=None, on_progress=None, existing_count=0, existing_titles=None, cancel_event=None: run_browser_extension_book_fetch(
                        url,
                        on_log=on_log,
                        on_progress=on_progress,
                        port=self.server.server_port,
                        existing_count=existing_count,
                        existing_titles=existing_titles,
                        cancel_event=cancel_event,
                    ),
                )
                self._send_json({"ok": True, "jobId": job_id, "count": len(targets)})
                return

            if path == "/api/books/check-sequels":
                books = list_books()
                with STATE_LOCK:
                    src_map = dict(APP_STATE.get("source_urls", {}))
                req_ids = set(str(x) for x in (body.get("bookIds") or []))
                targets = []
                for b in books:
                    if req_ids and str(b["id"]) not in req_ids:
                        continue
                    u = src_map.get(str(b["id"]), "").strip()
                    if u:
                        targets.append({"id": b["id"], "title": b["title"], "authors": b.get("authors") or "", "series": b.get("series") or "", "url": u})
                found_sequels = _discover_new_sequels(targets)
                self._send_json({"ok": True, "checked": len(targets), "sequels": found_sequels})
                return

            if path == "/api/books/check-sequels-via-extension":
                import webbrowser

                books = list_books()
                with STATE_LOCK:
                    src_map = dict(APP_STATE.get("source_urls", {}))
                req_ids = set(str(x) for x in (body.get("bookIds") or []))
                targets = []
                for b in books:
                    if req_ids and str(b["id"]) not in req_ids:
                        continue
                    u = src_map.get(str(b["id"]), "").strip()
                    if u:
                        targets.append({"id": b["id"], "title": b["title"], "authors": b.get("authors") or "", "series": b.get("series") or "", "url": u})
                if not targets:
                    self._send_json({"error": "Keine ausgewählten Storys mit Quell-URL vorhanden."}, status=400)
                    return
                scan_id = uuid.uuid4().hex[:12]
                with EXT_TASKS_LOCK:
                    EXT_TASKS[scan_id] = {
                        "id": scan_id,
                        "status": "waiting_extension",
                        "progress": 5,
                        "message": "Öffne Browser für InkVault-Extension…",
                        "urls": [t["url"] for t in targets],
                        "targets": targets,
                        "checked": len(targets),
                        "sequels": [],
                        "cookiesByDomain": {},
                        "createdAt": int(time.time()),
                    }
                if not body.get("skipBrowserOpen"):
                    port = self.server.server_address[1]
                    webbrowser.open(f"http://127.0.0.1:{port}/ext-bridge?scanId={scan_id}")
                self._send_json({"ok": True, "scanId": scan_id, "checked": len(targets)})
                return

            m_job_cancel = re.fullmatch(r"/api/import/cancel/([a-zA-Z0-9_-]+)", path)
            if m_job_cancel:
                jid = m_job_cancel.group(1)
                cancelled = importer.cancel_job(jid)
                with EXT_TASKS_LOCK:
                    for t in EXT_TASKS.values():
                        if t.get("status") in ("waiting", "waiting_extension", "scanning"):
                            t["cancelled"] = True
                            t["status"] = "cancelled"
                            t["message"] = "⏹ Vorgang gestoppt — schließe Browser-Tabs…"
                            ev = t.get("event")
                            if ev:
                                ev.set()
                bring_app_to_front()
                self._send_json({"ok": True, "cancelled": cancelled})
                return

            m_ext_cancel = re.fullmatch(r"/api/ext/task/([a-zA-Z0-9_-]+)/cancel", path)
            if m_ext_cancel:
                tid = m_ext_cancel.group(1)
                with EXT_TASKS_LOCK:
                    task = EXT_TASKS.get(tid)
                    if task:
                        task["cancelled"] = True
                        task["status"] = "cancelled"
                        task["message"] = "⏹ Vorgang gestoppt — schließe Browser-Tabs…"
                        ev = task.get("event")
                        if ev:
                            ev.set()
                bring_app_to_front()
                self._send_json({"ok": True})
                return

            m_ext_prog = re.fullmatch(r"/api/ext/task/([a-zA-Z0-9_-]+)/progress", path)
            if m_ext_prog:
                tid = m_ext_prog.group(1)
                with EXT_TASKS_LOCK:
                    task = EXT_TASKS.get(tid)
                    if not task:
                        self._send_json({"error": "Task nicht gefunden", "cancelled": True}, status=404)
                        return
                    is_canc = bool(task.get("cancelled"))
                    if not is_canc:
                        if body.get("status"):
                            task["status"] = str(body["status"])
                        if "progress" in body:
                            task["progress"] = int(body["progress"])
                        if body.get("message"):
                            task["message"] = str(body["message"])
                self._send_json({"ok": True, "cancelled": is_canc})
                return

            m_ext_done = re.fullmatch(r"/api/ext/task/([a-zA-Z0-9_-]+)/complete", path)
            if m_ext_done:
                tid = m_ext_done.group(1)
                with EXT_TASKS_LOCK:
                    task = EXT_TASKS.get(tid)
                    if not task:
                        self._send_json({"error": "Task nicht gefunden"}, status=404)
                        return
                    action = task.get("action") or "sequel_scan"
                    targets = list(task.get("targets") or [])
                if action in ("fetch_url", "fetch_ao3"):
                    with EXT_TASKS_LOCK:
                        task = EXT_TASKS.get(tid)
                        if task:
                            task["result"] = {
                                "ao3Download": body.get("ao3Download"),
                                "data": body.get("data"),
                                "finalUrl": body.get("finalUrl") or "",
                                "cookiesByDomain": body.get("cookiesByDomain") or {},
                                "ok": bool(body.get("ok") or body.get("ao3Download")),
                            }
                            task["error"] = str(body.get("error") or "")
                            task["status"] = "error" if task["error"] else "done"
                            task["progress"] = 100
                            ev = task.get("event")
                            if ev:
                                ev.set()
                    self._send_json({"ok": True})
                    return
                if action == "update_book":
                    with EXT_TASKS_LOCK:
                        task = EXT_TASKS.get(tid)
                        if task:
                            task["browserBook"] = body.get("browserBook")
                            task["error"] = str(body.get("error") or "")
                            task["status"] = "error" if task["error"] else "done"
                            task["progress"] = 100
                            ev = task.get("event")
                            if ev:
                                ev.set()
                    bring_app_to_front()
                    self._send_json({"ok": True})
                    return
                tab_html = body.get("tabHtmlByUrl") or {}
                cookies = body.get("cookiesByDomain") or {}
                sequels = _discover_new_sequels(targets, tab_html_by_url=tab_html, cookies_by_domain=cookies)
                with EXT_TASKS_LOCK:
                    task = EXT_TASKS.get(tid)
                    if task:
                        task["sequels"] = sequels
                        task["cookiesByDomain"] = cookies
                        task["status"] = "done"
                        task["progress"] = 100
                        task["message"] = (
                            f"✨ {len(sequels)} neue Fortsetzung(en) gefunden!"
                            if sequels
                            else f"✓ {len(targets)} Story(s) über Browser-Extension geprüft — keine neuen Sequels gefunden."
                        )
                bring_app_to_front()
                self._send_json({"ok": True, "sequels": sequels})
                return

            if path == "/api/progress":
                book_id = str(body["bookId"])
                with STATE_LOCK:
                    APP_STATE.setdefault("progress", {})[book_id] = {
                        "chapterIndex": int(body.get("chapterIndex", 0)),
                        "totalChapters": int(body.get("totalChapters", 1)),
                        "scrollRatio": float(body.get("scrollRatio", 0.0)),
                        "chapterTitle": str(body.get("chapterTitle", "")),
                        "updatedAt": int(time.time()),
                    }
                save_state()
                self._send_json({"ok": True})
                return

            if path == "/api/favorite":
                book_id = str(body["bookId"])
                fav = bool(body.get("favorite", True))
                with STATE_LOCK:
                    favs = set(str(x) for x in APP_STATE.get("favorites", []))
                    if fav:
                        favs.add(book_id)
                    else:
                        favs.discard(book_id)
                    APP_STATE["favorites"] = sorted(favs)
                save_state()
                self._send_json({"ok": True, "favorite": fav})
                return

            if path == "/api/ext/log":
                line = str(body.get("line") or "")
                reset = bool(body.get("reset", False))
                with EXT_LOG_LOCK:
                    try:
                        if reset:
                            EXT_LOG_FILE.write_text(line + ("\n" if line else ""), encoding="utf-8")
                        else:
                            cur = EXT_LOG_FILE.read_text(encoding="utf-8", errors="ignore") if EXT_LOG_FILE.exists() else ""
                            if len(cur) < 64000:
                                EXT_LOG_FILE.write_text(cur + line + "\n", encoding="utf-8")
                    except Exception:
                        pass
                self._send_json({"ok": True})
                return

            if path == "/api/bookmark/add":
                book_id = str(body["bookId"])
                bm = {
                    "id": str(uuid.uuid4())[:8],
                    "chapterIndex": int(body.get("chapterIndex", 0)),
                    "chapterTitle": str(body.get("chapterTitle", "")),
                    "scrollRatio": float(body.get("scrollRatio", 0.0)),
                    "note": str(body.get("note", "")).strip(),
                    "createdAt": int(time.time()),
                }
                with STATE_LOCK:
                    bms = APP_STATE.setdefault("bookmarks", {}).setdefault(book_id, [])
                    bms.append(bm)
                save_state()
                self._send_json({"ok": True, "bookmark": bm, "bookmarks": bms})
                return

            if path == "/api/bookmark/delete":
                book_id = str(body["bookId"])
                bm_id = str(body.get("bookmarkId", ""))
                with STATE_LOCK:
                    bms = APP_STATE.setdefault("bookmarks", {}).get(book_id, [])
                    bms = [b for b in bms if b.get("id") != bm_id]
                    APP_STATE["bookmarks"][book_id] = bms
                save_state()
                self._send_json({"ok": True, "bookmarks": bms})
                return

            if path == "/api/highlight/add":
                book_id = str(body["bookId"])
                hl = {
                    "id": str(uuid.uuid4())[:8],
                    "chapterIndex": int(body.get("chapterIndex", 0)),
                    "chapterTitle": str(body.get("chapterTitle", "")),
                    "text": str(body.get("text", "")).strip()[:1200],
                    "note": str(body.get("note", "")).strip()[:800],
                    "color": str(body.get("color", "yellow")) if str(body.get("color", "yellow")) in ("yellow", "cyan", "purple", "green", "pink") else "yellow",
                    "createdAt": int(time.time()),
                }
                if not hl["text"]:
                    self._send_json({"error": "Kein Text markiert."}, status=400)
                    return
                with STATE_LOCK:
                    hls = APP_STATE.setdefault("highlights", {}).setdefault(book_id, [])
                    hls.append(hl)
                save_state()
                self._send_json({"ok": True, "highlight": hl, "highlights": hls})
                return

            if path == "/api/highlight/update":
                book_id = str(body["bookId"])
                hl_id = str(body.get("highlightId", ""))
                with STATE_LOCK:
                    hls = APP_STATE.setdefault("highlights", {}).get(book_id, [])
                    for h in hls:
                        if h.get("id") == hl_id:
                            if "note" in body:
                                h["note"] = str(body.get("note", "")).strip()[:800]
                            if "color" in body and body["color"] in ("yellow", "cyan", "purple", "green", "pink"):
                                h["color"] = body["color"]
                            break
                save_state()
                self._send_json({"ok": True, "highlights": hls})
                return

            if path == "/api/highlight/delete":
                book_id = str(body["bookId"])
                hl_id = str(body.get("highlightId", ""))
                with STATE_LOCK:
                    hls = APP_STATE.setdefault("highlights", {}).get(book_id, [])
                    hls = [h for h in hls if h.get("id") != hl_id]
                    APP_STATE["highlights"][book_id] = hls
                save_state()
                self._send_json({"ok": True, "highlights": hls})
                return

            if path == "/api/collections/set-book":
                book_id = str(body["bookId"])
                cols = [str(c).strip() for c in (body.get("collections") or []) if str(c).strip()]
                cols = list(dict.fromkeys(cols))
                with STATE_LOCK:
                    APP_STATE.setdefault("collections", {})[book_id] = cols
                    cc = list(APP_STATE.get("custom_collections", []))
                    for c in cols:
                        if c not in cc:
                            cc.append(c)
                    APP_STATE["custom_collections"] = cc
                save_state()
                self._send_json({"ok": True, "collections": cols, "custom_collections": cc})
                return

            if path == "/api/collections/manage":
                action = str(body.get("action", "")).strip()
                name = str(body.get("name", "")).strip()
                new_name = str(body.get("newName", "")).strip()
                with STATE_LOCK:
                    cc = list(APP_STATE.get("custom_collections", []))
                    col_map = APP_STATE.setdefault("collections", {})
                    if action == "create" and name:
                        if name not in cc:
                            cc.append(name)
                    elif action == "rename" and name and new_name and name != new_name:
                        cc = [new_name if c == name else c for c in cc]
                        cc = list(dict.fromkeys(cc))
                        for bid, bcols in col_map.items():
                            col_map[bid] = list(dict.fromkeys([new_name if c == name else c for c in bcols]))
                    elif action == "delete" and name:
                        cc = [c for c in cc if c != name]
                        for bid, bcols in col_map.items():
                            col_map[bid] = [c for c in bcols if c != name]
                    APP_STATE["custom_collections"] = cc
                save_state()
                self._send_json({"ok": True, "custom_collections": cc})
                return

            m_edit = re.fullmatch(r"/api/book/(\d+)/edit", path)
            if m_edit:
                import base64
                import subprocess
                import tempfile

                book_id = int(m_edit.group(1))
                bid_str = str(book_id)
                new_title = str(body.get("title") or "").strip()
                new_authors = str(body.get("authors") or "").strip()
                new_series = str(body.get("series") or "").strip()
                raw_sidx = body.get("series_index")
                new_sidx = None
                if raw_sidx is not None and str(raw_sidx).strip() != "":
                    try:
                        new_sidx = float(str(raw_sidx).replace(",", "."))
                        if new_sidx.is_integer():
                            new_sidx = int(new_sidx)
                    except ValueError:
                        new_sidx = None
                new_src_url = str(body.get("sourceUrl") or "").strip()
                cover_b64 = str(body.get("coverBase64") or "").strip()
                remove_cover = bool(body.get("removeCover", False))

                # Release any open ZipFile handle in EPUB_CACHE BEFORE Calibre/file operations (prevents WinError 32 on Windows)
                EPUB_CACHE.invalidate(book_id)

                lib_path = get_library_path()
                if get_library_mode() == "standalone":
                    db_file = lib_path / "inkvault_library.json"
                    db = json.loads(db_file.read_text(encoding="utf-8"))
                    entry = next((b for b in db.get("books", []) if int(b["id"]) == book_id), None)
                    if not entry:
                        self._send_json({"error": "Buch nicht gefunden."}, status=404)
                        return
                    if new_title:
                        entry["title"] = new_title
                    if new_authors:
                        entry["authors"] = new_authors
                    entry["series"] = new_series
                    entry["series_index"] = new_sidx if new_series else None

                    covers_dir = lib_path / "covers"
                    covers_dir.mkdir(parents=True, exist_ok=True)
                    if remove_cover and entry.get("cover"):
                        try:
                            (covers_dir / entry["cover"]).unlink(missing_ok=True)
                        except Exception:
                            pass
                        entry["cover"] = ""
                    elif cover_b64:
                        if "," in cover_b64:
                            cover_b64 = cover_b64.split(",", 1)[1]
                        cov_bytes = _normalize_cover_to_jpeg(base64.b64decode(cover_b64))
                        cov_name = f"cover_{book_id}.jpg"
                        (covers_dir / cov_name).write_bytes(cov_bytes)
                        entry["cover"] = cov_name

                    tmp_db = db_file.with_suffix(".tmp")
                    tmp_db.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")
                    tmp_db.replace(db_file)
                else:
                    # Calibre mode: use calibredb set_metadata
                    calibredb = importer.find_calibredb()
                    cmd = [calibredb, "set_metadata", "--with-library", str(lib_path), str(book_id)]
                    if new_title:
                        cmd += ["-f", f"title:{new_title}"]
                    if new_authors:
                        cmd += ["-f", f"authors:{new_authors}"]
                    cmd += ["-f", f"series:{new_series}"]
                    if new_series and new_sidx is not None:
                        cmd += ["-f", f"series_index:{new_sidx}"]
                    if remove_cover:
                        try:
                            bdir, _ = resolve_book_paths(book_id)
                            (bdir / "cover.jpg").unlink(missing_ok=True)
                        except Exception:
                            pass
                    tmp_cov = None
                    try:
                        if cover_b64:
                            if "," in cover_b64:
                                cover_b64 = cover_b64.split(",", 1)[1]
                            cov_bytes = _normalize_cover_to_jpeg(base64.b64decode(cover_b64))
                            tmp_cov = Path(tempfile.gettempdir()) / f"inkvault_cov_{book_id}_{int(time.time())}.jpg"
                            tmp_cov.write_bytes(cov_bytes)
                            cmd += ["-f", f"cover:{tmp_cov}"]
                        no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                        res = None
                        for attempt in range(2):
                            EPUB_CACHE.invalidate(book_id)
                            res = subprocess.run(cmd, capture_output=True, text=True, creationflags=no_win, timeout=30)
                            if res.returncode == 0:
                                break
                            err_out = (res.stderr or "") + "\n" + (res.stdout or "")
                            if ("WinError 32" in err_out or "in use" in err_out.lower()) and attempt == 0:
                                time.sleep(0.35)
                                continue
                            break
                        if res is None or res.returncode != 0:
                            err_out = ((res.stderr if res else "") + "\n" + (res.stdout if res else "")).strip()
                            if "another calibre program" in err_out.lower() or "calibre-server" in err_out.lower():
                                raise RuntimeError("Calibre-Desktop-App blockiert die Datenbank. Bitte Calibre kurz schließen und erneut versuchen.")
                            if "WinError 32" in err_out or "verwendet wird" in err_out.lower():
                                raise RuntimeError("Die Buchdatei wird gerade von einem anderen Programm verwendet (z. B. Calibre-Viewer). Bitte kurz schließen und erneut versuchen.")
                            raise RuntimeError(err_out[-400:] if err_out else "calibredb set_metadata fehlgeschlagen")
                    finally:
                        if tmp_cov and tmp_cov.exists():
                            tmp_cov.unlink(missing_ok=True)

                with STATE_LOCK:
                    if new_src_url:
                        APP_STATE.setdefault("source_urls", {})[bid_str] = new_src_url
                    elif "sourceUrl" in body:
                        APP_STATE.setdefault("source_urls", {}).pop(bid_str, None)
                save_state()
                EPUB_CACHE.invalidate(book_id)
                self._send_json({"ok": True})
                return

            m_del = re.fullmatch(r"/api/book/(\d+)/delete", path)
            if m_del:
                import subprocess

                book_id = int(m_del.group(1))
                bid_str = str(book_id)
                EPUB_CACHE.invalidate(book_id)
                lib_path = get_library_path()
                if get_library_mode() == "standalone":
                    db_file = lib_path / "inkvault_library.json"
                    db = json.loads(db_file.read_text(encoding="utf-8"))
                    entry = next((b for b in db.get("books", []) if int(b["id"]) == book_id), None)
                    if not entry:
                        self._send_json({"error": "Buch nicht gefunden."}, status=404)
                        return
                    try:
                        if entry.get("file"):
                            (lib_path / "books" / entry["file"]).unlink(missing_ok=True)
                        if entry.get("cover"):
                            (lib_path / "covers" / entry["cover"]).unlink(missing_ok=True)
                    except Exception:
                        pass
                    db["books"] = [b for b in db.get("books", []) if int(b["id"]) != book_id]
                    tmp_db = db_file.with_suffix(".tmp")
                    tmp_db.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")
                    tmp_db.replace(db_file)
                else:
                    calibredb = importer.find_calibredb()
                    no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                    res = subprocess.run(
                        [calibredb, "remove", "--with-library", str(lib_path), str(book_id)],
                        capture_output=True,
                        text=True,
                        creationflags=no_win,
                        timeout=30,
                    )
                    if res.returncode != 0:
                        raise RuntimeError(res.stderr.strip() or res.stdout.strip() or "calibredb remove fehlgeschlagen")

                with STATE_LOCK:
                    APP_STATE.get("progress", {}).pop(bid_str, None)
                    APP_STATE["favorites"] = [x for x in APP_STATE.get("favorites", []) if str(x) != bid_str]
                    APP_STATE.get("bookmarks", {}).pop(bid_str, None)
                    APP_STATE.get("highlights", {}).pop(bid_str, None)
                    APP_STATE.get("collections", {}).pop(bid_str, None)
                    APP_STATE.get("source_urls", {}).pop(bid_str, None)
                save_state()
                self._send_json({"ok": True})
                return

            if path == "/api/settings":
                with STATE_LOCK:
                    if isinstance(body.get("settings"), dict):
                        APP_STATE.setdefault("settings", {}).update(body["settings"])
                    if "tutorial_dismissed" in body:
                        APP_STATE["tutorial_dismissed"] = bool(body["tutorial_dismissed"])
                    if isinstance(body.get("library_path"), str) and body["library_path"].strip():
                        new_path = Path(body["library_path"].strip())
                        if (new_path / "metadata.db").exists():
                            APP_STATE["library_mode"] = "calibre"
                            APP_STATE["library_path"] = str(new_path)
                        elif (new_path / "inkvault_library.json").exists():
                            APP_STATE["library_mode"] = "standalone"
                            APP_STATE["library_path"] = str(new_path)
                        else:
                            self._send_json(
                                {"error": f"Weder Calibre (metadata.db) noch InkVault-Bibliothek in {new_path} gefunden."},
                                status=400,
                            )
                            return
                save_state()
                self._send_json({"ok": True, "state": APP_STATE})
                return

            if path == "/api/library/detach-to-standalone":
                target = Path(str(body.get("targetPath") or DEFAULT_STANDALONE_LIBRARY).strip())
                res = detach_from_calibre(target)
                self._send_json(res)
                return

            if path == "/api/library/merge-to-calibre":
                calibre_dir = Path(str(body.get("calibrePath") or DEFAULT_LIBRARY).strip())
                delete_old = bool(body.get("deleteStandalone", True))
                res = merge_into_calibre(calibre_dir, delete_standalone=delete_old)
                self._send_json(res)
                return

            if path == "/api/backup/import":
                res = import_smart_backup(body)
                self._send_json(res)
                return

            if path == "/api/sync/lan/start":
                port = int(body.get("port") or sync_server.DEFAULT_SYNC_PORT)
                st = sync_server.LAN_SYNC.start(sys.modules[__name__], port=port)
                self._send_json(st)
                return

            if path == "/api/sync/lan/stop":
                st = sync_server.LAN_SYNC.stop()
                self._send_json(st)
                return

            if path == "/api/catalog/opds/add":
                name = str(body.get("name") or "").strip()
                url = str(body.get("url") or "").strip()
                if not url.startswith(("http://", "https://")):
                    self._send_json({"error": "Bitte eine gültige http(s):// OPDS-URL eingeben."}, status=400)
                    return
                if not name:
                    name = urllib.parse.urlparse(url).hostname or "OPDS-Katalog"
                with STATE_LOCK:
                    feeds = list(APP_STATE.get("opds_feeds") or [])
                    if not any(f.get("url") == url for f in feeds):
                        feeds.append({"id": uuid.uuid4().hex[:8], "name": name, "url": url})
                    APP_STATE["opds_feeds"] = feeds
                save_state()
                self._send_json({"ok": True, "feeds": feeds})
                return

            if path == "/api/catalog/opds/delete":
                fid = str(body.get("id") or "").strip()
                with STATE_LOCK:
                    feeds = [f for f in (APP_STATE.get("opds_feeds") or []) if f.get("id") != fid]
                    APP_STATE["opds_feeds"] = feeds
                save_state()
                self._send_json({"ok": True, "feeds": feeds})
                return

            if path == "/api/catalog/import":
                import tempfile

                dl_url = str(body.get("downloadUrl") or "").strip()
                fb_url = str(body.get("fallbackUrl") or "").strip()
                title = str(body.get("title") or "").strip()
                author = str(body.get("author") or "").strip()
                if not dl_url:
                    self._send_json({"error": "Kein Download-Link vorhanden."}, status=400)
                    return
                tmp_dir = Path(tempfile.mkdtemp(prefix="inkvault_cat_"))
                try:
                    epub_file, report = catalog.download_and_verify_catalog_epub(
                        dl_url, tmp_dir, fallback_url=fb_url, title=title or "book"
                    )
                    if get_library_mode() == "standalone":
                        bid = importer.import_epub_into_standalone(
                            epub_file,
                            get_library_path(),
                            title_override=title,
                            author_override=author,
                        )
                    else:
                        bid = importer.import_epub_into_calibre(
                            epub_file,
                            get_library_path(),
                            title_override=title,
                            author_override=author,
                        )
                    self._send_json({"ok": True, "bookId": bid, "security": report})
                finally:
                    shutil.rmtree(tmp_dir, ignore_errors=True)
                return

            if path == "/api/import/local-files":
                paths = body.get("paths") or []
                if not paths:
                    self._send_json({"error": "Keine Dateien ausgewählt."}, status=400)
                    return
                imported = []
                errors = []
                for p in paths:
                    try:
                        res = importer.import_local_file(
                            Path(str(p)),
                            get_library_path(),
                            library_mode=get_library_mode(),
                        )
                        imported.append(res)
                    except Exception as e:
                        errors.append(f"{Path(str(p)).name}: {e}")
                self._send_json({"ok": len(imported) > 0, "imported": imported, "errors": errors})
                return

            m_update = re.fullmatch(r"/api/book/(\d+)/update", path)
            if m_update:
                book_id = int(m_update.group(1))
                _, epub_path = resolve_book_paths(book_id)
                bid_str = str(book_id)
                custom_url = str(body.get("sourceUrl") or "").strip()
                with STATE_LOCK:
                    if custom_url:
                        APP_STATE.setdefault("source_urls", {})[bid_str] = custom_url
                    src_url = APP_STATE.get("source_urls", {}).get(bid_str, "")
                if custom_url:
                    save_state()
                book_title = str(body.get("title") or epub_path.stem)
                job_id = importer.start_update_book_job(
                    book_id=book_id,
                    epub_path=epub_path,
                    lib_path=get_library_path(),
                    source_url=src_url,
                    book_title=book_title,
                    library_mode=get_library_mode(),
                    before_replace_fn=EPUB_CACHE.invalidate,
                    force_full_refresh=bool(body.get("forceRefresh", False)),
                    browser_fetch_fn=lambda url, on_log=None, on_progress=None, existing_count=0, existing_titles=None, cancel_event=None: run_browser_extension_book_fetch(
                        url,
                        on_log=on_log,
                        on_progress=on_progress,
                        port=self.server.server_port,
                        existing_count=existing_count,
                        existing_titles=existing_titles,
                        cancel_event=cancel_event,
                    ),
                )
                self._send_json({"ok": True, "jobId": job_id})
                return

            if path == "/api/import/scan":
                urls = body.get("urls") or []
                discover_related = bool(body.get("discoverRelated", True))
                cookies = body.get("cookiesByDomain") or {}
                tab_html = body.get("tabHtmlByUrl") or {}
                result = importer.scan_urls(
                    urls,
                    discover_related=discover_related,
                    cookies_by_domain=cookies,
                    tab_html_by_url=tab_html,
                )
                self._send_json(result)
                return

            if path == "/api/import/start":
                items = body.get("items") or []
                if not items:
                    self._send_json({"error": "Keine Einträge zum Importieren ausgewählt."}, status=400)
                    return
                series_name = str(body.get("seriesName") or "").strip()
                combine = bool(body.get("combineAsSingleBook", False))
                single_title = str(body.get("singleBookTitle") or "").strip()
                cookies = body.get("cookiesByDomain") or {}
                ao3_downloads = body.get("ao3DownloadsByUrl") or {}
                with STATE_LOCK:
                    src_map = dict(APP_STATE.get("source_urls", {}))

                def on_imported(bid: int, url: str):
                    if bid and url:
                        with STATE_LOCK:
                            APP_STATE.setdefault("source_urls", {})[str(bid)] = url
                        save_state()

                job_id = importer.start_import_job(
                    items=items,
                    lib_path=get_library_path(),
                    series_name=series_name,
                    combine_as_single_book=combine,
                    single_book_title=single_title,
                    cookies_by_domain=cookies,
                    ao3_downloads_by_url=ao3_downloads,
                    source_urls_map=src_map,
                    on_book_imported=on_imported,
                    library_mode=get_library_mode(),
                    browser_session_fetch_fn=run_browser_extension_session_fetch,
                )
                self._send_json({"ok": True, "jobId": job_id})
                return

            if path == "/api/ext/log":
                with EXT_LOG_LOCK:
                    txt = EXT_LOG_FILE.read_text(encoding="utf-8", errors="ignore") if EXT_LOG_FILE.exists() else ""
                self._send_json({"ok": True, "path": str(EXT_LOG_FILE), "log": txt})
                return

            if path == "/api/import/queue-from-extension":
                global PENDING_IMPORT
                instant = bool(body.get("instantImport", False))
                urls = body.get("urls") or []
                captured = body.get("capturedItems") or []
                browser_books = body.get("browserBooks") or []
                cookies = body.get("cookiesByDomain") or {}
                ao3_downloads = body.get("ao3DownloadsByUrl") or {}

                if instant and (urls or captured or browser_books):
                    items = []
                    if browser_books:
                        for idx, b in enumerate(browser_books, start=1):
                            items.append({
                                "url": b.get("url", ""),
                                "title": b.get("title", ""),
                                "author": b.get("author", ""),
                                "coverDataUrl": b.get("coverDataUrl", ""),
                                "chapters": b.get("chapters") or [],
                                "seriesIndex": idx,
                            })
                    elif captured:
                        for idx, c in enumerate(captured, start=1):
                            items.append({"url": c.get("url", ""), "title": c.get("title", ""), "capturedHtml": c.get("html", ""), "seriesIndex": idx})
                    else:
                        for idx, u in enumerate(urls, start=1):
                            items.append({"url": u, "title": "", "seriesIndex": idx})
                    with STATE_LOCK:
                        src_map = dict(APP_STATE.get("source_urls", {}))

                    def on_imported(bid: int, url: str):
                        if bid and url:
                            with STATE_LOCK:
                                APP_STATE.setdefault("source_urls", {})[str(bid)] = url
                            save_state()

                    job_id = importer.start_import_job(
                        items=items,
                        lib_path=get_library_path(),
                        combine_as_single_book=bool(body.get("combineAsSingleBook", False)),
                        cookies_by_domain=cookies,
                        ao3_downloads_by_url=ao3_downloads,
                        source_urls_map=src_map,
                        on_book_imported=on_imported,
                        library_mode=get_library_mode(),
                        browser_session_fetch_fn=run_browser_extension_session_fetch,
                    )
                    bring_app_to_front()
                    self._send_json({"ok": True, "instant": True, "jobId": job_id})
                    return

                with PENDING_IMPORT_LOCK:
                    PENDING_IMPORT = {
                        "urls": urls,
                        "capturedItems": captured,
                        "browserBooks": browser_books,
                        "cookiesByDomain": cookies,
                        "tabHtmlByUrl": body.get("tabHtmlByUrl") or {},
                        "ao3DownloadsByUrl": ao3_downloads,
                        "discoverRelated": bool(body.get("discoverRelated", True)),
                        "combineAsSingleBook": bool(body.get("combineAsSingleBook", False)),
                        "receivedAt": int(time.time()),
                    }
                bring_app_to_front()
                self._send_json({"ok": True, "instant": False})
                return

            self._send_json({"error": "Not found"}, status=404)
        except Exception as e:
            self._send_json({"error": str(e)}, status=500)


def create_server(port: int = DEFAULT_PORT) -> ThreadingHTTPServer:
    return ThreadingHTTPServer(("127.0.0.1", port), ReaderHandler)
