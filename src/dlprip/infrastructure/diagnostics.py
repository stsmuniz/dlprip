"""Diagnóstico de dependências externas (RF-022)."""

import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from datetime import date
from dataclasses import dataclass, field
from importlib import metadata
from pathlib import Path

from dlprip.config.defaults import bundled_tools_dir

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# (nome, executável, args, regex de versão, versão mínima) — espelha os mínimos do yt-dlp.
JS_RUNTIMES: tuple[tuple[str, str, list[str], str, tuple[int, ...]], ...] = (
    ("deno", "deno", ["--version"], r"^deno (\S+)", (2, 3, 0)),
    ("node", "node", ["--version"], r"^v(\S+)", (22, 0, 0)),
    ("bun", "bun", ["--version"], r"^(\S+)", (1, 2, 11)),
)


YTDLP_MAX_AGE_DAYS = 90


@dataclass(frozen=True, slots=True)
class DependencyStatus:
    name: str
    available: bool
    required: bool
    version: str | None = None
    path: str | None = None
    detail: str = ""
    warning: bool = False  # disponível, mas merece atenção (ex.: versão antiga)


def ytdlp_age_days(version: str, today: date | None = None) -> int | None:
    """Versões do yt-dlp são datas (AAAA.MM.DD[.n]); devolve a idade em dias."""
    m = re.match(r"^(\d{4})\.(\d{2})\.(\d{2})", version or "")
    if not m:
        return None
    try:
        released = date(int(m[1]), int(m[2]), int(m[3]))
    except ValueError:
        return None
    return ((today or date.today()) - released).days


@dataclass(frozen=True, slots=True)
class DependencyReport:
    items: list[DependencyStatus] = field(default_factory=list)
    js_runtime: str | None = None

    @property
    def ok(self) -> bool:
        return all(i.available for i in self.items if i.required)

    def get(self, name: str) -> DependencyStatus | None:
        return next((i for i in self.items if i.name == name), None)


def which_with_fresh_path(name: str) -> str | None:
    """shutil.which com fallback no PATH atual do registro do Windows.

    Um processo iniciado antes de instalar FFmpeg (ex.: via winget) herda um PATH antigo.
    """
    found = shutil.which(name)
    if found or sys.platform != "win32":
        return found
    import winreg

    parts: list[str] = []
    for root, key in (
        (winreg.HKEY_CURRENT_USER, "Environment"),
        (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
    ):
        try:
            with winreg.OpenKey(root, key) as handle:
                value, _ = winreg.QueryValueEx(handle, "Path")
        except OSError:
            continue
        parts.append(os.path.expandvars(value))
    return shutil.which(name, path=os.pathsep.join(parts)) if parts else None


def find_tool(name: str) -> str | None:
    """Prefere a cópia incluída no app; sem ela, procura no PATH (inclusive o do registro)."""
    folder = bundled_tools_dir()
    if folder is not None:
        for candidate in (folder / f"{name}.exe", folder / name):
            if candidate.is_file():
                return str(candidate)
    return which_with_fresh_path(name)


def is_bundled(path: str | None) -> bool:
    folder = bundled_tools_dir()
    if not path or folder is None:
        return False
    try:
        return Path(path).resolve().is_relative_to(folder.resolve())
    except OSError:
        return False


BUNDLED_DETAIL = "incluído no app"


def _version_tuple(version: str) -> tuple[int, ...]:
    return tuple(int(p) for p in re.findall(r"\d+", version)[:3])


class DependencyDiagnostics:
    def __init__(
        self,
        which: Callable[[str], str | None] = find_tool,
        run_version: Callable[[str, list[str]], str | None] | None = None,
        package_version: Callable[[str], str | None] | None = None,
        today: date | None = None,
    ):
        self._today = today
        self._which = which
        self._run = run_version or self._default_run
        self._pkg = package_version or self._default_pkg

    @staticmethod
    def _default_run(path: str, args: list[str]) -> str | None:
        try:
            out = subprocess.run(
                [path, *args], capture_output=True, text=True, timeout=10,
                creationflags=_NO_WINDOW, encoding="utf-8", errors="replace",
            )
        except (OSError, subprocess.SubprocessError):
            return None
        return (out.stdout or out.stderr).strip() or None

    @staticmethod
    def _default_pkg(name: str) -> str | None:
        try:
            return metadata.version(name)
        except metadata.PackageNotFoundError:
            return None

    def _package(self, name: str, required: bool, hint: str) -> DependencyStatus:
        version = self._pkg(name)
        return DependencyStatus(
            name=name, available=version is not None, required=required,
            version=version, detail="" if version else hint,
        )

    def _ytdlp(self) -> DependencyStatus:
        status = self._package("yt-dlp", True, "Instale o pacote yt-dlp.")
        age = ytdlp_age_days(status.version or "", self._today)
        if status.available and age is not None and age > YTDLP_MAX_AGE_DAYS:
            return DependencyStatus(
                name=status.name, available=True, required=True, version=status.version,
                warning=True,
                detail=(f"Versão com {age} dias. Os sites mudam com frequência; se consultas "
                        "falharem, atualize o yt-dlp (veja Solução de problemas)."),
            )
        return status

    def _binary(self, name: str, regex: str, hint: str) -> DependencyStatus:
        path = self._which(name)
        if not path:
            return DependencyStatus(name=name, available=False, required=True, detail=hint)
        out = self._run(path, ["-version"])
        match = re.search(regex, out or "", re.M)
        if not match:
            return DependencyStatus(
                name=name, available=False, required=True, path=path,
                detail="Executável encontrado, mas não respondeu ao -version.",
            )
        return DependencyStatus(name=name, available=True, required=True,
                                version=match.group(1), path=path,
                                detail=BUNDLED_DETAIL if is_bundled(path) else "")

    def _js_runtime(self) -> tuple[DependencyStatus, str | None]:
        found: list[str] = []
        for name, exe, args, regex, minimum in JS_RUNTIMES:
            path = self._which(exe)
            if not path:
                continue
            match = re.search(regex, self._run(path, args) or "", re.M)
            if not match:
                continue
            version = match.group(1)
            if _version_tuple(version) >= minimum:
                return DependencyStatus(
                    name="runtime JS", available=True, required=True,
                    version=f"{name} {version}", path=path,
                    detail=BUNDLED_DETAIL if is_bundled(path) else "",
                ), name
            found.append(f"{name} {version} (mínimo {'.'.join(map(str, minimum))})")
        detail = (
            "Versão não suportada: " + ", ".join(found) if found
            else ("O Deno incluído no app não foi encontrado. Reinstale o app ou instale Deno, "
                  "Node.js 22+ ou Bun (necessário para extração do YouTube).")
        )
        return DependencyStatus(name="runtime JS", available=False, required=True, detail=detail), None

    def inspect(self) -> DependencyReport:
        js_status, js_name = self._js_runtime()
        items = [
            DependencyStatus(name="Python", available=True, required=True,
                             version=sys.version.split()[0], path=sys.executable),
            self._ytdlp(),
            self._package("yt-dlp-ejs", True, "Instale yt-dlp[default] para obter o yt-dlp-ejs."),
            js_status,
            self._binary("ffmpeg", r"^ffmpeg version (\S+)",
                         "FFmpeg não encontrado (nem incluído no app, nem no PATH). "
                         "Necessário para converter o áudio; reinstale o app."),
            self._binary("ffprobe", r"^ffprobe version (\S+)",
                         "ffprobe não encontrado (nem incluído no app, nem no PATH). "
                         "Necessário para validar o arquivo final; reinstale o app."),
            self._package("flet", True, "Instale o pacote flet."),
            self._package("flet-video", False, "Sem flet-video o preview abre no navegador."),
        ]
        return DependencyReport(items=items, js_runtime=js_name)


def format_report(report: DependencyReport) -> str:
    lines = []
    for i in report.items:
        mark = "OK " if i.available else ("FALTA" if i.required else "opc.")
        lines.append(f"[{mark:5}] {i.name:<11} {i.version or '-':<22} {i.detail}")
    lines.append("")
    lines.append("Tudo pronto." if report.ok else "Há dependências obrigatórias ausentes.")
    return "\n".join(lines)


def main() -> None:
    report = DependencyDiagnostics().inspect()
    print(format_report(report))
    sys.exit(0 if report.ok else 1)


if __name__ == "__main__":
    main()
