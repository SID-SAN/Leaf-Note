from dataclasses import dataclass

import flet as ft

from settings import COLOR_THEMES


@dataclass
class SettingsView:
    container: ft.Container
    theme_group: ft.RadioGroup
    swatches: dict[str, ft.Container]

    def select_color(self, key: str) -> None:
        """Show a ring and a tick on the chosen swatch."""
        for k, swatch in self.swatches.items():
            selected = k == key
            swatch.border = ft.Border.all(3, ft.Colors.ON_SURFACE) if selected else None
            swatch.content = (
                ft.Icon(ft.Icons.CHECK, color=ft.Colors.WHITE, size=20) if selected else None
            )


def _section(title: str, *controls: ft.Control) -> ft.Column:
    return ft.Column(
        spacing=8,
        controls=[ft.Text(title, size=16, weight=ft.FontWeight.W_600), *controls],
    )


def build_settings_view(
    theme_mode: str,
    color_theme: str,
    on_close,
    on_theme_mode,
    on_color_theme,
) -> SettingsView:
    close_button = ft.IconButton(
        icon=ft.Icons.ARROW_BACK,
        tooltip="Back",
        on_click=on_close,
    )

    theme_group = ft.RadioGroup(
        value=theme_mode,
        on_change=on_theme_mode,
        content=ft.Column(
            controls=[
                ft.Radio(value="light", label="Light"),
                ft.Radio(value="dark", label="Dark"),
                ft.Radio(value="system", label="System default"),
            ]
        ),
    )

    swatches: dict[str, ft.Container] = {}
    for key, (name, seed) in COLOR_THEMES.items():
        swatches[key] = ft.Container(
            width=44,
            height=44,
            border_radius=22,
            bgcolor=seed,
            alignment=ft.Alignment.CENTER,
            tooltip=name,
            on_click=lambda e, k=key: on_color_theme(k),
        )

    view = SettingsView(container=None, theme_group=theme_group, swatches=swatches)  # type: ignore[arg-type]
    view.select_color(color_theme)

    view.container = ft.Container(
        expand=True,
        padding=24,
        visible=False,
        content=ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=24,
            controls=[
                ft.Row(
                    controls=[
                        close_button,
                        ft.Text("Settings", size=24, weight=ft.FontWeight.BOLD),
                    ]
                ),
                _section(
                    "Appearance",
                    ft.Text("Theme mode"),
                    theme_group,
                    ft.Text("Colour theme"),
                    ft.Row(controls=list(swatches.values()), wrap=True, spacing=12, run_spacing=12),
                ),
            ],
        ),
    )
    return view