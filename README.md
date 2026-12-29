<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/hero-dark.svg">
  <img src="docs/img/hero-light.svg" width="100%" alt="ledctl. The command 'ledctl color ff0000' becomes the bytes 55 07 01 ff 00 00. They cross the air over Bluetooth and the LED strip turns red. Then 00ff88, then 0000ff.">
</picture>

# ledctl: a Bluetooth LED strip without its phone app

A 10 m RGB strip (controller `L7161`) could only be controlled from its vendor's phone app.
`ledctl` replaces that app with a small Python command-line tool that speaks the strip's own
Bluetooth LE protocol, worked out from a capture of the real traffic.

<sub>In the picture, the line is the frame itself: its 48 bits, lowest bit of each byte first, without
the Bluetooth packaging around them. The strip takes the colour the frame asks for.</sub>

## Proof

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/proof-dark.svg">
  <img src="docs/img/proof-light.svg" width="100%" alt="9 checks out of 9 on the real strip, June 2026: red, green, blue, warm white, cool white, brightness, power, effects, speed.">
</picture>

- **On the real strip:** [`tools/verify_all.py`](tools/verify_all.py) sends each kind of command, takes
  webcam pictures and compares the average colour or brightness with what was asked. Last full run,
  June 2026: 9 checks out of 9.
- **Without the strip:** [`tests/`](tests) compares the frames, byte for byte, with the captured ones,
  and runs the log decoder on a log built by the test.

**Stack:** Python · [`bleak`](https://github.com/hbldh/bleak) for Bluetooth LE · `pytest` on GitHub
Actions · Pillow and `imagesnap` for the webcam check

<details>
<summary>What each of the nine checks asks</summary>

| Check | Passes when |
|---|---|
| red, green, blue | the asked channel is the strongest one in the picture |
| warm white, cool white | the picture is lit (the shade is not judged) |
| brightness | the picture gets darker from 100 to 60 to 25 %, and 5 % is no brighter than 25 % (1 level of tolerance) |
| power | "off" is darker than "on" |
| effects | at least 7 of the 10 effects visibly change between pictures |
| speed | a jump effect changes at least as much at full speed as at the slowest |

</details>

## How it was cracked

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/story-dark.svg">
  <img src="docs/img/story-light.svg" width="100%" alt="Five steps. Capture: the phone logs every write. Decode: one frame for each known action. Wrong device: right bytes, but a louder gadget refused them all. Right device: look for the name L7161, then the characteristic 6e400002, then write. Check: send, take a picture, compare.">
</picture>

1. **Capture.** Android can log its Bluetooth traffic. The vendor app was driven through a fixed
   list of actions (red, green, power off...) while the phone recorded.
2. **Decode.** [`tools/snoop_decode.py`](tools/snoop_decode.py) reads that log (btsnoop), rebuilds the
   L2CAP packets and lists every ATT write, so each action lines up with its bytes.
3. **Replay, to the wrong device.** The same bytes are written from a computer with `bleak`. The first
   attempt wrote correct bytes to the wrong device: another gadget nearby had a stronger signal, and
   it refused every write.
4. **Replay, to the right one.** The strip announces only its name, not its service, so `ledctl` now
   looks for the name and then checks that the expected characteristic exists before writing.
5. **Check with a camera.** The webcam has the last word, with the nine checks above.

## Anatomy of a frame

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/frame-dark.svg">
  <img src="docs/img/frame-light.svg" width="100%" alt="Four frames split into start, category, command and data. Colour: 55, 07, 01, ff 00 00. Power on: 55, 01, 02, 01. Brightness 40 %: 55, 03, 01, 66 06. Effect rainbowjump: 55, 04, 01, 05.">
</picture>

The frames are short: `55 <category> <command> <data>`. The full table is in
[`docs/PROTOCOL.md`](docs/PROTOCOL.md).

## Try it

No strip needed: `--dry-run` prints the bytes and sends nothing.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/terminal-dark.svg">
  <img src="docs/img/terminal-light.svg" width="100%" alt="Terminal. ledctl color ff0000 --dry-run prints 550701ff0000. brightness 40 prints 5503016606. effect rainbowjump prints 55040105. effect disco is refused: unknown effect. off prints 55010200.">
</picture>

```bash
pip install -e ".[verify]"
ledctl on
ledctl color ff0000
ledctl brightness 40
ledctl effect rainbowjump
ledctl color ff0000 --dry-run     # prints 550701ff0000, sends nothing
```

Tests: `pip install -e ".[test]" && pytest`

## Code

| Path | Role |
|---|---|
| `ledctl/protocol.py` | builds the frames; no Bluetooth, so it is easy to test |
| `ledctl/ble.py` | finds the strip, connects, spaces the writes by 150 ms, reconnects once if the link drops |
| `ledctl/verify.py` | webcam check behind `--verify` (macOS, needs `imagesnap`) |
| `tools/` | log decoder, full check on the real strip, white calibration |
| `tests/` | frames against the captured bytes, and the decoder on a log built by the test |

## Limits

- One Bluetooth connection at a time: close the phone app first.
- The strip has no white LEDs. White is a mix, calibrated with a webcam for this strip only.
- The camera check sees the main colour, not the exact shade.
- Tested with one strip, from macOS.

Personal project, on my own hardware. MIT licence.
