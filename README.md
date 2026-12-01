# YouTube Audio Downloader

Aplicativo desktop (Python + Flet + yt-dlp + FFmpeg) para consultar, pré-visualizar e obter
o áudio de conteúdos **que você tem autorização para baixar**. Especificação completa em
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
- `ui_smoke.py <pasta>` — percorre as telas e salva screenshots

## Status
- [x] M0 — validação técnica
- [x] M1 — esqueleto do app (tema, navegação, configurações, seletor de pasta, diagnóstico)
- [ ] M2 — download individual
- [ ] M3 — pesquisa e resultados
- [ ] M4 — playlists e fila
- [ ] M5 — cookies opcionais
- [ ] M6 — robustez e distribuição
