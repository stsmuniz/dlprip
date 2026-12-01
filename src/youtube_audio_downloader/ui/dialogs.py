"""Diálogos reutilizáveis."""

from collections.abc import Awaitable, Callable

import flet as ft

from youtube_audio_downloader.domain.errors import FileSystemError
from youtube_audio_downloader.domain.models import PROFILES, AudioProfile, Video
from youtube_audio_downloader.ui.components.folder_field import FolderField
from youtube_audio_downloader.ui.context import UiContext

AUTHORIZATION_LABEL = "Confirmo que tenho autorização para baixar e converter este conteúdo."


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

    folder = FolderField(ctx, "Pasta de destino", settings.default_output_dir, on_change=on_folder,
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
            folder.show_error(f"Pasta padrão indisponível: {exc.user_message}")
            folder.control.update()
        else:
            state["folder_ok"] = True
            refresh()

    ctx.page.run_task(validate_prefilled)
