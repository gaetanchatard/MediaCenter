"""
ui/movie_collection.py — Vue détail d'une collection/saga de films.
"""
from pathlib import Path

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QFrame, QSizePolicy, QMenu, QInputDialog, QMessageBox, QApplication,
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QCursor, QKeySequence, QShortcut

from ui.widgets import (
    DragHandle, DragDropListContainer, format_duration,
    CLIPBOARD, FileOpWorker, BusyBanner,
)

_INVALID_CHARS = set(r'\/:*?"<>|')


class MovieItem(QFrame):
    """Ligne d'un film dans une collection."""

    play_requested    = pyqtSignal(str, float)   # filepath, start_pos
    toggle_watched    = pyqtSignal(str, bool)
    drag_initiated    = pyqtSignal(str)           # filepath
    selection_toggled = pyqtSignal(str, object)   # filepath, modifiers

    def __init__(self, movie: dict, is_current: bool = False, parent=None):
        super().__init__(parent)
        self.movie    = movie
        self.filepath = movie["filepath"]
        self._selected = False
        self._press_pos = None

        if is_current:
            self.setObjectName("episode_item_current")
        elif movie.get("watched"):
            self.setObjectName("episode_item_watched")
        else:
            self.setObjectName("episode_item")

        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(64)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 12, 0)
        layout.setSpacing(12)

        self._handle = DragHandle()
        self._handle.drag_initiated.connect(lambda: self.drag_initiated.emit(self.filepath))
        layout.addWidget(self._handle)

        self._w_btn = QPushButton("✓" if movie.get("watched") else "○")
        self._w_btn.setObjectName("icon_btn")
        self._w_btn.setFixedSize(28, 28)
        self._w_btn.setToolTip("Marquer vu/non vu")
        self._w_btn.clicked.connect(self._on_toggle)
        layout.addWidget(self._w_btn)

        info = QVBoxLayout()
        info.setSpacing(2)

        name_lbl = QLabel(movie["name"])
        name_lbl.setObjectName("card_title")
        font = name_lbl.font()
        font.setPointSize(11)
        if movie.get("watched"):
            font.setItalic(True)
        name_lbl.setFont(font)
        name_lbl.setStyleSheet(
            "color: #777799;" if movie.get("watched") else "color: #ffffff;"
        )
        info.addWidget(name_lbl)

        pos = movie.get("last_position", 0)
        if pos and pos > 0 and not movie.get("watched"):
            pos_lbl = QLabel(f"En cours : {format_duration(pos)}")
            pos_lbl.setObjectName("card_subtitle")
            pos_lbl.setStyleSheet("color: #7b8cde;")
            info.addWidget(pos_lbl)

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
        play_btn.clicked.connect(lambda: self.play_requested.emit(self.filepath, pos))
        layout.addWidget(play_btn)

    def set_selected(self, selected: bool):
        self._selected = selected
        self.setStyleSheet("background-color: rgba(123, 140, 222, 50);" if selected else "")
        self.update()

    def _on_toggle(self):
        new_state = not self.movie.get("watched", False)
        self.toggle_watched.emit(self.filepath, new_state)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            mods = event.modifiers()
            if mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
                self.selection_toggled.emit(self.filepath, mods)
                self._press_pos = None
            else:
                self._press_pos = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (event.buttons() & Qt.MouseButton.LeftButton
                and self._press_pos is not None):
            dist = (event.position().toPoint() - self._press_pos).manhattanLength()
            if dist > QApplication.startDragDistance():
                self._press_pos = None
                self.drag_initiated.emit(self.filepath)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self._press_pos is not None:
                self._press_pos = None
                self.selection_toggled.emit(self.filepath, Qt.KeyboardModifier.NoModifier)
            else:
                self._press_pos = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        self._press_pos = None
        pos = self.movie.get("last_position", 0)
        self.play_requested.emit(self.filepath, pos)
        super().mouseDoubleClickEvent(event)


class MovieCollectionView(QWidget):
    """Affiche tous les films d'une collection/saga."""

    play_requested = pyqtSignal(str, float)
    back_requested = pyqtSignal()

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self._collection_name = ""
        self._movies  = []
        self._busy    = False
        self._worker  = None
        self._pending_ops: list = []
        self._pending_skipped: list = []
        self._pending_delete_fps: list = []
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(12)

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

        # ── Bandeau de chargement ─────────────────────────────────────────────
        self._busy_banner = BusyBanner()
        layout.addWidget(self._busy_banner)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        layout.addWidget(scroll)

        self._container = DragDropListContainer()
        self._container.reordered.connect(self._on_movies_reordered)
        scroll.setWidget(self._container)

        copy_sc = QShortcut(QKeySequence.StandardKey.Copy, self)
        copy_sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        copy_sc.activated.connect(self._copy_selected)
        paste_sc = QShortcut(QKeySequence.StandardKey.Paste, self)
        paste_sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        paste_sc.activated.connect(self._paste_here)
        del_sc = QShortcut(QKeySequence(Qt.Key.Key_Delete), self)
        del_sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        del_sc.activated.connect(self._delete_selected)

    def load_collection(self, collection_name: str):
        self._collection_name = collection_name
        self._movies = self.db.get_collection_movies(collection_name)
        self._refresh_ui()

    def _refresh_ui(self):
        self._container.clear_items()

        movies  = self._movies
        total   = len(movies)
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
            item.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            item.customContextMenuRequested.connect(
                lambda _pos, movie_data=m: self._movie_context_menu(movie_data)
            )
            self._container.add_item(m["filepath"], item)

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

    def _on_movies_reordered(self, fps: list):
        self.db.update_movies_order(fps)
        self._movies = self.db.get_collection_movies(self._collection_name)
        self._refresh_ui()

    # ── Copier / Coller ───────────────────────────────────────────────────────

    def _copy_selected(self):
        selected = self._container._selected
        if selected:
            CLIPBOARD.filepaths  = list(selected)
            CLIPBOARD.media_type = "movie"

    def _paste_here(self):
        if self._busy:
            return
        if not CLIPBOARD.filepaths or CLIPBOARD.media_type != "movie":
            return
        movies_folder = self.db.get_config("movies_folder")
        if not movies_folder:
            return

        dest_folder = Path(movies_folder) / self._collection_name
        ops     = []
        skipped = []

        for fp in CLIPBOARD.filepaths:
            src = Path(fp)
            if not src.exists():
                skipped.append(f"{src.name} : fichier introuvable")
                continue
            dst = dest_folder / src.name
            if dst == src:
                continue
            if dst.exists():
                j = 1
                while dst.exists():
                    dst = dest_folder / f"{src.stem} ({j}){src.suffix}"
                    j += 1
            ops.append((src, dst))

        if not ops:
            if skipped:
                QMessageBox.warning(self, "Coller", "\n".join(skipped))
            return

        self._pending_ops = ops
        self._pending_skipped = skipped
        self._busy = True
        self._busy_banner.start(f"Copie de {len(ops)} fichier(s)…", len(ops))
        self._worker = FileOpWorker('copy', ops)
        self._worker.progress.connect(self._busy_banner.set_progress)
        self._worker.finished.connect(self._on_paste_done)
        self._worker.start()

    def _on_paste_done(self, results: list):
        self._busy_banner.stop()
        self._busy = False
        ops     = self._pending_ops
        skipped = self._pending_skipped
        errors  = list(skipped)
        base_order = len(self._movies)
        for i, ((src, dst), (_, err)) in enumerate(zip(ops, results)):
            if not err:
                self.db.upsert_movie(Path(dst).stem, str(dst), self._collection_name, base_order + i)
            else:
                errors.append(f"{Path(src).name} : {err}")
        if errors:
            QMessageBox.warning(self, "Erreurs lors du collage", "\n".join(errors))
        self.load_collection(self._collection_name)

    # ── Contextmenu ──────────────────────────────────────────────────────────

    def _movie_context_menu(self, movie: dict):
        menu = QMenu(self)
        selected = self._container._selected

        if movie["filepath"] in selected and len(selected) > 1:
            copy_action = menu.addAction(f"Copier {len(selected)} fichier(s)  Ctrl+C")
        else:
            copy_action = menu.addAction("Copier le fichier  Ctrl+C")

        menu.addSeparator()

        paste_action = None
        if not self._busy and CLIPBOARD.filepaths and CLIPBOARD.media_type == "movie":
            paste_action = menu.addAction(
                f"Coller ici ({len(CLIPBOARD.filepaths)} fichier(s))  Ctrl+V"
            )

        menu.addSeparator()
        rename_action = menu.addAction("Renommer le fichier")
        delete_action = menu.addAction("Supprimer le fichier")

        action = menu.exec(QCursor.pos())

        if action == copy_action:
            self._copy_selected()
            if movie["filepath"] not in self._container._selected:
                CLIPBOARD.filepaths  = [movie["filepath"]]
                CLIPBOARD.media_type = "movie"
        elif paste_action and action == paste_action:
            self._paste_here()
        elif action == rename_action:
            self._rename_movie(movie)
        elif action == delete_action:
            self._delete_movie(movie)

    def _delete_selected(self):
        """Supprime tous les films sélectionnés (touche Suppr)."""
        selected = set(self._container._selected)
        if not selected:
            return
        fps = list(selected)
        if len(fps) == 1:
            msg = f"Supprimer définitivement ce fichier ?\n\n{Path(fps[0]).name}"
        else:
            msg = f"Supprimer définitivement {len(fps)} fichiers ?"
        reply = QMessageBox.question(
            self, "Supprimer", msg,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self._pending_delete_fps = fps
        self._busy = True
        self._busy_banner.start(f"Suppression de {len(fps)} fichier(s)…", len(fps))
        ops = [(fp, None) for fp in fps]
        self._worker = FileOpWorker('delete', ops)
        self._worker.progress.connect(self._busy_banner.set_progress)
        self._worker.finished.connect(self._on_delete_done)
        self._worker.start()

    def _delete_movie(self, movie: dict):
        if self._busy:
            return
        selected = self._container._selected
        if movie["filepath"] in selected and len(selected) > 1:
            fps = list(selected)
            msg = f"Supprimer définitivement {len(fps)} fichiers ?"
        else:
            fps = [movie["filepath"]]
            msg = f"Supprimer définitivement ce fichier ?\n\n{Path(fps[0]).name}"

        reply = QMessageBox.question(
            self, "Supprimer", msg,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self._pending_delete_fps = fps
        self._busy = True
        self._busy_banner.start(f"Suppression de {len(fps)} fichier(s)…", len(fps))
        ops = [(fp, None) for fp in fps]
        self._worker = FileOpWorker('delete', ops)
        self._worker.progress.connect(self._busy_banner.set_progress)
        self._worker.finished.connect(self._on_delete_done)
        self._worker.start()

    def _on_delete_done(self, results: list):
        self._busy_banner.stop()
        self._busy = False
        fps = self._pending_delete_fps
        errors = []
        for fp, (_, err) in zip(fps, results):
            if not err:
                self.db.delete_movie(fp)
            else:
                errors.append(f"{Path(fp).name} : {err}")
        if errors:
            QMessageBox.warning(self, "Erreurs", "\n".join(errors))
        self.load_collection(self._collection_name)

    def _rename_movie(self, movie: dict):
        old_path = Path(movie["filepath"])
        new_stem, ok = QInputDialog.getText(
            self, "Renommer", "Nouveau nom :", text=old_path.stem
        )
        if not ok or not new_stem.strip() or new_stem.strip() == old_path.stem:
            return
        new_stem = new_stem.strip()
        if any(c in _INVALID_CHARS for c in new_stem):
            QMessageBox.warning(self, "Nom invalide", "Le nom contient des caractères invalides.")
            return
        new_path = old_path.parent / (new_stem + old_path.suffix)
        try:
            old_path.rename(new_path)
            self.db.rename_movie_file(str(old_path), str(new_path), new_stem)
            self.load_collection(self._collection_name)
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible de renommer :\n{e}")
