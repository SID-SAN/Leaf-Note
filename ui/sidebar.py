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
    trash_button: ft.IconButton | None = None
    trash_bar: ft.Row | None = None
    trash_title: ft.Text | None = None
    empty_trash_button: ft.TextButton | None = None
    new_button: ft.Button | None = None
    archive_button: ft.IconButton | None = None
    archive_bar: ft.Row | None = None
    archive_title: ft.Text | None = None
    filter_button: ft.PopupMenuButton | None = None


def build_sidebar(on_search, on_new, on_toggle_theme, on_open_settings, on_sort, sort_options, sort_value,
                  on_trash=None, on_empty_trash=None, on_archive=None) -> Sidebar:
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
    trash_button = ft.IconButton(icon=ft.Icons.DELETE_OUTLINE, tooltip="Trash", on_click=on_trash)
    trash_title = ft.Text("Trash", weight=ft.FontWeight.W_500, expand=True)
    empty_trash_button = ft.TextButton(content="Empty trash", on_click=on_empty_trash)
    trash_bar = ft.Row(visible=False, controls=[trash_title, empty_trash_button])
    archive_button = ft.IconButton(icon=ft.Icons.ARCHIVE_OUTLINED, tooltip="Archive", on_click=on_archive)
    archive_title = ft.Text("Archive", weight=ft.FontWeight.W_500, expand=True)
    archive_bar = ft.Row(visible=False, controls=[archive_title])
    filter_button = ft.PopupMenuButton(
        icon=ft.Icons.FILTER_LIST,
        tooltip="Filter",
        items=[ft.PopupMenuItem(content="All notes", checked=True)],
    )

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
                        trash_button,
                        theme_button,
                        settings_button,
                    ]
                ),
                ft.Row(spacing=4, controls=[search, filter_button, sort_button, archive_button]),
                new_button,
                trash_bar,
                archive_bar,
                notes_list,
            ],
        ),
    )
    return Sidebar(
        container, search, notes_list, theme_button, sort_button=sort_button,
        trash_button=trash_button, trash_bar=trash_bar, trash_title=trash_title,
        empty_trash_button=empty_trash_button, new_button=new_button,
        archive_button=archive_button, archive_bar=archive_bar, archive_title=archive_title,
        filter_button=filter_button,
    )

def build_note_tile(note: Note, selected: bool, on_click, on_long_press=None, select_mode=False) -> ft.ListTile:
    lines = [t for t in (strip_markdown(ln) for ln in note.content.splitlines()) if t]
    title = note.title.strip() or derive_title(note.content) or "Untitled"
    if note.title.strip():
        preview = lines[0] if lines else "Empty note"
    else:
        # the first line is already used as the title
        preview = lines[1] if len(lines) > 1 else ("" if lines else "Empty note")
    when = relative_time(note.updated_at)
    tags = " ".join(f"#{t}" for t in note.tags[:3])
    folder = f"📁 {note.folder}" if note.folder else ""
    subtitle = " · ".join(part for part in (when, folder, tags, preview) if part)
    return ft.ListTile(
        leading=(
            ft.Icon(ft.Icons.CHECK_BOX if selected else ft.Icons.CHECK_BOX_OUTLINE_BLANK)
            if select_mode
            else ft.Icon(ft.Icons.PUSH_PIN, size=16) if note.pinned else None
        ),
        title=ft.Text(title, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
        subtitle=ft.Text(subtitle, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
        selected=selected,
        dense=True,
        on_click=lambda e, n=note: on_click(n),
        on_long_press=(lambda e, n=note: on_long_press(n)) if on_long_press else None,
    )


def build_trash_tile(note: Note, on_restore, on_delete_forever) -> ft.ListTile:
    title = note.title.strip() or derive_title(note.content) or "Untitled"
    when = relative_time(note.deleted_at)
    return ft.ListTile(
        title=ft.Text(title, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
        subtitle=ft.Text(f"Deleted {when}".strip(), max_lines=1),
        dense=True,
        trailing=ft.Row(
            tight=True,
            spacing=0,
            controls=[
                ft.IconButton(
                    icon=ft.Icons.RESTORE_FROM_TRASH,
                    icon_size=20,
                    tooltip="Restore",
                    on_click=lambda e, n=note: on_restore(n),
                ),
                ft.IconButton(
                    icon=ft.Icons.DELETE_FOREVER,
                    icon_size=20,
                    tooltip="Delete forever",
                    on_click=lambda e, n=note: on_delete_forever(n),
                ),
            ],
        ),
    )
