"""The app icon: a simple camera glyph drawn with Pillow."""

from PIL import Image, ImageDraw

_BACKGROUND = (255, 196, 46, 255)
_BODY = (38, 38, 44, 255)
_LENS_RING = (210, 210, 220, 255)
_LENS = (70, 110, 170, 255)
_HIGHLIGHT = (235, 240, 255, 255)


def draw_icon(size: int = 1024) -> Image.Image:
    """Return a square RGBA camera icon of ``size`` x ``size`` pixels."""
    scale = size / 1024
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    def box(x0: float, y0: float, x1: float, y1: float) -> tuple[int, int, int, int]:
        return (round(x0 * scale), round(y0 * scale), round(x1 * scale), round(y1 * scale))

    draw.rounded_rectangle(box(64, 64, 960, 960), radius=round(200 * scale), fill=_BACKGROUND)
    draw.rounded_rectangle(box(300, 250, 520, 360), radius=round(30 * scale), fill=_BODY)
    draw.rounded_rectangle(box(170, 320, 854, 780), radius=round(80 * scale), fill=_BODY)
    draw.ellipse(box(352, 390, 672, 710), fill=_LENS_RING)
    draw.ellipse(box(392, 430, 632, 670), fill=_LENS)
    draw.ellipse(box(440, 470, 510, 540), fill=_HIGHLIGHT)
    draw.rounded_rectangle(box(700, 370, 790, 420), radius=round(12 * scale), fill=_HIGHLIGHT)
    return image
