# YouTube Audio Downloader

Aplicativo desktop (Python + Flet + yt-dlp + FFmpeg) para consultar, pré-visualizar e obter
o áudio de conteúdos **que você tem autorização para baixar**. Aceita links do YouTube e de
qualquer outro site suportado pelo yt-dlp (extratores dedicados ou extrator genérico para
páginas e links diretos de mídia), pesquisa no YouTube e playlists. Conteúdo com DRM e
transmissões ao vivo não são suportados. Especificação completa em
`especificacao_youtube_audio_downloader.docx`.

- [Solução de problemas](docs/SOLUCAO_DE_PROBLEMAS.md)
- [Checklist para revisão legal](docs/REVISAO_LEGAL.md) · [Licenças de terceiros](docs/LICENCAS_TERCEIROS.md)
- [Histórico de versões](CHANGELOG.md)

---

## Para quem vai usar (executável do Windows)

### 1. Instale as dependências externas (uma vez)
O app **não** inclui FFmpeg nem o runtime JavaScript; instale-os pelo terminal e depois
**abra um terminal novo**:
```powershell
winget install Gyan.FFmpeg          # conversão e validação do áudio
winget install DenoLand.Deno        # runtime JS para o YouTube (ou: winget install OpenJS.NodeJS.LTS)
```

### 2. Instale o app
1. Extraia `YouTubeAudioDownloader-<versão>-windows-x64.zip` numa pasta (ex.: `C:\Apps`).
2. Abra `YouTube Audio Downloader\YouTube Audio Downloader.exe`.
3. Na primeira abertura, confira **Configurações → Diagnóstico**: tudo deve aparecer em verde.

Para um relatório sem abrir a janela:
```powershell
& ".\YouTube Audio Downloader.exe" --self-test --online --report autoteste.txt
```

O Windows pode exibir um alerta do SmartScreen (executável não assinado) e alguns antivírus
podem acusar falso positivo em executáveis gerados com PyInstaller; veja a
[solução de problemas](docs/SOLUCAO_DE_PROBLEMAS.md).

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
- FFmpeg + ffprobe e um runtime JS (Deno, Node.js 22+ ou Bun), como acima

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
completo `& "$env:APPDATA\Python\Python314\Scripts\uv.exe" run youtube-audio-downloader`.

### Uso
Na pasta do projeto:
```powershell
uv sync                                        # cria o .venv e instala as dependências
uv run youtube-audio-downloader                # abre o app
uv run youtube-audio-downloader --self-test    # autoteste sem interface (--online para testar a rede)
uv run yad-diagnostics                         # só o diagnóstico de dependências
```
Na primeira execução, o Flet baixa o seu cliente desktop ("Preparing Flet ... for the first
use"); isso acontece só uma vez. Para isolar configurações e logs (testes), defina
`YAD_CONFIG_DIR`.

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
Gera `dist\YouTube Audio Downloader\` e o zip de distribuição, roda os testes antes e o
autoteste do executável depois. O pacote exclui o módulo `mutagen` (GPL), que o app não usa.
Inventário de licenças: `uv run python scripts/licencas.py`.

### Ferramentas de desenvolvimento (`spikes/`)
- `spike_metadata_audio.py <URL> <pasta>` — metadados + conversão MP3 validada com ffprobe
- `spike_preview.py [URL]` — preview com flet-video
- `integration_download.py <URL> <pasta>` — fila + downloader real: concluir, cancelar, não sobrescrever
- `ui_smoke.py <pasta> [URL] [pasta_download]` — percorre as telas (e o fluxo de download) salvando screenshots
- `ui_smoke_search.py <pasta> "<termos>" [pasta_download]` — pesquisa: grade, carregar mais, preview, detalhe, download pelo cartão
- `ui_smoke_playlist.py <pasta> <URL_playlist> <pasta_download> [URL_video_com_list]` — playlist: seleção, lote, progresso agregado, cancelamento
- `ui_smoke_cookies.py <pasta>` — autenticação opcional com cookies.txt falso (não lê cookies reais)

## Status
- [x] M0 — validação técnica
- [x] M1 — esqueleto do app (tema, navegação, configurações, seletor de pasta, diagnóstico)
- [x] M2 — download individual (detalhe, preview, confirmação, fila, progresso, cancelamento)
- [x] M3 — pesquisa e resultados (grade responsiva, carregar mais, preview e download por cartão)
- [x] M4 — playlists e fila (seleção, lotes, progresso agregado, cancelamento, itens indisponíveis)
- [x] M5 — cookies opcionais (navegador ou cookies.txt, consentimento, uso só quando necessário)
- [x] M6 — robustez e distribuição (release candidata 1.0.0rc1)
