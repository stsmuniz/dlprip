"""Logo e ícones: arquivos presentes, variante por tema e ícone com os tamanhos do Windows."""

import struct

from dlprip.config.defaults import ASSET_FILES, ASSETS_DIR, ICON_FILE
from dlprip.ui.theme import DARK, LIGHT, logo_src

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def png_size(data: bytes) -> tuple[int, int]:
    assert data[:8] == PNG_SIGNATURE
    return struct.unpack(">II", data[16:24])


def test_all_assets_exist():
    for name in ASSET_FILES:
        assert (ASSETS_DIR / name).is_file(), name


def test_logo_variant_follows_palette():
    assert logo_src(DARK) == "logo_dark.png"   # nota branca sobre fundo escuro
    assert logo_src(LIGHT) == "logo_light.png"  # nota preta sobre fundo claro
    for p in (DARK, LIGHT):
        assert (ASSETS_DIR / logo_src(p)).is_file()


def test_logos_are_square_and_sized_for_hidpi():
    for name in ("logo_dark.png", "logo_light.png", "icon.png"):
        w, h = png_size((ASSETS_DIR / name).read_bytes())
        assert w == h >= 256, name


def test_icon_has_windows_sizes():
    data = (ASSETS_DIR / ICON_FILE).read_bytes()
    reserved, kind, count = struct.unpack("<HHH", data[:6])
    assert (reserved, kind) == (0, 1)  # 1 = ícone
    sizes = set()
    for i in range(count):
        w, h = struct.unpack("<BB", data[6 + 16 * i: 8 + 16 * i])
        sizes.add((w or 256, h or 256))  # 0 significa 256
    assert {(16, 16), (32, 32), (48, 48), (256, 256)} <= sizes
