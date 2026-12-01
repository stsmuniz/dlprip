"""Agrupa atualizações de UI disparadas em rajada (§15: limitar renderizações).

Ex.: enfileirar um lote de 500 itens gera 500 notificações seguidas; com CoalescedUpdate a
tela é atualizada uma vez, no próximo ciclo do event loop.
"""

import asyncio
from collections.abc import Callable


class CoalescedUpdate:
    def __init__(self, flush: Callable[[], None]):
        self._flush = flush
        self._scheduled = False

    def request(self) -> None:
        if self._scheduled:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:  # fora do loop (ex.: testes): executa já
            self._flush()
            return
        self._scheduled = True
        loop.call_soon(self._run)

    def _run(self) -> None:
        self._scheduled = False
        try:
            self._flush()
        except RuntimeError:  # controle já saiu da página
            pass
