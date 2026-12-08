"""Grid charging through the inverter's remote control, and the grid-charge
guard (v1.37.0).

On a FoxESS H3 Smart or H3 Pro without PV production Solar AI runs a grid
charge through the inverter's remote-control registers itself. Otherwise it
selects foxess_modbus' Force Charge, and the guard notices a grid charge that
does not reach the battery and, on a supported model, takes over the same way.

foxess_modbus implements Force Charge itself, through remote control. When a
string reports voltage above its sun threshold at night and the inverter's
battery charge limit register reads 0 W, it switches remote control off and
leaves the inverter in Back-up, which holds the battery: Force Charge is set,
the battery takes 0 kW. Writing the same registers directly (remote control on,
a negative active-power setpoint, Self Use underneath) charges the battery under
those conditions; the FoxESS app's own force charge does the same.

A fixed import setpoint displaces PV, which is why the direct path is used only
without PV; foxess_modbus' Force Charge adjusts the import to keep PV in use.

This module holds the pure parts: model support, the stall test and the
register encoding. The coordinator does the I/O.
"""
from __future__ import annotations

import re
from datetime import datetime

from .const import (
    GRID_CHARGE_DIRECT_MAX_PV_KW,
    GRID_CHARGE_STALL_KW,
    GRID_CHARGE_STALL_SECONDS,
)

# Remote-control registers of the H3 Smart and H3 Pro (holding), as foxess_modbus
# uses them. The active power is a signed 32-bit value in W, high word first;
# negative imports from the grid.
REMOTE_ENABLE_REGISTER = 46001
REMOTE_TIMEOUT_REGISTER = 46002
REMOTE_ACTIVE_POWER_REGISTER = 46003

# Model strings as foxess_modbus reports them, e.g. "H3-10.0-Smart - LAN".
_SUPPORTED_MODELS = (
    re.compile(r"^H3-[\d.]+-(?:smart|m)\b", re.IGNORECASE),
    re.compile(r"^[HP]3-Pro-[\d.]+", re.IGNORECASE),
)


def supports_remote_takeover(model: str | None) -> bool:
    """True for inverter models whose remote-control registers are known."""
    if not isinstance(model, str) or not model:
        return False
    return any(p.match(model.strip()) for p in _SUPPORTED_MODELS)


def direct_charge_allowed(model: str | None, pv_kw: float | None) -> bool:
    """True when a grid charge should run under Solar AI's own remote control:
    a supported model and no PV production. A fixed import setpoint displaces
    PV, so with sun foxess_modbus' Force Charge, which keeps PV in use, runs
    instead. An unknown PV reading counts as sun."""
    return (supports_remote_takeover(model)
            and pv_kw is not None and pv_kw < GRID_CHARGE_DIRECT_MAX_PV_KW)


def active_power_words(watts: int) -> tuple[int, int]:
    """Signed 32-bit watts as (high, low) 16-bit register words."""
    raw = int(watts) & 0xFFFFFFFF
    return raw >> 16, raw & 0xFFFF


def import_setpoint_w(charge_kw: float) -> int:
    """Active-power setpoint that imports `charge_kw` from the grid."""
    return -int(round(max(0.0, charge_kw) * 1000))


def export_setpoint_w(discharge_kw: float) -> int:
    """Active-power setpoint that exports `discharge_kw` to the grid (v1.38.0)."""
    return int(round(max(0.0, discharge_kw) * 1000))


def remote_timeout_s(tick_seconds: float) -> int:
    """Remote-control timeout: three ticks, at least 60 s. The inverter falls
    back to its work mode (Self Use) when Solar AI stops refreshing."""
    return int(max(60, 3 * float(tick_seconds)))


def is_charging(charge_kw: float) -> bool:
    return charge_kw >= GRID_CHARGE_STALL_KW


def stall_detected(
    since: datetime | None,
    now: datetime,
    charge_kw: float,
    soc: float,
    max_soc: float,
) -> bool:
    """A grid charge started at `since` has not reached the battery.

    True once GRID_CHARGE_STALL_SECONDS have passed with the battery taking less
    than GRID_CHARGE_STALL_KW while the SoC is below its maximum.
    """
    if since is None or is_charging(charge_kw) or soc >= max_soc:
        return False
    return (now - since).total_seconds() >= GRID_CHARGE_STALL_SECONDS
