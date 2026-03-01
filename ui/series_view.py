"""
ui/series_view.py — Vue grille des séries avec recherche.
"""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QScrollArea,
    QFrame, QGridLayout, QSizePolicy,
)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer

from ui.widgets import MediaCard, SearchBar


class SeriesView(QWidget):
    """Grille de toutes les séries avec barre de recherche."""

    series_selected = pyqtSignal(int)   # series_id

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self._all_series = []
        self._search_timer = QTimer(self)
        self._search_timer.setInterval(200)
        self._search_timer.setSingleShot(True)
        self._search_timer.timeout.connect(self._apply_filter)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)

        # Titre + recherche
        top = QHBoxLayout()
        title = QLabel("📺 Séries")
        title.setObjectName("page_title")
        top.addWidget(title)
        top.addStretch()

        self._search = SearchBar("Rechercher une série…")
        self._search.setFixedWidth(280)
        self._search.textChanged.connect(self._on_search_changed)
        top.addWidget(self._search)
        layout.addLayout(top)

        # Scroll
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        layout.addWidget(scroll)

        self._grid_container = QWidget()
        self._grid = QGridLayout(self._grid_container)
        self._grid.setSpacing(14)
        self._grid.setContentsMargins(0, 0, 0, 0)
        scroll.setWidget(self._grid_container)

        self._empty_lbl = QLabel("Aucune série trouvée.\nVérifiez vos paramètres et re-scannez les dossiers.")
        self._empty_lbl.setObjectName("subtitle_label")
        self._empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_lbl.setStyleSheet("font-size: 15px; color: #555580; margin: 40px;")

    def refresh(self):
        self._all_series = self.db.get_all_series()
        self._search.clear()
        self._populate(self._all_series)

    def _on_search_changed(self, text: str):
        self._search_timer.start()

    def _apply_filter(self):
        query = self._search.text().strip().lower()
        if not query:
            filtered = self._all_series
        else:
            filtered = [s for s in self._all_series if query in s["name"].lower()]
        self._populate(filtered)

    def _populate(self, series_list: list):
        # Vider la grille
        while self._grid.count():
            item = self._grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not series_list:
            self._grid.addWidget(self._empty_lbl, 0, 0)
            self._empty_lbl.show()
            return

        self._empty_lbl.hide()

        cols = max(1, self._grid_container.width() // 200) or 4
        for i, s in enumerate(series_list):
            total = s.get("episode_count") or s.get("total_episodes") or 0
            watched = s.get("watched_count") or 0
            progress = watched / total if total else 0

            cur_order = s.get("current_episode_order")
            if cur_order is not None:
                subtitle = f"Épisode {cur_order + 1}/{total}"
            elif total == watched and total > 0:
                subtitle = f"Terminée — {total} éps."
            else:
                subtitle = f"{total} épisodes"

            badge = "EN COURS" if s.get("last_watched_at") and watched < total else ""

            card = MediaCard(
                title=s["name"],
                subtitle=subtitle,
                progress=progress,
                icon="📺",
                badge=badge,
            )
            series_id = s["id"]
            card.clicked.connect(lambda sid=series_id: self.series_selected.emit(sid))
            row, col = divmod(i, cols)
            self._grid.addWidget(card, row, col)

        # Aligner à gauche les dernières cellules
        self._grid.setColumnStretch(cols, 1)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Re-peupler pour adapter le nombre de colonnes
        if hasattr(self, "_all_series") and self._all_series:
            self._apply_filter()
