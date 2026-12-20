"""Pico display selection. Import only the chosen hardware driver."""

DISPLAY = "eink"       # "oled" or "eink"
EINK_LANDSCAPE = True  # False for a portrait list
EINK_CHANNELS = 4      # Visible rows or columns (3, 4 or 5)

OLED_ROTATION = 0     # 0 or 180 degrees
OLED_I2C_HZ = 400_000
OLED_CONTRAST = 0x7F   # Normal SSD1306 setting, 0 to 255
OLED_DIM_PERCENT = 15  # Percentage of normal contrast
OLED_DIM_MS = 30_000
OLED_OFF_MS = 300_000  # Both delays count from the last activity


def create_display():
    if DISPLAY == "oled":
        from ssd1306 import SSD1306
        return SSD1306(rotation=OLED_ROTATION, frequency=OLED_I2C_HZ,
                       contrast=OLED_CONTRAST)
    if DISPLAY == "eink":
        from epd import EPD
        # The refresh scheduler runs the hardware reset without blocking.
        return EPD(landscape=EINK_LANDSCAPE, auto_init=False)
    raise ValueError("Unsupported display: " + str(DISPLAY))
