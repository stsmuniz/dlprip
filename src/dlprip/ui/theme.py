"""Tokens visuais centralizados (§8.1). Componentes usam apenas a Palette, nunca cores soltas."""

from dataclasses import dataclass

import flet as ft


@dataclass(frozen=True, slots=True)
class Palette:
    name: str
    background: str
    surface: str
    surface_high: str
    text: str
    muted: str
    accent: str
    on_accent: str
    success: str
    error: str
    warning: str
    outline: str


DARK = Palette(
    name="dark", background="#11151D", surface="#1B2330", surface_high="#243044",
    text="#E8EDF5", muted="#9AA7B8", accent="#4C8DFF", on_accent="#FFFFFF",
    success="#2BAE84", error="#E05D65", warning="#E0A84C", outline="#2F3B4F",
)

LIGHT = Palette(
    name="light", background="#F4F6FA", surface="#FFFFFF", surface_high="#E9EDF4",
    text="#11151D", muted="#566275", accent="#2F6FE4", on_accent="#FFFFFF",
    success="#1E8E6A", error="#C8434C", warning="#A86B12", outline="#CBD3DF",
)


def logo_src(p: Palette) -> str:
    """Logo (relativo à pasta de assets) adequado à paleta: nota branca no escuro, preta no claro."""
    return f"logo_{'light' if p.name == 'light' else 'dark'}.png"


def palette_for(theme: str, platform_brightness: ft.Brightness | None = None) -> Palette:
    """Resolve a paleta efetiva. "system" segue o brilho do SO (escuro se desconhecido)."""
    if theme == "system":
        return LIGHT if platform_brightness == ft.Brightness.LIGHT else DARK
    return LIGHT if theme == "light" else DARK


def build_theme(p: Palette) -> ft.Theme:
    return ft.Theme(
        use_material3=True,
        scaffold_bgcolor=p.background,
        color_scheme=ft.ColorScheme(
            primary=p.accent,
            on_primary=p.on_accent,
            secondary=p.accent,
            surface=p.surface,
            on_surface=p.text,
            on_surface_variant=p.muted,
            surface_container=p.surface,
            surface_container_low=p.surface,
            surface_container_high=p.surface_high,
            surface_container_highest=p.surface_high,
            error=p.error,
            outline=p.outline,
            outline_variant=p.outline,
        ),
    )


def apply_theme(page: ft.Page, p: Palette) -> None:
    """Aplica a paleta já resolvida. O modo é fixado nela porque os componentes usam
    cores explícitas da Palette; o modo "system" é tratado recalculando a paleta."""
    page.theme = build_theme(LIGHT)
    page.dark_theme = build_theme(DARK)
    page.theme_mode = ft.ThemeMode.LIGHT if p.name == "light" else ft.ThemeMode.DARK
    page.bgcolor = p.background
