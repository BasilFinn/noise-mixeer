"""Shared Pico controls and display. Run directly for the simulated mixer."""
import time
from time import ticks_ms, ticks_diff, ticks_add
import display_config as config

TURN = "volume"
HELD_TURN = "select"
SHORT_PRESS = "mute"
STEP = 1
DIRECTION = 1
COUNTS_PER_DETENT = 4
DEBOUNCE_MS = 35
SHORT_PRESS_MS = 600

IDLE_MS = 0         # Optional delay after the last input before drawing.
MIN_UPDATE_MS = 0   # BUSY still prevents overlapping e-ink updates.
EINK_TIMINGS = False  # Print per-stage microseconds for partial updates.
SLEEP_AFTER_MS = 5000
PARTIALS_BEFORE_FULL = 30
FAKE_CONNECTED = True
DEBUG = True
ICON_SIZE = 32  # Dimensions of a monochrome ICON message.

# ID, label, percentage, muted. No Windows audio changes in this demo.
DEMO = (
    ("device", "Device", 40, False),
    ("chrome", "Chrome", 65, False),
    ("spotify", "Spotify", 32, False),
    ("discord", "Discord", 80, True),
    ("game", "Space Adventure", 100, False),
    ("vlc", "VLC", 0, False),
    ("system", "System sounds", 25, False),
)


class Mixer:
    def __init__(self, channels, link=None, slots=config.EINK_CHANNELS):
        self.slots = slots
        self.link = link
        self.icons = {}
        self.channels = []
        self.selected = None
        self.top = 0
        self.replace(channels)

    def index(self, key):
        for i, row in enumerate(self.channels):
            if row[0] == key:
                return i
        return -1

    def replace(self, channels):
        old = self.channels
        pos = self.index(self.selected)
        self.channels = channels
        for key in list(self.icons):
            if self.index(key) < 0:
                del self.icons[key]
        if self.index(self.selected) < 0:
            self.selected = channels[0][0] if channels else None
            # Prefer the next surviving neighbor when two are equally close.
            if pos >= 0 and channels:
                for distance in range(1, len(old)):
                    for i in (pos + distance, pos - distance):
                        if 0 <= i < len(old) and self.index(old[i][0]) >= 0:
                            self.selected = old[i][0]
                            self.scroll()
                            return
        self.scroll()

    def scroll(self):
        i = self.index(self.selected)
        self.top = max(0, min(self.top, i, len(self.channels) - self.slots))
        self.top = max(self.top, i - self.slots + 1)

    def act(self, action, steps=1):
        i = self.index(self.selected)
        if i < 0:
            return
        key, name, volume, muted = self.channels[i]
        if action == "select":
            i = max(0, min(len(self.channels) - 1, i + steps))
            self.selected = self.channels[i][0]
            self.scroll()
        else:
            if action == "volume":
                volume = max(0, min(100, volume + steps * STEP))
            elif action == "mute":
                muted = not muted
            if self.link:
                if action == "volume":
                    self.link.change("SET", key, volume)
                elif action == "mute":
                    self.link.change("MUTE", key, int(muted))
            self.channels[i] = (key, name, volume, muted)
        if DEBUG:
            print(action, self.channels[i])

    def view(self):
        rows = []
        for row in self.channels[self.top:self.top + self.slots]:
            rows.append(row + (row[0] == self.selected, self.icons.get(row[0])))
        return rows + [None] * (self.slots - len(rows))


def draw_icon(screen, x, y, tile):
    if tile is not None:
        import framebuf
        # FrameBuffer.blit converts horizontal icon bits to the panel's format.
        screen.blit(framebuf.FrameBuffer(tile, ICON_SIZE, ICON_SIZE, framebuf.MONO_HLSB), x, y)
        return
    # Device, system sounds and apps without a usable icon.
    screen.rect(x, y, 32, 32, 0)
    screen.fill_rect(x + 6, y + 13, 5, 7, 0)
    for j in range(7):
        screen.vline(x + 11 + j, y + 13 - j, 7 + 2 * j, 0)
    screen.line(x + 21, y + 11, x + 24, y + 16, 0)
    screen.line(x + 24, y + 16, x + 21, y + 21, 0)


def bar_length(volume, span, landscape):
    length = span * volume // 100
    return max(1, length) if landscape and volume else length


def update_percent(screen, regions, anchor, y, volume, old, centered):
    label = str(volume) + "%"
    before = str(old) + "%" if old is not None else ""
    factor = 4 if centered else 8
    x = anchor - factor * len(label)
    if before and len(label) == len(before):
        # Same alignment: leave the unchanged prefix and suffix alone.
        first, end = 0, len(label)
        while first < end and before[first] == label[first]:
            first += 1
        while end > first and before[end - 1] == label[end - 1]:
            end -= 1
        x += first * 8
        label = label[first:end]
        left, width = x, len(label) * 8
    else:
        # Digit-count transitions can move every glyph, including the %.
        length = max(len(label), len(before))
        left, width = anchor - factor * length, length * 8
    if before:
        screen.fill_rect(left, y, width, 8, 1)
        regions.append((left, y, left + width, y + 8))
    screen.text(label, x, y, 0)


def draw_eink(display, bounds, row, previous, regions):
    """Only repaint a whole slot when a channel enters or leaves it."""
    screen = display.framebuffer
    left, top, right, bottom = bounds
    width, height = right - left, bottom - top
    landscape = display.landscape
    fresh = row is None or previous is None or row[0] != previous[0]
    if fresh:
        screen.fill_rect(left, top, width, height, 1)
        regions.append(bounds)
    if row is None:
        return

    _, name, volume, muted, selected, tile = row
    if landscape:
        center = left + width // 2
        ix, iy = center - 16, 12
        bx, by, span, thickness = left + 7, 71, width - 14, 7
        anchor, text_y = center, 89
        if fresh:
            screen.vline(right - 1, 10, height - 20, 0)
            screen.rect(left + 5, 69, width - 10, 11, 0)
    else:
        ix, iy = 9, top + (height - 48) // 2
        bx, by, span, thickness = 11, iy + 40, width - 16, 6
        anchor, text_y = right - 3, iy + 21
        if fresh:
            screen.hline(8, bottom - 1, width - 12, 0)
            screen.rect(9, iy + 38, width - 12, 10, 0)

    if fresh or selected != previous[4]:
        if landscape:
            marker = (left + 3, 1, right - 3, 6)
        else:
            marker = (0, top + 3, 5, bottom - 3)
        x, y, x2, y2 = marker
        screen.fill_rect(x, y, x2 - x, y2 - y, 0 if selected else 1)
        if not fresh:
            regions.append(marker)

    if fresh or tile != previous[5]:
        if not fresh:
            screen.fill_rect(ix, iy, ICON_SIZE, ICON_SIZE, 1)
            regions.append((ix, iy, ix + ICON_SIZE, iy + ICON_SIZE))
        draw_icon(screen, ix, iy, tile)

    if fresh or name != previous[1]:
        if landscape:
            label = name[:(width - 6) // 8]
            x, y = center - 4 * len(label), 51
            start, end = left + 1, right - 1
        else:
            label = name[:(width - 46) // 8]
            x, y = 46, iy + 2
            start, end = x, right
        if not fresh:
            screen.fill_rect(start, y, end - start, 8, 1)
            regions.append((start, y, end, y + 8))
        screen.text(label, x, y, 0)

    if fresh or muted != previous[3]:
        if landscape:
            screen.fill_rect(center - 19, 105, 38, 16, 0 if muted else 1)
            if muted:
                screen.text("MUTE", center - 16, 109, 1)
            indicator = (center - 19, 105, center + 19, 121)
        else:
            screen.fill_rect(46, iy + 21, 32, 8, 1)
            if muted:
                screen.text("MUTE", 46, iy + 21, 0)
            indicator = (46, iy + 21, 78, iy + 29)
        if not fresh:
            regions.append(indicator)

    if fresh or volume != previous[2]:
        old = None if fresh else previous[2]
        before = bar_length(old or 0, span, landscape)
        after = bar_length(volume, span, landscape)
        if before != after:
            x = bx + min(before, after)
            size = abs(after - before)
            screen.fill_rect(x, by, size, thickness, 0 if before < after else 1)
            if not fresh:
                regions.append((x, by, x + size, by + thickness))
        update_percent(screen, regions, anchor, text_y, volume, old, landscape)


def compact_layout(display):
    # The large landscape tiles require 128 vertical pixels.
    return display.height < 4 * ICON_SIZE


def visible_channels(display):
    if compact_layout(display):
        return max(1, display.height // ICON_SIZE)
    return config.EINK_CHANNELS


def draw_compact(screen, top, width, height, row):
    screen.fill_rect(0, top, width, height, 0)
    if row is None:
        return
    _, name, volume, muted, selected, tile = row
    if selected:
        screen.fill_rect(0, top + 1, 3, height - 2, 1)
    icon_y = top + (height - ICON_SIZE) // 2
    if tile is None:
        screen.fill_rect(5, icon_y, ICON_SIZE, ICON_SIZE, 1)
    draw_icon(screen, 5, icon_y, tile)

    left, right = 5 + ICON_SIZE + 4, width - 1
    name_end = right
    if muted:
        screen.fill_rect(right - 12, top + 1, 12, 12, 1)
        screen.text("M", right - 10, top + 3, 0)
        name_end -= 14
    screen.text(name[:(name_end - left) // 8], left, top + 3, 1)
    label = str(volume) + "%"
    y = top + height - 12
    bar_width = right - left - 36  # Reserve space for "100%" and a gap.
    screen.rect(left, y, bar_width, 8, 1)
    if volume:
        screen.fill_rect(left + 2, y + 2, max(1, (bar_width - 4) * volume // 100), 4, 1)
    screen.text(label, right - len(label) * 8, y, 1)


# https://github.com/BasilFinn/noise-mixeer/releases
# QR version 3-L, one 29-bit row per integer, leftmost module first.
REPO_QR = (
    0x1fdf447f, 0x1040d641, 0x174fe05d, 0x1744b85d, 0x1740965d,
    0x104a0941, 0x1fd5557f, 0x0018d700, 0x1b495241, 0x0c2676b6,
    0x00da3134, 0x16114ee9, 0x1f6e3361, 0x0106fe7f, 0x04e8e7d5,
    0x12353235, 0x0b6bb388, 0x181c6616, 0x1d666219, 0x18b8c64c,
    0x1eed19fe, 0x0016ed18, 0x1fcbb358, 0x10466f10, 0x175117fb,
    0x175abc83, 0x174839b7, 0x1054606d, 0x1fdf8350,
)


def draw_repo_qr(screen, cx, cy, scale):
    # Always use black on white, including a four-module clear border.
    size = len(REPO_QR)
    side = (size + 8) * scale
    x, y = cx - side // 2, cy - side // 2
    screen.fill_rect(x, y, side, side, 1)
    x += 4 * scale
    y += 4 * scale
    for row in REPO_QR:
        for bit in range(size):
            if row & (1 << bit):
                screen.fill_rect(x + (size - 1 - bit) * scale, y, scale, scale, 0)
        y += scale


def draw_offline(display):
    screen = display.framebuffer
    w, h = display.width, display.height
    title = "noise-mixeer"
    if compact_layout(display):
        screen.text(title, (w - len(title) * 8) // 2, 4, 1)
        screen.hline(4, 15, w - 8, 1)
        cx = (w - 44) // 2
        for i, line in enumerate(("host", "not", "detected")):
            screen.text(line, cx - 4 * len(line), 24 + i * 12, 1)
        draw_repo_qr(screen, w - 24, 40, 1)
        return

    if display.landscape:
        cx, cy = (w - h) // 2, h // 2
        draw_repo_qr(screen, w - h // 2, cy, 3)
        lines = ("host not detected",)
    else:
        cx, cy = w // 2, h // 4
        draw_repo_qr(screen, cx, h * 2 // 3, 3)
        lines = ("host", "not detected")
    screen.fill_rect(cx - 56, cy - 22, 112, 22, 0)
    screen.text(title, cx - 4 * len(title), cy - 15, 1)
    for i, line in enumerate(lines):
        screen.text(line, cx - 4 * len(line), cy + 12 + i * 12, 0)


def redraw(display, rows, previous):
    screen = display.framebuffer
    width, height = display.width, display.height
    slots = len(rows)
    compact = compact_layout(display)
    full = previous is None or bool(previous[0]) != bool(rows[0])
    if full:
        screen.fill(0 if compact else 1)
        if not rows[0]:
            draw_offline(display)
            return [(0, 0, width, height)]
    regions = []
    for i, row in enumerate(rows):
        if not full and row == previous[i]:
            continue
        if display.landscape and not compact:
            left, right = i * width // slots, (i + 1) * width // slots
            bounds = (left, 0, right, height)
        else:
            row_height = height // slots
            top = i * row_height
            bounds = (0, top, width, top + row_height)
        if compact:
            draw_compact(screen, top, width, row_height, row)
            regions.append(bounds)
        else:
            draw_eink(display, bounds, row, None if full else previous[i], regions)
    return [(0, 0, width, height)] if full else regions


class Controls:
    def __init__(self):
        self.down = self.turned = False
        self.releasing = None
        self.remainder = 0

    def update(self, mixer, now, pressed, counts):
        # Latch on press so the first held detent cannot adjust volume.
        if pressed:
            self.releasing = None
            if not self.down:
                self.down = True
                self.turned = False
                self.started = now
                self.remainder = 0
        elif self.down:
            if self.releasing is None:
                self.releasing = now
            elif ticks_diff(now, self.releasing) >= DEBOUNCE_MS:
                duration = ticks_diff(self.releasing, self.started)
                self.down = False
                self.remainder = 0
                if not self.turned and DEBOUNCE_MS <= duration <= SHORT_PRESS_MS:
                    mixer.act(SHORT_PRESS)
                    return True

        if counts:
            self.remainder += counts * DIRECTION
            steps = abs(self.remainder) // COUNTS_PER_DETENT
            if self.remainder < 0:
                steps = -steps
            self.remainder -= steps * COUNTS_PER_DETENT
            if steps:
                self.turned |= self.down
                mixer.act(HELD_TURN if self.down else TURN, steps)
        return bool(counts)


class OledIdle:
    """Adjust contrast and power without clearing the OLED's display RAM."""

    def __init__(self, display, now):
        self.display = display
        self.last_activity = now
        self.dimmed = self.off = False

    def tick(self, now, active):
        if active:
            self.last_activity = now
            if self.dimmed:
                self.display.set_contrast(config.OLED_CONTRAST)
                self.dimmed = False
            if self.off:
                self.display.wake()
                self.off = False
        elif not self.off:
            idle = ticks_diff(now, self.last_activity)
            if idle >= config.OLED_OFF_MS:
                self.display.sleep()
                self.off = True
            elif not self.dimmed and idle >= config.OLED_DIM_MS:
                self.display.set_contrast(config.OLED_CONTRAST * config.OLED_DIM_PERCENT // 100)
                self.dimmed = True


class FastRefresh:
    """Start immediately. Keep only the latest pending view during transfer."""

    def __init__(self, display):
        self.display = display
        self.displayed = self.work = None
        self.dirty = True

    def tick(self, mixer, now, changed):
        if changed:
            self.dirty = True
        if self.work is None and self.dirty:
            self.dirty = False
            target = mixer.view()
            if target != self.displayed:
                regions = redraw(self.display, target, self.displayed)
                self.displayed = target
                self.work = self.display.show_steps(regions)
        if self.work is not None:
            try:
                next(self.work)
            except StopIteration:
                self.work = None


class EinkRefresh:
    """Advance one step at a time so BUSY never stalls USB or the knobs."""

    def __init__(self, display, now):
        self.display = display
        self.started = self.last_input = self.due = now
        self.last_update = ticks_add(now, -MIN_UPDATE_MS)
        self.displayed = self.work = None
        self.awake = self.dirty = False
        self.partials = 0

    def advance(self):
        try:
            self.due = ticks_add(ticks_ms(), next(self.work))
        except StopIteration:
            self.work = None
            self.awake = self.action in ("wake", "partial")
            if self.action == "partial":
                self.displayed = self.target
                self.partials += 1
                if EINK_TIMINGS:
                    d = self.display
                    d.timing = False
                    total = ticks_diff(time.ticks_us(), self.begin_us)
                    print("EPD us draw=%d rotate=%d spi=%d panel=%d total=%d" %
                          (self.draw_us, d.rotation_us, d.spi_us, d.panel_us, total))
            elif self.action == "wake" and EINK_TIMINGS:
                print("EPD us wake=%d" % ticks_diff(time.ticks_us(), self.begin_us))
            elif self.action == "clean":
                self.partials = 0
            if DEBUG:
                print("EPD finished", self.action)

    def tick(self, mixer, now, changed):
        if changed:
            self.last_input = now
            self.dirty = True

        if self.displayed is None:
            # Give the first snapshot time to arrive before drawing offline.
            if mixer.link and not mixer.channels and ticks_diff(now, self.started) < 1500:
                return
            self.displayed = mixer.view()
            redraw(self.display, self.displayed, None)
            self.work = self.display.refresh_steps()
            self.action = "startup"
            self.dirty = False
            self.due = now

        if self.work is not None:
            if ticks_diff(now, self.due) >= 0:
                self.advance()
            return

        idle = ticks_diff(now, self.last_input)
        if idle < IDLE_MS:
            return
        self.due = now
        if self.dirty and (self.last_update is None or
                           ticks_diff(now, self.last_update) >= MIN_UPDATE_MS):
            self.target = mixer.view()
            if self.target == self.displayed:
                self.dirty = False
            elif not self.awake:
                self.action = "wake"
                if EINK_TIMINGS:
                    self.begin_us = time.ticks_us()
                self.work = self.display.wake_steps()
            else:
                if EINK_TIMINGS:
                    self.begin_us = time.ticks_us()
                regions = redraw(self.display, self.target, self.displayed)
                if EINK_TIMINGS:
                    self.draw_us = ticks_diff(time.ticks_us(), self.begin_us)
                    self.display.rotation_us = self.display.spi_us = 0
                    self.display.timing = True
                self.action = "partial"
                self.work = self.display.partial_steps(regions)
                self.dirty = False
                self.last_update = now
                if DEBUG:
                    print("EPD changed regions", len(regions))
        elif self.awake and not self.dirty and idle >= SLEEP_AFTER_MS:
            clean = self.partials >= PARTIALS_BEFORE_FULL
            self.last_update = None
            self.action = "clean" if clean else "sleep"
            self.work = self.display.idle_steps(clean)


TRANSITIONS = (0, -1, 1, 0, 1, 0, 0, -1, -1, 0, 0, 1, 0, 1, -1, 0)
pending = 0


def encoder_irq(pin):
    global previous, pending
    current = (a() << 1) | b()
    pending += TRANSITIONS[(previous << 2) | current]
    previous = current


def run(link=None):
    from machine import Pin, disable_irq, enable_irq
    global a, b, previous, pending
    a = Pin(10, Pin.IN, Pin.PULL_UP)
    b = Pin(11, Pin.IN, Pin.PULL_UP)
    button = Pin(12, Pin.IN, Pin.PULL_UP)
    led = Pin(25, Pin.OUT, value=0)
    display = config.create_display()
    slots = visible_channels(display)
    mixer = Mixer(list(DEMO) if FAKE_CONNECTED and not link else [], link, slots)
    controls = Controls()
    blink = ticks_ms()
    if display.fast_refresh and not display.needs_idle_refresh:
        refresh = FastRefresh(display)
        idle = OledIdle(display, blink)
    else:
        refresh = EinkRefresh(display, blink)
        idle = None
    if link:
        link.start(blink)
    previous = (a() << 1) | b()
    edges = Pin.IRQ_RISING | Pin.IRQ_FALLING
    if DEBUG:
        columns = display.landscape and not compact_layout(display)
        print("Mixer", slots, "columns" if columns else "rows")
    a.irq(handler=encoder_irq, trigger=edges, hard=True)
    b.irq(handler=encoder_irq, trigger=edges, hard=True)
    try:
        while True:
            now = ticks_ms()
            if ticks_diff(now, blink) >= 500:
                led.toggle()
                blink = now
            counts = 0
            if pending:
                state = disable_irq()
                counts = pending
                pending = 0
                enable_irq(state)
            was_down = controls.down
            changed = controls.update(mixer, now, not button(), counts)
            active = changed or was_down != controls.down
            if link and link.service(mixer, now):
                changed = True
                active = active or link.activity
            if idle:
                idle.tick(now, active)
            refresh.tick(mixer, now, changed)
    finally:
        a.irq(handler=None)
        b.irq(handler=None)


if __name__ == "__main__":
    run()
