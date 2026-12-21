"""Read-only console monitor for Windows playback sessions."""
import sys

# Windows session-created notifications require a multithreaded apartment.
sys.coinit_flags = 0

from contextlib import suppress
from dataclasses import dataclass
import json
import logging
from pathlib import Path
from queue import Empty, SimpleQueue
import time

from comtypes import COMError
import psutil
from pycaw.api.audiopolicy import IAudioSessionControl2
from pycaw.callbacks import AudioEndpointVolumeCallback, AudioSessionEvents, AudioSessionNotification
from pycaw.utils import AudioSession, AudioUtilities

BASE = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
CONFIG = BASE / "channels.json"
CHECK_SECONDS = 2.0
BATCH_SECONDS = 1.25
AUDIO_ERRORS = (COMError, OSError, psutil.Error)
log = logging.getLogger(__name__)


def process_key(name):
    return name.strip().casefold().removesuffix(".exe")


@dataclass(frozen=True)
class Channel:
    key: str
    name: str
    volume: int
    muted: bool
    active: bool
    sessions: int = 1

    def __str__(self):
        state = "active" if self.active else "idle"
        mute = "muted" if self.muted else "     "
        count = f" x{self.sessions}" if self.sessions > 1 else ""
        return f"{self.name:<20} {self.volume:3}%  {mute}  {state:<6} [{self.key}]{count}"


def merge(rows):
    # First active instance supplies the displayed level when instances differ.
    result = {}
    for ch in rows:
        old = result.get(ch.key)
        if old is None:
            result[ch.key] = ch
        else:
            volume = ch.volume if ch.active and not old.active else old.volume
            result[ch.key] = Channel(ch.key, old.name, volume, old.muted and ch.muted,
                                     old.active or ch.active, old.sessions + 1)
    return result


class Filters:
    def __init__(self, data):
        if not isinstance(data, dict):
            raise ValueError("expected a JSON object")
        unknown = data.keys() - {"hidden", "whitelist", "only_active", "order"}
        if unknown:
            raise ValueError(f"unknown keys: {sorted(unknown)}")

        def names(key, default):
            values = data.get(key, default)
            if not isinstance(values, list) or not all(isinstance(s, str) and s.strip() for s in values):
                raise ValueError(f"{key} must be a list of process names")
            return tuple(dict.fromkeys(process_key(s) for s in values))

        self.hidden = set(names("hidden", ["system"]))
        self.allow = None if data.get("whitelist") is None else set(names("whitelist", []))
        self.active = data.get("only_active", False)
        if not isinstance(self.active, bool):
            raise ValueError("only_active must be true or false")
        self.order = names("order", [])

    def visible(self, channels):
        result = {}
        if "device" in channels:
            result["device"] = channels["device"]
        for key in (*self.order, *channels):
            if key not in channels or key in result or key in self.hidden:
                continue
            if self.allow is not None and key not in self.allow:
                continue
            if self.active and not channels[key].active:
                continue
            result[key] = channels[key]
        return result


class Config:
    def __init__(self, path=CONFIG):
        self.path = path
        self.filters = Filters({})
        self.stamp = None

    def reload(self):
        try:
            stamp = self.path.stat().st_mtime_ns
            if self.stamp == stamp:
                return
            self.stamp = stamp
            self.filters = Filters(json.loads(self.path.read_text(encoding="utf-8-sig")))
            log.info("Loaded %s", self.path.name)
        except (OSError, ValueError) as exc:
            if isinstance(exc, OSError):
                if self.stamp == "unavailable":
                    return
                self.stamp = "unavailable"
            log.warning("Keeping previous filters: %s", exc)


# Callbacks only enqueue work. COM registration and reads stay on the main thread.
class Created(AudioSessionNotification):
    def on_session_created(self, new_session):
        self.queue.put(("add", new_session))


class SessionChanged(AudioSessionEvents):
    def on_simple_volume_changed(self, *args):
        self.queue.put(("change", None))

    on_state_changed = on_simple_volume_changed

    def on_session_disconnected(self, *args):
        self.queue.put(("remove", self.instance))


class MasterChanged(AudioEndpointVolumeCallback):
    def on_notify(self, *args):
        self.queue.put(("change", None))


def identify(session):
    if session.ProcessId == 0:
        return "system", "System sounds"
    try:
        name = session.Process.name()
    except (AttributeError, psutil.Error):
        # The process may have exited or be protected.
        path = session.Identifier.split("|")[-1].split("%b")[0]
        name = Path(path).name if ".exe" in path.lower() else session.DisplayName
    name = name or f"PID {session.ProcessId}"
    key = process_key(name)
    if key in ("device", "system"):
        key = "app:" + key
    return key, name[:-4] if name.lower().endswith(".exe") else name


class Output:
    def __init__(self, device):
        self.device = device
        self.master = device.EndpointVolume
        self.manager = device.AudioSessionManager
        self.queue = SimpleQueue()
        self.created = Created()
        self.volume = MasterChanged()
        self.created.queue = self.volume.queue = self.queue
        self.sessions = {}

    def start(self):
        self.manager.RegisterSessionNotification(self.created)
        self.master.RegisterControlChangeNotify(self.volume)
        # Enumerate only on attachment. GetCount enables new-session callbacks.
        existing = self.manager.GetSessionEnumerator()
        for i in range(existing.GetCount()):
            try:
                control = existing.GetSession(i)
                if control:
                    self.add(AudioSession(control.QueryInterface(IAudioSessionControl2)))
            except AUDIO_ERRORS:
                continue

    def add(self, session):
        try:
            instance = session.InstanceIdentifier
            if instance in self.sessions or session.State == 2:
                return
            key, name = identify(session)
            callback = SessionChanged()
            callback.queue, callback.instance = self.queue, instance
            session.register_notification(callback)
            self.sessions[instance] = (key, name, session)
        except AUDIO_ERRORS as exc:
            log.warning("Session unavailable (%s)", type(exc).__name__)

    def remove(self, instance):
        entry = self.sessions.pop(instance, None)
        if entry:
            with suppress(*AUDIO_ERRORS):
                entry[2].unregister_notification()

    def close(self):
        with suppress(*AUDIO_ERRORS):
            self.manager.UnregisterSessionNotification(self.created)
        with suppress(*AUDIO_ERRORS):
            self.master.UnregisterControlChangeNotify(self.volume)
        for instance in list(self.sessions):
            self.remove(instance)

    def wait(self, timeout):
        try:
            event, item = self.queue.get(timeout=timeout)
        except Empty:
            return
        while True:
            if event == "add":
                self.add(item)
            elif event == "remove":
                self.remove(item)
            try:
                event, item = self.queue.get_nowait()
            except Empty:
                return

    def snapshot(self):
        rows = [Channel("device", "Device", round(self.device.volume_percent),
                        bool(self.master.GetMute()), True)]
        for instance, (key, name, session) in list(self.sessions.items()):
            try:
                state = session.State
                if state == 2:
                    self.remove(instance)
                    continue
                volume = session.SimpleAudioVolume
                rows.append(Channel(key, name, round(100 * volume.GetMasterVolume()),
                                    bool(volume.GetMute()), state == 1))
            except AUDIO_ERRORS:
                self.remove(instance)
        return merge(rows)

    def executables(self, keys):
        """Resolve process paths on the COM thread, once per visible group."""
        paths = {}
        for app, _, session in self.sessions.values():
            if app in keys and app not in paths and app != "system":
                with suppress(*AUDIO_ERRORS):
                    process = session.Process
                    if process:
                        paths[app] = process.exe()
        return paths

    def apply(self, key, command, value):
        """Write only on explicit bridge commands, never on filter changes."""
        if key == "device":
            if command == "SET":
                self.master.SetMasterVolumeLevelScalar(value / 100, None)
            elif command == "MUTE":
                self.master.SetMute(value, None)
            return
        for instance, (app, _, session) in list(self.sessions.items()):
            if app != key:
                continue
            try:
                audio = session.SimpleAudioVolume
                if command == "SET":
                    audio.SetMasterVolume(value / 100, None)
                elif command == "MUTE":
                    audio.SetMute(value, None)
            except AUDIO_ERRORS:
                self.remove(instance)


class Console:
    def __init__(self):
        self.sent = None
        self.structure = None
        self.due = None

    def update(self, visible, now):
        structure = tuple((key, ch.name, ch.active, ch.sessions) for key, ch in visible.items())
        if structure != self.structure:
            self.structure = structure
            self.due = now if self.sent is None else now + BATCH_SECONDS
        if self.due is not None and now >= self.due:
            if self.sent is None or list(self.sent.items()) != list(visible.items()):
                print("\nVisible channels")
                for ch in visible.values():
                    print(" ", ch)
            self.due = None
            self.sent = visible.copy()
        elif self.sent is not None:
            for key, ch in visible.items():
                old = self.sent.get(key)
                if old and (ch.volume, ch.muted) != (old.volume, old.muted):
                    print("Changed", ch)
                    self.sent[key] = ch


def monitor(bridge=None, stop=None, observe=None):
    config = Config()
    output = None
    next_check = 0
    seen = {}
    try:
        while stop is None or not stop.is_set():
            now = time.monotonic()
            try:
                if now >= next_check:
                    next_check = now + CHECK_SECONDS
                    config.reload()
                    endpoint = AudioUtilities.GetDeviceEnumerator().GetDefaultAudioEndpoint(0, 1)
                    if not endpoint:
                        raise OSError("No default playback device")
                    if output is None or endpoint.GetId() != output.device.id:
                        if output:
                            output.close()
                            output = None
                        device = AudioUtilities.CreateDevice(endpoint)
                        output = Output(device)
                        output.start()
                        console = bridge or Console()
                        if bridge:
                            bridge.attach(output)
                        log.info("Connected to default audio output")
                if output is None:
                    delay = max(0, next_check - time.monotonic())
                    if stop is None:
                        time.sleep(delay)
                    else:
                        stop.wait(delay)
                    continue
                channels = output.snapshot()
                if bridge and bridge.commands(config.filters.visible(channels)):
                    channels = output.snapshot()
                seen.update(channels)
                if observe:
                    observe(channels, config.filters)
                ordered = {key: channels[key] for key in seen if key in channels}
                console.update(config.filters.visible(ordered), time.monotonic())
                deadline = next_check if console.due is None else min(next_check, console.due)
                output.wait(max(0, deadline - time.monotonic()))
            except AUDIO_ERRORS as exc:
                log.warning("Audio output unavailable, retrying: %s", exc)
                if output:
                    output.close()
                    output = None
                    if bridge:
                        bridge.detach()
    finally:
        if bridge:
            bridge.detach()
        if output:
            output.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    print("Mixer monitor (read only). Ctrl+C to stop.")
    try:
        monitor()
    except KeyboardInterrupt:
        print("Stopped")
