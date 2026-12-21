"""Windows multi-channel USB bridge for firmware/main.py."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import ctypes
from hashlib import sha256
import logging
from queue import Empty, SimpleQueue
import re
from threading import Event, Thread
from time import monotonic
import unicodedata

import psutil
import serial
from serial.tools import list_ports

from channel_monitor import BATCH_SECONDS, monitor
from app_icons import icon_for

USB_ID = (0x2E8A, 0x0005)
RETRY_SECONDS = 3
PING_SECONDS = 2.5
COMMAND = re.compile(r"(SET|MUTE)\|([a-z0-9._-]{1,40})\|([0-9]{1,3})\|([0-9]{1,5})")
log = logging.getLogger(__name__)


@contextmanager
def single_instance():
    """One bridge per Windows login, including the console launcher."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    kernel.CreateMutexW.restype = ctypes.c_void_p
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    # Share the lock with v0.1.0 so both apps cannot claim the same serial port.
    handle = kernel.CreateMutexW(None, False, r"Local\PicoMixer.Bridge")
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        yield ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS
    finally:
        kernel.CloseHandle(handle)


def wire_id(key):
    if re.fullmatch("[a-z0-9._-]{1,40}", key) and not key.startswith("id-"):
        return key
    return "id-" + sha256(key.encode()).hexdigest()[:20]


def label(name):
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^ -~]|\|", " ", ascii_name).strip()[:10] or "App"


def packet(channels):
    lines = [f"BEGIN|{len(channels)}"]
    for key, ch in channels.items():
        lines.append(f"CH|{wire_id(key)}|{label(ch.name)}|{ch.volume}|{int(ch.muted)}|{int(ch.active)}")
    return "\n".join(lines + ["END"])


def find_port():
    ports = [p for p in list_ports.comports() if (p.vid, p.pid) == USB_ID]
    if len(ports) > 1:
        raise OSError("Multiple RP2 boards connected. Leave only the mixer attached.")
    return ports[0].device if ports else None


class SerialWorker(Thread):
    """Never send anything to a port before a valid mixer greeting."""
    def __init__(self):
        super().__init__(daemon=True)
        self.stop = Event()
        self.reconnect = Event()
        self.status = "Starting"
        self.incoming = SimpleQueue()
        self.outgoing = SimpleQueue()
        self.icons = SimpleQueue()
        self.wake = None
        self.generation = 0
        self.connected = False

    def set_status(self, status):
        if self.status != status:
            self.status = status
            log.info("%s", status)

    def shutdown(self):
        self.stop.set()
        self.reconnect.set()
        wake = self.wake
        if wake is not None:
            wake.put(("stop", None))

    def notify(self, line):
        self.incoming.put((self.generation, line))
        wake = self.wake
        if wake is not None:
            wake.put(("serial", None))

    def run(self):
        while not self.stop.is_set():
            self.reconnect.clear()
            try:
                port = find_port()
                if port:
                    with serial.Serial(port, 115200, timeout=0.025, write_timeout=1) as usb:
                        self.set_status(f"Waiting for HELLO on {port}")
                        self.exchange(usb)
                else:
                    self.set_status("Waiting for Pico")
            except (OSError, serial.SerialException) as exc:
                self.set_status(f"USB: {exc}")
            finally:
                self.connected = False
                self.generation += 1
                self.notify(None)
            if not self.stop.is_set():
                self.reconnect.wait(RETRY_SECONDS)

    def exchange(self, usb):
        buffer = b""
        deadline = monotonic() + 12
        while not self.stop.is_set() and not self.reconnect.is_set():
            chunk = usb.read(usb.in_waiting or 1)
            buffer += chunk
            while b"\n" in buffer:
                data, buffer = buffer.split(b"\n", 1)
                if len(data) > 112 or not data.isascii():
                    continue
                line = data.rstrip(b"\r").decode()
                if line == "HELLO|1":
                    self.generation += 1
                    self.connected = True
                    self.set_status(f"Connected on {usb.port}")
                    deadline = monotonic() + 9
                    self.notify(line)
                elif self.connected and line == "PONG":
                    deadline = monotonic() + 9
                elif self.connected and COMMAND.fullmatch(line):
                    self.notify(line)
            if len(buffer) > 112:
                buffer = b"\xff"
            if monotonic() >= deadline:
                raise OSError("Mixer handshake or heartbeat timed out")
            while True:
                try:
                    generation, text = self.outgoing.get_nowait()
                except Empty:
                    break
                if self.connected and generation == self.generation:
                    usb.write((text + "\n").encode("ascii"))
            # Keep icon traffic behind commands and heartbeat messages.
            if self.connected and not self.icons.empty() and self.outgoing.empty():
                generation, text = self.icons.get_nowait()
                if generation == self.generation:
                    usb.write((text + "\n").encode("ascii"))


class Bridge:
    def __init__(self, worker, icon_pool=None):
        self.worker = worker
        self.icon_pool = icon_pool
        self.output = None
        self.generation = None
        self.reset()

    def reset(self):
        self.requested_icons = set()
        self.sent = {}
        self.keys = {}
        self.structure = None
        self.acks = []
        self.batch = self.due = None
        self.ping = 0

    def attach(self, output):
        self.reset()
        self.output = output
        self.worker.wake = output.queue

    def detach(self):
        self.worker.wake = None
        self.output = None
        self.reset()

    def commands(self, visible):
        while True:
            try:
                generation, line = self.worker.incoming.get_nowait()
            except Empty:
                break
            if generation != self.worker.generation:
                continue
            if line is None or line == "HELLO|1":
                self.reset()
                self.generation = generation if line else None
                continue
            match = COMMAND.fullmatch(line)
            if not match or generation != self.generation:
                continue
            kind, ident, value, seq = match.groups()
            key = self.keys.get(ident)
            if key not in visible or int(value) > (100 if kind == "SET" else 1) or int(seq) > 65535:
                continue
            self.output.apply(key, kind, int(value))
            self.acks.append((key, kind, seq))
        return bool(self.acks)

    def send(self, text):
        self.worker.outgoing.put((self.generation, text))

    def queue_icons(self):
        if self.icon_pool is None:
            return
        self.requested_icons.intersection_update(self.sent)
        missing = self.sent.keys() - self.requested_icons
        for key, path in self.output.executables(missing).items():
            self.requested_icons.add(key)
            self.icon_pool.submit(self.prepare_icon, self.generation, wire_id(key), path)

    def prepare_icon(self, generation, ident, path):
        try:
            tile = icon_for(path)
        except Exception as exc:
            # A missing or malformed executable must not stop audio control.
            log.warning("Icon unavailable (%s)", type(exc).__name__)
            return
        if tile:
            self.worker.icons.put((generation, f"ICON|{ident}|{tile.hex()}"))

    def update(self, visible, now):
        if not self.worker.connected or self.generation != self.worker.generation:
            self.due = None
            return
        structure = tuple((key, ch.name, ch.active) for key, ch in visible.items())
        if structure != self.structure:
            self.structure = structure
            self.batch = now if not self.sent else now + BATCH_SECONDS

        # Acknowledge the actual Windows value without generating a second V event.
        for key, kind, seq in self.acks:
            if key in visible:
                ch = visible[key]
                self.send(f"ACK|{wire_id(key)}|{ch.volume}|{int(ch.muted)}|{kind}|{seq}")
                self.sent[key] = ch
                log.debug("Applied %s", ch)
        self.acks.clear()

        if self.batch is not None and now >= self.batch:
            # Match the Pico's bounded snapshot size and preserve pin order.
            self.sent = dict(list(visible.items())[:256])
            self.send(packet(self.sent))
            self.keys = {wire_id(k): k for k in self.sent}
            self.queue_icons()
            self.batch = None
            log.info("Sent %d channels", len(self.sent))
            if len(visible) > len(self.sent):
                log.warning("Pico limit of 256 channels reached. Adjust channels.json.")
        else:
            for key, ch in visible.items():
                old = self.sent.get(key)
                if old and (old.volume, old.muted) != (ch.volume, ch.muted):
                    self.send(f"V|{wire_id(key)}|{ch.volume}|{int(ch.muted)}")
                    self.sent[key] = ch
                    log.debug("Windows %s", ch)
        if now >= self.ping:
            self.send("PING")
            self.ping = now + PING_SECONDS
        self.due = self.ping if self.batch is None else min(self.batch, self.ping)


def run_bridge(worker, observe=None):
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    worker.start()
    try:
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="icons") as pool:
            monitor(Bridge(worker, pool), stop=worker.stop, observe=observe)
    finally:
        worker.shutdown()
        worker.join(timeout=2)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    log.setLevel(logging.DEBUG)
    with single_instance() as first:
        if not first:
            raise SystemExit("Noise Mixeer is already running. Quit the tray app first.")
        try:
            run_bridge(SerialWorker())
        except KeyboardInterrupt:
            print("Stopping mixer bridge")
