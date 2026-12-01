# YouTube Audio Downloader

Aplicativo desktop (Python + Flet + yt-dlp + FFmpeg) para consultar, pré-visualizar e obter
o áudio de conteúdos **que você tem autorização para baixar**. Aceita links do YouTube e de
qualquer outro site suportado pelo yt-dlp (extratores dedicados ou extrator genérico para
páginas e links diretos de mídia). Conteúdo com DRM e transmissões ao vivo não são suportados. Especificação completa em
`especificacao_youtube_audio_downloader.docx`.

## Requisitos
- Python 3.14
- [uv](https://docs.astral.sh/uv/) disponível no PATH
- FFmpeg + ffprobe no PATH (Windows: `winget install Gyan.FFmpeg`)
- Runtime JavaScript para o YouTube: Deno (recomendado), Node.js 22+ ou Bun

## Instalação do uv (Windows)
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

Confirme em um terminal novo:
```powershell
uv --version
```
Se aparecer `uv não é reconhecido como nome de cmdlet`, o terminal foi aberto antes da
alteração do PATH. Feche-o e abra outro, ou execute pelo caminho completo:
`& "$env:APPDATA\Python\Python314\Scripts\uv.exe" run youtube-audio-downloader`.

## Conteúdo que exige login (opcional)
Em **Configurações → Autenticação (opcional)** é possível usar cookies do navegador (Firefox é o
mais confiável no Windows) ou um arquivo `cookies.txt` no formato Netscape. O app nunca pede
senha, só guarda a referência (navegador/perfil ou caminho do arquivo), pede consentimento
explícito e só usa os cookies quando um conteúdo exige login. Use apenas para conteúdos aos quais
você tem acesso legítimo.

## Uso
Na pasta do projeto (`cd C:\Users\<usuário>\Documents\yt-dl`):
```powershell
uv sync                             # cria o .venv e instala as dependências (primeira vez)
uv run youtube-audio-downloader     # abre o app
uv run yad-diagnostics              # verifica FFmpeg, ffprobe, runtime JS etc.
uv run pytest -q                    # testes unitários
```
Na primeira execução, o Flet baixa o seu cliente desktop ("Preparing Flet ... for the first
use"); isso acontece só uma vez.

Preferências ficam em `settings.json` no diretório de configuração do usuário
(Windows: `%LOCALAPPDATA%\YouTubeAudioDownloader`). Para isolar em testes, defina
`YAD_CONFIG_DIR`.

## Ferramentas de desenvolvimento (`spikes/`)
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
- [ ] M6 — robustez e distribuição
