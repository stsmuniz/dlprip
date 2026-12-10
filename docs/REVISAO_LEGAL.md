<img src="img/logo_light.png" alt="DLPRIP" width="48" height="48" align="right">

# Checklist para revisão legal antes da distribuição

A especificação (§5, §24) exige revisão legal antes de publicar ou distribuir binários. Este
documento reúne **fatos técnicos do produto** para essa revisão. Ele **não é parecer jurídico**
e não conclui sobre a legalidade do uso ou da distribuição.

## 1. Termos de serviço e direitos autorais

- [ ] Revisar os Termos de Serviço do YouTube vigentes (Brasil) quanto a download, acesso
      automatizado e uso de conteúdo [R7], e os termos dos demais sites, já que o app aceita
      qualquer site suportado pelo yt-dlp.
- [ ] Validar se o posicionamento do produto é adequado: “ferramenta para conteúdos que o usuário
      tem direito de baixar ou cuja transferência é autorizada”, sem sugerir que uso pessoal
      basta.
- [ ] Revisar os textos exibidos ao usuário:
  - aviso de responsabilidade na tela inicial;
  - caixa obrigatória “Confirmo que tenho autorização para baixar e converter este conteúdo”
    antes de **cada** download ou lote;
  - diálogo de consentimento para cookies.
- [ ] **Links de serviços de streaming (Spotify, Deezer, Apple Music, TIDAL)**: o app não baixa
      áudio desses serviços. Ele lê metadados públicos (título, artistas, duração) por páginas de
      embed, pela API pública do Deezer e pela iTunes Lookup API, e procura as faixas no YouTube.
      Avaliar os termos de uso desses serviços quanto à leitura automatizada de metadados e ao uso
      para localizar o mesmo conteúdo em outra plataforma (os termos de desenvolvedor do Spotify,
      por exemplo, restringem usos ligados a download). Revisar também os avisos exibidos (direito
      de uso e qualidade do áudio) na lista, no diálogo de download e no site.
- [ ] Avaliar a jurisdição de distribuição e a necessidade de termos de uso/licença do próprio
      app (EULA) e de política de privacidade.
- [x] O produto não usa mais a marca “YouTube” no nome (agora **DLPRIP**). Revisar as menções
      restantes, que só descrevem funcionalidades (links, pesquisa e cookies do YouTube).
- [ ] Verificar a disponibilidade do nome “DLPRIP” (marcas registradas, domínios, lojas).

## 2. O que o app faz e não faz (para a análise)

| Tema | Comportamento implementado |
|---|---|
| DRM / paywall / anti-cópia | Não há bypass. Conteúdo com DRM é recusado com mensagem. |
| Restrições de idade/região/conta | Não são contornadas. Conteúdo que exige login só é acessado com cookies **da própria conta do usuário**, mediante consentimento explícito, e só quando necessário. |
| Senha | Nunca é solicitada nem armazenada. |
| Cookies | Somente a referência (navegador/perfil ou caminho) é salva; o conteúdo não vai para configurações, logs nem relatórios. O arquivo do usuário nunca é modificado. |
| Telemetria / servidores próprios | Não há. Nenhum dado é enviado a servidores do app (RNF-005). |
| Lives | Recusadas. |
| Spotify, Deezer, Apple Music, TIDAL | Só metadados públicos, sem login. O áudio vem do YouTube, com a mesma confirmação de autorização. Faixas sem correspondência confiável não são baixadas. |
| Testes automatizados | Usam apenas conteúdo de licença livre (Blender Foundation, CC-BY) — §5. |

## 3. Licenças de componentes

Inventário gerado automaticamente: [`LICENCAS_TERCEIROS.md`](LICENCAS_TERCEIROS.md)
(`uv run python scripts/licencas.py`). Pontos de atenção:

- [ ] **mutagen (GPL-2.0-or-later)**: vem com `yt-dlp[default]`, mas o app não usa os recursos
      que dependem dele. O executável é gerado com `--exclude-module mutagen`; confirmar que
      continua fora do pacote final.
- [ ] **certifi (MPL-2.0)**: copyleft fraco, por arquivo; avaliar obrigações de aviso e oferta de
      código-fonte.
- [ ] **Cliente desktop do Flet** (Flutter) e **flet-video** (media_kit/libmpv): o player nativo
      incluído no cliente pode conter componentes LGPL/GPL; verificar o build exato distribuído
      e as obrigações de aviso/relinking.
- [ ] **FFmpeg/ffprobe 9.1** agora **são distribuídos** em `tools/` (build `win64-lgpl-shared`
      do FFmpeg-Builds, **LGPL-3.0**; o build GPL foi evitado de propósito). Pontos a validar:
  - texto da licença incluído (`tools/licencas/FFmpeg-LGPL-3.0.txt`) e versão/revisão exata com
    link para o código-fonte correspondente (`tools/VERSOES.txt`); avaliar se basta o link ou
    se é preciso hospedar uma cópia do código-fonte junto com cada release;
  - executados como programas separados (processo), e o usuário pode substituí-los trocando
    os arquivos em `tools/`;
  - o build usa codificadores que são LGPL (ex.: libmp3lame); confirmar a lista de
    bibliotecas do build distribuído e possíveis questões de patentes de codecs por país.
- [ ] **Deno 2.9.8** (MIT) distribuído em `tools/` com a licença em `tools/licencas/Deno-MIT.md`.
      O binário do Deno embute componentes de terceiros (V8 e crates Rust) com licenças
      permissivas; confirmar se o aviso do próprio Deno é suficiente.
- [ ] **yt-dlp / yt-dlp-ejs** (Unlicense; ejs também MIT/ISC): confirmar avisos.
- [x] Licença do próprio app definida: **MIT** (`LICENSE`, também em `LICENSE.txt` no pacote e
      exibida em Configurações → Sobre).
- [ ] Confirmar a compatibilidade da MIT com os componentes distribuídos (em especial o FFmpeg
      LGPL, distribuído como programa separado) e que a MIT não cobre os componentes de terceiros.
- [ ] Incluir um arquivo de avisos de terceiros (NOTICE) no pacote distribuído (hoje:
      `tools/licencas/`, com o inventário completo).

## 4. Privacidade (LGPD e afins)

- [ ] Confirmar que nenhum dado pessoal sai da máquina do usuário (sem backend, sem telemetria).
- [ ] Revisar o conteúdo dos logs locais: sanitizados, mas contêm IDs de vídeos e títulos.
- [ ] Decidir se a pasta de logs deve ter prazo de retenção (hoje: rotação de 4 × 1 MB).

## 5. Distribuição

- [ ] Assinatura de código do executável e do instalador (reduz alertas do SmartScreen e de
      antivírus).
- [ ] Instalador (Inno Setup): revisar os textos mostrados (licença MIT do app e o aviso de uso
      responsável em `packaging/instalador_aviso.txt`). Os avisos de terceiros ficam em
      `tools/licencas/` dentro da pasta instalada; avaliar se o instalador também deve exibi-los.
      O Inno Setup tem licença própria, que permite distribuir instaladores gerados com ele.
- [ ] Canal de distribuição e de atualização (o yt-dlp precisa de atualizações frequentes).
- [ ] Repetir esta revisão a cada mudança relevante de dependências ou de termos.
