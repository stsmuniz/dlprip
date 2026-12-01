"""Gera os derivados do logo a partir dos originais em branding/.

Uso (na raiz do projeto):  uv run python scripts/gerar_logos.py

Originais (2000 px, fundo transparente):
    branding/dlprip_dark.png   nota branca, para fundos escuros
    branding/dlprip_light.png  nota preta, para fundos claros

Saídas:
    src/dlprip/assets/logo_dark.png, logo_light.png   usados na interface (256 px)
    src/dlprip/assets/icon.png, icon.ico              ícone da janela e do executável
    docs/img/logo_dark.png, logo_light.png            README e documentação (256 px)

O ícone precisa funcionar em barras de tarefas claras e escuras, então usa a versão de nota
preta com o interior do círculo preenchido de branco (como uma placa).
"""

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
BRANDING = ROOT / "branding"
ASSETS = ROOT / "src" / "dlprip" / "assets"
DOCS_IMG = ROOT / "docs" / "img"

UI_SIZE = 256
ICO_SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]
MARGIN = 0.02  # folga em volta do círculo, em fração do lado


def squared(img: Image.Image) -> Image.Image:
    """Recorta no conteúdo visível e centraliza num quadrado transparente com margem."""
    img = img.convert("RGBA")
    content = img.crop(img.getchannel("A").getbbox())
    side = round(max(content.size) * (1 + 2 * MARGIN))
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    canvas.alpha_composite(content, ((side - content.width) // 2, (side - content.height) // 2))
    return canvas


def with_white_disc(img: Image.Image) -> Image.Image:
    """Preenche o interior do anel com branco (o disco fica escondido sob o anel)."""
    alpha = img.getchannel("A")
    left, top, right, bottom = alpha.getbbox()
    cx, cy = (left + right) / 2, (top + bottom) / 2
    outer = min(right - left, bottom - top) / 2
    # mede a espessura do anel na horizontal, a partir da borda esquerda
    ring = next(x for x in range(int(left), int(cx)) if alpha.getpixel((x, int(cy))) < 128) - left
    r = outer - ring / 2  # meio do anel: cobre todo o interior sem vazar para fora
    base = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(base).ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 255, 255, 255))
    base.alpha_composite(img)
    return base


def resized(img: Image.Image, size: int) -> Image.Image:
    return img.resize((size, size), Image.Resampling.LANCZOS)


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    DOCS_IMG.mkdir(parents=True, exist_ok=True)
    logos = {v: squared(Image.open(BRANDING / f"dlprip_{v}.png")) for v in ("dark", "light")}
    for variant, img in logos.items():
        small = resized(img, UI_SIZE)
        small.save(ASSETS / f"logo_{variant}.png", optimize=True)
        small.save(DOCS_IMG / f"logo_{variant}.png", optimize=True)

    icon = with_white_disc(logos["light"])
    resized(icon, 256).save(ASSETS / "icon.png", optimize=True)
    # cada tamanho é reduzido a partir do original para manter a nitidez
    frames = [resized(icon, s) for s in ICO_SIZES]
    frames[-1].save(ASSETS / "icon.ico", format="ICO", sizes=[(s, s) for s in ICO_SIZES],
                    append_images=frames[:-1])
    for path in sorted([*ASSETS.iterdir(), *DOCS_IMG.iterdir()]):
        print(f"{path.relative_to(ROOT)}  {path.stat().st_size / 1024:.1f} KB")


if __name__ == "__main__":
    main()
