"""Device profile for the L7161 BLE LED strip.

Resolve the device by ADVERTISED NAME — the strip advertises only its name ("L7161")
and exposes a Nordic-UART-style service for control. Its address is not used: macOS replaces it
with a per-computer UUID, and it may change.
"""

# Advertised device name (primary discovery key). Override with --name.
DEVICE_NAME = "L7161"

# Nordic UART Service (NUS) — the control transport.
NUS_SERVICE = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
NUS_RX = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"   # write / write-without-response (commands)
NUS_TX = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"   # notify (status; not required for control)

# The strip supports write-with-response on the RX char (what the app uses). Write-without-
# response also works; with-response is more reliable for confirming delivery.
WRITE_WITH_RESPONSE = True
