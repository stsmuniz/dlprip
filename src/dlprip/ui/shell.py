"""Shell da aplicação: barra superior, navegação entre estados e campo persistente (§8.2, RF-007)."""

import asyncio
import logging

import flet as ft

from dlprip.application.services import AppServices
from dlprip.config.defaults import APP_NAME, APP_VERSION
from dlprip.domain.errors import InvalidInputError
from dlprip.domain.input import ClassifiedInput, InputKind, classify_input
from dlprip.domain.jobs import DownloadJob, JobStatus, batch_progress
from dlprip.domain.models import AppSettings, Video
from dlprip.ui.components.preview_player import PreviewPlayer
from dlprip.ui.context import UiContext
from dlprip.ui.theme import apply_theme, logo_src, palette_for
from dlprip.ui.views.home import HomeView, build_input
from dlprip.ui.views.playlist_view import PlaylistView
from dlprip.ui.views.queue_view import QueueView
from dlprip.ui.views.search_results import SearchResultsView
from dlprip.ui.views.settings_view import SettingsView
from dlprip.ui.views.video_detail import VideoDetailView

log = logging.getLogger("dlprip.ui")

HOME, WORKSPACE, QUEUE, SETTINGS = "home", "workspace", "queue", "settings"


class AppShell:
    def __init__(self, page: ft.Page, services: AppServices):
        self.page = page
        self.services = services
        self.file_picker = ft.FilePicker()
        self.route = HOME
        self._previous_route = HOME
        self.query = ""
        self.target: ClassifiedInput | None = None
        self._workspace = None  # view do workspace atual (detalhe/resultados/placeholder)
        self._results = None  # resultados de pesquisa mantidos enquanto o detalhe está aberto
        self._route_view = None  # view descartável da rota (fila/configurações)
        self._body = ft.Container(expand=True)
        services.queue.add_listener(self._on_job)
        self._build()

    # --- construção ------------------------------------------------------------
    def _build(self) -> None:
        palette = palette_for(self.services.settings.current.theme, self.page.platform_brightness)
        apply_theme(self.page, palette)
        self.page.on_platform_brightness_change = self._on_platform_brightness
        self.ctx = UiContext(self.page, self.services, palette, self.file_picker)
        self.player = PreviewPlayer(self.ctx)
        p = palette

        self.home = HomeView(self.ctx, self.submit, self.open_diagnostics)
        self.top_field = build_input(self.ctx, self.submit, large=False, show_prefix=False)
        self.top_field.value = self.query

        async def search_click(_e):
            await self.submit(self.top_field.value or "")

        self.top_search_btn = ft.FilledIconButton(
            ft.Icons.SEARCH, on_click=search_click, tooltip="Buscar (Enter)",
        )
        self._top_field_box = ft.Container(
            ft.Row([self.top_field, self.top_search_btn], spacing=8,
                   vertical_alignment=ft.CrossAxisAlignment.START),  # alinhado mesmo com erro
            expand=True, visible=False, padding=ft.Padding.symmetric(horizontal=16),
        )
        self._spacer = ft.Container(expand=True)

        async def go_home(_e):
            await self.navigate(HOME)

        async def go_queue(_e):
            await self.navigate(QUEUE)

        async def go_settings(_e):
            await self.navigate(SETTINGS)

        async def go_back(_e):
            await self.go_back()

        self._back_btn = ft.IconButton(ft.Icons.ARROW_BACK, tooltip="Voltar", on_click=go_back,
                                       icon_color=p.text, visible=False)
        self._queue_btn = ft.IconButton(ft.Icons.QUEUE_MUSIC, tooltip="Fila de downloads",
                                        on_click=go_queue, icon_color=p.muted)
        self._settings_btn = ft.IconButton(ft.Icons.SETTINGS_OUTLINED, tooltip="Configurações",
                                           on_click=go_settings, icon_color=p.muted)
        brand = ft.Container(
            ft.Row([ft.Image(src=logo_src(p), width=28, height=28),
                    ft.Text(APP_NAME, weight=ft.FontWeight.BOLD, color=p.text, size=15)],
                   spacing=6, tight=True),
            on_click=go_home, tooltip="Voltar ao início", border_radius=8,
            padding=ft.Padding.symmetric(horizontal=8, vertical=6), ink=True,
        )
        top_bar = ft.Container(
            ft.Row([self._back_btn, brand, self._top_field_box, self._spacer, self._queue_btn,
                    self._settings_btn],
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            bgcolor=p.surface, padding=ft.Padding.symmetric(horizontal=12, vertical=8),
            border=ft.Border.only(bottom=ft.BorderSide(1, p.outline)),
        )
        self._dispose_workspace()  # paleta mudou: o workspace será recriado sob demanda
        self.page.controls.clear()
        self.page.padding = 0
        self.page.spacing = 0
        # versão discreta no canto inferior esquerdo, sem ocupar espaço nem capturar cliques
        self.version_label = ft.Container(
            ft.Text(f"v{APP_VERSION}", size=10, color=p.muted, opacity=0.7),
            left=10, bottom=6, ignore_interactions=True,
        )
        self.page.add(ft.Stack([ft.Column([top_bar, self._body], expand=True, spacing=0),
                                self.version_label], expand=True))
        self.page.on_keyboard_event = self._on_key
        self._update_queue_badge()
        self._render_route()

    def _render_route(self) -> None:
        p = self.ctx.palette
        # após a primeira interação, o campo permanece no topo (RF-007)
        self._top_field_box.visible = self.route != HOME and bool(self.query)
        self._spacer.visible = not self._top_field_box.visible
        self._back_btn.visible = self.route != HOME
        self._back_btn.tooltip = self.back_label()
        self._queue_btn.icon_color = p.accent if self.route == QUEUE else p.muted
        self._settings_btn.icon_color = p.accent if self.route == SETTINGS else p.muted
        if self._route_view is not None and hasattr(self._route_view, "dispose"):
            self._route_view.dispose()
        self._route_view = None
        self.settings_view = None

        if self.route == HOME:
            self.home.field.value = self.query
            self.home.show_input_error(None)
            report = self.services.last_report
            missing = [i.name for i in report.items if i.required and not i.available] if report else []
            self.home.show_missing_dependencies(missing)
            self._body.content = self.home.control
        elif self.route == WORKSPACE:
            if self._workspace is None and self.target is not None:
                self._create_workspace(self.target)
            self._body.content = self._workspace.control if self._workspace else None
        elif self.route == QUEUE:
            self._route_view = QueueView(self.ctx)
            self._body.content = self._route_view.control
        elif self.route == SETTINGS:
            self.settings_view = self._route_view = SettingsView(self.ctx, self._on_settings_saved)
            self._body.content = self.settings_view.control

    def _create_workspace(self, target: ClassifiedInput) -> None:
        self._dispose_workspace()
        if target.kind == InputKind.VIDEO:
            view = VideoDetailView(self.ctx, target, self.player, on_open_playlist=self._open_as_playlist)
            self._workspace = view
            self.page.run_task(view.load)
        elif target.kind in (InputKind.PLAYLIST, InputKind.CATALOG):
            playlist = PlaylistView(self.ctx, target.value, self.player, self._show_queue,
                                    catalog=target.kind == InputKind.CATALOG)
            self._workspace = playlist
            self.page.run_task(playlist.load)
        elif target.kind == InputKind.SEARCH:
            results = SearchResultsView(self.ctx, target.value, self.player, self._open_from_results)
            self._workspace = self._results = results
            self.page.run_task(results.load)

    def _dispose_workspace(self) -> None:
        """Descarta o workspace atual e a pesquisa guardada (nova consulta ou novo tema)."""
        for view in {id(v): v for v in (self._workspace, self._results) if v is not None}.values():
            if hasattr(view, "dispose"):
                view.dispose()
        self._workspace = None
        self._results = None

    async def _open_from_results(self, video: Video) -> None:
        """Abre o detalhe mantendo a lista de resultados para o "voltar"."""
        await self.player.stop()
        target = ClassifiedInput(InputKind.VIDEO, video.webpage_url, video_id=video.id,
                                 is_youtube=str(video.extractor or "").lower().startswith("youtube"))
        view = VideoDetailView(self.ctx, target, self.player, on_back=self._back_to_results)
        self._workspace = view
        self.page.run_task(view.load)
        await self.navigate(WORKSPACE, force=True)

    async def _open_as_playlist(self, url: str) -> None:
        """Link de vídeo que na verdade é uma coleção, ou "Abrir a playlist" no detalhe."""
        await self.player.stop()
        self._dispose_workspace()
        view = PlaylistView(self.ctx, url, self.player, self._show_queue)
        self._workspace = view
        self.page.run_task(view.load)
        await self.navigate(WORKSPACE, force=True)

    async def _show_queue(self) -> None:
        await self.navigate(QUEUE)

    async def _back_to_results(self) -> None:
        await self.player.stop()
        if self._workspace is not None and self._workspace is not self._results:
            self._workspace.dispose()
        self._workspace = self._results
        await self.navigate(WORKSPACE, force=True)

    def _back_target(self) -> str | None:
        """Para onde o “voltar” leva: resultados (detalhe aberto da pesquisa), a tela anterior
        (fila e configurações) ou o início. None quando já está no início."""
        if self.route == HOME:
            return None
        if self.route == WORKSPACE and getattr(self._workspace, "on_back", None) is not None:
            return "results"
        if self.route in (QUEUE, SETTINGS):
            previous = self._previous_route
            if previous in (QUEUE, SETTINGS) or (previous == WORKSPACE and self._workspace is None):
                return HOME
            return previous
        return HOME

    def back_label(self) -> str:
        target = self._back_target()
        return {"results": "Voltar aos resultados", WORKSPACE: "Voltar",
                HOME: "Voltar ao início"}.get(target, "Voltar")

    async def go_back(self) -> None:
        target = self._back_target()
        if target == "results":
            await self._workspace.on_back()
        elif target is not None:
            await self.navigate(target)

    async def navigate(self, route: str, force: bool = False) -> None:
        if route == self.route and not force:
            return
        if route != self.route:
            self._previous_route = self.route
            await self.player.stop()  # nunca deixar mídia tocando fora da tela
        self.route = route
        self._render_route()
        self.page.update()

    # --- ações -----------------------------------------------------------------
    async def submit(self, raw: str) -> None:
        field = self.home.field if self.route == HOME else self.top_field
        try:
            target = classify_input(raw)
        except InvalidInputError as exc:  # T-01, T-03: corrigir sem abrir job
            field.error = exc.user_message
            self.page.update()
            return
        self.home.field.error = None
        self.top_field.error = None
        self.query = raw.strip()
        self.top_field.value = self.query
        self.target = target
        log.info("entrada classificada como %s", target.kind)
        await self.player.stop()
        self._create_workspace(target)
        await self.navigate(WORKSPACE, force=True)  # re-render mesmo se já estiver no workspace

    async def open_diagnostics(self) -> None:
        await self.navigate(SETTINGS)
        if self.settings_view:
            await self.settings_view.scroll_to_diagnostics()

    async def _on_settings_saved(self, previous: AppSettings, current: AppSettings) -> None:
        # reconstrói primeiro: o aviso precisa nascer com a paleta nova
        if palette_for(current.theme, self.page.platform_brightness) != self.ctx.palette:
            await self.player.stop()
            self._build()
        self.ctx.toast("Configurações salvas.")
        self.page.update()

    async def _on_platform_brightness(self, _e) -> None:
        """Com o tema "Sistema", acompanha a troca de claro/escuro do SO em tempo real."""
        if self.services.settings.current.theme != "system":
            return
        if palette_for("system", self.page.platform_brightness) != self.ctx.palette:
            log.info("tema do sistema mudou para %s", self.page.platform_brightness)
            await self.player.stop()
            self._build()
            self.page.update()

    async def _on_key(self, e: ft.KeyboardEvent) -> None:
        # Esc volta da fila, das configurações e do detalhe aberto da pesquisa; no restante do
        # workspace não, para não perder a consulta sem querer (o botão voltar faz isso)
        if e.key == "Escape" and (self.route in (QUEUE, SETTINGS)
                                  or self._back_target() == "results"):
            await self.go_back()

    def _on_job(self, job: DownloadJob) -> None:
        queue = self.services.queue
        if job.batch_id and job.is_terminal:  # lote: um aviso só, ao terminar
            prog = batch_progress(queue.batch_jobs(job.batch_id))
            if prog.is_done:
                batch = queue.batches[job.batch_id]
                if prog.cancelled == prog.total:
                    self.ctx.toast(f"Lote “{batch.title}” cancelado.")
                else:
                    msg = f"Lote “{batch.title}” finalizado: {prog.completed} de {prog.total} concluídos"
                    if prog.failed:
                        msg += f", {prog.failed} com falha"
                    self.ctx.toast(msg, error=prog.completed == 0 and prog.failed > 0)
        elif job.status in (JobStatus.COMPLETED, JobStatus.FAILED):
            msg = (f"Concluído: {job.video.title}" if job.status == JobStatus.COMPLETED
                   else f"Falhou: {job.video.title}")
            self.ctx.toast(msg, error=job.status == JobStatus.FAILED)
        self._update_queue_badge()
        try:
            self._queue_btn.update()
        except RuntimeError:
            pass

    def _update_queue_badge(self) -> None:
        active = self.services.queue.active_count
        self._queue_btn.badge = ft.Badge(label=str(active)) if active else None

    async def startup(self) -> None:
        # fechar a janela com downloads ativos pede confirmação
        self.page.window.prevent_close = True
        self.page.window.on_event = self._on_window_event
        report = await self.services.run_diagnostics()
        log.info("dependências: %s", "; ".join(
            f"{i.name}={i.version or 'ausente'}{' (atenção)' if i.warning else ''}" for i in report.items))
        missing = [i.name for i in report.items if i.required and not i.available]
        if missing:
            log.warning("dependências ausentes: %s", ", ".join(missing))
            self.ctx.toast("Dependências ausentes: " + ", ".join(missing), error=True)
        if self.route == HOME:
            self.home.show_missing_dependencies(missing)
        self.page.update()

    # --- encerramento ----------------------------------------------------------------
    async def _on_window_event(self, e) -> None:
        if e.type == ft.WindowEventType.CLOSE:
            await self.request_close()

    async def request_close(self) -> None:
        active = self.services.queue.active_count
        if not active:
            await self._exit()
            return

        async def leave(_e):
            self.page.pop_dialog()
            await self._exit()

        def stay(_e):
            self.page.pop_dialog()

        message = (
            f"Há {active} downloads na fila. Se sair agora, eles serão cancelados"
            if active > 1 else "Há 1 download na fila. Se sair agora, ele será cancelado"
        ) + " e os arquivos incompletos serão descartados."
        self.page.show_dialog(ft.AlertDialog(
            modal=True,
            title=ft.Text("Downloads em andamento"),
            content=ft.Text(message, width=460),
            actions=[ft.TextButton("Continuar baixando", on_click=stay),
                     ft.FilledButton("Sair mesmo assim", icon=ft.Icons.LOGOUT, on_click=leave)],
        ))

    async def _exit(self) -> None:
        log.info("encerrando o app")
        await self.player.stop()
        if self.services.queue.cancel_all():
            try:  # dá tempo para o downloader limpar os temporários
                await asyncio.wait_for(self.services.queue.wait_idle(), timeout=10)
            except TimeoutError:
                log.warning("encerrando com download ainda finalizando")
        await self.page.window.destroy()
