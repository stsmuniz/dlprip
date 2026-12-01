"""Regra: listas e detalhes mostram miniatura + play; o vídeo só toca após clique."""

import asyncio
from types import SimpleNamespace

import flet as ft

from youtube_audio_downloader.domain.errors import PreviewError
from youtube_audio_downloader.domain.models import Video
from youtube_audio_downloader.ui.components.preview_surface import PreviewSurface
from youtube_audio_downloader.ui.theme import DARK

VIDEO = Video(id="aqz-KE-bpKQ", title="t", webpage_url="https://www.youtube.com/watch?v=aqz-KE-bpKQ",
              thumbnail_url="https://i.ytimg.com/vi/aqz-KE-bpKQ/hq.jpg")


class FakePlayer:
    def __init__(self, fail: bool = False):
        self.calls = []
        self.fail = fail

    async def play(self, host, url, restore, on_error):
        self.calls.append(url)
        if self.fail:
            raise PreviewError("sem formato")
        host.content = ft.Text("PLAYER")


def surface(player, errors=None):
    ctx = SimpleNamespace(palette=DARK)
    return PreviewSurface(ctx, player, VIDEO, (errors if errors is not None else []).append)


def _thumbnail_and_play_button(control: ft.Container):
    stack = control.content
    assert isinstance(stack, ft.Stack)
    image = stack.controls[0].content
    button = stack.controls[1].content
    return image, button


def test_render_shows_thumbnail_with_play_button_and_does_not_play():
    player = FakePlayer()
    s = surface(player)
    image, button = _thumbnail_and_play_button(s.control)
    assert isinstance(image, ft.Image) and image.src == VIDEO.thumbnail_url
    assert isinstance(button, ft.IconButton) and button.icon == ft.Icons.PLAY_ARROW_ROUNDED
    assert player.calls == [] and not s.playing


def test_play_only_after_explicit_call():
    player = FakePlayer()
    s = surface(player)
    asyncio.run(s.play())
    assert player.calls == [VIDEO.webpage_url] and s.playing


def test_play_button_click_starts_preview():
    player = FakePlayer()
    s = surface(player)
    _, button = _thumbnail_and_play_button(s.control)
    asyncio.run(button.on_click(None))
    assert player.calls == [VIDEO.webpage_url]


def test_failure_restores_thumbnail_and_reports():
    errors = []
    s = surface(FakePlayer(fail=True), errors)
    asyncio.run(s.play())
    assert errors == ["sem formato"] and not s.playing
    _thumbnail_and_play_button(s.control)  # miniatura de volta


def test_no_thumbnail_falls_back_to_icon():
    ctx = SimpleNamespace(palette=DARK)
    no_thumb = Video(id="x", title="t", webpage_url="u")
    s = PreviewSurface(ctx, FakePlayer(), no_thumb, lambda m: None)
    icon = s.control.content.controls[0].content
    assert isinstance(icon, ft.Icon)
