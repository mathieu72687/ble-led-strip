"""Frames must match, byte for byte, what the vendor app was seen sending."""
import datetime

import pytest

from ledctl import protocol as P


@pytest.mark.parametrize("frame, expected", [
    (P.power(True), "55010201"),
    (P.power(False), "55010200"),
    (P.color_hex("ff0000"), "550701ff0000"),
    (P.color_hex("#0f8"), "55070100ff88"),
    (P.effect("breath"), "55040106"),
    (P.effect(9), "55040109"),
    (P.speed(0), "55040400"),
    (P.speed(100), "550404ff"),
    (P.brightness(100), "550301ff0f"),
    (P.brightness(0), "5503010000"),
])
def test_frames(frame, expected):
    assert frame.hex() == expected


def test_clock_is_little_endian_and_sunday_is_seven():
    frame = P.time_sync(datetime.datetime(2026, 6, 28, 12, 30, 5))
    assert frame.hex() == "550a01ea07061c0c1e0507"


def test_values_out_of_range_are_clamped():
    assert P.brightness(150) == P.brightness(100)
    assert P.color(300, -5, 0).hex() == "550701ff0000"


@pytest.mark.parametrize("call", [
    lambda: P.color_hex("ff00"), lambda: P.effect("disco"), lambda: P.effect(10), lambda: P.white("pink")])
def test_bad_input_is_refused(call):
    with pytest.raises(ValueError):
        call()
