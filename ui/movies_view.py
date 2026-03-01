"""
ui/movies_view.py — Vue grille des films et collections.
"""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QScrollArea,
    QFrame, QGridLayout, QSizePolicy,
)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer

from ui.widgets import MediaCard, SearchBar, format_duration


class MoviesView(QWidget):
    """
    Grille de tous les films et collections.

    Signaux :
        movie_selected(filepath, start_pos)   → film seul
        collection_selected(collection_name)   → collection/saga
    """

    movie_selected      = pyqtSignal(str, float)   # filepath, start_pos
    collection_selected = pyqtSignal(str)          # collection_name

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self._all_items = []   # chaque item = dict avec 'kind' ('movie' ou 'collection')
        self._search_timer = QTimer(self)
        self._search_timer.setInterval(200)
        self._search_timer.setSingleShot(True)
        self._search_timer.timeout.connect(self._apply_filter)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)

        top = QHBoxLayout()
        title = QLabel("🎬 Films")
        title.setObjectName("page_title")
        top.addWidget(title)
        top.addStretch()

        self._search = SearchBar("Rechercher un film…")
        self._search.setFixedWidth(280)
        self._search.textChanged.connect(lambda: self._search_timer.start())
        top.addWidget(self._search)
        layout.addLayout(top)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        layout.addWidget(scroll)

        self._grid_container = QWidget()
        self._grid = QGridLayout(self._grid_container)
        self._grid.setSpacing(14)
        self._grid.setContentsMargins(0, 0, 0, 0)
        scroll.setWidget(self._grid_container)

        self._empty_lbl = QLabel(
            "Aucun film trouvé.\nVérifiez vos paramètres et re-scannez les dossiers."
        )
        self._empty_lbl.setObjectName("subtitle_label")
        self._empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_lbl.setStyleSheet("font-size: 15px; color: #555580; margin: 40px;")

    def refresh(self):
        movies = self.db.get_all_movies()

        # Construire la liste d'items (films seuls + collections dédupliquées)
        self._all_items = []
        seen_collections = set()

        for m in movies:
            coll = m.get("collection_name")
            if coll:
                if coll not in seen_collections:
                    seen_collections.add(coll)
                    # Agréger les films de la collection
                    coll_movies = [x for x in movies if x.get("collection_name") == coll]
                    total = len(coll_movies)
                    watched = sum(1 for x in coll_movies if x.get("watched"))
                    progress = watched / total if total else 0
                    in_progress = any(
                        x.get("last_position", 0) > 0 and not x.get("watched")
                        for x in coll_movies
                    )
                    self._all_items.append({
                        "kind": "collection",
                        "name": coll,
                        "total": total,
                        "watched": watched,
                        "progress": progress,
                        "in_progress": in_progress,
                    })
            else:
                pos = m.get("last_position", 0)
                dur = m.get("duration", 0)
                progress = pos / dur if dur and pos else 0
                self._all_items.append({
                    "kind": "movie",
                    "name": m["name"],
                    "filepath": m["filepath"],
                    "watched": bool(m.get("watched")),
                    "last_position": pos,
                    "duration": dur,
                    "progress": progress,
                    "in_progress": pos > 0 and not m.get("watched"),
                })

        self._search.clear()
        self._populate(self._all_items)

    def _apply_filter(self):
        query = self._search.text().strip().lower()
        if not query:
            filtered = self._all_items
        else:
            filtered = [
                it for it in self._all_items if query in it["name"].lower()
            ]
        self._populate(filtered)

    def _populate(self, items: list):
        while self._grid.count():
            item = self._grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not items:
            self._grid.addWidget(self._empty_lbl, 0, 0)
            self._empty_lbl.show()
            return

        self._empty_lbl.hide()

        cols = max(1, self._grid_container.width() // 200) or 4

        for i, it in enumerate(items):
            if it["kind"] == "collection":
                w = it.get("watched", 0)
                t = it.get("total", 0)
                subtitle = f"{w}/{t} films vus"
                badge = "EN COURS" if it.get("in_progress") else ""
                card = MediaCard(
                    title=it["name"],
                    subtitle=subtitle,
                    progress=it.get("progress", 0),
                    icon="🎞",
                    badge=badge,
                )
                name = it["name"]
                card.clicked.connect(
                    lambda n=name: self.collection_selected.emit(n)
                )
            else:
                pos = it.get("last_position", 0)
                dur = it.get("duration", 0)
                if it.get("watched"):
                    subtitle = "Vu"
                elif pos > 0:
                    subtitle = f"En cours : {format_duration(pos)}"
                elif dur:
                    subtitle = f"Durée : {format_duration(dur)}"
                else:
                    subtitle = ""
                badge = "EN COURS" if it.get("in_progress") else ""
                card = MediaCard(
                    title=it["name"],
                    subtitle=subtitle,
                    progress=it.get("progress", 0),
                    icon="🎬",
                    badge=badge,
                )
                fp = it["filepath"]
                start = float(it.get("last_position", 0))
                card.clicked.connect(
                    lambda f=fp, s=start: self._on_movie_click(f, s)
                )

            row, col = divmod(i, cols)
            self._grid.addWidget(card, row, col)

        self._grid.setColumnStretch(cols, 1)

    def _on_movie_click(self, filepath: str, last_position: float):
        self.movie_selected.emit(filepath, last_position)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_all_items") and self._all_items:
            self._apply_filter()
