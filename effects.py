"""
N-Glow7 - effect maths.

The keyboard is single-zone: every key shares one colour and one brightness at
any instant, so an "effect" is a function of time that returns exactly one RGB
value.  The on-screen preview runs the very same formulas in JavaScript, which
is why the preview always matches what the keys will actually do.
"""

from __future__ import annotations

import colorsys
import math

NATIVE_MODES = {"firmware-breath": 0x30, "firmware-cycle": 0x90, "firmware-strobe": 0xA0}

EFFECTS = (
    "static", "breathing", "pulse", "strobe", "spectrum",
    "wave", "sparkle", "comet", "aurora", "off",
)


def hex_rgb(value: str) -> tuple[int, int, int]:
    s = (value or "#ffffff").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    try:
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    except (ValueError, IndexError):
        return 255, 255, 255


def rgb_hsv(r: int, g: int, b: int) -> tuple[float, float, float]:
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    return h * 360.0, s, v


def hsv_rgb(h: float, s: float, v: float) -> tuple[int, int, int]:
    r, g, b = colorsys.hsv_to_rgb((h % 360.0) / 360.0, max(0.0, min(1.0, s)), max(0.0, min(1.0, v)))
    return round(r * 255), round(g * 255), round(b * 255)


def _rnd(seed: int) -> float:
    x = (seed * 2654435761) & 0xFFFFFFFF
    x ^= x >> 13
    x = (x * 1274126177) & 0xFFFFFFFF
    return ((x ^ (x >> 16)) & 0xFFFFFF) / float(0xFFFFFF)


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else hi if v > hi else v


def frame_at(state: dict, t: float) -> dict:
    """Return {'mode': 'off'|'sw'|'native', 'rgb': (r,g,b), 'level': 0..1}."""
    effect = str(state.get("effect", "static"))
    if effect == "off" or not state.get("on", True):
        return {"mode": "off", "rgb": (0, 0, 0), "level": 0.0}

    speed = _clamp(float(state.get("speed", 1.0) or 1.0), 0.15, 4.0)
    master = _clamp(float(state.get("brightness", 100)) / 100.0)
    depth = _clamp(float(state.get("intensity", 100)) / 100.0)
    base = hex_rgb(str(state.get("color", "#00e5ff")))
    h0, s0, _v0 = rgb_hsv(*base)

    if effect in NATIVE_MODES:
        return {"mode": "native", "rgb": base, "level": 1.0, "native": NATIVE_MODES[effect]}

    rgb = base
    level = 1.0

    if effect == "breathing":
        period = 3.6 / speed
        level = 0.14 + 0.86 * (0.5 - 0.5 * math.cos(2 * math.pi * (t / period)))
    elif effect == "pulse":
        period = 1.05 / speed
        p = (t / period) % 1.0

        def beat(center: float, width: float) -> float:
            d = abs(((p - center + 0.5) % 1.0) - 0.5)
            return math.exp(-(d * d) / (2 * width * width))

        level = 0.10 + 0.90 * min(1.0, beat(0.04, 0.035) + 0.62 * beat(0.22, 0.045))
    elif effect == "strobe":
        period = 0.62 / speed
        level = 1.0 if (t / period) % 1.0 < 0.5 else 0.02
    elif effect == "spectrum":
        rgb = hsv_rgb(h0 + t * 70.0 * speed, max(0.85, s0), 1.0)
    elif effect == "wave":
        rgb = hsv_rgb(h0 + t * 46.0 * speed, 1.0, 1.0)
        level = 0.55 + 0.45 * math.sin(2 * math.pi * (t / (2.4 / speed)))
    elif effect == "sparkle":
        slot = int(t * 9.0 * speed)
        r = _rnd(slot)
        level = (0.18 + 0.82 * r * r) * (0.35 + 0.65 * depth)
        rgb = hsv_rgb(h0 + (r - 0.5) * 18.0, max(0.6, s0), 1.0)
    elif effect == "comet":
        period = 2.6 / speed
        band = ((t / period) % 1.3) - 0.15
        level = 0.10 + 0.90 * math.exp(-((0.5 - band) ** 2) / 0.02)
    elif effect == "aurora":
        rgb = hsv_rgb(h0 + 30.0 * math.sin(2 * math.pi * t / (12.0 / speed)), max(0.55, s0), 1.0)
        level = 0.62 + 0.30 * math.sin(2 * math.pi * t / (7.0 / speed) + 1.3)
    elif effect == "static":
        level = 1.0

    level = _clamp(level) * master
    # Low levels should dip towards black rather than a washed-out grey.
    return {"mode": "sw", "rgb": tuple(int(round(c * level)) for c in rgb), "level": level}


def perceived(state: dict, t: float) -> tuple[int, int, int]:
    f = frame_at(state, t)
    return f["rgb"] if f["mode"] != "off" else (0, 0, 0)
