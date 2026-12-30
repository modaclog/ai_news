"""Guards for the published email assets in docs/assets/email/ (v5 in use; v1-v4 kept for sent mail)."""

import math
from pathlib import Path

import pytest
from PIL import Image, ImageChops

EMAIL_DIR = Path(__file__).resolve().parent.parent / "docs" / "assets" / "email"
ASSET_DIR = EMAIL_DIR / "v3"
V2_DIR = EMAIL_DIR / "v2"
V1_DIR = EMAIL_DIR / "v1"
MAX_BYTES = 200 * 1024

BANNERS = ("otter-banner.jpg", "otter-wave.jpg")
# White-outlined stickers of v3; v4 is made from them.
OTTERS = {
    "otter-tool.png": (382, 400),
    "otter-magnifier.png": (361, 400),
    "otter-chalkboard.png": (419, 380),
}
ALL_FILES = set(BANNERS) | set(OTTERS)


V4_DIR = EMAIL_DIR / "v4"
V5_DIR = EMAIL_DIR / "v5"
# v4 is the painted otter in color, v5 the white silhouette with glasses; both on purple.
ICON_SETS = [V4_DIR, V5_DIR]
MOTION = {f"say-{p}.{x}" for p in ("wave", "magnifier") for x in ("gif", "png")}
POSES = ("tool", "magnifier", "chalkboard", "read", "wave")


@pytest.mark.parametrize("folder", ICON_SETS, ids=lambda d: d.name)
def test_icon_set_files_and_sizes(folder):
    names = {"hero.jpg", *(f"icon-{p}.png" for p in POSES), *(f"otter-{p}.png" for p in POSES)}
    extra = MOTION if folder == V5_DIR else set()
    assert {p.name for p in folder.iterdir()} == names | extra
    assert all((folder / n).stat().st_size <= MAX_BYTES for n in names | extra)
    with Image.open(folder / "hero.jpg") as im:
        assert (im.format, im.size) == ("JPEG", (1280, 560))


@pytest.mark.parametrize("folder", ICON_SETS, ids=lambda d: d.name)
@pytest.mark.parametrize("pose", POSES)
def test_icon_is_a_round_purple_tile(folder, pose):
    """Owner 2026-12-30: the otter without its background on a purple tile."""
    with Image.open(folder / f"icon-{pose}.png") as im:
        assert im.size == (240, 240)
        rgba = im.convert("RGBA")
    assert rgba.getpixel((0, 0))[3] == 0  # outside the circle
    # Inside it the purple shows beside the head, on one side at least.
    sides = [rgba.getpixel(p) for p in ((50, 30), (204, 50))]
    assert any(a >= 250 and b > r > g and b - g > 30 for r, g, b, a in sides)
    if folder == V4_DIR:
        # The painted otter fills the circle down to its lower edge.
        r, _, b, a = rgba.getpixel((120, 232))
        assert a >= 250 and b < r


@pytest.mark.parametrize("pose", POSES)
def test_v5_icon_keeps_a_purple_rim(pose):
    """The body is white like the page, so a rim has to keep the circle whole."""
    with Image.open(V5_DIR / f"icon-{pose}.png") as im:
        rgba = im.convert("RGBA")
    for deg in range(0, 360, 10):
        x = round(119.5 + 116 * math.cos(math.radians(deg)))
        y = round(119.5 + 116 * math.sin(math.radians(deg)))
        r, g, b, a = rgba.getpixel((x, y))
        assert a >= 250 and b - g > 100 and b - r > 100, (deg, r, g, b)


@pytest.mark.parametrize("pose", POSES)
def test_v5_otter_is_black_and_white(pose):
    """Owner 2026-12-30: only the background is purple, never the otter."""
    with Image.open(V5_DIR / f"otter-{pose}.png") as im:
        rgba = im.convert("RGBA")
    assert rgba.getpixel((0, 0))[3] == 0
    seen = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
    seen.alpha_composite(rgba)
    r, g, b, _ = seen.split()
    for x, y in ((r, g), (g, b)):
        assert ImageChops.difference(x, y).getextrema()[1] <= 6


@pytest.mark.parametrize("pose", POSES)
def test_v4_otter_has_no_background_and_a_white_outline(pose):
    with Image.open(V4_DIR / f"otter-{pose}.png") as im:
        rgba = im.convert("RGBA")
    assert rgba.getpixel((0, 0))[3] == 0
    # The palette stores some opaque pixels as alpha 254.
    rgba.putalpha(rgba.getchannel("A").point(lambda a: 255 if a >= 250 else a))
    edge, light = outline_lightness(rgba)
    assert edge >= 200 and light / edge > 0.95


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


@pytest.mark.parametrize("name", ["wave", "magnifier"])
def test_moving_otter_loops_and_stays_light(name):
    path = EMAIL_DIR / "v5" / f"say-{name}.gif"
    assert path.stat().st_size <= MAX_BYTES
    with Image.open(path) as im:
        assert im.n_frames >= 12 and im.info["loop"] == 0
        # Mail apps that do not play it show the first frame, so that one is a full otter.
        assert im.convert("RGBA").getchannel("A").histogram()[255] > 40_000
