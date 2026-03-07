"""
ui/continue_view.py — Vue « En cours » (épisodes et films en cours de visionnage).
"""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QScrollArea, QFrame, QHBoxLayout,
    QPushButton,
)
from PyQt6.QtCore import Qt, pyqtSignal

from ui.widgets import InProgressItem


class ContinueView(QWidget):
    """Affiche tout ce qui est en cours (séries + films)."""

    resume_requested = pyqtSignal(dict)   # item dict (avec media_type)

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        # Titre
        title = QLabel("▶ En cours")
        title.setObjectName("page_title")
        layout.addWidget(title)

        subtitle = QLabel("Reprendre là où vous vous êtes arrêté")
        subtitle.setObjectName("subtitle_label")
        layout.addWidget(subtitle)

        # Scroll
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        layout.addWidget(scroll)

        self._container = QWidget()
        self._list_layout = QVBoxLayout(self._container)
        self._list_layout.setContentsMargins(0, 0, 0, 0)
        self._list_layout.setSpacing(10)
        self._list_layout.addStretch()
        scroll.setWidget(self._container)

        self._empty_lbl = QLabel("Aucun contenu en cours.\nLancez un épisode ou un film pour commencer !")
        self._empty_lbl.setObjectName("subtitle_label")
        self._empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_lbl.setStyleSheet("font-size: 15px; color: #555580;")

    def refresh(self):
        # Nettoyer
        while self._list_layout.count() > 1:
            item = self._list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        items = self.db.get_in_progress()

        if not items:
            self._list_layout.insertWidget(0, self._empty_lbl)
            self._empty_lbl.show()
            return

        self._empty_lbl.hide()

        for item in items:
            row = InProgressItem(item, self._container)
            row.resume_requested.connect(self.resume_requested)
            row.reset_requested.connect(self._on_reset_progress)
            self._list_layout.insertWidget(self._list_layout.count() - 1, row)

    def _on_reset_progress(self, item: dict):
        self.db.reset_progress(item["filepath"], item["media_type"])
        self.refresh()
