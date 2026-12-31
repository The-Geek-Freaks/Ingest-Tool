"""Settings, drive detection, command line and the window (Qt runs off-screen)."""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import pytest

from tgf_ingest import __version__, cli, drives, i18n, settings
from tgf_ingest.core import Options, Rule
from tgf_ingest.drives import Drive


def write(path: Path, data: bytes = b"data") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


# -- settings ---------------------------------------------------------------------
def test_settings_round_trip(tmp_path):
    s = settings.Settings(rules=[Rule((".mp4", ".mov"), "D:/Footage/{date}")], options=Options(verify=False, keep_structure=True),
                          auto_start=True, ignored=["E:\\"], presets={"Sony": [{"extensions": [".mxf"], "target": "X:/"}]},
                          language="de", theme="light")
    path = tmp_path / "cfg" / "settings.json"
    settings.save(s, path)
    loaded = settings.load(path)
    assert loaded == s and not path.with_suffix(".tmp").exists()


def test_settings_broken_file_is_kept_aside(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{ not json", encoding="utf-8")
    assert settings.load(path) == settings.Settings()
    assert path.with_suffix(".broken").read_text(encoding="utf-8") == "{ not json" and not path.exists()


def test_settings_import_from_version_0_2(tmp_path):
    legacy = tmp_path / "settings.json"
    legacy.write_text(json.dumps({"mappings": {".mp4": "D:/ARCHIV", ".MOV": "D:/ARCHIV", ".jpg": "D:/FOTOS"},
                                  "excluded_drives": ["C", "d:", "E:\\"]}), encoding="utf-8")
    loaded = settings.load(tmp_path / "new" / "settings.json", (tmp_path / "missing.json", legacy))
    assert loaded.rules == [Rule((".mp4", ".mov"), "D:/ARCHIV"), Rule((".jpg",), "D:/FOTOS")]
    assert loaded.ignored == ["C:\\", "D:\\", "E:\\"]


def test_settings_tolerate_odd_values(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"rules": [{"extensions": ".mp4", "target": "x"}, {"target": 5}, "junk"], "language": "fr",
                                "theme": "pink", "presets": [], "ignored": [1, "E:\\"]}), encoding="utf-8")
    loaded = settings.load(path)
    assert loaded.rules == [Rule((".mp4",), "x")] and loaded.language == "" and loaded.theme == "dark"
    assert loaded.presets == {} and loaded.ignored == ["E:\\"]


# -- texts ----------------------------------------------------------------------------
def test_both_languages_have_the_same_texts():
    assert set(i18n.TEXTS["de"]) == set(i18n.TEXTS["en"])
    assert i18n.Translator("de")("state_copied") == "kopiert" and i18n.Translator("en")("state_copied") == "copied"
    assert i18n.human_size(1536) == "2 KB" and i18n.human_size(5 * 1024**3) == "5.0 GB"
    assert i18n.human_time(59) == "59 s" and i18n.human_time(3725) == "1 h 02 min"


# -- drives ------------------------------------------------------------------------------
def test_linux_mounts_are_parsed():
    text = """sysfs /sys sysfs rw 0 0
/dev/nvme0n1p2 / ext4 rw 0 0
/dev/sdb1 /media/alex/EOS_DIGITAL vfat rw 0 0
/dev/mmcblk0p1 /run/media/alex/SD\\040CARD exfat rw 0 0
//nas/share /mnt/nas cifs rw 0 0
tmpfs /run/user/1000 tmpfs rw 0 0
portal /run/user/1000/doc fuse.portal rw 0 0
/dev/sdb1 /media/alex/EOS_DIGITAL vfat rw 0 0
"""
    assert drives.parse_mounts(text) == [("/dev/sdb1", "/media/alex/EOS_DIGITAL", "vfat"),
                                         ("/dev/mmcblk0p1", "/run/media/alex/SD CARD", "exfat"),
                                         ("//nas/share", "/mnt/nas", "cifs")]


def test_drive_listing_works_on_this_system():
    found = drives.list_drives()
    assert isinstance(found, list) and all(isinstance(d, Drive) and os.path.isdir(d.path) for d in found)
    print(sys.platform, "drives:", [(d.path, d.label, d.removable) for d in found])
    assert Drive("E:\\", "EOS", True).title == "EOS (E:\\)" and Drive("/Volumes/CARD", "CARD", True).title == "/Volumes/CARD"


# -- command line ----------------------------------------------------------------------------
def test_cli_copy_dry_run_and_real(tmp_path, capsys):
    card, out = tmp_path / "card", tmp_path / "out"
    write(card / "DCIM" / "clip.MP4", b"video")
    write(card / "DCIM" / "clip.XML", b"meta")
    rule = [f".mp4={out / 'video'}", "--rule", f"*={out / 'rest'}"]
    assert cli.main(["copy", str(card), "--rule", *rule, "--dry-run"]) == 0
    assert not out.exists() and "2 files" in capsys.readouterr().out
    assert cli.main(["copy", str(card), "--rule", *rule]) == 0
    assert (out / "video" / "clip.MP4").read_bytes() == b"video" and (out / "rest" / "clip.XML").read_bytes() == b"meta"
    assert "copied 2" in capsys.readouterr().out
    assert cli.main(["copy", str(card), "--rule", *rule, "--no-verify", "--delete-source"]) == 2
    assert (card / "DCIM" / "clip.MP4").exists()


def test_cli_rejects_bad_rules_and_reports_failures(tmp_path, capsys):
    with pytest.raises(SystemExit):
        cli.main(["copy", str(tmp_path), "--rule", "no-equals-sign"])
    with pytest.raises(SystemExit):
        cli.main(["copy", str(tmp_path), "--rule", ".mp4={nope}"])
    card = tmp_path / "card"
    write(card / "a.mov")
    blocker = write(tmp_path / "blocker")
    assert cli.main(["copy", str(card), "--rule", f".mov={blocker / 'sub'}"]) == 1
    assert "failed" in capsys.readouterr().out
    assert cli.main(["drives"]) == 0


def test_version_is_consistent():
    text = (Path(__file__).parent.parent / "pyproject.toml").read_text(encoding="utf-8")
    assert f'version = "{__version__}"' in text
    assert f"## [{__version__}]" in (Path(__file__).parent.parent / "CHANGELOG.md").read_text(encoding="utf-8")


# -- the window ---------------------------------------------------------------------------------
@pytest.fixture
def window(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from tgf_ingest import gui

    app = QApplication.instance() or QApplication([])
    monkeypatch.chdir(tmp_path)                      # no settings.json of version 0.2 lying around
    fake = {"drives": []}
    asked = []
    win = gui.MainWindow(tmp_path / "cfg" / "settings.json", lambda: list(fake["drives"]),
                         lambda text: asked.append(text) or True)
    win.timer.stop()                                 # the test decides when drives are looked at
    win.language_box.setCurrentIndex(1)              # English, whatever the system speaks
    win.fake, win.asked, win.app = fake, asked, app
    yield win
    win.close()


def wait_until(win, condition, seconds=20):
    deadline = time.time() + seconds
    while time.time() < deadline:
        win.app.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    return False


def set_rules(win, rules):
    win.rule_table.setRowCount(0)
    for extensions, target in rules:
        win._add_rule_row(extensions, str(target))
    win.save_settings()


def states(win):
    return [win.transfer_table.item(row, 3).text() for row in range(win.transfer_table.rowCount())]


def test_window_ingests_a_folder(window, tmp_path):
    card, out = tmp_path / "card", tmp_path / "out"
    for index in range(3):
        write(card / "DCIM" / f"clip{index}.mp4", os.urandom(4000))
    write(card / "DCIM" / "skip.txt")
    window.start()
    assert window.worker is None and window.status.text() == window.tr_("status_no_rules")
    set_rules(window, [(".MP4, mov", out / "{label}")])
    window.start()
    assert window.status.text() == window.tr_("status_no_source")
    window.add_folder(str(card))
    window.start()
    assert window.worker is not None and not window.start_button.isEnabled() and window.cancel_button.isEnabled()
    assert wait_until(window, lambda: window.worker is None)
    assert sorted(p.name for p in (out / "card").iterdir()) == ["clip0.mp4", "clip1.mp4", "clip2.mp4"]
    assert len(states(window)) == 3 and all(s == window.tr_("state_copied") for s in states(window))
    assert window.progress.value() == 1000 and window.start_button.isEnabled()
    assert window.last_summary.copied == 3 and str(window.last_summary.copied) in window.status.text()
    window.start()                                    # a second run finds everything in place
    assert wait_until(window, lambda: window.worker is None)
    assert all(s.startswith(window.tr_("state_skipped")) for s in states(window))
    shot = tmp_path.parent / "ingest-tool-window.png"
    window.show()
    window.app.processEvents()
    window.grab().save(str(os.environ.get("INGEST_SCREENSHOT") or shot))


def test_window_reports_incomplete_rules_and_nothing_to_do(window, tmp_path):
    set_rules(window, [(".mp4", "")])
    window.add_folder(str(tmp_path))
    window.start()
    assert window.worker is None and "1" in window.status.text()
    set_rules(window, [(".mp4", tmp_path / "out")])
    window.start()
    assert wait_until(window, lambda: window.worker is None)
    assert window.transfer_table.rowCount() == 0 and "match the rules" in window.status.text()


def test_window_starts_by_itself_for_a_new_removable_drive(window, tmp_path):
    card, fixed, out = tmp_path / "CARD", tmp_path / "DISK", tmp_path / "out"
    write(card / "a.mov", b"from the card")
    write(fixed / "b.mov", b"from the disk")
    set_rules(window, [(".mov", out)])
    window.fake["drives"] = [Drive(str(fixed), "DISK", False, 10, 5)]
    window.refresh_drives()
    assert window.worker is None and window.ticked_sources() == [], "fixed drives are not ticked on their own"
    window.fake["drives"].append(Drive(str(card), "CARD", True, 10, 5))
    window.refresh_drives()
    assert window.worker is None, "automatic start is off by default"
    assert [label for _, label, _ in window.ticked_sources()] == ["CARD"]
    window.fake["drives"].pop()
    window.refresh_drives()                           # card removed
    window.auto_box.setChecked(True)
    window.fake["drives"].append(Drive(str(card), "CARD", True, 10, 5))
    window.refresh_drives()
    assert window.worker is not None, "a new removable drive starts the ingest"
    assert wait_until(window, lambda: window.worker is None)
    assert (out / "a.mov").read_bytes() == b"from the card" and not (out / "b.mov").exists()
    window.refresh_drives()
    assert window.worker is None, "the same drive is not ingested again while it stays connected"


def test_window_ingests_a_card_that_arrives_during_a_run(window, tmp_path, monkeypatch):
    from tgf_ingest import core

    monkeypatch.setattr(core, "CHUNK", 2000)
    first, second, out = tmp_path / "A", tmp_path / "B", tmp_path / "out"
    for index in range(60):
        write(first / f"a{index:02d}.mov", os.urandom(20_000))
    write(second / "b.mov", b"second card")
    set_rules(window, [(".mov", out / "{label}")])
    window.auto_box.setChecked(True)
    window.fake["drives"] = [Drive(str(first), "A", True, 10, 5)]
    window.refresh_drives()
    assert window.worker is not None
    window.fake["drives"].append(Drive(str(second), "B", True, 10, 5))
    window.refresh_drives()                           # the second card is plugged in while the first is copied
    assert wait_until(window, lambda: (out / "B" / "b.mov").exists() and window.worker is None)
    assert len(list((out / "A").iterdir())) == 60 and (out / "B" / "b.mov").read_bytes() == b"second card"


def test_window_recovers_from_an_unexpected_error(window, tmp_path, monkeypatch):
    from tgf_ingest import gui

    def broken(*_args, **_kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(gui, "plan", broken)
    set_rules(window, [(".mov", tmp_path / "out")])
    window.add_folder(str(tmp_path))
    window.start()
    assert wait_until(window, lambda: window.worker is None)
    assert "boom" in window.status.text() and window.start_button.isEnabled() and not window.cancel_button.isEnabled()


def test_window_remembers_unticked_drives_and_settings(window, tmp_path):
    from PySide6.QtCore import Qt

    from tgf_ingest import gui

    card = tmp_path / "CARD"
    card.mkdir()
    window.fake["drives"] = [Drive(str(card), "CARD", True, 10, 5)]
    window.refresh_drives()
    window.source_list.item(0).setCheckState(Qt.CheckState.Unchecked)
    assert window.settings.ignored == [str(card)] and window.ticked_sources() == []
    window.auto_box.setChecked(True)
    window.verify_box.setChecked(False)
    assert not window.delete_box.isEnabled(), "deleting sources needs verification"
    set_rules(window, [(".mxf", "X:/{date}")])
    window._preset_save(name="Sony FX6")
    window.language_box.setCurrentIndex(0)
    window.theme_box.setCurrentIndex(1)
    assert window.start_button.text() == "Einlesen starten"
    saved = settings.load(window.settings_path)
    assert saved.ignored == [str(card)] and saved.auto_start and not saved.options.verify
    assert saved.rules == [Rule((".mxf",), "X:/{date}")] and "Sony FX6" in saved.presets
    assert saved.language == "de" and saved.theme == "light"
    again = gui.MainWindow(window.settings_path, lambda: list(window.fake["drives"]))
    again.timer.stop()
    assert again.rules() == saved.rules and again.auto_box.isChecked() and again.start_button.text() == "Einlesen starten"
    assert again.ticked_sources() == [], "the unticked drive stays unticked"
    again.close()


def test_window_asks_before_deleting_sources_and_handles_drops(window, tmp_path):
    out = tmp_path / "out"
    one, two = write(tmp_path / "in" / "one.mov", b"1"), write(tmp_path / "in" / "two.wav", b"2")
    set_rules(window, [(".mov", out)])
    window.delete_box.setChecked(True)
    window.drop_paths([str(one), str(two), str(tmp_path / "in")])
    assert window.asked == [window.tr_("delete_confirm")]
    assert wait_until(window, lambda: window.worker is None)
    assert (out / "one.mov").read_bytes() == b"1" and not one.exists(), "verified copy, then the source goes"
    assert two.exists() and not (out / "two.wav").exists(), "files without a rule stay where they are"
    assert str(tmp_path / "in") in window.folders


def test_window_cancel_and_close_while_copying(window, tmp_path, monkeypatch):
    from tgf_ingest import core

    monkeypatch.setattr(core, "CHUNK", 2000)
    card, out = tmp_path / "card", tmp_path / "out"
    for index in range(200):
        write(card / f"clip{index:03d}.mov", os.urandom(30_000))
    set_rules(window, [(".mov", out)])
    window.add_folder(str(card))
    window.start()
    assert wait_until(window, lambda: any(s == window.tr_("state_copied") for s in states(window)))
    window.cancel()
    assert wait_until(window, lambda: window.worker is None)
    assert window.last_summary.cancelled > 0 and not list(out.glob("*.part")) and not list(out.glob(".*.part"))
    assert all((out / p.name).read_bytes() == (card / p.name).read_bytes() for p in out.iterdir())
