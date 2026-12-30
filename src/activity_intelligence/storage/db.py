"""SQLite database management for Activity Intelligence.

Handles schema creation, migrations, and low-level database operations.
"""

import logging
import sqlite3
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 2


class SessionDatabase:
    """SQLite database manager for activity sessions and rep events."""

    def __init__(self, db_path: str | Path = "activity_intelligence.db", timeout: float = 0.05):
        """Initialize database connection.

        Args:
            db_path: Path to SQLite database file.
            timeout: Seconds to wait for a database lock before failing.
        """
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(
            str(self.db_path),
            detect_types=sqlite3.PARSE_DECLTYPES,
            timeout=timeout,
        )
        self.connection.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        """Initialize or migrate database schema."""
        cursor = self.connection.cursor()

        # Create sessions table
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                started_at TIMESTAMP NOT NULL,
                ended_at TIMESTAMP,
                user_weight_kg REAL NOT NULL,
                notes TEXT,
                exercise TEXT NOT NULL DEFAULT 'push-up'
            )
            """
        )

        # Migrate existing sessions tables that predate the exercise column
        session_columns = {
            row["name"] for row in cursor.execute("PRAGMA table_info(sessions)").fetchall()
        }
        if "exercise" not in session_columns:
            cursor.execute(
                "ALTER TABLE sessions ADD COLUMN exercise TEXT NOT NULL DEFAULT 'push-up'"
            )
            logger.info("Migrated sessions table: added exercise column (default 'push-up')")

        # Create rep_events table
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS rep_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                rep_number INTEGER NOT NULL,
                timestamp TIMESTAMP NOT NULL,
                duration_seconds REAL NOT NULL,
                max_depth REAL NOT NULL,
                posture_valid INTEGER NOT NULL,
                feedback TEXT,
                FOREIGN KEY (session_id) REFERENCES sessions(session_id)
            )
            """
        )

        # Create holds table for timed exercises (plank, side plank)
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS holds (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                hold_number INTEGER NOT NULL,
                started_at TIMESTAMP NOT NULL,
                duration_seconds REAL NOT NULL,
                side TEXT,
                posture_valid INTEGER NOT NULL,
                feedback TEXT,
                FOREIGN KEY (session_id) REFERENCES sessions(session_id)
            )
            """
        )

        # Create indices for faster queries
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_rep_events_session_id
            ON rep_events(session_id)
            """
        )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_holds_session_id
            ON holds(session_id)
            """
        )

        self._commit()
        logger.info(f"Database schema initialized at {self.db_path}")

    def _commit(self) -> None:
        """Commit, or undo the change if that fails.

        A program reading the database can block the commit but not the insert before it.
        Left in place, that insert would be stored as well as the one from the retry.
        """
        try:
            self.connection.commit()
        except sqlite3.Error:
            self.connection.rollback()
            raise

    def create_session(
        self,
        session_id: str,
        user_weight_kg: float,
        notes: str = "",
        exercise: str = "push-up",
    ) -> None:
        """Create a new session record.

        Args:
            session_id: Unique session identifier.
            user_weight_kg: User weight in kg.
            notes: Optional session notes.
            exercise: Exercise CLI name (default: "push-up").
        """
        cursor = self.connection.cursor()
        cursor.execute(
            """
            INSERT INTO sessions (session_id, started_at, user_weight_kg, notes, exercise)
            VALUES (?, ?, ?, ?, ?)
            """,
            (session_id, datetime.now(), user_weight_kg, notes, exercise),
        )
        self._commit()
        logger.debug(f"Created session: {session_id} ({exercise})")

    def save_rep_event(
        self,
        session_id: str,
        rep_number: int,
        timestamp: datetime,
        duration_seconds: float,
        max_depth: float,
        posture_valid: bool,
        feedback: str = "",
    ) -> None:
        """Save a completed rep event.

        Args:
            session_id: Session ID this rep belongs to.
            rep_number: Rep sequence number (1-based).
            timestamp: When rep was completed.
            duration_seconds: Rep duration.
            max_depth: Elbow angle at the deepest point of the rep (lower = deeper).
            posture_valid: Whether posture was valid.
            feedback: Feedback message.
        """
        cursor = self.connection.cursor()
        cursor.execute(
            """
            INSERT INTO rep_events
            (session_id, rep_number, timestamp, duration_seconds, max_depth, posture_valid, feedback)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                rep_number,
                timestamp,
                duration_seconds,
                max_depth,
                int(posture_valid),
                feedback,
            ),
        )
        self._commit()

    def save_hold_event(
        self,
        session_id: str,
        hold_number: int,
        started_at: datetime,
        duration_seconds: float,
        posture_valid: bool,
        side: str | None = None,
        feedback: str = "",
    ) -> None:
        """Save a completed timed hold event.

        Args:
            session_id: Session ID this hold belongs to.
            hold_number: Hold sequence number (1-based).
            started_at: When the hold began.
            duration_seconds: Duration held in good form (seconds).
            posture_valid: Whether form criteria were satisfied.
            side: Supporting side ("left", "right", or None).
            feedback: Feedback message.
        """
        cursor = self.connection.cursor()
        cursor.execute(
            """
            INSERT INTO holds
            (session_id, hold_number, started_at, duration_seconds, side, posture_valid, feedback)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                hold_number,
                started_at,
                duration_seconds,
                side,
                int(posture_valid),
                feedback,
            ),
        )
        self._commit()

    def get_hold_events(self, session_id: str) -> list[dict]:
        """Retrieve all hold events for a session.

        Args:
            session_id: Session ID to query.

        Returns:
            List of hold event records as dicts.
        """
        cursor = self.connection.cursor()
        cursor.execute(
            "SELECT * FROM holds WHERE session_id = ? ORDER BY hold_number",
            (session_id,),
        )
        return [dict(row) for row in cursor.fetchall()]

    def end_session(self, session_id: str) -> None:
        """Mark a session as ended.

        Args:
            session_id: Session ID to end.
        """
        cursor = self.connection.cursor()
        cursor.execute(
            """
            UPDATE sessions SET ended_at = ? WHERE session_id = ?
            """,
            (datetime.now(), session_id),
        )
        self._commit()
        logger.debug(f"Ended session: {session_id}")

    def get_session(self, session_id: str) -> dict | None:
        """Retrieve a session record.

        Args:
            session_id: Session ID to retrieve.

        Returns:
            Session record as dict, or None if not found.
        """
        cursor = self.connection.cursor()
        cursor.execute("SELECT * FROM sessions WHERE session_id = ?", (session_id,))
        row = cursor.fetchone()
        return dict(row) if row else None

    def get_rep_events(self, session_id: str) -> list[dict]:
        """Retrieve all rep events for a session.

        Args:
            session_id: Session ID to query.

        Returns:
            List of rep event records as dicts.
        """
        cursor = self.connection.cursor()
        cursor.execute(
            "SELECT * FROM rep_events WHERE session_id = ? ORDER BY rep_number",
            (session_id,),
        )
        return [dict(row) for row in cursor.fetchall()]

    def close(self) -> None:
        """Close database connection."""
        if self.connection:
            self.connection.close()
            logger.debug("Database connection closed")

    def __enter__(self):
        """Context manager entry."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()
