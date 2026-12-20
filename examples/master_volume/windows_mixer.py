"""Run the master-volume example from RAM and synchronize Windows master audio."""
from pathlib import Path
import time

from mpremote.transport_serial import SerialTransport
from pycaw.pycaw import AudioUtilities
from serial.tools import list_ports

ROOT = Path(__file__).resolve().parent
FIRMWARE = ROOT.parents[1] / "firmware"
PICO_ID = "65416407F9ACA6FA"


def read_state(audio):
    return round(audio.GetMasterVolumeLevelScalar() * 100), bool(audio.GetMute())


def handle(audio, line):
    if line == "MIX TOGGLE":
        audio.SetMute(not audio.GetMute(), None)
    elif line.startswith("MIX STEP "):
        try:
            delta = int(line[9:])
        except ValueError:
            return
        current, _ = read_state(audio)
        audio.SetMasterVolumeLevelScalar(max(0, min(100, current + delta)) / 100, None)


def synchronize(port, device):
    audio = device.EndpointVolume
    last = read_state(audio)
    print(device.FriendlyName, last, flush=True)
    # Execute both files together so the installed driver stays untouched.
    source = ("PC_STATE = %r\n" % (last,) +
              (FIRMWARE / "epd.py").read_text(encoding="utf8") + "\n" +
              (ROOT / "main.py").read_text(encoding="utf8"))
    port.enter_raw_repl()
    port.exec_raw_no_follow(source)
    usb = port.serial
    usb.timeout = 0.02
    usb.write_timeout = 1
    ready = False
    pending = b""
    check_device = time.monotonic() + 1
    deadline = time.monotonic() + 10
    while True:
        pending += usb.read(usb.in_waiting or 1)
        if b"\x04" in pending:
            raise RuntimeError((pending + usb.read(2048)).decode(errors="replace"))
        while b"\n" in pending:
            message, pending = pending.split(b"\n", 1)
            line = message.decode(errors="replace").strip()
            print(line, flush=True)
            if line == "MIX READY":
                ready = True
            elif ready:
                handle(audio, line)

        now = time.monotonic()
        if not ready:
            if now > deadline:
                raise RuntimeError("Pico did not start the mixer")
            continue
        if now >= check_device:
            current = AudioUtilities.GetSpeakers()
            if current and current.id != device.id:
                device = current
                audio = device.EndpointVolume
                print(device.FriendlyName, flush=True)
            check_device = now + 1
        state = read_state(audio)
        if state != last:
            usb.write(("VOL %d %d\n" % state).encode())
            print("Windows %d%% mute=%d" % state, flush=True)
            last = state


def main():
    device = AudioUtilities.GetSpeakers()
    if not device:
        raise SystemExit("No Windows audio output found")
    name = next((p.device for p in list_ports.comports()
                 if p.serial_number == PICO_ID and p.vid == 0x2E8A), None)
    if not name:
        raise SystemExit("Connect the mixer Pico normally, without BOOTSEL")
    print("Connecting to", name, "- Ctrl+C to stop", flush=True)
    port = SerialTransport(name, timeout=3)
    try:
        synchronize(port, device)
    except KeyboardInterrupt:
        print("Mixer stopped")
    finally:
        try:
            port.serial.write(b"\x03\x02")
        finally:
            port.close()


if __name__ == "__main__":
    main()
