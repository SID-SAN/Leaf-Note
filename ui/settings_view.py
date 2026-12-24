from dataclasses import dataclass
from paths import IS_MOBILE
import flet as ft

from settings import (
    COLOR_THEMES,
    EDITOR_FONT_SIZE,
    FONT_FAMILIES,
    LINE_HEIGHT,
    READING_WIDTH,
    TITLE_FONT_SIZE,
    font_args,
)


@dataclass
class SettingsView:
    container: ft.Container
    theme_group: ft.RadioGroup
    swatches: dict[str, ft.Container]
    font_group: ft.RadioGroup
    editor_size_slider: ft.Slider
    title_size_slider: ft.Slider
    line_height_slider: ft.Slider
    reading_width_slider: ft.Slider
    reading_width_label: ft.Text
    folder_label: ft.Text
    notice_label: ft.Text
    reset_folder_button: ft.OutlinedButton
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

    def show_preview(self, s) -> None:
        """Refresh the preview box and the reading-width caption from a Settings object."""
        args = font_args(s.font_family)
        self.preview_title.size = s.title_font_size
        self.preview_title.style = ft.TextStyle(**args)
        self.preview_body.size = s.editor_font_size
        self.preview_body.style = ft.TextStyle(height=s.line_height, **args)
        self.reading_width_label.value = (
            "Reading width: Full window"
            if s.reading_width == 0
            else f"Reading width: {s.reading_width} px"
        )

    def set_typography(self, s) -> None:
        """Move every typography control to these settings (used by Reset)."""
        self.title_size_slider.value = s.title_font_size
        self.editor_size_slider.value = s.editor_font_size
        self.line_height_slider.value = s.line_height
        self.reading_width_slider.value = s.reading_width
        self.font_group.value = s.font_family
        self.show_preview(s)

    def show_storage(
        self,
        folder: str,
        is_default: bool,
        notice: str | None,
        can_reset: bool,
        backups: int,
        engine: str = "",
    ) -> None:
        kind = "default location" if is_default else "custom location"
        stored = f"\nStored as: {engine}" if engine else ""
        self.folder_label.value = f"{folder}\n({kind}){stored}\nBackups: {backups} saved"
        self.notice_label.value = notice or ""
        self.notice_label.visible = bool(notice)
        self.reset_folder_button.visible = can_reset and not IS_MOBILE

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
    on_font_family,
    on_typography_change,
    on_typography_commit,
    on_reset_typography,
    on_open_folder,
    on_change_folder,
    on_reset_folder,
    on_open_backups,
    on_export,
    on_import,
    on_auto_title, on_confirm_delete, on_start_in_preview,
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

    font_group = ft.RadioGroup(
        value=settings.font_family,
        on_change=on_font_family,
        content=ft.Column(
            controls=[
                ft.Radio(value=key, label=label)
                for key, (label, _family, _fallback) in FONT_FAMILIES.items()
            ]
        ),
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
    reading_width_slider = _slider(
        READING_WIDTH, settings.reading_width, 24, 0,  # steps of 50 px
        on_typography_change, on_typography_commit,
    )
    reading_width_label = ft.Text()

    preview_title = ft.Text("Grocery list")
    preview_body = ft.Text("Milk, eggs, bread.\nThe quick brown fox jumps over the lazy dog.")
    preview = ft.Container(
        padding=16,
        border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
        border_radius=8,
        content=ft.Column(spacing=8, controls=[preview_title, preview_body]),
    )

    folder_label = ft.Text()
    notice_label = ft.Text(color=ft.Colors.ERROR, visible=False)
    reset_folder_button = ft.OutlinedButton(
        content="Use default folder", on_click=on_reset_folder, visible=False
    )

    view = SettingsView(
        container=None,  # type: ignore[arg-type]
        theme_group=theme_group,
        swatches=swatches,
        font_group=font_group,
        editor_size_slider=editor_size_slider,
        title_size_slider=title_size_slider,
        line_height_slider=line_height_slider,
        reading_width_slider=reading_width_slider,
        reading_width_label=reading_width_label,
        folder_label=folder_label,
        notice_label=notice_label,
        reset_folder_button=reset_folder_button,
        preview_title=preview_title,
        preview_body=preview_body,
    )
    view.select_color(settings.color_theme)
    view.show_preview(settings)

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
                    ft.Text("Font"),
                    font_group,
                    ft.Text("Editor font size"),
                    editor_size_slider,
                    ft.Text("Title font size"),
                    title_size_slider,
                    ft.Text("Line height"),
                    line_height_slider,
                    reading_width_label,
                    reading_width_slider,
                    preview,
                    ft.OutlinedButton(content="Reset to defaults", on_click=on_reset_typography),
                ),
                ft.Switch(
                    label="Fill empty titles from the first line",
                    value=settings.auto_title,
                    on_change=on_auto_title,
                ),
                ft.Switch(
                    label="Ask before deleting a note (otherwise Undo is offered)",
                    value=settings.confirm_before_delete,
                    on_change=on_confirm_delete,
                ),
                ft.Switch(
                    label="Open notes in Preview (rendered Markdown)",
                    value=settings.start_in_preview,
                    on_change=on_start_in_preview,
                ),
                _section(
                    "Data",
                    ft.Text("Notes folder"),
                    folder_label,
                    notice_label,
                    ft.Row(
                        wrap=True,
                        spacing=8,
                        run_spacing=8,
                        controls=[
                            ft.OutlinedButton(
                                content="Change folder…",
                                on_click=on_change_folder,
                                visible=not IS_MOBILE,
                            ),
                            reset_folder_button,
                            ft.OutlinedButton(
                                content="Open folder",
                                on_click=on_open_folder,
                                visible=not IS_MOBILE,
                            ),
                            ft.OutlinedButton(
                                content="Open backups folder",
                                on_click=on_open_backups,
                                visible=not IS_MOBILE,
                            ),
                            ft.OutlinedButton(
                                content="Export…",
                                on_click=on_export,
                                visible=not IS_MOBILE,
                            ),
                            ft.OutlinedButton(
                                content="Import…",
                                on_click=on_import,
                                visible=not IS_MOBILE,
                            ),
                        ],
                    ),
                ),
            ],
        ),
    )
    return view