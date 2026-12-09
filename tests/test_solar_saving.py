"""v1.40.0 — solar saving per price slot, counter steps split per price slot and
across midnight, the statistics backfill, and the period card's grid net as
bought minus sold."""
from __future__ import annotations

import asyncio
import time
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from custom_components.battery_arbitrage import const as C
from custom_components.battery_arbitrage import discovery  # noqa: F401 — imported before sys.modules is patched
from custom_components.battery_arbitrage import energy_split as E
from custom_components.battery_arbitrage.coordinator import BatteryArbitrageCoordinator

IMP = C.FOXESS_GRID_IMPORT_TOTAL
EXP = C.FOXESS_GRID_EXPORT_TOTAL
SOL = C.FOXESS_SOLAR_TOTAL
LOAD = C.FOXESS_LOAD_TOTAL
DAY = "2026-12-09"
MIDNIGHT = time.mktime(date(2026, 12, 9).timetuple())
T10 = MIDNIGHT + 36000          # 10:00, the start of a price slot


def _run(coro):
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


class _States:
    def __init__(self, values):
        self.values = values

    def get(self, entity_id):
        if entity_id not in self.values:
            return None
        return SimpleNamespace(state=str(self.values[entity_id]))


def _coord(stored=None, states=None):
    c = object.__new__(BatteryArbitrageCoordinator)
    c._stored = stored or {}
    c.config = {}
    c._open_action = None
    c._grid_counter_ids = {}
    c.hass = SimpleNamespace(states=_States(states or {}))
    return c


def _tick(c, ts, buy=2.0, sell=1.0, day=DAY, grid_kw=0.0, **values):
    c.hass.states.values.update(values)
    with patch("custom_components.battery_arbitrage.coordinator.datetime") as dt, patch(
        "custom_components.battery_arbitrage.discovery._by_uid_suffix", return_value=None,
    ):
        dt.now.return_value.timestamp.return_value = ts
        c._accumulate_grid_energy(day, 5 / 60, grid_import_kw=grid_kw,
                                  buy_price_now=buy, export_price=sell)


def _entry(log, day):
    return next(e for e in log if e["date"] == day)


class TestHelpers:
    def test_step_boundary(self):
        q = 900.0 * 2000                                             # a slot start
        assert E.step_boundary(q - 180, q + 120, 0.0) == q          # crosses a slot start
        assert E.step_boundary(q + 60, q + 360, 0.0) is None         # inside one slot
        assert E.step_boundary(q - 180, q + 120, q - 60) == q - 60   # midnight comes first
        assert E.step_boundary(None, q, 0.0) is None

    def test_boundary_fraction(self):
        assert E.boundary_fraction(100.0, 400.0, 250.0) == pytest.approx(0.5)
        assert E.boundary_fraction(100.0, 400.0, 400.0) == pytest.approx(1.0)
        assert E.boundary_fraction(100.0, 400.0, 500.0) == 0.0
        assert E.boundary_fraction(100.0, 400.0, None) == 0.0
        assert E.boundary_fraction(None, 400.0, 250.0) == 0.0

    def test_solar_split_counts_export_as_solar_first(self):
        used, sold = E.solar_split(1.0, 0.3)
        assert used == pytest.approx(0.7) and sold == pytest.approx(0.3)
        assert E.solar_split(1.0, 2.5) == (0.0, 1.0)                  # battery export on top
        assert E.solar_split(0.0, 1.0) == (0.0, 0.0)

    def test_solar_split_house_first_then_surplus_sold(self):
        # 1.5 kWh sun, house takes 0.5: 1.0 surplus, sold before battery energy.
        used, sold = E.solar_split(1.5, 9.0, 0.5)
        assert used == pytest.approx(0.5) and sold == pytest.approx(1.0)
        # Surplus 1.0, only 0.3 exported: the rest went to the battery.
        used, sold = E.solar_split(1.5, 0.3, 0.5)
        assert used == pytest.approx(1.2) and sold == pytest.approx(0.3)
        # House takes more than the sun: nothing of the sun is sold.
        assert E.solar_split(1.0, 2.0, 1.5) == (1.0, 0.0)

    def test_solar_value(self):
        assert E.solar_value(0.7, 0.3, 2.5, 2.0) == pytest.approx(0.7 * 2.5 + 0.3 * 2.0)
        assert E.solar_value(1.0, 1.0, -0.5, -0.2) == pytest.approx(-0.7)   # signs kept

    def test_slot_without_one_load_reading_has_none(self):
        slot = {"buy": 2.0, "sell": 1.0}
        E.slot_add(slot, 0.2, 0.0, 0.0)
        E.slot_add(slot, 0.0, 0.1, None)
        E.slot_add(slot, 0.0, 0.0, 0.1)
        assert slot["load"] is None
        dkk, used, sold = E.slot_saving(slot)
        assert dkk == pytest.approx(0.1 * 2.0 + 0.1 * 1.0)
        assert used == pytest.approx(0.1) and sold == pytest.approx(0.1)

    def test_empty_step_without_load_reading_keeps_the_load(self):
        slot = {}
        E.slot_add(slot, 0.0, 0.0, None)
        E.slot_add(slot, 0.5, 0.0, 0.2)
        assert slot["load"] == pytest.approx(0.2)

    def test_add_daily_on_keeps_dates_sorted(self):
        log = [{"date": "2026-12-07", "dkk": 1.0, "kwh": 1.0}, {"date": "2026-12-09", "dkk": 1.0, "kwh": 1.0}]
        E.add_daily_on(log, "2026-12-08", 2.0, 0.5)
        assert [e["date"] for e in log] == ["2026-12-07", "2026-12-08", "2026-12-09"]
        E.add_daily_on(log, "2026-12-09", 1.0, 1.0)
        assert log[-1] == {"date": "2026-12-09", "dkk": 2.0, "kwh": 2.0}
        assert E.add_daily_on(log, "2026-12-01", 1.0, 1.0, create=False) is False


class TestMidnightSplit:
    def test_import_across_midnight_is_split_by_time_and_priced_per_side(self):
        c = _coord(states={IMP: 100.0, EXP: 50.0})
        _tick(c, MIDNIGHT - 200, buy=1.5, day="2026-12-08")
        _tick(c, MIDNIGHT + 100, buy=2.5, **{IMP: 101.5})       # 1.5 kWh over 300 s
        log = c._stored["import_cost_log"]
        before, after = _entry(log, "2026-12-08"), _entry(log, DAY)
        assert before["kwh"] == pytest.approx(1.0) and before["dkk"] == pytest.approx(1.5)
        assert after["kwh"] == pytest.approx(0.5) and after["dkk"] == pytest.approx(1.25)

    def test_step_across_a_slot_start_is_priced_per_slot(self):
        c = _coord(states={IMP: 100.0, EXP: 50.0})
        _tick(c, T10 + 720, buy=1.0)                              # 10:12
        _tick(c, T10 + 1020, buy=3.0, **{IMP: 101.5})            # 10:17, 1.5 kWh
        e = _entry(c._stored["import_cost_log"], DAY)
        assert e["kwh"] == pytest.approx(1.5)
        assert e["dkk"] == pytest.approx(0.9 * 1.0 + 0.6 * 3.0)  # 3 of 5 minutes before 10:15

    def test_negative_prices_keep_their_sign(self):
        c = _coord(states={IMP: 100.0, EXP: 50.0})
        _tick(c, T10 + 60, buy=-0.5, sell=-0.3)
        _tick(c, T10 + 360, buy=-0.5, sell=-0.3, **{IMP: 101.0, EXP: 52.0})
        assert _entry(c._stored["import_cost_log"], DAY)["dkk"] == pytest.approx(-0.5)
        assert _entry(c._stored["export_income_log"], DAY)["dkk"] == pytest.approx(-0.6)

    def test_counter_stepping_back_is_estimated_from_power(self):
        # The inverter restored an older counter value: the step is estimated
        # from the grid power over the interval, and counting goes on from there.
        c = _coord(states={IMP: 100.0, EXP: 50.0})
        _tick(c, T10 + 60)
        _tick(c, T10 + 360, grid_kw=12.0, **{IMP: 98.1})
        assert _entry(c._stored["import_cost_log"], DAY)["kwh"] == pytest.approx(1.0)
        _tick(c, T10 + 660, grid_kw=12.0, **{IMP: 99.1})
        assert _entry(c._stored["import_cost_log"], DAY)["kwh"] == pytest.approx(2.0)

    def test_no_split_inside_a_day(self):
        c = _coord(states={IMP: 100.0, EXP: 50.0})
        _tick(c, MIDNIGHT + 100)
        _tick(c, MIDNIGHT + 400, **{IMP: 101.0})
        assert [e["date"] for e in c._stored["import_cost_log"]] == [DAY]


def _slot_ticks(c, steps, buy=2.0, sell=1.0, close_buy=None):
    """A baseline at 10:01, one tick per (seconds after 10:00, counter values),
    then a tick in the next slot that closes the 10:00 slot."""
    _tick(c, T10 + 60, buy=buy, sell=sell)
    for at, values in steps:
        _tick(c, T10 + at, buy=buy, sell=sell, **values)
    _tick(c, T10 + 960, buy=close_buy or buy, sell=sell)


class TestSolarSaving:
    def test_day_without_sun_gets_an_entry_of_zero(self):
        c = _coord({"solar_saving_log_started": "2026-12-01"}, states={IMP: 100.0, EXP: 50.0, SOL: 1000.0})
        _tick(c, MIDNIGHT + 100)
        _tick(c, MIDNIGHT + 400)
        assert c._stored["solar_saving_log"] == [{"date": DAY, "dkk": 0.0, "kwh_used": 0.0, "kwh_sold": 0.0}]

    def test_used_at_buy_price_and_sold_at_sell_price_when_the_slot_ends(self):
        c = _coord({"solar_saving_log_started": "2026-12-01"}, states={IMP: 100.0, EXP: 50.0, SOL: 1000.0})
        _slot_ticks(c, [(360, {SOL: 1001.0, EXP: 50.3})], buy=2.5, sell=2.0)
        e = c._stored["solar_saving_log"][-1]
        assert e["kwh_used"] == pytest.approx(0.7) and e["kwh_sold"] == pytest.approx(0.3)
        assert e["dkk"] == pytest.approx(0.7 * 2.5 + 0.3 * 2.0)

    def test_open_slot_is_not_counted_yet(self):
        c = _coord({"solar_saving_log_started": "2026-12-01"}, states={IMP: 100.0, EXP: 50.0, SOL: 1000.0})
        _tick(c, T10 + 60)
        _tick(c, T10 + 360, **{SOL: 1001.0})
        assert c._stored["solar_saving_log"][-1]["dkk"] == 0.0
        assert c._stored["solar_slot"]["solar"] == pytest.approx(1.0)

    def test_slot_is_valued_at_its_own_prices(self):
        c = _coord({"solar_saving_log_started": "2026-12-01"}, states={IMP: 100.0, EXP: 50.0, SOL: 1000.0})
        _slot_ticks(c, [(360, {SOL: 1001.0})], buy=2.0, close_buy=5.0)
        assert c._stored["solar_saving_log"][-1]["dkk"] == pytest.approx(2.0)

    def test_step_across_a_slot_start_goes_to_both_slots(self):
        c = _coord({"solar_saving_log_started": "2026-12-01"}, states={IMP: 100.0, EXP: 50.0, SOL: 1000.0})
        _tick(c, T10 + 720, buy=2.0)                              # 10:12
        _tick(c, T10 + 1020, buy=5.0, **{SOL: 1001.0})           # 10:17: 0.6 before 10:15
        assert c._stored["solar_saving_log"][-1]["dkk"] == pytest.approx(0.6 * 2.0)
        _tick(c, T10 + 1860, buy=1.0)                             # 10:31 closes 10:15
        assert c._stored["solar_saving_log"][-1]["dkk"] == pytest.approx(0.6 * 2.0 + 0.4 * 5.0)

    def test_slot_is_split_as_a_whole(self):
        # Per 5-minute step the 0.1 kWh counter steps would show no surplus
        # sold; over the slot the sun exceeds the house by 0.1 kWh.
        c = _coord({"solar_saving_log_started": "2026-12-01"},
                   states={IMP: 100.0, EXP: 50.0, SOL: 1000.0, LOAD: 500.0})
        _slot_ticks(c, [(360, {SOL: 1000.2}), (660, {LOAD: 500.1, EXP: 50.1})], buy=3.0, sell=2.0)
        e = c._stored["solar_saving_log"][-1]
        assert e["kwh_used"] == pytest.approx(0.1) and e["kwh_sold"] == pytest.approx(0.1)

    def test_battery_export_during_sun_sells_only_the_surplus(self):
        c = _coord({"solar_saving_log_started": "2026-12-01"},
                   states={IMP: 100.0, EXP: 50.0, SOL: 1000.0, LOAD: 500.0})
        _slot_ticks(c, [(360, {SOL: 1000.15, LOAD: 500.05, EXP: 50.75})], buy=3.0, sell=2.0)
        e = c._stored["solar_saving_log"][-1]
        assert e["kwh_used"] == pytest.approx(0.05) and e["kwh_sold"] == pytest.approx(0.10)
        assert e["dkk"] == pytest.approx(0.05 * 3.0 + 0.10 * 2.0)

    def test_first_load_reading_is_no_load_reading(self):
        c = _coord({"solar_saving_log_started": "2026-12-01"}, states={IMP: 100.0, EXP: 50.0, SOL: 1000.0})
        # The load counter appears with the step: no previous reading, so the
        # slot has no load and export counts as solar first.
        _slot_ticks(c, [(360, {SOL: 1001.0, EXP: 50.4, LOAD: 500.0})])
        e = c._stored["solar_saving_log"][-1]
        assert e["kwh_sold"] == pytest.approx(0.4)

    def test_grid_import_does_not_change_the_solar_saving(self):
        c = _coord({"solar_saving_log_started": "2026-12-01"}, states={IMP: 100.0, EXP: 50.0, SOL: 1000.0})
        _slot_ticks(c, [(360, {SOL: 1001.0, IMP: 109.0})], buy=2.5)
        assert c._stored["solar_saving_log"][-1]["dkk"] == pytest.approx(2.5)

    def test_first_entry_starts_at_the_baseline_reading(self):
        c = _coord(states={IMP: 100.0, EXP: 50.0, SOL: 1000.0})
        _tick(c, T10)
        assert c._stored["solar_saving_log"][-1]["since_ts"] == T10
        assert c._stored["solar_saving_log_started"] == DAY
        assert c._solar_backfill_due == T10           # whole hours can be filled now

    def test_first_entry_after_a_restart_starts_at_the_stored_reading(self):
        c = _coord({"energy_counter_last": {"solar": {"v": 1000.0, "t": T10 - 200}}},
                   states={IMP: 100.0, EXP: 50.0, SOL: 1000.5})
        _tick(c, T10 + 100)
        assert c._stored["solar_saving_log"][-1]["since_ts"] == T10 - 200

    def test_solar_before_midnight_stays_on_today_without_an_entry_for_yesterday(self):
        c = _coord({"energy_counter_last": {"solar": {"v": 1000.0, "t": MIDNIGHT - 200}}},
                   states={IMP: 100.0, EXP: 50.0, SOL: 1001.5})
        _tick(c, MIDNIGHT + 100)
        assert _entry(c._stored["solar_energy_log"], DAY)["kwh"] == pytest.approx(1.5)


STORED = {
    "savings_range_start": "2026-12-02",
    "savings_range_end": "2026-12-03",
    "import_cost_log": [{"date": "2026-12-02", "dkk": 30.0, "kwh": 12.0},
                        {"date": "2026-12-03", "dkk": 20.0, "kwh": 8.0}],
    "export_income_log": [],
}


class TestPeriodSummary:
    def test_solar_saving_for_the_period(self):
        stored = {**STORED, "solar_saving_log": [
            {"date": "2026-12-01", "dkk": 99.0}, {"date": "2026-12-02", "dkk": 12.5},
            {"date": "2026-12-03", "dkk": 7.5}]}
        s = _coord(stored).get_period_summary()
        assert s["period_solar_saving"] == 20.0
        assert s["period_solar_saving_days_without_data"] == 0

    def test_missing_and_partial_days(self):
        stored = {**STORED, "solar_saving_log": [{"date": "2026-12-03", "dkk": 4.0, "since_ts": 1.0}]}
        s = _coord(stored).get_period_summary()
        assert s["period_solar_saving"] == 4.0                     # as far as counted
        assert s["period_solar_saving_days_without_data"] == 2
        stored["solar_saving_log"] = [{"date": "2026-12-02", "dkk": 3.0},
                                      {"date": "2026-12-03", "dkk": 4.0, "incomplete": True}]
        s = _coord(stored).get_period_summary()
        assert s["period_solar_saving"] == 7.0
        assert s["period_solar_saving_days_without_data"] == 1

    def test_no_solar_data_at_all_is_none(self):
        s = _coord(dict(STORED)).get_period_summary()
        assert s["period_solar_saving"] is None


def _ts(day: str, hour: int) -> float:
    return time.mktime(date.fromisoformat(day).timetuple()) + hour * 3600


PAST = "2026-12-01"


class TestBackfill:
    def _run(self, c, stats, now=None):
        job = AsyncMock(return_value=stats)

        async def ready():
            return True

        recorder = SimpleNamespace(
            get_instance=lambda hass: SimpleNamespace(
                async_db_ready=ready(), async_add_executor_job=job),
        )
        statistics = SimpleNamespace(statistics_during_period=None)
        dt_util = SimpleNamespace(
            start_of_local_day=lambda d: datetime(d.year, d.month, d.day),
            now=lambda: now or datetime.now(),
            as_local=lambda d: d.astimezone(),
        )
        modules = {
            "homeassistant.components.recorder": recorder,
            "homeassistant.components.recorder.statistics": statistics,
            "homeassistant.util": SimpleNamespace(dt=dt_util),
            "homeassistant.util.dt": dt_util,
        }
        c._store = SimpleNamespace(async_save=AsyncMock())
        c._own_entity_id = lambda domain, key: f"sensor.{key}"
        with patch.dict("sys.modules", modules), patch(
            "custom_components.battery_arbitrage.discovery._by_uid_suffix", return_value=None,
        ):
            _run(c.async_backfill_solar_saving())
        return job

    def _stats(self, day, rows, hours=range(24)):
        """Statistics for every hour of `day`; `rows` maps hour -> (solar, export, buy, sell)."""
        out = {SOL: [], EXP: [], "sensor.buy_price_breakdown": [], "sensor.export_price": []}
        for hour in hours:
            solar, export, buy, sell = rows.get(hour, (0.0, 0.0, 2.0, 1.0))
            ts = _ts(day, hour)
            out[SOL].append({"start": ts, "change": solar})
            out[EXP].append({"start": ts, "change": export})
            out["sensor.buy_price_breakdown"].append({"start": ts, "mean": buy})
            out["sensor.export_price"].append({"start": ts, "mean": sell})
        return out

    def _past(self, **states):
        return _coord({"import_cost_log": [{"date": PAST, "dkk": 1.0, "kwh": 1.0}],
                       "solar_saving_log_started": "2026-12-08"},
                      states={SOL: 1.0, EXP: 1.0, **states})

    def test_past_day_is_filled_per_hour(self):
        c = self._past()
        self._run(c, self._stats(PAST, {11: (2.0, 0.0, 3.0, 2.0), 12: (2.0, 0.5, 3.5, 2.5)}))
        e = _entry(c._stored["solar_saving_log"], PAST)
        assert e["dkk"] == pytest.approx(2.0 * 3.0 + 1.5 * 3.5 + 0.5 * 2.5)
        assert e["kwh_used"] == pytest.approx(3.5) and e["kwh_sold"] == pytest.approx(0.5)
        assert "incomplete" not in e
        assert c._stored["solar_saving_backfill_through"] == PAST

    def test_backfill_uses_the_load_counter(self):
        c = self._past(**{LOAD: 1.0})
        stats = self._stats(PAST, {13: (1.5, 8.0, 3.0, 2.0)})
        stats[LOAD] = [{"start": _ts(PAST, 13), "change": 0.5}]
        self._run(c, stats)
        e = _entry(c._stored["solar_saving_log"], PAST)
        assert e["kwh_used"] == pytest.approx(0.5) and e["kwh_sold"] == pytest.approx(1.0)
        assert e["dkk"] == pytest.approx(0.5 * 3.0 + 1.0 * 2.0)

    def test_hour_with_solar_but_no_price_marks_the_day_incomplete(self):
        c = self._past()
        stats = self._stats(PAST, {11: (2.0, 0.0, 3.0, 2.0), 12: (1.0, 0.0, 3.0, 2.0)})
        stats["sensor.buy_price_breakdown"] = [r for r in stats["sensor.buy_price_breakdown"]
                                               if r["start"] != _ts(PAST, 12)]
        self._run(c, stats)
        e = _entry(c._stored["solar_saving_log"], PAST)
        assert e["incomplete"] is True and e["dkk"] == pytest.approx(6.0)

    def test_export_only_day_is_a_target(self):
        c = _coord({"export_income_log": [{"date": PAST, "dkk": 1.0, "kwh": 1.0}],
                    "solar_saving_log_started": "2026-12-08"}, states={SOL: 1.0, EXP: 1.0})
        self._run(c, self._stats(PAST, {12: (1.0, 0.0, 3.0, 2.0)}))
        assert _entry(c._stored["solar_saving_log"], PAST)["dkk"] == pytest.approx(3.0)

    def test_days_are_tried_once(self):
        c = self._past()
        self._run(c, {})                                   # no statistics for the day
        assert c._stored["solar_saving_log"] == []
        assert c._stored["solar_saving_backfill_through"] == PAST
        job = self._run(c, {})
        assert job.await_count == 0

    def test_first_day_gets_the_hours_before_the_upgrade_once(self):
        since = _ts(PAST, 13) + 600                        # 13:10
        c = _coord({"solar_saving_log_started": PAST,
                    "solar_saving_log": [{"date": PAST, "dkk": 1.0, "kwh_used": 0.5,
                                          "kwh_sold": 0.0, "since_ts": since}]},
                   states={SOL: 1.0, EXP: 1.0})
        stats = self._stats(PAST, {11: (2.0, 0.0, 3.0, 2.0), 12: (1.0, 0.0, 3.0, 2.0),
                                   13: (6.0, 0.0, 3.0, 2.0)})
        self._run(c, stats)
        e = c._stored["solar_saving_log"][-1]
        assert "since_ts" not in e and "incomplete" not in e
        assert e["dkk"] == pytest.approx(1.0 + 3.0 * 3.0 + 1.0 * 3.0)   # 11, 12, and 10 min of 13
        self._run(c, stats)
        assert c._stored["solar_saving_log"][-1]["dkk"] == pytest.approx(13.0)

    def test_first_day_fills_whole_hours_now_and_its_last_hour_later(self):
        since = _ts(PAST, 13) + 600
        c = _coord({"solar_saving_log_started": PAST,
                    "solar_saving_log": [{"date": PAST, "dkk": 1.0, "kwh_used": 0.5,
                                          "kwh_sold": 0.0, "since_ts": since}]},
                   states={SOL: 1.0, EXP: 1.0})
        now = datetime.fromtimestamp(_ts(PAST, 13) + 1200)          # 13:20, hour 13 not compiled
        self._run(c, self._stats(PAST, {11: (2.0, 0.0, 3.0, 2.0)}, hours=range(13)), now=now)
        e = c._stored["solar_saving_log"][-1]
        assert e["since_ts"] == since and e["dkk"] == pytest.approx(7.0)   # hours 0-12 in
        assert e["filled_to"] == _ts(PAST, 13)
        assert c._solar_backfill_due == pytest.approx(now.timestamp() + 1800)
        later = datetime.fromtimestamp(_ts(PAST, 15))
        self._run(c, self._stats(PAST, {11: (2.0, 0.0, 3.0, 2.0), 13: (6.0, 0.0, 3.0, 2.0)},
                                 hours=range(15)), now=later)
        e = c._stored["solar_saving_log"][-1]
        assert "since_ts" not in e and "filled_to" not in e and "incomplete" not in e
        assert e["dkk"] == pytest.approx(7.0 + 1.0 * 3.0)                # 10 min of hour 13

    def test_hour_missing_before_compiled_hours_is_final(self):
        since = _ts(PAST, 13) + 600
        c = _coord({"solar_saving_log_started": PAST,
                    "solar_saving_log": [{"date": PAST, "dkk": 0.0, "kwh_used": 0.0,
                                          "kwh_sold": 0.0, "since_ts": since}]},
                   states={SOL: 1.0, EXP: 1.0})
        stats = self._stats(PAST, {}, hours=[h for h in range(15) if h != 9])
        self._run(c, stats, now=datetime.fromtimestamp(_ts(PAST, 15)))
        e = c._stored["solar_saving_log"][-1]
        assert e["incomplete"] is True and "since_ts" not in e


def test_period_card_shows_solar_saving_and_bill_net():
    js = (Path(__file__).resolve().parent.parent / "custom_components" / "battery_arbitrage"
          / "www" / "solar-ai-cards.js").read_text(encoding="utf-8")
    card = js.split("class SolarAiPeriodCard", 1)[1].split("const PERIOD_CSS", 1)[0]
    assert "num('import_cost') - num('export_income')" in card
    assert "money(savingV)" in card
    assert "money(a('saving'))" not in card
    assert "grid_net_hint" in card
    block = js.split("const PERIOD_L10N = {", 1)[1].split("\n  };", 1)[0]
    assert "grid_net_hint: 'Købt minus solgt.'" in block and "grid_net_hint: 'Bought minus sold.'" in block
    assert block.count("missing_saving:") == 2
