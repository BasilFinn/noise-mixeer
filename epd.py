"""SSD1680, 128 x 296 monochrome. White = 1, black = 0."""

import framebuf
import time
from machine import Pin, SPI
from time import sleep_ms, ticks_diff, ticks_ms


def scaled_text(screen, text, x, y, scale=2, color=0):
    """Expand the built-in 8x8 font, leaving the background untouched."""
    if not isinstance(scale, int) or scale < 1:
        raise ValueError("scale must be a positive integer")
    glyph = framebuf.FrameBuffer(bytearray(8), 8, 8, framebuf.MONO_HLSB)
    for char in text:
        glyph.fill(0)
        glyph.text(char, 0, 0, 1)
        for j in range(8):
            for i in range(8):
                if glyph.pixel(i, j):
                    screen.fill_rect(x + i * scale, y + j * scale, scale, scale, color)
        x += 8 * scale


def _landscape_steps(screen, write, first, end, top, bottom):
    """Send vertical bytes in reverse page order for clockwise rotation."""
    # MONO_VLSB already puts y=127 in the high bit, at the panel's left.
    # Batch up to 16 scanlines (256 bytes) between encoder/USB checks.
    stride = screen.width
    offset = (screen.height // 8 - 1 - first) * stride
    cols = end - first
    data = screen.buffer
    block = bytearray(cols * min(16, bottom - top))
    for x in range(top, bottom, 16):
        if screen.timing:
            start = time.ticks_us()
        pos = 0
        for line in range(x, min(x + 16, bottom)):
            source = offset + line
            for col in range(cols):
                block[pos] = data[source]
                source -= stride
                pos += 1
        if screen.timing:
            screen.rotation_us += ticks_diff(time.ticks_us(), start)
        write(block if pos == len(block) else memoryview(block)[:pos])
        yield 0


def _finish(steps):
    # Keep the original synchronous API for standalone display tests.
    for delay in steps:
        if delay:
            sleep_ms(delay)


class EPD(framebuf.FrameBuffer):
    fast_refresh = False
    needs_idle_refresh = True
    timing = False

    @property
    def framebuffer(self):
        # Drawing directly into the driver avoids a second 4736-byte buffer.
        return self

    def __init__(self, landscape=False, auto_init=True):
        self.landscape = landscape
        self.width, self.height = (296, 128) if landscape else (128, 296)
        self.buffer = bytearray(4736)
        fmt = framebuf.MONO_VLSB if landscape else framebuf.MONO_HLSB
        super().__init__(self.buffer, self.width, self.height, fmt)
        self.cs = Pin(17, Pin.OUT, value=1)
        self.dc = Pin(20, Pin.OUT, value=0)
        self.reset = Pin(21, Pin.OUT, value=1)
        self.busy = Pin(22, Pin.IN)
        self.spi = SPI(0, baudrate=2_000_000, polarity=0, phase=0,
                       sck=Pin(18), mosi=Pin(19), miso=None)
        if auto_init:
            self.init()

    def _write(self, data):
        if self.timing:
            start = time.ticks_us()
        self.cs.off()
        try:
            self.spi.write(data)
        finally:
            self.cs.on()
        if self.timing:
            self.spi_us += ticks_diff(time.ticks_us(), start)

    def _cmd(self, code, data=None):
        self.dc.off()
        self._write(bytes((code,)))
        self.dc.on()
        if data is not None:
            self._write(data)

    def _wait(self, stage, poll_ms=10):
        start = ticks_ms()
        yield 10  # Allow BUSY to assert after a command.
        while self.busy.value():
            if ticks_diff(ticks_ms(), start) >= 20000:
                raise OSError("GP22 BUSY high for 20s during " + stage)
            yield poll_ms

    def init(self):
        _finish(self._init_steps())

    def _init_steps(self):
        self.reset.on()
        yield 50
        self.reset.off()
        yield 2
        self.reset.on()
        yield 50
        yield from self._wait("hardware reset")
        self._cmd(0x12)
        yield from self._wait("software reset")
        self._cmd(0x01, b"\x27\x01\x00")  # 295 = last gate
        self._cmd(0x11, b"\x03")          # Increment X, then Y
        self._cmd(0x44, b"\x00\x0f")      # X in bytes
        self._cmd(0x45, b"\x00\x00\x27\x01")
        self._cmd(0x3C, b"\x05")          # Border waveform
        self._cmd(0x18, b"\x80")          # Internal temperature sensor
        self._cmd(0x21, b"\x00\x80")

    def show(self):
        _finish(self._show_steps())

    def wake(self):
        _finish(self.wake_steps())

    def _ram_steps(self, command, region=None):
        # Logical bounds exclude the right/bottom edge. Native X uses bytes.
        if region is None:
            first, end, top, bottom = 0, 16, 0, 296
        else:
            x, y, right, bottom = region
            if self.landscape:
                x, y, right, bottom = 128 - bottom, x, 128 - y, right
            first, end, top = x // 8, (right + 7) // 8, y
        last = bottom - 1
        self._cmd(0x44, bytes((first, end - 1)))
        self._cmd(0x45, bytes((top & 255, top >> 8, last & 255, last >> 8)))
        self._cmd(0x4E, bytes((first,)))
        self._cmd(0x4F, bytes((top & 255, top >> 8)))
        self._cmd(command)
        if self.landscape:
            yield from _landscape_steps(self, self._write, first, end, top, bottom)
        else:
            data = memoryview(self.buffer)
            for offset in range(top * 16, bottom * 16, 16):
                self._write(data[offset + first:offset + end])
                yield 0

    def _activate(self, control, stage):
        self._cmd(0x22, control)
        self._cmd(0x20)
        yield from self._wait(stage, 2 if stage == "partial refresh" else 10)

    def _show_steps(self):
        yield from self._ram_steps(0x24)
        yield from self._activate(b"\xf7", "full refresh")

    def wake_steps(self):
        """Restore both RAM planes from the retained image after deep sleep."""
        yield from self._init_steps()
        yield from self._ram_steps(0x26)
        yield from self._ram_steps(0x24)

    def partial_steps(self, regions):
        """Update all changed regions in one activation, then sync both planes."""
        for region in regions:
            yield from self._ram_steps(0x24, region)
        if self.timing:
            start = time.ticks_us()
        yield from self._activate(b"\xfc", "partial refresh")
        if self.timing:
            self.panel_us = ticks_diff(time.ticks_us(), start)
        # A refresh can swap RAM roles. Keep both copies current before
        # the next update, which may touch a completely different strip.
        for region in regions:
            yield from self._ram_steps(0x26, region)
            yield from self._ram_steps(0x24, region)

    def idle_steps(self, clean=False):
        if clean:
            yield from self._show_steps()
        else:
            yield from self._activate(b"\x83", "power off")
        yield from self._sleep_steps()

    def sleep(self):
        _finish(self._sleep_steps())

    def _sleep_steps(self):
        self._cmd(0x10, b"\x01")
        yield 100

    def refresh_steps(self):
        """Wake, refresh and sleep. Each yield gives the next delay in ms."""
        yield from self._init_steps()
        yield from self._show_steps()
        yield from self._sleep_steps()
