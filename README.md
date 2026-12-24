<div align="center">

<img src="assets/icon256.png" alt="InkVault Logo" width="120" />

# InkVault

**AMOLED Desktop Webnovel & EPUB Reader für Windows — schnell, leichtgewichtig, 0 % Hintergrundlast.**

[![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?style=for-the-badge&logo=windows&logoColor=white)](https://github.com/TobiZone/InkVault/releases/latest)
[![Release v1.0.0](https://img.shields.io/badge/Release-v1.0.0-8b5cf6?style=for-the-badge)](https://github.com/TobiZone/InkVault/releases/latest)
[![Zero Daemon](https://img.shields.io/badge/Hintergrundlast-0%25%20%28Kein%20Daemon%29-38bdf8?style=for-the-badge)](#)
[![Browser Extension](https://img.shields.io/badge/Extension-Opera%20GX%20%7C%20Chrome%20%7C%20Edge%20%7C%20Brave-22c55e?style=for-the-badge)](#browser-extension)

### [⬇️ InkVault-Setup.exe herunterladen (Latest Release)](https://github.com/TobiZone/InkVault/releases/latest)

</div>

---

> **🚨 HARTE REGELN FÜR ZUKÜNFTIGE CHATS / ENTWICKLUNG:**
> 1. **README-Pflicht:** Nach **jeder** Änderung an InkVault (Code, Features, API, UI, Extension, Installer, Build-Prozess oder Dateistruktur) **MUSS diese `README.md` zwingend aktualisiert werden!**
> 2. **GitHub-Update-Pflicht (mit Nachfrage):** Nach **finalen** Änderungen/Updates an InkVault **immer beim User nachfragen**, ob die Änderungen inkl. aktualisierter `README.md`, neu gebauter `InkVault-Setup.exe`, Changelog und Release-Beschreibung direkt auf **GitHub (`TobiZone/InkVault`)** gepusht und als neues Release veröffentlicht werden sollen!

---

## ✨ Warum InkVault?

**InkVault** ist ein nativer Windows-Desktop-Reader speziell für lange Webnovels, Fanfictions und EPUB-Serien. Statt schwerer Browser-Tabs oder träger E-Book-Programme öffnet sich InkVault in einem eigenen AMOLED-Fenster (**WebView2**) — **ohne sichtbares Terminal und ohne Hintergrundprozess**. Schließt du das Fenster, fährt alles sofort zu 100 % herunter.

---

## 🚀 Features

| Bereich | Was InkVault kann |
| :--- | :--- |
| **📖 Infinite-Scroll Reader** | Nahtloses Nachladen von Kapiteln beim Scrollen mit **6-Kapitel-RAM-Fenster** (extrem niedriger RAM-Verbrauch auch bei 1.500+ Kapiteln). |
| **➡️ Smooth „Nächster Band“** | Am Ende eines Serien-Bands erscheint automatisch ein Button, der **Band #2 nahtlos im Reader** lädt — ohne harten Reload. |
| **🔍 Volltextsuche (`Strg+K`)** | Durchsucht **alle Kapitel** des gesamten EPUBs in Sekundenbruchteilen, zeigt Treffer pro Kapitel in einer Seitenleiste, markiert alle Treffer im Text und bietet einen **`◀ 2 / 10 ▶`-Stepper** (inkl. `✕` zum sauberen Schließen). |
| **⛶ Zen-Vollbild & 🔖 Lesezeichen** | Echtes randloses Vollbild per Taste **`F`**, Kapitel-Lesezeichen mit optionaler Notiz (**`B`**) und 4 Themes (**AMOLED, Dark, Sepia, Hell**). |
| **⭐ Bibliothek & Filter** | **Weiterlesen-Banner** ganz oben (1 Klick → exakt letzte Zeile), Status-Pills (*Alle / Am Lesen / Ungelesen / Fertig / ★ Favoriten*), Serien-Badges (`#1`, `#2`, `#3`) und Sortierung (*Zuletzt gelesen, Fortschritt %, Hinzugefügt am, Serie chronologisch, Titel A–Z*) mit **`↑ / ↓`-Toggle**. |
| **⬇️ Story- & Reihen-Importer** | Importiert Links von **SpaceBattles, Sufficient Velocity, AO3, Questionable Questing, FanFiction.net, r/HFY** u. v. m. direkt als EPUB. Erkennt AO3-Serien & verlinkte Forum-Sequels automatisch und sortiert sie **chronologisch**. |
| **↻ In-Place Kapitel-Updates** | Ein Klick auf `↻` an laufenden Storys prüft auf neue Kapitel und **aktualisiert die bestehende EPUB direkt in-place** — keine Duplikate, exakte Leseposition bleibt erhalten. |
| **📚 Calibre ↔ Eigenständig** | Läuft direkt auf einer **Calibre-Bibliothek** (Calibre muss **nie** offen sein!) **oder komplett eigenständig ohne Calibre** (`Dokumente\InkVault-Bibliothek`). In der App jederzeit per 1 Klick **mit Calibre mergen** (inkl. sauberem Entfernen des alten Ordners) oder **von Calibre trennen** (kopiert alle Bücher, Cover & Lesestände 1:1 mit). |
| **☁ Cloud-Feeling Backup** | 1-Klick-Export & -Import (`inkvault-backup.json`) für alle Lesestände, Favoriten, Lesezeichen, Quell-URLs & Einstellungen — mit **automatischem Titel-Matching** beim PC-Wechsel! |
| **🎓 Basis-Tutorial & ❓ FAQ** | Animiertes 5-Schritte-Schnellstart-Tutorial beim ersten Start (mit *„Nicht mehr anzeigen“* & jederzeit wiederholbar) plus vollständiges Hilfe- & FAQ-Modal direkt in der App. |

---

## 📥 Installation (Windows 10 / 11)

1. Lade die neueste **`InkVault-Setup.exe`** aus den [GitHub Releases](https://github.com/TobiZone/InkVault/releases/latest) herunter.
2. Starte `InkVault-Setup.exe` — der Custom-AMOLED-Installer führt dich in 3 Schritten durch:
   * **Schritt 1:** Zielordner wählen, **Calibre-Bibliothek** oder **Eigenständige InkVault-Bibliothek** auswählen, Desktop-/Startmenü-Verknüpfungen anhaken.
   * **Schritt 2:** Automatische Erkennung deines **Windows-Standardbrowsers** & weiterer Chromium-Browser für die optionale Browser-Extension.
   * **Schritt 3:** Installation + echter Windows-Deinstaller unter *Windows → Apps & Features*.

---

## 🧩 Browser-Extension

Die mitgelieferte Extension **`InkVault — Send Tabs`** (im Ordner `extension/` deiner Installation) ist **100 % passiv** (Manifest V3, kein Hintergrund-Worker — läuft ausschließlich beim Klick aufs Icon).

* **Kompatible Browser:** Opera GX, Opera, Google Chrome, Microsoft Edge, Brave, Vivaldi
* **Funktionen:**
  * Schickt 1 oder mehrere offene Story-Tabs **inklusive deiner eingeloggten Browser-Session** an InkVault
  * **⚡ 1-Klick Sofort-Import** (direkt in deine Bibliothek ohne Vorschau)
  * **📄 Geladenes HTML direkt aus Tabs erfassen** (funktioniert auf jeder Webseite, die du im Browser lesen kannst!)

---

## ⌨️ Tastatur-Shortcuts im Reader

| Taste | Aktion |
| :--- | :--- |
| `Strg + K` | Volltextsuche im gesamten Buch öffnen |
| `F` | Zen-Vollbild ein / aus |
| `B` | Lesezeichen an aktueller Stelle setzen |
| `T` | Inhaltsverzeichnis & Lesezeichen öffnen |
| `S` | Lese-Einstellungen (Theme, Schrift, Breite) öffnen |
| `Esc` | Drawer schließen / Vollbild verlassen |

---

<details>
<summary><strong>🛠️ Technische Architektur, API & Build-Anleitung (für Entwickler & zukünftige Chats)</strong></summary>

### Dateistruktur (`l:\Antigravity\InkVault\`)

| Datei / Ordner | Zweck |
| :--- | :--- |
| `app.py` | Nativer Windows-Desktop-Wrapper (`pywebview` / Edge WebView2, `SetCurrentProcessExplicitAppUserModelID`, JS-Bridge für Vollbild & Ordner-Dialog, sauberer Server-Shutdown beim Schließen) |
| `reader.py` | Eingebetteter HTTP-Server (`127.0.0.1:8765`, CORS aktiv), Dual-Mode-Bibliothek (`calibre` / `standalone`), EPUB-Parser & Cache, Volltextsuche, Lesezeichen, Favoriten, Smart-Backup, Merge & Detach |
| `importer.py` | Reihen-/Sequel-Scanner (AO3, XenForo Same-Author chronologisch, Reddit/r/HFY, Generic), EPUB-Engine (FanFicFare In-Process/CLI, Reddit-Wiki, Universal-HTML-Extractor), Duplikat-Schutz, In-Place Kapitel-Update (`fanficfare -u` + `calibredb add_format`), `CREATE_NO_WINDOW` |
| `ui.html` | Komplette Frontend-UI (Bibliothek, Reader, Search-Sidebar, Import-Modal, Bibliothek- & Backup-Modal, animiertes Basis-Tutorial, Hilfe- & FAQ-Modal) |
| `assets/inkvault.ico` & `icon256.png` | Transparentes abgerundetes Squircle-Icon (Konzept B) |
| `extension/` | Passive Manifest-V3-Browser-Extension (`manifest.json`, `popup.html`, `popup.js`, `icon16/48/128.png`) |
| `installer/setup_app.py` & `setup_ui.html` | Custom-AMOLED-Installer (`pywebview`), Windows-Standardbrowser-Erkennung, Calibre/Standalone-Auswahl, Shortcuts & Windows-Uninstall-Registry (`HKCU\...\Uninstall\InkVault`) |
| `version_info.txt` & `installer/setup_version.txt` | Windows-Versionsressourcen für Task-Manager & Dateieigenschaften |

### Persistenter Zustand (`%APPDATA%\InkVault\state.json`)

Speichert `library_mode`, `library_path`, `tutorial_dismissed`, `settings`, `progress`, `favorites`, `bookmarks` und `source_urls` außerhalb des Programmordners (überlebt Updates/Neuinstallationen).

### Lokale HTTP-API (`127.0.0.1:8765`)

* `GET /`, `GET /favicon.png` — UI & Icon
* `GET /api/books` — Buchliste inkl. `series`, `series_index`, `progress`, `favorite`, `bookmarkCount`, `sourceUrl`, `library_mode`, `tutorial_dismissed`
* `GET /api/cover/<id>` — Buchcover
* `GET /api/book/<id>/manifest` — Kapitel, TOC, Lesezeichen, Fortschritt & `nextBook`
* `GET /api/book/<id>/chapter/<idx>` — Bereinigtes Kapitel-HTML
* `GET /api/book/<id>/search?q=...` — Volltextsuche über alle Kapitel
* `POST /api/progress`, `/api/favorite`, `/api/bookmark/add`, `/api/bookmark/delete`, `/api/settings`
* `GET /api/backup/export` & `POST /api/backup/import` — Smart-Backup mit Titel-Matching
* `POST /api/library/detach-to-standalone` & `POST /api/library/merge-to-calibre` — Calibre ↔ Eigenständig Migration
* `POST /api/import/scan`, `/api/import/start`, `GET /api/import/status/<jobId>`, `POST /api/book/<id>/update`
* `POST /api/import/queue-from-extension` & `GET /api/import/pending`

### Build-Befehle (PowerShell, Python 3.13)

```powershell
# 1. InkVault.exe bauen
cd "l:\Antigravity\InkVault"
python -m PyInstaller --noconfirm --clean --noconsole --onedir --name InkVault `
  --icon "assets\inkvault.ico" --version-file "version_info.txt" `
  --add-data "ui.html;." --add-data "assets;assets" --add-data "extension;extension" `
  --collect-all fanficfare --collect-all webview app.py

# 2. Payload zippen & InkVault-Setup.exe bauen
Copy-Item "assets\icon256.png" "installer\icon256.png" -Force
Remove-Item "installer\inkvault_payload.zip" -ErrorAction SilentlyContinue
Compress-Archive -Path "dist\InkVault\*" -DestinationPath "installer\inkvault_payload.zip" -CompressionLevel Optimal
cd "l:\Antigravity\InkVault\installer"
python -m PyInstaller --noconfirm --clean --noconsole --onefile --name InkVault-Setup `
  --icon "..\assets\inkvault.ico" --version-file "setup_version.txt" `
  --add-data "setup_ui.html;." --add-data "icon256.png;." --add-data "inkvault_payload.zip;." `
  --collect-all webview --distpath ".." setup_app.py
```

</details>

---

## 📝 Changelog

### v1.0.0 (2026-12-24)
* Erstveröffentlichung von **InkVault** + **InkVault-Setup.exe**
* Nativer AMOLED Desktop-Reader (`pywebview` / WebView2, 0 % Hintergrundlast, Konzept-B-Icon)
* Infinite Scroll (6-Kapitel-RAM-Fenster), Smooth „Nächster Band“-Übergang, `Strg+K` Volltextsuche mit Highlighting & `◀ X/Y ▶`-Stepper, Zen-Vollbild (`F`), Kapitel-Lesezeichen (`🔖`)
* Story- & Reihen-Importer mit chronologischer Sortierung, Duplikat-Schutz & In-Place Kapitel-Updates (`↻`)
* Dual-Mode Bibliothek (**Calibre ↔ Eigenständig**) inkl. 1-Klick Merge & Trennen + Smart-JSON-Backup
* Animiertes Basis-Tutorial + vollständiges Hilfe- & FAQ-Modal
* 100 % passive Manifest-V3-Browser-Extension (Opera GX, Opera, Chrome, Edge, Brave, Vivaldi)
