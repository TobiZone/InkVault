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


def _get_window_hwnd(win=None, title: str = APP_NAME) -> int:
    if os.name != "nt":
        return 0
    try:
        if win is not None and getattr(win, "native", None) is not None:
            handle = getattr(win.native, "Handle", None)
            if handle is not None:
                h = int(handle.ToInt64()) if hasattr(handle, "ToInt64") else int(handle)
                if h:
                    return h
    except Exception:
        pass
    try:
        return int(ctypes.windll.user32.FindWindowW(None, title) or 0)
    except Exception:
        return 0


def apply_windows_dark_frame(win=None, title: str = APP_NAME):
    """Style the native Windows 10/11 titlebar & border in AMOLED dark to match InkVault instead of Windows accent color."""
    if os.name != "nt":
        return
    try:
        hwnd = _get_window_hwnd(win, title)
        if not hwnd:
            return
        dwmapi = ctypes.windll.dwmapi
        # DWMWA_USE_IMMERSIVE_DARK_MODE (20) = 1
        dark = ctypes.c_int(1)
        dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), 20, ctypes.byref(dark), ctypes.sizeof(dark))
        # DWMWA_BORDER_COLOR (34) = subtle dark border (#1e222e in BGR: 0x002e221e)
        border = ctypes.c_uint(0x002E221E)
        dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), 34, ctypes.byref(border), ctypes.sizeof(border))
        # DWMWA_CAPTION_COLOR (35) = deep AMOLED dark (#090a0f in BGR: 0x000f0a09)
        caption = ctypes.c_uint(0x000F0A09)
        dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), 35, ctypes.byref(caption), ctypes.sizeof(caption))
        # DWMWA_TEXT_COLOR (36) = clean light text (#e6e8f0 in BGR: 0x00f0e8e6)
        txt = ctypes.c_uint(0x00F0E8E6)
        dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), 36, ctypes.byref(txt), ctypes.sizeof(txt))
        # Force non-client frame repaint without blocking or moving
        SWP_NOMOVE = 0x0002
        SWP_NOSIZE = 0x0001
        SWP_NOZORDER = 0x0004
        SWP_NOACTIVATE = 0x0010
        SWP_FRAMECHANGED = 0x0020
        SWP_ASYNCWINDOWPOS = 0x4000
        ctypes.windll.user32.SetWindowPos(
            ctypes.c_void_p(hwnd), None, 0, 0, 0, 0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED | SWP_ASYNCWINDOWPOS,
        )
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
        # IMPORTANT: Never call pywebview win.restore() / win.on_top from a background thread!
        # Synchronous WinForms Control.Invoke() can deadlock the WebView2 UI thread.
        win = window_holder.get("window")
        if os.name == "nt":
            try:
                hwnd = _get_window_hwnd(win, APP_NAME)
                if hwnd:
                    user32 = ctypes.windll.user32
                    if user32.IsIconic(ctypes.c_void_p(hwnd)):
                        user32.ShowWindowAsync(ctypes.c_void_p(hwnd), 9)  # SW_RESTORE (non-blocking!)
                    HWND_TOPMOST = ctypes.c_void_p(-1)
                    HWND_NOTOPMOST = ctypes.c_void_p(-2)
                    flags = 0x0001 | 0x0002 | 0x0040 | 0x4000  # NOSIZE | NOMOVE | SHOWWINDOW | ASYNCWINDOWPOS
                    user32.SetWindowPos(ctypes.c_void_p(hwnd), HWND_TOPMOST, 0, 0, 0, 0, flags)
                    user32.SetWindowPos(ctypes.c_void_p(hwnd), HWND_NOTOPMOST, 0, 0, 0, 0, flags)
                    user32.SetForegroundWindow(ctypes.c_void_p(hwnd))
            except Exception:
                pass
        elif win:
            try:
                win.restore()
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

    def on_shown():
        apply_windows_dark_frame(window, APP_NAME)
        def _delayed_dark():
            for delay in (0.15, 0.6, 1.5):
                time.sleep(delay)
                apply_windows_dark_frame(window, APP_NAME)
        threading.Thread(target=_delayed_dark, daemon=True).start()

    window.events.shown += on_shown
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
