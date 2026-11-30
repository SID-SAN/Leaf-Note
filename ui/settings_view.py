from dataclasses import dataclass

import flet as ft

from settings import COLOR_THEMES, EDITOR_FONT_SIZE, LINE_HEIGHT, TITLE_FONT_SIZE


@dataclass
class SettingsView:
    container: ft.Container
    theme_group: ft.RadioGroup
    swatches: dict[str, ft.Container]
    editor_size_slider: ft.Slider
    title_size_slider: ft.Slider
    line_height_slider: ft.Slider
    preview_title: ft.Text
    preview_body: ft.Text

    def select_color(self, key: str) -> None:
        """Show a ring and a tick on the chosen swatch."""
        for k, swatch in self.swatches.items():
            selected = k == key
            swatch.border = ft.Border.all(3, ft.Colors.ON_SURFACE) if selected else None
            swatch.content = (
                ft.Icon(ft.Icons.CHECK, color=ft.Colors.WHITE, size=20) if selected else None
            )

    def show_preview(self, title_size: int, editor_size: int, line_height: float) -> None:
        self.preview_title.size = title_size
        self.preview_body.size = editor_size
        self.preview_body.style = ft.TextStyle(height=line_height)

    def set_typography(self, title_size: int, editor_size: int, line_height: float) -> None:
        """Move the sliders and the preview to these values (used by Reset)."""
        self.title_size_slider.value = title_size
        self.editor_size_slider.value = editor_size
        self.line_height_slider.value = line_height
        self.show_preview(title_size, editor_size, line_height)


def _section(title: str, *controls: ft.Control) -> ft.Column:
    return ft.Column(
        spacing=8,
        controls=[ft.Text(title, size=16, weight=ft.FontWeight.W_600), *controls],
    )


def _slider(bounds, value, divisions, rounding, on_change, on_change_end) -> ft.Slider:
    low, high = bounds
    return ft.Slider(
        min=low,
        max=high,
        value=value,
        divisions=divisions,
        round=rounding,
        label="{value}",
        on_change=on_change,
        on_change_end=on_change_end,
    )


def build_settings_view(
    settings,
    on_close,
    on_theme_mode,
    on_color_theme,
    on_typography_change,
    on_typography_commit,
    on_reset_typography,
) -> SettingsView:
    close_button = ft.IconButton(
        icon=ft.Icons.ARROW_BACK,
        tooltip="Back",
        on_click=on_close,
    )

    theme_group = ft.RadioGroup(
        value=settings.theme_mode,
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

    editor_size_slider = _slider(
        EDITOR_FONT_SIZE, settings.editor_font_size, 16, 0,
        on_typography_change, on_typography_commit,
    )
    title_size_slider = _slider(
        TITLE_FONT_SIZE, settings.title_font_size, 24, 0,
        on_typography_change, on_typography_commit,
    )
    line_height_slider = _slider(
        LINE_HEIGHT, settings.line_height, 10, 1,
        on_typography_change, on_typography_commit,
    )

    preview_title = ft.Text("Grocery list", size=settings.title_font_size)
    preview_body = ft.Text(
        "Milk, eggs, bread.\nThe quick brown fox jumps over the lazy dog.",
        size=settings.editor_font_size,
        style=ft.TextStyle(height=settings.line_height),
    )
    preview = ft.Container(
        padding=16,
        border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
        border_radius=8,
        content=ft.Column(spacing=8, controls=[preview_title, preview_body]),
    )

    view = SettingsView(
        container=None,  # type: ignore[arg-type]
        theme_group=theme_group,
        swatches=swatches,
        editor_size_slider=editor_size_slider,
        title_size_slider=title_size_slider,
        line_height_slider=line_height_slider,
        preview_title=preview_title,
        preview_body=preview_body,
    )
    view.select_color(settings.color_theme)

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
                _section(
                    "Typography",
                    ft.Text("Editor font size"),
                    editor_size_slider,
                    ft.Text("Title font size"),
                    title_size_slider,
                    ft.Text("Line height"),
                    line_height_slider,
                    preview,
                    ft.OutlinedButton(content="Reset to defaults", on_click=on_reset_typography),
                ),
            ],
        ),
    )
    return view