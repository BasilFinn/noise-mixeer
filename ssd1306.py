"""128x64 SSD1306 over I2C0. One bit per pixel, 1 = lit."""
import framebuf
from machine import I2C, Pin


class SSD1306(framebuf.FrameBuffer):
    width = 128
    height = 64
    landscape = True
    fast_refresh = True
    needs_idle_refresh = False

    @property
    def framebuffer(self):
        return self

    def __init__(self, rotation=0, frequency=400_000, contrast=0x7F):
        if rotation not in (0, 180):
            raise ValueError("OLED rotation must be 0 or 180")
        self.i2c = I2C(0, sda=Pin(4), scl=Pin(5), freq=frequency)
        self.addresses = self.i2c.scan()
        if 0x3C in self.addresses:
            self.address = 0x3C
        elif 0x3D in self.addresses:
            self.address = 0x3D
        else:
            found = [hex(address) for address in self.addresses]
            raise OSError("No OLED at 0x3C or 0x3D. I2C0 scan: " + str(found))

        self.buffer = bytearray(self.width * self.height // 8)
        super().__init__(self.buffer, self.width, self.height, framebuf.MONO_VLSB)
        self._page = bytearray(b"\x00\xb0\x00\x10")
        self._data = [b"\x40", None]
        self._view = memoryview(self.buffer)

        # Command stream, internal charge pump, page addressing. Remap both
        # axes in hardware for 180 degrees without rotating the buffer.
        self.i2c.writeto(self.address, bytes((
            0x00, 0xAE, 0xD5, 0x80, 0xA8, self.height - 1,
            0xD3, 0x00, 0x40, 0x8D, 0x14, 0x20, 0x02,
            0xA1 if rotation == 0 else 0xA0,
            0xC8 if rotation == 0 else 0xC0,
            0xDA, 0x12, 0x81, contrast, 0xD9, 0xF1, 0xDB, 0x30,
            0xA4, 0xA6, 0x2E,
        )))
        self.show()  # Clear unknown power-on RAM before enabling the panel.
        self.wake()

    def show_steps(self, regions=None):
        """Send each affected eight-pixel page once, one page per step."""
        pages = (1 << (self.height // 8)) - 1
        if regions is not None:
            pages = 0
            for _, top, _, bottom in regions:
                for page in range(top // 8, (bottom + 7) // 8):
                    pages |= 1 << page
        for page in range(self.height // 8):
            if not pages & (1 << page):
                continue
            self._page[1] = 0xB0 | page
            self.i2c.writeto(self.address, self._page)
            start = page * self.width
            self._data[1] = self._view[start:start + self.width]
            self.i2c.writevto(self.address, self._data)
            yield 0

    def show(self):
        for _ in self.show_steps():
            pass

    def set_contrast(self, value):
        self.i2c.writeto(self.address, bytes((0x00, 0x81, value)))

    def sleep(self):
        self.i2c.writeto(self.address, b"\x00\xae")

    def wake(self):
        self.i2c.writeto(self.address, b"\x00\xaf")
