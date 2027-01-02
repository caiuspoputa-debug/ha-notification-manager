"""Exercise multi-category rotation without a Home Assistant server."""

import asyncio
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

sys.path.insert(
    0,
    str(
        Path(__file__).resolve().parents[1]
        / "custom_components"
        / "notification_manager"
    ),
)
from categories import allocated, normalize
from rotation import CategoryError, Rotation


class CategoryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.opts = normalize({"phone": "mobile_app_sample", "limit": 3})
        self.cats = self.opts["categories"]
        self.history = []
        self.save = AsyncMock()
        self.cats["poarta"]["limit"] = 2
        self.manager = Rotation(
            "one", 3, {"cursor": 1}, self.save, categories=self.cats
        )

    async def record(self, payload):
        await asyncio.sleep(0)
        self.history.append(payload.get("data", {}))

    def test_budget_and_legacy_settings(self):
        for size in range(1, 101):
            opts = normalize({"limit": size})
            self.assertLessEqual(allocated(opts), opts["total_limit"])
            self.assertEqual(opts["limit"], size)
        self.assertEqual(allocated(normalize({"limit": 3})), 38)
        self.assertEqual(normalize({"limit": 3, "categories": {}})["categories"], {})

    async def test_namespaces_and_restore(self):
        for k in ("poarta", "sistem", "poarta", "poarta", ""):
            await self.manager.send(self.record, "body", category=k)
        self.assertEqual(self.history[0]["tag"], self.history[3]["tag"])
        self.assertNotEqual(self.history[0]["tag"], self.history[2]["tag"])
        self.assertNotEqual(self.history[0]["group"], self.history[1]["group"])
        self.assertEqual(self.history[4], {"tag": "hanm_one_2", "group": "hanm_one"})
        restored = Rotation(
            "one", 3, self.save.await_args.args[0], self.save, categories=self.cats
        )
        self.assertEqual(restored.cursor, 2)
        self.assertEqual(restored.cursors["poarta"], 1)
        self.assertEqual(restored.cursors["sistem"], 1)
        other = Rotation("two", 3, None, self.save, categories=self.cats)
        await other.send(self.record, "body", category="poarta")
        self.assertNotEqual(self.history[0]["group"], self.history[-1]["group"])

    async def test_channels_and_protection(self):
        await self.manager.send(
            self.record, "body", category="poarta", data={"channel": "Other"}
        )
        self.assertEqual(self.history[-1]["channel"], "Other")
        for data in (
            {"tag": "custom"},
            {"group": "custom"},
            {"channel": "alarm_stream"},
            {"push": {"sound": {"critical": 1}}},
        ):
            await self.manager.send(self.record, "body", category="poarta", data=data)
            self.assertEqual(self.history[-1], data)
        await self.manager.send(self.record, "alert", category="incendiu")
        self.assertNotIn("tag", self.history[-1])
        self.assertEqual(self.history[-1]["group"], "hanm_one_incendiu")
        self.assertEqual(self.save.await_count, 1)

    async def test_heating_high_priority_shares_the_normal_three_slots(self):
        self.cats["heating"] = {"limit": 3, "enabled": True, "channel": "Heating"}
        manager = Rotation("a", 3, None, self.save, categories=self.cats)
        urgent = {"priority": "high", "ttl": 0}
        for title, data in (
            ("Boiler stopped", {}),
            ("Boiler started", urgent),
            ("Heating zone", {}),
            ("Boiler started", {"priority": "high", "ttl": "0"}),
        ):
            await manager.send(self.record, "status", title, data, category="heating")
        self.assertEqual(urgent, {"priority": "high", "ttl": 0})
        self.assertEqual(
            [d["tag"] for d in self.history],
            [f"hanm_a_heating_{i}" for i in (1, 2, 3, 1)],
        )
        self.assertEqual({d["group"] for d in self.history}, {"hanm_a_heating"})
        self.assertEqual({d["channel"] for d in self.history}, {"Heating"})
        self.assertEqual([d["priority"] for d in self.history[1::2]], ["high", "high"])
        self.assertEqual([d["ttl"] for d in self.history[1::2]], [0, "0"])
        self.assertEqual(manager.cursor, 0)
        self.assertEqual(self.save.await_count, 4)

    async def test_noncritical_flags_preserve_rich_data_and_phone_channel(self):
        for flag in (
            {"sticky": True},
            {"persistent": True},
            {"chronometer": True},
            {"push": {"interruption-level": "time-sensitive"}},
            {"critical": "false"},
            {"push": {"sound": {"critical": "0"}}},
        ):
            data = {
                **flag,
                "priority": "high",
                "ttl": 0,
                "channel": "Gate Silent",
                "image": "/local/example.jpg",
                "actions": [{"action": "LIVE", "title": "Live"}],
            }
            await self.manager.send(self.record, "urgent", data=data, category="poarta")
            options = self.history[-1].copy()
            self.assertEqual(options.pop("group"), "hanm_one_poarta")
            self.assertIn(
                options.pop("tag"), {"hanm_one_poarta_1", "hanm_one_poarta_2"}
            )
            self.assertEqual(options, data)

    async def test_critical_alerts_never_advance_the_cursor(self):
        for flag in (
            {"critical": True},
            {"critical": "1"},
            {"channel": "alarm_stream"},
            {"media_stream": "alarm_stream_max"},
            {"push": {"sound": {"critical": 1}}},
            {"push": {"interruption-level": "critical"}},
        ):
            data = {"priority": "high", "ttl": 0, **flag}
            await self.manager.send(self.record, "alarm", data=data, category="poarta")
            self.assertEqual(self.history[-1], data)
        self.cats["sistem"]["channel"] = "alarm_stream"
        await self.manager.send(
            self.record, "alarm", data={"ttl": 0, "priority": "high"}, category="sistem"
        )
        self.assertEqual(
            self.history[-1], {"ttl": 0, "priority": "high", "channel": "alarm_stream"}
        )
        self.save.assert_not_awaited()

    async def test_high_priority_caller_overrides_and_commands(self):
        for message, extra, bypass in (
            ("gate", {"tag": "event-id", "channel": "Gate Silent"}, False),
            ("custom", {"group": "other"}, False),
            ("custom", {}, True),
            ("remove_channel", {"channel": "Other"}, False),
        ):
            data = {"priority": "high", "ttl": 0, **extra}
            await self.manager.send(
                self.record, message, data=data, category="poarta", bypass=bypass
            )
            self.assertEqual(self.history[-1], data)
        self.save.assert_not_awaited()

    async def test_disabled_unknown_and_failed_send(self):
        self.cats["poarta"]["enabled"] = False
        for key in ("poarta", "missing"):
            with self.assertRaises(CategoryError):
                await self.manager.send(self.record, "text", category=key)
        with self.assertRaises(RuntimeError):
            await self.manager.send(
                AsyncMock(side_effect=RuntimeError), "text", category="sistem"
            )
        self.assertEqual(self.history, [])
        self.save.assert_not_awaited()
        self.assertEqual(self.manager.cursors["sistem"], 0)

    async def test_parallel_sends_share_one_persistent_snapshot(self):
        await asyncio.gather(
            *(
                self.manager.send(
                    self.record, str(i), category="poarta" if i % 2 else "sistem"
                )
                for i in range(22)
            )
        )
        state = self.save.await_args.args[0]
        self.assertEqual(state["categories"]["poarta"], 1)
        self.assertEqual(state["categories"]["sistem"], 1)
        self.assertEqual(state["cursor"], 1)
        self.assertEqual(
            self.save.await_args_list[0].args[0]["categories"]["poarta"], 0
        )
