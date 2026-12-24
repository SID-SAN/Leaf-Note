import asyncio
import threading
import flet as ft
from models import Note, clean_folder, clean_tag, derive_title, now_iso
from ui.editor import build_editor
from ui.sidebar import build_note_tile, build_sidebar, build_trash_tile
from ui.settings_view import build_settings_view
from settings import SORT_OPTIONS
from settings import COLOR_THEMES, FONT_FAMILIES, THEME_MODES, Settings, font_args
from pathlib import Path
from transfer import EXPORT_FORMATS, IMPORT_EXTENSIONS, export_notes, import_files, merge_notes, safe_filename
from winstate import get_window_bounds, position_is_visible
from timeago import format_date
from formatting import (
    apply_format,
    continue_checklist,
    cycle_checklist,
    index_to_utf16,
    utf16_to_index,
)

from paths import (
    IS_MOBILE,
    default_data_dir,
    is_usable_folder,
    notes_dir,
    open_folder,
    use_notes_dir,
)
from welcome import welcome_note
from store import open_store
from storage import backups_dir, load_settings, save_settings

SAVE_DELAY = 0.5          # seconds of silence before autosave
NO_FOLDER = "\x00"         # filter value meaning "notes without a folder"
NARROW_BREAKPOINT = 700   # px; below this we show one pane at a time
FILL_WIDTH = 100_000      # a cap this large means "fill the window"
FLET_THEME_MODES = {
    "light": ft.ThemeMode.LIGHT,
    "dark": ft.ThemeMode.DARK,
    "system": ft.ThemeMode.SYSTEM,
}

class LeafNoteApp:
    def __init__(self, page: ft.Page):
        self.page = page
        self.settings = Settings.from_dict(load_settings())
        self.restore_window()
        self.storage_notice = use_notes_dir(self.settings.data_dir)
        self.store = open_store()
        first_run = not self.store.exists()
        loaded = self.store.load()
        self.notes: list[Note] = [n for n in loaded if not n.deleted_at]
        self.trash: list[Note] = [n for n in loaded if n.deleted_at]   # kept until emptied
        if first_run and not self.notes:
            self.notes.append(welcome_note())
            self.store.save(self.notes)
        self.store.backup()  # safety copy of the notes as they were when the app opened
        self.current: Note | None = None
        self.query = ""     
        self.narrow: bool | None = None  # set by apply_layout
        self.show_editor = False         # only matters in narrow mode
        self.settings_open = False       # settings view replaces the editor pane

        self._save_timer: threading.Timer | None = None
        self._save_lock = threading.Lock()
        self._dirty = False
        self._save_failed = False
        self._body_sel = None            # last known selection in the note body
        self._body_focused = False
        self.preview_mode = False        # Markdown preview instead of the editor

        page.theme_mode = FLET_THEME_MODES[self.settings.theme_mode]
        self.apply_theme()

        # Intercept window close so pending changes are flushed first.
        self.in_trash = False            # sidebar shows the Trash list
        self.view_archived = False       # sidebar shows the Archive list
        self.filter_pinned = False       # list filter: pinned notes only
        self.filter_tag = ""             # list filter: one tag
        self.filter_folder = None        # list filter: a folder name, NO_FOLDER, or None
        self.selecting = False           # multi-select mode in the list
        self.selected: set = set()       # ids of the selected notes
        page.window.prevent_close = True
        page.window.on_event = self.on_window_event
        page.on_resize = self.on_resize
        page.on_keyboard_event = self.on_keyboard

        self._build_ui()
        self.refresh_list()
        shown = self._ordered()
        if shown:
            last = next((n for n in shown if n.id == self.settings.last_note_id), None)
            self.select_note(last or shown[0])
        else:
            self.show_empty()
        self.apply_layout()
        notice = getattr(self.store, "notice", "")
        if notice:   # the notes had to be restored from a backup: say so
            self.storage_notice = f"{self.storage_notice}\n{notice}" if self.storage_notice else notice
            self.refresh_storage_info()
            self._show_message("Your notes were restored from a backup", notice)

    # ---------- UI ----------
    def _build_ui(self):
        sidebar = build_sidebar(
            on_search=self.on_search_change,
            on_new=self.new_note,
            on_toggle_theme=self.toggle_theme,
            on_open_settings=self.open_settings, on_sort=self.set_sort, sort_options=SORT_OPTIONS, sort_value=self.settings.sort_by,
            on_trash=self.toggle_trash, on_empty_trash=self.empty_trash,
            on_archive=self.toggle_archive_view,
        )
        editor = build_editor(
            on_title_change=self.on_title_change,
            on_body_change=self.on_body_change,
            on_back=self.go_back,
            on_delete=self.confirm_delete, on_pin=self.toggle_pin, on_preview=self.toggle_preview,
            on_archive=self.toggle_archive,
            on_tag_add=self.add_tag,
        )

        # A service: it registers itself with the page, but we must keep a reference.
        self.folder_picker = None if IS_MOBILE else ft.FilePicker()
        settings_view = build_settings_view(
            settings=self.settings,
            on_close=self.close_settings,
            on_theme_mode=self.on_theme_mode_change,
            on_color_theme=self.set_color_theme,
            on_font_family=self.on_font_family_change,
            on_typography_change=self.on_typography_change,
            on_typography_commit=self.on_typography_commit,
            on_reset_typography=self.reset_typography,
            on_open_folder=self.open_data_folder,
            on_change_folder=self.on_change_folder,
            on_reset_folder=self.on_reset_folder,
            on_open_backups=self.open_backups_folder,
            on_export=self.open_export_dialog,
            on_import=self.on_import,
            on_auto_title=self.on_auto_title_change, on_confirm_delete=self.on_confirm_delete_change,
            on_start_in_preview=self.on_start_in_preview_change,
        )
        self.settings_ui = settings_view
        self.settings_view = settings_view.container
        self.theme_group = settings_view.theme_group

        self.sidebar = sidebar.container
        self.search = sidebar.search
        self.notes_list = sidebar.notes_list
        self.theme_button = sidebar.theme_button
        self.sort_button = sidebar.sort_button
        self.trash_button = sidebar.trash_button
        self.trash_bar = sidebar.trash_bar
        self.trash_title = sidebar.trash_title
        self.empty_trash_button = sidebar.empty_trash_button
        self.new_button = sidebar.new_button
        self.archive_button_side = sidebar.archive_button
        self.archive_bar = sidebar.archive_bar
        self.archive_title = sidebar.archive_title
        self.filter_button = sidebar.filter_button
        self._build_folder_button()
        self._build_select_bar()

        self.editor = editor.container
        # Empty state: replaces the editor contents while no note is open.
        self.empty_title = ft.Text("", size=20, weight=ft.FontWeight.W_500)
        self.empty_hint = ft.Text("", color=ft.Colors.ON_SURFACE_VARIANT, text_align=ft.TextAlign.CENTER)
        self.empty_panel = ft.Container(
            expand=True,
            visible=False,
            alignment=ft.Alignment.CENTER,
            content=ft.Column(
                tight=True,
                spacing=12,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Icon(ft.Icons.EDIT_NOTE, size=64, color=ft.Colors.OUTLINE),
                    self.empty_title,
                    self.empty_hint,
                    ft.Button("New note", icon=ft.Icons.ADD, on_click=self.new_note),
                ],
            ),
        )
        self.editor_inner = self.editor.content
        self.editor.content = ft.Column(expand=True, spacing=0, controls=[self.editor_inner, self.empty_panel])
        self._empty_key = None
        self.status_label = editor.status_label
        self.title_field = editor.title_field
        self.body_field = editor.body_field
        self.body_field.on_selection_change = self.on_body_selection
        self.body_field.on_focus = self.on_body_focus
        self.body_field.on_blur = self.on_body_blur
        self.back_button = editor.back_button
        self.delete_button = editor.delete_button
        self.pin_button = editor.pin_button
        self.archive_button = editor.archive_button
        self.tag_row = editor.tag_row
        self.tag_field = editor.tag_field
        self.reading_box = editor.reading_box
        self.preview_button = editor.preview_button
        self.preview_box = editor.preview_box
        self.preview_md = editor.preview_md
        self.apply_typography()

        self.divider = ft.VerticalDivider(width=1)
        self._sync_theme_icon()

        self.page.add(
            ft.SafeArea(
                expand=True,
                content=ft.Row(
                    expand=True,
                    spacing=0,
                    controls=[self.sidebar, self.divider, self.editor, self.settings_view],
                ),
            )
        )
        self.refresh_storage_info()
        # Android Back: Flet asks us before closing the app (see on_confirm_pop)
        root = self.page.views[0]
        root.can_pop = False
        root.on_confirm_pop = self.on_confirm_pop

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
            try:
                self.store.save(list(self.notes) + list(self.trash))
                self._save_failed = False
            except OSError:
                self._dirty = True        # still unsaved; the next edit retries
                self._save_failed = True
        self._push_status()

    def _status_text(self) -> str:
        if self.current is None:
            return ""
        words = len(self.current.content.split())
        noun = "word" if words == 1 else "words"
        if self._save_failed:
            state = "Couldn't save"
        elif self._dirty:
            state = "Saving…"
        else:
            state = "Saved"
        created = format_date(self.current.created_at)
        suffix = f" · Created {created}" if created else ""
        return f"{words} {noun} · {state}{suffix}"

    def show_status(self):
        """Update the footer. Main thread only."""
        self._sync_pin_button()
        self._sync_archive_button()
        self._sync_tags()
        self._sync_empty_state()
        self._sync_preview()
        label = self.status_label
        label.value = self._status_text()
        if label.page:
            label.update()

    def _push_status(self):
        """Update the footer from any thread (e.g. the autosave timer)."""
        async def refresh():
            self.show_status()

        try:
            self.page.run_task(refresh)
        except Exception:
            pass  # window already closing

    def save_now(self):
        self._dirty = True
        self.flush()

    # ---------- state ----------
    def _ordered(self) -> list[Note]:
        key = self.settings.sort_by
        pool = [n for n in self.notes if n.archived == self.view_archived]
        if self.filter_pinned:
            pool = [n for n in pool if n.pinned]
        if self.filter_tag:
            want = self.filter_tag.casefold()
            pool = [n for n in pool if want in (t.casefold() for t in n.tags)]
        if self.filter_folder is not None:
            if self.filter_folder == NO_FOLDER:
                pool = [n for n in pool if not n.folder]
            else:
                want_folder = self.filter_folder.casefold()
                pool = [n for n in pool if n.folder.casefold() == want_folder]
        if key == "title":
            def title_key(n: Note):
                name = n.title.strip() or derive_title(n.content)
                return (not name, name.casefold())   # untitled notes last
            notes = sorted(pool, key=title_key)
        elif key == "created":
            notes = sorted(pool, key=lambda n: n.created_at, reverse=True)
        else:
            notes = sorted(pool, key=lambda n: n.updated_at, reverse=True)
        return sorted(notes, key=lambda n: not n.pinned)  # pinned first, stable

    def _run_search(self, text: str):
        """Ask the store (full-text index) for the notes matching `text`."""
        q = text.strip().lower()
        ids = None
        if q:
            try:
                self.flush()   # search what is saved, including the latest edit
                ids = self.store.search(q)
            except Exception:
                ids = None
        self._fts = (q, ids)

    def _visible(self) -> list[Note]:
        q = self.query.strip().lower()
        notes = self._ordered()
        if not q:
            return notes
        words = q.split()
        fts_query, fts_ids = getattr(self, "_fts", ("", None))
        rank = {nid: i for i, nid in enumerate(fts_ids)} if (fts_ids is not None and fts_query == q) else {}

        def word_ok(w, text, tags):
            if w.startswith("#") and len(w) > 1:
                return w in text or any(w[1:] in t for t in tags)
            return w in text or any(w in t for t in tags)

        def matches(n):
            text = f"{n.title}\n{n.content}".lower()
            tags = [t.lower() for t in n.tags]
            return all(word_ok(w, text, tags) for w in words)

        found = [n for n in notes if n.id in rank or matches(n)]
        if rank:
            # best matches first; notes the index doesn't rank keep your sort order
            found.sort(key=lambda n: rank.get(n.id, len(rank)))
        return found

    def refresh_list(self):
        if self.in_trash:
            q = self.query.strip().lower()
            items = sorted(self.trash, key=lambda n: n.deleted_at, reverse=True)
            if q:
                items = [n for n in items if q in n.title.lower() or q in n.content.lower()]
            if items:
                self.notes_list.controls = [
                    build_trash_tile(n, self.restore_from_trash, self.delete_forever) for n in items
                ]
            else:
                msg = "No matching notes" if q else "Trash is empty"
                self.notes_list.controls = [ft.Text(msg, italic=True)]
            self.notes_list.update()
            self._sync_trash_ui()
            return
        visible = self._visible()
        if visible:
            self.notes_list.controls = [
                build_note_tile(
                    n,
                    selected=(n.id in self.selected) if self.selecting
                    else (self.current is not None and n.id == self.current.id),
                    on_click=self.on_tile_click,
                    on_long_press=self.start_select,
                    select_mode=self.selecting,
                )
                for n in visible
            ]
        else:
            msg = "No matching notes" if self.query.strip() else (
                "No notes match this filter" if (self.filter_pinned or self.filter_tag or self.filter_folder is not None)
                else "Archive is empty" if self.view_archived else "No notes yet"
            )
            self.notes_list.controls = [ft.Text(msg, italic=True)]
        self.notes_list.update()
        self._sync_trash_ui()

    def show_empty(self):
        self.current = None
        self.title_field.value = ""
        self.body_field.value = ""
        self.title_field.disabled = True
        self.body_field.disabled = True
        self.delete_button.disabled = True
        self.page.update()
        self.show_status()

    def select_note(self, note: Note):
        self._autotitle(self.current)
        self.flush()  # don't leave edits to the previous note unsaved
        self.current = note
        # empty notes (e.g. a brand-new one) always open for typing
        self.preview_mode = bool(self.settings.start_in_preview and (note.content or "").strip())
        self.title_field.value = note.title
        self.body_field.value = note.content
        self.title_field.disabled = False
        self.body_field.disabled = False
        self.delete_button.disabled = False
        self.refresh_list()
        self.page.update()
        self.show_status()

    # ---------- layout ----------
    def _width(self) -> float:
        return self.page.width or self.page.window.width or 1000

    def apply_layout(self):
        self.narrow = self._width() < NARROW_BREAKPOINT
        if self.narrow:
            self.back_button.visible = True
            self.divider.visible = False
            self.sidebar.expand = True
            self.sidebar.width = None
            self.sidebar.visible = not self.show_editor and not self.settings_open
            self.editor.visible = self.show_editor and not self.settings_open
        else:
            self.back_button.visible = False
            self.divider.visible = True
            self.sidebar.expand = False
            self.sidebar.width = 300
            self.sidebar.visible = True
            self.editor.visible = not self.settings_open
        self.settings_view.visible = self.settings_open
        self.page.update()

    def on_resize(self, e: ft.PageResizeEvent):
        now_narrow = e.width < NARROW_BREAKPOINT
        first = not getattr(self, "_seen_resize", False)
        self._seen_resize = True   # the very first event is just the app starting up
        if now_narrow != self.narrow:
            if now_narrow and not first and self.current is not None and not self.settings_open:
                self.show_editor = True  # stay in the note you were writing
            self.apply_layout()

    async def on_keyboard(self, e: ft.KeyboardEvent):
        if not (e.ctrl or e.meta) or e.alt:
            if e.key == "Escape" and self.settings_open:
                self.close_settings()
            elif e.key == "Escape" and self.selecting:
                self.exit_select()
            return
        key = e.key.upper()
        if key == "N":
            self.new_note()
            await self.title_field.focus()
        elif key == "F":
            if self.settings_open:
                self.close_settings()
            if self.narrow and self.show_editor:
                self.go_back()
            await self.search.focus()
        elif key == "E":
            if not self.settings_open:
                self.toggle_preview()
        elif key in ("B", "I", "K"):
            await self.format_selection(key)
        elif key == "L":
            await self.toggle_checklist()
        elif key == ",":
            if self.settings_open:
                self.close_settings()
            else:
                self.open_settings()

    # ---------- system back button ----------
    def _back_step(self) -> bool:
        """Step back one level. Returns False when there is nothing left to step out of."""
        if self.settings_open:
            self.close_settings()
        elif self.selecting:
            self.exit_select()
        elif self.narrow and self.show_editor:
            self.go_back()
        elif self.in_trash:
            self.toggle_trash()
        elif self.view_archived:
            self.toggle_archive_view()
        elif self.query.strip():
            self.search.value = ""
            self.query = ""
            self._run_search("")
            self.refresh_list()
            self.search.update()
        elif self.filter_pinned or self.filter_tag or self.filter_folder is not None:
            self.set_filter()
        else:
            return False
        return True

    async def on_confirm_pop(self, e):
        """Android Back: go back one level, or let the app close from the top level."""
        view = e.control
        try:
            handled = self._back_step()
        except Exception:
            handled = False       # never trap the user: if something fails, Back closes the app
        await view.confirm_pop(not handled)

    # ---------- handlers ----------
    def open_settings(self, e=None):
        self._autotitle(self.current)
        self.settings_open = True
        self.apply_layout()

    def close_settings(self, e=None):
        self.settings_open = False
        self.apply_layout()

    def open_note(self, note: Note):
        self.select_note(note)
        self.show_editor = True
        self.settings_open = False
        self.apply_layout()

    def go_back(self, e=None):
        self._autotitle(self.current)
        self.show_editor = False
        self.apply_layout()

    def on_search_change(self, e):
        self.query = e.control.value or ""
        self._run_search(self.query)
        self.refresh_list()

    def new_note(self, e=None):
        self.preview_mode = False   # a new note is for typing
        self.filter_pinned = False  # make sure the new note is visible
        self.selecting, self.selected = False, set()
        self.filter_tag = ""
        if self.in_trash or self.view_archived:
            self.in_trash = False
            self.view_archived = False
            self._sync_trash_ui()
        self.search.value = ""
        self.query = ""
        note = Note()
        if self.filter_folder not in (None, NO_FOLDER):
            note.folder = self.filter_folder   # a new note goes into the folder being shown
        self.notes.append(note)
        self.save_now()
        self.select_note(note)
        self.show_editor = True
        self.settings_open = False
        self.apply_layout()

    def confirm_delete(self, e=None):
        if self.current is None:
            return
        if not self.settings.confirm_before_delete:
            self.delete_note(self.current)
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
                content=ft.Text(f'"{name}" will be moved to Trash.'),
                actions=[
                    ft.TextButton(content="Cancel", on_click=cancel),
                    ft.TextButton(content="Delete", on_click=confirm),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            )
        )

    def delete_note(self, note: Note):
        self._delete_note_impl(note)
        self._offer_undo(note)

    def _offer_undo(self, note: Note):
        name = note.title.strip() or derive_title(note.content) or "Untitled"
        if len(name) > 40:
            name = name[:40].rstrip() + "…"
        self.page.show_dialog(
            ft.SnackBar(
                content=ft.Text(f'Moved "{name}" to Trash'),
                action=ft.SnackBarAction(label="Undo", on_click=lambda e: self.restore_note(note)),
                duration=ft.Duration(milliseconds=8000),
                show_close_icon=True,
            )
        )

    def restore_note(self, note: Note):
        if any(n.id == note.id for n in self.notes):
            return  # already back (e.g. Undo pressed twice)
        self.trash = [n for n in self.trash if n.id != note.id]
        note.deleted_at = ""
        self.notes.append(note)
        self.save_now()
        self.search.value = ""
        self.query = ""
        self.select_note(note)
        self.show_editor = True
        self.settings_open = False
        self.apply_layout()

    # ---------- selection ----------
    def _build_select_bar(self):
        icon = lambda name, tip, handler: ft.IconButton(icon=name, tooltip=tip, on_click=handler)
        self.select_count = ft.Text("0 selected", weight=ft.FontWeight.W_500, expand=True)
        self.sel_pin = icon(ft.Icons.PUSH_PIN_OUTLINED, "Pin", self.bulk_pin)
        self.sel_archive = icon(ft.Icons.ARCHIVE_OUTLINED, "Archive", self.bulk_archive)
        self.sel_tag = icon(ft.Icons.LABEL_OUTLINED, "Add tags", self.bulk_tag)
        self.sel_delete = icon(ft.Icons.DELETE_OUTLINE, "Move to Trash", self.bulk_delete)
        self.sel_move = icon(ft.Icons.DRIVE_FILE_MOVE_OUTLINE, "Move to folder", self.bulk_move)
        self.select_bar = ft.Column(
            visible=False,
            spacing=0,
            controls=[
                ft.Row(
                    controls=[
                        self.select_count,
                        icon(ft.Icons.SELECT_ALL, "Select all", self.select_all),
                        icon(ft.Icons.CLOSE, "Done (Esc)", self.exit_select),
                    ]
                ),
                ft.Row(spacing=0, controls=[self.sel_pin, self.sel_archive, self.sel_tag, self.sel_move, self.sel_delete]),
            ],
        )
        col = self.sidebar.content
        col.controls.insert(col.controls.index(self.notes_list), self.select_bar)

    def _selected_notes(self) -> list:
        """Selected notes that are still in the list being shown."""
        shown = {n.id for n in self._visible()}
        return [n for n in self.notes if n.id in self.selected and n.id in shown]

    def _sync_select_ui(self):
        notes = self._selected_notes() if self.selecting else []
        all_pinned = bool(notes) and all(n.pinned for n in notes)
        key = (self.selecting, len(notes), all_pinned, self.view_archived)
        if key == getattr(self, "_select_key", None):
            return
        self._select_key = key
        self.select_bar.visible = self.selecting
        self.select_count.value = f"{len(notes)} selected"
        self.sel_pin.icon = ft.Icons.PUSH_PIN if all_pinned else ft.Icons.PUSH_PIN_OUTLINED
        self.sel_pin.tooltip = "Unpin" if all_pinned else "Pin"
        self.sel_archive.icon = ft.Icons.UNARCHIVE_OUTLINED if self.view_archived else ft.Icons.ARCHIVE_OUTLINED
        self.sel_archive.tooltip = "Unarchive" if self.view_archived else "Archive"
        for b in (self.sel_pin, self.sel_archive, self.sel_tag, self.sel_move, self.sel_delete):
            b.disabled = not notes
        try:
            self.sidebar.update()
        except RuntimeError:
            pass   # not on the page yet (app is still starting)

    def start_select(self, note: Note | None = None):
        if self.in_trash:
            return
        self.selecting = True
        self.selected = {note.id} if note is not None else set()
        self.refresh_list()

    def exit_select(self, e=None):
        if not self.selecting:
            return
        self.selecting = False
        self.selected = set()
        self.refresh_list()

    def on_tile_click(self, note: Note):
        if not self.selecting:
            self.open_note(note)
            return
        if note.id in self.selected:
            self.selected.discard(note.id)
        else:
            self.selected.add(note.id)
        self.refresh_list()

    def select_all(self, e=None):
        self.selected = {n.id for n in self._visible()}
        self.refresh_list()

    def _after_bulk(self, ids: set):
        """Leave selection mode; open another note if the open one is gone from the list."""
        self.selecting = False
        self.selected = set()
        if self.current is not None and self.current.id in ids:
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
            self.show_status()

    def _snack(self, text: str, undo=None):
        self.page.show_dialog(
            ft.SnackBar(
                content=ft.Text(text),
                action=ft.SnackBarAction(label="Undo", on_click=lambda e: undo()) if undo else None,
                duration=ft.Duration(milliseconds=6000),
                show_close_icon=bool(undo),
            )
        )

    def bulk_pin(self, e=None):
        notes = self._selected_notes()
        if not notes:
            return
        pin = not all(n.pinned for n in notes)
        for n in notes:
            n.pinned = pin
        self.save_now()
        self._after_bulk(set())
        self._snack(f"{'Pinned' if pin else 'Unpinned'} {len(notes)} note{'s' if len(notes) != 1 else ''}")

    def bulk_archive(self, e=None):
        notes = self._selected_notes()
        if not notes:
            return
        flag = not self.view_archived
        for n in notes:
            n.archived = flag
        self.save_now()
        self._after_bulk({n.id for n in notes})
        word = "Archived" if flag else "Unarchived"

        def undo():
            for n in notes:
                if n in self.notes:
                    n.archived = not flag
            self.save_now()
            self.refresh_list()
            self.show_status()

        self._snack(f"{word} {len(notes)} note{'s' if len(notes) != 1 else ''}", undo)

    def bulk_delete(self, e=None):
        notes = self._selected_notes()
        if not notes:
            return
        if not self.settings.confirm_before_delete:
            self._bulk_delete(notes)
            return
        count = len(notes)
        self._confirm(
            "Move to Trash?",
            f"{count} note{'s' if count != 1 else ''} will be moved to Trash.",
            "Move to Trash",
            lambda: self._bulk_delete(notes),
        )

    def _bulk_delete(self, notes: list):
        stamp = now_iso()
        ids = {n.id for n in notes}
        self.notes = [n for n in self.notes if n.id not in ids]
        for n in notes:
            n.deleted_at = stamp
        self.trash = [n for n in self.trash if n.id not in ids] + list(notes)
        self.save_now()
        self._after_bulk(ids)

        def undo():
            for n in notes:
                if n in self.trash:
                    self.trash = [t for t in self.trash if t.id != n.id]
                    n.deleted_at = ""
                    self.notes.append(n)
            self.save_now()
            self.refresh_list()

        self._snack(f"Moved {len(notes)} note{'s' if len(notes) != 1 else ''} to Trash", undo)

    def bulk_tag(self, e=None):
        notes = self._selected_notes()
        if not notes:
            return
        field = ft.TextField(hint_text="work, home", autofocus=True, prefix=ft.Text("#"))

        def add(_=None):
            tags = [t for t in (clean_tag(p) for p in (field.value or "").split(",")) if t]
            self.page.pop_dialog()
            if not tags:
                return
            for n in notes:
                have = {t.casefold() for t in n.tags}
                for t in tags:
                    if t.casefold() not in have:
                        n.tags.append(t)
                        have.add(t.casefold())
            self.save_now()
            self._after_bulk(set())
            self._sync_tags()
            self._snack(f"Tagged {len(notes)} note{'s' if len(notes) != 1 else ''}")

        field.on_submit = add
        self.page.show_dialog(
            ft.AlertDialog(
                modal=True,
                title=ft.Text(f"Add tags to {len(notes)} note{'s' if len(notes) != 1 else ''}"),
                content=field,
                actions=[
                    ft.TextButton(content="Cancel", on_click=lambda _: self.page.pop_dialog()),
                    ft.TextButton(content="Add", on_click=add),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            )
        )

    # ---------- folders ----------
    def _folder_counts(self) -> dict:
        """casefolded name -> [name, number of notes], for the notes that are not in Trash."""
        counts: dict = {}
        for n in self.notes:
            if n.folder:
                counts.setdefault(n.folder.casefold(), [n.folder, 0])[1] += 1
        return counts

    def _canonical_folder(self, name: str) -> str:
        """The folder name as it already exists (so "work" joins "Work"), or the cleaned new name."""
        name = clean_folder(name)
        known = self._folder_counts().get(name.casefold())
        return known[0] if known else name

    def _build_folder_button(self):
        self.folder_button = ft.TextButton(
            content="No folder", icon=ft.Icons.FOLDER_OUTLINED, on_click=self.choose_folder
        )

    def choose_folder(self, e=None):
        note = self.current
        if note is None:
            return
        self._folder_dialog(
            "Move note to folder", note.folder, lambda name: self._move_to_folder([note], name)
        )

    def bulk_move(self, e=None):
        notes = self._selected_notes()
        if not notes:
            return
        count = len(notes)
        self._folder_dialog(
            f"Move {count} note{'s' if count != 1 else ''} to folder",
            "",
            lambda name: self._move_to_folder(notes, name, bulk=True),
        )

    def _move_to_folder(self, notes: list, name: str, bulk: bool = False):
        name = self._canonical_folder(name)
        for n in notes:
            n.folder = name      # organisation, not an edit: updated_at stays
        self.save_now()
        if bulk:
            self._after_bulk(set())
        else:
            self.refresh_list()
            self._sync_tags()
        count = len(notes)
        self._snack(f"Moved {count} note{'s' if count != 1 else ''} to {name or 'No folder'}")

    def _after_close(self, action):
        self.page.pop_dialog()
        action()

    def _folder_dialog(self, title: str, current: str, on_pick):
        names = sorted(self._folder_counts().values(), key=lambda v: v[0].casefold())
        field = ft.TextField(hint_text="New folder", dense=True)

        def pick(name):
            self.page.pop_dialog()
            on_pick(name)

        def create(_=None):
            name = clean_folder(field.value)
            if name:
                pick(name)

        field.on_submit = create
        rows = [
            ft.ListTile(
                title=ft.Text("No folder"),
                leading=ft.Icon(ft.Icons.CHECK) if not current else None,
                dense=True,
                on_click=lambda e: pick(""),
            )
        ]
        for name, count in names:
            here = bool(current) and name.casefold() == current.casefold()
            rows.append(
                ft.ListTile(
                    title=ft.Text(f"{name} ({count})"),
                    leading=ft.Icon(ft.Icons.CHECK if here else ft.Icons.FOLDER_OUTLINED),
                    dense=True,
                    on_click=lambda e, n=name: pick(n),
                    trailing=ft.Row(
                        tight=True,
                        spacing=0,
                        controls=[
                            ft.IconButton(
                                icon=ft.Icons.EDIT_OUTLINED,
                                icon_size=18,
                                tooltip="Rename folder",
                                on_click=lambda e, n=name: self._after_close(lambda: self._rename_folder_dialog(n)),
                            ),
                            ft.IconButton(
                                icon=ft.Icons.DELETE_OUTLINE,
                                icon_size=18,
                                tooltip="Delete folder",
                                on_click=lambda e, n=name: self._after_close(lambda: self._delete_folder_dialog(n)),
                            ),
                        ],
                    ),
                )
            )
        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text(title),
                content=ft.Container(
                    width=340,
                    height=min(420, 120 + 56 * len(rows)),
                    content=ft.Column(tight=True, scroll=ft.ScrollMode.AUTO, controls=[field] + rows),
                ),
                actions=[ft.TextButton(content="Cancel", on_click=lambda _: self.page.pop_dialog())],
                actions_alignment=ft.MainAxisAlignment.END,
            )
        )

    def _rename_folder_dialog(self, old: str):
        field = ft.TextField(value=old, autofocus=True)

        def do(_=None):
            self.page.pop_dialog()
            self._rename_folder(old, field.value)

        field.on_submit = do
        self.page.show_dialog(
            ft.AlertDialog(
                modal=True,
                title=ft.Text("Rename folder"),
                content=field,
                actions=[
                    ft.TextButton(content="Cancel", on_click=lambda _: self.page.pop_dialog()),
                    ft.TextButton(content="Rename", on_click=do),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            )
        )

    def _rename_folder(self, old: str, new: str):
        target = clean_folder(new)
        if target and target.casefold() != old.casefold():
            target = self._canonical_folder(target)   # renaming into an existing folder merges them
        if not target or target == old:
            return
        for n in self.notes + self.trash:
            if n.folder.casefold() == old.casefold():
                n.folder = target
        if self.filter_folder not in (None, NO_FOLDER) and self.filter_folder.casefold() == old.casefold():
            self.filter_folder = target
        self.save_now()
        self.refresh_list()
        self._sync_tags()
        self._snack(f'Renamed to "{target}"')

    def _delete_folder_dialog(self, name: str):
        count = self._folder_counts().get(name.casefold(), [name, 0])[1]
        self._confirm(
            "Delete folder?",
            f'The folder "{name}" will be removed. Its {count} note{"s" if count != 1 else ""} '
            "are kept and become unfiled.",
            "Delete folder",
            lambda: self._delete_folder(name),
        )

    def _delete_folder(self, name: str):
        for n in self.notes + self.trash:
            if n.folder.casefold() == name.casefold():
                n.folder = ""
        if self.filter_folder not in (None, NO_FOLDER) and self.filter_folder.casefold() == name.casefold():
            self.filter_folder = None
        self.save_now()
        self.refresh_list()
        self._sync_tags()
        self._snack(f'Deleted folder "{name}"')

    # ---------- filters ----------
    def set_filter(self, pinned: bool = False, tag: str = "", folder: str | None = None):
        """One filter at a time: pinned only, one tag, or one folder. No arguments = no filter."""
        self.filter_pinned = pinned
        self.filter_tag = tag
        self.filter_folder = folder
        self.refresh_list()

    def _sync_filter_ui(self):
        pool = [n for n in self.notes if n.archived == self.view_archived]
        counts: dict = {}
        fcounts: dict = {}
        unfiled = 0
        for n in pool:
            for t in n.tags:
                counts.setdefault(t.casefold(), [t, 0])[1] += 1
            if n.folder:
                fcounts.setdefault(n.folder.casefold(), [n.folder, 0])[1] += 1
            else:
                unfiled += 1
        folder = self.filter_folder
        gone = (
            (self.filter_tag and self.filter_tag.casefold() not in counts)
            or (folder == NO_FOLDER and unfiled == 0)
            or (folder not in (None, NO_FOLDER) and folder.casefold() not in fcounts)
        )
        if gone:
            self.filter_tag = ""       # nothing is left to show for that filter
            self.filter_folder = None
            self.refresh_list()
            return
        tags = sorted(counts.values(), key=lambda x: x[0].casefold())
        folders = sorted(fcounts.values(), key=lambda x: x[0].casefold())
        key = (
            self.in_trash, self.filter_pinned, self.filter_tag.casefold(),
            folder.casefold() if folder else folder,
            tuple((t, c) for t, c in tags), tuple((f, c) for f, c in folders), unfiled if folders else 0,
        )
        if key == getattr(self, "_filter_key", None):
            return
        self._filter_key = key
        active = self.filter_pinned or bool(self.filter_tag) or folder is not None
        b = self.filter_button
        b.visible = not self.in_trash
        b.icon = ft.Icons.FILTER_ALT if active else ft.Icons.FILTER_LIST
        b.tooltip = (
            "Filter: pinned only" if self.filter_pinned
            else f"Filter: #{self.filter_tag}" if self.filter_tag
            else "Filter: no folder" if folder == NO_FOLDER
            else f"Filter: folder {folder}" if folder is not None
            else "Filter"
        )
        items = [
            ft.PopupMenuItem(content="All notes", checked=not active, on_click=lambda e: self.set_filter()),
            ft.PopupMenuItem(content="Pinned only", checked=self.filter_pinned,
                             on_click=lambda e: self.set_filter(pinned=True)),
        ]
        for name, count in folders:
            items.append(
                ft.PopupMenuItem(
                    content=f"Folder: {name} ({count})",
                    checked=folder not in (None, NO_FOLDER) and name.casefold() == folder.casefold(),
                    on_click=lambda e, f=name: self.set_filter(folder=f),
                )
            )
        if folders and unfiled:
            items.append(
                ft.PopupMenuItem(
                    content=f"No folder ({unfiled})",
                    checked=folder == NO_FOLDER,
                    on_click=lambda e: self.set_filter(folder=NO_FOLDER),
                )
            )
        for tag, count in tags:
            items.append(
                ft.PopupMenuItem(
                    content=f"#{tag} ({count})",
                    checked=tag.casefold() == self.filter_tag.casefold(),
                    on_click=lambda e, t=tag: self.set_filter(tag=t),
                )
            )
        items.append(ft.PopupMenuItem(content="Select notes…", on_click=lambda e: self.start_select()))
        b.items = items
        try:
            self.sidebar.update()
        except RuntimeError:
            pass   # not on the page yet (app is still starting)

    # ---------- tags ----------
    def _sync_tags(self):
        note = self.current
        tags = tuple(note.tags) if note else ()
        folder = note.folder if note else ""
        key = (note.id if note else None, tags, folder)
        if key == getattr(self, "_tags_key", None):
            return
        self._tags_key = key
        self.folder_button.content = folder or "No folder"
        self.folder_button.icon = ft.Icons.FOLDER if folder else ft.Icons.FOLDER_OUTLINED
        self.tag_row.controls = [self.folder_button] + [
            ft.Chip(
                label=ft.Text(f"#{t}"),
                delete_icon_tooltip="Remove tag",
                on_delete=lambda e, t=t: self.remove_tag(t),
            )
            for t in tags
        ] + [self.tag_field]
        self.tag_field.value = ""
        self.tag_field.disabled = note is None
        self.tag_row.visible = note is not None
        try:
            if self.tag_row.page:
                self.tag_row.update()
        except RuntimeError:
            pass   # not on the page yet (app is still starting)

    async def add_tag(self, e=None):
        note = self.current
        if note is None:
            return
        parts = (self.tag_field.value or "").split(",")
        have = {t.casefold() for t in note.tags}
        added = False
        for part in parts:
            tag = clean_tag(part)
            if tag and tag.casefold() not in have:
                note.tags.append(tag)      # tags are organisation, not an edit:
                have.add(tag.casefold())   # updated_at stays
                added = True
        self.tag_field.value = ""
        if added:
            self.schedule_save()
            self.refresh_list()
            self._sync_tags()
        else:
            self.tag_field.update()
        await self.tag_field.focus()

    def remove_tag(self, tag: str):
        note = self.current
        if note is None or tag not in note.tags:
            return
        note.tags = [t for t in note.tags if t != tag]
        self.schedule_save()
        self.refresh_list()
        self._sync_tags()

    # ---------- archive ----------
    def toggle_archive(self, e=None):
        """Editor button: archive the open note, or unarchive it."""
        note = self.current
        if note is None:
            return
        was = note.archived
        self._set_archived_flag(note, not was)
        name = self._trash_name(note)
        text = f'Moved "{name}" out of Archive' if was else f'Archived "{name}"'
        self.page.show_dialog(
            ft.SnackBar(
                content=ft.Text(text),
                action=ft.SnackBarAction(label="Undo", on_click=lambda e: self._undo_archive(note, was)),
                duration=ft.Duration(milliseconds=6000),
                show_close_icon=True,
            )
        )

    def _set_archived_flag(self, note: Note, archived: bool):
        note.archived = archived     # not an edit: updated_at stays
        self.save_now()
        if note.archived != self.view_archived:
            # the note left the list that is being shown: open the next one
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
            self.show_status()

    def _undo_archive(self, note: Note, was_archived: bool):
        if note not in self.notes:
            return
        note.archived = was_archived
        self.save_now()
        self.in_trash = False
        self.view_archived = was_archived   # show the list the note is back in
        self._sync_trash_ui()
        self.search.value = ""
        self.query = ""
        self.select_note(note)
        self.show_editor = True
        self.settings_open = False
        self.apply_layout()

    def toggle_archive_view(self, e=None):
        """Sidebar button: show the Archive list, or go back to the notes."""
        self.view_archived = not self.view_archived
        self.in_trash = False
        self.selecting, self.selected = False, set()
        self.search.value = ""
        self.query = ""
        if self.narrow and self.show_editor:
            self.show_editor = False
            self.apply_layout()
        self.refresh_list()

    def _sync_archive_button(self):
        button = self.archive_button
        archived = self.current is not None and self.current.archived
        icon = ft.Icons.UNARCHIVE_OUTLINED if archived else ft.Icons.ARCHIVE_OUTLINED
        tooltip = "Unarchive note" if archived else "Archive note"
        disabled = self.current is None
        if (button.icon, button.tooltip, button.disabled) == (icon, tooltip, disabled):
            return
        button.icon, button.tooltip, button.disabled = icon, tooltip, disabled
        if button.page:
            button.update()

    def _sync_archive_ui(self):
        n = sum(1 for x in self.notes if x.archived)
        key = (self.view_archived, n)
        if key == getattr(self, "_archive_key", None):
            return
        self._archive_key = key
        b = self.archive_button_side
        b.icon = ft.Icons.ARCHIVE if self.view_archived else ft.Icons.ARCHIVE_OUTLINED
        b.tooltip = "Back to notes" if self.view_archived else (f"Archive ({n})" if n else "Archive")
        self.archive_bar.visible = self.view_archived
        self.archive_title.value = f"Archive ({n})"
        try:
            self.sidebar.update()
        except RuntimeError:
            pass   # not on the page yet (app is still starting)

    # ---------- trash ----------
    def toggle_trash(self, e=None):
        self.in_trash = not self.in_trash
        self.view_archived = False
        self.selecting, self.selected = False, set()
        self.search.value = ""
        self.query = ""
        if self.narrow and self.show_editor:
            self.show_editor = False
            self.apply_layout()
        self.refresh_list()

    def _sync_trash_ui(self):
        self._sync_archive_ui()
        self._sync_filter_ui()
        self._sync_select_ui()
        key = (self.in_trash, len(self.trash), self.view_archived)
        if key == getattr(self, "_trash_key", None):
            return
        self._trash_key = key
        n = len(self.trash)
        self.trash_button.icon = ft.Icons.NOTES if self.in_trash else ft.Icons.DELETE_OUTLINE
        self.trash_button.tooltip = "Back to notes" if self.in_trash else (f"Trash ({n})" if n else "Trash")
        self.trash_bar.visible = self.in_trash
        self.trash_title.value = f"Trash ({n})"
        self.empty_trash_button.disabled = n == 0
        self.new_button.visible = not self.in_trash
        self.search.hint_text = (
            "Search trash" if self.in_trash else "Search archive" if self.view_archived else "Search notes"
        )
        try:
            self.sidebar.update()
        except RuntimeError:
            pass   # not on the page yet (app is still starting)

    def _trash_name(self, note: Note) -> str:
        name = note.title.strip() or derive_title(note.content) or "Untitled"
        return name if len(name) <= 40 else name[:40].rstrip() + "…"

    def restore_from_trash(self, note: Note):
        if note not in self.trash:
            return
        self.trash = [n for n in self.trash if n.id != note.id]
        note.deleted_at = ""
        self.notes.append(note)
        self.save_now()
        self.refresh_list()
        self._notify(f'Restored "{self._trash_name(note)}"')

    def delete_forever(self, note: Note):
        self._confirm(
            "Delete forever?",
            f'"{self._trash_name(note)}" will be permanently deleted. This can\'t be undone.',
            "Delete forever",
            lambda: self._purge([note]),
        )

    def empty_trash(self, e=None):
        if not self.trash:
            return
        count = len(self.trash)
        self._confirm(
            "Empty trash?",
            f"{count} note{'s' if count != 1 else ''} will be permanently deleted. This can't be undone.",
            "Empty trash",
            lambda: self._purge(list(self.trash)),
        )

    def _purge(self, doomed: list):
        ids = {n.id for n in doomed}
        self.save_now()
        self.store.backup(force=True)   # last safety copy, trash included
        self.trash = [n for n in self.trash if n.id not in ids]
        self.save_now()
        self.refresh_list()
        self.refresh_storage_info()

    def on_start_in_preview_change(self, e):
        self.settings.start_in_preview = bool(e.control.value)
        save_settings(self.settings.to_dict())

    def on_confirm_delete_change(self, e):
        self.settings.confirm_before_delete = bool(e.control.value)
        save_settings(self.settings.to_dict())

    def _delete_note_impl(self, note: Note):
        # Not deleted for good: the note moves to Trash until it is emptied.
        self.notes = [n for n in self.notes if n.id != note.id]
        note.deleted_at = now_iso()
        self.trash = [n for n in self.trash if n.id != note.id] + [note]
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

    def refresh_storage_info(self):
        folder = notes_dir()
        self.settings_ui.show_storage(
            str(folder),
            folder == default_data_dir(),
            self.storage_notice,
            can_reset=bool(self.settings.data_dir),
            backups=len(self.store.backups()),
            engine=self.store.engine_label(),
        )

    def open_backups_folder(self, e=None):
        folder = backups_dir()
        folder.mkdir(parents=True, exist_ok=True)
        open_folder(folder)

    def on_title_change(self, e):
        if self.current is None:
            return
        self.current.title = e.control.value
        self._touch()
        self.show_status()

    def on_body_change(self, e):
        if self.current is None:
            return
        prev = self.current.content or ""
        value = e.control.value or ""
        try:
            cont = continue_checklist(prev, value)
        except Exception:
            cont = None
        if cont is not None:
            self.current.content = value
            self.page.run_task(self._apply_body_edit, cont[0], cont[1], cont[1])
            return
        self.current.content = e.control.value
        self._touch()
        self.show_status()

    def _touch(self):
        self.current.touch()
        self.schedule_save()
        self.refresh_list()

    def set_sort(self, key: str):
        if key not in SORT_OPTIONS:
            return
        self.settings.sort_by = key
        save_settings(self.settings.to_dict())
        for item in self.sort_button.items:
            item.checked = item.data == key
        if self.sort_button.page:
            self.sort_button.update()
        self.refresh_list()

    def _sync_empty_state(self):
        empty = self.current is None
        has_notes = bool(self.notes)
        key = (empty, has_notes)
        if key == self._empty_key:
            return
        self._empty_key = key
        self.editor_inner.visible = not empty
        self.empty_panel.visible = empty
        if has_notes:
            self.empty_title.value = "No note open"
            self.empty_hint.value = "Pick a note from the list, or start a new one."
        else:
            self.empty_title.value = "No notes yet"
            self.empty_hint.value = "Create your first note to get started."
        try:
            attached = self.editor.page is not None
        except RuntimeError:   # not on the page yet (still starting up)
            attached = False
        if attached:
            self.editor.update()

    def toggle_preview(self, e=None):
        if self.current is None:
            return
        self.preview_mode = not self.preview_mode
        self.show_status()

    def _sync_preview(self):
        on = self.preview_mode and self.current is not None
        icon = ft.Icons.EDIT_OUTLINED if on else ft.Icons.VISIBILITY_OUTLINED
        tooltip = "Back to editing (Ctrl+E)" if on else "Preview (Ctrl+E)"
        disabled = self.current is None
        text = ""
        if on:
            text = self.current.content if self.current.content.strip() else "*Nothing to preview yet.*"
        key = (on, icon, tooltip, disabled, text)
        if key == getattr(self, "_preview_key", None):
            return
        self._preview_key = key
        self.body_field.visible = not on
        self.preview_box.visible = on
        self.preview_md.value = text
        self.preview_button.icon = icon
        self.preview_button.tooltip = tooltip
        self.preview_button.disabled = disabled
        try:
            attached = self.reading_box.page is not None
        except RuntimeError:   # not on the page yet (still starting up)
            attached = False
        if attached:
            self.reading_box.update()

    def on_body_selection(self, e):
        self._body_sel = e.selection

    def on_body_focus(self, e):
        self._body_focused = True

    def on_body_blur(self, e):
        self._body_focused = False

    async def format_selection(self, key: str):
        """Ctrl+B / Ctrl+I / Ctrl+K on the text selected in the note body."""
        if (
            self.current is None
            or self.settings_open
            or getattr(self, "preview_mode", False)
            or not self._body_focused
            or self._body_sel is None
        ):
            return
        text = self.body_field.value or ""
        sel = self._body_sel
        new_text, a, b = apply_format(
            key, text, utf16_to_index(text, sel.start), utf16_to_index(text, sel.end)
        )
        if new_text == text:
            return
        self.body_field.value = new_text
        self.current.content = new_text
        self._touch()
        self.show_status()
        self.body_field.update()
        await self.body_field.focus()
        want = (index_to_utf16(new_text, a), index_to_utf16(new_text, b))
        # The field can move the caret to the end of the text just after we change
        # its value. So set the selection, wait, check where the caret really is
        # (the field reports it back), and set it again if it was moved.
        for attempt in range(4):
            if attempt:  # force a change, so the same selection is sent again
                self.body_field.selection = ft.TextSelection(base_offset=0, extent_offset=0)
                self.body_field.update()
            self.body_field.selection = ft.TextSelection(base_offset=want[0], extent_offset=want[1])
            self.body_field.update()
            await asyncio.sleep(0.12)
            got = self._body_sel
            if got is not None and (got.start, got.end) == want:
                break

    async def _apply_body_edit(self, new_text: str, a: int, b: int):
        """Put new_text in the body and place the selection a..b (code point indexes)."""
        self.body_field.value = new_text
        self.current.content = new_text
        self._touch()
        self.show_status()
        self.body_field.update()
        await self.body_field.focus()
        want = (index_to_utf16(new_text, a), index_to_utf16(new_text, b))
        for attempt in range(4):
            if attempt:
                self.body_field.selection = ft.TextSelection(base_offset=0, extent_offset=0)
                self.body_field.update()
            self.body_field.selection = ft.TextSelection(base_offset=want[0], extent_offset=want[1])
            self.body_field.update()
            await asyncio.sleep(0.12)
            got = self._body_sel
            if got is not None and (got.start, got.end) == want:
                break

    async def toggle_checklist(self):
        """Ctrl+L: cycle the current line plain -> [ ] -> [x] -> plain."""
        if (
            self.current is None
            or self.settings_open
            or getattr(self, "preview_mode", False)
            or not self._body_focused
            or self._body_sel is None
        ):
            return
        text = self.body_field.value or ""
        pos = utf16_to_index(text, self._body_sel.end)
        new_text, new_pos = cycle_checklist(text, pos)
        if new_text != text:
            await self._apply_body_edit(new_text, new_pos, new_pos)

    def toggle_pin(self, e=None):
        note = self.current
        if note is None:
            return
        note.pinned = not note.pinned   # pinning is not an edit: updated_at stays
        self.schedule_save()
        self.refresh_list()
        self.show_status()

    def _sync_pin_button(self):
        button = self.pin_button
        pinned = self.current is not None and self.current.pinned
        icon = ft.Icons.PUSH_PIN if pinned else ft.Icons.PUSH_PIN_OUTLINED
        tooltip = "Unpin note" if pinned else "Pin note"
        disabled = self.current is None
        if (button.icon, button.tooltip, button.disabled) == (icon, tooltip, disabled):
            return
        button.icon, button.tooltip, button.disabled = icon, tooltip, disabled
        if button.page:
            button.update()

    def _autotitle(self, note: Note | None):
        """If enabled, give an untitled note a title taken from its first line."""
        if note is None or not self.settings.auto_title or note.title.strip():
            return
        title = derive_title(note.content)
        if not title:
            return
        note.title = title
        self.schedule_save()
        if note is self.current:
            self.title_field.value = title
            if self.title_field.page:
                self.title_field.update()

    def on_auto_title_change(self, e):
        self.settings.auto_title = bool(e.control.value)
        save_settings(self.settings.to_dict())

    def open_data_folder(self, e=None):
        open_folder(notes_dir())

    # ---------- data folder ----------
    def _show_message(self, title: str, message: str):
        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text(title),
                content=ft.Text(message),
                actions=[ft.TextButton(content="OK", on_click=lambda _: self.page.pop_dialog())],
            )
        )

    def _confirm(self, title: str, message: str, confirm_label: str, on_confirm):
        def cancel(_):
            self.page.pop_dialog()

        def accept(_):
            self.page.pop_dialog()
            on_confirm()

        self.page.show_dialog(
            ft.AlertDialog(
                modal=True,
                title=ft.Text(title),
                content=ft.Text(message),
                actions=[
                    ft.TextButton(content="Cancel", on_click=cancel),
                    ft.TextButton(content=confirm_label, on_click=accept),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            )
        )

    def _notify(self, text: str):
        self.page.show_dialog(ft.SnackBar(content=ft.Text(text)))

    def open_export_dialog(self, e=None):
        if self.folder_picker is None:
            return
        scope = ft.RadioGroup(
            value="all" if self.current is None else "current",
            content=ft.Column(
                tight=True,
                controls=[
                    ft.Radio(value="current", label="Open note", disabled=self.current is None),
                    ft.Radio(value="all", label=f"All notes ({len(self.notes)})"),
                ],
            ),
        )
        fmt = ft.RadioGroup(
            value="md",
            content=ft.Column(
                tight=True,
                controls=[ft.Radio(value=k, label=v) for k, v in EXPORT_FORMATS.items()],
            ),
        )

        async def go(_):
            self.page.pop_dialog()
            await self._export(scope.value, fmt.value)

        self.page.show_dialog(
            ft.AlertDialog(
                modal=True,
                title=ft.Text("Export"),
                content=ft.Column(
                    tight=True,
                    width=320,
                    controls=[ft.Text("What to export"), scope, ft.Text("Format"), fmt],
                ),
                actions=[
                    ft.TextButton(content="Cancel", on_click=lambda _: self.page.pop_dialog()),
                    ft.Button(content="Export", on_click=go),
                ],
            )
        )

    async def _export(self, scope: str, fmt: str):
        self.save_now()
        notes = [self.current] if scope == "current" and self.current else list(self.notes)
        if not notes:
            self._notify("There are no notes to export.")
            return
        try:
            if fmt == "json" or len(notes) == 1:
                if fmt == "json":
                    name = "leaf-note-export.json" if len(notes) > 1 else f"{safe_filename(notes[0].title)}.json"
                else:
                    name = f"{safe_filename(notes[0].title)}.{fmt}"
                chosen = await self.folder_picker.save_file(
                    dialog_title="Export",
                    file_name=name,
                    allowed_extensions=[fmt],
                )
                if not chosen:
                    return
                target = Path(chosen)
                if len(notes) == 1 and fmt != "json":
                    # single md/txt note: write the one file the user named
                    from transfer import note_to_text
                    target.write_text(note_to_text(notes[0], fmt), encoding="utf-8")
                else:
                    export_notes(notes, target, fmt)
                self._notify(f"Exported to {target.name}")
            else:
                folder = await self.folder_picker.get_directory_path(dialog_title="Export to folder")
                if not folder:
                    return
                count = export_notes(notes, Path(folder), fmt)
                self._notify(f"Exported {count} notes to {folder}")
        except OSError as err:
            self._notify(f"Export failed: {err.strerror or err}")

    async def on_import(self, e=None):
        if self.folder_picker is None:
            return
        files = await self.folder_picker.pick_files(
            dialog_title="Import notes",
            file_type=ft.FilePickerFileType.CUSTOM,
            allowed_extensions=IMPORT_EXTENSIONS,
            allow_multiple=True,
        )
        paths = [Path(f.path) for f in files or [] if f.path]
        if not paths:
            return
        self.save_now()
        self.store.backup(force=True)  # safety copy from before the import
        result = import_files(paths)
        added, updated, skipped = merge_notes(self.notes, result.notes)
        self.save_now()
        self.refresh_list()
        self.refresh_storage_info()
        parts = [f"{added} added"]
        if updated:
            parts.append(f"{updated} updated")
        if skipped:
            parts.append(f"{skipped} unchanged")
        if result.errors:
            parts.append(f"{len(result.errors)} failed ({result.errors[0]})")
        self._notify("Import: " + ", ".join(parts))

    async def on_change_folder(self, e=None):
        chosen = await self.folder_picker.get_directory_path(
            dialog_title="Choose a folder for your notes",
            initial_directory=str(notes_dir()),
        )
        if chosen:
            self.change_notes_folder(Path(chosen))

    def on_reset_folder(self, e=None):
        self.change_notes_folder(default_data_dir())

    def _set_data_dir(self, target: Path):
        """Point the setting at this folder (empty setting = the default folder)."""
        is_default = target.resolve() == default_data_dir().resolve()
        self.settings.data_dir = "" if is_default else str(target)
        save_settings(self.settings.to_dict())
        self.storage_notice = use_notes_dir(self.settings.data_dir)
        self.refresh_storage_info()

    def change_notes_folder(self, target: Path):
        if target.resolve() == notes_dir().resolve():
            # Already using that folder; just make the setting match.
            self._set_data_dir(target)
            self.page.update()
            return
        if not is_usable_folder(target):
            self._show_message(
                "Can't use that folder",
                f"Leaf Note can't write to {target}. Choose another folder.",
            )
            return

        target_file = self.store.data_path(target)
        if self.store.has_data(target):
            found = self.store.count(target)
            if found is None:
                self._show_message(
                    "Can't read that folder's notes",
                    f"{target_file} exists but isn't a readable notes file. "
                    "Choose another folder.",
                )
                return
            self._confirm(
                "Use the notes in that folder?",
                f"{target} already has a notes file with {found} notes. Leaf Note will "
                f"switch to it. Your current {len(self.notes)} notes stay where they are.",
                "Switch",
                lambda: self._use_existing_notes(target),
            )
        else:
            self._confirm(
                "Move your notes?",
                f"Your {len(self.notes)} notes will be copied to {target}. "
                "The old notes file is kept in the old folder (its name contains \"before-move\").",
                "Move notes",
                lambda: self._move_notes(target),
            )

    def _move_notes(self, target: Path):
        self.save_now()  # make sure the old file is up to date
        try:
            self.store.copy_to(self.notes + self.trash, target)
        except OSError as err:
            self._show_message("Couldn't move your notes", f"{err}. Nothing was changed.")
            return
        self.store.retire()
        self._set_data_dir(target)
        self.page.update()

    def _use_existing_notes(self, target: Path):
        self.save_now()  # keep the folder we're leaving up to date
        self._set_data_dir(target)
        loaded = self.store.load()
        self.notes = [n for n in loaded if not n.deleted_at]
        self.trash = [n for n in loaded if n.deleted_at]
        self.current = None
        self.query = ""
        self.search.value = ""
        self.refresh_list()
        self.view_archived = False
        self.refresh_list()
        shown = self._ordered()
        if shown:
            self.select_note(shown[0])
        else:
            self.show_empty()
        self.page.update()
        
    # ---------- theme ----------
    def _is_dark(self) -> bool:
        """True if the app is currently showing dark colours."""
        if self.page.theme_mode == ft.ThemeMode.SYSTEM:
            return getattr(self.page, "platform_brightness", None) == ft.Brightness.DARK
        return self.page.theme_mode == ft.ThemeMode.DARK

    def _sync_theme_icon(self):
        dark = self._is_dark()
        self.theme_button.icon = (
            ft.Icons.LIGHT_MODE_OUTLINED if dark else ft.Icons.DARK_MODE_OUTLINED
        )
        self.theme_button.tooltip = "Switch to light mode" if dark else "Switch to dark mode"

    def set_theme_mode(self, mode: str):
        if mode not in THEME_MODES:
            return
        self.settings.theme_mode = mode
        self.page.theme_mode = FLET_THEME_MODES[mode]
        save_settings(self.settings.to_dict())
        self.theme_group.value = mode
        self._sync_theme_icon()
        self.page.update()

    def on_theme_mode_change(self, e):
        self.set_theme_mode(e.control.value)

    def toggle_theme(self, e=None):
        self.set_theme_mode("light" if self._is_dark() else "dark")

    def apply_theme(self):
        seed = COLOR_THEMES[self.settings.color_theme][1]
        # Flet 1.1 made surfaces neutral by default; TONAL tints them with the seed.
        self.page.theme = ft.Theme(color_scheme_seed=seed, surfaces=ft.ThemeSurfaces.TONAL)
        self.page.dark_theme = ft.Theme(color_scheme_seed=seed, surfaces=ft.ThemeSurfaces.TONAL)

    def set_color_theme(self, key: str):
        if key not in COLOR_THEMES:
            return
        self.settings.color_theme = key
        self.apply_theme()
        self.settings_ui.select_color(key)
        save_settings(self.settings.to_dict())
        self.page.update()

    # ---------- typography ----------
    def apply_typography(self):
        s = self.settings
        args = font_args(s.font_family)
        self.title_field.text_style = ft.TextStyle(size=s.title_font_size, **args)
        self.body_field.text_style = ft.TextStyle(
            size=s.editor_font_size, height=s.line_height, **args
        )
        self.reading_box.max_width = s.reading_width if s.reading_width > 0 else FILL_WIDTH
        # Explicit theme colours: without them the preview text is not tied to the
        # light/dark theme. Colour names resolve at draw time, so a theme switch
        # needs no reapply.
        ink = ft.Colors.ON_SURFACE
        size, line = s.editor_font_size, s.line_height

        def style(scale=1.0, weight=None, **extra):
            return ft.TextStyle(
                size=round(size * scale), height=line if scale == 1.0 else 1.3,
                weight=weight, color=ink, **args, **extra,
            )

        mono = ft.TextStyle(
            size=round(size * 0.9), color=ink,
            font_family="Consolas",
            font_family_fallback=["Menlo", "Monaco", "Courier New", "monospace"],
        )
        box = ft.BoxDecoration(
            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
            border_radius=ft.BorderRadius.all(6),
        )
        self.preview_md.md_style_sheet = ft.MarkdownStyleSheet(
            p_text_style=style(),
            list_bullet_text_style=style(),
            checkbox_text_style=style(),
            blockquote_text_style=style(),
            em_text_style=style(italic=True),
            strong_text_style=style(weight=ft.FontWeight.W_700),
            del_text_style=style(decoration=ft.TextDecoration.LINE_THROUGH),
            a_text_style=ft.TextStyle(
                size=size, height=line, color=ft.Colors.PRIMARY,
                decoration=ft.TextDecoration.UNDERLINE, **args,
            ),
            h1_text_style=style(1.8, ft.FontWeight.W_700),
            h2_text_style=style(1.5, ft.FontWeight.W_700),
            h3_text_style=style(1.25, ft.FontWeight.W_600),
            h4_text_style=style(1.1, ft.FontWeight.W_600),
            h5_text_style=style(1.0, ft.FontWeight.W_600),
            h6_text_style=style(1.0, ft.FontWeight.W_600),
            code_text_style=mono,
            codeblock_decoration=box,
            blockquote_decoration=ft.BoxDecoration(
                bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
                border_radius=ft.BorderRadius.all(4),
            ),
            table_head_text_style=style(weight=ft.FontWeight.W_700),
            table_body_text_style=style(),
        )

    def on_typography_change(self, e):
        """Live preview while a slider is being dragged."""
        view = self.settings_ui
        s = self.settings
        s.editor_font_size = int(view.editor_size_slider.value)
        s.title_font_size = int(view.title_size_slider.value)
        s.line_height = round(float(view.line_height_slider.value), 1)
        s.reading_width = int(view.reading_width_slider.value)
        self.apply_typography()
        view.show_preview(s)
        self.page.update()

    def on_typography_commit(self, e):
        """Save once, when the slider is released."""
        save_settings(self.settings.to_dict())

    def on_font_family_change(self, e):
        key = e.control.value
        if key not in FONT_FAMILIES:
            return
        self.settings.font_family = key
        self.apply_typography()
        self.settings_ui.show_preview(self.settings)
        save_settings(self.settings.to_dict())
        self.page.update()

    def reset_typography(self, e=None):
        self.settings.reset_typography()
        s = self.settings
        self.apply_typography()
        self.settings_ui.set_typography(self.settings)
        save_settings(s.to_dict())
        self.page.update()

    # ---------- window ----------
    def restore_window(self):
        if IS_MOBILE:
            return
        s, w = self.settings, self.page.window
        if s.window_width >= w.min_width and s.window_height >= w.min_height:
            w.width, w.height = s.window_width, s.window_height
        if (
            s.window_left is not None
            and s.window_top is not None
            and position_is_visible(s.window_left, s.window_top)
        ):
            w.left, w.top = s.window_left, s.window_top
        if s.window_maximized:
            w.maximized = True

    def remember_window(self):
        s = self.settings
        s.last_note_id = self.current.id if self.current else ""
        if not IS_MOBILE:
            bounds = get_window_bounds(self.page.title)
            if bounds:
                s.window_maximized = bounds["maximized"]
                if not bounds["maximized"] and not bounds["minimized"]:
                    s.window_width, s.window_height = bounds["width"], bounds["height"]
                    s.window_left, s.window_top = bounds["left"], bounds["top"]
            else:
                # Not Windows, or the window couldn't be found: only the
                # maximized state is reliable here.
                s.window_maximized = bool(self.page.window.maximized)
        save_settings(s.to_dict())

    async def on_window_event(self, e: ft.WindowEvent):
        if e.type == ft.WindowEventType.CLOSE:
            self._autotitle(self.current)
            self.flush()
            self.remember_window()
            await self.page.window.destroy()