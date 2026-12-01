"""Shell da aplicação: barra superior, navegação entre estados e campo persistente (§8.2, RF-007)."""

import logging

import flet as ft

from youtube_audio_downloader.application.services import AppServices
from youtube_audio_downloader.config.defaults import APP_NAME
from youtube_audio_downloader.domain.models import AppSettings
from youtube_audio_downloader.ui.context import UiContext
from youtube_audio_downloader.ui.theme import apply_theme, palette_for
from youtube_audio_downloader.ui.views.home import EMPTY_INPUT_ERROR, HomeView, build_input
from youtube_audio_downloader.ui.views.settings_view import SettingsView
from youtube_audio_downloader.ui.views.simple import queue_view, workspace_view

log = logging.getLogger("yad.ui")

HOME, WORKSPACE, QUEUE, SETTINGS = "home", "workspace", "queue", "settings"


class AppShell:
    def __init__(self, page: ft.Page, services: AppServices):
        self.page = page
        self.services = services
        self.file_picker = ft.FilePicker()
        self.route = HOME
        self._previous_route = HOME
        self.query = ""
        self._body = ft.Container(expand=True)
        self._build()

    # --- construção ------------------------------------------------------------
    def _build(self) -> None:
        palette = palette_for(self.services.settings.current.theme)
        apply_theme(self.page, palette)
        self.ctx = UiContext(self.page, self.services, palette, self.file_picker)
        p = palette

        self.home = HomeView(self.ctx, self.submit, self.open_diagnostics)
        self.top_field = build_input(self.ctx, self.submit, large=False)
        self.top_field.value = self.query
        self._top_field_box = ft.Container(self.top_field, expand=True, visible=False,
                                           padding=ft.Padding.symmetric(horizontal=16))
        self._spacer = ft.Container(expand=True)

        async def go_home(_e):
            await self.navigate(HOME)

        async def go_queue(_e):
            await self.navigate(QUEUE)

        async def go_settings(_e):
            await self.navigate(SETTINGS)

        self._queue_btn = ft.IconButton(ft.Icons.QUEUE_MUSIC, tooltip="Fila de downloads",
                                        on_click=go_queue, icon_color=p.muted)
        self._settings_btn = ft.IconButton(ft.Icons.SETTINGS_OUTLINED, tooltip="Configurações",
                                           on_click=go_settings, icon_color=p.muted)
        brand = ft.Container(
            ft.Row([ft.Icon(ft.Icons.MUSIC_NOTE_ROUNDED, color=p.accent),
                    ft.Text(APP_NAME, weight=ft.FontWeight.BOLD, color=p.text, size=15)],
                   spacing=6, tight=True),
            on_click=go_home, tooltip="Voltar ao início", border_radius=8,
            padding=ft.Padding.symmetric(horizontal=8, vertical=6), ink=True,
        )
        top_bar = ft.Container(
            ft.Row([brand, self._top_field_box, self._spacer, self._queue_btn, self._settings_btn],
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            bgcolor=p.surface, padding=ft.Padding.symmetric(horizontal=12, vertical=8),
            border=ft.Border.only(bottom=ft.BorderSide(1, p.outline)),
        )
        self.page.controls.clear()
        self.page.padding = 0
        self.page.spacing = 0
        self.page.add(ft.Column([top_bar, self._body], expand=True, spacing=0))
        self.page.on_keyboard_event = self._on_key
        self._render_route()

    def _render_route(self) -> None:
        p = self.ctx.palette
        # após a primeira interação, o campo permanece no topo (RF-007)
        self._top_field_box.visible = self.route != HOME and bool(self.query)
        self._spacer.visible = not self._top_field_box.visible
        self._queue_btn.icon_color = p.accent if self.route == QUEUE else p.muted
        self._settings_btn.icon_color = p.accent if self.route == SETTINGS else p.muted
        self.settings_view = None
        if self.route == HOME:
            self.home.field.value = self.query
            self.home.show_input_error(None)
            report = self.services.last_report
            missing = [i.name for i in report.items if i.required and not i.available] if report else []
            self.home.show_missing_dependencies(missing)
            self._body.content = self.home.control
        elif self.route == WORKSPACE:
            self._body.content = workspace_view(self.ctx, self.query)
        elif self.route == QUEUE:
            self._body.content = queue_view(self.ctx)
        elif self.route == SETTINGS:
            self.settings_view = SettingsView(self.ctx, self._on_settings_saved)
            self._body.content = self.settings_view.control

    async def navigate(self, route: str) -> None:
        if route != self.route:
            self._previous_route = self.route
        self.route = route
        self._render_route()
        self.page.update()

    # --- ações -----------------------------------------------------------------
    async def submit(self, raw: str) -> None:
        text = raw.strip()
        if not text:  # T-01: nenhuma consulta
            target = self.home.field if self.route == HOME else self.top_field
            target.error = EMPTY_INPUT_ERROR
            self.page.update()
            return
        self.top_field.error = None
        self.query = text
        self.top_field.value = text
        log.info("entrada recebida (%d caracteres)", len(text))
        await self.navigate(WORKSPACE)

    async def open_diagnostics(self) -> None:
        await self.navigate(SETTINGS)
        if self.settings_view:
            await self.settings_view.scroll_to_diagnostics()

    async def _on_settings_saved(self, previous: AppSettings, current: AppSettings) -> None:
        if previous.theme != current.theme:
            self._build()
            self.page.update()

    async def _on_key(self, e: ft.KeyboardEvent) -> None:
        if e.key == "Escape" and self.route in (QUEUE, SETTINGS):
            back = self._previous_route if self._previous_route not in (QUEUE, SETTINGS) else HOME
            await self.navigate(back)

    async def startup(self) -> None:
        report = await self.services.run_diagnostics()
        missing = [i.name for i in report.items if i.required and not i.available]
        if missing:
            log.warning("dependências ausentes: %s", ", ".join(missing))
            self.ctx.toast("Dependências ausentes: " + ", ".join(missing), error=True)
        if self.route == HOME:
            self.home.show_missing_dependencies(missing)
        self.page.update()
