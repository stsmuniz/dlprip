"""Views simples: fila (vazia no M1) e área de trabalho pós-consulta."""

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


def queue_view(ctx: UiContext) -> ft.Control:
    return empty_state(
        ctx, ft.Icons.QUEUE_MUSIC, "Nenhum download na fila",
        "Os downloads iniciados aparecerão aqui com estado e progresso.",
    )


def workspace_view(ctx: UiContext, query: str) -> ft.Control:
    """Placeholder do M1: o processamento da entrada chega no M2 (vídeo) e M3 (pesquisa)."""
    return empty_state(
        ctx, ft.Icons.CONSTRUCTION_ROUNDED, "Entrada recebida",
        f"“{query}”\n\nA consulta de vídeos, playlists e pesquisa será implementada nos "
        "próximos milestones. O campo permanece no topo para uma nova consulta.",
    )
