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
- [ ] Avaliar a jurisdição de distribuição e a necessidade de termos de uso/licença do próprio
      app (EULA) e de política de privacidade.
- [ ] Avaliar uso do nome e da marca “YouTube” no nome do produto (o app hoje aceita outros sites).

## 2. O que o app faz e não faz (para a análise)

| Tema | Comportamento implementado |
|---|---|
| DRM / paywall / anti-cópia | Não há bypass. Conteúdo com DRM é recusado com mensagem. |
| Restrições de idade/região/conta | Não são contornadas. Conteúdo que exige login só é acessado com cookies **da própria conta do usuário**, mediante consentimento explícito, e só quando necessário. |
| Senha | Nunca é solicitada nem armazenada. |
| Cookies | Somente a referência (navegador/perfil ou caminho) é salva; o conteúdo não vai para configurações, logs nem relatórios. O arquivo do usuário nunca é modificado. |
| Telemetria / servidores próprios | Não há. Nenhum dado é enviado a servidores do app (RNF-005). |
| Lives | Recusadas. |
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
- [ ] **FFmpeg** e **runtime JS** (Deno/Node): **não** são distribuídos; o usuário instala.
      Se no futuro forem empacotados, revisar a licença do build (builds “full” costumam ser
      GPL-3.0).
- [ ] **yt-dlp / yt-dlp-ejs** (Unlicense; ejs também MIT/ISC): confirmar avisos.
- [ ] Incluir um arquivo de avisos de terceiros (NOTICE) no pacote distribuído.

## 4. Privacidade (LGPD e afins)

- [ ] Confirmar que nenhum dado pessoal sai da máquina do usuário (sem backend, sem telemetria).
- [ ] Revisar o conteúdo dos logs locais: sanitizados, mas contêm IDs de vídeos e títulos.
- [ ] Decidir se a pasta de logs deve ter prazo de retenção (hoje: rotação de 4 × 1 MB).

## 5. Distribuição

- [ ] Assinatura de código do executável (reduz alertas do SmartScreen e de antivírus).
- [ ] Canal de distribuição e de atualização (o yt-dlp precisa de atualizações frequentes).
- [ ] Repetir esta revisão a cada mudança relevante de dependências ou de termos.
