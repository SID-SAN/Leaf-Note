import threading

import flet as ft

from models import Note
from storage import load_notes, load_settings, save_notes, save_settings

SAVE_DELAY = 0.5  # seconds of silence before autosave
NARROW_BREAKPOINT = 700  # px; below this we show one pane at a time

class LeafNoteApp:
    def __init__(self, page: ft.Page):
        self.page = page
        self.notes: list[Note] = load_notes()
        self.current: Note | None = None
        self.query = ""
        self.narrow: bool | None = None  # set by apply_layout
        self.show_editor = False         # only matters in narrow mode
        page.on_resize = self.on_resize
        self.settings = load_settings()
        page.theme_mode = (
            ft.ThemeMode.DARK if self.settings.get("theme") == "dark" else ft.ThemeMode.LIGHT
        )

        self._save_timer: threading.Timer | None = None
        self._save_lock = threading.Lock()
        self._dirty = False

        # Intercept window close so pending changes are flushed first.
        page.window.prevent_close = True
        page.window.on_event = self.on_window_event

        self._build_ui()
        self.refresh_list()
        if self.notes:
            self.select_note(self._ordered()[0])
        else:
            self.show_empty()
        self.apply_layout()

    # ---------- UI ----------
    def _build_ui(self):
        self.search = ft.TextField(
            hint_text="Search notes",
            prefix_icon=ft.Icons.SEARCH,
            dense=True,
            on_change=self.on_search_change,
        )
        self.new_button = ft.Button("New note", icon=ft.Icons.ADD, on_click=self.new_note)
        self.notes_list = ft.ListView(expand=True, spacing=4)

        self.theme_button = ft.IconButton(on_click=self.toggle_theme)
        self._sync_theme_icon()
        
        self.sidebar = ft.Container(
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
                            self.theme_button,
                        ]
                    ),                    
                    self.search,
                    self.new_button,
                    self.notes_list,
                ],
            ),
        )

        self.title_field = ft.TextField(
            hint_text="Title",
            text_size=24,
            border=ft.NoInputBorder(),
            on_change=self.on_title_change,
            expand=True
        )
        self.body_field = ft.TextField(
            hint_text="Start writing...",
            multiline=True,
            expand=True,
            border=ft.NoInputBorder(),
            on_change=self.on_body_change,
        )
        self.delete_button = ft.IconButton(
            icon=ft.Icons.DELETE_OUTLINE,
            tooltip="Delete note",
            on_click=self.confirm_delete,
        )
        self.back_button = ft.IconButton(
            icon=ft.Icons.ARROW_BACK,
            tooltip="Back to notes",
            visible=False,
            on_click=self.go_back,
        )
        self.divider = ft.VerticalDivider(width=1)

        self.editor = ft.Container(
            expand=True,
            padding=24,
            content=ft.Column(
                expand=True,
                controls=[
                    ft.Row(controls=[self.back_button, self.title_field, self.delete_button]),
                    self.body_field,
                ],
            ),
        )

        self.page.add(
            ft.Row(
                expand=True,
                spacing=0,
                controls=[self.sidebar, self.divider, self.editor],
            )
        )

    def _note_tile(self, note: Note) -> ft.ListTile:
        text = note.content.strip()
        preview = text.splitlines()[0] if text else "Empty note"
        is_current = self.current is not None and note.id == self.current.id
        return ft.ListTile(
            title=ft.Text(note.title or "Untitled", max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
            subtitle=ft.Text(preview, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
            selected=is_current,
            dense=True,
            on_click=lambda e, n=note: self.open_note(n),
        )

    # ---------- saving ----------
    def schedule_save(self):
        """Mark data dirty and (re)start the debounce timer."""
        self._dirty = True
        if self._save_timer is not None:
            self._save_timer.cancel()
        self._save_timer = threading.Timer(SAVE_DELAY, self.flush)
        self._save_timer.daemon = True
        self._save_timer.start()

    def flush(self):
        """Write to disk now if there are unsaved changes."""
        timer = self._save_timer
        if timer is not None:
            timer.cancel()
        with self._save_lock:
            if not self._dirty:
                return
            self._dirty = False
            save_notes(list(self.notes))

    def save_now(self):
        self._dirty = True
        self.flush()

    # ---------- state ----------
    def _ordered(self) -> list[Note]:
        return sorted(self.notes, key=lambda n: n.updated_at, reverse=True)

    def _visible(self) -> list[Note]:
        q = self.query.strip().lower()
        notes = self._ordered()
        if not q:
            return notes
        return [n for n in notes if q in n.title.lower() or q in n.content.lower()]

    def refresh_list(self):
        visible = self._visible()
        if visible:
            self.notes_list.controls = [self._note_tile(n) for n in visible]
        else:
            msg = "No matching notes" if self.query.strip() else "No notes yet"
            self.notes_list.controls = [ft.Text(msg, italic=True)]
        self.notes_list.update()

    def show_empty(self):
        self.current = None
        self.title_field.value = ""
        self.body_field.value = ""
        self.title_field.disabled = True
        self.body_field.disabled = True
        self.delete_button.disabled = True
        self.page.update()

    def select_note(self, note: Note):
        self.flush()  # don't leave edits to the previous note unsaved
        self.current = note
        self.title_field.value = note.title
        self.body_field.value = note.content
        self.title_field.disabled = False
        self.body_field.disabled = False
        self.delete_button.disabled = False
        self.refresh_list()
        self.page.update()

    # ---------- handlers ----------
    def _sync_theme_icon(self):
        dark = self.page.theme_mode == ft.ThemeMode.DARK
        self.theme_button.icon = (
            ft.Icons.LIGHT_MODE_OUTLINED if dark else ft.Icons.DARK_MODE_OUTLINED
        )
        self.theme_button.tooltip = "Switch to light mode" if dark else "Switch to dark mode"

    def toggle_theme(self, e=None):
        dark = self.page.theme_mode != ft.ThemeMode.DARK
        self.page.theme_mode = ft.ThemeMode.DARK if dark else ft.ThemeMode.LIGHT
        self.settings["theme"] = "dark" if dark else "light"
        save_settings(self.settings)
        self._sync_theme_icon()
        self.page.update()

    def on_search_change(self, e):
        self.query = e.control.value or ""
        self.refresh_list()

    def new_note(self, e=None):
        self.search.value = ""
        self.query = ""
        note = Note()
        self.notes.append(note)
        self.save_now()
        self.select_note(note)
        self.show_editor = True
        self.apply_layout()

    def confirm_delete(self, e=None):
        if self.current is None:
            return
        note = self.current  # the note this dialog is about
        name = note.title or "Untitled"

        def cancel(_):
            self.page.pop_dialog()

        def confirm(_):
            self.page.pop_dialog()
            self.delete_note(note)

        self.page.show_dialog(
            ft.AlertDialog(
                modal=True,
                title=ft.Text("Delete note?"),
                content=ft.Text(f'"{name}" will be permanently deleted.'),
                actions=[
                    ft.TextButton(content="Cancel", on_click=cancel),
                    ft.TextButton(content="Delete", on_click=confirm),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            )
        )

    def delete_note(self, note: Note):
        self.notes = [n for n in self.notes if n.id != note.id]
        self.save_now()
        if self.current is not None and self.current.id == note.id:
            self.current = None
            remaining = self._ordered()
            if remaining:
                self.select_note(remaining[0])
            else:
                self.refresh_list()
                self.show_empty()
            self.show_editor = False
            self.apply_layout()
        else:
            self.refresh_list()

    def on_title_change(self, e):
        if self.current is None:
            return
        self.current.title = e.control.value
        self._touch()

    def on_body_change(self, e):
        if self.current is None:
            return
        self.current.content = e.control.value
        self._touch()

    def _touch(self):
        self.current.touch()
        self.schedule_save()
        self.refresh_list()

    def _width(self) -> float:
        return self.page.width or self.page.window.width or 1000

    def apply_layout(self):
        self.narrow = self._width() < NARROW_BREAKPOINT
        if self.narrow:
            self.back_button.visible = True
            self.divider.visible = False
            self.sidebar.expand = True
            self.sidebar.width = None
            self.sidebar.visible = not self.show_editor
            self.editor.visible = self.show_editor
        else:
            self.back_button.visible = False
            self.divider.visible = True
            self.sidebar.expand = False
            self.sidebar.width = 300
            self.sidebar.visible = True
            self.editor.visible = True
        self.page.update()

    def on_resize(self, e: ft.PageResizeEvent):
        if (e.width < NARROW_BREAKPOINT) != self.narrow:
            self.apply_layout()

    def open_note(self, note: Note):
        self.select_note(note)
        self.show_editor = True
        self.apply_layout()

    def go_back(self, e=None):
        self.show_editor = False
        self.apply_layout()

    async def on_window_event(self, e: ft.WindowEvent):
        if e.type == ft.WindowEventType.CLOSE:
            self.flush()
            await self.page.window.destroy()


def main(page: ft.Page):
    page.title = "Leaf Note"
    page.padding = 0

    page.window.width = 1000
    page.window.height = 700
    page.window.min_width = 360
    page.window.min_height = 500

    LeafNoteApp(page)


ft.run(main)