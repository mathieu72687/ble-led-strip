#!/usr/bin/env python3
"""Measure the strip's per-channel response with the webcam and compute a
white-balanced RGB so commanded "white" looks neutral on this specific strip
(which has weak green / strong blue LEDs).

Run from the repository root:  python3 -m tools.calibrate_white
Leaves the strip lit with the computed white so you can judge it by eye.
"""
import asyncio
import statistics
import sys

from ledctl import protocol as P
from ledctl.ble import Strip
from ledctl import verify as V


def avg_snaps(label, n=3):
    rs, gs, bs = [], [], []
    for i in range(n):
        _, (r, g, b), _ = V.snap(f"cal_{label}_{i}", warmup=1.0)
        rs.append(r); gs.append(g); bs.append(b)
    return (statistics.mean(rs), statistics.mean(gs), statistics.mean(bs))


async def main():
    async with Strip(timeout=15) as strip:
        print(f"connected: {strip.address_str}")
        await strip.write(P.power(True))
        await strip.write(P.brightness(100))

        # ambient (lights off) to subtract room light
        await strip.write(P.power(False))
        await asyncio.sleep(1.0)
        amb = avg_snaps("ambient")
        print(f"ambient        = {tuple(round(x) for x in amb)}")

        await strip.write(P.power(True))
        await strip.write(P.brightness(100))

        # full white response
        await strip.write(P.color(255, 255, 255))
        await asyncio.sleep(1.0)
        white = avg_snaps("white")
        # primaries (sanity)
        await strip.write(P.color(255, 0, 0)); await asyncio.sleep(0.8)
        red = avg_snaps("red")
        await strip.write(P.color(0, 255, 0)); await asyncio.sleep(0.8)
        green = avg_snaps("green")
        await strip.write(P.color(0, 0, 255)); await asyncio.sleep(0.8)
        blue = avg_snaps("blue")

        def sub(c):
            return tuple(max(0.0, c[i] - amb[i]) for i in range(3))

        wr, wg, wb = sub(white)
        print(f"white delta    = {(round(wr), round(wg), round(wb))}")
        print(f"red   delta    = {tuple(round(x) for x in sub(red))}")
        print(f"green delta    = {tuple(round(x) for x in sub(green))}")
        print(f"blue  delta    = {tuple(round(x) for x in sub(blue))}")

        strongest = max(wr, wg, wb)
        if strongest < 8:
            print("\n!! webcam can't see the strip clearly (deltas tiny).")
            print("   Point the Mac camera at the strip, or use a heuristic white.")
            heuristic = (200, 255, 110)
            await strip.write(P.color(*heuristic))
            print(f"   set heuristic white {bytes(heuristic).hex()} — judge by eye.")
            return

        # balance: drive each channel so camera-perceived white is neutral.
        # cam_c ~= gain_c * input ; pick target = dimmest channel's full output.
        vals = [wr, wg, wb]
        target = min(vals)
        corr = [int(round(255 * target / v)) if v > 0 else 255 for v in vals]
        corr = [max(0, min(255, c)) for c in corr]
        hexs = bytes(corr).hex()
        print(f"\nbalanced white = {tuple(corr)}  (#{hexs})")
        await strip.write(P.color(*corr))
        await asyncio.sleep(1.0)
        check = sub(avg_snaps("balanced"))
        print(f"balanced delta = {tuple(round(x) for x in check)}  (closer to equal = better)")
        print(f"\nRESULT_HEX={hexs}")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)
