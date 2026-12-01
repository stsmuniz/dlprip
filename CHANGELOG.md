# Histórico de versões

## 1.0.0rc1 — release candidata (M6)

- Robustez: logs com rotação, versões das dependências registradas na inicialização, erros não
  tratados registrados (sanitizados, inclusive tracebacks) com aviso na interface; limpeza de
  temporários órfãos; confirmação ao fechar com downloads ativos; aviso de yt-dlp desatualizado;
  botão “Abrir pasta de logs”.
- Autoteste sem interface (`--self-test [--online] [--report arquivo]`).
- Testes de integração opcionais (`pytest -m integration`) e bateria de regressão
  (`scripts/regressao.py`).
- Executável do Windows via `flet pack` (`packaging/build_windows.ps1`), sem o módulo GPL mutagen.
- Documentação: solução de problemas, checklist de revisão legal e inventário de licenças.

## M5 — autenticação opcional
Cookies do navegador ou cookies.txt com consentimento, uso só quando necessário, sem segredos em
configurações ou logs.

## M4 — playlists e fila
Seleção individual/em lote, lotes com progresso agregado, cancelamento, itens indisponíveis.

## M3 — pesquisa
Grade responsiva, “carregar mais”, preview e download por cartão.

## M2 — download individual
Detalhe, preview, confirmação de autorização, fila, progresso, cancelamento, validação com ffprobe;
suporte aos sites do yt-dlp.

## M1 — esqueleto do app
Tema, navegação, configurações locais, seletor de pasta, diagnóstico.

## M0 — validação técnica
Metadados, conversão MP3 validada e spike do player embutido.
