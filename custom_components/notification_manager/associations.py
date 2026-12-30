"""Discover managed actions and patch only the selected category in UI YAML."""

from __future__ import annotations

import json
import re
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256

import yaml

BaseLoader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
PathKey = tuple[str | int, ...]
DEFAULT = "generale"
SERVICE = "notification_manager.send"
OVERRIDES = "category_by_target"


class AssociationError(Exception):
    """A safe, translatable reason to stop the edit."""


class Loader(BaseLoader):
    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep)
        if len(result) != len(node.value):
            raise AssociationError("unsafe_file")
        return result


@dataclass(frozen=True)
class Group:
    uid: str
    name: str
    target: str
    category: str
    channel: str
    paths: tuple[PathKey, ...]
    revision: str
    shared: bool
    overridden: bool


def _fingerprint(item):
    return sha256(
        json.dumps(item, default=str, ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def _targets(value):
    if isinstance(value, str):
        return [value]
    if isinstance(value, list) and all(isinstance(s, str) for s in value):
        return value
    return []


def _find(block, target, path, repeat=()):
    """Walk only script sequences. Never interpret a push button as an HA service."""
    if isinstance(block, list):
        for i, sub in enumerate(block):
            yield from _find(sub, target, (*path, i), repeat)
        return
    if not isinstance(block, dict):
        return
    if block.get("action", block.get("service")) == SERVICE:
        payload = block.get("data")
        if not isinstance(payload, dict):
            return
        to = block.get("target", {})
        if not isinstance(to, dict):
            return
        entities = _targets(
            to.get("entity_id", block.get("entity_id", payload.get("entity_id")))
        )
        loop = len(entities) == 1 and re.fullmatch(
            r"\s*{{\s*repeat\.item\s*}}\s*", entities[0]
        )
        if loop:
            entities = list(repeat)
        if target not in entities:
            return
        original = payload.get("category") or DEFAULT
        overrides = payload.get(OVERRIDES, {})
        if not isinstance(original, str) or not isinstance(overrides, dict):
            return
        current = overrides.get(target) or original
        if not isinstance(current, str):
            return
        explicit = payload.get("data", {})
        channel = explicit.get("channel", "") if isinstance(explicit, dict) else ""
        shared = bool(
            loop
            or len(entities) > 1
            or "{{" in original
            or "{%" in original
            or overrides
            or set(to) - {"entity_id"}
        )
        yield (
            (*path, "data"),
            (current, str(channel), shared, bool(overrides.get(target)), original),
        )
        return
    for key in ("sequence", "choose", "default", "then", "else", "parallel"):
        if key in block:
            yield from _find(block[key], target, (*path, key), repeat)
    rep = block.get("repeat")
    if isinstance(rep, dict):
        yield from _find(
            rep.get("sequence"),
            target,
            (*path, "repeat", "sequence"),
            _targets(rep.get("for_each")),
        )


def groups(records, target):
    """Derive the current associations on every visit, including disabled automations."""
    counts = Counter(
        a.get("id")
        for a in records
        if isinstance(a, dict) and isinstance(a.get("id"), str)
    )
    result = []
    for a in records:
        if (
            not isinstance(a, dict)
            or not isinstance(uid := a.get("id"), str)
            or not uid
            or counts[uid] != 1
        ):
            continue
        key = "actions" if "actions" in a else "action"
        found = {}
        for path, fields in _find(a.get(key), target, (key,)):
            found.setdefault(fields, []).append(path)
        for (category, channel, shared, overridden, _), paths in found.items():
            result.append(
                Group(
                    uid,
                    str(a.get("alias") or uid),
                    target,
                    category,
                    channel,
                    tuple(paths),
                    _fingerprint(a),
                    shared,
                    overridden,
                )
            )
    return sorted(
        result, key=lambda g: (g.category != DEFAULT, g.name.casefold(), g.channel)
    )


def parse(text):
    """Only plain mappings/lists. Do not resolve HA secrets or file includes."""
    try:
        # A scalar behind an alias might affect an unrelated action as well.
        if any(
            isinstance(event, yaml.AliasEvent)
            for event in yaml.parse(text, Loader=BaseLoader)
        ):
            raise AssociationError("unsafe_file")
        records = yaml.load(text, Loader=Loader)
    except (ValueError, TypeError, yaml.YAMLError, RecursionError) as err:
        raise AssociationError("unsafe_file") from err
    if records is None:
        return []
    if not isinstance(records, list) or not all(isinstance(a, dict) for a in records):
        raise AssociationError("unsafe_file")
    return records


def _node(node, key):
    if isinstance(key, int) and isinstance(node, yaml.SequenceNode):
        return node.value[key]
    if isinstance(node, yaml.MappingNode):
        return next(v for k, v in node.value if k.value == key)
    raise AssociationError("unsafe_file")


def _edit(text, node, key, value):
    """Return one splice, preserving surrounding comments, whitespace and templates."""
    if not isinstance(node, yaml.MappingNode):
        raise AssociationError("unsafe_file")
    rendered = json.dumps(value, ensure_ascii=False)
    if any(k.value == key for k, _ in node.value):
        val = _node(node, key)
        if not isinstance(val, yaml.ScalarNode) or val.style in ("|", ">"):
            raise AssociationError("unsafe_file")
        return val.start_mark.index, val.end_mark.index, rendered
    if node.flow_style:
        i = node.start_mark.index + 1
        return i, i, f"{key}: {rendered}" + (", " if node.value else "")
    first = node.value[0][0].start_mark
    newline = "\r\n" if "\r\n" in text else "\n"
    return first.index, first.index, f"{key}: {rendered}{newline}" + " " * first.column


def patch(text, selected, category):
    """Return a new document and the edited automation. Reject stale or ambiguous edits."""
    records = parse(text)
    if selected not in groups(records, selected.target):
        raise AssociationError("changed")
    if category is not None and not re.fullmatch("[a-z0-9_]+", category):
        raise AssociationError("category_missing")
    if category is None and not selected.overridden:
        raise AssociationError("changed")
    index = next(i for i, a in enumerate(records) if a.get("id") == selected.uid)
    root = yaml.compose(text, Loader=BaseLoader)
    expected = deepcopy(records[index])
    edits = []
    for path in selected.paths:
        node = _node(root, index)
        data = expected
        for key in path:
            node = _node(node, key)
            data = data[key]
        if selected.shared:
            if OVERRIDES in data:
                m = _node(node, OVERRIDES)
                # Empty value returns to the original category or template.
                edits.append(_edit(text, m, selected.target, category or ""))
                data[OVERRIDES][selected.target] = category or ""
            else:
                data[OVERRIDES] = {selected.target: category}
                edits.append(_edit(text, node, OVERRIDES, data[OVERRIDES]))
        else:
            data["category"] = category
            edits.append(_edit(text, node, "category", category))
    new = text
    for start, end, replacement in sorted(edits, reverse=True):
        new = new[:start] + replacement + new[end:]
    records[index] = expected
    if parse(new) != records:
        raise AssociationError("unsafe_file")
    return new, expected
