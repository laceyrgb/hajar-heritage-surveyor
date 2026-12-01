"""Generate the GitHub social-preview image (1280x640).

Run:  python assets/generate_social_preview.py
Output: assets/social-preview.png

Then upload via: GitHub repo → Settings → Social preview → Edit.
(There's no API endpoint for this; it's a manual upload.)
"""

import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


W, H = 1280, 640
BG_TOP = (10, 14, 23)        # dashboard #0A0E17
BG_BOTTOM = (18, 24, 38)     # subtle vertical gradient
GOLD = (232, 168, 56)        # dashboard accent
GREEN = (107, 191, 89)
PURPLE = (167, 139, 250)
INK = (245, 245, 247)
DIM = (113, 113, 122)
GRID = (255, 255, 255, 14)


def _gradient(img: Image.Image) -> None:
    px = img.load()
    for y in range(H):
        t = y / H
        r = int(BG_TOP[0] * (1 - t) + BG_BOTTOM[0] * t)
        g = int(BG_TOP[1] * (1 - t) + BG_BOTTOM[1] * t)
        b = int(BG_TOP[2] * (1 - t) + BG_BOTTOM[2] * t)
        for x in range(W):
            px[x, y] = (r, g, b)


def _grid(img: Image.Image) -> None:
    """Faint topographic-style contour grid behind the text."""
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    # Concentric "elevation" rings emanating from the right-hand region
    cx, cy = int(W * 0.78), int(H * 0.55)
    for r in range(40, 700, 28):
        bbox = [cx - r, cy - r, cx + r, cy + r]
        # Slight horizontal squeeze so it reads as terrain, not a target.
        bbox = [bbox[0] - r * 0.35, bbox[1], bbox[2] + r * 0.35, bbox[3]]
        draw.ellipse(bbox, outline=(255, 255, 255, 14), width=1)
    img.alpha_composite(overlay)


def _detection_markers(img: Image.Image) -> None:
    """Scatter small marker dots like the dashboard, weighted toward the right."""
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    rng = random.Random(20260503)

    palette = [
        (GOLD, "settlement"),
        (GREEN, "field"),
        ((96, 165, 250), "falaj"),
        ((244, 114, 182), "cairn"),
        (PURPLE, "watchtower"),
    ]

    for _ in range(34):
        # Skew toward right half so they sit behind the visual focal area.
        x = rng.randint(int(W * 0.45), int(W * 0.95))
        y = rng.randint(int(H * 0.15), int(H * 0.85))
        color, _ = rng.choice(palette)
        radius = rng.choice([4, 5, 6, 7])
        draw.ellipse([x - radius, y - radius, x + radius, y + radius],
                     fill=(*color, 80), outline=(*color, 200), width=1)
        # Faint cross-hair on a few of them
        if rng.random() < 0.25:
            draw.line([x - radius - 4, y, x + radius + 4, y], fill=(*color, 90), width=1)
            draw.line([x, y - radius - 4, x, y + radius + 4], fill=(*color, 90), width=1)

    img.alpha_composite(overlay)


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    """Pick the best available system font; fall back gracefully."""
    candidates_bold = [
        "/System/Library/Fonts/Supplemental/HelveticaNeue.ttc",
        "/System/Library/Fonts/Helvetica.ttc",
        "/Library/Fonts/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    candidates_regular = [
        "/System/Library/Fonts/Supplemental/HelveticaNeue.ttc",
        "/System/Library/Fonts/Helvetica.ttc",
        "/Library/Fonts/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in (candidates_bold if bold else candidates_regular):
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _text(img: Image.Image) -> None:
    draw = ImageDraw.Draw(img)

    title_font = _font(96, bold=True)
    sub_font = _font(34)
    tag_font = _font(22, bold=True)
    foot_font = _font(20)
    chip_font = _font(20, bold=True)

    pad_l = 80

    # Eyebrow (small uppercase tag)
    eyebrow = "REMOTE-SENSING ARCHAEOLOGY"
    draw.text((pad_l, 110), eyebrow, font=tag_font, fill=GOLD)

    # Title
    title_y = 150
    draw.text((pad_l, title_y), "Hajar Heritage", font=title_font, fill=INK)
    draw.text((pad_l, title_y + 100), "Surveyor", font=title_font, fill=INK)

    # Subtitle / pitch
    sub_lines = [
        "YOLOv8 satellite-imagery detection of settlements,",
        "terraces, falaj channels, cairns, watchtowers,",
        "and rock-art sites — UAE Al Hajar Mountains.",
    ]
    sub_y = title_y + 215
    for line in sub_lines:
        draw.text((pad_l, sub_y), line, font=sub_font, fill=(213, 213, 220))
        sub_y += 42

    # Bottom-left: stack chip badges
    chip_y = H - 60
    chips = [
        ("Sentinel-1/2", GOLD),
        ("YOLOv8", GREEN),
        ("Leaflet review", PURPLE),
        ("Active learning", (96, 165, 250)),
    ]
    x = pad_l
    for label, color in chips:
        # measure text width using textbbox
        bbox = draw.textbbox((0, 0), label, font=chip_font)
        tw = bbox[2] - bbox[0]
        chip_w = tw + 24
        chip_h = 36
        draw.rounded_rectangle(
            [x, chip_y - chip_h + 4, x + chip_w, chip_y + 4],
            radius=8,
            outline=color,
            width=2,
        )
        draw.text((x + 12, chip_y - chip_h + 9), label, font=chip_font, fill=color)
        x += chip_w + 14

    # Bottom-right: source attribution
    foot = "github.com/laceyrgb/hajar-heritage-surveyor"
    bbox = draw.textbbox((0, 0), foot, font=foot_font)
    tw = bbox[2] - bbox[0]
    draw.text((W - tw - pad_l, H - 50), foot, font=foot_font, fill=DIM)


def main() -> None:
    img = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    _gradient(img)
    _grid(img)
    _detection_markers(img)
    _text(img)

    out = Path(__file__).parent / "social-preview.png"
    img.convert("RGB").save(out, format="PNG", optimize=True)
    print(f"Wrote {out} ({W}x{H}, {out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
