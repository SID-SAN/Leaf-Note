"""The note a brand-new install starts with."""
from models import Note

WELCOME_TITLE = "Welcome to Leaf Note"

WELCOME_BODY = """Your notes are saved automatically as you type. There is no save button.

A few things worth knowing:

- Ctrl+N starts a new note, Ctrl+F jumps to search, Ctrl+, opens Settings.
- Notes are Markdown: Ctrl+B bold, Ctrl+I italic, Ctrl+K link, Ctrl+E preview.
- Pin a note with the pin icon to keep it at the top of the list.
- Sort the list with the sort icon next to the search box.
- Deleting a note can be undone for a few seconds.
- Settings has themes, colours and fonts, and lets you choose the folder your notes live in.
- Settings > Data can export your notes as Markdown, text or JSON, and import them back.
- Backups of your notes are kept automatically in a backups folder.

Delete this note whenever you like.
"""


def welcome_note() -> Note:
    return Note(title=WELCOME_TITLE, content=WELCOME_BODY)
