"""Shared Pico controls and display. Run directly for the simulated mixer."""
from time import ticks_ms, ticks_diff, ticks_add

TURN = "volume"
HELD_TURN = "select"
SHORT_PRESS = "mute"
STEP = 1
DIRECTION = 1
COUNTS_PER_DETENT = 4
DEBOUNCE_MS = 35
SHORT_PRESS_MS = 600

HORIZONTAL = True  # False for a portrait list
ROWS = 4           # Visible channels in either orientation
ROW_HEIGHT = 296 // ROWS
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
    def __init__(self, channels, link=None):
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
        self.top = max(0, min(self.top, i, len(self.channels) - ROWS))
        self.top = max(self.top, i - ROWS + 1)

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
        for row in self.channels[self.top:self.top + ROWS]:
            rows.append(row + (row[0] == self.selected, self.icons.get(row[0])))
        return rows + [None] * (ROWS - len(rows))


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


def draw_column(screen, i, row):
    left, right = i * 296 // ROWS, (i + 1) * 296 // ROWS
    width = right - left
    center = left + width // 2
    screen.fill_rect(left, 0, width, 128, 1)
    if row is not None:
        _, name, volume, muted, selected, tile = row
        screen.vline(right - 1, 10, 108, 0)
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
    return (left, 0, right, 128)


def draw_row(screen, i, row):
    top = i * ROW_HEIGHT
    screen.fill_rect(0, top, 128, ROW_HEIGHT, 1)
    if row is None:
        return
    key, name, volume, muted, selected, tile = row
    y = top + (ROW_HEIGHT - 48) // 2
    screen.hline(8, top + ROW_HEIGHT - 1, 116, 0)
    if selected:
        screen.fill_rect(0, top + 3, 5, ROW_HEIGHT - 6, 0)
    draw_icon(screen, 9, y, tile)
    screen.text(name[:10], 46, y + 2, 0)
    if muted:
        screen.text("MUTE", 46, y + 21, 0)
    label = str(volume) + "%"
    screen.text(label, 125 - 8 * len(label), y + 21, 0)
    screen.rect(9, y + 38, 116, 10, 0)
    if volume:
        screen.fill_rect(11, y + 40, 112 * volume // 100, 6, 0)


def redraw(screen, rows, previous):
    full = previous is None or bool(previous[0]) != bool(rows[0])
    width, height = (296, 128) if HORIZONTAL else (128, 296)
    if full:
        screen.fill(1)
        if not rows[0]:
            screen.text("No PC connected", width // 2 - 60, height // 2 - 4, 0)
            return [(0, 0, width, height)]
    regions = []
    for i, row in enumerate(rows):
        if not full and row == previous[i]:
            continue
        if HORIZONTAL:
            regions.append(draw_column(screen, i, row))
        else:
            draw_row(screen, i, row)
            regions.append((0, i * ROW_HEIGHT, 128, (i + 1) * ROW_HEIGHT))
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


TRANSITIONS = (0, -1, 1, 0, 1, 0, 0, -1, -1, 0, 0, 1, 0, 1, -1, 0)
pending = 0


def encoder_irq(pin):
    global previous, pending
    current = (a() << 1) | b()
    pending += TRANSITIONS[(previous << 2) | current]
    previous = current


def run(link=None):
    from machine import Pin, disable_irq, enable_irq
    from epd import EPD
    global a, b, previous, pending
    a = Pin(10, Pin.IN, Pin.PULL_UP)
    b = Pin(11, Pin.IN, Pin.PULL_UP)
    button = Pin(12, Pin.IN, Pin.PULL_UP)
    led = Pin(25, Pin.OUT, value=0)
    screen = EPD(landscape=HORIZONTAL, auto_init=False)
    mixer = Mixer(list(DEMO) if FAKE_CONNECTED and not link else [], link)
    controls = Controls()
    displayed = work = None
    awake = dirty = False
    partials = 0
    due = last_input = blink = ticks_ms()
    started = due
    if link:
        link.start(started)
    last_update = ticks_add(due, -MIN_UPDATE_MS)
    previous = (a() << 1) | b()
    edges = Pin.IRQ_RISING | Pin.IRQ_FALLING
    if DEBUG:
        print("Mixer", ROWS, "columns" if HORIZONTAL else "rows")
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
            if controls.update(mixer, now, not button(), counts):
                last_input = now
                dirty = True
            if link and link.service(mixer, now):
                last_input = now
                dirty = True
            if displayed is None:
                # Give the first snapshot time to arrive before drawing offline.
                if link and not mixer.channels and ticks_diff(now, started) < 1500:
                    continue
                displayed = mixer.view()
                redraw(screen, displayed, None)
                work = screen.refresh_steps()
                action = "startup"
                dirty = False
                due = now

            if work is not None:
                if ticks_diff(now, due) >= 0:
                    try:
                        due = ticks_add(ticks_ms(), next(work))
                    except StopIteration:
                        work = None
                        awake = action in ("wake", "partial")
                        if action == "partial":
                            displayed = target
                            partials += 1
                        elif action == "clean":
                            partials = 0
                        if DEBUG:
                            print("EPD finished", action)
                continue

            idle = ticks_diff(now, last_input)
            if idle < IDLE_MS:
                continue
            due = now
            if dirty and (last_update is None or ticks_diff(now, last_update) >= MIN_UPDATE_MS):
                target = mixer.view()
                if target == displayed:
                    dirty = False
                elif not awake:
                    action = "wake"
                    work = screen.wake_steps()
                else:
                    regions = redraw(screen, target, displayed)
                    action = "partial"
                    work = screen.partial_steps(regions)
                    dirty = False
                    last_update = now
                    if DEBUG:
                        print("EPD changed channels", len(regions))
            elif awake and not dirty and idle >= SLEEP_AFTER_MS:
                clean = partials >= PARTIALS_BEFORE_FULL
                last_update = None
                action = "clean" if clean else "sleep"
                work = screen.idle_steps(clean)
    finally:
        a.irq(handler=None)
        b.irq(handler=None)


if __name__ == "__main__":
    run()
