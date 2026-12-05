from dataclasses import asdict, dataclass

SCHEMA_VERSION = 1

THEME_MODES = ("light", "dark", "system")

# key: (display name, seed colour)
COLOR_THEMES = {
    "leaf": ("Leaf", "#2E7D32"),
    "ocean": ("Ocean", "#0277BD"),
    "sunset": ("Sunset", "#E65100"),
    "lavender": ("Lavender", "#7E57C2"),
    "rose": ("Rose", "#D81B60"),
    "mono": ("Mono", "#616161"),
}

# key: (display name, first-choice font, fallback fonts); None means the system default
FONT_FAMILIES = {
    "default": ("System default", None, []),
    "sans": ("Sans-serif", "Arial", ["Roboto", "Noto Sans", "sans-serif"]),
    "serif": ("Serif", "Georgia", ["Times New Roman", "Noto Serif", "serif"]),
    "mono": ("Monospace", "Consolas", ["Courier New", "Roboto Mono", "monospace"]),
}


def font_args(key: str) -> dict:
    """Keyword arguments for ft.TextStyle that select this font choice."""
    _label, family, fallback = FONT_FAMILIES[key]
    if family is None:
        return {}
    return {"font_family": family, "font_family_fallback": list(fallback)}

# (min, max) for each numeric typography setting
EDITOR_FONT_SIZE = (12, 28)
TITLE_FONT_SIZE = (16, 40)
LINE_HEIGHT = (1.0, 2.0)
READING_WIDTH = (0, 1200)  # 0 means fill the window


def _number(value, bounds, default, kind):
    """Convert to int/float, falling back to the default and clamping to bounds."""
    try:
        number = kind(value)
    except (TypeError, ValueError):
        return default
    low, high = bounds
    return max(low, min(high, number))


@dataclass
class Settings:
    version: int = SCHEMA_VERSION
    theme_mode: str = "light"   # "light" | "dark" | "system"
    color_theme: str = "leaf"
    font_family: str = "default"
    editor_font_size: int = 16
    title_font_size: int = 24
    line_height: float = 1.4
    reading_width: int = 0
    data_dir: str = ""

    @classmethod
    def from_dict(cls, data: dict | None) -> "Settings":
        """Build settings from stored data, repairing anything missing or invalid."""
        data = data if isinstance(data, dict) else {}
        defaults = cls()

        # "theme" is the key used before v0.2.0.
        mode = data.get("theme_mode", data.get("theme"))
        if mode not in THEME_MODES:
            mode = defaults.theme_mode

        color = data.get("color_theme")
        if color not in COLOR_THEMES:
            color = defaults.color_theme

        font = data.get("font_family")
        if font not in FONT_FAMILIES:
            font = defaults.font_family

        data_dir = data.get("data_dir", "")
        data_dir = data_dir.strip() if isinstance(data_dir, str) else ""

        # Future format changes: branch on data.get("version") here.
        return cls(
            version=SCHEMA_VERSION,
            theme_mode=mode,
            color_theme=color,
            font_family=font,
            data_dir=data_dir,
            editor_font_size=_number(
                data.get("editor_font_size"), EDITOR_FONT_SIZE, defaults.editor_font_size, int
            ),
            title_font_size=_number(
                data.get("title_font_size"), TITLE_FONT_SIZE, defaults.title_font_size, int
            ),
            line_height=_number(
                data.get("line_height"), LINE_HEIGHT, defaults.line_height, float
            ),
            reading_width=_number(
                data.get("reading_width"), READING_WIDTH, defaults.reading_width, int
            ),
        )

    def to_dict(self) -> dict:
        return asdict(self)

    def reset_typography(self) -> None:
        defaults = Settings()
        self.font_family = defaults.font_family
        self.editor_font_size = defaults.editor_font_size
        self.title_font_size = defaults.title_font_size
        self.line_height = defaults.line_height
        self.reading_width = defaults.reading_width