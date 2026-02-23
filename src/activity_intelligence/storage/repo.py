"""Repository layer for session and rep event persistence.

Provides high-level interface to database operations.
"""

import logging
from datetime import datetime
from ..core.types import RepEvent
from .db import SessionDatabase

logger = logging.getLogger(__name__)


class SessionRepository:
    """Repository for storing and retrieving activity sessions."""

    def __init__(self, database: SessionDatabase):
        """Initialize repository with database connection.

        Args:
            database: SessionDatabase instance.
        """
        self.db = database

    def save_session(
        self,
        session_id: str,
        user_weight_kg: float,
        notes: str = "",
    ) -> None:
        """Save a new session.

        Args:
            session_id: Unique session ID.
            user_weight_kg: User weight in kg.
            notes: Optional notes about the session.
        """
        self.db.create_session(session_id, user_weight_kg, notes)
        logger.info(f"Saved session {session_id}")

    def save_rep(self, rep_event: RepEvent) -> None:
        """Save a completed rep event.

        Args:
            rep_event: RepEvent instance to save.
        """
        self.db.save_rep_event(
            session_id=rep_event.session_id,
            rep_number=rep_event.rep_number,
            timestamp=rep_event.timestamp,
            duration_seconds=rep_event.duration_seconds,
            max_depth=rep_event.max_depth,
            posture_valid=rep_event.posture_valid,
            feedback=rep_event.feedback,
        )
        logger.debug(f"Saved rep {rep_event.rep_number} for session {rep_event.session_id}")

    def end_session(self, session_id: str) -> None:
        """Mark session as completed.

        Args:
            session_id: Session ID to end.
        """
        self.db.end_session(session_id)
        logger.info(f"Ended session {session_id}")

    def load_reps(self, session_id: str) -> list[RepEvent]:
        """Load all reps for a session.

        Args:
            session_id: Session ID to load.

        Returns:
            List of RepEvent objects.
        """
        rep_dicts = self.db.get_rep_events(session_id)
        rep_events = []
        for rep_dict in rep_dicts:
            rep_event = RepEvent(
                rep_number=rep_dict["rep_number"],
                session_id=rep_dict["session_id"],
                timestamp=rep_dict["timestamp"],
                duration_seconds=rep_dict["duration_seconds"],
                max_depth=rep_dict["max_depth"],
                posture_valid=bool(rep_dict["posture_valid"]),
                feedback=rep_dict["feedback"] or "Good form!",
            )
            rep_events.append(rep_event)
        logger.debug(f"Loaded {len(rep_events)} reps for session {session_id}")
        return rep_events
