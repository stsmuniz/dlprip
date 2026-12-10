# Histórico de versões

O projeto segue o [Versionamento Semântico 2.0.0](https://semver.org/lang/pt-BR/).

## Não lançado

- **Instalador para Windows** (Inno Setup 6), gerado pelo build ao lado do zip portátil:
  `DLPRIP-<versão>-windows-x64-setup.exe`. Instala por usuário, sem administrador (com opção de
  instalar para todos os usuários), cria o atalho no menu Iniciar (o da área de trabalho é opcional),
  mostra a licença e o aviso de uso responsável, fecha o app aberto antes de atualizar e remove
  arquivos de versões anteriores. A desinstalação apaga os temporários e pergunta se deve remover
  também as configurações e os logs.

## 1.0.0-rc.2 — release candidata

- Adotado o **Versionamento Semântico**: as versões passam a ser escritas como `1.0.0-rc.2` (a
  anterior usava a forma da PEP 440, `1.0.0rc1`). O build recusa versões fora do padrão e deriva
  delas a versão de arquivo do Windows. As tags seguem o formato `vX.Y.Z[-pré-release]`.
- Versão do app exibida discretamente no canto inferior esquerdo da janela.
- **Links do Spotify, Deezer, Apple Music e TIDAL** (faixa, álbum ou playlist pública): o app lê só
  a lista de faixas, sem login (embed do Spotify, API pública do Deezer, iTunes Lookup e página
  pública do Apple Music, embed do TIDAL), e procura cada faixa no YouTube, até 4 buscas em paralelo
  e com o progresso na tela. Um candidato só é aceito com artista presente, título equivalente e
  duração compatível (±2,5%, mínimo 4 s), sem versões ao vivo, cover, remix etc. que a faixa não
  mencione. A preferência é para as faixas oficiais. Faixas sem correspondência ficam marcadas e não
  são baixadas. Os arquivos recebem o nome “Artistas - Título”. Links curtos (`spotify.link`,
  `link.deezer.com`) são resolvidos. Amazon Music é recusado com o motivo.
- Avisos para esses links, no app (na lista e no diálogo de download) e no site: é preciso ter
  direito de uso das músicas, e a qualidade do áudio é a do YouTube, não a do serviço de origem.
- Botão **voltar** na barra superior fora da tela inicial: do detalhe aberto pela pesquisa volta
  aos resultados; da fila e das configurações, à tela anterior; do restante, ao início
  (substitui o “Voltar aos resultados” do detalhe).
- Novas cores: destaque **#FC0000** (o vermelho do logo) e cinzas neutros, sem tom azulado
  (escuro: #121212, #1E1E1E, #292929; claro: #F5F5F5, #FFFFFF, #EBEBEB).
- A pasta de destino vem pré-preenchida com a pasta **Música** do sistema quando não há pasta
  padrão nas configurações (“Limpar” volta a usá-la).
- O app **lembra a última pasta escolhida** num download (também depois de fechar e abrir de novo):
  ordem de pré-preenchimento = última escolhida → pasta padrão → Música, pulando as que não existem
  mais. Alterar a pasta padrão em Configurações faz ela valer já no próximo download.
- Corrigido: ao escolher a pasta no detalhe do vídeo, o botão “Baixar áudio” às vezes continuava
  desabilitado na tela (só a linha da pasta era redesenhada) até outra interação.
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

## 1.0.0-rc.1 — release candidata (M6)

Publicada com a tag `v1.0.0rc1`, anterior à adoção do SemVer.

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
