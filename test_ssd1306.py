"""Desktop tests for the standalone OLED driver and test pattern."""
import importlib
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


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
