"""Gera docs/LICENCAS_TERCEIROS.md a partir dos pacotes instalados no ambiente (§24).

Uso: uv run python scripts/licencas.py
O inventário é um ponto de partida para a revisão legal; não é parecer jurídico.
"""

import re
from datetime import date
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "LICENCAS_TERCEIROS.md"
SELF = "dlprip"

# Binários de terceiros fora do Python (scripts/baixar_ferramentas.py prepara os incluídos).
EXTERNAL = [
    ("FFmpeg / ffprobe 9.1 (build win64-lgpl-shared do FFmpeg-Builds)", "LGPL-3.0",
     "Distribuído em `tools/` e executado como processo separado. Licença, versão e link do "
     "código-fonte em `tools/VERSOES.txt` e `tools/licencas/`."),
    ("Deno (runtime JS)", "MIT",
     "Distribuído em `tools/` e executado como processo separado pelo yt-dlp; licença em "
     "`tools/licencas/`."),
    ("libmpv / media_kit (player do flet-video)", "LGPL/GPL conforme o build incluído no cliente Flet",
     "Distribuído dentro do cliente desktop do Flet — conferir o build exato antes de publicar."),
]


def license_of(dist: metadata.Distribution) -> str:
    meta = dist.metadata
    expr = meta.get("License-Expression")
    if expr:
        return expr
    classifiers = [c.split("::")[-1].strip() for c in meta.get_all("Classifier") or []
                   if c.startswith("License ::")]
    if classifiers:
        return "; ".join(dict.fromkeys(classifiers))
    lic = (meta.get("License") or "").strip()
    if lic and len(lic) < 80 and "\n" not in lic:
        return lic
    return "VERIFICAR (não declarada nos metadados)"


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def runtime_closure() -> set[str]:
    """Pacotes alcançáveis a partir das dependências declaradas do app (com extras pedidos)."""
    from packaging.requirements import Requirement

    seen: set[str] = set()
    stack = [(SELF, frozenset())]
    while stack:
        name, extras = stack.pop()
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue
        for raw in dist.requires or []:
            req = Requirement(raw)
            envs = [{"extra": e} for e in extras] or [{"extra": ""}]
            if req.marker and not any(req.marker.evaluate(env) for env in envs):
                continue
            key = norm(req.name)
            state = (key, frozenset(req.extras))
            if key not in seen or req.extras:
                seen.add(key)
                stack.append(state)
    return seen


def main() -> None:
    runtime = runtime_closure()
    rows = []
    for dist in metadata.distributions():
        name = dist.metadata["Name"]
        key = norm(name)
        if key == SELF:
            continue
        rows.append((name, dist.version, license_of(dist), key not in runtime))
    rows.sort(key=lambda r: r[0].lower())
    flag = lambda lic: " ⚠️" if re.search(r"GPL|VERIFICAR|MPL|copyleft", lic, re.I) else ""  # noqa: E731

    lines = [
        "# Licenças de terceiros",
        "",
        f"Gerado por `scripts/licencas.py` em {date.today():%d/%m/%Y} a partir do ambiente instalado.",
        "Ponto de partida para a revisão legal (§24) — **não é parecer jurídico**. Itens marcados com",
        "⚠️ têm licença com obrigações adicionais (copyleft) ou precisam de verificação manual.",
        "",
        "O próprio DLPRIP é distribuído sob a licença MIT (arquivo `LICENSE`).",
        "",
        "## Pacotes Python distribuídos com o app",
        "",
        "| Pacote | Versão | Licença |",
        "|---|---|---|",
        *[f"| {n} | {v} | {lic}{flag(lic)} |" for n, v, lic, dev in rows if not dev],
        "",
        "## Outros pacotes do ambiente de desenvolvimento (não distribuídos)",
        "",
        "| Pacote | Versão | Licença |",
        "|---|---|---|",
        *[f"| {n} | {v} | {lic} |" for n, v, lic, dev in rows if dev],
        "",
        "## Componentes externos",
        "",
        "| Componente | Licença | Como é usado |",
        "|---|---|---|",
        *[f"| {n} | {lic} | {how} |" for n, lic, how in EXTERNAL],
        "",
    ]
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"{len(rows)} pacotes → {OUT}")


if __name__ == "__main__":
    main()
