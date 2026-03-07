"""
ui/widgets.py — Widgets réutilisables : MediaCard, SearchBar, ToastNotification, etc.
"""
import json

from PyQt6.QtWidgets import (
    QWidget, QLabel, QVBoxLayout, QHBoxLayout, QLineEdit,
    QFrame, QProgressBar, QPushButton, QSizePolicy, QApplication,
    QScrollArea, QGraphicsOpacityEffect,
)
from PyQt6.QtCore import (
    Qt, QTimer, pyqtSignal, QPropertyAnimation, QEasingCurve,
    QSize, QPoint, QMimeData, QThread,
)
from PyQt6.QtGui import QFont, QDrag


# ── Clipboard partagé ────────────────────────────────────────────────────────────

class _Clipboard:
    def __init__(self):
        self.filepaths: list = []
        self.media_type: str = ""  # "episode" or "movie"

CLIPBOARD = _Clipboard()


# ── FileOpWorker ─────────────────────────────────────────────────────────────────

class FileOpWorker(QThread):
    """
    Exécute des opérations de fichiers en arrière-plan.
    mode='copy'   → ops = [(src_path, dst_path), ...]
    mode='delete' → ops = [(fp, None), ...]
    finished émet : [(src_str, err_str), ...] — err_str vide si succès
    """

    progress = pyqtSignal(int, int)   # current, total
    finished = pyqtSignal(list)       # [(src_str, err_str), ...]

    def __init__(self, mode: str, ops: list, parent=None):
        super().__init__(parent)
        self._mode = mode
        self._ops  = ops

    def run(self):
        import os as _os
        import shutil as _shutil
        from pathlib import Path as _Path
        results = []
        total = len(self._ops)
        for i, (src, dst) in enumerate(self._ops):
            err = ""
            try:
                if self._mode == 'copy':
                    # Hardlink d'abord : instantané si même volume NTFS
                    try:
                        _os.link(str(src), str(dst))
                    except OSError:
                        # Volume différent ou FS sans hardlinks → copie classique
                        _shutil.copy2(str(src), str(dst))
                else:
                    _Path(str(src)).unlink(missing_ok=True)
            except Exception as e:
                err = str(e)
            results.append((str(src), err))
            self.progress.emit(i + 1, total)
        self.finished.emit(results)


# ── BusyBanner ────────────────────────────────────────────────────────────────────

class BusyBanner(QFrame):
    """Bandeau de progression affiché pendant une opération de fichier."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(46)
        self.setStyleSheet(
            "QFrame {"
            "  background: rgba(20,20,60,220);"
            "  border: 1px solid rgba(123,140,222,180);"
            "  border-radius: 6px;"
            "  margin-bottom: 4px;"
            "}"
        )

        row = QHBoxLayout(self)
        row.setContentsMargins(14, 0, 14, 0)
        row.setSpacing(12)

        self._lbl = QLabel("Opération en cours…")
        self._lbl.setStyleSheet(
            "color: #c0c0ff; font-size: 12px; background: transparent; border: none;"
        )
        row.addWidget(self._lbl)

        self._bar = QProgressBar()
        self._bar.setTextVisible(False)
        self._bar.setFixedHeight(6)
        self._bar.setMaximum(0)   # mode indéterminé par défaut
        self._bar.setStyleSheet(
            "QProgressBar { background: rgba(30,30,80,180); border-radius: 3px; border: none; }"
            "QProgressBar::chunk { background: #7b8cde; border-radius: 3px; }"
        )
        row.addWidget(self._bar, 1)

        self.hide()

    def start(self, message: str, total: int = 0):
        self._lbl.setText(message)
        self._bar.setMaximum(total if total > 0 else 0)
        self._bar.setValue(0)
        self.show()

    def set_progress(self, current: int, total: int):
        if self._bar.maximum() != total:
            self._bar.setMaximum(total)
        self._bar.setValue(current)

    def stop(self):
        self.hide()


# ── Helpers ────────────────────────────────────────────────────────────────────

def format_duration(seconds: float) -> str:
    if seconds <= 0:
        return "--:--"
    seconds = int(seconds)
    h = seconds // 3600
    m = (seconds % 3600) // 60
    s = seconds % 60
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


# ── SearchBar ──────────────────────────────────────────────────────────────────

class SearchBar(QLineEdit):
    def __init__(self, placeholder: str = "Rechercher…", parent=None):
        super().__init__(parent)
        self.setObjectName("search_bar")
        self.setPlaceholderText(placeholder)
        self.setClearButtonEnabled(True)
        self.setMinimumHeight(38)


# ── MediaCard ──────────────────────────────────────────────────────────────────

class MediaCard(QFrame):
    """Carte cliquable pour série, film, ou collection."""

    clicked = pyqtSignal()

    def __init__(
        self,
        title: str,
        subtitle: str = "",
        progress: float = 0.0,   # 0.0–1.0
        icon: str = "🎬",
        badge: str = "",
        parent=None,
    ):
        super().__init__(parent)
        self.setObjectName("media_card")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(180)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(6)

        # Icon
        icon_lbl = QLabel(icon)
        icon_lbl.setObjectName("card_icon")
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        font = icon_lbl.font()
        font.setPointSize(32)
        icon_lbl.setFont(font)
        layout.addWidget(icon_lbl)

        layout.addStretch()

        # Badge (ex: "EN COURS")
        if badge:
            badge_lbl = QLabel(badge)
            badge_lbl.setObjectName("card_badge")
            badge_lbl.setAlignment(Qt.AlignmentFlag.AlignLeft)
            layout.addWidget(badge_lbl)

        # Title
        title_lbl = QLabel(title)
        title_lbl.setObjectName("card_title")
        title_lbl.setWordWrap(True)
        title_lbl.setAlignment(Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(title_lbl)

        # Subtitle
        if subtitle:
            sub_lbl = QLabel(subtitle)
            sub_lbl.setObjectName("card_subtitle")
            sub_lbl.setWordWrap(True)
            layout.addWidget(sub_lbl)

        # Progress bar
        if progress > 0:
            bar = QProgressBar()
            bar.setValue(int(progress * 100))
            bar.setTextVisible(False)
            bar.setFixedHeight(4)
            layout.addWidget(bar)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


# ── MediaListItem ───────────────────────────────────────────────────────────────

class MediaListItem(QFrame):
    """
    Ligne de liste cliquable (hauteur fixe) pour film, série ou collection.
    is_folder=True   → icône 📁, fond distinct, flèche ›
    is_folder=False  → icône ▶, fond normal
    draggable=True   → poignée de drag + signaux drag_initiated / selection_toggled
    """

    clicked           = pyqtSignal()
    double_clicked    = pyqtSignal()
    drag_initiated    = pyqtSignal(str)         # fp — uniquement si draggable=True
    selection_toggled = pyqtSignal(str, object) # fp, modifiers — si draggable=True

    def __init__(
        self,
        title: str,
        status: str = "",
        progress: float = 0.0,
        is_folder: bool = False,
        badge: str = "",
        draggable: bool = False,
        fp: str = "",
        parent=None,
    ):
        super().__init__(parent)
        self._fp = fp
        self._draggable = draggable
        self._selected = False
        self.setObjectName("list_item_folder" if is_folder else "list_item_file")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(54)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ── Ligne principale ──
        row = QWidget()
        row.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(14, 0, 14, 0)
        row_layout.setSpacing(10)

        # Poignée drag (optionnelle)
        if draggable:
            self._handle = DragHandle()
            self._handle.drag_initiated.connect(lambda: self.drag_initiated.emit(self._fp))
            row_layout.addWidget(self._handle)

        # Icône
        icon_lbl = QLabel("📁" if is_folder else "▶")
        icon_lbl.setObjectName("list_item_icon")
        icon_lbl.setFixedWidth(26)
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row_layout.addWidget(icon_lbl)

        # Titre (prend toute la largeur restante)
        title_lbl = QLabel(title)
        title_lbl.setObjectName("list_item_title")
        title_lbl.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        title_lbl.setMinimumWidth(0)
        if is_folder:
            f = title_lbl.font()
            f.setBold(True)
            title_lbl.setFont(f)
        row_layout.addWidget(title_lbl)

        # Badge (ex: EN COURS)
        if badge:
            badge_lbl = QLabel(badge)
            badge_lbl.setObjectName("list_item_badge")
            row_layout.addWidget(badge_lbl)

        # Statut (à droite)
        if status:
            status_lbl = QLabel(status)
            status_lbl.setObjectName("list_item_status")
            status_lbl.setAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            row_layout.addWidget(status_lbl)

        # Flèche › pour les dossiers
        if is_folder:
            arrow = QLabel("›")
            arrow.setObjectName("list_item_arrow")
            arrow.setFixedWidth(16)
            arrow.setAlignment(Qt.AlignmentFlag.AlignCenter)
            row_layout.addWidget(arrow)

        outer.addWidget(row, 1)

        # ── Barre de progression (3 px en bas) ──
        bar = QProgressBar()
        bar.setValue(int(progress * 100))
        bar.setTextVisible(False)
        bar.setFixedHeight(3)
        outer.addWidget(bar)

        self._press_pos = None

    def set_selected(self, selected: bool):
        self._selected = selected
        if selected:
            self.setStyleSheet("background-color: rgba(123, 140, 222, 50);")
        else:
            self.setStyleSheet("")
        self.update()

    def set_drop_target(self, active: bool):
        """Surbrillance quand un drag hover sur cet élément (dossier cible)."""
        if active:
            self.setStyleSheet("border: 2px solid #7b8cde; background: rgba(123, 140, 222, 40);")
        else:
            self.setStyleSheet("")
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            mods = event.modifiers()
            if mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
                self.selection_toggled.emit(self._fp, mods)
                self._press_pos = None
            else:
                # On mémorise la position ; le clic sera émis à la release si pas de drag
                self._press_pos = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (self._draggable
                and event.buttons() & Qt.MouseButton.LeftButton
                and self._press_pos is not None):
            dist = (event.position().toPoint() - self._press_pos).manhattanLength()
            if dist > QApplication.startDragDistance():
                self._press_pos = None
                self.drag_initiated.emit(self._fp)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._press_pos is not None:
            self._press_pos = None
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = None
            self.double_clicked.emit()
        super().mouseDoubleClickEvent(event)


# ── DragHandle ──────────────────────────────────────────────────────────────────

class DragHandle(QLabel):
    """Poignée de déplacement pour le drag-drop."""

    drag_initiated = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__("⠿", parent)
        self.setObjectName("drag_handle")
        self.setCursor(Qt.CursorShape.SizeVerCursor)
        self.setFixedWidth(20)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet("color: #555580; font-size: 16px; background: transparent;")
        self._press_pos = None

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._press_pos = e.position().toPoint()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.MouseButton.LeftButton and self._press_pos is not None:
            dist = (e.position().toPoint() - self._press_pos).manhattanLength()
            if dist > QApplication.startDragDistance():
                self.drag_initiated.emit()
                self._press_pos = None
        super().mouseMoveEvent(e)


# ── DropPlaceholder ──────────────────────────────────────────────────────────────

class _DropPlaceholder(QFrame):
    """Zone visuelle indiquant l'emplacement de dépôt pendant le drag."""

    def __init__(self, height: int, parent=None):
        super().__init__(parent)
        self.setFixedHeight(max(height, 40))
        self.setStyleSheet(
            "QFrame {"
            "  background: rgba(123, 140, 222, 18);"
            "  border: 2px dashed rgba(123, 140, 222, 200);"
            "  border-radius: 6px;"
            "  margin: 1px 0;"
            "}"
        )


# ── DragDropListContainer ────────────────────────────────────────────────────────

class DragDropListContainer(QWidget):
    """
    Conteneur de liste avec drag-drop pour réordonner les items.
    Pendant le drag :
      - les items glissés sont estompés (opacité 30 %)
      - un placeholder dashed se déplace entre les items pour indiquer le dépôt
      - le scroll de la QScrollArea parente est automatique près des bords
    Supporte aussi le drop sur un item dossier (is_folder=True) :
      - signal dropped_on_folder(fps, folder_fp) est émis
    """

    reordered        = pyqtSignal(list)         # liste ordonnée de filepaths
    dropped_on_folder = pyqtSignal(list, str)   # [fps déplacés], fp du dossier cible

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(6)

        self._layout.addStretch()

        self._items = []          # [{'fp': str, 'widget': QWidget, 'is_folder': bool}]
        self._selected = set()    # filepaths sélectionnés
        self._anchor_fp = None

        # État du drag en cours
        self._dragging_fps: set = set()
        self._placeholder: _DropPlaceholder | None = None
        self._ph_insert_idx: int = 0   # position dans la liste des non-glissés
        self._hover_folder: dict | None = None  # item dossier survolé

        # Auto-scroll
        self._scroll_timer = QTimer(self)
        self._scroll_timer.setInterval(25)
        self._scroll_timer.timeout.connect(self._do_auto_scroll)
        self._scroll_dir = 0  # -1 = haut, 0 = stop, 1 = bas

    # ── API publique ──────────────────────────────────────────────────────────

    def add_item(self, fp: str, widget: QWidget, is_folder: bool = False):
        self._items.append({'fp': fp, 'widget': widget, 'is_folder': is_folder})
        self._layout.insertWidget(self._layout.count() - 1, widget)
        if hasattr(widget, 'drag_initiated'):
            widget.drag_initiated.connect(lambda f=fp: self._start_drag(f))
        if hasattr(widget, 'selection_toggled'):
            widget.selection_toggled.connect(self._handle_selection)

    def clear_items(self):
        self._end_drag()
        while self._layout.count() > 1:   # garder le stretch final
            item = self._layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._items.clear()
        self._selected.clear()
        self._anchor_fp = None

    # ── Sélection ─────────────────────────────────────────────────────────────

    def _handle_selection(self, fp: str, modifiers):
        if modifiers & Qt.KeyboardModifier.ControlModifier:
            if fp in self._selected:
                self._selected.discard(fp)
            else:
                self._selected.add(fp)
                self._anchor_fp = fp
        elif modifiers & Qt.KeyboardModifier.ShiftModifier and self._anchor_fp:
            fps = [it['fp'] for it in self._items]
            if self._anchor_fp in fps and fp in fps:
                a, b = fps.index(self._anchor_fp), fps.index(fp)
                self._selected = set(fps[min(a, b):max(a, b) + 1])
        else:
            self._selected = {fp}
            self._anchor_fp = fp
        self._update_selection_visual()

    def _update_selection_visual(self):
        for it in self._items:
            if hasattr(it['widget'], 'set_selected'):
                it['widget'].set_selected(it['fp'] in self._selected)

    # ── Drag source ───────────────────────────────────────────────────────────

    def _start_drag(self, source_fp: str):
        self._end_drag()   # sécurité : nettoyer tout drag précédent

        if source_fp not in self._selected:
            self._selected = {source_fp}
            self._anchor_fp = source_fp
            self._update_selection_visual()

        self._dragging_fps = set(self._selected)

        # Placeholder = hauteur d'UN seul item (lisible peu importe la sélection)
        drag_widgets = [it['widget'] for it in self._items if it['fp'] in self._dragging_fps]
        ph_h = (drag_widgets[0].sizeHint().height() or 64) if drag_widgets else 64

        # Estomper les items glissés
        for it in self._items:
            if it['fp'] in self._dragging_fps:
                eff = QGraphicsOpacityEffect()
                eff.setOpacity(0.25)
                it['widget'].setGraphicsEffect(eff)

        # Position initiale du placeholder : juste avant le premier item glissé
        non_drag = [it for it in self._items if it['fp'] not in self._dragging_fps]
        first_drag_pos = next(
            (i for i, it in enumerate(self._items) if it['fp'] in self._dragging_fps), 0
        )
        self._ph_insert_idx = sum(
            1 for it in self._items[:first_drag_pos] if it['fp'] not in self._dragging_fps
        )

        # Créer et insérer le placeholder
        self._placeholder = _DropPlaceholder(ph_h)
        self._insert_placeholder_at(non_drag, self._ph_insert_idx)

        # Lancer le drag (bloquant — traite les events dans une boucle imbriquée)
        mime = QMimeData()
        mime.setText(json.dumps(list(self._dragging_fps)))
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.MoveAction)

        # Nettoyage si annulé (si drop a eu lieu, _end_drag a déjà été appelé)
        self._end_drag()

    def _insert_placeholder_at(self, non_drag: list, idx: int):
        """Insère le placeholder avant non_drag[idx] dans le layout."""
        if idx < len(non_drag):
            target = non_drag[idx]['widget']
            self._layout.insertWidget(self._layout.indexOf(target), self._placeholder)
        else:
            self._layout.insertWidget(self._layout.count() - 1, self._placeholder)

    def _end_drag(self):
        """Nettoie l'état de drag (appelable plusieurs fois sans effet de bord)."""
        self._scroll_timer.stop()
        self._scroll_dir = 0

        # Restaurer l'opacité
        for it in self._items:
            if it['fp'] in self._dragging_fps:
                it['widget'].setGraphicsEffect(None)

        # Effacer le surlignage dossier
        if self._hover_folder and hasattr(self._hover_folder['widget'], 'set_drop_target'):
            self._hover_folder['widget'].set_drop_target(False)
        self._hover_folder = None

        # Supprimer le placeholder
        if self._placeholder is not None:
            self._layout.removeWidget(self._placeholder)
            self._placeholder.deleteLater()
            self._placeholder = None

        self._dragging_fps.clear()
        self._ph_insert_idx = 0

    def _folder_at_pos(self, pos):
        """Retourne l'item dossier (non-glissé) sous le curseur, ou None."""
        for it in self._items:
            if it.get('is_folder') and it['fp'] not in self._dragging_fps:
                w = it['widget']
                if w.rect().contains(w.mapFrom(self, pos)):
                    return it
        return None

    # ── Drop target events ────────────────────────────────────────────────────

    def dragEnterEvent(self, event):
        if event.mimeData().hasText():
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        if not event.mimeData().hasText():
            return

        pos = event.position().toPoint()
        folder_hit = self._folder_at_pos(pos)

        # Gérer transition hover-dossier
        if folder_hit != self._hover_folder:
            # Effacer ancien surlignage
            if self._hover_folder and hasattr(self._hover_folder['widget'], 'set_drop_target'):
                self._hover_folder['widget'].set_drop_target(False)
            self._hover_folder = folder_hit
            if folder_hit:
                if hasattr(folder_hit['widget'], 'set_drop_target'):
                    folder_hit['widget'].set_drop_target(True)
                # Cacher le placeholder pendant le hover-dossier
                if self._placeholder:
                    self._placeholder.hide()
            else:
                # Réafficher le placeholder
                if self._placeholder:
                    self._placeholder.show()

        if not folder_hit and self._placeholder is not None:
            non_drag = [it for it in self._items if it['fp'] not in self._dragging_fps]
            new_idx = len(non_drag)
            for i, it in enumerate(non_drag):
                if pos.y() < it['widget'].geometry().center().y():
                    new_idx = i
                    break
            if new_idx != self._ph_insert_idx:
                self._ph_insert_idx = new_idx
                self._layout.removeWidget(self._placeholder)
                self._insert_placeholder_at(non_drag, new_idx)

        event.acceptProposedAction()
        self._update_auto_scroll(pos)

    def dragLeaveEvent(self, event):
        # Arrêter le scroll mais garder le placeholder (au cas où la souris revient)
        self._scroll_timer.stop()
        self._scroll_dir = 0

    def dropEvent(self, event):
        if not event.mimeData().hasText():
            return

        fps_to_move = set(json.loads(event.mimeData().text()))
        hover_folder = self._hover_folder
        insert_idx = self._ph_insert_idx  # capturer avant _end_drag

        self._end_drag()

        if hover_folder:
            # Drop sur dossier → signal de déplacement vers collection
            self.dropped_on_folder.emit(list(fps_to_move), hover_folder['fp'])
            event.acceptProposedAction()
            return

        # Reconstruire l'ordre (réordonnancement normal)
        non_drag = [it for it in self._items if it['fp'] not in fps_to_move]
        moving   = [it for it in self._items if it['fp'] in fps_to_move]
        insert_idx = max(0, min(insert_idx, len(non_drag)))
        result = non_drag[:insert_idx] + moving + non_drag[insert_idx:]

        for it in self._items:
            self._layout.removeWidget(it['widget'])
        self._items = result
        for it in self._items:
            self._layout.insertWidget(self._layout.count() - 1, it['widget'])

        self._save_order()
        event.acceptProposedAction()

    # ── Auto-scroll ───────────────────────────────────────────────────────────

    def _find_scroll_area(self) -> QScrollArea | None:
        w = self.parent()
        while w:
            if isinstance(w, QScrollArea):
                return w
            w = w.parent()
        return None

    def _update_auto_scroll(self, pos: QPoint):
        scroll = self._find_scroll_area()
        if not scroll:
            self._scroll_dir = 0
            self._scroll_timer.stop()
            return
        local = self.mapTo(scroll.viewport(), pos)
        margin = 55
        if local.y() < margin:
            self._scroll_dir = -1
            if not self._scroll_timer.isActive():
                self._scroll_timer.start()
        elif local.y() > scroll.viewport().height() - margin:
            self._scroll_dir = 1
            if not self._scroll_timer.isActive():
                self._scroll_timer.start()
        else:
            self._scroll_dir = 0
            self._scroll_timer.stop()

    def _do_auto_scroll(self):
        scroll = self._find_scroll_area()
        if scroll and self._scroll_dir:
            bar = scroll.verticalScrollBar()
            bar.setValue(bar.value() + self._scroll_dir * 18)

    def _save_order(self):
        self.reordered.emit([it['fp'] for it in self._items])


# ── EpisodeItem ─────────────────────────────────────────────────────────────────

class EpisodeItem(QFrame):
    """Ligne d'épisode dans la liste d'une série."""

    play_requested     = pyqtSignal(str)           # filepath
    toggle_watched     = pyqtSignal(str, bool)     # filepath, new_watched_state
    drag_initiated     = pyqtSignal(str)           # filepath
    selection_toggled  = pyqtSignal(str, object)   # filepath, modifiers

    def __init__(self, ep: dict, is_current: bool = False, parent=None):
        super().__init__(parent)
        self.ep = ep
        self.filepath = ep["filepath"]
        self._selected = False
        self._press_pos = None

        if is_current:
            self.setObjectName("episode_item_current")
        elif ep.get("watched"):
            self.setObjectName("episode_item_watched")
        else:
            self.setObjectName("episode_item")

        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(64)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 12, 0)
        layout.setSpacing(12)

        # Poignée de déplacement
        self._handle = DragHandle()
        self._handle.drag_initiated.connect(lambda: self.drag_initiated.emit(self.filepath))
        layout.addWidget(self._handle)

        # Watched indicator
        self._watched_btn = QPushButton("✓" if ep.get("watched") else "○")
        self._watched_btn.setObjectName("icon_btn")
        self._watched_btn.setFixedSize(28, 28)
        self._watched_btn.setToolTip("Marquer vu/non vu")
        self._watched_btn.clicked.connect(self._on_toggle_watched)
        layout.addWidget(self._watched_btn)

        # Info
        info_layout = QVBoxLayout()
        info_layout.setSpacing(2)

        name = ep["filename"]
        name_lbl = QLabel(name)
        name_lbl.setObjectName("card_title")
        font = name_lbl.font()
        font.setPointSize(11)
        if ep.get("watched"):
            font.setItalic(True)
        name_lbl.setFont(font)
        name_lbl.setStyleSheet(
            "color: #777799;" if ep.get("watched") else "color: #ffffff;"
        )
        info_layout.addWidget(name_lbl)

        # Position / durée
        pos = ep.get("last_position", 0)
        dur = ep.get("duration", 0)
        if pos and pos > 0 and not ep.get("watched"):
            pos_lbl = QLabel(f"En cours : {format_duration(pos)}")
            pos_lbl.setObjectName("card_subtitle")
            pos_lbl.setStyleSheet("color: #7b8cde;")
            info_layout.addWidget(pos_lbl)

        layout.addLayout(info_layout)
        layout.addStretch()

        if is_current:
            cur_lbl = QLabel("▶ EN COURS")
            cur_lbl.setObjectName("card_badge")
            cur_lbl.setStyleSheet("color: #7b8cde; font-weight: bold;")
            layout.addWidget(cur_lbl)

        # Play button
        play_btn = QPushButton("▶")
        play_btn.setObjectName("icon_btn")
        play_btn.setFixedSize(32, 32)
        play_btn.setToolTip("Lire")
        play_btn.clicked.connect(lambda: self.play_requested.emit(self.filepath))
        layout.addWidget(play_btn)

    def set_selected(self, selected: bool):
        self._selected = selected
        if selected:
            self.setStyleSheet("background-color: rgba(123, 140, 222, 50);")
        else:
            self.setStyleSheet("")
        self.update()

    def _on_toggle_watched(self):
        new_state = not self.ep.get("watched", False)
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
        self.play_requested.emit(self.filepath)
        super().mouseDoubleClickEvent(event)


# ── InProgressItem ─────────────────────────────────────────────────────────────

class InProgressItem(QFrame):
    """Ligne dans la vue 'En cours' — hauteur fixe 72 px, titre tronqué."""

    resume_requested = pyqtSignal(dict)  # item dict
    reset_requested  = pyqtSignal(dict)  # item dict

    def __init__(self, item: dict, parent=None):
        super().__init__(parent)
        self.item = item
        self.setObjectName("progress_item")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(72)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 16, 0)
        layout.setSpacing(12)

        # Icône fixe
        icon = "📺" if item["media_type"] == "episode" else "🎬"
        icon_lbl = QLabel(icon)
        icon_lbl.setFixedSize(32, 32)
        font = icon_lbl.font()
        font.setPointSize(18)
        icon_lbl.setFont(font)
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(icon_lbl)

        # Section info (compressible — ne pousse pas les boutons)
        info = QVBoxLayout()
        info.setSpacing(2)
        info.setContentsMargins(0, 0, 0, 0)

        if item["media_type"] == "episode":
            title = f"{item.get('series_name', '')} — {item.get('name', '')}"
        else:
            coll = item.get("collection_name")
            title = f"{coll} — {item['name']}" if coll else item["name"]

        title_lbl = QLabel(title)
        title_lbl.setObjectName("card_title")
        title_lbl.setStyleSheet("color: #ffffff; font-size: 13px;")
        title_lbl.setMinimumWidth(0)
        title_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        info.addWidget(title_lbl)

        pos = item.get("last_position", 0)
        dur = item.get("duration", 0)
        pos_str = format_duration(pos)
        dur_str = format_duration(dur) if dur else "?"
        sub_lbl = QLabel(f"{pos_str} / {dur_str}")
        sub_lbl.setObjectName("card_subtitle")
        sub_lbl.setMinimumWidth(0)
        info.addWidget(sub_lbl)

        # Barre de progression (toujours présente pour uniformité)
        bar = QProgressBar()
        bar.setValue(int(min(pos / dur, 1.0) * 100) if dur and pos else 0)
        bar.setTextVisible(False)
        bar.setFixedHeight(3)
        info.addWidget(bar)

        layout.addLayout(info, 1)

        # Boutons — taille fixe identique pour toutes les lignes
        resume_btn = QPushButton("▶ Reprendre")
        resume_btn.setFixedSize(120, 34)
        resume_btn.clicked.connect(lambda: self.resume_requested.emit(self.item))
        layout.addWidget(resume_btn)

        clear_btn = QPushButton("✕")
        clear_btn.setObjectName("icon_btn")
        clear_btn.setFixedSize(28, 28)
        clear_btn.setToolTip("Supprimer la progression")
        clear_btn.clicked.connect(lambda: self.reset_requested.emit(self.item))
        layout.addWidget(clear_btn)

    def mouseDoubleClickEvent(self, event):
        self.resume_requested.emit(self.item)
        super().mouseDoubleClickEvent(event)


# ── ToastNotification ──────────────────────────────────────────────────────────

class ToastNotification(QLabel):
    """Notification toast qui s'affiche puis disparaît."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet(
            """
            QLabel {
                background-color: rgba(30, 30, 70, 220);
                color: #c0c0ff;
                border: 1px solid rgba(123, 140, 222, 180);
                border-radius: 10px;
                padding: 10px 20px;
                font-size: 13px;
                font-weight: bold;
            }
            """
        )
        self.setMinimumHeight(42)
        self.hide()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_message(self, text: str, duration_ms: int = 3000):
        self.setText(text)
        self.adjustSize()
        self._reposition()
        self.show()
        self.raise_()
        self._timer.start(duration_ms)

    def _reposition(self):
        if self.parent():
            pw = self.parent().width()
            self.setFixedWidth(min(pw - 40, 500))
            x = (pw - self.width()) // 2
            self.move(x, 20)


# ── FlowLayout (cartes adaptatives) ─────────────────────────────────────────────

class FlowLayout(object):
    """
    Layout de type flow (grille responsive).
    Utilisé via GridWidget.
    """
    pass
