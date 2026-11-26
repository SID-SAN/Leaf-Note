from dataclasses import dataclass

import flet as ft


@dataclass
class SettingsView:
    container: ft.Container


def build_settings_view(on_close) -> SettingsView:
    close_button = ft.IconButton(
        icon=ft.Icons.ARROW_BACK,
        tooltip="Back",
        on_click=on_close,
    )
    container = ft.Container(
        expand=True,
        padding=24,
        visible=False,
        content=ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            controls=[
                ft.Row(
                    controls=[
                        close_button,
                        ft.Text("Settings", size=24, weight=ft.FontWeight.BOLD),
                    ]
                ),
                ft.Text("Nothing to configure yet.", italic=True),
            ],
        ),
    )
    return SettingsView(container)