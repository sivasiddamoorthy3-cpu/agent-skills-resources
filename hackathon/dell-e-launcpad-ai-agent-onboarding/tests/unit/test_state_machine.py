import pytest

from src.session.state_machine import (
    InvalidStateTransitionError,
    SessionState,
    SessionStateMachine,
    TERMINAL_STATES,
)


def test_initial_state():
    sm = SessionStateMachine()
    assert sm.state == SessionState.INITIATED


def test_valid_transition_initiated_to_profiling():
    sm = SessionStateMachine()
    sm.transition(SessionState.PROFILING)
    assert sm.state == SessionState.PROFILING


def test_valid_transition_happy_path():
    sm = SessionStateMachine()
    path = [
        SessionState.PROFILING,
        SessionState.POLICY_LOOKUP,
        SessionState.PROVISIONING,
        SessionState.VERIFICATION,
        SessionState.COMPLETED,
    ]
    for state in path:
        sm.transition(state)
    assert sm.state == SessionState.COMPLETED


def test_invalid_transition_raises():
    sm = SessionStateMachine()
    with pytest.raises(InvalidStateTransitionError) as exc_info:
        sm.transition(SessionState.COMPLETED)
    assert exc_info.value.from_state == SessionState.INITIATED
    assert exc_info.value.to_state == SessionState.COMPLETED


def test_any_state_can_transition_to_failed():
    for state in [
        SessionState.INITIATED,
        SessionState.PROFILING,
        SessionState.POLICY_LOOKUP,
        SessionState.PROVISIONING,
        SessionState.VERIFICATION,
    ]:
        sm = SessionStateMachine(state)
        sm.transition(SessionState.FAILED)
        assert sm.state == SessionState.FAILED


def test_failed_can_retry():
    sm = SessionStateMachine(SessionState.FAILED)
    sm.transition(SessionState.RETRY)
    assert sm.state == SessionState.RETRY


def test_terminal_states_are_terminal():
    for state in TERMINAL_STATES:
        sm = SessionStateMachine(state)
        assert sm.is_terminal()


def test_non_terminal_state_is_not_terminal():
    sm = SessionStateMachine(SessionState.PROVISIONING)
    assert not sm.is_terminal()


def test_can_transition_returns_false_for_invalid():
    sm = SessionStateMachine(SessionState.INITIATED)
    assert not sm.can_transition(SessionState.COMPLETED)


def test_can_transition_returns_true_for_valid():
    sm = SessionStateMachine(SessionState.INITIATED)
    assert sm.can_transition(SessionState.PROFILING)


def test_approval_pending_to_escalated():
    sm = SessionStateMachine(SessionState.APPROVAL_PENDING)
    sm.transition(SessionState.ESCALATED)
    assert sm.state == SessionState.ESCALATED


def test_dry_run_review_to_completed():
    sm = SessionStateMachine(SessionState.DRY_RUN_REVIEW)
    sm.transition(SessionState.COMPLETED)
    assert sm.state == SessionState.COMPLETED
