"""Contexto compartilhado pelas views."""

from dataclasses import dataclass

import flet as ft

from youtube_audio_downloader.application.services import AppServices
from youtube_audio_downloader.ui.theme import Palette


@dataclass
class UiContext:
    page: ft.Page
    services: AppServices
    palette: Palette
    file_picker: ft.FilePicker

    def toast(self, message: str, error: bool = False, action: str | None = None,
              on_action=None) -> None:
        p = self.palette
        self.page.show_dialog(ft.SnackBar(
            ft.Text(message, color="#FFFFFF" if error else p.text),
            bgcolor=p.error if error else p.surface_high,
            action=ft.SnackBarAction(action, on_click=on_action,
                                     text_color="#FFFFFF" if error else p.accent)
            if action else None,
        ))
