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
