"""Baixa, verifica e prepara o FFmpeg/ffprobe e o Deno distribuídos com o app (Windows x64).

Uso (na raiz do projeto):
    uv run python scripts/baixar_ferramentas.py            # só baixa se faltar algo
    uv run python scripts/baixar_ferramentas.py --forcar   # baixa de novo

Resultado em vendor/tools/ (fora do git). O build (packaging/build_windows.ps1) copia essa
pasta para dist/DLPRIP/tools/, e o app a usa antes do PATH (config.defaults.bundled_tools_dir).

Origens e licenças:
- FFmpeg 9.1, build LGPL "shared" do FFmpeg-Builds (BtbN), indicado em ffmpeg.org para
  Windows. Somente LGPL: o build GPL não é usado para não impor a GPL ao app. Integridade
  verificada com o checksums.sha256 publicado na mesma release.
- Deno (MIT), versão fixada, verificada com o SHA-256 fixado abaixo e o publicado pelo projeto.
Nenhum binário baixado é executado por este script.
"""

import argparse
import hashlib
import re
import shutil
import sys
import urllib.request
import zipfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENDOR = ROOT / "vendor"
DOWNLOADS = VENDOR / "downloads"
TOOLS = VENDOR / "tools"
LICENSES = TOOLS / "licencas"
MANIFEST = TOOLS / "VERSOES.txt"

FFMPEG_RELEASE = "https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/latest"
FFMPEG_ZIP = "ffmpeg-n9.1-latest-win64-lgpl-shared-9.1.zip"
FFMPEG_KEEP = re.compile(r"^(ffmpeg|ffprobe)\.exe$|\.dll$", re.I)  # ffplay não é usado

DENO_VERSION = "2.9.8"
DENO_ZIP = "deno-x86_64-pc-windows-msvc.zip"
DENO_URL = f"https://github.com/denoland/deno/releases/download/v{DENO_VERSION}/{DENO_ZIP}"
DENO_SHA256 = "cba84b26e0df5ae7f74fc66b86a95b866872a86292ebd84fa1e959927edd93bf"
DENO_LICENSE_URL = f"https://raw.githubusercontent.com/denoland/deno/v{DENO_VERSION}/LICENSE.md"

USER_AGENT = "dlprip-build"


def download(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"baixando {url}")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(request, timeout=60) as response, tmp.open("wb") as out:
        shutil.copyfileobj(response, out, 1024 * 1024)
    tmp.replace(dest)
    return dest


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify(path: Path, expected: str) -> str:
    actual = sha256(path)
    if actual.lower() != expected.lower():
        path.unlink(missing_ok=True)
        raise SystemExit(f"SHA-256 não confere para {path.name}: esperado {expected}, obtido {actual}")
    print(f"ok   {path.name}  sha256 {actual}")
    return actual


def published_ffmpeg_checksum() -> str:
    sums = download(f"{FFMPEG_RELEASE}/checksums.sha256", DOWNLOADS / "ffmpeg-checksums.sha256")
    for line in sums.read_text("utf-8").splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*") == FFMPEG_ZIP:
            return parts[0]
    raise SystemExit(f"{FFMPEG_ZIP} não consta em checksums.sha256 da release")


def ffmpeg_revision(exe: Path) -> str:
    """Revisão gravada no binário (ex.: n9.1-7-gb19b76de55-20261130), sem executá-lo."""
    match = re.search(rb"n\d+\.\d+-\d+-g[0-9a-f]{7,40}-\d{8}", exe.read_bytes())
    return match.group(0).decode() if match else "desconhecida"


def install_ffmpeg() -> dict[str, str]:
    archive = DOWNLOADS / FFMPEG_ZIP
    expected = published_ffmpeg_checksum()
    if not archive.exists() or sha256(archive) != expected:
        download(f"{FFMPEG_RELEASE}/{FFMPEG_ZIP}", archive)
    digest = verify(archive, expected)
    with zipfile.ZipFile(archive) as zf:
        for info in zf.infolist():
            parts = Path(info.filename).parts
            name = parts[-1]
            if len(parts) == 3 and parts[1] == "bin" and FFMPEG_KEEP.search(name):
                (TOOLS / name).write_bytes(zf.read(info))
            elif len(parts) == 2 and name == "LICENSE.txt":
                (LICENSES / "FFmpeg-LGPL-3.0.txt").write_bytes(zf.read(info))
    revision = ffmpeg_revision(TOOLS / "ffmpeg.exe")
    commit = re.search(r"-g([0-9a-f]+)-", revision)
    return {
        "revision": revision,
        "sha256": digest,
        "source": (f"https://github.com/FFmpeg/FFmpeg/tree/{commit.group(1)}" if commit
                   else "https://github.com/FFmpeg/FFmpeg"),
    }


def install_deno() -> str:
    archive = DOWNLOADS / f"deno-{DENO_VERSION}-{DENO_ZIP}"
    if not archive.exists() or sha256(archive) != DENO_SHA256:
        download(DENO_URL, archive)
    published = download(f"{DENO_URL}.sha256sum", DOWNLOADS / f"deno-{DENO_VERSION}.sha256sum")
    if DENO_SHA256 not in published.read_text("utf-8", errors="replace").lower():
        raise SystemExit("O SHA-256 publicado pelo Deno não confere com o fixado neste script")
    digest = verify(archive, DENO_SHA256)
    with zipfile.ZipFile(archive) as zf:
        (TOOLS / "deno.exe").write_bytes(zf.read("deno.exe"))
    download(DENO_LICENSE_URL, LICENSES / "Deno-MIT.md")
    return digest


def write_manifest(ffmpeg: dict[str, str], deno_sha: str) -> None:
    MANIFEST.write_text(
        "Ferramentas de terceiros distribuídas com o DLPRIP\n"
        f"Preparadas em {date.today():%d/%m/%Y} por scripts/baixar_ferramentas.py\n\n"
        "FFmpeg e ffprobe (ffmpeg.exe, ffprobe.exe e as DLLs av*/sw*)\n"
        f"  Versão: {ffmpeg['revision']}\n"
        "  Licença: GNU LGPL 3.0 (licencas/FFmpeg-LGPL-3.0.txt)\n"
        f"  Código-fonte: {ffmpeg['source']}\n"
        "  Build: https://github.com/FFmpeg-Builds/FFmpeg-Builds (variante win64-lgpl-shared)\n"
        f"  Arquivo: {FFMPEG_ZIP}  sha256 {ffmpeg['sha256']}\n"
        "  São programas separados, chamados pelo DLPRIP como processos; podem ser substituídos\n"
        "  por outra build compatível colocando os arquivos nesta pasta.\n\n"
        "Deno (deno.exe), runtime JavaScript usado pelo yt-dlp\n"
        f"  Versão: {DENO_VERSION}\n"
        "  Licença: MIT (licencas/Deno-MIT.md)\n"
        f"  Código-fonte: https://github.com/denoland/deno/tree/v{DENO_VERSION}\n"
        f"  Arquivo: {DENO_ZIP}  sha256 {deno_sha}\n",
        encoding="utf-8",
    )


def is_ready() -> bool:
    needed = ["ffmpeg.exe", "ffprobe.exe", "deno.exe", "VERSOES.txt"]
    return (all((TOOLS / n).is_file() for n in needed)
            and f"Versão: {DENO_VERSION}" in MANIFEST.read_text("utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--forcar", action="store_true", help="baixa e extrai de novo")
    args = parser.parse_args()
    if sys.platform != "win32":
        raise SystemExit("As ferramentas incluídas são para Windows x64.")
    if is_ready() and not args.forcar:
        print(f"Ferramentas já preparadas em {TOOLS}")
        return
    shutil.rmtree(TOOLS, ignore_errors=True)
    LICENSES.mkdir(parents=True)
    ffmpeg = install_ffmpeg()
    deno_sha = install_deno()
    write_manifest(ffmpeg, deno_sha)
    total = sum(p.stat().st_size for p in TOOLS.rglob("*") if p.is_file())
    print(f"Pronto: {TOOLS} ({total / 1024 / 1024:.0f} MB)")


if __name__ == "__main__":
    main()
