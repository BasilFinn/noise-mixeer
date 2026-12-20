"""Pico USB mixer entry point. Install as main.py alongside mixer_demo.py."""
from binascii import unhexlify
import select
import sys
from time import ticks_add, ticks_diff

import mixer_demo as ui

DEBUG = False
SEND_MS = 65
HELLO_MS = 2000
TIMEOUT_MS = 6500
MAX_LINE = 302  # ICON| + 40-character ID + | + 256 hex digits


def number(text, limit):
    return 0 < len(text) <= 5 and text.isdigit() and int(text) <= limit


def valid_key(key):
    return 0 < len(key) <= 40 and all(c in "abcdefghijklmnopqrstuvwxyz0123456789._-" for c in key)


class Link:
    def __init__(self, send=print):
        self.send = send
        self.buffer = bytearray()
        self.pending = {}
        self.inflight = {}
        self.seq = 0
        self.batch = None
        self.connected = False
        self.activity = False
        self.saved_id = None
        self.last_poll = None

    def start(self, now):
        self.poll = select.poll()
        self.poll.register(sys.stdin, select.POLLIN)
        self.hello(now)
        self.last_send = ticks_add(now, -SEND_MS)

    def hello(self, now):
        self.send("HELLO|1")
        self.last_hello = now

    def change(self, kind, key, value):
        # Keep the final value for each control, including after selection changes.
        self.pending[(kind, key)] = value

    def flush(self, now):
        if not self.pending or ticks_diff(now, self.last_send) < SEND_MS:
            return
        control = next(iter(self.pending))
        value = self.pending.pop(control)
        kind, key = control
        self.seq = (self.seq + 1) % 65536
        self.inflight[control] = self.seq
        self.send("%s|%s|%d|%d" % (kind, key, value, self.seq))
        self.last_send = now

    def reconcile(self, mixer, key, name, volume, mute):
        # Older replies must not undo a newer turn or tap.
        i = mixer.index(key)
        if i >= 0:
            old = mixer.channels[i]
            if ("SET", key) in self.pending or ("SET", key) in self.inflight:
                volume = old[2]
            if ("MUTE", key) in self.pending or ("MUTE", key) in self.inflight:
                mute = old[3]
            if volume != old[2] or mute != old[3]:
                self.activity = True
        return key, name, volume, mute

    def receive(self, mixer, line, now):
        if line == "PING":
            self.send("PONG")
            self.last_ping = now
            return False
        parts = line.split("|")
        cmd = parts[0]
        if cmd == "BEGIN" and len(parts) == 2 and number(parts[1], 256):
            self.expected = int(parts[1])
            self.batch = []
        elif cmd == "CH" and len(parts) == 6 and self.batch is not None:
            _, key, name, vol, mute, active = parts
            if (valid_key(key) and 0 < len(name) <= 10 and number(vol, 100)
                    and mute in ("0", "1") and active in ("0", "1")
                    and len(self.batch) < self.expected):
                self.batch.append((key, name, int(vol), mute == "1"))
        elif line == "END" and self.batch is not None:
            batch = self.batch
            self.batch = None
            keys = set(row[0] for row in batch)
            if len(batch) != self.expected or not batch or batch[0][0] != "device" or len(keys) != len(batch):
                self.hello(now)
                return False
            for store in (self.inflight, self.pending):
                for control in list(store):
                    if control[1] not in keys:
                        del store[control]
            rows = [self.reconcile(mixer, *row) for row in batch]
            mixer.replace(rows)
            if self.saved_id and mixer.index(self.saved_id) >= 0:
                mixer.selected = self.saved_id
                mixer.scroll()
            self.saved_id = None
            if not self.connected:
                self.activity = True
            self.connected = True
            self.last_ping = now
            return True
        elif self.connected and cmd == "ICON" and len(parts) == 3:
            key, payload = parts[1:]
            if len(payload) != 256 or mixer.index(key) < 0:
                return False
            try:
                tile = bytearray(unhexlify(payload))
            except ValueError:
                return False
            if tile != mixer.icons.get(key):
                mixer.icons[key] = tile
                return True
        elif self.connected and ((cmd == "V" and len(parts) == 4) or
                                 (cmd == "ACK" and len(parts) == 6)):
            key, vol, mute = parts[1:4]
            i = mixer.index(key)
            if i < 0 or not number(vol, 100) or mute not in ("0", "1"):
                return False
            if cmd == "ACK":
                control = (parts[4], key)
                if not number(parts[5], 65535) or self.inflight.get(control) != int(parts[5]):
                    return False
                del self.inflight[control]
            old = mixer.channels[i]
            row = self.reconcile(mixer, key, old[1], int(vol), mute == "1")
            mixer.channels[i] = row
            return row != old
        return False

    def service(self, mixer, now):
        # Redraws for icons and channel list churn should not wake the OLED.
        self.activity = False
        if now == self.last_poll:
            return False
        self.last_poll = now
        changed = False
        # Bound work per tick so USB traffic cannot starve the encoder or panel.
        for _ in range(64):
            if not self.poll.poll(0):
                break
            char = sys.stdin.read(1)
            if char == "\n":
                if self.buffer:
                    changed |= self.receive(mixer, self.buffer.decode(), now)
                self.buffer = bytearray()
            elif char != "\r" and self.buffer is not None:
                if " " <= char <= "~" and len(self.buffer) < MAX_LINE:
                    self.buffer.append(ord(char))
                else:
                    self.buffer = None

        if self.connected and ticks_diff(now, self.last_ping) >= TIMEOUT_MS:
            self.saved_id = mixer.selected
            self.connected = False
            self.activity = True
            self.pending.clear()
            self.inflight.clear()
            self.batch = None
            mixer.replace([])
            self.hello(now)
            return True
        if self.connected:
            self.flush(now)
        elif ticks_diff(now, self.last_hello) >= HELLO_MS:
            self.hello(now)
        return changed


if __name__ == "__main__":
    ui.DEBUG = DEBUG
    ui.run(Link())
