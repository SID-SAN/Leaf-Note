import flet as ft

from models import Note
from storage import load_notes, save_notes


class LeafNoteApp:
    def __init__(self, page: ft.Page):
        self.page = page
        self.notes: list[Note] = load_notes()
        self.current: Note | None = None

        self._build_ui()
        self.refresh_list()
        if self.notes:
            self.select_note(self._ordered()[0])
        else:
            self.show_empty()

    # ---------- UI ----------
    def _build_ui(self):
        self.search = ft.TextField(
            hint_text="Search notes",
            prefix_icon=ft.Icons.SEARCH,
            dense=True,
        )  # wired up in a later commit
        self.new_button = ft.Button("New note", icon=ft.Icons.ADD, on_click=self.new_note)
        self.notes_list = ft.ListView(expand=True, spacing=4)

        sidebar = ft.Container(
            width=300,
            padding=16,
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
            content=ft.Column(
                expand=True,
                spacing=12,
                controls=[
                    ft.Text("Leaf Note", size=22, weight=ft.FontWeight.BOLD),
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
        )
        self.body_field = ft.TextField(
            hint_text="Start writing...",
            multiline=True,
            expand=True,
            border=ft.NoInputBorder(),
            on_change=self.on_body_change,
        )
        editor = ft.Container(
            expand=True,
            padding=24,
            content=ft.Column(expand=True, controls=[self.title_field, self.body_field]),
        )

        self.page.add(
            ft.Row(
                expand=True,
                spacing=0,
                controls=[sidebar, ft.VerticalDivider(width=1), editor],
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
            on_click=lambda e, n=note: self.select_note(n),
        )

    # ---------- state ----------
    def _ordered(self) -> list[Note]:
        return sorted(self.notes, key=lambda n: n.updated_at, reverse=True)

    def refresh_list(self):
        self.notes_list.controls = [self._note_tile(n) for n in self._ordered()]
        self.notes_list.update()

    def show_empty(self):
        self.current = None
        self.title_field.value = ""
        self.body_field.value = ""
        self.title_field.disabled = True
        self.body_field.disabled = True
        self.page.update()

    def select_note(self, note: Note):
        self.current = note
        self.title_field.value = note.title
        self.body_field.value = note.content
        self.title_field.disabled = False
        self.body_field.disabled = False
        self.refresh_list()
        self.page.update()

    # ---------- handlers ----------
    def new_note(self, e=None):
        note = Note()
        self.notes.append(note)
        save_notes(self.notes)
        self.select_note(note)

    def on_title_change(self, e):
        if self.current is None:
            return
        self.current.title = e.control.value
        self._touch_and_save()

    def on_body_change(self, e):
        if self.current is None:
            return
        self.current.content = e.control.value
        self._touch_and_save()

    def _touch_and_save(self):
        self.current.touch()
        save_notes(self.notes)  # simple save-on-change; replaced by debounced autosave next
        self.refresh_list()


def main(page: ft.Page):
    page.title = "Leaf Note"
    page.theme_mode = ft.ThemeMode.SYSTEM
    page.padding = 0

    page.window.width = 1000
    page.window.height = 700
    page.window.min_width = 700
    page.window.min_height = 500

    LeafNoteApp(page)


ft.run(main)