"""
ui/widgets.py — Widgets réutilisables : MediaCard, SearchBar, ToastNotification, etc.
"""
from PyQt6.QtWidgets import (
    QWidget, QLabel, QVBoxLayout, QHBoxLayout, QLineEdit,
    QFrame, QProgressBar, QPushButton, QSizePolicy, QApplication,
)
from PyQt6.QtCore import (
    Qt, QTimer, pyqtSignal, QPropertyAnimation, QEasingCurve,
    QSize, QPoint,
)
from PyQt6.QtGui import QFont, QColor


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


# ── EpisodeItem ─────────────────────────────────────────────────────────────────

class EpisodeItem(QFrame):
    """Ligne d'épisode dans la liste d'une série."""

    play_requested = pyqtSignal(str)   # filepath
    toggle_watched = pyqtSignal(str, bool)  # filepath, new_watched_state

    def __init__(self, ep: dict, is_current: bool = False, parent=None):
        super().__init__(parent)
        self.ep = ep
        self.filepath = ep["filepath"]

        if is_current:
            self.setObjectName("episode_item_current")
        elif ep.get("watched"):
            self.setObjectName("episode_item_watched")
        else:
            self.setObjectName("episode_item")

        self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(12)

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

    def _on_toggle_watched(self):
        new_state = not self.ep.get("watched", False)
        self.toggle_watched.emit(self.filepath, new_state)

    def mouseDoubleClickEvent(self, event):
        self.play_requested.emit(self.filepath)
        super().mouseDoubleClickEvent(event)


# ── InProgressItem ─────────────────────────────────────────────────────────────

class InProgressItem(QFrame):
    """Ligne dans la vue 'En cours'."""

    resume_requested = pyqtSignal(dict)  # item dict

    def __init__(self, item: dict, parent=None):
        super().__init__(parent)
        self.item = item
        self.setObjectName("progress_item")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(14)

        # Icon
        icon = "📺" if item["media_type"] == "episode" else "🎬"
        icon_lbl = QLabel(icon)
        icon_lbl.setFixedWidth(30)
        font = icon_lbl.font()
        font.setPointSize(20)
        icon_lbl.setFont(font)
        layout.addWidget(icon_lbl)

        # Info
        info = QVBoxLayout()
        info.setSpacing(3)

        if item["media_type"] == "episode":
            title = f"{item.get('series_name', '')} — {item.get('name', '')}"
        else:
            coll = item.get("collection_name")
            title = f"{coll} — {item['name']}" if coll else item["name"]

        title_lbl = QLabel(title)
        title_lbl.setObjectName("card_title")
        title_lbl.setStyleSheet("color: #ffffff; font-size: 13px;")
        info.addWidget(title_lbl)

        pos = item.get("last_position", 0)
        dur = item.get("duration", 0)
        pos_str = format_duration(pos)
        dur_str = format_duration(dur) if dur else "?"
        sub_lbl = QLabel(f"Position : {pos_str} / {dur_str}")
        sub_lbl.setObjectName("card_subtitle")
        info.addWidget(sub_lbl)

        if dur and pos:
            bar = QProgressBar()
            bar.setValue(int(min(pos / dur, 1.0) * 100))
            bar.setTextVisible(False)
            bar.setFixedHeight(4)
            bar.setMaximumWidth(200)
            info.addWidget(bar)

        layout.addLayout(info)
        layout.addStretch()

        resume_btn = QPushButton("▶ Reprendre")
        resume_btn.clicked.connect(lambda: self.resume_requested.emit(self.item))
        layout.addWidget(resume_btn)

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
