# Noise Mixeer

> This project was vibecoded with help from OpenAI Codex.

Control Windows volume with a rotary encoder and see which app you're adjusting on an e-ink or OLED display. A Raspberry Pi Pico 2 handles the controls and display. The Windows tray app sends channel names, volume levels and icons over USB.

**[Download PicoMixer.exe for Windows x64](https://github.com/BasilFinn/noise-mixeer/releases/latest/download/PicoMixer.exe)** · [Release notes and SHA-256](https://github.com/BasilFinn/noise-mixeer/releases/latest)

The tray app runs without a Python installation. Save it in a writable folder and double-click it. The executable is unsigned. For a new Pico, follow the [first-time setup](#quick-start) below.

| Control | Action |
| --- | --- |
| Turn | Adjust the selected volume from 0 to 100% |
| Hold and turn | Select another app or **Device** for master volume |
| Tap | Mute or unmute without losing the volume setting |

## Repository guide

| Folder | What's inside |
| --- | --- |
| [firmware/](firmware/) | The five MicroPython files that go on the Pico |
| [windows/](windows/) | Tray app, USB bridge, Windows audio sessions, icons and channel settings |
| [examples/](examples/) | Standalone OLED test, simulated mixer instructions and the original master-volume experiment |
| [tests/](tests/) | [Windows and USB tests](tests/desktop/) and [Pico display and control tests](tests/pico/) |
| [docs/](docs/) | [Display settings](docs/displays.md), [Windows guide](docs/windows.md), [USB protocol](docs/usb-protocol.md) and [mpremote commands](docs/mpremote.md) |

## Hardware

Use a Pico 2 running MicroPython, an EC11 encoder with a push button, a USB data cable and one of the displays below. Both displays can stay wired. The Pico initializes the one selected in [firmware/display_config.py](firmware/display_config.py).

| Part | Pico connections |
| --- | --- |
| EC11 encoder | A to GP10, B to GP11, common to GND |
| Push button | GP12 and GND |
| 2.9" SSD1680 e-ink, 128 x 296 | SPI0 clock GP18, MOSI GP19, CS GP17, DC GP20, reset GP21, BUSY GP22 |
| 0.96" SSD1306 OLED, 128 x 64 | I2C0 SDA GP4, SCL GP5 |
| Display power | VCC to 3V3(OUT) and GND to GND |

The encoder and button use internal pull-ups. The onboard activity LED uses GP25.

## Quick start

If your Pico already runs Noise Mixeer, you only need the Windows download above. For a new board, download and extract the **Source code (zip)** from the [latest release](https://github.com/BasilFinn/noise-mixeer/releases/latest) or clone the repository. Run these commands in PowerShell from the repository root. The examples use [uv](https://docs.astral.sh/uv/) and Python 3.10 on Windows.

### 1. Set up the PC

Skip the first line if you already have a virtual environment.

```powershell
uv venv --python 3.10
.\.venv\Scripts\Activate.ps1
uv pip install -r requirements.txt
```

### 2. Install the Pico files

Choose `DISPLAY = "eink"` (default) or `DISPLAY = "oled"` in [firmware/display_config.py](firmware/display_config.py).

Connect the Pico normally, with BOOTSEL released. If MicroPython already works, skip flashing. Quit Pico Mixer and disconnect MicroPico so the serial port is free. Connect only the intended board and back up any existing files you want to keep. The commands below replace the five matching files on the board, including `main.py`.

```powershell
mpremote connect list
mpremote cp firmware/display_config.py :display_config.py + cp firmware/epd.py :epd.py + cp firmware/ssd1306.py :ssd1306.py + cp firmware/mixer_demo.py :mixer_demo.py + cp firmware/main.py :main.py
mpremote reset
```

The Pico starts [firmware/main.py](firmware/main.py) automatically. Until the PC helper connects, the display shows `noise-mixeer not running on pc` and a QR code for this repository.

### 3. Start the mixer

Double-click the downloaded `PicoMixer.exe` or run the tray app from source with the following command.

```powershell
.\.venv\Scripts\pythonw.exe windows\mixer_tray.py
```

Open the teal sliders icon in the Windows notification area. The Pico should show **Device** followed by apps with audio sessions. Turn the knob and check the Windows volume slider. For a console with connection logs, quit the tray app and run `python windows/mixer_bridge.py`.

The source app uses [windows/channels.json](windows/channels.json). The packaged app uses `channels.json` beside `PicoMixer.exe`. See the [Windows guide](docs/windows.md) for filters, startup and troubleshooting.

## Development

Run the tests from the repository root on Windows. They don't need a connected Pico.

```powershell
.\.venv\Scripts\python.exe -m unittest
```

To build `dist/PicoMixer.exe`, quit the tray app first.

```powershell
uv pip install -r requirements-build.txt
.\build.ps1
```

To try hardware without changing Windows volume, see the [examples](examples/README.md).
