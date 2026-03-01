"""
ui/settings_view.py — Vue Paramètres.
"""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QSlider, QCheckBox, QFileDialog, QMessageBox, QFrame,
    QScrollArea, QLineEdit, QSizePolicy,
)
from PyQt6.QtCore import Qt, pyqtSignal


class SettingsGroup(QFrame):
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setObjectName("settings_group")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(16, 12, 16, 16)
        self._layout.setSpacing(14)

        lbl = QLabel(title)
        lbl.setObjectName("settings_group_title")
        self._layout.addWidget(lbl)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        self._layout.addWidget(sep)

    def add_row(self, widget: QWidget):
        self._layout.addWidget(widget)

    def add_layout(self, layout):
        self._layout.addLayout(layout)


class SliderRow(QWidget):
    """Ligne avec label + slider + valeur affichée."""

    def __init__(self, label: str, minimum: int, maximum: int, value: int,
                 unit: str = "", parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        lbl = QLabel(label)
        lbl.setMinimumWidth(220)
        layout.addWidget(lbl)

        self._slider = QSlider(Qt.Orientation.Horizontal)
        self._slider.setRange(minimum, maximum)
        self._slider.setValue(value)
        layout.addWidget(self._slider)

        self._val_lbl = QLabel(f"{value}{unit}")
        self._val_lbl.setMinimumWidth(55)
        self._val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self._val_lbl)

        self._unit = unit
        self._slider.valueChanged.connect(
            lambda v: self._val_lbl.setText(f"{v}{unit}")
        )

    @property
    def slider(self) -> QSlider:
        return self._slider

    def value(self) -> int:
        return self._slider.value()


class FolderRow(QWidget):
    """Ligne dossier avec chemin + bouton parcourir."""

    path_changed = pyqtSignal(str)

    def __init__(self, label: str, path: str = "", parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        lbl = QLabel(label)
        lbl.setMinimumWidth(130)
        layout.addWidget(lbl)

        self._edit = QLineEdit(path)
        self._edit.setReadOnly(True)
        self._edit.setPlaceholderText("(non défini)")
        layout.addWidget(self._edit)

        btn = QPushButton("📁 Choisir…")
        btn.setObjectName("secondary_btn")
        btn.setFixedWidth(110)
        btn.clicked.connect(self._browse)
        layout.addWidget(btn)

    def _browse(self):
        folder = QFileDialog.getExistingDirectory(self, "Sélectionner un dossier",
                                                  self._edit.text() or "")
        if folder:
            self._edit.setText(folder)
            self.path_changed.emit(folder)

    def path(self) -> str:
        return self._edit.text()

    def set_path(self, p: str):
        self._edit.setText(p)


class SettingsView(QWidget):
    """Page de paramètres."""

    rescan_requested = pyqtSignal()
    settings_changed = pyqtSignal(dict)  # dict complet des settings

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self._build_ui()
        self._load_settings()

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Scroll area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll)

        container = QWidget()
        scroll.setWidget(container)
        layout = QVBoxLayout(container)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(18)

        # Titre
        title = QLabel("⚙ Paramètres")
        title.setObjectName("page_title")
        layout.addWidget(title)

        # ── Dossiers ──────────────────────────────────────────────────────────
        grp_folders = SettingsGroup("Dossiers")

        self._series_row = FolderRow("Dossier séries :")
        grp_folders.add_row(self._series_row)

        self._movies_row = FolderRow("Dossier films :")
        grp_folders.add_row(self._movies_row)

        rescan_row = QHBoxLayout()
        rescan_btn = QPushButton("🔄 Re-scanner les dossiers")
        rescan_btn.clicked.connect(self.rescan_requested)
        rescan_row.addWidget(rescan_btn)
        rescan_row.addStretch()
        grp_folders.add_layout(rescan_row)

        layout.addWidget(grp_folders)

        # ── Lecture ───────────────────────────────────────────────────────────
        grp_play = SettingsGroup("Lecture")

        self._skip_intro_row = SliderRow(
            "Durée skip intro (secondes) :", 30, 180, 90, "s"
        )
        grp_play.add_row(self._skip_intro_row)

        self._skip_outro_row = SliderRow(
            "Durée skip générique (secondes) :", 30, 180, 90, "s"
        )
        grp_play.add_row(self._skip_outro_row)

        self._next_delay_row = SliderRow(
            "Délai avant épisode suivant :", 5, 30, 10, "s"
        )
        grp_play.add_row(self._next_delay_row)

        self._watched_row = SliderRow(
            "Seuil « vu » (% regardé) :", 80, 98, 90, "%"
        )
        grp_play.add_row(self._watched_row)

        layout.addWidget(grp_play)

        # ── Skip automatique ─────────────────────────────────────────────────
        grp_auto = SettingsGroup("Skip automatique")

        self._auto_intro_cb = QCheckBox("Skip intro automatique")
        self._auto_intro_cb.setToolTip(
            "Si activé, l'intro est sautée automatiquement sans cliquer"
        )
        grp_auto.add_row(self._auto_intro_cb)

        self._auto_outro_cb = QCheckBox("Skip générique automatique")
        self._auto_outro_cb.setToolTip(
            "Si activé, passe à l'épisode suivant automatiquement"
        )
        grp_auto.add_row(self._auto_outro_cb)

        layout.addWidget(grp_auto)

        # ── Données ──────────────────────────────────────────────────────────
        grp_data = SettingsGroup("Données")

        reset_row = QHBoxLayout()
        reset_btn = QPushButton("🗑 Réinitialiser toute la progression")
        reset_btn.setObjectName("danger_btn")
        reset_btn.clicked.connect(self._confirm_reset)
        reset_row.addWidget(reset_btn)
        reset_row.addStretch()
        grp_data.add_layout(reset_row)

        layout.addWidget(grp_data)

        # ── Bouton Enregistrer ────────────────────────────────────────────────
        save_row = QHBoxLayout()
        save_row.addStretch()
        save_btn = QPushButton("💾 Enregistrer")
        save_btn.setMinimumWidth(160)
        save_btn.setMinimumHeight(38)
        save_btn.clicked.connect(self._save_settings)
        save_row.addWidget(save_btn)
        layout.addLayout(save_row)

        layout.addStretch()

    def _load_settings(self):
        cfg = self.db
        self._series_row.set_path(cfg.get_config("series_folder", "") or "")
        self._movies_row.set_path(cfg.get_config("movies_folder", "") or "")
        self._skip_intro_row.slider.setValue(int(cfg.get_config("skip_intro_sec", "90")))
        self._skip_outro_row.slider.setValue(int(cfg.get_config("skip_outro_sec", "90")))
        self._next_delay_row.slider.setValue(int(cfg.get_config("next_delay", "10")))
        self._watched_row.slider.setValue(int(cfg.get_config("watched_threshold_pct", "90")))
        self._auto_intro_cb.setChecked(cfg.get_config("auto_skip_intro", "0") == "1")
        self._auto_outro_cb.setChecked(cfg.get_config("auto_skip_outro", "0") == "1")

    def _save_settings(self):
        cfg = self.db
        series_path = self._series_row.path()
        movies_path = self._movies_row.path()

        if series_path:
            cfg.set_config("series_folder", series_path)
        if movies_path:
            cfg.set_config("movies_folder", movies_path)

        cfg.set_config("skip_intro_sec", str(self._skip_intro_row.value()))
        cfg.set_config("skip_outro_sec", str(self._skip_outro_row.value()))
        cfg.set_config("next_delay", str(self._next_delay_row.value()))
        cfg.set_config("watched_threshold_pct", str(self._watched_row.value()))
        cfg.set_config("auto_skip_intro", "1" if self._auto_intro_cb.isChecked() else "0")
        cfg.set_config("auto_skip_outro", "1" if self._auto_outro_cb.isChecked() else "0")

        self.settings_changed.emit(self._get_settings_dict())

        QMessageBox.information(self, "Paramètres", "Paramètres enregistrés.")

    def _get_settings_dict(self) -> dict:
        return {
            "skip_intro_sec": self._skip_intro_row.value(),
            "skip_outro_sec": self._skip_outro_row.value(),
            "next_delay": self._next_delay_row.value(),
            "watched_threshold": self._watched_row.value() / 100,
            "auto_skip_intro": self._auto_intro_cb.isChecked(),
            "auto_skip_outro": self._auto_outro_cb.isChecked(),
        }

    def _confirm_reset(self):
        reply = QMessageBox.question(
            self,
            "Confirmation",
            "Êtes-vous sûr de vouloir réinitialiser TOUTE la progression ?\n"
            "Cette action est irréversible.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.db.reset_all_progress()
            QMessageBox.information(self, "Réinitialisation", "Progression réinitialisée.")

    def get_settings_dict(self) -> dict:
        return self._get_settings_dict()

    def refresh(self):
        self._load_settings()
