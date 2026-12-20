# Display settings

Run commands from the [repository root](../README.md) with the virtual environment active. Quit the tray app and disconnect MicroPico first.

Edit [firmware/display_config.py](../firmware/display_config.py). After the initial install, only this file needs uploading to change displays. If the OLED is still lit when switching to e-ink, [put it to sleep](mpremote.md#turn-off-the-oled) before restarting the Pico. The e-ink driver leaves the I2C bus alone.

```powershell
mpremote cp firmware/display_config.py :display_config.py
mpremote reset
```

Restart the tray app. Both displays use the same [USB protocol](usb-protocol.md).

## SSD1680 e-ink

Set `DISPLAY = "eink"`. Use `EINK_LANDSCAPE = True` for side-by-side channels or `False` for portrait rows. `EINK_CHANNELS` accepts 3, 4 or 5 and defaults to 4.

The mixer starts a partial update as soon as the controller is ready.
Volume changes send only the affected digits and the strip between the
old and new bar ends, rounded to the SSD1680's byte boundaries. Selection
and mute have separate regions. The Pico continues to process input
while the panel is busy and draws the newest pending values next.
Landscape uses vertical bytes in the same 4736-byte framebuffer so the
Pico can rotate the image without reading each pixel individually.

In [firmware/mixer_demo.py](../firmware/mixer_demo.py), `IDLE_MS` and `MIN_UPDATE_MS` both default to zero.
The panel's BUSY signal still limits the update rate. After five idle
seconds the controller sleeps, cleaning the screen first if at least
30 partial updates have accumulated.

To measure your panel, select e-ink and follow the [initial setup](../README.md#quick-start), then
quit the tray app. Set `EINK_TIMINGS = True` locally in `firmware/mixer_demo.py`
and run `mpremote run firmware/mixer_demo.py`. Turn the knob and read the timings
in microseconds. Wake is separate. Total includes drawing, rotation,
SPI writes, panel activation and the wait for BUSY to clear, plus loop
overhead. Press Ctrl+C, run `mpremote reset` and restart Noise Mixeer.

## SSD1306 OLED

Set `DISPLAY = "oled"`. The driver scans I2C0 for 0x3C or 0x3D and prefers 0x3C. Set `OLED_ROTATION` to 0 or 180 degrees. See the [standalone OLED test](../examples/README.md#oled-test) to diagnose wiring or orientation.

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

Edit these values in `firmware/display_config.py` and upload just that file as above.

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

## Driver interface

The display interface exposes width, height, landscape, framebuffer,
fast_refresh, needs_idle_refresh, show(), sleep() and wake(). The e-ink
scheduler uses the cooperative step methods instead of blocking calls.
