# Pico Windows volume mixer

## Phase 3 multi-channel mixer

Connect the Pico normally. From PowerShell in this folder, start the
Windows console helper. It owns the serial port until Ctrl+C.

```powershell
.\.venv\Scripts\python.exe mixer_bridge.py
```

The helper finds a single RP2 USB serial device (2E8A:0005) automatically.
It waits for the mixer greeting before sending anything. The Pico shows
Device first, then apps allowed by channels.json. Turn for volume, hold and
turn to select, and tap to mute or unmute. The percentage is retained when
muted. Sessions grouped under one process all receive the same adjustment.
Windows is authoritative. The e-ink panel waits for 400 ms of knob inactivity.

### Application icons

The Windows helper extracts each visible application's executable icon in a
background thread. For Store apps without an executable icon, it also checks
the package manifest for a logo. Pillow converts it to a dithered,
monochrome 32x32 tile.
Device and System sounds use the speaker symbol. Apps also use the speaker if
Windows denies access, there is no usable icon, or a tile is still loading.
The standalone demo still uses simulated channels and speaker symbols.

The helper caches 128-byte tiles in memory and under
`%LOCALAPPDATA%\PicoMixer\icons`. Cache keys include the executable path,
size and modification time. The helper imports Pillow on a cache miss.
To regenerate all tiles, stop the helper, clear that icon directory and
restart the helper. No image files are stored on the Pico's flash.

For a second PC or an older installation, update the dependencies and
both board scripts using the commands below. The display driver is unchanged.

### One-time board install or update

The first mixer Pico already has these files. For another compatible board
with working MicroPython, install the PC dependencies once and run the
following with only the intended board connected. Back up any existing
board main.py first. No UF2 flash is needed.

```powershell
uv pip install -r requirements.txt
.\.venv\Scripts\mpremote.exe connect list
.\.venv\Scripts\mpremote.exe cp epd.py :epd.py + cp mixer_demo.py :mixer_demo.py + cp mixer_pico.py :main.py
.\.venv\Scripts\mpremote.exe reset
```

The local main.py belongs to the original single-volume experiment.
**mixer_pico.py** is installed as the board's **main.py** for phase 3.
The board imports mixer_demo.py for the UI, controls and display scheduler.
Running mixer_demo.py directly still starts the standalone simulated demo.

### Hardware checks and development

1. Turn on Device and watch the Windows slider. Hold and turn to select
   an application, tap twice and check only that application toggles mute.
2. Change the application volume from Windows. Open another audio app
   and check that the selection stays put as the list updates.
3. Stop the bridge. After about 6.5 seconds plus panel latency, the display
   should say No PC connected. Restart the helper or unplug and reconnect
   the Pico with the helper open. The list should return automatically.
4. To edit with MicroPico, stop the bridge first. Disconnect MicroPico
   before using mpremote or starting the bridge again. If development
   interrupted the running script, reset the Pico to restart main.py.

If a test fails, report the following in order.

- Port and board ID from mpremote connect list. Disconnect other RP2 boards.
- Any access denied message. Close other serial clients, including the old
  windows_mixer.py launcher. The phase 2 audio monitor does not open USB.
- The last console lines. Repeated HELLO timeouts suggest a missing or
  mismatched startup file. Reinstall the matching set above.
- A photo if Windows responds but the panel shows artifacts.
- Raw motion per click or direction if the encoder skips. Check
  COUNTS_PER_DETENT and DIRECTION in mixer_demo.py.

### USB protocol v1

Printable ASCII lines with LF endings. CRLF is accepted. A key comes from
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
lines are ignored. Debug printing is off by default in mixer_pico.py.
The helper sends a tile once when an app appears and again after reconnect.
The board drops tiles when their channels disappear. Only visible channels
whose content changed need a redraw.

## Original master-only launcher

Connect the mixer Pico normally. Close MicroPico and other serial sessions
before starting the bridge. In PowerShell from this folder, install the
desktop dependencies once and run the launcher.

```powershell
uv pip install -r requirements.txt
.\.venv\Scripts\python.exe windows_mixer.py
```

The launcher selects the board by USB serial number (PICO_ID), loads
epd.py and main.py into RAM, and follows the default Windows playback
device. Keep the terminal open. Ctrl+C releases the port. Restart the
launcher after reconnecting the Pico or editing the firmware files.

- Turn to adjust master volume in percentage points.
- Press to toggle mute. The bar retains the volume to resume at.
- While muted the knob changes the stored level without requesting unmute.
- Windows volume changes also update the screen. The panel sleeps after
  five idle seconds. A pending cleanup runs before sleep after 30 partials.

To run independently of Windows audio, stop the launcher and use
`mpremote cp epd.py :epd.py` followed by `mpremote run main.py`.
Standalone mode starts at zero and pressing resets the value to zero.

## Phase 1 hardware test

Stop windows_mixer.py with Ctrl+C and disconnect MicroPico. Use the
project terminal with the virtual environment active.

```powershell
mpremote connect list
mpremote cp epd.py :epd.py
mpremote run mixer_demo.py
```

Use only the mixer Pico or add `connect COM4` after `mpremote` in both
commands if the mixer is listed on COM4. The demo runs in RAM and has
seven fake channels. It does not communicate with Windows audio.
Ctrl+C stops it. Run windows_mixer.py again to restore master control.

1. Device starts selected at 40%. Chrome, Spotify and muted Discord follow.
2. Turn a few clicks, pause 400 ms and check that only Device updates.
3. Hold and turn one click. Release and check that Chrome is selected
   without toggling mute. Tap to mute, then tap again to unmute.
4. Scroll past Discord to see the remaining channels. Wait five seconds
   and turn again to check wake-up. The panel cleans after 30 partial
   updates at the next idle period.
5. Landscape uses four columns and a thick line above the selection.
   Set HORIZONTAL to False for portrait rows. Change ROWS to 3 or 5
   to adjust the number of visible channels. Set FAKE_CONNECTED to False
   to preview the disconnected screen. Rerun the demo after edits.

## Phase 2 Windows session monitor

Run from the project folder in PowerShell. The Pico can stay disconnected.

```powershell
.\.venv\Scripts\python.exe channel_monitor.py
```

The console lists the default multimedia playback device and its visible
sessions. Each line includes a percentage, mute state, activity and the
process key in brackets. Windows reports whether a stream is active even
if it is playing silence. Duplicate processes share a line with a count.
The first active session supplies the percentage, or the first session
if all are idle. A channel shows muted when all its sessions are muted.

1. Change a volume slider in the Windows volume mixer. Look for a Changed
   line. The monitor reads audio settings and never writes them.
2. Start playback in a different app. New sessions arrive through Windows
   notifications. List updates wait 1.25 seconds for changes to settle.
   Stopped sessions may remain idle until Windows expires them.
3. Edit channels.json and save. The monitor checks the file every two
   seconds. A malformed file leaves the last valid settings in effect.
4. Change your default playback output to test device switching. Press
   Ctrl+C to stop the monitor.

Filter names are case-insensitive. Both chrome and chrome.exe work.
Device always appears first. The remaining settings apply to apps only.

| Setting | Behavior |
| --- | --- |
| hidden | Exclude these names. Remove system to show System sounds. |
| whitelist | null allows all apps. An array allows only listed apps. Hidden takes precedence. |
| only_active | true excludes idle channels. |
| order | Pinned names first, followed by remaining apps in discovery order. |

If a channel is missing, confirm the application uses the default playback
output, start playback, and check the filters. Report the process name,
output device, channels.json settings and any console errors.
