from machine import Pin, disable_irq, enable_irq
from time import ticks_add, ticks_diff, ticks_ms

from epd import EPD, scaled_text

STEP = 1
DIRECTION = 1          # Change to -1 if clockwise decreases the raw count.
COUNTS_PER_DETENT = 4  # Try 1, 2 or 4 after calibration.
DEBUG = False
LANDSCAPE = True
DEBOUNCE_MS = 35
SLEEP_AFTER_MS = 5000
PARTIALS_BEFORE_FULL = 30  # Clean only at the end of an adjustment session.

a = Pin(10, Pin.IN, Pin.PULL_UP)
b = Pin(11, Pin.IN, Pin.PULL_UP)
button = Pin(12, Pin.IN, Pin.PULL_UP)
led = Pin(25, Pin.OUT, value=0)

# Index = previous AB followed by current AB. Ignore two-bit jumps.
TRANSITIONS = (0, -1, 1, 0, 1, 0, 0, -1, -1, 0, 0, 1, 0, 1, -1, 0)
previous = (a() << 1) | b()
pending = 0


def encoder_irq(pin):
    global previous, pending
    current = (a() << 1) | b()
    pending += TRANSITIONS[(previous << 2) | current]
    previous = current


def take_counts():
    global pending
    state = disable_irq()
    count = pending
    pending = 0
    enable_irq(state)
    return count


def draw(screen, value, old=None):
    w, h = screen.width, screen.height
    if old is None:
        screen.fill(1)
        screen.rect(2, 2, w - 4, h - 4, 0)
        scaled_text(screen, "MIXER", (w - 80) // 2, 12, 2)
        screen.rect(12, h - 28, w - 24, 16, 0)
        old = 0

    # Clear the wider label when crossing 9/10 or 99/100.
    label = str(value) + "%"
    scale = 7 if LANDSCAPE else 3
    size = scale * 8
    width = max(len(label), len(str(old)) + 1) * size
    x, y = (w - width) // 2, (h - size) // 2
    screen.fill_rect(x, y, width, size, 1)
    scaled_text(screen, label, (w - len(label) * size) // 2, y, scale)
    regions = [(x, y, x + width, y + size)]

    # Only the strip between the old and new bar endpoints changes.
    before = 14 + (w - 28) * old // 100
    after = 14 + (w - 28) * value // 100
    if before != after:
        left, right = min(before, after), max(before, after)
        screen.fill_rect(left, h - 26, right - left, 12, 0 if after > before else 1)
        regions.append((left, h - 26, right, h - 14))
    return regions


def run():
    screen = EPD(landscape=LANDSCAPE, auto_init=False)
    value = raw = remainder = 0
    displayed = value
    draw(screen, value)
    refresh = screen.refresh_steps()
    action = "startup"
    awake = False
    print("EPD full 0%")
    last_event = last_blink = ticks_ms()
    due = last_event
    last_press = ticks_add(last_event, -DEBOUNCE_MS)
    partials = 0
    display_ok = True
    released = button()
    report = False
    if DEBUG:
        print("raw=0 value=0%")

    while True:
        now = ticks_ms()
        if ticks_diff(now, last_blink) >= 500:
            led.toggle()
            last_blink = now

        if pending:
            delta = take_counts() * DIRECTION
            raw += delta
            remainder += delta
            steps = abs(remainder) // COUNTS_PER_DETENT
            if remainder < 0:
                steps = -steps
            remainder -= steps * COUNTS_PER_DETENT
            value = max(0, min(100, value + steps * STEP))
            last_event = now
            report = True

        # Poll for a falling edge. Holding the button does not repeat.
        level = button()
        if released and not level and ticks_diff(now, last_press) >= DEBOUNCE_MS:
            value = remainder = 0
            last_press = last_event = now
            report = True
        released = level

        idle = ticks_diff(now, last_event)
        if report and idle >= 40:
            report = False
            if DEBUG:
                print("raw=%d value=%d%%" % (raw, value))

        if not display_ok:
            continue
        if refresh is not None:
            if ticks_diff(now, due) >= 0:
                try:
                    delay = next(refresh)
                    due = ticks_add(ticks_ms(), delay)
                except StopIteration:
                    refresh = None
                    if action == "wake":
                        awake = True
                    elif action == "partial":
                        displayed = target
                        partials += 1
                        print("EPD partial %d%%" % displayed)
                    else:
                        awake = False
                        if action == "clean":
                            partials = 0
                        print("EPD asleep, showing %d%%" % displayed)
                except OSError as error:
                    print("EPD error", error)
                    refresh = None
                    display_ok = False  # Avoid retrying a stuck panel in a loop.
            continue

        # Choose the latest value after waking or finishing a busy refresh.
        due = now
        if value != displayed and not awake:
            action = "wake"
            refresh = screen.wake_steps()
            print("EPD waking")
        elif value != displayed:
            action = "partial"
            target = value
            refresh = screen.partial_steps(draw(screen, target, displayed))
        elif awake and idle >= SLEEP_AFTER_MS:
            clean = partials >= PARTIALS_BEFORE_FULL
            action = "clean" if clean else "sleep"
            if clean:
                print("EPD cleaning")
            refresh = screen.idle_steps(clean)


edges = Pin.IRQ_RISING | Pin.IRQ_FALLING
a.irq(handler=encoder_irq, trigger=edges, hard=True)
b.irq(handler=encoder_irq, trigger=edges, hard=True)
try:
    run()
finally:
    a.irq(handler=None)
    b.irq(handler=None)
