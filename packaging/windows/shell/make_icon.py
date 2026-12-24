"""Draws the Loupe mark (same shapes as frontend/src/brand/Cat.tsx, mood "idle") into a multi-size .ico."""
import re
import sys

from PIL import Image, ImageDraw

SS = 8  # supersampling


def path(d, s, ox, oy):
    polys, cur, pts = [], (0, 0), []
    for cmd, args in re.findall(r"([MLQZ])([^MLQZ]*)", d):
        n = [float(x) for x in re.findall(r"-?[\d.]+", args)]
        if cmd == "Z":
            polys.append(pts)
            pts = []
            continue
        step = 4 if cmd == "Q" else 2
        for i in range(0, len(n), step):
            if cmd == "Q":
                (x0, y0), (x1, y1, x2, y2) = cur, n[i:i + 4]
                for k in range(1, 33):
                    t = k / 32
                    pts.append(((1 - t) ** 2 * x0 + 2 * t * (1 - t) * x1 + t * t * x2,
                                (1 - t) ** 2 * y0 + 2 * t * (1 - t) * y1 + t * t * y2))
            else:
                pts.append((n[i], n[i + 1]))
            cur = pts[-1]
    if pts:
        polys.append(pts)
    return [[(x * s + ox, y * s + oy) for x, y in p] for p in polys]


def draw(size):
    px = size * SS
    im = Image.new("RGBA", (px, px))
    g = ImageDraw.Draw(im)
    s = px / 128
    oy = (px - 112 * s) / 2
    fill = lambda d, c: [g.polygon(p, fill=c) for p in path(d, s, 0, oy)]
    box = lambda x, y, w, h: (x * s, y * s + oy, (x + w) * s, (y + h) * s + oy)
    fill("M10 6 L42 30 Q64 22 86 30 L118 6 Q124 40 118 60 Q122 104 64 106 Q6 104 10 60 Q4 40 10 6 Z", "#5B6B7C")
    fill("M18 16 L36 32 L20 42 Z M110 16 L92 32 L108 42 Z", "#7A4A2E")
    if size >= 32:
        fill("M55 27 Q57 36 59 41 L62 41 Q61 34 60 26 Z M64 25 L64 43 L67 43 L68 25 Z "
             "M73 26 Q71 34 70 41 L73 41 Q75 36 77 27 Z", "#3B4757")
        tag = Image.new("RGBA", im.size)
        t = ImageDraw.Draw(tag)
        t.rounded_rectangle(box(111, 27, 16, 20), 3 * s, fill="#F2B233")
        t.ellipse(box(117.1, 29.6, 3.8, 3.8), fill="#0F1720")
        im.alpha_composite(tag.rotate(-14, center=(119 * s, 37 * s + oy)))
    g.rounded_rectangle(box(20, 47, 70, 36), 12 * s, fill="#0F1720")
    for i in range(3):
        g.rounded_rectangle(box(30 + 13 * i, 59, 9, 12), 2 * s, fill="#35D0BA" if i == 1 else "#2A3A4C")
    g.line([(109 * s, 79 * s + oy), (118 * s, 90 * s + oy)], fill="#C9D3DD", width=round(5 * s))
    g.ellipse(box(73, 44, 42, 42), fill="#C9D3DD")
    g.ellipse(box(77, 48, 34, 34), fill="#0F1720")
    g.rounded_rectangle(box(86, 57, 16, 16), 3 * s, fill="#35D0BA")
    return im.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    ims = [draw(n) for n in sizes]
    ims[-1].save(sys.argv[1], sizes=[(n, n) for n in sizes], append_images=ims[:-1])
    if len(sys.argv) > 2:
        ims[-1].save(sys.argv[2])
