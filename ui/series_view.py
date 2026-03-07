"""
ui/series_view.py — Vue liste des séries avec recherche.
"""
from pathlib import Path
import shutil

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QScrollArea, QFrame,
    QMenu, QInputDialog, QMessageBox, QPushButton,
)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer
from PyQt6.QtGui import QCursor, QKeySequence, QShortcut

from ui.widgets import MediaListItem, SearchBar

_INVALID_CHARS = set(r'\/:*?"<>|')


class SeriesView(QWidget):
    """Liste de toutes les séries avec barre de recherche."""

    series_selected = pyqtSignal(int)   # series_id

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self._all_series = []
        self._selected_fps: set = set()   # fps = str(series_id)
        self._anchor_fp = None
        self._series_rows: dict = {}      # fp -> {'row': widget, 'series': dict}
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
        title = QLabel("📺 Séries")
        title.setObjectName("page_title")
        top.addWidget(title)
        top.addStretch()

        self._new_folder_btn = QPushButton("+ Dossier")
        self._new_folder_btn.setObjectName("secondary_btn")
        self._new_folder_btn.clicked.connect(self._create_folder)
        top.addWidget(self._new_folder_btn)

        self._search = SearchBar("Rechercher une série…")
        self._search.setFixedWidth(280)
        self._search.textChanged.connect(lambda: self._search_timer.start())
        top.addWidget(self._search)
        layout.addLayout(top)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        layout.addWidget(scroll)

        self._list_container = QWidget()
        self._list_layout = QVBoxLayout(self._list_container)
        self._list_layout.setContentsMargins(0, 0, 0, 0)
        self._list_layout.setSpacing(0)
        self._list_layout.addStretch()
        scroll.setWidget(self._list_container)

        del_sc = QShortcut(QKeySequence(Qt.Key.Key_Delete), self)
        del_sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        del_sc.activated.connect(self._delete_selected)

        self._empty_lbl = QLabel(
            "Aucune série trouvée.\nVérifiez vos paramètres et re-scannez les dossiers."
        )
        self._empty_lbl.setObjectName("subtitle_label")
        self._empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_lbl.setStyleSheet("font-size: 15px; color: #555580; margin: 40px;")

    def refresh(self):
        self._all_series = self.db.get_all_series()
        self._search.clear()
        self._populate(self._all_series)

    def _apply_filter(self):
        query = self._search.text().strip().lower()
        filtered = (
            self._all_series if not query
            else [s for s in self._all_series if query in s["name"].lower()]
        )
        self._populate(filtered)

    def _populate(self, series_list: list):
        self._selected_fps.clear()
        self._anchor_fp = None
        self._series_rows.clear()

        while self._list_layout.count() > 1:
            item = self._list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not series_list:
            self._list_layout.insertWidget(0, self._empty_lbl)
            self._empty_lbl.show()
            return

        self._empty_lbl.hide()

        for s in series_list:
            total   = s.get("episode_count") or s.get("total_episodes") or 0
            watched = s.get("watched_count") or 0
            progress = watched / total if total else 0

            cur_order = s.get("current_episode_order")
            if cur_order is not None:
                status = f"Ép. {cur_order + 1}/{total}"
            elif total > 0 and watched >= total:
                status = f"Terminée — {total} éps."
            else:
                status = f"{total} épisodes"

            badge = "EN COURS" if s.get("last_watched_at") and watched < total else ""
            fp = str(s["id"])

            row = MediaListItem(
                title=s["name"],
                status=status,
                progress=progress,
                is_folder=True,
                badge=badge,
                fp=fp,
            )
            series_id = s["id"]
            row.clicked.connect(
                lambda f=fp: self._handle_selection(f, Qt.KeyboardModifier.NoModifier)
            )
            row.double_clicked.connect(lambda sid=series_id: self.series_selected.emit(sid))
            row.selection_toggled.connect(self._handle_selection)
            row.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            row.customContextMenuRequested.connect(
                lambda _pos, sd=s: self._series_context_menu(sd)
            )
            self._series_rows[fp] = {"row": row, "series": s}
            self._list_layout.insertWidget(self._list_layout.count() - 1, row)

    # ── Sélection ─────────────────────────────────────────────────────────────

    def _handle_selection(self, fp: str, modifiers):
        fps_ordered = list(self._series_rows.keys())
        if modifiers & Qt.KeyboardModifier.ControlModifier:
            if fp in self._selected_fps:
                self._selected_fps.discard(fp)
            else:
                self._selected_fps.add(fp)
                self._anchor_fp = fp
        elif modifiers & Qt.KeyboardModifier.ShiftModifier and self._anchor_fp:
            if self._anchor_fp in fps_ordered and fp in fps_ordered:
                a = fps_ordered.index(self._anchor_fp)
                b = fps_ordered.index(fp)
                self._selected_fps = set(fps_ordered[min(a, b):max(a, b) + 1])
        else:
            self._selected_fps = {fp}
            self._anchor_fp = fp
        self._update_selection_visual()

    def _update_selection_visual(self):
        for fp, item in self._series_rows.items():
            item["row"].set_selected(fp in self._selected_fps)

    # ── Suppression ───────────────────────────────────────────────────────────

    def _delete_selected(self):
        to_delete = [
            self._series_rows[fp]["series"]
            for fp in self._selected_fps
            if fp in self._series_rows
        ]
        if not to_delete:
            return
        if len(to_delete) == 1:
            msg = (
                f"Supprimer définitivement le dossier et tous ses fichiers ?\n\n"
                f"{to_delete[0]['name']}"
            )
        else:
            names = "\n".join(s["name"] for s in to_delete)
            msg = (
                f"Supprimer définitivement {len(to_delete)} dossiers et tous leurs fichiers ?\n\n"
                f"{names}"
            )
        reply = QMessageBox.question(
            self, "Supprimer", msg,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        errors = []
        for series in to_delete:
            folder = Path(series["folder_path"])
            try:
                if folder.is_dir():
                    shutil.rmtree(str(folder))
                self.db.delete_series(series["id"])
            except Exception as e:
                errors.append(f"{series['name']} : {e}")
        if errors:
            QMessageBox.warning(self, "Erreurs", "\n".join(errors))
        self.refresh()

    # ── Contextmenu ──────────────────────────────────────────────────────────

    def _series_context_menu(self, series: dict):
        menu = QMenu(self)
        fp = str(series["id"])

        rename_action = menu.addAction("Renommer le dossier")

        n_selected = sum(1 for f in self._selected_fps if f in self._series_rows)
        if fp in self._selected_fps and n_selected > 1:
            delete_action = menu.addAction(
                f"Supprimer {n_selected} dossiers et leurs fichiers…"
            )
        else:
            delete_action = menu.addAction("Supprimer le dossier et les fichiers…")

        action = menu.exec(QCursor.pos())
        if action == rename_action:
            self._rename_series(series)
        elif action == delete_action:
            if fp not in self._selected_fps or n_selected <= 1:
                self._selected_fps = {fp}
                self._update_selection_visual()
            self._delete_selected()

    # ── Créer un dossier de série ──────────────────────────────────────────────

    def _create_folder(self):
        series_folder = self.db.get_config("series_folder")
        if not series_folder:
            QMessageBox.warning(self, "Erreur", "Dossier séries non configuré.")
            return
        name, ok = QInputDialog.getText(self, "Nouveau dossier", "Nom du dossier de série :")
        if not ok or not name.strip():
            return
        name = name.strip()
        if any(c in _INVALID_CHARS for c in name):
            QMessageBox.warning(self, "Nom invalide", "Le nom contient des caractères invalides.")
            return
        folder = Path(series_folder) / name
        try:
            folder.mkdir(exist_ok=True)
            self.db.upsert_series(name, str(folder), 0)
            self.refresh()
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible de créer le dossier :\n{e}")

    def _rename_series(self, series: dict):
        old_name = series["name"]
        old_folder = Path(series["folder_path"])
        new_name, ok = QInputDialog.getText(
            self, "Renommer la série", "Nouveau nom :", text=old_name
        )
        if not ok or not new_name.strip() or new_name.strip() == old_name:
            return
        new_name = new_name.strip()
        if any(c in _INVALID_CHARS for c in new_name):
            QMessageBox.warning(self, "Nom invalide", "Le nom contient des caractères invalides.")
            return
        new_folder = old_folder.parent / new_name
        try:
            old_folder.rename(new_folder)
            self.db.rename_series_folder(str(old_folder), str(new_folder), new_name)
            self.refresh()
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible de renommer :\n{e}")
