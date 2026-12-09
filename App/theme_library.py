"""Read the packaged Personal Theme Library v1 contract once at startup."""
import json
from pathlib import Path
import re


BUNDLE = Path(__file__).with_name("ThemeLibrary")
SYSTEM = "system-default"
VERSION = "1.0.0"

# Tk roles paired with their library tokens. Native widgets accept opaque RGB;
# modal windows receive the overlay's final byte separately as window opacity.
ROLE_TOKENS = dict(bg="background", panel="surface", sidebar="surfaceSecondary", input="surfaceSecondary",
                   alternate_row="surfaceElevated", elevated="surfaceElevated", text="textPrimary",
                   caption="textPrimary", secondary="textSecondary", muted="textSecondaryAccessible",
                   disabled="textDisabled", border="border", strong="borderStrong", button="accentPrimary",
                   hover="accentHover", pressed="accentActive", button_text="accentForeground",
                   detail="accentSecondary", focus="focusRing", select="selectionBackground",
                   selected="textPrimary", accent="information", success="success", warn="warning",
                   error="error", information="information")

def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


class ThemeLibrary:
    def __init__(self, directory=BUNDLE):
        self.palettes = {}
        self.families = {}
        try:
            catalog = read_json(directory / "catalog.json")
            schema = read_json(directory / "schema/theme.schema.json")["properties"]
            if catalog["schemaVersion"] != VERSION or schema["schemaVersion"]["const"] != VERSION:
                return
            entries = catalog["themes"]
            token_specs = schema["tokens"]["properties"]
            if set(token_specs) != set(ROLE_TOKENS.values()) | {"overlay"}:
                return
            id_pattern = schema["id"]["pattern"]
        except (OSError, ValueError, KeyError, TypeError):
            return
        for entry in entries if isinstance(entries, list) else ():
            try:
                key = entry["id"]
                if not re.fullmatch(id_pattern, key) or entry["path"] != f"themes/{key}.json":
                    continue
                item = read_json(directory / entry["path"])
                if (item["id"] != key or item["schemaVersion"] != VERSION or
                        not re.fullmatch(id_pattern, item["familyId"]) or item["appearance"] not in ("light", "dark") or
                        not all(isinstance(item[k], str) and item[k].strip() for k in ("name", "description"))):
                    continue
                tokens = item["tokens"]
                if tokens.keys() != token_specs.keys() or not all(
                        re.fullmatch(spec["pattern"], tokens[token]) for token, spec in token_specs.items()):
                    continue
                family = self.families.setdefault(item["familyId"], {})
                if key in self.palettes or item["appearance"] in family:
                    continue
                self.palettes[key] = item
                family[item["appearance"]] = key
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                continue

    def resolve(self, choice, dark):
        if isinstance(choice, str) and choice.startswith("family:"):
            choice = self.families.get(choice[7:], {}).get("dark" if dark else "light")
        return self.palettes.get(choice) if isinstance(choice, str) else None
