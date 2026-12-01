<img src="img/logo_light.png" alt="DLPRIP" width="48" height="48" align="right">

# Solução de problemas

Comece sempre por **Configurações → Diagnóstico → Testar dependências**. Ele mostra o que está
faltando e o que precisa de atenção. Para um relatório completo, sem abrir a janela:

```powershell
# versão empacotada
& "C:\caminho\DLPRIP\DLPRIP.exe" --self-test --online --report "$env:USERPROFILE\Desktop\autoteste.txt"
# a partir do código-fonte
uv run dlprip --self-test --online
```

O relatório não contém cookies, senhas nem URLs assinadas e pode ser enviado para suporte.

## Onde ficam os arquivos do app

| O quê | Onde (Windows) |
|---|---|
| Configurações (`settings.json`) | `%LOCALAPPDATA%\DLPRIP` |
| Logs (`app.log`, com rotação: até 4 × 1 MB) | `%LOCALAPPDATA%\DLPRIP\Logs` — botão **Abrir pasta de logs** no Diagnóstico |
| Temporários de download | `%LOCALAPPDATA%\DLPRIP\Cache\jobs` (limpos ao final de cada download; sobras com mais de 12 h são removidas ao abrir o app) |

Os logs são sanitizados: URLs perdem a query string (assinaturas/tokens), cabeçalhos sensíveis são
mascarados e, em operações com cookies, o texto das mensagens do yt-dlp é omitido.

## Problemas comuns

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| “Dependências ausentes: ffmpeg, ffprobe” | A pasta `tools` ao lado do `DLPRIP.exe` foi removida ou movida (às vezes por um antivírus) | Extraia o zip de novo, mantendo a pasta `tools`. Em último caso, `winget install Gyan.FFmpeg` e **abra o app de novo** (o app usa o FFmpeg do PATH quando não acha o incluído). |
| “runtime JS” ausente ou versão não suportada | O Deno incluído em `tools` não foi encontrado (o YouTube exige um runtime JavaScript) | Extraia o zip de novo, mantendo a pasta `tools`. Em último caso, instale **Deno** (`winget install DenoLand.Deno`) ou **Node.js 22+**. |
| Diagnóstico avisa “yt-dlp com N dias” / consultas passam a falhar (sobretudo no YouTube) | O site mudou e o yt-dlp precisa ser atualizado | Código-fonte: `uv lock --upgrade-package yt-dlp --upgrade-package yt-dlp-ejs && uv sync`. Versão empacotada: instale a versão mais recente do app. |
| “Falha de rede…” / HTTP 429 | Sem internet, ou excesso de requisições à origem | Aguarde alguns minutos e use **Tentar novamente**. A fila baixa um item por vez para reduzir esse risco. |
| “O conteúdo está indisponível (removido, privado ou bloqueado)” | Vídeo removido, privado, restrito por região ou inexistente | Confira o link no navegador. Itens assim aparecem sinalizados nas playlists e não são baixados. |
| “Link não encontrado (erro 404)” / “negou o acesso (erro 403)” | Link quebrado ou bloqueado pelo site | Confira o endereço; em outros sites, alguns conteúdos não permitem download. |
| “Nenhuma mídia compatível foi encontrada neste link” | O site não é suportado pelo yt-dlp ou a página não tem mídia | Use o link direto da página do vídeo/áudio. |
| “Conteúdo protegido por DRM não é suportado” | Conteúdo com DRM | Não há solução: o app não contorna DRM (§5). |
| “Transmissões ao vivo em andamento não são suportadas” | Live em andamento | Aguarde o fim da transmissão e a publicação do vídeo. |
| Preview não toca / fica preto | O player embutido não conseguiu abrir a mídia (formato, site exige login, URL ainda não liberada) | Use **Abrir no navegador**. O download não depende do preview. Para YouTube, o app já aguarda até 12 s a liberação da URL. |
| “Este conteúdo exige login” | Idade, membros ou conteúdo restrito à conta | Se você tem acesso legítimo: **Configurações → Autenticação (opcional)**. O app nunca pede senha. |
| “Os cookies configurados não deram acesso…” | Cookies expirados ou de outra conta | Exporte/atualize os cookies (logado na conta certa) e use **Testar cookies**. |
| Cookies do Chrome/Edge: “criptografia que não pôde ser lida” | Proteção de cookies dos navegadores Chromium no Windows | Use o **Firefox** ou um **cookies.txt** (formato Netscape). |
| “O banco de cookies … está em uso” | Navegador aberto bloqueando o arquivo de cookies | Feche o navegador e teste de novo. |
| “Sem permissão de escrita nesta pasta” / “Espaço livre insuficiente” | Pasta protegida (ex.: `C:\Windows`) ou disco cheio | Escolha outra pasta (ex.: Músicas, Downloads). |
| “A duração do arquivo final não confere…” | Download interrompido ou conversão incompleta | **Tentar novamente**. O arquivo inválido já foi descartado. |
| Antivírus bloqueia ou coloca o executável em quarentena | Falso positivo comum em executáveis gerados com PyInstaller | Libere a pasta do app no antivírus ou use a execução a partir do código-fonte. |
| `uv` “não é reconhecido como cmdlet” | `uv` fora do PATH | Veja a seção “Instalação do uv” no README. |

## Limitações conhecidas

- Cancelar durante a **conversão** (FFmpeg) só tem efeito quando ela termina (alguns segundos);
  nenhum arquivo é mantido.
- A fila não é persistida: ao fechar o app, downloads pendentes são cancelados (há confirmação).
- O preview de conteúdo que exige login pode não funcionar (o player não recebe os cookies).
- Nomes de arquivo: caracteres proibidos no Windows (`"`, `:` etc.) são trocados por equivalentes
  visuais (ex.: `＂`, `：`).
