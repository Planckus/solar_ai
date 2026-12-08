"""v1.37.0 — grid charging on an H3 Smart or H3 Pro runs under Solar AI's own
remote control; elsewhere a grid charge that does not reach the battery is
noticed after five minutes, and a stalled Force Charge on a supported model is
taken over."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from custom_components.battery_arbitrage import charge_guard as G
from custom_components.battery_arbitrage import const as C
from custom_components.battery_arbitrage.coordinator import BatteryArbitrageCoordinator

T0 = datetime(2026, 12, 8, 0, 0, tzinfo=timezone.utc)


def _run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


# ── pure helpers ────────────────────────────────────────────────────────────

def test_supported_models():
    for model in ("H3-10.0-Smart - LAN", "H3-8.0-Smart", "H3-12.0-M", "H3-Pro-15.0", "P3-Pro-20.0"):
        assert G.supports_remote_takeover(model), model
    for model in ("H3-10.0-E", "H1-5.0-E-G2", "KH10", "", None):
        assert not G.supports_remote_takeover(model), model


def test_direct_charge_allowed():
    assert G.direct_charge_allowed("H3-10.0-Smart - LAN", 0.0)
    assert G.direct_charge_allowed("H3-10.0-Smart - LAN", 0.09)
    assert not G.direct_charge_allowed("H3-10.0-Smart - LAN", 0.1)    # sun
    assert not G.direct_charge_allowed("H3-10.0-Smart - LAN", None)   # unknown counts as sun
    assert not G.direct_charge_allowed("H1-5.0-E-G2", 0.0)


def test_active_power_words():
    # -2110 W and -9000 W, as the inverter holds them (high word first)
    assert G.active_power_words(-2110) == (65535, 63426)
    assert G.active_power_words(-9000) == (65535, 56536)
    assert G.active_power_words(1500) == (0, 1500)


def test_import_setpoint_and_timeout():
    assert G.import_setpoint_w(2.11) == -2110
    assert G.import_setpoint_w(-1.0) == 0
    assert G.remote_timeout_s(15) == 60
    assert G.remote_timeout_s(30) == 90


def test_stall_detected():
    later = T0 + timedelta(seconds=C.GRID_CHARGE_STALL_SECONDS)
    assert not G.stall_detected(T0, later - timedelta(seconds=1), 0.0, 13, 100)
    assert G.stall_detected(T0, later, 0.0, 13, 100)
    assert G.stall_detected(T0, later, 0.09, 13, 100)
    assert not G.stall_detected(T0, later, 0.1, 13, 100)       # charging
    assert not G.stall_detected(T0, later, 0.0, 100, 100)      # full
    assert not G.stall_detected(None, later, 0.0, 13, 100)


# ── coordinator glue ────────────────────────────────────────────────────────

class _Services:
    def __init__(self, fail_writes=False, select_sticks=True):
        self.calls = []
        self.fail_writes = fail_writes
        self.select_sticks = select_sticks
        self.work_mode = "Force Charge"

    async def async_call(self, domain, service, data=None, blocking=False, **kw):
        self.calls.append((domain, service, dict(data or {})))
        if (domain, service) == ("select", "select_option") and self.select_sticks:
            self.work_mode = data["option"]
        if self.fail_writes and (domain, service) == ("foxess_modbus", "write_registers") \
                and data.get("values") != "0":
            raise RuntimeError("modbus write failed")


def _coord(model="H3-10.0-Smart - LAN", fail_writes=False, select_sticks=True,
           inverter_max_soc=None, pv_kw="0.0"):
    c = object.__new__(BatteryArbitrageCoordinator)
    c.config = {"foxess_inverter_id": "dev1"}
    c._lang = "en"
    c.update_interval = timedelta(seconds=15)
    c._grid_charge_since = T0
    c._charge_takeover_since = None
    c._charge_takeover_refreshed_at = None
    c._charge_takeover_setpoint_kw = 0.0
    c._charge_guard_notice = None
    c._discharge_remote_since = None
    c._discharge_remote_refreshed_at = None
    c._force_charge_active = False
    c._ev_battery_locked = False
    c.get_current_charge_rate = lambda: 2.11
    c._inverter_model = lambda: model
    services = _Services(fail_writes, select_sticks)

    def _get(entity_id):
        if entity_id == "select.foxessmodbus_work_mode":
            return SimpleNamespace(state=services.work_mode, attributes={})
        if entity_id == "sensor.pv_power_foxessmodbus" and pv_kw is not None:
            return SimpleNamespace(state=pv_kw, attributes={})
        if entity_id == "number.foxessmodbus_max_soc" and inverter_max_soc is not None:
            return SimpleNamespace(state=str(inverter_max_soc), attributes={})
        return None
    c.hass = SimpleNamespace(services=services, states=SimpleNamespace(get=_get))
    return c


REFRESH = [(46002, "60"), (46003, "65535, 63426"), (46001, "1")]


def _writes(c):
    return [(d["start_address"], d["values"]) for dom, svc, d in c.hass.services.calls
            if (dom, svc) == ("foxess_modbus", "write_registers")]


def _notes(c):
    return [(svc, d.get("message", "")) for dom, svc, d in c.hass.services.calls
            if dom == "persistent_notification"]


def _tick(c, at_s, charge_kw=0.0, soc=13, mode="grid_charging", cap=9.0):
    _run(c._guard_grid_charge(mode, charge_kw, soc, 100, cap, T0 + timedelta(seconds=at_s)))


def test_nothing_before_five_minutes():
    c = _coord()
    _tick(c, 299)
    assert c.hass.services.calls == []


def test_nothing_outside_grid_charging():
    c = _coord()
    _tick(c, 600, mode="normal")
    assert c.hass.services.calls == []


def test_takeover_on_supported_inverter():
    c = _coord()
    _tick(c, 300)
    calls = c.hass.services.calls
    assert calls[0] == ("select", "select_option",
                        {"entity_id": "select.foxessmodbus_work_mode", "option": "Self Use"})
    assert _writes(c) == REFRESH
    assert all(d["inverter"] == "dev1" for dom, svc, d in calls if dom == "foxess_modbus")
    assert c._force_charge_active
    notes = _notes(c)
    assert len(notes) == 1 and notes[0][0] == "create" and "remote control" in notes[0][1]
    assert c._charge_takeover_since == T0 + timedelta(seconds=300)
    assert c._charge_guard_notice == "takeover"


def test_takeover_refreshes_every_tick():
    c = _coord()
    _tick(c, 300)
    c.hass.services.calls.clear()
    _tick(c, 315, charge_kw=2.06)
    assert _writes(c) == REFRESH
    assert _notes(c) == []


def test_takeover_that_still_does_not_charge_notifies_once():
    c = _coord()
    _tick(c, 300)
    c.hass.services.calls.clear()
    _tick(c, 599)
    assert _notes(c) == []
    _tick(c, 600)
    _tick(c, 615)
    notes = _notes(c)
    assert len(notes) == 1 and "not charging, although" in notes[0][1]
    assert c._charge_guard_notice == "takeover_failed"
    _tick(c, 630, charge_kw=2.0)
    assert _notes(c)[-1][0] == "dismiss"


def test_takeover_holds_at_max_soc():
    # The inverter does not stop at the maximum SoC under remote control.
    c = _coord()
    _tick(c, 300)
    c.hass.services.calls.clear()
    _tick(c, 315, soc=100)
    assert _writes(c) == [(46002, "60"), (46003, "0, 0"), (46001, "1")]
    c.hass.services.calls.clear()
    _tick(c, 330, soc=99)
    assert _writes(c) == REFRESH


def test_unsupported_inverter_only_notifies_then_dismisses():
    c = _coord(model="H1-5.0-E-G2")
    _tick(c, 300)
    _tick(c, 315)
    assert _writes(c) == []
    notes = _notes(c)
    assert len(notes) == 1 and "not charging" in notes[0][1]
    _tick(c, 330, charge_kw=1.5)
    assert _notes(c)[-1][0] == "dismiss"
    assert c._charge_guard_notice is None


def test_no_notice_while_charging_or_full():
    c = _coord()
    _tick(c, 600, charge_kw=2.0)
    _tick(c, 600, soc=100)
    assert c.hass.services.calls == []


def test_failed_takeover_restores_force_charge_once():
    c = _coord(fail_writes=True)
    _tick(c, 300)
    assert c._charge_takeover_since is None
    assert (46001, "0") in _writes(c)          # remote control handed back
    selects = [d["option"] for dom, svc, d in c.hass.services.calls if dom == "select"]
    assert selects == ["Self Use", "Force Charge"]
    notes = _notes(c)
    assert len(notes) == 1 and "does not respond to Force Charge" in notes[0][1]
    c.hass.services.calls.clear()
    _tick(c, 315)                              # not retried every tick
    assert c.hass.services.calls == []


def test_takeover_needs_self_use_confirmed():
    c = _coord(select_sticks=False)            # the select write did not take
    _tick(c, 300)
    assert (46001, "1") not in _writes(c)
    assert c._charge_takeover_since is None


def test_zero_headroom_is_a_zero_setpoint():
    c = _coord()
    _tick(c, 300)
    c.hass.services.calls.clear()
    _tick(c, 315, cap=0.0)
    assert (46003, "0, 0") in _writes(c)
    _tick(c, 900, cap=0.0)                     # no stall notice at 0 W
    assert _notes(c) == []


def test_inverter_max_soc_is_respected():
    c = _coord(inverter_max_soc=90)
    _tick(c, 300)
    c.hass.services.calls.clear()
    _tick(c, 315, soc=90)
    assert (46003, "0, 0") in _writes(c)


def test_refresh_failure_still_runs_the_stall_check():
    c = _coord()
    _tick(c, 300)
    c.hass.services.fail_writes = True
    _tick(c, 600)
    assert _notes(c)[-1][0] == "create" and "although" in _notes(c)[-1][1]


def test_battery_holds_only_while_refreshed():
    c = _coord()
    _tick(c, 300)
    assert c._battery_charge_holds()
    c._charge_takeover_refreshed_at -= timedelta(seconds=61)
    assert not c._battery_charge_holds()       # timed out: Self Use, relock


def test_release_switches_remote_control_off_once():
    c = _coord()
    _tick(c, 300)
    c.hass.services.calls.clear()
    _run(c._charge_takeover_release())
    _run(c._charge_takeover_release())
    assert _writes(c) == [(46001, "0")]
    assert c._charge_takeover_since is None


def _transition_ready(c, current_mode, force_charge_active):
    from unittest.mock import AsyncMock

    from custom_components.battery_arbitrage import coordinator as CO
    c._setting = lambda key, default=None: default
    c._current_mode = current_mode
    c._we_set_evcc_mode = False
    c._ev_lock_demand = False
    c._ev_battery_locked = False
    c._force_charge_active = force_charge_active
    c._stored = {}
    for name in ("_evcc_post", "_restore_export_min_soc", "_set_charge_power"):
        setattr(c, name, AsyncMock())

    async def _lock(locked):
        c.hass.services.calls.append(("lock", "set", {"locked": locked}))
        c._ev_battery_locked = locked
    c._set_battery_lock = _lock
    return CO


def _enter(c):
    from unittest.mock import MagicMock, patch

    from custom_components.battery_arbitrage import coordinator as CO
    with patch.object(CO, "async_get_clientsession", MagicMock()):
        _run(c._transition_to(CO.MODE_GRID_CHARGING, 2.11))


def test_entering_grid_charging_drives_remote_control_directly():
    c = _coord()
    c._grid_charge_since = None
    CO = _transition_ready(c, "normal", False)
    c._ev_battery_locked = True
    _enter(c)
    calls = c.hass.services.calls
    selects = [d.get("option") for dom, svc, d in calls if dom == "select"]
    assert selects == ["Self Use"]                       # never Force Charge
    assert _writes(c) == REFRESH
    assert calls[-1] == ("lock", "set", {"locked": False})   # unlocked after remote control is on
    assert c._force_charge_active and c._charge_takeover_since is not None
    assert c._grid_charge_since is not None
    assert _notes(c) == []                               # normal operation, no notice
    assert CO.MODE_GRID_CHARGING == "grid_charging"


def test_entering_dismisses_an_old_notice():
    c = _coord()
    c._grid_charge_since = None
    c._charge_guard_notice = "takeover_failed"
    _transition_ready(c, "normal", False)
    _enter(c)
    assert ("dismiss", "") in _notes(c)
    assert c._charge_guard_notice is None


def test_entering_grid_charging_falls_back_to_force_charge():
    c = _coord(fail_writes=True)
    c._grid_charge_since = None
    _transition_ready(c, "normal", False)
    c._ev_battery_locked = True
    _enter(c)
    selects = [d.get("option") for dom, svc, d in c.hass.services.calls if dom == "select"]
    assert selects == ["Self Use", "Force Charge"]
    assert (46001, "0") in _writes(c)
    assert c._charge_takeover_since is None
    assert c._force_charge_active and not c._ev_battery_locked   # Force Charge reported


def test_entering_grid_charging_with_sun_uses_force_charge():
    for pv in ("2.06", "unavailable"):
        c = _coord(pv_kw=pv)
        c._grid_charge_since = None
        _transition_ready(c, "normal", False)
        _enter(c)
        selects = [d.get("option") for dom, svc, d in c.hass.services.calls if dom == "select"]
        assert selects == ["Force Charge"], pv
        assert _writes(c) == []
        assert c._charge_takeover_since is None


def test_entering_grid_charging_on_other_inverters_uses_force_charge():
    c = _coord(model="H1-5.0-E-G2")
    c._grid_charge_since = None
    _transition_ready(c, "normal", False)
    _enter(c)
    selects = [d.get("option") for dom, svc, d in c.hass.services.calls if dom == "select"]
    assert selects == ["Force Charge"]
    assert _writes(c) == []
    assert c._grid_charge_since is not None


def test_leaving_relocks_before_releasing_remote_control():
    from unittest.mock import MagicMock, patch
    c = _coord()
    _tick(c, 300)
    c.hass.services.calls.clear()
    CO = _transition_ready(c, "grid_charging", True)
    c._ev_lock_demand = True
    with patch.object(CO, "async_get_clientsession", MagicMock()):
        _run(c._transition_to(CO.MODE_NORMAL))
    calls = c.hass.services.calls
    assert calls[0] == ("lock", "set", {"locked": True})
    assert calls[1][2].get("start_address") == 46001 and calls[1][2]["values"] == "0"


def test_leaving_grid_charging_releases_the_takeover():
    from unittest.mock import AsyncMock, MagicMock, patch

    from custom_components.battery_arbitrage import coordinator as CO
    c = _coord()
    _tick(c, 300)
    c.hass.services.calls.clear()
    c._setting = lambda key, default=None: default
    c._current_mode = CO.MODE_GRID_CHARGING
    c._we_set_evcc_mode = False
    c._ev_lock_demand = False
    c._ev_battery_locked = False
    c._force_charge_active = True
    c._stored = {}
    for name in ("_evcc_post", "_restore_export_min_soc", "_set_battery_lock"):
        setattr(c, name, AsyncMock())
    with patch.object(CO, "async_get_clientsession", MagicMock()):
        _run(c._transition_to(CO.MODE_NORMAL))
    calls = c.hass.services.calls
    assert calls[0][:2] == ("foxess_modbus", "write_registers")
    assert calls[0][2]["start_address"] == 46001 and calls[0][2]["values"] == "0"
    assert calls[1][2].get("option") == "Self Use"
    assert c._charge_takeover_since is None and c._grid_charge_since is None


# ── v1.38.0 — Force Discharge through remote control ────────────────────────

def _export_ready(c, current_mode="normal", max_export_kw=5.0):
    from unittest.mock import AsyncMock
    CO = _transition_ready(c, current_mode, False)
    c._stored = {"max_export_kw": max_export_kw}
    c._effective_floor_soc = 40.0
    c._discharge_remote_since = None
    c._discharge_remote_refreshed_at = None
    order = c.hass.services.calls

    async def _floor(soc):
        order.append(("floor", "raise", {"soc": soc}))
    c._apply_export_floor_min_soc = _floor
    c._set_discharge_power = AsyncMock()
    return CO


def _export(c):
    from unittest.mock import MagicMock, patch

    from custom_components.battery_arbitrage import coordinator as CO
    with patch.object(CO, "async_get_clientsession", MagicMock()):
        _run(c._transition_to(CO.MODE_EXPORTING))


def test_export_drives_remote_control_directly():
    assert G.export_setpoint_w(5.0) == 5000 and G.export_setpoint_w(-1) == 0
    c = _coord()
    _export_ready(c)
    _export(c)
    calls = c.hass.services.calls
    assert calls[0][:2] == ("floor", "raise")                 # floor before discharge
    selects = [d.get("option") for dom, svc, d in calls if dom == "select"]
    assert selects == ["Self Use"]                             # never Force Discharge
    assert _writes(c) == [(46002, "60"), (46003, "0, 5000"), (46001, "1")]
    assert c._discharge_remote_since is not None


def test_export_cap_zero_uses_the_entity_maximum():
    c = _coord()
    _export_ready(c, max_export_kw=0.0)
    _export(c)
    assert (46003, "0, 10000") in _writes(c)


def test_export_falls_back_to_force_discharge():
    c = _coord(fail_writes=True)
    _export_ready(c)
    _export(c)
    selects = [d.get("option") for dom, svc, d in c.hass.services.calls if dom == "select"]
    assert selects == ["Self Use", "Force Discharge"]
    assert (46001, "0") in _writes(c)
    assert c._discharge_remote_since is None


def test_export_on_other_inverters_uses_force_discharge():
    c = _coord(model="H1-5.0-E-G2")
    _export_ready(c)
    _export(c)
    selects = [d.get("option") for dom, svc, d in c.hass.services.calls if dom == "select"]
    assert selects == ["Force Discharge"]
    assert _writes(c) == []


def test_export_refresh_follows_the_cap_and_never_raises():
    c = _coord()
    _export_ready(c)
    _export(c)
    c.hass.services.calls.clear()
    c._stored["max_export_kw"] = 3.0
    _run(c._discharge_remote_tick())
    assert _writes(c) == [(46002, "60"), (46003, "0, 3000"), (46001, "1")]
    c.hass.services.fail_writes = True
    _run(c._discharge_remote_tick())                           # logged, not raised


def test_leaving_export_releases_remote_control_first():
    from unittest.mock import MagicMock, patch
    c = _coord()
    CO = _export_ready(c)
    _export(c)
    c.hass.services.calls.clear()
    c._current_mode = CO.MODE_EXPORTING
    with patch.object(CO, "async_get_clientsession", MagicMock()):
        _run(c._transition_to(CO.MODE_NORMAL))
    calls = c.hass.services.calls
    assert calls[0][2].get("start_address") == 46001 and calls[0][2]["values"] == "0"
    assert c._discharge_remote_since is None
