"""Wait for Pico serial and run main.py without flashing firmware."""
from pathlib import Path
import subprocess
import sys
import time

from serial.tools import list_ports

root = Path(__file__).resolve().parent
mpremote = Path(sys.executable).with_name("mpremote.exe")
boot = Path("D:/INFO_UF2.TXT")


def run():
    print("Waiting for Pico serial or RP2350 BOOTSEL on D: ...", flush=True)
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        for port in list_ports.comports():
            if (port.vid, port.pid, port.serial_number) == (0x2E8A, 0x0005, "65416407F9ACA6FA"):
                command = [mpremote, "connect", port.device]
                board = subprocess.check_output(
                    command + ["exec", "import os; print(os.uname().machine)"],
                    timeout=12, text=True
                )
                print(board, flush=True)
                if board.strip() != "Waveshare with RP2350":
                    raise SystemExit("Unexpected board. Stopping.")
                print("Running main.py in RAM. Ctrl+C stops it.", flush=True)
                return subprocess.call(command + ["run", root / "main.py"])
        if boot.is_file() and "Board-ID: RP2350" in boot.read_text().splitlines():
            raise SystemExit("RP2350 in BOOTSEL mode. No firmware written.")
        time.sleep(0.6)
    raise SystemExit("No Pico serial port.")


if __name__ == "__main__":
    sys.exit(run())
