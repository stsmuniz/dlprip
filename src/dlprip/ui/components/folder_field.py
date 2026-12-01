"""Campo de seleção de pasta com validação (§16, RF-010/011)."""

from collections.abc import Callable

import flet as ft

from dlprip.domain.errors import FileSystemError
from dlprip.ui.context import UiContext


class FolderField:
    def __init__(
        self,
        ctx: UiContext,
        label: str | None,
        value: str | None,
        on_change: Callable[[str | None], None],
        allow_clear: bool = True,
        helper: str | None = None,
        placeholder: str = "Nenhuma pasta selecionada",
        clear_tooltip: str = "Remover a pasta padrão",
    ):
        """on_change recebe a nova pasta; quem o fornece deve redesenhar o que alterar fora
        deste campo (o campo só atualiza a própria linha)."""
        self._ctx = ctx
        self._on_change = on_change
        self.value = value
        p = ctx.palette
        self._text = ft.TextField(
            label=label,
            value=value or "",
            hint_text=placeholder,
            helper=helper,
            read_only=True,
            expand=True,
            prefix_icon=ft.Icons.FOLDER_OUTLINED,
            filled=True,
            fill_color=p.surface,
        )
        self._busy = ft.ProgressRing(width=18, height=18, stroke_width=2, visible=False)
        self._pick_btn = ft.OutlinedButton(
            "Escolher pasta", icon=ft.Icons.FOLDER_OPEN, on_click=self._pick,
            tooltip="Abrir o seletor de pastas",
        )
        self._clear_btn = ft.TextButton(
            "Limpar", on_click=self._clear, visible=allow_clear,
            tooltip=clear_tooltip,
        )
        self.control = ft.Row(
            [self._text, self._busy, self._pick_btn, self._clear_btn],
            vertical_alignment=ft.CrossAxisAlignment.START,
        )

    def set_value(self, value: str | None) -> None:
        self.value = value
        self._text.value = value or ""
        self._text.error = None

    def show_error(self, message: str | None) -> None:
        self._text.error = message

    async def _pick(self, _e) -> None:
        path = await self._ctx.file_picker.get_directory_path(
            dialog_title="Escolher pasta de destino",
            initial_directory=self.value,
        )
        if not path:  # cancelado: manter a seleção anterior (T-06)
            return
        self._busy.visible = True
        self._pick_btn.disabled = True
        self.control.update()
        try:
            check = await self._ctx.services.check_folder(path)
        except FileSystemError as exc:  # T-07: sem permissão, sem espaço etc.
            self._text.error = exc.user_message
        else:
            self.set_value(str(check.path))
            self._on_change(self.value)
        finally:
            self._busy.visible = False
            self._pick_btn.disabled = False
            self.control.update()

    def _clear(self, _e) -> None:
        self.set_value(None)
        self._on_change(None)
        self.control.update()
