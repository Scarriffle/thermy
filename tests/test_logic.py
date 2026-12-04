"""Self-check for the control logic: python3 tests/test_logic.py"""

import pathlib
import sys

sys.path.insert(
    0, str(pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "external_thermostat")
)

from logic import should_heat, windows_open  # noqa: E402


def test_below_the_band_heats():
    assert should_heat(18.0, 21.0, 0.3, heating=False) is True
    assert should_heat(20.7, 21.0, 0.3, heating=False) is True


def test_above_the_band_stops():
    assert should_heat(21.3, 21.0, 0.3, heating=True) is False
    assert should_heat(25.0, 21.0, 0.3, heating=True) is False


def test_inside_the_band_keeps_the_current_state():
    assert should_heat(21.0, 21.0, 0.3, heating=True) is True
    assert should_heat(21.0, 21.0, 0.3, heating=False) is False
    assert should_heat(20.8, 21.0, 0.3, heating=True) is True
    assert should_heat(21.2, 21.0, 0.3, heating=False) is False


def test_no_hysteresis_still_works():
    assert should_heat(20.9, 21.0, 0.0, heating=False) is True
    assert should_heat(21.1, 21.0, 0.0, heating=True) is False
    # Exactly on target counts as reached, whichever way we came from.
    assert should_heat(21.0, 21.0, 0.0, heating=False) is True


def test_windows():
    assert windows_open([]) is False
    assert windows_open(["off", "off"]) is False
    assert windows_open(["off", "on"]) is True
    assert windows_open(["open"]) is True
    assert windows_open(["Closed"]) is False
    # A dead battery must not leave the room cold.
    assert windows_open(["unavailable"]) is False
    assert windows_open(["unknown"]) is False


if __name__ == "__main__":
    failed = 0
    for name, test in sorted(globals().items()):
        if not name.startswith("test_"):
            continue
        try:
            test()
        except AssertionError:
            failed += 1
            print(f"FAIL {name}")
        else:
            print(f"ok   {name}")
    sys.exit(1 if failed else 0)
