"""
ui/movie_collection.py — Vue détail d'une collection/saga de films.
"""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QFrame, QSizePolicy,
)
from PyQt6.QtCore import Qt, pyqtSignal

from ui.widgets import format_duration


class MovieItem(QFrame):
    """Ligne d'un film dans une collection."""

    play_requested = pyqtSignal(str, float)   # filepath, start_pos
    toggle_watched = pyqtSignal(str, bool)

    def __init__(self, movie: dict, is_current: bool = False, parent=None):
        super().__init__(parent)
        self.movie = movie
        self.filepath = movie["filepath"]

        if is_current:
            self.setObjectName("episode_item_current")
        elif movie.get("watched"):
            self.setObjectName("episode_item_watched")
        else:
            self.setObjectName("episode_item")

        self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(12)

        # Watched toggle
        self._w_btn = QPushButton("✓" if movie.get("watched") else "○")
        self._w_btn.setObjectName("icon_btn")
        self._w_btn.setFixedSize(28, 28)
        self._w_btn.setToolTip("Marquer vu/non vu")
        self._w_btn.clicked.connect(self._on_toggle)
        layout.addWidget(self._w_btn)

        # Numéro
        num_lbl = QLabel(f"{movie['movie_order'] + 1}.")
        num_lbl.setFixedWidth(28)
        num_lbl.setStyleSheet("color: #7070a0;")
        layout.addWidget(num_lbl)

        # Info
        info = QVBoxLayout()
        info.setSpacing(2)

        name_lbl = QLabel(movie["name"])
        name_lbl.setObjectName("card_title")
        name_lbl.setStyleSheet(
            "color: #777799;" if movie.get("watched") else "color: #ffffff;"
        )
        info.addWidget(name_lbl)

        pos = movie.get("last_position", 0)
        dur = movie.get("duration", 0)
        if pos and pos > 0 and not movie.get("watched"):
            pos_lbl = QLabel(f"En cours : {format_duration(pos)}")
            pos_lbl.setObjectName("card_subtitle")
            pos_lbl.setStyleSheet("color: #7b8cde;")
            info.addWidget(pos_lbl)
        elif dur:
            dur_lbl = QLabel(f"Durée : {format_duration(dur)}")
            dur_lbl.setObjectName("card_subtitle")
            info.addWidget(dur_lbl)

        layout.addLayout(info)
        layout.addStretch()

        if is_current:
            cur_lbl = QLabel("▶ EN COURS")
            cur_lbl.setObjectName("card_badge")
            cur_lbl.setStyleSheet("color: #7b8cde; font-weight: bold;")
            layout.addWidget(cur_lbl)

        play_btn = QPushButton("▶")
        play_btn.setObjectName("icon_btn")
        play_btn.setFixedSize(32, 32)
        play_btn.clicked.connect(
            lambda: self.play_requested.emit(self.filepath, pos)
        )
        layout.addWidget(play_btn)

    def _on_toggle(self):
        new_state = not self.movie.get("watched", False)
        self.toggle_watched.emit(self.filepath, new_state)

    def mouseDoubleClickEvent(self, event):
        pos = self.movie.get("last_position", 0)
        self.play_requested.emit(self.filepath, pos)
        super().mouseDoubleClickEvent(event)


class MovieCollectionView(QWidget):
    """Affiche tous les films d'une collection/saga."""

    play_requested = pyqtSignal(str, float)   # filepath, start_pos
    back_requested = pyqtSignal()

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self._collection_name = ""
        self._movies = []
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(12)

        # Header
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

        # Boutons
        btn_row = QHBoxLayout()
        self._resume_btn = QPushButton("▶ Reprendre")
        self._resume_btn.clicked.connect(self._on_resume)
        btn_row.addWidget(self._resume_btn)

        self._restart_btn = QPushButton("⏮ Lire depuis le début")
        self._restart_btn.setObjectName("secondary_btn")
        self._restart_btn.clicked.connect(self._on_restart)
        btn_row.addWidget(self._restart_btn)

        btn_row.addStretch()
        layout.addLayout(btn_row)

        # Liste
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        layout.addWidget(scroll)

        self._container = QWidget()
        self._list_layout = QVBoxLayout(self._container)
        self._list_layout.setContentsMargins(0, 0, 0, 0)
        self._list_layout.setSpacing(6)
        self._list_layout.addStretch()
        scroll.setWidget(self._container)

    def load_collection(self, collection_name: str):
        self._collection_name = collection_name
        self._movies = self.db.get_collection_movies(collection_name)
        self._refresh_ui()

    def _refresh_ui(self):
        # Vider
        while self._list_layout.count() > 1:
            item = self._list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        movies = self._movies
        total = len(movies)
        watched = sum(1 for m in movies if m.get("watched"))

        self._title_lbl.setText(f"🎬 {self._collection_name}")
        self._sub_lbl.setText(f"{watched}/{total} films vus")

        current_movie = next((m for m in movies if not m.get("watched")), None)

        if current_movie:
            self._resume_btn.setEnabled(True)
            self._resume_btn.setText(f"▶ Reprendre — {current_movie['name']}")
        else:
            self._resume_btn.setEnabled(False)
            self._resume_btn.setText("✓ Collection terminée")

        self._restart_btn.setEnabled(bool(movies))

        for m in movies:
            is_current = current_movie and m["filepath"] == current_movie["filepath"]
            item = MovieItem(m, is_current=bool(is_current), parent=self._container)
            item.play_requested.connect(self.play_requested)
            item.toggle_watched.connect(self._on_toggle_watched)
            self._list_layout.insertWidget(self._list_layout.count() - 1, item)

    def _on_resume(self):
        current = next((m for m in self._movies if not m.get("watched")), None)
        if current:
            self.play_requested.emit(current["filepath"], current.get("last_position", 0))

    def _on_restart(self):
        if self._movies:
            self.play_requested.emit(self._movies[0]["filepath"], 0)

    def _on_toggle_watched(self, filepath: str, new_state: bool):
        self.db.set_movie_watched(filepath, new_state)
        self.load_collection(self._collection_name)
