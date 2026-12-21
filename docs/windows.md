# Windows companion

Start with the [setup guide](../README.md#quick-start). Run all commands from the repository root in the activated virtual environment.

## Tray app

Run `.\.venv\Scripts\pythonw.exe windows\mixer_tray.py` from source or double-click `dist\NoiseMixeer.exe` after building. The packaged app works without Python. Keep it in a writable folder. The app waits for the Pico and reconnects when you plug it back in.

**Upgrading from v0.1.0**

If you enabled **Start with Windows**, turn it off in the old tray app before quitting it. Save `NoiseMixeer.exe` alongside your existing `channels.json` to keep your channel settings. Launch the new app and re-enable **Start with Windows** if needed.

Click the teal sliders icon in the Windows notification area. It may be
under the hidden icons arrow.

- The first line shows the connection status. Reconnect closes and retries
  the USB link. Allow about ten seconds for a new handshake.
- Channels lists every application seen since launch, including hidden
  and closed applications. Device is always checked. Click an application
  to change its visibility without changing its audio. A checkmark means
  that the filter permits it. Only active sessions additionally hides idle
  channels. Checking an excluded app also adds it to an enabled whitelist.
- **Open channels.json** opens the active filter file. The packaged app
  creates it beside the executable on first launch. Source launchers use
  `windows/channels.json`. To reuse a custom configuration, quit the app
  and copy the file beside the executable.
- Start with Windows is optional and initially off. Enabling it stores
  the current launcher path in the NoiseMixeer value of
  `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`. Disable it
  before moving the executable or deleting it.
- Open log opens `%LOCALAPPDATA%\NoiseMixeer\mixer.log`. Logs rotate at
  512 KiB with three backups. Routine tray messages omit app and audio device
  names. Review older logs and error details for personal information before sharing.
- Quit releases the serial port. Use this before opening MicroPico,
  mpremote, the console bridge or an older launcher. For normal use, close
  those tools, reset the Pico if necessary and reopen NoiseMixeer.exe.

Only one bridge or tray instance runs per login. Task Manager
may show two NoiseMixeer processes for one PyInstaller application.
The tray app uses the same Pico scripts as the console bridge.

## Channel settings

Edit [windows/channels.json](../windows/channels.json) for the source app or open the file through the tray menu for the running app.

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

## Console bridge

Quit the tray app first. Press Ctrl+C to release the USB port.

```powershell
python windows/mixer_bridge.py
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
`%LOCALAPPDATA%\NoiseMixeer\icons`. Cache keys include the executable path,
size and modification time. The helper imports Pillow on a cache miss.
To regenerate all tiles, stop the helper, clear that icon directory and
restart the helper. No image files are stored on the Pico's flash.

## Read-only session monitor

Run `python windows/channel_monitor.py` to inspect Windows audio sessions. This doesn't open the Pico serial port.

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
3. Edit `windows/channels.json` and save. The monitor checks the file every two
   seconds. A malformed file leaves the last valid settings in effect.
4. Change your default playback output to test device switching. Press
   Ctrl+C to stop the monitor.

## Troubleshooting

1. Select Device, turn the knob and watch the Windows slider. Hold and turn to select
   an application, tap twice and check only that application toggles mute.
2. Change the application volume from Windows. Open another audio app
   and check that the selection stays put as the list updates.
3. Stop the bridge. After about 6.5 seconds plus panel latency, the display
   should say `noise-mixeer host not detected` and show a QR code linking
   to [Noise Mixeer releases](https://github.com/BasilFinn/noise-mixeer/releases).
   Restart the helper or reconnect the Pico with the helper open.
   The channel list should replace the message and QR code automatically.
4. To edit with MicroPico, stop the bridge first. Disconnect MicroPico
   before using mpremote or starting the bridge again. If development
   interrupted the running script, reset the Pico to restart main.py.

If a test fails, report the following in order.

- If the display says `host not detected` while the app is open, check the USB
  connection and select **Reconnect** in the tray menu.
- Port and board ID from mpremote connect list. Disconnect other RP2 boards.
- Any access denied message. Close other serial clients, including the old
  `examples/master_volume/windows_mixer.py` launcher.
- The last console lines. Repeated HELLO timeouts suggest a missing or
  mismatched startup file. Reinstall the [Pico files](../README.md#2-install-the-pico-files).
- A photo if Windows responds but the panel shows artifacts.
- Raw motion per click or direction if the encoder skips. Check
  `COUNTS_PER_DETENT` and `DIRECTION` in `firmware/mixer_demo.py`.

## Upgrading Python

The Windows app and PyInstaller use the interpreter in `.venv`. Changing the system Python leaves an existing environment and previously built executables unchanged.

From a fresh PowerShell terminal in the repository root, check the current interpreter and the project version.

```powershell
.\.venv\Scripts\python.exe --version
Get-Content .python-version
```

If the versions differ, close programs using the environment and rename the old folder to an unused backup name. Save any extra tools you keep there. Then create a fresh environment and run the tests.

```powershell
Rename-Item -LiteralPath .venv -NewName .venv-backup
uv venv
uv pip install --python .\.venv\Scripts\python.exe --require-hashes --only-binary :all: -r requirements-build.txt
.\.venv\Scripts\python.exe -m unittest
```

Reopen your terminal and select the new interpreter in your editor. Restore any extra tools separately. Rebuild the Windows executable to bundle the new runtime. This upgrade requires no Pico firmware changes.

## Build and release

The [build script](../build.ps1) makes an unsigned Windows x64 executable and prints its SHA-256 checksum. Releases are manual. Creating or pushing a Git tag does not run the build.

For releases, [install the build dependencies](../README.md#development) in a fresh environment. The install verifies the SHA-256 of each downloaded wheel. When updating a package, copy the new hash from the matching CPython 3.14 Windows x64 or universal wheel on PyPI.

The build script checks the Python and package versions and runs the tests before packaging. Pass the intended version without the leading `v` to set the Windows file and product versions. For example, build tag `v0.1.1` with the following command.

```powershell
.\build.ps1 -Version 0.1.1
```

Local builds without `-Version` use `0.0.0`.

1. Confirm the tested commit and review the tracked files for local settings.
2. Draft a [GitHub release](https://github.com/BasilFinn/noise-mixeer/releases) and create an unused tag targeting that commit.
3. Attach `dist/NoiseMixeer.exe` and include its checksum, Windows x64 requirement and the Pico setup link. The source archive already contains `firmware/`. Keep logs, backups, personal settings and the virtual environment local.
4. Review the draft before publishing.
