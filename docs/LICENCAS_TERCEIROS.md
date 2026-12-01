# Licenças de terceiros

Gerado por `scripts/licencas.py` em 01/12/2026 a partir do ambiente instalado.
Ponto de partida para a revisão legal (§24) — **não é parecer jurídico**. Itens marcados com
⚠️ têm licença com obrigações adicionais (copyleft) ou precisam de verificação manual.

O próprio DLPRIP é distribuído sob a licença MIT (arquivo `LICENSE`).

## Pacotes Python distribuídos com o app

| Pacote | Versão | Licença |
|---|---|---|
| anyio | 4.16.0 | MIT |
| brotli | 1.2.1 | MIT |
| certifi | 2026.11.20 | Mozilla Public License 2.0 (MPL 2.0) ⚠️ |
| charset-normalizer | 3.5.3 | MIT |
| flet | 1.1.4 | Apache-2.0 |
| flet-desktop | 1.1.4 | Apache-2.0 |
| flet-video | 1.1.4 | Apache-2.0 |
| h11 | 0.16.0 | MIT License |
| httpcore | 1.0.9 | BSD-3-Clause |
| httpx | 0.29.0 | BSD-3-Clause |
| idna | 3.20 | BSD-3-Clause |
| markdown-it-py | 4.3.0 | MIT License |
| mdurl | 0.1.2 | MIT License |
| msgpack | 1.2.4 | Apache-2.0 |
| mutagen | 1.48.1 | GPL-2.0-or-later ⚠️ |
| oauthlib | 4.0.1 | BSD-3-Clause |
| platformdirs | 4.14.9 | MIT |
| pycryptodomex | 3.24.2 | BSD License; Public Domain |
| Pygments | 2.21.0 | BSD-2-Clause |
| repath | 0.9.0 | MIT License |
| requests | 2.34.2 | Apache Software License |
| rich | 15.0.0 | MIT License |
| six | 1.17.0 | MIT License |
| typing_extensions | 4.16.0 | PSF-2.0 |
| urllib3 | 2.8.0 | MIT |
| websockets | 17.4 | BSD-3-Clause |
| yt-dlp | 2026.11.23 | Unlicense |
| yt-dlp-ejs | 0.8.0 | Unlicense AND MIT AND ISC |

## Outros pacotes do ambiente de desenvolvimento (não distribuídos)

| Pacote | Versão | Licença |
|---|---|---|
| altgraph | 0.17.5 | MIT License |
| arrow | 1.4.0 | Apache Software License |
| binaryornot | 0.4.4 | BSD License |
| chardet | 5.2.0 | GNU Lesser General Public License v2 or later (LGPLv2+) |
| click | 8.5.1 | BSD-3-Clause |
| colorama | 0.4.6 | BSD License |
| cookiecutter | 2.7.1 | VERIFICAR (não declarada nos metadados) |
| flet-cli | 1.1.4 | Apache-2.0 |
| flet-platform-assets | 1.1.4 | Apache-2.0 |
| iniconfig | 2.3.1 | MIT |
| Jinja2 | 3.1.6 | BSD License |
| MarkupSafe | 3.0.4 | BSD-3-Clause |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| pefile | 2024.8.26 | MIT |
| pillow | 13.0.0 | MIT-CMU |
| pluggy | 1.7.0 | MIT License |
| pyinstaller | 6.22.3 | GNU General Public License v2 (GPLv2) |
| pyinstaller-hooks-contrib | 2026.10 | Apache Software License; GNU General Public License v2 (GPLv2) |
| pytest | 9.2.0 | MIT |
| python-dateutil | 4.0.0 | BSD-3-Clause |
| python-slugify | 9.2.0 | MIT |
| pywin32-ctypes | 0.2.3 | BSD-3-Clause |
| PyYAML | 6.0.4 | MIT License |
| qrcode | 8.2 | BSD License; Other/Proprietary License |
| resvg_py | 0.5.0 | VERIFICAR (não declarada nos metadados) |
| setuptools | 84.2.1 | MIT |
| text-unidecode | 1.3 | Artistic License; GNU General Public License (GPL); GNU General Public License v2 or later (GPLv2+) |
| tzdata | 2026.6 | Apache-2.0 |
| watchdog | 7.1.1 | Apache-2.0 |

## Componentes externos

| Componente | Licença | Como é usado |
|---|---|---|
| FFmpeg / ffprobe 9.1 (build win64-lgpl-shared do FFmpeg-Builds) | LGPL-3.0 | Distribuído em `tools/` e executado como processo separado. Licença, versão e link do código-fonte em `tools/VERSOES.txt` e `tools/licencas/`. |
| Deno (runtime JS) | MIT | Distribuído em `tools/` e executado como processo separado pelo yt-dlp; licença em `tools/licencas/`. |
| libmpv / media_kit (player do flet-video) | LGPL/GPL conforme o build incluído no cliente Flet | Distribuído dentro do cliente desktop do Flet — conferir o build exato antes de publicar. |
