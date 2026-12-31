"""German and English texts. English is the fallback for every other language."""
from __future__ import annotations

import os
import sys

TEXTS = {
    "en": {
        "app_title": "TheGeekFreaks Ingest-Tool",
        "sources": "Sources",
        "sources_hint": "Connected drives. Tick the ones to ingest, or drop files and folders onto the window.",
        "refresh": "Refresh",
        "add_folder": "Add folder…",
        "choose_folder": "Choose a folder to ingest",
        "removable": "removable",
        "free_of": "{free} free of {total}",
        "rules": "Rules",
        "rules_hint": "Files with these extensions are copied to the target folder. The first matching rule wins; * takes everything else. "
                      "Tokens for the target: {date} {year} {month} {day} {ext} {label}",
        "col_extensions": "Extensions",
        "col_target": "Target folder",
        "add_rule": "Add rule",
        "remove_rule": "Remove rule",
        "browse": "Folder…",
        "choose_target": "Choose the target folder",
        "preset": "Preset",
        "preset_save": "Save as preset…",
        "preset_delete": "Delete preset",
        "preset_name": "Name of the preset:",
        "options": "Options",
        "verify": "Verify every copy (read it back and compare checksums)",
        "verify_tip": "Slower, because every file is read twice, but a copy that is reported as done is proven to match the source.",
        "keep_structure": "Keep the folder structure of the source",
        "delete_source": "Delete the source file after a verified copy",
        "delete_source_tip": "Only possible with verification. A source file is removed after its copy has been read back and matches.",
        "delete_confirm": "Source files will be deleted after their copy has been verified. Continue?",
        "auto_start": "Start automatically when a removable drive is connected",
        "start": "Start ingest",
        "cancel": "Cancel",
        "transfers": "Transfers",
        "col_file": "File",
        "col_to": "Target",
        "col_size": "Size",
        "col_status": "Status",
        "state_pending": "waiting",
        "state_running": "copying…",
        "state_copied": "copied",
        "state_skipped": "already there",
        "state_failed": "failed",
        "state_cancelled": "cancelled",
        "status_idle": "Ready.",
        "status_scanning": "Looking for files on {source}…",
        "status_nothing": "No files on {source} match the rules.",
        "status_no_rules": "Add at least one complete rule first.",
        "status_no_source": "Tick a drive or add a folder first.",
        "status_running": "{done} of {total} · {speed}/s · about {eta} left",
        "status_done": "Done: {copied} copied, {skipped} already there, {failed} failed, {cancelled} cancelled · {size} in {time}",
        "status_new_drive": "Drive connected: {drive}",
        "rule_no_extension": "Rule {n}: no file extension",
        "rule_no_target": "Rule {n}: no target folder",
        "rule_bad_token": "Rule {n}: unknown token in the target folder",
        "language": "Language",
        "theme_dark": "Dark",
        "theme_light": "Light",
        "theme": "Theme",
        "log": "Log",
        "about": "TheGeekFreaks Ingest-Tool {version}\nCopies footage from cards and drives into your folders, verified.\nGPL-3.0 · github.com/The-Geek-Freaks/Ingest-Tool",
    },
    "de": {
        "app_title": "TheGeekFreaks Ingest-Tool",
        "sources": "Quellen",
        "sources_hint": "Angeschlossene Laufwerke. Die angehakten werden eingelesen; Dateien und Ordner lassen sich auch aufs Fenster ziehen.",
        "refresh": "Aktualisieren",
        "add_folder": "Ordner hinzufügen…",
        "choose_folder": "Ordner zum Einlesen wählen",
        "removable": "Wechselmedium",
        "free_of": "{free} frei von {total}",
        "rules": "Regeln",
        "rules_hint": "Dateien mit diesen Endungen werden in den Zielordner kopiert. Die erste passende Regel gilt; * nimmt alles Übrige. "
                      "Platzhalter fürs Ziel: {date} {year} {month} {day} {ext} {label}",
        "col_extensions": "Endungen",
        "col_target": "Zielordner",
        "add_rule": "Regel hinzufügen",
        "remove_rule": "Regel entfernen",
        "browse": "Ordner…",
        "choose_target": "Zielordner wählen",
        "preset": "Voreinstellung",
        "preset_save": "Als Voreinstellung speichern…",
        "preset_delete": "Voreinstellung löschen",
        "preset_name": "Name der Voreinstellung:",
        "options": "Optionen",
        "verify": "Jede Kopie prüfen (zurücklesen und Prüfsummen vergleichen)",
        "verify_tip": "Langsamer, weil jede Datei zweimal gelesen wird; dafür stimmt eine als fertig gemeldete Kopie nachweislich mit der Quelle überein.",
        "keep_structure": "Ordnerstruktur der Quelle beibehalten",
        "delete_source": "Quelldatei nach geprüfter Kopie löschen",
        "delete_source_tip": "Nur mit Prüfung möglich. Eine Quelldatei wird erst gelöscht, wenn ihre Kopie zurückgelesen wurde und übereinstimmt.",
        "delete_confirm": "Quelldateien werden gelöscht, sobald ihre Kopie geprüft ist. Fortfahren?",
        "auto_start": "Automatisch starten, wenn ein Wechselmedium angeschlossen wird",
        "start": "Einlesen starten",
        "cancel": "Abbrechen",
        "transfers": "Übertragungen",
        "col_file": "Datei",
        "col_to": "Ziel",
        "col_size": "Größe",
        "col_status": "Status",
        "state_pending": "wartet",
        "state_running": "kopiert…",
        "state_copied": "kopiert",
        "state_skipped": "schon vorhanden",
        "state_failed": "fehlgeschlagen",
        "state_cancelled": "abgebrochen",
        "status_idle": "Bereit.",
        "status_scanning": "Suche Dateien auf {source}…",
        "status_nothing": "Auf {source} passt keine Datei zu den Regeln.",
        "status_no_rules": "Bitte zuerst mindestens eine vollständige Regel anlegen.",
        "status_no_source": "Bitte zuerst ein Laufwerk anhaken oder einen Ordner hinzufügen.",
        "status_running": "{done} von {total} · {speed}/s · noch etwa {eta}",
        "status_done": "Fertig: {copied} kopiert, {skipped} schon vorhanden, {failed} fehlgeschlagen, {cancelled} abgebrochen · {size} in {time}",
        "status_new_drive": "Laufwerk angeschlossen: {drive}",
        "rule_no_extension": "Regel {n}: keine Dateiendung",
        "rule_no_target": "Regel {n}: kein Zielordner",
        "rule_bad_token": "Regel {n}: unbekannter Platzhalter im Zielordner",
        "language": "Sprache",
        "theme_dark": "Dunkel",
        "theme_light": "Hell",
        "theme": "Design",
        "log": "Protokoll",
        "about": "TheGeekFreaks Ingest-Tool {version}\nKopiert Aufnahmen von Karten und Laufwerken geprüft in deine Ordner.\nGPL-3.0 · github.com/The-Geek-Freaks/Ingest-Tool",
    },
}


def system_language() -> str:
    """"de" on a German system, else "en". The window asks Qt instead."""
    try:
        if sys.platform == "win32":
            import ctypes
            return "de" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0xFF == 0x07 else "en"
        code = os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or ""
    except (OSError, AttributeError):
        code = ""
    return "de" if code.lower().startswith("de") else "en"


class Translator:
    def __init__(self, language: str = "") -> None:
        self.language = language if language in TEXTS else system_language()

    def __call__(self, key: str, **values) -> str:
        text = TEXTS[self.language].get(key) or TEXTS["en"].get(key, key)
        return text.format(**values) if values else text


def human_size(size: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.0f} {unit}" if unit in ("B", "KB") else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def human_time(seconds: float) -> str:
    seconds = int(max(0, seconds))
    if seconds < 60:
        return f"{seconds} s"
    if seconds < 3600:
        return f"{seconds // 60} min {seconds % 60:02d} s"
    return f"{seconds // 3600} h {seconds % 3600 // 60:02d} min"
