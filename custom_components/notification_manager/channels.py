"""Plan Companion channel changes for one phone, never for a whole installation."""

from __future__ import annotations

from dataclasses import dataclass


def channel_id(name: str) -> str:
    """Match Companion's createChannelID, including accents and repeated spaces."""
    return name.strip().lower().replace(" ", "_")


# Companion AppNotifChannels.kt, legacy aliases, Android defaults and alarm streams.
# Keep display names too, in case someone pastes a phone setting into a form.
PROTECTED = frozenset(
    {
        "general",
        "generale",
        "default",
        "miscellaneous",
        "miscellaneous_channel",
        "sensor_worker",
        "sensor_sync",
        "sensor_updates",
        "websocket",
        "websocket_issues",
        "setări_websocket",
        "setari_websocket",
        "high_accuracy_location",
        "app_database",
        "localnetworkpermission",
        "local_network_access_warning",
        "location_disabled",
        "downloads",
        "beacon",
        "assist_listening",
        "media_session",
        "media_controls",
        "alarm_stream",
        "alarm_stream_max",
    }
)


def _custom(options: dict) -> dict[str, tuple[str, str]]:
    # A disabled category still owns its channel, as does a custom General route.
    result = {}
    for item in [options, *options["categories"].values()]:
        name = item.get("channel", "").strip()
        key = channel_id(name)
        if key and key not in PROTECTED:
            result[key] = (name, item.get("name", ""))
    return result


@dataclass(frozen=True)
class ChannelChange:
    channel: str
    category: str
    remove: bool

    def applicable(self, options: dict) -> bool:
        """A retry must never delete a channel another edit has reused."""
        key = channel_id(self.channel)
        return (
            bool(key)
            and key not in PROTECTED
            and ((key in _custom(options)) != self.remove)
        )

    def payload(self, language: str) -> dict:
        if self.remove:
            return {"message": "remove_channel", "data": {"channel": self.channel}}
        ro = language.lower().startswith("ro")
        if self.category:
            message = (
                f"Categoria „{self.category}” a fost creată."
                if ro
                else f"Category “{self.category}” was created."
            )
        else:
            message = (
                f"Canalul „{self.channel}” a fost creat."
                if ro
                else f"Channel “{self.channel}” was created."
            )
        return {
            "title": "HA Notification Manager",
            "message": message,
            "data": {"channel": self.channel},
        }


def changes(before: dict, after: dict) -> list[ChannelChange]:
    """Create first. Never remove a channel on the previous physical phone."""
    if before["phone"] != after["phone"]:
        return []
    old, new = _custom(before), _custom(after)
    return [
        ChannelChange(name, category, False)
        for key, (name, category) in new.items()
        if key not in old
    ] + [
        ChannelChange(name, category, True)
        for key, (name, category) in old.items()
        if key not in new
    ]
