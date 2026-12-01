import asyncio
from types import SimpleNamespace

import flet as ft

from youtube_audio_downloader.ui.theme import DARK
from youtube_audio_downloader.ui.views.home import build_input


async def _noop(_text):
    return None


def _field():
    return build_input(SimpleNamespace(palette=DARK), _noop, large=True)


def test_clear_button_hidden_when_empty_and_shown_with_text():
    field = _field()
    assert isinstance(field.suffix_icon, ft.IconButton)
    field.before_update()
    assert field.suffix_icon.visible is False
    field.value = "lofi"  # valor definido por código também mostra o "x"
    field.before_update()
    assert field.suffix_icon.visible is True


def test_clear_button_empties_value_and_error(monkeypatch):
    field = _field()
    field.value, field.error = "https://vimeo.com/1", "Apenas links do YouTube são suportados."
    monkeypatch.setattr(type(field), "update", lambda self: None)

    async def fake_focus(self):
        return None

    monkeypatch.setattr(type(field), "focus", fake_focus)
    asyncio.run(field.suffix_icon.on_click(None))
    field.before_update()
    assert field.value == "" and field.error is None and field.suffix_icon.visible is False
