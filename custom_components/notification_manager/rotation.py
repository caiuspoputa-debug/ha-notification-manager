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


class CategoryError(ValueError):
    """A requested category is missing or switched off."""


def _cursor(value: Any, limit: int) -> int:
    return value % limit if limit and type(value) is int and value >= 0 else 0


class Rotation:
    """Serialize sends for one phone and advance only after HA accepts a send."""

    def __init__(
        self,
        key: str,
        limit: int,
        saved: Mapping[str, Any] | None,
        persist: Callable[[dict[str, Any]], Awaitable[None]],
        *,
        categories: Mapping[str, Mapping[str, Any]] | None = None,
        general_channel: str = "",
    ) -> None:
        if not key or limit < 1:
            raise ValueError("Invalid rotation settings")
        self.prefix = "hanm_" + key.lower()
        self.limit = limit
        state = saved if isinstance(saved, Mapping) else {}
        self.cursor = _cursor(state.get("cursor"), limit)
        self.categories = categories or {}
        self.general_channel = general_channel
        previous = state.get("categories")
        if not isinstance(previous, Mapping):
            previous = {}
        self.cursors = {
            key: _cursor(previous.get(key), item["limit"])
            for key, item in self.categories.items()
        }
        self._persist = persist
        self._lock = asyncio.Lock()

    async def send(
        self,
        deliver: Callable[[dict[str, Any]], Awaitable[None]],
        message: str,
        title: str | None = None,
        data: Mapping[str, Any] | None = None,
        bypass: bool = False,
        category: str = "",
    ) -> None:
        item = self.categories.get(category) if category else None
        if category and item is None:
            raise CategoryError("category_unknown")
        if item and not item["enabled"]:
            raise CategoryError("category_disabled")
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
        size = item["limit"] if item else self.limit
        channel = item.get("channel") if item else self.general_channel
        if channel:
            options.setdefault("channel", channel)
        if not size or bypass_rotation(message, options):
            if options or data is not None:
                payload["data"] = options
            await deliver(payload)
            return
        async with self._lock:
            prefix = self.prefix
            position = self.cursor
            if item:
                prefix = f"{self.prefix}_{category}"
                position = self.cursors[category]
                options["group"] = prefix
            options["tag"] = f"{prefix}_{position + 1}"
            payload["data"] = options
            await deliver(payload)
            if item:
                self.cursors[category] = (position + 1) % size
            else:
                self.cursor = (position + 1) % size
            snapshot: dict[str, Any] = {"cursor": self.cursor}
            if self.categories:
                snapshot["categories"] = self.cursors.copy()
            await self._persist(snapshot)
