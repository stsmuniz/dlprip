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

    def toast(self, message: str, error: bool = False) -> None:
        p = self.palette
        self.page.show_dialog(ft.SnackBar(
            ft.Text(message, color=p.on_accent if not error else "#FFFFFF"),
            bgcolor=p.error if error else p.surface_high,
        ))
