"""Diálogos reutilizáveis."""

from collections.abc import Awaitable, Callable

import flet as ft

from youtube_audio_downloader.domain.models import AudioProfile, Video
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
