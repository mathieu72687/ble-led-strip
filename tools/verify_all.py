#!/usr/bin/env python3
"""Regression harness: drive every ledctl command against the real strip and assert via
the webcam. Uses the actual ledctl package (ledctl) so it tests the shipped code path.

  python3 tools/verify_all.py
Force-stops the phone app first (frees the BLE link), restores warm white at the end.
"""
import asyncio
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from ledctl import protocol as P            # noqa: E402
from ledctl.ble import Strip                 # noqa: E402
from ledctl.verify import _avg_rgb as avg_rgb  # noqa: E402

CAP = os.path.join(ROOT, "captures")
os.makedirs(CAP, exist_ok=True)


def snap(label, warm=1.0):
    path = os.path.join(CAP, f"va_{label}.jpg")
    subprocess.run(["imagesnap", "-w", str(warm), path], capture_output=True)
    r, g, b = avg_rgb(path)
    return (round(r), round(g), round(b)), max((r, "R"), (g, "G"), (b, "B"))[1]


def lum(rgb):
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


RESULTS = []


def record(name, ok, detail=""):
    RESULTS.append((name, ok, detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name:22s} {detail}")


async def main():
    subprocess.run(["adb", "shell", "am", "force-stop", "com.lixing.hilighting"],
                   capture_output=True)
    time.sleep(1.5)

    async with Strip() as s:
        print(f"connected: {s.address_str}\n")

        async def w(frame):
            await s.write(frame)
            await asyncio.sleep(0.2)

        # --- power on + full brightness baseline ---
        await w(P.power(True)); await w(P.brightness(100)); await asyncio.sleep(0.5)

        # --- colors ---
        for name, hexc, exp in [("red", "ff0000", "R"), ("green", "00ff00", "G"),
                                 ("blue", "0000ff", "B")]:
            await w(P.color_hex(hexc)); await asyncio.sleep(0.7)
            rgb, dom = snap(f"color_{name}")
            record(f"color {name}", dom == exp, f"rgb={rgb} dom={dom} exp={exp}")

        # white warm/cool (just confirm bright + not strongly single-channel-wrong)
        await w(P.white("warm")); await asyncio.sleep(0.7)
        rgb, dom = snap("white_warm"); record("white warm", lum(rgb) > 8, f"rgb={rgb} lum={lum(rgb):.0f}")
        await w(P.white("cool")); await asyncio.sleep(0.7)
        rgb, dom = snap("white_cool"); record("white cool", lum(rgb) > 8, f"rgb={rgb} lum={lum(rgb):.0f}")

        # --- brightness sweep on red (pin encoding: luminance must be monotonic) ---
        await w(P.color_hex("ff0000")); await asyncio.sleep(0.3)
        lums = {}
        for pct in [100, 60, 25, 5]:
            await w(P.brightness(pct)); await asyncio.sleep(0.7)
            rgb, _ = snap(f"bright_{pct}")
            lums[pct] = lum(rgb)
        mono = lums[100] > lums[60] > lums[25] >= lums[5] - 1
        record("brightness monotonic", mono, " > ".join(f"{p}:{lums[p]:.0f}" for p in [100, 60, 25, 5]))
        await w(P.brightness(100)); await asyncio.sleep(0.4)

        # --- power off / on ---
        await w(P.color_hex("ffffff")); await w(P.brightness(100)); await asyncio.sleep(0.4)
        await w(P.power(False)); await asyncio.sleep(1.0)
        off_rgb, _ = snap("power_off")
        await w(P.power(True)); await asyncio.sleep(1.0)
        on_rgb, _ = snap("power_on")
        record("power off<on", lum(off_rgb) + 3 < lum(on_rgb),
               f"off_lum={lum(off_rgb):.0f} on_lum={lum(on_rgb):.0f}")

        # --- effects: set fast speed, confirm each animates (frame variance) ---
        await w(P.speed(100)); await asyncio.sleep(0.3)
        anim_pass = 0
        for eid in range(10):
            await w(P.effect(eid)); await asyncio.sleep(0.6)
            frames = []
            for i in range(3):
                rgb, _ = snap(f"fx_{eid}_{i}"); frames.append(rgb); await asyncio.sleep(0.7)
            var = sum(max(f[k] for f in frames) - min(f[k] for f in frames) for k in range(3))
            animating = var > 10
            anim_pass += animating
            print(f"      effect {eid} {P.EFFECT_NAMES[eid]:<12} var={var:<4} {'animating' if animating else 'subtle/steady'}")
        record("effects animate (>=7/10)", anim_pass >= 7, f"{anim_pass}/10 visibly animated")

        # --- speed: on a jump effect, slow vs fast should differ over a fixed window ---
        await w(P.effect("rgbjump")); await w(P.speed(100)); await asyncio.sleep(0.5)
        fast = []
        for i in range(4):
            rgb, _ = snap(f"spd_fast_{i}"); fast.append(rgb); await asyncio.sleep(0.4)
        fast_var = sum(max(f[k] for f in fast) - min(f[k] for f in fast) for k in range(3))
        await w(P.speed(0)); await asyncio.sleep(0.5)
        slow = []
        for i in range(4):
            rgb, _ = snap(f"spd_slow_{i}"); slow.append(rgb); await asyncio.sleep(0.4)
        slow_var = sum(max(f[k] for f in slow) - min(f[k] for f in slow) for k in range(3))
        record("speed fast>slow", fast_var >= slow_var, f"fast_var={fast_var} slow_var={slow_var}")

        # --- restore warm white, full brightness, solid ---
        await w(P.color(*P.WHITE_PRESETS["warm"])); await w(P.brightness(100))
        print("\n(restored warm white, full brightness)")

    npass = sum(1 for _, ok, _ in RESULTS if ok)
    print(f"\n==== {npass}/{len(RESULTS)} checks PASS ====")
    for name, ok, _ in RESULTS:
        print(f"  {'✅' if ok else '❌'} {name}")
    return 0 if npass == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
