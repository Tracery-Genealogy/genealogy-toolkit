"""The site's own icon: the family's monogram, drawn from the config.

The browser tab, bookmark and home-screen icon is the family's initials (Smith-Jones,
SJ; a single family, S) in the theme's paper color on a square of the site's color:
[site].theme_color when the config sets one, else the theme's accent. The home page
sets the same initials beside the family's name, so the two agree.

Nothing here is a file in the toolkit: every icon is drawn when asked for (and once
per run, cached), so each tree wears its own without setup. A vault that wants
another icon puts files of the same names in branding/favicon/ beside its config,
and a theme with its own favicon.svg replaces the whole set (app.favicon_file).

The SVG names Georgia, as the site's titles do. The PNGs and the .ico need a font
file: Georgia Bold where the system has it, else a serif Linux systems carry, else
the sans Pillow ships with.
"""
import functools
import io
import re
from pathlib import Path

import config
from config import tomllib

# Every icon a page or the manifest asks for, by its public name under /favicon/.
NAMES = ("favicon.svg", "favicon.ico", "favicon-96x96.png", "apple-touch-icon.png",
         "web-app-manifest-192x192.png", "web-app-manifest-512x512.png")
# Each PNG: (size, rounded corners, letter scale). A home screen rounds its icons
# itself; a manifest icon may be cropped to a circle, so its letters sit further in.
PNGS = {"favicon-96x96.png": (96, True, 1.0), "apple-touch-icon.png": (180, False, 1.0),
        "web-app-manifest-192x192.png": (192, False, 0.8),
        "web-app-manifest-512x512.png": (512, False, 0.8)}

SERIF_FILES = (
    "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
    "/Library/Fonts/Georgia Bold.ttf",
    "/usr/share/fonts/truetype/msttcorefonts/Georgia_Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
    "/usr/share/fonts/dejavu-serif-fonts/DejaVuSerif-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSerif-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
)


def initials() -> str:
    """The initial of each part of a family name (Smith-Jones, SJ), or the first
    letter of a title that isn't a family's."""
    if config.TITLE_FROM_FAMILY:
        parts = [p for p in re.split(r"[\s\-–]+", config.SITE_FAMILY) if p]
        letters = "".join(p[0] for p in parts[:2])
    else:
        letters = config.SITE_TITLE.strip()[:1]
    return letters.upper()


def colors() -> tuple[str, str]:
    """(square, letters): the site's color and the theme's paper."""
    toml = Path(config.THEME_DIR) / "theme.toml"
    theme = tomllib.loads(toml.read_text(encoding="utf-8")).get("colors", {}) if toml.is_file() else {}
    return (config.SITE_COLOR or theme.get("accent") or "#7a2e2a",
            theme.get("bg") or "#ffffff")


def svg() -> str:
    letters, (square, paper) = initials(), colors()
    pair = len(letters) > 1
    size, baseline = (27, 41.5) if pair else (40, 46)
    spacing = ' letter-spacing="1"' if pair else ""
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
            f'<rect width="64" height="64" rx="10" fill="{square}"/>'
            f'<text x="32" y="{baseline}" text-anchor="middle" fill="{paper}" '
            'font-family="Georgia, \'Times New Roman\', serif" font-weight="700" '
            f'font-size="{size}"{spacing}>{letters}</text></svg>')


def _font(size: int):
    from PIL import ImageFont
    for path in SERIF_FILES:
        if Path(path).is_file():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size)


def _png(size: int, rounded: bool, inset: float = 1.0):
    """The monogram as a square image, its corners rounded like the SVG's or not,
    its letters scaled by inset."""
    from PIL import Image, ImageDraw
    letters, (square, paper) = initials(), colors()
    scale = 4  # drawn large and scaled down, for clean edges at every size
    big = size * scale
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(im)
    if rounded:
        draw.rounded_rectangle((0, 0, big - 1, big - 1), radius=big * 10 // 64, fill=square)
    else:
        draw.rectangle((0, 0, big, big), fill=square)
    font = _font(int(big * (27 if len(letters) > 1 else 40) / 64 * inset))
    gap = big / 64 * inset  # the SVG's letter-spacing="1"
    # Each letter's ink box, laid side by side; then the pair centred as one.
    boxes = [draw.textbbox((0, 0), ch, font=font, anchor="ls") for ch in letters]
    width = sum(b[2] - b[0] for b in boxes) + gap * (len(boxes) - 1)
    top, bottom = min(b[1] for b in boxes), max(b[3] for b in boxes)
    x, y = (big - width) / 2, big / 2 - (top + bottom) / 2
    for ch, b in zip(letters, boxes):
        draw.text((x - b[0], y), ch, font=font, fill=paper, anchor="ls")
        x += b[2] - b[0] + gap
    return im.resize((size, size), Image.LANCZOS)


@functools.lru_cache(maxsize=None)
def render(name: str) -> tuple[bytes, str] | None:
    """The icon at /favicon/<name> as (body, mimetype), or None for a name we don't draw."""
    if name not in NAMES:
        return None
    if name == "favicon.svg":
        return svg().encode(), "image/svg+xml"
    buf = io.BytesIO()
    if name == "favicon.ico":
        _png(48, rounded=True).save(buf, format="ICO", sizes=[(16, 16), (32, 32), (48, 48)])
        return buf.getvalue(), "image/x-icon"
    _png(*PNGS[name]).save(buf, format="PNG", optimize=True)
    return buf.getvalue(), "image/png"
