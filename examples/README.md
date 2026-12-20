# Hardware examples

Run commands from the repository root with the virtual environment active. Quit Noise Mixeer and disconnect MicroPico before running a test. The following examples use `mpremote run` so the installed startup file stays in place. After a test, press Ctrl+C if needed, run `mpremote reset` and restart the tray app.

## Simulated mixer

Complete the [Pico setup](../README.md#quick-start) once. The simulated mixer uses the same UI and controls as the live version. Its seven channels are local to the demo, so turning the knob leaves Windows audio unchanged.

```powershell
mpremote run firmware/mixer_demo.py
```

1. Device starts selected at 40%. Chrome follows. With the default e-ink layout you also see Spotify and muted Discord.
2. Turn a few clicks and check that only the Device percentage and bar change.
3. Hold and turn one click. Release and check that Chrome is selected
   without toggling mute. Tap to mute, then tap again to unmute.
4. Scroll past Discord to see the remaining channels. On e-ink, wait five seconds
   and turn again to check wake-up. The panel cleans after 30 partial
   updates at the next idle period.
5. The default e-ink layout uses four columns and a thick line above the selection.
   In `firmware/display_config.py`, set EINK_LANDSCAPE to False for portrait rows.
   Change EINK_CHANNELS to 3 or 5 to adjust the number of visible channels.
   Re-upload `firmware/display_config.py` after changes. Set `FAKE_CONNECTED = False` locally in `firmware/mixer_demo.py`
   to preview the disconnected screen. Rerun the demo after edits.

## OLED test

The [SSD1306 test](oled_test.py) uses I2C0 on GP4 (SDA) and GP5 (SCL) regardless of the selected mixer display.

```powershell
mpremote connect list
mpremote exec "from machine import Pin,I2C; bus=I2C(0,sda=Pin(4),scl=Pin(5),freq=400000); print([hex(a) for a in bus.scan()])"
mpremote cp firmware/display_config.py :display_config.py + cp firmware/ssd1306.py :ssd1306.py
mpremote run examples/oled_test.py
```

Expect 0x3c or 0x3d. If both respond, the driver uses 0x3c. The static
test runs from RAM. Check all four edges of the border, NOISE MIXEER, a
right-facing play symbol, SSD1306, the detected address and a 75% bar.
If upside down, change OLED_ROTATION to 180 in `firmware/display_config.py`, copy it
again and rerun the test. No PC helper or e-ink changes are required.

[Turn off the OLED](../docs/mpremote.md#turn-off-the-oled) when done.

If it fails, check these in order and share the scan, traceback, panel
markings and a photo of the test image.

1. Check wiring, including power, ground and the SDA/SCL order.
2. Confirm the address. A response alone does not identify the controller.
3. Check whether the module actually uses an SH1106.
4. Retry with `OLED_I2C_HZ = 100_000`. Upload `firmware/display_config.py` again.
5. Scrambled eight-pixel bands suggest a page or framebuffer format issue.
6. A missing or shifted side of the border may indicate a two-column offset.

## Original master-volume experiment

The scripts under [master_volume/](master_volume/) predate the per-app mixer. They use the e-ink panel. Leave the live [firmware/main.py](../firmware/main.py) installed for normal use.

To synchronize only the default Windows playback device, set `PICO_ID` in [windows_mixer.py](master_volume/windows_mixer.py) to your board's USB serial number from `mpremote connect list`. Run the launcher from the repository root.

```powershell
python examples/master_volume/windows_mixer.py
```

The launcher selects the board by USB serial number (PICO_ID), loads
`firmware/epd.py` and `examples/master_volume/main.py` into RAM, and follows the default Windows playback
device. Keep the terminal open. Ctrl+C releases the port. Restart the
launcher after reconnecting the Pico or editing the firmware files.

- Turn to adjust master volume in percentage points.
- Press to toggle mute. The bar retains the volume to resume at.
- While muted the knob changes the stored level without requesting unmute.
- Windows volume changes also update the screen. The panel sleeps after
  five idle seconds. A pending cleanup runs before sleep after 30 partials.

For standalone mode, make sure `epd.py` is on the Pico, then run `mpremote run examples/master_volume/main.py`. The value starts at zero and pressing resets it to zero.

The optional [pico_run.py](master_volume/pico_run.py) helper waits for the original Waveshare clone's serial number and hardware ID before starting standalone mode. Its board checks are specific to that prototype.
