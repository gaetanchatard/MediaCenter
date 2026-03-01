#!/usr/bin/env python3
"""
main.py — Point d'entrée du Media Center.

Lancement dev :
    python main.py

Build EXE :
    pip install pyinstaller
    pyinstaller media_center.spec

Prérequis :
    pip install -r requirements.txt
    VLC Media Player installé sur la machine.
"""
import sys
import os
from pathlib import Path


def resource_path(relative: str) -> Path:
    """
    Retourne le chemin absolu d'une ressource embarquée.
    Fonctionne en dev ET dans un EXE PyInstaller (--onefile ou --onedir).
    """
    if getattr(sys, "frozen", False):
        # Packagé avec PyInstaller
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    else:
        base = Path(__file__).parent
    return base / relative


# ── Vérification VLC ──────────────────────────────────────────────────────────

def check_vlc() -> tuple[bool, str]:
    """Vérifie que libVLC est disponible."""
    try:
        import vlc
        inst = vlc.Instance(["--no-video-title-show", "--quiet"])
        if inst is None:
            return False, "Impossible de créer une instance VLC."
        inst.release()
        return True, ""
    except ImportError:
        return False, (
            "Le module python-vlc n'est pas installé.\n"
            "Exécutez : pip install python-vlc"
        )
    except Exception as exc:
        return False, (
            f"Erreur VLC : {exc}\n\n"
            "Assurez-vous que VLC Media Player est installé :\n"
            "https://www.videolan.org/vlc/"
        )


# ── Assistant de premier lancement ────────────────────────────────────────────

def show_setup_wizard(db) -> bool:
    """
    Affiche le wizard de configuration initiale.
    Retourne True si l'utilisateur a configuré au moins un dossier.
    """
    from PyQt6.QtWidgets import (
        QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
        QFileDialog, QLineEdit, QFrame,
    )
    from PyQt6.QtCore import Qt

    class SetupDialog(QDialog):
        def __init__(self):
            super().__init__()
            self.setWindowTitle("Bienvenue dans Media Center")
            self.setMinimumWidth(520)
            self.setModal(True)

            layout = QVBoxLayout(self)
            layout.setContentsMargins(30, 30, 30, 30)
            layout.setSpacing(18)

            title = QLabel("🎬 Configuration initiale")
            title.setObjectName("page_title")
            title.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(title)

            sub = QLabel(
                "Sélectionnez vos dossiers de médias.\n"
                "Vous pourrez les modifier plus tard dans les Paramètres."
            )
            sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
            sub.setObjectName("subtitle_label")
            layout.addWidget(sub)

            sep = QFrame()
            sep.setFrameShape(QFrame.Shape.HLine)
            layout.addWidget(sep)

            # Séries
            layout.addWidget(QLabel("📺 Dossier des séries :"))
            series_row = QHBoxLayout()
            self._series_edit = QLineEdit()
            self._series_edit.setPlaceholderText("(optionnel)")
            self._series_edit.setReadOnly(True)
            series_row.addWidget(self._series_edit)
            series_btn = QPushButton("📁 Choisir…")
            series_btn.setObjectName("secondary_btn")
            series_btn.clicked.connect(self._pick_series)
            series_row.addWidget(series_btn)
            layout.addLayout(series_row)

            # Films
            layout.addWidget(QLabel("🎬 Dossier des films :"))
            movies_row = QHBoxLayout()
            self._movies_edit = QLineEdit()
            self._movies_edit.setPlaceholderText("(optionnel)")
            self._movies_edit.setReadOnly(True)
            movies_row.addWidget(self._movies_edit)
            movies_btn = QPushButton("📁 Choisir…")
            movies_btn.setObjectName("secondary_btn")
            movies_btn.clicked.connect(self._pick_movies)
            movies_row.addWidget(movies_btn)
            layout.addLayout(movies_row)

            layout.addStretch()

            # Boutons
            btn_row = QHBoxLayout()
            btn_row.addStretch()
            skip_btn = QPushButton("Ignorer")
            skip_btn.setObjectName("secondary_btn")
            skip_btn.clicked.connect(self.reject)
            btn_row.addWidget(skip_btn)

            self._ok_btn = QPushButton("✓ Démarrer")
            self._ok_btn.setMinimumWidth(140)
            self._ok_btn.clicked.connect(self._on_ok)
            btn_row.addWidget(self._ok_btn)
            layout.addLayout(btn_row)

            self.series_path = ""
            self.movies_path = ""

        def _pick_series(self):
            d = QFileDialog.getExistingDirectory(self, "Dossier des séries")
            if d:
                self._series_edit.setText(d)
                self.series_path = d

        def _pick_movies(self):
            d = QFileDialog.getExistingDirectory(self, "Dossier des films")
            if d:
                self._movies_edit.setText(d)
                self.movies_path = d

        def _on_ok(self):
            self.accept()

    dlg = SetupDialog()
    result = dlg.exec()

    if result == QDialog.DialogCode.Accepted:
        if dlg.series_path:
            db.set_config("series_folder", dlg.series_path)
        if dlg.movies_path:
            db.set_config("movies_folder", dlg.movies_path)
        return bool(dlg.series_path or dlg.movies_path)
    return True   # Ignorer → on continue quand même


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    from PyQt6.QtWidgets import QApplication, QMessageBox
    from PyQt6.QtGui import QFont

    app = QApplication(sys.argv)
    app.setApplicationName("Media Center")
    app.setApplicationDisplayName("Media Center")
    app.setStyle("Fusion")

    # Police par défaut
    font = QFont("Segoe UI", 10)
    app.setFont(font)

    # Vérifier VLC
    vlc_ok, vlc_err = check_vlc()
    if not vlc_ok:
        msg = QMessageBox()
        msg.setWindowTitle("VLC requis")
        msg.setIcon(QMessageBox.Icon.Critical)
        msg.setText(
            "<b>VLC Media Player n'est pas disponible.</b><br><br>"
            + vlc_err.replace("\n", "<br>")
        )
        msg.exec()
        sys.exit(1)

    # Charger le thème (chemin compatible dev + EXE PyInstaller)
    style_path = resource_path("styles/dark_theme.qss")
    if style_path.exists():
        app.setStyleSheet(style_path.read_text(encoding="utf-8"))

    # Base de données
    from database import Database
    db = Database()

    # Premier lancement ?
    series_folder = db.get_config("series_folder")
    movies_folder = db.get_config("movies_folder")

    if not series_folder and not movies_folder:
        show_setup_wizard(db)

    # Fenêtre principale
    from ui.main_window import MainWindow
    window = MainWindow(db)
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
