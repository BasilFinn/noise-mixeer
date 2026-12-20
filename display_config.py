"""Pico display selection. Import only the chosen hardware driver."""

DISPLAY = "eink"
EINK_LANDSCAPE = True  # False for a portrait list
EINK_CHANNELS = 4      # Visible rows or columns (3, 4 or 5)


def create_display():
    if DISPLAY == "eink":
        from epd import EPD
        # The refresh scheduler runs the hardware reset without blocking.
        return EPD(landscape=EINK_LANDSCAPE, auto_init=False)
    raise ValueError("Unsupported display: " + str(DISPLAY))
