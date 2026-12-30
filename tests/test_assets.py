"""Guards for the published email assets in docs/assets/email/ (v3 in use; v1, v2 kept for sent mail)."""

from pathlib import Path

import pytest
from PIL import Image

EMAIL_DIR = Path(__file__).resolve().parent.parent / "docs" / "assets" / "email"
ASSET_DIR = EMAIL_DIR / "v3"
V2_DIR = EMAIL_DIR / "v2"
V1_DIR = EMAIL_DIR / "v1"
MAX_BYTES = 200 * 1024

BANNERS = ("otter-banner.jpg", "otter-wave.jpg")
# White-outlined stickers, more than 2x of the 150-160 px high email slots.
OTTERS = {
    "otter-tool.png": (382, 400),
    "otter-magnifier.png": (361, 400),
    "otter-chalkboard.png": (419, 380),
}
ALL_FILES = set(BANNERS) | set(OTTERS)


def test_exact_asset_set():
    assert {p.name for p in ASSET_DIR.iterdir()} == ALL_FILES


@pytest.mark.parametrize("name", sorted(ALL_FILES))
def test_asset_size_limit(name):
    path = ASSET_DIR / name
    assert path.is_file()
    assert path.stat().st_size <= MAX_BYTES


@pytest.mark.parametrize("name", BANNERS)
def test_banner_is_2x_jpeg(name):
    with Image.open(ASSET_DIR / name) as im:
        assert im.format == "JPEG"
        assert im.size == (1280, 719)


@pytest.mark.parametrize(("name", "size"), sorted(OTTERS.items()))
def test_otter_has_real_alpha(name, size):
    with Image.open(ASSET_DIR / name) as im:
        assert im.format == "PNG"
        assert im.size == size
        assert im.has_transparency_data
        rgba = im.convert("RGBA")
    assert rgba.getchannel("A").getextrema() == (0, 255)
    w, h = size
    for xy in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        assert rgba.getpixel(xy)[3] == 0


def outline_lightness(rgba: Image.Image) -> tuple[int, int]:
    """Count the outermost opaque pixels, and how many of them are near white.

    Outermost: alpha 255 with a 4-neighbor that is not. A sticker's white outline makes
    nearly all of them light; art cut without the outline leaves dark strokes there.
    """
    width, height = rgba.size
    px = rgba.load()
    edge = light = 0
    for y in range(height):
        for x in range(width):
            if px[x, y][3] != 255:
                continue
            around = ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
            if all(
                0 <= nx < width and 0 <= ny < height and px[nx, ny][3] == 255 for nx, ny in around
            ):
                continue
            edge += 1
            light += min(px[x, y][:3]) >= 200
    return edge, light


def test_outline_check_flags_a_dark_edge():
    im = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
    im.paste((30, 30, 30, 255), (10, 10, 30, 30))
    edge, light = outline_lightness(im)
    assert edge > 0 and light == 0


@pytest.mark.parametrize("name", sorted(OTTERS))
def test_otter_sticker_has_a_white_outline(name):
    with Image.open(ASSET_DIR / name) as im:
        edge, light = outline_lightness(im.convert("RGBA"))
    assert edge >= 200
    assert light / edge > 0.95


@pytest.mark.parametrize("old", [V1_DIR, V2_DIR])
def test_old_versions_stay_published_for_sent_mail(old):
    # Emails already sent link to v1 and v2; they must never be removed.
    assert {p.name for p in old.iterdir()} == ALL_FILES


@pytest.mark.parametrize("name", BANNERS)
def test_v3_banners_match_v2(name):
    assert (ASSET_DIR / name).read_bytes() == (V2_DIR / name).read_bytes()
