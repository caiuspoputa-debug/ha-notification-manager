"""Frontend resolves placeholders in descriptions, not in step titles."""

import json
import re
import unittest
from pathlib import Path

ROOT = (
    Path(__file__).resolve().parents[1] / "custom_components" / "notification_manager"
)


class TranslationTests(unittest.TestCase):
    def test_assignment_buttons(self):
        for locale, change, save in [
            ("ro", "Schimbă", "Salvează"),
            ("en", "Change", "Save"),
        ]:
            file = ROOT / "translations" / f"{locale}.json"
            steps = json.loads(file.read_text(encoding="utf-8"))["options"]["step"]
            self.assertEqual(steps["automations"]["submit"], change)
            self.assertEqual(steps["assign"]["submit"], save)

    def test_step_titles_and_placeholders(self):
        default = json.loads((ROOT / "strings.json").read_text(encoding="utf-8"))
        for file in (ROOT / "translations").glob("*.json"):
            language = json.loads(file.read_text(encoding="utf-8"))
            for key in ["config", "options"]:
                for step, source in default[key]["step"].items():
                    translated = language[key]["step"][step]
                    self.assertNotIn("{", source["title"])
                    self.assertNotIn("{", translated["title"])
                    self.assertEqual(
                        sorted(re.findall(r"\{\w+\}", source["description"])),
                        sorted(re.findall(r"\{\w+\}", translated["description"])),
                    )
            menu = language["options"]["step"]["init"]
            self.assertIn("{name}", menu["description"])
            self.assertIn(
                "{name}", language["options"]["step"]["confirm_delete"]["description"]
            )
            if file.stem == "en":
                self.assertEqual(language, default)
