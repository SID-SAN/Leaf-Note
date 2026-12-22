from dataclasses import dataclass

import flet as ft


@dataclass
class Editor:
    container: ft.Container
    title_field: ft.TextField
    body_field: ft.TextField
    back_button: ft.IconButton
    delete_button: ft.IconButton
    pin_button: ft.IconButton
    reading_box: ft.Container
    status_label: ft.Text
    preview_button: ft.IconButton
    preview_box: ft.Column
    preview_md: ft.Markdown
    archive_button: ft.IconButton | None = None
    tag_row: ft.Row | None = None
    tag_field: ft.TextField | None = None


def build_editor(on_title_change, on_body_change, on_back, on_delete, on_pin, on_preview,
                 on_archive=None, on_tag_add=None) -> Editor:
    title_field = ft.TextField(
        hint_text="Title",
        border=ft.NoInputBorder(),
        expand=True,
        on_change=on_title_change,
    )
    body_field = ft.TextField(
        hint_text="Start writing...",
        multiline=True,
        expand=True,
        border=ft.NoInputBorder(),
        on_change=on_body_change,
    )
    back_button = ft.IconButton(
        icon=ft.Icons.ARROW_BACK,
        tooltip="Back to notes",
        visible=False,
        on_click=on_back,
    )
    pin_button = ft.IconButton(
        icon=ft.Icons.PUSH_PIN_OUTLINED,
        tooltip="Pin note",
        on_click=on_pin,
    )
    archive_button = ft.IconButton(
        icon=ft.Icons.ARCHIVE_OUTLINED,
        tooltip="Archive note",
        on_click=on_archive,
    )
    tag_field = ft.TextField(
        hint_text="Add tag",
        prefix=ft.Text("#"),
        dense=True,
        width=150,
        text_size=13,
        on_submit=on_tag_add,
    )
    tag_row = ft.Row(wrap=True, spacing=6, run_spacing=4, controls=[tag_field])
    delete_button = ft.IconButton(
        icon=ft.Icons.DELETE_OUTLINE,
        tooltip="Delete note",
        on_click=on_delete,
    )

    preview_button = ft.IconButton(
        icon=ft.Icons.VISIBILITY_OUTLINED,
        tooltip="Preview (Ctrl+E)",
        on_click=on_preview,
    )
    preview_md = ft.Markdown(
        value="",
        selectable=True,
        auto_follow_links=True,
        extension_set=ft.MarkdownExtensionSet.GITHUB_FLAVORED,
    )
    preview_box = ft.Column(
        expand=True,
        scroll=ft.ScrollMode.AUTO,
        visible=False,
        controls=[preview_md],
    )

    status_label = ft.Text(
        "",
        size=12,
        color=ft.Colors.ON_SURFACE_VARIANT,
    )
    # The app sets this box's max_width from the reading-width setting.
    reading_box = ft.Container(
        expand=True,
        content=ft.Column(
            expand=True,
            controls=[
                ft.Row(controls=[back_button, title_field, preview_button, archive_button, pin_button, delete_button]),
                tag_row,
                body_field,
                preview_box,
                status_label,
            ],
        ),
    )
    container = ft.Container(
        expand=True,
        padding=24,
        content=ft.Column(
            expand=True,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[reading_box],
        ),
    )
    return Editor(
        container=container,
        title_field=title_field,
        body_field=body_field,
        back_button=back_button,
        delete_button=delete_button,
        pin_button=pin_button,
        status_label=status_label,
        reading_box=reading_box, preview_button=preview_button, preview_box=preview_box, preview_md=preview_md,
        archive_button=archive_button,
        tag_row=tag_row,
        tag_field=tag_field,
    )