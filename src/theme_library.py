"""Resolve the bundled Modern Color Schemes roles without changing any swatches."""
from dataclasses import dataclass
import json
from pathlib import Path
import re


MODULE_DIR = Path(__file__).resolve().parent
ASSETS = MODULE_DIR.parent / "assets" if MODULE_DIR.name == "src" else MODULE_DIR
BUNDLE = ASSETS / "modern-color-schemes.json"
SYSTEM = "system-default"

# Keep the widget vocabulary independent of the collection's schema.
TOKENS = dict(
    bg="appBackground", sidebar="navigationBackground", sidebar_text="navigationText",
    sidebar_focus="navigationFocus", panel="surface", alternate_row="alternateSurface",
    elevated="elevatedSurface", input="inputBackground", input_text="inputText",
    input_border="inputBorder", placeholder="placeholder", text="primaryText",
    muted="secondaryText", disabled="disabledText", border="decorativeBorder",
    strong="controlBorder", selected_border="selectedBorder", focus="focusIndicator",
    button="primaryAction", button_text="onPrimaryAction", hover="primaryHover",
    hover_text="onPrimaryHover", pressed="primaryPressed", pressed_text="onPrimaryPressed",
    secondary_button="secondaryAction", secondary_button_text="onSecondaryAction",
    select="selectedBackground", selected="selectedForeground", accent="linkText",
    link_hover="linkHover", overlay="modalScrim", detail="graphicAccent",
    success_bg="successBackground", success="successForeground",
    warn_bg="warningBackground", warn="warningForeground",
    error_bg="errorBackground", error="errorForeground",
    information_bg="informationBackground", information="informationForeground",
)


@dataclass(frozen=True)
class Theme:
    id: str
    name: str
    dark: bool
    swatches: tuple[str, ...]
    roles: dict[str, str]
    scrim_opacity: float
    description: str


def parse_theme(item):
    key, name = item["id"], item["name"]
    mode = item["appearance"]
    swatches = item["swatches"]
    opacity = item["treatments"]["scrimOpacity"]
    if (item["schemaVersion"] != 2 or mode not in ("light", "dark")
            or key == SYSTEM or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", key)
            or not isinstance(name, str) or not name.strip() or not name.isprintable()
            or not isinstance(swatches, dict) or not swatches
            or not all(re.fullmatch(r"#[0-9a-fA-F]{6}", value) for value in swatches.values())
            or type(opacity) not in (int, float) or not 0 <= opacity <= 1):
        raise ValueError("Invalid theme metadata or swatches")
    roles = {role: swatches[item["roles"][role]] for role in TOKENS.values()}
    description = item.get("description")
    return Theme(key, name, mode == "dark", tuple(swatches.values()), roles, opacity,
                 description if isinstance(description, str) else "")


def load_themes():
    try:
        collection = json.loads(BUNDLE.read_text(encoding="utf-8-sig"))
        if collection["schemaVersion"] != 2 or not isinstance(collection["themes"], list):
            return {}
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        return {}

    themes = {}
    for item in collection["themes"]:
        try:
            theme = parse_theme(item)
        except (ValueError, TypeError, KeyError):
            continue  # A broken entry must not prevent using the rest of the collection.
        themes.setdefault(theme.id, theme)
    return themes
