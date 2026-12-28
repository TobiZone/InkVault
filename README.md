<p align="center">
  <img src="assets/icon256.png" alt="InkVault" width="96" />
</p>

<h1 align="center">InkVault</h1>

<p align="center">
  <strong>English &nbsp;|&nbsp; <a href="README.de.md">Deutsch</a></strong>
</p>

<p align="center">
  A clean AMOLED reader for webnovels and e-books – for Windows, macOS, Android, and iOS.<br />
  <a href="https://github.com/TobiZone/InkVault/releases/latest"><strong>Download: Windows, macOS &amp; Android APK (v2.2.1)</strong></a>
  &nbsp;·&nbsp;
  <a href="https://tobizone.github.io/InkVault/"><strong>Open iOS / Web App</strong></a>
</p>

---

I wanted a reader that never lags on massive webnovels (1,000+ chapters), supports true AMOLED black, handles multiple e-book formats, works directly with an existing Calibre library (or completely standalone without Calibre), syncs two-way over local Wi-Fi with my phone and tablet, and truly exits when closed – no background daemons, no tray icons, no open terminal windows.

> **100% private & local:** InkVault requires no account and no cloud. All books, reading positions, bookmarks, highlights, and collections stay strictly local on your device (including in the Web App via `IndexedDB` – nobody else sees your library).

## Supported Formats

| Format | Windows / macOS | InkVault Mobile (iOS / Android) | Notes |
| :--- | :---: | :---: | :--- |
| **EPUB** | Yes | Yes | Standard format with covers, TOC & inline images |
| **FB2** | Yes | Yes | FictionBook with chapters & cover |
| **TXT** | Yes | Yes | Automatic chapter detection / clean splitting of long texts |
| **HTML / HTM** | Yes | Yes | E.g. AO3 "Full Work" downloads or saved web pages |
| **Markdown (`.md`)** | Yes | Yes | Headings, paragraphs & formatting |
| **PDF** | Yes | Yes | Desktop & Mobile including compressed PDFs (`FlateDecode`), metadata & embedded cover images |
| **MOBI / AZW3** | Yes (with Calibre) | – | Automatically converted to EPUB on Desktop import |

## Features

**Reading & Navigation**
- **Infinite Scroll with small RAM window (Desktop, Mobile & Tablet):** Chapters load seamlessly as you scroll while keeping only a compact DOM window (10 chapters on Desktop, 6 on Mobile) with pixel-exact anchor pinning so your reading line never jumps back.
- **Book Page-Flip Mode (Auto / 1 / 2 Pages) & 3D Page Animation:** Switch anytime between Infinite Scroll and a book page view (Single Page, 2-Page Spread with center spine, or Auto mode adapting to Portrait/Landscape) with selectable animation (3D Page Flip, Slide, or Off).
- **Portrait & Landscape Optimization (Phone & Tablet):** Compact landscape bars, notch/camera safe-area padding, and a responsive 2–5 column library grid that adapts cleanly without reloading when rotating.
- **Seamless Next Volume Transition:** Jump straight to the next book in a series at the end of a volume without leaving the reader.
- **Full-Text Search (`Ctrl+K`):** Search across every chapter of the book with sidebar results, in-text highlights, and next/previous stepping.
- **Zen Fullscreen, Bookmarks & Highlights:** Borderless fullscreen (`F`), bookmarks with notes (`B`), 5-color text highlights with notes, and 4 themes (AMOLED, Dark, Sepia, Light).
- **Full Typography Control & Language Switch (EN / DE):** Font family (including custom system fonts), font size (12–36 px), weight, alignment, line/paragraph/letter/word spacing, text width, margins, **Bionic Reading**, and automatic system language detection (**English / Deutsch**, also manually switchable) – accessible directly from the main menu without opening a book.
- **Offline Text-to-Speech (TTS) & Auto-Scroll / Auto-Flip:** Built-in offline reader (`V`) with voice selection, speed control, automatic chapter advance, and sleep timer (15–60 min), supporting both `<p>` and `<div>`/`<br>`-formatted webnovels. Smooth sub-pixel Auto-Scroll (`A`, from 5 px/s) in scroll mode and **Auto-Flip** (20–240s interval with live countdown) in paged book mode.

**Library & Management**
- **Automatic Series Folders & Custom Collections:** Multi-book series are automatically grouped into clean series folders with cover collages and chapter-weighted progress. Create, rename, and organize custom collections freely.
- **Edit & Manage Books:** Edit title, author, series, volume index, source URL, cover (JPG, PNG, WebP), and collections directly in-app, or remove books cleanly.
- **Calibre or Standalone Mode:** Works directly on an existing Calibre library (Calibre does not need to be running) or completely standalone in `Documents\InkVault-Bibliothek`, with 1-click switching and migration between both.
- **JSON Backup & Reading Stats:** 1-click export/import (`inkvault-backup.json`) for progress, favorites, bookmarks, highlights, collections, and settings – 100% compatible between Desktop and Mobile.
- **Built-in Auto-Updater & Interactive Spotlight Tour:** Checks GitHub releases automatically (1-click in-place update on Windows; changelog + direct download/reload on macOS, Android & iOS) and guides new users through the app on first launch.

**Webnovel Importer & Updates (Desktop)**
- **Built-in Online Catalog & EPUB Security Check:** Browse 70,000+ free public-domain e-books (**Project Gutenberg**, **Standard Ebooks**, **Internet Archive**) plus **custom OPDS feeds**, with automatic EPUB sanitization.
- **Web Importer & All-in-One Browser Extension:** Import stories directly from SpaceBattles, Sufficient Velocity, AO3 (including login-protected works & full series), Questionable Questing, RoyalRoad, ScribbleHub, and more – with an automatic browser-session chapter fallback for FanFiction.net, Reddit (`r/HFY`), Webnovel, and other sites.
- **Local File Import, Drag & Drop & In-Place Chapter/Sequel Updates:** Delta chapter updates (only fetches new chapters), automatic cover checks, stop button, and sequel discovery.

---

## Installation

> **Note on Security Warnings & Disclaimer (Windows / macOS / Android):**  
> Because InkVault is a free hobby project without paid code-signing certificates or store publisher accounts, Windows (SmartScreen), macOS (Gatekeeper), and Android ("Unknown source") display a standard warning before the first installation.  
> I give my word that there is **no malware** as long as you download directly from this official GitHub repository (`https://github.com/TobiZone/InkVault`) – the entire source code is open to inspect or build yourself. Use at your own discretion, without warranty.

### Windows
1. Download and run `InkVault-Setup.exe` from the [Releases](https://github.com/TobiZone/InkVault/releases/latest) page (no Python installation required).
2. On first run, if Windows SmartScreen appears, click **More info → Run anyway** (future 1-click in-app updates will not trigger this again).
3. Choose install folder, library mode (Calibre or Standalone), and optionally install the browser extension.

### macOS
1. Download `InkVault-macOS.zip` from [Releases](https://github.com/TobiZone/InkVault/releases/latest), unzip, and drag `InkVault.app` into **Applications**.
2. On first launch, **right-click `InkVault.app` → Open** to confirm Gatekeeper.

### Android (`.apk`)
1. Download `InkVault-Android.apk` from [Releases](https://github.com/TobiZone/InkVault/releases/latest) on your phone/tablet and tap to install.
2. Allow "Install from this source" if prompted. Future updates install directly over the existing app while keeping your library intact.
3. **Tip if an APK update hangs on "Installing…":** On some Android devices, **Google Play Protect**'s cloud scanner hangs on sideloaded updates. Open *Play Store → Profile icon → Play Protect → Settings (gear)* and temporarily pause scanning (or turn off *"Improve harmful app detection"*), then tap the APK again — it finishes in ~2 seconds.

### iOS (iPhone / iPad) – Offline Web App
1. Open **[tobizone.github.io/InkVault](https://tobizone.github.io/InkVault/)** in **Safari**.
2. Tap *Share* → **Add to Home Screen** for a full-screen offline app (`IndexedDB`).

---

## 2-Way Wi-Fi Sync (PC / Mac ↔ Phone & Tablet)

No cloud and no account – runs strictly inside your local Wi-Fi network and is **off by default**.

1. Connect PC/Mac and phone/tablet to the **same Wi-Fi network**.
2. In InkVault Desktop, click **Wi-Fi Sync → Start Sync** to display a **QR code** and a **4-digit one-time PIN**.
3. Scan the QR code inside InkVault Mobile, pick a direction (**Both ways**, **PC → Phone**, or **Phone → PC**), and sync all missing books and reading progress in one click.

---

## Browser Extension (Desktop)

The `extension/` folder inside the install directory contains the Manifest V3 extension (*InkVault — Send Tabs*, v2.2.1) for sending open story tabs and active browser sessions directly to InkVault.

## Desktop Reader Shortcuts

| Key | Action |
| :--- | :--- |
| `Ctrl + K` | Full-book search |
| `F` | Toggle fullscreen |
| `B` | Add bookmark |
| `V` | Toggle Text-to-Speech (TTS) |
| `A` | Toggle Auto-Scroll / Auto-Flip |
| `← / →` | Previous / next page (Paged Mode) |
| `T` | Table of Contents, Bookmarks & Highlights |
| `S` | Reading Settings |
| `Esc` | Close drawer / exit fullscreen |

---

## Changelog

**v2.2.1** (2026-12-28)
- **Complete Bilingual Windows Installer (English & German):** `InkVault-Setup.exe` now translates every step, hint, badge, and browser-extension setup instruction automatically based on your Windows system language, plus adds a manual `DE | EN` toggle right in the installer header.

**v2.2.0** (2026-12-28)
- **Offline Embedded Chapter & Spoiler Images (SpaceBattles, SV, QQ, AO3 & Extension):** FanFicFare downloads now enable `include_images=true`, and both AO3 official EPUBs and Browser-Extension imports download and embed chapter and spoiler images directly inside the EPUB for 100% offline viewing on PC, Android, and iOS.
- **Interactive Clickable Spoilers & Image Zoom Lightbox (Desktop & Mobile):** XenForo spoilers (`.bbCodeSpoiler`) and AO3 `<details>` blocks now render as clean clickable AMOLED spoiler boxes. Tap or click any embedded image in a chapter to inspect it in a full-screen zoom overlay.
- **1-Click Full Re-Download (Images & Spoilers) without losing progress:** Right-click any book (or check the option in the Chapter Updates modal) to re-download all chapters with images & spoilers in-place while keeping your reading position, bookmarks, highlights, and collections intact.

**v2.1.1** (2026-12-28)
- **Complete English UI coverage (Desktop & Mobile):** Added all remaining library bar buttons, progress labels (`% read`, `Vol.`, `All Books`, `Series Folders`, `Manage Folders`, `Check all chapters`), default collection display names (`Reading List`, `Paused`), context menus, modals, and hover tooltips.

**v2.1.0** (2026-12-28)
- **Bilingual App (English & Deutsch – automatic detection + manual toggle):** InkVault now automatically matches your system language (English worldwide, German on German systems) across Desktop, Mobile, Web App, Browser Extension, and Windows Installer, with a manual `Auto / Deutsch / English` selector in Reading Settings.
- **English GitHub README + `README.de.md`:** English is now the default GitHub landing page with a direct language switcher at the top.

**v2.0.1** (2026-12-28)
- **Paged column alignment fix on rotation / resize:** Forced synchronous reflow, rounded padding calculation, and `visualViewport.resize` listener prevent right-edge text clipping and ensure instant page-count updates when rotating between portrait and landscape.

**v2.0.0** (2026-12-28)
- **Mobile & Tablet Infinite Scroll**, **Desktop & Mobile zero-jump-back anchor pinning**, **3D Page-Flip animation & Auto (1/2-page) book mode**, **Portrait & Landscape tablet/phone optimization**, and **Reading Settings directly in the main menu** (plus updated Spotlight tours).

*(Full German version history is available in [README.de.md](README.de.md).)*

---

## License

Released under the [InkVault Non-Commercial License](LICENSE) – free to use, copy, modify, and share with attribution (`TobiZone`); commercial sale or monetization requires permission.
