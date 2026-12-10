"""Leitura real das listas de faixas dos catálogos com DRM (rede).

Só lê metadados públicos (título, artistas, duração); nada é baixado nem procurado no YouTube.
Serve para detectar mudanças de formato nas páginas/APIs dos serviços.

Executar:  uv run pytest -m integration
"""

import pytest

from dlprip.infrastructure.catalog import CatalogReader

pytestmark = pytest.mark.integration


@pytest.mark.parametrize(("url", "service", "kind"), [
    ("https://open.spotify.com/album/0ETFjACtuP2ADo6LFhL6HN", "spotify", "album"),
    ("https://open.spotify.com/track/2EqlS6tkEnglzr7tkKAAYD", "spotify", "track"),
    ("https://www.deezer.com/album/302127", "deezer", "album"),
    ("https://music.apple.com/us/album/abbey-road-2019-remaster/1474815798", "apple_music", "album"),
    ("https://tidal.com/browse/album/77646169", "tidal", "album"),
])
def test_reads_public_track_lists(url, service, kind):
    c = CatalogReader().read(url)
    assert (c.service, c.kind) == (service, kind) and c.title
    assert c.tracks and all(t.title and t.artists and t.duration_seconds for t in c.tracks)
