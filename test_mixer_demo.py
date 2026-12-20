"""Desktop checks for the Pico demo. No serial port or hardware required."""
import time
import unittest
from unittest.mock import Mock, patch

with patch.multiple(time, create=True, ticks_ms=lambda: 0,
                    ticks_add=int.__add__, ticks_diff=int.__sub__):
    import mixer_demo as ui


class DemoTests(unittest.TestCase):
    def setUp(self):
        ui.DEBUG = False
        self.mixer = ui.Mixer(list(ui.DEMO))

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
        self.assertEqual(m.view(), [None] * ui.ROWS)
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
        screen = Mock()
        m.act("volume", 1)
        self.assertEqual(ui.redraw(screen, m.view(), old), [(0, 0, 74, 128)])
        old = m.view()
        m.act("select", 1)
        self.assertEqual(len(ui.redraw(screen, m.view(), old)), 2)
        m.act("select", 99)
        self.assertEqual(m.view()[-1][0], "system")
        m.act("select", -99)
        self.assertEqual(m.view()[0][0], "device")
        self.assertEqual(ui.redraw(screen, m.view(), m.view()), [])

    def test_column_updates(self):
        m = self.mixer
        for count in (3, 4, 5):
            with patch.multiple(ui, ROWS=count, HORIZONTAL=True):
                screen = Mock()
                old = m.view()
                for i in range(count):
                    m.act("mute")
                    bounds = (i * 296 // count, 0, (i + 1) * 296 // count, 128)
                    self.assertEqual(ui.redraw(screen, m.view(), old), [bounds])
                    m.act("select", 1)
                    old = m.view()
                m.act("select", -99)

    def test_layout_bounds(self):
        for count in (3, 4, 5):
            for horizontal in (True, False):
                width, height = (296, 128) if horizontal else (128, 296)
                screen = Mock()
                with patch.multiple(ui, ROWS=count, ROW_HEIGHT=296 // count, HORIZONTAL=horizontal):
                    ui.redraw(screen, self.mixer.view(), None)
                for name, args, _ in screen.method_calls:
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

        screen = Mock()
        screen.refresh_steps.return_value = iter([50])
        screen.wake_steps.return_value = iter([50])
        screen.partial_steps.side_effect = partial
        screen.idle_steps.return_value = iter([100])
        modules = {"machine": Mock(Pin=Pin), "epd": Mock(EPD=lambda **kw: screen)}
        with patch.dict("sys.modules", modules), patch.object(ui, "ticks_ms", clock):
            with patch("builtins.print"), self.assertRaises(EndDemo):
                ui.run()
        self.assertEqual(len(events), 2)
        self.assertGreaterEqual(events[0][0], 700)
        self.assertGreaterEqual(events[1][0] - events[0][0], 600)
        self.assertEqual(events[1][1], [(0, 0, 74, 128)])
        screen.idle_steps.assert_called_once_with(False)
