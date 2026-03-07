"""
player.py — Lecteur vidéo intégré avec python-vlc.
"""
import sys
from pathlib import Path
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QSlider,
    QLabel, QSizePolicy, QFrame,
)
from PyQt6.QtCore import (
    Qt, QTimer, pyqtSignal, QSize, QPoint,
)
from PyQt6.QtGui import QFont, QKeyEvent, QMouseEvent

try:
    import vlc
    VLC_AVAILABLE = True
except ImportError:
    VLC_AVAILABLE = False


# ── Helpers ────────────────────────────────────────────────────────────────────

def ms_to_str(ms: int) -> str:
    if ms < 0:
        ms = 0
    s = ms // 1000
    h, m, s = s // 3600, (s % 3600) // 60, s % 60
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


# ── VideoWidget ────────────────────────────────────────────────────────────────

class VideoWidget(QWidget):
    """Zone noire où VLC rend la vidéo."""

    double_clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_PaintOnScreen, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NativeWindow, True)
        self.setStyleSheet("background-color: #000000;")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def mouseDoubleClickEvent(self, event: QMouseEvent):
        self.double_clicked.emit()

    def paintEvent(self, event):
        pass  # VLC gère le rendu


# ── ClickableSlider ────────────────────────────────────────────────────────────

class ClickableSlider(QSlider):
    seek_requested = pyqtSignal(int)  # valeur 0–1000

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton and self.width() > 0:
            ratio = event.position().x() / self.width()
            ratio = max(0.0, min(1.0, ratio))
            val = int(ratio * self.maximum())
            self.setValue(val)
            self.seek_requested.emit(val)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent):
        if (event.buttons() & Qt.MouseButton.LeftButton) and self.width() > 0:
            ratio = event.position().x() / self.width()
            ratio = max(0.0, min(1.0, ratio))
            val = int(ratio * self.maximum())
            self.setValue(val)
            self.seek_requested.emit(val)
        super().mouseMoveEvent(event)


# ── NextEpisodeOverlay ─────────────────────────────────────────────────────────

class NextEpisodeOverlay(QFrame):
    """Overlay 'Épisode suivant dans Xs' avec countdown."""

    play_next = pyqtSignal()
    cancelled = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("next_ep_overlay")
        self.setFixedSize(360, 180)
        self.hide()

        self._countdown = 10
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(10)

        self._top_lbl = QLabel("Lecture suivante")
        self._top_lbl.setObjectName("next_ep_title")
        self._top_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._top_lbl)

        self._name_lbl = QLabel("")
        self._name_lbl.setObjectName("next_ep_name")
        self._name_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._name_lbl.setWordWrap(True)
        layout.addWidget(self._name_lbl)

        self._countdown_lbl = QLabel("10")
        self._countdown_lbl.setObjectName("countdown_label")
        self._countdown_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._countdown_lbl)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self._play_btn = QPushButton("▶ Lire maintenant")
        self._play_btn.clicked.connect(self._on_play_now)
        btn_row.addWidget(self._play_btn)

        self._cancel_btn = QPushButton("✕ Annuler")
        self._cancel_btn.setObjectName("secondary_btn")
        self._cancel_btn.clicked.connect(self._on_cancel)
        btn_row.addWidget(self._cancel_btn)

        layout.addLayout(btn_row)

    def start(self, next_title: str, delay: int = 10):
        self._countdown = delay
        self._name_lbl.setText(next_title)
        self._countdown_lbl.setText(str(self._countdown))
        self.show()
        self.raise_()
        self._timer.start()

    def stop(self):
        self._timer.stop()
        self.hide()

    def _tick(self):
        self._countdown -= 1
        self._countdown_lbl.setText(str(self._countdown))
        if self._countdown <= 0:
            self._on_play_now()

    def _on_play_now(self):
        self._timer.stop()
        self.hide()
        self.play_next.emit()

    def _on_cancel(self):
        self._timer.stop()
        self.hide()
        self.cancelled.emit()


# ── ControlsBar ────────────────────────────────────────────────────────────────

class ControlsBar(QWidget):
    """Barre de contrôles en bas du lecteur."""

    play_pause_toggled = pyqtSignal()
    seek_requested = pyqtSignal(int)         # 0–1000
    volume_changed = pyqtSignal(int)         # 0–100
    fullscreen_toggled = pyqtSignal()
    back_requested = pyqtSignal()
    skip_intro_requested = pyqtSignal()
    skip_outro_requested = pyqtSignal()
    prev_ep_requested = pyqtSignal()
    next_ep_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("controls_bar")
        self.setFixedHeight(90)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ── Seek bar ──
        self._seek = ClickableSlider(Qt.Orientation.Horizontal)
        self._seek.setRange(0, 1000)
        self._seek.setValue(0)
        self._seek.seek_requested.connect(self.seek_requested)
        outer.addWidget(self._seek)

        # ── Boutons ──
        btn_row = QHBoxLayout()
        btn_row.setContentsMargins(12, 4, 12, 8)
        btn_row.setSpacing(8)

        # Retour
        self._back_btn = self._mk_btn("◀ Retour", "icon_btn")
        self._back_btn.clicked.connect(self.back_requested)
        btn_row.addWidget(self._back_btn)

        # Épisode précédent
        self._prev_ep_btn = self._mk_btn("⏮ Ep. préc.", "icon_btn")
        self._prev_ep_btn.setToolTip("Épisode précédent")
        self._prev_ep_btn.clicked.connect(self.prev_ep_requested)
        self._prev_ep_btn.hide()
        btn_row.addWidget(self._prev_ep_btn)

        # Reculer 10s
        self._rew_btn = self._mk_btn("⏮10s", "icon_btn")
        self._rew_btn.setToolTip("Reculer 10 s")
        btn_row.addWidget(self._rew_btn)

        # Play/Pause
        self._play_btn = self._mk_btn("⏸", "icon_btn")
        self._play_btn.setFixedSize(42, 42)
        font = self._play_btn.font()
        font.setPointSize(18)
        self._play_btn.setFont(font)
        self._play_btn.clicked.connect(self.play_pause_toggled)
        btn_row.addWidget(self._play_btn)

        # Avancer 10s
        self._fwd_btn = self._mk_btn("10s⏭", "icon_btn")
        self._fwd_btn.setToolTip("Avancer 10 s")
        btn_row.addWidget(self._fwd_btn)

        # Épisode suivant
        self._next_ep_btn = self._mk_btn("Ep. suiv. ⏭", "icon_btn")
        self._next_ep_btn.setToolTip("Épisode suivant")
        self._next_ep_btn.clicked.connect(self.next_ep_requested)
        self._next_ep_btn.hide()
        btn_row.addWidget(self._next_ep_btn)

        btn_row.addStretch()

        # Temps courant / total
        self._time_lbl = QLabel("00:00 / --:--")
        self._time_lbl.setObjectName("player_time")
        btn_row.addWidget(self._time_lbl)

        btn_row.addStretch()

        # Volume icon
        self._vol_icon = QLabel("🔊")
        self._vol_icon.setStyleSheet("background: transparent; font-size: 16px;")
        btn_row.addWidget(self._vol_icon)

        # Volume slider
        self._vol = QSlider(Qt.Orientation.Horizontal)
        self._vol.setRange(0, 100)
        self._vol.setValue(80)
        self._vol.setFixedWidth(90)
        self._vol.valueChanged.connect(self.volume_changed)
        btn_row.addWidget(self._vol)

        # Plein écran
        self._fs_btn = self._mk_btn("⛶", "icon_btn")
        self._fs_btn.setToolTip("Plein écran (F)")
        self._fs_btn.clicked.connect(self.fullscreen_toggled)
        btn_row.addWidget(self._fs_btn)

        outer.addLayout(btn_row)

    @staticmethod
    def _mk_btn(text: str, obj_name: str) -> QPushButton:
        btn = QPushButton(text)
        btn.setObjectName(obj_name)
        return btn

    # Accès interne
    @property
    def rew_btn(self):
        return self._rew_btn

    @property
    def fwd_btn(self):
        return self._fwd_btn

    @property
    def prev_ep_btn(self):
        return self._prev_ep_btn

    @property
    def next_ep_btn(self):
        return self._next_ep_btn

    def set_playing(self, playing: bool):
        self._play_btn.setText("⏸" if playing else "▶")

    def set_position(self, current_ms: int, total_ms: int):
        if total_ms > 0:
            self._seek.blockSignals(True)
            self._seek.setValue(int(current_ms / total_ms * 1000))
            self._seek.blockSignals(False)
        self._time_lbl.setText(f"{ms_to_str(current_ms)} / {ms_to_str(total_ms)}")

    def get_volume(self) -> int:
        return self._vol.value()

    def set_volume(self, v: int):
        self._vol.blockSignals(True)
        self._vol.setValue(v)
        self._vol.blockSignals(False)


# ── VideoPlayer ────────────────────────────────────────────────────────────────

class VideoPlayer(QWidget):
    """
    Lecteur vidéo complet intégré à l'application.

    Signaux publics :
        back_requested()         — l'utilisateur veut revenir
        next_requested()         — passer au suivant
        prev_requested()         — passer au précédent
        position_saved(str, float, float)  — filepath, pos_sec, dur_sec
        media_watched(str)       — filepath (>90 % regardé)
    """

    back_requested  = pyqtSignal()
    next_requested  = pyqtSignal()
    prev_requested  = pyqtSignal()
    position_saved  = pyqtSignal(str, float, float)   # filepath, pos, dur
    media_watched   = pyqtSignal(str)                  # filepath

    # Signaux privés VLC→Qt (thread-safe)
    _vlc_end     = pyqtSignal()
    _vlc_time    = pyqtSignal(int)   # ms
    _vlc_length  = pyqtSignal(int)   # ms
    _vlc_playing = pyqtSignal()
    _vlc_paused  = pyqtSignal()
    _vlc_error   = pyqtSignal()

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self.setStyleSheet("background: #000000;")
        self.setMinimumSize(640, 400)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)

        # État
        self._filepath = ""
        self._total_ms = 0
        self._is_playing = False
        self._is_fullscreen = False
        self._prev_filepath = ""
        self._prev_title = ""
        self._next_filepath = ""
        self._next_title = ""
        self._watched_threshold = 0.90
        self._skip_intro_sec = 90
        self._skip_outro_sec = 90
        self._auto_skip_intro = False
        self._auto_skip_outro = False
        self._next_delay = 10
        self._intro_skipped = False
        self._outro_skipped = False
        self._save_counter = 0
        self._skip_intro_should_show = False
        self._skip_outro_should_show = False
        self._last_cursor_pos = None

        # VLC
        if VLC_AVAILABLE:
            args = ["--no-video-title-show", "--quiet", "--no-xlib"]
            self._vlc_inst = vlc.Instance(args)
            self._mp = self._vlc_inst.media_player_new()
            self._attach_vlc_events()
        else:
            self._vlc_inst = None
            self._mp = None

        # Timers
        self._hide_timer = QTimer(self)
        self._hide_timer.setInterval(3000)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._auto_hide_controls)

        self._save_timer = QTimer(self)
        self._save_timer.setInterval(5000)
        self._save_timer.timeout.connect(self._save_position)

        # UI
        self._build_ui()
        self._connect_signals()

        # Mise à jour temps (polling)
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(500)
        self._poll_timer.timeout.connect(self._poll_position)

        # Polling position souris (VLC capte les events Qt sur la zone vidéo)
        self._mouse_poll_timer = QTimer(self)
        self._mouse_poll_timer.setInterval(100)
        self._mouse_poll_timer.timeout.connect(self._poll_mouse_position)

    # ── Construction UI ────────────────────────────────────────────────────────

    def _build_ui(self):
        # Layout racine — pas de marges
        self._main_layout = QVBoxLayout(self)
        self._main_layout.setContentsMargins(0, 0, 0, 0)
        self._main_layout.setSpacing(0)

        # Zone vidéo
        self._video = VideoWidget(self)
        self._video.double_clicked.connect(self._toggle_fullscreen)
        self._main_layout.addWidget(self._video, 1)

        # Contrôles
        self._controls = ControlsBar(self)
        self._main_layout.addWidget(self._controls)

        # Skip Intro (bouton flottant, parent = self)
        self._skip_intro_btn = QPushButton("⏭ Skip Intro", self)
        self._skip_intro_btn.setObjectName("skip_btn")
        self._skip_intro_btn.hide()
        self._skip_intro_btn.clicked.connect(self._do_skip_intro)

        # Skip Outro
        self._skip_outro_btn = QPushButton("⏭ Skip Générique", self)
        self._skip_outro_btn.setObjectName("skip_btn")
        self._skip_outro_btn.hide()
        self._skip_outro_btn.clicked.connect(self._do_skip_outro)

        # Overlay épisode suivant
        self._next_overlay = NextEpisodeOverlay(self)
        self._next_overlay.play_next.connect(self._on_play_next)
        self._next_overlay.cancelled.connect(lambda: None)

        # Toast
        from ui.widgets import ToastNotification
        self._toast = ToastNotification(self)

        # Positionner les boutons flottants
        self._reposition_overlays()

    def _connect_signals(self):
        c = self._controls
        c.play_pause_toggled.connect(self.toggle_play_pause)
        c.seek_requested.connect(self._on_seek)
        c.volume_changed.connect(self._on_volume_change)
        c.fullscreen_toggled.connect(self._toggle_fullscreen)
        c.back_requested.connect(self._on_back)
        c.rew_btn.clicked.connect(lambda: self._skip_seconds(-10))
        c.fwd_btn.clicked.connect(lambda: self._skip_seconds(10))
        c.prev_ep_btn.clicked.connect(self._on_prev_episode)
        c.next_ep_btn.clicked.connect(self._on_next_episode)

        # Signaux VLC privés → slots dans le thread Qt
        self._vlc_end.connect(self._on_media_end)
        self._vlc_time.connect(self._on_time_changed)
        self._vlc_length.connect(self._on_length_changed)
        self._vlc_playing.connect(lambda: self._controls.set_playing(True))
        self._vlc_paused.connect(lambda: self._controls.set_playing(False))
        self._vlc_error.connect(self._on_vlc_error)

        # Empêcher les boutons de contrôle de voler le focus clavier au player
        self._controls.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        from PyQt6.QtWidgets import QWidget as _QW
        for w in self._controls.findChildren(_QW):
            w.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    # ── VLC ────────────────────────────────────────────────────────────────────

    def _attach_vlc_events(self):
        em = self._mp.event_manager()
        em.event_attach(vlc.EventType.MediaPlayerEndReached,
                        lambda e: self._vlc_end.emit())
        em.event_attach(vlc.EventType.MediaPlayerPlaying,
                        lambda e: self._vlc_playing.emit())
        em.event_attach(vlc.EventType.MediaPlayerPaused,
                        lambda e: self._vlc_paused.emit())
        em.event_attach(vlc.EventType.MediaPlayerLengthChanged,
                        lambda e: self._vlc_length.emit(self._mp.get_length()))
        em.event_attach(vlc.EventType.MediaPlayerEncounteredError,
                        lambda e: self._vlc_error.emit())

    def _embed_vlc(self):
        if not self._mp:
            return
        wid = int(self._video.winId())
        if sys.platform == "win32":
            self._mp.set_hwnd(wid)
        elif sys.platform.startswith("linux"):
            self._mp.set_xwindow(wid)
        elif sys.platform == "darwin":
            self._mp.set_nsobject(wid)

    # ── API publique ───────────────────────────────────────────────────────────

    @staticmethod
    def _to_uri(filepath: str) -> str:
        """Convertit un chemin fichier en URI compatible VLC."""
        from pathlib import Path
        try:
            return Path(filepath).as_uri()
        except Exception:
            return filepath

    def play_file(
        self,
        filepath: str,
        start_position: float = 0,
        prev_filepath: str = "",
        prev_title: str = "",
        next_filepath: str = "",
        next_title: str = "",
    ):
        """Lance la lecture d'un fichier."""
        if not VLC_AVAILABLE or not self._mp:
            return

        # Vérification accessibilité du fichier
        import os
        from PyQt6.QtWidgets import QMessageBox
        p = Path(filepath)
        if not p.exists():
            QMessageBox.warning(
                self, "Fichier introuvable",
                f"Le fichier est introuvable :\n\n{p.name}",
            )
            return
        if not os.access(filepath, os.R_OK):
            QMessageBox.warning(
                self, "Accès refusé",
                f"Impossible de lire le fichier (accès refusé) :\n\n{p.name}",
            )
            return

        self._filepath = filepath
        self._prev_filepath = prev_filepath
        self._prev_title = prev_title
        self._next_filepath = next_filepath
        self._next_title = next_title
        self._intro_skipped = False
        self._outro_skipped = False
        self._next_overlay.stop()
        self._controls.prev_ep_btn.setVisible(bool(prev_filepath))
        self._controls.next_ep_btn.setVisible(bool(next_filepath))

        # Charger le média (URI pour compatibilité Windows/chemins Unicode)
        media = self._vlc_inst.media_new(self._to_uri(filepath))
        self._mp.set_media(media)
        self._embed_vlc()
        self._mp.play()

        # Volume
        self._mp.audio_set_volume(self._controls.get_volume())

        # Reprendre la position
        if start_position > 5:
            QTimer.singleShot(500, lambda: self._seek_to_seconds(start_position))
            self._toast.show_message(f"▶ Reprise à {self._sec_to_str(start_position)}")

        self._is_playing = True
        self._controls.set_playing(True)
        self._save_timer.start()
        self._poll_timer.start()
        self._mouse_poll_timer.start()
        self._show_controls()

    def stop(self):
        self._save_position()
        if self._mp:
            self._mp.stop()
            self._mp.set_media(None)   # Libère le verrou fichier sur Windows
        self._poll_timer.stop()
        self._save_timer.stop()
        self._mouse_poll_timer.stop()
        self._is_playing = False
        self._next_overlay.stop()
        self.setCursor(Qt.CursorShape.ArrowCursor)

    def toggle_play_pause(self):
        if not self._mp:
            return
        if self._mp.is_playing():
            self._mp.pause()
            self._is_playing = False
            self._show_controls(permanent=True)
        else:
            self._mp.play()
            self._is_playing = True
            self._show_controls()

    def apply_settings(self, settings: dict):
        self._skip_intro_sec = int(settings.get("skip_intro_sec", 90))
        self._skip_outro_sec = int(settings.get("skip_outro_sec", 90))
        self._auto_skip_intro = bool(settings.get("auto_skip_intro", False))
        self._auto_skip_outro = bool(settings.get("auto_skip_outro", False))
        self._next_delay = int(settings.get("next_delay", 10))
        self._watched_threshold = float(settings.get("watched_threshold", 0.90))

    # ── Contrôles ──────────────────────────────────────────────────────────────

    def _on_seek(self, value: int):
        """value 0–1000"""
        if self._mp and self._total_ms > 0:
            target_ms = int(value / 1000 * self._total_ms)
            self._mp.set_time(target_ms)

    def _seek_to_seconds(self, sec: float):
        if self._mp:
            self._mp.set_time(int(sec * 1000))

    def _skip_seconds(self, sec: int):
        if self._mp:
            current = self._mp.get_time()
            self._mp.set_time(max(0, current + sec * 1000))

    def _on_volume_change(self, v: int):
        if self._mp:
            self._mp.audio_set_volume(v)

    # ── Skip intro / outro ─────────────────────────────────────────────────────

    def _do_skip_intro(self):
        if not self._mp:
            return
        target_ms = int(self._skip_intro_sec * 1000)
        current_ms = self._mp.get_time()
        if target_ms > current_ms:
            self._mp.set_time(target_ms)
        self._intro_skipped = True
        self._skip_intro_should_show = False
        self._skip_intro_btn.hide()
        self._toast.show_message(f"⏭ Intro skippée (→ {self._sec_to_str(self._skip_intro_sec)})")

    def _do_skip_outro(self):
        self._outro_skipped = True
        self._skip_outro_should_show = False
        self._skip_outro_btn.hide()
        self._on_media_end()

    # ── Événements VLC ────────────────────────────────────────────────────────

    def _poll_position(self):
        if not self._mp:
            return
        current_ms = self._mp.get_time()
        total_ms = self._mp.get_length()
        if total_ms > 0:
            self._total_ms = total_ms
            self._controls.set_position(current_ms, total_ms)
            self._update_skip_buttons(current_ms, total_ms)

    def _on_time_changed(self, ms: int):
        pass  # Géré par polling

    def _on_length_changed(self, ms: int):
        self._total_ms = ms

    def _on_media_end(self):
        """Appelé quand le média se termine."""
        self._save_position(force_watched=True)
        self._skip_intro_should_show = False
        self._skip_outro_should_show = False
        self._skip_intro_btn.hide()
        self._skip_outro_btn.hide()

        if self._next_filepath:
            self._show_controls()   # Afficher curseur + contrôles pour l'overlay
            delay = self._next_delay
            self._next_overlay.start(self._next_title or "Suivant", delay)
        else:
            self._is_playing = False
            self._controls.set_playing(False)
            self._show_controls(permanent=True)

    def _on_play_next(self):
        self.next_requested.emit()

    def _on_prev_episode(self):
        if self._prev_filepath:
            self.prev_requested.emit()

    def _on_next_episode(self):
        if self._next_filepath:
            self.next_requested.emit()

    def _on_vlc_error(self):
        """Appelé quand VLC rencontre une erreur de lecture (fichier corrompu, codec manquant…)."""
        from PyQt6.QtWidgets import QMessageBox
        self._poll_timer.stop()
        self._save_timer.stop()
        self._mouse_poll_timer.stop()
        self._is_playing = False
        self._controls.set_playing(False)
        self._show_controls(permanent=True)

        fname = Path(self._filepath).name if self._filepath else "inconnu"
        QMessageBox.critical(
            self,
            "Erreur de lecture",
            f"Impossible de lire le fichier :\n\n{fname}\n\n"
            "Le fichier est peut-être corrompu, dans un format non supporté,\n"
            "ou les codecs nécessaires sont manquants.",
        )

    # ── Skip buttons visibilité ────────────────────────────────────────────────

    def _update_skip_buttons(self, current_ms: int, total_ms: int):
        if total_ms <= 0:
            return

        pos_sec = current_ms / 1000
        total_sec = total_ms / 1000
        remaining_sec = total_sec - pos_sec

        # Skip Intro : entre 5s et 5 minutes (début de l'épisode seulement)
        intro_should = (5 < pos_sec < 300) and not self._intro_skipped
        if intro_should and self._auto_skip_intro:
            self._do_skip_intro()
            intro_should = False
        self._skip_intro_should_show = intro_should

        # Skip Outro : pendant les dernières skip_outro_sec secondes
        outro_should = (0 < remaining_sec <= self._skip_outro_sec) and not self._outro_skipped
        if outro_should and self._auto_skip_outro and self._next_filepath:
            self._do_skip_outro()
            outro_should = False
        self._skip_outro_should_show = outro_should

        # Visibilité réelle : uniquement si les contrôles sont affichés
        controls_visible = self._controls.isVisible()
        self._skip_intro_btn.setVisible(intro_should and controls_visible)
        self._skip_outro_btn.setVisible(outro_should and controls_visible)

        # Marquage "vu"
        ratio = pos_sec / total_sec if total_sec > 0 else 0
        if ratio >= self._watched_threshold:
            self.media_watched.emit(self._filepath)

    # ── Sauvegarde position ────────────────────────────────────────────────────

    def _save_position(self, force_watched: bool = False):
        if not self._filepath or not self._mp:
            return
        current_ms = self._mp.get_time()
        total_ms = self._mp.get_length() or self._total_ms
        pos_sec = current_ms / 1000
        dur_sec = total_ms / 1000
        if pos_sec > 0:
            self.position_saved.emit(self._filepath, pos_sec, dur_sec)
        if force_watched and total_ms > 0:
            ratio = current_ms / total_ms
            if ratio >= self._watched_threshold:
                self.media_watched.emit(self._filepath)

    # ── Back ──────────────────────────────────────────────────────────────────

    def _on_back(self):
        self.stop()
        if self._is_fullscreen:
            self._exit_fullscreen()
        self.back_requested.emit()

    # ── Fullscreen ────────────────────────────────────────────────────────────

    def _toggle_fullscreen(self):
        if self._is_fullscreen:
            self._exit_fullscreen()
        else:
            self._enter_fullscreen()

    def _enter_fullscreen(self):
        self._is_fullscreen = True
        w = self.window()
        self._sidebar_was_visible = True
        # Chercher la sidebar dans la fenêtre principale
        sidebar = w.findChild(QWidget, "sidebar")
        if sidebar:
            self._sidebar_was_visible = sidebar.isVisible()
            sidebar.hide()
        w.showFullScreen()

    def _exit_fullscreen(self):
        self._is_fullscreen = False
        w = self.window()
        w.showNormal()
        sidebar = w.findChild(QWidget, "sidebar")
        if sidebar:
            sidebar.show()

    # ── Contrôles auto-hide ────────────────────────────────────────────────────

    def _show_controls(self, permanent: bool = False):
        self._controls.show()
        self._skip_intro_btn.setVisible(self._skip_intro_should_show)
        self._skip_outro_btn.setVisible(self._skip_outro_should_show)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self._hide_timer.stop()
        if not permanent and self._is_playing:
            self._hide_timer.start()

    def _auto_hide_controls(self):
        if self._is_playing:
            self._controls.hide()
            self._skip_intro_btn.hide()
            self._skip_outro_btn.hide()
            self.setCursor(Qt.CursorShape.BlankCursor)

    # ── Mouse / keyboard ──────────────────────────────────────────────────────

    def _poll_mouse_position(self):
        """Détecte le mouvement souris même quand VLC capte les événements Qt."""
        from PyQt6.QtGui import QCursor
        pos = QCursor.pos()
        if pos != self._last_cursor_pos:
            self._last_cursor_pos = pos
            local_pos = self.mapFromGlobal(pos)
            if self.rect().contains(local_pos):
                self._show_controls()

    def mouseMoveEvent(self, event: QMouseEvent):
        self._show_controls()
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            self.toggle_play_pause()
        super().mousePressEvent(event)

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        new_vol = max(0, min(100, self._controls.get_volume() + (delta // 12)))
        self._controls.set_volume(new_vol)
        self._on_volume_change(new_vol)

    def keyPressEvent(self, event: QKeyEvent):
        key = event.key()
        if key == Qt.Key.Key_Space:
            self.toggle_play_pause()
        elif key == Qt.Key.Key_Left:
            self._skip_seconds(-10)
        elif key == Qt.Key.Key_Right:
            self._skip_seconds(10)
        elif key == Qt.Key.Key_Up:
            self._skip_seconds(30)
        elif key == Qt.Key.Key_Down:
            self._skip_seconds(-30)
        elif key in (Qt.Key.Key_F, Qt.Key.Key_F11):
            self._toggle_fullscreen()
        elif key == Qt.Key.Key_Escape:
            if self._is_fullscreen:
                self._exit_fullscreen()
            else:
                self._on_back()
        else:
            super().keyPressEvent(event)

    # ── Resize ────────────────────────────────────────────────────────────────

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reposition_overlays()
        self._toast._reposition()

    def _reposition_overlays(self):
        w, h = self.width(), self.height()
        controls_h = 90

        # Zone vidéo occupe tout (moins les contrôles)
        # Les boutons flottants sont relatifs au widget entier

        # Skip intro/outro : coin inférieur droit au-dessus des contrôles
        bw, bh = 150, 36
        bx = w - bw - 16
        by = h - controls_h - bh - 12
        self._skip_intro_btn.setGeometry(bx, by, bw, bh)
        self._skip_outro_btn.setGeometry(bx, by, bw, bh)

        # Overlay suivant : centré dans la zone vidéo
        ow, oh = 360, 180
        ox = (w - ow) // 2
        oy = (h - controls_h - oh) // 2
        self._next_overlay.setGeometry(ox, oy, ow, oh)

    # ── Utilitaires ───────────────────────────────────────────────────────────

    @staticmethod
    def _sec_to_str(sec: float) -> str:
        return ms_to_str(int(sec * 1000))
