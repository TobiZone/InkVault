<p align="center">
  <img src="assets/icon256.png" alt="InkVault" width="96" />
</p>

<h1 align="center">InkVault</h1>

<p align="center">
  Ein schlichter AMOLED-Reader für Webnovels und E-Books – für Windows, macOS, Android und iOS.<br />
  <a href="https://github.com/TobiZone/InkVault/releases/latest"><strong>Download: Windows, macOS &amp; Android APK (v2.0.1)</strong></a>
  &nbsp;·&nbsp;
  <a href="https://tobizone.github.io/InkVault/"><strong>iOS / Web-App öffnen</strong></a>
</p>

---

Ich wollte einen Reader, der bei langen Webnovels (1.000+ Kapitel) nicht laggt, echtes AMOLED-Schwarz kann, mehrere E-Book-Formate frisst, meine bestehende Calibre-Bibliothek direkt mitnutzt (oder komplett ohne Calibre läuft), sich per WLAN in beide Richtungen mit dem Handy synchronisieren lässt und beim Schließen wirklich komplett aus ist – ohne Hintergrundprozesse, Tray-Icons oder offene Terminalfenster.

> **100 % privat & lokal:** InkVault braucht keinen Account und keine Cloud. Alle Bücher, Lesestände, Lesezeichen, Markierungen und Sammlungen bleiben ausschließlich lokal auf deinem Gerät (auch in der Web-App über `IndexedDB` – niemand anderes sieht deine Bibliothek).

## Unterstützte Formate

| Format | Windows / macOS | InkVault Mobile (iOS / Android) | Hinweis |
| :--- | :---: | :---: | :--- |
| **EPUB** | Ja | Ja | Standardformat inkl. Cover, Inhaltsverzeichnis & Bildern |
| **FB2** | Ja | Ja | FictionBook inkl. Kapiteln & Cover |
| **TXT** | Ja | Ja | Automatische Kapitelerkennung / sauberes Aufteilen langer Texte |
| **HTML / HTM** | Ja | Ja | Z. B. AO3 „Full Work“-Downloads oder gespeicherte Seiten |
| **Markdown (`.md`)** | Ja | Ja | Überschriften, Absätze & Formatierungen |
| **PDF** | Ja | Ja | Auf Desktop & Mobile inkl. komprimierter PDFs (`FlateDecode`), Metadaten & eingebetteter Cover-Bilder |
| **MOBI / AZW3** | Ja (mit Calibre) | – | Wird beim Import auf Desktop automatisch in EPUB umgewandelt |

## Was drin ist

**Lesen & Navigation**
- **Infinite Scroll mit kleinem RAM-Fenster:** Kapitel laden beim Scrollen automatisch nach, im DOM bleiben aber immer nur maximal 10 Kapitel gleichzeitig (mit pixelgenauem Anker-Pinning ohne Scroll-Sprünge).
- **Nahtloser Band-Wechsel:** Am Ende eines Serien-Bands gibt es unten einen Button, um direkt zum nächsten Teil zu springen, ohne die App neu zu laden.
- **Volltextsuche (`Strg+K`):** Durchsucht das komplette Buch über alle Kapitel. Treffer werden in einer Seitenleiste pro Kapitel angezeigt, im Text markiert und lassen sich per `◀ / ▶` durchsteppen (`✕` räumt die Markierungen wieder weg).
- **Zen-Modus, Lesezeichen & Text-Markierungen:** Randloses Vollbild per `F`, Lesezeichen inkl. Notiz per `B`, farbige Text-Markierungen (5 Farben + Notiz) direkt im Kapitel sowie 4 Themes (AMOLED, Dark, Sepia, Hell).
- **Volle Typografie-Freiheit:** Schriftart (inkl. eigener System-Schriftarten), Schriftgröße (12–36 px), Schriftstärke, Ausrichtung (Linksbündig / Blocksatz), Zeilen-, Absatz-, Buchstaben- und Wortabstand, Textbreite, Seitenrand sowie optionales **Bionic Reading**.
- **Scroll- & Buch-Blätter-Ansicht (1 oder 2 Seiten):** Wechsle in den Lese-Einstellungen jederzeit zwischen Endlos-Scrollen und einer echten Buch-Blätter-Ansicht (Einzelseite oder 2-Seiten-Doppelseite mit Mittelachse, Pfeiltasten, Rand-Klick & Wischgeste auf Mobile).
- **Vorlesen (TTS) & Auto-Scroll / Auto-Blättern:** Eingebauter Offline-Vorleser (`V`) mit Stimmenwahl, Geschwindigkeitsregler, automatischem Kapitelwechsel und Schlaf-Timer (15–60 Min.) – unterstützt auch `<div>`/`<br>`-formatierte Webnovels mit automatischer Satz-Aufteilung. Dazu stufenloses Auto-Scroll (`A`, ab 5 px/s) im Scroll-Modus und **Auto-Blättern** (20–240 Sek. Intervall mit Countdown) in der Blätter-Ansicht.

**Bibliothek & Verwaltung**
- **Automatische Serien-Ordner & eigene Sammlungs-Ordner:** Zusammengehörige Buchreihen (z. B. Band #1, #2, #3) werden automatisch als übersichtlicher **Serien-Ordner** mit Cover-Collage gebündelt – ein Klick öffnet den Ordner und zeigt nur die Bände dieser Reihe chronologisch sortiert. Eigene Sammlungen lassen sich über **„⚙ Ordner verwalten“** frei anlegen, umbenennen und löschen.
- **Bücher bearbeiten & löschen:** Über `✎` direkt Titel, Autor, Serie, Band-Nummer, Quell-URL, Cover (JPG, PNG, WebP) und Sammlungen ändern oder Bücher sauber aus der Bibliothek entfernen (Desktop & Mobile).
- **Calibre oder Eigenständig:** Funktioniert direkt auf einer bestehenden Calibre-Bibliothek (Calibre muss dafür nicht laufen) oder komplett ohne Calibre in `Dokumente\InkVault-Bibliothek`. In der App lässt sich jederzeit per Klick zwischen beiden wechseln – beim Trennen werden alle Bücher, Cover und Lesestände kopiert, beim Zusammenführen alles sauber nach Calibre importiert.
- **JSON-Backup & Lesestatistik:** Ein-Klick-Export/Import (`inkvault-backup.json`) für Lesefortschritt, Favoriten, Lesezeichen, Markierungen, Sammlungen, Quell-URLs und Einstellungen – 100 % kompatibel zwischen Desktop und InkVault Mobile. Dazu eine kompakte Lesestatistik (gelesene Bücher, Kapitel & geschätzte Lesezeit).
- **Integrierter Auto-Updater:** Prüft beim Start unauffällig auf neue GitHub-Releases und blendet bei einem Update einen auffälligen Button im Hauptmenü ein. Auf Windows aktualisiert InkVault per **1-Klick vollautomatisch in-place** (ohne Neuinstallation; Bibliothek & Lesestände bleiben erhalten). Auf macOS, Android & iOS gibt es direkt das Changelog mit Download- bzw. Reload-Button.
- **Interaktive Spotlight-Tour & Hilfe:** Beim ersten Start führt dich eine interaktive Spotlight-Tour Schritt für Schritt direkt durch alle Buttons und Menüs der App (jederzeit wiederholbar unter *☰ Menü → Basis-Tutorial* bzw. *Anleitung* auf Mobile).

**Story-Import & Updates (Desktop)**
- **Online-Katalog („🌐 Entdecken“) & EPUB-Sicherheitscheck:** Durchsuche direkt in InkVault über 70.000 kostenlose, gemeinfreie E-Books (**Project Gutenberg**, **Standard Ebooks**, **Internet Archive**) sowie **eigene OPDS-Feeds** und importiere sie mit 1 Klick – inklusive automatischem EPUB-Sicherheitscheck (ZIP-Bomb-, Pfad-, Datei- & Script-Bereinigung).
- **Web-Importer & All-in-One Browser-Extension:** Links von SpaceBattles, Sufficient Velocity, AO3 (inkl. Login-geschützter Storys & ganzer Reihen), Questionable Questing (inkl. Login-Threads), RoyalRoad, ScribbleHub u. a. werden direkt als EPUB geladen. Über den zentralen Button der Browser-Extension greift bei Seiten wie FanFiction.net, Reddit (`r/HFY`), Webnovel oder beliebigen anderen Webseiten automatisch ein eingebauter Browser-Kapitel-Fallback über deine aktive Browser-Session.
- **Lokaler Datei-Import & Drag & Drop:** Über *+ Importieren → Dateien wählen…* oder einfach per **Drag & Drop** ins App-Fenster lassen sich lokale E-Books aller unterstützten Formate direkt hinzufügen.
- **In-Place Kapitel- & Sequel-Updates (Popup):** Über den `↻`-Button an einem Buch – oder per **„Alle Kapitel prüfen“** im eigenen Update-Popup mit Live-Fortschrittsbalken und Stopp-Button – werden nur fehlende, neue Kapitel direkt in die bestehenden EPUBs geschrieben (Delta-Update). Bei Seiten ohne direkten FanFicFare-Support (oder wenn ein Server blockiert) öffnet InkVault automatisch einen einzelnen Hintergrund-Tab über die Browser-Extension (ohne gespeicherte Browser-Tabs anzufassen), lädt neue Kapitel nach, prüft und aktualisiert dabei auch bei 0 neuen Kapiteln das Buchcover und schließt die Hilfs-Tabs danach wieder. Ein Klick auf **Stopp** bricht laufende Updates sofort ab und schließt alle temporären Browser-Tabs. Über **„Nach neuen Sequels suchen“** findet die Extension zudem neue Folgebände und importiert sie direkt in die passende Serie.

---

## Installation

> **Hinweis zu Sicherheitswarnungen & Haftungsausschluss (Windows / macOS / Android):**  
> Da InkVault ein kostenloses Hobby-Projekt ohne kostenpflichtige Entwickler-Zertifikate oder Store-Publisher-Accounts ist, zeigen Windows (SmartScreen), macOS (Gatekeeper) und Android (*„Unbekannte Quelle“*) vor der ersten Installation standardmäßig eine Warnung wegen eines „unbekannten Entwicklers“ an.  
> Ich gebe mein Wort, dass **keinerlei Malware** enthalten ist, solange du die Dateien direkt von meiner originalen GitHub-Seite (`https://github.com/TobiZone/InkVault`) herunterlädst – der komplette Quellcode ist hier frei einsehbar und lässt sich bei Bedarf auch selbst bauen. Für Dateien aus Drittquellen übernehme ich keinerlei Verantwortung. Generell gilt: Die Nutzung erfolgt auf eigene Verantwortung, ohne jegliche Garantie oder Gewährleistung – jeder entscheidet selbst, ob er dem Projekt vertraut.

### Windows
1. `InkVault-Setup.exe` aus den [Releases](https://github.com/TobiZone/InkVault/releases/latest) herunterladen und starten (Python muss **nicht** installiert sein).
2. **Hinweis beim ersten Start (Windows SmartScreen):** Da InkVault als kostenloses Hobby-Projekt kein kostenpflichtiges Code-Signing-Zertifikat hat, zeigt Windows beim allerersten Start der frisch heruntergeladenen `.exe` einmalig *„Der Computer wurde durch Windows geschützt“* → einfach **Weitere Informationen → Trotzdem ausführen** klicken. Bei späteren 1-Klick-Updates direkt aus der App erscheint diese Meldung nicht mehr.
3. Zielordner, Bibliotheks-Modus (Calibre oder Eigenständig) und Verknüpfungen auswählen.
4. Optional am Ende den Browser für die Extension auswählen (erkennt den Windows-Standardbrowser sowie Opera GX, Opera, Chrome, Edge, Brave und Vivaldi).

Die App registriert sich ganz normal unter *Windows → Apps & Features* und lässt sich dort jederzeit sauber deinstallieren.

### macOS (MacBook)
1. `InkVault-macOS.zip` aus den [Releases](https://github.com/TobiZone/InkVault/releases/latest) herunterladen, entpacken und `InkVault.app` in den Ordner **Programme** ziehen.
2. **Wichtiger Hinweis beim ersten Start (Gatekeeper):** Da die App nicht über einen kostenpflichtigen Apple-Developer-Account notarisiert ist, zeigt macOS beim allerersten Öffnen die Meldung *„InkVault kann nicht geöffnet werden, da der Entwickler nicht verifiziert werden kann“*.  
   → Einfach **Rechtsklick auf `InkVault.app` → Öffnen** wählen und einmal bestätigen (oder unter *Systemeinstellungen → Datenschutz & Sicherheit → Dennoch öffnen*). Danach startet sie immer normal per Doppelklick.

### Android (eigene App als `.apk`)
1. `InkVault-Android.apk` aus den [Releases](https://github.com/TobiZone/InkVault/releases/latest) direkt am Handy herunterladen und antippen.
2. Falls Android beim ersten Mal fragt, **„Installation aus dieser Quelle zulassen“** (für deinen Browser bzw. Dateimanager) aktivieren und auf **Installieren** tippen.
3. Fertig – InkVault landet als normale App auf deinem Startbildschirm, speichert alle Bücher offline auf dem Gerät und kann direkt per **2-Wege-WLAN-Sync** mit deinem PC/Mac synchronisieren.

> **Hinweis zum Web-Scrubbing auf Mobile:** Direktes Auslesen von Webnovel-Seiten (SpaceBattles, AO3, FF.net usw.) ist in der Mobile-Version aktuell noch nicht eingebaut – lade dir dafür entweder fertige EPUB/FB2/TXT/HTML/MD/PDF-Dateien direkt aufs Handy oder scrubbe sie am PC/Mac und hol sie per **2-Wege-WLAN-Sync** rüber.

### iOS (iPhone / iPad) – Offline-Web-App
1. **[tobizone.github.io/InkVault](https://tobizone.github.io/InkVault/)** in **Safari** öffnen (oder für direkten WLAN-Sync einfach den QR-Code in InkVault Desktop scannen).
2. Unten auf *Teilen* → **„Zum Home-Bildschirm“** tippen.
3. Danach startet InkVault im Vollbild mit eigenem Icon und funktioniert komplett offline (`IndexedDB`).

> **Warum gibt es keine eigene iOS-App im App Store?**  
> InkVault ist ein kostenloses Hobby-Projekt für alle – und ich möchte dafür möglichst keine laufenden Kosten haben. Apple verlangt für den App Store **\$99 pro Jahr** (Developer Program) und erlaubt auf iPhones keine freie App-Installation von GitHub (ohne nerviges 7-Tage-Sideloading). Über *Safari → Zum Home-Bildschirm* bekommst du auf iPhone und iPad trotzdem das komplette AMOLED-Reader-Feeling – kostenlos und ohne Ablaufdatum.

---

## 2-Wege-WLAN-Sync (PC / Mac ↔ Handy & Tablet)

Ohne Cloud und ohne Account – läuft komplett im eigenen Heimnetz und ist standardmäßig **ausgeschaltet** (kein dauerhaft offener Port).

1. PC/Mac und Handy müssen im **selben WLAN** sein.
2. In InkVault Desktop oben auf **„📱 WLAN-Sync“** klicken und **„▶ Sync starten“** drücken. Es erscheinen ein **QR-Code** und eine **4-stellige Einmal-PIN**.
3. Den QR-Code mit der Handy-Kamera scannen – InkVault Mobile öffnet sich und verbindet sich automatisch mit dem PC.
4. Richtung auswählen:
   - **`⇄ Beide Richtungen (Smart Merge)`** – pro Buch gewinnt der neuere Lesestand; Lesezeichen, Markierungen, Sammlungen und Favoriten werden sauber zusammengeführt.
   - **`PC → Handy`** – übernimmt den Stand vom PC aufs Handy.
   - **`Handy → PC`** – übernimmt den Stand vom Handy auf den PC.
5. **Bücher übertragen:** Fehlende Bücher werden direkt als Listen (*„Nur auf dem PC“* / *„Nur auf dem Handy“*) angezeigt und lassen sich per 1-Klick in beide Richtungen kopieren (inkl. Datei & Cover).
6. Wenn du fertig bist, am PC auf **„■ Sync stoppen“** klicken (oder einfach InkVault schließen – der Sync-Server schaltet sich automatisch mit ab).

---

## Browser-Extension (Desktop)

Im Installationsordner liegt unter `extension/` eine Manifest-V3-Extension (*InkVault — Send Tabs*, v2.0.1). Sie verbindet deinen Browser nahtlos mit InkVault.

Damit lassen sich offene Story-Tabs inklusive der eigenen Browser-Session an InkVault schicken – mit Live-Verbindungsstatus, Tab-Suche, Plattform-Badges (`AO3`, `SB`, `SV`, `QQ`, `RR`, `FFN`, `Reddit` u. a.), Quick-Select (*„Nur Story-Tabs“*), Duplikat-Erkennung inkl. 1-Klick-*„↻ Neue Kapitel“*-Button, Live-Fortschritt beim Sofort-Import oder direktem HTML-Capture.

## Shortcuts im Desktop-Reader

| Taste | Funktion |
| :--- | :--- |
| `Strg + K` | Volltextsuche im gesamten Buch |
| `F` | Vollbild an / aus |
| `B` | Lesezeichen setzen |
| `V` | Vorlesen (Text-to-Speech) an / aus |
| `A` | Auto-Scroll an / aus |
| `T` | Inhaltsverzeichnis, Lesezeichen & Markierungen |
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
- `.github/workflows/build-macos.yml` – Automatischer macOS-App-Build (`InkVault-macOS.zip`) bei neuen Release-Tags.
- `.github/workflows/build-android.yml` & `android-app/` – Automatischer Android-APK-Build (`InkVault-Android.apk` via Capacitor) bei neuen Release-Tags.
- `.github/workflows/retry-builds.yml` – Automatischer Neustart (bis zu 4 Versuche), falls ein macOS- oder Android-Build wegen Runner-Warteschlangen abbricht.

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
  --add-data "setup_ui.html;." --add-data "icon256.png;." --add-data "..\assets\inkvault.ico;." --add-data "inkvault_payload.zip;." `
  --collect-all webview --distpath ".." setup_app.py
```

</details>

## Changelog

**v2.0.1** (2026-12-28)
- **Fix für Seiten-Spaltenausrichtung beim Drehen (Handy & Tablet Querformat / Desktop):** Synchroner Reflow vor der Breitenberechnung, aufgerundete Padding-Messung und `visualViewport.resize`-Listener sorgen dafür, dass beim Wechseln zwischen Hochkant und Querformat sofort die exakte Seitenzahl berechnet wird und am rechten Rand kein Text abgeschnitten wird.

**v2.0.0** (2026-12-28)
- **Endlos-Scrollen auf Handy & Tablet (Mobile & Web-App):** Im Scroll-Modus lädt InkVault Mobile jetzt wie auf dem Desktop automatisch das nächste (und vorherige) Kapitel nahtlos nach – ohne je das Menü für den Kapitelwechsel öffnen zu müssen.
- **Kein Scroll-Sprung mehr nach langem Lesen (Desktop & Mobile):** Durch `overflow-anchor: none`, pixelgenaues Element-Anker-Pinning beim Entladen alter Kapitel und ein größeres RAM-Fenster (`MAX_DOM_CHAPTERS = 10` auf Desktop, `6` auf Mobile) bleibt deine gelesene Zeile auch nach Stunden am Stück exakt stehen.
- **3D-Blätter-Animation & Auto-Modus (1/2 Seiten):** Neue wählbare Blätter-Animation (**3D-Buch** mit Falz-Schatten, **Gleiten** oder **Aus**) sowie der **Auto (1/2)**-Lesemodus, der im Hochformat automatisch 1 Seite und im Querformat / auf breiten Tablets automatisch 2 Seiten wie ein aufgeschlagenes Buch anzeigt.
- **Hochkant- & Querformat-Optimierung für Handy & Tablet:** Kompakte Leisten im Querformat, Notch-/Kamera-Safe-Area links/rechts und ein dynamisches Bibliotheks-Grid (2 bis 5 Spalten je nach Breite und Ausrichtung) ohne Neuladen beim Drehen.
- **Lese-Einstellungen direkt im Hauptmenü (Desktop & Mobile):** Alle Lese-Einstellungen (Themes, Schriftart, Abstände, Buch-Ansicht, 3D-Blättern, Auto-Scroll/Auto-Blättern) lassen sich jetzt direkt aus der Bibliothek öffnen, ohne vorher ein Buch zu starten – inklusive aktualisierter Spotlight-Tour.

**v1.9.16** (2026-12-25)
- **Fix für Android-APK In-Place-Updates:** In der nativen Android-App wird der PWA-Service-Worker (`sw.js`) nicht mehr registriert (und bestehende Worker/Caches automatisch bereinigt), damit kein Hintergrund-Worker das Drüberinstallieren neuer APKs ausbremst oder alte App-Oberflächen aus dem Cache liefert.
- **Klarer Hinweis im Update-Dialog:** Kurzer Tipp vor dem Drüberinstallieren der Android-APK (App kurz schließen, bei gespeicherter Bibliothek ca. 15–30 Sek. warten).

**v1.9.15** (2026-12-25)
- **1-Klick-WLAN-Voll-Sync (Bücher & Lesestände):** Der Haupt-Sync-Button in InkVault Mobile überträgt jetzt je nach gewählter Richtung (Beide Richtungen, PC → Handy oder Handy → PC) automatisch alle fehlenden Bücher inklusive Fortschrittsanzeige und gleicht danach alle Lesestände, Favoriten, Lesezeichen, Highlights und Sammlungen in einem Durchgang ab.
- **Immer aktuelle Android-APK im Update-Dialog:** Beim Öffnen des Update-Dialogs wird das neueste Release jetzt frisch ohne Cache geladen, zeigt die genaue Zielversion direkt auf dem Download-Button an und weist klar darauf hin, falls die neue Android-APK gerade noch erstellt wird.
- **Backup-Hinweis & 1-Klick-Sicherung im Update-Dialog:** Direkter Hinweis vor dem Update, dass normale APK-Updates einfach drüberinstalliert werden können und ein Deinstallieren unter Android lokale Daten entfernt – inklusive 1-Klick-Button zum vorherigen JSON-Backup.

**v1.9.14** (2026-12-25)
- **Zweite Leseansicht – Buch-Blättern mit 1 oder 2 Seiten (Desktop, Mobile & Web-App):** In den Lese-Einstellungen lässt sich ab sofort jederzeit zwischen Endlos-Scrollen, Einzel-Seite und 2-Seiten-Buchansicht (inkl. dezenter Mittelachse, Pfeiltasten, Rand-Klick, Navigations-Buttons und Wischgeste auf Mobile) wechseln. Die Leseposition bleibt beim Modus-Wechsel erhalten.
- **Auto-Blättern (20–240 Sek.) & Sub-Pixel-Auto-Scroll ab 5 px/s:** Auto-Scroll nutzt jetzt einen Sub-Pixel-Akkumulator und scrollt auch bei niedrigen Geschwindigkeiten unter 30 px/s (ab 5 px/s) flüssig. In der Blätter-Ansicht schaltet der Auto-Scroll-Button automatisch auf Auto-Blättern mit frei einstellbarem Intervall (20–240 Sekunden) und Live-Countdown um.
- **Vorlesen (TTS) für alle Kapitelformate repariert:** Der Vorleser liest jetzt nicht nur `<p>`-Absätze, sondern auch `<div>`/`<br>`-formatierte Webnovels (z. B. SpaceBattles/XenForo/FanFicFare) komplett statt nur die Kapitelüberschriften, teilt lange Absätze sauber an Satzgrenzen auf und fängt Sprach-Engine-Fehler sauber ab.
- **Getrennte Scrollposition für Bibliothek & Buch:** Beim Scrollen im Buch verändert sich die Scrollposition der Bibliothek nicht mehr – beim Zurückkehren landest du wieder genau an deiner alten Stelle.

**v1.9.13** (2026-12-25)
- **Fix für Windows-Dateisperre beim Bearbeiten & Aktualisieren (`WinError 32`):** InkVault gibt geöffnete EPUB-Datei-Handles im internen Cache jetzt vor `calibredb`-Metadatenänderungen und In-Place-Kapitel-Updates sauber frei. Dadurch lassen sich Titel, Autor, Serie, Quell-URL und Cover auch bei gerade geöffneten Büchern unter Windows fehlerfrei speichern.
- **WebP- & PNG-Cover-Unterstützung:** Hochgeladene oder automatisch aktualisierte Cover im WebP-, PNG- oder RGBA-Format werden jetzt automatisch als saubere RGB-JPEGs konvertiert und gespeichert.

**v1.9.12** (2026-12-25)
- **Standard-Sortierung „Hinzugefügt am“ (Desktop, Mobile & Web-App):** Die Bibliothek sortiert ab sofort standardmäßig nach „Hinzugefügt am“ (neueste Bücher zuerst).
- **Favoriten immer ganz vorne:** Favorisierte Bücher und Serien-Ordner mit favorisierten Bänden werden in jeder Sortierung automatisch ganz vorne in der Bibliothek angezeigt (innerhalb geöffneter Serien-Ordner bleibt die chronologische Band-Reihenfolge erhalten).

**v1.9.11** (2026-12-25)
- **Android-Zurück-Taste & Zurück-Geste:** Der Zurück-Pfeil auf Android schließt die App jetzt nicht mehr sofort, sondern geht stufenweise eine Ebene zurück (QR-Scanner → offene Menüs/Modals → Buch mit Speichern der Leseposition → Serien-/Sammlungs-Ordner → auf der Startseite erst nach 2× Zurück beenden).
- **Kontinuierlicher Update-Check auf Mobile & Web-App:** InkVault Mobile prüft jetzt nicht mehr nur einmal beim Start, sondern automatisch beim Wiederöffnen der App sowie alle 3 Minuten auf neue Releases und aktualisiert den Update-Button live weiter.
- **Erweiterte Hilfe & FAQ (Desktop, macOS, Android & Web-App):** Alle neuen Features (Klick-Reader-Leiste, Delta-Updates, Stopp-Buttons, AO3-Serien ohne 429, gestufter Rate-Limiter, Live-Restzeit-Timer, In-App-QR-Scanner, Android-Zurück-Geste, kapitelgewichtete Serien-Prozente und nahtlose APK-Updates) sind jetzt vollständig in der durchsuchbaren Hilfe auf Desktop und Mobile dokumentiert.

**v1.9.10** (2026-12-25)
- **In-App-QR-Code-Scanner (Android & Mobile):** Im WLAN-Sync-Menü der Handy-App gibt es jetzt direkt den Button „QR-Code vom PC scannen“. Damit öffnet sich die Kamera direkt in InkVault (ohne Umweg über den Browser), liest PC-Adresse und PIN automatisch aus dem QR-Code aus und startet die Verbindung sofort.

**v1.9.9** (2026-12-25)
- **Android-App WLAN-Sync-Fix (`Unexpected token '<'` behoben):** Die Android-App erkennt und bereinigt jetzt automatisch auch komplette kopierte Sync-Links (wie `http://192.168.x.x:8766/mobile/?pin=1234`), trägt die PIN automatisch mit ein und schlägt in der nativen App nicht mehr fälschlich `localhost` als PC-Adresse vor.
- **QR-Code öffnet direkt die Android-App (`inkvault://sync` Deep-Link):** Beim Scannen des WLAN-Sync-QR-Codes auf Android übergibt der Browser die Verbindung direkt an die installierte InkVault-App (inkl. 1-Klick-Button „App öffnen“), sodass Adresse und PIN automatisch übernommen und verbunden werden.
- **Feste Android-APK-Signatur & automatischer `versionCode`:** Alle Android-Releases werden ab sofort mit einem festen Signatur-Keystore und fortlaufendem `versionCode` gebaut, sodass zukünftige Android-Updates direkt drüberinstalliert werden können.

**v1.9.8** (2026-12-25)
- **Klick zum Ein-/Ausblenden der Reader-Leiste (Desktop):** Im Buch öffnet sich die obere Reader-Leiste jetzt nicht mehr nur beim Hochscrollen, sondern auch ganz bequem per einfachem Klick irgendwo in den Lesetext (und blendet sich beim erneuten Klick wieder aus). Links, Buttons, Highlights und Text-Markierungen bleiben davon unberührt.

**v1.9.7** (2026-12-25)
- **Dunkler AMOLED-Fensterrahmen & Custom-Scrollbars:** Unter Windows 10/11 färbt InkVault die native Titelleiste und den Fensterrahmen jetzt tiefdunkel passend zum AMOLED-Design (statt Windows-Akzentfarbe). Alle Scrollbars in Desktop-App, Modals, Inhaltsverzeichnis und Web-App/Android-App sind jetzt schmal und dunkel gestaltet; die Suchleiste in Hilfe & FAQ nutzt ebenfalls das dunkle App-Design.
- **Freeze-Deadlock behoben:** `bring_to_front()` arbeitet unter Windows jetzt komplett mit nicht-blockierenden Win32-Aufrufen, sodass das Fenster beim wiederholten Senden aus der Browser-Extension nicht mehr einfrieren kann.
- **Pixelgenaue Leseposition & kapitelgewichteter Serien-Fortschritt:** Beim Zurückkehren aus der Bibliothek landet der Reader jetzt exakt an der verlassenen Stelle (inkl. sauberem Warten auf das Speichern beim Schließen). Serien- und Sammlungs-Ordner berechnen den Gesamtfortschritt jetzt nach tatsächlich gelesenen Kapiteln geteilt durch alle Gesamtkapitel aller Bände (Desktop, Web-App & Android).
- **AO3 ohne 429-Blockade (Einzelwerke & komplette Serien):** Beim Senden aus dem Browser liest InkVault Titel, Autor, direkten EPUB-Link und auch die zugehörige AO3-Serienseite direkt über deine aktive Browser-Session (egal ob auf Part 1 oder Part 3 gestartet) — inkl. automatischem 429-Retry-Backoff beim Download.
- **Sauberere Kapitel & Paywall-Seite-3-Fix:** Die Extension bevorzugt jetzt reine Kapitel-Container und entfernt WordPress-Kommentarformulare („Chapter Discussion / Leave a Reply“) sowie fremde „Related Novels“-Links zuverlässig; auch der Reader filtert verbliebene Formular-Reste live aus. Startet man auf einer komplett gesperrten Paywall-Seite (z. B. Seite 3), springt die Extension jetzt automatisch auf Seite 1 zurück.
- **Stufen-Rate-Limiter, Live-Restzeit-Timer & UI-Feinschliff:** Adaptive Geschwindigkeit in Stufen (500 → 750 → 1000 → 1250 ms mit automatischem Reset nach 20 sauberen Kapiteln), Live-Restzeit-Anzeige (`~Xm YYs`) in Extension und Desktop-App, animierte Lade-Sanduhr, nicht mehr abgeschnittene Log-Box im Import-Modal, 3-Sekunden-Live-Verbindungscheck in der Extension sowie korrigierter Spotlight-Rahmen für das Menü in der interaktiven Tour.

**v1.9.6** (2026-12-25)
- **Inkrementelles Kapitel-Update (Delta-Fetch):** Beim Kapitel-Prüfen über den Browser-Extension-Fallback werden bereits vorhandene Kapitel jetzt sauber erkannt und übersprungen — es werden nur noch wirklich neue Kapitel nachgeladen (bei 0 neuen Kapiteln in wenigen Sekunden fertig statt komplett neu zu laden).
- **Stopp-Button im Update- & Import-Modal:** Während laufender Kapitel-Updates, Imports oder Sequel-Scans steht jetzt ein roter Stopp-Button bereit, der den Vorgang sofort abbricht und alle temporären Browser-Tabs automatisch wieder schließt.
- **Cover-Prüfung & Hochformat-Cover-Fix:** Auch wenn keine neuen Kapitel gefunden wurden, prüft und aktualisiert InkVault jetzt das Buchcover (im EPUB sowie in Calibre und der eigenständigen Bibliothek). Die Extension sucht Cover-Bilder im Seitenkörper jetzt streng vor `og:image`-Meta-Tags, sodass volle Hochformat-Cover statt zugeschnittener Querformat-Banner geladen werden.
- **Sofortiger Live-Cover-Refresh:** Nach jedem Update oder Import aktualisiert InkVault den Cover-Cache-Buster automatisch, sodass geänderte Cover direkt ohne Neustart angezeigt werden.

**v1.6.0** (2026-12-24)
- **Kapitel- & Sequel-Update-Popup (Desktop):** Klick auf *„↻ Alle Kapitel prüfen“* öffnet jetzt ein eigenes übersichtliches Popup mit Story-Auswahl (Checkboxen), Live-Fortschrittsbalken, Live-Log sowie **„✨ Nach neuen Sequels suchen“** – entdeckte neue Fortsetzungen lassen sich direkt per 1-Klick mit importieren
- **Live-Fortschrittsbalken beim Importieren:** Auch beim normalen Story-Import zeigt das Import-Modal jetzt einen Live-Fortschrittsbalken (inkl. Prozent, aktuellem Buchtitel, grünem *„✅ Fertig!“*-Button & 3-Sekunden-Auto-Close)
- **Sequel-Queue-Fix (`tabHtmlByUrl`):** Alle von der Extension im Hintergrund-Tab gefundenen Sequels (Band #3, #4 …) werden jetzt vollständig in die Scan-Liste übernommen, inkl. Scan-Abschluss-Toast

**v1.5.1** (2026-12-24)
- **„Am Lesen“-Filter-Fix für lange Webnovels (Desktop & Mobile/Web):** Behebt den Rundungs-Bug bei Büchern mit hunderten Kapiteln (z. B. `Kap. 2 / 694` → zuvor `0 %` und fälschlich als *Ungelesen* eingestuft). Angefangene Bücher zeigen jetzt mindestens `1 %` an und erscheinen sofort unter *„Am Lesen“*.

**v1.5.0** (2026-12-24)
- **Automatische Serien-Ordner (Desktop & Mobile/Web):** Mehrteilige Buchreihen (z. B. *The Last Angel #1 & #2*) werden in der Bibliothek automatisch zu einem **Serien-Ordner** mit Cover-Collage gebündelt – Klick öffnet den Ordner mit chronologischer Band-Übersicht und `← Alle Bücher`-Navigation (jederzeit per *„Serien-Ordner: An/Aus“* umschaltbar)
- **Sammlungen als echte Ordner + Ordner-Manager:** Neues **„⚙ Ordner verwalten“**-Modal zum Anlegen, **Umbenennen** und Löschen eigener Sammlungen (Desktop & Mobile/Web) inkl. Breadcrumb-Leiste im geöffneten Ordner
- **Tiefere Sequel-Erkennung & Band-Auswahl:** Der SpaceBattles-/SV-/QQ-Scanner prüft jetzt zusätzlich Autor-Signatur und Thread-Ende (Tiefe 3, max. 8 Sequels) – im Import-Modal lassen sich einzelne Bände per Checkbox oder `Alle` / `Nur #1` gezielt auswählen
- **Import-UX:** Grüner **„✅ Fertig!“**-Button nach erfolgreichem Import mit automatischem Schließen nach 3 Sekunden & sofortigem Bibliotheks-Refresh

**v1.4.3** (2026-12-24)
- **FanFicFare Windows-`--noconsole`-Fix (`isatty`-Crash behoben):** Behebt den `'NoneType' object has no attribute 'isatty'`-Fehler beim Story-Download über FanFicFare in der installierten Windows-App und zeigt echte FanFicFare-Meldungen sauber im Import-Log an
- **Extension Hintergrund-Tab-Sequel-Scanner:** Beim Senden von SpaceBattles-, SV- oder QQ-Tabs mit aktivierter Sequel-Suche lädt die Extension verlinkte Sequels (Band #2, #3 …) kurz im Hintergrund-Tab deines eigenen Browsers, liest Titel & weitere Sequels ohne `403` aus und schließt den Tab danach automatisch

**v1.4.2** (2026-12-24)
- **Eigenes Rechtsklick-Kontextmenü auf Buchkarten (Desktop & Mobile/Web):** Öffnen, Favorit, Bearbeiten & Sammlungen, Kapitel-Update (`↻`), Quell-URL kopieren und Löschen direkt per Rechtsklick im AMOLED-Dropdown
- **Deutsches Calibre & Quell-URL-Fix:** Erkennt jetzt auch lokalisierte Calibre-IDs (`Hinzugefügte Buch-IDs` + DB-Fallback), sodass Quell-URLs immer gespeichert werden, *„✅ Fertig!“* zuverlässig erscheint und die Bibliothek automatisch aktualisiert
- **SpaceBattles / XenForo Sequel- & Kapitel-Upgrade:** Die Extension schickt jetzt das geladene Tab-HTML für 403-sichere Sequel-Erkennung mit; der Browser-HTML-Import trennt Threadmark-Posts automatisch in eigene Kapitel ohne Forum-Kommentare
- **Extension-Status-Fix:** Schnelles `/api/ping` (<1 ms) + Fallback auf `/api/books`

**v1.4.1** (2026-12-24)
- **Echter Offline-PDF-Parser & Cover-Extraktion (Desktop & Mobile):** Unterstützt jetzt auch auf Mobile/Web `FlateDecode`-komprimierte PDFs (z. B. AO3- & Calibre-PDFs), `ToUnicode`-CMaps, saubere Absatz-Umbrüche, Titel/Autor-Metadaten sowie Extraktion eingebetteter Cover-Bilder auf Desktop & Mobile
- **Schnellstart-Tutorial & 100 % Parität auf Mobile/Web:** Das 5-Schritte-Tutorial beim ersten Start (inkl. *„Nicht mehr anzeigen“* & Neustart unter *Anleitung*) sowie der Sortier-Umkehr-Button (`↑/↓`) sind jetzt auch in der Mobile-/Web-App verfügbar
- **AMOLED-Dialoge statt Browser-Popups (Desktop & Mobile):** Alle Bestätigungs- und Eingabe-Dialoge nutzen jetzt eigene, zum Theme passende InkVault-Modals statt nativer Browser-Popups
- **UI-, Stabilität- & Update-Feinschliff:** Mobile-Header sauber rechtsbündig in einer Zeile, Import-Modal schließt automatisch, Service Worker lädt App-Updates sofort (`Network-First` mit Offline-Fallback), Inline-Kapitelbilder in EPUBs auf Mobile, keine doppelten FB2-Kapitelüberschriften, Cover-Cache-Refresh nach Cover-Änderung, geschützte PDFs sauber abgefangen, Live-Markierungen auch bei aktivem Bionic Reading, sauberer State-Cleanup beim Löschen & FAQ-/Theme-Kontrast korrigiert

**v1.4.0** (2026-12-24)
- **Volle Typografie-Freiheit (alle Plattformen):** Schriftart (inkl. eigener System-Schriftarten), Schriftgröße (12–36 px), Schriftstärke, Linksbündig/Blocksatz, Zeilen-, Absatz-, Buchstaben- & Wortabstand, Textbreite, Seitenrand, **Bionic Reading** & 1-Klick-Reset
- **Vorlesen (TTS) & Auto-Scroll:** Offline-Sprachausgabe (`V`) mit Stimmenwahl, Tempo, Auto-Kapitelwechsel & Schlaf-Timer (15–60 Min.) sowie sanftes Auto-Scroll (`A`) auf Desktop & Mobile
- **Text-Markierungen & Notizen:** Textstellen direkt im Kapitel in 5 Farben hervorheben + Notizen anheften, inkl. Übersicht im Navigationsmenü, JSON-Backup v2 und 2-Wege-WLAN-Sync
- **Eigene Sammlungen / Regale & Buch-Verwaltung:** Eigene Regale anlegen & filtern sowie Bücher direkt in der App bearbeiten (Titel, Autor, Serie, Band-Nr., Quell-URL, Cover, Sammlungen) oder löschen
- **Browser-Extension v1.4.0:** AMOLED-Redesign mit Live-Verbindungsstatus, Duplikat-Erkennung inkl. 1-Klick-Kapitel-Update, Tab-Suche, Plattform-Badges (`AO3`, `SB`, `SV`, `RR`, `Reddit` …), gemerkten Einstellungen & Live-Fortschrittsbalken

**v1.3.0** (2026-12-24)
- **In-Place Auto-Updater (alle Plattformen):** Automatischer GitHub-Update-Check beim Start + auffälliger Update-Button im Hauptmenü. Auf Windows vollautomatisches 1-Klick-Update ohne Neuinstallation (Bibliothek & Lesestände bleiben erhalten); auf macOS, Android & Web-App mit Changelog + Direkt-Download/Reload
- **Drag & Drop Import:** E-Books einfach aus dem Explorer ins Desktop-Fenster ziehen
- **Alle Storys aktualisieren:** 1-Klick-Button „↻ Alle Kapitel prüfen“ für alle laufenden Webnovels mit Quell-URL
- **Lesestatistik:** Kompakte Übersicht (Bücher, Fertig, Kapitel, geschätzte Lesezeit) in Desktop & Mobile/Web-App

**v1.2.0** (2026-12-24)
- **Echte Android-App (`InkVault-Android.apk`):** Installierbare Android-App direkt in den Releases (automatisch gebaut über GitHub Actions + Capacitor), inkl. direktem 2-Wege-WLAN-Sync ohne Browser-Umweg
- **Doku & Hinweise:** Schritt-für-Schritt-Installationsanleitung für Android-`.apk` und transparente Erklärung zur kostenlosen iOS-Web-App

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

---

## Lizenz

Veröffentlicht unter der [InkVault Non-Commercial License](LICENSE) – kostenlos nutzen, kopieren, anpassen und mit Namensnennung (`TobiZone`) teilen ist ausdrücklich erlaubt; kommerzieller Verkauf oder Monetarisierung nur mit Erlaubnis.
