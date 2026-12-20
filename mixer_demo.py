"""Shared Pico controls and display. Run directly for the simulated mixer."""
from time import ticks_ms, ticks_diff, ticks_add
from display_config import create_display, EINK_CHANNELS

TURN = "volume"
HELD_TURN = "select"
SHORT_PRESS = "mute"
STEP = 1
DIRECTION = 1
COUNTS_PER_DETENT = 4
DEBOUNCE_MS = 35
SHORT_PRESS_MS = 600

IDLE_MS = 400
MIN_UPDATE_MS = 600
SLEEP_AFTER_MS = 5000
PARTIALS_BEFORE_FULL = 30
FAKE_CONNECTED = True
DEBUG = True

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
    def __init__(self, channels, link=None, slots=EINK_CHANNELS):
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
        screen.blit(framebuf.FrameBuffer(tile, 32, 32, framebuf.MONO_HLSB), x, y)
        return
    # Device, system sounds and apps without a usable icon.
    screen.rect(x, y, 32, 32, 0)
    screen.fill_rect(x + 6, y + 13, 5, 7, 0)
    for j in range(7):
        screen.vline(x + 11 + j, y + 13 - j, 7 + 2 * j, 0)
    screen.line(x + 21, y + 11, x + 24, y + 16, 0)
    screen.line(x + 24, y + 16, x + 21, y + 21, 0)


def draw_column(screen, left, right, height, row):
    width = right - left
    center = left + width // 2
    screen.fill_rect(left, 0, width, height, 1)
    if row is not None:
        _, name, volume, muted, selected, tile = row
        screen.vline(right - 1, 10, height - 20, 0)
        if selected:
            screen.fill_rect(left + 3, 1, width - 6, 5, 0)
        draw_icon(screen, center - 16, 12, tile)
        label = name[:(width - 6) // 8]
        screen.text(label, center - 4 * len(label), 51, 0)
        screen.rect(left + 5, 69, width - 10, 11, 0)
        if volume:
            screen.fill_rect(left + 7, 71, max(1, (width - 14) * volume // 100), 7, 0)
        percent = str(volume) + "%"
        screen.text(percent, center - 4 * len(percent), 89, 0)
        if muted:
            screen.fill_rect(center - 19, 105, 38, 16, 0)
            screen.text("MUTE", center - 16, 109, 1)


def draw_row(screen, top, width, height, row):
    screen.fill_rect(0, top, width, height, 1)
    if row is None:
        return
    key, name, volume, muted, selected, tile = row
    y = top + (height - 48) // 2
    screen.hline(8, top + height - 1, width - 12, 0)
    if selected:
        screen.fill_rect(0, top + 3, 5, height - 6, 0)
    draw_icon(screen, 9, y, tile)
    screen.text(name[:(width - 46) // 8], 46, y + 2, 0)
    if muted:
        screen.text("MUTE", 46, y + 21, 0)
    label = str(volume) + "%"
    screen.text(label, width - 3 - 8 * len(label), y + 21, 0)
    screen.rect(9, y + 38, width - 12, 10, 0)
    if volume:
        screen.fill_rect(11, y + 40, (width - 16) * volume // 100, 6, 0)


def redraw(display, rows, previous):
    screen = display.framebuffer
    width, height = display.width, display.height
    slots = len(rows)
    full = previous is None or bool(previous[0]) != bool(rows[0])
    if full:
        screen.fill(1)
        if not rows[0]:
            screen.text("No PC connected", width // 2 - 60, height // 2 - 4, 0)
            return [(0, 0, width, height)]
    regions = []
    for i, row in enumerate(rows):
        if not full and row == previous[i]:
            continue
        if display.landscape:
            left, right = i * width // slots, (i + 1) * width // slots
            draw_column(screen, left, right, height, row)
            regions.append((left, 0, right, height))
        else:
            row_height = height // slots
            top = i * row_height
            draw_row(screen, top, width, row_height, row)
            regions.append((0, top, width, top + row_height))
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
                self.work = self.display.wake_steps()
            else:
                regions = redraw(self.display, self.target, self.displayed)
                self.action = "partial"
                self.work = self.display.partial_steps(regions)
                self.dirty = False
                self.last_update = now
                if DEBUG:
                    print("EPD changed channels", len(regions))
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
    display = create_display()
    mixer = Mixer(list(DEMO) if FAKE_CONNECTED and not link else [], link)
    controls = Controls()
    blink = ticks_ms()
    refresh = EinkRefresh(display, blink)
    if link:
        link.start(blink)
    previous = (a() << 1) | b()
    edges = Pin.IRQ_RISING | Pin.IRQ_FALLING
    if DEBUG:
        print("Mixer", mixer.slots, "columns" if display.landscape else "rows")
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
            changed = controls.update(mixer, now, not button(), counts)
            if link and link.service(mixer, now):
                changed = True
            refresh.tick(mixer, now, changed)
    finally:
        a.irq(handler=None)
        b.irq(handler=None)


if __name__ == "__main__":
    run()
