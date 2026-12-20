"""Noise Mixeer notification-area app for Windows."""
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import subprocess
import sys
import threading
import winreg

# Import the mixer before comtypes to select the multithreaded apartment.
from mixer_bridge import SerialWorker, run_bridge, single_instance
from channel_monitor import CONFIG, Filters, process_key
import comtypes
from PIL import Image, ImageDraw
from pystray import Icon, Menu, MenuItem as Item
from pystray._util import win32

APP = "Noise Mixeer"
LOG = Path(os.environ["LOCALAPPDATA"]) / "NoiseMixeer" / "mixer.log"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "NoiseMixeer"
DEFAULTS = {"hidden": ["system"], "whitelist": None, "only_active": False, "order": []}
log = logging.getLogger("tray")


def tray_image():
    image = Image.new("RGBA", (128, 128))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((1, 1, 126, 126), 26, fill="#10273c")
    for x, y in [(31, 44), (64, 80), (97, 56)]:
        draw.rounded_rectangle((x - 4, 19, x + 4, 109), 4, fill="#e4f0ff")
        draw.rounded_rectangle((x - 13, y - 11, x + 13, y + 11), 5,
                               fill="#45ebc4", outline="#10273c", width=3)
    return image


def launch_command():
    if getattr(sys, "frozen", False):
        args = [sys.executable]
    else:
        args = [str(Path(sys.executable).with_name("pythonw.exe")), str(Path(__file__).resolve())]
    return subprocess.list2cmdline(args)


def starts_with_windows():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return winreg.QueryValueEx(key, RUN_NAME)[0] == launch_command()
    except FileNotFoundError:
        return False


def toggle_startup():
    enabled = starts_with_windows()
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.DeleteValue(key, RUN_NAME)
        else:
            winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, launch_command())
    log.info("Start with Windows: %s", not enabled)


def write_config(data, path=CONFIG):
    Filters(data)
    temp = path.with_suffix(".json.tmp")
    temp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf8")
    temp.replace(path)


def toggle_channel(key, path=CONFIG):
    # Read again on click, preserving edits made outside the menu.
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    filters = Filters(data)
    if key == "device":
        return filters
    if key == "only_active":
        data["only_active"] = not filters.active
    elif key in filters.hidden or (filters.allow is not None and key not in filters.allow):
        data["hidden"] = [n for n in data.get("hidden", ["system"]) if process_key(n) != key]
        if filters.allow is not None and key not in filters.allow:
            data["whitelist"].append(key)
    else:
        data.setdefault("hidden", ["system"]).append(key)
    write_config(data, path)
    return Filters(data)


class TrayIcon(Icon):
    # pystray on Windows builds native menus eagerly. Refresh on the UI
    # thread just before opening, never while the user is choosing an item.
    def _on_notify(self, wparam, lparam):
        if lparam in (win32.WM_RBUTTONUP, win32.WM_LBUTTONUP):
            self.update_menu()
            lparam = win32.WM_RBUTTONUP
        return super()._on_notify(wparam, lparam)


class MixerTray:
    def __init__(self):
        self.worker = SerialWorker()
        self.seen = {}
        self.rows = ()
        self.filters = Filters(DEFAULTS)
        self.icon = TrayIcon("NoiseMixeer", tray_image(), APP, Menu(
            Item(lambda _: self.worker.status[:100], None, enabled=False),
            Item("Reconnect", self.worker.reconnect.set),
            Menu.SEPARATOR,
            Item("Channels", Menu(self.channel_items)),
            Item("Start with Windows", self.action(toggle_startup),
                 checked=lambda _: starts_with_windows()),
            Item("Open log", self.action(lambda: os.startfile(LOG))),
            Menu.SEPARATOR,
            Item("Quit", self.quit),
        ))

    def observe(self, channels, filters):
        self.filters = filters
        self.seen.update(channels)
        self.rows = tuple((key, ch.name, key in channels, ch.active)
                          for key, ch in self.seen.items() if key != "device")

    def action(self, callback):
        def invoke():
            try:
                callback()
            except Exception as exc:
                log.exception("Tray action failed")
                self.icon.notify(str(exc)[:220], APP)
        return invoke

    def change(self, key):
        self.filters = toggle_channel(key)
        log.info("Changed channel setting: %s", key)

    def channel_items(self):
        filters = self.filters
        yield Item("Device", None, enabled=False, checked=lambda _: True)
        for key, name, present, active in self.rows:
            suffix = " (closed)" if not present else (" (idle)" if not active else "")
            enabled = key not in filters.hidden and (filters.allow is None or key in filters.allow)
            title = name.replace("&", "&&") + suffix
            yield Item(title, self.action(lambda k=key: self.change(k)),
                       checked=lambda _, value=enabled: value)
        yield Menu.SEPARATOR
        yield Item("Only active sessions", self.action(lambda: self.change("only_active")),
                   checked=lambda _: filters.active)
        yield Item("Open channels.json", self.action(lambda: os.startfile(CONFIG)))

    def audio(self):
        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        try:
            run_bridge(self.worker, self.observe)
        except Exception:
            log.exception("Mixer stopped unexpectedly")
            self.worker.set_status("Mixer stopped - see log and restart")
        finally:
            comtypes.CoUninitialize()

    def quit(self):
        self.worker.shutdown()
        self.icon.stop()

    def run(self):
        audio = threading.Thread(target=self.audio, name="audio")
        audio.start()
        try:
            self.icon.run()
        finally:
            self.worker.shutdown()
            audio.join()


def main():
    with single_instance() as first:
        if not first:
            return
        LOG.parent.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(level=logging.INFO,
                            format="%(asctime)s %(levelname)s %(name)s %(message)s",
                            handlers=[RotatingFileHandler(LOG, maxBytes=512 * 1024,
                                                         backupCount=3, encoding="utf8")])
        log.info("Starting Noise Mixeer")
        try:
            if not CONFIG.exists():
                write_config(DEFAULTS)
            MixerTray().run()
        except Exception:
            log.exception("Startup failed")
            raise
        finally:
            log.info("Noise Mixeer stopped")


if __name__ == "__main__":
    main()
