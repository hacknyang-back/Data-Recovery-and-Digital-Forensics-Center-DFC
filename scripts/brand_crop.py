#!/usr/bin/env python3
"""Make the Loupe pictures of DFC from docs/brand/loupe-card.webp, the picture in Loupe's card on the HackNyang home page.

usage: python3 scripts/brand_crop.py        needs Pillow (not a runtime dependency of DFC)
  frontend/src/brand/loupe-300.png       the card: Loupe with the lens in a yellow ring, everywhere in the app
  packaging/windows/shell/dfc.ico        the Windows program icon: the same picture; up to 32 px closer to the face
The ring has the measures of the home page (css/site.css, .ring). Where the picture comes from: docs/brand/PROVENANCE.md.
"""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
RING, INK = "#ffe11a", "#3b2519"        # --c of .c-loupe and --ink of the home page
FACE = (56, 8, 276, 228)                # the whole head with both ears and the lens, centred, inside a circle
BIG = 1408                              # work size: every picture below is a downscale of it


def disc(margin):
    m = Image.new("L", (BIG, BIG), 0)
    ImageDraw.Draw(m).ellipse((margin, margin, BIG - 1 - margin, BIG - 1 - margin), fill=255)
    return m


def card(picture, ink=2.5 / 124, ring=.045):
    """The picture in a ring; ink and ring are widths as a share of the whole."""
    ink, edge = BIG * ink, BIG * (ink + ring)
    side = round(BIG - 2 * edge)
    c = Image.new("RGBA", (BIG, BIG), RING)
    c.paste(picture.resize((side, side), Image.LANCZOS), (round(edge), round(edge)), disc(edge).crop((round(edge), round(edge), round(edge) + side, round(edge) + side)))
    out = Image.new("RGBA", (BIG, BIG), INK)
    out.paste(c, (0, 0), disc(ink))
    out.putalpha(disc(0))
    return out


def main() -> None:
    picture = Image.open(ROOT / "docs/brand/loupe-card.webp").convert("RGB")
    whole, close = card(picture), card(picture.crop(FACE), ink=0, ring=.06)
    app = ROOT / "frontend/src/brand/loupe-300.png"
    whole.resize((300, 300), Image.LANCZOS).save(app, optimize=True)
    print(app.relative_to(ROOT))
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    icons = [(close if n <= 32 else whole).resize((n, n), Image.LANCZOS) for n in sizes]
    ico = ROOT / "packaging/windows/shell/dfc.ico"
    icons[-1].save(ico, sizes=[(n, n) for n in sizes], append_images=icons[:-1])
    print(ico.relative_to(ROOT), sizes)


if __name__ == "__main__":
    main()
