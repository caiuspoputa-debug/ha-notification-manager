"""Check actual YAML edits without touching a Home Assistant installation."""

import sys
import unittest
from pathlib import Path

import yaml

sys.path.insert(
    0,
    str(
        Path(__file__).resolve().parents[1]
        / "custom_components"
        / "notification_manager"
    ),
)
from associations import AssociationError, groups, parse, patch


def send(to="notify.alpha", cat="generale", channel=None):
    data = {"message": "event", "category": cat}
    if channel:
        data["data"] = {
            "channel": channel,
            "actions": [{"action": "URI", "uri": "/live"}],
            "image": "/local/event.jpg",
            "tag": "{{ trigger.id }}",
        }
    return {
        "action": "notification_manager.send",
        "target": {"entity_id": to},
        "data": data,
    }


def doc(*steps):
    return yaml.safe_dump(
        [{"id": "test", "alias": "Cameră", "actions": list(steps)}],
        sort_keys=False,
        allow_unicode=True,
    )


def routes(text, who="notify.alpha"):
    return groups(parse(text), who)


class MappingTests(unittest.TestCase):
    def test_silent_branch_isolated(self):
        text = doc(
            send("notify.beta"),
            {
                "choose": [{"sequence": [send(cat="night", channel="Silent")]}],
                "default": [send(cat="day", channel="Day")],
            },
        )
        group = next(r for r in routes(text) if r.category == "day")
        result, _ = patch(text, group, "front")
        self.assertEqual(result, text.replace("category: day", 'category: "front"'))
        self.assertEqual(
            [r.category for r in routes(result, "notify.beta")], ["generale"]
        )
        self.assertEqual({r.category for r in routes(result)}, {"front", "night"})

    def test_shared_and_template(self):
        target = "{{ repeat.item }}"
        fallback = "{{ 'custom' if enabled else 'generale' }}"
        text = doc(
            {
                "repeat": {
                    "for_each": ["notify.alpha", "notify.beta"],
                    "sequence": [{"if": [], "then": [send(target, fallback)]}],
                }
            }
        )
        x, _ = patch(text, routes(text)[0], "first")
        self.assertEqual(routes(x, "notify.beta")[0].category, fallback)
        y, _ = patch(x, routes(x, "notify.beta")[0], "second")
        self.assertEqual(routes(y)[0].category, "first")
        z, _ = patch(y, routes(y)[0], None)
        self.assertEqual(routes(z, "notify.beta")[0].category, "second")
        self.assertEqual(routes(z)[0].category, fallback)

    def test_alias_or_duplicates_rejected(self):
        for text in [
            "- &a {id: test}\n- *a\n",
            "- id: test\n  id: b\n",
            "- id: !secret test\n",
        ]:
            with self.assertRaises(AssociationError):
                parse(text)

    def test_edit_conflict(self):
        text = doc(send())
        with self.assertRaisesRegex(AssociationError, "changed"):
            patch(text.replace("event", "updated"), routes(text)[0], "other")

    def test_nested_and_missing_category(self):
        step = send()
        del step["data"]["category"]
        text = "# header\n" + doc(
            {"parallel": [step, {"sequence": [send()]}]},
            {"action": "notify.send_message", "data": {"message": "x"}},
        )
        text = text.replace("message: event", "message: event # keep")
        self.assertEqual(len(routes(text)), 1)
        route = routes(text)[0]
        self.assertEqual(len(route.paths), 2)
        edited, _ = patch(text, route, "weather")
        self.assertTrue(edited.startswith("# header"))
        self.assertEqual(edited.count("# keep"), 2)
        self.assertEqual(len(routes(edited)), 1)
        self.assertEqual(routes(edited)[0].category, "weather")

    def test_disabled_and_new(self):
        a = send()
        a["enabled"] = False
        text = doc(a)
        self.assertEqual(len(routes(text)), 1)
        self.assertEqual(routes(text, "notify.beta"), [])
        self.assertEqual(
            len(routes(text + doc(send()).replace("id: test", "id: second"))), 2
        )
