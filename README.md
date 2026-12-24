<p align="center">
  <img src="assets/icon256.png" alt="InkVault" width="96" />
</p>

<h1 align="center">InkVault</h1>

<p align="center">
  Ein schlichter AMOLED-Reader für Webnovels und E-Books – für Windows, macOS, iOS und Android.<br />
  <a href="https://github.com/TobiZone/InkVault/releases/latest"><strong>Download: Windows &amp; macOS (v1.1.0)</strong></a>
  &nbsp;·&nbsp;
  <a href="https://tobizone.github.io/InkVault/"><strong>InkVault Mobile (iOS / Android Web-App)</strong></a>
</p>

---

Ich wollte einen Reader, der bei langen Webnovels (1.000+ Kapitel) nicht laggt, echtes AMOLED-Schwarz kann, mehrere E-Book-Formate frisst, meine bestehende Calibre-Bibliothek direkt mitnutzt (oder komplett ohne Calibre läuft), sich per WLAN in beide Richtungen mit dem Handy synchronisieren lässt und beim Schließen wirklich komplett aus ist – ohne Hintergrundprozesse, Tray-Icons oder offene Terminalfenster.

## Unterstützte Formate

| Format | Windows / macOS | InkVault Mobile (iOS / Android) | Hinweis |
| :--- | :---: | :---: | :--- |
| **EPUB** | Ja | Ja | Standardformat inkl. Cover, Inhaltsverzeichnis & Bildern |
| **FB2** | Ja | Ja | FictionBook inkl. Kapiteln & Cover |
| **TXT** | Ja | Ja | Automatische Kapitelerkennung / sauberes Aufteilen langer Texte |
| **HTML / HTM** | Ja | Ja | Z. B. AO3 „Full Work“-Downloads oder gespeicherte Seiten |
| **Markdown (`.md`)** | Ja | Ja | Überschriften, Absätze & Formatierungen |
| **PDF** | Ja | Basis-Text | Auf Desktop volle Text-Extraktion; auf Mobile für unkomprimierte Text-PDFs |
| **MOBI / AZW3** | Ja (mit Calibre) | – | Wird beim Import auf Desktop automatisch in EPUB umgewandelt |

## Was drin ist

**Lesen & Navigation**
- **Infinite Scroll mit kleinem RAM-Fenster:** Kapitel laden beim Scrollen automatisch nach, im DOM bleiben aber immer nur maximal 6 Kapitel gleichzeitig.
- **Nahtloser Band-Wechsel:** Am Ende eines Serien-Bands gibt es unten einen Button, um direkt zum nächsten Teil zu springen, ohne die App neu zu laden.
- **Volltextsuche (`Strg+K`):** Durchsucht das komplette Buch über alle Kapitel. Treffer werden in einer Seitenleiste pro Kapitel angezeigt, im Text markiert und lassen sich per `◀ / ▶` durchsteppen (`✕` räumt die Markierungen wieder weg).
- **Zen-Modus & Lesezeichen:** Randloses Vollbild per `F`, Lesezeichen inkl. kurzer Notiz per `B` und 4 Themes (AMOLED, Dark, Sepia, Hell).

**Bibliothek & Verwaltung**
- **Weiterlesen-Banner & Filter:** Zuletzt gelesenes Buch immer ganz oben; dazu Filter (Alle, Am Lesen, Ungelesen, Fertig, Favoriten), Serien-Badges (`#1`, `#2`, `#3`) und Sortierung nach Fortschritt, Hinzugefügt, Serie oder Titel (auf-/absteigend).
- **Calibre oder Eigenständig:** Funktioniert direkt auf einer bestehenden Calibre-Bibliothek (Calibre muss dafür nicht laufen) oder komplett ohne Calibre in `Dokumente\InkVault-Bibliothek`. In der App lässt sich jederzeit per Klick zwischen beiden wechseln – beim Trennen werden alle Bücher, Cover und Lesestände kopiert, beim Zusammenführen alles sauber nach Calibre importiert.
- **JSON-Backup:** Ein-Klick-Export/Import (`inkvault-backup.json`) für Lesefortschritt, Favoriten, Lesezeichen, Quell-URLs und Einstellungen – 100 % kompatibel zwischen Desktop und InkVault Mobile.
- **Schnellstart & Hilfe:** Beim ersten Start gibt es eine kurze Basis-Tour (abschaltbar über „Nicht mehr anzeigen“), und unter *Hilfe & FAQ* sind alle Funktionen und Shortcuts erklärt.

**Story-Import & Updates (Desktop)**
- **Web-Importer:** Links von SpaceBattles, Sufficient Velocity, AO3, Questionable Questing, FanFiction.net, r/HFY u. a. lassen sich direkt als EPUB laden. AO3-Serien und verlinkte Forum-Sequels werden automatisch erkannt und chronologisch sortiert.
- **Lokaler Datei-Import:** Über *+ Importieren → Dateien wählen…* lassen sich lokale E-Books aller unterstützten Formate direkt hinzufügen.
- **In-Place Kapitel-Updates:** Über den `↻`-Button an einem Buch werden neue Kapitel direkt in die bestehende EPUB geschrieben, ohne Duplikate anzulegen oder die Leseposition zu verlieren.

---

## Installation

### Windows
1. `InkVault-Setup.exe` aus den [Releases](https://github.com/TobiZone/InkVault/releases/latest) herunterladen und starten (Python muss **nicht** installiert sein).
2. Zielordner, Bibliotheks-Modus (Calibre oder Eigenständig) und Verknüpfungen auswählen.
3. Optional am Ende den Browser für die Extension auswählen (erkennt den Windows-Standardbrowser sowie Opera GX, Opera, Chrome, Edge, Brave und Vivaldi).

Die App registriert sich ganz normal unter *Windows → Apps & Features* und lässt sich dort jederzeit sauber deinstallieren.

### macOS (MacBook)
1. `InkVault-macOS.zip` aus den [Releases](https://github.com/TobiZone/InkVault/releases/latest) herunterladen, entpacken und `InkVault.app` in den Ordner **Programme** ziehen.
2. **Wichtiger Hinweis beim ersten Start (Gatekeeper):** Da die App nicht über einen kostenpflichtigen Apple-Developer-Account notarisiert ist, zeigt macOS beim allerersten Öffnen die Meldung *„InkVault kann nicht geöffnet werden, da der Entwickler nicht verifiziert werden kann“*.  
   → Einfach **Rechtsklick auf `InkVault.app` → Öffnen** wählen und einmal bestätigen (oder unter *Systemeinstellungen → Datenschutz & Sicherheit → Dennoch öffnen*). Danach startet sie immer normal per Doppelklick.

### iOS (iPhone / iPad) & Android – InkVault Mobile
InkVault Mobile läuft als eigenständige Offline-Web-App (PWA) direkt im Browser und speichert alle Bücher, Cover und Lesestände lokal auf dem Gerät (`IndexedDB`).

1. Entweder eigenständig öffnen unter **[tobizone.github.io/InkVault](https://tobizone.github.io/InkVault/)** – oder für den direkten WLAN-Sync einfach den QR-Code aus InkVault Desktop scannen.
2. Als richtige Vollbild-App speichern:
   - **iPhone / iPad (Safari):** Unten auf *Teilen* → **„Zum Home-Bildschirm“**.
   - **Android (Chrome):** Menü (`⋮`) → **„App installieren“** / **„Zum Startbildschirm hinzufügen“**.
3. Über **„+ E-Book“** eigene Dateien (`EPUB`, `FB2`, `TXT`, `HTML`, `MD`, `PDF`) direkt vom Gerät laden und komplett offline lesen.

> **Hinweis zum Web-Scrubbing auf Handy & Tablet:** Direktes Auslesen fremder Webseiten (SpaceBattles, AO3, FF.net usw.) wird von iOS- und Android-Browsern aus Sicherheitsgründen (CORS) blockiert. Lade dir dafür entweder das fertige EPUB direkt herunter (z. B. über den Download-Button auf AO3) oder scrubbe die Story am PC/Mac und hol sie dir per **2-Wege-WLAN-Sync** aufs Handy.

---

## 2-Wege-WLAN-Sync (PC / Mac ↔ Handy & Tablet)

Ohne Cloud und ohne Account – läuft komplett im eigenen Heimnetz und ist standardmäßig **ausgeschaltet** (kein dauerhaft offener Port).

1. PC/Mac und Handy müssen im **selben WLAN** sein.
2. In InkVault Desktop oben auf **„📱 WLAN-Sync“** klicken und **„▶ Sync starten“** drücken. Es erscheinen ein **QR-Code** und eine **4-stellige Einmal-PIN**.
3. Den QR-Code mit der Handy-Kamera scannen – InkVault Mobile öffnet sich und verbindet sich automatisch mit dem PC.
4. Richtung auswählen:
   - **`⇄ Beide Richtungen (Smart Merge)`** – pro Buch gewinnt der neuere Lesestand, Lesezeichen und Favoriten werden zusammengeführt.
   - **`PC → Handy`** – übernimmt den Stand vom PC aufs Handy.
   - **`Handy → PC`** – übernimmt den Stand vom Handy auf den PC.
5. **Bücher übertragen:** Fehlende Bücher werden direkt als Listen (*„Nur auf dem PC“* / *„Nur auf dem Handy“*) angezeigt und lassen sich per 1-Klick in beide Richtungen kopieren (inkl. Datei & Cover).
6. Wenn du fertig bist, am PC auf **„■ Sync stoppen“** klicken (oder einfach InkVault schließen – der Sync-Server schaltet sich automatisch mit ab).

---

## Browser-Extension (Desktop)

Im Installationsordner liegt unter `extension/` eine passive Manifest-V3-Extension (*InkVault — Send Tabs*). Sie läuft nur, wenn man tatsächlich aufs Icon klickt (kein Background-Worker).

Damit lassen sich offene Story-Tabs inklusive der eigenen Browser-Session an InkVault schicken – entweder als Links (optional als 1-Klick-Sofort-Import) oder direkt als bereits gerendertes HTML aus dem Tab, falls eine Seite direkte Requests blockt.

## Shortcuts im Desktop-Reader

| Taste | Funktion |
| :--- | :--- |
| `Strg + K` | Volltextsuche im gesamten Buch |
| `F` | Vollbild an / aus |
| `B` | Lesezeichen setzen |
| `T` | Inhaltsverzeichnis & Lesezeichen |
| `S` | Lese-Einstellungen |
| `Esc` | Seitenleiste schließen / Vollbild verlassen |

## Selbst bauen (Entwicklung)

Voraussetzungen: Windows 10/11 oder macOS, Python 3.13+, `pip install pywebview pyinstaller pillow fanficfare beautifulsoup4 lxml requests ebooklib pypdf segno`.

<details>
<summary>Projektstruktur, lokale API &amp; Build-Befehle anzeigen</summary>

### Struktur
- `app.py` – `pywebview` Desktop-Fenster (WebView2 unter Windows, WebKit unter macOS), JS-Bridge für Vollbild & Dateidialoge.
- `reader.py` – Lokaler HTTP-Server (`127.0.0.1:8765`), Calibre/Standalone-Bibliothek, Multi-Format-Reader (`EpubBook` + `GenericBook`), Volltextsuche, Backup & Merge/Detach.
- `sync_server.py` – Optionaler, PIN-geschützter 2-Wege-WLAN-Sync-Server (`0.0.0.0:8766`) mit SVG-QR-Code & Mobile-PWA-Auslieferung.
- `importer.py` – Serien-Scanner (AO3, XenForo, Reddit/HFY), FanFicFare- & HTML-EPUB-Builder, lokaler Multi-Format-Importer inkl. MOBI/AZW3-Konvertierung, Duplikat-Schutz, In-Place-Update.
- `ui.html` – Desktop-Oberfläche.
- `mobile/` & `docs/` – Eigenständige InkVault Mobile PWA (identischer Stand; `docs/` wird über GitHub Pages ausgeliefert).
- `extension/` – Manifest-V3-Browser-Extension.
- `installer/` – Windows-Setup (`setup_app.py`, `setup_ui.html`).
- `.github/workflows/build-macos.yml` – Automatischer macOS-App-Build bei neuen Release-Tags.

### Lokale Daten
Einstellungen, Lesestände, Favoriten und Lesezeichen liegen unter Windows in `%APPDATA%\InkVault\state.json` (macOS: `~/Library/Application Support/InkVault/state.json`), damit sie bei Updates erhalten bleiben.

### Build (Windows PowerShell)
```powershell
# 1. App bauen
python -m PyInstaller --noconfirm --clean --noconsole --onedir --name InkVault `
  --icon "assets\inkvault.ico" --version-file "version_info.txt" `
  --add-data "ui.html;." --add-data "assets;assets" --add-data "extension;extension" --add-data "mobile;mobile" `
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

**v1.1.0** (2026-12-24)
- **Multi-Format-Support:** Neben EPUB jetzt auch FB2, TXT, HTML, Markdown (`.md`) und PDF (+ automatische MOBI/AZW3-Konvertierung auf Desktop mit Calibre) sowie lokaler Datei-Import
- **InkVault Mobile (iOS & Android PWA):** Eigenständiger Offline-Reader unter GitHub Pages mit IndexedDB, AMOLED-Themes, Suche, Lesezeichen & JSON-Backup
- **2-Wege-WLAN-Sync (PC/Mac ↔ Handy):** Optionaler, PIN-geschützter Sync-Server mit QR-Code, Smart-Merge / Einweg-Richtungswahl und Buch-Übertragung in beide Richtungen
- **macOS-Support:** Plattform-Anpassungen + automatischer GitHub-Actions-Build (`InkVault-macOS.zip`)

**v1.0.0** (2026-12-24)
- Erstveröffentlichung (`InkVault` + `InkVault-Setup.exe`)
- Infinite Scroll, Smooth Band-Wechsel, Volltextsuche (`Strg+K`), Zen-Vollbild (`F`), Lesezeichen (`B`)
- Story- & Reihen-Importer, In-Place Kapitel-Updates, Calibre/Standalone-Modus inkl. Merge & Trennen, JSON-Backup
- Passive Browser-Extension & Basis-Tutorial + FAQ
