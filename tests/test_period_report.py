"""v1.35.0 — period report: presets, period totals and the meter-counter
accumulation behind them."""
from __future__ import annotations

from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from custom_components.battery_arbitrage import const as C
from custom_components.battery_arbitrage.coordinator import BatteryArbitrageCoordinator

IMP = C.FOXESS_GRID_IMPORT_TOTAL
EXP = C.FOXESS_GRID_EXPORT_TOTAL
CHG = C.FOXESS_BATTERY_CHARGE_TOTAL
DIS = C.FOXESS_BATTERY_DISCHARGE_TOTAL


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


class TestPresets:
    @pytest.mark.parametrize("preset,expected", [
        ("today", (date(2026, 12, 9), date(2026, 12, 9))),
        ("this_week", (date(2026, 12, 7), date(2026, 12, 9))),       # Monday
        ("this_month", (date(2026, 12, 1), date(2026, 12, 9))),
        ("last_month", (date(2026, 11, 1), date(2026, 11, 30))),
        ("this_year", (date(2026, 1, 1), date(2026, 12, 9))),
    ])
    def test_ranges(self, preset, expected):
        assert BatteryArbitrageCoordinator.report_period_for(preset, date(2026, 12, 9)) == expected

    def test_last_month_in_january(self):
        assert BatteryArbitrageCoordinator.report_period_for("last_month", date(2027, 1, 15)) == (
            date(2026, 12, 1), date(2026, 12, 31))

    def test_unknown_preset(self):
        with pytest.raises(ValueError):
            BatteryArbitrageCoordinator.report_period_for("forever", date(2026, 12, 9))

    def test_service_presets_match(self):
        for p in C.REPORT_PERIOD_PRESETS:
            BatteryArbitrageCoordinator.report_period_for(p, date(2026, 12, 9))


STORED = {
    "savings_range_start": "2026-12-02",
    "savings_range_end": "2026-12-03",
    "import_cost_log": [
        {"date": "2026-12-01", "dkk": 50.0, "kwh": 20.0},
        {"date": "2026-12-02", "dkk": 30.0, "kwh": 12.0},
        {"date": "2026-12-03", "dkk": 20.0, "kwh": 8.0},
    ],
    "export_income_log": [
        {"date": "2026-12-02", "dkk": 10.0, "kwh": 5.0},
        {"date": "2026-12-03", "dkk": 6.0, "kwh": 4.0},
    ],
    "action_log": [
        {"type": "charge", "start_ts": "2026-12-01T02:00", "end_ts": "2026-12-01T03:00",
         "kwh": 5.0, "dkk": 10.0, "price": 2.0},
        {"type": "charge", "start_ts": "2026-12-02T02:00", "end_ts": "2026-12-02T03:00",
         "kwh": 4.0, "dkk": 8.0, "price": 2.0},
        {"type": "export", "start_ts": "2026-12-03T18:00", "end_ts": "2026-12-03T19:00",
         "kwh": 3.0, "dkk": 9.0, "price": 3.0},
    ],
}


class TestPeriodSummary:
    def test_grid_totals_for_the_period(self):
        s = _coord({**STORED}).get_period_summary()
        assert (s["period_start"], s["period_end"]) == ("2026-12-02", "2026-12-03")
        assert s["period_import_kwh"] == 20.0 and s["period_import_cost"] == 50.0
        assert s["period_export_kwh"] == 9.0 and s["period_export_income"] == 16.0
        assert s["period_net"] == 34.0              # bought minus sold, as on the bill
        assert s["period_import_avg_price"] == 2.5
        assert s["period_days"] == 2

    def test_battery_trades_for_the_period(self):
        s = _coord({**STORED}).get_period_summary()
        assert s["period_battery_charges"] == 1 and s["period_battery_charge_cost"] == 8.0
        assert s["period_battery_sales"] == 1 and s["period_battery_sale_income"] == 9.0
        assert s["period_battery_net"] == 1.0
        assert [t["start_ts"] for t in s["period_trades"]] == ["2026-12-03T18:00", "2026-12-02T02:00"]

    def test_reversed_dates_are_swapped(self):
        stored = {**STORED, "savings_range_start": "2026-12-03", "savings_range_end": "2026-12-02"}
        assert _coord(stored).get_period_summary()["period_import_cost"] == 50.0

    def test_days_without_kwh_count_money_but_not_kwh(self):
        stored = {**STORED, "import_cost_log": [
            {"date": "2026-12-02", "dkk": 30.0},
            {"date": "2026-12-03", "dkk": 20.0, "kwh": 8.0, "kwh_partial": True},
        ]}
        s = _coord(stored).get_period_summary()
        assert s["period_import_cost"] == 50.0
        assert s["period_import_kwh"] == 0.0
        assert s["period_days_without_kwh"] == 2
        assert s["period_import_avg_price"] is None


class TestSolarAndSaving:
    def test_solar_kwh_and_saving_for_the_period(self):
        stored = {**STORED,
                  "solar_energy_log": [{"date": "2026-12-01", "kwh": 9.0},
                                       {"date": "2026-12-02", "kwh": 4.0},
                                       {"date": "2026-12-03", "kwh": 2.5}],
                  "baseline_cost_log": [{"date": "2026-12-01", "dkk": 99.0},
                                        {"date": "2026-12-02", "dkk": 40.0},
                                        {"date": "2026-12-03", "dkk": 25.0}]}
        s = _coord(stored).get_period_summary()
        assert s["period_solar_kwh"] == 6.5
        assert s["period_solar_days_without_kwh"] == 0
        # (40 - 30 + 10) + (25 - 20 + 6)
        assert s["period_saving"] == 31.0

    def test_missing_and_partial_solar_days(self):
        stored = {**STORED, "solar_energy_log": [{"date": "2026-12-03", "kwh": 2.5, "kwh_partial": True}]}
        s = _coord(stored).get_period_summary()
        assert s["period_solar_kwh"] == 0.0
        assert s["period_solar_days_without_kwh"] == 2
        assert s["period_saving"] is None


class TestCounterDelta:
    def test_first_reading_is_a_baseline(self):
        c = _coord(states={IMP: 100.0})
        assert c._counter_delta("grid_import", IMP, 1000.0) == 0.0
        c.hass.states.values[IMP] = 100.4
        assert c._counter_delta("grid_import", IMP, 1300.0) == pytest.approx(0.4)

    def test_missing_counter_returns_none(self):
        assert _coord()._counter_delta("grid_import", IMP, 0.0) is None

    def test_reset_jump_and_gap_count_zero(self):
        c = _coord(states={IMP: 100.0})
        c._counter_delta("grid_import", IMP, 0.0)
        c.hass.states.values[IMP] = 90.0                    # reset
        assert c._counter_delta("grid_import", IMP, 300.0) == 0.0
        c.hass.states.values[IMP] = 200.0                   # jump
        assert c._counter_delta("grid_import", IMP, 600.0) == 0.0
        c.hass.states.values[IMP] = 201.0                   # gap over an hour
        assert c._counter_delta("grid_import", IMP, 600.0 + 3601) == 0.0

    def test_unavailable_keeps_the_last_reading(self):
        c = _coord(states={IMP: 100.0})
        c._counter_delta("grid_import", IMP, 0.0)
        c.hass.states.values[IMP] = "unavailable"
        assert c._counter_delta("grid_import", IMP, 300.0) == 0.0
        c.hass.states.values[IMP] = 100.6
        assert c._counter_delta("grid_import", IMP, 600.0) == pytest.approx(0.6)


def _tick(c, ts, **values):
    c.hass.states.values.update(values)
    with patch("custom_components.battery_arbitrage.coordinator.datetime") as dt, patch(
        "custom_components.battery_arbitrage.discovery._by_uid_suffix", return_value=None,
    ):
        dt.now.return_value.timestamp.return_value = ts
        c._accumulate_grid_energy("2026-12-09", 5 / 60, grid_import_kw=9.9,
                                  buy_price_now=2.0, export_price=1.0)


class TestAccumulateGridEnergy:
    def test_counters_drive_kwh_and_money(self):
        c = _coord(states={IMP: 100.0, EXP: 50.0, CHG: 10.0, DIS: 20.0})
        _tick(c, 0.0)
        _tick(c, 300.0, **{IMP: 100.5, EXP: 50.2})
        imp = c._stored["import_cost_log"][-1]
        exp = c._stored["export_income_log"][-1]
        assert imp["kwh"] == pytest.approx(0.5) and imp["dkk"] == pytest.approx(1.0)
        assert exp["kwh"] == pytest.approx(0.2) and exp["dkk"] == pytest.approx(0.2)

    def test_power_fallback_without_counters(self):
        c = _coord()
        _tick(c, 0.0)
        imp = c._stored["import_cost_log"][-1]
        assert imp["kwh"] == pytest.approx(9.9 * 5 / 60)

    def test_upgrade_day_entry_is_marked_partial(self):
        c = _coord({"import_cost_log": [{"date": "2026-12-09", "dkk": 5.0}]}, states={IMP: 100.0})
        _tick(c, 0.0)
        _tick(c, 300.0, **{IMP: 100.5})
        entry = c._stored["import_cost_log"][-1]
        assert entry["kwh_partial"] is True and entry["dkk"] == pytest.approx(6.0)

    def test_solar_counter_per_day_first_day_partial(self):
        sol = C.FOXESS_SOLAR_TOTAL
        c = _coord(states={IMP: 100.0, EXP: 50.0, sol: 1000.0})
        _tick(c, 0.0)
        _tick(c, 300.0, **{sol: 1000.7})
        _tick(c, 600.0, **{sol: 1001.0})
        entry = c._stored["solar_energy_log"][-1]
        assert entry["kwh"] == pytest.approx(1.0) and entry["kwh_partial"] is True

    def test_open_charge_session_counts_battery_charge(self):
        c = _coord(states={IMP: 100.0, EXP: 50.0, CHG: 10.0, DIS: 20.0})
        _tick(c, 0.0)
        c._open_action = {"type": "charge", "start_ts": "2026-12-09T02:00", "soc_start": 50.0, "price": 2.0}
        _tick(c, 300.0, **{CHG: 10.8})
        _tick(c, 600.0, **{CHG: 11.5})
        assert c._open_action["kwh_counted"] == pytest.approx(1.5)
        assert c._open_action["dkk_counted"] == pytest.approx(3.0)


def test_logs_page_starts_with_the_period_card():
    import json
    from pathlib import Path

    import yaml

    base = Path(__file__).resolve().parent.parent / "custom_components" / "battery_arbitrage"
    entity_map = json.loads((base / "dashboards" / "entity_map.json").read_text(encoding="utf-8"))
    for lang in ("da", "en"):
        dash = yaml.safe_load((base / "dashboards" / f"dashboard_{lang}.yaml").read_text(encoding="utf-8"))
        view = next(v for v in dash["views"] if v.get("path") == "logs")
        card = view["cards"][0]["cards"][0]
        assert card["type"] == "custom:solar-ai-period-card", lang
        for key in ("entity", "start_entity", "end_entity"):
            assert card[key] in entity_map, (lang, key)


def test_logs_page_tables_use_the_log_card():
    import json
    from pathlib import Path

    import yaml

    base = Path(__file__).resolve().parent.parent / "custom_components" / "battery_arbitrage"
    entity_map = json.loads((base / "dashboards" / "entity_map.json").read_text(encoding="utf-8"))
    js = (base / "www" / "solar-ai-cards.js").read_text(encoding="utf-8")
    assert "customElements.define('solar-ai-log-card', SolarAiLogCard)" in js
    for lang in ("da", "en"):
        dash = yaml.safe_load((base / "dashboards" / f"dashboard_{lang}.yaml").read_text(encoding="utf-8"))
        cards = next(v for v in dash["views"] if v.get("path") == "logs")["cards"][0]["cards"]
        logs = [c for c in cards if c["type"] == "custom:solar-ai-log-card"]
        assert [c["entity"] for c in logs] == [
            "sensor.solar_ai_lader_sessions_log", "sensor.solar_ai_solgulv_log_blokering"], lang
        assert all(c["entity"] in entity_map for c in logs)
        assert not [c for c in cards if c["type"] in ("markdown", "vertical-stack")], lang
