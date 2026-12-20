"""Load the Pico's flat modules with MicroPython tick functions on the desktop."""
from pathlib import Path
import sys
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "firmware"))
with patch.multiple(time, create=True, ticks_ms=lambda: 0,
                    ticks_add=int.__add__, ticks_diff=int.__sub__):
    import display_config
    import mixer_demo as ui
    from firmware.main import Link, MAX_LINE
