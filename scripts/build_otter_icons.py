"""Build the otter set in docs/assets/email/v5/: a black-and-white otter on purple (owner 2026-12-30).

Run from the repo root:
    uv run python scripts/build_otter_icons.py <cutout-dir>

<cutout-dir> holds cut_wave.png and cut_read.png: figma-assets/otter-wave.png and
moalog-banner.png with the background removed (rembg, isnet-general-use). The three v3
stickers are already transparent. Output: five stickers with one white outline, a round
purple icon of each, and the email hero. v4 is the same set with the otter in color.
Published versions are never overwritten: change the art by adding v6.
"""

import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

V3 = Path("docs/assets/email/v3")
OUT = Path("docs/assets/email/v5")
VIOLET = (109, 74, 255)
# One shade of the brand purple per otter.
SHADES = {
    "tool": (201, 187, 255),
    "magnifier": VIOLET,
    "chalkboard": (228, 219, 255),
    "read": (157, 132, 255),
    "wave": (74, 43, 204),
}
# The circle each icon shows, in sticker pixels: center x, center y, diameter. The otter sits in
# the middle and its flat lower edge falls outside the circle.
FRAMES = {
    "tool": (212, 190, 358),
    "magnifier": (205, 198, 346),
    "chalkboard": (256, 180, 312),
    "read": (312, 244, 492),
    "wave": (208, 206, 406),
}


# The half-transparent chair back behind the reading otter, in source pixels.
CHAIR_BACK = [(1052, 250), (1054, 360), (1066, 440), (1074, 524), (1260, 524), (1260, 250)]


def grow(mask: Image.Image, px: int) -> Image.Image:
    """Dilate a mask with round corners (a blur, then a low threshold)."""
    big = mask.resize((mask.width * 2, mask.height * 2)).filter(ImageFilter.GaussianBlur(px))
    big = big.point(lambda v: 255 if v > 14 else 0).filter(ImageFilter.GaussianBlur(4))
    big = big.point(lambda v: max(0, min(255, (v - 96) * 4)))
    return big.resize(mask.size, Image.LANCZOS)


def sticker(src: Image.Image, height: int, crop_bottom: float = 1.0, erase=None) -> Image.Image:
    """Harden the cutout's alpha, keep its largest shape, add the white outline."""
    im = src.convert("RGBA")
    if erase:
        a = im.getchannel("A")
        ImageDraw.Draw(a).polygon(erase, fill=0)
        im.putalpha(a)
    im = im.crop((0, 0, im.width, round(im.height * crop_bottom)))
    alpha = im.getchannel("A").point(lambda a: max(0, min(255, (a - 150) * 4)))
    solid = alpha.point(lambda a: 255 if a else 0).filter(ImageFilter.MinFilter(3))
    best, box = 0, None
    for y in range(0, im.height, 12):
        for x in range(0, im.width, 12):
            if solid.getpixel((x, y)) == 255:
                ImageDraw.floodfill(solid, (x, y), 128)
                part = solid.point(lambda v: 255 if v == 128 else 0)
                size = sum(part.histogram()[255:])
                if size > best:
                    best, box = size, part
                solid = solid.point(lambda v: 1 if v == 128 else v)
    keep = box.filter(ImageFilter.MaxFilter(9))
    im.putalpha(ImageChops.multiply(alpha, keep))
    im = im.crop(im.getchannel("A").getbbox())
    pad = 14
    im = im.resize((round(im.width * (height - 2 * pad) / im.height), height - 2 * pad))
    big = Image.new("RGBA", (im.width + 2 * pad, height), (0, 0, 0, 0))
    big.paste(im, (pad, pad), im)
    ring = grow(big.getchannel("A"), 9)
    out = Image.new("RGBA", big.size, (255, 255, 255, 0))
    out.putalpha(ring)
    return Image.alpha_composite(out, big)


def mono(art: Image.Image) -> Image.Image:
    """The otter in black and white, with more contrast than a plain grayscale."""

    def tone(v: int) -> int:
        x = min(1.0, max(0.0, (v / 255 - 0.10) / 0.80))
        return round(255 * (0.55 * x * x * (3 - 2 * x) + 0.45 * x))

    gray = art.convert("L").point([tone(v) for v in range(256)])
    return Image.merge("RGBA", (gray, gray, gray, art.getchannel("A")))


def icon(
    art: Image.Image, shade: tuple[int, int, int], frame: tuple[int, int, int], size: int = 240
) -> Image.Image:
    """A round purple tile filled by the otter. `frame` is the circle on the sticker."""
    cx, cy, d = frame
    s = size * 3
    view = art.crop((cx - d // 2, cy - d // 2, cx - d // 2 + d, cy - d // 2 + d))
    tile = Image.new("RGBA", (s, s), (*shade, 255))
    tile.alpha_composite(view.resize((s, s), Image.LANCZOS))
    mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, s - 1, s - 1), fill=255)
    tile.putalpha(mask)
    return tile.resize((size, size), Image.LANCZOS)


def hero(art: Image.Image) -> Image.Image:
    """1280x560 email banner: the reading otter on purple with a few paper shapes."""
    w, h = 1280, 560
    im = Image.new("RGB", (w, h), VIOLET)
    d = ImageDraw.Draw(im, "RGBA")
    d.ellipse((330, 60, 950, 680), fill=(133, 104, 255, 255))
    for x, y, a, fill in (
        (150, 130, -14, (255, 255, 255)),
        (1010, 110, 12, (228, 219, 255)),
        (90, 350, 10, (201, 187, 255)),
        (1060, 340, -9, (255, 255, 255)),
    ):
        card = Image.new("RGBA", (130, 150), (0, 0, 0, 0))
        c = ImageDraw.Draw(card)
        c.rounded_rectangle((0, 0, 129, 149), 14, fill=fill)
        c.rounded_rectangle((16, 16, 113, 70), 8, fill=(109, 74, 255, 90))
        for i, n in enumerate((97, 97, 60)):
            c.rounded_rectangle((16, 84 + i * 18, 16 + n, 92 + i * 18), 4, fill=(74, 43, 204, 110))
        card = card.rotate(a, expand=True, resample=Image.BICUBIC)
        im.paste(card, (x, y), card)
    a = art.resize((round(art.width * 500 / art.height), 500), Image.LANCZOS)
    im.paste(a, ((w - a.width) // 2, h - 488), a)
    return im


def main(cutouts: Path) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    art = {n: Image.open(V3 / f"otter-{n}.png").convert("RGBA") for n in ("tool", "magnifier")}
    art["chalkboard"] = Image.open(V3 / "otter-chalkboard.png").convert("RGBA")
    art["wave"] = sticker(Image.open(cutouts / "cut_wave.png"), 440)
    # The chair legs end in grass, so the reading otter is cut below the seat.
    art["read"] = sticker(Image.open(cutouts / "cut_read.png"), 560, 0.79, CHAIR_BACK)
    art = {name: mono(im) for name, im in art.items()}
    for name, im in art.items():
        q = im.quantize(256, method=Image.FASTOCTREE, dither=Image.Dither.FLOYDSTEINBERG)
        q.save(OUT / f"otter-{name}.png", optimize=True)
        icon(im, SHADES[name], FRAMES[name]).quantize(256, method=Image.FASTOCTREE).save(
            OUT / f"icon-{name}.png", optimize=True
        )
    hero(art["read"]).save(OUT / "hero.jpg", quality=86, optimize=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
