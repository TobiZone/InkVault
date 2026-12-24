<p align="center">
  <img src="assets/icon256.png" alt="InkVault" width="96" />
</p>

<h1 align="center">InkVault</h1>

<p align="center">
  Ein schlichter AMOLED-Desktop-Reader für Webnovels und EPUBs unter Windows.<br />
  <a href="https://github.com/TobiZone/InkVault/releases/latest"><strong>Download: InkVault-Setup.exe (v1.0.0)</strong></a>
</p>

---

Ich wollte einen Windows-Reader, der bei langen Webnovels (1.000+ Kapitel) nicht laggt, echtes AMOLED-Schwarz kann, meine bestehende Calibre-Bibliothek direkt mitnutzt (oder komplett ohne Calibre läuft) und beim Schließen wirklich komplett aus ist – ohne Hintergrundprozesse, Tray-Icons oder offene Terminalfenster.

## Was drin ist

**Lesen & Navigation**
- **Infinite Scroll mit kleinem RAM-Fenster:** Kapitel laden beim Scrollen automatisch nach, im DOM bleiben aber immer nur maximal 6 Kapitel gleichzeitig.
- **Nahtloser Band-Wechsel:** Am Ende eines Serien-Bands gibt es unten einen Button, um direkt zum nächsten Teil zu springen, ohne die App neu zu laden.
- **Volltextsuche (`Strg+K`):** Durchsucht das komplette EPUB über alle Kapitel. Treffer werden in einer Seitenleiste pro Kapitel angezeigt, im Text markiert und lassen sich per `◀ / ▶` durchsteppen (`✕` räumt die Markierungen wieder weg).
- **Zen-Modus & Lesezeichen:** Randloses Vollbild per `F`, Lesezeichen inkl. kurzer Notiz per `B` und 4 Themes (AMOLED, Dark, Sepia, Hell).

**Bibliothek & Verwaltung**
- **Weiterlesen-Banner & Filter:** Zuletzt gelesenes Buch immer ganz oben; dazu Filter (Alle, Am Lesen, Ungelesen, Fertig, Favoriten), Serien-Badges (`#1`, `#2`, `#3`) und Sortierung nach Fortschritt, Hinzugefügt, Serie oder Titel (auf-/absteigend).
- **Calibre oder Eigenständig:** Funktioniert direkt auf einer bestehenden Calibre-Bibliothek (Calibre muss dafür nicht laufen) oder komplett ohne Calibre in `Dokumente\InkVault-Bibliothek`. In der App lässt sich jederzeit per Klick zwischen beiden wechseln – beim Trennen werden alle Bücher, Cover und Lesestände kopiert, beim Zusammenführen alles sauber nach Calibre importiert.
- **JSON-Backup:** Ein-Klick-Export/Import (`inkvault-backup.json`) für Lesefortschritt, Favoriten, Lesezeichen, Quell-URLs und Einstellungen. Beim Import auf einem anderen PC werden die Bücher automatisch über den Titel wieder zugeordnet.
- **Schnellstart & Hilfe:** Beim ersten Start gibt es eine kurze Basis-Tour (abschaltbar über „Nicht mehr anzeigen“), und unter *Hilfe & FAQ* sind alle Funktionen und Shortcuts erklärt.

**Story-Import & Updates**
- **Direkt-Importer:** Links von SpaceBattles, Sufficient Velocity, AO3, Questionable Questing, FanFiction.net, r/HFY u. a. lassen sich direkt als EPUB laden. AO3-Serien und verlinkte Forum-Sequels werden automatisch erkannt und chronologisch sortiert.
- **In-Place Kapitel-Updates:** Über den `↻`-Button an einem Buch werden neue Kapitel direkt in die bestehende EPUB geschrieben, ohne Duplikate anzulegen oder die Leseposition zu verlieren.

## Installation

1. `InkVault-Setup.exe` aus den [Releases](https://github.com/TobiZone/InkVault/releases/latest) herunterladen und starten.
2. Zielordner, Bibliotheks-Modus (Calibre oder Eigenständig) und Verknüpfungen auswählen.
3. Optional am Ende den Browser für die Extension auswählen (der Installer erkennt den Windows-Standardbrowser sowie Opera GX, Opera, Chrome, Edge, Brave und Vivaldi).

Die App registriert sich ganz normal unter *Windows → Apps & Features* und lässt sich dort jederzeit sauber deinstallieren.

## Browser-Extension

Im Installationsordner liegt unter `extension/` eine passive Manifest-V3-Extension (*InkVault — Send Tabs*). Sie läuft nur, wenn man tatsächlich aufs Icon klickt (kein Background-Worker).

Damit lassen sich offene Story-Tabs inklusive der eigenen Browser-Session an InkVault schicken – entweder als Links (optional als 1-Klick-Sofort-Import) oder direkt als bereits gerendertes HTML aus dem Tab, falls eine Seite direkte Requests blockt.

## Shortcuts im Reader

| Taste | Funktion |
| :--- | :--- |
| `Strg + K` | Volltextsuche im gesamten Buch |
| `F` | Vollbild an / aus |
| `B` | Lesezeichen setzen |
| `T` | Inhaltsverzeichnis & Lesezeichen |
| `S` | Lese-Einstellungen |
| `Esc` | Seitenleiste schließen / Vollbild verlassen |

## Selbst bauen (Entwicklung)

Voraussetzungen: Windows 10/11, Python 3.13+, `pip install pywebview pyinstaller pillow fanficfare beautifulsoup4 lxml requests ebooklib`.

<details>
<summary>Projektstruktur, lokale API &amp; Build-Befehle anzeigen</summary>

### Struktur
- `app.py` – `pywebview` Desktop-Fenster (WebView2), JS-Bridge für Vollbild & Ordnerauswahl, startet/stoppt den lokalen Server.
- `reader.py` – Lokaler HTTP-Server (`127.0.0.1:8765`), Calibre/Standalone-Bibliothek, EPUB-Parser, Volltextsuche, Backup & Merge/Detach.
- `importer.py` – Serien-Scanner (AO3, XenForo, Reddit/HFY), FanFicFare- & HTML-EPUB-Builder, Duplikat-Schutz, In-Place-Update.
- `ui.html` – Komplette Oberfläche.
- `extension/` – Manifest-V3-Browser-Extension.
- `installer/` – Custom-Setup (`setup_app.py`, `setup_ui.html`).

### Lokale Daten
Einstellungen, Lesestände, Favoriten und Lesezeichen liegen in `%APPDATA%\InkVault\state.json`, damit sie bei Updates erhalten bleiben.

### Build (PowerShell)
```powershell
# 1. App bauen
python -m PyInstaller --noconfirm --clean --noconsole --onedir --name InkVault `
  --icon "assets\inkvault.ico" --version-file "version_info.txt" `
  --add-data "ui.html;." --add-data "assets;assets" --add-data "extension;extension" `
  --collect-all fanficfare --collect-all webview app.py

# 2. Installer bauen
Copy-Item "assets\icon256.png" "installer\icon256.png" -Force
Remove-Item "installer\inkvault_payload.zip" -ErrorAction SilentlyContinue
Compress-Archive -Path "dist\InkVault\*" -DestinationPath "installer\inkvault_payload.zip" -CompressionLevel Optimal
cd installer
python -m PyInstaller --noconfirm --clean --noconsole --onefile --name InkVault-Setup `
  --icon "..\assets\inkvault.ico" --version-file "setup_version.txt" `
  --add-data "setup_ui.html;." --add-data "icon256.png;." --add-data "inkvault_payload.zip;." `
  --collect-all webview --distpath ".." setup_app.py
```

</details>

## Changelog

**v1.0.0** (2026-12-24)
- Erstveröffentlichung (`InkVault` + `InkVault-Setup.exe`)
- Infinite Scroll, Smooth Band-Wechsel, Volltextsuche (`Strg+K`), Zen-Vollbild (`F`), Lesezeichen (`B`)
- Story- & Reihen-Importer, In-Place Kapitel-Updates, Calibre/Standalone-Modus inkl. Merge & Trennen, JSON-Backup
- Passive Browser-Extension & Basis-Tutorial + FAQ
