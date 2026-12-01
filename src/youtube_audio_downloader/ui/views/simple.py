"""Estados vazios."""

import flet as ft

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

