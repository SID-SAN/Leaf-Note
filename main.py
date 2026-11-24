import flet as ft

from app import LeafNoteApp


def main(page: ft.Page):
    page.title = "Leaf Note"
    page.padding = 0

    page.window.width = 1000
    page.window.height = 700
    page.window.min_width = 360
    page.window.min_height = 500

    LeafNoteApp(page)


ft.run(main)