# USB protocol v1

The [Windows bridge](../windows/mixer_bridge.py) and [Pico entry point](../firmware/main.py)
exchange printable ASCII lines with LF or CRLF endings. A key comes from
the normalized process name, with a stable digest for long or unsafe names.
The board accepts up to 256 channels. Names are limited to 10 ASCII
characters and clipped to the available width. Flags are 0 or 1.

| Sender | Line |
| --- | --- |
| Pico | `HELLO\|1` on startup and every two seconds while disconnected |
| Windows | `BEGIN\|count`, one `CH\|id\|name\|volume\|mute\|active` per channel, then `END` |
| Pico | `SET\|id\|volume\|seq` or `MUTE\|id\|flag\|seq` |
| Windows | `ACK\|id\|volume\|mute\|kind\|seq` for the applied SET or MUTE |
| Windows | `V\|id\|volume\|mute` for external changes |
| Windows | `ICON\|id\|hex` with 256 hex digits for a 32x32 MONO_HLSB tile, white = 1 |
| Both | Windows sends `PING` every 2.5 seconds, Pico replies `PONG` |

Only complete snapshots replace the list. Sequence numbers protect newer
local edits from delayed acknowledgments. The Pico coalesces changes into
at most one command per 65 ms. USB reads run on a Windows worker thread.
MicroPython uses select.poll and keeps Ctrl+C enabled for development.
The bridge never transmits control bytes. Unrecognized debug and REPL
lines are ignored. Debug printing is off by default in `firmware/main.py`.
The helper sends a tile once when an app appears and again after reconnect.
The board drops tiles when their channels disappear. Only visible channels
whose content changed need a redraw.
