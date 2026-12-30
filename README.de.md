<p align="center">
  <img src="assets/icon256.png" alt="InkVault" width="96" />
</p>

<h1 align="center">InkVault</h1>

<p align="center">
  <strong><a href="README.md">English</a> &nbsp;|&nbsp; Deutsch</strong>
</p>

<p align="center">
  Ein schlichter AMOLED-Reader für Webnovels und E-Books – für Windows, macOS, Android und iOS.<br />
  <a href="https://github.com/TobiZone/InkVault/releases/latest"><strong>Download: Windows, macOS &amp; Android APK (v2.4.1)</strong></a>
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
- **Infinite Scroll mit kleinem RAM-Fenster:** Kapitel laden beim Scrollen automatisch nach, im DOM bleiben aber immer nur maximal 10 Kapitel gleichzeitig (Desktop) bzw. 6 Kapitel (Mobile) – mit pixelgenauem Anker-Pinning ohne Scroll-Sprünge.
- **Scroll- & Buch-Blätter-Ansicht (Auto / 1 / 2 Seiten) + 3D-Animation:** Wechsle jederzeit zwischen Endlos-Scrollen und Buch-Blättern (1 Seite, 2-Seiten-Buch oder Auto-Modus je nach Hoch-/Querformat) mit wählbarer Blätter-Animation (3D-Buch, Gleiten oder Aus).
- **Nahtloser Band-Wechsel:** Am Ende eines Serien-Bands gibt es unten einen Button, um direkt zum nächsten Teil zu springen, ohne die App neu zu laden.
- **Volltextsuche (`Strg+K`):** Durchsucht das komplette Buch über alle Kapitel. Treffer werden in einer Seitenleiste pro Kapitel angezeigt, im Text markiert und lassen sich per `◀ / ▶` durchsteppen (`✕` räumt die Markierungen wieder weg).
- **Zen-Modus, Lesezeichen & Text-Markierungen:** Randloses Vollbild per `F`, Lesezeichen inkl. Notiz per `B`, farbige Text-Markierungen (5 Farben + Notiz) direkt im Kapitel sowie 4 Themes (AMOLED, Dark, Sepia, Hell).
- **Volle Typografie-Freiheit & Sprache (DE / EN):** Schriftart (inkl. eigener System-Schriftarten), Schriftgröße (12–36 px), Schriftstärke, Ausrichtung (Linksbündig / Blocksatz), Zeilen-, Absatz-, Buchstaben- und Wortabstand, Textbreite, Seitenrand, **Bionic Reading** sowie automatische Sprach-Erkennung (**Deutsch / English**, auch manuell umschaltbar) – direkt im Hauptmenü auch ohne geöffnetes Buch.
- **Vorlesen (TTS) & Auto-Scroll / Auto-Blättern:** Eingebauter Offline-Vorleser (`V`) mit Stimmenwahl, Geschwindigkeitsregler, automatischem Kapitelwechsel und Schlaf-Timer (15–60 Min.) – unterstützt auch `<div>`/`<br>`-formatierte Webnovels mit automatischer Satz-Aufteilung. Dazu stufenloses Auto-Scroll (`A`, ab 5 px/s) im Scroll-Modus und **Auto-Blättern** (20–240 Sek. Intervall mit Countdown) in der Blätter-Ansicht.

**Bibliothek & Verwaltung**
- **Automatische Serien-Ordner & eigene Sammlungs-Ordner:** Zusammengehörige Buchreihen (z. B. Band #1, #2, #3) werden automatisch als übersichtlicher **Serien-Ordner** mit Cover-Collage gebündelt – ein Klick öffnet den Ordner und zeigt nur die Bände dieser Reihe chronologisch sortiert. Eigene Sammlungen lassen sich frei anlegen, umbenennen und löschen.
- **Bücher bearbeiten & löschen:** Über `✎` direkt Titel, Autor, Serie, Band-Nummer, Quell-URL, Cover (JPG, PNG, WebP) und Sammlungen ändern oder Bücher sauber aus der Bibliothek entfernen (Desktop & Mobile).
- **Calibre oder Eigenständig:** Funktioniert direkt auf einer bestehenden Calibre-Bibliothek (Calibre muss dafür nicht laufen) oder komplett ohne Calibre in `Dokumente\InkVault-Bibliothek`.
- **JSON-Backup & Lesestatistik:** Ein-Klick-Export/Import (`inkvault-backup.json`) für Lesefortschritt, Favoriten, Lesezeichen, Markierungen, Sammlungen, Quell-URLs und Einstellungen – 100 % kompatibel zwischen Desktop und InkVault Mobile.
- **Integrierter Auto-Updater:** Prüft beim Start auf neue GitHub-Releases. Auf Windows aktualisiert InkVault per **1-Klick vollautomatisch in-place**; auf macOS, Android & iOS gibt es direkt das Changelog mit Download- bzw. Reload-Button.
- **Interaktive Spotlight-Tour & Hilfe:** Führt beim ersten Start Schritt für Schritt durch alle Funktionen (jederzeit wiederholbar).

**Story-Import & Updates (Desktop)**
- **Online-Katalog („Entdecken“) & EPUB-Sicherheitscheck:** Über 70.000 kostenlose, gemeinfreie E-Books (**Project Gutenberg**, **Standard Ebooks**, **Internet Archive**) sowie **eigene OPDS-Feeds** inkl. automatischem EPUB-Sicherheitscheck.
- **Web-Importer & All-in-One Browser-Extension:** Links von SpaceBattles, Sufficient Velocity, AO3 (inkl. Login-Storys & ganzer Reihen), Questionable Questing, RoyalRoad, ScribbleHub u. a. werden direkt als EPUB geladen; für FanFiction.net, Reddit (`r/HFY`), Webnovel usw. greift automatisch der eingebaute Browser-Kapitel-Fallback.
- **Lokaler Datei-Import & Drag & Drop** sowie **In-Place Kapitel- & Sequel-Updates** (Delta-Updates, Cover-Prüfung & Stopp-Button).

---

## Installation

> **Hinweis zu Sicherheitswarnungen & Haftungsausschluss (Windows / macOS / Android):**  
> Da InkVault ein kostenloses Hobby-Projekt ohne kostenpflichtige Entwickler-Zertifikate oder Store-Publisher-Accounts ist, zeigen Windows (SmartScreen), macOS (Gatekeeper) und Android (*„Unbekannte Quelle“*) vor der ersten Installation standardmäßig eine Warnung wegen eines „unbekannten Entwicklers“ an.  
> Ich gebe mein Wort, dass **keinerlei Malware** enthalten ist, solange du die Dateien direkt von meiner originalen GitHub-Seite (`https://github.com/TobiZone/InkVault`) herunterlädst – der komplette Quellcode ist hier frei einsehbar und lässt sich bei Bedarf auch selbst bauen. Für Dateien aus Drittquellen übernehme ich keinerlei Verantwortung. Generell gilt: Die Nutzung erfolgt auf eigene Verantwortung, ohne jegliche Garantie oder Gewährleistung.

### Windows
1. `InkVault-Setup.exe` aus den [Releases](https://github.com/TobiZone/InkVault/releases/latest) herunterladen und starten (Python muss **nicht** installiert sein).
2. Bei Windows SmartScreen einmalig auf **Weitere Informationen → Trotzdem ausführen** klicken.
3. Zielordner, Bibliotheks-Modus (Calibre oder Eigenständig) und optional Browser-Extension auswählen.

### macOS (MacBook)
1. `InkVault-macOS.zip` aus den [Releases](https://github.com/TobiZone/InkVault/releases/latest) herunterladen, entpacken und `InkVault.app` in **Programme** ziehen.
2. Beim allerersten Start per **Rechtsklick → Öffnen** bestätigen (Gatekeeper).

### Android (`.apk`)
1. `InkVault-Android.apk` aus den [Releases](https://github.com/TobiZone/InkVault/releases/latest) laden und antippen.
2. Bei Bedarf „Installation aus dieser Quelle zulassen“ aktivieren und auf **Installieren** tippen. Zukünftige Updates lassen sich direkt drüberinstallieren (alle Bücher bleiben erhalten).
3. **Tipp, falls ein APK-Update lange bei „Wird installiert…“ hängt:** Auf manchen Android-Geräten hängt der Live-Scanner von **Google Play Protect** bei unbekannten APKs. Öffne *Play Store → Profilbild → Play Protect → ⚙* und deaktiviere kurz „Erkennung schädlicher Apps verbessern“ (bzw. pausiere den Scan fürs Update) — danach ist das Update in ~2 Sekunden fertig.

### iOS (iPhone / iPad) – Offline-Web-App
1. **[tobizone.github.io/InkVault](https://tobizone.github.io/InkVault/)** in **Safari** öffnen.
2. Auf *Teilen* → **„Zum Home-Bildschirm“** tippen (100 % offline über `IndexedDB`).

---

## 2-Wege-WLAN-Sync (PC / Mac ↔ Handy & Tablet)

Ohne Cloud und ohne Account – läuft komplett im eigenen Heimnetz und ist standardmäßig **ausgeschaltet**.

1. PC/Mac und Handy müssen im **selben WLAN** sein.
2. In InkVault Desktop **„WLAN-Sync“** → **„Sync starten“** klicken (zeigt QR-Code + 4-stellige Einmal-PIN).
3. In InkVault Mobile per In-App-QR-Scanner scannen, Richtung wählen (*Beide Richtungen*, *PC → Handy*, *Handy → PC*) und per 1-Klick alle fehlenden Bücher & Lesestände synchronisieren.

---

## Browser-Extension (Desktop)

Im Installationsordner liegt unter `extension/` eine Manifest-V3-Extension (*InkVault — Send Tabs*, v2.2.1).

## Shortcuts im Desktop-Reader

| Taste | Funktion |
| :--- | :--- |
| `Strg + K` | Volltextsuche im gesamten Buch |
| `F` | Vollbild an / aus |
| `B` | Lesezeichen setzen |
| `V` | Vorlesen (Text-to-Speech) an / aus |
| `A` | Auto-Scroll / Auto-Blättern an / aus |
| `← / →` | Vorherige / nächste Seite (Blätter-Modus) |
| `T` | Inhaltsverzeichnis, Lesezeichen & Markierungen |
| `S` | Lese-Einstellungen |
| `Esc` | Seitenleiste schließen / Vollbild verlassen |

---

## Changelog

**v2.2.1** (2026-12-28)
- **Vollständig zweisprachiger Windows-Installer (Deutsch & English):** `InkVault-Setup.exe` übersetzt jetzt alle Schritte, Hinweistexte, Badges und die Browser-Extension-Anleitung automatisch nach Windows-Systemsprache und bietet zusätzlich einen `DE | EN`-Umschalter direkt im Kopf des Installers.

**v2.2.0** (2026-12-28)
- **Offline-Bilder & Spoiler in EPUBs (SpaceBattles, SV, QQ, AO3 & Extension):** FanFicFare lädt Kapitel- und Spoiler-Bilder jetzt automatisch mit (`include_images=true`), und auch AO3-EPUBs sowie Browser-Extension-Imports betten alle Kapitelbilder direkt offline in die EPUB ein (funktioniert auf PC, Android & iOS).
- **Klickbare Spoiler & Bild-Zoom-Lightbox (Desktop & Mobile):** XenForo-Spoiler (`.bbCodeSpoiler`) und AO3-`<details>`-Blöcke öffnen sich jetzt per Klick/Tap im AMOLED-Design; alle Kapitelbilder lassen sich per Klick/Tap im Vollbild zoomen.
- **1-Klick-Komplett-Neuladen (Bilder & Spoiler) ohne Datenverlust:** Über Rechtsklick auf ein Buch („Komplett neu laden“) oder die Checkbox im Kapitel-Update-Popup lassen sich bestehende Bücher in-place komplett inkl. Bildern & Spoilern neu laden — Lesestand, Lesezeichen, Markierungen und Sammlungen bleiben vollständig erhalten.

**v2.1.1** (2026-12-28)
- **Vollständige englische UI-Übersetzung (Desktop & Mobile):** Alle übrigen Buttons, Bibliotheks-Leisten, Fortschrittstexte, Kontextmenüs, Modals und Hover-Tooltips werden jetzt im Englisch-Modus komplett mit übersetzt.

**v2.1.0** (2026-12-28)
- **Zweisprachige App (Deutsch & English – automatische Erkennung + Sprachschalter):** InkVault erkennt ab sofort automatisch die Systemsprache (Deutsch auf deutschsprachigen Geräten, Englisch weltweit) und bietet in den Lese-Einstellungen auf Desktop, Mobile, Web-App, Extension und Installer zusätzlich einen manuellen Schalter (`Auto / Deutsch / English`).
- **Englische GitHub-Hauptseite (`README.md`) + `README.de.md`:** Internationale Besucher landen direkt auf der englischen Projektseite mit direktem Sprach-Link zu Deutsch.

**v2.0.1** (2026-12-28)
- **Fix für Seiten-Spaltenausrichtung beim Drehen (Handy & Tablet Querformat / Desktop):** Synchroner Reflow vor der Breitenberechnung, aufgerundete Padding-Messung und `visualViewport.resize`-Listener.

**v2.0.0** (2026-12-28)
- **Endlos-Scrollen auf Handy & Tablet**, **Kein Scroll-Sprung mehr nach langem Lesen**, **3D-Blätter-Animation & Auto-Modus (1/2 Seiten)**, **Hochkant- & Querformat-Optimierung** sowie **Lese-Einstellungen direkt im Hauptmenü** (Desktop & Mobile).

---

## Lizenz

Veröffentlicht unter der [InkVault Non-Commercial License](LICENSE) – kostenlos nutzen, kopieren, anpassen und mit Namensnennung (`TobiZone`) teilen ist ausdrücklich erlaubt; kommerzieller Verkauf oder Monetarisierung nur mit Erlaubnis.
