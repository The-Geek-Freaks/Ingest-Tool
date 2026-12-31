"""The window (PySide6). All copying happens in core.py on a worker thread."""
from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QLocale, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QFileDialog, QGroupBox,
                               QHBoxLayout, QHeaderView, QInputDialog, QLabel, QListWidget, QListWidgetItem,
                               QMainWindow, QMessageBox, QProgressBar, QPushButton, QSplitter, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from . import __version__, settings as settings_module
from .core import CANCELLED, COPIED, FAILED, PENDING, SKIPPED, Options, Rule, plan, run
from .drives import Drive, list_drives
from .i18n import Translator, human_size, human_time

DARK = """
QWidget { background: #1e1f24; color: #e6e6eb; font-size: 10pt; }
QGroupBox { border: 1px solid #3a3c45; border-radius: 6px; margin-top: 12px; padding: 8px; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; color: #b795f3; font-weight: bold; }
QPushButton { background: #2d2f38; border: 1px solid #44475a; border-radius: 5px; padding: 6px 12px; }
QPushButton:hover { background: #3a3d4a; }
QPushButton:disabled { color: #70727c; }
QPushButton#start { background: #7c5cd6; border-color: #7c5cd6; color: white; font-weight: bold; }
QPushButton#start:disabled { background: #3a3550; border-color: #3a3550; color: #8c8ca0; }
QListWidget, QTableWidget, QComboBox { background: #25262d; border: 1px solid #3a3c45; border-radius: 4px; }
QHeaderView::section { background: #2d2f38; border: none; padding: 5px; }
QProgressBar { border: 1px solid #3a3c45; border-radius: 5px; text-align: center; background: #25262d; }
QProgressBar::chunk { background: #7c5cd6; border-radius: 4px; }
QLabel#hint { color: #9a9ca8; }
"""
LIGHT = """
QWidget { background: #f5f5f8; color: #1e1f24; font-size: 10pt; }
QGroupBox { border: 1px solid #c9cad3; border-radius: 6px; margin-top: 12px; padding: 8px; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; color: #6a45c9; font-weight: bold; }
QPushButton { background: #ffffff; border: 1px solid #b9bac6; border-radius: 5px; padding: 6px 12px; }
QPushButton:hover { background: #ecebf5; }
QPushButton:disabled { color: #a0a1ab; }
QPushButton#start { background: #6a45c9; border-color: #6a45c9; color: white; font-weight: bold; }
QPushButton#start:disabled { background: #c9c3df; border-color: #c9c3df; color: #f5f5f8; }
QListWidget, QTableWidget, QComboBox { background: #ffffff; border: 1px solid #c9cad3; border-radius: 4px; }
QHeaderView::section { background: #e9e9ef; border: none; padding: 5px; }
QProgressBar { border: 1px solid #c9cad3; border-radius: 5px; text-align: center; background: #ffffff; }
QProgressBar::chunk { background: #6a45c9; border-radius: 4px; }
QLabel#hint { color: #6b6d78; }
"""
STATE_COLORS = {COPIED: "#4caf7a", SKIPPED: "#8a8c99", FAILED: "#e0566b", CANCELLED: "#d9a441", "running": "#b795f3"}
PATH_ROLE = Qt.ItemDataRole.UserRole


class Worker(QThread):
    planned = Signal(object)            # list of Job
    job_changed = Signal(int, object)   # index, Job
    progress = Signal(object, object)   # bytes done, bytes total
    done = Signal(object)               # Summary, or None if nothing matched
    crashed = Signal(str)               # an error nobody expected; the run is over

    def __init__(self, sources, rules, options, parent=None):
        super().__init__(parent)
        self.sources, self.rules, self.options = sources, rules, options   # sources: (root, label, files or None)
        self.cancel_event = threading.Event()
        self._last_emit = 0.0

    def run(self):  # noqa: D102 - QThread entry point
        try:
            jobs = []
            for root, label, files in self.sources:
                jobs.extend(plan(root, self.rules, self.options, label, files))
            self.planned.emit(jobs)
            if not jobs:
                self.done.emit(None)
                return
            self.done.emit(run(jobs, self.options, self.cancel_event, self.job_changed.emit, self._progress))
        except Exception as exc:  # noqa: BLE001 - the window must get its buttons back whatever happens
            self.crashed.emit(f"{type(exc).__name__}: {exc}")

    def _progress(self, done, total):
        now = time.monotonic()
        if done >= total or now - self._last_emit > 0.1:
            self._last_emit = now
            self.progress.emit(done, total)


class MainWindow(QMainWindow):
    def __init__(self, settings_path: Path | None = None, drive_provider=list_drives, confirm=None):
        super().__init__()
        self.settings_path = settings_path
        self.drive_provider = drive_provider
        self.confirm = confirm or self._ask
        legacy = (Path.cwd() / "settings.json", Path(sys.argv[0]).resolve().parent / "settings.json")
        self.settings = settings_module.load(settings_path, legacy)
        system = "de" if QLocale.system().name().lower().startswith("de") else "en"
        self.tr_ = Translator(self.settings.language or system)
        self.worker: Worker | None = None
        self.folders: list = []            # sources added by hand
        self.ticked_fixed: set = set()     # fixed or network drives ticked in this session
        self.known_drives: set = set()
        self.drives: list = []
        self._shown = None
        self._loading = True               # widgets are being filled; nothing is saved meanwhile
        self.started = 0.0
        self.setAcceptDrops(True)
        self.resize(1100, 760)
        self._build()
        self._load_into_widgets()
        self.retranslate()
        self.apply_theme()
        self.refresh_drives(initial=True)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh_drives)
        self.timer.start(2000)

    # -- construction -------------------------------------------------------------
    def _build(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)

        top = QHBoxLayout()
        self.title = QLabel()
        self.title.setStyleSheet("font-size: 15pt; font-weight: bold;")
        top.addWidget(self.title, 1)
        self.language_label, self.language_box = QLabel(), QComboBox()
        self.language_box.addItem("Deutsch", "de")
        self.language_box.addItem("English", "en")
        self.language_box.currentIndexChanged.connect(self._language_changed)
        self.theme_label, self.theme_box = QLabel(), QComboBox()
        self.theme_box.addItem("", "dark")
        self.theme_box.addItem("", "light")
        self.theme_box.currentIndexChanged.connect(self._theme_changed)
        self.about_button = QPushButton("?")
        self.about_button.setFixedWidth(34)
        self.about_button.clicked.connect(lambda: QMessageBox.about(self, self.tr_("app_title"), self.tr_("about", version=__version__)))
        for widget in (self.language_label, self.language_box, self.theme_label, self.theme_box, self.about_button):
            top.addWidget(widget)
        root.addLayout(top)

        split = QSplitter(Qt.Orientation.Horizontal)
        # sources
        self.sources_group = QGroupBox()
        box = QVBoxLayout(self.sources_group)
        self.sources_hint = QLabel(objectName="hint", wordWrap=True)
        self.source_list = QListWidget()
        self.source_list.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.source_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.source_list.itemChanged.connect(self._source_toggled)
        row = QHBoxLayout()
        self.refresh_button, self.add_folder_button = QPushButton(), QPushButton()
        self.refresh_button.clicked.connect(lambda: self.refresh_drives())
        self.add_folder_button.clicked.connect(self._add_folder_dialog)
        row.addWidget(self.refresh_button)
        row.addWidget(self.add_folder_button)
        for widget in (self.sources_hint, self.source_list):
            box.addWidget(widget)
        box.addLayout(row)
        split.addWidget(self.sources_group)
        # rules
        self.rules_group = QGroupBox()
        box = QVBoxLayout(self.rules_group)
        self.rules_hint = QLabel(objectName="hint", wordWrap=True)
        self.rule_table = QTableWidget(0, 2)
        self.rule_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        self.rule_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.rule_table.setColumnWidth(0, 190)
        self.rule_table.verticalHeader().setVisible(False)
        self.rule_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.rule_table.itemChanged.connect(lambda _item: self._rules_edited())
        row = QHBoxLayout()
        self.add_rule_button, self.remove_rule_button, self.browse_button = QPushButton(), QPushButton(), QPushButton()
        self.add_rule_button.clicked.connect(lambda: self._add_rule_row("", "", select=True))
        self.remove_rule_button.clicked.connect(self._remove_rule)
        self.browse_button.clicked.connect(self._browse_target)
        for widget in (self.add_rule_button, self.remove_rule_button, self.browse_button):
            row.addWidget(widget)
        preset_row = QHBoxLayout()
        self.preset_label, self.preset_box = QLabel(), QComboBox()
        self.preset_box.activated.connect(self._preset_chosen)
        self.preset_save_button, self.preset_delete_button = QPushButton(), QPushButton()
        self.preset_save_button.clicked.connect(self._preset_save)
        self.preset_delete_button.clicked.connect(self._preset_delete)
        preset_row.addWidget(self.preset_label)
        preset_row.addWidget(self.preset_box, 1)
        preset_row.addWidget(self.preset_save_button)
        preset_row.addWidget(self.preset_delete_button)
        box.addWidget(self.rules_hint)
        box.addWidget(self.rule_table)
        box.addLayout(row)
        box.addLayout(preset_row)
        split.addWidget(self.rules_group)
        split.setStretchFactor(0, 2)
        split.setStretchFactor(1, 3)
        root.addWidget(split, 3)

        self.options_group = QGroupBox()
        box = QVBoxLayout(self.options_group)
        self.verify_box, self.structure_box, self.delete_box, self.auto_box = QCheckBox(), QCheckBox(), QCheckBox(), QCheckBox()
        for widget in (self.verify_box, self.structure_box, self.delete_box, self.auto_box):
            widget.toggled.connect(self._options_edited)
            box.addWidget(widget)
        root.addWidget(self.options_group)

        row = QHBoxLayout()
        self.start_button = QPushButton(objectName="start")
        self.start_button.clicked.connect(self.start)
        self.cancel_button = QPushButton()
        self.cancel_button.clicked.connect(self.cancel)
        self.cancel_button.setEnabled(False)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        row.addWidget(self.start_button)
        row.addWidget(self.cancel_button)
        row.addWidget(self.progress, 1)
        root.addLayout(row)
        self.status = QLabel(wordWrap=True)
        root.addWidget(self.status)

        self.transfers_group = QGroupBox()
        box = QVBoxLayout(self.transfers_group)
        self.transfer_table = QTableWidget(0, 4)
        header = self.transfer_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.transfer_table.verticalHeader().setVisible(False)
        self.transfer_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.transfer_table.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        box.addWidget(self.transfer_table)
        root.addWidget(self.transfers_group, 4)

    def _load_into_widgets(self):
        self._loading = True
        s = self.settings
        self.language_box.setCurrentIndex(0 if self.tr_.language == "de" else 1)
        self.theme_box.setCurrentIndex(0 if s.theme == "dark" else 1)
        self.rule_table.setRowCount(0)
        for rule in s.rules:
            self._add_rule_row(", ".join(rule.extensions), rule.target)
        self.verify_box.setChecked(s.options.verify)
        self.structure_box.setChecked(s.options.keep_structure)
        self.delete_box.setChecked(s.options.delete_source and s.options.verify)
        self.delete_box.setEnabled(s.options.verify)
        self.auto_box.setChecked(s.auto_start)
        self._fill_presets()
        self._loading = False

    def retranslate(self):
        t = self.tr_
        self.setWindowTitle(f"{t('app_title')} {__version__}")
        self.title.setText(t("app_title"))
        self.language_label.setText(t("language"))
        self.theme_label.setText(t("theme"))
        self.theme_box.setItemText(0, t("theme_dark"))
        self.theme_box.setItemText(1, t("theme_light"))
        self.sources_group.setTitle(t("sources"))
        self.sources_hint.setText(t("sources_hint"))
        self.refresh_button.setText(t("refresh"))
        self.add_folder_button.setText(t("add_folder"))
        self.rules_group.setTitle(t("rules"))
        self.rules_hint.setText(t("rules_hint"))
        self.rule_table.setHorizontalHeaderLabels([t("col_extensions"), t("col_target")])
        self.add_rule_button.setText(t("add_rule"))
        self.remove_rule_button.setText(t("remove_rule"))
        self.browse_button.setText(t("browse"))
        self.preset_label.setText(t("preset"))
        self.preset_save_button.setText(t("preset_save"))
        self.preset_delete_button.setText(t("preset_delete"))
        self.options_group.setTitle(t("options"))
        self.verify_box.setText(t("verify"))
        self.verify_box.setToolTip(t("verify_tip"))
        self.structure_box.setText(t("keep_structure"))
        self.delete_box.setText(t("delete_source"))
        self.delete_box.setToolTip(t("delete_source_tip"))
        self.auto_box.setText(t("auto_start"))
        self.start_button.setText(t("start"))
        self.cancel_button.setText(t("cancel"))
        self.transfers_group.setTitle(t("transfers"))
        self.transfer_table.setHorizontalHeaderLabels([t("col_file"), t("col_to"), t("col_size"), t("col_status")])
        if self.worker is None:
            self.status.setText(t("status_idle"))
        self._render_sources()

    def apply_theme(self):
        QApplication.instance().setStyleSheet(DARK if self.settings.theme == "dark" else LIGHT)

    # -- settings ------------------------------------------------------------------
    def save_settings(self):
        if getattr(self, "_loading", False):
            return
        s = self.settings
        s.rules = self.rules()
        s.options = self.options()
        s.auto_start = self.auto_box.isChecked()
        try:
            settings_module.save(s, self.settings_path)
        except OSError as exc:
            self.status.setText(str(exc))

    def rules(self) -> list:
        found = []
        for row in range(self.rule_table.rowCount()):
            extensions = self.rule_table.item(row, 0).text() if self.rule_table.item(row, 0) else ""
            target = self.rule_table.item(row, 1).text() if self.rule_table.item(row, 1) else ""
            if extensions.strip() or target.strip():
                found.append(Rule(Rule.parse_extensions(extensions), target.strip()))
        return found

    def options(self) -> Options:
        verify = self.verify_box.isChecked()
        return Options(verify=verify, keep_structure=self.structure_box.isChecked(),
                       delete_source=verify and self.delete_box.isChecked())

    def _language_changed(self, _index):
        if getattr(self, "_loading", False):
            return
        self.settings.language = self.language_box.currentData()
        self.tr_ = Translator(self.settings.language)
        self.retranslate()
        self.save_settings()

    def _theme_changed(self, _index):
        if getattr(self, "_loading", False):
            return
        self.settings.theme = self.theme_box.currentData()
        self.apply_theme()
        self.save_settings()

    def _options_edited(self, _checked=False):
        if getattr(self, "_loading", False):
            return
        verify = self.verify_box.isChecked()
        self.delete_box.setEnabled(verify)
        if not verify and self.delete_box.isChecked():
            self.delete_box.setChecked(False)
        self.save_settings()

    # -- rules and presets ------------------------------------------------------------
    def _add_rule_row(self, extensions: str, target: str, select: bool = False):
        row = self.rule_table.rowCount()
        self.rule_table.blockSignals(True)
        self.rule_table.insertRow(row)
        self.rule_table.setItem(row, 0, QTableWidgetItem(extensions))
        self.rule_table.setItem(row, 1, QTableWidgetItem(target))
        self.rule_table.blockSignals(False)
        if select:
            self.rule_table.selectRow(row)
            self.rule_table.editItem(self.rule_table.item(row, 0))

    def _remove_rule(self):
        row = self.rule_table.currentRow()
        if row >= 0:
            self.rule_table.removeRow(row)
            self._rules_edited()

    def _browse_target(self):
        row = self.rule_table.currentRow()
        if row < 0:
            self._add_rule_row("", "")
            row = self.rule_table.rowCount() - 1
            self.rule_table.selectRow(row)
        folder = QFileDialog.getExistingDirectory(self, self.tr_("choose_target"))
        if folder:
            self.rule_table.item(row, 1).setText(folder)

    def _rules_edited(self):
        self.save_settings()

    def _fill_presets(self):
        self.preset_box.blockSignals(True)
        self.preset_box.clear()
        self.preset_box.addItem("", "")
        for name in sorted(self.settings.presets, key=str.lower):
            self.preset_box.addItem(name, name)
        self.preset_box.blockSignals(False)

    def _preset_chosen(self, index):
        name = self.preset_box.itemData(index)
        if not name or name not in self.settings.presets:
            return
        self._loading = True
        self.rule_table.setRowCount(0)
        for data in self.settings.presets[name]:
            rule = settings_module.rule_from_dict(data)
            if rule:
                self._add_rule_row(", ".join(rule.extensions), rule.target)
        self._loading = False
        self.save_settings()

    def _preset_save(self, _checked=False, name: str | None = None):
        if name is None:
            name, ok = QInputDialog.getText(self, self.tr_("preset"), self.tr_("preset_name"))
            if not ok:
                return
        name = name.strip()
        if not name:
            return
        self.settings.presets[name] = [settings_module.rule_to_dict(r) for r in self.rules()]
        self._fill_presets()
        self.preset_box.setCurrentIndex(self.preset_box.findData(name))
        self.save_settings()

    def _preset_delete(self):
        name = self.preset_box.currentData()
        if name in self.settings.presets:
            del self.settings.presets[name]
            self._fill_presets()
            self.save_settings()

    # -- sources -------------------------------------------------------------------------
    def refresh_drives(self, initial: bool = False):
        drives = self.drive_provider()
        paths = {d.path for d in drives}
        self.drives = drives
        self.ticked_fixed &= paths
        self._render_sources(force=False)
        if self.worker is not None:
            # A card that arrives during a run stays "new": it is looked at again when the run ends.
            self.known_drives &= paths
            return
        new = [d for d in drives if d.path not in self.known_drives]
        self.known_drives = paths
        if initial:
            return
        fresh = [d for d in new if d.removable and d.path not in self.settings.ignored]
        if fresh:
            self.status.setText(self.tr_("status_new_drive", drive=fresh[0].title))
            if self.auto_box.isChecked():
                self.start(sources=[(d.path, d.label or d.path, None) for d in fresh])

    def _render_sources(self, force: bool = True):
        shown = ([(d.path, d.label, d.removable) for d in self.drives], list(self.folders), self.tr_.language)
        if not force and shown == self._shown:
            return                          # nothing changed: keep selection and scroll position
        self._shown = shown
        self.source_list.blockSignals(True)
        self.source_list.clear()
        for drive in self.drives:
            detail = self.tr_("free_of", free=human_size(drive.free), total=human_size(drive.total))
            if drive.removable:
                detail = f"{self.tr_('removable')} · {detail}"
            item = QListWidgetItem(f"{drive.title}\n{detail}")
            item.setData(PATH_ROLE, drive.path)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            ticked = (drive.removable and drive.path not in self.settings.ignored) or drive.path in self.ticked_fixed
            item.setCheckState(Qt.CheckState.Checked if ticked else Qt.CheckState.Unchecked)
            self.source_list.addItem(item)
        for folder in self.folders:
            item = QListWidgetItem(folder)
            item.setData(PATH_ROLE, folder)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            self.source_list.addItem(item)
        self.source_list.blockSignals(False)

    def _source_toggled(self, item: QListWidgetItem):
        path = item.data(PATH_ROLE)
        ticked = item.checkState() == Qt.CheckState.Checked
        if path in self.folders:
            if not ticked:
                self.folders.remove(path)
                self._render_sources()
            return
        drive = next((d for d in self.drives if d.path == path), None)
        if drive is None:
            return
        if not drive.removable:
            (self.ticked_fixed.add if ticked else self.ticked_fixed.discard)(path)
            return
        if ticked and path in self.settings.ignored:
            self.settings.ignored.remove(path)
        elif not ticked and path not in self.settings.ignored:
            self.settings.ignored.append(path)
        self.save_settings()

    def add_folder(self, folder: str):
        folder = os.path.abspath(folder)
        if os.path.isdir(folder) and folder not in self.folders:
            self.folders.append(folder)
            self._render_sources()

    def _add_folder_dialog(self):
        folder = QFileDialog.getExistingDirectory(self, self.tr_("choose_folder"))
        if folder:
            self.add_folder(folder)

    def ticked_sources(self) -> list:
        found = []
        for index in range(self.source_list.count()):
            item = self.source_list.item(index)
            if item.checkState() == Qt.CheckState.Checked:
                path = item.data(PATH_ROLE)
                drive = next((d for d in self.drives if d.path == path), None)
                label = drive.label if drive and drive.label else os.path.basename(path.rstrip("/\\")) or path
                found.append((path, label, None))
        return found

    # -- drag and drop ----------------------------------------------------------------------
    def dragEnterEvent(self, event):  # noqa: N802 - Qt name
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):  # noqa: N802 - Qt name
        self.drop_paths([url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()])

    def drop_paths(self, paths: list):
        """Folders become sources; single files are ingested at once."""
        files = [p for p in paths if os.path.isfile(p)]
        for folder in (p for p in paths if os.path.isdir(p)):
            self.add_folder(folder)
        if files and self.worker is None:
            try:
                root = os.path.commonpath([os.path.dirname(os.path.abspath(f)) for f in files])
            except ValueError:              # files from different drives
                root = os.path.dirname(os.path.abspath(files[0]))
            self.start(sources=[(root, os.path.basename(root) or root, files)])

    # -- running -------------------------------------------------------------------------------
    def _ask(self, text: str) -> bool:
        return QMessageBox.question(self, self.tr_("app_title"), text) == QMessageBox.StandardButton.Yes

    def start(self, _checked=False, sources: list | None = None):
        if self.worker is not None:
            return
        t = self.tr_
        rules = self.rules()
        problems = [t("rule_" + problem, n=number) for number, rule in enumerate(rules, 1) for problem in rule.problems()]
        if problems or not rules:
            self.status.setText(problems[0] if problems else t("status_no_rules"))
            return
        sources = sources if sources is not None else self.ticked_sources()
        if not sources:
            self.status.setText(t("status_no_source"))
            return
        options = self.options()
        if options.delete_source and not self.confirm(t("delete_confirm")):
            return
        self.transfer_table.setRowCount(0)
        self.progress.setValue(0)
        self.status.setText(t("status_scanning", source=", ".join(label for _, label, _ in sources)))
        self._source_names = ", ".join(label for _, label, _ in sources)
        self.worker = Worker(sources, rules, options, self)
        self.worker.planned.connect(self._planned)
        self.worker.job_changed.connect(self._job_changed)
        self.worker.progress.connect(self._progress)
        self.worker.done.connect(self._done)
        self.worker.crashed.connect(self._crashed)
        self.start_button.setEnabled(False)
        self.cancel_button.setEnabled(True)
        self.started = time.monotonic()
        self.worker.start()

    def cancel(self):
        if self.worker is not None:
            self.worker.cancel_event.set()
            self.cancel_button.setEnabled(False)

    def _planned(self, jobs: list):
        self.transfer_table.setRowCount(len(jobs))
        for row, job in enumerate(jobs):
            for column, path in ((0, job.source), (1, job.target)):
                item = QTableWidgetItem(str(path))
                item.setToolTip(str(path))
                self.transfer_table.setItem(row, column, item)
            size = QTableWidgetItem(human_size(job.size))
            size.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.transfer_table.setItem(row, 2, size)
            self.transfer_table.setItem(row, 3, QTableWidgetItem(self.tr_("state_pending")))

    def _job_changed(self, index: int, job):
        if index >= self.transfer_table.rowCount():
            return
        state = "running" if job.state == PENDING else job.state
        text = self.tr_("state_" + state)
        if job.message and job.state != PENDING:
            text += f" ({job.message})"
        item = self.transfer_table.item(index, 3)
        item.setText(text)
        item.setForeground(QColor(STATE_COLORS.get(state, "#e6e6eb")))
        item.setToolTip(text)
        if job.final_target is not None:
            self.transfer_table.item(index, 1).setText(str(job.final_target))
            self.transfer_table.item(index, 1).setToolTip(str(job.final_target))
        self.transfer_table.scrollToItem(item)

    def _progress(self, done, total):
        self.progress.setValue(int(done * 1000 / total) if total else 1000)
        elapsed = max(time.monotonic() - self.started, 0.001)
        speed = done / elapsed
        remaining = (total - done) / speed if speed > 0 else 0
        self.status.setText(self.tr_("status_running", done=human_size(done), total=human_size(total),
                                     speed=human_size(speed), eta=human_time(remaining)))

    def _done(self, summary):
        worker, self.worker = self.worker, None
        if worker is not None:
            worker.wait(5000)
        self.start_button.setEnabled(True)
        self.cancel_button.setEnabled(False)
        if summary is None:
            self.status.setText(self.tr_("status_nothing", source=self._source_names))
            return
        self.progress.setValue(1000)
        self.last_summary = summary
        self.status.setText(self.tr_("status_done", copied=summary.copied, skipped=summary.skipped, failed=summary.failed,
                                     cancelled=summary.cancelled, size=human_size(summary.bytes_copied),
                                     time=human_time(summary.seconds)))
        self.refresh_drives()

    def _crashed(self, message: str):
        worker, self.worker = self.worker, None
        if worker is not None:
            worker.wait(5000)
        self.start_button.setEnabled(True)
        self.cancel_button.setEnabled(False)
        self.status.setText(message)

    def closeEvent(self, event):  # noqa: N802 - Qt name
        self.timer.stop()
        if self.worker is not None:
            self.worker.cancel_event.set()      # the copy in progress removes its partial file
            self.worker.wait(15000)
        self.save_settings()
        event.accept()


def selftest() -> int:
    """Build the window without showing it; proves that a packaged copy is complete."""
    app = QApplication.instance() or QApplication(sys.argv)
    import tempfile
    scratch = Path(tempfile.gettempdir()) / "ingest-tool-selftest" / "settings.json"   # never the user's settings
    window = MainWindow(scratch, lambda: [])
    window.timer.stop()
    app.processEvents()
    ok = window.start_button.text() != "" and window.rule_table.columnCount() == 2
    window.deleteLater()
    app.processEvents()
    return 0 if ok else 1


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("TGF Ingest-Tool")
    icon = Path(__file__).with_name("icon.png")
    if icon.is_file():
        app.setWindowIcon(QIcon(str(icon)))
    window = MainWindow()
    window.show()
    return app.exec()
