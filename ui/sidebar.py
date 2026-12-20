from dataclasses import dataclass
from timeago import relative_time
import flet as ft
from models import Note, derive_title, strip_markdown

@dataclass
class Sidebar:
    container: ft.Container
    search: ft.TextField
    notes_list: ft.ListView
    theme_button: ft.IconButton
    sort_button: ft.PopupMenuButton


def build_sidebar(on_search, on_new, on_toggle_theme, on_open_settings, on_sort, sort_options, sort_value) -> Sidebar:
    search = ft.TextField(
        hint_text="Search notes",
        prefix_icon=ft.Icons.SEARCH,
        dense=True,
        on_change=on_search,
    )
    new_button = ft.Button("New note", icon=ft.Icons.ADD, on_click=on_new)
    notes_list = ft.ListView(expand=True, spacing=4)
    theme_button = ft.IconButton(on_click=on_toggle_theme)
    settings_button = ft.IconButton(
        icon=ft.Icons.SETTINGS_OUTLINED,
        tooltip="Settings",
        on_click=on_open_settings,
    )

    sort_button = ft.PopupMenuButton(
        icon=ft.Icons.SORT,
        tooltip="Sort notes",
        items=[
            ft.PopupMenuItem(
                content=label,
                checked=(key == sort_value),
                data=key,
                on_click=lambda e, k=key: on_sort(k),
            )
            for key, label in sort_options.items()
        ],
    )
    search.expand = True

    container = ft.Container(
        width=300,
        padding=16,
        bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
        content=ft.Column(
            expand=True,
            spacing=12,
            controls=[
                ft.Row(
                    controls=[
                        ft.Text("Leaf Note", size=22, weight=ft.FontWeight.BOLD, expand=True),
                        theme_button,
                        settings_button,
                    ]
                ),
                ft.Row(spacing=4, controls=[search, sort_button]),
                new_button,
                notes_list,
            ],
        ),
    )
    return Sidebar(container, search, notes_list, theme_button, sort_button=sort_button)

def build_note_tile(note: Note, selected: bool, on_click) -> ft.ListTile:
    lines = [t for t in (strip_markdown(ln) for ln in note.content.splitlines()) if t]
    title = note.title.strip() or derive_title(note.content) or "Untitled"
    if note.title.strip():
        preview = lines[0] if lines else "Empty note"
    else:
        # the first line is already used as the title
        preview = lines[1] if len(lines) > 1 else ("" if lines else "Empty note")
    when = relative_time(note.updated_at)
    subtitle = " · ".join(part for part in (when, preview) if part)
    return ft.ListTile(
        leading=ft.Icon(ft.Icons.PUSH_PIN, size=16) if note.pinned else None,
        title=ft.Text(title, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
        subtitle=ft.Text(subtitle, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
        selected=selected,
        dense=True,
        on_click=lambda e, n=note: on_click(n),
    )
