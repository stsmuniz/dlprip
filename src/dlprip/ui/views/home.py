"""Estado inicial: campo central, instrução curta e aviso de responsabilidade (§8.2, §5)."""

from collections.abc import Awaitable, Callable

import flet as ft

from dlprip.config.defaults import APP_NAME
from dlprip.ui.context import UiContext
from dlprip.ui.theme import logo_src

INPUT_HINT = "Cole um link ou digite termos de pesquisa"
EMPTY_INPUT_ERROR = "Digite uma URL ou termos de pesquisa."
RESPONSIBILITY_NOTICE = (
    "Use apenas com conteúdos que você tem direito de baixar ou cuja transferência "
    "seja autorizada pela plataforma e pelos titulares."
)


class SearchField(ft.TextField):
    """Campo de entrada com botão "x" que aparece só quando há texto."""

    def before_update(self):
        super().before_update()
        # cobre também valores definidos por código (ex.: consulta copiada para o topo)
        if isinstance(self.suffix_icon, ft.IconButton):
            self.suffix_icon.visible = bool(self.value)


def build_input(ctx: UiContext, on_submit: Callable[[str], Awaitable[None]], *, large: bool,
                show_prefix: bool = True) -> ft.TextField:
    p = ctx.palette

    async def submit(e):
        await on_submit(e.control.value or "")

    async def clear(_e):
        field.value = ""
        field.error = None
        field.update()
        await field.focus()

    def changed(_e):
        visible = bool(field.value)
        if clear_btn.visible != visible:
            clear_btn.visible = visible
            field.update()

    clear_btn = ft.IconButton(
        ft.Icons.CLOSE_ROUNDED, icon_color=p.muted, icon_size=20 if large else 18,
        tooltip="Limpar", on_click=clear, visible=False,
    )
    field = SearchField(
        hint_text=INPUT_HINT,
        prefix_icon=ft.Icons.SEARCH if show_prefix else None,
        suffix_icon=clear_btn,
        autofocus=large,
        filled=True,
        fill_color=p.surface,
        border_radius=28 if large else 22,
        border_color=p.outline,
        focused_border_color=p.accent,
        text_size=16 if large else 14,
        content_padding=ft.Padding.symmetric(horizontal=20, vertical=18 if large else 10),
        expand=True,
        on_submit=submit,
        on_change=changed,
    )
    return field


class HomeView:
    def __init__(self, ctx: UiContext, on_submit: Callable[[str], Awaitable[None]],
                 on_open_diagnostics: Callable[[], Awaitable[None]]):
        p = ctx.palette
        self._on_submit = on_submit
        self.field = build_input(ctx, on_submit, large=True)

        async def click(_e):
            await on_submit(self.field.value or "")

        async def open_diag(_e):
            await on_open_diagnostics()

        submit_btn = ft.FilledButton(
            "Buscar", icon=ft.Icons.ARROW_FORWARD, on_click=click, height=52,
            tooltip="Pesquisar ou abrir a URL (Enter)",
        )
        self._diag_text = ft.Text("", color=p.text, size=13, expand=True)
        self.diag_banner = ft.Container(
            ft.Row([
                ft.Icon(ft.Icons.WARNING_AMBER_ROUNDED, color=p.warning),
                self._diag_text,
                ft.TextButton("Ver diagnóstico", on_click=open_diag),
            ]),
            bgcolor=p.surface, border=ft.Border.all(1, p.warning), border_radius=10,
            padding=ft.Padding.symmetric(horizontal=14, vertical=6), visible=False, width=760,
        )

        self.control = ft.Container(
            ft.Column(
                [
                    ft.Image(src=logo_src(p), width=112, height=112,
                             semantics_label=f"Logo do {APP_NAME}"),
                    ft.Text(APP_NAME, size=30, weight=ft.FontWeight.BOLD, color=p.text),
                    ft.Text(
                        "Cole o link de qualquer site suportado pelo yt-dlp ou pesquise por termos, confira as "
                        "informações e salve o áudio. Links do Spotify, Deezer, Apple Music e TIDAL "
                        "são procurados no YouTube.",
                        size=15, color=p.muted, text_align=ft.TextAlign.CENTER,
                    ),
                    ft.Container(height=12),
                    ft.Container(
                        ft.Row([self.field, submit_btn],
                               vertical_alignment=ft.CrossAxisAlignment.START),
                        width=760,
                    ),
                    ft.Row(
                        [ft.Icon(ft.Icons.INFO_OUTLINE, size=16, color=p.muted),
                         ft.Text(RESPONSIBILITY_NOTICE, size=12, color=p.muted, width=700)],
                        alignment=ft.MainAxisAlignment.CENTER, width=760,
                    ),
                    ft.Container(height=8),
                    self.diag_banner,
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=10,
                tight=True,
            ),
            alignment=ft.Alignment.CENTER,
            expand=True,
            padding=24,
        )

    def show_input_error(self, message: str | None) -> None:
        self.field.error = message

    def show_missing_dependencies(self, names: list[str]) -> None:
        self.diag_banner.visible = bool(names)
        self._diag_text.value = (
            "Dependências obrigatórias ausentes: " + ", ".join(names) + "." if names else ""
        )
