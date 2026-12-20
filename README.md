# Pico Windows volume mixer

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
