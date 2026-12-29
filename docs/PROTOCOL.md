# L7161 protocol

Read from a capture of the vendor app's Bluetooth traffic, then checked on the strip.

## Transport

- Found by its advertised name, `L7161`. It does not advertise a service.
- Service `6e400001-b5a3-f393-e0a9-e50e24dcca9e` (Nordic UART).
- Commands go to `6e400002-b5a3-f393-e0a9-e50e24dcca9e`. The app uses writes with response; writes
  without response work too.
- No pairing and no authentication.

## Frames

`55 <category> <command> <data>`: no length, no checksum. Numbers are little-endian.

| Action | Frame | Notes |
|---|---|---|
| Power | `55 01 02 01` / `55 01 02 00` | on / off |
| Colour | `55 07 01 RR GG BB` | 8 bits per channel |
| Brightness | `55 03 01 <16 bits>` | 0 to 4095; the app stays between 620 and 3915 |
| Effect | `55 04 01 <id>` | 0 to 9, below |
| Effect speed | `55 04 04 <0..255>` | 255 is the fastest |
| Clock | `55 0a 01 <year 16 bits> MM DD HH MM SS <weekday>` | sent by the app when it connects; not needed |

Effects: 0 auto, 1 flash, 2 rgbfade, 3 rainbowfade, 4 rgbjump, 5 rainbowjump, 6 breath, 7 thunder,
8 candle, 9 ambulance.

Two more messages appear when the app connects (`55 0a 03`, timers, and `55 0a 04 ff`, unknown).
Colour, power and effects work without them.
