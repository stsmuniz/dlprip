"""Estados vazios e placeholders."""

import flet as ft

from youtube_audio_downloader.domain.input import ClassifiedInput, InputKind
from youtube_audio_downloader.ui.context import UiContext


def empty_state(ctx: UiContext, icon: ft.IconData, title: str, message: str) -> ft.Control:
    p = ctx.palette
    return ft.Container(
        ft.Column(
            [
                ft.Icon(icon, size=48, color=p.muted),
                ft.Text(title, size=18, weight=ft.FontWeight.W_600, color=p.text),
                ft.Text(message, size=14, color=p.muted, text_align=ft.TextAlign.CENTER, width=520),
            ],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            alignment=ft.MainAxisAlignment.CENTER,
            tight=True,
            spacing=8,
        ),
        alignment=ft.Alignment.CENTER,
        expand=True,
    )


def not_yet_available(ctx: UiContext, target: ClassifiedInput) -> ft.Control:
    """Placeholder para pesquisa (M3) e playlist (M4)."""
    if target.kind == InputKind.PLAYLIST:
        return empty_state(
            ctx, ft.Icons.PLAYLIST_PLAY, "Link de playlist reconhecido",
            "A listagem e o download de playlists serão implementados no milestone M4. "
            "Por enquanto, cole o link de um vídeo individual.",
        )
    return empty_state(
        ctx, ft.Icons.SEARCH, f"Pesquisa por “{target.value}”",
        "A pesquisa por termos será implementada no milestone M3. "
        "Por enquanto, cole o link de um vídeo ou áudio.",
    )
