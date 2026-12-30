"""Build the moving otters and the speech bubble in docs/assets/email/v5/ (owner 2026-12-30).

Run from the repo root, after build_otter_icons.py:
    uv run python scripts/build_otter_motion.py

Mail apps run no CSS or script animation, so the motion is an animated GIF. The bubble's
words stay real text in the templates; only its round top and its tail are pictures.
"""

import math
from itertools import pairwise
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

OUT = Path("docs/assets/email/v5")
INK = (17, 18, 19)
WHITE = (252, 252, 252)
PAD = 34  # room for the waving paw and the sway, in sticker pixels
HEIGHT = 400  # shown at 200px, so twice the size on screen
GRAYS = 9  # few shades and no paper grain keep the GIF small
MESH = 10
# Eyes to close for a blink: center x, center y, half width, half height.
EYES = {
    "wave": ((180, 118, 19, 24), (279, 120, 19, 24)),
    "magnifier": ((149, 137, 18, 21), (234, 138, 18, 21)),
}

# Where the raised arm ends and the head and body begin, in sticker pixels.
SEAM = [(101, 0), (101, 146), (112, 164), (126, 184), (134, 262)]
SHOULDER = (92, 256)


def smooth(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def blink(art: Image.Image, name: str) -> Image.Image:
    im = art.copy()
    d = ImageDraw.Draw(im)
    for x, y, w, h in EYES[name]:
        d.ellipse((x - w, y - h, x + w, y + h), fill=(*WHITE, 255))
        d.arc((x - w + 2, y - 10, x + w - 2, y + 10), 15, 165, fill=(*INK, 255), width=6)
    return im


def warp(art: Image.Image, wave: float, sway: float, breath: float) -> Image.Image:
    """Bend the sticker like a puppet: `wave` degrees at the paw, `sway` pixels at the head."""
    w, h = art.width + 2 * PAD, art.height + PAD
    base = Image.new("RGBA", (w, h), (255, 255, 255, 0))
    base.paste(art, (PAD, PAD))
    px, py = SHOULDER

    def source(x: float, y: float) -> tuple[float, float]:
        ax, ay = x - PAD, y - PAD
        up = max(0.0, 1 - ay / art.height)
        t = math.radians(-wave * smooth((262 - ay) / 100))
        dx, dy = ax - sway * up * up - px, ay - breath * up - py
        return (
            px + dx * math.cos(t) - dy * math.sin(t) + PAD,
            py + dx * math.sin(t) + dy * math.cos(t) + PAD,
        )

    mesh = []
    for y in range(0, h, MESH):
        for x in range(0, w, MESH):
            x1, y1 = min(x + MESH, w), min(y + MESH, h)
            quad = [c for p in ((x, y), (x, y1), (x1, y1), (x1, y)) for c in source(*p)]
            mesh.append(((x, y, x1, y1), quad))
    return base.transform((w, h), Image.MESH, mesh, Image.BICUBIC)


def cut(art: Image.Image, region: list[tuple[int, int]]) -> Image.Image:
    im = art.copy()
    alpha = im.getchannel("A")
    ImageDraw.Draw(alpha).polygon(region, fill=0)
    im.putalpha(alpha)
    return im


def pose(art: Image.Image, wave: float, sway: float, breath: float, arm: bool) -> Image.Image:
    if not arm:
        return warp(art, 0, sway, breath)
    # Two layers, so the ear stays put: the arm turns behind the head and body. The body keeps
    # a strip of the upper arm, which closes the gap when the arm swings out.
    strip = [(x - (14 if y > 146 else 0), y) for x, y in SEAM]
    raised = cut(art, [*SEAM, (art.width, 262), (art.width, 0)])
    body = cut(art, [*strip, (0, 262), (0, 0)])
    return Image.alpha_composite(warp(raised, wave, sway, breath), warp(body, 0, sway, breath))


def to_palette(im: Image.Image) -> Image.Image:
    """Grays only, with index 0 transparent."""
    im = im.resize((round(im.width * HEIGHT / im.height), HEIGHT), Image.LANCZOS)
    alpha = im.getchannel("A")
    gray = im.convert("L").point([1 + round(v * (GRAYS - 1) / 255) for v in range(256)])
    out = Image.new("P", im.size, 0)
    out.paste(gray, (0, 0), alpha.point(lambda a: 255 if a >= 128 else 0))
    shades = [round(i * 255 / (GRAYS - 1)) for i in range(GRAYS)]
    out.putpalette([255, 255, 255] + [v for s in shades for v in (s, s, s)])
    return out


def animate(name: str, arm: float) -> None:
    art = Image.open(OUT / f"otter-{name}.png").convert("RGBA")
    art = Image.merge("RGBA", [c.filter(ImageFilter.MedianFilter(5)) for c in art.split()])
    shut = blink(art, name)
    n = 16
    frames, times = [], []
    for i in range(n):
        t = i / n
        # Two waves, then a rest with a blink; the ends meet, so the loop has no jump.
        wave = arm * math.sin(4 * math.pi * min(t / 0.65, 1.0))
        sway = 7 * math.sin(2 * math.pi * t)
        breath = 3 * (1 - math.cos(4 * math.pi * t)) / 2
        closed = i in (12, 13)
        frames.append(to_palette(pose(shut if closed else art, wave, sway, breath, arm > 0)))
        times.append(120)
    frames[0].save(
        OUT / f"say-{name}.gif",
        save_all=True,
        append_images=frames[1:],
        duration=times,
        loop=0,
        disposal=2,
        transparency=0,
        optimize=False,
    )
    # Shown instead of the GIF when the reader asked for less motion.
    frames[0].save(OUT / f"say-{name}.png", transparency=0, optimize=True)


def bubble() -> None:
    """A 300px wide bubble: a round top, and a round bottom with the tail. Drawn at 2x."""
    s, w, cap, tail, line = 4, 300, 36, 26, 3
    big = Image.new("RGBA", (w * s, (2 * cap + tail) * s), (255, 255, 255, 0))
    d = ImageDraw.Draw(big)
    y0 = 2 * cap - line  # the tail starts inside the outline, so its mouth is open
    tail_pts = [(122, y0 - 3), (112, 2 * cap + tail - 4), (156, y0 - 2)]
    d.ellipse((0, 0, w * s - 1, 2 * cap * s - 1), fill=(*INK, 255))
    for a, b in pairwise(tail_pts):
        d.line([(a[0] * s, a[1] * s), (b[0] * s, b[1] * s)], fill=(*INK, 255), width=2 * line * s)
    for x, y in tail_pts:
        r = line * s
        d.ellipse((x * s - r, y * s - r, x * s + r, y * s + r), fill=(*INK, 255))
    d.polygon([(x * s, y * s) for x, y in tail_pts], fill=(255, 255, 255, 255))
    d.ellipse(
        (line * s, line * s, (w - line) * s - 1, (2 * cap - line) * s - 1),
        fill=(255, 255, 255, 255),
    )
    im = big.resize((w * 2, (2 * cap + tail) * 2), Image.LANCZOS)
    im.crop((0, 0, w * 2, cap * 2)).save(OUT / "bubble-top.png", optimize=True)
    im.crop((0, cap * 2, w * 2, im.height)).save(OUT / "bubble-bottom.png", optimize=True)


if __name__ == "__main__":
    animate("wave", 9)
    animate("magnifier", 0)
    bubble()
