"""
ui/series_detail.py — Vue détail d'une série (liste des épisodes).
"""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QFrame, QSizePolicy,
)
from PyQt6.QtCore import Qt, pyqtSignal

from ui.widgets import EpisodeItem, format_duration


class SeriesDetailView(QWidget):
    """Affiche tous les épisodes d'une série avec la progression."""

    play_requested   = pyqtSignal(str, float)   # filepath, start_position
    back_requested   = pyqtSignal()

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self._series = None
        self._episodes = []
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(12)

        # ── Header ────────────────────────────────────────────────────────────
        header = QHBoxLayout()
        back_btn = QPushButton("◀ Retour")
        back_btn.setObjectName("secondary_btn")
        back_btn.clicked.connect(self.back_requested)
        header.addWidget(back_btn)
        header.addStretch()
        layout.addLayout(header)

        self._title_lbl = QLabel("")
        self._title_lbl.setObjectName("page_title")
        layout.addWidget(self._title_lbl)

        self._sub_lbl = QLabel("")
        self._sub_lbl.setObjectName("subtitle_label")
        layout.addWidget(self._sub_lbl)

        # ── Boutons d'action ──────────────────────────────────────────────────
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self._resume_btn = QPushButton("▶ Reprendre")
        self._resume_btn.clicked.connect(self._on_resume)
        btn_row.addWidget(self._resume_btn)

        self._restart_btn = QPushButton("⏮ Lire depuis le début")
        self._restart_btn.setObjectName("secondary_btn")
        self._restart_btn.clicked.connect(self._on_restart)
        btn_row.addWidget(self._restart_btn)

        btn_row.addStretch()
        layout.addLayout(btn_row)

        # ── Liste des épisodes ────────────────────────────────────────────────
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        layout.addWidget(scroll)

        self._ep_container = QWidget()
        self._ep_layout = QVBoxLayout(self._ep_container)
        self._ep_layout.setContentsMargins(0, 0, 0, 0)
        self._ep_layout.setSpacing(6)
        self._ep_layout.addStretch()
        scroll.setWidget(self._ep_container)

    def load_series(self, series_id: int):
        self._series = self.db.get_series_by_id(series_id)
        if not self._series:
            return
        self._episodes = self.db.get_episodes_by_series(series_id)
        self._refresh_ui()

    def _refresh_ui(self):
        if not self._series:
            return

        # Vider la liste
        while self._ep_layout.count() > 1:
            item = self._ep_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        s = self._series
        eps = self._episodes
        total = len(eps)
        watched = sum(1 for e in eps if e.get("watched"))

        self._title_lbl.setText(s["name"])
        self._sub_lbl.setText(f"{watched}/{total} épisodes vus")

        # Trouver l'épisode courant (premier non vu)
        current_ep = next((e for e in eps if not e.get("watched")), None)

        if current_ep:
            self._resume_btn.setEnabled(True)
            self._resume_btn.setText(
                f"▶ Reprendre — {current_ep['filename']}"
            )
        else:
            self._resume_btn.setEnabled(False)
            self._resume_btn.setText("✓ Série terminée")

        self._restart_btn.setEnabled(bool(eps))

        # Afficher les épisodes
        for ep in eps:
            is_current = current_ep and ep["filepath"] == current_ep["filepath"]
            item = EpisodeItem(ep, is_current=bool(is_current), parent=self._ep_container)
            item.play_requested.connect(
                lambda fp, e=ep: self.play_requested.emit(fp, e.get("last_position", 0))
            )
            item.toggle_watched.connect(self._on_toggle_watched)
            self._ep_layout.insertWidget(self._ep_layout.count() - 1, item)

        # Auto-scroll vers l'épisode courant
        if current_ep:
            idx = next(
                (i for i, e in enumerate(eps) if e["filepath"] == current_ep["filepath"]),
                0,
            )
            # Déclencher le scroll après que le layout se soit mis à jour
            from PyQt6.QtCore import QTimer
            QTimer.singleShot(100, lambda: self._scroll_to_episode(idx))

    def _scroll_to_episode(self, idx: int):
        if 0 <= idx < self._ep_layout.count() - 1:
            widget = self._ep_layout.itemAt(idx).widget()
            if widget:
                from PyQt6.QtWidgets import QScrollArea
                scroll = self.findChild(QScrollArea)
                if scroll:
                    scroll.ensureWidgetVisible(widget)

    def _on_resume(self):
        current_ep = next((e for e in self._episodes if not e.get("watched")), None)
        if current_ep:
            self.play_requested.emit(
                current_ep["filepath"],
                current_ep.get("last_position", 0),
            )

    def _on_restart(self):
        if self._episodes:
            ep = self._episodes[0]
            self.play_requested.emit(ep["filepath"], 0)

    def _on_toggle_watched(self, filepath: str, new_state: bool):
        self.db.set_episode_watched(filepath, new_state)
        # Rafraîchir
        if self._series:
            self.load_series(self._series["id"])
