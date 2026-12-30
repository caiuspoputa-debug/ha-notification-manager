"""Guarded, explicit edits of the Home Assistant UI automation file."""

from __future__ import annotations

import asyncio
import os
import stat
from copy import deepcopy
from pathlib import Path
from tempfile import NamedTemporaryFile

from homeassistant.config import AUTOMATION_CONFIG_PATH
from homeassistant.helpers import entity_registry as er

from .associations import AssociationError, groups, parse, patch
from .const import DOMAIN


def _read(path):
    if path.is_symlink() or not path.is_file():
        raise AssociationError("unsafe_file")
    return path.read_bytes().decode("utf-8")


def _list(path, target):
    return groups(parse(_read(path)), target)


def _prepare(path, selected, category):
    old = _read(path)
    new, expected = patch(old, selected, category)
    before = next(a for a in parse(old) if a.get("id") == selected.uid)
    return old, new, before, expected


def _replace(path, before, after):
    """Check for concurrent edits immediately before the atomic rename."""
    mode = stat.S_IMODE(path.stat().st_mode)
    tmp = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            tmp = Path(handle.name)
            handle.write(after.encode("utf-8"))
            handle.flush()
            os.fsync(handle.fileno())
        tmp.chmod(mode)
        if _read(path) != before:
            raise AssociationError("changed")
        os.replace(tmp, path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def _entity(hass, uid):
    eid = er.async_get(hass).async_get_entity_id("automation", "automation", uid)
    state = hass.states.get(eid) if eid else None
    if (
        state is None
        or state.state not in ("on", "off")
        or str(state.attributes.get("id")) != uid
    ):
        raise AssociationError("not_loaded")
    if state.attributes.get("current", 0):
        raise AssociationError("running")
    return state


def destination(hass, entry):
    entity = er.async_get(hass).async_get_entity_id("notify", DOMAIN, entry.entry_id)
    if not entity:
        raise AssociationError("not_loaded")
    return entity


async def async_groups(hass, entry):
    path = Path(hass.config.path(AUTOMATION_CONFIG_PATH))
    try:
        return await hass.async_add_executor_job(_list, path, destination(hass, entry))
    except (OSError, ValueError, RecursionError) as err:
        raise AssociationError("unsafe_file") from err


async def _reload(hass, uid, desired):
    await hass.services.async_call("automation", "reload", {"id": uid}, blocking=True)
    state = _entity(hass, uid)
    if state.state != desired:
        raise AssociationError("not_loaded")


async def async_apply(hass, entry, selected, category):
    """Only invoked by the confirmation step. Never write on startup or discovery."""
    from homeassistant.components.automation.config import async_validate_config_item
    from homeassistant.components.automation.const import DATA_COMPONENT

    path = Path(hass.config.path(AUTOMATION_CONFIG_PATH))
    lock = hass.data.setdefault(DOMAIN + ".edit_lock", asyncio.Lock())
    async with lock:
        uid = selected.uid
        if destination(hass, entry) != selected.target:
            raise AssociationError("changed")
        state = _entity(hass, uid)
        try:
            old, new, before, expected = await hass.async_add_executor_job(
                _prepare, path, selected, category
            )
            if old == new:
                return
            if "initial_state" in expected:
                raise AssociationError("unsafe_file")
            await async_validate_config_item(hass, uid, deepcopy(expected))
        except AssociationError:
            raise
        except Exception as err:
            raise AssociationError("invalid_automation") from err
        if (
            not hass.services.has_service("automation", "reload")
            or DATA_COMPONENT not in hass.data
        ):
            raise AssociationError("not_loaded")
        if _entity(hass, uid).state != state.state:
            raise AssociationError("changed")
        previous = hass.data[DATA_COMPONENT].get_entity(state.entity_id)
        if (
            not previous
            or not previous.raw_config
            or previous.raw_config.get("actions", previous.raw_config.get("action"))
            != before.get("actions", before.get("action"))
        ):
            raise AssociationError("changed")
        try:
            await hass.async_add_executor_job(_replace, path, old, new)
        except OSError as err:
            raise AssociationError("write_failed") from err
        try:
            await _reload(hass, uid, state.state)
            loaded = hass.data[DATA_COMPONENT].get_entity(state.entity_id)
            if (
                not loaded
                or not loaded.raw_config
                or loaded.raw_config.get("actions", loaded.raw_config.get("action"))
                != expected.get("actions", expected.get("action"))
            ):
                raise AssociationError("not_loaded")
        except Exception as err:
            try:
                await hass.async_add_executor_job(_replace, path, new, old)
                await _reload(hass, uid, state.state)
            except Exception as restore_err:
                raise AssociationError("check_file") from restore_err
            raise AssociationError("rolled_back") from err
