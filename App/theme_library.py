"""Load the bundled Modern Color Schemes collection for the appearance picker."""
import json
from pathlib import Path
import re


BUNDLE = Path(__file__).with_name("ThemeLibrary") / "modern-color-schemes-2.0.0.json"
SYSTEM = "system-default"

# Tk color names mapped to the collection's semantic roles.
ROLE_TOKENS = dict(
    bg="appBackground", sidebar="navigationBackground", sidebar_text="navigationText",
    sidebar_focus="navigationFocus", panel="surface", alternate_row="alternateSurface",
    elevated="elevatedSurface", input="inputBackground", input_text="inputText",
    input_border="inputBorder", text="primaryText", caption="primaryText",
    secondary="secondaryText", muted="secondaryText", disabled="disabledText",
    border="decorativeBorder", strong="controlBorder", selected_border="selectedBorder",
    button="primaryAction", button_text="onPrimaryAction", hover="primaryHover",
    hover_text="onPrimaryHover", pressed="primaryPressed", pressed_text="onPrimaryPressed",
    secondary_button="secondaryAction", secondary_button_text="onSecondaryAction",
    detail="graphicAccent", focus="focusIndicator", select="selectedBackground",
    selected="selectedForeground", accent="linkText", success="successForeground",
    warn="warningForeground", error="errorForeground", information="informationForeground",
    overlay="modalScrim",
)


class ThemeLibrary:
    def __init__(self, path=BUNDLE):
        self.palettes = {}
        self.families = {}
        try:
            collection = json.loads(path.read_text(encoding="utf-8-sig"))
            if collection["schemaVersion"] not in (1, 2) or not isinstance(collection["themes"], list):
                return
        except (OSError, ValueError, KeyError, TypeError):
            return
        for item in collection["themes"]:
            try:
                key = item["id"]
                family_id = item.get("familyId", key)
                mode = item["appearance"]
                if (item["schemaVersion"] != collection["schemaVersion"] or key == SYSTEM or key in self.palettes
                        or not all(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value) for value in (key, family_id))
                        or mode not in ("light", "dark")
                        or not all(isinstance(item[k], str) and item[k].strip() for k in ("name", "description"))):
                    continue
                swatches = item["swatches"]
                if not all(re.fullmatch(r"#[0-9A-Fa-f]{6}", color) for color in swatches.values()):
                    continue
                colors = {role: swatches[item["roles"][token]] for role, token in ROLE_TOKENS.items()}
                opacity = item["treatments"]["scrimOpacity"]
                if type(opacity) not in (float, int) or not 0 <= opacity <= 1:
                    continue
                family = self.families.setdefault(family_id, {})
                if mode in family:
                    continue
                self.palettes[key] = dict(item, familyId=family_id, colors=colors)
                family[mode] = key
            except (KeyError, TypeError, AttributeError):
                continue

    def resolve(self, choice, dark):
        if isinstance(choice, str) and choice.startswith("family:"):
            choice = self.families.get(choice[7:], {}).get("dark" if dark else "light")
        return self.palettes.get(choice) if isinstance(choice, str) else None
