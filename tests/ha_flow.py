"""Exercise the actual HA flow, service routing and storage against fake phone actions."""

import asyncio
import pathlib
import shutil
import tempfile
from types import SimpleNamespace

from homeassistant import config_entries, core, loader
from homeassistant.components.notify.const import NOTIFY_SERVICE_SCHEMA
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import (
    area_registry,
    device_registry,
    entity,
    entity_registry,
    floor_registry,
    frame,
    issue_registry,
    label_registry,
    restore_state,
    storage,
    template,
    translation,
)


async def main():
    with tempfile.TemporaryDirectory() as temp:
        shutil.copytree(
            pathlib.Path(__file__).resolve().parents[1] / "custom_components",
            pathlib.Path(temp) / "custom_components",
        )
        hass = core.HomeAssistant(temp)
        hass.config.skip_pip = True
        # Skip unrelated repairs HTTP server in this isolated test.
        hass.config.components.add("repairs")
        from homeassistant.auth import auth_manager_from_config

        loader.async_setup(hass)
        hass.config_entries = config_entries.ConfigEntries(hass, {})
        await loader.async_get_custom_components(hass)
        for mod in (entity, frame, translation, template, device_registry):
            mod.async_setup(hass)
        await storage.get_internal_store_manager(hass).async_initialize()
        await asyncio.gather(
            hass.config_entries.async_initialize(),
            *(
                mod.async_load(hass, load_empty=True)
                for mod in (
                    area_registry,
                    device_registry,
                    entity_registry,
                    floor_registry,
                    label_registry,
                    issue_registry,
                    restore_state,
                )
            ),
        )
        print("registries ready")
        hass.auth = await auth_manager_from_config(hass, [], [])
        log = []
        apps = []

        async def capture(call):
            apps.append(call.data)
            log.append(
                (
                    call.service,
                    call.data.get("data", {}).get("tag"),
                    call.data["message"],
                )
            )

        for n in ("alpha", "beta"):
            hass.services.async_register(
                "notify", "mobile_app_" + n, capture, schema=NOTIFY_SERVICE_SCHEMA
            )

        async def add(n):
            result = await hass.config_entries.flow.async_init(
                "notification_manager", context={"source": "user"}
            )
            print("init", result["type"], result.get("errors"))
            assert result["type"] == "form"
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"],
                {"name": n.title(), "phone": "mobile_app_" + n, "limit": 3},
            )
            print("create", result["type"], result.get("errors"))
            assert result["type"] == "create_entry"
            await hass.async_block_till_done()
            print("Setup:", result["result"].state)
            assert result["result"].state.value == "loaded"
            return result["result"]

        first = await add("alpha")
        await add("beta")
        # Simulate the real notify service mapping. The display name need not
        # match the service, and the second phone must never receive control data.
        hass.config.language = "ro"
        hass.data["mobile_app"] = {
            "notify": SimpleNamespace(
                registered_targets={
                    "mobile_app_alpha": "one",
                    "mobile_app_beta": "two",
                }
            ),
            "config_entries": {
                "one": SimpleNamespace(entry_id="a", data={"os_name": "Android"}),
                "two": SimpleNamespace(entry_id="b", data={"os_name": "iOS"}),
            },
        }
        import copy

        import yaml
        from homeassistant import config as ha_config
        from homeassistant.setup import async_setup_component

        path = pathlib.Path(temp) / "automations.yaml"
        sent = {
            "action": "notification_manager.send",
            "target": {"entity_id": ["notify.alpha", "notify.beta"]},
            "data": {"message": "sample", "category": "generale"},
        }
        group = {
            "id": "example1",
            "alias": "Room",
            "triggers": [],
            "conditions": [],
            "actions": [sent],
        }
        single = copy.deepcopy(group)
        single.update(id="example2", alias="Room2")
        single["actions"][0]["target"]["entity_id"] = "notify.alpha"
        path.write_text(
            yaml.safe_dump([group, single], sort_keys=False), encoding="utf-8"
        )
        (pathlib.Path(temp) / "configuration.yaml").write_text(
            "automation: !include automations.yaml\n", encoding="utf8"
        )
        config = await ha_config.async_hass_config_yaml(hass)
        assert await async_setup_component(hass, "automation", config)
        await hass.async_block_till_done()
        print("automations", hass.states.async_entity_ids("automation"))

        async def step(f, values):
            result = await hass.config_entries.options.async_configure(
                f["flow_id"], values
            )
            print(
                result["type"],
                result.get("step_id"),
                result.get("errors"),
                result.get("reason"),
            )
            if result["type"] == "create_entry":
                await hass.async_block_till_done()
                assert first.state.value == "loaded"
            return result

        labels = await translation.async_get_translations(
            hass, "ro", "options", ["notification_manager"]
        )
        prefix = "component.notification_manager.options.step."
        assert labels[prefix + "init.menu_options.finish"] == "Finalizare"
        assert "Android" in labels[prefix + "init.menu_options.retry"]
        original_options = copy.deepcopy(dict(first.options))
        for choice in ("add", "destination"):
            flow = await hass.config_entries.options.async_init(first.entry_id)
            flow = await step(flow, {"next_step_id": choice})
            assert flow["step_id"] == choice
            assert labels[f"{prefix}{choice}.submit"] == "Salvează"
            hass.config_entries.options.async_abort(flow["flow_id"])
            assert first.options == original_options and not apps
        for choice, label, next_step, next_label in [
            ("select", "Modifică", "edit", "Salvează"),
            ("delete", "Șterge", "confirm_delete", "Confirmă ștergerea"),
        ]:
            flow = await hass.config_entries.options.async_init(first.entry_id)
            flow = await step(flow, {"next_step_id": choice})
            assert flow["step_id"] == choice
            assert labels[f"{prefix}{choice}.submit"] == label
            flow = await step(flow, {"category": "poarta"})
            assert flow["step_id"] == next_step
            assert labels[f"{prefix}{next_step}.submit"] == next_label
            if choice == "delete":
                result = await step(flow, {"confirm": False})
                assert result["type"] == "menu"
                result = await step(result, {"next_step_id": "finish"})
                assert result["type"] == "create_entry"
            else:
                hass.config_entries.options.async_abort(flow["flow_id"])
            assert first.options == original_options and not apps
        print("PASS category action labels and cancellation without changes")

        def category(name, channel=""):
            return {"name": name, "limit": 1, "enabled": True, "channel": channel}

        async def open_step(f, what):
            assert f["type"] == "menu" and "finish" in f["menu_options"]
            return await step(f, {"next_step_id": what})

        async def remove(f, key):
            f = await open_step(f, "delete")
            f = await step(f, {"category": key})
            assert f["step_id"] == "confirm_delete"
            assert "channel" in f["description_placeholders"]
            return await step(f, {"confirm": True})

        initial_file = path.read_bytes()
        f = await hass.config_entries.options.async_init(first.entry_id)
        flow_id = f["flow_id"]
        f = await step(await open_step(f, "add"), category("Curte Nord"))
        assert f["menu_options"][0] == "add"
        assert f["flow_id"] == flow_id
        assert len(apps) == 1 and apps[0]["data"] == {"channel": "Curte Nord"}
        assert apps[0]["message"] == "Categoria „Curte Nord” a fost creată."
        assert (
            hass.states.get("notify.alpha").attributes["categories"]["curte_nord"][
                "channel"
            ]
            == "Curte Nord"
        )
        f = await step(await open_step(f, "add"), category("Udare", "curte_nord"))
        f = await step(await open_step(f, "select"), {"category": "udare"})
        f = await step(f, category("Udare gazon", "curte_nord"))
        assert f["menu_options"][0] == "select"
        assert first.options["categories"]["udare"]["name"] == "Udare gazon"
        f = await remove(f, "curte_nord")
        assert len(apps) == 1 and f["menu_options"][0] == "delete"
        f = await remove(f, "udare")
        assert len(apps) == 2 and apps[-1]["message"] == "remove_channel"
        assert apps[-1]["data"]["channel"] == "curte_nord"
        f = await step(await open_step(f, "add"), category("Alarm", "alarm_stream"))
        f = await remove(f, "alarm")
        f = await step(await open_step(f, "add"), category("Standard", "General"))
        f = await remove(f, "standard")
        assert len(apps) == 2
        f = await step(
            await open_step(f, "destination"),
            {
                "phone": "mobile_app_alpha",
                "limit": 3,
                "total_limit": 50,
                "channel": "",
            },
        )
        assert f["menu_options"][0] == "destination"
        assert hass.states.get("notify.alpha").attributes["total_limit"] == 50
        await open_step(f, "finish")
        assert all(t[0] == "mobile_app_alpha" for t in log)
        assert len(apps) == 2 and initial_file == path.read_bytes()
        assert first.runtime_data.cursor == 0
        print("PASS immediate edits, repeated actions, protected and shared channels")

        beta = next(
            e
            for e in hass.config_entries.async_entries("notification_manager")
            if e != first
        )
        f = await hass.config_entries.options.async_init(beta.entry_id)
        f = await step(await open_step(f, "add"), category("iOS test", "Test"))
        f = await remove(f, "ios_test")
        await open_step(f, "finish")
        assert len(apps) == 2
        print("PASS iOS isolation")
        apps.clear()
        log.clear()
        f = await hass.config_entries.options.async_init(first.entry_id)
        hass.services.async_remove("notify", "mobile_app_alpha")
        f = await step(await open_step(f, "add"), category("Piscină"))
        assert f["menu_options"][0] == "retry" and not apps
        assert "piscina" in first.options["categories"]
        hass.services.async_register(
            "notify", "mobile_app_alpha", capture, schema=NOTIFY_SERVICE_SCHEMA
        )
        f = await open_step(f, "retry")
        assert "retry" not in f["menu_options"]
        assert len(apps) == 1 and apps[0]["data"]["channel"] == "Piscină"

        async def reject(call):
            raise HomeAssistantError("Simulated unavailable push service")

        hass.services.async_remove("notify", "mobile_app_alpha")
        hass.services.async_register(
            "notify", "mobile_app_alpha", reject, schema=NOTIFY_SERVICE_SCHEMA
        )
        f = await step(await open_step(f, "select"), {"category": "piscina"})
        f = await step(f, category("Piscină", "Afară"))
        assert "retry" in f["menu_options"] and len(apps) == 1
        hass.services.async_remove("notify", "mobile_app_alpha")
        hass.services.async_register(
            "notify", "mobile_app_alpha", capture, schema=NOTIFY_SERVICE_SCHEMA
        )
        f = await open_step(f, "retry")
        assert [d["data"]["channel"] for d in apps] == ["Piscină", "Afară", "Piscină"]
        assert apps[-1]["message"] == "remove_channel"
        assert apps[-2]["message"] != "remove_channel"
        f = await remove(f, "piscina")
        assert len(apps) == 4 and apps[-1]["data"]["channel"] == "Afară"
        hass.config_entries.options.async_abort(f["flow_id"])
        assert "piscina" not in first.options["categories"]
        assert await hass.config_entries.async_reload(first.entry_id)
        assert len(apps) == 4 and all(t[0] == "mobile_app_alpha" for t in log)
        assert initial_file == path.read_bytes()
        print("PASS unavailable phone, retry, channel change, close and reload")
        apps.clear()
        log.clear()

        async def assign(alias, category):
            f = await hass.config_entries.options.async_init(first.entry_id)
            assert f["type"] == "menu", f
            f = await step(f, {"next_step_id": "automations"})
            assert f["step_id"] == "automations"
            choices = next(iter(f["data_schema"].schema.values())).config["options"]
            k = next(c["value"] for c in choices if c["label"].endswith(" — " + alias))
            f = await step(f, {"automation": k})
            before = path.read_bytes()
            f = await step(f, {"category": category, "confirm": False})
            assert f["errors"] and before == path.read_bytes()
            f = await step(f, {"category": category, "confirm": True})
            assert f["type"] == "menu" and f["menu_options"][0] == "automations"
            f = await open_step(f, "finish")
            assert f["type"] == "create_entry"

        await assign("Room", "poarta")
        after = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert after[1] == single and after[0]["actions"][0]["data"][
            "category_by_target"
        ] == {"notify.alpha": "poarta"}
        await hass.services.async_call(
            "automation", "trigger", {"entity_id": "automation.room"}, blocking=True
        )
        assert (
            len(apps) == 2
            and sum(i.get("data", {}).get("channel") == "Poartă" for i in apps) == 1
        ), apps
        assert [k for k in log if k[0] == "mobile_app_alpha" and "_poarta_" in k[1]]
        await assign("Room", "@yaml")
        await hass.services.async_call(
            "automation", "turn_off", {"entity_id": "automation.room2"}, blocking=True
        )
        await assign("Room2", "sistem")
        assert hass.states.get("automation.room2").state == "off"
        assert (
            yaml.safe_load(path.read_text(encoding="utf-8"))[1]["actions"][0]["data"][
                "category"
            ]
            == "sistem"
        )
        print(
            "PASS independent phones, editor, confirmation, reload and disabled state"
        )
        apps.clear()
        for priority in (
            {},
            {"priority": "high", "ttl": 0},
            {"priority": "high", "ttl": 0, "channel": "alarm_stream"},
        ):
            await hass.services.async_call(
                "notification_manager",
                "send",
                {
                    "entity_id": "notify.alpha",
                    "category": "sistem",
                    "message": "Test",
                    "data": priority,
                },
                blocking=True,
            )
        normal, urgent, critical = (app["data"] for app in apps)
        assert urgent["priority"] == "high" and urgent["ttl"] == 0
        assert normal["group"] == urgent["group"] and normal["tag"] != urgent["tag"]
        assert normal["channel"] == urgent["channel"]
        assert critical == {"priority": "high", "ttl": 0, "channel": "alarm_stream"}
        print("PASS priority, category grouping and critical alarm isolation")
        await hass.async_stop(force=True)


asyncio.run(asyncio.wait_for(main(), timeout=30))
