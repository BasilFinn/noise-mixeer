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
