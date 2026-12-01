"""Configurações: pasta, qualidade, pesquisa, aparência, cookies, diagnóstico e sobre (§8.2, RF-019..022)."""

import dataclasses
from collections.abc import Awaitable, Callable

import flet as ft

from dlprip.config.defaults import APP_VERSION, log_dir
from dlprip.domain.models import PROFILES, SEARCH_LIMIT_OPTIONS, AppSettings
from dlprip.domain.errors import AuthenticationError
from dlprip.infrastructure.diagnostics import DependencyReport
from dlprip.ui.components.about_section import AboutSection
from dlprip.ui.components.cookie_section import (
    CookieSection,
    describe_check,
    draft_cookie_config,
)
from dlprip.ui.components.folder_field import FolderField
from dlprip.ui.context import UiContext
from dlprip.ui.dialogs import cookie_consent

COOKIE_REFERENCE_FIELDS = {"cookie_source", "cookie_browser", "cookie_profile", "cookie_file"}


class SettingsView:
    def __init__(self, ctx: UiContext, on_saved: Callable[[AppSettings, AppSettings], Awaitable[None]]):
        self._ctx = ctx
        self._on_saved = on_saved
        self._saved = ctx.services.settings.current
        self._draft = self._saved
        p = ctx.palette

        music = ctx.services.fallback_output_dir()
        # sem rótulo dentro do campo (o card já se chama "Pasta de destino"): assim a dica com a
        # pasta Música aparece quando não há pasta padrão
        self._folder = FolderField(
            ctx, None, self._draft.default_output_dir,
            on_change=lambda v: self._set(default_output_dir=v),
            helper=("Pré-preenche o destino até você escolher outra pasta num download; daí em "
                    "diante vale a última escolhida."),
            placeholder=f"Música do sistema ({music})" if music else "Nenhuma pasta selecionada",
            clear_tooltip=("Voltar a usar a pasta Música do sistema" if music
                           else "Remover a pasta padrão"),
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
        self._cookies = CookieSection(ctx, self._draft, on_change=self._set,
                                      on_test=self._test_cookies, on_clear=self._clear_cookies)
        self._save_btn = ft.FilledButton("Salvar", icon=ft.Icons.SAVE, on_click=self._save, disabled=True)
        self._discard_btn = ft.TextButton("Descartar alterações", on_click=self._discard, disabled=True)

        self._diag_list = ft.Column(spacing=4)
        self._diag_busy = ft.ProgressRing(width=18, height=18, stroke_width=2, visible=False)
        self._diag_btn = ft.OutlinedButton(
            "Testar dependências", icon=ft.Icons.FACT_CHECK_OUTLINED, on_click=self._run_diag,
        )
        if ctx.services.last_report:
            self._render_report(ctx.services.last_report)

        self._about = AboutSection(ctx)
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
                    self._section("Autenticação (opcional)", self._cookies.control),
                    ft.Row([self._save_btn, self._discard_btn]),
                    ft.Divider(color=p.outline),
                    self.diagnostics_anchor,
                    self._section(
                        "Diagnóstico",
                        ft.Column([
                            ft.Row([self._diag_btn, self._diag_busy,
                                    ft.TextButton("Abrir pasta de logs", icon=ft.Icons.FOLDER_OPEN,
                                                  on_click=self._open_logs),
                                    ft.Text(f"Versão do app: {APP_VERSION}", size=12, color=p.muted)]),
                            self._diag_list,
                        ]),
                    ),
                    self._section("Sobre", self._about.control),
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
        if COOKIE_REFERENCE_FIELDS & changes.keys():
            changes["cookie_consent"] = False  # nova fonte/referência exige novo consentimento
        self._draft = dataclasses.replace(self._draft, **changes)
        if COOKIE_REFERENCE_FIELDS & changes.keys():
            self._cookies.reset(self._draft, self._saved)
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
        self._cookies.reset(self._saved, self._saved)
        self._set()

    async def _save(self, _e) -> None:
        draft = self._draft
        if draft.cookie_source != "none" and not draft.cookie_consent:
            cfg = draft_cookie_config(draft)
            if cfg is None:
                self._ctx.toast("Escolha o navegador ou o arquivo de cookies antes de salvar.", error=True)
                return

            async def accepted():
                self._draft = dataclasses.replace(self._draft, cookie_consent=True)
                await self._persist()

            cookie_consent(self._ctx, cfg.describe(), cfg.source == "file", accepted)
            return
        await self._persist()

    async def _persist(self) -> None:
        previous = self._saved
        if self._draft.default_output_dir != previous.default_output_dir:
            # nova pasta padrão passa a valer já no próximo download, acima da última escolhida
            self._draft = dataclasses.replace(self._draft, last_output_dir=None)
        try:
            self._saved = await self._ctx.services.save_settings(self._draft)
        except OSError as exc:
            self._ctx.toast(f"Não foi possível salvar as configurações: {exc.strerror or exc}", error=True)
            return
        self._draft = self._saved
        self._cookies.reset(self._draft, self._saved)
        self._set()
        # o shell exibe o aviso depois de aplicar o tema (paleta correta)
        await self._on_saved(previous, self._saved)

    # --- cookies -----------------------------------------------------------------
    async def _test_cookies(self) -> None:
        cfg = draft_cookie_config(self._draft)
        if cfg is None:
            self._cookies.show_result("Escolha o navegador ou o arquivo de cookies.", ok=False)
            self.control.update()
            return
        if not self._draft.cookie_consent:  # ler cookies também exige consentimento
            async def accepted():
                self._draft = dataclasses.replace(self._draft, cookie_consent=True)
                self._set()
                await self._run_cookie_test(cfg)

            cookie_consent(self._ctx, cfg.describe(), cfg.source == "file", accepted)
            return
        await self._run_cookie_test(cfg)

    async def _run_cookie_test(self, cfg) -> None:
        self._cookies.test_busy.visible = True
        self._cookies.test_btn.disabled = True
        self.control.update()
        try:
            check = await self._ctx.services.test_cookies(cfg)
        except AuthenticationError as exc:
            self._cookies.show_result(exc.user_message, ok=False)
        else:
            self._cookies.show_result(describe_check(check.total, check.relevant, check.skipped_lines),
                                      ok=check.relevant > 0)
        finally:
            self._cookies.test_busy.visible = False
            self._cookies.test_btn.disabled = False
            self.control.update()

    async def _clear_cookies(self) -> None:
        """Remove a referência salva imediatamente; outras alterações pendentes são mantidas."""
        cleared = dict(cookie_source="none", cookie_browser=None, cookie_profile=None,
                       cookie_file=None, cookie_consent=False)
        previous = self._saved
        try:
            self._saved = await self._ctx.services.save_settings(dataclasses.replace(self._saved, **cleared))
        except OSError as exc:
            self._ctx.toast(f"Não foi possível salvar: {exc.strerror or exc}", error=True)
            return
        self._draft = dataclasses.replace(self._draft, **cleared)
        self._cookies.reset(self._draft, self._saved)
        self._cookies.show_result("Referência de cookies removida.", ok=True)
        self._set()
        await self._on_saved(previous, self._saved)

    # --- diagnóstico -----------------------------------------------------------
    async def _run_diag(self, _e=None) -> None:
        self._diag_btn.disabled = True
        self._diag_busy.visible = True
        self.control.update()
        try:
            report = await self._ctx.services.run_diagnostics()
            self._render_report(report)
            self._about.update_report(report)
        finally:
            self._diag_btn.disabled = False
            self._diag_busy.visible = False
            self.control.update()

    def _render_report(self, report: DependencyReport) -> None:
        p = self._ctx.palette
        rows = []
        for item in report.items:
            if item.available and item.warning:
                icon, color = ft.Icons.WARNING_AMBER_ROUNDED, p.warning
            elif item.available:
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

    async def _open_logs(self, _e) -> None:
        folder = log_dir()
        folder.mkdir(parents=True, exist_ok=True)
        await self._ctx.services.open_folder(folder)

    async def scroll_to_diagnostics(self) -> None:
        await self._scroll_column.scroll_to(scroll_key="diagnostics", duration=300)
