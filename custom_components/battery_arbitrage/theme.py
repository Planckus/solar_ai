"""Register the bundled Home Assistant theme, Solar AI Glass (v1.36.0).

HACS installs only this integration's folder, so the theme ships in
`themes/solar_ai_glass.yaml` and is added to the frontend's theme list at
start-up instead of through the user's `configuration.yaml`. It is then
available under the user's profile, Theme, and to `frontend.set_theme`.

The frontend keeps its themes in `hass.data["frontend_themes"]` and replaces
that dict on `frontend.reload_themes`, resetting a default theme that is no
longer listed. A listener on `themes_updated` adds the theme back and restores
a default that named it, so a reload does not remove it. A theme with the same
name loaded from YAML takes precedence and is never overwritten.

Never raises: a failure here must not stop the integration from loading.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from homeassistant.core import Event, HomeAssistant, callback

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

THEME_NAME = "Solar AI Glass"
THEME_FILE = Path(__file__).parent / "themes" / "solar_ai_glass.yaml"

# Keys the frontend integration uses in hass.data (HassKey is a str subclass).
_DATA_THEMES = "frontend_themes"
_DATA_THEMES_STORE = "frontend_themes_store"
_DATA_DEFAULT_THEME = "frontend_default_theme"
_DATA_DEFAULT_DARK_THEME = "frontend_default_dark_theme"
_EVENT_THEMES_UPDATED = "themes_updated"
_REGISTERED_FLAG = f"{DOMAIN}_theme_registered"


def load_theme(path: Path = THEME_FILE) -> dict[str, Any]:
    """Read the theme file and return the variables of THEME_NAME."""
    import yaml

    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    theme = data[THEME_NAME]
    if not isinstance(theme, dict):
        raise ValueError(f"{THEME_NAME} in {path.name} is not a mapping")
    return theme


def _add_theme(hass: HomeAssistant, theme: dict[str, Any]) -> bool:
    """Add the theme to the frontend's list. True if it was added."""
    themes = hass.data.get(_DATA_THEMES)
    if not isinstance(themes, dict) or THEME_NAME in themes:
        return False
    themes[THEME_NAME] = theme
    return True


async def _restore_default(hass: HomeAssistant) -> bool:
    """Set the default theme back to THEME_NAME where the stored setting names it.

    The frontend sets up before this integration, so on every start (and after
    a theme reload) it finds no theme by that name and falls back to the
    built-in default in memory. The stored setting is left as it was.
    """
    store = hass.data.get(_DATA_THEMES_STORE)
    if store is None:
        return False
    stored = await store.async_load()
    if not isinstance(stored, dict):
        return False
    changed = False
    for key in (_DATA_DEFAULT_THEME, _DATA_DEFAULT_DARK_THEME):
        if stored.get(key) == THEME_NAME and hass.data.get(key) != THEME_NAME:
            hass.data[key] = THEME_NAME
            changed = True
    return changed


async def async_register_theme(hass: HomeAssistant) -> None:
    """Add Solar AI Glass to the frontend's themes, once per Home Assistant run."""
    if hass.data.get(_REGISTERED_FLAG):
        return
    try:
        if not isinstance(hass.data.get(_DATA_THEMES), dict):
            _LOGGER.debug("Frontend themes not available; %s not registered", THEME_NAME)
            return
        theme = await hass.async_add_executor_job(load_theme)
        hass.data[_REGISTERED_FLAG] = True

        async def _after_add() -> None:
            try:
                await _restore_default(hass)
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Could not restore %s as the default theme", THEME_NAME)
            hass.bus.async_fire(_EVENT_THEMES_UPDATED)

        @callback
        def _on_themes_updated(_event: Event) -> None:
            # Runs when the event fires, before the frontend asks for the new
            # list, so the theme is already back when it does. The event fired
            # by _after_add finds the theme present and does nothing.
            if _add_theme(hass, theme):
                hass.async_create_task(_after_add())

        hass.bus.async_listen(_EVENT_THEMES_UPDATED, _on_themes_updated)
        if _add_theme(hass, theme):
            await _after_add()
            _LOGGER.debug("%s theme registered", THEME_NAME)
    except Exception:  # noqa: BLE001 — must never break entry setup
        _LOGGER.exception("Could not register the %s theme", THEME_NAME)
