"""Standalone OLED test. Run from RAM with mpremote run examples/oled_test.py."""
import framebuf
from display_config import OLED_I2C_HZ, OLED_ROTATION
from ssd1306 import SSD1306


def draw_test(display):
    screen = display.framebuffer
    screen.fill(0)
    screen.rect(0, 0, display.width, display.height, 1)
    screen.text("NOISE MIXEER", 16, 5, 1)
    screen.hline(4, 16, display.width - 8, 1)

    # Same 32x32 horizontal bit order as the Windows ICON messages.
    # A right-facing black triangle tests blitting into the vertical format.
    icon = framebuf.FrameBuffer(bytearray(128), 32, 32, framebuf.MONO_HLSB)
    icon.fill(1)
    for x in range(16):
        half = (15 - x) * 10 // 15
        icon.vline(9 + x, 16 - half, 2 * half + 1, 0)
    screen.blit(icon, 6, 24)

    screen.text("SSD1306", 46, 22, 1)
    screen.text("0x%02X" % display.address, 46, 36, 1)
    screen.text("75%", 97, 36, 1)
    screen.rect(46, 49, 76, 10, 1)
    screen.fill_rect(48, 51, 54, 6, 1)


def main():
    display = SSD1306(rotation=OLED_ROTATION, frequency=OLED_I2C_HZ)
    print("I2C0 scan:", [hex(a) for a in display.addresses])
    print("OLED 0x%02X, %d Hz, rotation %d" %
          (display.address, OLED_I2C_HZ, OLED_ROTATION))
    draw_test(display)
    display.show()
    print("Test frame sent. Check the border and right-facing triangle.")


if __name__ == "__main__":
    main()
