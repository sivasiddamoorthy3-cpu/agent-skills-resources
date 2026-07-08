from __future__ import annotations

from enum import Enum


class SessionState(str, Enum):
    INITIATED = "INITIATED"
    PROFILING = "PROFILING"
    POLICY_LOOKUP = "POLICY_LOOKUP"
    DRY_RUN_REVIEW = "DRY_RUN_REVIEW"
    APPROVAL_PENDING = "APPROVAL_PENDING"
    PROVISIONING = "PROVISIONING"
    VERIFICATION = "VERIFICATION"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    PARTIALLY_COMPLETED = "PARTIALLY_COMPLETED"
    ESCALATED = "ESCALATED"
    RETRY = "RETRY"
    ARCHIVED = "ARCHIVED"


VALID_TRANSITIONS: dict[SessionState, set[SessionState]] = {
    SessionState.INITIATED: {
        SessionState.PROFILING,
        SessionState.FAILED,
    },
    SessionState.PROFILING: {
        SessionState.POLICY_LOOKUP,
        SessionState.FAILED,
    },
    SessionState.POLICY_LOOKUP: {
        SessionState.DRY_RUN_REVIEW,
        SessionState.APPROVAL_PENDING,
        SessionState.PROVISIONING,
        SessionState.FAILED,
    },
    SessionState.DRY_RUN_REVIEW: {
        SessionState.APPROVAL_PENDING,
        SessionState.PROVISIONING,
        SessionState.COMPLETED,
        SessionState.FAILED,
    },
    SessionState.APPROVAL_PENDING: {
        SessionState.PROVISIONING,
        SessionState.PARTIALLY_COMPLETED,
        SessionState.ESCALATED,
        SessionState.FAILED,
    },
    SessionState.ESCALATED: {
        SessionState.PROVISIONING,
        SessionState.PARTIALLY_COMPLETED,
        SessionState.FAILED,
    },
    SessionState.PROVISIONING: {
        SessionState.VERIFICATION,
        SessionState.PARTIALLY_COMPLETED,
        SessionState.FAILED,
    },
    SessionState.VERIFICATION: {
        SessionState.COMPLETED,
        SessionState.PARTIALLY_COMPLETED,
        SessionState.FAILED,
    },
    SessionState.FAILED: {
        SessionState.RETRY,
        SessionState.ARCHIVED,
    },
    SessionState.RETRY: {
        SessionState.PROFILING,
        SessionState.POLICY_LOOKUP,
        SessionState.APPROVAL_PENDING,
        SessionState.PROVISIONING,
        SessionState.FAILED,
    },
    SessionState.COMPLETED: {
        SessionState.ARCHIVED,
    },
    SessionState.PARTIALLY_COMPLETED: {
        SessionState.ARCHIVED,
    },
    SessionState.ARCHIVED: set(),
}

TERMINAL_STATES = {
    SessionState.COMPLETED,
    SessionState.PARTIALLY_COMPLETED,
    SessionState.ARCHIVED,
}


class InvalidStateTransitionError(Exception):
    def __init__(self, from_state: SessionState, to_state: SessionState):
        super().__init__(
            f"Invalid state transition: {from_state.value} → {to_state.value}"
        )
        self.from_state = from_state
        self.to_state = to_state


class SessionStateMachine:
    def __init__(self, current_state: SessionState = SessionState.INITIATED):
        self._state = current_state

    @property
    def state(self) -> SessionState:
        return self._state

    def can_transition(self, to_state: SessionState) -> bool:
        return to_state in VALID_TRANSITIONS.get(self._state, set())

    def transition(self, to_state: SessionState) -> SessionState:
        if not self.can_transition(to_state):
            raise InvalidStateTransitionError(self._state, to_state)
        self._state = to_state
        return self._state

    def is_terminal(self) -> bool:
        return self._state in TERMINAL_STATES

    def __repr__(self) -> str:
        return f"SessionStateMachine(state={self._state.value})"
