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
5. To test other layouts change ROWS to 3 or 5. Set FAKE_CONNECTED to False
   to preview the disconnected screen. Rerun the demo after edits.
