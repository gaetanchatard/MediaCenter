"""
scanner.py — Scan des dossiers médias et détection des fichiers vidéo.
"""
from pathlib import Path
from typing import List, Tuple, Optional

from natsort import natsorted
from PyQt6.QtCore import QThread, pyqtSignal

VIDEO_EXTENSIONS = {".mkv", ".mp4", ".avi", ".mov", ".wmv", ".flv", ".webm", ".m4v", ".ts"}


def is_video(path: Path) -> bool:
    return path.suffix.lower() in VIDEO_EXTENSIONS


def natural_sort_key(p: Path) -> str:
    return p.name.lower()


def get_video_files_recursive(folder: Path) -> List[Path]:
    """Retourne tous les fichiers vidéo dans un dossier (récursif), triés naturellement."""
    files = [f for f in folder.rglob("*") if f.is_file() and is_video(f)]
    return natsorted(files, key=lambda x: str(x).lower())


def scan_series_folder(
    folder: Path,
) -> List[Tuple[str, Path, List[Path]]]:
    """
    Scanne le dossier racine des séries.
    Retourne une liste de (nom_série, dossier_série, [épisodes]).
    """
    results = []
    folder = Path(folder)
    if not folder.exists():
        return results

    subfolders = natsorted(
        [d for d in folder.iterdir() if d.is_dir()],
        key=lambda x: x.name.lower(),
    )
    for subfolder in subfolders:
        episodes = get_video_files_recursive(subfolder)
        if episodes:
            results.append((subfolder.name, subfolder, episodes))

    return results


def scan_movies_folder(
    folder: Path,
) -> Tuple[List[Tuple[str, Path]], List[Tuple[str, List[Tuple[str, Path]]]]]:
    """
    Scanne le dossier racine des films.
    Retourne :
        standalone_movies : liste de (nom, filepath)
        collections       : liste de (nom_collection, [(nom_film, filepath), …])
    """
    folder = Path(folder)
    standalone_movies: List[Tuple[str, Path]] = []
    collections: List[Tuple[str, List[Tuple[str, Path]]]] = []

    if not folder.exists():
        return standalone_movies, collections

    # Fichiers directement dans le dossier films → films seuls
    direct_files = natsorted(
        [f for f in folder.iterdir() if f.is_file() and is_video(f)],
        key=lambda x: x.name.lower(),
    )
    for f in direct_files:
        standalone_movies.append((f.stem, f))

    # Sous-dossiers → collections/sagas
    subfolders = natsorted(
        [d for d in folder.iterdir() if d.is_dir()],
        key=lambda x: x.name.lower(),
    )
    for subfolder in subfolders:
        movie_files = natsorted(
            [f for f in subfolder.iterdir() if f.is_file() and is_video(f)],
            key=lambda x: x.name.lower(),
        )
        if movie_files:
            collection_movies = [(f.stem, f) for f in movie_files]
            collections.append((subfolder.name, collection_movies))

    return standalone_movies, collections


# ── Worker thread ──────────────────────────────────────────────────────────────


class ScannerWorker(QThread):
    """Thread de scan en arrière-plan."""

    progress = pyqtSignal(str)
    finished = pyqtSignal(int, int)  # nb_series, nb_movies
    error = pyqtSignal(str)

    def __init__(self, series_folder: Optional[str], movies_folder: Optional[str], db):
        super().__init__()
        self.series_folder = series_folder
        self.movies_folder = movies_folder
        self.db = db

    def run(self):
        try:
            nb_series = 0
            nb_movies = 0
            found_episode_fps: set = set()
            found_movie_fps: set = set()

            if self.series_folder:
                self.progress.emit("Scan des séries en cours…")
                series_data = scan_series_folder(Path(self.series_folder))
                for series_name, series_folder, episodes in series_data:
                    self.progress.emit(f"Série : {series_name} ({len(episodes)} éps.)")
                    series_id = self.db.upsert_series(
                        series_name, str(series_folder), len(episodes)
                    )
                    for i, ep in enumerate(episodes):
                        self.db.upsert_episode(series_id, ep.name, str(ep), i)
                        found_episode_fps.add(str(ep))
                    nb_series += 1
                self.db.cleanup_orphaned_episodes(self.series_folder, found_episode_fps)

            if self.movies_folder:
                self.progress.emit("Scan des films en cours…")
                standalone, collections = scan_movies_folder(Path(self.movies_folder))

                for movie_name, filepath in standalone:
                    self.progress.emit(f"Film : {movie_name}")
                    self.db.upsert_movie(movie_name, str(filepath), None, 0)
                    found_movie_fps.add(str(filepath))
                    nb_movies += 1

                for collection_name, movies in collections:
                    self.progress.emit(f"Collection : {collection_name}")
                    for i, (movie_name, filepath) in enumerate(movies):
                        self.db.upsert_movie(movie_name, str(filepath), collection_name, i)
                        found_movie_fps.add(str(filepath))
                    nb_movies += len(movies)

                self.db.cleanup_orphaned_movies(self.movies_folder, found_movie_fps)

            self.finished.emit(nb_series, nb_movies)

        except Exception as exc:
            self.error.emit(str(exc))
