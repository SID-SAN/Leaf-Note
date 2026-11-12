import flet as ft


def main(page: ft.Page):
    page.title = "Leaf Note"
    page.theme_mode = ft.ThemeMode.SYSTEM
    page.padding = 0

    page.window.width = 1000
    page.window.height = 700
    page.window.min_width = 700
    page.window.min_height = 500

    page.add(ft.Text("Leaf Note is alive"))


ft.run(main)