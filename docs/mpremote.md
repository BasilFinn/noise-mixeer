# Pico command reference

Run these commands in PowerShell from the repository root with the virtual environment active. Quit Noise Mixeer and disconnect MicroPico before opening the serial port.

| Command | Purpose |
| --- | --- |
| `mpremote connect list` | List serial devices |
| `mpremote ls` | List files stored on the Pico |
| `mpremote cat :display_config.py` | Check which display the board selects |
| `mpremote run firmware/mixer_demo.py` | Run the simulated mixer from RAM |
| `mpremote cp firmware/display_config.py :display_config.py` | Save the local display settings to the board |
| `mpremote cp :main.py main.backup.py` | Copy the Pico startup file to a local backup |
| `mpremote repl` | Open the MicroPython console |
| `mpremote reset` | Restart the board and run its installed `main.py` |

A leading `:` identifies a path on the Pico. `mpremote run` sends only the specified file. Install its imported modules first using the [setup guide](../README.md#quick-start).

If multiple boards are attached, specify the port shown by `mpremote connect list`. For example, `mpremote connect COM4 ls` lists the files on COM4.

## Turn off the OLED

A powered OLED can retain the previous image after switching to e-ink. If the OLED is connected, send it to sleep before switching.

```powershell
mpremote exec "from ssd1306 import SSD1306; from display_config import OLED_I2C_HZ; SSD1306(frequency=OLED_I2C_HZ).sleep()"
```

After testing, run `mpremote reset` and reopen the tray app.
