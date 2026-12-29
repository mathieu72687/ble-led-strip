# ledctl

A command-line tool that controls a 10 m RGB LED strip over Bluetooth, from a computer. It replaces the phone app the strip is
sold with.

<picture>
  <source media="(prefers-reduced-motion: reduce) and (prefers-color-scheme: dark)" srcset="docs/img/device-dark-still.webp">
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/img/device-light-still.webp">
  <source type="image/avif" media="(prefers-color-scheme: dark)" srcset="docs/img/device-dark.avif">
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/device-dark.webp">
  <source type="image/avif" srcset="docs/img/device-light.avif">
  <img src="docs/img/device-light.webp" width="100%" alt="3D animation of a desk. An LED strip runs around the wall above it, wired to a small Bluetooth controller box. A laptop types four ledctl commands, and the bytes of each one fly to the box: color ff0000 makes the strip red, brightness 40 dims it, effect rainbowjump makes it jump from colour to colour, brightness 100 makes it bright again.">
</picture>

<sub>A drawing, not to scale. The bytes are the real ones; the terminal text is shortened and the order of the rainbow colours is
a guess.</sub>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/stack-dark.svg">
  <img src="docs/img/stack-light.svg" width="100%" alt="Main tools: Bluetooth LE, Python, Android, macOS">
</picture>

The strip is driven by a small controller box that shows up in a Bluetooth scan as `L7161`. The vendor's app was the only way to
control it, so I recorded what the app sends to the box, worked out the messages, and wrote `ledctl` to send the same ones.

## What the app says to the strip

Android can keep a log of its Bluetooth traffic. With the log on, the app went through a fixed list of actions: red, green, power
off and so on. [`tools/snoop_decode.py`](tools/snoop_decode.py) then pulls every write out of that log, so each action can be
matched with its bytes. They turned out to be short:

```text
ledctl on                    55 01 02 01
ledctl color ff0000          55 07 01 ff 00 00     red, green, blue
ledctl brightness 40         55 03 01 66 06        0x0666 is 40 % of 4095, low byte first
ledctl effect rainbowjump    55 04 01 05           effect number 5 of 0 to 9
```

Every message starts with `55`, then a category, a command and the data. There is no checksum, no pairing and no password. The
other messages are in [`docs/PROTOCOL.md`](docs/PROTOCOL.md).

My first try from the computer failed even though the bytes were right. I was writing to another gadget nearby, which had a stronger
signal and refused everything. The strip only announces its name, so `ledctl` now looks for that name, connects, and checks that
the box has the expected Bluetooth characteristic before it writes.

## Try it

You can see the bytes without owning a strip. `--dry-run` prints them and sends nothing:

```sh
pip install -e ".[verify,test]"
ledctl color ff0000 --dry-run     # 550701ff0000
ledctl list-effects
pytest
```

With the strip plugged in, close the phone app first, because the box accepts one connection at a time. Then:

```sh
ledctl on
ledctl color 00ff88
ledctl white warm
ledctl effect candle
ledctl off
```

## Checking the colours with a webcam

A write that goes through doesn't prove that the light changed. [`tools/verify_all.py`](tools/verify_all.py) sends the commands to
the real strip, takes webcam pictures and compares their average colour or brightness with what was asked. It makes nine checks:
red, green, blue, warm white, cool white, brightness, power, effects and speed. In the last full run, in June 2026, all nine passed.

The checks are fairly loose. For red, the red channel has to be the strongest one in the picture. For the two whites, the strip only
has to be lit. For the effects, at least 7 of the 10 must visibly change between pictures.

The tests in [`tests/`](tests) need no hardware. They compare the messages with the captured ones, and run the decoder on a small
log made for the test.

## Limits

- I have only tried it with one strip, from macOS. The webcam checks need macOS and `imagesnap`, and
  the full run also uses `adb` to close the app on the phone.
- The strip has no white LEDs, so white is a mix of the three colours. Plain `ffffff` looks pink on mine. The presets were balanced
  with a webcam for this strip, and yours may need [`tools/calibrate_white.py`](tools/calibrate_white.py).
- The capture itself isn't published, only what I read from it.

MIT licence.
