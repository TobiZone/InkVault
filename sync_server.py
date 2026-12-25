import base64
import io
import json
import mimetypes
import os
import random
import re
import socket
import tempfile
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import segno

DEFAULT_SYNC_PORT = 8766


def get_local_lan_ip() -> str:
    """Detect the primary LAN IPv4 address without sending any packets."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
        finally:
            s.close()
    except Exception:
        pass
    try:
        ip = socket.gethostbyname(socket.gethostname())
        if ip and not ip.startswith("127."):
            return ip
    except Exception:
        pass
    return "127.0.0.1"


def normalize_title(title: str) -> str:
    return re.sub(r"\s+", " ", (title or "")).strip().lower()


def generate_qr_svg(url: str) -> bytes:
    qr = segno.make(url, error="m")
    buf = io.BytesIO()
    qr.save(buf, kind="svg", scale=6, border=2, dark="#111118", light="#ffffff", xmldecl=False)
    return buf.getvalue()


class LanSyncManager:
    def __init__(self):
        self._lock = threading.RLock()
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._pin: str = ""
        self._port: int = DEFAULT_SYNC_PORT
        self._ip: str = ""
        self._started_at: int = 0
        self._logs: list[dict[str, Any]] = []

    def add_log(self, msg: str):
        with self._lock:
            self._logs.append({"ts": int(time.time()), "msg": msg})
            if len(self._logs) > 40:
                self._logs = self._logs[-40:]

    def is_running(self) -> bool:
        with self._lock:
            return self._server is not None

    def get_status(self) -> dict[str, Any]:
        with self._lock:
            running = self._server is not None
            url = f"http://{self._ip}:{self._port}/mobile/?pin={self._pin}" if running else ""
            base_url = f"http://{self._ip}:{self._port}" if running else ""
            return {
                "running": running,
                "ip": self._ip,
                "port": self._port,
                "pin": self._pin,
                "url": url,
                "baseUrl": base_url,
                "hostname": socket.gethostname(),
                "startedAt": self._started_at,
                "logs": list(self._logs[-15:]),
            }

    def check_pin(self, pin: str) -> bool:
        with self._lock:
            return bool(self._pin) and (pin or "").strip() == self._pin

    def start(self, reader_mod, port: int = DEFAULT_SYNC_PORT) -> dict[str, Any]:
        with self._lock:
            if self._server is not None:
                return self.get_status()
            self._ip = get_local_lan_ip()
            self._pin = f"{random.randint(1000, 9999)}"
            self._port = port
            self._started_at = int(time.time())
            self._logs = [{"ts": self._started_at, "msg": f"WLAN-Sync gestartet auf {self._ip}:{port} (PIN: {self._pin})"}]

            manager = self

            class SyncHandler(BaseHTTPRequestHandler):
                def log_message(self, format, *args):
                    pass

                def _cors(self):
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                    self.send_header("Access-Control-Allow-Headers", "Content-Type, X-InkVault-Pin, X-Filename, X-Title, X-Authors")

                def do_OPTIONS(self):
                    self.send_response(204)
                    self._cors()
                    self.end_headers()

                def _send_json(self, obj, status=200):
                    payload = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                    self.send_response(status)
                    self._cors()
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Length", str(len(payload)))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(payload)

                def _send_bytes(self, data: bytes, ctype: str, status=200, extra_headers: dict[str, str] | None = None):
                    self.send_response(status)
                    self._cors()
                    self.send_header("Content-Type", ctype)
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("Cache-Control", "no-store")
                    if extra_headers:
                        for k, v in extra_headers.items():
                            self.send_header(k, v)
                    self.end_headers()
                    self.wfile.write(data)

                def _require_pin(self, qs: dict) -> bool:
                    pin = self.headers.get("X-InkVault-Pin") or (qs.get("pin") or [""])[0]
                    if not manager.check_pin(pin):
                        self._send_json({"error": "Ungültige Sync-PIN. Bitte prüfe die 4-stellige PIN am PC."}, status=401)
                        return False
                    return True

                def _serve_mobile_file(self, rel_path: str):
                    mobile_root: Path = reader_mod.MOBILE_DIR
                    clean = rel_path.lstrip("/") or "index.html"
                    if clean.endswith("/"):
                        clean += "index.html"
                    target = (mobile_root / clean).resolve()
                    try:
                        target.relative_to(mobile_root.resolve())
                    except ValueError:
                        self._send_json({"error": "Forbidden"}, status=403)
                        return
                    if not target.exists() or not target.is_file():
                        self._send_json({"error": "Nicht gefunden"}, status=404)
                        return
                    ctype, _ = mimetypes.guess_type(str(target))
                    if target.suffix == ".webmanifest" or target.name == "manifest.json":
                        ctype = "application/manifest+json; charset=utf-8"
                    elif target.suffix == ".js":
                        ctype = "application/javascript; charset=utf-8"
                    elif target.suffix == ".html":
                        ctype = "text/html; charset=utf-8"
                    self._send_bytes(target.read_bytes(), ctype or "application/octet-stream")

                def do_GET(self):
                    parsed = urllib.parse.urlparse(self.path)
                    path = parsed.path
                    qs = urllib.parse.parse_qs(parsed.query)

                    try:
                        # Serve InkVault Mobile PWA directly over LAN (no Mixed Content!)
                        if path == "/" or path == "/mobile" or path == "/mobile/":
                            self._serve_mobile_file("index.html")
                            return
                        if path.startswith("/mobile/"):
                            self._serve_mobile_file(path[len("/mobile/"):])
                            return
                        if path in ("/manifest.json", "/sw.js", "/icon192.png", "/icon512.png", "/favicon.png"):
                            self._serve_mobile_file(path.lstrip("/"))
                            return

                        if path == "/api/sync/ping":
                            if not self._require_pin(qs):
                                return
                            books = reader_mod.list_books()
                            self._send_json(
                                {
                                    "ok": True,
                                    "app": "InkVault",
                                    "hostname": socket.gethostname(),
                                    "bookCount": len(books),
                                    "serverTime": int(time.time()),
                                }
                            )
                            return

                        if path == "/api/sync/manifest":
                            if not self._require_pin(qs):
                                return
                            books = reader_mod.list_books()
                            with reader_mod.STATE_LOCK:
                                bms_map = dict(reader_mod.APP_STATE.get("bookmarks", {}))
                                hls_map = dict(reader_mod.APP_STATE.get("highlights", {}))
                                cols_map = dict(reader_mod.APP_STATE.get("collections", {}))
                                custom_cols = list(reader_mod.APP_STATE.get("custom_collections", []))
                                settings = dict(reader_mod.APP_STATE.get("settings", {}))
                            manifest_books = []
                            for b in books:
                                bid = str(b["id"])
                                manifest_books.append(
                                    {
                                        "id": b["id"],
                                        "title": b["title"],
                                        "normTitle": normalize_title(b["title"]),
                                        "authors": b["authors"],
                                        "series": b.get("series") or "",
                                        "series_index": b.get("series_index"),
                                        "format": b.get("format") or "EPUB",
                                        "file_size": b.get("file_size") or 0,
                                        "has_cover": bool(b.get("has_cover")),
                                        "progress": b.get("progress") or {},
                                        "favorite": bool(b.get("favorite")),
                                        "bookmarks": list(bms_map.get(bid, [])),
                                        "highlights": list(hls_map.get(bid, [])),
                                        "collections": list(cols_map.get(bid, [])),
                                        "sourceUrl": b.get("sourceUrl") or "",
                                    }
                                )
                            manager.add_log(f"Handy hat Bibliotheks-Manifest abgerufen ({len(manifest_books)} Bücher)")
                            self._send_json(
                                {
                                    "ok": True,
                                    "hostname": socket.gethostname(),
                                    "settings": settings,
                                    "custom_collections": custom_cols,
                                    "books": manifest_books,
                                }
                            )
                            return

                        m_file = re.fullmatch(r"/api/sync/book/(\d+)/file", path)
                        if m_file:
                            if not self._require_pin(qs):
                                return
                            bid = int(m_file.group(1))
                            _, book_path = reader_mod.resolve_book_paths(bid)
                            data = book_path.read_bytes()
                            ctype, _ = mimetypes.guess_type(str(book_path))
                            manager.add_log(f"Buch an Handy gesendet: {book_path.name}")
                            self._send_bytes(
                                data,
                                ctype or "application/octet-stream",
                                extra_headers={
                                    "Content-Disposition": f'attachment; filename="{urllib.parse.quote(book_path.name)}"',
                                },
                            )
                            return

                        m_cov = re.fullmatch(r"/api/sync/book/(\d+)/cover", path)
                        if m_cov:
                            if not self._require_pin(qs):
                                return
                            bid = int(m_cov.group(1))
                            cov = reader_mod.resolve_cover_file(bid)
                            if cov and cov.exists():
                                self._send_bytes(cov.read_bytes(), "image/jpeg")
                            else:
                                self._send_json({"error": "Kein Cover"}, status=404)
                            return

                        self._send_json({"error": "Not found"}, status=404)
                    except Exception as e:
                        self._send_json({"error": str(e)}, status=500)

                def do_POST(self):
                    parsed = urllib.parse.urlparse(self.path)
                    path = parsed.path
                    qs = urllib.parse.parse_qs(parsed.query)

                    try:
                        if not self._require_pin(qs):
                            return

                        if path == "/api/sync/merge":
                            length = int(self.headers.get("Content-Length", "0"))
                            body = json.loads((self.rfile.read(length) if length > 0 else b"{}").decode("utf-8"))
                            direction = body.get("direction", "both")  # "both" | "pc_to_mobile" | "mobile_to_pc"
                            mobile_books = body.get("books") or []

                            pc_books = reader_mod.list_books()
                            pc_by_norm = {normalize_title(b["title"]): b for b in pc_books}

                            updated_pc = 0
                            merged_for_mobile: dict[str, dict[str, Any]] = {}

                            with reader_mod.STATE_LOCK:
                                pc_prog_map = reader_mod.APP_STATE.setdefault("progress", {})
                                pc_favs = set(str(x) for x in reader_mod.APP_STATE.get("favorites", []))
                                pc_bms_map = reader_mod.APP_STATE.setdefault("bookmarks", {})
                                pc_hls_map = reader_mod.APP_STATE.setdefault("highlights", {})
                                pc_cols_map = reader_mod.APP_STATE.setdefault("collections", {})
                                pc_cc = list(reader_mod.APP_STATE.get("custom_collections", []))

                                # First index all mobile books by normalized title
                                mob_by_norm = {
                                    normalize_title(mb.get("title", "")): mb
                                    for mb in mobile_books
                                    if mb.get("title")
                                }

                                all_norms = set(pc_by_norm.keys()) | set(mob_by_norm.keys())
                                for norm in all_norms:
                                    pc_b = pc_by_norm.get(norm)
                                    mob_b = mob_by_norm.get(norm)
                                    if not pc_b:
                                        continue
                                    bid = str(pc_b["id"])
                                    pc_p = dict(pc_prog_map.get(bid, {}))
                                    pc_fav = bid in pc_favs
                                    pc_bms = list(pc_bms_map.get(bid, []))
                                    pc_hls = list(pc_hls_map.get(bid, []))
                                    pc_cols = list(pc_cols_map.get(bid, []))

                                    if not mob_b:
                                        merged_for_mobile[norm] = {
                                            "progress": pc_p,
                                            "favorite": pc_fav,
                                            "bookmarks": pc_bms,
                                            "highlights": pc_hls,
                                            "collections": pc_cols,
                                        }
                                        continue

                                    mob_p = dict(mob_b.get("progress") or {})
                                    mob_fav = bool(mob_b.get("favorite"))
                                    mob_bms = list(mob_b.get("bookmarks") or [])
                                    mob_hls = list(mob_b.get("highlights") or [])
                                    mob_cols = list(mob_b.get("collections") or [])

                                    if direction == "pc_to_mobile":
                                        final_p = pc_p
                                        final_fav = pc_fav
                                        final_bms = pc_bms
                                        final_hls = pc_hls
                                        final_cols = pc_cols
                                    elif direction == "mobile_to_pc":
                                        final_p = mob_p if mob_p else pc_p
                                        final_fav = mob_fav
                                        final_bms = mob_bms
                                        final_hls = mob_hls
                                        final_cols = mob_cols
                                        if final_p:
                                            pc_prog_map[bid] = final_p
                                        if final_fav:
                                            pc_favs.add(bid)
                                        else:
                                            pc_favs.discard(bid)
                                        pc_bms_map[bid] = final_bms
                                        pc_hls_map[bid] = final_hls
                                        pc_cols_map[bid] = final_cols
                                        for c in final_cols:
                                            if c not in pc_cc:
                                                pc_cc.append(c)
                                        updated_pc += 1
                                    else:
                                        # Smart 2-way merge: newer updatedAt wins for progress; union for bookmarks, highlights, collections & favorites
                                        pc_ts = int(pc_p.get("updatedAt") or 0)
                                        mob_ts = int(mob_p.get("updatedAt") or 0)
                                        if mob_p and (not pc_p or mob_ts > pc_ts):
                                            final_p = mob_p
                                            pc_prog_map[bid] = final_p
                                            updated_pc += 1
                                        else:
                                            final_p = pc_p or mob_p

                                        final_fav = pc_fav or mob_fav
                                        if final_fav and not pc_fav:
                                            pc_favs.add(bid)
                                            updated_pc += 1

                                        seen_bm = set()
                                        final_bms = []
                                        for bm in pc_bms + mob_bms:
                                            key = (
                                                int(bm.get("chapterIndex", 0)),
                                                str(bm.get("note", "")).strip(),
                                                round(float(bm.get("scrollRatio", 0.0)), 2),
                                            )
                                            if key not in seen_bm:
                                                seen_bm.add(key)
                                                final_bms.append(bm)
                                        if len(final_bms) != len(pc_bms):
                                            pc_bms_map[bid] = final_bms
                                            updated_pc += 1

                                        seen_hl = set()
                                        final_hls = []
                                        for hl in pc_hls + mob_hls:
                                            key = (
                                                int(hl.get("chapterIndex", 0)),
                                                str(hl.get("text", "")).strip(),
                                            )
                                            if key not in seen_hl:
                                                seen_hl.add(key)
                                                final_hls.append(hl)
                                        if len(final_hls) != len(pc_hls):
                                            pc_hls_map[bid] = final_hls
                                            updated_pc += 1

                                        final_cols = list(dict.fromkeys(pc_cols + mob_cols))
                                        if set(final_cols) != set(pc_cols):
                                            pc_cols_map[bid] = final_cols
                                            for c in final_cols:
                                                if c not in pc_cc:
                                                    pc_cc.append(c)
                                            updated_pc += 1

                                    merged_for_mobile[norm] = {
                                        "progress": final_p,
                                        "favorite": final_fav,
                                        "bookmarks": final_bms,
                                        "highlights": final_hls,
                                        "collections": final_cols,
                                    }

                                reader_mod.APP_STATE["favorites"] = sorted(pc_favs)
                                reader_mod.APP_STATE["custom_collections"] = pc_cc

                            if updated_pc > 0:
                                reader_mod.save_state()

                            dir_label = {"both": "Beide Richtungen", "pc_to_mobile": "PC → Handy", "mobile_to_pc": "Handy → PC"}.get(direction, direction)
                            manager.add_log(f"Sync abgeschlossen ({dir_label}): {updated_pc} Updates am PC übernommen")
                            self._send_json(
                                {
                                    "ok": True,
                                    "direction": direction,
                                    "updatedOnPc": updated_pc,
                                    "merged": merged_for_mobile,
                                }
                            )
                            return

                        if path == "/api/sync/book/upload":
                            length = int(self.headers.get("Content-Length", "0"))
                            if length <= 0 or length > 150 * 1024 * 1024:
                                self._send_json({"error": "Ungültige Dateigröße (max. 150 MB)."}, status=400)
                                return
                            raw = self.rfile.read(length)
                            fname = urllib.parse.unquote(self.headers.get("X-Filename") or "upload.epub")
                            fname = os.path.basename(fname) or "upload.epub"
                            title_ov = urllib.parse.unquote(self.headers.get("X-Title") or "")
                            author_ov = urllib.parse.unquote(self.headers.get("X-Authors") or "")

                            tmp_dir = Path(tempfile.mkdtemp(prefix="inkvault_mob_up_"))
                            try:
                                tmp_file = tmp_dir / fname
                                tmp_file.write_bytes(raw)
                                res = reader_mod.importer.import_local_file(
                                    tmp_file,
                                    reader_mod.get_library_path(),
                                    library_mode=reader_mod.get_library_mode(),
                                    title_override=title_ov,
                                    author_override=author_ov,
                                )
                                manager.add_log(f"Buch vom Handy empfangen: {res.get('title') or fname}")
                                self._send_json(res)
                            finally:
                                import shutil

                                shutil.rmtree(tmp_dir, ignore_errors=True)
                            return

                        self._send_json({"error": "Not found"}, status=404)
                    except Exception as e:
                        self._send_json({"error": str(e)}, status=500)

            self._server = ThreadingHTTPServer(("0.0.0.0", port), SyncHandler)
            self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
            self._thread.start()
            return self.get_status()

    def stop(self) -> dict[str, Any]:
        with self._lock:
            srv = self._server
            self._server = None
            self._thread = None
            self._pin = ""
            if srv:
                self._logs.append({"ts": int(time.time()), "msg": "WLAN-Sync gestoppt"})
        if srv:
            try:
                srv.shutdown()
                srv.server_close()
            except Exception:
                pass
        return {"running": False}


LAN_SYNC = LanSyncManager()
