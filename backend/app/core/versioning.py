"""Optimistic concurrency and state-version enforcement guards."""


class StaleStateError(ValueError):
    """Raised when an action or recovery plan targets an outdated simulation state version."""

    def __init__(self, expected_version: int, actual_version: int, entity_id: str = "simulation"):
        self.expected_version = expected_version
        self.actual_version = actual_version
        self.entity_id = entity_id
        super().__init__(
            f"Stale state version for {entity_id}: action targets v{expected_version}, "
            f"but authoritative state is v{actual_version}."
        )


class SafetyInvariantError(ValueError):
    """Raised when a proposed operation would violate a hard railway safety invariant."""

    def __init__(self, code: str, message: str, details: dict | None = None):
        self.code = code
        self.message = message
        self.details = details or {}
        super().__init__(f"[{code}] {message}")


def assert_state_version(expected_version: int, actual_version: int, entity_id: str = "simulation") -> None:
    """Enforce exact match against authoritative versioned simulation state."""
    if expected_version != actual_version:
        raise StaleStateError(expected_version, actual_version, entity_id)
