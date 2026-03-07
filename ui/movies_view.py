"""
ui/movies_view.py — Vue liste des films et collections.
"""
from pathlib import Path

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QScrollArea, QFrame,
    QPushButton, QMenu, QInputDialog, QMessageBox, QDialog, QListWidget,
)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer
from PyQt6.QtGui import QCursor, QKeySequence, QShortcut

from ui.widgets import (
    MediaListItem, SearchBar, format_duration, DragDropListContainer,
    CLIPBOARD, FileOpWorker, BusyBanner,
)

_INVALID_CHARS = set(r'\/:*?"<>|')


class MoviesView(QWidget):
    """
    Liste de tous les films et collections.

    Signaux :
        movie_selected(filepath, start_pos)   → film seul
        collection_selected(collection_name)   → collection/saga
    """

    movie_selected      = pyqtSignal(str, float)   # filepath, start_pos
    collection_selected = pyqtSignal(str)           # collection_name

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self._all_items = []
        self._movies_folder = ""
        self._folder_fps: set = set()   # fp des items-dossiers dans le container
        self._busy = False
        self._worker = None
        self._pending_ops: list = []
        self._pending_skipped: list = []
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

        self._new_folder_btn = QPushButton("+ Dossier")
        self._new_folder_btn.setObjectName("secondary_btn")
        self._new_folder_btn.clicked.connect(self._create_folder)
        top.addWidget(self._new_folder_btn)

        self._search = SearchBar("Rechercher un film…")
        self._search.setFixedWidth(280)
        self._search.textChanged.connect(lambda: self._search_timer.start())
        top.addWidget(self._search)
        layout.addLayout(top)

        self._busy_banner = BusyBanner()
        layout.addWidget(self._busy_banner)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        layout.addWidget(scroll)

        self._container = DragDropListContainer()
        self._container.reordered.connect(self._on_movies_reordered)
        self._container.dropped_on_folder.connect(self._on_movies_dropped_to_folder)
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

        self._empty_lbl = QLabel(
            "Aucun film trouvé.\nVérifiez vos paramètres et re-scannez les dossiers."
        )
        self._empty_lbl.setObjectName("subtitle_label")
        self._empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_lbl.setStyleSheet("font-size: 15px; color: #555580; margin: 40px;")

    def refresh(self):
        self._movies_folder = self.db.get_config("movies_folder") or ""
        movies = self.db.get_all_movies()

        self._all_items = []
        seen_collections = set()

        for m in movies:
            coll = m.get("collection_name")
            if coll:
                if coll not in seen_collections:
                    seen_collections.add(coll)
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

        # Ajoute les sous-dossiers vides (pas encore dans la DB)
        if self._movies_folder:
            mf = Path(self._movies_folder)
            if mf.is_dir():
                for d in sorted(mf.iterdir()):
                    if d.is_dir() and d.name not in seen_collections:
                        self._all_items.append({
                            "kind": "collection",
                            "name": d.name,
                            "total": 0,
                            "watched": 0,
                            "progress": 0,
                            "in_progress": False,
                        })

        self._search.clear()
        self._populate(self._all_items)

    def _apply_filter(self):
        query = self._search.text().strip().lower()
        filtered = (
            self._all_items if not query
            else [it for it in self._all_items if query in it["name"].lower()]
        )
        self._populate(filtered)

    def _populate(self, items: list):
        self._container.clear_items()
        self._folder_fps.clear()

        if not items:
            self._container._layout.insertWidget(0, self._empty_lbl)
            self._empty_lbl.show()
            return

        self._empty_lbl.hide()

        for it in items:
            if it["kind"] == "collection":
                w = it.get("watched", 0)
                t = it.get("total", 0)
                status = f"{w}/{t} films vus"
                badge = "EN COURS" if it.get("in_progress") else ""
                folder_fp = str(Path(self._movies_folder) / it["name"]) if self._movies_folder else it["name"]
                self._folder_fps.add(folder_fp)
                row = MediaListItem(
                    title=it["name"],
                    status=status,
                    progress=it.get("progress", 0),
                    is_folder=True,
                    badge=badge,
                    fp=folder_fp,
                )
                name = it["name"]
                row.clicked.connect(
                    lambda f=folder_fp: self._container._handle_selection(
                        f, Qt.KeyboardModifier.NoModifier
                    )
                )
                row.double_clicked.connect(lambda n=name: self.collection_selected.emit(n))
                row.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                row.customContextMenuRequested.connect(
                    lambda _pos, n=name: self._collection_context_menu(n)
                )
                self._container.add_item(folder_fp, row, is_folder=True)
            else:
                pos = it.get("last_position", 0)
                dur = it.get("duration", 0)
                if it.get("watched"):
                    status = "Vu ✓"
                elif pos > 0:
                    status = f"En cours : {format_duration(pos)}"
                elif dur:
                    status = f"{format_duration(dur)}"
                else:
                    status = ""
                badge = "EN COURS" if it.get("in_progress") else ""
                fp = it["filepath"]
                start = float(it.get("last_position", 0))
                row = MediaListItem(
                    title=it["name"],
                    status=status,
                    progress=it.get("progress", 0),
                    is_folder=False,
                    badge=badge,
                    draggable=True,
                    fp=fp,
                )
                row.clicked.connect(
                    lambda f=fp: self._container._handle_selection(
                        f, Qt.KeyboardModifier.NoModifier
                    )
                )
                row.double_clicked.connect(lambda f=fp, s=start: self.movie_selected.emit(f, s))
                row.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                row.customContextMenuRequested.connect(
                    lambda _pos, item_data=it: self._movie_context_menu(item_data)
                )
                self._container.add_item(fp, row, is_folder=False)

    # ── Drag-drop handlers ────────────────────────────────────────────────────

    def _on_movies_reordered(self, all_fps: list):
        """Sauvegarde le nouvel ordre des films individuels (non-dossiers)."""
        movie_fps = [fp for fp in all_fps if fp not in self._folder_fps]
        self.db.update_movies_order(movie_fps)

    def _on_movies_dropped_to_folder(self, fps: list, folder_fp: str):
        """Déplace les films sélectionnés vers la collection cible."""
        coll_name = Path(folder_fp).name
        errors = []
        for fp in fps:
            old_path = Path(fp)
            new_path = Path(folder_fp) / old_path.name
            try:
                new_path.parent.mkdir(exist_ok=True)
                old_path.rename(new_path)
                order = len(self.db.get_collection_movies(coll_name))
                self.db.move_movie_to_collection(str(old_path), str(new_path), coll_name, order)
            except Exception as e:
                errors.append(f"{old_path.name} : {e}")
        if errors:
            QMessageBox.warning(self, "Erreurs", "\n".join(errors))
        self.refresh()

    # ── Suppression multi-sélection (touche Suppr) ───────────────────────────

    def _delete_selected(self):
        selected = set(self._container._selected)
        if not selected:
            return
        folder_fps = [fp for fp in selected if fp in self._folder_fps]
        file_fps   = [fp for fp in selected if fp not in self._folder_fps]
        count = len(folder_fps) + len(file_fps)

        if count == 1:
            if folder_fps:
                msg = (
                    f"Supprimer définitivement le dossier et tous ses fichiers ?\n\n"
                    f"{Path(folder_fps[0]).name}"
                )
            else:
                msg = f"Supprimer définitivement ce fichier ?\n\n{Path(file_fps[0]).name}"
        else:
            msg = f"Supprimer définitivement {count} éléments ?"

        reply = QMessageBox.question(
            self, "Supprimer", msg,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        errors = []
        for fp in folder_fps:
            name = Path(fp).name
            try:
                if Path(fp).is_dir():
                    import shutil
                    shutil.rmtree(fp)
                self.db.delete_collection(name)
            except Exception as e:
                errors.append(f"{name} : {e}")
        for fp in file_fps:
            try:
                Path(fp).unlink(missing_ok=True)
                self.db.delete_movie(fp)
            except Exception as e:
                errors.append(f"{Path(fp).name} : {e}")
        if errors:
            QMessageBox.warning(self, "Erreurs", "\n".join(errors))
        self.refresh()

    # ── Contextmenu collection ─────────────────────────────────────────────────

    def _collection_context_menu(self, collection_name: str):
        menu = QMenu(self)
        rename_action = menu.addAction("Renommer le dossier")

        folder_fp = (
            str(Path(self._movies_folder) / collection_name)
            if self._movies_folder else collection_name
        )
        selected_folders = [fp for fp in self._container._selected if fp in self._folder_fps]
        if folder_fp in self._container._selected and len(selected_folders) > 1:
            delete_action = menu.addAction(
                f"Supprimer {len(selected_folders)} dossiers et leurs fichiers…"
            )
        else:
            delete_action = menu.addAction("Supprimer le dossier et les fichiers…")

        action = menu.exec(QCursor.pos())
        if action == rename_action:
            self._rename_collection(collection_name)
        elif action == delete_action:
            if folder_fp not in self._container._selected or len(selected_folders) <= 1:
                # Forcer la sélection sur ce seul dossier
                self._container._selected = {folder_fp}
                self._container._update_selection_visual()
            self._delete_selected()

    def _rename_collection(self, old_name: str):
        movies_folder = self.db.get_config("movies_folder")
        if not movies_folder:
            return
        new_name, ok = QInputDialog.getText(
            self, "Renommer le dossier", "Nouveau nom :", text=old_name
        )
        if not ok or not new_name.strip() or new_name.strip() == old_name:
            return
        new_name = new_name.strip()
        if any(c in _INVALID_CHARS for c in new_name):
            QMessageBox.warning(self, "Nom invalide", "Le nom contient des caractères invalides.")
            return
        old_folder = Path(movies_folder) / old_name
        new_folder = Path(movies_folder) / new_name
        try:
            old_folder.rename(new_folder)
            self.db.rename_collection_folder(
                str(old_folder), str(new_folder), old_name, new_name
            )
            self.refresh()
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible de renommer :\n{e}")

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

        dest_folder = Path(movies_folder)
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
        base_order = len([it for it in self._all_items if it["kind"] == "movie"])
        for i, ((src, dst), (_, err)) in enumerate(zip(ops, results)):
            if not err:
                self.db.upsert_movie(Path(dst).stem, str(dst), None, base_order + i)
            else:
                errors.append(f"{Path(src).name} : {err}")
        if errors:
            QMessageBox.warning(self, "Erreurs lors du collage", "\n".join(errors))
        self.refresh()

    # ── Contextmenu film seul ──────────────────────────────────────────────────

    def _movie_context_menu(self, item: dict):
        menu = QMenu(self)
        selected = self._container._selected

        if item["filepath"] in selected and len(selected) > 1:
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
        move_action   = menu.addAction("Déplacer vers…")
        delete_action = menu.addAction("Supprimer le fichier")
        action = menu.exec(QCursor.pos())

        if action == copy_action:
            self._copy_selected()
            if item["filepath"] not in self._container._selected:
                CLIPBOARD.filepaths  = [item["filepath"]]
                CLIPBOARD.media_type = "movie"
        elif paste_action and action == paste_action:
            self._paste_here()
        elif action == rename_action:
            self._rename_movie(item)
        elif action == move_action:
            self._move_movie(item)
        elif action == delete_action:
            self._delete_movie_file(item)

    def _rename_movie(self, item: dict):
        old_path = Path(item["filepath"])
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
            self.refresh()
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible de renommer :\n{e}")

    def _move_movie(self, item: dict):
        movies_folder = self.db.get_config("movies_folder")
        if not movies_folder:
            return
        mf = Path(movies_folder)
        folders = sorted(d.name for d in mf.iterdir() if d.is_dir())
        if not folders:
            QMessageBox.information(
                self, "Déplacer",
                "Aucun dossier disponible.\nCréez d'abord un dossier avec '+ Dossier'."
            )
            return

        dlg = QDialog(self)
        dlg.setWindowTitle("Déplacer vers…")
        dlg.setMinimumWidth(300)
        vl = QVBoxLayout(dlg)
        list_widget = QListWidget()
        for folder_name in folders:
            list_widget.addItem(folder_name)
        vl.addWidget(list_widget)

        btn_row = QHBoxLayout()
        ok_btn = QPushButton("Déplacer")
        cancel_btn = QPushButton("Annuler")
        cancel_btn.setObjectName("secondary_btn")
        ok_btn.clicked.connect(dlg.accept)
        cancel_btn.clicked.connect(dlg.reject)
        btn_row.addWidget(ok_btn)
        btn_row.addWidget(cancel_btn)
        vl.addLayout(btn_row)

        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        selected = list_widget.currentItem()
        if not selected:
            return

        folder_name = selected.text()
        old_path = Path(item["filepath"])
        new_path = mf / folder_name / old_path.name
        try:
            new_path.parent.mkdir(exist_ok=True)
            old_path.rename(new_path)
            movie_order = len(self.db.get_collection_movies(folder_name))
            self.db.move_movie_to_collection(
                str(old_path), str(new_path), folder_name, movie_order
            )
            self.refresh()
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible de déplacer :\n{e}")

    def _delete_movie_file(self, item: dict):
        name = Path(item["filepath"]).name
        reply = QMessageBox.question(
            self, "Supprimer",
            f"Supprimer définitivement ce fichier ?\n\n{name}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        try:
            Path(item["filepath"]).unlink(missing_ok=True)
            self.db.delete_movie(item["filepath"])
            self.refresh()
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible de supprimer :\n{e}")

    def _delete_collection(self, collection_name: str):
        movies_folder = self.db.get_config("movies_folder")
        folder = Path(movies_folder) / collection_name if movies_folder else None
        reply = QMessageBox.question(
            self, "Supprimer le dossier",
            f"Supprimer définitivement le dossier et tous ses fichiers ?\n\n{collection_name}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        try:
            if folder and folder.is_dir():
                import shutil
                shutil.rmtree(str(folder))
            self.db.delete_collection(collection_name)
            self.refresh()
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible de supprimer :\n{e}")

    # ── Créer un dossier ──────────────────────────────────────────────────────

    def _create_folder(self):
        movies_folder = self.db.get_config("movies_folder")
        if not movies_folder:
            QMessageBox.warning(self, "Erreur", "Dossier films non configuré.")
            return
        name, ok = QInputDialog.getText(self, "Nouveau dossier", "Nom du dossier :")
        if not ok or not name.strip():
            return
        name = name.strip()
        if any(c in _INVALID_CHARS for c in name):
            QMessageBox.warning(self, "Nom invalide", "Le nom contient des caractères invalides.")
            return
        folder = Path(movies_folder) / name
        try:
            folder.mkdir(exist_ok=True)
            self.refresh()
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible de créer le dossier :\n{e}")
