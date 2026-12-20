# Pico Windows volume mixer

## Display phase 4 — live mixer with OLED idle protection

Choose `DISPLAY = "oled"` or `DISPLAY = "eink"` in display_config.py.
Both panels can remain connected. The Pico initializes only the selected
driver. The OLED scans I2C0 on GP4/GP5 and supports rotation 0 or 180.
The Windows helper and USB protocol are identical for both displays.

For a board with phase 2 or 3 installed, quit Pico Mixer and disconnect
MicroPico. In the project folder with the virtual environment active, run

```powershell
mpremote cp ssd1306.py :ssd1306.py + cp epd.py :epd.py + cp display_config.py :display_config.py + cp mixer_demo.py :mixer_demo.py + cp mixer_pico.py :main.py
mpremote reset
Start-Process -FilePath .\dist\PicoMixer.exe -WindowStyle Hidden
```

After this install, changing displays requires only the config file.
Quit the tray app first. To turn off a lit OLED before switching away,
run the OLED sleep command in the standalone test section below. Edit
DISPLAY locally, then run

```powershell
mpremote cp display_config.py :display_config.py
mpremote reset
Start-Process -FilePath .\dist\PicoMixer.exe -WindowStyle Hidden
```

The OLED shows two 32-pixel rows with a selection stripe, icon, name,
percentage and bar. A boxed M marks mute. Hold and turn to scroll through
more channels. Updates begin immediately and send only changed pages.

### OLED idle protection

The OLED dims after 30 seconds and turns off after five minutes. Both
timers start with the last activity. The mixer keeps processing input
and Windows updates while the display is off.

Turn the knob, press the button or change a Windows volume or mute state
to restore normal contrast. The first turn or tap still performs its usual
action. Connecting or disconnecting the PC also wakes the display. Pings,
icon transfers and routine channel list updates do not restart the timers.

Edit these values in `display_config.py` and upload just that file as above.

| Setting | Default | Meaning |
|---|---:|---|
| `OLED_CONTRAST` | 127 | Normal SSD1306 contrast setting, from 0 to 255 |
| `OLED_DIM_PERCENT` | 15 | Percentage of normal contrast, rounded down |
| `OLED_DIM_MS` | 30000 | Milliseconds before dimming |
| `OLED_OFF_MS` | 300000 | Milliseconds before turning off |

The dimmed setting is 19 by default. Perceived brightness varies by panel.
To test, leave the mixer alone for 30 seconds, then turn one click and
check that the display brightens and the volume changes. Leave it alone
for five minutes, then change Windows master volume to check wake-up.

### E-ink update timing

The mixer starts a partial update as soon as the controller is ready.
Volume changes send only the affected digits and the strip between the
old and new bar ends, rounded to the SSD1680's byte boundaries. Selection
and mute have separate regions. The Pico continues to process input
while the panel is busy and draws the newest pending values next.
Landscape uses vertical bytes in the same 4736-byte framebuffer so the
Pico can rotate the image without reading each pixel individually.

In mixer_demo.py, `IDLE_MS` and `MIN_UPDATE_MS` both default to zero.
The panel's BUSY signal still limits the update rate. After five idle
seconds the controller sleeps, cleaning the screen first if at least
30 partial updates have accumulated.

To measure your panel, select e-ink and install the files above, then
quit the tray app. Set `EINK_TIMINGS = True` locally in mixer_demo.py
and run `mpremote run mixer_demo.py`. Turn the knob and read the timings
in microseconds. Wake is separate. Total includes drawing, rotation,
SPI writes, panel activation and the wait for BUSY to clear, plus loop
overhead. Press Ctrl+C, run `mpremote reset` and restart Pico Mixer.

## Display phase 2 — standalone SSD1306 test

This standalone test ignores the mixer display selection and uses only
I2C0, GP4 SDA and GP5 SCL. Quit Pico Mixer and disconnect MicroPico first.
Run in the project folder with the virtual environment active.

```powershell
mpremote connect list
mpremote exec "from machine import Pin,I2C; bus=I2C(0,sda=Pin(4),scl=Pin(5),freq=400000); print([hex(a) for a in bus.scan()])"
mpremote cp display_config.py :display_config.py + cp ssd1306.py :ssd1306.py
mpremote run oled_test.py
```

Expect 0x3c or 0x3d. If both respond, the driver uses 0x3c. The static
test runs from RAM. Check all four edges of the border, PICO MIXER, a
right-facing play symbol, SSD1306, the detected address and a 75% bar.
If upside down, change OLED_ROTATION to 180 in display_config.py, copy it
again and rerun the test. No PC helper or e-ink changes are required.

Turn the OLED off when done, then resume the configured mixer.

```powershell
mpremote exec "from ssd1306 import SSD1306; from display_config import OLED_I2C_HZ; SSD1306(frequency=OLED_I2C_HZ).sleep()"
mpremote reset
Start-Process -FilePath .\dist\PicoMixer.exe -WindowStyle Hidden
```

If it fails, check these in order and share the scan, traceback, panel
markings and a photo of the test image.

1. Check wiring, including power, ground and the SDA/SCL order.
2. Confirm the address. A response alone does not identify the controller.
3. Check whether the module actually uses an SH1106.
4. Retry with OLED_I2C_HZ = 100_000. Upload display_config.py again.
5. Scrambled eight-pixel bands suggest a page or framebuffer format issue.
6. A missing or shifted side of the border may indicate a two-column offset.

## Display phase 1 — e-ink mixer

Use `display_config.py` on the Pico. Keep `DISPLAY = "eink"` for this
phase. Explicit selection lets both panels remain wired without changing
the display on boot. The e-ink path never initializes I2C.
`EINK_LANDSCAPE = True` preserves four side-by-side channels. Set it
to `False` for portrait rows. `EINK_CHANNELS` accepts 3, 4 or 5.

For an existing multi-channel installation, quit the tray app and
disconnect MicroPico. Run these commands from the project folder with
only the intended Pico connected. The board's existing main.py stays in place.

```powershell
.\.venv\Scripts\mpremote.exe connect list
.\.venv\Scripts\mpremote.exe cp display_config.py :display_config.py + cp epd.py :epd.py + cp mixer_demo.py :mixer_demo.py
.\.venv\Scripts\mpremote.exe reset
Start-Process -FilePath .\dist\PicoMixer.exe -WindowStyle Hidden
```

Check the channel order and icons, turn to adjust, hold and turn to select,
then tap twice to mute and unmute. Check that the final value matches
Windows. Wait five seconds and turn again to test wake-up. The e-ink
image remains visible in deep sleep. Cleanup runs at idle after 30 partial
refreshes. The OLED should remain untouched.

The display interface exposes width, height, landscape, framebuffer,
fast_refresh, needs_idle_refresh, show(), sleep() and wake(). The e-ink
scheduler uses the cooperative step methods instead of blocking calls.

## Windows tray app

With the multi-channel Pico files installed, double-click
[PicoMixer.exe](dist/PicoMixer.exe) in your local build, or download the
executable from a release. Keep it in a writable folder. Windows users
running the packaged app do not need Python. Connect the Pico normally.
The app runs without a console and waits for the board when unplugged.

Click the teal sliders icon in the Windows notification area. It may be
under the hidden icons arrow.

- The first line shows the connection status. Reconnect closes and retries
  the USB link. Allow about ten seconds for a new handshake.
- Channels lists every application seen since launch, including hidden
  and closed applications. Device is always checked. Click an application
  to change its visibility without changing its audio. A checkmark means
  that the filter permits it. Only active sessions additionally hides idle
  channels. Checking an excluded app also adds it to an enabled whitelist.
- Open channels.json opens the filter file beside the executable. It is
  created on first launch. The executable in dist uses dist/channels.json.
  Source launchers use the file in the project root. To reuse a custom
  configuration, quit the app and copy the file beside the executable.
- Start with Windows is optional and initially off. Enabling it stores
  the current launcher path in the PicoMixer value of
  `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`. Disable it
  before moving the executable or deleting it.
- Open log opens `%LOCALAPPDATA%\PicoMixer\mixer.log`. Logs rotate at
  512 KiB with three backups. They can include process and output names.
- Quit releases the serial port. Use this before opening MicroPico,
  mpremote, the console bridge or an older launcher. For normal use, close
  those tools, reset the Pico if necessary and reopen PicoMixer.exe.

Only one current bridge or tray instance runs per login. Task Manager
may show two PicoMixer processes for one PyInstaller application.
The tray app uses the same Pico scripts as the console bridge.

### Build on Windows x64

Quit the running tray app. In the project folder, create the virtual
environment if missing, then install the build dependencies and package.

```powershell
uv venv --python 3.10
uv pip install -r requirements-build.txt
.\.venv\Scripts\python.exe -m unittest
.\build.ps1
```

Skip the first command when reusing an existing .venv. The build writes
dist/PicoMixer.exe and prints its SHA-256 checksum. It does not sign the
executable or upload anything. To run the tray app directly from source,
use `.\.venv\Scripts\pythonw.exe mixer_tray.py`.

### Publish a GitHub release

1. Review the tracked files and history for personal details before sharing.
   Create an empty GitHub repository if needed. Connect and push the tested
   branch using GitHub Desktop or the following Git commands. Skip remote
   creation if origin already exists. Replace OWNER and REPO first.

   ```powershell
   git remote add origin https://github.com/OWNER/REPO.git
   git push -u origin feature/windows-volume-sync
   ```

2. On GitHub, open Releases, then Draft a new release. Create an unused tag
   such as v0.1.0 and target the exact branch or commit used for the build.
3. Attach dist/PicoMixer.exe. Include its checksum, Windows x64 requirement
   and the Pico setup instructions below in the release notes. The source
   archive contains display_config.py, epd.py, ssd1306.py, mixer_demo.py and mixer_pico.py. Do not attach
   local settings, log files, backups or the virtual environment.
4. Review the draft, then select Publish release when ready.

See [GitHub's release guide](https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository).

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
Windows is authoritative. The e-ink panel can skip intermediate values
while you turn quickly.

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
board scripts using the commands below.

### One-time board install or update

For a compatible board
with working MicroPython, install the PC dependencies once and run the
following with only the intended board connected. Back up any existing
board main.py first. No UF2 flash is needed.

```powershell
uv pip install -r requirements.txt
.\.venv\Scripts\mpremote.exe connect list
.\.venv\Scripts\mpremote.exe cp display_config.py :display_config.py + cp epd.py :epd.py + cp ssd1306.py :ssd1306.py + cp mixer_demo.py :mixer_demo.py + cp mixer_pico.py :main.py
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
   should say `noise-mixeer not detected on pc` and show a QR code linking
   to [Noise Mixeer on GitHub](https://github.com/BasilFinn/noise-mixeer).
   Restart the helper or reconnect the Pico with the helper open.
   The channel list should replace the message and QR code automatically.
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
mpremote cp display_config.py :display_config.py
mpremote cp epd.py :epd.py
mpremote cp ssd1306.py :ssd1306.py
mpremote run mixer_demo.py
```

Use only the mixer Pico or add `connect COM4` after `mpremote` in both
commands if the mixer is listed on COM4. The demo runs in RAM and has
seven fake channels. It does not communicate with Windows audio.
Ctrl+C stops it. Run windows_mixer.py again to restore master control.

1. Device starts selected at 40%. Chrome, Spotify and muted Discord follow.
2. Turn a few clicks and check that only the Device percentage and bar change.
3. Hold and turn one click. Release and check that Chrome is selected
   without toggling mute. Tap to mute, then tap again to unmute.
4. Scroll past Discord to see the remaining channels. Wait five seconds
   and turn again to check wake-up. The panel cleans after 30 partial
   updates at the next idle period.
5. Landscape uses four columns and a thick line above the selection.
   In display_config.py, set EINK_LANDSCAPE to False for portrait rows.
   Change EINK_CHANNELS to 3 or 5 to adjust the number of visible channels.
   Re-upload display_config.py after changes. Set FAKE_CONNECTED to False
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
