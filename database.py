"""
database.py — Gestion SQLite pour le Media Center.
"""
import sys
import os
import sqlite3
from pathlib import Path
from typing import Optional, List, Dict
from datetime import datetime


def _get_db_path() -> Path:
    """
    Retourne le chemin de la base de données.
    Stockée dans %APPDATA%/MediaCenter/ sur Windows (portable même si l'EXE est déplacé).
    """
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home()))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))

    db_dir = base / "MediaCenter"
    db_dir.mkdir(parents=True, exist_ok=True)
    return db_dir / "media_player.db"


DB_PATH = _get_db_path()


class Database:
    def __init__(self):
        DB_PATH.parent.mkdir(exist_ok=True)
        self.conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self._create_tables()

    def _create_tables(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS config (
                key   TEXT PRIMARY KEY,
                value TEXT
            );

            CREATE TABLE IF NOT EXISTS series (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                name           TEXT,
                folder_path    TEXT UNIQUE,
                total_episodes INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS episodes (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                series_id      INTEGER REFERENCES series(id) ON DELETE CASCADE,
                filename       TEXT,
                filepath       TEXT UNIQUE,
                episode_order  INTEGER DEFAULT 0,
                watched        BOOLEAN DEFAULT 0,
                last_position  REAL DEFAULT 0,
                duration       REAL DEFAULT 0,
                last_watched_at TEXT DEFAULT NULL
            );

            CREATE TABLE IF NOT EXISTS movies (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                name            TEXT,
                filepath        TEXT UNIQUE,
                collection_name TEXT DEFAULT NULL,
                movie_order     INTEGER DEFAULT 0,
                watched         BOOLEAN DEFAULT 0,
                last_position   REAL DEFAULT 0,
                duration        REAL DEFAULT 0,
                last_watched_at TEXT DEFAULT NULL
            );
        """)
        self.conn.commit()

    # ── Config ──────────────────────────────────────────────────────────────

    def get_config(self, key: str, default=None) -> Optional[str]:
        row = self.conn.execute(
            "SELECT value FROM config WHERE key=?", (key,)
        ).fetchone()
        return row["value"] if row else default

    def set_config(self, key: str, value: str):
        self.conn.execute(
            "INSERT OR REPLACE INTO config (key, value) VALUES (?, ?)", (key, value)
        )
        self.conn.commit()

    # ── Series ───────────────────────────────────────────────────────────────

    def upsert_series(self, name: str, folder_path: str, total_episodes: int) -> int:
        self.conn.execute(
            """
            INSERT INTO series (name, folder_path, total_episodes)
            VALUES (?, ?, ?)
            ON CONFLICT(folder_path) DO UPDATE SET
                name=excluded.name,
                total_episodes=excluded.total_episodes
            """,
            (name, folder_path, total_episodes),
        )
        self.conn.commit()
        row = self.conn.execute(
            "SELECT id FROM series WHERE folder_path=?", (folder_path,)
        ).fetchone()
        return row["id"]

    def get_all_series(self) -> List[Dict]:
        rows = self.conn.execute(
            """
            SELECT
                s.*,
                COUNT(e.id)      AS episode_count,
                SUM(e.watched)   AS watched_count,
                (
                    SELECT e2.episode_order
                    FROM   episodes e2
                    WHERE  e2.series_id = s.id AND e2.watched = 0
                    ORDER  BY e2.episode_order
                    LIMIT  1
                ) AS current_episode_order,
                (
                    SELECT e3.last_watched_at
                    FROM   episodes e3
                    WHERE  e3.series_id = s.id
                    ORDER  BY e3.last_watched_at DESC
                    LIMIT  1
                ) AS last_watched_at
            FROM  series s
            LEFT JOIN episodes e ON e.series_id = s.id
            GROUP BY s.id
            ORDER BY s.name COLLATE NOCASE
            """
        ).fetchall()
        return [dict(r) for r in rows]

    def get_series_by_id(self, series_id: int) -> Optional[Dict]:
        row = self.conn.execute(
            "SELECT * FROM series WHERE id=?", (series_id,)
        ).fetchone()
        return dict(row) if row else None

    def get_episodes_by_series(self, series_id: int) -> List[Dict]:
        rows = self.conn.execute(
            "SELECT * FROM episodes WHERE series_id=? ORDER BY episode_order",
            (series_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_episode_by_filepath(self, filepath: str) -> Optional[Dict]:
        row = self.conn.execute(
            "SELECT * FROM episodes WHERE filepath=?", (filepath,)
        ).fetchone()
        return dict(row) if row else None

    def get_next_episode(self, series_id: int, current_order: int) -> Optional[Dict]:
        row = self.conn.execute(
            """
            SELECT * FROM episodes
            WHERE series_id=? AND episode_order > ?
            ORDER BY episode_order
            LIMIT 1
            """,
            (series_id, current_order),
        ).fetchone()
        return dict(row) if row else None

    def get_prev_episode(self, series_id: int, current_order: int) -> Optional[Dict]:
        row = self.conn.execute(
            """
            SELECT * FROM episodes
            WHERE series_id=? AND episode_order < ?
            ORDER BY episode_order DESC
            LIMIT 1
            """,
            (series_id, current_order),
        ).fetchone()
        return dict(row) if row else None

    # ── Episodes ─────────────────────────────────────────────────────────────

    def upsert_episode(
        self, series_id: int, filename: str, filepath: str, episode_order: int
    ):
        self.conn.execute(
            """
            INSERT INTO episodes (series_id, filename, filepath, episode_order)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(filepath) DO UPDATE SET
                episode_order=excluded.episode_order,
                filename=excluded.filename
            """,
            (series_id, filename, filepath, episode_order),
        )
        self.conn.commit()

    def update_episode_position(
        self, filepath: str, position: float, duration: float = 0
    ):
        self.conn.execute(
            """
            UPDATE episodes
            SET last_position=?, duration=?, last_watched_at=?
            WHERE filepath=?
            """,
            (position, duration, datetime.now().isoformat(), filepath),
        )
        self.conn.commit()

    def mark_episode_watched(self, filepath: str):
        self.conn.execute(
            "UPDATE episodes SET watched=1, last_watched_at=? WHERE filepath=?",
            (datetime.now().isoformat(), filepath),
        )
        self.conn.commit()

    def set_episode_watched(self, filepath: str, watched: bool):
        self.conn.execute(
            "UPDATE episodes SET watched=?, last_position=0 WHERE filepath=?",
            (1 if watched else 0, filepath),
        )
        self.conn.commit()

    # ── Movies ───────────────────────────────────────────────────────────────

    def upsert_movie(
        self,
        name: str,
        filepath: str,
        collection_name: Optional[str],
        movie_order: int,
    ):
        self.conn.execute(
            """
            INSERT INTO movies (name, filepath, collection_name, movie_order)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(filepath) DO UPDATE SET
                name=excluded.name,
                collection_name=excluded.collection_name,
                movie_order=excluded.movie_order
            """,
            (name, filepath, collection_name, movie_order),
        )
        self.conn.commit()

    def get_all_movies(self) -> List[Dict]:
        rows = self.conn.execute(
            """
            SELECT * FROM movies
            ORDER BY
                CASE WHEN collection_name IS NULL THEN 0 ELSE 1 END,
                collection_name COLLATE NOCASE,
                movie_order,
                name COLLATE NOCASE
            """
        ).fetchall()
        return [dict(r) for r in rows]

    def get_movie_by_filepath(self, filepath: str) -> Optional[Dict]:
        row = self.conn.execute(
            "SELECT * FROM movies WHERE filepath=?", (filepath,)
        ).fetchone()
        return dict(row) if row else None

    def get_collection_movies(self, collection_name: str) -> List[Dict]:
        rows = self.conn.execute(
            "SELECT * FROM movies WHERE collection_name=? ORDER BY movie_order",
            (collection_name,),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_next_movie_in_collection(
        self, collection_name: str, current_order: int
    ) -> Optional[Dict]:
        row = self.conn.execute(
            """
            SELECT * FROM movies
            WHERE collection_name=? AND movie_order > ?
            ORDER BY movie_order
            LIMIT 1
            """,
            (collection_name, current_order),
        ).fetchone()
        return dict(row) if row else None

    def get_prev_movie_in_collection(
        self, collection_name: str, current_order: int
    ) -> Optional[Dict]:
        row = self.conn.execute(
            """
            SELECT * FROM movies
            WHERE collection_name=? AND movie_order < ?
            ORDER BY movie_order DESC
            LIMIT 1
            """,
            (collection_name, current_order),
        ).fetchone()
        return dict(row) if row else None

    def update_movie_position(
        self, filepath: str, position: float, duration: float = 0
    ):
        self.conn.execute(
            """
            UPDATE movies
            SET last_position=?, duration=?, last_watched_at=?
            WHERE filepath=?
            """,
            (position, duration, datetime.now().isoformat(), filepath),
        )
        self.conn.commit()

    def mark_movie_watched(self, filepath: str):
        self.conn.execute(
            "UPDATE movies SET watched=1, last_watched_at=? WHERE filepath=?",
            (datetime.now().isoformat(), filepath),
        )
        self.conn.commit()

    def set_movie_watched(self, filepath: str, watched: bool):
        self.conn.execute(
            "UPDATE movies SET watched=?, last_position=0 WHERE filepath=?",
            (1 if watched else 0, filepath),
        )
        self.conn.commit()

    # ── En cours ─────────────────────────────────────────────────────────────

    def get_in_progress(self) -> List[Dict]:
        episodes = self.conn.execute(
            """
            SELECT
                'episode'         AS media_type,
                e.filepath,
                e.filename        AS name,
                e.last_position,
                e.duration,
                s.name            AS series_name,
                s.id              AS series_id,
                e.series_id       AS episode_series_id,
                e.episode_order,
                e.last_watched_at,
                NULL              AS collection_name,
                0                 AS movie_order
            FROM episodes e
            JOIN series s ON s.id = e.series_id
            WHERE e.last_position > 0 AND e.watched = 0
            ORDER BY e.last_watched_at DESC
            """
        ).fetchall()

        movies = self.conn.execute(
            """
            SELECT
                'movie'           AS media_type,
                filepath,
                name,
                last_position,
                duration,
                NULL              AS series_name,
                NULL              AS series_id,
                NULL              AS episode_series_id,
                0                 AS episode_order,
                last_watched_at,
                collection_name,
                movie_order
            FROM movies
            WHERE last_position > 0 AND watched = 0
            ORDER BY last_watched_at DESC
            """
        ).fetchall()

        result = [dict(r) for r in episodes] + [dict(r) for r in movies]
        result.sort(key=lambda x: x.get("last_watched_at") or "", reverse=True)
        return result

    # ── Cleanup orphelins ─────────────────────────────────────────────────────

    def cleanup_orphaned_movies(self, movies_folder: str, found_filepaths: set) -> int:
        import os
        folder = Path(movies_folder)
        found_norm = {os.path.normcase(str(Path(fp))) for fp in found_filepaths}
        rows = self.conn.execute("SELECT filepath FROM movies").fetchall()
        to_delete = []
        for r in rows:
            fp = r["filepath"]
            try:
                in_folder = Path(fp).is_relative_to(folder)
            except ValueError:
                in_folder = False
            if in_folder and os.path.normcase(fp) not in found_norm:
                to_delete.append(fp)
        for fp in to_delete:
            self.conn.execute("DELETE FROM movies WHERE filepath=?", (fp,))
        self.conn.commit()
        return len(to_delete)

    def cleanup_orphaned_episodes(self, series_folder: str, found_filepaths: set) -> int:
        import os
        folder = Path(series_folder)
        found_norm = {os.path.normcase(str(Path(fp))) for fp in found_filepaths}
        rows = self.conn.execute("SELECT filepath FROM episodes").fetchall()
        to_delete = []
        for r in rows:
            fp = r["filepath"]
            try:
                in_folder = Path(fp).is_relative_to(folder)
            except ValueError:
                in_folder = False
            if in_folder and os.path.normcase(fp) not in found_norm:
                to_delete.append(fp)
        for fp in to_delete:
            self.conn.execute("DELETE FROM episodes WHERE filepath=?", (fp,))
        self.conn.commit()
        return len(to_delete)

    # ── Réordonnancement ──────────────────────────────────────────────────────

    def update_episodes_order(self, ordered_filepaths: list):
        for i, fp in enumerate(ordered_filepaths):
            self.conn.execute("UPDATE episodes SET episode_order=? WHERE filepath=?", (i, fp))
        self.conn.commit()

    def update_movies_order(self, ordered_filepaths: list):
        for i, fp in enumerate(ordered_filepaths):
            self.conn.execute("UPDATE movies SET movie_order=? WHERE filepath=?", (i, fp))
        self.conn.commit()

    # ── Renommage ─────────────────────────────────────────────────────────────

    def rename_movie_file(self, old_fp: str, new_fp: str, new_name: str):
        self.conn.execute(
            "UPDATE movies SET filepath=?, name=? WHERE filepath=?",
            (new_fp, new_name, old_fp),
        )
        self.conn.commit()

    def rename_episode_file(self, old_fp: str, new_fp: str, new_filename: str):
        self.conn.execute(
            "UPDATE episodes SET filepath=?, filename=? WHERE filepath=?",
            (new_fp, new_filename, old_fp),
        )
        self.conn.commit()

    def rename_collection_folder(
        self, old_fp_prefix: str, new_fp_prefix: str, old_name: str, new_name: str
    ):
        rows = self.conn.execute(
            "SELECT filepath FROM movies WHERE collection_name=?", (old_name,)
        ).fetchall()
        for r in rows:
            old_fp = r["filepath"]
            new_fp = new_fp_prefix + old_fp[len(old_fp_prefix):]
            self.conn.execute(
                "UPDATE movies SET filepath=?, collection_name=? WHERE filepath=?",
                (new_fp, new_name, old_fp),
            )
        self.conn.commit()

    def rename_series_folder(self, old_folder: str, new_folder: str, new_name: str):
        self.conn.execute(
            "UPDATE series SET folder_path=?, name=? WHERE folder_path=?",
            (new_folder, new_name, old_folder),
        )
        # Récupérer les épisodes via le nouveau folder_path (déjà mis à jour)
        rows = self.conn.execute(
            """
            SELECT e.filepath FROM episodes e
            JOIN series s ON s.id = e.series_id
            WHERE s.folder_path=?
            """,
            (new_folder,),
        ).fetchall()
        for r in rows:
            old_fp = r["filepath"]
            new_fp = new_folder + old_fp[len(old_folder):]
            self.conn.execute(
                "UPDATE episodes SET filepath=? WHERE filepath=?",
                (new_fp, old_fp),
            )
        self.conn.commit()

    # ── Suppression ──────────────────────────────────────────────────────────

    def delete_episode(self, filepath: str):
        self.conn.execute("DELETE FROM episodes WHERE filepath=?", (filepath,))
        self.conn.commit()

    def delete_movie(self, filepath: str):
        self.conn.execute("DELETE FROM movies WHERE filepath=?", (filepath,))
        self.conn.commit()

    def delete_collection(self, collection_name: str):
        self.conn.execute("DELETE FROM movies WHERE collection_name=?", (collection_name,))
        self.conn.commit()

    def delete_series(self, series_id: int):
        # Les épisodes sont supprimés en cascade (ON DELETE CASCADE)
        self.conn.execute("DELETE FROM series WHERE id=?", (series_id,))
        self.conn.commit()

    # ── Déplacer film vers collection ─────────────────────────────────────────

    def move_movie_to_collection(
        self, filepath: str, new_filepath: str, collection_name: str, movie_order: int
    ):
        self.conn.execute(
            "UPDATE movies SET filepath=?, collection_name=?, movie_order=? WHERE filepath=?",
            (new_filepath, collection_name, movie_order, filepath),
        )
        self.conn.commit()

    def reset_progress(self, filepath: str, media_type: str):
        """Efface la progression d'un seul fichier (last_position → 0, watched → 0)."""
        if media_type == "episode":
            self.conn.execute(
                "UPDATE episodes SET last_position=0, watched=0, last_watched_at=NULL WHERE filepath=?",
                (filepath,),
            )
        else:
            self.conn.execute(
                "UPDATE movies SET last_position=0, watched=0, last_watched_at=NULL WHERE filepath=?",
                (filepath,),
            )
        self.conn.commit()

    # ── Reset ─────────────────────────────────────────────────────────────────

    def reset_all_progress(self):
        self.conn.execute(
            "UPDATE episodes SET watched=0, last_position=0, last_watched_at=NULL"
        )
        self.conn.execute(
            "UPDATE movies SET watched=0, last_position=0, last_watched_at=NULL"
        )
        self.conn.commit()

    def clear_all_media(self):
        self.conn.execute("DELETE FROM episodes")
        self.conn.execute("DELETE FROM movies")
        self.conn.execute("DELETE FROM series")
        self.conn.commit()

    def close(self):
        self.conn.close()
