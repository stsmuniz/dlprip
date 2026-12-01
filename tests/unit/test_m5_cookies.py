"""M5 — cookies opcionais: consentimento, referência sem conteúdo, uso só quando necessário."""

import http.cookiejar
import json
import logging

import pytest
import yt_dlp
from yt_dlp.cookies import SUPPORTED_BROWSERS
from yt_dlp.utils import DownloadError

from youtube_audio_downloader.domain.errors import AuthenticationError
from youtube_audio_downloader.domain.jobs import CancelToken
from youtube_audio_downloader.domain.models import (
    MP3_320,
    SUPPORTED_COOKIE_BROWSERS,
    AppSettings,
    CookieConfig,
)
from youtube_audio_downloader.infrastructure.cookies import (
    COOKIES_REJECTED_MESSAGE,
    NEEDS_LOGIN_MESSAGE,
    check_cookies,
    cookie_options,
    sanitize_cookie_text,
    translate_cookie_error,
)
from youtube_audio_downloader.infrastructure.logging_setup import YtDlpLogger
from youtube_audio_downloader.infrastructure.settings_repository import JsonSettingsRepository
from youtube_audio_downloader.infrastructure.ytdlp.downloader import YtDlpAudioDownloader
from youtube_audio_downloader.infrastructure.ytdlp.gateway import YtDlpGateway
from youtube_audio_downloader.infrastructure.ytdlp.options import ToolPaths

from .test_m2_downloader_queue import FakeYDL, make_probe

SECRET = "SEGREDO-de-sessao-123"
VALID = (
    "# Netscape HTTP Cookie File\n"
    f".youtube.com\tTRUE\t/\tTRUE\t1999999999\tSID\t{SECRET}\n"
    f"#HttpOnly_.google.com\tTRUE\t/\tTRUE\t1999999999\tHSID\t{SECRET}x\n"
    f".example.org\tTRUE\t/\tFALSE\t0\tpref\tabc\n"
)


@pytest.fixture
def cookie_file(tmp_path):
    f = tmp_path / "cookies.txt"
    f.write_text(VALID, encoding="utf-8")
    return f


# --- configurações -------------------------------------------------------------------------

def test_defaults_have_no_cookie_source():
    s = AppSettings()
    assert (s.cookie_source, s.cookie_consent) == ("none", False)
    assert CookieConfig.from_settings(s) is None


def test_cookie_source_requires_consent_and_valid_reference():
    base = {"cookie_source": "browser", "cookie_browser": "firefox"}
    assert AppSettings.from_dict(base).cookie_source == "none"  # sem consentimento
    ok = AppSettings.from_dict({**base, "cookie_consent": True})
    assert (ok.cookie_source, ok.cookie_browser, ok.cookie_consent) == ("browser", "firefox", True)
    assert AppSettings.from_dict({**base, "cookie_browser": "netscape4", "cookie_consent": True}).cookie_source == "none"
    assert AppSettings.from_dict({"cookie_source": "file", "cookie_consent": True}).cookie_source == "none"
    none = AppSettings.from_dict({"cookie_source": "none", "cookie_consent": True})
    assert none.cookie_consent is False


def test_browser_list_matches_ytdlp():
    assert set(SUPPORTED_COOKIE_BROWSERS) == set(SUPPORTED_BROWSERS)


def test_cookie_config_from_settings_and_describe():
    s = AppSettings.from_dict({"cookie_source": "browser", "cookie_browser": "firefox",
                               "cookie_profile": "trabalho", "cookie_consent": True})
    cfg = CookieConfig.from_settings(s)
    assert cfg == CookieConfig("browser", browser="firefox", profile="trabalho")
    assert "Firefox" in cfg.describe() and "trabalho" in cfg.describe()


def test_settings_json_stores_only_reference(tmp_path, cookie_file):  # §13.2
    repo = JsonSettingsRepository(tmp_path / "cfg")
    repo.save(AppSettings.from_dict({"cookie_source": "file", "cookie_file": str(cookie_file),
                                     "cookie_consent": True}))
    raw = (tmp_path / "cfg" / "settings.json").read_text("utf-8")
    assert SECRET not in raw
    assert json.loads(raw)["cookie_file"] == str(cookie_file)
    assert repo.load().cookie_source == "file"


# --- arquivo cookies.txt ----------------------------------------------------------------------

def test_sanitize_keeps_valid_lines_and_skips_invalid_without_echo():
    text, skipped = sanitize_cookie_text(VALID + f"linha quebrada {SECRET}\n.x.com\tTRUE\t/\tTRUE\tabc\tn\tv\n")
    assert skipped == 2
    assert text.startswith("# Netscape HTTP Cookie File\n")
    assert text.count(SECRET) == 2 and "linha quebrada" not in text


def test_sanitize_adds_header_and_handles_bom():
    text, _ = sanitize_cookie_text("﻿.youtube.com\tTRUE\t/\tTRUE\t0\tSID\tv\n")
    assert text.splitlines()[0] == "# Netscape HTTP Cookie File"


@pytest.mark.parametrize(("content", "fragment"), [
    ('[{"name": "SID", "value": "x"}]', "JSON"),
    ("# só comentários\n\n", "Nenhum cookie válido"),
])
def test_sanitize_rejects_unusable_files(content, fragment):
    with pytest.raises(AuthenticationError, match=fragment):
        sanitize_cookie_text(content)


def test_user_cookie_file_is_never_modified(cookie_file):
    """O yt-dlp regravaria o arquivo ao fechar; entregamos uma cópia em memória."""
    before = cookie_file.read_bytes()
    opts = cookie_options(CookieConfig("file", file=str(cookie_file))) | {"quiet": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        names = {c.name for c in ydl.cookiejar}
        ydl.cookiejar.set_cookie(http.cookiejar.Cookie(
            0, "NOVO", "1", None, False, ".youtube.com", True, True, "/", True, True,
            2000000000, False, None, None, {}))
    assert {"SID", "HSID", "pref"} <= names
    assert cookie_file.read_bytes() == before


def test_check_cookies_counts_without_exposing_values(cookie_file):
    check = check_cookies(CookieConfig("file", file=str(cookie_file)))
    assert (check.total, check.relevant, check.skipped_lines) == (3, 2, 0)
    assert SECRET not in repr(check)


def test_missing_cookie_file_message(tmp_path):
    with pytest.raises(AuthenticationError, match="não encontrado"):
        check_cookies(CookieConfig("file", file=str(tmp_path / "nao-existe.txt")))


def test_invalid_cookie_file_error_has_no_content(tmp_path):  # T-12
    bad = tmp_path / "ruim.txt"
    bad.write_text(f"isto nao e um cookie {SECRET}\n", encoding="utf-8")
    with pytest.raises(AuthenticationError) as exc:
        check_cookies(CookieConfig("file", file=str(bad)))
    assert SECRET not in exc.value.user_message and SECRET not in exc.value.detail


def test_browser_profile_not_found_is_friendly():
    with pytest.raises(AuthenticationError) as exc:
        check_cookies(CookieConfig("browser", browser="firefox", profile="perfil-inexistente-yad-123"))
    assert "Firefox" in exc.value.user_message


@pytest.mark.parametrize(("cause", "fragment"), [
    (http.cookiejar.LoadError(f"invalid Netscape format cookies file: {SECRET}"), "Netscape"),
    (FileNotFoundError("could not find firefox cookies database"), "Não encontrei"),
    (OSError("Failed to decrypt with DPAPI"), "criptografia"),
    (OSError("database is locked"), "em uso"),
    (RuntimeError(f"algo estranho {SECRET}"), "Não foi possível ler"),
])
def test_translate_cookie_error_never_repeats_original_text(cause, fragment):
    try:
        try:
            raise cause
        except Exception:
            raise RuntimeError("failed to load cookies")
    except RuntimeError as wrapper:
        err = translate_cookie_error(wrapper, CookieConfig("browser", browser="firefox"))
    assert fragment in err.user_message
    assert SECRET not in err.user_message and SECRET not in err.detail


# --- log sensível -------------------------------------------------------------------------------

def test_sensitive_logger_omits_text(caplog):
    caplog.set_level(logging.DEBUG, logger="yad")
    YtDlpLogger(sensitive=True).error(f"ERROR: invalid line {SECRET}")
    YtDlpLogger(sensitive=True).debug(f"[debug] {SECRET}")
    YtDlpLogger().warning("aviso normal")
    text = caplog.text
    assert SECRET not in text and "aviso normal" in text


# --- uso só quando necessário (gateway) -----------------------------------------------------------

def gateway_with(results, cookies):
    gw = YtDlpGateway(ToolPaths(), cookies)
    calls = []

    def fake(url, extra, used_cookies):
        calls.append(used_cookies)
        result = results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    gw._extract_once = fake
    return gw, calls


FIREFOX = CookieConfig("browser", browser="firefox")


def test_no_cookies_used_when_not_needed():
    gw, calls = gateway_with([{"id": "x", "title": "t"}], FIREFOX)
    gw.get_video("u")
    assert calls == [None]


def test_cookies_used_only_after_login_required():
    gw, calls = gateway_with([AuthenticationError(detail="Sign in"), {"id": "x", "title": "t"}], FIREFOX)
    assert gw.get_video("u").id == "x"
    assert calls == [None, FIREFOX]


def test_login_required_without_cookies_explains_how():
    gw, calls = gateway_with([AuthenticationError(detail="Sign in")], None)
    with pytest.raises(AuthenticationError) as exc:
        gw.get_video("u")
    assert exc.value.user_message == NEEDS_LOGIN_MESSAGE and calls == [None]


def test_rejected_cookies_ask_for_refresh_not_password():
    gw, _ = gateway_with([AuthenticationError(detail="Sign in"), AuthenticationError(detail="Sign in")], FIREFOX)
    with pytest.raises(AuthenticationError) as exc:
        gw.get_video("u")
    assert exc.value.user_message == COOKIES_REJECTED_MESSAGE
    assert "senha" in exc.value.user_message  # reforça que a senha nunca é pedida


def test_cookie_load_failure_is_reported_as_is():
    load_error = AuthenticationError("O banco de cookies está em uso.", detail="falha ao carregar cookies (OSError)")
    gw, _ = gateway_with([AuthenticationError(detail="Sign in"), load_error], FIREFOX)
    with pytest.raises(AuthenticationError, match="em uso"):
        gw.get_video("u")


# --- uso só quando necessário (downloader) -----------------------------------------------------

class AuthGatedYDL(FakeYDL):
    """Exige cookies para extrair; registra se cada instância recebeu cookies."""

    seen: list = []

    def extract_info(self, url, download=False):
        has = "cookiesfrombrowser" in self.opts or "cookiefile" in self.opts
        AuthGatedYDL.seen.append(has)
        if not has:
            raise DownloadError("ERROR: [youtube] x: Sign in to confirm your age")
        return super().extract_info(url, download)


def test_downloader_retries_with_cookies_only_on_login(tmp_path):
    AuthGatedYDL.seen = []
    FakeYDL.behaviour = {}
    out = tmp_path / "out"
    out.mkdir()
    dl = YtDlpAudioDownloader(ToolPaths(), tmp_path / "tmp", ydl_factory=AuthGatedYDL,
                              probe=make_probe(), cookies=FIREFOX)
    result = dl.download("https://www.youtube.com/watch?v=x", out, MP3_320, lambda e: None, CancelToken())
    assert result.output_path.exists()
    assert AuthGatedYDL.seen == [False, True]


def test_downloader_without_cookies_explains_login(tmp_path):
    AuthGatedYDL.seen = []
    out = tmp_path / "out"
    out.mkdir()
    dl = YtDlpAudioDownloader(ToolPaths(), tmp_path / "tmp", ydl_factory=AuthGatedYDL, probe=make_probe())
    with pytest.raises(AuthenticationError) as exc:
        dl.download("u", out, MP3_320, lambda e: None, CancelToken())
    assert exc.value.user_message == NEEDS_LOGIN_MESSAGE and list(out.iterdir()) == []
