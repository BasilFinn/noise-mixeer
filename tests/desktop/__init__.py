"""Use the same import path as running the Windows entry points directly."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "windows"))
