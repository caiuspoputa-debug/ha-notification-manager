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
        self.assertEqual(self.history[4], {"tag": "hanm_one_2"})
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
        self.assertEqual(self.save.await_count, 1)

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
