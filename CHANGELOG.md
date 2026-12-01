# Histórico de versões

## Não lançado

- Novo nome oficial: **DLPRIP** (antes “YouTube Audio Downloader”). Pacote Python `dlprip`,
  comandos `dlprip`, `dlprip-diagnostics` e `dlprip-selftest`, variável `DLPRIP_CONFIG_DIR`,
  pasta de dados `%LOCALAPPDATA%\DLPRIP` (as configurações da pasta anterior são migradas
  automaticamente na primeira abertura).
- Logo oficial na tela inicial e na barra superior (versão clara ou escura conforme o tema), como
  ícone da janela e do executável, e no README e na documentação. Originais em `branding/`;
  derivados gerados por `scripts/gerar_logos.py`. O autoteste verifica se estão no pacote.
- O executável agora traz FFmpeg/ffprobe 9.1 (build LGPL) e Deno na pasta `tools`: o usuário não
  precisa instalar nada. O app prefere essas cópias às do PATH, passa o caminho do runtime JS ao
  yt-dlp e o autoteste do build roda com um PATH mínimo para provar a independência.
  Ferramentas preparadas e verificadas (SHA-256) por `scripts/baixar_ferramentas.py`.
- Nova seção **Sobre** em Configurações: versão, plataformas suportadas, sites e formatos, tabela
  de tecnologias com versão em uso e link da licença de cada uma, botão para abrir as licenças
  incluídas no app (`tools/licencas`, com o inventário completo) e nota de privacidade.
- Licença do projeto: **MIT** (`LICENSE`), declarada no `pyproject.toml`, nos metadados do
  executável, no pacote (`LICENSE.txt`) e na seção Sobre.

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
