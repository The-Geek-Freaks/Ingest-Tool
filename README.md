<div align="center">
  <img src="docs/assets/banner.png" alt="TheGeekFreaks Ingest-Tool Banner" width="100%"/>
  <h1>🚀 TheGeekFreaks Ingest-Tool</h1>
  <p>Kopiert Aufnahmen von Speicherkarten und Laufwerken geprüft in deine Ordner. Für Windows, Linux und macOS.</p>

  ![Status](https://img.shields.io/badge/Status-Beta-yellow)
  ![Version](https://img.shields.io/github/v/release/The-Geek-Freaks/Ingest-Tool?include_prereleases)
  [![Tests](https://github.com/The-Geek-Freaks/Ingest-Tool/actions/workflows/tests.yml/badge.svg)](https://github.com/The-Geek-Freaks/Ingest-Tool/actions/workflows/tests.yml)
  ![Python](https://img.shields.io/badge/python-3.9+-green.svg)
  ![Qt](https://img.shields.io/badge/Qt-6.5+-purple.svg)
  ![Windows](https://img.shields.io/badge/Windows-10%2F11-blue)
  ![macOS](https://img.shields.io/badge/macOS-12+-silver)
  ![Linux](https://img.shields.io/badge/Linux-Compatible-orange)
  ![License](https://img.shields.io/badge/License-GPLv3-blue.svg)
  ![Downloads](https://img.shields.io/github/downloads/The-Geek-Freaks/Ingest-Tool/total)
  [![Discord](https://img.shields.io/discord/397127284114325504?label=Discord&logo=discord)](https://tgf.click/discord)
</div>

> **English in short:** the Ingest-Tool copies footage from cards and drives into folders you define by rules (`.mp4, .mov → D:/Footage/{date}`). Every copy is written to a temporary file, read back and compared by checksum before it gets its final name; nothing that already exists is overwritten. It runs on Windows, Linux and macOS, with a German and an English interface and a command line. Download a build from the [latest release](https://github.com/The-Geek-Freaks/Ingest-Tool/releases/latest).

> **Version 0.3.0 ist ein neues Programm unter altem Namen.** Kopierkern, Laufwerkserkennung und Fenster sind neu geschrieben. Was sich gegenüber 0.2 ändert, steht unter [Umstieg von 0.2](#-umstieg-von-02) und im [Changelog](CHANGELOG.md).

> **KI-Hinweis:** Dieses Projekt entsteht mit KI-Programmierassistenten, die der Maintainer steuert. Version 0.3.0 wurde mit wesentlicher Hilfe von Anthropic Claude geschrieben (Programm, Tests, Dokumentation). Geprüft ist sie durch die automatischen Tests unter [Entwicklung](#-entwicklung), die auf Windows, Linux und macOS laufen. Mit echten Speicherkarten und Kartenlesern ist diese Version noch nicht von Hand erprobt, deshalb steht der Status auf Beta. Fehlerberichte sind willkommen: [Issues](https://github.com/The-Geek-Freaks/Ingest-Tool/issues).

## 📑 Inhalt
- [✨ Was es tut](#-was-es-tut)
- [🔒 Was eine Kopie garantiert](#-was-eine-kopie-garantiert)
- [💻 Installation](#-installation)
- [🎮 Bedienung](#-bedienung)
- [⌨️ Kommandozeile](#️-kommandozeile)
- [⬆️ Umstieg von 0.2](#-umstieg-von-02)
- [🔧 Fehlerbehebung](#-fehlerbehebung)
- [🧪 Entwicklung](#-entwicklung)
- [📄 Lizenz](#-lizenz)

## ✨ Was es tut

- **Regeln statt Handarbeit:** Dateien mit bestimmten Endungen landen in ihrem Zielordner, zum Beispiel `.mp4, .mov` in `D:/Footage/{date}` und `.wav` in `D:/Ton/{date}`. Die erste passende Regel gilt, `*` nimmt alles Übrige.
- **Platzhalter im Ziel:** `{date}` (JJJJ-MM-TT aus dem Dateidatum), `{year}`, `{month}`, `{day}`, `{ext}` und `{label}` (Name der Karte oder des Ordners).
- **Laufwerke werden erkannt:** Speicherkarten, USB-Sticks, externe Platten und Netzlaufwerke erscheinen in der Liste. Auf Wunsch startet das Einlesen von selbst, sobald ein Wechselmedium angeschlossen wird.
- **Geprüfte Kopien:** Jede Datei wird zurückgelesen und per Prüfsumme mit der Quelle verglichen.
- **Nichts wird überschrieben:** Was schon da ist, bleibt, wie es ist.
- **Ordner und Dateien aufs Fenster ziehen** geht auch.
- **Voreinstellungen** für Regelsätze, **Deutsch und Englisch**, **helles und dunkles Design**.
- **Kommandozeile** für Skripte und Rechner ohne Bildschirm.

## 🔒 Was eine Kopie garantiert

Eine Datei, die als „kopiert“ gemeldet wird, liegt vollständig am Ziel, hat denselben Inhalt wie die Quelle, und keine vorhandene Datei wurde verändert. Dafür sorgt der Ablauf:

1. Geschrieben wird in eine versteckte `.part`-Datei neben dem Ziel. Bricht etwas ab (Karte gezogen, Ziel voll, Programm beendet, Abbrechen gedrückt), wird sie entfernt. Am Ziel liegt nie eine halbe Datei unter ihrem echten Namen.
2. Mit eingeschalteter Prüfung wird die Kopie zurückgelesen und ihre Prüfsumme (BLAKE2b) mit der beim Lesen der Quelle gebildeten verglichen.
3. Erst dann bekommt die Datei ihren Namen und das Datum der Quelle.

Liegt am Ziel schon eine Datei mit diesem Namen, gilt:

| Am Ziel liegt | Ergebnis |
|---|---|
| dieselbe Datei (gleicher Inhalt) | übersprungen, „schon vorhanden“ |
| eine andere Datei gleichen Namens | die neue wird daneben als `name_1.ext` gespeichert |

„Quelldatei nach geprüfter Kopie löschen“ ist standardmäßig aus, fragt vor dem Start nach und löscht eine Quelle erst, nachdem ihre Kopie zurückgelesen wurde und übereinstimmt. Ohne Prüfung lässt sich die Option nicht einschalten.

Ohne Prüfung (Haken entfernt) wird nur die Größe verglichen. Das ist schneller, erkennt aber keine Lesefehler.

Eine Grenze, die für jedes Kopierprogramm gilt: Das Zurücklesen kann vom Betriebssystem aus dem Arbeitsspeicher bedient werden. Es beweist, dass richtig geschrieben wurde, aber nicht, dass der Datenträger die Daten nach dem Auswerfen noch fehlerfrei liefert.

## 💻 Installation

### Fertiges Programm

Im [aktuellen Release](https://github.com/The-Geek-Freaks/Ingest-Tool/releases/latest) liegt je ein Paket für Windows, macOS und Linux. Entpacken und `IngestTool` starten, Python wird nicht gebraucht.

- **Windows:** `IngestTool-Windows.zip` entpacken, `IngestTool.exe` starten. Die Datei ist nicht signiert; Windows SmartScreen fragt beim ersten Start nach („Weitere Informationen“ → „Trotzdem ausführen“).
- **macOS:** `IngestTool-macOS.zip` entpacken. Die App ist nicht signiert: beim ersten Mal mit Rechtsklick → „Öffnen“ starten. Das Paket ist für Apple-Chips gebaut.
- **Linux:** `IngestTool-Linux.tar.gz` entpacken, `IngestTool/IngestTool` starten.

### Aus dem Quelltext (alle Systeme, Python 3.9 oder neuer)

```bash
pip install git+https://github.com/The-Geek-Freaks/Ingest-Tool
ingest-tool
```

Einzige Abhängigkeit ist PySide6 (Qt 6).

## 🎮 Bedienung

1. **Regeln anlegen:** „Regel hinzufügen“, Endungen eintragen (`.mp4, .mov`), Zielordner eintippen oder mit „Ordner…“ wählen.
2. **Quelle wählen:** Angeschlossene Laufwerke stehen links. Wechselmedien sind angehakt, feste Laufwerke nicht. „Ordner hinzufügen…“ nimmt einen beliebigen Ordner als Quelle.
3. **„Einlesen starten“.** Die Liste unten zeigt jede Datei mit Ziel und Ergebnis, darüber stehen Fortschritt, Geschwindigkeit und Restzeit.

Mit „Automatisch starten, wenn ein Wechselmedium angeschlossen wird“ entfällt Schritt 3: Karte einstecken genügt. Ein Laufwerk, dessen Haken du entfernst, wird dabei dauerhaft ausgelassen.

Regelsätze lassen sich als Voreinstellung speichern, etwa je Kamera oder Projekt.

## ⌨️ Kommandozeile

```bash
# Karte einlesen: Videos nach Datum, alles andere in einen Sammelordner
ingest-tool copy E:\ --rule ".mp4,.mov=D:/Footage/{date}" --rule "*=D:/Footage/{date}/sonstiges"

# nur anzeigen, was kopiert würde
ingest-tool copy /media/alex/CARD --rule ".wav=~/Ton/{date}" --dry-run

# angeschlossene Laufwerke auflisten
ingest-tool drives
```

Weitere Schalter: `--keep-structure`, `--no-verify`, `--delete-source`. Der Rückgabewert ist 0, wenn alles kopiert oder schon vorhanden war, sonst 1.

## ⬆️ Umstieg von 0.2

- Deine Zuordnungen und ausgeschlossenen Laufwerke aus der `settings.json` von 0.2 werden beim ersten Start übernommen, wenn die Datei im Startordner liegt.
- Einstellungen liegen jetzt im Benutzerordner (`%APPDATA%\TGF-IngestTool`, `~/Library/Application Support/TGF-IngestTool`, `~/.config/tgf-ingest-tool`).
- Die alte README hat Funktionen aufgezählt, die es im Programm nie gab (Cloud-Speicher, Verschlüsselung, Formatumwandlung, EXIF-Sortierung, Stapelumbenennung, Zeitpläne). Sie sind gestrichen. Was oben steht, ist vorhanden und getestet.

## 🔧 Fehlerbehebung

- **Ein Laufwerk fehlt in der Liste:** „Aktualisieren“ drücken. Unter Linux werden Datenträger unter `/media`, `/run/media` und `/mnt` gezeigt; alles andere lässt sich mit „Ordner hinzufügen…“ wählen.
- **„fehlgeschlagen“ in der Liste:** Der Grund steht in Klammern dahinter (Ziel voll, Quelle nicht lesbar, Prüfsumme weicht ab). Die Quelle bleibt in jedem dieser Fälle unangetastet. Ein erneuter Lauf überspringt, was schon geprüft am Ziel liegt.
- **Sehr viele kleine Dateien dauern lange:** Die Prüfung liest jede Datei zweimal. Für unkritisches Material lässt sie sich abschalten.
- **Hilfe:** [Discord](https://tgf.click/discord) oder [Issues](https://github.com/The-Geek-Freaks/Ingest-Tool/issues).

## 🧪 Entwicklung

```bash
pip install -e ".[dev]"
python -m pytest            # Fenster-Tests laufen mit QT_QPA_PLATFORM=offscreen ohne Bildschirm
```

- `tgf_ingest/core.py`: Planen und Kopieren, ohne Qt. Jede Zusage aus dem Abschnitt oben hat dort ihren Test (`tests/test_core.py`): kein Überschreiben, Erkennen einer verfälschten Kopie, keine Reste nach Abbruch, volles Ziel, gezogene Karte, Löschen nur nach Prüfung.
- `tgf_ingest/drives.py`: Laufwerke über das Betriebssystem (Windows-API, `/proc/mounts`, `/Volumes`).
- `tgf_ingest/gui.py`: das Fenster. `tests/test_app.py` bedient es ohne Bildschirm: Einlesen, automatischer Start bei neuem Wechselmedium, Abbrechen, Einstellungen.
- [GitHub Actions](https://github.com/The-Geek-Freaks/Ingest-Tool/actions) führt die Tests bei jedem Push auf Windows, Linux und macOS aus und baut für jedes Release die drei Pakete; jedes Paket muss vor dem Hochladen eine Datei kopieren und das Fenster aufbauen können.

## ☕ Spenden

Das Ingest-Tool ist frei und quelloffen. Wenn es dir Zeit spart, kannst du die Weiterentwicklung unterstützen:

- [Ko-fi](https://ko-fi.com/thegeekfreaks)
- [PayPal](https://thegeekfreaks.de/spenden-2/)
- [YouTube-Kanalmitgliedschaft](https://www.youtube.com/channel/UCFWYwf9rNEnL3mmNSNXSL3Q/join)

## 📄 Lizenz

GNU General Public License v3.0, siehe [LICENSE](LICENSE).

---

<div align="center">
  <p>TheGeekFreaks &copy; 2025-2026</p>
  <p>
    <a href="https://tgf.click/discord">Discord</a> &bull;
    <a href="https://github.com/The-Geek-Freaks">GitHub</a> &bull;
    <a href="https://www.youtube.com/TheGeekFreaks">YouTube</a>
  </p>
</div>
