import base64
import ctypes
import json
import os
import shutil
import subprocess
import sys
import winreg
import zipfile
from pathlib import Path

import webview

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

if getattr(sys, "frozen", False):
    RES_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
else:
    RES_DIR = Path(__file__).resolve().parent

UI_FILE = RES_DIR / "setup_ui.html"
PAYLOAD_ZIP = RES_DIR / "inkvault_payload.zip"
ICON_PNG = RES_DIR / "icon256.png"
ICON_ICO = RES_DIR / "inkvault.ico"


def get_default_browser_progid() -> str:
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice",
        ) as k:
            val, _ = winreg.QueryValueEx(k, "ProgId")
            return str(val or "").lower()
    except Exception:
        return ""


def detect_browsers() -> list[dict]:
    local_app = Path(os.environ.get("LOCALAPPDATA", ""))
    prog_files = Path(os.environ.get("PROGRAMFILES", r"C:\Program Files"))
    prog_x86 = Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"))
    default_progid = get_default_browser_progid()

    candidates = [
        ("opera_gx", "Opera GX", [local_app / "Programs" / "Opera GX" / "opera.exe", local_app / "Programs" / "Opera GX" / "launcher.exe"], "opera://extensions", ("operagx", "opera")),
        ("opera", "Opera", [local_app / "Programs" / "Opera" / "opera.exe", local_app / "Programs" / "Opera" / "launcher.exe"], "opera://extensions", ("operastable",)),
        ("chrome", "Google Chrome", [prog_files / "Google" / "Chrome" / "Application" / "chrome.exe", prog_x86 / "Google" / "Chrome" / "Application" / "chrome.exe", local_app / "Google" / "Chrome" / "Application" / "chrome.exe"], "chrome://extensions", ("chrome",)),
        ("edge", "Microsoft Edge", [prog_x86 / "Microsoft" / "Edge" / "Application" / "msedge.exe", prog_files / "Microsoft" / "Edge" / "Application" / "msedge.exe"], "edge://extensions", ("msedge",)),
        ("brave", "Brave Browser", [prog_files / "BraveSoftware" / "Brave-Browser" / "Application" / "brave.exe", local_app / "BraveSoftware" / "Brave-Browser" / "Application" / "brave.exe"], "brave://extensions", ("brave",)),
        ("vivaldi", "Vivaldi", [local_app / "Vivaldi" / "Application" / "vivaldi.exe", prog_files / "Vivaldi" / "Application" / "vivaldi.exe"], "vivaldi://extensions", ("vivaldi",)),
    ]
    found = []
    for bid, name, paths, ext_url, prog_hints in candidates:
        exe = next((p for p in paths if p.exists()), None)
        if exe:
            is_def = any(h in default_progid for h in prog_hints)
            found.append({"id": bid, "name": name, "exe": str(exe), "extUrl": ext_url, "isDefault": is_def})
    # Sort default browser first
    found.sort(key=lambda b: (not b["isDefault"], b["name"]))
    return found


def create_shortcut(shortcut_path: Path, target_exe: Path, icon_path: Path, work_dir: Path):
    shortcut_path.parent.mkdir(parents=True, exist_ok=True)
    ps = (
        f"$s = (New-Object -ComObject WScript.Shell).CreateShortcut('{str(shortcut_path)}');"
        f"$s.TargetPath = '{str(target_exe)}';"
        f"$s.WorkingDirectory = '{str(work_dir)}';"
        f"$s.IconLocation = '{str(icon_path)},0';"
        f"$s.Description = 'InkVault — Webnovel & EPUB Reader';"
        f"$s.Save();"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=NO_WINDOW, check=True)


def register_windows_uninstaller(install_dir: Path, exe_path: Path, uninst_bat: Path):
    key_path = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\InkVault"
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path) as key:
        winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, "InkVault")
        winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, "2.3.0")
        winreg.SetValueEx(key, "Publisher", 0, winreg.REG_SZ, "InkVault")
        winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, str(install_dir))
        winreg.SetValueEx(key, "DisplayIcon", 0, winreg.REG_SZ, str(exe_path))
        winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ, f'cmd.exe /c "{uninst_bat}"')
        winreg.SetValueEx(key, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(key, "NoRepair", 0, winreg.REG_DWORD, 1)


def copy_to_clipboard(text: str):
    subprocess.run(["clip.exe"], input=text.encode("utf-16le"), creationflags=NO_WINDOW)


class SetupApi:
    def __init__(self, win_holder: dict):
        self._holder = win_holder
        self._browsers = detect_browsers()

    def get_init_info(self):
        default_dir = str(Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Programs" / "InkVault")
        logo_uri = ""
        if ICON_PNG.exists():
            b64 = base64.b64encode(ICON_PNG.read_bytes()).decode("ascii")
            logo_uri = f"data:image/png;base64,{b64}"
        calibre_dir = Path.home() / "Calibre-Bibliothek"
        return {
            "defaultDir": default_dir,
            "logoDataUri": logo_uri,
            "browsers": self._browsers,
            "calibreFound": (calibre_dir / "metadata.db").exists(),
        }

    def browse_dir(self):
        win = self._holder.get("window")
        if not win:
            return ""
        res = win.create_file_dialog(webview.FileDialog.FOLDER)
        return str(res[0]) if res else ""

    def run_install(self, install_dir_str: str, create_desktop: bool, create_startmenu: bool, lib_mode: str = "calibre"):
        logs = []
        try:
            install_dir = Path(install_dir_str).resolve()
            install_dir.mkdir(parents=True, exist_ok=True)
            logs.append(f"Zielordner: {install_dir}")

            # Configure library mode cleanly in %APPDATA%\InkVault\state.json (preserving existing progress)
            appdata_dir = Path(os.environ.get("APPDATA", str(Path.home()))) / "InkVault"
            appdata_dir.mkdir(parents=True, exist_ok=True)
            state_file = appdata_dir / "state.json"
            state = {}
            if state_file.exists():
                try:
                    state = json.loads(state_file.read_text(encoding="utf-8"))
                except Exception:
                    state = {}
            if lib_mode == "standalone":
                standalone_dir = Path.home() / "Documents" / "InkVault-Bibliothek"
                (standalone_dir / "books").mkdir(parents=True, exist_ok=True)
                (standalone_dir / "covers").mkdir(parents=True, exist_ok=True)
                lib_json = standalone_dir / "inkvault_library.json"
                if not lib_json.exists():
                    lib_json.write_text(json.dumps({"next_id": 1, "books": []}, ensure_ascii=False, indent=2), encoding="utf-8")
                state["library_mode"] = "standalone"
                state["library_path"] = str(standalone_dir)
                logs.append(f"Eigenständige InkVault-Bibliothek bereit: {standalone_dir}")
            else:
                state["library_mode"] = "calibre"
                state.setdefault("library_path", str(Path.home() / "Calibre-Bibliothek"))
                logs.append(f"Calibre-Bibliothek ausgewählt: {state['library_path']}")
            state_file.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

            if not PAYLOAD_ZIP.exists():
                raise FileNotFoundError("Installationspaket (inkvault_payload.zip) fehlt.")

            logs.append("Entpacke InkVault-Programmdateien...")
            with zipfile.ZipFile(PAYLOAD_ZIP, "r") as zf:
                zf.extractall(install_dir)

            exe_path = install_dir / "InkVault.exe"
            if not exe_path.exists():
                raise FileNotFoundError("InkVault.exe wurde nach dem Entpacken nicht gefunden.")

            # Copy extension folder to top-level <install_dir>\extension for easy access
            inner_ext = install_dir / "_internal" / "extension"
            top_ext = install_dir / "extension"
            if inner_ext.exists():
                if top_ext.exists():
                    shutil.rmtree(top_ext, ignore_errors=True)
                shutil.copytree(inner_ext, top_ext)
                logs.append(f"Browser-Extension bereitgestellt in: {top_ext}")

            if create_desktop:
                desktop_lnk = Path.home() / "Desktop" / "InkVault.lnk"
                create_shortcut(desktop_lnk, exe_path, exe_path, install_dir)
                logs.append("Desktop-Verknüpfung erstellt.")

            if create_startmenu:
                start_dir = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "InkVault"
                create_shortcut(start_dir / "InkVault.lnk", exe_path, exe_path, install_dir)
                logs.append("Startmenü-Eintrag erstellt.")

            uninst_bat = install_dir / "Uninstall-InkVault.bat"
            uninst_bat.write_text(
                "@echo off\n"
                "echo Deinstalliere InkVault...\n"
                'taskkill /F /IM InkVault.exe >nul 2>&1\n'
                'del /Q "%USERPROFILE%\\Desktop\\InkVault.lnk" >nul 2>&1\n'
                'rmdir /S /Q "%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\InkVault" >nul 2>&1\n'
                'reg delete "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\InkVault" /f >nul 2>&1\n'
                f'start "" cmd /c "timeout /t 2 >nul & rmdir /S /Q \\"{install_dir}\\""\n',
                encoding="utf-8",
            )
            register_windows_uninstaller(install_dir, exe_path, uninst_bat)
            logs.append("Windows-Deinstaller registriert (Apps & Features).")
            logs.append("Installation erfolgreich abgeschlossen!")
            return {"ok": True, "installDir": str(install_dir), "logs": logs}
        except Exception as e:
            logs.append(f"FEHLER: {e}")
            return {"ok": False, "logs": logs}

    def open_browser_extensions(self, browser_id: str, install_dir_str: str):
        ext_dir = str(Path(install_dir_str) / "extension")
        copy_to_clipboard(ext_dir)
        b = next((x for x in self._browsers if x["id"] == browser_id), None)
        if b:
            subprocess.Popen([b["exe"], b["extUrl"]], creationflags=NO_WINDOW)
        return {"ok": True, "extDir": ext_dir}

    def launch_and_close(self, install_dir_str: str):
        exe_path = Path(install_dir_str) / "InkVault.exe"
        if exe_path.exists():
            subprocess.Popen([str(exe_path)], cwd=str(install_dir_str))
        win = self._holder.get("window")
        if win:
            win.destroy()
        return {"ok": True}


def run_silent_update(install_dir: Path):
    """In-place silent update: waits for InkVault.exe to exit, extracts payload, relaunches InkVault."""
    import time

    exe_path = install_dir / "InkVault.exe"
    install_dir.mkdir(parents=True, exist_ok=True)

    # Wait briefly for InkVault.exe to close cleanly
    for _ in range(16):
        time.sleep(0.5)
        try:
            if exe_path.exists():
                with open(exe_path, "ab"):
                    pass
            break
        except PermissionError:
            continue
    else:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/IM", "InkVault.exe"], capture_output=True, creationflags=NO_WINDOW)
            time.sleep(0.8)

    if PAYLOAD_ZIP.exists():
        with zipfile.ZipFile(PAYLOAD_ZIP, "r") as zf:
            zf.extractall(install_dir)
        inner_ext = install_dir / "_internal" / "extension"
        top_ext = install_dir / "extension"
        if inner_ext.exists():
            if top_ext.exists():
                shutil.rmtree(top_ext, ignore_errors=True)
            shutil.copytree(inner_ext, top_ext)
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall\InkVault", 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, "2.3.0")
        except Exception:
            pass

    if exe_path.exists():
        subprocess.Popen([str(exe_path)], cwd=str(install_dir))


def main():
    if "--silent-update" in sys.argv:
        idx = sys.argv.index("--silent-update")
        target = Path(sys.argv[idx + 1]) if idx + 1 < len(sys.argv) else DEFAULT_INSTALL_DIR
        try:
            run_silent_update(target)
        finally:
            os._exit(0)

    if os.name == "nt":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("InkVault.Setup.1")
        except Exception:
            pass
    holder: dict = {}
    api = SetupApi(holder)
    win = webview.create_window(
        title="InkVault Setup",
        html=UI_FILE.read_text(encoding="utf-8"),
        js_api=api,
        width=680,
        height=580,
        resizable=False,
        background_color="#07070a",
    )
    holder["window"] = win
    icon_path = str(ICON_ICO) if ICON_ICO.exists() else None
    webview.start(icon=icon_path, gui="edgechromium")
    os._exit(0)


if __name__ == "__main__":
    main()
