"""The README's pictures exist, carry alt text, and the hero GIF and social preview fit GitHub."""

import re
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")
IMAGES = re.findall(r"<img\s[^>]*>", README)


def test_every_readme_image_exists_and_has_alt_text():
    assert IMAGES
    for tag in IMAGES:
        src = re.search(r'src="([^"]+)"', tag).group(1)
        alt = re.search(r'alt="([^"]*)"', tag)
        assert (ROOT / src).is_file(), src
        assert alt and len(alt.group(1)) > 20, src


def test_hero_gif_is_from_the_matlab_run_and_under_8_mb():
    first = re.search(r'src="([^"]+)"', IMAGES[0]).group(1)
    assert first == "assets/matlab_hero.gif"
    assert (ROOT / first).stat().st_size < 8e6


def test_social_preview_is_1280_by_640():
    with Image.open(ROOT / "assets" / "social-preview.png") as im:
        assert im.size == (1280, 640)
