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
        state, reps = fsm.update(elbow_angle=120.0, posture_valid=True)
        assert state == TrackingState.LOWERING
        assert reps == 0

    def test_complete_rep_cycle(self):
        """Test a complete rep: IDLE → LOWERING → BOTTOM → RISING → TOP."""
        fsm = PushUpFSM()

        # Start lowering
        state, _ = fsm.update(120.0, True)
        assert state == TrackingState.LOWERING

        # Reach bottom
        state, _ = fsm.update(110.0, True)
        assert state == TrackingState.BOTTOM

        # Start rising
        state, _ = fsm.update(50.0, True)
        assert state == TrackingState.RISING

        # Complete rep (arms straight)
        state, reps = fsm.update(20.0, True)
        assert state == TrackingState.TOP
        assert reps == 1
        assert fsm.rep_count == 1

    def test_multiple_reps(self):
        """Test counting multiple reps."""
        fsm = PushUpFSM()

        # Rep 1
        fsm.update(120.0, True)
        fsm.update(110.0, True)
        fsm.update(50.0, True)
        state, reps = fsm.update(20.0, True)
        assert fsm.rep_count == 1

        # Rep 2
        fsm.update(120.0, True)
        fsm.update(110.0, True)
        fsm.update(50.0, True)
        state, reps = fsm.update(20.0, True)
        assert fsm.rep_count == 2
        assert reps == 1

    def test_posture_error_state(self):
        """Test transition to and recovery from POSTURE_ERROR."""
        fsm = PushUpFSM()

        # Move to LOWERING
        fsm.update(120.0, True)
        assert fsm.state == TrackingState.LOWERING

        # Trigger posture error
        state, _ = fsm.update(110.0, posture_valid=False)
        assert state == TrackingState.POSTURE_ERROR

        # Still in error state
        state, _ = fsm.update(100.0, posture_valid=False)
        assert state == TrackingState.POSTURE_ERROR

        # Recover from error
        state, _ = fsm.update(100.0, posture_valid=True)
        assert state == TrackingState.IDLE

    def test_reset(self):
        """Test FSM reset."""
        fsm = PushUpFSM()
        fsm.update(120.0, True)
        fsm.update(110.0, True)
        fsm.update(50.0, True)
        fsm.update(20.0, True)
        assert fsm.rep_count == 1

        fsm.reset()
        assert fsm.rep_count == 0
        assert fsm.state == TrackingState.IDLE

    def test_rep_metadata(self):
        """Test rep metadata tracking."""
        fsm = PushUpFSM()
        
        fsm.update(20.0, True)  # Start from TOP
        fsm.update(120.0, True)  # LOWERING
        
        metadata = fsm.get_rep_metadata()
        assert metadata["current_rep_start"] is not None
        assert metadata["duration_seconds"] >= 0.0
        assert metadata["max_depth"] > 100.0

    def test_no_premature_rep_completion(self):
        """Test that rep doesn't complete with incomplete motion."""
        fsm = PushUpFSM()
        
        # Lower slightly but don't reach bottom
        fsm.update(120.0, True)
        assert fsm.state == TrackingState.LOWERING
        assert fsm.rep_count == 0
        
        # Go back to top without completing bottom
        fsm.update(20.0, True)
        assert fsm.rep_count == 0  # No rep counted

    def test_hysteresis_prevents_flickering(self):
        """Test that threshold hysteresis prevents state flickering."""
        fsm = PushUpFSM()
        
        # Move to LOWERING
        fsm.update(120.0, True)
        assert fsm.state == TrackingState.LOWERING
        
        # Fluctuate around transition threshold
        fsm.update(59.0, True)  # Just below TRANSITION_THRESHOLD
        assert fsm.state == TrackingState.LOWERING  # Should stay
        
        fsm.update(61.0, True)  # Just above
        assert fsm.state == TrackingState.LOWERING  # Should still be lowering until BOTTOM
