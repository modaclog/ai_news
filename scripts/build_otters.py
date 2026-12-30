"""Build the silhouette otters in docs/assets/email/v5/ (owner 2026-12-30).

Run from the repo root (resvg-py draws the SVGs; the project itself does not need it):
    uv run --with resvg-py python scripts/build_otters.py

scripts/otters/*.svg is the source art: a white otter without an outline, black strokes, no
background. White on white is invisible, so every place that shows it must be a strong
purple. Mail apps run no animation code, so the motion is a GIF. Published versions are
never overwritten: once v5 is live, change the art by adding v6.
"""

import io
import math
import re
import shutil
from pathlib import Path

import resvg_py
from PIL import Image, ImageChops, ImageDraw

ART = Path("scripts/otters")
OUT = Path("docs/assets/email/v5")
PROMO_IN, PROMO_OUT = Path("docs/assets/email/promo-v3"), Path("docs/assets/email/promo-v4")
VIOLET, PLUM = (109, 74, 255), (82, 48, 219)
LIGHT = (137, 109, 255)
POSES = ("wave", "magnifier", "read", "tool", "chalkboard")
# Icon: circle color, zoom, and the point of the drawing (share of its width and height)
# that sits in the middle of the circle. Tall otters show the upper body, so the face is large.
ICONS = {
    "wave": (PLUM, 0.92, 0.66, 0.27),
    "magnifier": (VIOLET, 0.53, 0.48, 0.50),
    "read": (PLUM, 0.60, 0.40, 0.50),
    "tool": (PLUM, 0.92, 0.55, 0.27),
    "chalkboard": (VIOLET, 0.68, 0.48, 0.35),
}
FRAMES, FRAME_MS = 16, 120


def draw(pose: str, scale: float, turn: dict[str, float] | None = None, blink: bool = False):
    """One otter as RGBA. `turn` rotates a movable part (arm, tail) by degrees."""
    svg = (ART / f"{pose}.svg").read_text(encoding="utf-8")
    for part, deg in (turn or {}).items():
        svg = re.sub(
            rf'id="{part}" data-pivot="([^"]+)"',
            lambda m, d=deg: f'transform="rotate({d:.2f} {m[1]})"',
            svg,
        )
    if blink:
        svg = svg.replace('id="eyes"', 'display="none"').replace('id="shut" display="none"', "")
    width = float(re.search(r'width="([\d.]+)"', svg)[1])
    png = resvg_py.svg_to_bytes(svg_string=svg, width=round(width * scale))
    return Image.open(io.BytesIO(bytes(png))).convert("RGBA")


def icon(pose: str, size: int = 240) -> Image.Image:
    color, zoom, fx, fy = ICONS[pose]
    n = size * 2
    art = draw(pose, zoom * 2)
    tile = Image.new("RGBA", (n, n), (*color, 255))
    tile.alpha_composite(
        *_clip(art, round(n / 2 - art.width * fx), round(n / 2 - art.height * fy), n, n)
    )
    # The rim keeps the circle whole where the white body reaches its edge.
    ImageDraw.Draw(tile).ellipse((0, 0, n - 1, n - 1), outline=(*color, 255), width=14)
    mask = Image.new("L", (n * 2, n * 2), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, n * 2 - 1, n * 2 - 1), fill=255)
    tile.putalpha(mask.resize((n, n), Image.LANCZOS))
    return tile.resize((size, size), Image.LANCZOS)


def _clip(art: Image.Image, x: int, y: int, w: int, h: int):
    """alpha_composite takes no negative offset, so cut what falls outside first."""
    left, top = max(0, -x), max(0, -y)
    art = art.crop((left, top, min(art.width, w - x), min(art.height, h - y)))
    return art, (max(0, x), max(0, y))


def hero() -> Image.Image:
    w, h = 1280, 560
    im = Image.new("RGBA", (w * 2, h * 2), (*VIOLET, 255))
    d = ImageDraw.Draw(im)
    d.ellipse((760, -160, 2360, 1440), fill=(*(LIGHT), 255))
    d.rectangle((0, 1000, w * 2, h * 2), fill=(*PLUM, 255))
    for pose, scale, x in (("wave", 1.72, 150), ("read", 2.5, 1010)):
        art = draw(pose, scale)
        im.alpha_composite(art, (x, 1030 - art.height))
    return im.convert("RGB").resize((w, h), Image.LANCZOS)


def promo(name: str, old: tuple[int, int, int, int], scale: float, x: int, y: int) -> None:
    """The 기로기 banner with the silhouette otter. `old` is the box of the painted otter."""
    im = Image.open(PROMO_IN / name).convert("RGBA")
    im.paste(im.getpixel((old[0] - 10, old[1] - 10)), old)  # the banner is one flat blue
    im.alpha_composite(*_clip(draw("tool", scale), x, y, im.width, im.height))
    im.convert("RGB").save(PROMO_OUT / name, quality=92, optimize=True)


def animate(pose: str, scale: float, arm: float, tail: float) -> None:
    """A looping GIF. Edge pixels are blended with the violet panel, the rest is see-through."""
    frames = []
    for i in range(FRAMES):
        t = i / FRAMES
        # Two waves, then a rest with a blink; the ends meet, so the loop has no jump.
        turn = {
            "arm": arm * math.sin(4 * math.pi * min(t / 0.65, 1.0)),
            "tail": tail * math.sin(2 * math.pi * t),
        }
        art = draw(pose, scale, turn, blink=i in (12, 13))
        frame = Image.new("RGBA", art.size, (*VIOLET, 255))
        frame.alpha_composite(art)
        frames.append(frame.convert("RGB"))
    palette = _ramps()
    out = []
    for frame in frames:
        q = frame.quantize(palette=palette, dither=Image.Dither.NONE)
        same = ImageChops.difference(frame, Image.new("RGB", frame.size, VIOLET)).convert("L")
        q.paste(0, mask=same.point(lambda v: 255 if v == 0 else 0))
        out.append(q)
    out[0].save(
        OUT / f"say-{pose}.gif",
        save_all=True,
        append_images=out[1:],
        duration=FRAME_MS,
        loop=0,
        disposal=2,
        transparency=0,
        optimize=False,
    )
    # Shown instead of the GIF when the reader asked for less motion.
    draw(pose, scale).save(OUT / f"say-{pose}.png", optimize=True)


def _ramps() -> Image.Image:
    """Palette: violet first (see-through), then the blends between violet, white and ink."""
    white, ink = (255, 255, 255), (17, 18, 19)
    colors = [VIOLET]
    for a, b in ((VIOLET, white), (white, ink), (ink, VIOLET)):
        colors += [
            tuple(round(p + (q - p) * k / 8) for p, q in zip(a, b, strict=True)) for k in range(8)
        ]
    colors += [VIOLET] * (256 - len(colors))
    im = Image.new("P", (1, 1))
    im.putpalette([v for c in colors for v in c])
    return im


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name in POSES:
        draw(name, 1.0).save(OUT / f"otter-{name}.png", optimize=True)
        icon(name).save(OUT / f"icon-{name}.png", optimize=True)
    hero().save(OUT / "hero.jpg", quality=88, optimize=True)
    PROMO_OUT.mkdir(parents=True, exist_ok=True)
    promo("girogi-wide.jpg", (1370, 120, 1670, 400), 1.02, 1375, 95)
    promo("girogi-mail.jpg", (570, 140, 830, 380), 0.95, 560, 105)
    shutil.copyfile(PROMO_IN / "girogi-mobile.jpg", PROMO_OUT / "girogi-mobile.jpg")  # no otter
    animate("wave", 0.95, 9, 4)
    animate("magnifier", 1.1, 3, 4)
