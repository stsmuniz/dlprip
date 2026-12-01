"""Formatação de valores para exibição (pt-BR)."""


def _num(value: float, digits: int = 1) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def duration(seconds: int | float | None) -> str:
    if seconds is None:
        return "—"
    s = int(seconds)
    h, rem = divmod(s, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def size(num_bytes: float | None) -> str:
    if num_bytes is None:
        return "—"
    for unit in ("B", "KB", "MB", "GB"):
        if num_bytes < 1024 or unit == "GB":
            return f"{int(num_bytes)} {unit}" if unit == "B" else f"{_num(num_bytes)} {unit}"
        num_bytes /= 1024
    return "—"


def speed(bps: float | None) -> str:
    return f"{size(bps)}/s" if bps else ""


def percent(fraction: float | None) -> str:
    return f"{fraction * 100:.0f}%" if fraction is not None else ""


def views(count: int | None) -> str:
    if count is None:
        return ""
    for limit, unit in ((1e9, "bi"), (1e6, "mi"), (1e3, "mil")):
        if count >= limit:
            value = count / limit
            text = f"{value:.0f}" if value >= 10 else _num(value)
            return f"{text} {unit} visualizações"
    return f"{count} visualizaç{'ão' if count == 1 else 'ões'}"
