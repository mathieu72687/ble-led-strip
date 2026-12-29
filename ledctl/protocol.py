"""L7161 protocol codec — builds the exact command frames the HiLighting app sends.

Frame format:  55 <CAT> <SUB> <payload...>   (no length byte, no checksum)
Decoded from a live HCI snoop capture and webcam-verified. See docs/PROTOCOL.md.
"""
import struct

START = 0x55

# CAT/SUB constants
CAT_POWER, SUB_POWER = 0x01, 0x02
CAT_BRIGHT, SUB_BRIGHT = 0x03, 0x01
CAT_FX = 0x04
SUB_FX_SELECT, SUB_FX_SPEED = 0x01, 0x04
CAT_COLOR, SUB_COLOR = 0x07, 0x01
CAT_SYS = 0x0a

# Effect name (lowercase) -> id. Names mirror the app's Scene tab.
EFFECTS = {
    "auto": 0x00, "flash": 0x01, "rgbfade": 0x02, "rainbowfade": 0x03,
    "rgbjump": 0x04, "rainbowjump": 0x05, "breath": 0x06, "thunder": 0x07,
    "candle": 0x08, "ambulance": 0x09,
}
EFFECT_NAMES = {v: k for k, v in EFFECTS.items()}

# Brightness is a 16-bit LE value. Observed app values: ~0x0FFF at max. We map 0..100% -> 0..MAX.
BRIGHT_MAX = 0x0FFF  # 4095

# White presets (RGB) — the strip is RGB-only (no dedicated white channel) AND this unit has
# weak green + strong blue LEDs, so a naive ffffff reads pink/magenta. These presets are
# WHITE-BALANCE CALIBRATED: measured per-channel response (tools/calibrate_white.py, webcam,
# ambient-subtracted) was white-delta (R32,G14,B45) -> per-channel display gains
# ~(0.44, 1.00, 0.32). Standard 2700K/4500K/6500K targets are multiplied by those gains so the
# strip renders perceptually neutral. Re-run calibrate_white.py if you move/replace the strip.
WHITE_CAL_GAIN = (0.443, 1.0, 0.318)  # measured; 1.0 = green (the weak channel)


def _cal(target):
    return tuple(max(0, min(255, round(t * g))) for t, g in zip(target, WHITE_CAL_GAIN))


WHITE_PRESETS = {
    "warm": _cal((255, 180, 107)),     # ~ (113, 180, 34)
    "neutral": _cal((255, 255, 255)),  # ~ (113, 255, 81)
    "cool": _cal((201, 226, 255)),     # ~ (89, 226, 81)
}


def _clamp(v, lo, hi):
    return max(lo, min(hi, int(round(v))))


def power(on: bool) -> bytes:
    return bytes([START, CAT_POWER, SUB_POWER, 1 if on else 0])


def color(r: int, g: int, b: int) -> bytes:
    return bytes([START, CAT_COLOR, SUB_COLOR, _clamp(r, 0, 255), _clamp(g, 0, 255), _clamp(b, 0, 255)])


def color_hex(hexstr: str) -> bytes:
    h = hexstr.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        raise ValueError(f"bad hex color: {hexstr!r} (want RRGGBB or RGB)")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return color(r, g, b)


def brightness(pct: float) -> bytes:
    """pct in 0..100 -> 16-bit LE value (0..BRIGHT_MAX)."""
    val = _clamp(pct / 100.0 * BRIGHT_MAX, 0, BRIGHT_MAX)
    return bytes([START, CAT_BRIGHT, SUB_BRIGHT]) + struct.pack("<H", val)


def effect(name_or_id) -> bytes:
    eid = resolve_effect(name_or_id)
    return bytes([START, CAT_FX, SUB_FX_SELECT, eid])


def resolve_effect(name_or_id) -> int:
    if isinstance(name_or_id, int):
        eid = name_or_id
    elif isinstance(name_or_id, str) and name_or_id.strip().lower() in EFFECTS:
        eid = EFFECTS[name_or_id.strip().lower()]
    else:
        try:
            eid = int(str(name_or_id), 0)
        except ValueError:
            raise ValueError(f"unknown effect {name_or_id!r}; see list-effects")
    if eid not in EFFECT_NAMES:
        raise ValueError(f"effect id {eid} out of range 0..9")
    return eid


def speed(pct: float) -> bytes:
    """pct 0..100 -> 0x00..0xFF (0=slowest, 255=fastest)."""
    return bytes([START, CAT_FX, SUB_FX_SPEED, _clamp(pct / 100.0 * 255, 0, 255)])


def white(kind: str = "warm") -> bytes:
    kind = (kind or "warm").lower()
    if kind not in WHITE_PRESETS:
        raise ValueError(f"white kind must be one of {list(WHITE_PRESETS)}")
    return color(*WHITE_PRESETS[kind])


def time_sync(dt) -> bytes:
    """55 0a 01 <year LE16> MM DD HH MM SS DOW  (DOW: Mon=1..Sun=7). Optional."""
    dow = dt.isoweekday()
    return bytes([START, CAT_SYS, 0x01]) + struct.pack("<H", dt.year) + bytes(
        [dt.month, dt.day, dt.hour, dt.minute, dt.second, dow])


def describe(frame: bytes) -> str:
    return frame.hex()
