"""ledctl — control the L7161 BLE LED strip from the command line.

Examples:
  ledctl scan
  ledctl on
  ledctl color ff0000           # red
  ledctl color "#00ff88"
  ledctl brightness 40
  ledctl white warm
  ledctl effect rainbowjump
  ledctl effect 4               # by id
  ledctl speed 80
  ledctl list-effects
  ledctl off
Global flags: --dry-run (print frames, no BLE), --verify (webcam check after),
  --name NAME, --address ADDR, --no-response, --timeout SECS.
"""
import argparse
import asyncio
import sys

from . import protocol as P
from . import device as D
from .ble import Strip, StripNotFound


def build_parser():
    # Global options live on a parent parser inherited by every subcommand, so they work
    # in the natural position AFTER the command (e.g. `ledctl color ff0000 --verify`).
    # default=SUPPRESS so a flag given before the subcommand isn't reset by the subparser's
    # copy; real defaults are applied post-parse (see DEFAULTS / main).
    S = argparse.SUPPRESS
    g = argparse.ArgumentParser(add_help=False)
    g.add_argument("--name", default=S, help=f"advertised device name (default {D.DEVICE_NAME})")
    g.add_argument("--address", default=S, help="BLE address/UUID to force (skip name scan)")
    g.add_argument("--timeout", type=float, default=S, help="scan/connect timeout seconds (default 12)")
    g.add_argument("--no-response", action="store_true", default=S, help="use write-without-response")
    g.add_argument("--dry-run", action="store_true", default=S, help="print frames, do not connect")
    g.add_argument("--verify", action="store_true", default=S, help="webcam-verify after the command")

    p = argparse.ArgumentParser(prog="ledctl", parents=[g],
                                description="Control the L7161 BLE LED strip.")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, **kw):
        return sub.add_parser(name, parents=[g], **kw)

    add("scan", help="list matching strips")
    add("on", help="power on")
    add("off", help="power off")
    c = add("color", help="set static color"); c.add_argument("hex", help="RRGGBB or #RGB")
    b = add("brightness", help="set brightness 0-100"); b.add_argument("pct", type=float)
    w = add("white", help="warm|neutral|cool white")
    w.add_argument("kind", nargs="?", default="warm", choices=list(P.WHITE_PRESETS))
    e = add("effect", help="select effect by name or id"); e.add_argument("which")
    s = add("speed", help="effect speed 0-100"); s.add_argument("pct", type=float)
    add("list-effects", help="print effect table")
    add("status", help="connect and report device info")
    return p


def cmd_frames(args):
    """Return (list_of_frames, verify_kind, verify_arg). verify_kind in
    {None,'color','power_on','power_off','effect','brightness'}."""
    c = args.cmd
    if c == "on":
        return [P.power(True)], "power_on", None
    if c == "off":
        return [P.power(False)], "power_off", None
    if c == "color":
        f = P.color_hex(args.hex)
        return [f], "color", tuple(f[3:6])
    if c == "white":
        rgb = P.WHITE_PRESETS[args.kind]
        return [P.color(*rgb)], "color", rgb
    if c == "brightness":
        return [P.brightness(args.pct)], "brightness", args.pct
    if c == "effect":
        return [P.effect(args.which)], "effect", P.resolve_effect(args.which)
    if c == "speed":
        return [P.speed(args.pct)], None, None
    return [], None, None


async def do_verify(kind, arg):
    try:
        from . import verify as V
    except Exception as e:
        print(f"  (verify unavailable: {e})")
        return
    if kind == "color":
        ok, rgb, dom, exp = V.check_color("color", *arg)
        print(f"  verify: webcam rgb={rgb} dom={dom} exp={exp} -> {'PASS' if ok else 'FAIL'}")
    elif kind == "power_off":
        _, rgb, _ = V.snap("power_off")
        lum = V.luminance(rgb)
        print(f"  verify: luminance={lum:.1f} (expect low) rgb={rgb}")
    elif kind == "power_on":
        _, rgb, _ = V.snap("power_on")
        print(f"  verify: luminance={V.luminance(rgb):.1f} rgb={rgb}")
    elif kind == "brightness":
        _, rgb, _ = V.snap("brightness")
        print(f"  verify: luminance={V.luminance(rgb):.1f} rgb={rgb} (brightness={arg})")
    elif kind == "effect":
        import time
        frames = []
        for i in range(3):
            _, rgb, _ = V.snap(f"effect_{i}")
            frames.append(rgb)
            time.sleep(1.0)
        var = sum(max(f[k] for f in frames) - min(f[k] for f in frames) for k in range(3))
        print(f"  verify: frames={frames} variance={var} -> {'animating' if var > 12 else 'static/steady'}")


async def run(args):
    if args.cmd == "list-effects":
        print("id  name         group")
        groups = {0: "Common", 1: "Common", 6: "Common", 7: "Common", 8: "Common", 9: "Common",
                  2: "Fade", 3: "Fade", 4: "Jump", 5: "Jump"}
        for eid in range(10):
            print(f"{eid:>2}  {P.EFFECT_NAMES[eid]:<12} {groups.get(eid,'')}")
        return 0

    if args.cmd == "scan":
        from bleak import BleakScanner
        print(f"scanning {args.timeout:.0f}s for {args.name or D.DEVICE_NAME!r} / NUS {D.NUS_SERVICE} ...")
        devs = await BleakScanner.discover(timeout=args.timeout, return_adv=True)
        found = 0
        for addr, (d, adv) in devs.items():
            nm = d.name or adv.local_name or ""
            us = [u.lower() for u in (adv.service_uuids or [])]
            if nm == (args.name or D.DEVICE_NAME) or D.NUS_SERVICE in us:
                print(f"  {addr}  name={nm!r}  rssi={adv.rssi}  services={adv.service_uuids}")
                found += 1
        print(f"{found} candidate strip(s)")
        return 0

    frames, vkind, varg = cmd_frames(args)

    if args.cmd == "status":
        if args.dry_run:
            print("status: --dry-run (no connect)"); return 0
        async with Strip(args.name, args.address, timeout=args.timeout) as strip:
            print(f"connected: {strip.address_str}")
            print(f"control char: {D.NUS_RX}")
            for s in strip.client.services:
                print(f"  [service] {s.uuid}")
                for ch in s.characteristics:
                    print(f"     {ch.uuid} props={','.join(ch.properties)}")
        return 0

    # dry-run: just print frames
    if args.dry_run:
        for f in frames:
            print(P.describe(f))
        return 0

    if not frames:
        print("nothing to do"); return 0

    async with Strip(args.name, args.address, timeout=args.timeout,
                     with_response=not args.no_response) as strip:
        print(f"connected: {strip.address_str}")
        for f in frames:
            await strip.write(f)
            print(f"  wrote {P.describe(f)}")
        if args.verify and vkind:
            await do_verify(vkind, varg)
    return 0


DEFAULTS = {"name": None, "address": None, "timeout": 12.0,
            "no_response": False, "dry_run": False, "verify": False}


def main(argv=None):
    args = build_parser().parse_args(argv)
    for k, v in DEFAULTS.items():           # fill SUPPRESS-omitted globals
        if not hasattr(args, k):
            setattr(args, k, v)
    try:
        return asyncio.run(run(args)) or 0
    except StripNotFound as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
