import flet as ft


def build_sidebar() -> ft.Container:
    search = ft.TextField(
        hint_text="Search notes",
        prefix_icon=ft.Icons.SEARCH,
        dense=True,
    )
    new_note = ft.Button("New note", icon=ft.Icons.ADD)
    notes_list = ft.ListView(
        expand=True,
        spacing=4,
        controls=[ft.Text("Notes will appear here")],
    )
    return ft.Container(
        width=300,
        padding=16,
        bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
        content=ft.Column(
            expand=True,
            spacing=12,
            controls=[
                ft.Text("Leaf Note", size=22, weight=ft.FontWeight.BOLD),
                search,
                new_note,
                notes_list,
            ],
        ),
    )


def build_editor() -> ft.Container:
    title = ft.TextField(
        hint_text="Title",
        text_size=24,
        border=ft.NoInputBorder(),
    )
    body = ft.TextField(
        hint_text="Start writing...",
        multiline=True,
        expand=True,
        border=ft.NoInputBorder(),
    )
    return ft.Container(
        expand=True,
        padding=24,
        content=ft.Column(expand=True, controls=[title, body]),
    )


def main(page: ft.Page):
    page.title = "Leaf Note"
    page.theme_mode = ft.ThemeMode.SYSTEM
    page.padding = 0

    page.window.width = 1000
    page.window.height = 700
    page.window.min_width = 700
    page.window.min_height = 500

    page.add(
        ft.Row(
            expand=True,
            spacing=0,
            controls=[build_sidebar(), ft.VerticalDivider(width=1), build_editor()],
        )
    )


ft.run(main)