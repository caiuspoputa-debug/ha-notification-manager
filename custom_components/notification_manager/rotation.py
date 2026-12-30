"""Per-destination rotation. No Home Assistant imports or message history."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from copy import deepcopy
from typing import Any


def bypass_rotation(message: str, data: Mapping[str, Any]) -> bool:
    """Preserve existing replacement contracts, phone commands and alerts."""
    if (
        message.strip()
        .lower()
        .startswith(
            (
                "command_",
                "clear_notification",
                "request_location_update",
                "tts",
                "remove_channel",
            )
        )
    ):
        return True
    if "tag" in data or "group" in data:
        return True
    if any(data.get(k) for k in ("persistent", "sticky", "critical", "chronometer")):
        return True
    if any(
        str(data.get(k, "")).lower().startswith("alarm_stream")
        for k in ("channel", "media_stream")
    ):
        return True
    if str(data.get("priority", "")).lower() == "high" and str(data.get("ttl")) == "0":
        return True
    push = data.get("push")
    if isinstance(push, Mapping):
        sound = push.get("sound")
        if isinstance(sound, Mapping) and sound.get("critical"):
            return True
        if str(push.get("interruption-level", "")).lower() in (
            "critical",
            "time-sensitive",
        ):
            return True
    return False


class Rotation:
    """Serialize sends for one phone and advance only after HA accepts a send."""

    def __init__(
        self,
        key: str,
        limit: int,
        saved: Mapping[str, Any] | None,
        persist: Callable[[dict[str, int]], Awaitable[None]],
    ) -> None:
        if not key or limit < 1:
            raise ValueError("Invalid rotation settings")
        self.prefix = "hanm_" + key.lower()
        self.limit = limit
        cursor = saved.get("cursor") if isinstance(saved, Mapping) else None
        self.cursor = cursor % limit if type(cursor) is int and cursor >= 0 else 0
        self._persist = persist
        self._lock = asyncio.Lock()

    async def send(
        self,
        deliver: Callable[[dict[str, Any]], Awaitable[None]],
        message: str,
        title: str | None = None,
        data: Mapping[str, Any] | None = None,
        bypass: bool = False,
    ) -> None:
        options = deepcopy(dict(data or {}))
        payload: dict[str, Any] = {"message": message}
        if title is not None:
            payload["title"] = title
        if bypass or bypass_rotation(message, options):
            if data is not None:
                payload["data"] = options
            # Critical alerts do not wait behind queued ordinary messages.
            await deliver(payload)
            return
        async with self._lock:
            options["tag"] = f"{self.prefix}_{self.cursor + 1}"
            payload["data"] = options
            await deliver(payload)
            self.cursor = (self.cursor + 1) % self.limit
            await self._persist({"cursor": self.cursor})
