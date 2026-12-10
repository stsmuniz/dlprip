<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/logo_dark.png">
    <img src="docs/img/logo_light.png" alt="Logo do DLPRIP" width="128" height="128">
  </picture>
</p>

<h1 align="center">DLPRIP</h1>

Aplicativo desktop (Python + Flet + yt-dlp + FFmpeg) para consultar, pré-visualizar e obter
o áudio de conteúdos **que você tem autorização para baixar**. Aceita links de qualquer site
suportado pelo yt-dlp (extratores dedicados ou extrator genérico para páginas e links diretos de
mídia), playlists e pesquisa por termos (os resultados da pesquisa vêm do YouTube). Conteúdo com DRM
nunca é baixado do serviço de origem, e transmissões ao vivo não são suportadas. Especificação completa em
`especificacao_youtube_audio_downloader.docx`.

- **[Página do projeto e download](https://stsmuniz.github.io/dlprip/)**
- [Solução de problemas](docs/SOLUCAO_DE_PROBLEMAS.md)
- [Checklist para revisão legal](docs/REVISAO_LEGAL.md) · [Licenças de terceiros](docs/LICENCAS_TERCEIROS.md)
- [Histórico de versões](CHANGELOG.md)

---

## Para quem vai usar (executável do Windows)

### Instalação
Não é preciso instalar mais nada: o app já traz o FFmpeg/ffprobe (conversão e validação do
áudio) e o Deno (runtime JavaScript usado pelo yt-dlp) na pasta `tools`. Há duas formas de
distribuição, com o mesmo conteúdo:

- **Instalador** `DLPRIP-<versão>-windows-x64-setup.exe`: instala só para o seu usuário, em
  `%LOCALAPPDATA%\Programs\DLPRIP`, sem pedir administrador. No assistente também dá para instalar
  para todos os usuários (em Arquivos de Programas, com elevação). Cria o atalho no menu Iniciar
  (o da área de trabalho é opcional) e aparece em **Configurações → Aplicativos** para desinstalar.
  Para atualizar, basta rodar o instalador da versão nova: ele fecha o app se estiver aberto e
  mantém as configurações. Ao desinstalar, ele pergunta se quer remover também as configurações e
  os logs (`%LOCALAPPDATA%\DLPRIP`); as músicas baixadas nunca são afetadas.
  Instalação silenciosa: `DLPRIP-<versão>-windows-x64-setup.exe /VERYSILENT /CURRENTUSER`.
- **Zip portátil** `DLPRIP-<versão>-windows-x64.zip`: extraia numa pasta (ex.: `C:\Apps`) e abra
  `DLPRIP\DLPRIP.exe`, mantendo a pasta `tools` ao lado do executável.

Na primeira abertura, confira **Configurações → Diagnóstico**: tudo deve aparecer em verde,
com FFmpeg, ffprobe e o runtime JS marcados como “incluído no app”.

Para um relatório sem abrir a janela:
```powershell
& ".\DLPRIP.exe" --self-test --online --report autoteste.txt
```

O Windows pode exibir um alerta do SmartScreen (executável não assinado) e alguns antivírus
podem acusar falso positivo em executáveis gerados com PyInstaller; veja a
[solução de problemas](docs/SOLUCAO_DE_PROBLEMAS.md).

### Links do Spotify, Deezer, Apple Music e TIDAL
Esses serviços protegem o áudio com DRM, então o app **não baixa nada deles**. De links públicos
de faixa, álbum ou playlist, ele lê só a lista de faixas (título, artistas e duração), sem login,
e procura cada faixa no YouTube. Um candidato só é aceito se o artista aparecer, o título bater e
a duração for compatível; dá preferência às faixas oficiais (“Provided to YouTube by…”). Faixas
sem correspondência confiável ficam marcadas e não são baixadas. Os arquivos recebem o nome
“Artistas - Título”.

- **Direitos:** você precisa ter direito de uso das músicas que baixa. Ter assinatura de um serviço
  de streaming não dá direito a guardar cópias das faixas.
- **Qualidade:** o áudio tem a qualidade que o YouTube oferece (em geral áudio comprimido de cerca
  de 128 a 160 kbps), não a do serviço de origem. Mesmo que o TIDAL ofereça áudio sem perdas, a
  faixa baixada não terá essa qualidade, e converter para MP3 320 kbps não a recupera.
- **Limites:** o embed do Spotify lista no máximo 100 faixas por playlist, e o app procura até 200
  faixas por link. Amazon Music não é suportado, porque a lista só é acessível com login.

### Conteúdo que exige login (opcional)
Em **Configurações → Autenticação (opcional)** é possível usar cookies do navegador (Firefox é o
mais confiável no Windows) ou um arquivo `cookies.txt` no formato Netscape. O app nunca pede
senha, só guarda a referência (navegador/perfil ou caminho do arquivo), pede consentimento
explícito e só usa os cookies quando um conteúdo exige login. Use apenas para conteúdos aos quais
você tem acesso legítimo.

---

## Para desenvolvimento (código-fonte)

### Requisitos
- Python 3.14
- [uv](https://docs.astral.sh/uv/) disponível no PATH
- FFmpeg + ffprobe e um runtime JS (Deno, Node.js 22+ ou Bun). Para usar as mesmas versões do
  executável, rode `uv run python scripts/baixar_ferramentas.py`: elas vão para `vendor/tools`
  (fora do git) e o app passa a preferi-las às do PATH. Sem essa pasta, o app usa as do PATH
  (ex.: `winget install Gyan.FFmpeg` e `winget install DenoLand.Deno`).

### Instalação do uv (Windows)
Escolha **uma** das formas abaixo e, em seguida, **abra um terminal novo** (terminais já
abertos não enxergam alterações no PATH).

**A) Instalador oficial (configura o PATH sozinho):**
```powershell
winget install astral-sh.uv
```

**B) Via pip:** o `pip install --user uv` coloca o executável em
`%APPDATA%\Python\Python314\Scripts`, pasta que **não** entra no PATH automaticamente.
Para adicioná-la ao PATH do usuário (uma única vez):
```powershell
python -m pip install --user uv
$scripts = "$env:APPDATA\Python\Python314\Scripts"
$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
[Environment]::SetEnvironmentVariable("Path", "$userPath;$scripts", "User")
```

Confirme em um terminal novo com `uv --version`. Se aparecer `uv não é reconhecido como nome de
cmdlet`, o terminal foi aberto antes da alteração do PATH: abra outro, ou execute pelo caminho
completo `& "$env:APPDATA\Python\Python314\Scripts\uv.exe" run dlprip`.

### Uso
Na pasta do projeto:
```powershell
uv sync                                        # cria o .venv e instala as dependências
uv run dlprip                # abre o app
uv run dlprip --self-test    # autoteste sem interface (--online para testar a rede)
uv run dlprip-diagnostics                         # só o diagnóstico de dependências
```
Na primeira execução, o Flet baixa o seu cliente desktop ("Preparing Flet ... for the first
use"); isso acontece só uma vez. Para isolar configurações e logs (testes), defina
`DLPRIP_CONFIG_DIR`.

### Testes e regressão
```powershell
uv run pytest -q                       # unitários (sem rede)
uv run pytest -q -m integration        # integração com fontes reais (rede; conteúdo CC-BY da Blender)
uv run python scripts/regressao.py     # bateria completa: unitários, integração, autoteste e smokes visuais
uv run python scripts/regressao.py --rapido
```
A bateria isola configurações e downloads numa pasta temporária e informa onde ficaram os
screenshots e logs.

### Empacotamento (Windows)
```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
```
Gera `dist\DLPRIP\`, o zip de distribuição e o instalador (`-SemInstalador` pula este último).
O instalador é compilado pelo Inno Setup 6 a partir de `packaging\dlprip.iss` (instale com
`winget install --id JRSoftware.InnoSetup -e --scope user`; o script procura o `ISCC.exe` na
variável `ISCC`, no PATH e nas pastas padrão). O aviso de uso responsável mostrado pelo instalador
fica em `packaging\instalador_aviso.txt`, e o `AppId` do `.iss` nunca deve mudar, porque é ele que
faz uma versão nova reconhecer e atualizar a instalação anterior. Antes, prepara as ferramentas incluídas
(`scripts/baixar_ferramentas.py`: FFmpeg 9.1 LGPL e Deno, com verificação de SHA-256) e roda os
testes; depois copia `vendor\tools` para `dist\DLPRIP\tools` e roda o autoteste do executável
com um PATH mínimo, para garantir que ele não depende de nada instalado na máquina. O pacote
exclui o módulo `mutagen` (GPL), que o app não usa.
Inventário de licenças: `uv run python scripts/licencas.py`.

### Versionamento
O projeto segue o [Versionamento Semântico 2.0.0](https://semver.org/lang/pt-BR/):
`MAJOR.MINOR.PATCH`, com sufixo de pré-release quando houver (ex.: `1.0.0-rc.1`, `1.1.0-beta.2`).

- **MAJOR**: mudança incompatível para quem usa. Por exemplo, recurso removido ou configurações
  antigas que deixam de ser lidas sem migração.
- **MINOR**: recurso novo, compatível com as versões anteriores.
- **PATCH**: só correções, sem recurso novo.

A versão fica em `pyproject.toml` e em `APP_VERSION` (`src/dlprip/config/defaults.py`). Um teste
exige que as duas sejam iguais e sigam o SemVer, e o build também recusa versão fora do padrão.
O nome do zip vem dessa versão (`DLPRIP-1.0.0-rc.1-windows-x64.zip`), e a versão de arquivo do
Windows usa os três números mais `.0` (`1.0.0.0`). A tag do Git é a versão com `v` na frente
(`v1.0.0-rc.1`). As ferramentas Python mostram a forma normalizada da PEP 440 (`1.0.0rc1`), que é
equivalente. A versão aparece no canto inferior esquerdo da janela e em **Configurações → Sobre**.

### Logo e ícones
Os originais (2000 px, fundo transparente) ficam em `branding/`: `dlprip_dark.png` (nota branca,
para fundos escuros) e `dlprip_light.png` (nota preta, para fundos claros). Depois de alterá-los,
regenere os derivados com `uv run python scripts/gerar_logos.py`:

| Arquivo | Uso |
|---|---|
| `src/dlprip/assets/logo_dark.png`, `logo_light.png` (256 px) | Tela inicial e barra superior, conforme o tema |
| `src/dlprip/assets/icon.ico` (16–256 px), `icon.png` | Ícone da janela e do executável (interior branco, legível em barras claras e escuras) |
| `docs/img/logo_dark.png`, `logo_light.png` | README e documentação |

### Ferramentas de desenvolvimento (`spikes/`)
- `spike_metadata_audio.py <URL> <pasta>` — metadados + conversão MP3 validada com ffprobe
- `spike_preview.py [URL]` — preview com flet-video
- `integration_download.py <URL> <pasta>` — fila + downloader real: concluir, cancelar, não sobrescrever
- `ui_smoke.py <pasta> [URL] [pasta_download]` — percorre as telas (e o fluxo de download) salvando screenshots
- `ui_smoke_search.py <pasta> "<termos>" [pasta_download]` — pesquisa: grade, carregar mais, preview, detalhe, download pelo cartão
- `ui_smoke_playlist.py <pasta> <URL_playlist> <pasta_download> [URL_video_com_list]` — playlist: seleção, lote, progresso agregado, cancelamento
- `ui_smoke_cookies.py <pasta>` — autenticação opcional com cookies.txt falso (não lê cookies reais)
- `site_screenshots.py [pasta_saida] [pasta_download]`: recria as capturas do site e o `og.jpg` com o app real (padrão: `site/assets/img`)
- `ui_smoke_catalog.py <pasta> <URL_spotify_deezer_apple_tidal>` — link de catálogo com DRM: progresso da busca, lista com avisos e diálogo de download (não baixa nada)
- `ui_smoke_folder.py <pasta> [pasta_escolhida]` — escolher a pasta no detalhe libera o “Baixar áudio” na tela (vídeo falso, sem rede)

### Página do projeto (`site/`)
Landing page estática publicada no GitHub Pages pelo workflow `.github/workflows/pages.yml` a cada
push em `site/`. Para ver localmente: `python -m http.server -d site 8000`. As capturas de tela em
`site/assets/img/` vêm do app rodando com conteúdo livre (filmes abertos da Blender, CC BY) e são
geradas por `spikes/site_screenshots.py` (veja a lista de ferramentas acima).

## Licença
O DLPRIP é software livre sob a [licença MIT](LICENSE). Os componentes de terceiros têm
licenças próprias, listadas em [Licenças de terceiros](docs/LICENCAS_TERCEIROS.md) e, no
executável, em **Configurações → Sobre → Abrir licenças incluídas no app**.

## Status
- [x] M0 — validação técnica
- [x] M1 — esqueleto do app (tema, navegação, configurações, seletor de pasta, diagnóstico)
- [x] M2 — download individual (detalhe, preview, confirmação, fila, progresso, cancelamento)
- [x] M3 — pesquisa e resultados (grade responsiva, carregar mais, preview e download por cartão)
- [x] M4 — playlists e fila (seleção, lotes, progresso agregado, cancelamento, itens indisponíveis)
- [x] M5 — cookies opcionais (navegador ou cookies.txt, consentimento, uso só quando necessário)
- [x] M6 — robustez e distribuição (release candidata 1.0.0-rc.2)
