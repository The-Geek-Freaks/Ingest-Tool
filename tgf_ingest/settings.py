"""Settings: one JSON file in the configuration folder of the user."""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .core import Options, Rule

APP_DIR = "TGF-IngestTool"


def config_dir() -> Path:
    override = os.environ.get("TGF_INGEST_CONFIG")
    if override:
        return Path(override)
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / APP_DIR
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_DIR
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "tgf-ingest-tool"


@dataclass
class Settings:
    rules: list = field(default_factory=list)          # list of Rule
    options: Options = field(default_factory=Options)
    auto_start: bool = False                           # ingest a removable drive as soon as it is connected
    ignored: list = field(default_factory=list)        # drive paths that are never ingested automatically
    presets: dict = field(default_factory=dict)        # name -> list of rule dicts
    language: str = ""                                 # "" follows the system, else "de" or "en"
    theme: str = "dark"

    # -- (de)serialisation ------------------------------------------------------
    def to_dict(self) -> dict:
        return {
            "version": 1,
            "rules": [rule_to_dict(r) for r in self.rules],
            "verify": self.options.verify,
            "keep_structure": self.options.keep_structure,
            "delete_source": self.options.delete_source,
            "auto_start": self.auto_start,
            "ignored": list(self.ignored),
            "presets": self.presets,
            "language": self.language,
            "theme": self.theme,
        }

    @staticmethod
    def from_dict(data: dict) -> "Settings":
        s = Settings()
        s.rules = [r for r in (rule_from_dict(d) for d in data.get("rules", [])) if r is not None]
        s.options = Options(verify=bool(data.get("verify", True)), keep_structure=bool(data.get("keep_structure", False)),
                            delete_source=bool(data.get("delete_source", False)))
        s.auto_start = bool(data.get("auto_start", False))
        s.ignored = [str(p) for p in data.get("ignored", []) if isinstance(p, str)]
        presets = data.get("presets", {})
        s.presets = {str(k): v for k, v in presets.items() if isinstance(v, list)} if isinstance(presets, dict) else {}
        s.language = data.get("language", "") if data.get("language") in ("", "de", "en") else ""
        s.theme = data.get("theme") if data.get("theme") in ("dark", "light") else "dark"
        return s


def rule_to_dict(rule: Rule) -> dict:
    return {"extensions": list(rule.extensions), "target": rule.target}


def rule_from_dict(data) -> Rule | None:
    if not isinstance(data, dict) or not isinstance(data.get("target"), str):
        return None
    extensions = data.get("extensions", [])
    if isinstance(extensions, str):
        extensions = [extensions]
    return Rule(Rule.parse_extensions(",".join(str(e) for e in extensions)), data["target"])


def from_legacy(data: dict) -> Settings:
    """settings.json of Ingest-Tool 0.2: {"mappings": {".mp4": "D:/ARCHIV"}, "excluded_drives": ["C", ...]}"""
    s = Settings()
    by_target: dict = {}
    for ext, target in (data.get("mappings") or {}).items():
        if isinstance(ext, str) and isinstance(target, str) and target:
            by_target.setdefault(target, []).append(ext)
    s.rules = [Rule(Rule.parse_extensions(",".join(exts)), target) for target, exts in by_target.items()]
    for letter in data.get("excluded_drives", []):
        name = letter.strip(":/\\ ").upper() if isinstance(letter, str) else ""
        if name:
            s.ignored.append(name + ":\\")
    return s


def load(path: Path | None = None, legacy_candidates: tuple = ()) -> Settings:
    """Read the settings. A missing file gives defaults (or an imported 0.2 file);
    an unreadable file is kept as `.broken` and defaults are used."""
    path = path or config_dir() / "settings.json"
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("not an object")
            return Settings.from_dict(data)
        except (OSError, ValueError):
            try:
                os.replace(path, path.with_suffix(".broken"))
            except OSError:
                pass
            return Settings()
    for candidate in legacy_candidates:
        try:
            data = json.loads(Path(candidate).read_text(encoding="utf-8"))
            if isinstance(data, dict) and "mappings" in data:
                return from_legacy(data)
        except (OSError, ValueError):
            continue
    return Settings()


def save(settings: Settings, path: Path | None = None) -> None:
    """Write the file completely or not at all."""
    path = path or config_dir() / "settings.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(settings.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(temp, path)
