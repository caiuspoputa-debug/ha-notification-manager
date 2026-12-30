"""Independent per-phone settings with backwards-compatible 1.0 defaults."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

DEFAULT_TOTAL = 45
GENERAL = "generale"
PRESETS = (
    ("poarta", "Poartă", 10),
    ("frigate", "Frigate", 15),
    ("sonerie", "Sonerie", 5),
    ("sistem", "Sistem", 5),
    ("inundatie", "Inundație", 0),
    ("incendiu", "Incendiu", 0),
)


def normalize(options: Mapping[str, Any]) -> dict[str, Any]:
    """Supply defaults only for legacy entries. Never resurrect a deleted preset."""
    limit = int(options["limit"])
    total = int(options.get("total_limit", max(DEFAULT_TOTAL, limit)))
    if "categories" in options:
        categories = {key: dict(item) for key, item in options["categories"].items()}
    else:
        categories = {}
        free = total - limit
        for key, name, size in PRESETS:
            enabled = size <= free
            categories[key] = {
                "name": name,
                "limit": size,
                "enabled": enabled,
                "channel": name,
            }
            if enabled:
                free -= size
    return {**options, "limit": limit, "total_limit": total, "categories": categories}


def allocated(options: Mapping[str, Any]) -> int:
    """Count ordinary slots only. Zero means no replacement."""
    return options["limit"] + sum(
        item["limit"] for item in options["categories"].values() if item["enabled"]
    )
