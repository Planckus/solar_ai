"""v1.36.0 — the bundled Home Assistant theme, Solar AI Glass, is added to the
frontend's theme list at start-up and comes back after a theme reload."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

from custom_components.battery_arbitrage import theme as T

BASE = Path(__file__).resolve().parent.parent / "custom_components" / "battery_arbitrage"


class _Bus:
    def __init__(self):
        self.listeners = {}
        self.fired = []

    def async_listen(self, event_type, cb):
        self.listeners.setdefault(event_type, []).append(cb)

    def async_fire(self, event_type, data=None):
        self.fired.append(event_type)
        for cb in list(self.listeners.get(event_type, [])):
            cb(None)


class _Store:
    def __init__(self, data):
        self.data = data

    async def async_load(self):
        return self.data


class _Hass:
    def __init__(self, themes=None, stored=None, default="default", dark=None):
        self.data = {}
        if themes is not None:
            self.data["frontend_themes"] = themes
        self.data["frontend_default_theme"] = default
        self.data["frontend_default_dark_theme"] = dark
        if stored is not None:
            self.data["frontend_themes_store"] = _Store(stored)
        self.bus = _Bus()
        self.tasks = []

    async def async_add_executor_job(self, fn, *args):
        return fn(*args)

    def async_create_task(self, coro):
        self.tasks.append(coro)

    async def run_tasks(self):
        while self.tasks:
            await self.tasks.pop(0)


def _run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


def test_theme_file_is_a_dark_mode_theme():
    theme = T.load_theme()
    dark = theme["modes"]["dark"]
    assert set(theme) == {"modes"}
    assert dark["primary-color"] == "#64d2ff"
    assert all(isinstance(v, str) for v in dark.values())


def test_theme_file_ships_inside_the_integration():
    assert T.THEME_FILE.parent.parent == BASE
    assert T.THEME_FILE.is_file()


def test_registers_the_theme_and_fires_update():
    hass = _Hass(themes={"Other": {"primary-color": "#000"}})
    _run(T.async_register_theme(hass))
    assert T.THEME_NAME in hass.data["frontend_themes"]
    assert "Other" in hass.data["frontend_themes"]
    assert hass.bus.fired == ["themes_updated"]


def test_a_yaml_theme_with_the_same_name_is_kept():
    own = {"primary-color": "#123456"}
    hass = _Hass(themes={T.THEME_NAME: own})
    _run(T.async_register_theme(hass))
    assert hass.data["frontend_themes"][T.THEME_NAME] is own
    assert hass.bus.fired == []


def test_registers_once_per_run():
    hass = _Hass(themes={})
    _run(T.async_register_theme(hass))
    _run(T.async_register_theme(hass))
    assert len(hass.bus.listeners["themes_updated"]) == 1


def test_no_frontend_does_nothing():
    hass = _Hass(themes=None)
    _run(T.async_register_theme(hass))
    assert "frontend_themes" not in hass.data
    assert hass.bus.listeners == {}


def test_stored_default_is_restored_at_start():
    hass = _Hass(themes={}, stored={
        "frontend_default_theme": T.THEME_NAME,
        "frontend_default_dark_theme": T.THEME_NAME,
    })
    _run(T.async_register_theme(hass))
    assert hass.data["frontend_default_theme"] == T.THEME_NAME
    assert hass.data["frontend_default_dark_theme"] == T.THEME_NAME


def test_other_stored_default_is_left_alone():
    hass = _Hass(themes={"Other": {}}, stored={"frontend_default_theme": "Other"},
                 default="Other")
    _run(T.async_register_theme(hass))
    assert hass.data["frontend_default_theme"] == "Other"
    assert hass.data["frontend_default_dark_theme"] is None


def test_theme_and_default_come_back_after_reload():
    hass = _Hass(themes={}, stored={"frontend_default_theme": T.THEME_NAME})

    async def scenario():
        await T.async_register_theme(hass)
        # frontend.reload_themes: a new dict from YAML, default reset, event fired
        hass.data["frontend_themes"] = {"Other": {}}
        hass.data["frontend_default_theme"] = "default"
        hass.bus.async_fire("themes_updated")
        # added back synchronously, before the frontend asks for the list
        assert T.THEME_NAME in hass.data["frontend_themes"]
        await hass.run_tasks()

    _run(scenario())
    assert hass.data["frontend_default_theme"] == T.THEME_NAME
    assert hass.data["frontend_themes"]["Other"] == {}
    # register, reload, re-add — and the re-add's own event changes nothing
    assert hass.bus.fired == ["themes_updated"] * 3


def test_bad_theme_file_never_raises(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("Something else: {}\n", encoding="utf-8")
    try:
        T.load_theme(bad)
        raise AssertionError("expected KeyError")
    except KeyError:
        pass

    class _BadHass(_Hass):
        async def async_add_executor_job(self, fn, *args):
            return fn(bad)

    hass = _BadHass(themes={})
    _run(T.async_register_theme(hass))
    assert hass.data["frontend_themes"] == {}
    assert hass.bus.listeners == {}


def test_manifest_loads_after_frontend():
    manifest = json.loads((BASE / "manifest.json").read_text(encoding="utf-8"))
    assert "frontend" in manifest["after_dependencies"]
