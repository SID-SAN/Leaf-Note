from dataclasses import asdict, dataclass

SCHEMA_VERSION = 1
THEME_MODES = ("light", "dark", "system")
# key: (display name, seed colour)
COLOR_THEMES = {
    "leaf": ("Leaf", "#329336"),
    "ocean": ("Ocean", "#027CBD"),
    "sunset": ("Sunset", "#E75405"),
    "lavender": ("Lavender", "#7E57C2"),
    "rose": ("Rose", "#DB1860"),
    "mono": ("Mono", "#616161"),
}

@dataclass
class Settings:
    version: int = SCHEMA_VERSION
    theme_mode: str = "light"   # "light" | "dark" | "system"
    color_theme: str = "leaf"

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

        # Future format changes: branch on data.get("version") here.
        return cls(version=SCHEMA_VERSION, theme_mode=mode, color_theme=color)

    def to_dict(self) -> dict:
        return asdict(self)