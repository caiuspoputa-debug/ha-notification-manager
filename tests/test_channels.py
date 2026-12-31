"""Channel lifecycle without network or a Home Assistant installation."""

import sys
import unittest
from pathlib import Path

sys.path.insert(
    0,
    str(
        Path(__file__).resolve().parents[1]
        / "custom_components"
        / "notification_manager"
    ),
)
from channels import changes, channel_id


def settings(*channels, default="", phone="mobile_app_android"):
    return {
        "phone": phone,
        "channel": default,
        "categories": {
            str(i): {"name": f"Test {i}", "channel": name, "enabled": i == 0}
            for i, name in enumerate(channels)
        },
    }


class ChannelTests(unittest.TestCase):
    def test_reserved_names_never_generate_commands(self):
        opts = settings(
            "",
            "  ",
            "Default",
            "General",
            "Generale",
            "MiScElLaNeOuS",
            "Sensor Worker",
            "Sensor updates",
            "Sensor Sync",
            "Websocket",
            "Websocket Issues",
            "Setări Websocket",
            "High accuracy location",
            "LocalNetworkPermission",
            "Local network access warning",
            "App Database",
            "Location disabled",
            "Downloads",
            "beacon",
            "assist_listening",
            "media_session",
            "Media controls",
            "alarm_stream",
            "Alarm stream max",
        )
        self.assertEqual(changes(settings(), opts), [])
        self.assertEqual(changes(opts, settings()), [])

    def test_android_id_equivalence(self):
        self.assertEqual(channel_id("  Inundație Nord "), "inundație_nord")
        self.assertEqual(changes(settings("Curte Nord"), settings("curte_nord")), [])
        self.assertNotEqual(channel_id("Poartă"), channel_id("Poarta"))
        self.assertNotEqual(channel_id("A  B"), channel_id("A B"))

    def test_add_and_delete(self):
        empty, full = settings(), settings("Curte Nord")
        (create,) = changes(empty, full)
        (delete,) = changes(full, empty)
        self.assertEqual(create.payload("ro")["data"], {"channel": "Curte Nord"})
        self.assertEqual(
            create.payload("ro")["message"], "Categoria „Test 0” a fost creată."
        )
        self.assertEqual(
            delete.payload("en"),
            {
                "message": "remove_channel",
                "data": {"channel": "Curte Nord"},
            },
        )
        self.assertFalse(delete.applicable(settings("curte_nord")))
        self.assertFalse(create.applicable(empty))
        self.assertTrue(delete.applicable(empty))
        self.assertTrue(create.applicable(full))

    def test_shared_channel_and_general(self):
        both = settings("Exterior", "exterior")
        # A disabled category or a custom channel for General still counts.
        self.assertEqual(changes(both, settings("", "exterior")), [])
        self.assertEqual(changes(both, settings(default="Exterior")), [])
        self.assertEqual(changes(settings(default="Exterior"), both), [])
        self.assertEqual(len(changes(both, settings())), 1)

    def test_changes_have_correct_order_and_scope(self):
        before = settings("Hub")
        after = settings("Garden")
        self.assertEqual(
            [(c.channel, c.remove) for c in changes(before, after)],
            [("Garden", False), ("Hub", True)],
        )
        self.assertEqual(
            changes(before, settings("Garden", phone="mobile_app_other")), []
        )
        after["categories"]["0"].update(name="Renamed", limit=20, enabled=False)
        self.assertEqual(changes(settings("Garden"), after), [])
