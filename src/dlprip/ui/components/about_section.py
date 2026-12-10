"""Seção “Sobre” das configurações: tecnologias, plataformas, licenças e privacidade."""

import sys
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

import flet as ft

from dlprip.config.defaults import (
    APP_COPYRIGHT,
    APP_LICENSE,
    APP_NAME,
    APP_VERSION,
    bundled_tools_dir,
)
from dlprip.domain.models import PROFILES
from dlprip.infrastructure.diagnostics import BUNDLED_DETAIL, DependencyReport
from dlprip.ui.context import UiContext
from dlprip.ui.theme import logo_src

DESCRIPTION = ("Aplicativo desktop para consultar, pré-visualizar e obter o áudio de conteúdos "
               "que você tem autorização para baixar.")
SUPPORTED_SITES_URL = "https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md"
APP_LICENSE_URL = "https://opensource.org/license/mit"


@dataclass(frozen=True, slots=True)
class Technology:
    name: str
    role: str
    license: str
    license_url: str
    homepage: str
    package: str | None = None      # versão lida do pacote Python instalado
    diagnostic: str | None = None   # versão lida do diagnóstico (binários externos)
    external_license: str | None = None  # quando a cópia usada é a do sistema, não a incluída


TECHNOLOGIES: tuple[Technology, ...] = (
    Technology("Python", "Linguagem e runtime do app", "PSF-2.0",
               "https://docs.python.org/3/license.html", "https://www.python.org"),
    Technology("Flet", "Interface desktop (Flutter)", "Apache-2.0",
               "https://github.com/flet-dev/flet/blob/main/LICENSE", "https://flet.dev",
               package="flet"),
    Technology("flet-video", "Preview embutido (media_kit/libmpv, com licenças próprias)",
               "Apache-2.0", "https://github.com/flet-dev/flet/blob/main/LICENSE",
               "https://flet.dev", package="flet-video"),
    Technology("yt-dlp", "Extração de metadados e mídia dos sites", "Unlicense",
               "https://github.com/yt-dlp/yt-dlp/blob/master/LICENSE",
               "https://github.com/yt-dlp/yt-dlp", package="yt-dlp"),
    Technology("yt-dlp-ejs", "Scripts JavaScript usados pelo yt-dlp no YouTube",
               "Unlicense, MIT e ISC", "https://github.com/yt-dlp/ejs/blob/main/LICENSE",
               "https://github.com/yt-dlp/ejs", package="yt-dlp-ejs"),
    Technology("FFmpeg / ffprobe", "Conversão para MP3 e validação do arquivo final",
               "LGPL-3.0", "https://ffmpeg.org/legal.html", "https://ffmpeg.org",
               diagnostic="ffmpeg", external_license="LGPL ou GPL, conforme o build"),
    Technology("Runtime JavaScript", "Executa os scripts JavaScript do yt-dlp (Deno no app)",
               "MIT", "https://github.com/denoland/deno/blob/main/LICENSE.md",
               "https://deno.com", diagnostic="runtime JS"),
    Technology("platformdirs", "Pastas de configurações, logs e temporários", "MIT",
               "https://github.com/tox-dev/platformdirs/blob/main/LICENSE",
               "https://github.com/tox-dev/platformdirs", package="platformdirs"),
)

PLATFORMS: tuple[str, ...] = (
    "Windows 10 e 11 (64 bits): executável pronto, com FFmpeg e Deno incluídos. Testado no "
    "Windows 11.",
    "macOS e Linux: a partir do código-fonte (Python 3.14 + uv), com FFmpeg e um runtime JS "
    "instalados no sistema. Ainda não testados.",
)

PRIVACY = ("Sem conta, sem telemetria e sem servidores próprios: nada é enviado ao desenvolvedor. "
           "Configurações e logs ficam só neste computador; cookies, quando usados, nunca são "
           "gravados nem registrados. Conteúdo com DRM nunca é baixado do serviço de origem, e "
           "transmissões ao vivo não são suportadas.")


def _package_version(name: str) -> str | None:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def technology_version(tech: Technology, report: DependencyReport | None) -> str:
    """Versão exibida: do pacote, do diagnóstico (com “incluído no app”) ou “—”."""
    if tech.name == "Python":
        return sys.version.split()[0]
    if tech.package:
        return _package_version(tech.package) or "—"
    item = report.get(tech.diagnostic) if report and tech.diagnostic else None
    if item is None:
        return "rode o diagnóstico"
    if not item.available:
        return "não encontrado"
    return f"{item.version} ({BUNDLED_DETAIL})" if item.detail == BUNDLED_DETAIL else item.version or "—"


def technology_license(tech: Technology, report: DependencyReport | None) -> str:
    """A licença fixa vale para a cópia incluída; a do sistema depende de como foi instalada."""
    if not tech.external_license:
        return tech.license
    item = report.get(tech.diagnostic) if report and tech.diagnostic else None
    if item is not None and item.available and item.detail != BUNDLED_DETAIL:
        return tech.external_license
    return tech.license


def licenses_folder() -> Path | None:
    """Licenças e versões das ferramentas incluídas (tools/licencas), se existirem."""
    folder = bundled_tools_dir()
    candidate = folder / "licencas" if folder else None
    return candidate if candidate and candidate.is_dir() else None


class AboutSection:
    def __init__(self, ctx: UiContext):
        self._ctx = ctx
        p = ctx.palette
        self._tech_rows = ft.Column(spacing=0)
        self.update_report(ctx.services.last_report)

        def link(label: str, url: str, icon=ft.Icons.OPEN_IN_NEW) -> ft.Control:
            async def open_url(_e):
                await ft.UrlLauncher().launch_url(url)
            return ft.TextButton(label, icon=icon, on_click=open_url, tooltip=url)

        def heading(text: str) -> ft.Control:
            return ft.Text(text, size=13, weight=ft.FontWeight.W_600, color=p.text)

        def paragraph(text: str) -> ft.Control:
            return ft.Text(text, size=13, color=p.muted, selectable=True)

        header = ft.Row([
            ft.Image(src=logo_src(p), width=64, height=64),
            ft.Column([
                ft.Text(APP_NAME, size=20, weight=ft.FontWeight.BOLD, color=p.text),
                ft.Text(f"Versão {APP_VERSION}", size=12, color=p.muted, selectable=True),
                ft.Text(DESCRIPTION, size=13, color=p.muted),
                ft.Row([
                    ft.Text(f"Software livre sob a licença {APP_LICENSE} · {APP_COPYRIGHT}",
                            size=12, color=p.muted),
                    link(f"Licença {APP_LICENSE}", APP_LICENSE_URL, ft.Icons.GAVEL),
                ], spacing=4, wrap=True),
            ], spacing=2, expand=True),
        ], spacing=16)

        formats = " · ".join(prof.label for prof in PROFILES.values())
        local = licenses_folder()
        if local is not None:
            async def open_licenses(_e):
                await ctx.services.open_folder(local)
            license_actions: list[ft.Control] = [
                ft.TextButton("Abrir licenças incluídas no app", icon=ft.Icons.FOLDER_OPEN,
                              on_click=open_licenses, tooltip=str(local)),
                ft.Text("Textos das licenças, versões, links do código-fonte e o inventário "
                        "completo de pacotes.", size=12, color=p.muted),
            ]
        else:
            license_actions = [ft.Text("Inventário completo dos pacotes no código-fonte, em "
                                       "docs/LICENCAS_TERCEIROS.md.", size=12, color=p.muted)]

        self.control = ft.Column([
            header,
            ft.Divider(color=p.outline, height=8),
            heading("Plataformas suportadas"),
            *[ft.Row([ft.Icon(ft.Icons.DESKTOP_WINDOWS_OUTLINED, size=16, color=p.muted),
                      ft.Text(text, size=13, color=p.muted, expand=True)],
                     vertical_alignment=ft.CrossAxisAlignment.START) for text in PLATFORMS],
            ft.Row([ft.Icon(ft.Icons.LANGUAGE, size=16, color=p.muted),
                    ft.Text("Sites: os suportados pelo yt-dlp (extratores dedicados e extrator "
                            "genérico para páginas e links diretos de mídia). A pesquisa por termos "
                            "usa o YouTube. De Spotify, Deezer, Apple Music e TIDAL, o app lê só a "
                            "lista de faixas e procura cada uma no YouTube; a qualidade do áudio é a "
                            "do YouTube.", size=13, color=p.muted, expand=True)],
                   vertical_alignment=ft.CrossAxisAlignment.START),
            ft.Row([ft.Icon(ft.Icons.AUDIO_FILE_OUTLINED, size=16, color=p.muted),
                    ft.Text(f"Formatos de saída: {formats}.", size=13, color=p.muted, expand=True)]),
            ft.Row([link("Lista de sites suportados", SUPPORTED_SITES_URL)]),
            ft.Divider(color=p.outline, height=8),
            heading("Tecnologias e licenças"),
            self._tech_rows,
            ft.Row(license_actions, wrap=True),
            ft.Divider(color=p.outline, height=8),
            heading("Privacidade e uso responsável"),
            paragraph(PRIVACY),
            paragraph("Use apenas com conteúdos que você tem direito de baixar ou cuja transferência "
                      "seja autorizada pela plataforma e pelos titulares. Os termos de cada site "
                      "continuam valendo."),
        ], spacing=8)

    def update_report(self, report: DependencyReport | None) -> None:
        p = self._ctx.palette
        rows = []
        for tech in TECHNOLOGIES:
            async def open_license(_e, url=tech.license_url):
                await ft.UrlLauncher().launch_url(url)

            async def open_home(_e, url=tech.homepage):
                await ft.UrlLauncher().launch_url(url)

            rows.append(ft.Container(
                ft.Row([
                    ft.Column([
                        ft.Container(
                            ft.Text(tech.name, color=p.accent, weight=ft.FontWeight.W_600),
                            on_click=open_home, tooltip=tech.homepage, border_radius=4,
                            padding=ft.Padding.symmetric(vertical=2),
                        ),
                        ft.Text(tech.role, size=12, color=p.muted),
                    ], spacing=0, expand=3,
                        horizontal_alignment=ft.CrossAxisAlignment.START),
                    ft.Text(technology_version(tech, report), size=12, color=p.text,
                            selectable=True, expand=2),
                    ft.Container(
                        ft.TextButton(technology_license(tech, report), icon=ft.Icons.GAVEL,
                                      on_click=open_license,
                                      tooltip=tech.license_url),
                        expand=2, alignment=ft.Alignment.CENTER_LEFT,
                    ),
                ], vertical_alignment=ft.CrossAxisAlignment.CENTER),
                border=ft.Border.only(bottom=ft.BorderSide(1, p.outline)),
                padding=ft.Padding.symmetric(vertical=4),
            ))
        self._tech_rows.controls = rows
