"""
ui/main_window.py — Fenêtre principale avec barre latérale de navigation.
"""
from pathlib import Path

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QPushButton, QLabel, QStackedWidget, QFrame,
    QProgressDialog, QMessageBox, QSizePolicy,
)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer

from player import VideoPlayer
from scanner import ScannerWorker

from ui.series_view import SeriesView
from ui.series_detail import SeriesDetailView
from ui.movies_view import MoviesView
from ui.movie_collection import MovieCollectionView
from ui.continue_view import ContinueView
from ui.settings_view import SettingsView
from ui.widgets import ToastNotification


# Pages du QStackedWidget
PAGE_SERIES       = 0
PAGE_SERIES_DETAIL = 1
PAGE_MOVIES       = 2
PAGE_COLLECTION   = 3
PAGE_CONTINUE     = 4
PAGE_SETTINGS     = 5
PAGE_PLAYER       = 6


class NavButton(QPushButton):
    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setObjectName("nav_btn")
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setMinimumHeight(46)
        self.setMaximumWidth(220)
        self.setCursor(Qt.CursorShape.PointingHandCursor)


class Sidebar(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("sidebar")
        self.setFixedWidth(210)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Logo / titre
        logo = QLabel("🎬 Media Center")
        logo.setObjectName("app_title")
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setContentsMargins(0, 20, 0, 20)
        layout.addWidget(logo)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet("background-color: #252545; max-height: 1px;")
        layout.addWidget(sep)

        # Boutons nav
        self.btn_series   = NavButton("📺  Séries")
        self.btn_movies   = NavButton("🎬  Films")
        self.btn_continue = NavButton("▶  En cours")
        layout.addWidget(self.btn_series)
        layout.addWidget(self.btn_movies)
        layout.addWidget(self.btn_continue)

        layout.addStretch()

        sep2 = QFrame()
        sep2.setFrameShape(QFrame.Shape.HLine)
        sep2.setStyleSheet("background-color: #252545; max-height: 1px;")
        layout.addWidget(sep2)

        self.btn_settings = NavButton("⚙  Paramètres")
        layout.addWidget(self.btn_settings)
        layout.addSpacing(10)


class MainWindow(QMainWindow):
    def __init__(self, db):
        super().__init__()
        self.db = db
        self.setWindowTitle("Media Center")
        self.setMinimumSize(1024, 650)
        self.resize(1280, 780)

        # Contexte de lecture courant
        self._current_episode_info = None   # (series_id, episode_order)
        self._current_movie_info   = None   # (filepath, collection_name, movie_order)

        self._build_ui()
        self._connect_signals()
        self._apply_settings()

        # Premier lancement : scanner si media vide
        QTimer.singleShot(200, self._initial_scan)

    # ── Construction ──────────────────────────────────────────────────────────

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Sidebar
        self._sidebar = Sidebar()
        root.addWidget(self._sidebar)

        # Contenu
        self._stack = QStackedWidget()
        self._stack.setObjectName("content_area")
        root.addWidget(self._stack, 1)

        # Pages
        self._series_view     = SeriesView(self.db)
        self._series_detail   = SeriesDetailView(self.db)
        self._movies_view     = MoviesView(self.db)
        self._collection_view = MovieCollectionView(self.db)
        self._continue_view   = ContinueView(self.db)
        self._settings_view   = SettingsView(self.db)
        self._player          = VideoPlayer(self.db)

        for page in (
            self._series_view,       # 0
            self._series_detail,     # 1
            self._movies_view,       # 2
            self._collection_view,   # 3
            self._continue_view,     # 4
            self._settings_view,     # 5
            self._player,            # 6
        ):
            self._stack.addWidget(page)

        # Toast (positionné dans le widget central)
        self._toast = ToastNotification(central)

    def _connect_signals(self):
        sb = self._sidebar

        sb.btn_series.clicked.connect(lambda: self._goto(PAGE_SERIES))
        sb.btn_movies.clicked.connect(lambda: self._goto(PAGE_MOVIES))
        sb.btn_continue.clicked.connect(lambda: self._goto(PAGE_CONTINUE))
        sb.btn_settings.clicked.connect(lambda: self._goto(PAGE_SETTINGS))

        # Séries
        self._series_view.series_selected.connect(self._open_series_detail)
        self._series_detail.play_requested.connect(self._play_episode)
        self._series_detail.back_requested.connect(lambda: self._goto(PAGE_SERIES))

        # Films
        self._movies_view.movie_selected.connect(self._play_movie)
        self._movies_view.collection_selected.connect(self._open_collection)
        self._collection_view.play_requested.connect(self._play_collection_movie)
        self._collection_view.back_requested.connect(lambda: self._goto(PAGE_MOVIES))

        # En cours
        self._continue_view.resume_requested.connect(self._resume_item)

        # Paramètres
        self._settings_view.rescan_requested.connect(self._do_rescan)
        self._settings_view.settings_changed.connect(self._on_settings_changed)

        # Player
        self._player.back_requested.connect(self._on_player_back)
        self._player.next_requested.connect(self._play_next)
        self._player.prev_requested.connect(self._play_prev)
        self._player.position_saved.connect(self._on_position_saved)
        self._player.media_watched.connect(self._on_media_watched)

    # ── Navigation ────────────────────────────────────────────────────────────

    def _goto(self, page: int):
        if page == PAGE_SERIES:
            self._series_view.refresh()
            self._sidebar.btn_series.setChecked(True)
        elif page == PAGE_MOVIES:
            self._movies_view.refresh()
            self._sidebar.btn_movies.setChecked(True)
        elif page == PAGE_CONTINUE:
            self._continue_view.refresh()
            self._sidebar.btn_continue.setChecked(True)
        elif page == PAGE_SETTINGS:
            self._settings_view.refresh()
            self._sidebar.btn_settings.setChecked(True)

        self._stack.setCurrentIndex(page)

    # ── Détail séries ─────────────────────────────────────────────────────────

    def _open_series_detail(self, series_id: int):
        self._series_detail.load_series(series_id)
        self._stack.setCurrentIndex(PAGE_SERIES_DETAIL)

    # ── Lecture épisode ───────────────────────────────────────────────────────

    def _play_episode(self, filepath: str, start_pos: float):
        if not Path(filepath).exists():
            QMessageBox.warning(self, "Fichier introuvable",
                                f"Le fichier est introuvable :\n{filepath}")
            return

        ep = self.db.get_episode_by_filepath(filepath)
        if not ep:
            return

        self._current_episode_info = {
            "series_id": ep["series_id"],
            "episode_order": ep["episode_order"],
            "filepath": filepath,
        }
        self._current_movie_info = None

        # Trouver l'épisode précédent et suivant
        prev_ep = self.db.get_prev_episode(ep["series_id"], ep["episode_order"])
        prev_fp = prev_ep["filepath"] if prev_ep else ""
        prev_title = prev_ep["filename"] if prev_ep else ""
        next_ep = self.db.get_next_episode(ep["series_id"], ep["episode_order"])
        next_fp = next_ep["filepath"] if next_ep else ""
        next_title = next_ep["filename"] if next_ep else ""

        # Appliquer les settings au player
        self._apply_settings()

        # Afficher le player d'abord pour que VLC ait un winId valide
        self._stack.setCurrentIndex(PAGE_PLAYER)
        self._player.setFocus()
        QTimer.singleShot(50, lambda: self._player.play_file(
            filepath=filepath,
            start_position=start_pos,
            prev_filepath=prev_fp,
            prev_title=prev_title,
            next_filepath=next_fp,
            next_title=next_title,
        ))

    # ── Lecture film ──────────────────────────────────────────────────────────

    def _play_movie(self, filepath: str, start_pos: float):
        if not Path(filepath).exists():
            QMessageBox.warning(self, "Fichier introuvable",
                                f"Le fichier est introuvable :\n{filepath}")
            return

        movie = self.db.get_movie_by_filepath(filepath)
        if not movie:
            return

        # Proposer de reprendre
        if start_pos > 5 and not movie.get("watched"):
            from PyQt6.QtWidgets import QMessageBox as MB
            reply = MB.question(
                self,
                "Reprendre ?",
                f"Reprendre à {self._fmt_sec(start_pos)} ?",
                MB.StandardButton.Yes | MB.StandardButton.No,
            )
            if reply == MB.StandardButton.No:
                start_pos = 0

        self._current_movie_info = {
            "filepath": filepath,
            "collection_name": movie.get("collection_name"),
            "movie_order": movie.get("movie_order", 0),
        }
        self._current_episode_info = None

        coll = movie.get("collection_name")
        prev_movie = None
        next_movie = None
        if coll:
            prev_movie = self.db.get_prev_movie_in_collection(coll, movie["movie_order"])
            next_movie = self.db.get_next_movie_in_collection(coll, movie["movie_order"])

        prev_fp = prev_movie["filepath"] if prev_movie else ""
        prev_title = prev_movie["name"] if prev_movie else ""
        next_fp = next_movie["filepath"] if next_movie else ""
        next_title = next_movie["name"] if next_movie else ""

        self._apply_settings()

        # Afficher le player d'abord pour que VLC ait un winId valide
        self._stack.setCurrentIndex(PAGE_PLAYER)
        self._player.setFocus()
        QTimer.singleShot(50, lambda: self._player.play_file(
            filepath=filepath,
            start_position=start_pos,
            prev_filepath=prev_fp,
            prev_title=prev_title,
            next_filepath=next_fp,
            next_title=next_title,
        ))

    def _play_collection_movie(self, filepath: str, start_pos: float):
        self._play_movie(filepath, start_pos)

    # ── Collection ────────────────────────────────────────────────────────────

    def _open_collection(self, collection_name: str):
        self._collection_view.load_collection(collection_name)
        self._stack.setCurrentIndex(PAGE_COLLECTION)

    # ── Reprendre (En cours) ──────────────────────────────────────────────────

    def _resume_item(self, item: dict):
        if item["media_type"] == "episode":
            self._play_episode(item["filepath"], item.get("last_position", 0))
        else:
            self._play_movie(item["filepath"], item.get("last_position", 0))

    # ── Player callbacks ──────────────────────────────────────────────────────

    def _on_player_back(self):
        """Le player demande à revenir en arrière."""
        # Retourner sur la dernière page browse
        if self._current_episode_info:
            sid = self._current_episode_info["series_id"]
            self._series_detail.load_series(sid)
            self._stack.setCurrentIndex(PAGE_SERIES_DETAIL)
        elif self._current_movie_info and self._current_movie_info.get("collection_name"):
            coll = self._current_movie_info["collection_name"]
            self._collection_view.load_collection(coll)
            self._stack.setCurrentIndex(PAGE_COLLECTION)
        else:
            self._goto(PAGE_MOVIES)

    def _play_prev(self):
        """Le player demande à passer au contenu précédent."""
        if self._current_episode_info:
            info = self._current_episode_info
            prev_ep = self.db.get_prev_episode(info["series_id"], info["episode_order"])
            if prev_ep:
                self._play_episode(prev_ep["filepath"], 0)

        elif self._current_movie_info:
            info = self._current_movie_info
            coll = info.get("collection_name")
            if coll:
                prev_m = self.db.get_prev_movie_in_collection(coll, info["movie_order"])
                if prev_m:
                    self._play_collection_movie(prev_m["filepath"], 0)

    def _play_next(self):
        """Le player demande à passer au contenu suivant."""
        if self._current_episode_info:
            info = self._current_episode_info
            next_ep = self.db.get_next_episode(info["series_id"], info["episode_order"])
            if next_ep:
                self._play_episode(next_ep["filepath"], 0)
            else:
                self._toast_msg("Fin de la série !")
                self._on_player_back()

        elif self._current_movie_info:
            info = self._current_movie_info
            coll = info.get("collection_name")
            if coll:
                next_m = self.db.get_next_movie_in_collection(coll, info["movie_order"])
                if next_m:
                    self._play_collection_movie(next_m["filepath"], 0)
                    return
            self._toast_msg("Fin de la collection !")
            self._on_player_back()

    def _on_position_saved(self, filepath: str, pos_sec: float, dur_sec: float):
        ep = self.db.get_episode_by_filepath(filepath)
        if ep:
            self.db.update_episode_position(filepath, pos_sec, dur_sec)
        else:
            self.db.update_movie_position(filepath, pos_sec, dur_sec)

    def _on_media_watched(self, filepath: str):
        ep = self.db.get_episode_by_filepath(filepath)
        if ep and not ep.get("watched"):
            self.db.mark_episode_watched(filepath)
        else:
            movie = self.db.get_movie_by_filepath(filepath)
            if movie and not movie.get("watched"):
                self.db.mark_movie_watched(filepath)

    # ── Scan ──────────────────────────────────────────────────────────────────

    def _initial_scan(self):
        series_folder = self.db.get_config("series_folder")
        movies_folder = self.db.get_config("movies_folder")
        if not series_folder and not movies_folder:
            return

        # Scanner seulement si pas encore de données
        series = self.db.get_all_series()
        movies = self.db.get_all_movies()
        if not series and not movies:
            self._do_rescan()
        else:
            # Afficher la page séries par défaut
            self._goto(PAGE_SERIES)

    def _do_rescan(self):
        series_folder = self.db.get_config("series_folder")
        movies_folder = self.db.get_config("movies_folder")

        if not series_folder and not movies_folder:
            QMessageBox.warning(
                self, "Dossiers non configurés",
                "Veuillez d'abord configurer les dossiers dans les Paramètres."
            )
            return

        dlg = QProgressDialog("Scan en cours…", "Annuler", 0, 0, self)
        dlg.setWindowTitle("Scan des médias")
        dlg.setWindowModality(Qt.WindowModality.ApplicationModal)
        dlg.setMinimumWidth(400)
        dlg.show()

        self._scanner = ScannerWorker(series_folder, movies_folder, self.db)

        def on_progress(msg):
            dlg.setLabelText(msg)

        def on_finished(nb_s, nb_m):
            dlg.close()
            self._toast_msg(f"Scan terminé : {nb_s} séries, {nb_m} films trouvés")
            self._goto(PAGE_SERIES)

        def on_error(msg):
            dlg.close()
            QMessageBox.critical(self, "Erreur de scan", f"Erreur : {msg}")

        self._scanner.progress.connect(on_progress)
        self._scanner.finished.connect(on_finished)
        self._scanner.error.connect(on_error)
        dlg.canceled.connect(self._scanner.terminate)

        self._scanner.start()

    # ── Settings ──────────────────────────────────────────────────────────────

    def _apply_settings(self):
        cfg = self.db
        settings = {
            "skip_intro_sec": int(cfg.get_config("skip_intro_sec", "90")),
            "skip_outro_sec": int(cfg.get_config("skip_outro_sec", "90")),
            "auto_skip_intro": cfg.get_config("auto_skip_intro", "0") == "1",
            "auto_skip_outro": cfg.get_config("auto_skip_outro", "0") == "1",
            "next_delay": int(cfg.get_config("next_delay", "10")),
            "watched_threshold": int(cfg.get_config("watched_threshold_pct", "90")) / 100,
        }
        self._player.apply_settings(settings)

    def _on_settings_changed(self, settings: dict):
        self._player.apply_settings(settings)

    # ── Toast ─────────────────────────────────────────────────────────────────

    def _toast_msg(self, text: str):
        self._toast.show_message(text)

    # ── Utils ─────────────────────────────────────────────────────────────────

    @staticmethod
    def _fmt_sec(sec: float) -> str:
        s = int(sec)
        h, m, s = s // 3600, (s % 3600) // 60, s % 60
        if h:
            return f"{h}:{m:02d}:{s:02d}"
        return f"{m:02d}:{s:02d}"

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._toast._reposition()

    def closeEvent(self, event):
        # Sauvegarder la position avant de quitter
        if self._stack.currentIndex() == PAGE_PLAYER:
            self._player.stop()
        event.accept()
