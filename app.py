import ctypes
import os
import sys
import threading
import time
from pathlib import Path

import webview

import reader

APP_NAME = "InkVault"
APP_ID = "InkVault.DesktopReader.1"


def set_windows_app_id():
    if os.name == "nt":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:
            pass


class DesktopBridge:
    def __init__(self, window_holder: dict):
        self._holder = window_holder
        self._is_fullscreen = False

    def toggle_fullscreen(self):
        win = self._holder.get("window")
        if win:
            win.toggle_fullscreen()
            self._is_fullscreen = not self._is_fullscreen
        return self._is_fullscreen

    def exit_fullscreen(self):
        win = self._holder.get("window")
        if win and self._is_fullscreen:
            win.toggle_fullscreen()
            self._is_fullscreen = False
        return False

    def browse_library_folder(self):
        win = self._holder.get("window")
        if not win:
            return ""
        result = win.create_file_dialog(webview.FileDialog.FOLDER)
        if result and len(result) > 0:
            return str(result[0])
        return ""

    def browse_ebook_files(self):
        win = self._holder.get("window")
        if not win:
            return []
        file_types = (
            "E-Books (*.epub;*.fb2;*.txt;*.html;*.htm;*.md;*.pdf;*.mobi;*.azw3)",
            "Alle Dateien (*.*)",
        )
        result = win.create_file_dialog(
            webview.FileDialog.OPEN,
            allow_multiple=True,
            file_types=file_types,
        )
        if result:
            return [str(p) for p in result]
        return []


def main():
    # In PyInstaller --noconsole builds, sys.stdout/stderr/stdin are None,
    # which can break libraries calling .isatty() or .write() (e.g. FanFicFare).
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    if sys.stdin is None:
        sys.stdin = open(os.devnull, "r", encoding="utf-8")

    set_windows_app_id()
    port = reader.DEFAULT_PORT
    for arg in sys.argv[1:]:
        if arg.startswith("--port="):
            port = int(arg.split("=", 1)[1])

    # Start embedded local HTTP server in daemon thread (dies cleanly when window closes)
    server = None
    try:
        server = reader.create_server(port)
        srv_thread = threading.Thread(target=server.serve_forever, daemon=True)
        srv_thread.start()
    except OSError:
        # Port already in use (another InkVault instance running)
        pass

    window_holder: dict = {}
    bridge = DesktopBridge(window_holder)

    url = f"http://127.0.0.1:{port}/"
    window = webview.create_window(
        title=APP_NAME,
        url=url,
        js_api=bridge,
        width=1280,
        height=860,
        min_size=(760, 560),
        background_color="#000000",
    )
    window_holder["window"] = window

    def bring_to_front():
        win = window_holder.get("window")
        if not win:
            return
        try:
            win.restore()
        except Exception:
            pass
        try:
            win.on_top = True
            if os.name == "nt":
                hwnd = ctypes.windll.user32.FindWindowW(None, APP_NAME)
                if hwnd:
                    ctypes.windll.user32.ShowWindow(hwnd, 9)  # SW_RESTORE
                    ctypes.windll.user32.SetForegroundWindow(hwnd)
            def _unset_top():
                time.sleep(0.25)
                try:
                    win.on_top = False
                except Exception:
                    pass
            threading.Thread(target=_unset_top, daemon=True).start()
        except Exception:
            pass

    reader.set_bring_to_front_callback(bring_to_front)

    def on_closed():
        try:
            reader.stop_lan_sync()
        except Exception:
            pass
        if server:
            try:
                server.shutdown()
                server.server_close()
            except Exception:
                pass

    window.events.closed += on_closed

    icon_ico = reader.RESOURCE_DIR / "assets" / "inkvault.ico"
    if sys.platform == "win32":
        icon_path = str(icon_ico) if icon_ico.exists() else None
    else:
        icon_path = str(reader.ICON_PNG) if reader.ICON_PNG.exists() else None
    try:
        if sys.platform == "win32":
            webview.start(icon=icon_path, gui="edgechromium")
        else:
            webview.start()
    finally:
        on_closed()
        os._exit(0)


if __name__ == "__main__":
    main()
