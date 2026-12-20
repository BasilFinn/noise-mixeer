"""Pico display selection. Import only the chosen hardware driver."""

DISPLAY = "oled"       # "oled" or "eink"
EINK_LANDSCAPE = True  # False for a portrait list
EINK_CHANNELS = 4      # Visible rows or columns (3, 4 or 5)

OLED_ROTATION = 0     # 0 or 180 degrees
OLED_I2C_HZ = 400_000


def create_display():
    if DISPLAY == "oled":
        from ssd1306 import SSD1306
        return SSD1306(rotation=OLED_ROTATION, frequency=OLED_I2C_HZ)
    if DISPLAY == "eink":
        from epd import EPD
        # The refresh scheduler runs the hardware reset without blocking.
        return EPD(landscape=EINK_LANDSCAPE, auto_init=False)
    raise ValueError("Unsupported display: " + str(DISPLAY))
