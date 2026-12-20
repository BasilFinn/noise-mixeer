"""Desktop checks for the Pico demo. No serial port or hardware required."""
import time
import unittest
import display_config
from unittest.mock import Mock, patch

with patch.multiple(time, create=True, ticks_ms=lambda: 0,
                    ticks_add=int.__add__, ticks_diff=int.__sub__):
    import mixer_demo as ui


def panel(horizontal=True):
    width, height = (296, 128) if horizontal else (128, 296)
    return Mock(width=width, height=height, landscape=horizontal,
                fast_refresh=False, needs_idle_refresh=True)


class DemoTests(unittest.TestCase):
    def setUp(self):
        ui.DEBUG = False
        self.mixer = ui.Mixer(list(ui.DEMO))

    def test_eink_interface_uses_one_buffer_and_no_i2c(self):
        class FrameBuffer:
            def __init__(self, data, width, height, fmt):
                self.data = data
                self.fmt = fmt

        modules = {"machine": Mock(), "framebuf": Mock(FrameBuffer=FrameBuffer)}
        with patch.dict("sys.modules", modules), patch.multiple(
                time, create=True, sleep_ms=Mock(), ticks_ms=lambda: 0, ticks_diff=int.__sub__):
            for horizontal in (True, False):
                with patch.multiple(display_config, DISPLAY="eink", EINK_LANDSCAPE=horizontal):
                    display = display_config.create_display()
                expected = (296, 128) if horizontal else (128, 296)
                self.assertEqual((display.width, display.height), expected)
                self.assertIs(display.framebuffer, display)
                self.assertIs(display.data, display.buffer)
                fb = modules["framebuf"]
                self.assertIs(display.fmt, fb.MONO_VLSB if horizontal else fb.MONO_HLSB)
                self.assertEqual(len(display.buffer), 4736)
                self.assertFalse(display.fast_refresh)
                self.assertTrue(display.needs_idle_refresh)
                for method in (display.show, display.sleep, display.wake):
                    self.assertTrue(callable(method))
            modules["machine"].I2C.assert_not_called()
            time.sleep_ms.assert_not_called()

    def test_landscape_transfer_matches_clockwise_rotation(self):
        modules = {"machine": Mock(), "framebuf": Mock(FrameBuffer=object)}
        with patch.dict("sys.modules", modules), patch.multiple(
                time, create=True, sleep_ms=Mock(), ticks_ms=lambda: 0, ticks_diff=int.__sub__):
            from epd import _landscape_steps
        screen = panel()
        screen.timing = False
        screen.buffer = bytearray((i * 37 + i // 296) % 256 for i in range(4736))
        for first, end, top, bottom in ((0, 16, 0, 296), (3, 5, 33, 41), (0, 1, 3, 71)):
            blocks = []
            list(_landscape_steps(screen, lambda b: blocks.append(bytes(b)),
                                  first, end, top, bottom))
            expected = bytes(screen.buffer[(15 - col) * 296 + x]
                             for x in range(top, bottom) for col in range(first, end))
            self.assertEqual(b"".join(blocks), expected)
            self.assertTrue(all(0 < len(b) <= 256 for b in blocks))

    def test_idle_cleanup_only_after_threshold_and_inactivity(self):
        screen = panel()
        screen.refresh_steps.return_value = iter([])
        screen.wake_steps.return_value = iter([])
        screen.partial_steps.side_effect = lambda regions: iter([])
        screen.idle_steps.return_value = iter([])
        refresh = ui.EinkRefresh(screen, 0)
        refresh.tick(self.mixer, 0, False)
        for n in range(ui.PARTIALS_BEFORE_FULL):
            now = 1000 * (n + 1)
            self.mixer.act("volume")
            refresh.tick(self.mixer, now, True)
            for offset in range(5):
                refresh.tick(self.mixer, now + ui.IDLE_MS + offset, False)
        self.assertEqual(screen.partial_steps.call_count, ui.PARTIALS_BEFORE_FULL)
        refresh.tick(self.mixer, now + ui.SLEEP_AFTER_MS - 1, False)
        screen.idle_steps.assert_not_called()
        refresh.tick(self.mixer, now + ui.SLEEP_AFTER_MS, False)
        screen.idle_steps.assert_called_once_with(True)

    def test_selection_survives_insertion_and_follows_neighbor(self):
        m = self.mixer
        m.act("select", 2)
        rows = m.channels[:]
        rows.insert(1, ("new", "New", 12, False))
        m.replace(rows)
        self.assertEqual(m.selected, "spotify")
        m.replace([r for r in rows if r[0] not in ("spotify", "chrome")])
        self.assertEqual(m.selected, "discord")
        m.replace([])
        self.assertEqual(m.view(), [None] * m.slots)
        m.replace(list(ui.DEMO))
        self.assertEqual(m.selected, "device")

    def test_press_turn_bounce_and_tap(self):
        m = self.mixer
        update = ui.Controls().update
        for t, down, count in [(0, True, 0), (4, False, 0), (8, True, 2),
                               (30, True, 2), (90, False, 0), (140, False, 0)]:
            update(m, t, down, count)
        self.assertEqual(m.selected, "chrome")
        self.assertEqual(m.channels, list(ui.DEMO))
        for t, down in [(200, True), (290, False), (295, True),
                        (300, False), (340, False), (400, False)]:
            update(m, t, down, 0)
        self.assertTrue(m.channels[1][3])
        update(m, 500, False, 400)
        self.assertEqual(m.channels[1][2], 100)
        update(m, 600, False, -404)
        self.assertEqual(m.channels[1][2], 0)

    def test_changed_rows_and_scroll(self):
        m = self.mixer
        old = m.view()
        screen = panel()
        m.act("volume", 1)
        self.assertEqual(ui.redraw(screen, m.view(), old), [(33, 89, 41, 97)])
        old = m.view()
        m.act("volume", 1)
        self.assertEqual(ui.redraw(screen, m.view(), old),
                         [(31, 71, 32, 78), (33, 89, 41, 97)])
        old = m.view()
        m.act("select", 1)
        self.assertEqual(ui.redraw(screen, m.view(), old),
                         [(3, 1, 71, 6), (77, 1, 145, 6)])
        m.act("select", 99)
        self.assertEqual(m.view()[-1][0], "system")
        m.act("select", -99)
        self.assertEqual(m.view()[0][0], "device")
        self.assertEqual(ui.redraw(screen, m.view(), m.view()), [])

    def test_column_updates(self):
        for count in (3, 4, 5):
            m = ui.Mixer(list(ui.DEMO), slots=count)
            screen = panel()
            old = m.view()
            for i in range(count):
                m.act("mute")
                center = (i * 296 // count + (i + 1) * 296 // count) // 2
                bounds = (center - 19, 105, center + 19, 121)
                self.assertEqual(ui.redraw(screen, m.view(), old), [bounds])
                m.act("select", 1)
                old = m.view()

    def test_percent_width_transition_clears_previous_label(self):
        m = self.mixer
        m.act("volume", 60)
        for horizontal, bounds in ((True, (21, 89, 53, 97)), (False, (93, 34, 125, 42))):
            for step in (-1, 1):
                old = m.view()
                m.act("volume", step)
                regions = ui.redraw(panel(horizontal), m.view(), old)
                self.assertEqual(regions[-1], bounds)

    def test_layout_bounds(self):
        for count in (3, 4, 5):
            for horizontal in (True, False):
                width, height = (296, 128) if horizontal else (128, 296)
                screen = panel(horizontal)
                mixer = ui.Mixer(list(ui.DEMO), slots=count)
                ui.redraw(screen, mixer.view(), None)
                for name, args, _ in screen.framebuffer.method_calls:
                    if name == "fill":
                        continue
                    x, y = args[:2]
                    if name == "text":
                        label, x, y, _ = args
                        w, h = len(label) * 8, 8
                    elif name == "line":
                        w, h = abs(args[2] - x) + 1, abs(args[3] - y) + 1
                        x, y = min(x, args[2]), min(y, args[3])
                    elif name == "hline":
                        w, h = args[2], 1
                    elif name == "vline":
                        w, h = 1, args[2]
                    else:
                        w, h = args[2:4]
                    self.assertTrue(0 <= x < x + w <= width, args)
                    self.assertTrue(0 <= y < y + h <= height, args)

    def test_burst_coalesces_and_input_survives_busy_panel(self):
        pins = {}
        events = []

        class Pin:
            IN = OUT = PULL_UP = IRQ_RISING = IRQ_FALLING = 1

            def __init__(self, number, *args, value=1):
                pins[number] = self
                self.value = value

            def __call__(self):
                return self.value

            def irq(self, handler, **kwargs):
                self.handler = handler

            def toggle(self):
                self.value ^= 1

        class EndDemo(Exception):
            pass

        tick = 0

        def clock():
            nonlocal tick
            tick += 1
            if tick in (100, 200, 300, 900):
                for number in (10, 11, 10, 11):
                    pin = pins[number]
                    pin.toggle()
                    pin.handler(pin)
            if tick > 8000:
                raise EndDemo()
            return tick

        def partial(regions):
            events.append((tick, regions))
            yield 500

        screen = panel()
        screen.refresh_steps.return_value = iter([50])
        screen.wake_steps.return_value = iter([50])
        screen.partial_steps.side_effect = partial
        screen.idle_steps.return_value = iter([100])
        modules = {"machine": Mock(Pin=Pin), "epd": Mock(EPD=lambda **kw: screen)}
        with patch.dict("sys.modules", modules), patch.object(ui, "ticks_ms", clock), \
                patch.object(display_config, "DISPLAY", "eink"):
            with patch("builtins.print"), self.assertRaises(EndDemo):
                ui.run()
        # First click starts promptly. Two more clicks arrive while BUSY.
        self.assertEqual(len(events), 3)
        self.assertTrue(100 <= events[0][0] < 200)
        for i in (1, 2):
            self.assertGreaterEqual(events[i][0] - events[i - 1][0], 500)
        self.assertEqual(events[1][1], [(31, 71, 32, 78), (33, 89, 41, 97)])
        self.assertEqual(events[2][1], [(32, 71, 33, 78), (33, 89, 41, 97)])
        screen.idle_steps.assert_called_once_with(False)
