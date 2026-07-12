"""One-off generator for icon.ico -- reuses the same dark-square + cyan-dot
glyph as the tray icon (_make_tray_image in launcher_app.py) so the taskbar,
shortcut, and installer icon all read as the same product. Not needed at
runtime; safe to delete after icon.ico exists.
"""
from PIL import Image, ImageDraw

SIZES = [16, 24, 32, 48, 64, 128, 256]


def make(size: int) -> Image.Image:
    scale = size / 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        (2 * scale, 2 * scale, size - 2 * scale, size - 2 * scale),
        radius=14 * scale, fill=(5, 6, 10, 255),
    )
    draw.ellipse(
        (17 * scale, 17 * scale, size - 17 * scale, size - 17 * scale),
        fill=(76, 194, 255, 255),
    )
    return img


base = make(256)
base.save("icon.ico", sizes=[(s, s) for s in SIZES])
print("wrote icon.ico")
