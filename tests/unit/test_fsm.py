"""Unit tests for push-up FSM."""

import pytest
from activity_intelligence.tracking.fsm import PushUpFSM
from activity_intelligence.core.types import TrackingState


class TestPushUpFSM:
    """Test Finite State Machine for push-up tracking."""

    def test_initial_state(self):
        """Test FSM starts in IDLE state."""
        fsm = PushUpFSM()
        assert fsm.state == TrackingState.IDLE
        assert fsm.rep_count == 0

    def test_idle_to_lowering(self):
        """Test transition from IDLE to LOWERING."""
        fsm = PushUpFSM()
        state, reps = fsm.update(elbow_angle=110.0, posture_valid=True)
        assert state == TrackingState.LOWERING
        assert reps == 0

    def test_complete_rep_cycle(self):
        """Test a complete rep: IDLE → LOWERING → BOTTOM → RISING → TOP."""
        fsm = PushUpFSM()

        # Start lowering
        state, _ = fsm.update(110.0, True)
        assert state == TrackingState.LOWERING

        # Reach bottom
        state, _ = fsm.update(90.0, True)
        assert state == TrackingState.BOTTOM

        # Start rising
        state, _ = fsm.update(130.0, True)
        assert state == TrackingState.RISING

        # Complete rep (arms straight)
        state, reps = fsm.update(170.0, True)
        assert state == TrackingState.TOP
        assert reps == 1
        assert fsm.rep_count == 1

    def test_multiple_reps(self):
        """Test counting multiple reps."""
        fsm = PushUpFSM()

        # Rep 1
        fsm.update(110.0, True)
        fsm.update(90.0, True)
        fsm.update(130.0, True)
        state, reps = fsm.update(170.0, True)
        assert fsm.rep_count == 1

        # Rep 2
        fsm.update(110.0, True)
        fsm.update(90.0, True)
        fsm.update(130.0, True)
        state, reps = fsm.update(170.0, True)
        assert fsm.rep_count == 2
        assert reps == 1

    def test_posture_error_state(self):
        """Test transition to and recovery from POSTURE_ERROR."""
        fsm = PushUpFSM()

        # Move to LOWERING
        fsm.update(110.0, True)
        assert fsm.state == TrackingState.LOWERING

        # Trigger posture error
        state, _ = fsm.update(90.0, posture_valid=False)
        assert state == TrackingState.POSTURE_ERROR

        # Still in error state
        state, _ = fsm.update(90.0, posture_valid=False)
        assert state == TrackingState.POSTURE_ERROR

        # Recover from error
        state, _ = fsm.update(90.0, posture_valid=True)
        assert state == TrackingState.IDLE

    def test_reset(self):
        """Test FSM reset."""
        fsm = PushUpFSM()
        fsm.update(110.0, True)
        fsm.update(90.0, True)
        fsm.update(130.0, True)
        fsm.update(170.0, True)
        assert fsm.rep_count == 1

        fsm.reset()
        assert fsm.rep_count == 0
        assert fsm.state == TrackingState.IDLE

    def test_rep_metadata(self):
        """Test rep metadata tracking."""
        fsm = PushUpFSM()
        
        fsm.update(170.0, True)  # Start from TOP
        fsm.update(110.0, True)  # LOWERING
        
        metadata = fsm.get_rep_metadata()
        assert metadata["current_rep_start"] is not None
        assert metadata["duration_seconds"] >= 0.0
        assert metadata["max_depth"] == 110.0

    def test_no_premature_rep_completion(self):
        """Test that rep doesn't complete with incomplete motion."""
        fsm = PushUpFSM()
        
        # Lower slightly but don't reach bottom
        fsm.update(110.0, True)
        assert fsm.state == TrackingState.LOWERING
        assert fsm.rep_count == 0
        
        # Go back to top without completing bottom
        fsm.update(170.0, True)
        assert fsm.rep_count == 0  # No rep counted

    def test_hysteresis_prevents_flickering(self):
        """Test that threshold hysteresis prevents state flickering."""
        fsm = PushUpFSM()
        
        # Move to LOWERING
        fsm.update(110.0, True)
        assert fsm.state == TrackingState.LOWERING
        
        # Fluctuate around transition threshold
        fsm.update(121.0, True)  # Just above TRANSITION_THRESHOLD
        assert fsm.state == TrackingState.LOWERING  # Should stay
        
        fsm.update(119.0, True)  # Just below
        assert fsm.state == TrackingState.LOWERING  # Should still be lowering until BOTTOM

    def test_max_depth_is_deepest_angle(self):
        """Test depth keeps tracking after BOTTOM is entered."""
        fsm = PushUpFSM()
        for angle in (170.0, 110.0, 95.0, 80.0, 95.0, 130.0, 170.0):
            fsm.update(angle, True)
        assert fsm.rep_count == 1
        assert fsm.get_rep_metadata()["max_depth"] == 80.0

    def test_undetected_elbow_is_ignored(self):
        """Test that a 0.0 (missing elbow) reading does not look like a deep bend."""
        fsm = PushUpFSM()
        for angle in (170.0, 0.0, 170.0, 0.0, 170.0):
            state, _ = fsm.update(angle, True)
            assert state == TrackingState.IDLE
        assert fsm.rep_count == 0
