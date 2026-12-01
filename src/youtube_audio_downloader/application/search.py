"""Sessão de pesquisa com "carregar mais" (RF-005, §10.1).

O yt-dlp não expõe cursor de continuação para `ytsearchN:`; cada página pede N maior e
descarta os itens já exibidos. O total é limitado para conter o custo de requisições.
"""

from collections.abc import Awaitable, Callable

from youtube_audio_downloader.domain.models import Video

MAX_SEARCH_RESULTS = 200

SearchFn = Callable[[str, int], Awaitable[list[Video]]]


class SearchSession:
    def __init__(self, search: SearchFn, query: str, page_size: int):
        self.query = " ".join(query.split())
        self.page_size = page_size
        self.results: list[Video] = []
        self.exhausted = False
        self._search = search
        self._seen: set[str] = set()

    @property
    def can_load_more(self) -> bool:
        return not self.exhausted and len(self.results) < MAX_SEARCH_RESULTS

    async def load_more(self) -> list[Video]:
        """Busca a próxima página e devolve só os itens novos."""
        if not self.can_load_more:
            return []
        wanted = min(len(self.results) + self.page_size, MAX_SEARCH_RESULTS)
        found = await self._search(self.query, wanted)
        new = []
        for video in found:
            if video.key not in self._seen:
                self._seen.add(video.key)
                new.append(video)
        self.results.extend(new)
        if len(found) < wanted or not new or len(self.results) >= MAX_SEARCH_RESULTS:
            self.exhausted = True
        return new
