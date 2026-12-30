"""Unit tests for delivery, protection and reuse of notification tags."""

import asyncio
import sys
import unittest
from copy import deepcopy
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
from rotation import Rotation


class TestRotation(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.sent = []
        self.saved = []
        self.rot = Rotation("A", 3, None, self.save)

    async def save(self, data):
        self.saved.append(data)

    async def deliver(self, payload):
        await asyncio.sleep(0)
        self.sent.append(payload)

    async def test_independent_tags_and_reuse(self):
        other = Rotation("B", 3, None, AsyncMock())
        for i in range(4):
            await self.rot.send(self.deliver, str(i))
        await other.send(self.deliver, "other")
        self.assertEqual(
            [p["data"]["tag"] for p in self.sent],
            ["hanm_a_1", "hanm_a_2", "hanm_a_3", "hanm_a_1", "hanm_b_1"],
        )
        self.assertEqual(self.saved, [{"cursor": i} for i in (1, 2, 0, 1)])

    async def test_persistence(self):
        await self.rot.send(self.deliver, "1")
        restored = Rotation("A", 3, self.saved[-1], self.save)
        await restored.send(self.deliver, "2")
        self.assertEqual(self.sent[-1]["data"]["tag"], "hanm_a_2")
        self.assertEqual(Rotation("A", 1, self.saved[-1], self.save).cursor, 0)

    async def test_concurrent(self):
        await asyncio.gather(*(self.rot.send(self.deliver, str(i)) for i in range(20)))
        self.assertEqual([p["message"] for p in self.sent], [str(i) for i in range(20)])
        self.assertEqual(
            [p["data"]["tag"] for p in self.sent],
            [f"hanm_a_{i % 3 + 1}" for i in range(20)],
        )

    async def test_failed_service(self):
        with self.assertRaises(RuntimeError):
            await self.rot.send(AsyncMock(side_effect=RuntimeError), "failure")
        self.assertEqual(self.saved, [])
        await self.rot.send(self.deliver, "retry")
        self.assertEqual(self.sent[0]["data"]["tag"], "hanm_a_1")

    async def test_rich_content(self):
        data = {
            "image": "/local/photo.jpg",
            "actions": [{"action": "OPEN", "title": "Open"}],
        }
        initial = deepcopy(data)
        await self.rot.send(self.deliver, "body", "title", data)
        self.assertEqual(data, initial)
        self.assertEqual(
            self.sent[0],
            {
                "title": "title",
                "message": "body",
                "data": {**initial, "tag": "hanm_a_1"},
            },
        )

    async def test_protected(self):
        for data in (
            {"tag": "original"},
            {"group": "room"},
            {"sticky": True},
            {"persistent": True},
            {"push": {"sound": {"critical": 1}}},
            {"push": {"interruption-level": "time-sensitive"}},
            {"priority": "high", "ttl": 0},
            {"channel": "alarm_stream"},
            {"media_stream": "alarm_stream_max"},
        ):
            await self.rot.send(self.deliver, "protected", data=data)
            self.assertEqual(self.sent[-1]["data"], data)
        for msg in (
            "command_activity",
            "clear_notification",
            "TTS",
            "request_location_update",
        ):
            await self.rot.send(self.deliver, msg)
            self.assertEqual(self.sent[-1], {"message": msg})
        await self.rot.send(self.deliver, "manual", bypass=True)
        self.assertEqual(self.sent[-1], {"message": "manual"})
        self.assertEqual(self.saved, [])

    async def test_config(self):
        with self.assertRaises(ValueError):
            Rotation("A", 0, None, self.save)
        for invalid in (None, {}, {"cursor": -1}, {"cursor": True}, {"cursor": "bad"}):
            self.assertEqual(Rotation("A", 3, invalid, self.save).cursor, 0)
