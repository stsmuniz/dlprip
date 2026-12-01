"""Configurações: pasta padrão, qualidade, pesquisa, aparência e diagnóstico (§8.2, RF-021/022)."""

import dataclasses
from collections.abc import Awaitable, Callable

import flet as ft

from youtube_audio_downloader.config.defaults import APP_VERSION
from youtube_audio_downloader.domain.models import PROFILES, SEARCH_LIMIT_OPTIONS, AppSettings
from youtube_audio_downloader.infrastructure.diagnostics import DependencyReport
from youtube_audio_downloader.ui.components.folder_field import FolderField
from youtube_audio_downloader.ui.context import UiContext


class SettingsView:
    def __init__(self, ctx: UiContext, on_saved: Callable[[AppSettings, AppSettings], Awaitable[None]]):
        self._ctx = ctx
        self._on_saved = on_saved
        self._saved = ctx.services.settings.current
        self._draft = self._saved
        p = ctx.palette

        self._folder = FolderField(
            ctx, "Pasta padrão", self._draft.default_output_dir,
            on_change=lambda v: self._set(default_output_dir=v),
            helper="Só pré-preenche a escolha. A pasta continua sendo confirmada antes de cada download.",
        )
        self._profile = ft.RadioGroup(
            value=self._draft.audio_profile,
            on_change=lambda e: self._set(audio_profile=e.control.value),
            content=ft.Column([
                ft.Column([
                    ft.Radio(value=prof.id, label=prof.label),
                    ft.Container(ft.Text(prof.description, size=12, color=p.muted),
                                 padding=ft.Padding.only(left=48)),
                ], spacing=0)
                for prof in PROFILES.values()
            ], spacing=6),
        )
        self._limit = ft.Dropdown(
            label="Resultados iniciais da pesquisa",
            value=str(self._draft.initial_search_limit),
            options=[ft.DropdownOption(key=str(n), text=str(n)) for n in SEARCH_LIMIT_OPTIONS],
            on_select=lambda e: self._set(initial_search_limit=int(e.control.value)),
            width=280,
        )
        self._theme = ft.SegmentedButton(
            selected=[self._draft.theme],
            allow_empty_selection=False,
            segments=[
                ft.Segment(value="dark", label=ft.Text("Escuro"), icon=ft.Icon(ft.Icons.DARK_MODE)),
                ft.Segment(value="light", label=ft.Text("Claro"), icon=ft.Icon(ft.Icons.LIGHT_MODE)),
                ft.Segment(value="system", label=ft.Text("Sistema"),
                           icon=ft.Icon(ft.Icons.BRIGHTNESS_AUTO)),
            ],
            on_change=lambda e: self._set(theme=list(e.control.selected)[0]),
        )
        self._save_btn = ft.FilledButton("Salvar", icon=ft.Icons.SAVE, on_click=self._save, disabled=True)
        self._discard_btn = ft.TextButton("Descartar alterações", on_click=self._discard, disabled=True)

        self._diag_list = ft.Column(spacing=4)
        self._diag_busy = ft.ProgressRing(width=18, height=18, stroke_width=2, visible=False)
        self._diag_btn = ft.OutlinedButton(
            "Testar dependências", icon=ft.Icons.FACT_CHECK_OUTLINED, on_click=self._run_diag,
        )
        if ctx.services.last_report:
            self._render_report(ctx.services.last_report)

        self.diagnostics_anchor = ft.Container(key=ft.ScrollKey("diagnostics"))
        self.control = ft.Container(
            ft.Column(
                [
                    ft.Text("Configurações", size=24, weight=ft.FontWeight.BOLD, color=p.text),
                    self._section("Pasta de destino", self._folder.control),
                    self._section("Qualidade de áudio", self._profile),
                    self._section("Pesquisa", self._limit),
                    self._section("Fila", ft.Text(
                        "Downloads simultâneos: 1. A primeira versão processa um item por vez "
                        "para reduzir a pressão sobre a rede e o risco de bloqueios.",
                        size=13, color=p.muted)),
                    self._section("Aparência", self._theme),
                    ft.Row([self._save_btn, self._discard_btn]),
                    ft.Divider(color=p.outline),
                    self.diagnostics_anchor,
                    self._section(
                        "Diagnóstico",
                        ft.Column([
                            ft.Row([self._diag_btn, self._diag_busy,
                                    ft.Text(f"Versão do app: {APP_VERSION}", size=12, color=p.muted)]),
                            self._diag_list,
                        ]),
                    ),
                ],
                spacing=18,
                scroll=ft.ScrollMode.AUTO,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                expand=True,
            ),
            padding=ft.Padding.symmetric(horizontal=32, vertical=20),
            expand=True,
        )
        self._scroll_column = self.control.content

    def _section(self, title: str, body: ft.Control) -> ft.Control:
        p = self._ctx.palette
        return ft.Container(
            ft.Column([ft.Text(title, size=15, weight=ft.FontWeight.W_600, color=p.text), body],
                      spacing=10),
            bgcolor=p.surface, border_radius=12, padding=18,
            border=ft.Border.all(1, p.outline),
        )

    # --- estado do rascunho ----------------------------------------------------
    def _set(self, **changes) -> None:
        self._draft = dataclasses.replace(self._draft, **changes)
        dirty = self._draft != self._saved
        self._save_btn.disabled = not dirty
        self._discard_btn.disabled = not dirty
        self.control.update()

    def _discard(self, _e) -> None:
        self._draft = self._saved
        self._folder.set_value(self._saved.default_output_dir)
        self._profile.value = self._saved.audio_profile
        self._limit.value = str(self._saved.initial_search_limit)
        self._theme.selected = [self._saved.theme]
        self._set()

    async def _save(self, _e) -> None:
        previous = self._saved
        try:
            self._saved = await self._ctx.services.save_settings(self._draft)
        except OSError as exc:
            self._ctx.toast(f"Não foi possível salvar as configurações: {exc.strerror or exc}", error=True)
            return
        self._draft = self._saved
        self._set()
        # o shell exibe o aviso depois de aplicar o tema (paleta correta)
        await self._on_saved(previous, self._saved)

    # --- diagnóstico -----------------------------------------------------------
    async def _run_diag(self, _e=None) -> None:
        self._diag_btn.disabled = True
        self._diag_busy.visible = True
        self.control.update()
        try:
            report = await self._ctx.services.run_diagnostics()
            self._render_report(report)
        finally:
            self._diag_btn.disabled = False
            self._diag_busy.visible = False
            self.control.update()

    def _render_report(self, report: DependencyReport) -> None:
        p = self._ctx.palette
        rows = []
        for item in report.items:
            if item.available:
                icon, color = ft.Icons.CHECK_CIRCLE, p.success
            elif item.required:
                icon, color = ft.Icons.ERROR, p.error
            else:
                icon, color = ft.Icons.INFO_OUTLINE, p.warning
            rows.append(ft.Row(
                [
                    ft.Icon(icon, color=color, size=18),
                    ft.Text(item.name, width=110, color=p.text, weight=ft.FontWeight.W_500),
                    ft.Text(item.version or "não encontrado", width=230, color=p.text, selectable=True),
                    ft.Text(item.detail, color=p.muted, size=12, expand=True),
                ],
                tooltip=item.path or None,
            ))
        summary = ("Todas as dependências obrigatórias estão disponíveis." if report.ok
                   else "Há dependências obrigatórias ausentes; o download não funcionará até corrigi-las.")
        rows.append(ft.Text(summary, size=12, color=p.success if report.ok else p.error))
        self._diag_list.controls = rows

    async def scroll_to_diagnostics(self) -> None:
        await self._scroll_column.scroll_to(scroll_key="diagnostics", duration=300)
