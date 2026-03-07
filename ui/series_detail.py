"""
ui/series_detail.py — Vue détail d'une série (liste des épisodes).
"""
from pathlib import Path

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QFrame, QSizePolicy, QMenu, QInputDialog, QMessageBox,
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QCursor, QKeySequence, QShortcut

from ui.widgets import (
    EpisodeItem, DragDropListContainer, format_duration,
    CLIPBOARD, FileOpWorker, BusyBanner,
)

_INVALID_CHARS = set(r'\/:*?"<>|')


class SeriesDetailView(QWidget):
    """Affiche tous les épisodes d'une série avec la progression."""

    play_requested   = pyqtSignal(str, float)   # filepath, start_position
    back_requested   = pyqtSignal()

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self._series   = None
        self._episodes = []
        self._busy     = False
        self._worker   = None
        self._pending_ops: list = []
        self._pending_skipped: list = []
        self._pending_delete_fps: list = []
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

        # ── Bandeau de chargement ─────────────────────────────────────────────
        self._busy_banner = BusyBanner()
        layout.addWidget(self._busy_banner)

        # ── Liste des épisodes ────────────────────────────────────────────────
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        layout.addWidget(scroll)

        self._ep_container = DragDropListContainer()
        self._ep_container.reordered.connect(self._on_episodes_reordered)
        scroll.setWidget(self._ep_container)

        # Raccourcis copier/coller/supprimer
        copy_sc = QShortcut(QKeySequence.StandardKey.Copy, self)
        copy_sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        copy_sc.activated.connect(self._copy_selected)
        paste_sc = QShortcut(QKeySequence.StandardKey.Paste, self)
        paste_sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        paste_sc.activated.connect(self._paste_here)
        del_sc = QShortcut(QKeySequence(Qt.Key.Key_Delete), self)
        del_sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        del_sc.activated.connect(self._delete_selected)

    def load_series(self, series_id: int):
        self._series   = self.db.get_series_by_id(series_id)
        if not self._series:
            return
        self._episodes = self.db.get_episodes_by_series(series_id)
        self._refresh_ui()

    def _refresh_ui(self):
        if not self._series:
            return

        self._ep_container.clear_items()

        s     = self._series
        eps   = self._episodes
        total   = len(eps)
        watched = sum(1 for e in eps if e.get("watched"))

        self._title_lbl.setText(s["name"])
        self._sub_lbl.setText(f"{watched}/{total} épisodes vus")

        current_ep = next((e for e in eps if not e.get("watched")), None)

        if current_ep:
            self._resume_btn.setEnabled(True)
            self._resume_btn.setText(f"▶ Reprendre — {current_ep['filename']}")
        else:
            self._resume_btn.setEnabled(False)
            self._resume_btn.setText("✓ Série terminée")

        self._restart_btn.setEnabled(bool(eps))

        for ep in eps:
            is_current = current_ep and ep["filepath"] == current_ep["filepath"]
            item = EpisodeItem(ep, is_current=bool(is_current), parent=self._ep_container)
            item.play_requested.connect(
                lambda fp, e=ep: self.play_requested.emit(fp, e.get("last_position", 0))
            )
            item.toggle_watched.connect(self._on_toggle_watched)
            item.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            item.customContextMenuRequested.connect(
                lambda _pos, ep_data=ep: self._episode_context_menu(ep_data)
            )
            self._ep_container.add_item(ep["filepath"], item)

        if current_ep:
            idx = next(
                (i for i, e in enumerate(eps) if e["filepath"] == current_ep["filepath"]),
                0,
            )
            from PyQt6.QtCore import QTimer
            QTimer.singleShot(100, lambda: self._scroll_to_episode(idx))

    def _scroll_to_episode(self, idx: int):
        items = self._ep_container._items
        if 0 <= idx < len(items):
            widget = items[idx]['widget']
            if widget:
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
        if self._series:
            self.load_series(self._series["id"])

    def _on_episodes_reordered(self, fps: list):
        self.db.update_episodes_order(fps)
        if self._series:
            self._episodes = self.db.get_episodes_by_series(self._series["id"])
            self._refresh_ui()

    # ── Copier / Coller ───────────────────────────────────────────────────────

    def _copy_selected(self):
        selected = self._ep_container._selected
        if selected:
            CLIPBOARD.filepaths  = list(selected)
            CLIPBOARD.media_type = "episode"

    def _paste_here(self):
        if self._busy:
            return
        if not CLIPBOARD.filepaths or CLIPBOARD.media_type != "episode":
            return
        if not self._series:
            return

        dest_folder = Path(self._series["folder_path"])
        ops     = []   # [(src_Path, dst_Path), ...]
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
        base_order = len(self._episodes)
        for i, ((src, dst), (_, err)) in enumerate(zip(ops, results)):
            if not err:
                self.db.upsert_episode(
                    self._series["id"], Path(dst).name, str(dst), base_order + i
                )
            else:
                errors.append(f"{Path(src).name} : {err}")
        if errors:
            QMessageBox.warning(self, "Erreurs lors du collage", "\n".join(errors))
        if self._series:
            self.load_series(self._series["id"])

    # ── Contextmenu ──────────────────────────────────────────────────────────

    def _episode_context_menu(self, ep: dict):
        menu = QMenu(self)
        selected = self._ep_container._selected

        if ep["filepath"] in selected and len(selected) > 1:
            copy_action = menu.addAction(f"Copier {len(selected)} fichier(s)  Ctrl+C")
        else:
            copy_action = menu.addAction("Copier le fichier  Ctrl+C")

        menu.addSeparator()

        paste_action = None
        if not self._busy and CLIPBOARD.filepaths and CLIPBOARD.media_type == "episode":
            paste_action = menu.addAction(
                f"Coller ici ({len(CLIPBOARD.filepaths)} fichier(s))  Ctrl+V"
            )

        menu.addSeparator()
        rename_action = menu.addAction("Renommer le fichier")
        delete_action = menu.addAction("Supprimer le fichier")

        action = menu.exec(QCursor.pos())

        if action == copy_action:
            self._copy_selected()
            if ep["filepath"] not in self._ep_container._selected:
                CLIPBOARD.filepaths  = [ep["filepath"]]
                CLIPBOARD.media_type = "episode"
        elif paste_action and action == paste_action:
            self._paste_here()
        elif action == rename_action:
            self._rename_episode(ep)
        elif action == delete_action:
            self._delete_episode(ep)

    def _delete_selected(self):
        """Supprime tous les épisodes sélectionnés (touche Suppr)."""
        selected = set(self._ep_container._selected)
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

    def _delete_episode(self, ep: dict):
        if self._busy:
            return
        selected = self._ep_container._selected
        if ep["filepath"] in selected and len(selected) > 1:
            fps = list(selected)
            msg = f"Supprimer définitivement {len(fps)} fichiers ?"
        else:
            fps = [ep["filepath"]]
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
                self.db.delete_episode(fp)
            else:
                errors.append(f"{Path(fp).name} : {err}")
        if errors:
            QMessageBox.warning(self, "Erreurs", "\n".join(errors))
        if self._series:
            self.load_series(self._series["id"])

    def _rename_episode(self, ep: dict):
        old_path = Path(ep["filepath"])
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
            self.db.rename_episode_file(str(old_path), str(new_path), new_path.name)
            if self._series:
                self.load_series(self._series["id"])
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible de renommer :\n{e}")
