"""Application icon cache, transfer and invalidation tests."""
import io
from pathlib import Path
from queue import SimpleQueue
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from app_icons import icon_for, load_tile
from channel_monitor import Channel
from mixer_bridge import Bridge, SerialWorker, packet

with patch.multiple(time, create=True, ticks_ms=lambda: 0,
                    ticks_add=int.__add__, ticks_diff=int.__sub__):
    import mixer_demo as ui
    from mixer_pico import Link, MAX_LINE

TILE = bytes(range(128))
DEVICE = Channel("device", "Device", 30, False, True)
APP = Channel("chrome", "Chrome", 40, False, True)
CHANNELS = {"device": DEVICE, "chrome": APP}


class IconTests(unittest.TestCase):
    def test_memory_disk_and_file_update(self):
        self.addCleanup(load_tile.cache_clear)
        with tempfile.TemporaryDirectory() as folder, patch("app_icons.extract_tile", return_value=TILE) as extract:
            root = Path(folder)
            app = root / "sample.exe"
            app.write_bytes(b"first")
            self.assertEqual(icon_for(app, root), TILE)
            self.assertEqual(icon_for(app, root), TILE)
            load_tile.cache_clear()
            self.assertEqual(icon_for(app, root), TILE)
            extract.assert_called_once()
            app.write_bytes(b"new version")
            self.assertEqual(icon_for(app, root), TILE)
            self.assertEqual(extract.call_count, 2)

    def test_one_icon_per_visible_channel_and_resend_on_reconnect(self):
        worker = SerialWorker()
        pool = Mock()
        pool.submit.side_effect = lambda fn, *args: fn(*args)
        bridge = Bridge(worker, pool)
        output = Mock(queue=SimpleQueue())
        output.executables.side_effect = lambda keys: {"chrome": "chrome.exe"} if "chrome" in keys else {}
        bridge.attach(output)
        worker.connected = True
        with patch("mixer_bridge.icon_for", return_value=TILE):
            for generation in (1, 2):
                worker.generation = generation
                worker.notify("HELLO|1")
                bridge.commands(CHANNELS)
                bridge.update(CHANNELS, 0)
                self.assertEqual(worker.icons.get_nowait(), (generation, "ICON|chrome|" + TILE.hex()))
                extra = dict(CHANNELS, system=Channel("system", "System", 12, False, False))
                bridge.update(extra, 1)
                bridge.update(extra, 3)
                self.assertTrue(worker.icons.empty())

    def test_bad_or_unknown_tile_is_ignored(self):
        link = Link()
        mixer = ui.Mixer([("chrome", "Chrome", 40, False)])
        link.connected = True
        for payload in ("0", "x" * 256, TILE.hex() + "00"):
            self.assertFalse(link.receive(mixer, "ICON|chrome|" + payload, 0))
        self.assertFalse(link.receive(mixer, "ICON|unknown|" + TILE.hex(), 0))
        self.assertFalse(mixer.icons)

    def test_fragmented_maximum_line_and_partial_redraw(self):
        key = "a" * 40
        mixer = ui.Mixer([])
        link = Link()
        for line in packet({"device": DEVICE, key: APP}).splitlines():
            link.receive(mixer, line, 0)
        old = mixer.view()
        msg = "ICON|" + key + "|" + TILE.hex()
        self.assertEqual(len(msg), MAX_LINE)
        source = io.StringIO(msg + "\r\n")
        link.poll = Mock()
        link.poll.poll.side_effect = lambda _: source.tell() < len(msg) + 2
        with patch("sys.stdin", source):
            for i in range(1, 5):
                self.assertFalse(link.service(mixer, i))
            self.assertTrue(link.service(mixer, 5))
        self.assertEqual(mixer.icons[key], TILE)
        self.assertFalse(link.receive(mixer, msg, 6))
        screen = Mock(width=296, height=128, landscape=True)
        with patch.dict("sys.modules", {"framebuf": Mock()}):
            self.assertEqual(ui.redraw(screen, mixer.view(), old), [(74, 0, 148, 128)])
            self.assertEqual(screen.framebuffer.blit.call_args.args[1:], (95, 12))
        mixer.replace(mixer.channels[:1])
        self.assertFalse(mixer.icons)
