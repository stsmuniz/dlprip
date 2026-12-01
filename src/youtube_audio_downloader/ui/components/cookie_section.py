"""Seção "Autenticação (opcional)" das configurações (RF-019, RF-020, §13.1)."""

from collections.abc import Awaitable, Callable

import flet as ft

from youtube_audio_downloader.domain.models import SUPPORTED_COOKIE_BROWSERS, AppSettings, CookieConfig
from youtube_audio_downloader.ui.context import UiContext

BROWSER_LABELS = {
    "firefox": "Firefox (recomendado)", "chrome": "Chrome", "edge": "Edge", "brave": "Brave",
    "opera": "Opera", "vivaldi": "Vivaldi", "chromium": "Chromium", "whale": "Whale", "safari": "Safari",
}
EXPLANATION = (
    "Necessário só para conteúdos que exigem login e aos quais você tem acesso legítimo. "
    "O app nunca pede sua senha: ele tenta sem cookies e só os usa se o conteúdo exigir."
)


def draft_cookie_config(s: AppSettings) -> CookieConfig | None:
    """Configuração do rascunho, ignorando o consentimento (usado para testar/descrever)."""
    if s.cookie_source == "browser" and s.cookie_browser:
        return CookieConfig("browser", browser=s.cookie_browser, profile=s.cookie_profile)
    if s.cookie_source == "file" and s.cookie_file:
        return CookieConfig("file", file=s.cookie_file)
    return None


class CookieSection:
    def __init__(
        self,
        ctx: UiContext,
        draft: AppSettings,
        on_change: Callable[..., None],
        on_test: Callable[[], Awaitable[None]],
        on_clear: Callable[[], Awaitable[None]],
    ):
        self._ctx = ctx
        self._on_change = on_change
        p = ctx.palette

        self.source = ft.RadioGroup(
            value=draft.cookie_source,
            on_change=lambda e: self._source_changed(e.control.value),
            content=ft.Column([
                ft.Radio(value="none", label="Nenhuma (padrão)"),
                ft.Radio(value="browser", label="Cookies do navegador"),
                ft.Radio(value="file", label="Arquivo cookies.txt (formato Netscape)"),
            ], spacing=0),
        )
        self.browser = ft.Dropdown(
            label="Navegador", width=300,
            value=draft.cookie_browser or "firefox",
            options=[ft.DropdownOption(key=b, text=BROWSER_LABELS[b]) for b in SUPPORTED_COOKIE_BROWSERS],
            on_select=lambda e: on_change(cookie_browser=e.control.value),
        )
        self.profile = ft.TextField(
            label="Perfil (opcional)", hint_text="perfil padrão", width=260,
            value=draft.cookie_profile or "",
            on_change=lambda e: on_change(cookie_profile=(e.control.value or "").strip() or None),
        )
        self._browser_box = ft.Column([
            ft.Row([self.browser, self.profile], wrap=True),
            ft.Text("Feche o navegador antes de usar. No Windows, Chrome e Edge costumam proteger os "
                    "cookies com criptografia que impede a leitura; o Firefox funciona melhor.",
                    size=12, color=p.muted),
        ], spacing=6)
        self.file = ft.TextField(label="Arquivo cookies.txt", read_only=True, expand=True,
                                 value=draft.cookie_file or "", hint_text="Nenhum arquivo selecionado",
                                 prefix_icon=ft.Icons.DESCRIPTION_OUTLINED)
        self._file_box = ft.Column([
            ft.Row([self.file, ft.OutlinedButton("Escolher arquivo", icon=ft.Icons.FILE_OPEN,
                                                 on_click=self._pick_file)]),
            ft.Text("O arquivo é lido para a memória a cada uso e nunca é modificado pelo app. "
                    "Trate-o como uma senha.", size=12, color=p.muted),
        ], spacing=6)

        async def test(_e):
            await on_test()

        async def clear(_e):
            await on_clear()

        self.test_btn = ft.OutlinedButton("Testar cookies", icon=ft.Icons.FACT_CHECK_OUTLINED, on_click=test)
        self.test_busy = ft.ProgressRing(width=18, height=18, stroke_width=2, visible=False)
        self.result = ft.Text("", size=12, visible=False)
        self.clear_btn = ft.TextButton("Limpar referência de cookies", icon=ft.Icons.DELETE_OUTLINE,
                                       on_click=clear)
        self._actions = ft.Row([self.test_btn, self.test_busy, self.clear_btn],
                               vertical_alignment=ft.CrossAxisAlignment.CENTER)
        self.status = ft.Text("", size=12)
        self.control = ft.Column(
            [ft.Text(EXPLANATION, size=13, color=p.muted), self.source, self._browser_box,
             self._file_box, self._actions, self.result, self.status],
            spacing=10,
        )
        self.reset(draft, saved=draft)

    def reset(self, draft: AppSettings, saved: AppSettings) -> None:
        p = self._ctx.palette
        self.source.value = draft.cookie_source
        self.browser.value = draft.cookie_browser or "firefox"
        self.profile.value = draft.cookie_profile or ""
        self.file.value = draft.cookie_file or ""
        self._browser_box.visible = draft.cookie_source == "browser"
        self._file_box.visible = draft.cookie_source == "file"
        self._actions.visible = draft.cookie_source != "none" or saved.cookie_source != "none"
        self.test_btn.visible = draft.cookie_source != "none"
        active = CookieConfig.from_settings(saved)
        self.status.value = (f"Em uso: {active.describe()} (com seu consentimento)." if active
                             else "Nenhuma fonte de cookies em uso.")
        self.status.color = p.accent if active else p.muted

    def show_result(self, message: str, ok: bool) -> None:
        p = self._ctx.palette
        self.result.value = message
        self.result.color = p.success if ok else p.error
        self.result.visible = bool(message)

    def _source_changed(self, value: str) -> None:
        changes = {"cookie_source": value}
        if value == "browser" and not self.browser.value:
            changes["cookie_browser"] = "firefox"
        elif value == "browser":
            changes["cookie_browser"] = self.browser.value
        self.result.value = ""
        self.result.visible = False
        self._on_change(**changes)

    async def _pick_file(self, _e) -> None:
        files = await self._ctx.file_picker.pick_files(
            dialog_title="Selecionar cookies.txt", allowed_extensions=["txt"], allow_multiple=False,
        )
        if not files or not files[0].path:  # cancelado: mantém a escolha anterior
            return
        self.file.value = files[0].path
        self.result.value = ""
        self._on_change(cookie_file=files[0].path)


def describe_check(total: int, relevant: int, skipped: int) -> str:
    msg = f"Cookies lidos: {total} no total, {relevant} do YouTube/Google."
    if relevant == 0:
        msg += " Nenhum é do YouTube/Google: confirme se você está logado nesse navegador/perfil."
    if skipped == 1:
        msg += " 1 linha inválida foi ignorada."
    elif skipped:
        msg += f" {skipped} linhas inválidas foram ignoradas."
    return msg

