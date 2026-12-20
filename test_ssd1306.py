"""Desktop tests for the standalone OLED driver and test pattern."""
import hashlib
import importlib
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import display_config
with patch.multiple(time, create=True, ticks_ms=lambda: 0,
                    ticks_add=int.__add__, ticks_diff=int.__sub__):
    import mixer_demo as ui


class Frame:
    """Model the two pixel formats used in the test pattern."""
    def __init__(self, data, width, height, fmt):
        self.data = data
        self.w, self.h, self.fmt = width, height, fmt
        self.labels = []

    def pixel(self, x, y, color=None):
        assert 0 <= x < self.w and 0 <= y < self.h
        if self.fmt == "VLSB":
            offset = (y // 8) * self.w + x
            mask = 1 << (y % 8)
        else:
            assert self.fmt == "HLSB"
            offset = (y * self.w + x) // 8
            mask = 128 >> (x % 8)
        if color is None:
            return int(bool(self.data[offset] & mask))
        if color:
            self.data[offset] |= mask
        else:
            self.data[offset] &= ~mask

    def fill_rect(self, x, y, w, h, color):
        for j in range(y, y + h):
            for i in range(x, x + w):
                self.pixel(i, j, color)

    def fill(self, color):
        self.fill_rect(0, 0, self.w, self.h, color)

    def vline(self, x, y, h, color):
        self.fill_rect(x, y, 1, h, color)

    def hline(self, x, y, w, color):
        self.fill_rect(x, y, w, 1, color)

    def line(self, x, y, x2, y2, color):
        steps = max(abs(x2 - x), abs(y2 - y), 1)
        for i in range(steps + 1):
            self.pixel(x + (x2 - x) * i // steps, y + (y2 - y) * i // steps, color)

    def rect(self, x, y, w, h, color):
        self.hline(x, y, w, color)
        self.hline(x, y + h - 1, w, color)
        self.vline(x, y, h, color)
        self.vline(x + w - 1, y, h, color)

    def text(self, label, x, y, color):
        assert x + len(label) * 8 <= self.w and y + 8 <= self.h
        self.labels.append(label)

    def blit(self, tile, x, y):
        for j in range(tile.h):
            for i in range(tile.w):
                self.pixel(x + i, y + j, tile.pixel(i, j))


class OledTests(unittest.TestCase):
    def setUp(self):
        self.bus = Mock()
        self.bus.scan.return_value = [0x3C]
        self.writes = []
        self.bus.writeto.side_effect = lambda addr, buf: self.writes.append((addr, bytes(buf)))
        self.bus.writevto.side_effect = lambda addr, parts: self.writes.append((addr, b"".join(parts)))
        self.i2c = Mock(return_value=self.bus)
        modules = {
            "machine": SimpleNamespace(I2C=self.i2c, Pin=int),
            "framebuf": SimpleNamespace(FrameBuffer=Frame, MONO_VLSB="VLSB", MONO_HLSB="HLSB"),
        }
        mocks = patch.dict(sys.modules, modules)
        mocks.start()
        self.addCleanup(mocks.stop)
        self.driver = importlib.import_module("ssd1306").SSD1306
        self.draw = importlib.import_module("oled_test").draw_test

    def test_scan_rotation_and_power(self):
        self.bus.scan.return_value = [0x20, 0x3D]
        display = self.driver(rotation=180, frequency=100000)
        self.i2c.assert_called_once_with(0, sda=4, scl=5, freq=100000)
        self.assertTrue(all(addr == 0x3D for addr, _ in self.writes))
        self.assertIn(bytes([0xA0, 0xC0]), self.writes[0][1])
        self.assertEqual(self.writes[-1][1], bytes([0, 0xAF]))
        display.sleep()
        self.assertEqual(self.writes[-1][1], bytes([0, 0xAE]))
        self.bus.scan.return_value = [0x3D, 0x3C]
        self.assertEqual(self.driver().address, 0x3C)

    def test_invalid_rotation_and_absent_device(self):
        with self.assertRaises(ValueError):
            self.driver(rotation=90)
        self.i2c.assert_not_called()
        for found in ([], [0x20]):
            self.bus.scan.return_value = found
            with self.assertRaisesRegex(OSError, "I2C0 scan"):
                self.driver()
        self.assertEqual(self.writes, [])

    def test_idle_transitions_preserve_image_and_send_commands_once(self):
        display = self.driver()
        display.pixel(12, 12, 1)
        idle = ui.OledIdle(display, 100)
        self.writes.clear()
        for now in (100, 30099):
            idle.tick(now, False)
        self.assertFalse(self.writes)
        for now in (30100, 30101, 300099):
            idle.tick(now, False)
        self.assertEqual(self.writes, [(0x3C, b"\x00\x81\x13")])
        for now in (300100, 300101):
            idle.tick(now, False)
        self.assertEqual(self.writes[1:], [(0x3C, b"\x00\xae")])
        idle.tick(300102, True)
        idle.tick(300103, True)
        self.assertEqual(self.writes[2:], [(0x3C, b"\x00\x81\x7f"), (0x3C, b"\x00\xaf")])
        self.assertEqual(display.pixel(12, 12), 1)

    def test_custom_contrast_and_idle_reset_across_tick_wrap(self):
        with patch.multiple(display_config, DISPLAY="oled", OLED_CONTRAST=80,
                            OLED_DIM_PERCENT=25, OLED_DIM_MS=10, OLED_OFF_MS=40), \
                patch.object(ui, "ticks_diff", lambda a, b: (a - b + 128) % 256 - 128):
            display = display_config.create_display()
            self.assertIn(bytes([0x81, 80]), self.writes[0][1])
            idle = ui.OledIdle(display, 250)
            self.writes.clear()
            idle.tick(3, False)
            self.assertFalse(self.writes)
            idle.tick(4, False)
            idle.tick(5, True)
            idle.tick(14, False)
            self.assertEqual(self.writes, [(0x3C, bytes([0, 0x81, 20])),
                                           (0x3C, bytes([0, 0x81, 80]))])
            idle.tick(45, False)
            self.assertEqual(self.writes[-1], (0x3C, b"\x00\xae"))

    def test_button_press_and_encoder_edge_wake_without_swallowing_input(self):
        pins = {}
        now = 0

        def pin(number, *args, **kwargs):
            pins[number] = Mock(return_value=1)
            return pins[number]

        def clock():
            nonlocal now
            if now == 2:
                pins[12].return_value = 0
            if now == 3:
                pins[12].return_value = 1
            if now == 6:
                ui.pending = 1
            if now == 7:
                ui.pending = ui.COUNTS_PER_DETENT - 1
            if now == 8:
                raise StopIteration
            now += 1
            return (0, 100, 200, 240, 280, 400, 450, 470)[now - 1]

        screen = self.driver()
        actions = []
        machine = Mock(Pin=Mock(side_effect=pin))
        machine.Pin.IRQ_RISING = 1
        machine.Pin.IRQ_FALLING = 2
        with patch.dict(sys.modules, {"machine": machine}), \
                patch.multiple(display_config, create_display=lambda: screen,
                               OLED_DIM_MS=25, OLED_OFF_MS=75), \
                patch.multiple(ui, ticks_ms=clock, pending=0, DEBUG=False), \
                patch.object(ui.Mixer, "act", side_effect=lambda *args: actions.append(args)), \
                patch.object(screen, "wake", side_effect=lambda: actions.append(("wake", now))):
            with self.assertRaises(StopIteration):
                ui.run()
        self.assertEqual(actions, [("wake", 3), ("mute",), ("wake", 7), ("volume", 1)])

    def test_one_page_per_step(self):
        display = self.driver()
        self.assertIs(display.framebuffer, display)
        self.assertEqual(len(display.buffer), 1024)
        self.assertTrue(display.fast_refresh)
        self.assertFalse(display.needs_idle_refresh)
        self.assertIn(bytes([0x20, 2, 0xA1, 0xC8]), self.writes[0][1])
        self.writes.clear()
        for page in range(8):
            display.pixel(page, page * 8 + page, 1)
        steps = display.show_steps()
        for page in range(8):
            self.assertEqual(next(steps), 0)
            self.assertEqual(len(self.writes), 2 * (page + 1))
            self.assertEqual(self.writes[-2][1], bytes([0, 0xB0 + page, 0, 0x10]))
            expected = bytearray(129)
            expected[0] = 0x40
            expected[1 + page] = 1 << page
            self.assertEqual(self.writes[-1][1], expected)
        with self.assertRaises(StopIteration):
            next(steps)

    def test_pattern_transfers_icon_and_border(self):
        display = self.driver()
        self.draw(display)
        display.show()
        self.assertEqual(display.labels, ["PICO MIXER", "SSD1306", "0x3C", "75%"])
        data = b"".join(buf[1:] for _, buf in self.writes[-16:] if buf[0] == 0x40)
        self.assertEqual(len(data), 1024)
        self.assertEqual(data[:1], bytes([255]))
        self.assertEqual(data[-1:], bytes([255]))
        # First icon column is white, the triangle's broad edge is on the left.
        self.assertEqual(data[4*128 + 6], 255)
        self.assertEqual(data[4*128 + 15], 0)
        self.assertEqual(data[4*128 + 30], 255)
        self.assertEqual(data[5*128 + 30], 254)

    def test_live_layout_icons_and_scroll(self):
        with patch.object(display_config, "DISPLAY", "oled"):
            display = display_config.create_display()
        self.assertEqual(ui.visible_channels(display), 2)
        mixer = ui.Mixer(list(ui.DEMO), slots=2)
        mixer.icons["chrome"] = bytearray([0x80, 0, 0, 1] + [0] * 124)
        old = mixer.view()
        ui.redraw(display, old, None)
        self.assertEqual(display.labels, ["Device", "40%", "Chrome", "65%"])
        self.assertEqual(display.pixel(0, 10), 1)
        self.assertEqual(display.pixel(0, 42), 0)
        self.assertEqual(display.pixel(5, 32), 1)
        self.assertEqual(display.pixel(6, 32), 0)
        self.assertEqual(display.pixel(36, 32), 1)
        with patch.object(ui, "DEBUG", False):
            mixer.act("select", 4)
        self.assertEqual(mixer.selected, "game")
        self.assertEqual(mixer.top, 3)
        display.labels.clear()
        ui.redraw(display, mixer.view(), old)
        self.assertEqual(display.pixel(0, 42), 1)
        self.assertIn("M", display.labels)
        self.assertIn("100%", display.labels)
        old = mixer.view()
        mixer.replace([])
        ui.redraw(display, mixer.view(), old)
        self.assertEqual(" ".join(display.labels[-4:]), "noise-mixeer not detected on pc")
        self.assertEqual(display.pixel(0, 42), 0)

    def test_offline_message_and_qr_on_all_layouts(self):
        for w, h, cx, cy, scale in ((128, 64, 104, 40, 1),
                                    (296, 128, 232, 64, 3),
                                    (128, 296, 64, 197, 3)):
            screen = Frame(bytearray(w * h // 8), w, h, "VLSB" if w > h else "HLSB")
            display = SimpleNamespace(width=w, height=h, landscape=w > h, framebuffer=screen)
            offline = [None] * ui.visible_channels(display)
            self.assertEqual(ui.redraw(display, offline, None), [(0, 0, w, h)])
            self.assertEqual(" ".join(screen.labels), "noise-mixeer not detected on pc")
            self.assertEqual(ui.redraw(display, offline, offline), [])

            # Check every module including the white border against the verified QR.
            side = 37 * scale
            x, y = cx - side // 2, cy - side // 2
            modules = bytearray()
            for j in range(37):
                for i in range(37):
                    colors = {screen.pixel(x + i * scale + a, y + j * scale + b)
                              for a in range(scale) for b in range(scale)}
                    self.assertEqual(len(colors), 1)
                    if 4 <= i < 33 and 4 <= j < 33:
                        modules.append(1 - colors.pop())
                    else:
                        self.assertEqual(colors, {1})
            self.assertEqual(hashlib.sha256(modules).hexdigest(),
                             "6d0979fb16a9a978aa1c34a96bf9dc2c0f7f3ccd309df92440e22a6cc06be2f3")
            live = ui.Mixer(list(ui.DEMO), slots=len(offline)).view()
            self.assertEqual(ui.redraw(display, live, offline), [(0, 0, w, h)])
            expected = Frame(bytearray(w * h // 8), w, h, screen.fmt)
            display.framebuffer = expected
            ui.redraw(display, live, None)
            self.assertEqual(screen.data, expected.data)

    def test_immediate_coalesced_refresh_and_changed_pages(self):
        display = self.driver()
        mixer = ui.Mixer(list(ui.DEMO), slots=2)
        refresh = ui.FastRefresh(display)
        self.writes.clear()
        refresh.tick(mixer, 0, False)
        self.assertEqual(len(self.writes), 2)  # First page, without an idle wait.
        for tick in range(1, 30):
            if tick in (1, 2, 3):
                mixer.channels[1] = ("chrome", "Chrome", tick, False)
            refresh.tick(mixer, tick, tick <= 3)
        pages = [cmd[1] - 0xB0 for _, cmd in self.writes if cmd[0] == 0]
        self.assertEqual(pages, list(range(8)) + [4, 5, 6, 7])
        self.assertEqual(refresh.displayed[1][2], 3)
        self.writes.clear()
        refresh.tick(mixer, 10000, True)
        self.assertFalse(self.writes)
