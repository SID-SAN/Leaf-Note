from dataclasses import dataclass

import flet as ft


@dataclass
class SettingsView:
    container: ft.Container
    theme_group: ft.RadioGroup


def _section(title: str, *controls: ft.Control) -> ft.Column:
    return ft.Column(
        spacing=8,
        controls=[ft.Text(title, size=16, weight=ft.FontWeight.W_600), *controls],
    )


def build_settings_view(theme_mode: str, on_close, on_theme_mode) -> SettingsView:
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

    container = ft.Container(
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
                _section("Appearance", ft.Text("Theme mode"), theme_group),
            ],
        ),
    )
    return SettingsView(container, theme_group)