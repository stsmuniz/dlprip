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


# Cor de destaque = vermelho do logo. Cinzas neutros (sem tom azulado) nos dois temas.
BRAND_RED = "#FC0000"

DARK = Palette(
    name="dark", background="#121212", surface="#1E1E1E", surface_high="#292929",
    text="#EDEDED", muted="#A3A3A3", accent=BRAND_RED, on_accent="#FFFFFF",
    success="#2BAE84", error="#FF7A7A", warning="#E0A84C", outline="#333333",
)

LIGHT = Palette(
    name="light", background="#F5F5F5", surface="#FFFFFF", surface_high="#EBEBEB",
    text="#121212", muted="#5E5E5E", accent=BRAND_RED, on_accent="#FFFFFF",
    success="#1E8E6A", error="#B3261E", warning="#A86B12", outline="#D4D4D4",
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
