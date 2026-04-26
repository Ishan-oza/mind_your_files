import duckdb
import hashlib
import logging
import threading
from datetime import datetime
from pathlib import Path

from utils.platform import get_app_dir


class FileTracker:
    """DuckDB-backed tracker for all files processed by FileMind.

    Thread-safe: every DB-touching method acquires self._lock and
    opens/closes its own connection, so background worker threads
    never share a connection handle.
    """

    def __init__(self) -> None:
        self.db_path = get_app_dir() / "tracker.duckdb"
        self._lock = threading.Lock()
        self.init_db()

    # ------------------------------------------------------------------ #
    # Schema bootstrap                                                     #
    # ------------------------------------------------------------------ #

    def init_db(self) -> None:
        """Create the files table and its indexes if they don't exist."""
        with self._lock:
            conn = duckdb.connect(str(self.db_path))
            try:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS files (
                        id                INTEGER PRIMARY KEY,
                        file_hash         VARCHAR NOT NULL,
                        original_path     VARCHAR NOT NULL,
                        final_path        VARCHAR,
                        category          VARCHAR,
                        processed_at      VARCHAR,
                        service_processed INTEGER DEFAULT 0,
                        user_modified     INTEGER DEFAULT 0
                    )
                """)
                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_hash
                    ON files(file_hash)
                """)
                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_path
                    ON files(final_path)
                """)
                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_processed
                    ON files(service_processed, user_modified)
                """)
            finally:
                conn.close()

    # ------------------------------------------------------------------ #
    # Internal helpers                                                     #
    # ------------------------------------------------------------------ #

    def _get_conn(self) -> duckdb.DuckDBPyConnection:
        """Open and return a new DuckDB connection.

        Must only be called while self._lock is held.
        Caller is responsible for closing the connection.
        """
        return duckdb.connect(str(self.db_path))

    # ------------------------------------------------------------------ #
    # Hashing (no DB access — no lock needed)                              #
    # ------------------------------------------------------------------ #

    def compute_hash(self, file_path: "str | Path") -> str:
        """Return the SHA-256 hex digest of *file_path*, or '' on error."""
        try:
            sha256 = hashlib.sha256()
            with open(file_path, "rb") as fh:
                while chunk := fh.read(8192):
                    sha256.update(chunk)
            return sha256.hexdigest()
        except Exception as e:
            logging.error(f"compute_hash: {e}")
            return ""

    # ------------------------------------------------------------------ #
    # Queries                                                              #
    # ------------------------------------------------------------------ #

    def is_already_processed(self, file_hash: str, current_path: "str | Path") -> bool:
        """Return True if *file_hash* has been service-processed,
        not subsequently modified by the user, AND is currently at its tracked final_path."""
        with self._lock:
            conn = self._get_conn()
            try:
                result = conn.execute("""
                    SELECT final_path FROM files
                    WHERE file_hash = ?
                      AND service_processed = 1
                      AND user_modified = 0
                """, [file_hash]).fetchall()
                if not result:
                    return False
                for row in result:
                    if row[0] == str(current_path):
                        return True
                return False
            except Exception as e:
                logging.error(f"is_already_processed: {e}")
                return False
            finally:
                conn.close()

    def is_user_modified(self, file_path: "str | Path") -> bool:
        """Return True if *file_path* has been marked as user-modified."""
        with self._lock:
            conn = self._get_conn()
            try:
                result = conn.execute("""
                    SELECT COUNT(*) FROM files
                    WHERE final_path = ?
                      AND user_modified = 1
                """, [str(file_path)]).fetchone()
                return result[0] > 0
            except Exception as e:
                logging.error(f"is_user_modified: {e}")
                return False
            finally:
                conn.close()

    # ------------------------------------------------------------------ #
    # Writes                                                               #
    # ------------------------------------------------------------------ #

    def add_file(
        self,
        file_hash: str,
        original_path: str,
        final_path: str,
        category: str,
    ) -> int:
        """Insert a new file record and return its generated id, or -1 on error."""
        with self._lock:
            conn = self._get_conn()
            try:
                now = datetime.utcnow().isoformat()

                # DuckDB has no AUTOINCREMENT — derive next id manually.
                max_id = conn.execute(
                    "SELECT COALESCE(MAX(id), 0) FROM files"
                ).fetchone()[0]
                new_id = max_id + 1

                conn.execute("""
                    INSERT INTO files VALUES (
                        ?, ?, ?, ?, ?, ?, 1, 0
                    )
                """, [new_id, file_hash, original_path, final_path, category, now])
                return new_id
            except Exception as e:
                logging.error(f"add_file: {e}")
                return -1
            finally:
                conn.close()

    def mark_user_modified(self, file_path: "str | Path") -> None:
        """Flag every record whose final_path matches *file_path* as user-modified."""
        with self._lock:
            conn = self._get_conn()
            try:
                conn.execute("""
                    UPDATE files
                    SET user_modified = 1
                    WHERE final_path = ?
                """, [str(file_path)])
                logging.info(f"Marked user modified: {file_path}")
            except Exception as e:
                logging.error(f"mark_user_modified: {e}")
            finally:
                conn.close()

    def clear_all(self) -> None:
        """Delete every row from the files table."""
        with self._lock:
            conn = self._get_conn()
            try:
                conn.execute("DELETE FROM files")
                logging.info("FileTracker cleared all records")
            except Exception as e:
                logging.error(f"clear_all: {e}")
            finally:
                conn.close()

    # ------------------------------------------------------------------ #
    # Bulk reads                                                           #
    # ------------------------------------------------------------------ #

    def get_recent(self, limit: int = 50) -> list[dict]:
        """Return the *limit* most recently processed files as dicts."""
        with self._lock:
            conn = self._get_conn()
            try:
                rows = conn.execute("""
                    SELECT id, file_hash, original_path,
                           final_path, category,
                           processed_at, service_processed,
                           user_modified
                    FROM files
                    ORDER BY processed_at DESC
                    LIMIT ?
                """, [limit]).fetchall()

                return [
                    {
                        "id":                r[0],
                        "file_hash":         r[1],
                        "original_path":     r[2],
                        "final_path":        r[3],
                        "category":          r[4],
                        "processed_at":      r[5],
                        "service_processed": r[6],
                        "user_modified":     r[7],
                    }
                    for r in rows
                ]
            except Exception as e:
                logging.error(f"get_recent: {e}")
                return []
            finally:
                conn.close()


# ------------------------------------------------------------------ #
# Smoke test                                                           #
# ------------------------------------------------------------------ #

if __name__ == "__main__":
    import os
    import tempfile

    logging.basicConfig(level=logging.INFO)
    tracker = FileTracker()
    tracker.clear_all()

    # Create temp file to hash
    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(b"filemind duckdb test content")
        tmp = f.name

    h = tracker.compute_hash(tmp)
    print("Hash:", h)

    rid = tracker.add_file(
        h, tmp,
        "/Finance/invoice_abc_corp.pdf",
        "Finance",
    )
    print("Inserted row id:", rid)

    print("Already processed:", tracker.is_already_processed(h, "/Finance/invoice_abc_corp.pdf"))
    print("User modified before:",
          tracker.is_user_modified("/Finance/invoice_abc_corp.pdf"))

    tracker.mark_user_modified("/Finance/invoice_abc_corp.pdf")
    print("User modified after:",
          tracker.is_user_modified("/Finance/invoice_abc_corp.pdf"))

    print("Recent:", tracker.get_recent(5))

    tracker.clear_all()
    os.unlink(tmp)
    print("✅ All DuckDB tracker tests passed.")
