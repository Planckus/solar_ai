"""Daily energy bookkeeping helpers (v1.40.0).

Pure functions, no Home Assistant imports, so they can be tested on their own.
"""
from __future__ import annotations


SLOT_S = 900   # price slot: a quarter of an hour


def step_boundary(prev_ts: float | None, now_ts: float, midnight_ts: float,
                  slot_s: int = SLOT_S) -> float | None:
    """Where to split a counter step read at now_ts, or None.

    Midnight when the step crosses it, so the day before gets its share;
    otherwise the start of the current price slot when the step began in an
    earlier slot. Slot starts are whole multiples of slot_s since the epoch,
    which matches local quarter hours in every time zone with a whole
    quarter-hour offset.
    """
    if prev_ts is None or now_ts <= prev_ts:
        return None
    if prev_ts < midnight_ts <= now_ts:
        return midnight_ts
    boundary = now_ts - (now_ts % slot_s)
    return boundary if prev_ts < boundary <= now_ts else None


def boundary_fraction(prev_ts: float | None, now_ts: float, boundary_ts: float | None) -> float:
    """Share of the interval prev_ts..now_ts that lies before boundary_ts."""
    if (prev_ts is None or boundary_ts is None or now_ts <= prev_ts
            or not (prev_ts < boundary_ts <= now_ts)):
        return 0.0
    return min(1.0, max(0.0, (boundary_ts - prev_ts) / (now_ts - prev_ts)))


def solar_split(
    solar_kwh: float, export_kwh: float, load_kwh: float | None = None,
) -> tuple[float, float]:
    """Split solar production into (used, sold) kWh.

    Solar covers the house load first. The surplus is sold, up to the export;
    surplus that is not sold went to the battery. Export beyond the surplus is
    battery energy. Without a load reading, export counts as solar first.
    """
    solar = max(0.0, solar_kwh or 0.0)
    export = max(0.0, export_kwh or 0.0)
    surplus = solar if load_kwh is None else max(0.0, solar - max(0.0, load_kwh))
    sold = min(surplus, export)
    return solar - sold, sold


def solar_value(used_kwh: float, sold_kwh: float, buy_price: float, sell_price: float) -> float:
    """Solar used at the buy price plus solar sold at the sell price.

    Prices keep their sign, as on the bill: solar sold at a negative price
    lowers the figure.
    """
    return used_kwh * (buy_price or 0.0) + sold_kwh * (sell_price or 0.0)


def slot_add(slot: dict, solar_kwh: float, export_kwh: float, load_kwh: float | None) -> None:
    """Add counter steps to a price slot. A step that moved solar or export
    without a load reading leaves the whole slot without one."""
    solar = max(0.0, solar_kwh or 0.0)
    export = max(0.0, export_kwh or 0.0)
    slot["solar"] = slot.get("solar", 0.0) + solar
    slot["export"] = slot.get("export", 0.0) + export
    if load_kwh is None and solar == 0.0 and export == 0.0:
        return
    if load_kwh is None or slot.get("load", 0.0) is None:
        slot["load"] = None
    else:
        slot["load"] = slot.get("load", 0.0) + max(0.0, load_kwh)


def slot_saving(slot: dict) -> tuple[float, float, float]:
    """(money, used kWh, sold kWh) of a closed price slot, at its own prices."""
    used, sold = solar_split(slot.get("solar", 0.0), slot.get("export", 0.0), slot.get("load"))
    return solar_value(used, sold, slot.get("buy", 0.0), slot.get("sell", 0.0)), used, sold


def add_daily_on(
    log: list[dict], day: str, dkk: float, kwh: float, *,
    create: bool = True, max_days: int = 400, extra: dict[str, float] | None = None,
) -> bool:
    """Add money and kWh to the entry for `day`, keeping the log sorted by date.

    Returns False when there is no entry for `day` and `create` is False.
    `extra` adds further numeric fields to the entry.
    """
    entry = next((e for e in reversed(log) if e.get("date") == day), None)
    if entry is None:
        if not create:
            return False
        entry = {"date": day, "dkk": 0.0, "kwh": 0.0}
        if not log or log[-1].get("date", "") < day:
            log.append(entry)
        else:
            idx = next(i for i, e in enumerate(log) if e.get("date", "") > day)
            log.insert(idx, entry)
        if len(log) > max_days:
            del log[: len(log) - max_days]
    if "kwh" not in entry:
        # Started before kWh were kept (the upgrade day): its kWh cover
        # only part of the day until the backfill replaces them.
        entry["kwh_partial"] = True
    entry["dkk"] = round(entry.get("dkk", 0.0) + dkk, 4)
    entry["kwh"] = round(entry.get("kwh", 0.0) + kwh, 4)
    for k, v in (extra or {}).items():
        entry[k] = round(entry.get(k, 0.0) + v, 4)
    return True
