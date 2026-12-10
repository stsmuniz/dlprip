"""Diálogos reutilizáveis."""

from collections.abc import Awaitable, Callable

import flet as ft

from dlprip.domain.errors import FileSystemError
from dlprip.domain.models import PROFILES, AudioProfile, Video
from dlprip.ui.components.folder_field import FolderField
from dlprip.ui.context import UiContext

AUTHORIZATION_LABEL = "Confirmo que tenho autorização para baixar e converter este conteúdo."

# Faixas de Spotify, Deezer, Apple Music e TIDAL: o áudio vem do YouTube, não do serviço.
CATALOG_NOTICES = (
    "Você precisa ter direito de uso das músicas que vai baixar. Ter assinatura de um serviço "
    "de streaming não dá direito a guardar cópias das faixas.",
    "O áudio vem do YouTube, não do serviço de origem. A qualidade é a que o YouTube oferece "
    "(em geral áudio comprimido de ~128 a 160 kbps), mesmo que o serviço de origem ofereça "
    "qualidade superior ou sem perdas, como o TIDAL. Converter para MP3 320 kbps não recupera "
    "essa qualidade.",
    "A busca é automática: confira as faixas com o preview antes de baixar.",
)


def notice_list(ctx: UiContext, notices, size: int = 13) -> ft.Column:
    p = ctx.palette
    return ft.Column(
        [ft.Row([ft.Icon(ft.Icons.INFO_OUTLINE, size=16, color=p.warning),
                 ft.Text(t, size=size, color=p.text, expand=True)],
                vertical_alignment=ft.CrossAxisAlignment.START) for t in notices],
        spacing=6, tight=True,
    )


def confirm_download(
    ctx: UiContext,
    video: Video,
    profile: AudioProfile,
    folder: str,
    on_confirm: Callable[[], Awaitable[None]],
) -> None:
    """Confirmação obrigatória antes do download: pasta, perfil e autorização (§5, §8.3)."""
    p = ctx.palette

    def row(icon, label, value):
        return ft.Row([
            ft.Icon(icon, size=18, color=p.muted),
            ft.Text(label, size=13, color=p.muted, width=70),
            ft.Text(value, size=13, color=p.text, selectable=True, expand=True),
        ], vertical_alignment=ft.CrossAxisAlignment.START)

    async def confirm(_e):
        ctx.page.pop_dialog()
        await on_confirm()

    def cancel(_e):
        ctx.page.pop_dialog()

    confirm_btn = ft.FilledButton("Baixar", icon=ft.Icons.DOWNLOAD, on_click=confirm, disabled=True)

    def toggle(e):
        confirm_btn.disabled = not e.control.value
        confirm_btn.update()

    ctx.page.show_dialog(ft.AlertDialog(
        modal=True,
        title=ft.Text("Confirmar download"),
        content=ft.Column(
            [
                row(ft.Icons.MUSIC_NOTE, "Vídeo", video.title),
                row(ft.Icons.TUNE, "Formato", profile.label),
                row(ft.Icons.FOLDER, "Pasta", folder),
                ft.Divider(color=p.outline),
                ft.Checkbox(label=AUTHORIZATION_LABEL, value=False, on_change=toggle, autofocus=True),
            ],
            tight=True,
            width=520,
            spacing=10,
        ),
        actions=[ft.TextButton("Cancelar", on_click=cancel), confirm_btn],
    ))


def download_with_options(
    ctx: UiContext,
    heading: str,
    on_confirm: Callable[[AudioProfile, str], Awaitable[None]],
    title: str = "Baixar áudio",
    notices: tuple[str, ...] = (),
) -> None:
    """Download com formato, pasta (obrigatória; uma por lote) e autorização (§5, §8.3)."""
    p = ctx.palette
    settings = ctx.services.settings.current
    state = {"folder_ok": False, "authorized": False}

    profile = ft.RadioGroup(
        value=settings.audio_profile,
        content=ft.Row([ft.Radio(value=prof.id, label=prof.label, tooltip=prof.description)
                         for prof in PROFILES.values()]),
    )
    confirm_btn = ft.FilledButton("Baixar", icon=ft.Icons.DOWNLOAD, disabled=True)

    def refresh():
        confirm_btn.disabled = not (state["folder_ok"] and state["authorized"])
        try:
            confirm_btn.update()
        except RuntimeError:
            pass

    def on_folder(value):
        state["folder_ok"] = bool(value)
        refresh()
        if value:
            ctx.page.run_task(ctx.services.remember_output_dir, value)

    folder = FolderField(ctx, "Pasta de destino", ctx.services.default_output_dir(), on_change=on_folder,
                         allow_clear=False, helper="Obrigatória para iniciar o download.")

    def toggle(e):
        state["authorized"] = bool(e.control.value)
        refresh()

    async def confirm(_e):
        ctx.page.pop_dialog()
        await on_confirm(PROFILES[profile.value], folder.value)

    def cancel(_e):
        ctx.page.pop_dialog()

    confirm_btn.on_click = confirm
    ctx.page.show_dialog(ft.AlertDialog(
        modal=True,
        title=ft.Text(title),
        content=ft.Column(
            [
                ft.Text(heading, color=p.text, weight=ft.FontWeight.W_600, max_lines=2,
                        overflow=ft.TextOverflow.ELLIPSIS),
                profile,
                folder.control,
                ft.Divider(color=p.outline),
                *([notice_list(ctx, notices, size=12)] if notices else []),
                ft.Checkbox(label=AUTHORIZATION_LABEL, value=False, on_change=toggle),
            ],
            tight=True, width=560, spacing=12,
        ),
        actions=[ft.TextButton("Cancelar", on_click=cancel), confirm_btn],
    ))

    async def validate_prefilled():
        if not folder.value:
            return
        try:
            await ctx.services.check_folder(folder.value)
        except FileSystemError as exc:
            folder.show_error(f"Pasta indisponível: {exc.user_message} Escolha outra.")
            folder.control.update()
        else:
            state["folder_ok"] = True
            refresh()

    ctx.page.run_task(validate_prefilled)


COOKIE_RISKS = (
    "Cookies de sessão funcionam como uma credencial: quem tiver acesso a eles pode usar a sua conta.",
    "O app nunca pede nem guarda a sua senha. Ele guarda só a referência (navegador e perfil, ou o "
    "caminho do arquivo); o conteúdo dos cookies não vai para configurações nem para logs.",
    "Os cookies são lidos no seu computador e só são usados quando um conteúdo exigir login.",
    "Use apenas para conteúdos aos quais você tem acesso legítimo — nunca para contornar restrições "
    "de idade, região, privacidade ou pagamento.",
    "Cookies expiram. A leitura pode falhar com o navegador aberto, com criptografia do navegador "
    "(comum no Chrome/Edge no Windows) ou se o perfil não existir.",
)
COOKIE_FILE_TIP = "Guarde o cookies.txt em local protegido e apague-o quando não precisar mais."
COOKIE_CONSENT_LABEL = "Entendo os riscos e quero usar cookies para conteúdo autenticado."


def cookie_consent(ctx: UiContext, description: str, is_file: bool,
                   on_accept: Callable[[], Awaitable[None]]) -> None:
    """Consentimento explícito antes de usar cookies (RF-019/020, §13)."""
    p = ctx.palette
    items = [*COOKIE_RISKS, COOKIE_FILE_TIP] if is_file else list(COOKIE_RISKS)
    accept_btn = ft.FilledButton("Usar cookies", icon=ft.Icons.LOCK_OPEN, disabled=True)

    def toggle(e):
        accept_btn.disabled = not e.control.value
        accept_btn.update()

    async def accept(_e):
        ctx.page.pop_dialog()
        await on_accept()

    accept_btn.on_click = accept
    ctx.page.show_dialog(ft.AlertDialog(
        modal=True,
        title=ft.Text("Usar cookies de sessão?"),
        content=ft.Column(
            [
                ft.Text(f"Fonte: {description}", color=p.text, weight=ft.FontWeight.W_600),
                *[ft.Row([ft.Icon(ft.Icons.CHEVRON_RIGHT, size=16, color=p.muted),
                          ft.Text(t, size=13, color=p.text, expand=True)],
                         vertical_alignment=ft.CrossAxisAlignment.START) for t in items],
                ft.Divider(color=p.outline),
                ft.Checkbox(label=COOKIE_CONSENT_LABEL, value=False, on_change=toggle),
            ],
            tight=True, width=600, spacing=8,
        ),
        actions=[ft.TextButton("Cancelar", on_click=lambda e: ctx.page.pop_dialog()), accept_btn],
    ))
