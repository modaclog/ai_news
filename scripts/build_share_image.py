"""Build docs/assets/web/share-v1.png, the picture KakaoTalk and others show for a shared link
(owner 2026-12-30: the otter in the middle).

Run from the repo root:
    uv run --with resvg-py python scripts/build_share_image.py

One otter in the middle, because each app cuts the picture its own way (2:1, 1.91:1, square).
Apps keep a shared picture for days, so a changed picture needs a new name: share-v2.png.
"""

from pathlib import Path

from build_otters import VIOLET, draw
from PIL import Image

OUT = Path("docs/assets/web/share-v1.png")
W, H = 1200, 630
SCALE, TOP = 2.15, 64  # the otter runs out of the lower edge


def share() -> Image.Image:
    art = draw("wave", SCALE * 2)
    upper = art.crop((0, 0, art.width, (H - TOP) * 2))
    left, _, right, _ = upper.getbbox()  # head to waving hand, without the tail below
    im = Image.new("RGBA", (W * 2, H * 2), (*VIOLET, 255))
    im.alpha_composite(
        upper.crop((left, 0, right, upper.height)), (W - (right - left) // 2, TOP * 2)
    )
    return im.convert("RGB").resize((W, H), Image.LANCZOS)


if __name__ == "__main__":
    share().save(OUT, optimize=True)
