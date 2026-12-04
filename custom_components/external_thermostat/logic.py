"""Control logic, free of Home Assistant imports so it can be tested on its own.

See tests/test_logic.py.
"""

from __future__ import annotations

from collections.abc import Iterable

OPEN_STATES = frozenset({"on", "open", "true"})


def should_heat(
    external: float, target: float, hysteresis: float, heating: bool
) -> bool:
    """Decide whether to call for heat, with a deadband so the valve stops flapping."""
    if external <= target - hysteresis:
        return True
    if external >= target + hysteresis:
        return False
    return heating


def windows_open(states: Iterable[str]) -> bool:
    """A window counts as open only if it says so; unavailable counts as closed.

    A dead battery on a window sensor must not leave the room cold.
    """
    return any(str(state).lower() in OPEN_STATES for state in states)
