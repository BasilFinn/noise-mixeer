from machine import Pin, disable_irq, enable_irq
from time import ticks_add, ticks_diff, ticks_ms

import select
import sys

# The Windows launcher supplies the driver and initial state in RAM.
if "PC_STATE" not in globals():
    from epd import EPD, scaled_text
    PC_STATE = None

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


def draw(screen, state, old=None):
    value, muted = state
    w, h = screen.width, screen.height
    if old is None:
        screen.fill(1)
        screen.rect(2, 2, w - 4, h - 4, 0)
        scaled_text(screen, "MIXER", (w - 80) // 2, 12, 2)
        screen.rect(12, h - 28, w - 24, 16, 0)
        old = (0, False)

    # Clear the wider label when crossing 9/10 or 99/100.
    label = "MUTE" if muted else str(value) + "%"
    scale = 2 if LANDSCAPE else 3  # Test size: 16x16 instead of 56x56 per character.
    size = scale * 8
    width = max(len(label), 4 if old[1] else len(str(old[0])) + 1) * size
    x, y = (w - width) // 2, (h - size) // 2
    screen.fill_rect(x, y, width, size, 1)
    scaled_text(screen, label, (w - len(label) * size) // 2, y, scale)
    regions = [(x, y, x + width, y + size)]

    # Only the strip between the old and new bar endpoints changes.
    before = 14 + (w - 28) * old[0] // 100
    after = 14 + (w - 28) * value // 100
    if before != after:
        left, right = min(before, after), max(before, after)
        screen.fill_rect(left, h - 26, right - left, 12, 0 if after > before else 1)
        regions.append((left, h - 26, right, h - 14))
    return regions


def run():
    screen = EPD(landscape=LANDSCAPE, auto_init=False)
    raw = remainder = 0
    value, muted = PC_STATE or (0, False)
    poll = select.poll()
    incoming = ""
    if PC_STATE:
        poll.register(sys.stdin, select.POLLIN)
        print("MIX READY")
    displayed = (value, muted)
    draw(screen, displayed)
    refresh = screen.refresh_steps()
    action = "startup"
    awake = False
    print("EPD full", displayed)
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
            if PC_STATE:
                if steps:
                    print("MIX STEP", steps * STEP)
            else:
                value = max(0, min(100, value + steps * STEP))
            last_event = now
            report = True

        # Poll for a falling edge. Holding the button does not repeat.
        level = button()
        if released and not level and ticks_diff(now, last_press) >= DEBOUNCE_MS:
            remainder = 0
            if PC_STATE:
                print("MIX TOGGLE")
            else:
                value = 0
            last_press = last_event = now
            report = True
        released = level

        # Read only available characters, including fragmented USB messages.
        if PC_STATE and poll.poll(0):
            char = sys.stdin.read(1)
            if char == "\n":
                fields = incoming.split()
                incoming = ""
                if (len(fields) == 3 and fields[0] == "VOL" and
                        fields[1].isdigit() and fields[2] in ("0", "1")):
                    level = int(fields[1])
                    if 0 <= level <= 100:
                        value, muted = level, fields[2] == "1"
                        last_event = now
            elif len(incoming) < 32:
                incoming += char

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
                        print("EPD partial", displayed)
                    else:
                        awake = False
                        if action == "clean":
                            partials = 0
                        print("EPD asleep", displayed)
                except OSError as error:
                    print("EPD error", error)
                    refresh = None
                    display_ok = False  # Avoid retrying a stuck panel in a loop.
            continue

        # Choose the latest value after waking or finishing a busy refresh.
        due = now
        if (value != displayed[0] or muted != displayed[1]) and not awake:
            action = "wake"
            refresh = screen.wake_steps()
            print("EPD waking")
        elif value != displayed[0] or muted != displayed[1]:
            action = "partial"
            target = (value, muted)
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
