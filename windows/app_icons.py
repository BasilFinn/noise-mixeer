"""Windows executable icons converted to Pico MONO_HLSB tiles."""
import ctypes as c
from ctypes import wintypes as w
from functools import lru_cache
from hashlib import sha256
import os
from pathlib import Path
import struct

CACHE = Path(os.environ["LOCALAPPDATA"]) / "NoiseMixeer" / "icons"
SIZE = 64  # Render oversampled before dithering the final 32x32 image.


def api(dll, name, result, *args):
    fn = getattr(dll, name)
    fn.argtypes = args
    fn.restype = result
    return fn


user, gdi = c.windll.user32, c.windll.gdi32
extract = api(user, "PrivateExtractIconsW", w.UINT, w.LPCWSTR, c.c_int, c.c_int,
              c.c_int, c.POINTER(w.HICON), c.c_void_p, w.UINT, w.UINT)
destroy = api(user, "DestroyIcon", w.BOOL, w.HICON)
draw = api(user, "DrawIconEx", w.BOOL, w.HDC, c.c_int, c.c_int, w.HICON,
           c.c_int, c.c_int, w.UINT, w.HBRUSH, w.UINT)
new_dc = api(gdi, "CreateCompatibleDC", w.HDC, w.HDC)
delete_dc = api(gdi, "DeleteDC", w.BOOL, w.HDC)
dib = api(gdi, "CreateDIBSection", w.HBITMAP, w.HDC, c.c_void_p, w.UINT,
          c.POINTER(c.c_void_p), w.HANDLE, w.DWORD)
select = api(gdi, "SelectObject", w.HANDLE, w.HDC, w.HANDLE)
delete = api(gdi, "DeleteObject", w.BOOL, w.HANDLE)


def executable_image(path):
    from PIL import Image

    icon = w.HICON()
    if extract(str(path), 0, SIZE, SIZE, c.byref(icon), None, 1, 0) != 1 or not icon:
        return None
    dc = bitmap = previous = None
    try:
        # A negative height gives top-down BGRA pixels. Draw onto white so
        # Windows handles both modern alpha and older mask-based icons.
        header = struct.pack("<IiiHHIIiiII", 40, SIZE, -SIZE, 1, 32, 0, 0, 0, 0, 0, 0)
        pixels = c.c_void_p()
        dc = new_dc(None)
        if not dc:
            return None
        bitmap = dib(dc, header, 0, c.byref(pixels), None, 0)
        if not bitmap or not pixels:
            return None
        previous = select(dc, bitmap)
        if not previous:
            return None
        length = SIZE * SIZE * 4
        c.memset(pixels, 255, length)
        if not draw(dc, 0, 0, icon, SIZE, SIZE, 0, None, 3):
            return None
        gdi.GdiFlush()
        data = c.string_at(pixels, length)
    finally:
        if previous:
            select(dc, previous)
        if bitmap:
            delete(bitmap)
        if dc:
            delete_dc(dc)
        destroy(icon)

    return Image.frombytes("RGB", (SIZE, SIZE), data, "raw", "BGRX")


def packaged_image(path):
    """Some Store apps ship their logo as a separate package asset."""
    from xml.etree import ElementTree
    from PIL import Image

    root = next((p for p in path.parents if p.parent.name.lower() == "windowsapps"), None)
    if root is None:
        return None
    manifest = ElementTree.parse(root / "AppxManifest.xml")
    for app in manifest.iterfind(".//{*}Application"):
        if root / app.get("Executable", "") != path:
            continue
        visual = app.find("{*}VisualElements")
        if visual is None or not visual.get("Square44x44Logo"):
            continue
        logo = (root / visual.get("Square44x44Logo")).resolve()
        if not logo.is_relative_to(root.resolve()) or logo.suffix.lower() != ".png":
            continue
        for suffix in (".targetsize-32_altform-lightunplated", ".targetsize-32",
                       ".scale-200", ".scale-100", ""):
            asset = logo.with_name(logo.stem + suffix + ".png")
            if asset.is_file():
                with Image.open(asset, formats=("PNG",)) as source:
                    # Bound the memory used to decode a 32 px mixer icon.
                    if max(source.size) > 1024:
                        continue
                    rgba = source.convert("RGBA")
                    image = Image.new("RGB", rgba.size, "white")
                    image.paste(rgba, mask=rgba.getchannel("A"))
                    return image
    return None


def extract_tile(path):
    from PIL import Image, ImageOps

    image = executable_image(path) or packaged_image(path)
    if image is None:
        return None
    gray = image.convert("L").resize((32, 32), Image.Resampling.LANCZOS)
    # Preserve midtones that distinguish similarly colored sections of a logo.
    gray = Image.blend(gray, ImageOps.autocontrast(gray, cutoff=1), 0.35)
    tile = gray.convert("1", dither=Image.Dither.FLOYDSTEINBERG).tobytes()
    return tile if usable(tile) else None


def usable(data):
    return len(data) == 128 and data not in (bytes(128), b"\xff" * 128)


@lru_cache(maxsize=256)
def load_tile(path, size, modified, directory):
    digest = sha256(f"v2|{path}|{size}|{modified}".encode()).hexdigest()
    dest = directory / (digest + ".bin")
    try:
        data = dest.read_bytes()
        if usable(data):
            return data
    except OSError:
        pass
    data = extract_tile(path)
    if data:
        try:
            directory.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        except OSError:
            pass  # The RAM copy still works with a read-only cache.
    return data


def icon_for(executable, directory=CACHE):
    path = Path(executable)
    stat = path.stat()
    return load_tile(path, stat.st_size, stat.st_mtime_ns, directory)
