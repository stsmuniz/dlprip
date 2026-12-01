import pytest

from youtube_audio_downloader.domain.errors import (
    AuthenticationError,
    ContentUnavailableError,
    ConversionError,
    InvalidInputError,
    NetworkError,
)
from youtube_audio_downloader.domain.models import (
    MP3_320,
    MP3_VBR_HIGH,
    AudioProfile,
    BitrateMode,
    PreviewSource,
)
from youtube_audio_downloader.infrastructure.diagnostics import DependencyDiagnostics
from youtube_audio_downloader.infrastructure.ffprobe import parse_probe
from youtube_audio_downloader.infrastructure.logging_setup import redact
from youtube_audio_downloader.infrastructure.ytdlp.gateway import translate_error, video_from_info
from youtube_audio_downloader.infrastructure.ytdlp.options import ToolPaths, audio_postprocessors, download_options


# --- perfis → pós-processador -------------------------------------------------

def test_mp3_320_maps_to_explicit_bitrate():
    assert audio_postprocessors(MP3_320) == [
        {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "320"}
    ]


def test_mp3_vbr_maps_to_quality_zero():
    assert audio_postprocessors(MP3_VBR_HIGH)[0]["preferredquality"] == "0"


def test_invalid_vbr_quality_rejected():
    bad = AudioProfile("x", "x", "mp3", BitrateMode.VBR, vbr_quality=11)
    with pytest.raises(ValueError):
        audio_postprocessors(bad)


def test_download_options_do_not_overwrite_and_use_bestaudio(tmp_path):
    opts = download_options(ToolPaths(js_runtime="node", ffmpeg="/opt/ff/bin/ffmpeg"), MP3_320, str(tmp_path))
    assert opts["format"] == "bestaudio/best"
    assert opts["overwrites"] is False
    assert opts["js_runtimes"] == {"node": {}}
    assert opts["outtmpl"]["default"] == "%(title)s [%(id)s].%(ext)s"
    assert opts["ffmpeg_location"].endswith("bin")


# --- normalização de metadados ------------------------------------------------

def test_video_from_info_full():
    v = video_from_info({
        "id": "abc", "title": "T", "webpage_url": "https://youtu.be/abc",
        "channel": "C", "duration": 61.7, "thumbnail": "https://i/x.jpg",
    })
    assert (v.id, v.title, v.channel, v.duration_seconds, v.thumbnail_url) == (
        "abc", "T", "C", 61, "https://i/x.jpg")


def test_video_from_info_missing_fields_fallbacks():
    v = video_from_info({"id": "abc", "uploader": "U", "extractor_key": "Youtube",
                         "thumbnails": [{"url": "a"}, {"id": "no-url"}, {"url": "b"}]})
    assert v.title == "(sem título)"
    assert v.channel == "U"
    assert v.duration_seconds is None
    assert v.thumbnail_url == "b"
    assert v.webpage_url == "https://www.youtube.com/watch?v=abc"


def test_preview_source_repr_hides_signed_url():
    s = PreviewSource("id", "18", media_url="https://x/y?sig=SECRET", headers={"Cookie": "SECRET"})
    assert "SECRET" not in repr(s)


# --- tradução de erros ----------------------------------------------------------

@pytest.mark.parametrize(("message", "expected"), [
    ("ERROR: Unsupported URL: https://example.com", InvalidInputError),
    ("ERROR: [youtube] x: Private video. Sign in if you've been granted access", AuthenticationError),
    ("ERROR: [youtube] x: Video unavailable", ContentUnavailableError),
    ("\x1b[0;31mERROR:\x1b[0m [youtube] x: This video is unavailable", ContentUnavailableError),
    ("ERROR: Unable to download webpage: HTTP Error 429", NetworkError),
])
def test_translate_error(message, expected):
    err = translate_error(Exception(message))
    assert isinstance(err, expected)
    assert "Traceback" not in err.user_message


# --- sanitização de logs --------------------------------------------------------

def test_redact_removes_query_and_cookie_values():
    text = ("GET https://rr1.googlevideo.com/videoplayback?expire=1&sig=ABC "
            "Cookie: SID=xyz; Authorization=Bearer123")
    out = redact(text)
    assert "sig=ABC" not in out and "xyz" not in out and "Bearer123" not in out
    assert "https://rr1.googlevideo.com/videoplayback?<redacted>" in out


# --- ffprobe ---------------------------------------------------------------------

def test_parse_probe_mp3():
    p = parse_probe({
        "streams": [{"codec_type": "audio", "codec_name": "mp3", "bit_rate": "320000",
                     "sample_rate": "48000", "channels": 2}],
        "format": {"duration": "10.5", "bit_rate": "320100"},
    })
    assert (p.codec, p.stream_bitrate, p.duration_seconds) == ("mp3", 320000, 10.5)


def test_parse_probe_without_audio_fails():
    with pytest.raises(ConversionError):
        parse_probe({"streams": [{"codec_type": "video"}]})


# --- diagnóstico -----------------------------------------------------------------

def _diag(binaries: dict[str, str], packages: dict[str, str]):
    outputs = {
        "ffmpeg": "ffmpeg version 9.1-full_build Copyright",
        "ffprobe": "ffprobe version 9.1-full_build Copyright",
        "deno": "deno 2.5.0 (stable)", "node": binaries.get("node_out", "v24.1.0"),
        "bun": "1.3.0",
    }
    return DependencyDiagnostics(
        which=lambda name: f"/bin/{name}" if name in binaries else None,
        run_version=lambda path, args: outputs[path.rsplit("/", 1)[1]],
        package_version=packages.get,
    )


ALL_PKGS = {"yt-dlp": "2026.11.23", "yt-dlp-ejs": "0.8.0", "flet": "1.1.4", "flet-video": "1.1.4"}


def test_diagnostics_all_present_prefers_deno():
    r = _diag({"ffmpeg": "", "ffprobe": "", "deno": "", "node": ""}, ALL_PKGS).inspect()
    assert r.ok and r.js_runtime == "deno"
    assert r.get("ffmpeg").version == "9.1-full_build"


def test_diagnostics_missing_ffmpeg_is_reported():  # T-08
    r = _diag({"ffprobe": "", "node": ""}, ALL_PKGS).inspect()
    assert not r.ok
    assert not r.get("ffmpeg").available and "FFmpeg" in r.get("ffmpeg").detail


def test_diagnostics_old_node_is_not_accepted():
    r = _diag({"ffmpeg": "", "ffprobe": "", "node": "", "node_out": "v18.0.0"}, ALL_PKGS).inspect()
    assert r.js_runtime is None and not r.ok
    assert "18.0.0" in r.get("runtime JS").detail


def test_diagnostics_flet_video_is_optional():
    pkgs = {k: v for k, v in ALL_PKGS.items() if k != "flet-video"}
    r = _diag({"ffmpeg": "", "ffprobe": "", "node": ""}, pkgs).inspect()
    assert r.ok and not r.get("flet-video").available


@pytest.mark.skipif(__import__("sys").platform != "win32", reason="registro do Windows")
def test_which_falls_back_to_registry_path(monkeypatch):
    from youtube_audio_downloader.infrastructure import diagnostics

    calls = []

    def fake_which(name, path=None):
        calls.append(path)
        return None if path is None else f"{name}.exe"

    monkeypatch.setattr(diagnostics.shutil, "which", fake_which)
    assert diagnostics.which_with_fresh_path("ffmpeg") == "ffmpeg.exe"
    assert calls[0] is None and calls[1]  # 2ª busca usa o PATH lido do registro


# --- multi-site ------------------------------------------------------------------------

def test_video_from_info_other_site_uses_fallback_url_and_extractor():
    v = video_from_info({"id": "123", "title": "T", "extractor_key": "Vimeo", "uploader": "U"},
                        fallback_url="https://vimeo.com/123")
    assert v.webpage_url == "https://vimeo.com/123" and v.extractor == "Vimeo"
    assert v.key == "vimeo:123"


def test_video_from_info_does_not_invent_youtube_url_for_other_sites():
    v = video_from_info({"id": "abc", "extractor_key": "Soundcloud"})
    assert v.webpage_url == ""


def test_same_id_on_different_sites_has_different_keys():
    a = video_from_info({"id": "1", "extractor_key": "Vimeo"})
    b = video_from_info({"id": "1", "extractor_key": "Dailymotion"})
    assert a.key != b.key


def test_ensure_single_media_rules():
    from youtube_audio_downloader.infrastructure.ytdlp.gateway import ensure_single_media

    single = {"id": "x", "title": "t"}
    assert ensure_single_media(single) is single
    assert ensure_single_media({"_type": "playlist", "entries": [single]}) is single
    with pytest.raises(InvalidInputError, match="vários itens"):
        ensure_single_media({"_type": "playlist", "entries": [single, {"id": "y"}]})
    with pytest.raises(InvalidInputError, match="vários itens"):
        ensure_single_media({"_type": "playlist", "entries": []})
    with pytest.raises(InvalidInputError, match="ao vivo"):
        ensure_single_media({"id": "x", "is_live": True})


@pytest.mark.parametrize(("message", "expected", "fragment"), [
    ("ERROR: [generic] Unsupported URL: https://example.com", InvalidInputError, "Nenhuma mídia"),
    ("ERROR: [x] This video is DRM protected", ContentUnavailableError, "DRM"),
    ("ERROR: Requested format is not available", ContentUnavailableError, "formato"),
    ("ERROR: [generic] x: Unable to download webpage: HTTP Error 404: Not Found", ContentUnavailableError, "404"),
    ("ERROR: Unable to download webpage: HTTP Error 403: Forbidden", ContentUnavailableError, "403"),
])
def test_translate_multi_site_errors(message, expected, fragment):
    err = translate_error(Exception(message))
    assert isinstance(err, expected) and fragment in err.user_message


def test_redact_strips_ansi_colors():
    assert redact("\x1b[0;31mERROR:\x1b[0m falhou") == "ERROR: falhou"
