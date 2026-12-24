"""Data coordinator for Battery Arbitrage — the core brain."""
from __future__ import annotations

import asyncio
import logging
import shutil
import statistics
import time
from bisect import bisect_right
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from . import charge_guard, energy_split
from .const import (
    CHARGE_GUARD_NOTIFICATION_ID,
    CONF_CURRENCY,
    DEFAULT_CURRENCY,
    CALIBRATION_MAX_SAMPLES,
    CALIBRATION_MAX_SOC,
    CALIBRATION_MIN_CHARGE_KW,
    CONF_DSO_GLN,
    ENERGINET_TARIFF_CODES,
    DEFAULT_BATTERY_CAPACITY,
    DEFAULT_BATTERY_FLOOR_SOC,
    DEFAULT_BATTERY_MAX_SOC,
    DEFAULT_ELAFGIFT_DKK_KWH,
    DEFAULT_FAST_POLL_SECONDS,
    DEFAULT_MIN_SPREAD_ARBITRAGE,
    DEFAULT_ROUND_TRIP_EFFICIENCY,
    CONF_FAST_POLL_INTERVAL,
    DEFAULT_DSO_GLN,
    ENERGINET_GLN,
    GRID_MAX_KW,
    GRID_SAFETY_MARGIN_KW,
    GRID_MIN_CHARGE_KW,
    CHARGE_RECAP_DEADBAND_KW,
    DEFAULT_VAT_PCT,
    DEFAULT_EXPORT_FEE,
    LEARNING_TICK_INTERVAL_SECONDS,
    TARIFF_REFRESH_INTERVAL_SECONDS,
    PRICE_RETRY_AFTER_FAIL_SECONDS,
    TARIFF_SCHEDULE_REFRESH_SECONDS,
    EV_CHARGE_BLOCK_PROBABILITY,
    EV_CHARGE_THRESHOLD_W,
    EV_LEARNING_ALPHA,
    EV_MAX_KW_HIGH_POWER_FRACTION,
    EV_MAX_KW_LEARNING_ALPHA,
    HOUSE_LOAD_LEARNING_ALPHA,
    HOUSE_LOAD_OUTLIER_FACTOR,
    HOUSE_LOAD_WARM_THRESHOLD_KW,
    SEASON_SOLAR_THRESHOLD_KWH,
    SOLAR_DAILY_SAMPLES_MAX,
    DOMAIN,
    EVCC_API_BATTERY_MODE,
    EVCC_API_GRID,
    EVCC_API_SOLAR,
    EVCC_API_STATE,
    EV_MODE_NOW,
    CONF_BATTERY_CHARGE_ENTITY,
    CONF_BATTERY_CHARGE_TOTAL_ENTITY,
    CONF_BATTERY_DISCHARGE_ENTITY,
    CONF_BATTERY_DISCHARGE_TOTAL_ENTITY,
    CONF_BATTERY_SOC_ENTITY,
    CONF_CELL_TEMP_ENTITY,
    FOXESS_BATTERY_CHARGE_POWER,
    FOXESS_BATTERY_DISCHARGE_POWER,
    FOXESS_BATTERY_SOC,
    FOXESS_CELL_TEMP_LOW,
    FOXESS_FEED_IN,
    FOXESS_FORCE_CHARGE_ENTITY,
    FOXESS_FORCE_DISCHARGE_ENTITY,
    FOXESS_MIN_SOC_ON_GRID_ENTITY,
    CONF_FOXESS_MIN_SOC_ENTITY,
    FOXESS_MAX_DISCHARGE_ENTITY,
    CONF_FOXESS_MAX_DISCHARGE_ENTITY,
    FOXESS_LOAD_POWER,
    FOXESS_WORK_MODE_ENTITY,
    FOXESS_EXPORT_LIMIT_REGISTER,
    LEGACY_EXPORT_AUTOMATION,
    LOAD_HISTORY_MAX_SAMPLES,
    MIN_EXPORTABLE_KWH,
    NEXT_DAY_PRICES_LOCAL,
    SOLAR_SURPLUS_HOLD_KW,
    SAVINGS_LOG_MAX_DAYS,
    BRIDGE_PRICE_TOLERANCE,
    SOLAR_P10_TRUST_RATIO,
    INVERTER_STANDBY_KW,
    MIN_GRID_CHARGE_KWH,
    MIN_PRICE_SLOTS_FOR_GRID_CHARGE,
    MIN_PRICE_RANGE_FOR_GRID_CHARGE,
    MODE_DISABLED,
    MODE_EXPORTING,
    MODE_GRID_CHARGING,
    MODE_NORMAL,
    SOLAR_ACCURACY_COMPARISON_W,
    SOLAR_ACCURACY_MAX_SAMPLES,
    SOLAR_ACCURACY_MIN_FORECAST_W,
    SOLAR_ACCURACY_MIN_SAMPLES,
    SOLAR_ACCURACY_WINDOW,
    SOLAR_ACCURACY_HOUR_BUCKET_MAX,
    SOLAR_ACCURACY_HOUR_MIN_SAMPLES,
    SOLAR_CURTAILMENT_FLOW_THRESHOLD_KW,
    PREDICTION_LOG_MAX,
    PREDICTION_MAE_WINDOW_SLOTS,
    PREDICTION_MAE_WINDOW_SLOTS_LONG,
    PREDICTION_WARMUP_SECONDS,
    DEFAULT_SOLAR_CONFIDENCE_PCT,
    EV_SESSION_DP_HORIZON_H,
    ELAFGIFT_OLD_DEFAULT_DKK_KWH,
    DEFAULT_PLANNER_HOUSE_LOAD_FACTOR,
    HOUSE_LOAD_HALF_LIFE_DAYS,
    HOUSE_LOAD_HISTORY_KEEP_DAYS,
    PEAK_TARIFF_FROM_HOUR,
    PEAK_TARIFF_TO_HOUR,
    HOUSE_LOAD_PEAK_MIN_SOC,
    PEAK_COVER_PERCENTILE,
    PEAK_COVER_MIN_DAYS,
    HOUSE_LOAD_MIN_DAYS,
    HOUSE_LOAD_MIN_TICKS_PER_HOUR,
    HOUSE_LOAD_WINDOW_DAYS,
    HOUSE_SCORECARD_FROM_HOUR,
    HOUSE_SCORECARD_KEEP_DAYS,
    HOUSE_SCORECARD_WINDOW,
    HOUSE_TODAY_CORRECTION_FROM_HOUR,
    HOUSE_TODAY_CORRECTION_MAX,
    HOUSE_TODAY_CORRECTION_MIN,
    HOUSE_TODAY_CORRECTION_SPAN_H,
    HOUSE_TODAY_CORRECTION_TO_HOUR,
    PLAN_REFRESH_SECONDS,
    DYNAMIC_FLOOR_MAX_SOC,
    DEFAULT_PHYSICAL_FLOOR_SOC,
    DYNAMIC_FLOOR_REFILL_MAX_H,
    DYNAMIC_FLOOR_SOLAR_ONSET_FACTOR,
    DYNAMIC_FLOOR_RESERVE_FACTOR,
    OVERNIGHT_START_HOUR,
    OVERNIGHT_END_HOUR,
    OVERNIGHT_MIN_TICKS,
    OVERNIGHT_SAMPLES_MAX,
    OVERNIGHT_MIN_NIGHTS,
    DEFAULT_RESERVE_PERCENTILE_PCT,
    RESERVE_FACTOR_MIN,
    RESERVE_FACTOR_MAX,
    RESERVE_RATIO_SANE_LO,
    RESERVE_RATIO_SANE_HI,
    MODEL_HEALTH_CAPACITY_DRIFT_FRAC,
    MODEL_HEALTH_EFFICIENCY_LO,
    MODEL_HEALTH_EFFICIENCY_HI,
    MODEL_HEALTH_SOLAR_LO,
    MODEL_HEALTH_SOLAR_HI,
    MODEL_HEALTH_SOC_MAE_PCT,
    MODEL_HEALTH_AUTORESET_STREAK,
    STORAGE_KEY,
    STORAGE_VERSION,
    DEFAULT_DISK_ALARM_THRESHOLD_PCT,
    DISK_ALARM_RECOVERY_HYSTERESIS_PCT,
    STROMLIGNING_SPOTPRICE_EX_VAT,
    TEMP_BUCKETS,
    VACATION_MIN_DURATION,
    VACATION_SHORT_WINDOW,
    VACATION_THRESHOLD,
    WORK_MODE_EXPORT,
    WORK_MODE_FORCE_DISCHARGE,
    WORK_MODE_FORCE_CHARGE,
    WORK_MODE_SELF_USE,
    EVCC_BATTERY_CHARGE,
    EVCC_BATTERY_NORMAL,
    EVCC_BATTERY_HOLD,
    EVCC_BATTERY_HOLD_DISCHARGE,
    EVCC_BATTERY_UNKNOWN,
    EV_MODE_MIN_PV,
    FOXESS_BATTERY_CHARGE_TOTAL,
    FOXESS_GRID_EXPORT_TOTAL,
    FOXESS_GRID_IMPORT_TOTAL,
    GRID_EXPORT_TOTAL_SUFFIX,
    GRID_IMPORT_TOTAL_SUFFIX,
    FOXESS_SOLAR_TOTAL,
    SOLAR_TOTAL_SUFFIX,
    LOAD_TOTAL_SUFFIX,
    FOXESS_LOAD_TOTAL,
    COUNTER_MAX_GAP_S,
    COUNTER_MAX_STEP_KWH,
    PERIOD_TRADES_MAX,
    FOXESS_BATTERY_DISCHARGE_TOTAL,
    CAPACITY_MIN_SOC,
    CAPACITY_MAX_SOC,
    CAPACITY_MIN_DELTA_SOC,
    CAPACITY_MIN_CHARGE_KW,
    CAPACITY_MIN_SAMPLES,
    CAPACITY_MAX_SAMPLES,
    CAPACITY_DIS_MIN_SOC,
    CAPACITY_DIS_MAX_SOC,
    CAPACITY_DIS_MIN_DROP_SOC,
    CAPACITY_DIS_MAX_CHARGE_KW,
    CAPACITY_DIS_MIN_SAMPLES,
    CAPACITY_DIS_MAX_SAMPLES,
    CAPACITY_DIS_CLAMP_FRAC,
    CONF_SPOT_PRICE_ENTITY,
    CONF_STROMLIGNING_ENTITY,
    CONF_PRICE_AREA,
    DEFAULT_PRICE_AREA,
    EDS_ELSPOT_URL,
    DEFAULT_MAX_EXPORT_KW,
    DEFAULT_MIN_EXPORT_PRICE,
    DEFAULT_SPOT_MARKUP,
    DEFAULT_BATTERY_DEGRADATION_COST,
    DEFAULT_TERMINAL_VALUE_FALLBACK,
    CONF_SOLAR_FORECAST_SOURCE,
    CONF_FORECAST_SOLAR_ENTITY,
    CONF_SOLCAST_ENTITY,
    CONF_SOLCAST_TOMORROW_ENTITY,
    CONF_LIVE_DATA_SOURCE,
    CONF_FOXESS_GRID_IMPORT_ENTITY,
    CONF_FOXESS_GRID_EXPORT_ENTITY,
    CONF_FOXESS_PV_POWER_ENTITY,
    CONF_FOXESS_LOAD_POWER_ENTITY,
    DEFAULT_SOLAR_FORECAST_SOURCE,
    DEFAULT_LIVE_DATA_SOURCE,
    DEFAULT_EVCC_URL,
    DEFAULT_FOXESS_GRID_IMPORT,
    DEFAULT_FOXESS_GRID_EXPORT,
    DEFAULT_FOXESS_PV_POWER,
    DEFAULT_FOXESS_LOAD_POWER,
    SOLAR_SOURCE_EVCC,
    SOLAR_SOURCE_FORECAST_SOLAR,
    SOLAR_SOURCE_SOLCAST,
    SOLAR_SOURCE_AUTO,
    LIVE_SOURCE_EVCC,
    LIVE_SOURCE_HYBRID,
    LIVE_SOURCE_FOXESS,
    CONF_EV_CONTROLLER_ENABLED,
    CONF_EV_OCPP_CHARGE_POINT_ID,
    CONF_EV_OCPP_STATUS_ENTITY,
    CONF_EV_OCPP_POWER_ENTITY,
    CONF_EV_DEFAULT_MODE,
    CONF_EV_MIN_CHARGE_KW,
    CONF_EV_MAX_CHARGE_KW,
    EV_MODE_LOCKED,
    EV_MODE_PV,
    EV_MODE_PV_BATTERY,
    EV_MODE_FULL,
    DEFAULT_EV_CONTROLLER_ENABLED,
    DEFAULT_EV_DEFAULT_MODE,
    DEFAULT_EV_MIN_CHARGE_KW,
    DEFAULT_EV_MAX_CHARGE_KW,
    EV_VOLTAGE,
    EV_PHASES,
    EV_OCPP_MIN_AMPS,
    EV_OCPP_MAX_AMPS,
    EV_HYSTERESIS_START_TICKS,
    EV_HYSTERESIS_STOP_TICKS,
    EV_MAX_AMP_STEP_PER_TICK,
    EV_MIN_AMP_CHANGE,
    EV_RATE_REASSERT_SECONDS,
    EV_STUCK_RESYNC_SECONDS,
    EV_STUCK_RECOVER_SECONDS,
    EV_STUCK_RECOVER_COOLDOWN_SECONDS,
    EV_STUCK_DELIVERING_KW,
    EV_CURTAILMENT_PROBE_SECONDS,
    EV_CURTAILMENT_PROBE_COOLDOWN_SECONDS,
    EV_OVERRIDE_SOFT_COOLDOWN_SECONDS,
    EV_OVERRIDE_RAMP_INTERVAL_SECONDS,
    EV_OVERRIDE_RAMP_GRID_IMPORT_THRESHOLD_KW,
    EV_OVERRIDE_RAMP_FREEZE_SECONDS,
    EV_OVERRIDE_RAMP_BATTERY_DISCHARGE_THRESHOLD_KW,
    EV_OVERRIDE_NEAR_FULL_SOC,
    EV_OVERRIDE_3PH_RETRY_SECONDS,
    DEFAULT_EV_OVERRIDE_3PH_BRIDGE_MAX_MINUTES,
    EV_STOP_RECOVERY_SECONDS,
    EV_START_DROP_TIMEOUT_SECONDS,
    EV_COOL_ENTRY_SECONDS,
    EV_PV_DRAIN_BRIDGE_SECONDS,
    CONF_AUTO_FULL_ON_NEGATIVE_PRICE,
    DEFAULT_AUTO_FULL_ON_NEGATIVE_PRICE,
    AUTO_FULL_DEBOUNCE_SECONDS,
    CONF_EV_CONTROL_INTERVAL_SECONDS,
    CONF_EV_START_WINDOW_SECONDS,
    CONF_EV_STOP_WINDOW_SECONDS,
    CONF_EV_CHARGE_THRESHOLD_W,
    CONF_EV_BATTERY_PRIORITY_SOC,
    CONF_OCPP_EMBEDDED,
    CONF_OCPP_PORT,
    CONF_OCPP_RESTART_STRICT,
    CONF_BUY_PRICE_MODE,
    CONF_STROMLIGNING_SUPPLIER_ID,
    CONF_STROMLIGNING_PRODUCT_ID,
    CONF_STROMLIGNING_CUSTOMER_GROUP,
    CONF_STROMLIGNING_USE_MANUAL_OVERRIDES,
    CONF_SELL_SIDE_COMPANY,
    CONF_OCTOPUS_PRODUCT_CODE,
    CONF_OCTOPUS_REGION,
    CONF_TARIFF_FETCH_ENABLED,
    DEFAULT_TARIFF_FETCH_ENABLED,
    EV_BATTERY_LOCK_POWER_THRESHOLD_KW,
    EV_REQUEST_STALE_SECONDS,
    EV_MODE_SCHEDULED,
    CONF_EV_SCHEDULE_LINKS,
    CONF_EV_SCHEDULED_FALLBACK_MODE,
    DEFAULT_EV_SCHEDULED_FALLBACK_MODE,
    EV_SCHEDULE_LINKS_MAX,
    EV_SCHEDULE_LINK_MODE_OPTIONS,
    EV_SCHEDULE_LINK_MODE_STORAGE_PREFIX,
    EV_SCHEDULES_MAX,
    EV_SCHEDULE_DAYS,
    EV_SCHEDULE_DEFAULT_START,
    EV_SCHEDULE_DEFAULT_END,
    EV_SCHEDULE_DEFAULT_DAYS,
    EV_SCHEDULE_DEFAULT_MODE,
    DSO_OPTIONS,
    SELL_SIDE_COMPANY_OPTIONS,
    BUY_PRICE_MODE_MANUAL,
    BUY_PRICE_MODE_STROMLIGNING,
    BUY_PRICE_MODE_OCTOPUS,
    BUY_PRICE_MODE_PSTRYK,
    CONF_PSTRYK_API_KEY,
    DEFAULT_BUY_PRICE_MODE,
    DEFAULT_SELL_SIDE_COMPANY,
    DEFAULT_OCTOPUS_REGION,
    DEFAULT_STROMLIGNING_CUSTOMER_GROUP,
    DEFAULT_STROMLIGNING_USE_MANUAL_OVERRIDES,
    STROMLIGNING_CACHE_HOURS,
    OCTOPUS_CACHE_HOURS,
    DEFAULT_EV_CONTROL_INTERVAL_SECONDS,
    DEFAULT_EV_START_WINDOW_SECONDS,
    DEFAULT_EV_STOP_WINDOW_SECONDS,
    DEFAULT_EV_CHARGE_THRESHOLD_W,
    DEFAULT_EV_BATTERY_PRIORITY_SOC,
    DEFAULT_OCPP_EMBEDDED,
    DEFAULT_OCPP_PORT,
    EFFICIENCY_MIN_TOTAL_KWH,
)

_LOGGER = logging.getLogger(__name__)

# Danish market timezone (DST-aware). Used to interpret EDS/tariff local-time
# stamps and to derive local hours. Defined once here rather than rebuilt in
# each function that needs it.
_CPH_TZ = ZoneInfo("Europe/Copenhagen")


class BatteryArbitrageCoordinator(DataUpdateCoordinator):
    """Coordinator: fetches data, runs model, executes decisions."""

    def __init__(self, hass: HomeAssistant, config: dict[str, Any]) -> None:
        fast_poll = int(config.get(CONF_FAST_POLL_INTERVAL, DEFAULT_FAST_POLL_SECONDS))
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=fast_poll),
        )
        self.config = config
        # Integration version (from manifest.json); set by async_setup_entry so
        # a diagnostic sensor can surface it in the Settings pane.
        self.sw_version: str = "0.0.0"
        self._store = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._stored: dict[str, Any] = {}
        # v0.49.0 — disk-space alarm: latest reading + latched alarm state
        self._disk_usage: dict[str, Any] = {}
        self._disk_low: bool = False
        self._current_mode = MODE_NORMAL
        # Forces one mode assertion on the first decision after startup, so a
        # restart cannot leave the inverter in a mode this coordinator is
        # unaware of. In-memory by design: it must re-arm on every restart.
        self._startup_mode_asserted = False
        self._mode_reason = ""
        # v0.41.0 — language for user-facing strings (reasons, notifications).
        # Follows HA's configured language: Danish HA → Danish, anything else
        # → English. Display/notification text only; no behavioural effect.
        self._lang = "da" if str(getattr(hass.config, "language", "") or "").lower().startswith("da") else "en"
        self._enabled = False        # OFF by default — user enables after learning period
        self._we_set_evcc_mode = False  # True while WE have EVCC battery mode set non-normal
        self._prev_soc: float | None = None  # Previous tick SoC for capacity learning
        # Split-poll cache: tariff data refreshed hourly, live state refreshed every tick
        self._cached_solar_rates: dict[str, Any] = {}
        # v1.33.0 — True once the solar forecast has been fetched since start.
        # A forecast restored from storage is used for planning, but the fetch
        # keeps retrying every few minutes until a fresh one arrives.
        self._solar_fetched_since_start: bool = False
        self._cached_grid_rates: dict[str, Any] = {}
        self._last_tariff_refresh: datetime | None = None
        # DSO tariff schedule: 24-entry list (index = local hour), refreshed daily
        self._tariff_schedule: list[float] = [0.0] * 24
        self._last_tariff_schedule_refresh: datetime | None = None
        # Feed-in tariff components (flat-rate, refreshed daily with tariff schedule)
        self._feed_in_tariff_dso: float = 0.0
        self._feed_in_tariff_energinet: float = 0.0
        # Strømligning cache (v0.29.0). Keyed by slot start ISO timestamp →
        # per-15-min breakdown returned by /api/prices. Refreshed once per day
        # alongside the tariff schedule. Empty in manual mode.
        self._cached_stromligning_prices: dict[str, dict] = {}
        self._last_stromligning_refresh: datetime | None = None
        # EDS day-ahead spot-price cache (v0.59.4). Last good rate list, so a
        # restart — or a failed/garbled/rate-limited fetch right after one —
        # falls back to the last known prices instead of blanking the plan.
        self._cached_eds_rates: list[dict] = []
        self._last_eds_refresh: datetime | None = None
        # v0.59.16 — whether the last price refresh yielded usable rates. False
        # ⇒ retry sooner (PRICE_RETRY_AFTER_FAIL_SECONDS) instead of the full
        # hourly interval, so a transient feed gap self-heals in minutes.
        self._last_tariff_fetch_ok: bool = True
        # v0.59.19 — edge-detect the price-data-degraded notification.
        self._prev_price_degraded: bool = False
        # Tier-1 model-health monitor (v0.64.0): cached issue list (recomputed on
        # the 5-min learning tick) + edge-tracking for the notification.
        self._model_health_issues: list[str] = []
        # v0.75.13 — informational notes, distinct from issues: conditions
        # worth surfacing but that don't warrant the "Problem" severity or
        # the attention-needed notification (e.g. reserve factor pinned at
        # its MINIMUM, which is plausibly good news — a very predictable
        # house — not a data-quality problem the way pinning at MAXIMUM is).
        self._model_health_notes: list[str] = []
        self._prev_model_unhealthy: bool = False
        # v0.66.0 Tier-2 — consecutive checks the capacity learner has been drifted,
        # for the bounded auto-reset circuit breaker.
        self._capacity_drift_streak: int = 0
        # v0.65.0 — last grid-charge power cap actually written, so the per-cycle
        # maintainer only re-writes when live headroom moves materially.
        self._last_charge_cap_kw: float | None = None
        # v0.65.0 — effective export floor (max of the user floor and the dynamic
        # reserve), updated each cycle; _transition_to reads it to set the
        # hardware min-SoC backstop on Force Discharge.
        self._effective_floor_soc: float = float(DEFAULT_BATTERY_FLOOR_SOC)
        # Octopus Energy cache (v0.30.0). Keyed by valid_from ISO timestamp →
        # per-30-min rate entry from /standard-unit-rates. Empty when the
        # buy-price mode is not "octopus".
        self._cached_octopus_prices: dict[str, dict] = {}
        self._last_octopus_refresh: datetime | None = None
        # Pstryk cache (v1.32.0, Poland). Buy price per slot, keyed by
        # pstryk.slot_key(start). The sell prices from the same response become
        # _cached_grid_rates. Empty unless the buy-price mode is "pstryk".
        self._cached_pstryk_buy: dict[str, float] = {}
        # After HTTP 429 or a rejected key, no request before this time.
        self._pstryk_not_before: datetime | None = None
        # v1.32.2 — background tariff refresh (see _refresh_tariff_schedule).
        self._tariff_task: asyncio.Task | None = None
        # Learning tick gate: storage-write operations run every 5 min, not every fast tick
        self._last_learning_tick: datetime | None = None
        self._vacation_mode: bool = False  # Cached between learning ticks
        # Export limit tracker — avoids unnecessary register writes; -1 forces first write
        self._last_export_limit: int = -1
        # Day-ahead DP optimizer plan — list of {hour, action, soc, buy, sell}
        self._optimizer_plan: list[dict] = []
        # v0.43.0 — prediction scorecard (M1): the 15-min slot currently being
        # tracked. On rollover we log the plan's predicted SoC vs the realised
        # SoC for the slot that just closed. Not persisted (re-derived on start).
        self._sc_slot_start: datetime | None = None
        # v0.46.1 — when this coordinator instance started, so the scorecard can
        # skip the post-restart warm-up window (cold optimiser plan).
        self._started_at: datetime = datetime.now(timezone.utc)
        # v0.47.0 — receding-horizon planning: timestamp of the last DP re-solve.
        self._last_plan_refresh: datetime | None = None
        # v1.22.2 — (EV effective mode, connected) at the last plan solve; a
        # change re-plans at once instead of waiting for the 15-min refresh.
        self._last_plan_ev_key: tuple | None = None
        # v0.47.0 — dynamic discharge floor: last computed value + bridge state.
        self._dynamic_floor_soc: float | None = None
        # v1.17.0 — the dark bridge the floor last sized: the battery energy the
        # house needs to reach the next solar refill, and when that refill
        # starts. The floor only gates selling; these let the decision buy the
        # shortfall at the cheapest price before the bridge instead of importing
        # it at the morning price after the battery runs out.
        self._bridge_reserve_kwh: float = 0.0
        self._bridge_end: datetime | None = None
        # v1.17.1 — solar surplus expected before that bridge starts.
        self._bridge_solar_surplus_kwh: float = 0.0
        # v1.23.2 — end of the bridge a started bridge buy is completing; None
        # when no buy is under way.
        self._bridge_buy_until: datetime | None = None
        # v1.31.3 — the bridge's need per forecast slot, in time order:
        # (start, dur_h, battery-side kWh incl. the reserve margin).
        self._bridge_need_slots: list[tuple[datetime, float, float]] = []
        # v1.30.2 — SoC at the last grid-energy tracking tick.
        self._grid_track_soc: float | None = None
        # v1.30.3 — (slot start, slot end, floor %) through the night bridge.
        self._floor_schedule: list[tuple[datetime, datetime, float]] = []
        # v1.23.2 — the next 17-21 h peak block as the dynamic floor sized it
        # (see _size_peak_cover), and the block a started peak-cover buy is for.
        self._peak_start: datetime | None = None
        self._peak_end: datetime | None = None
        self._peak_need_kwh: float = 0.0
        self._peak_pre_deltas: list[float] = []
        # v1.31.3 — end of the last slot before the block with a median-forecast
        # sun surplus over the house, and the battery's forecast change per
        # slot on the median sun (see _peak_wait_for_sun).
        self._peak_sun_end: datetime | None = None
        self._peak_pre_deltas_median: list[float] = []
        self._peak_sun_slots: list[tuple[datetime, datetime]] = []
        self._peak_buy_until: datetime | None = None
        self._peak_cover_cache: tuple | None = None
        # v1.24.0 — cheapest night buy-back price that beats selling now (set by
        # _night_refill_credit), for the sale reason text.
        self._refill_buy_price: float | None = None
        # v1.24.0 — the export floor does not hold the whole night's need from
        # the battery alone (grid buys counted against it, or no dynamic floor):
        # a sale refilled by later sun then still needs min_spread.
        self._floor_grid_credited: bool = True
        # v1.24.0 — the last Force Charge setpoint was cut below the learned rate
        # (grid limit, car); such ticks do not teach the charge-rate learner.
        self._charge_rate_throttled: bool = False
        # v1.23.2 — whether the current peak hour is excluded from house-load
        # learning, decided on the hour's first tick.
        self._house_learn_hour_key: str | None = None
        self._house_learn_hour_skip: bool = False
        # v1.19.2 — a manual force_grid_charge / force_export holds until it
        # is cancelled or has nothing left to do. Without it the services set
        # the inverter mode once and the next decision tick, seconds later,
        # put it straight back — the manual charge lasted about five seconds.
        # In memory on purpose: a restart releases the hold and returns to
        # automatic, which is the safe direction.
        self._manual_mode: str | None = None
        # v1.18.0 — Solcast's 10th-percentile watts per slot start, when the
        # source provides them. Read by the dark-bridge reserve only.
        self._solar_p10_w_by_start: dict[str, float] = {}
        self._cap_dis_last_applied: float | None = None
        # Net import limit enforcement: the power the EV controller last asked
        # for (before the grid cap), and when. The battery's grid-charge cap
        # counts this rather than the car's live draw, so the house battery
        # throttles down before the car does.
        self._ev_requested_kw: float = 0.0
        self._ev_requested_ts: datetime | None = None
        self._ev_last_draw_ts: datetime | None = None
        # Discharge-run capacity sampler; in-memory so a restart voids the run.
        self._cap_dis_soc_start: float | None = None
        self._cap_dis_total_start: float | None = None
        # Currently open export/charge session (closed when mode exits)
        self._open_action: dict | None = None
        self._grid_counter_ids: dict[str, str] = {}
        # Currently open solar-floor-blocked event (closed when price rises
        # back above the floor and solar export resumes)
        # v0.36.0: renamed from `_open_floor_block` to `_current_floor_block`
        # to stop it shadowing the `_open_floor_block` method of the same
        # name. The method opens a block by setting this attribute; reading
        # this attribute tells you whether a block is currently active.
        self._current_floor_block: dict | None = None
        # EV charge controller state (Phase B1 → v0.26.0 time-based)
        self._ev_active_mode: str = EV_MODE_LOCKED          # what the user has selected
        # v0.36.0 — when `_ev_active_mode == EV_MODE_SCHEDULED`, the resolver
        # walks the configured schedule links once per tick and stores the
        # concrete operating mode here. Downstream code (battery lock,
        # anti-flap, telemetry) reads `_ev_effective_mode`. For all other
        # values of `_ev_active_mode`, `_ev_effective_mode` mirrors it.
        self._ev_effective_mode: str = EV_MODE_LOCKED
        self._ev_active_schedule_link: str | None = None     # entity_id of the schedule currently in control
        self._ev_last_amps: int = 0                          # last A we commanded
        # v1.10.1 — the FoxESS Modbus charger's last-read live power draw (W),
        # updated every tick by `_run_ev_controller_modbus`. Mirrors the OCPP
        # ChargePoint's own `power_w` attribute so the main accounting tick
        # (which runs before the EV controller each cycle, same as for OCPP)
        # can backfill `ev_charge_power_w` for this backend too — previously
        # only the OCPP backend had this backfill, so Modbus-backend users
        # running without EVCC had their EV's draw silently miscounted as
        # house load and never triggered the "hold the battery for the EV"
        # export suppression.
        self._ev_modbus_last_power_w: float = 0.0
        # v1.33.0 — previous Modbus power reading for the lifetime-energy
        # counter (see _accumulate_modbus_charger_energy).
        self._ev_modbus_energy_last: tuple[datetime, float] | None = None
        self._ev_last_rate_assert_ts: datetime | None = None  # v0.40.2 periodic re-assert
        # v0.40.5 — OCPP desync watchdog state
        self._ev_stuck_since_ts: datetime | None = None       # want-charge-but-not-delivering since
        self._ev_last_resync_ts: datetime | None = None       # last Stage-1 TriggerMessage re-sync
        self._ev_last_recover_ts: datetime | None = None      # last Stage-2 availability cycle
        # Legacy tick counters kept for set_ev_mode() back-compat reset only
        self._ev_above_start_count: int = 0
        self._ev_below_stop_count: int = 0
        # v0.75.4 — set by set_ev_mode() on an actual mode change; consumed
        # (one-shot) by the next _apply_ev_time_window() call to bypass the
        # start/stop anti-flap windows for that single tick. Those windows
        # exist to ride out cloud-flicker on the surplus signal, not to delay
        # a deliberate mode switch — without this, switching e.g. pv_battery
        # → pv while charging held the old rate for a full stop_window
        # (default 180s), covered by the battery in the meantime.
        self._ev_mode_change_pending: bool = False
        # v1.17.2 — set while the battery-first gate is holding the car at 0 A,
        # so the 3-phase dip hold can tell that zero apart from a cloud dip.
        self._ev_battery_priority_hold: bool = False
        # v1.40.2 — last SoC read that was above 0. The EV controller uses it
        # while the SoC sensor is unknown/unavailable instead of reading 0 %.
        self._last_valid_soc: float | None = None
        # Time-based hysteresis (v0.26.0): timestamps mark when surplus first
        # crossed above/below the min-charge threshold. Cleared on the opposite
        # crossing. The control loop only flips state once the elapsed time
        # exceeds start_window / stop_window seconds.
        self._ev_surplus_above_min_since_ts: datetime | None = None
        self._ev_surplus_below_min_since_ts: datetime | None = None
        # v0.38.5 — When idle with a start timer (`_ev_surplus_above_min_since_ts`)
        # running, this tracks when surplus first dropped back below min.
        # Cleared on any tick where surplus is back above min while idle.
        # If the drop is sustained for EV_START_DROP_TIMEOUT_SECONDS, the
        # start timer is cleared (genuine drop). Brief blips don't reset
        # it — mirror image of the v0.38.3 stop-recovery logic.
        self._ev_arm_drop_since_ts: datetime | None = None
        # v0.39.11 — Entry-debounce timestamp. When charging and surplus first
        # drops below min, this records the first below-min tick. Only when
        # the drop has been sustained for EV_COOL_ENTRY_SECONDS do we set
        # `_ev_surplus_below_min_since_ts` (which drives the COOLING state
        # name). Cleared on any above-min recovery while still in CHARGING
        # (before the formal stop timer arms). Mirror of the v0.38.3
        # stop-recovery guard in the opposite direction.
        self._ev_cool_entry_ts: datetime | None = None
        # v1.13.7 — 1φ / OCPP dip-bridge dwell timer. Runs while COOLING
        # in PV mode with the house battery covering the sub-min deficit;
        # a sustained drain past EV_PV_DRAIN_BRIDGE_SECONDS forces an
        # immediate hard stop, matching the v1.12.0 3φ pattern. Reset on
        # PV recovery (battery stops discharging), mode change, or plug-in.
        self._ev_pv_drain_since_ts: datetime | None = None
        # v0.39.0 — Auto-promote-to-Full on negative buy price state.
        # When `auto_full_on_negative_price` is enabled and the buy price
        # has been ≤ 0 for AUTO_FULL_DEBOUNCE_SECONDS, the coordinator
        # auto-saves the current master mode and switches to Full. On the
        # floor-block-close edge, the previous mode is restored. If the
        # user manually changes mode while in auto-Full, the auto state
        # is cleared and stays cleared until the next negative-price
        # event. Reset on EV disconnect.
        self._ev_neg_price_seen_since_ts: datetime | None = None
        self._ev_auto_full_active_since_ts: datetime | None = None
        self._ev_pre_auto_full_mode: str | None = None
        # Tracks the floor-block state on the prior tick, so we can
        # detect the active → inactive edge that triggers auto-revert.
        self._ev_prev_floor_block_active: bool = False
        self._ev_prev_connected: bool | None = False        # last known plug state (None: baseline pending)
        self._ev_last_reason: str = ""                      # human-readable status
        # Battery-lock state (v0.27.2): when EV is FULL-mode charging, we
        # set house battery max_discharge_current to 0 so the EV's grid demand
        # isn't supplemented by raiding the house battery. Battery can still
        # charge from solar — only the discharge path is blocked.
        self._ev_battery_locked: bool = False
        # v1.20.1 — when the charger first read ~zero while we were still
        # commanding current. Cleared as soon as it draws again.
        self._ev_zero_draw_since_ts: datetime | None = None
        self._ev_battery_lock_prev_a: float | None = None
        # v1.16.0 — max_discharge_current = 0 also stops Force Charge on the H3
        # (observed: 0 kW into the battery for 15 min at a 4.5–9.8 kW setpoint).
        # The lock is therefore held off while Force Charge is active, where the
        # battery cannot feed the car anyway. `_ev_lock_demand` is the lock
        # condition without that exception, so a transition out of Force Charge
        # can re-engage the lock before the inverter returns to Self Use.
        self._ev_lock_demand: bool = False
        self._force_charge_active: bool = False
        # v1.37.0 — grid-charge guard (charge_guard.py). `_grid_charge_since`
        # is when Solar AI last entered grid charging; `_charge_takeover_since`
        # is set while Solar AI drives the inverter's remote control itself;
        # `_charge_guard_notice` is the notification currently shown.
        self._grid_charge_since: datetime | None = None
        self._charge_takeover_since: datetime | None = None
        self._charge_takeover_refreshed_at: datetime | None = None
        self._charge_takeover_setpoint_kw: float = 0.0
        self._charge_guard_notice: str | None = None
        # v1.38.0 — Force Discharge through Solar AI's own remote control.
        self._discharge_remote_since: datetime | None = None
        self._discharge_remote_refreshed_at: datetime | None = None
        # ── Short-term solar correction (v0.28.6) ────────────────────────
        # Intra-hour Kalman-style residual: compare actual mean PV in each
        # closed 15-min slot against the Solcast forecast for that slot,
        # and apply the rolling ratio as a short-horizon multiplier on top
        # of the existing 4-day per-hour accuracy factor — only for slots
        # within the next 2 h, with linear decay.
        self._st_solar_slot_start: datetime | None = None
        self._st_solar_pv_sum_w: float = 0.0          # running sum of PV W readings
        self._st_solar_pv_count: int = 0              # running count
        self._st_solar_forecast_sum_w: float = 0.0    # paired forecast sum
        self._st_solar_forecast_count: int = 0
        # Ring of recent (slot_end_iso, actual_w, forecast_w, ratio) tuples
        # Capped at 8 = last 2 h of 15-min slots.
        self._st_solar_residuals: list[dict] = []
        # Current short-term multiplier (rolling mean of last 4 = 1 h)
        self._st_solar_factor: float = 1.0
        # Slot-mean accumulation is restricted to daylight (actual PV OR
        # forecast must exceed this floor — avoids nightly division-by-zero)
        self._st_solar_min_w: float = 200.0
        # Horizon over which the short-term correction decays back to 1.0
        self._st_solar_decay_hours: float = 2.0
        # v0.38.4 — Sticky flag: True if the solar export floor was active
        # at ANY tick during the current accumulating 15-min slot. When True
        # at slot rollover, the slot's residual is discarded — the actual
        # PV reading was clipped by the export-limit register, so the
        # actual/forecast ratio is artificially small. Mirrors the v0.30.1
        # filter that was added for the per-hour accuracy learner; without
        # it, a 2-hour midday floor block could clamp `_st_solar_factor` to
        # 0.3 for the next 2 hours, skewing the "justeret" forecast even
        # after the floor closed.
        self._st_solar_floor_seen_during_slot: bool = False
        # Diagnostic — ISO timestamp of the most recent slot we skipped
        # because of curtailment. None = never. Exposed on the data dict
        # so the dashboard can confirm the filter is firing.
        self._st_solar_last_curtailed_skip_iso: str | None = None
        # v0.36.2 — PV-curtailment signal cached from the inverter's
        # "PV Power Limited Flag" holding register (49251). Updated once
        # per coordinator slow tick by `_async_update_data`. Consumed by
        # `_run_ev_controller` to decide whether to launch a curtailment
        # probe (replaces the v0.30.1 forecast-substitution heuristic).
        # v0.39.17 — still read into solar-accuracy learner as a
        # curtailment signal; no longer drives the EV probe (the probe
        # was replaced by a battery-full override that doesn't depend on
        # this flag, since it proved unreliable on real installs).
        self._pv_power_limited_flag: bool = False
        # v0.39.17 — Cool-down field reused from the old v0.36.2 probe
        # state machine.
        # v0.39.18 — Now set by the battery-full override's soft
        # cool-down: every time an override-induced charging session
        # ends (for any reason), this is set to now + 10 min. Prevents
        # rapid on/off cycling during partly-cloudy periods.
        # Cleared on EV disconnect so the next plug-in is a fresh start.
        self._ev_probe_cooldown_until: datetime | None = None
        # v0.39.18 — Tracks whether the EV's current charging session
        # was started or sustained by the battery-full override. Set
        # True on any tick where the override forces target up to min.
        # Cleared when EV goes IDLE (ev_last_amps drops to 0), on EV
        # disconnect, and when the soft cool-down is applied. Used to
        # decide whether to engage the soft cool-down when the session
        # ends.
        self._ev_session_was_override_induced: bool = False
        # v0.39.21 — Active-ramp state for the battery-full override.
        # `_ev_override_ramp_amps` is the current commanded ceiling in amps
        # (0 = inactive/uninitialised; initialises to min on the first
        # override tick of a session). The controller nudges it up 1 A at a
        # time while grid import stays low, and backs off when it doesn't.
        self._ev_override_ramp_amps: int = 0
        self._ev_override_ramp_last_step_ts: datetime | None = None
        self._ev_override_ramp_freeze_until: datetime | None = None
        # Decoupled EV control loop: runs at CONF_EV_CONTROL_INTERVAL_SECONDS
        # cadence (independent of the main coordinator fast-poll). Inputs are
        # cached by the main update; the loop consumes the cache.
        self._ev_control_task = None                        # asyncio.Task | None
        self._cached_ev_inputs: dict | None = None
        self._latest_ev_telemetry: dict = {
            "ev_enabled": False,
            "ev_reason": "EV control loop initialising",
        }
        # Embedded OCPP server (v0.27.0). Started in __init__.py's
        # async_setup_entry, stopped in async_unload_entry. None until then.
        self.ocpp_server = None  # type: ignore[assignment]
        # FoxESS Modbus charger backend (v0.57.0). Lazily built by
        # `_get_modbus_backend` when the charger backend is foxess_modbus.
        self._ev_modbus_backend = None  # type: ignore[assignment]
        self._ev_modbus_backend_key = None  # (host, port, unit) the backend was built for
        # Phase 2: commanded phase mode (1 or 3) and when it last changed, for
        # hysteresis + the hardware suspend-interval gate.
        self._ev_modbus_phase = 1
        self._ev_modbus_phase_since_ts = None
        self._ev_modbus_avail_hist: list[float] = []  # last few available-surplus reads (median filter)
        self._ev_modbus_import_hist: list[float] = []  # v1.10.6 — last few grid-import reads (median for the override entry gate)
        # Phase decision (v0.59.6): rolling window of (timestamp, surplus) over
        # EV_MODBUS_PHASE_AVG_WINDOW_SECONDS — the average drives the 1φ/3φ
        # choice, replacing the reset-on-blip dwell timers.
        self._ev_modbus_phase_avg_hist: list[tuple] = []
        # Battery-full override grid-drain guard (v0.59.10): when the override
        # ramp is pinned at min but still importing, this marks when that started
        # so a sustained failure to lift MPPT trips the cool-down.
        self._ev_modbus_override_fail_since_ts = None
        # v0.59.13 — when the override's three-phase attempt can't be sustained
        # (PV < 4.14 kW), three-phase is blocked until this time and the override
        # falls back to single-phase; it retries three-phase afterwards.
        self._ev_modbus_override_3ph_blocked_until = None
        # v0.70.0 — when on 3φ and importing, the timestamp the import started; the
        # grid-import guard only drops to 1φ once import has been continuous for
        # EV_MODBUS_IMPORT_SUSTAINED_SECONDS (filters brief battery-balancing blips).
        self._ev_modbus_import_since_ts = None
        # v1.12.0 — when the override's 3φ hold first went into DEFICIT (PV can't
        # cover the 4.14 kW floor, so grid/battery is bridging). Reset to None the
        # moment PV recovers. If the deficit persists longer than the user's
        # "hold" budget, the 3φ hold gives up and falls to 1φ (see the dip-bridge
        # dwell). Cleared by _reset_override_3ph_session.
        self._ev_override_3ph_deficit_since_ts = None

    # ------------------------------------------------------------------ #
    # Public helpers                                                        #
    # ------------------------------------------------------------------ #

    @property
    def enabled(self) -> bool:
        return self._enabled

    @enabled.setter
    def enabled(self, value: bool) -> None:
        self._enabled = value
        self._stored["enabled"] = value
        # Persist asynchronously (setters can't be awaited)
        if self.hass:
            self.hass.async_create_task(self._store.async_save(self._stored))

    @property
    def current_mode(self) -> str:
        return self._current_mode

    @property
    def mode_reason(self) -> str:
        return self._mode_reason

    def _setting(self, key: str, default):
        """Read a parameter-like structural setting, allowing a live dashboard
        override via `_stored` (falls back to the config entry, then the
        default). v0.56.0 — backs the config `select` entities (data source,
        solar source, buy-price mode, price area). These are read per coordinator
        cycle, so a change takes effect on the next update with no reconfigure.
        """
        return self._stored.get(key, self.config.get(key, default))

    def get_learned_rate(self, bucket_key: str) -> float:
        """Return the learned max charge rate (kW) for a temperature bucket."""
        rates = self._stored.get("charge_rates", {})
        for key, _, _, default in TEMP_BUCKETS:
            if key == bucket_key:
                return rates.get(key, default)
        return 0.0

    def get_all_learned_rates(self) -> dict[str, float]:
        rates = self._stored.get("charge_rates", {})
        return {key: rates.get(key, default) for key, _, _, default in TEMP_BUCKETS}

    def get_current_temp_bucket(self) -> str | None:
        temp = self._get_float_state(self.config.get(CONF_CELL_TEMP_ENTITY, FOXESS_CELL_TEMP_LOW))
        if temp is None:
            return None
        return _temp_bucket(temp)

    def get_current_charge_rate(self) -> float:
        bucket = self.get_current_temp_bucket()
        if bucket is None:
            return 0.0
        return self.get_learned_rate(bucket)

    def get_effective_charge_rate(self) -> float:
        """Continuously-learned *sustained* charge rate (kW) for the current
        temperature bucket — the mean of the observed force-charge power samples,
        not the p90 *peak* that get_learned_rate returns.

        A planned grid-charge never holds the peak across a whole slot — it ramps
        up, tapers near full, and is throttled by grid headroom — so the energy
        it actually delivers is governed by the sustained mean, not the peak.
        The floor uses this to credit a planned charge with the energy it will
        realistically return. It learns continuously from the same samples
        `_calibrate_charge_rate` already collects, and rolls with them, so it
        tracks seasonal/temperature changes. Falls back to the learned peak rate
        until samples exist (the only estimate available; the margin learner
        backstops the cold start)."""
        bucket = self.get_current_temp_bucket()
        if bucket is None:
            return 0.0
        samples = self._stored.get("charge_samples", {}).get(bucket, [])
        if samples:
            return round(sum(samples) / len(samples), 3)
        return self.get_learned_rate(bucket)

    def get_savings_summary(self) -> dict[str, float]:
        """Aggregate savings_log into today / 7-day / 30-day totals."""
        log: list[dict] = self._stored.get("savings_log", [])
        today_str = datetime.now().date().isoformat()
        week_ago = (datetime.now().date() - timedelta(days=7)).isoformat()
        month_ago = (datetime.now().date() - timedelta(days=30)).isoformat()
        totals = dict(
            savings_actual_today=0.0, savings_missed_today=0.0,
            savings_actual_week=0.0,  savings_missed_week=0.0,
            savings_actual_month=0.0, savings_missed_month=0.0,
        )
        for entry in log:
            d = entry["date"]
            a = entry.get("actual_dkk", 0.0)
            m = entry.get("missed_dkk", 0.0)
            if d == today_str:
                totals["savings_actual_today"] += a
                totals["savings_missed_today"] += m
            if d >= week_ago:
                totals["savings_actual_week"] += a
                totals["savings_missed_week"] += m
            if d >= month_ago:
                totals["savings_actual_month"] += a
                totals["savings_missed_month"] += m
        return {k: round(v, 2) for k, v in totals.items()}

    def get_actual_savings_summary(self) -> dict:
        """Actual total saving the system delivers (v0.67.0):
            savings = baseline house cost − grid import cost + export revenue
        summed per day. Returns today, all-time, and the user-set date range
        (the date pickers). 'All-time' covers only the days that have a baseline
        entry — i.e. since this tracking started — so it's never skewed by the
        older import/export history that predates it."""
        def by_date(key: str) -> dict[str, float]:
            return {e["date"]: e.get("dkk", 0.0)
                    for e in self._stored.get(key, []) if "date" in e}
        base = by_date("baseline_cost_log")
        imp = by_date("import_cost_log")
        exp = by_date("export_income_log")

        def savings(lo: str | None, hi: str | None) -> float:
            s = 0.0
            for d, b in base.items():   # baseline dates bound the period
                if (lo is None or d >= lo) and (hi is None or d <= hi):
                    s += b - imp.get(d, 0.0) + exp.get(d, 0.0)
            return round(s, 2)

        today_d = datetime.now().date()
        today = today_d.isoformat()
        # Default range = last 30 days (kept consistent with the date pickers).
        start = self._stored.get("savings_range_start") or (today_d - timedelta(days=30)).isoformat()
        end = self._stored.get("savings_range_end") or today
        return {
            "actual_savings_today": savings(today, today),
            "actual_savings_total": savings(None, None),
            "actual_savings_range": savings(start, end),
            "actual_savings_range_start": start,
            "actual_savings_range_end": end,
            "actual_savings_days": len(base),
        }

    def get_export_income_summary(self) -> dict:
        """Cumulative export income + today / 7-day / 30-day / month / year
        totals, plus the daily series for charting (v0.42.0)."""
        ilog: list[dict] = self._stored.get("export_income_log", [])
        today = datetime.now().date()
        today_str = today.isoformat()
        week_ago = (today - timedelta(days=7)).isoformat()
        month_ago = (today - timedelta(days=30)).isoformat()
        month_prefix = today.strftime("%Y-%m")
        year_prefix = str(today.year)
        t = dict(
            export_income_today=0.0, export_income_7d=0.0, export_income_30d=0.0,
            export_income_month=0.0, export_income_year=0.0,
        )
        for e in ilog:
            d = e.get("date", "")
            v = e.get("dkk", 0.0)
            if d == today_str:
                t["export_income_today"] += v
            if d >= week_ago:
                t["export_income_7d"] += v
            if d >= month_ago:
                t["export_income_30d"] += v
            if d.startswith(month_prefix):
                t["export_income_month"] += v
            if d.startswith(year_prefix):
                t["export_income_year"] += v
        out = {k: round(v, 2) for k, v in t.items()}
        out["export_income_total"] = round(self._stored.get("export_income_total", 0.0), 2)
        out["export_income_daily"] = list(ilog)
        return out

    def get_grid_balance_summary(self) -> dict:
        """Grid IMPORT cost (all import — house + battery charging) and the NET
        grid balance (export income − import cost) over today / 7d / 30d /
        month / year, plus the daily net series. v0.48.0."""
        clog: list[dict] = self._stored.get("import_cost_log", [])
        today = datetime.now().date()
        today_str = today.isoformat()
        week_ago = (today - timedelta(days=7)).isoformat()
        month_ago = (today - timedelta(days=30)).isoformat()
        month_prefix = today.strftime("%Y-%m")
        year_prefix = str(today.year)
        imp = dict(
            import_cost_today=0.0, import_cost_7d=0.0, import_cost_30d=0.0,
            import_cost_month=0.0, import_cost_year=0.0,
        )
        for e in clog:
            d = e.get("date", "")
            v = e.get("dkk", 0.0)
            if d == today_str:
                imp["import_cost_today"] += v
            if d >= week_ago:
                imp["import_cost_7d"] += v
            if d >= month_ago:
                imp["import_cost_30d"] += v
            if d.startswith(month_prefix):
                imp["import_cost_month"] += v
            if d.startswith(year_prefix):
                imp["import_cost_year"] += v
        out = {k: round(v, 2) for k, v in imp.items()}
        out["import_cost_total"] = round(self._stored.get("import_cost_total", 0.0), 2)
        out["import_cost_daily"] = list(clog)
        # Net = export income − import cost, per period.
        exp = self.get_export_income_summary()
        for p in ("today", "7d", "30d", "month", "year", "total"):
            out[f"net_grid_{p}"] = round(
                exp.get(f"export_income_{p}", 0.0) - out[f"import_cost_{p}"], 2,
            )
        # Daily net series (export − import, merged by date) for charting.
        exp_by_date = {e["date"]: e.get("dkk", 0.0) for e in exp.get("export_income_daily", [])}
        imp_by_date = {e["date"]: e.get("dkk", 0.0) for e in clog}
        dates = sorted(set(exp_by_date) | set(imp_by_date))
        out["net_grid_daily"] = [
            {"date": d, "dkk": round(exp_by_date.get(d, 0.0) - imp_by_date.get(d, 0.0), 4)}
            for d in dates
        ]
        return out

    # ------------------------------------------------------------------ #
    # Period report (v1.35.0)                                              #
    # ------------------------------------------------------------------ #

    def get_report_period(self) -> tuple[str, str]:
        """The from/to dates (ISO) shared by the period report and the
        savings range. Defaults to the last 30 days."""
        today = datetime.now().date()
        start = self._stored.get("savings_range_start") or (today - timedelta(days=30)).isoformat()
        end = self._stored.get("savings_range_end") or today.isoformat()
        return start, end

    @staticmethod
    def report_period_for(preset: str, today: date) -> tuple[date, date]:
        """From/to dates for a period preset."""
        if preset == "today":
            return today, today
        if preset == "this_week":
            return today - timedelta(days=today.weekday()), today
        if preset == "this_month":
            return today.replace(day=1), today
        if preset == "last_month":
            last_day = today.replace(day=1) - timedelta(days=1)
            return last_day.replace(day=1), last_day
        if preset == "this_year":
            return today.replace(month=1, day=1), today
        raise ValueError(f"unknown period preset: {preset}")

    async def async_set_report_period(self, preset: str) -> None:
        start, end = self.report_period_for(preset, datetime.now().date())
        self._stored["savings_range_start"] = start.isoformat()
        self._stored["savings_range_end"] = end.isoformat()
        await self._store.async_save(self._stored)
        await self.async_request_refresh()

    def get_period_summary(self) -> dict:
        """Grid import and export, and the battery trades, for the report period.

        Grid figures come from the daily logs: kWh and money per day. Days
        recorded before the kWh were kept count towards the money but not the
        kWh; `period_days_without_kwh` says how many. Battery trades are the
        grid-charge and export sessions that started in the period.
        """
        start, end = self.get_report_period()
        lo, hi = (start, end) if start <= end else (end, start)

        def total(key: str) -> tuple[float, float, int]:
            dkk = kwh = 0.0
            missing = 0
            for e in self._stored.get(key, []):
                d = e.get("date", "")
                if lo <= d <= hi:
                    dkk += e.get("dkk", 0.0)
                    if "kwh" in e and not e.get("kwh_partial"):
                        kwh += e["kwh"]
                    else:
                        missing += 1
            return dkk, kwh, missing

        imp_dkk, imp_kwh, imp_missing = total("import_cost_log")
        exp_dkk, exp_kwh, exp_missing = total("export_income_log")
        days = {e.get("date") for key in ("import_cost_log", "export_income_log")
                for e in self._stored.get(key, []) if lo <= e.get("date", "") <= hi}

        solar_kwh = 0.0
        solar_missing = 0
        solar_by_date = {e.get("date"): e for e in self._stored.get("solar_energy_log", [])}
        for d in days:
            e = solar_by_date.get(d)
            if e is None or "kwh" not in e or e.get("kwh_partial"):
                solar_missing += 1
            else:
                solar_kwh += e.get("kwh", 0.0)
        # v1.40.0 — solar saving: solar used x buy price + solar sold x sell
        # price. A day is missing until it has a complete entry.
        solar_saving = 0.0
        solar_saving_missing = 0
        ss_by_date = {e.get("date"): e for e in self._stored.get("solar_saving_log", [])}
        for d in days:
            e = ss_by_date.get(d)
            if e is None or "since_ts" in e or e.get("incomplete"):
                solar_saving_missing += 1
            if e is not None:
                solar_saving += e.get("dkk", 0.0)
        # Shown as far as counted, with the missing days noted; None only when
        # no day of the period has an entry (no solar counter).
        solar_saving_known = any(ss_by_date.get(d) is not None for d in days)
        imp_by_date = {e.get("date"): e.get("dkk", 0.0) for e in self._stored.get("import_cost_log", [])}
        exp_by_date = {e.get("date"): e.get("dkk", 0.0) for e in self._stored.get("export_income_log", [])}
        saving = 0.0
        saving_days = 0
        for e in self._stored.get("baseline_cost_log", []):
            d = e.get("date", "")
            if lo <= d <= hi:
                saving += e.get("dkk", 0.0) - imp_by_date.get(d, 0.0) + exp_by_date.get(d, 0.0)
                saving_days += 1

        trades = [t for t in self._stored.get("action_log", [])
                  if lo <= str(t.get("start_ts", ""))[:10] <= hi]
        bat = {"charge": [0, 0.0, 0.0], "export": [0, 0.0, 0.0]}
        for t in trades:
            row = bat.get(t.get("type"))
            if row is None:
                continue
            row[0] += 1
            row[1] += float(t.get("kwh", 0.0))
            row[2] += float(t.get("dkk", 0.0))

        def avg(dkk: float, kwh: float) -> float | None:
            return round(dkk / kwh, 4) if kwh > 0 else None

        return {
            "period_start": lo,
            "period_end": hi,
            "period_days": len(days),
            "period_days_without_kwh": max(imp_missing, exp_missing),
            "period_import_kwh": round(imp_kwh, 2),
            "period_import_cost": round(imp_dkk, 2),
            "period_import_avg_price": avg(imp_dkk, imp_kwh) if not imp_missing else None,
            "period_export_kwh": round(exp_kwh, 2),
            "period_export_income": round(exp_dkk, 2),
            "period_export_avg_price": avg(exp_dkk, exp_kwh) if not exp_missing else None,
            "period_net": round(imp_dkk - exp_dkk, 2),
            "period_solar_kwh": round(solar_kwh, 2),
            "period_solar_days_without_kwh": solar_missing,
            "period_saving": round(saving, 2) if saving_days else None,
            "period_solar_saving": round(solar_saving, 2) if solar_saving_known else None,
            "period_solar_saving_days_without_data": solar_saving_missing,
            "period_battery_charges": bat["charge"][0],
            "period_battery_charge_kwh": round(bat["charge"][1], 2),
            "period_battery_charge_cost": round(bat["charge"][2], 2),
            "period_battery_sales": bat["export"][0],
            "period_battery_sale_kwh": round(bat["export"][1], 2),
            "period_battery_sale_income": round(bat["export"][2], 2),
            "period_battery_net": round(bat["export"][2] - bat["charge"][2], 2),
            "period_trades_count": len(trades),
            "period_trades": [
                {k: t.get(k) for k in ("type", "start_ts", "end_ts", "kwh", "dkk", "price")}
                for t in reversed(trades[-PERIOD_TRADES_MAX:])
            ],
        }

    async def async_backfill_grid_kwh(self) -> None:
        """Fill in kWh for daily grid and solar log entries recorded before v1.35.0.

        Runs at start-up for past days without kWh, or with kWh for only part
        of the day (the upgrade day). Takes the daily change of the lifetime
        grid and solar counters from Home Assistant's long-term statistics.
        Today is left alone. Days without statistics keep no kWh; the money
        figures are not touched.
        """
        try:
            from homeassistant.components.recorder import get_instance  # noqa: PLC0415
            from homeassistant.components.recorder.statistics import (  # noqa: PLC0415
                statistics_during_period,
            )
            from homeassistant.util import dt as dt_util  # noqa: PLC0415
        except ImportError:
            return
        today = datetime.now().date().isoformat()
        logs = {
            "import_cost_log": self._grid_counter_id(GRID_IMPORT_TOTAL_SUFFIX, FOXESS_GRID_IMPORT_TOTAL),
            "export_income_log": self._grid_counter_id(GRID_EXPORT_TOTAL_SUFFIX, FOXESS_GRID_EXPORT_TOTAL),
            "solar_energy_log": self._grid_counter_id(SOLAR_TOTAL_SUFFIX, FOXESS_SOLAR_TOTAL),
        }
        # Solar production has no log before v1.35.0: add an entry for every
        # past day the grid logs cover.
        slog: list[dict] = self._stored.setdefault("solar_energy_log", [])
        have = {e.get("date") for e in slog}
        solar_new = [{"date": d} for d in sorted(
            {e.get("date") for e in self._stored.get("import_cost_log", [])} - have)
            if d and d < today]
        wanted = {key: [e for e in self._stored.get(key, [])
                        if ("kwh" not in e or e.get("kwh_partial"))
                        and e.get("date", today) < today]
                  for key in logs}
        wanted["solar_energy_log"] += solar_new
        dates = [e["date"] for entries in wanted.values() for e in entries]
        stat_ids = {sid for key, sid in logs.items() if sid and wanted[key]}
        if not dates or not stat_ids:
            return
        try:
            instance = get_instance(self.hass)
            await instance.async_db_ready
            first = date.fromisoformat(min(dates))
            start = dt_util.start_of_local_day(first)
            end = dt_util.start_of_local_day(datetime.now().date())
            stats = await instance.async_add_executor_job(
                statistics_during_period, self.hass, start, end, stat_ids, "day", None, {"change"},
            )
        except Exception as err:  # noqa: BLE001 — never break start-up over history
            _LOGGER.debug("Grid kWh backfill skipped: %s", err)
            return
        filled = 0
        for key, sid in logs.items():
            per_day: dict[str, float] = {}
            for row in (stats or {}).get(sid, []):
                change = row.get("change")
                if change is None:
                    continue
                start_v = row.get("start")
                start_dt = (datetime.fromtimestamp(start_v, timezone.utc)
                            if isinstance(start_v, (int, float)) else start_v)
                per_day[dt_util.as_local(start_dt).date().isoformat()] = float(change)
            for e in wanted[key]:
                if e["date"] in per_day and per_day[e["date"]] >= 0:
                    e["kwh"] = round(per_day[e["date"]], 4)
                    e.pop("kwh_partial", None)
                    filled += 1
        slog.extend(e for e in solar_new if "kwh" in e)
        slog.sort(key=lambda e: e.get("date", ""))
        if filled:
            await self._store.async_save(self._stored)
        _LOGGER.info("Grid kWh backfill: %d daily entries filled from statistics", filled)

    def _own_entity_id(self, domain: str, translation_key: str) -> str | None:
        """Entity id of one of this integration's entities, by translation key."""
        try:
            from homeassistant.helpers import entity_registry as er  # noqa: PLC0415
            for entry in er.async_get(self.hass).entities.values():
                if (entry.platform == DOMAIN and entry.domain == domain
                        and entry.translation_key == translation_key):
                    return entry.entity_id
        except Exception:  # noqa: BLE001
            return None
        return None

    async def async_backfill_solar_saving(self) -> None:
        """v1.40.0 — solar saving for days before it was kept, from statistics.

        Runs at start-up, and again while statistics it needs are not compiled
        yet. Targets are the days of the grid logs without a solar saving
        entry, and the first day's hours before the upgrade. It takes Home
        Assistant's hourly statistics: the change of the solar, export and
        load counters, and the mean of Solar AI's buy and sell price sensors.
        Per hour: solar covers the house first, the surplus is sold up to the
        export, solar used is valued at the buy price and solar sold at the
        sell price. An hour without statistics, or with sun but no price,
        leaves its day marked incomplete. Days are tried once; the stored
        `solar_saving_backfill_through` date records how far.
        """
        if getattr(self, "_solar_backfill_running", False):
            return
        self._solar_backfill_running = True
        try:
            await self._backfill_solar_saving()
        finally:
            self._solar_backfill_running = False

    async def _backfill_solar_saving(self) -> None:
        try:
            from homeassistant.components.recorder import get_instance  # noqa: PLC0415
            from homeassistant.components.recorder.statistics import (  # noqa: PLC0415
                statistics_during_period,
            )
            from homeassistant.util import dt as dt_util  # noqa: PLC0415
        except ImportError:
            return
        self._solar_backfill_due = None
        today = datetime.now().date().isoformat()
        log: list[dict] = self._stored.setdefault("solar_saving_log", [])
        through = self._stored.get("solar_saving_backfill_through", "")
        oldest = log[0].get("date", "") if len(log) >= 400 else ""
        have = {e.get("date") for e in log}
        grid_days = {e.get("date") for key in ("import_cost_log", "export_income_log")
                     for e in self._stored.get(key, []) if e.get("date")}
        targets = sorted(d for d in grid_days
                         if through < d < today and d >= oldest and d not in have)
        partial = [e for e in log if "since_ts" in e]
        if not targets and not partial:
            return
        ids = {
            "solar": self._grid_counter_id(SOLAR_TOTAL_SUFFIX, FOXESS_SOLAR_TOTAL),
            "export": self._grid_counter_id(GRID_EXPORT_TOTAL_SUFFIX, FOXESS_GRID_EXPORT_TOTAL),
            "buy": self._own_entity_id("sensor", "buy_price_breakdown"),
            "sell": self._own_entity_id("sensor", "export_price"),
        }
        if not ids["solar"] and targets:
            # No solar counter: these days have nothing to fill.
            self._stored["solar_saving_backfill_through"] = targets[-1]
            await self._store.async_save(self._stored)
            return
        if not all(ids.values()):
            _LOGGER.debug("Solar saving backfill skipped: missing entities %s", ids)
            return
        load_id = self._grid_counter_id(LOAD_TOTAL_SUFFIX, FOXESS_LOAD_TOTAL)
        if load_id:
            ids["load"] = load_id
        first = min(targets + [e["date"] for e in partial])
        try:
            instance = get_instance(self.hass)
            await instance.async_db_ready
            stats = await instance.async_add_executor_job(
                statistics_during_period, self.hass,
                dt_util.start_of_local_day(date.fromisoformat(first)), dt_util.now(),
                set(ids.values()), "hour", None, {"change", "mean"},
            )
        except Exception as err:  # noqa: BLE001 — never break start-up over history
            _LOGGER.debug("Solar saving backfill skipped: %s", err)
            return
        now_ts = dt_util.now().timestamp()

        # hour start (UTC timestamp) -> {name: value}
        hours: dict[float, dict[str, float]] = {}
        for name, sid in ids.items():
            field = "change" if name in ("solar", "export", "load") else "mean"
            for row in (stats or {}).get(sid, []):
                v = row.get(field)
                if v is None:
                    continue
                st = row.get("start")
                ts = st if isinstance(st, (int, float)) else st.timestamp()
                hours.setdefault(float(ts), {})[name] = float(v)

        def day_start(d: str) -> float:
            return dt_util.start_of_local_day(date.fromisoformat(d)).timestamp()

        settle = 1800      # an hour's statistics are compiled shortly after it ends
        compiled_to = max((ts for ts, v in hours.items() if "solar" in v), default=0.0)

        def hour_value(ts: float, share: float = 1.0) -> tuple[str, float, float, float]:
            """("ok", money, used, sold) for one hour, ("missing", ...) when
            its statistics will not come, ("pending", ...) when they are not
            compiled yet."""
            v = hours.get(float(ts))
            solar = max(0.0, v["solar"]) * share if v and "solar" in v else None
            if solar is None or (solar > 0 and ("buy" not in v or "sell" not in v)):
                later = ts < compiled_to or now_ts >= ts + 3600 + settle
                return ("missing" if later else "pending"), 0.0, 0.0, 0.0
            load = v["load"] * share if "load" in v else None
            used, sold = energy_split.solar_split(solar, v.get("export", 0.0) * share, load)
            return "ok", energy_split.solar_value(used, sold, v.get("buy", 0.0), v.get("sell", 0.0)), used, sold

        def add_to(e: dict, dkk: float, used: float, sold: float) -> None:
            e["dkk"] = round(e.get("dkk", 0.0) + dkk, 4)
            e["kwh_used"] = round(e.get("kwh_used", 0.0) + used, 4)
            e["kwh_sold"] = round(e.get("kwh_sold", 0.0) + sold, 4)

        retry = False
        added = 0
        for d in targets:
            start = day_start(d)
            end = day_start((date.fromisoformat(d) + timedelta(days=1)).isoformat())
            entry = {"date": d, "dkk": 0.0, "kwh_used": 0.0, "kwh_sold": 0.0}
            results = [hour_value(float(t)) for t in range(int(start), int(end), 3600)]
            if any(r[0] == "pending" for r in results):
                retry = True
                break
            for state, dkk, used, sold in results:
                if state == "ok":
                    add_to(entry, dkk, used, sold)
            if any(r[0] == "missing" for r in results):
                entry["incomplete"] = True
            if any(r[0] == "ok" for r in results):
                log.append(entry)
                added += 1
            through = d
        for e in partial:
            # The hours before the first tick's counter step; the slots cover
            # the rest. Whole hours are added as soon as their statistics
            # exist; `filled_to` records how far.
            since = float(e["since_ts"])
            start = day_start(e["date"])
            hour = since - ((since - start) % 3600)
            pos = float(e.get("filled_to", start))
            while pos < hour:
                state, dkk, used, sold = hour_value(pos)
                if state == "pending":
                    retry = True
                    break
                if state == "ok":
                    add_to(e, dkk, used, sold)
                else:
                    e["incomplete"] = True
                pos += 3600
                added += 1
            e["filled_to"] = pos
            if pos < hour:
                continue
            if since > hour:
                state, dkk, used, sold = hour_value(hour, (since - hour) / 3600)
                if state == "pending":
                    retry = True
                    continue
                if state == "ok":
                    add_to(e, dkk, used, sold)
                else:
                    e["incomplete"] = True
            del e["since_ts"]
            del e["filled_to"]
            added += 1
        log.sort(key=lambda e: e.get("date", ""))
        if len(log) > 400:
            del log[: len(log) - 400]
        self._stored["solar_saving_backfill_through"] = through
        if retry:
            self._solar_backfill_due = now_ts + settle
        await self._store.async_save(self._stored)
        if added:
            _LOGGER.info("Solar saving backfill: %d entries and hours filled from statistics", added)

    def get_solar_accuracy_factor(self) -> float:
        """Return the rolling median of actual/forecast ratio (clamped 0.3–1.5)."""
        samples = self._stored.get("solar_accuracy_samples", [])
        if len(samples) < SOLAR_ACCURACY_MIN_SAMPLES:
            return 1.0
        ratios = []
        for s in samples[-SOLAR_ACCURACY_WINDOW:]:
            f = s.get("f", 0)
            a = s.get("a", 0)
            if f >= SOLAR_ACCURACY_COMPARISON_W:
                ratios.append(a / f)
        if len(ratios) < 6:
            return 1.0
        factor = statistics.median(ratios)
        return round(max(0.3, min(1.5, factor)), 3)

    def reset_learned_rates(self) -> None:
        """Reset all learned charge rates and history to defaults."""
        self._stored["charge_rates"] = {
            key: default for key, _, _, default in TEMP_BUCKETS
        }
        self._stored["charge_samples"] = {key: [] for key, _, _, _ in TEMP_BUCKETS}
        self._stored["load_history"] = []
        self._stored["solar_accuracy_samples"] = []
        self._stored["capacity_samples"] = []
        self._prev_soc = None
        self.hass.async_create_task(self._store.async_save(self._stored))

    # ------------------------------------------------------------------ #
    # Storage                                                               #
    # ------------------------------------------------------------------ #

    async def async_load_storage(self) -> None:
        data = await self._store.async_load()
        if data is None:
            self._stored = {
                "charge_rates": {key: default for key, _, _, default in TEMP_BUCKETS},
                "charge_samples": {key: [] for key, _, _, _ in TEMP_BUCKETS},
                "load_history": [],
                "vacation_counter": 0,
                "solar_accuracy_samples": [],
                "solar_accuracy_by_hour": {str(h): [] for h in range(24)},
                "savings_log": [],
                "battery_floor_soc": int(self.config.get("battery_floor_soc", DEFAULT_BATTERY_FLOOR_SOC)),
                "battery_max_soc": int(self.config.get("battery_max_soc", DEFAULT_BATTERY_MAX_SOC)),
                "min_spread_arbitrage": float(self.config.get("min_spread_arbitrage", DEFAULT_MIN_SPREAD_ARBITRAGE)),
                "grid_max_kw": float(GRID_MAX_KW),
                "vat_pct": DEFAULT_VAT_PCT,
                "export_fee": DEFAULT_EXPORT_FEE,
                "elafgift": DEFAULT_ELAFGIFT_DKK_KWH,
                "spot_markup": DEFAULT_SPOT_MARKUP,
                "max_export_kw": DEFAULT_MAX_EXPORT_KW,
                "min_export_price": DEFAULT_MIN_EXPORT_PRICE,
                "notifications_enabled": False,
                "ev_charge_hourly": [0.0] * 24,
                "solar_daily_kwh": [],
                "solar_today_kwh": 0.0,
                "solar_today_date": "",
                "ev_min_charge_kw": DEFAULT_EV_MIN_CHARGE_KW,
                "ev_max_charge_kw": DEFAULT_EV_MAX_CHARGE_KW,
                "ev_active_mode": self.config.get(CONF_EV_DEFAULT_MODE, DEFAULT_EV_DEFAULT_MODE),
            }
        else:
            self._stored = data
            # Ensure all keys exist (migration safety)
            self._stored.setdefault("charge_rates", {key: default for key, _, _, default in TEMP_BUCKETS})
            self._stored.setdefault("charge_samples", {key: [] for key, _, _, _ in TEMP_BUCKETS})
            self._stored.setdefault("load_history", [])
            self._stored.setdefault("vacation_counter", 0)
            self._stored.setdefault("solar_accuracy_samples", [])
            # Per-hour buckets — keys are str("0".."23"), values are sample lists
            self._stored.setdefault("solar_accuracy_by_hour", {str(h): [] for h in range(24)})
            self._stored.setdefault("savings_log", [])
            self._stored.setdefault("action_log", [])
            self._stored.setdefault("solar_floor_log", [])
            self._stored.setdefault("ev_charge_hourly", [0.0] * 24)
            self._stored.setdefault("ev_max_kw", 0.0)
            self._stored.setdefault("house_load_hourly", [0.0] * 24)
            # v0.46.0 — L1: split the load profile into weekday vs weekend.
            # Seed both from the legacy combined profile on first upgrade so the
            # model isn't cold after the migration.
            legacy_load = self._stored.get("house_load_hourly", [0.0] * 24)
            if "house_load_weekday" not in self._stored:
                self._stored["house_load_weekday"] = list(legacy_load)
            if "house_load_weekend" not in self._stored:
                self._stored["house_load_weekend"] = list(legacy_load)
            # v0.46.1 — one-time clear of the early prediction_log: the first
            # day's samples were dominated by cold-plan restart artifacts
            # (today's deploy storm). Reset once for a clean scorecard baseline;
            # the warm-up guard prevents new contamination going forward.
            if not self._stored.get("prediction_log_reset_v0461"):
                self._stored["prediction_log"] = []
                self._stored["prediction_log_reset_v0461"] = True
            # v1.22.1 — move an elafgift still at the old 0.01 default to the
            # 2026 rate, once. Any other value was set by the user and stays.
            if not self._stored.get("elafgift_default_v1221"):
                if self._stored.get("elafgift") == ELAFGIFT_OLD_DEFAULT_DKK_KWH:
                    self._stored["elafgift"] = DEFAULT_ELAFGIFT_DKK_KWH
                self._stored["elafgift_default_v1221"] = True
            self._stored.setdefault("solar_daily_kwh", [])
            self._stored.setdefault("solar_today_kwh", 0.0)
            self._stored.setdefault("solar_today_date", "")
            # Seed thresholds from config on first upgrade (slider takes over after)
            self._stored.setdefault(
                "battery_floor_soc",
                int(self.config.get("battery_floor_soc", DEFAULT_BATTERY_FLOOR_SOC)),
            )
            self._stored.setdefault(
                "battery_max_soc",
                int(self.config.get("battery_max_soc", DEFAULT_BATTERY_MAX_SOC)),
            )
            self._stored.setdefault(
                "min_spread_arbitrage",
                float(self.config.get("min_spread_arbitrage", DEFAULT_MIN_SPREAD_ARBITRAGE)),
            )
            self._stored.setdefault("grid_max_kw", float(GRID_MAX_KW))
            self._stored.setdefault("capacity_samples", [])
            self._stored.setdefault("vat_pct", DEFAULT_VAT_PCT)
            self._stored.setdefault("export_fee", DEFAULT_EXPORT_FEE)
            self._stored.setdefault("elafgift", DEFAULT_ELAFGIFT_DKK_KWH)
            self._stored.setdefault("spot_markup", DEFAULT_SPOT_MARKUP)
            self._stored.setdefault("max_export_kw", DEFAULT_MAX_EXPORT_KW)
            self._stored.setdefault("min_export_price", DEFAULT_MIN_EXPORT_PRICE)
            self._stored.setdefault("notifications_enabled", False)
            self._stored.setdefault("notify_export_start", False)
            self._stored.setdefault("notify_export_stop", False)
            self._stored.setdefault("notify_charge_start", False)
            self._stored.setdefault("notify_charge_stop", False)
            self._stored.setdefault("notify_solar_floor_blocked", False)
            self._stored.setdefault("notify_solar_floor_resumed", False)
            # v0.49.0 — disk-space alarm (default ON: it's a safety alert)
            self._stored.setdefault("notify_disk_low", True)
            self._stored.setdefault("disk_alarm_threshold_pct", DEFAULT_DISK_ALARM_THRESHOLD_PCT)
            self._stored.setdefault("notify_targets", [])
            self._stored.setdefault("battery_degradation_cost", DEFAULT_BATTERY_DEGRADATION_COST)
            # EV charge controller (Phase B1)
            self._stored.setdefault("ev_min_charge_kw", DEFAULT_EV_MIN_CHARGE_KW)
            self._stored.setdefault("ev_max_charge_kw", DEFAULT_EV_MAX_CHARGE_KW)
            # Active mode is restored if previously saved; otherwise default
            self._stored.setdefault(
                "ev_active_mode",
                self.config.get(CONF_EV_DEFAULT_MODE, DEFAULT_EV_DEFAULT_MODE),
            )
            # v0.37.0 — seed per-slot schedule-link mode overrides from the
            # config-entry link list. After this point the dashboard select
            # entities are the canonical source; the link dict's `mode` field
            # is treated as the initial value only.
            links = self.config.get(CONF_EV_SCHEDULE_LINKS, []) or []
            for idx, link in enumerate(links, start=1):
                if not isinstance(link, dict):
                    continue
                seeded = link.get("mode")
                if not seeded:
                    continue
                self._stored.setdefault(
                    f"{EV_SCHEDULE_LINK_MODE_STORAGE_PREFIX}{idx}_mode", seeded,
                )
            # v0.38.0 — native schedules. Migrate from v0.36.x/v0.37.x
            # ev_schedule_links + linked schedule.* helpers if present;
            # otherwise initialise as an empty list. Schedules are now
            # owned by Solar AI; the dashboard is the only edit surface.
            if "ev_schedules" not in self._stored:
                migrated: list[dict] = []
                for idx, link in enumerate(links, start=1):
                    if idx > EV_SCHEDULES_MAX or not isinstance(link, dict):
                        continue
                    entity_id = (link.get("schedule_entity") or "").strip()
                    if not entity_id:
                        continue
                    sched_state = self.hass.states.get(entity_id) if self.hass else None
                    if sched_state is None:
                        continue
                    attrs = sched_state.attributes or {}
                    # Pick the first non-empty per-day range as the slot's
                    # canonical (start, end). One range per day in the new
                    # model — if the helper had multiple, the rest are
                    # dropped (and the user can re-edit on the dashboard).
                    start_s: str | None = None
                    end_s: str | None = None
                    days_present: list[str] = []
                    for day_key, day_code in zip(
                        ("monday", "tuesday", "wednesday", "thursday",
                         "friday", "saturday", "sunday"),
                        EV_SCHEDULE_DAYS,
                    ):
                        ranges = attrs.get(day_key) or []
                        if ranges:
                            days_present.append(day_code)
                            if start_s is None and isinstance(ranges[0], dict):
                                start_s = (ranges[0].get("from") or "")[:5]
                                end_s = (ranges[0].get("to") or "")[:5]
                    if not start_s or not end_s or not days_present:
                        continue
                    # Mode: prefer the v0.37.0 _stored override over link dict
                    stored_mode_key = f"{EV_SCHEDULE_LINK_MODE_STORAGE_PREFIX}{idx}_mode"
                    mode = (self._stored.get(stored_mode_key)
                            or link.get("mode") or EV_SCHEDULE_DEFAULT_MODE)
                    if mode not in (EV_MODE_PV, EV_MODE_PV_BATTERY, EV_MODE_FULL):
                        mode = EV_SCHEDULE_DEFAULT_MODE
                    migrated.append({
                        "slot": idx,
                        "enabled": True,
                        "mode": mode,
                        "name": f"Skema {idx}",
                        "start": start_s,
                        "end": end_s,
                        "days": days_present,
                    })
                self._stored["ev_schedules"] = migrated
                if migrated:
                    _LOGGER.info(
                        "v0.38.0 native-schedule migration: imported %d slot(s) "
                        "from ev_schedule_links — orphaned schedule.* helpers "
                        "may remain in Settings → Helpers and can be deleted.",
                        len(migrated),
                    )
        # Hydrate the in-memory active mode from storage
        self._ev_active_mode = self._stored.get("ev_active_mode", EV_MODE_LOCKED)
        # v1.23.7 — and the last plug state, so the first reading after a
        # restart is compared with the state before it. Starting from False
        # made every restart with the car plugged in look like a plug-in and
        # reset the mode to the default-on-connect mode.
        # No stored state yet (first start on this version): the first reading
        # is taken as the baseline, not as a plug-in.
        prev = self._stored.get("ev_prev_connected")
        self._ev_prev_connected = None if prev is None else bool(prev)
        # v1.24.4 — an auto-Full promotion and a battery lock survive a
        # restart. The price-floor block that ends auto-Full is not stored, so
        # it is taken as open: the first tick without one switches the car back.
        since = self._stored.get("ev_auto_full_since")
        if since:
            try:
                self._ev_auto_full_active_since_ts = datetime.fromisoformat(since)
                self._ev_pre_auto_full_mode = self._stored.get("ev_pre_auto_full_mode")
                self._ev_prev_floor_block_active = True
            except (TypeError, ValueError):
                pass
        if self._stored.get("ev_battery_locked"):
            self._ev_battery_locked = True
            self._ev_battery_lock_prev_a = self._stored.get("ev_battery_lock_prev_a")
        # Restore enabled state — default OFF so user must consciously turn on
        self._enabled = self._stored.get("enabled", False)
        self._restore_short_term_solar(datetime.now(timezone.utc))
        self._restore_solar_forecast(datetime.now(timezone.utc))
        if self.hass is not None:
            self.hass.async_create_background_task(
                self.async_backfill_grid_kwh(), "solar_ai_grid_kwh_backfill")
            self.hass.async_create_background_task(
                self.async_backfill_solar_saving(), "solar_ai_solar_saving_backfill")
        # v0.49.1 — restore the last good feed-in tariff so the export price is
        # correct immediately after a restart, instead of sitting at 0 until the
        # next successful daily tariff fetch.
        self._feed_in_tariff_dso = float(self._stored.get("feed_in_tariff_dso", 0.0))
        self._feed_in_tariff_energinet = float(self._stored.get("feed_in_tariff_energinet", 0.0))
        # v0.59.4 — restore last-good price caches so a restart (or a failed /
        # rate-limited fetch right after one) keeps the plan running on known
        # prices instead of blanking until the next successful fetch.
        try:
            self._cached_stromligning_prices = self._stored.get("stromligning_prices_cache", {}) or {}
            _sl_iso = self._stored.get("stromligning_refresh_iso")
            self._last_stromligning_refresh = datetime.fromisoformat(_sl_iso) if _sl_iso else None
            _ts = self._stored.get("tariff_schedule_cache")
            if isinstance(_ts, list) and len(_ts) == 24:
                self._tariff_schedule = [float(x) for x in _ts]
            _tsr_iso = self._stored.get("tariff_schedule_refresh_iso")
            self._last_tariff_schedule_refresh = datetime.fromisoformat(_tsr_iso) if _tsr_iso else None
            self._cached_eds_rates = self._stored.get("eds_rates_cache", []) or []
            _eds_iso = self._stored.get("eds_refresh_iso")
            self._last_eds_refresh = datetime.fromisoformat(_eds_iso) if _eds_iso else None
        except Exception as err:  # noqa: BLE001 — never let a bad cached value block startup
            _LOGGER.warning("Could not restore cached prices from storage: %s", err)
        # v0.60.0 — the BMS capacity learner sampled during active discharge,
        # dividing a stale-high kWh-remaining register by a live (lower) SoC,
        # which drifted the learned capacity high (it read nearly half above
        # the real capacity). The learner is now idle-gated and is
        # diagnostic-only (the GUI Battery capacity number is authoritative). Clear the drifted samples
        # once so the diagnostic re-learns cleanly from idle ticks.
        if not self._stored.get("capacity_samples_reset_v060"):
            self._stored["capacity_samples"] = []
            self._stored["capacity_samples_reset_v060"] = True
        # v0.61.x step 2 — if a restart happened mid-night, the in-progress
        # overnight accumulation has a gap; mark it dirty so it's dropped at
        # finalize rather than logged as an under-counted (too-low) sample.
        if self._stored.get("overnight_night_id"):
            self._stored["overnight_dirty"] = True
        # v0.64.1 — BMS capacity learner retired (see _async_update_data). Clear
        # the sample window once to drop the BMS-polluted values (drifted to
        # roughly double the real capacity). get_learned_capacity() then
        # returns None until the reliable
        # Force-Charge learner re-populates it, clearing the model-health flag.
        if not self._stored.get("capacity_bms_retired_v0641"):
            self._stored["capacity_samples"] = []
            self._stored["capacity_bms_retired_v0641"] = True
        # v1.15.1 — the discharge-run learner's first samples were taken by
        # integrating the discharge-POWER sensor, which under-reads by ~10 %
        # over 5-minute ticks, so every one of them is biased low. Clear them
        # once; the counter-based sampler re-populates within a few nights.
        if not self._stored.get("capacity_dis_counter_v1151"):
            self._stored["capacity_discharge_samples"] = []
            self._stored["capacity_dis_counter_v1151"] = True

    # ------------------------------------------------------------------ #
    # Legacy automation management                                          #
    # ------------------------------------------------------------------ #

    async def async_disable_legacy_automation(self) -> None:
        """Turn off the pre-existing export-limit automation to avoid conflicts."""
        state = self.hass.states.get(LEGACY_EXPORT_AUTOMATION)
        if state is None:
            return
        if state.state == "on":
            try:
                await self.hass.services.async_call(
                    "automation", "turn_off",
                    {"entity_id": LEGACY_EXPORT_AUTOMATION},
                    blocking=True,
                )
                _LOGGER.info(
                    "Battery Arbitrage: disabled legacy automation %s",
                    LEGACY_EXPORT_AUTOMATION,
                )
            except Exception as err:
                _LOGGER.warning("Could not disable legacy automation: %s", err)

    async def async_restore_legacy_automation(self) -> None:
        """Re-enable the pre-existing export-limit automation on unload."""
        state = self.hass.states.get(LEGACY_EXPORT_AUTOMATION)
        if state is None:
            return
        if state.state == "off":
            try:
                await self.hass.services.async_call(
                    "automation", "turn_on",
                    {"entity_id": LEGACY_EXPORT_AUTOMATION},
                    blocking=True,
                )
                _LOGGER.info(
                    "Battery Arbitrage: re-enabled legacy automation %s",
                    LEGACY_EXPORT_AUTOMATION,
                )
            except Exception as err:
                _LOGGER.warning("Could not re-enable legacy automation: %s", err)

    # ------------------------------------------------------------------ #
    # Main update cycle                                                     #
    # ------------------------------------------------------------------ #

    async def _async_update_data(self) -> dict[str, Any]:
        session = async_get_clientsession(self.hass)
        # .get with default: a FoxESS-only entry never sets evcc_url, and this
        # read runs every cycle before the mode gate in _fetch_live_state. The
        # default is harmless — FoxESS/hybrid modes don't call the EVCC URL.
        evcc_url = self.config.get("evcc_url", DEFAULT_EVCC_URL)
        now = datetime.now(timezone.utc)
        forecast_hours = self.config.get("forecast_hours", 24)

        # ── Fast: fetch live state every tick (dispatches on configured source) ──
        # Returns a dict in EVCC /api/state shape: homePower, pvPower, gridPower,
        # loadpoints (list), batteryMode. See _fetch_live_state() for the per-source
        # logic and resilience rules.
        evcc_state = await self._fetch_live_state(session, evcc_url)

        # ── Hourly: refresh tariff / price data ──────────────────────────
        # v0.59.16 — after a refresh that produced no usable rates, retry in
        # minutes instead of waiting the full hour, so a transient feed gap
        # self-heals. Source-agnostic: it just retries whatever source(s) are
        # configured sooner — single-source setups are unaffected.
        _refresh_interval = (
            TARIFF_REFRESH_INTERVAL_SECONDS if self._last_tariff_fetch_ok
            else PRICE_RETRY_AFTER_FAIL_SECONDS
        )
        tariff_stale = (
            self._last_tariff_refresh is None
            or (now - self._last_tariff_refresh).total_seconds() >= _refresh_interval
        )
        if tariff_stale:
            price_area = self._setting(CONF_PRICE_AREA, DEFAULT_PRICE_AREA)

            # Solar forecast — dispatches on configured source (EVCC / forecast_solar / auto).
            # Best-effort: a failure here must not block startup or the price fetch below.
            # v1.13.3 — track whether solar is actually usable so the retry cadence
            # below can react to it. On a cold start (e.g. an HA restart where the
            # Solcast integration finishes loading a second or two after our first
            # fetch) the fetch returns no rates while the cache is still empty;
            # previously the cadence keyed only on price success, so a healthy price
            # fetch parked solar on the hourly retry and the optimiser ran with a
            # ZERO solar forecast for up to an hour. `solar_ok` stays True when no
            # solar source is configured (solar_data is None), so those setups are
            # unaffected.
            solar_ok = True
            try:
                solar_data = await self._fetch_solar_forecast(session, evcc_url)
                if solar_data and solar_data.get("rates"):
                    self._cached_solar_rates = solar_data
                    self._solar_p10_w_by_start = solar_data.get("p10", {}) or {}
                    self._solar_fetched_since_start = True
                    # v1.33.0 — kept with the stored data so the first plans
                    # after a restart have a forecast while the solar source
                    # is still loading (saved on the next learning tick).
                    self._stored["solar_rates_cache"] = solar_data
                    self._stored["solar_rates_cache_iso"] = now.isoformat()
                elif solar_data is not None:
                    _LOGGER.warning("Solar forecast returned no rates — keeping cached data")
                    # A source is configured but returned nothing usable — only a
                    # problem while we have nothing cached yet (cold start), or
                    # only a forecast restored from storage (v1.33.0): retry soon.
                    solar_ok = (bool(self._cached_solar_rates.get("rates"))
                                and self._solar_fetched_since_start)
            except Exception as solar_err:
                _LOGGER.warning("Solar forecast fetch failed (%s) — using cached/empty data", solar_err)
                solar_ok = (bool(self._cached_solar_rates.get("rates"))
                            and self._solar_fetched_since_start)

            fresh_prices = False
            if self._setting(CONF_BUY_PRICE_MODE, DEFAULT_BUY_PRICE_MODE) == BUY_PRICE_MODE_PSTRYK:
                # v1.32.0 — Pstryk (Poland) supplies the whole price curve: its
                # sell prices become the grid rates and its buy prices the
                # per-slot buy price. Energi Data Service covers Danish price
                # areas only, so it is not called. On a failed fetch the last
                # good Pstryk prices stay in place.
                fresh_prices = await self._refresh_pstryk_prices(session, now)
            else:
                # EDS spot prices — primary price source; _fetch_eds_prices handles its own errors
                eds_data = await self._fetch_eds_prices(session, price_area, now)
                if eds_data.get("rates"):
                    self._cached_grid_rates = eds_data
                    fresh_prices = True
                    _LOGGER.debug(
                        "EDS: %d spot price slots for area %s",
                        len(eds_data["rates"]), price_area,
                    )
                else:
                    # v0.59.20 — opt-in cross-source forecast fallback: derive the
                    # spot-price forecast from the cached Strømligning prices (their
                    # spot component) so an EDS gap doesn't blank the chart/optimiser.
                    # Off by default; single-source users are unaffected.
                    sl_fc = self._stromligning_spot_forecast(now)
                    if sl_fc.get("rates"):
                        self._cached_grid_rates = sl_fc
                        fresh_prices = True
                        _LOGGER.info(
                            "EDS spot prices unavailable for %s — using Strømligning "
                            "spot forecast (%d slots)", price_area, len(sl_fc["rates"]),
                        )
                    else:
                        # EDS (+ Strømligning) unavailable — fall back to EVCC grid tariff
                        _LOGGER.info(
                            "EDS spot prices unavailable for %s — falling back to EVCC grid tariff",
                            price_area,
                        )
                        try:
                            grid_data = await self._fetch_json(session, f"{evcc_url}{EVCC_API_GRID}")
                            if grid_data.get("rates"):
                                self._cached_grid_rates = grid_data
                                fresh_prices = True
                            else:
                                _LOGGER.warning("EVCC grid tariff also returned no rates")
                        except Exception as evcc_err:
                            _LOGGER.debug("EVCC grid tariff fallback failed: %s", evcc_err)

            self._last_tariff_refresh = now
            # v0.59.16 — drive the retry cadence: usable rates ⇒ hourly; nothing
            # usable (feed gap + cache drained) ⇒ retry in minutes until it heals.
            # v1.13.3 — also require a usable solar forecast, so a cold-start race
            # where the solar source loads late self-heals in minutes, not an hour.
            self._last_tariff_fetch_ok = fresh_prices and solar_ok
            if not fresh_prices:
                _LOGGER.info(
                    "Price refresh produced no usable rates — retrying in %d s",
                    PRICE_RETRY_AFTER_FAIL_SECONDS,
                )
            elif not solar_ok:
                _LOGGER.info(
                    "Solar forecast cache still empty — retrying in %d s "
                    "instead of waiting the full hour",
                    PRICE_RETRY_AFTER_FAIL_SECONDS,
                )

        solar_rates = self._cached_solar_rates
        grid_rates = self._cached_grid_rates

        # ── Daily: refresh DSO + Energinet tariff schedule ───────────────────
        # Tariff schedules are stable within a day — refresh once every 24 h.
        tariff_schedule_stale = (
            self._last_tariff_schedule_refresh is None
            or (now - self._last_tariff_schedule_refresh).total_seconds()
            >= TARIFF_SCHEDULE_REFRESH_SECONDS
        )
        # v0.30.1: tariff fetching is Danish-specific (Energi Data Service
        # DatahubPricelist). Skip the block when the user has disabled it
        # (typically because they're outside Denmark). The tariff_schedule
        # stays at zeros and per-hour tariff components don't get added.
        # v1.32.0 — the Danish DSO/Energinet tariff fetch does not apply to
        # Pstryk's all-in prices, so it is skipped in Pstryk mode.
        if tariff_schedule_stale and self.config.get(
            CONF_TARIFF_FETCH_ENABLED, DEFAULT_TARIFF_FETCH_ENABLED,
        ) and self._setting(CONF_BUY_PRICE_MODE, DEFAULT_BUY_PRICE_MODE) != BUY_PRICE_MODE_PSTRYK:
            # v1.32.2 — the refresh runs as a background task. Its requests to
            # Energi Data Service are paced and wait out HTTP 429 (see
            # tariffs.py), so it can take minutes; awaited here it would hold
            # up this update, which also drives the inverter. The timestamp is
            # moved first so a slow or failed refresh is retried in ~10 min,
            # not on every tick.
            if self._tariff_task is None or self._tariff_task.done():
                self._last_tariff_schedule_refresh = now - timedelta(
                    seconds=TARIFF_SCHEDULE_REFRESH_SECONDS - 600)
                self._tariff_task = self.hass.async_create_background_task(
                    self._refresh_tariff_schedule(session, now),
                    name="solar_ai_tariff_refresh",
                )

            # ── Strømligning retailer prices (v0.29.0) ─────────────────────
            # Refreshed on the same daily cadence as tariffs. Only runs when
            # the user has selected Strømligning mode and provided IDs. Wrapped
            # in its own try so a Strømligning outage doesn't break the rest
            # of the price refresh path.
            try:
                await self._maybe_refresh_stromligning_prices(session, now)
            except Exception as err:
                _LOGGER.warning("Strømligning price refresh failed: %s", err)

            # ── Octopus Energy retailer prices (v0.30.0) ────────────────────
            # Same daily cadence. No-op when buy_price_mode != "octopus".
            try:
                await self._maybe_refresh_octopus_prices(session, now)
            except Exception as err:
                _LOGGER.warning("Octopus price refresh failed: %s", err)

        # ---- parse EVCC ----
        home_power_w = evcc_state.get("homePower", 0)
        pv_power_w = evcc_state.get("pvPower", 0)
        grid_power_w = evcc_state.get("gridPower", 0)   # positive = import, negative = export
        loadpoints = evcc_state.get("loadpoints", [{}])
        lp = loadpoints[0] if loadpoints else {}
        # v1.23.5 — every EVCC loadpoint, not only the first: a car on a second
        # loadpoint was counted as house load.
        evcc_charge_w = sum(
            max(0.0, float(lp_.get("chargePower", 0) or 0)) for lp_ in loadpoints
        )
        ev_charge_power_w = evcc_charge_w
        ev_mode = lp.get("mode", "pv")
        # v0.28.0 fix — FoxESS-only mode has loadpoints=[] so the EVCC-based
        # ev_charge_power_w defaults to 0. Backfill from the embedded OCPP
        # server's ChargePoint so the EV's draw gets correctly subtracted
        # from house load in `base_load_kw` below, and the hourly house-load
        # learning model doesn't get contaminated with EV-charging spikes.
        if ev_charge_power_w == 0 and self.ocpp_server is not None:
            charger_id = self.config.get(CONF_EV_OCPP_CHARGE_POINT_ID, "")
            if charger_id:
                cp = self.ocpp_server.get(charger_id)
                if cp is not None and cp.power_w > 0:
                    ev_charge_power_w = cp.power_w
        # v1.10.1 — same backfill for the FoxESS Modbus TCP charger backend,
        # which had no equivalent: without EVCC and without the embedded OCPP
        # server, `ev_charge_power_w` stayed 0 even while the Modbus
        # controller was actively charging the car — house-load learning
        # silently absorbed the EV's draw as if it were house load, and
        # `ev_charging_now`/`ev_charging_solar` below never went True, so the
        # "hold the battery for the EV" should_export suppression never
        # engaged either. `_ev_modbus_last_power_w` is updated every tick by
        # `_run_ev_controller_modbus`, which runs later in this same cycle —
        # one-tick-lagged, same as the OCPP ChargePoint's own power_w above.
        if ev_charge_power_w == 0 and self._ev_modbus_last_power_w > 0:
            ev_charge_power_w = self._ev_modbus_last_power_w

        # Check all loadpoints for EV presence and active non-PV charging
        ev_connected = any(lp_.get("connected", False) for lp_ in loadpoints)
        # v1.13.0 — EVCC loadpoints are empty on the OCPP / FoxESS-Modbus
        # backends, so the line above reads False even while the car is plugged
        # in — which left the "EV connected" binary sensor stuck off (it showed
        # "not connected" mid-charge in Modbus mode). Fall back to the plug-in
        # flag both of those controllers maintain (`_ev_prev_connected`), the
        # same one-tick-lagged pattern as the `ev_charge_power_w` backfill above.
        # In pure-EVCC mode those controllers never run, so the flag stays False
        # and this fallback is a no-op — the loadpoint value wins.
        if not ev_connected and getattr(self, "_ev_prev_connected", False):
            ev_connected = True
        ev_charging_now = any(
            lp_.get("charging", False) and lp_.get("mode") in (EV_MODE_NOW, EV_MODE_MIN_PV)
            for lp_ in loadpoints
        )
        # EV charging purely on solar surplus (pv mode, real charge power flowing)
        ev_charge_threshold_w = self._ev_charge_threshold_w()
        ev_charging_solar = any(
            lp_.get("charging", False)
            and lp_.get("mode") == "pv"
            and lp_.get("chargePower", 0) > ev_charge_threshold_w
            for lp_ in loadpoints
        )

        # v0.39.10 — FoxESS-only mode backfill for `ev_charging_now` and
        # `ev_charging_solar`. In FoxESS-only mode there is no EVCC poll so
        # `loadpoints = []`, which means the two `any(...)` expressions above
        # are always False — the binary_sensor.solar_ai_ev_oplader_solenergi
        # never lit up even when the embedded OCPP server was actively
        # charging the car, and the optimizer's `should_export` guard at the
        # "hold the battery for the EV" check (later in this method) was
        # never engaged either.
        #
        # v0.28.0 fixed the same pattern for `ev_charge_power_w` but missed
        # these two flags. The fix mirrors that backfill: when loadpoints is
        # empty, derive the flags from the live OCPP draw + the EV
        # controller's effective mode (the mode the controller actually
        # applies each tick, resolved by `_resolve_effective_ev_mode` —
        # `_ev_active_mode` may be `scheduled`, but `_ev_effective_mode` is
        # always one of locked/pv/pv_battery/full).
        #
        # Mode → flag mapping (matches the EVCC semantics used above):
        #   pv         → ev_charging_solar (pure surplus)
        #   pv_battery → ev_charging_now (uses house battery — same
        #                  "hold the battery for the EV" rationale as the
        #                  EVCC minpv mode, so should_export is suppressed)
        #   full       → ev_charging_now (fast charge — like EVCC `now`)
        if not loadpoints and ev_charge_power_w > ev_charge_threshold_w:
            if self._ev_effective_mode == EV_MODE_PV:
                ev_charging_solar = True
            elif self._ev_effective_mode in (EV_MODE_PV_BATTERY, EV_MODE_FULL):
                ev_charging_now = True

        # EVCC battery mode: "unknown", "normal", "holddischarge" ("hold" before
        # EVCC 0.320.0), "charge", "holdcharge" or "discharge"
        # If EVCC (not us) has set it to hold/charge, we must not override it
        evcc_battery_mode = evcc_state.get("batteryMode", EVCC_BATTERY_NORMAL)
        # v1.40.3 — EVCC reports "unknown" until it changes the mode itself;
        # EVCC treats that the same as "normal", and so does Solar AI now.
        evcc_managing_battery = _evcc_managing_battery(
            evcc_battery_mode, self._we_set_evcc_mode)

        # Base house load (subtract EV charging — it's a separate decision)
        base_load_kw = self._house_load_kw(
            home_power_w, ev_charge_power_w, evcc_charge_w,
            self._setting(CONF_LIVE_DATA_SOURCE, DEFAULT_LIVE_DATA_SOURCE),
        )

        # ---- solar forecast (raw from Solcast via EVCC) ----
        solar_kwh_raw = _sum_forecast(solar_rates.get("rates", []), now, forecast_hours, watts=True)
        solar_kwh_6h_raw = _sum_forecast(solar_rates.get("rates", []), now, 6, watts=True)

        # ── 5-min learning tick: update all storage-backed models ────────
        # These operations use sample-count windows tuned for 5-min granularity.
        # Running them every fast tick would overflow buffers and bias the models.
        current_forecast_w = _current_slot_forecast(solar_rates.get("rates", []), now)
        # v0.28.6: short-term solar residual tracking — runs every tick
        # (not gated on the learning interval) so the intra-hour ratio
        # reflects sub-minute reality.
        self._update_short_term_solar_correction(
            now, float(pv_power_w or 0.0), solar_rates.get("rates", []) or [],
        )

        is_learning_tick = (
            self._last_learning_tick is None
            or (now - self._last_learning_tick).total_seconds() >= LEARNING_TICK_INTERVAL_SECONDS
        )
        if is_learning_tick:
            if current_forecast_w is not None and (
                current_forecast_w >= SOLAR_ACCURACY_MIN_FORECAST_W
                or pv_power_w >= SOLAR_ACCURACY_MIN_FORECAST_W
            ):
                # v0.30.1: when the solar export floor is active the panels
                # are deliberately curtailed — pass `curtailed=True` so the
                # learner drops the sample instead of comparing forecast to
                # throttled-down production.
                # v0.36.0: attribute renamed to `_current_floor_block` (was
                # `_open_floor_block` — clashed with the method of that name).
                # v0.39.15: also drop samples when the inverter itself
                # reports PV throttling (`_pv_power_limited_flag`, reg
                # 49251 = 1). Without this, battery-full MPPT throttling
                # (no price-floor block) was feeding artificially low
                # actuals into the per-hour Solcast factor — model
                # learned "Solcast over-estimates" and biased future
                # forecasts down. Note: the flag is read once per
                # coordinator tick at line ~1468, AFTER this learning
                # call. So this reads the PREVIOUS tick's value (~30 s
                # latency), which is fine because MPPT throttling is
                # stable across multiple ticks.
                # v1.10.6 — `floor_active` alone over-drops. A blocked EXPORT
                # price (the floor block) does NOT imply throttled PRODUCTION:
                # when the house battery is still absorbing, the panels deliver
                # full PV and forecast≈actual — a valid, high-signal sample the
                # old blanket drop wrongly discarded, worst at the midday peak
                # hours in a blocked-export summer, starving the per-hour
                # learner exactly where the DP relies on it.
                #
                # v1.11.1 — but the v1.10.6 detector (`actual < 0.5 × forecast`)
                # missed PARTIAL curtailment. When the battery is full and export
                # is blocked, the inverter throttles PV to match consumption
                # (house + EV), which is frequently 50–90 % of forecast — above
                # the 0.5 line, so it was recorded as a genuine sample with ratio
                # 0.6–0.9. Those biased the per-hour median factor DOWN, skewing
                # midday forecasts low (worst when the EV harvest-override pulls
                # production to exactly that partial level). The actual/forecast
                # ratio is the very quantity curtailment corrupts, so it can't be
                # the detector.
                #
                # The clean discriminator is: is the system drawing SUPPLEMENTAL
                # power (grid import or battery discharge) to meet load? If it is,
                # the panels are provably maxed out — you don't import while
                # throttling panels you could just un-throttle — so a low reading
                # is a real cloud, keep it. Real curtailment instead has the
                # BALANCED/IDLE signature: battery full (≥ near-full, can't
                # absorb) AND export blocked (floor active) AND nothing flowing —
                # no export, no import, no battery discharge → PV clamped to load,
                # could be higher → drop the sample at ANY ratio. This preserves
                # v1.10.6's valid samples (battery still absorbing, or surplus
                # genuinely exported) AND the genuine cloudy-with-full-battery
                # samples the export-only check would have wrongly dropped. The
                # 0.3 kW flow threshold rides a full battery's balancing pulses;
                # reg 49251 (`_pv_power_limited_flag`) stays OR'd in as a harmless
                # secondary signal for the no-floor MPPT-throttle case it catches,
                # despite being unreliable for battery-full curtailment (v0.39.17).
                floor_active = self._current_floor_block is not None
                mppt_curtailed = self._pv_power_limited_flag
                batt_soc_now = self._get_float_state(
                    self.config.get(CONF_BATTERY_SOC_ENTITY, FOXESS_BATTERY_SOC), 0)
                batt_discharge_now = self._get_float_state(
                    self.config.get(CONF_BATTERY_DISCHARGE_ENTITY,
                                    FOXESS_BATTERY_DISCHARGE_POWER), 0)
                grid_export_kw = max(0.0, -grid_power_w / 1000.0)
                grid_import_kw = max(0.0, grid_power_w / 1000.0)
                floor_curtailed = (
                    floor_active
                    and batt_soc_now >= EV_OVERRIDE_NEAR_FULL_SOC
                    and grid_export_kw < SOLAR_CURTAILMENT_FLOW_THRESHOLD_KW
                    and grid_import_kw < SOLAR_CURTAILMENT_FLOW_THRESHOLD_KW
                    and batt_discharge_now < SOLAR_CURTAILMENT_FLOW_THRESHOLD_KW
                )
                self._update_solar_accuracy(
                    current_forecast_w, pv_power_w,
                    curtailed=(mppt_curtailed or floor_curtailed),
                )
            self._update_load_history(base_load_kw)
            self._update_house_load_hourly(
                base_load_kw,
                self._get_float_state(
                    self.config.get(CONF_BATTERY_SOC_ENTITY, FOXESS_BATTERY_SOC)),
            )
            self._update_house_forecast_scorecard()
            self._update_ev_charge_learning(ev_charge_power_w)
            self._update_ev_max_kw(ev_charge_power_w)
            self._update_daily_solar(pv_power_w)
            self._last_learning_tick = now

        solar_accuracy_factor = self.get_solar_accuracy_factor()

        # Apply the learned correction to get realistic forecasts
        solar_kwh = round(solar_kwh_raw * solar_accuracy_factor, 3)
        solar_kwh_6h = round(solar_kwh_6h_raw * solar_accuracy_factor, 3)

        # ---- grid price analysis ----
        grid_vals = _forecast_values(grid_rates.get("rates", []), now, forecast_hours)
        if grid_vals:
            sorted_vals = sorted(grid_vals)
            n = len(sorted_vals)
            price_min = sorted_vals[0]
            price_max = sorted_vals[-1]
            price_mean = statistics.mean(sorted_vals)
            price_p25 = sorted_vals[max(0, n // 4 - 1)]
            price_p75 = sorted_vals[min(n - 1, 3 * n // 4)]
            next_slot_vals = _forecast_values(grid_rates.get("rates", []), now, 0.5)
            price_next_slot = next_slot_vals[0] if next_slot_vals else price_min
        else:
            price_min = price_max = price_mean = price_p25 = price_p75 = price_next_slot = 0.0

        # ---- buy-side prices: spot + markup + DSO/Energinet tariff + elafgift + VAT ----
        # The true cost of buying electricity includes the retailer's spot markup,
        # network tariffs (varying hourly), elafgift (government electricity duty),
        # and VAT.  Each forecast slot gets the tariff for its own local hour of day.
        vat_factor = 1 + self._stored.get("vat_pct", DEFAULT_VAT_PCT) / 100
        elafgift = self._stored.get("elafgift", DEFAULT_ELAFGIFT_DKK_KWH)
        spot_markup = self._stored.get("spot_markup", DEFAULT_SPOT_MARKUP)
        tariff_sched = self._tariff_schedule

        current_local_hour = now.astimezone().hour
        tariff_this_hour = round(tariff_sched[current_local_hour] + elafgift, 4)

        # v1.22.1 — the buy price for one slot, for everything outside the
        # optimiser: price card, price matrix, logged charge price, savings
        # and the export decision's cheapest-slot search. These used the
        # manual stack directly, which in Strømligning mode left out the
        # retailer's surcharge (spot markup is 0 there); `_compute_buy_price`
        # returns Strømligning's all-in price for the slot, the same number
        # the optimiser plans with, and the manual stack in the other modes.
        def _buy_at(spot_value: float, slot_start_dt: datetime, hour: int) -> float:
            return self._compute_buy_price(
                spot=spot_value,
                hour=hour,
                slot_start_dt=slot_start_dt,
                spot_markup=spot_markup,
                tariff_this_hour_dso=tariff_sched[hour],
                elafgift=elafgift,
                vat_factor=vat_factor,
            )

        # Native-resolution slot data (handles 15-min or hourly depending on DSO/EVCC config)
        grid_slot_data = _forecast_slots(grid_rates.get("rates", []), now, forecast_hours)
        solar_slot_data = _forecast_slots(solar_rates.get("rates", []), now, forecast_hours)
        # Extended window for the DP optimizer — uses all available price data (typically 48 h
        # once tomorrow's day-ahead prices are published at 13:00 CET).
        grid_slot_data_opt = _forecast_slots(grid_rates.get("rates", []), now, 48)
        solar_slot_data_opt = _forecast_slots(solar_rates.get("rates", []), now, 48)
        if grid_slot_data:
            # v0.29.0: buy price computation routes through _compute_buy_price
            # which handles Strømligning mode (with optional overrides) and
            # falls back to the manual stack when no Strømligning data exists
            # for the slot.
            #
            # v0.75.10 — `_buy` now takes the slot's REAL start datetime
            # (from `_forecast_slots`, which keeps the true date and minute)
            # instead of reconstructing a synthetic one as `now`'s date at
            # the slot's bare hour with minute forced to 0. The reconstructed
            # version broke two ways once `forecast_hours` exceeds 24 (a
            # valid, in-range setup-wizard setting): a slot belonging to
            # tomorrow got looked up in the Octopus/Strømligning per-slot
            # cache as if it were today, either hitting the wrong day's
            # cached price or missing the cache and silently falling back to
            # the manual price stack for that slot; and Strømligning's
            # 15-min-resolution lookup could only ever hit the :00 quarter,
            # never :15/:30/:45, for every slot this percentile calculation
            # touched. `_compute_buy_price` already has the correct 15-min
            # cache-key logic (see its Strømligning branch) — this only
            # fixes what was being passed into it.
            def _buy(spot_value: float, slot_start_dt: datetime, hour: int) -> float:
                return self._compute_buy_price(
                    spot=spot_value,
                    hour=hour,
                    slot_start_dt=slot_start_dt,
                    spot_markup=spot_markup,
                    tariff_this_hour_dso=tariff_sched[hour],
                    elafgift=elafgift,
                    vat_factor=vat_factor,
                )
            buy_vals_sorted = sorted(
                _buy(value, start, local_hour)
                for start, _dur_h, local_hour, _local_minute, value in grid_slot_data
            )
            n_buy = len(buy_vals_sorted)
            buy_price_min = buy_vals_sorted[0]
            buy_price_p25 = buy_vals_sorted[max(0, n_buy // 4 - 1)]
            next_slot_data = _forecast_slots(grid_rates.get("rates", []), now, 0.5)
            if next_slot_data:
                start_next, _dur_h, hour_next, _minute_next, spot_next = next_slot_data[0]
                buy_price_next_slot = _buy(spot_next, start_next, hour_next)
            else:
                buy_price_next_slot = buy_price_min
        else:
            buy_price_min = buy_price_p25 = buy_price_next_slot = 0.0

        # ---- FoxESS state ----
        battery_soc = self._get_float_state(self.config.get(CONF_BATTERY_SOC_ENTITY, FOXESS_BATTERY_SOC), 0)
        cell_temp_low = self._get_float_state(self.config.get(CONF_CELL_TEMP_ENTITY, FOXESS_CELL_TEMP_LOW))
        battery_charge_kw = self._get_float_state(self.config.get(CONF_BATTERY_CHARGE_ENTITY, FOXESS_BATTERY_CHARGE_POWER), 0)
        battery_discharge_kw = self._get_float_state(self.config.get(CONF_BATTERY_DISCHARGE_ENTITY, FOXESS_BATTERY_DISCHARGE_POWER), 0)
        current_work_mode = self.hass.states.get(FOXESS_WORK_MODE_ENTITY)
        work_mode_str = current_work_mode.state if current_work_mode else WORK_MODE_SELF_USE
        # v0.61.0 — a 0 / unavailable SoC read (common for the first ticks after a
        # restart, before FoxESS repopulates; `battery_soc` defaults to 0) must not
        # drive control. The battery never legitimately sits at 0 % (it floors well
        # above). Treat <= 0 as unreliable and hold control for that cycle rather
        # than acting on a phantom value (e.g. a spurious grid-charge into a "near
        # empty" reading). The learners are already SoC-range-gated.
        soc_reliable = battery_soc > 0
        # v0.65.0 — crash-recovery for the export-floor hardware backstop: if a
        # raised on-grid Min-SoC was persisted but we are no longer exporting
        # (e.g. HA restarted mid-Force-Discharge), restore it now so overnight
        # house self-use isn't blocked. No-op once nothing is pending.
        if (self._stored.get("export_min_soc_prev") is not None
                and self._current_mode != MODE_EXPORTING):
            await self._restore_export_min_soc()

        # ---- current spot price ----
        # Primary: read from a user-configured HA sensor (Strømligning, Tibber, etc.)
        # Fallback: extract the current hour's rate from the EDS cache that the optimizer
        #           already uses.  This makes the HA spot-price entity fully optional —
        #           when it is not configured or unavailable, Solar AI self-sources the
        #           price from the same Nord Pool data the optimizer uses.
        spot_entity_id = (
            self.config.get(CONF_SPOT_PRICE_ENTITY)
            or self.config.get(CONF_STROMLIGNING_ENTITY)
        )
        spot_ex_vat: float = 0.0
        spot_from_entity = False
        # v1.32.0 — in Pstryk mode the current price comes from the Pstryk
        # curve below (the sell price), never from a configured spot entity.
        pstryk_mode = (
            self._setting(CONF_BUY_PRICE_MODE, DEFAULT_BUY_PRICE_MODE)
            == BUY_PRICE_MODE_PSTRYK)
        if spot_entity_id and not pstryk_mode:
            spot_state = self.hass.states.get(spot_entity_id)
            if spot_state and spot_state.state not in ("unknown", "unavailable"):
                try:
                    spot_ex_vat = float(spot_state.state)
                    spot_from_entity = True
                except ValueError:
                    pass

        # v0.60.2 — fall back to the EDS cache only when the entity didn't supply
        # a value. (Previously this keyed off `spot_ex_vat == 0.0`, which
        # discarded a legitimately-zero / free-hour spot price and replaced it
        # with the EDS rate.)
        if not spot_from_entity:
            # HA entity missing/unavailable — fall back to EDS rate for this hour
            for rate in self._cached_grid_rates.get("rates", []):
                try:
                    rate_start = datetime.fromisoformat(rate["start"])
                    if rate_start.tzinfo is None:
                        rate_start = rate_start.replace(tzinfo=timezone.utc)
                    rate_local_hour = rate_start.astimezone().hour
                    if rate_local_hour == current_local_hour:
                        spot_ex_vat = float(rate["value"])
                        break
                except (ValueError, TypeError, KeyError):
                    continue
        # v0.29.0: sell-side company picker. If a curated sell-side company is
        # selected and has a known fee, use that. Otherwise fall back to the
        # manual export_fee slider (storage key "export_fee", configurable via
        # the dashboard number entity).
        sell_company = self.config.get(CONF_SELL_SIDE_COMPANY, DEFAULT_SELL_SIDE_COMPANY)
        export_fee = self._stored.get("export_fee", DEFAULT_EXPORT_FEE)
        if sell_company and sell_company != DEFAULT_SELL_SIDE_COMPANY:
            for opt in SELL_SIDE_COMPANY_OPTIONS:
                if opt["id"] == sell_company and opt.get("fee_dkk_kwh") is not None:
                    export_fee = float(opt["fee_dkk_kwh"])
                    break
        feed_in_tariff = round(self._feed_in_tariff_dso + self._feed_in_tariff_energinet, 6)
        if pstryk_mode:
            # v1.32.0 — Pstryk's prosumer price is already what is paid for
            # export: no sell-side fee and no Danish feed-in tariff.
            export_fee = 0.0
            feed_in_tariff = 0.0
        # Raw export price before floor guard (used in chart / plan)
        export_price_raw = spot_ex_vat - export_fee - feed_in_tariff
        export_price = max(0.0, export_price_raw)
        # v1.12.0 — cache the UN-clamped export price so the EV controller (which
        # runs later and doesn't receive it) can tell when selling is an actual
        # loss (price < 0). Used to decide whether it's worth spending a little
        # battery to hold 3φ, or whether to drop to 1φ and export/store instead.
        self._ev_export_price_raw = export_price_raw

        # ---- load model (reads from storage, always fresh) ----
        load_history = self._stored.get("load_history", [])
        load_2h_avg = _rolling_mean(load_history, VACATION_SHORT_WINDOW)
        load_28d_avg = _rolling_mean(load_history, LOAD_HISTORY_MAX_SAMPLES)
        # vacation_mode writes to storage — update cached value on learning ticks only
        if is_learning_tick:
            self._vacation_mode = self._update_vacation_mode(load_2h_avg, load_28d_avg)
        vacation_mode = self._vacation_mode
        # v0.47.5 — project from the learned hourly profile (realistic daily
        # shape) instead of flat-extrapolating the 2-hour average across 24 h.
        predicted_house_load_24h = self._predict_house_load_window(
            now, forecast_hours, vacation_mode, load_2h_avg
        )

        # ---- temperature learning (gated) ----
        if is_learning_tick and cell_temp_low is not None:
            # v1.37.0 — a grid charge under Solar AI's own remote control runs
            # with Self Use underneath; it measures the charge rate the same way.
            self._calibrate_charge_rate(
                cell_temp_low, battery_charge_kw, battery_soc,
                WORK_MODE_FORCE_CHARGE if self._charge_takeover_since is not None
                else work_mode_str,
                throttled=self._charge_rate_throttled,
            )
        learned_charge_rate = self.get_current_charge_rate()

        # ---- EV charge pattern ----
        ev_block_prob = self.get_ev_charge_probability()
        ev_likely_charging = ev_block_prob >= EV_CHARGE_BLOCK_PROBABILITY

        # ---- seasonal mode ----
        is_summer_mode, solar_28d_avg = self.get_season_mode()

        # ---- capacity & efficiency: auto-detect, fall back to config ----
        floor_soc = int(self._stored.get("battery_floor_soc", self.config.get("battery_floor_soc", DEFAULT_BATTERY_FLOOR_SOC)))
        max_soc = int(self._stored.get("battery_max_soc", self.config.get("battery_max_soc", DEFAULT_BATTERY_MAX_SOC)))
        # v0.75.8 — the setup wizard and the dashboard sliders both accept
        # floor_soc and max_soc independently, with no cross-validation
        # between them. If a user ever pushes floor above max (e.g. raises
        # the export floor without noticing the charge ceiling is lower),
        # should_export's `battery_soc > floor_soc` and should_grid_charge's
        # `battery_soc < max_soc` combine into an unsatisfiable band the
        # battery can never legitimately occupy. Clamp floor down to max —
        # the battery must always be able to reach the floor via normal
        # charging — rather than silently suppressing all arbitrage.
        if floor_soc > max_soc:
            _LOGGER.warning(
                "Battery floor SoC (%d%%) is above max SoC (%d%%) — "
                "clamping floor to %d%%. Check the SoC settings.",
                floor_soc, max_soc, max_soc,
            )
            floor_soc = max_soc
        floor_schedule: list[tuple[datetime, datetime, int]] = []

        # Capacity: the GUI "Battery capacity" number is authoritative — the
        # value the user sets there is what the optimiser uses, full stop. It
        # falls back to the configured (setup-wizard) value until the user
        # changes the slider. The BMS auto-learner is kept only as a read-only
        # diagnostic (the `learned_capacity` telemetry below); it no longer
        # overrides the user's value, because the BMS kWh-remaining register
        # lags SoC during discharge and drifts the estimate high.
        configured_capacity = self.config.get("battery_capacity", DEFAULT_BATTERY_CAPACITY)
        capacity_kwh = float(self._stored.get("battery_capacity", configured_capacity))
        learned_capacity = self.get_learned_capacity()  # diagnostic only
        # v1.15.0 — the discharge-run learner DOES drive the model once warm.
        # It measures real energy out against the SoC it cost, which is the
        # quantity every other model actually depends on: an over-stated
        # capacity makes each SoC point look bigger than it is, so the planner
        # under-predicts how fast the battery falls and never sees a shortfall
        # coming. Clamped to a band around the user's own figure so a bad run of
        # samples can only nudge the value, never redefine the battery.
        learned_discharge_capacity = self.get_learned_discharge_capacity()
        if learned_discharge_capacity is not None and capacity_kwh > 0:
            applied = max(
                capacity_kwh * (1.0 - CAPACITY_DIS_CLAMP_FRAC),
                min(capacity_kwh * (1.0 + CAPACITY_DIS_CLAMP_FRAC),
                    learned_discharge_capacity),
            )
            if (self._cap_dis_last_applied is None
                    or abs(applied - self._cap_dis_last_applied) > 0.1):
                _LOGGER.info(
                    "Capacity: using %.2f kWh learned from %d discharge run(s) "
                    "(set value %.2f kWh)",
                    applied,
                    len(self._stored.get("capacity_discharge_samples", [])),
                    capacity_kwh,
                )
                self._cap_dis_last_applied = applied
            capacity_kwh = applied

        # Efficiency: use FoxESS lifetime totals if available
        auto_efficiency = self.get_auto_efficiency()
        efficiency = auto_efficiency if auto_efficiency is not None \
            else self.config.get("round_trip_efficiency", DEFAULT_ROUND_TRIP_EFFICIENCY)

        # Capacity learning: gate to 5-min ticks (energy calculation needs correct interval_h)
        if is_learning_tick:
            # v0.64.1 — the BMS capacity learner is RETIRED. The FoxESS
            # kWh-remaining register is sticky and lags SoC even near idle, so
            # capacity = kWh_remaining / (SoC/100) drifted badly (to about twice
            # the real capacity) despite the v0.60.0 idle-gate — and the model
            # -health monitor flagged it. Capacity is GUI-set (authoritative);
            # the only remaining capacity sampler is the Force-Charge learner
            # below, which measures real energy-in vs ΔSoC and is reliable when
            # it fires. (The BMS-based sampler, `_learn_capacity_from_bms`, was
            # removed entirely in v0.75.7 rather than left as dead code.)
            self._learn_capacity(battery_soc, battery_charge_kw)
            # v1.15.0 — capacity from ordinary discharge runs. Needs no
            # grid-charge to fire, so it keeps learning on installs (or in
            # seasons) where Force Charge never runs.
            self._learn_capacity_discharge(
                battery_soc,
                self._get_float_state(self.config.get(
                    CONF_BATTERY_DISCHARGE_TOTAL_ENTITY,
                    FOXESS_BATTERY_DISCHARGE_TOTAL)),
                battery_charge_kw,
                soc_reliable,
            )
            # v0.61.x step 2 — passively learn the overnight house-load forecast
            # error (base_load_kw already excludes the EV). soc_reliable marks a
            # night dirty so a restart-time 0 read can't pollute the sample.
            self._update_overnight_reserve_learning(now, base_load_kw, soc_reliable)
            # v0.64.0 — Tier-1 model-health monitor: detect a learned model that
            # has drifted / pinned at a clamp / gone persistently wrong and
            # surface it (edge-triggered notification), instead of letting it
            # silently skew decisions the way the capacity/margin bugs did.
            self._model_health_issues, self._model_health_notes = self._check_model_health()
            unhealthy = bool(self._model_health_issues)
            if unhealthy and not self._prev_model_unhealthy:
                _LOGGER.warning(
                    "Model health: %s", "; ".join(self._model_health_issues))
                if self._stored.get("notifications_enabled", False):
                    await self._send_mobile_notification(
                        self._msg("⚠️ Solar AI: a learned model needs attention",
                                  "⚠️ Solar AI: en lært model kræver opmærksomhed"),
                        "; ".join(self._model_health_issues),
                    )
            self._prev_model_unhealthy = unhealthy
            # v0.66.0 Tier-2 — bounded auto-correction circuit breaker. If the
            # capacity learner stays drifted from the set value for ~a day,
            # auto-reset its samples (a learner reset is safe — it never changes a
            # safety bound; the GUI capacity stays authoritative). The Tier-1 edge
            # notification already alerted the user when it first drifted.
            _cap_cfg = float(self._stored.get(
                "battery_capacity", self.config.get("battery_capacity", DEFAULT_BATTERY_CAPACITY)))
            _cap_learned = self.get_learned_capacity()
            _cap_drifted = (
                _cap_learned is not None and _cap_cfg > 0
                and abs(_cap_learned - _cap_cfg) / _cap_cfg > MODEL_HEALTH_CAPACITY_DRIFT_FRAC)
            if _cap_drifted:
                self._capacity_drift_streak += 1
                if self._capacity_drift_streak >= MODEL_HEALTH_AUTORESET_STREAK:
                    self._stored["capacity_samples"] = []
                    self._capacity_drift_streak = 0
                    _LOGGER.warning(
                        "Tier-2 self-correction: capacity learner drifted for ~1 day "
                        "(learned %.1f vs set %.1f kWh) — samples reset",
                        _cap_learned, _cap_cfg)
                    if self._stored.get("notifications_enabled", False):
                        await self._send_mobile_notification(
                            self._msg("Solar AI: capacity learner auto-reset",
                                      "Solar AI: kapacitetslæring nulstillet"),
                            self._msg(
                                "The learned capacity drifted from your set value for over "
                                "a day and was reset. Your set value is unchanged.",
                                "Den lærte kapacitet afveg fra din indstilling i over et "
                                "døgn og blev nulstillet. Din indstilling er uændret."))
            else:
                self._capacity_drift_streak = 0

        # v0.47.0 (C) — dynamic self-learning discharge floor. When enabled, the
        # reserve is the SoC needed to bridge the house to the next solar refill
        # (net of any planned grid-charge) × a learned margin.
        # v0.59.18 — the user's Minimum SoC (export) slider is now a HARD floor:
        # the dynamic reserve may only RAISE it (reserve more for the night),
        # never sell below it. Previously it *replaced* the slider and could sell
        # all the way to the hardware minimum on a forecast of a cheap overnight
        # rebuy — which, when that forecast was wrong (or the price feed thin),
        # drained the battery overnight and forced an expensive emergency buy.
        if self._stored.get("dynamic_discharge_floor", False):
            # v1.24.0 — inputs for the sell-and-buy-back credit (see
            # _night_refill_credit): the sell price now, every buy slot, the
            # sustained charge rate for the battery's temperature, and what
            # else draws on the grid limit in each hour.
            refill_inputs = {
                "sell": export_price,
                "wear": float(self._stored.get(
                    "battery_degradation_cost", DEFAULT_BATTERY_DEGRADATION_COST)),
                "rate_kw": self.get_effective_charge_rate(),
                "min_spread": float(self._stored.get(
                    "min_spread_arbitrage",
                    self.config.get("min_spread_arbitrage", DEFAULT_MIN_SPREAD_ARBITRAGE))),
                "grid_max_kw": float(self._stored.get("grid_max_kw", GRID_MAX_KW)),
                # v1.31.2 — house use only; the car is not part of battery buying.
                "ev_kw_by_hour": [0.0] * 24,
                "slots": [
                    (start, float(dur_h), _buy_at(value, start, local_hour))
                    for start, dur_h, local_hour, _m, value in grid_slot_data
                ],
            } if len(grid_slot_data) >= MIN_PRICE_SLOTS_FOR_GRID_CHARGE else None
            dyn_floor = self._compute_dynamic_floor_soc(
                now=now, capacity_kwh=capacity_kwh, efficiency=efficiency,
                solar_slot_data=solar_slot_data_opt,
                grid_charge_kw=self.get_effective_charge_rate(),
                refill=refill_inputs,
            )
            if dyn_floor is not None:
                slider_floor_soc = floor_soc
                # Never below the user's slider — only raise the floor above it.
                floor_soc = max(floor_soc, int(round(dyn_floor)))
                floor_schedule = [
                    (st, en, min(floor_soc, max(slider_floor_soc, int(round(f)))))
                    for st, en, f in self._floor_schedule
                ]
                self._dynamic_floor_soc = float(floor_soc)
            # v0.61.0 — the self-learning margin (_update_discharge_margin) is
            # retired: the reserve now uses a fixed safety factor, so there is no
            # integrator to train. The learner ratcheted on noise and was poisoned
            # by post-restart SoC=0 reads (it pegged the floor at the 85% cap).
        else:
            self._dynamic_floor_soc = None
            # v1.23.2 — the bridge and the peak block are sized only with the
            # dynamic floor on; drop what it sized last so neither buy acts on
            # a stale figure after the switch is turned off.
            self._bridge_reserve_kwh = 0.0
            self._bridge_end = None
            self._bridge_need_slots = []
            self._refill_buy_price = None
            # No night reserve without the dynamic floor: sales need the spread.
            self._floor_grid_credited = True
            self._clear_peak_cover()
        # v0.65.0 — remember the effective export floor for the hardware-min-SoC
        # backstop set in _transition_to(MODE_EXPORTING).
        self._effective_floor_soc = float(floor_soc)

        exportable_kwh = max(0.0, (battery_soc - floor_soc) / 100 * capacity_kwh * efficiency)
        importable_kwh = max(0.0, (max_soc - battery_soc) / 100 * capacity_kwh)

        # Net house need = predicted load minus expected solar (corrected)
        net_house_need_kwh = max(0.0, predicted_house_load_24h - solar_kwh)
        truly_exportable_kwh = max(0.0, exportable_kwh - net_house_need_kwh)

        # Time to charge to target SoC at current learned rate
        if learned_charge_rate > 0:
            time_to_charge_h = importable_kwh / learned_charge_rate
        else:
            time_to_charge_h = 999.0

        # ---- grid headroom (overcurrent protection) ----
        grid_max_kw = float(self._stored.get("grid_max_kw", GRID_MAX_KW))
        # If we're already grid-charging, battery charge power is inside gridPower —
        # subtract it so headroom reflects non-battery load only
        grid_import_kw = max(0.0, grid_power_w / 1000)
        if self._current_mode == MODE_GRID_CHARGING:
            base_grid_kw = max(0.0, grid_import_kw - battery_charge_kw)
        else:
            base_grid_kw = grid_import_kw
        ev_live_kw = max(0.0, float(ev_charge_power_w or 0) / 1000.0)
        non_ev_grid_kw = max(0.0, base_grid_kw - ev_live_kw)
        # The house battery throttles down before the car. While the car is
        # actually drawing, the battery's share of the Net import limit is sized
        # against what the car is ASKING for rather than what it currently draws
        # — when the car starts, or has just been throttled by the grid cap, its
        # live draw is still below its request, and sizing against the live
        # value would let the battery hold its share and leave the car
        # squeezed. Only a car that is drawing, or drew within
        # EV_REQUEST_STALE_SECONDS, is yielded to: that covers a car the grid
        # cap has just paused (it must get its share back to resume), while a
        # car that is plugged in but full still carries a high request in Full
        # mode and, never drawing, would otherwise block battery grid charging
        # for as long as it stays plugged in. A request older than EV_REQUEST_STALE_SECONDS (the
        # controller stopped reaching the cap, e.g. the car disconnected) is
        # ignored.
        ev_requested_fresh = (
            self._ev_requested_ts is not None
            and (now - self._ev_requested_ts).total_seconds() <= EV_REQUEST_STALE_SECONDS
        )
        ev_drew_recently = (
            self._ev_last_draw_ts is not None
            and (now - self._ev_last_draw_ts).total_seconds() <= EV_REQUEST_STALE_SECONDS
        )
        if ev_requested_fresh and (
                ev_live_kw > EV_BATTERY_LOCK_POWER_THRESHOLD_KW or ev_drew_recently):
            ev_grid_claim_kw = max(ev_live_kw, self._ev_requested_kw)
        else:
            ev_grid_claim_kw = ev_live_kw
        grid_headroom_kw = max(
            0.0, grid_max_kw - GRID_SAFETY_MARGIN_KW - non_ev_grid_kw - ev_grid_claim_kw)
        # Cap the charge rate to what the grid can safely supply
        capped_charge_rate_kw = min(learned_charge_rate if learned_charge_rate > 0 else GRID_MAX_KW, grid_headroom_kw)
        self._charge_rate_throttled = (
            learned_charge_rate > 0 and capped_charge_rate_kw < learned_charge_rate - 0.2)
        # v1.15.3 — the planner gets the same net import limit, but without the
        # car's live draw in it. grid_import already includes the car, so
        # capped_charge_rate_kw is net of it — and the planner then subtracts
        # the EV session again per slot (ev_kw in _dp_solve). With the car at
        # 10.4 kW that turned 6.4 kW of real headroom into zero, the planner
        # dropped the charge, and the battery stopped instead of throttling.
        # The live inverter setpoint and the overcurrent gate keep using
        # capped_charge_rate_kw, which is the one that protects the breaker.
        planner_headroom_kw = max(
            0.0, grid_max_kw - GRID_SAFETY_MARGIN_KW - non_ev_grid_kw)
        # v1.24.0 — plan charge windows with the sustained rate the battery
        # has delivered at this temperature (mean of Force Charge samples), not
        # the 90th-percentile peak: a cold battery charges slower, and planning
        # at the peak left too few slots to fill it. The inverter setpoint
        # (capped_charge_rate_kw) still asks for the peak.
        planning_rate_kw = self.get_effective_charge_rate() or learned_charge_rate
        planner_charge_rate_kw = min(
            planning_rate_kw if planning_rate_kw > 0 else GRID_MAX_KW, planner_headroom_kw)

        # ---- spread ----
        # v1.24.0 — the spread the user's Minimum arbitrage spread is compared
        # with, measured as the optimiser measures it (grid_spread_ok): the
        # sell price now minus the cheapest buy price ahead after charging
        # losses (buy / √eff). The old figure also charged the house's grid
        # use until the cheapest slot to the energy sold, divided by the few
        # kWh above the floor, which gave values far outside any real margin.
        charge_eff = efficiency ** 0.5 if efficiency > 0 else 1.0
        grid_arbitrage_spread = export_price - buy_price_min / charge_eff
        min_spread = float(self._stored.get("min_spread_arbitrage", self.config.get("min_spread_arbitrage", DEFAULT_MIN_SPREAD_ARBITRAGE)))
        grid_arbitrage_worthwhile = grid_arbitrage_spread >= min_spread

        # v1.30.2 — energy bought from the grid that is still in the battery.
        # Selling it needs the minimum gain over what it cost, as the setting
        # describes ("before the system charges the battery from the grid to
        # sell it again later"); until now only a sale bought back afterwards
        # was held to it. Grid energy is taken as the first to leave the
        # battery, so the house uses it up before a sale of solar is limited.
        self._track_grid_energy(battery_soc, capacity_kwh, buy_price_next_slot, soc_reliable)
        grid_kwh = float(self._stored.get("grid_kwh", 0.0))
        grid_min_sell = (
            float(self._stored.get("grid_kwh_cost", 0.0)) / charge_eff + min_spread
            if grid_kwh >= MIN_EXPORTABLE_KWH else None
        )

        # ── Day-ahead DP optimizer ───────────────────────────────────────────
        # Refresh when prices are stale (tariff_stale) or on first run.
        # The optimizer produces a 24-h or 48-h plan (charge/export/idle per 15-min
        # slot) that replaces the reactive p25/p75 threshold logic for decisions.
        # v0.45.0 — E1: derive the live EV session demand the DP should treat as
        # near-certain for the next EV_SESSION_DP_HORIZON_H hours. Only forced-
        # draw situations count (fast / pv+battery / EVCC now/minpv, or actively
        # charging) — pure-PV charging is already captured by the solar→EV idle
        # dynamics. Falls back to the learned hourly model when no session.
        ev_session_kw = self._ev_session_demand_kw(
            connected=bool(ev_connected),
            charging_now=bool(ev_charging_now),
            effective_mode=self._ev_effective_mode,
            requested_mode=ev_mode,
            live_kw=max(0.0, float(ev_charge_power_w or 0) / 1000.0),
            max_kw=float(self._stored.get("ev_max_kw", 0.0)),
            drew_recently=ev_drew_recently,
        )
        # v1.22.2 — a PV+battery session is not planned for. The car takes the
        # sun first and the battery only covers the rest, so reserving its
        # draw (or the learned car profile) for the next hours made the sun
        # look spoken for and bought grid power while the battery was still
        # charging from the sun. What the car does take from the battery
        # shows up in the live SoC, which every re-plan starts from.
        ev_pv_battery_session = (
            bool(ev_connected) and self._ev_effective_mode == EV_MODE_PV_BATTERY
        )
        if ev_pv_battery_session:
            ev_session_kw = 0.0

        # v0.47.0 (A) — receding-horizon: re-solve at least every
        # PLAN_REFRESH_SECONDS (plus on restart / tariff refresh) instead of
        # once per day, so the plan picks up tomorrow's day-ahead prices when
        # they publish and tracks the live SoC.
        # v1.22.2 — also re-solve at once when the car's effective mode or plug
        # state changes: in one case a buy planned for a PV+battery session
        # kept running for 10 minutes after the car was switched back to PV.
        ev_plan_key = (self._ev_effective_mode, bool(ev_connected))
        plan_stale = (
            self._last_plan_refresh is None
            or (now - self._last_plan_refresh).total_seconds() >= PLAN_REFRESH_SECONDS
            or ev_plan_key != self._last_plan_ev_key
        )
        # v0.47.7 — only (re)solve when the inputs are actually ready. Right
        # after a restart the price cache and live SoC haven't loaded on the
        # first tick(s); solving then produced a degenerate all-IDLE plan that,
        # being non-empty, got cached for up to PLAN_REFRESH_SECONDS (15 min) —
        # so no charge/export executed for that whole window. Gating on
        # inputs-ready leaves the plan empty (the reactive fallback handles the
        # gap) and retries every tick until prices + SoC are present, then
        # caches the first *real* plan.
        inputs_ready = bool(grid_slot_data_opt) and battery_soc > 0
        if inputs_ready and (tariff_stale or plan_stale or not self._optimizer_plan):
            self._last_plan_refresh = now
            self._last_plan_ev_key = ev_plan_key
            max_export_kw_setting = float(self._stored.get("max_export_kw", DEFAULT_MAX_EXPORT_KW))
            self._optimizer_plan = self._run_optimizer(
                buy_running=self._current_mode == MODE_GRID_CHARGING,
                now=now,
                grid_slot_data=grid_slot_data_opt,
                solar_slot_data=solar_slot_data_opt,
                solar_accuracy_factor=solar_accuracy_factor,
                current_soc=battery_soc,
                capacity_kwh=capacity_kwh,
                floor_soc=float(floor_soc),
                physical_floor_soc=self._physical_floor_soc(),
                # v1.15.2 — the battery-first rule the EV controller enforces:
                # below this SoC it commands 0 A and the battery takes the whole
                # solar surplus. Passed as 0 when the rule is not in force, so
                # the optimiser keeps its previous EV-takes-first dynamics. It
                # only applies in plain PV mode, and only while the car is not
                # already charging — an established session is allowed to
                # continue below the threshold, so the car really does compete
                # for solar in that case.
                # v1.30.2 — same fallback as the EV controller (80 % by default);
                # 0.0 here planned the car taking the sun at every SoC until
                # the slider was first moved.
                ev_priority_soc=(
                    float(self._stored.get(
                        "ev_battery_priority_soc",
                        self.config.get(CONF_EV_BATTERY_PRIORITY_SOC,
                                        DEFAULT_EV_BATTERY_PRIORITY_SOC)))
                    if (self._ev_effective_mode == EV_MODE_PV and ev_session_kw <= 0.0)
                    else 0.0
                ),
                max_soc=float(max_soc),
                efficiency=efficiency,
                charge_rate_kw=planner_charge_rate_kw if planner_charge_rate_kw > 0 else learned_charge_rate,
                grid_headroom_kw=planner_headroom_kw,
                house_load_profile=self.get_house_load_profile(weekend=False),
                house_load_weekend=self.get_house_load_profile(weekend=True),
                # v1.31.2 — battery buying is sized on the house's use only. The
                # car is never part of it: on Full the house battery is locked
                # and the car charges from the grid, the same on the scheduled
                # "on the way" mode, and in the solar modes the car takes what
                # is there. Its learned habits made the plan expect the car to
                # take ~3 kW of midday sun and buy at night what the sun filled.
                ev_charge_hourly=[0.0] * 24,
                ev_max_kw=0.0,
                ev_pv_stop_kw=self._ev_pv_stop_kw(),
                # v1.24.4 — nor a car that is not plugged in: within the
                # session horizon the learned hour-of-day car draw only took
                # sun from the battery for a car that was not there.
                ev_ignore_session=True,
                house_today_factor=self._house_today_factor(),
                solar_sale_needs_spread=self._floor_grid_credited,
                vat_factor=vat_factor,
                tariff_sched=tariff_sched,
                elafgift=elafgift,
                spot_markup=spot_markup,
                export_fee=export_fee,
                feed_in_tariff=feed_in_tariff,
                min_export_price=float(self._stored.get("min_export_price", DEFAULT_MIN_EXPORT_PRICE)),
                min_spread=min_spread,
                max_export_kw=max_export_kw_setting,
                ev_session_kw=0.0,
                ev_session_horizon_h=EV_SESSION_DP_HORIZON_H,
                grid_min_sell=grid_min_sell,
                grid_sell_floor_soc=battery_soc - grid_kwh / capacity_kwh * 100.0
                if capacity_kwh > 0 else 0.0,
                grid_gate_until=self._bridge_end or (now + timedelta(hours=12)),
                floor_schedule=floor_schedule,
            )

        # Translate optimizer plan into flags for the current 15-min slot.
        # The plan now contains one entry per native slot (typically 15 min) so
        # we match on (hour, minute_bucket) to pick the right one.
        now_local = now.astimezone()
        current_minute_bucket = (now_local.minute // 15) * 15
        optimizer_says_export = False
        optimizer_says_charge = False
        for s in self._optimizer_plan:
            slot_h = s.get("hour")
            slot_m = s.get("minute", 0)
            # Bucket the slot minute too in case the slot starts at e.g. :12
            slot_bucket = (slot_m // 15) * 15
            if slot_h == current_local_hour and slot_bucket == current_minute_bucket:
                if s["action"] == "EXPORT":
                    optimizer_says_export = True
                elif s["action"] == "CHARGE":
                    optimizer_says_charge = True
                break
        # Data-sanity guard (v0.59.15): the percentile-based "is now cheap?" test
        # only means something with enough genuine price points AND a real
        # cheap-vs-expensive range. When the price feed fails and degenerates to a
        # slot or two (all reading the same value), a lone price is its own p25 and
        # the reactive fallback below would grid-charge at whatever — possibly
        # expensive — price is loaded. Require real data before any reactive
        # grid-charge; otherwise fall through to self-consumption.
        #
        # v1.15.0 — the range half used to compare against the user's `min_spread`
        # ("Minimum arbitrage spread"). That is a sell-side profitability setting,
        # not a description of feed health, and since `should_grid_charge` requires
        # this flag, any value above the day's total price range disabled BUYING
        # outright — silently, and no matter what the optimiser had planned. A DK1
        # day rarely spans more than ~1.3 DKK/kWh, so a spread set for picky
        # selling stopped every grid charge. The sanity test now uses its own small
        # threshold; `min_spread` still governs the export decisions it was written
        # for (`grid_arbitrage_worthwhile`, and `grid_spread_ok`/`solar_refill_ok`
        # inside the optimiser).
        price_data_sufficient = (
            len(grid_vals) >= MIN_PRICE_SLOTS_FOR_GRID_CHARGE
            and (price_max - price_min) >= MIN_PRICE_RANGE_FOR_GRID_CHARGE
        )
        # v0.59.19 — price-data HEALTH (distinct from "sufficient", which also
        # requires a real spread). Degraded = a feed problem: too few price
        # slots, or the last refresh produced no usable rates. Surfaced as a
        # binary_sensor + notification so a silent feed failure becomes visible
        # instead of quietly driving (or suppressing) trades. A flat-but-complete
        # price day is NOT degraded — it just has no arbitrage.
        price_data_degraded = (
            len(grid_vals) < MIN_PRICE_SLOTS_FOR_GRID_CHARGE
            or not self._last_tariff_fetch_ok
        )
        # Notify on the edge into degraded (mirror of the solar-floor pattern), so
        # a silent feed failure surfaces. Arbitrage is paused on degraded data
        # (the grid-charge and export guards both require sufficient data), so the
        # system safely runs self-consumption meanwhile.
        if price_data_degraded and not self._prev_price_degraded:
            _LOGGER.warning(
                "Price data degraded (%d slots) — arbitrage paused, running "
                "self-consumption until the price feed recovers", len(grid_vals),
            )
            if self._stored.get("notifications_enabled", False):
                await self._send_mobile_notification(
                    self._msg("⚠️ Solar AI: Price data unavailable",
                              "⚠️ Solar AI: Prisdata utilgængelig"),
                    self._msg(
                        f"Only {len(grid_vals)} price slot(s) — arbitrage paused, "
                        f"running on self-consumption until the feed recovers.",
                        f"Kun {len(grid_vals)} prisslot(s) — arbitrage sat på pause, "
                        f"kører på selvforbrug indtil prisfeedet er tilbage.",
                    ),
                )
        self._prev_price_degraded = price_data_degraded
        # Fall back to reactive thresholds when no plan is available
        if not self._optimizer_plan:
            battery_export_at_peak = price_p75 > 0 and export_price >= price_p75
            optimizer_says_export = battery_export_at_peak and grid_arbitrage_worthwhile
            optimizer_says_charge = (
                price_data_sufficient and buy_price_next_slot <= buy_price_p25
            )

        # ---- decision logic ----
        should_export = (
            optimizer_says_export
            # v0.59.19 — sell-side data-sanity guard (mirrors the grid-charge
            # guard): never sell the battery on degenerate/thin price data, where
            # the "is this a peak?" percentile test is meaningless. Only export
            # when the price set is real (enough slots + a genuine spread).
            and price_data_sufficient
            # v0.65.0 — gate on energy ABOVE THE FLOOR (exportable_kwh), not
            # truly_exportable_kwh. The dynamic floor already reserves the
            # overnight house need; truly_exportable_kwh subtracted the 24 h net
            # house need a SECOND time, which in low-solar/winter could fall to 0
            # and veto a sell even when the (economically-correct) DP plan said
            # export. The floor + the DP own the reservation; energy above the
            # floor is genuinely sellable.
            # v1.24.0 — a sale that has started runs to the floor. Stopping once
            # less than MIN_EXPORTABLE_KWH was left above it kept that much
            # unsold every time (sales ended at 90 % against an 85 % floor).
            and (exportable_kwh >= MIN_EXPORTABLE_KWH
                 or (self._current_mode == MODE_EXPORTING and exportable_kwh > 0.0))
            and battery_soc > floor_soc
            # Don't fight EVCC: if EV is fast/minpv-charging, hold the battery for it
            and not ev_charging_now
            # Don't override EVCC if it has explicitly taken control of battery mode
            and not evcc_managing_battery
        )

        # Net solar available for battery after house consumption (solar goes to house first)
        # Uses full 24h accuracy-corrected forecast minus predicted house load
        net_solar_for_battery = max(0.0, solar_kwh - predicted_house_load_24h)
        solar_will_fill = net_solar_for_battery >= importable_kwh
        # v1.31.2 — MIN_GRID_CHARGE_KWH is the room a buy needs to start, not
        # to keep going. Every buy path stopped as soon as the room fell below
        # it (a few percent below full); the house then took 1 % and the buy
        # started again: two-minute buys of 1 % every 20 minutes. A started
        # buy now runs until its reason ends or the battery is full.
        buy_running = self._current_mode == MODE_GRID_CHARGING
        room_to_buy = importable_kwh >= MIN_GRID_CHARGE_KWH or buy_running
        should_grid_charge = (
            not should_export
            and bool(grid_vals)
            # v0.59.15 — never grid-charge on degenerate/thin price data, whatever
            # path set `optimizer_says_charge`. This is the defence that would
            # have prevented buying during a feed failure.
            and price_data_sufficient
            and optimizer_says_charge
            and room_to_buy
            # v0.66.0 — the day-ahead DP plan already models solar and the EV
            # session, so when a plan is driving this charge don't re-veto it with
            # the reactive heuristics (solar_will_fill / ev_likely_charging) —
            # they could override an economically-optimal planned charge. They
            # still apply in the reactive fallback (no plan).
            and (bool(self._optimizer_plan) or not solar_will_fill)
            and battery_soc < max_soc
            # Same EVCC respect: don't grid-charge if EVCC is managing battery
            and not evcc_managing_battery
            # v1.31.2 — the car's habits no longer veto a battery buy.
            # Grid overcurrent protection: only charge if there is useful headroom
            and capped_charge_rate_kw >= GRID_MIN_CHARGE_KW
        )

        # ── Export price floor ───────────────────────────────────────────────
        # Never export below the user-configured minimum price floor.
        # Default is 0.0 — blocks only when price is actually negative.
        # Users can raise this to avoid selling at prices they consider too low.
        min_export_price = float(self._stored.get("min_export_price", DEFAULT_MIN_EXPORT_PRICE))
        if export_price_raw <= min_export_price:
            should_export = False

        # ── Blocked sell hours (v0.66.0) ─────────────────────────────────────
        # A user veto on specific hours-of-day, set as a comma-separated list in
        # the "Blocked sell hours" text field (e.g. "20,21"). Never sells the
        # battery in a blocked hour, regardless of price or plan. Self-consumption
        # and solar export are unaffected — only the battery export is held.
        if should_export and current_local_hour in self._blocked_sell_hours():
            should_export = False
            self._mode_reason = f"Sell blocked for hour {current_local_hour:02d}h (user)"

        # ── Solar-surplus battery-hold guard (v1.10.7) ───────────────────────
        # The user's principle: "if there's solar to sell, don't also drain the
        # battery to sell at the same price." When real PV surplus (PV above the
        # whole-house load, incl. any EV) is already flowing to grid AND the
        # battery still has room, a battery export just adds a wear cycle to
        # capture a price the surplus solar already captures — the battery's
        # energy is worth more held (evening self-consumption / a higher slot).
        # Carve-out: at a genuine day-peak (export_price >= p75) the sell stands
        # — that's the moment to empty the battery. This complements the DP-side
        # fix that keeps such trades out of the plan; the reactive path already
        # requires a peak, so this only bites a plan that scheduled a sub-peak
        # export while solar was covering. When solar isn't covering (no surplus)
        # or the battery is full (must make room), the export is unaffected.
        # v1.24.4 — in EVCC live-data mode homePower leaves out EVCC's own
        # loadpoints, so a car taking the sun is subtracted here too; it used
        # to read as surplus going to export.
        evcc_car_w = (
            float(evcc_charge_w or 0)
            if self._setting(CONF_LIVE_DATA_SOURCE, DEFAULT_LIVE_DATA_SOURCE) == LIVE_SOURCE_EVCC
            else 0.0
        )
        solar_surplus_kw = max(0.0, (pv_power_w - home_power_w - evcc_car_w) / 1000.0)
        at_day_peak = price_p75 > 0 and export_price >= price_p75
        if (
            should_export
            and solar_surplus_kw >= SOLAR_SURPLUS_HOLD_KW
            and battery_soc < max_soc - 1
            and not at_day_peak
        ):
            should_export = False
            self._mode_reason = (
                f"Battery hold: {solar_surplus_kw:.1f} kW solar surplus already "
                f"exportable, battery has room ({battery_soc:.0f}%<{max_soc}%), "
                f"sell {export_price:.2f} below peak ref {price_p75:.2f}"
            )
        # v1.30.2 — grid-bought energy above the floor sells only at the
        # minimum gain over what it cost (see grid_min_sell above).
        # v1.30.3 — the minimum gain is also the lowest price battery energy
        # sells at, whatever refills it: the sun refills for free, so a sale
        # of spare solar gains its sell price. Since v1.24.0 spare solar in
        # the battery sold at any price above the minimum export price (it sold
        # below the setting). Solar exported because the
        # battery is full is not a battery sale and is unaffected.
        if should_export and export_price < min_spread:
            should_export = False
            self._mode_reason = self._msg(
                f"No sale: {export_price:.2f} {self._currency}/kWh is below the minimum gain "
                f"{min_spread:.2f}",
                f"Intet salg: {export_price:.2f} {self._currency}/kWh er under minimum gevinst "
                f"{min_spread:.2f}",
            )
        if should_export and grid_min_sell is not None and export_price < grid_min_sell:
            should_export = False
            self._mode_reason = self._msg(
                f"Holding: {grid_kwh:.1f} kWh in the battery was bought from the grid; "
                f"selling it needs {grid_min_sell:.2f} {self._currency}/kWh, the price is {export_price:.2f}",
                f"Holder: {grid_kwh:.1f} kWh i batteriet er købt fra nettet; "
                f"salg kræver {grid_min_sell:.2f} {self._currency}/kWh, prisen er {export_price:.2f}",
            )

        # If grid is paying US to buy electricity (buy price ≤ 0), always charge if there's
        # room — this overrides the spread threshold and even the EV schedule check.
        # v0.59.15 — only when the price data is real: a failed feed leaves
        # `buy_price_next_slot` at the degenerate 0.0 default, which would
        # otherwise look like a free hour and force a grid-charge.
        if (
            price_data_sufficient
            and buy_price_next_slot <= 0.0
            and not should_export
            and room_to_buy
            and battery_soc < max_soc
            and not evcc_managing_battery
            and capped_charge_rate_kw >= GRID_MIN_CHARGE_KW
        ):
            should_grid_charge = True

        # ── Overnight bridge buy (v1.17.0) ───────────────────────────────────
        # The dynamic floor sizes the energy the house needs to reach the next
        # solar refill, but it only gates SELLING. When the battery simply does
        # not hold that much, nothing buys the difference: it runs to the
        # hardware floor before sunrise and the house then imports the same
        # energy at the morning price. Observed twice: the battery reached the
        # hardware floor about two hours before sunrise with the night's cheapest
        # slot unused, and the morning then imported at the day's high prices.
        # The optimiser's own plan does not close this: one CHARGE slot adds a
        # full quarter-hour at the charge rate, far more than the gap, and the
        # surplus is worthless on a day the sun refills the battery anyway — so
        # the trade prices out even though the gap itself is worth covering.
        #
        # The rule buys that shortfall, and only it: the cheapest slot before
        # the bridge ends (within BRIDGE_PRICE_TOLERANCE of it, so a flat night
        # does not wait for a minimum it never beats), and only when the sun
        # will not cover the gap first.
        #
        # v1.17.1 — the sun test runs over the window that decides it: from now
        # until the bridge starts, which is the next chance to fill from sun
        # rather than from the grid. It used to be `solar_will_fill`, a
        # comparison of 24 h solar minus 24 h house load against the room in
        # the battery. That double-counted the coming night — the load the
        # battery is being filled FOR was subtracted from the sun that would
        # fill it — so on a clear day it could come out false by a few percent
        # and buy at midday with a full afternoon of sun still to come.
        bridge_buy_active = False
        bridge_shortfall_kwh = 0.0
        # v1.24.0 — battery energy a buy adds per hour, for sizing buy windows:
        # the sustained charge rate at the battery's temperature, within the
        # grid import limit.
        window_kwh_per_h = min(
            self.get_effective_charge_rate() or learned_charge_rate,
            planner_headroom_kw,
        ) * efficiency ** 0.5
        # v1.31.3 — the part of the shortfall worth buying at the window's
        # cheapest price, for the plan display below.
        bridge_plan_kwh = 0.0
        if (self._bridge_reserve_kwh > 0 and self._bridge_end is not None
                and now < self._bridge_end and grid_slot_data):
            # v1.24.4 — battery-side kWh, as the reserve is (it already
            # divides the house need by the discharge leg). Multiplying by
            # √eff here as well counted that loss twice and over-bought.
            usable_kwh = max(
                0.0,
                (battery_soc - self._physical_floor_soc()) / 100.0 * capacity_kwh,
            )
            # v1.31.3 — only the hours that cost more than buying now after
            # losses and wear (see _bridge_worth_buying_kwh). The whole
            # shortfall was bought before, and the reserve runs until the sun
            # covers the house, which in winter can be the next evening. It then
            # counted the night's own hours and the midday, priced about the
            # same as the buy.
            bridge_prices = [
                (start, start + timedelta(hours=float(dur_h)), _buy(value, start, local_hour))
                for start, dur_h, local_hour, _local_minute, value in grid_slot_data
            ]
            degradation = float(self._stored.get(
                "battery_degradation_cost", DEFAULT_BATTERY_DEGRADATION_COST))
            bridge_shortfall_kwh = self._bridge_worth_buying_kwh(
                now, usable_kwh, buy_price_next_slot, bridge_prices, efficiency, degradation)
            window_prices = [p for st, en, p in bridge_prices
                             if en > now and st < self._bridge_end]
            bridge_plan_kwh = self._bridge_worth_buying_kwh(
                now, usable_kwh,
                min(window_prices) if window_prices else buy_price_next_slot,
                bridge_prices, efficiency, degradation)
        # v1.24.3 — the sun only has to fill the room left in the battery. A
        # night need larger than that room cannot be stored now from either
        # source, so comparing the solar surplus with the whole shortfall
        # bought at midday what the afternoon sun would have filled anyway.
        bridge_room_kwh = max(0.0, (max_soc - battery_soc) / 100.0 * capacity_kwh)
        bridge_sun_short = (
            self._bridge_solar_surplus_kwh * (efficiency ** 0.5)
            < min(bridge_shortfall_kwh, bridge_room_kwh)
        )
        # v1.31.3 — the v1.24.0 fill-up is gone. At a price in the day's
        # cheapest quarter with less sun than house need in the 24 h forecast
        # it filled the battery to the top whatever the shortfall. That holds
        # nearly every day from October to February, so every night bought
        # to 100 % and left no room for the next day's sun.
        bridge_wait = self._bridge_waits_for_prices(
            now, grid_slot_data, battery_soc, capacity_kwh, efficiency)
        if (
            bridge_shortfall_kwh > 0.0 and bridge_sun_short
            and not bridge_wait
            and bool(grid_slot_data)
            and price_data_sufficient
            and not should_export
            and room_to_buy
            and battery_soc < max_soc
            and not evcc_managing_battery
            and capped_charge_rate_kw >= GRID_MIN_CHARGE_KW
        ):
            # v1.24.0 — the window holds as many of the cheapest slots before
            # the bridge ends as the shortfall needs at the sustained charge
            # rate for the battery's temperature.
            bridge_slots = [
                (start, float(dur_h), _buy(value, start, local_hour))
                for start, dur_h, local_hour, _local_minute, value in grid_slot_data
                if start < self._bridge_end
            ]
            bridge_limit = self._buy_window_limit(
                bridge_slots, bridge_shortfall_kwh, window_kwh_per_h)
            # Prices can be negative: no "> 0" guard on the limit.
            at_cheapest = bridge_limit is not None and buy_price_next_slot <= bridge_limit
            if self._shortfall_buy_wanted(
                self._bridge_buy_until, now, bridge_shortfall_kwh, at_cheapest,
            ):
                should_grid_charge = True
                bridge_buy_active = True
        if bridge_buy_active:
            self._bridge_buy_until = self._bridge_end
        elif bridge_shortfall_kwh <= 0.0:
            self._bridge_buy_until = None

        # v1.23.2 — peak cover. The night bridge buys at the cheapest price
        # before the morning, which can come after the 17-21 h peak. Before the
        # peak the battery should hold the block's forecast load plus a learned
        # cover for a heavy evening; if it will not, buy the difference at the
        # cheapest price before the block, provided the block's own average
        # price still beats it after battery losses and wear
        # (_peak_cover_price_ok). Only when nothing else is charging already.
        peak_buy_active = False
        peak_shortfall_kwh = 0.0
        if self._peak_start is not None and now < self._peak_start:
            # v1.24.4 — battery-side kWh, like the need and the slot deltas.
            phys_floor = self._physical_floor_soc()
            peak_shortfall_kwh = self._peak_shortfall_kwh(
                max(0.0, (battery_soc - phys_floor) / 100.0 * capacity_kwh),
                max(0.0, (max_soc - phys_floor) / 100.0 * capacity_kwh),
            )
        # v1.31.3 — not before the sun is done, when waiting is cheaper.
        peak_sun_wait = False
        if peak_shortfall_kwh > 0.0 and grid_slot_data and self._peak_sun_end is not None:
            phys_floor = self._physical_floor_soc()
            peak_sun_wait = self._peak_wait_for_sun(
                now, peak_shortfall_kwh,
                max(0.0, (battery_soc - phys_floor) / 100.0 * capacity_kwh),
                max(0.0, (max_soc - phys_floor) / 100.0 * capacity_kwh),
                buy_price_next_slot, window_kwh_per_h,
                [(start, float(dur_h), _buy(value, start, local_hour))
                 for start, dur_h, local_hour, _local_minute, value in grid_slot_data
                 if self._peak_sun_end <= start < self._peak_start],
                [value - export_fee - feed_in_tariff
                 for start, _dur_h, _local_hour, _local_minute, value in grid_slot_data
                 if any(a <= start < b for a, b in self._peak_sun_slots)],
            )
        if (
            peak_shortfall_kwh > 0.0
            and not peak_sun_wait
            and not should_grid_charge
            and bool(grid_slot_data)
            and price_data_sufficient
            and not should_export
            and room_to_buy
            and battery_soc < max_soc
            and not evcc_managing_battery
            and capped_charge_rate_kw >= GRID_MIN_CHARGE_KW
        ):
            before = [
                (start, float(dur_h), _buy(value, start, local_hour))
                for start, dur_h, local_hour, _local_minute, value in grid_slot_data
                if start < self._peak_start
            ]
            during = [
                _buy(value, start, local_hour)
                for start, _dur_h, local_hour, _local_minute, value in grid_slot_data
                if self._peak_start <= start < self._peak_end
            ]
            price_ok = self._peak_cover_price_ok(
                buy_price_next_slot,
                self._buy_window_limit(before, peak_shortfall_kwh, window_kwh_per_h),
                during, efficiency,
                float(self._stored.get(
                    "battery_degradation_cost", DEFAULT_BATTERY_DEGRADATION_COST)),
            )
            if self._shortfall_buy_wanted(
                self._peak_buy_until, now, peak_shortfall_kwh, price_ok,
            ):
                should_grid_charge = True
                peak_buy_active = True
        if peak_buy_active:
            self._peak_buy_until = self._peak_start
        elif peak_shortfall_kwh <= 0.0:
            self._peak_buy_until = None

        # v1.23.2 — the slots the night bridge and the peak cover expect to buy
        # in, for the plan display only. Both decide slot by slot, so without
        # this the plan showed no buy while one was due. Each takes its
        # qualifying slots in time order until the shortfall is covered at the
        # learned sustained charge rate.
        expected_buys: set[datetime] = set()
        if grid_slot_data and price_data_sufficient and not evcc_managing_battery:
            priced = [
                (start, float(dur_h), _buy(value, start, local_hour))
                for start, dur_h, local_hour, _local_minute, value in grid_slot_data
                if start + timedelta(hours=float(dur_h)) > now
            ]
            per_h = window_kwh_per_h
            bridge_due = (
                bridge_plan_kwh >= MIN_GRID_CHARGE_KWH
                or (bridge_plan_kwh > 0.0 and self._bridge_buy_until is not None
                    and now < self._bridge_buy_until)
            )
            if (bridge_due and self._bridge_end is not None and bridge_sun_short
                    and not bridge_wait):
                window = [p for p in priced if p[0] < self._bridge_end]
                if window:
                    limit = self._buy_window_limit(window, bridge_plan_kwh, per_h)
                    expected_buys.update(self._expected_buy_slots(
                        [p for p in window if limit is not None and p[2] <= limit],
                        bridge_plan_kwh, per_h))
            peak_due = (
                peak_shortfall_kwh >= MIN_GRID_CHARGE_KWH
                or (peak_shortfall_kwh > 0.0 and self._peak_buy_until is not None
                    and now < self._peak_buy_until)
            )
            if peak_due and self._peak_start is not None:
                before = [p for p in priced if p[0] < self._peak_start]
                # v1.31.3 — after the sun while peak cover waits for it
                # (_peak_wait_for_sun), as the buy itself does.
                if peak_sun_wait:
                    before = [p for p in before if p[0] >= self._peak_sun_end] or before
                during = [p[2] for p in priced if self._peak_start <= p[0] < self._peak_end]
                degradation = float(self._stored.get(
                    "battery_degradation_cost", DEFAULT_BATTERY_DEGRADATION_COST))
                limit = self._buy_window_limit(before, peak_shortfall_kwh, per_h)
                expected_buys.update(self._expected_buy_slots(
                    [p for p in before if self._peak_cover_price_ok(
                        p[2], limit, during, efficiency, degradation)],
                    peak_shortfall_kwh, per_h))

        # ── Price chart data ──────────────────────────────────────────────────
        # When price_resolution_15min is enabled: emit every native slot (15-min or
        # whatever the DSO provides via EVCC).  Otherwise deduplicate to one row per
        # hour (backward-compatible Lovelace behaviour).
        price_resolution_15min = self._stored.get("price_resolution_15min", False)
        price_chart_slots: list[dict] = []
        if price_resolution_15min:
            for slot_start, dur_h, h, m, spot in grid_slot_data:
                buy_slot = round(_buy_at(spot, slot_start, h), 3)
                # v0.59.11 — do NOT clamp at 0: show the true (possibly negative)
                # sell price so the matrix/chart reflect pay-to-export hours.
                sell_slot = round(spot - export_fee - feed_in_tariff, 3)
                price_chart_slots.append({"h": h, "m": m, "buy": buy_slot, "sell": sell_slot})
        else:
            seen_ch: set[int] = set()
            for slot_start, dur_h, h, m, spot in grid_slot_data:
                if h not in seen_ch:
                    seen_ch.add(h)
                    buy_slot = round(_buy_at(spot, slot_start, h), 3)
                    # v0.59.11 — do NOT clamp at 0: show the true (possibly negative)
                    # sell price so the matrix/chart reflect pay-to-export hours.
                    sell_slot = round(spot - export_fee - feed_in_tariff, 3)
                    price_chart_slots.append({"h": h, "m": 0, "buy": buy_slot, "sell": sell_slot})

        # v0.48.1 — hourly, timestamped buy/sell price forecast over the FULL
        # horizon (today + tomorrow once day-ahead publishes ~13:00), for the
        # "price matrix" card. 15-min slots are averaged into their hour.
        hourly_acc: dict = {}
        for slot_start, dur_h, h, m, spot in grid_slot_data_opt:
            buy = _buy_at(spot, slot_start, h)
            # v0.59.11 — unclamped so the price matrix shows negative sell prices.
            sell = spot - export_fee - feed_in_tariff
            key = slot_start.replace(minute=0, second=0, microsecond=0).isoformat()
            hourly_acc.setdefault(key, []).append((buy, sell))
        buy_price_forecast = [
            {
                "iso": k,
                "buy": round(sum(b for b, _ in v) / len(v), 3),
                "sell": round(sum(s for _, s in v) / len(v), 3),
            }
            for k, v in sorted(hourly_acc.items())
        ]

        # ── Solar forecast chart data (v0.28.2, 48 h) ───────────────────────
        # One entry per native forecast slot (hourly for Solcast, 15-min for
        # some Forecast.Solar setups). Each entry carries:
        #   start    — ISO timestamp of the slot start (with tz offset)
        #   raw_kw   — pure forecast source value (Solcast / Forecast.Solar)
        #   adj_kw   — same value scaled by the per-hour accuracy factor
        #              learned by the integration ("solcelleprognose"),
        #              i.e. what the DP optimizer actually plans against
        # The dashboard ApexCharts card on the EV/OCPP tab reads this via
        # data_generator to draw a two-series 48-h forecast (raw + adjusted).
        try:
            solar_hourly_acc_local = self.get_solar_hourly_accuracy_profile()
        except Exception:  # noqa: BLE001
            solar_hourly_acc_local = [1.0] * 24

        def _solar_adj_factor(slot_start_dt) -> float:
            try:
                h_local = slot_start_dt.astimezone().hour
                if 0 <= h_local < 24:
                    base = max(0.0, float(solar_hourly_acc_local[h_local]))
                    # v0.28.6: layer short-term residual onto the chart's
                    # adjusted curve, with linear decay so the user can SEE
                    # the immediate correction on the Solcelleprognose plot
                    try:
                        hours_ahead = max(0.0, (slot_start_dt - now).total_seconds() / 3600.0)
                        return base * self.get_short_term_solar_factor(hours_ahead)
                    except Exception:  # noqa: BLE001
                        return base
            except Exception:  # noqa: BLE001
                pass
            return 1.0

        solar_chart_slots: list[dict] = []
        # Daily kWh totals (v0.28.3) — split by local calendar date so the
        # dashboard can show "today remaining" vs "tomorrow expected".
        # Uses the slot's native duration so this works for both 30-min and
        # hourly forecast sources.
        local_today = now.astimezone().date()
        solar_today_remaining_raw_kwh = 0.0
        solar_today_remaining_adj_kwh = 0.0
        solar_tomorrow_raw_kwh = 0.0
        solar_tomorrow_adj_kwh = 0.0
        for slot_start, dur_h, h, m, watts in solar_slot_data_opt:
            raw_kw = round(float(watts) / 1000.0, 3)
            factor = _solar_adj_factor(slot_start)
            adj_kw = round(raw_kw * factor, 3)
            try:
                start_iso = slot_start.isoformat()
            except Exception:  # noqa: BLE001
                start_iso = str(slot_start)
            solar_chart_slots.append({
                "start": start_iso,
                "raw_kw": raw_kw,
                "adj_kw": adj_kw,
                "factor": round(factor, 3),
            })
            # Accumulate daily totals
            try:
                slot_local_date = slot_start.astimezone().date()
                dur_h_f = float(dur_h)
            except Exception:  # noqa: BLE001
                continue
            if slot_local_date == local_today:
                solar_today_remaining_raw_kwh += raw_kw * dur_h_f
                solar_today_remaining_adj_kwh += adj_kw * dur_h_f
            elif (slot_local_date - local_today).days == 1:
                solar_tomorrow_raw_kwh += raw_kw * dur_h_f
                solar_tomorrow_adj_kwh += adj_kw * dur_h_f

        # ── Tonight's plan (from DP optimizer) ───────────────────────────────
        # v1.23.2 — shown with the night bridge and peak-cover buys expected
        # above. Display only: the optimizer plan itself stays unchanged, since
        # the dynamic floor credits its CHARGE slots against the night reserve.
        plan_entries = list(self._optimizer_plan or []) + [
            {"action": "CHARGE", "iso": st.isoformat(), "hour": st.astimezone().hour}
            for st in sorted(expected_buys)
        ]
        # Prefer the optimizer plan; fall back to simple greedy if unavailable.
        if self._optimizer_plan:
            charge_hours = sorted({s["hour"] for s in plan_entries if s["action"] == "CHARGE"})
            export_hours = sorted({s["hour"] for s in plan_entries if s["action"] == "EXPORT"})

            # v0.47.2 — date-aware plan string: group the hours by day and tag
            # today / tomorrow, so e.g. tomorrow's 10h is not confused with a
            # (past) 10h today. Hours collapse to whole-hour labels for brevity.
            today_local = now.astimezone().date()

            def _fmt_plan(action: str) -> str:
                # v1.23.2 — today and tomorrow are always listed, "none" when
                # nothing is planned that day, so an empty day reads as a
                # result rather than a missing one. Later days only when used.
                by_day = _plan_run_starts(plan_entries, action)
                none_label = self._msg("none", "ingen")
                tomorrow_local = today_local + timedelta(days=1)
                parts = [
                    f"{self._msg('today', 'i dag')} {', '.join(by_day.get(today_local, [])) or none_label}",
                    f"{self._msg('tomorrow', 'i morgen')} {', '.join(by_day.get(tomorrow_local, [])) or none_label}",
                ]
                for d in sorted(d for d in by_day if d > tomorrow_local):
                    parts.append(f"{d.strftime('%a')} {', '.join(by_day[d])}")
                return "  |  ".join(parts)

            plan_text = (
                f"{self._msg('Charge', 'Køb')}: {_fmt_plan('CHARGE')}"
                f"  ·  {self._msg('Export', 'Salg')}: {_fmt_plan('EXPORT')}"
            )
        elif price_chart_slots:
            # Fallback: simple greedy sort (used before first optimizer run)
            sorted_by_buy = sorted(price_chart_slots, key=lambda s: s["buy"])
            seen_buy: set[int] = set()
            charge_hours = []
            for s in sorted_by_buy:
                if s["h"] not in seen_buy:
                    seen_buy.add(s["h"])
                    charge_hours.append(s["h"])
                if len(charge_hours) >= 3:
                    break
            charge_hours.sort()

            sorted_by_sell = sorted(price_chart_slots, key=lambda s: -s["sell"])
            seen_sell: set[int] = set()
            export_hours = []
            for s in sorted_by_sell:
                if s["sell"] <= min_export_price:
                    continue
                if s["h"] not in seen_sell:
                    seen_sell.add(s["h"])
                    export_hours.append(s["h"])
                if len(export_hours) >= 3:
                    break
            export_hours.sort()

            charge_str = ", ".join(f"{h:02d}h" for h in charge_hours) if charge_hours else "none"
            export_str = ", ".join(f"{h:02d}h" for h in export_hours) if export_hours else "none"
            plan_text = f"Charge: {charge_str}  ·  Export: {export_str}"
        else:
            charge_hours = export_hours = []
            plan_text = "No price data"

        # v0.59.3 — day-split plan hours for the dashboard, so tomorrow's actions
        # aren't drawn on today's grid (the flat charge/export hours are just
        # hour-of-day and can't tell today from tomorrow). Default: treat the
        # flat hours as today; override with date-aware splits when the optimizer
        # produced an iso-stamped plan.
        charge_hours_today = list(charge_hours)
        charge_hours_tomorrow: list = []
        export_hours_today = list(export_hours)
        export_hours_tomorrow: list = []
        if self._optimizer_plan:
            _plan_today = now.astimezone().date()

            def _split_day(action: str, delta: int) -> list:
                out: set = set()
                for s in plan_entries:
                    if s["action"] != action:
                        continue
                    try:
                        d = datetime.fromisoformat(s["iso"]).astimezone().date()
                    except Exception:  # noqa: BLE001
                        d = _plan_today
                    if (d - _plan_today).days == delta:
                        out.add(s["hour"])
                return sorted(out)

            charge_hours_today = _split_day("CHARGE", 0)
            charge_hours_tomorrow = _split_day("CHARGE", 1)
            export_hours_today = _split_day("EXPORT", 0)
            export_hours_tomorrow = _split_day("EXPORT", 1)

        # ---- execute action (skipped when disabled — data still reported) ----
        # v0.61.0 — also skip execution on an unreliable SoC read (hold current
        # state) so a phantom 0 can't trigger a spurious grid-charge/export.
        prev_mode = self._current_mode
        if self._enabled and soc_reliable:
            new_mode, reason = await self._execute_decision(
                should_export, should_grid_charge, export_price,
                grid_arbitrage_spread, buy_price_next_slot, buy_price_p25, price_p75,
                truly_exportable_kwh, importable_kwh, solar_will_fill,
                ev_charging_now, ev_likely_charging, ev_block_prob,
                evcc_battery_mode, evcc_managing_battery,
                capped_charge_rate_kw,
                bridge_shortfall_kwh if bridge_buy_active else 0.0,
                peak_shortfall_kwh if peak_buy_active else 0.0,
                sale_buyback=self._refill_buy_price,
                sale_margin=(
                    export_price * efficiency ** 0.5
                    - self._refill_buy_price / efficiency ** 0.5
                    - float(self._stored.get(
                        "battery_degradation_cost", DEFAULT_BATTERY_DEGRADATION_COST))
                ) if self._refill_buy_price is not None and efficiency > 0 else None,
                above_floor_kwh=exportable_kwh,
            )
            # ---- action log: detect export/charge session transitions ----
            # v0.75.8 — deliberately scoped inside this branch, not evaluated
            # unconditionally below. self._current_mode only ever changes
            # inside _execute_decision (via _transition_to), which this branch
            # is the sole caller of. Previously this ran every tick regardless,
            # comparing prev_mode against the LOCAL new_mode — which the `else`
            # branch below force-sets to MODE_DISABLED on a single transient
            # SoC-unreliable tick even though self._current_mode (and the
            # actual inverter state) never changed. That closed an open
            # export/charge session on the spot-glitch tick, and then failed
            # to reopen it once SoC recovered (prev_mode, still the untouched
            # self._current_mode, already matched the freshly recomputed
            # new_mode) — silently truncating revenue tracking for the rest
            # of a real, still-running session.
            if new_mode != prev_mode:
                if prev_mode in (MODE_EXPORTING, MODE_GRID_CHARGING):
                    await self._close_action_session(now, battery_soc, capacity_kwh)
                if new_mode == MODE_EXPORTING:
                    await self._open_action_session(now, "export", battery_soc, export_price)
                elif new_mode == MODE_GRID_CHARGING:
                    current_buy_price = round(
                        _buy_at(spot_ex_vat, now, current_local_hour), 4)
                    await self._open_action_session(now, "charge", battery_soc, current_buy_price)
        else:
            new_mode = MODE_DISABLED
            if self._enabled and not soc_reliable:
                reason = "Holding — battery SoC unavailable (waiting for a valid reading)"
            elif ev_charging_now:
                reason = "Disabled — EV actively charging"
            elif should_export:
                reason = "Disabled — would export if enabled"
            elif should_grid_charge:
                reason = "Disabled — would grid charge if enabled"
            elif ev_likely_charging:
                reason = f"Disabled — EV typically charges now ({ev_block_prob:.0%} learned)"
            else:
                reason = "Disabled — monitoring only"

        # ---- export limit (every tick — enforces solar floor even when disabled) ----
        await self._maintain_export_limit(export_price_raw, min_export_price, new_mode)
        # ---- grid-charge power (every tick — re-cap to LIVE headroom) ----
        # v0.65.0 — the charge power was only set on the transition into
        # GRID_CHARGING; if house load rose mid-charge the total grid draw could
        # exceed the breaker. Re-cap to current headroom each cycle.
        if self._enabled and soc_reliable:
            await self._maintain_charge_power(capped_charge_rate_kw, new_mode)
            # v1.37.0 — a grid charge that does not reach the battery
            await self._guard_grid_charge(
                new_mode, battery_charge_kw, battery_soc, max_soc,
                capped_charge_rate_kw, datetime.now(timezone.utc))
            # ---- export-floor hardware backstop (every tick — track a moving floor) ----
            # v0.75.6 — was previously only set once, at the transition into
            # EXPORTING. self._effective_floor_soc is recomputed every tick
            # regardless of mode (it can genuinely move mid-session as the DP
            # plan re-solves and the forecast/bridge shifts), so a session that
            # runs long enough could be left with a stale, too-low hardware
            # stop-point exactly during the stalled-tick scenario this backstop
            # exists to protect against. _apply_export_floor_min_soc() already
            # only ever raises (never lowers) and reads the live register value
            # each call, so re-asserting it every tick is a no-op unless the
            # floor has genuinely risen since the last write.
            if new_mode == MODE_EXPORTING:
                await self._apply_export_floor_min_soc(self._effective_floor_soc)
                await self._discharge_remote_tick()
        elif self._discharge_remote_since is not None and self._current_mode == MODE_EXPORTING:
            # v1.38.0 — refreshed on every tick, as for a grid charge below.
            await self._discharge_remote_tick()
        elif self._charge_takeover_since is not None and self._current_mode == MODE_GRID_CHARGING:
            # v1.37.0 — Solar AI's own remote control must be refreshed on every
            # tick, or the inverter's timeout returns it to Self Use: also for a
            # grid charge forced by the service while Solar AI is off, and on
            # ticks with an unreliable SoC (the last setpoint is kept then).
            try:
                await self._charge_takeover_refresh(
                    self._charge_setpoint_kw(capped_charge_rate_kw, battery_soc,
                                             self._effective_max_soc(max_soc))
                    if soc_reliable else self._charge_takeover_setpoint_kw)
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning("Grid charge: remote-control refresh failed: %s", err)

        # ---- PV-curtailment flag (v0.36.2) — read inverter reg 49251 every tick ----
        # The EV controller consumes this cached value to decide whether to
        # launch a curtailment probe. A failed read leaves the prior value
        # in place (sticky), which is the safe default — a transient modbus
        # blip should not toggle the probe state.
        flag = await self._read_pv_power_limited_flag(
            self.config.get("foxess_inverter_id", "")
        )
        if flag is not None:
            self._pv_power_limited_flag = flag

        # ---- v0.39.0 Auto-Full on negative buy price ----
        # When the opt-in switch is on and buy_price ≤ 0 for ≥
        # AUTO_FULL_DEBOUNCE_SECONDS AND the EV is plugged in AND the
        # master mode is not already Full, save the current mode and
        # switch to Full. On the next floor-block-close edge, restore
        # the saved mode. Manual mode changes and EV unplug both clear
        # the auto state. See operating_log v0.39.0 design lock entry.
        # v0.39.3 fix: was originally using `current_buy_price` which is
        # only defined inside the grid-charge conditional block further
        # down. `buy_price_next_slot` is the always-defined canonical
        # all-in buy price for the current/next slot (computed around
        # line 880 in both the grid_slots and empty-slots branches).
        await self._maybe_auto_full_negative_price(
            now_local=now, buy_price_now=buy_price_next_slot,
        )

        # ---- savings tracking (learning tick only — accumulates per interval_h) ----
        if is_learning_tick:
            self._update_savings(
                new_mode, should_export, should_grid_charge,
                export_price, grid_arbitrage_spread,
                battery_discharge_kw, battery_charge_kw,
                learned_charge_rate, truly_exportable_kwh, importable_kwh,
                grid_import_kw=grid_import_kw,
                buy_price_now=round(_buy_at(spot_ex_vat, now, current_local_hour), 4),
                home_power_kw=max(0.0, home_power_w / 1000.0),
                ev_power_kw=max(0.0, (ev_charge_power_w or 0) / 1000.0),
                export_price_raw=export_price_raw,
            )
        savings = self.get_savings_summary()
        actual_savings = self.get_actual_savings_summary()

        # ---- prediction scorecard (v0.43.0, M1) — observability only ----
        # Records the plan's predicted SoC vs realised SoC on 15-min rollover.
        # Does not influence any decision; written to _stored, saved below on
        # the learning tick.
        self._update_prediction_scorecard(now, battery_soc)

        # ---- EV charge controller (v0.26.0) — runs in its own asyncio loop ----
        # Main update just caches the inputs; the decoupled control loop reads
        # the cache at its configured cadence (default 10 s, range 5–60 s).
        # v1.40.2 — the inverter, planner and learners already skip a 0 SoC
        # read (v0.61.0 / v0.47.7). The EV controller did not: a sensor dropout
        # read as 0 % triggered the battery-first gate, and in PV+battery mode
        # it looked like the battery floor, which stops the car without sun.
        # Hand it the last valid reading instead.
        if soc_reliable:
            self._last_valid_soc = battery_soc
        self._cached_ev_inputs = {
            "evcc_state": evcc_state,
            "battery_soc": _ev_soc_input(battery_soc, soc_reliable, self._last_valid_soc),
            "floor_soc": float(floor_soc),
            "ts": datetime.now(),
        }
        ev_telemetry = self._latest_ev_telemetry

        # Harvest any completed OCPP sessions into the session log (v0.27.0)
        self._harvest_ocpp_sessions()
        # Snapshot charger metadata for restart recovery (v0.27.3)
        self._persist_charger_metadata()
        # Merge the embedded OCPP server's per-charger telemetry into the
        # result dict so the new charger_* sensors can read it (v0.27.0).
        # OCPP telemetry is the BASE and the EV telemetry goes on top: in
        # Modbus mode the EV telemetry carries the live charger_power_kw /
        # status / phase currents, which must not be clobbered by the dead
        # OCPP source (which reports 0). In OCPP mode the EV telemetry doesn't
        # set those keys, so the OCPP values come through unchanged (v0.57.0).
        ev_telemetry = {**self.get_charger_telemetry(), **ev_telemetry}

        # ---- save storage (learning tick only — avoids flash wear on fast ticks) ----
        if is_learning_tick:
            # v0.49.0 — refresh disk usage and evaluate the low-space alarm
            self._disk_usage = await self._async_disk_usage()
            await self._check_disk_alarm()
            await self._store.async_save(self._stored)

        return self._make_result(
            mode=new_mode,
            reason=reason,
            home_power_w=home_power_w,
            pv_power_w=pv_power_w,
            pv_power_kw=round(pv_power_w / 1000, 3),
            ev_charge_power_w=ev_charge_power_w,
            ev_mode=ev_mode,
            ev_connected=ev_connected,
            ev_charging_now=ev_charging_now,
            ev_charging_solar=ev_charging_solar,
            evcc_battery_mode=evcc_battery_mode,
            base_load_kw=base_load_kw,
            load_2h_avg_kw=load_2h_avg,
            load_28d_avg_kw=load_28d_avg,
            vacation_mode=vacation_mode,
            predicted_house_load_24h_kwh=predicted_house_load_24h,
            solar_kwh_24h=solar_kwh_raw,
            solar_kwh_6h=solar_kwh_6h_raw,
            solar_kwh_24h_adjusted=solar_kwh,
            solar_kwh_6h_adjusted=solar_kwh_6h,
            solar_accuracy_factor=solar_accuracy_factor,
            solar_will_fill=solar_will_fill,
            price_min=price_min,
            price_max=price_max,
            price_mean=price_mean,
            price_p25=price_p25,
            price_p75=price_p75,
            price_next_slot=price_next_slot,
            # v0.37.1 — all-in buy price for the next slot (VAT, tariffs, and
            # any retail-API source applied). Consumed by the new
            # `BatteryArbitrageBuyPriceBreakdownSensor` as the state value
            # so the dashboard's "Prissammensætning" card has a single
            # entity to read regardless of buy_price_mode.
            buy_price_next_slot=buy_price_next_slot,
            export_price=export_price,
            # v0.39.2 — export-stop indicator. True when the solar export
            # floor block is currently open (export limit register dropped
            # to 25 W because the live export price ≤ min_export_price).
            # Backs `binary_sensor.solar_ai_eksport_stop_aktiv` for the
            # EV/OCPP tab chip.
            export_stop_active=self._current_floor_block is not None,
            export_stop_start_ts=(
                self._current_floor_block.get("start_ts")
                if self._current_floor_block else None
            ),
            export_stop_floor=(
                self._current_floor_block.get("floor")
                if self._current_floor_block else None
            ),
            export_stop_price_at_start=(
                self._current_floor_block.get("price_at_start")
                if self._current_floor_block else None
            ),
            grid_arbitrage_spread=grid_arbitrage_spread,
            battery_soc=battery_soc,
            cell_temp_low=cell_temp_low,
            exportable_kwh=truly_exportable_kwh,
            importable_kwh=importable_kwh,
            learned_charge_rate=learned_charge_rate,
            time_to_charge_h=time_to_charge_h,
            should_export=should_export,
            should_grid_charge=should_grid_charge,
            # v0.59.19 — price-feed health, for the binary_sensor + dashboard badge.
            price_data_degraded=price_data_degraded,
            price_slots_count=len(grid_vals),
            price_last_good_iso=(
                self._last_tariff_refresh.isoformat()
                if (self._last_tariff_refresh is not None and self._last_tariff_fetch_ok)
                else None
            ),
            net_solar_for_battery=net_solar_for_battery,
            ev_block_prob=ev_block_prob,
            is_summer_mode=is_summer_mode,
            solar_28d_avg=solar_28d_avg,
            grid_power_kw=round(grid_import_kw, 3),
            grid_headroom_kw=round(grid_headroom_kw, 3),
            grid_max_kw=grid_max_kw,
            tariff_this_hour=tariff_this_hour,
            feed_in_tariff_dso=self._feed_in_tariff_dso,
            feed_in_tariff_energinet=self._feed_in_tariff_energinet,
            feed_in_tariff_total=feed_in_tariff,
            min_export_price=min_export_price,
            capped_charge_rate_kw=round(capped_charge_rate_kw, 3),
            learned_rates=self.get_all_learned_rates(),
            learned_capacity=learned_capacity,
            auto_efficiency=auto_efficiency,
            capacity_source="manual" if "battery_capacity" in self._stored else "configured",
            efficiency_source="auto" if auto_efficiency is not None else "configured",
            capacity_sample_count=len(self._stored.get("capacity_samples", [])),
            learned_discharge_capacity=learned_discharge_capacity,
            capacity_discharge_sample_count=len(
                self._stored.get("capacity_discharge_samples", [])),
            capacity_in_use=round(capacity_kwh, 2),
            price_chart_slots=price_chart_slots,
            buy_price_forecast=buy_price_forecast,
            solar_chart_slots=solar_chart_slots,
            solar_today_remaining_raw_kwh=round(solar_today_remaining_raw_kwh, 2),
            solar_today_remaining_adj_kwh=round(solar_today_remaining_adj_kwh, 2),
            solar_tomorrow_raw_kwh=round(solar_tomorrow_raw_kwh, 2),
            solar_tomorrow_adj_kwh=round(solar_tomorrow_adj_kwh, 2),
            plan_text=plan_text,
            plan_charge_hours=charge_hours,
            plan_export_hours=export_hours,
            plan_charge_hours_today=charge_hours_today,
            plan_charge_hours_tomorrow=charge_hours_tomorrow,
            plan_export_hours_today=export_hours_today,
            plan_export_hours_tomorrow=export_hours_tomorrow,
            house_load_hourly=self.get_house_load_profile(),
            ev_max_kw=float(self._stored.get("ev_max_kw", 0.0)),
            action_log=self.get_action_log(20),
            period_summary=self.get_period_summary(),
            action_log_count=len(self._stored.get("action_log", [])),
            solar_floor_log=self.get_solar_floor_log(20),
            solar_floor_log_count=len(self._stored.get("solar_floor_log", [])),
            # v0.49.0 — disk-space monitor / alarm
            disk_free_gb=self._disk_usage.get("free_gb"),
            disk_pct_free=self._disk_usage.get("pct_free"),
            disk_total_gb=self._disk_usage.get("total_gb"),
            disk_used_gb=self._disk_usage.get("used_gb"),
            disk_path=self._disk_usage.get("path"),
            disk_alarm_threshold_pct=float(self._stored.get(
                "disk_alarm_threshold_pct", DEFAULT_DISK_ALARM_THRESHOLD_PCT)),
            disk_low=self._disk_low,
            solar_hourly_factors=self.get_solar_hourly_accuracy_profile(),
            solar_hourly_samples=self.get_solar_hourly_sample_counts(),
            # v0.43.0 — S1 groundwork: per-hour forecast-ratio percentiles
            # (observability; not yet consumed by the optimiser).
            solar_hourly_p10=self.get_solar_hourly_percentile_profile(10),
            solar_hourly_p50=self.get_solar_hourly_percentile_profile(50),
            solar_hourly_p90=self.get_solar_hourly_percentile_profile(90),
            # v0.44.0 — S1: active confidence percentile the optimiser plans
            # against (50 = median = neutral).
            solar_confidence_pct=float(self._stored.get(
                "solar_confidence_pct", DEFAULT_SOLAR_CONFIDENCE_PCT,
            )),
            # v0.45.0 — E1: live EV session demand the optimiser is reserving
            # for the near-term horizon (0 = no forced session, falls back to
            # the learned hourly EV model).
            ev_dp_session_kw=round(ev_session_kw, 2),
            # v0.47.0 (C) — dynamic discharge floor (None when the feature is
            # off → the static floor slider is used) + the learned safety margin.
            dynamic_floor_soc=self._dynamic_floor_soc,
            dynamic_floor_active=bool(self._stored.get("dynamic_discharge_floor", False)),
            discharge_reserve_margin=self._reserve_factor(),
            overnight_reserve_samples=len(self._stored.get("overnight_ratio_samples", [])),
            model_health_ok=not self._model_health_issues,
            model_health_issues=list(self._model_health_issues),
            model_health_notes=list(self._model_health_notes),
            effective_floor_soc=int(floor_soc),
            # v0.28.6: short-term solar correction visibility
            solar_short_term_factor=round(self._st_solar_factor, 3),
            solar_short_term_samples=len(self._st_solar_residuals),
            solar_short_term_recent=list(self._st_solar_residuals[-4:]),
            solar_short_term_decay_h=self._st_solar_decay_hours,
            # v0.38.4 — diagnostic: timestamp of the most recent slot the
            # intra-hour learner dropped because the export floor was active.
            # None = never. Lets the dashboard / logbook confirm the
            # curtailment filter is firing as expected.
            solar_short_term_last_curtailed_skip=self._st_solar_last_curtailed_skip_iso,
            **ev_telemetry,
            **savings,
            **actual_savings,
            **self.get_export_income_summary(),
            **self.get_grid_balance_summary(),
            **self.get_ev_grid_cost_summary(),
            **self.get_prediction_accuracy_summary(),
            **self.get_house_forecast_summary(),
        )

    # ------------------------------------------------------------------ #
    # Action execution                                                      #
    # ------------------------------------------------------------------ #

    async def _execute_decision(
        self,
        should_export: bool,
        should_grid_charge: bool,
        export_price: float,
        spread: float,
        buy_price_next_slot: float,
        buy_price_p25: float,
        price_p75: float,
        exportable_kwh: float,
        importable_kwh: float,
        solar_will_fill: bool,
        ev_charging_now: bool,
        ev_likely_charging: bool,
        ev_block_prob: float,
        evcc_battery_mode: str,
        evcc_managing_battery: bool,
        capped_charge_rate_kw: float = 0.0,
        bridge_shortfall_kwh: float = 0.0,
        peak_shortfall_kwh: float = 0.0,
        sale_buyback: float | None = None,
        sale_margin: float | None = None,
        above_floor_kwh: float = 0.0,
    ) -> tuple[str, str]:
        target_mode = MODE_NORMAL
        reason = "Conditions not met for export or grid charging"

        # v1.19.2 — a manual hold overrides the price logic, and releases itself
        # once the job is done: a charge when the battery has no room left, an
        # export when there is nothing above the floor to sell. The live
        # overcurrent cap and the inverter's own limits still apply underneath —
        # the hold decides WHAT to do, never how hard.
        if self._manual_mode == MODE_GRID_CHARGING:
            if importable_kwh >= MIN_GRID_CHARGE_KWH:
                await self._transition_or_hold(
                    MODE_GRID_CHARGING, capped_charge_rate_kw,
                    self._msg("Manual charge — running until you stop it",
                              "Manuel opladning — kører til du stopper den"))
                return MODE_GRID_CHARGING, self._mode_reason
            self._manual_mode = None
        elif self._manual_mode == MODE_EXPORTING:
            # v1.24.0 — runs until nothing is left above the floor.
            # v1.24.4 — above_floor_kwh: `exportable_kwh` here is the energy
            # above the floor less the 24 h net house need, which is 0 most of
            # the winter and cancelled a manual sale on its first tick.
            if above_floor_kwh > 0.0:
                await self._transition_or_hold(
                    MODE_EXPORTING, capped_charge_rate_kw,
                    self._msg("Manual export — running until you stop it",
                              "Manuelt salg — kører til du stopper det"))
                return MODE_EXPORTING, self._mode_reason
            self._manual_mode = None

        if should_export:
            target_mode = MODE_EXPORTING
            # v1.24.0 — name what the sale is weighed against: the night
            # buy-back and its margin after losses and wear, or energy above
            # the full night reserve. The old "spread" spread the house's whole
            # grid cost until the cheapest hour over the few kWh being sold.
            if sale_buyback is not None and sale_margin is not None:
                reason = self._msg(
                    f"Selling at {export_price:.2f} {self._currency}/kWh, bought back tonight at "
                    f"{sale_buyback:.2f}: {sale_margin:+.2f} {self._currency}/kWh after losses and wear; "
                    f"{above_floor_kwh:.1f} kWh above the floor",
                    f"Sælger til {export_price:.2f} {self._currency}/kWh, købes tilbage i nat til "
                    f"{sale_buyback:.2f}: {sale_margin:+.2f} {self._currency}/kWh efter tab og slid; "
                    f"{above_floor_kwh:.1f} kWh over gulvet",
                )
            else:
                reason = self._msg(
                    f"Selling at {export_price:.2f} {self._currency}/kWh: energy above the night "
                    f"reserve, {above_floor_kwh:.1f} kWh above the floor",
                    f"Sælger til {export_price:.2f} {self._currency}/kWh: energi over natreserven, "
                    f"{above_floor_kwh:.1f} kWh over gulvet",
                )
        elif should_grid_charge:
            target_mode = MODE_GRID_CHARGING
            # v1.17.0 — an overnight bridge buy is not a p25 trade and must not
            # be reported as one: it buys at the cheapest price before the next
            # solar refill because the battery is short for the night, which can
            # be above p25.
            if bridge_shortfall_kwh > 0.0:
                reason = self._msg(
                    f"Night bridge: battery {bridge_shortfall_kwh:.1f} kWh short for hours "
                    f"that cost more than this price after losses — buying at "
                    f"{buy_price_next_slot:.2f} {self._currency}/kWh, the cheapest price before then",
                    f"Natbro: batteriet mangler {bridge_shortfall_kwh:.1f} kWh til timer, "
                    f"der koster mere end denne pris efter tab — køber til "
                    f"{buy_price_next_slot:.2f} {self._currency}/kWh, den billigste pris inden da",
                )
            elif peak_shortfall_kwh > 0.0:
                reason = self._msg(
                    f"Peak cover: battery {peak_shortfall_kwh:.1f} kWh short of the "
                    f"{PEAK_TARIFF_FROM_HOUR}-{PEAK_TARIFF_TO_HOUR} h need plus a heavy-evening "
                    f"cover — buying at {buy_price_next_slot:.2f} {self._currency}/kWh, the cheapest "
                    f"price before then",
                    f"Spidsdækning: batteriet mangler {peak_shortfall_kwh:.1f} kWh til "
                    f"forbruget kl. {PEAK_TARIFF_FROM_HOUR}-{PEAK_TARIFF_TO_HOUR} plus "
                    f"buffer til en tung aften — køber til {buy_price_next_slot:.2f} "
                    f"{self._currency}/kWh, den billigste pris inden da",
                )
            elif self._optimizer_plan:
                # v1.30.2 — a charge the optimiser planned is not a p25 test;
                # reporting it as one showed e.g. "1.49 ≤ p25 1.48".
                reason = self._msg(
                    f"Optimiser plan: buying at {buy_price_next_slot:.2f} {self._currency}/kWh "
                    f"(incl. tariffs + VAT), {importable_kwh:.1f} kWh room",
                    f"Optimeringsplan: køber til {buy_price_next_slot:.2f} {self._currency}/kWh "
                    f"(inkl. tariffer + moms), {importable_kwh:.1f} kWh plads",
                )
            else:
                reason = (
                    f"Grid charging: buy price {buy_price_next_slot:.2f} ≤ p25 {buy_price_p25:.2f} {self._currency}/kWh (incl. tariffs + VAT), "
                    f"{importable_kwh:.1f} kWh room available"
                )
        else:
            if ev_charging_now:
                reason = "EV actively charging (now/minpv) — holding battery for it"
            elif evcc_managing_battery:
                reason = f"EVCC managing battery ({evcc_battery_mode}) — not overriding"
            # v1.15.1 — report the hard blocker before the heuristics. A full
            # battery makes grid charging impossible whatever the plan says, so
            # naming a heuristic here (and "solar will fill" is usually true at
            # the same time) hid the real reason.
            elif importable_kwh < MIN_GRID_CHARGE_KWH:
                reason = (
                    f"Battery full ({importable_kwh:.1f} kWh room) — "
                    "no space to grid-charge"
                )
            elif solar_will_fill:
                reason = "Solar will fill battery — grid charging not needed"
            elif ev_likely_charging:
                reason = f"EV typically charges now ({ev_block_prob:.0%} learned) — skipping grid charge"

        # v1.15.2 — assert the mode once on the first decision after startup,
        # even when it already matches. `_current_mode` resets to MODE_NORMAL on
        # restart, so a restart that interrupts a Force Charge or Force
        # Discharge leaves the inverter in whatever mode it was in (or whatever
        # it fell back to) while this believes it is already normal — the
        # equality check below then never fires and the stale mode is never
        # corrected. Observed live: a restart mid-Force-Charge left the inverter
        # in Back-up, which reserves the battery instead of self-consuming, and
        # nothing brought it back. Asserting once on startup is cheap and makes
        # the inverter's state match this coordinator's belief about it.
        if target_mode != self._current_mode or not self._startup_mode_asserted:
            await self._transition_to(target_mode, capped_charge_rate_kw, reason=reason)
        self._startup_mode_asserted = True

        self._current_mode = target_mode
        self._mode_reason = reason
        return target_mode, reason

    async def _transition_or_hold(
        self, mode: str, capped_charge_rate_kw: float, reason: str,
    ) -> None:
        """Apply `mode` if the inverter is not already in it, and record it.

        v1.19.2 — the manual-hold path runs every tick, so it must not re-issue
        the mode write each time; `_transition_to` is called only on the edge,
        exactly as the automatic path does.
        """
        if mode != self._current_mode or not self._startup_mode_asserted:
            await self._transition_to(mode, capped_charge_rate_kw, reason=reason)
        self._startup_mode_asserted = True
        self._current_mode = mode
        self._mode_reason = reason

    async def _transition_to(
        self,
        new_mode: str,
        capped_charge_rate_kw: float = 0.0,
        reason: str = "",
    ) -> None:
        """Handle transition between operating modes."""
        _LOGGER.info("Battery Arbitrage: transitioning %s → %s", self._current_mode, new_mode)

        inverter_id = self.config.get("foxess_inverter_id", "")
        session = async_get_clientsession(self.hass)
        evcc_url = self.config.get("evcc_url", "")
        # Only coordinate battery mode with EVCC when EVCC is the live-state source
        # (EVCC-only or hybrid mode). In FoxESS-only mode we own the battery and
        # there is no EVCC to coordinate with.
        live_source = self._setting(CONF_LIVE_DATA_SOURCE, DEFAULT_LIVE_DATA_SOURCE)
        coordinate_with_evcc = live_source in (LIVE_SOURCE_EVCC, LIVE_SOURCE_HYBRID) and evcc_url

        # v1.16.0 — leaving Force Charge: re-engage the EV battery lock before
        # the inverter changes mode, so there is no window in which the battery
        # can feed a FULL-mode car.
        if new_mode != MODE_EXPORTING:
            # v1.38.0 — hand remote control back before the next work mode.
            await self._discharge_remote_release()
        if new_mode != MODE_GRID_CHARGING:
            self._grid_charge_since = None
            self._force_charge_active = False
            if self._ev_lock_demand and not self._ev_battery_locked:
                await self._set_battery_lock(True)
            # v1.37.0 — hand remote control back before the next work mode,
            # after the lock, so the battery is never unlocked in Self Use.
            await self._charge_takeover_release()

        if new_mode == MODE_EXPORTING:
            # v0.47.6 — Force Discharge actively pushes the battery to the grid.
            # (The old "Feed-in First" only re-routes solar surplus and does not
            # discharge the battery at night, so arbitrage export never fired.)
            # v0.65.0 — HARDWARE floor backstop: raise the on-grid Min-SoC to the
            # export floor so Force Discharge physically stops at the floor even
            # if a Solar AI tick stalls. Restored the moment we leave EXPORTING.
            # v1.38.0 — raised before the discharge starts.
            await self._apply_export_floor_min_soc(self._effective_floor_soc)
            # Set the discharge power: user export cap if configured, else 0 →
            # full rate (the entity's max). Always set it now that we Force
            # Discharge, so the inverter actually exports.
            max_export_kw = float(self._stored.get("max_export_kw", DEFAULT_MAX_EXPORT_KW))
            await self._set_discharge_power(max_export_kw)
            direct = False
            if charge_guard.supports_remote_takeover(self._inverter_model()):
                # v1.38.0 — on an H3 Smart or H3 Pro Solar AI drives the
                # inverter's remote control itself instead of selecting
                # foxess_modbus' Force Discharge: Self Use underneath, a
                # positive (export) setpoint refreshed every tick. The inverter
                # still stops at the on-grid Min-SoC raised above.
                direct = await self._discharge_remote_start(
                    self._discharge_kw(max_export_kw), datetime.now(timezone.utc))
            if not direct:
                await self._set_work_mode(WORK_MODE_FORCE_DISCHARGE)
            # v1.31.8 — no EVCC battery mode is sent here. When EVCC controls a
            # FoxESS battery, its "hold" switches remote control off, sets Self
            # Use and writes 0 A to Max Discharge Current, which cancels Force
            # Discharge (its "normal" also switches remote control off).

        elif new_mode == MODE_GRID_CHARGING:
            # Force Charge: inverter charges battery from grid at grid-headroom-capped rate
            await self._restore_export_min_soc()  # leaving export — give the house its SoC back
            # v1.37.0 — every entry into grid charging is a fresh Force Charge
            # attempt for the guard: a running takeover is handed back first.
            await self._charge_takeover_release()
            if self._charge_guard_notice is not None:
                await self._charge_guard_dismiss()
            now_utc = datetime.now(timezone.utc)
            self._grid_charge_since = now_utc
            direct = False
            pv_kw = self._get_float_state(
                self.config.get(CONF_FOXESS_PV_POWER_ENTITY, DEFAULT_FOXESS_PV_POWER), None)
            if charge_guard.direct_charge_allowed(self._inverter_model(), pv_kw):
                # v1.37.0 — on an H3 Smart or H3 Pro without PV production Solar
                # AI drives the inverter's remote control itself instead of
                # selecting foxess_modbus' Force Charge (see charge_guard.py),
                # whose sun test reads string voltage and can take a night for
                # day. With sun, Force Charge keeps PV in use. The lock is
                # released only once remote control is on: the inverter then
                # imports at the setpoint and the battery cannot feed the car.
                await self._set_charge_power(inverter_id, max_kw=capped_charge_rate_kw)
                direct = await self._charge_takeover_start(
                    self._charge_setpoint_kw(capped_charge_rate_kw), now_utc, direct=True)
                if direct:
                    self._force_charge_active = True
                    if self._ev_battery_locked:
                        await self._set_battery_lock(False)
                # Otherwise remote control could not be set up: Force Charge below.
            if not direct:
                await self._set_work_mode(WORK_MODE_FORCE_CHARGE)
                await self._set_charge_power(inverter_id, max_kw=capped_charge_rate_kw)
                # v1.16.0 — the discharge lock also blocks Force Charge. Release
                # it only after the inverter reports Force Charge (_set_work_mode
                # logs and swallows write failures), so the battery is never
                # unlocked in Self Use.
                wm = self.hass.states.get(
                    self.config.get("foxess_work_mode_entity", "select.foxessmodbus_work_mode"))
                if wm is not None and wm.state == WORK_MODE_FORCE_CHARGE:
                    self._force_charge_active = True
                    if self._ev_battery_locked:
                        await self._set_battery_lock(False)
            # v1.31.8 — no EVCC battery mode is sent here either: EVCC's "hold"
            # on a FoxESS battery cancels Force Charge (see MODE_EXPORTING).

        elif new_mode == MODE_NORMAL:
            await self._restore_export_min_soc()  # leaving export — give the house its SoC back
            await self._set_work_mode(WORK_MODE_SELF_USE)
            # Release EVCC back to normal only if WE were the one who set it to hold
            if coordinate_with_evcc and self._we_set_evcc_mode:
                self._we_set_evcc_mode = False
                await self._evcc_post(session, evcc_url, f"{EVCC_API_BATTERY_MODE}/{EVCC_BATTERY_NORMAL}")

        # Send HA notification on mode change if enabled. v1.15.2 — only when
        # the mode actually changed: the startup assertion re-applies the
        # current mode on purpose, and announcing a change that did not happen
        # would put a notification on every restart.
        if (self._stored.get("notifications_enabled", False)
                and self._current_mode != new_mode):
            await self._send_mode_notification(self._current_mode, new_mode, reason)

    async def _maintain_export_limit(
        self,
        export_price_raw: float,
        min_export_price: float,
        current_mode: str,
    ) -> None:
        """Set the FoxESS export limit register every tick.

        Three states:
          - Grid charging  → 0 W    (never export while buying cheap power)
          - Below floor    → 25 W   (block solar export at unprofitable prices)
          - Above floor    → 10 000 W (full export allowed)

        Only writes to the inverter when the limit actually changes, to avoid
        unnecessary register wear. Runs even when Solar AI is disabled so the
        floor is always enforced. Also fires mobile push notifications on
        10000 ↔ 25 transitions when the corresponding event toggle is on.

        The solar-floor open/close log tracks the underlying price condition
        independently of the register write/skip below it (see the v0.75.6
        comment inline) — it is not gated by "did the register value change."
        """
        if current_mode == MODE_GRID_CHARGING:
            limit_w = 0
        elif export_price_raw <= min_export_price:
            limit_w = 25
        else:
            limit_w = 10000

        # ── Solar floor log ───────────────────────────────────────────────
        # v0.75.6 — tracks the underlying price condition directly, not the
        # register value. limit_w is pinned to 0 whenever MODE_GRID_CHARGING
        # is active regardless of price, so the previous limit_w==25
        # transition check closed and reopened the floor block on every
        # grid-charge cycle that happened to overlap an already-active
        # floor — fragmenting one continuous block into several and
        # flickering binary_sensor.solar_ai_eksport_stop_aktiv, even though
        # the price never actually crossed the floor. Evaluated every tick,
        # ahead of the register-write skip below, so a genuine price
        # crossing that happens to land mid-grid-charge (where limit_w
        # doesn't change at all) still opens/closes the block correctly.
        # `_current_floor_block` is in-memory-only and starts None on every
        # restart, so this also naturally re-opens a block already in
        # effect at startup — the case the old -1→25 special-case existed
        # to catch — without needing to special-case it.
        price_below_floor = export_price_raw <= min_export_price
        was_below_floor = self._current_floor_block is not None
        if price_below_floor and not was_below_floor:
            _LOGGER.info(
                "Solar floor activated: price %.3f ≤ floor %.2f DKK/kWh "
                "— solar export blocked",
                export_price_raw, min_export_price,
            )
            self._open_floor_block(datetime.now(timezone.utc), export_price_raw, min_export_price)
        elif was_below_floor and not price_below_floor:
            _LOGGER.info(
                "Solar floor deactivated: solar export resumed "
                "(price %.3f, floor %.2f)",
                export_price_raw, min_export_price,
            )
            self._close_floor_block(datetime.now(timezone.utc), export_price_raw)

        prev_limit = self._last_export_limit
        if limit_w == prev_limit:
            return  # no change — skip the write

        inverter_id = self.config.get("foxess_inverter_id", "")
        await self._set_export_limit(inverter_id, limit_w)
        self._last_export_limit = limit_w

        # ── Solar floor notifications (intentionally narrower) ───────────
        # Notifications fire only on direct 10000↔25 transitions — i.e. the
        # genuine "price crossed the floor" events. 0↔25 cases (grid-charge
        # start/stop while floor is active) are already covered by the
        # existing charge-start/stop notifications and would be noise here.
        if prev_limit == 10000 and limit_w == 25:
            if self._stored.get("notify_solar_floor_blocked", False):
                await self._send_mobile_notification(
                    self._msg("☀️ Solar AI: Solar export blocked", "☀️ Solar AI: Solareksport blokeret"),
                    self._msg(
                        f"Price {export_price_raw:.3f} {self._currency}/kWh is below floor "
                        f"{min_export_price:.2f} — solar export stopped",
                        f"Pris {export_price_raw:.3f} {self._currency}/kWh er under gulv "
                        f"{min_export_price:.2f} — solareksport stoppet",
                    ),
                )
        elif prev_limit == 25 and limit_w == 10000:
            if self._stored.get("notify_solar_floor_resumed", False):
                await self._send_mobile_notification(
                    self._msg("☀️ Solar AI: Solar export resumed", "☀️ Solar AI: Solareksport genoptaget"),
                    self._msg(
                        f"Price {export_price_raw:.3f} {self._currency}/kWh is above floor "
                        f"{min_export_price:.2f} — export active again",
                        f"Pris {export_price_raw:.3f} {self._currency}/kWh er over gulv "
                        f"{min_export_price:.2f} — eksport aktiv igen",
                    ),
                )

    async def _set_work_mode(self, mode: str) -> None:
        entity = self.config.get("foxess_work_mode_entity", "select.foxessmodbus_work_mode")
        try:
            await self.hass.services.async_call(
                "select", "select_option",
                {"entity_id": entity, "option": mode},
                blocking=True,
            )
            _LOGGER.debug("Battery Arbitrage: set work mode → %s", mode)
        except Exception as err:
            _LOGGER.error("Failed to set FoxESS work mode to %s: %s", mode, err)

    async def _read_pv_power_limited_flag(self, inverter_id: str) -> bool | None:
        """Read the FoxESS "PV Power Limited" holding register (49251).

        Returns True when the inverter reports it is actively curtailing PV
        (MPPT throttled), False when the inverter is delivering all
        available PV, or None if the read fails. Used by the EV controller
        as the curtailment trigger (v0.36.2 — replaces the v0.30.1
        forecast-substitution heuristic).
        """
        if not inverter_id:
            return None
        try:
            from .const import FOXESS_PV_POWER_LIMITED_FLAG_REGISTER  # noqa: PLC0415
            resp = await self.hass.services.async_call(
                "foxess_modbus", "read_registers",
                {
                    "inverter": inverter_id,
                    "start_address": FOXESS_PV_POWER_LIMITED_FLAG_REGISTER,
                    "count": 1,
                    "type": "holding",
                },
                blocking=True,
                return_response=True,
            )
            values = ((resp or {}).get("values")
                      or (resp or {}).get("response", {}).get("values")
                      or {})
            raw = values.get(FOXESS_PV_POWER_LIMITED_FLAG_REGISTER)
            if raw is None:
                # Some service responses key by stringified address
                raw = values.get(str(FOXESS_PV_POWER_LIMITED_FLAG_REGISTER))
            return bool(int(raw)) if raw is not None else None
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Read PV-limited flag (reg 49251) failed: %s", err)
            return None

    async def _set_export_limit(self, inverter_id: str, limit_watts: int) -> None:
        """Write the FoxESS export limit register (46616)."""
        try:
            high = limit_watts // 65536
            low = limit_watts % 65536
            await self.hass.services.async_call(
                "foxess_modbus", "write_registers",
                {
                    "inverter": inverter_id,
                    "start_address": FOXESS_EXPORT_LIMIT_REGISTER,
                    "values": f"{high}, {low}",
                },
                blocking=True,
            )
            _LOGGER.debug("Battery Arbitrage: export limit → %dW", limit_watts)
        except Exception as err:
            _LOGGER.error("Failed to set export limit: %s", err)

    async def _maintain_charge_power(
        self, capped_charge_rate_kw: float, current_mode: str,
    ) -> None:
        """Re-cap the grid-charge power to the live grid headroom each cycle while
        grid-charging (v0.65.0). The power was previously set only at the
        transition into GRID_CHARGING, so a mid-charge rise in house load could
        push total grid draw (house + charge) over the breaker. Only writes when
        the cap moves by more than the deadband, to bound register wear. When the
        headroom collapses below the minimum, the decision layer stops the charge
        on the next cycle (should_grid_charge requires headroom ≥ GRID_MIN)."""
        if current_mode != MODE_GRID_CHARGING:
            self._last_charge_cap_kw = None
            return
        prev = self._last_charge_cap_kw
        if prev is not None and abs(capped_charge_rate_kw - prev) < CHARGE_RECAP_DEADBAND_KW:
            return
        self._last_charge_cap_kw = capped_charge_rate_kw
        await self._set_charge_power(
            self.config.get("foxess_inverter_id", ""), max_kw=capped_charge_rate_kw)

    def _target_charge_kw(self, max_kw: float = 0.0) -> float:
        """The learned charge rate, capped to grid headroom (`max_kw` > 0)."""
        rate_kw = self.get_current_charge_rate()
        if rate_kw <= 0:
            rate_kw = 1.0   # fallback if not yet calibrated
        if max_kw > 0:
            rate_kw = min(rate_kw, max_kw)
        return rate_kw

    async def _set_charge_power(self, inverter_id: str, max_kw: float = 0.0) -> None:
        """Set the Force Charge power to the learned rate, capped to grid headroom."""
        rate_kw = self._target_charge_kw(max_kw)
        if rate_kw < GRID_MIN_CHARGE_KW:
            _LOGGER.warning("Battery Arbitrage: charge rate %.2f kW below minimum — skipping", rate_kw)
            return
        entity = self.config.get("foxess_force_charge_entity", "number.foxessmodbus_force_charge_power")
        # v0.47.6 — the FoxESS force-charge-power entity is in kW (not W). The
        # previous `int(rate_kw * 1000)` wrote watts into a 0–10 kW field, so the
        # set silently failed (out of range) and the power stayed at its max,
        # ignoring the grid-headroom cap. Write kW, clamped to the entity range.
        st = self.hass.states.get(entity)
        ent_max = float(st.attributes.get("max", 10.0)) if st else 10.0
        value = round(max(0.0, min(rate_kw, ent_max)), 3)
        try:
            await self.hass.services.async_call(
                "number", "set_value",
                {"entity_id": entity, "value": value},
                blocking=True,
            )
            _LOGGER.debug("Battery Arbitrage: force charge power → %.3f kW", value)
        except Exception as err:
            _LOGGER.error("Failed to set force charge power: %s", err)

    # ── v1.37.0 — grid-charge guard ──────────────────────────────────────

    def _inverter_model(self) -> str | None:
        """Model string of the configured FoxESS inverter device, if found.

        `foxess_inverter_id` is a device id, or the inverter name found by the
        setup wizard (e.g. "FoxessModbus"), which matches no device. The device
        of the work mode select is the fallback; it belongs to the same
        inverter."""
        if self.hass is None:
            return None
        try:
            from homeassistant.helpers import device_registry as dr  # noqa: PLC0415
            from homeassistant.helpers import entity_registry as er  # noqa: PLC0415
            reg = dr.async_get(self.hass)
            inverter_id = self.config.get("foxess_inverter_id", "")
            dev = reg.async_get(inverter_id) if inverter_id else None
            if dev is None and inverter_id:
                dev = next((d for d in reg.devices.values()
                            if inverter_id in (d.name, d.name_by_user)), None)
            if dev is None:
                ent = er.async_get(self.hass).async_get(self.config.get(
                    "foxess_work_mode_entity", "select.foxessmodbus_work_mode"))
                if ent is not None and ent.device_id:
                    dev = reg.async_get(ent.device_id)
            model = dev.model if dev is not None else None
            return model if isinstance(model, str) else None
        except Exception:  # noqa: BLE001
            return None

    async def _write_inverter_registers(self, start: int, values: list[int]) -> None:
        """Write holding registers through foxess_modbus; raises on failure."""
        await self.hass.services.async_call(
            "foxess_modbus", "write_registers",
            {
                "inverter": self.config.get("foxess_inverter_id", ""),
                "start_address": start,
                "values": ", ".join(str(int(v)) for v in values),
            },
            blocking=True,
        )

    def _charge_setpoint_kw(
        self, capped_charge_rate_kw: float,
        soc: float | None = None, max_soc: float | None = None,
    ) -> float:
        """Import setpoint (kW) for a grid charge under remote control.

        0 at the maximum SoC: the inverter does not stop there under remote
        control, so 0 W holds the battery. 0 without grid headroom: a cap of 0
        means none is left, not "no cap" as for `_target_charge_kw`.
        """
        if capped_charge_rate_kw <= 0:
            return 0.0
        if soc is not None and max_soc is not None and soc >= max_soc:
            return 0.0
        return min(self._target_charge_kw(capped_charge_rate_kw), capped_charge_rate_kw)

    def _effective_max_soc(self, max_soc: float) -> float:
        """Solar AI's maximum SoC, or the inverter's own Max SoC if lower.

        foxess_modbus' Force Charge stops at the inverter's Max SoC; under
        Solar AI's own remote control the same limit applies here."""
        st = self.hass.states.get(
            self.config.get("foxess_max_soc_entity", "number.foxessmodbus_max_soc"))
        try:
            return min(float(max_soc), float(st.state)) if st is not None else float(max_soc)
        except (TypeError, ValueError):
            return float(max_soc)

    def _battery_charge_holds(self) -> bool:
        """True while a grid charge keeps the battery from feeding the car.

        The EV controllers release the battery discharge lock while this holds.
        Under Solar AI's own remote control it holds only while the setpoint is
        being refreshed: once the inverter's remote-control timeout has run out
        it is back in Self Use and the battery could feed the car."""
        if not self._force_charge_active:
            return False
        if self._charge_takeover_since is None:
            return True
        refreshed = self._charge_takeover_refreshed_at
        if refreshed is None:
            return False
        age = (datetime.now(timezone.utc) - refreshed).total_seconds()
        return age < charge_guard.remote_timeout_s(self.update_interval.total_seconds())

    async def _guard_grid_charge(
        self,
        mode: str,
        charge_kw: float,
        soc: float,
        max_soc: float,
        capped_charge_rate_kw: float,
        now: datetime,
    ) -> None:
        """Refresh Solar AI's own remote control, and notice a grid charge that
        does not reach the battery.

        On an H3 Smart or H3 Pro Solar AI drives the inverter's remote control
        itself from the start of the grid charge; it is refreshed here every
        tick. Elsewhere, or if that could not be set up, Force Charge runs, and
        five minutes into it with the battery below 0.1 kW and the SoC below max
        Solar AI takes over once on a supported model, or notifies. Never raises.
        """
        try:
            if mode != MODE_GRID_CHARGING or self._grid_charge_since is None:
                return
            max_soc = self._effective_max_soc(max_soc)
            setpoint_kw = self._charge_setpoint_kw(capped_charge_rate_kw, soc, max_soc)
            # A setpoint too small to measure is not a stall.
            expect_charge = setpoint_kw >= GRID_MIN_CHARGE_KW

            if self._charge_takeover_since is not None:
                try:
                    await self._charge_takeover_refresh(setpoint_kw)
                except Exception as err:  # noqa: BLE001
                    _LOGGER.warning("Grid charge: remote-control refresh failed: %s", err)
                if (expect_charge
                        and charge_guard.stall_detected(
                            self._charge_takeover_since, now, charge_kw, soc, max_soc)
                        and self._charge_guard_notice != "takeover_failed"):
                    _LOGGER.warning(
                        "Grid-charge guard: battery at %.2f kW under direct "
                        "remote control", charge_kw)
                    await self._charge_guard_notify("takeover_failed", self._msg(
                        "The battery is not charging, although Solar AI drives the "
                        "inverter's remote control directly. Check the inverter and "
                        "the battery.",
                        "Batteriet lader ikke, selv om Solar AI styrer inverterens "
                        "fjernstyring direkte. Tjek inverteren og batteriet.",
                    ))
                elif (charge_guard.is_charging(charge_kw)
                        and self._charge_guard_notice == "takeover_failed"):
                    await self._charge_guard_dismiss()
                return

            if charge_guard.is_charging(charge_kw):
                if self._charge_guard_notice == "stalled":
                    await self._charge_guard_dismiss()
                return
            if not expect_charge or not charge_guard.stall_detected(
                    self._grid_charge_since, now, charge_kw, soc, max_soc):
                return
            if self._charge_guard_notice == "stalled":
                return      # already handled for this grid charge

            minutes = int((now - self._grid_charge_since).total_seconds() // 60)
            if charge_guard.supports_remote_takeover(self._inverter_model()):
                if await self._charge_takeover_start(setpoint_kw, now):
                    self._force_charge_active = True
                    if self._ev_battery_locked:
                        await self._set_battery_lock(False)
                    await self._charge_guard_notify("takeover", self._msg(
                        f"The battery did not charge with Force Charge ({charge_kw:.1f} kW "
                        f"after {minutes} minutes). Solar AI now controls the charge "
                        f"directly through the inverter's remote control, at "
                        f"{setpoint_kw:.1f} kW.",
                        f"Batteriet ladede ikke med Force Charge ({charge_kw:.1f} kW "
                        f"efter {minutes} minutter). Solar AI styrer nu opladningen "
                        f"direkte via inverterens fjernstyring, med {setpoint_kw:.1f} kW.",
                    ))
                    return
                # The takeover selected Self Use before it failed: put Force
                # Charge back, so the battery is not left discharging.
                await self._set_work_mode(WORK_MODE_FORCE_CHARGE)
            _LOGGER.warning(
                "Grid-charge guard: battery at %.2f kW %d min into a grid charge",
                charge_kw, minutes)
            await self._charge_guard_notify("stalled", self._msg(
                f"The battery is not charging. Solar AI started a grid charge "
                f"{minutes} minutes ago, but the battery takes {charge_kw:.1f} kW. "
                f"The inverter does not respond to Force Charge.",
                f"Batteriet lader ikke. Solar AI startede en netopladning for "
                f"{minutes} minutter siden, men batteriet modtager {charge_kw:.1f} kW. "
                f"Inverteren reagerer ikke på Force Charge.",
            ))
        except Exception as err:  # noqa: BLE001 — must never break the tick
            _LOGGER.warning("Grid-charge guard failed: %s", err)

    async def _charge_takeover_start(
        self, setpoint_kw: float, now: datetime, *, direct: bool = False,
    ) -> bool:
        """Switch to Self Use and drive the remote-control registers directly.

        Self Use first: foxess_modbus then stops handling Force Charge, and it
        is the mode the inverter returns to if the remote-control timeout runs
        out because Solar AI stopped refreshing. Remote control is switched on
        only once the inverter reports Self Use. `direct` is True at the start
        of a grid charge, False for a takeover from a stalled Force Charge.
        """
        try:
            await self._set_work_mode(WORK_MODE_SELF_USE)
            wm = self.hass.states.get(
                self.config.get("foxess_work_mode_entity", "select.foxessmodbus_work_mode"))
            if wm is None or wm.state != WORK_MODE_SELF_USE:
                raise RuntimeError(
                    f"work mode is {wm.state if wm else 'unavailable'}, not Self Use")
            # Set first, so a failure part-way still switches remote control off.
            self._charge_takeover_since = now
            await self._charge_takeover_refresh(setpoint_kw)
        except Exception as err:  # noqa: BLE001
            _LOGGER.error("Grid charge: remote-control takeover failed: %s", err)
            await self._charge_takeover_release()
            return False
        if direct:
            _LOGGER.info("Grid charge: remote control at %.2f kW", setpoint_kw)
        else:
            _LOGGER.warning(
                "Grid-charge guard: battery not charging under Force Charge; Solar AI "
                "drives remote control directly at %.2f kW", setpoint_kw)
        return True

    async def _charge_takeover_refresh(self, setpoint_kw: float) -> None:
        """Write the timeout, the import setpoint and remote enable (every tick).

        The setpoint goes before the enable, so a stale value from earlier
        remote control is never live; the timeout is rewritten in case the
        inverter restarted."""
        await self._remote_write(charge_guard.import_setpoint_w(setpoint_kw))
        self._charge_takeover_refreshed_at = datetime.now(timezone.utc)
        self._charge_takeover_setpoint_kw = setpoint_kw

    async def _remote_write(self, watts: int) -> None:
        """Write the remote-control timeout, the active-power setpoint (W,
        negative imports) and remote enable, in that order: the setpoint goes
        before the enable, so a stale value is never live, and the timeout is
        rewritten in case the inverter restarted."""
        await self._write_inverter_registers(
            charge_guard.REMOTE_TIMEOUT_REGISTER,
            [charge_guard.remote_timeout_s(self.update_interval.total_seconds())])
        await self._write_inverter_registers(
            charge_guard.REMOTE_ACTIVE_POWER_REGISTER,
            list(charge_guard.active_power_words(watts)))
        await self._write_inverter_registers(charge_guard.REMOTE_ENABLE_REGISTER, [1])

    # ── v1.38.0 — Force Discharge through remote control ─────────────────

    def _discharge_kw(self, max_kw: float) -> float:
        """Export rate (kW): the user's export cap, or the Force Discharge power
        entity's maximum when the cap is 0, clamped to that maximum."""
        entity = self.config.get("foxess_force_discharge_entity", FOXESS_FORCE_DISCHARGE_ENTITY)
        st = self.hass.states.get(entity)
        try:
            ent_max = float(st.attributes.get("max", 10.0)) if st else 10.0
        except (TypeError, ValueError):
            ent_max = 10.0
        return round(ent_max if max_kw <= 0 else max(0.0, min(float(max_kw), ent_max)), 3)

    async def _discharge_remote_start(self, discharge_kw: float, now: datetime) -> bool:
        """Switch to Self Use, then drive remote control with an export setpoint.

        Self Use first: foxess_modbus then stops handling Force Discharge, and
        it is the mode the inverter returns to if the remote-control timeout
        runs out. Remote control is switched on only once the inverter reports
        Self Use. False if it could not be set up; nothing is left enabled.
        """
        try:
            await self._set_work_mode(WORK_MODE_SELF_USE)
            wm = self.hass.states.get(
                self.config.get("foxess_work_mode_entity", "select.foxessmodbus_work_mode"))
            if wm is None or wm.state != WORK_MODE_SELF_USE:
                raise RuntimeError(
                    f"work mode is {wm.state if wm else 'unavailable'}, not Self Use")
            # Set first, so a failure part-way still switches remote control off.
            self._discharge_remote_since = now
            await self._remote_write(charge_guard.export_setpoint_w(discharge_kw))
            self._discharge_remote_refreshed_at = datetime.now(timezone.utc)
        except Exception as err:  # noqa: BLE001
            _LOGGER.error("Export: remote control could not be set up: %s", err)
            await self._discharge_remote_release()
            return False
        _LOGGER.info("Export: remote control at %.2f kW", discharge_kw)
        return True

    async def _discharge_remote_tick(self) -> None:
        """Refresh the export setpoint while Solar AI drives remote control.
        Reads the export cap each time, so a change applies on the next tick.
        Never raises."""
        if self._discharge_remote_since is None:
            return
        max_export_kw = float(self._stored.get("max_export_kw", DEFAULT_MAX_EXPORT_KW))
        try:
            await self._remote_write(
                charge_guard.export_setpoint_w(self._discharge_kw(max_export_kw)))
            self._discharge_remote_refreshed_at = datetime.now(timezone.utc)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Export: remote-control refresh failed: %s", err)

    async def _discharge_remote_release(self) -> None:
        """Switch remote control off again, if Solar AI switched it on for an export."""
        if self._discharge_remote_since is None:
            return
        self._discharge_remote_since = None
        self._discharge_remote_refreshed_at = None
        try:
            await self._write_inverter_registers(charge_guard.REMOTE_ENABLE_REGISTER, [0])
            _LOGGER.info("Export: remote control released")
        except Exception as err:  # noqa: BLE001
            # The inverter's timeout ends it anyway and returns to Self Use.
            _LOGGER.warning("Export: could not release remote control: %s", err)

    async def _charge_takeover_release(self) -> None:
        """Switch remote control off again, if Solar AI switched it on."""
        if self._charge_takeover_since is None:
            return
        self._charge_takeover_since = None
        self._charge_takeover_refreshed_at = None
        try:
            await self._write_inverter_registers(charge_guard.REMOTE_ENABLE_REGISTER, [0])
            _LOGGER.info("Grid-charge guard: remote control released")
        except Exception as err:  # noqa: BLE001
            # The inverter's timeout ends it anyway and returns to Self Use.
            _LOGGER.warning("Grid-charge guard: could not release remote control: %s", err)

    async def _charge_guard_notify(self, kind: str, message: str) -> None:
        self._charge_guard_notice = kind
        try:
            await self.hass.services.async_call(
                "persistent_notification", "create",
                {
                    "title": self._msg("Solar AI: battery not charging",
                                       "Solar AI: batteriet lader ikke"),
                    "message": message,
                    "notification_id": CHARGE_GUARD_NOTIFICATION_ID,
                },
                blocking=False,
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Failed to send grid-charge guard notification: %s", err)

    async def _charge_guard_dismiss(self) -> None:
        self._charge_guard_notice = None
        try:
            await self.hass.services.async_call(
                "persistent_notification", "dismiss",
                {"notification_id": CHARGE_GUARD_NOTIFICATION_ID},
                blocking=False,
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Failed to dismiss grid-charge guard notification: %s", err)

    async def _apply_export_floor_min_soc(self, floor_soc: float) -> None:
        """v0.65.0 — raise the FoxESS on-grid Min-SoC to the export floor while
        Force-Discharging, so the inverter HARDWARE stops the sell at the floor
        even if a Solar AI tick stalls. The user's original value is saved (in
        storage, so it survives a restart) and restored when export ends — the
        floor must never block overnight HOUSE self-use, only the sell."""
        entity = self.config.get(CONF_FOXESS_MIN_SOC_ENTITY, FOXESS_MIN_SOC_ON_GRID_ENTITY)
        st = self.hass.states.get(entity)
        if st is None or st.state in ("unknown", "unavailable"):
            return  # entity not present (e.g. non-Modbus install) — soft floor only
        try:
            current = float(st.state)
        except (ValueError, TypeError):
            return
        target = float(max(0, min(100, round(floor_soc))))
        # Only raise (never lower the user's setting) and only act on a real change.
        if target <= current:
            return
        if self._stored.get("export_min_soc_prev") is None:
            self._stored["export_min_soc_prev"] = current
        try:
            await self.hass.services.async_call(
                "number", "set_value", {"entity_id": entity, "value": target}, blocking=True)
            _LOGGER.info("Export floor backstop: on-grid Min-SoC %.0f%% → %.0f%%", current, target)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Could not raise on-grid Min-SoC for export floor: %s", err)
            self._stored.pop("export_min_soc_prev", None)

    async def _restore_export_min_soc(self) -> None:
        """Restore the on-grid Min-SoC to the user's saved value after export, so
        overnight house self-use is never blocked. No-op if we never raised it."""
        prev = self._stored.get("export_min_soc_prev")
        if prev is None:
            return
        entity = self.config.get(CONF_FOXESS_MIN_SOC_ENTITY, FOXESS_MIN_SOC_ON_GRID_ENTITY)
        try:
            await self.hass.services.async_call(
                "number", "set_value",
                {"entity_id": entity, "value": float(prev)}, blocking=True)
            _LOGGER.info("Export floor backstop: on-grid Min-SoC restored to %.0f%%", float(prev))
            self._stored.pop("export_min_soc_prev", None)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Could not restore on-grid Min-SoC after export: %s", err)

    async def _set_discharge_power(self, max_kw: float) -> None:
        """Set the Force Discharge power (kW). `max_kw <= 0` → full rate (the
        entity's max).

        v0.47.6 — the FoxESS force-discharge-power entity is in kW (not W); the
        previous `int(max_kw * 1000)` wrote watts into a 0–10 kW field and the
        set silently failed. Write kW, clamped to the entity range.
        """
        entity = self.config.get("foxess_force_discharge_entity", FOXESS_FORCE_DISCHARGE_ENTITY)
        st = self.hass.states.get(entity)
        ent_max = float(st.attributes.get("max", 10.0)) if st else 10.0
        value = round(ent_max if max_kw <= 0 else max(0.0, min(float(max_kw), ent_max)), 3)
        try:
            await self.hass.services.async_call(
                "number", "set_value",
                {"entity_id": entity, "value": value},
                blocking=True,
            )
            _LOGGER.debug("Battery Arbitrage: force discharge power → %.3f kW", value)
        except Exception as err:
            _LOGGER.error("Failed to set force discharge power: %s", err)

    async def _send_mode_notification(
        self, old_mode: str, new_mode: str, reason: str
    ) -> None:
        """Fire a persistent HA notification when the operating mode changes."""
        _MODE_NAMES = {
            MODE_NORMAL: "Self-use",
            MODE_EXPORTING: "Exporting",
            MODE_GRID_CHARGING: "Grid charging",
            MODE_DISABLED: "Disabled",
        }
        old_name = _MODE_NAMES.get(old_mode, old_mode)
        new_name = _MODE_NAMES.get(new_mode, new_mode)
        title = f"Solar AI: {new_name}"
        message = reason or f"Mode changed from {old_name} to {new_name}"
        try:
            await self.hass.services.async_call(
                "persistent_notification", "create",
                {
                    "title": title,
                    "message": message,
                    "notification_id": "battery_arbitrage_mode",
                },
                blocking=False,
            )
        except Exception as err:
            _LOGGER.warning("Failed to send mode notification: %s", err)

    async def _evcc_post(self, session: aiohttp.ClientSession, base_url: str, path: str) -> bool:
        """POST to EVCC. Returns True when EVCC accepted the request."""
        try:
            async with session.post(f"{base_url}{path}", timeout=aiohttp.ClientTimeout(total=5)) as resp:
                if resp.status >= 400:
                    _LOGGER.warning("EVCC POST %s returned %s", path, resp.status)
                    return False
                return True
        except Exception as err:
            _LOGGER.error("EVCC POST %s failed: %s", path, err)
            return False

    # ------------------------------------------------------------------ #
    # Learning models                                                       #
    # ------------------------------------------------------------------ #

    def get_ev_charge_probability(self) -> float:
        """Return the learned EV charging probability for the current hour (0–1)."""
        hour = datetime.now().hour
        hourly = self._stored.get("ev_charge_hourly", [0.0] * 24)
        if len(hourly) < 24:
            return 0.0
        return hourly[hour]

    def get_season_mode(self) -> tuple[bool, float]:
        """Return (is_summer, solar_28d_avg_kwh_per_day).

        is_summer = True when 28-day avg daily solar >= SEASON_SOLAR_THRESHOLD_KWH.
        Defaults to winter (conservative) until 7 days of history are available.
        """
        daily = self._stored.get("solar_daily_kwh", [])
        if len(daily) < 7:
            return False, 0.0
        avg = round(statistics.mean(daily[-SOLAR_DAILY_SAMPLES_MAX:]), 2)
        return avg >= SEASON_SOLAR_THRESHOLD_KWH, avg

    def _update_ev_charge_learning(self, ev_charge_power_w: float) -> None:
        """Exponentially update the learned EV charging probability for the current hour."""
        is_charging = ev_charge_power_w > self._ev_charge_threshold_w()
        hour = datetime.now().hour
        hourly: list[float] = self._stored.setdefault("ev_charge_hourly", [0.0] * 24)
        while len(hourly) < 24:
            hourly.append(0.0)
        hourly[hour] = round(
            (1 - EV_LEARNING_ALPHA) * hourly[hour]
            + EV_LEARNING_ALPHA * (1.0 if is_charging else 0.0),
            4,
        )

    def _update_ev_max_kw(self, ev_charge_power_w: float) -> None:
        """Learn the EV's maximum AC charge rate from high-power sessions.

        Only updates when EVCC is delivering at ≥ EV_MAX_KW_HIGH_POWER_FRACTION of
        the current learned max — meaning the car or charger (not solar surplus) is
        the bottleneck.  Solar-throttled sessions are ignored, so the learned value
        stays valid year-round regardless of seasonal solar availability.

        Hard ceiling: grid_max_kw — physically impossible to charge faster than the
        breaker allows.
        """
        if ev_charge_power_w <= self._ev_charge_threshold_w():
            return
        rate_kw = ev_charge_power_w / 1000.0
        current_max = float(self._stored.get("ev_max_kw", 0.0))
        grid_max = float(self._stored.get("grid_max_kw", GRID_MAX_KW))

        # Only learn from sessions at or near full speed
        threshold_kw = current_max * EV_MAX_KW_HIGH_POWER_FRACTION
        if current_max > 0 and rate_kw < threshold_kw:
            return  # Solar-throttled session — skip

        # Hard physical ceiling
        clamped = min(rate_kw, grid_max)
        self._stored["ev_max_kw"] = round(
            (1 - EV_MAX_KW_LEARNING_ALPHA) * current_max + EV_MAX_KW_LEARNING_ALPHA * clamped,
            3,
        )

    @staticmethod
    def _house_load_kw(
        home_power_w: float, ev_charge_power_w: float, evcc_charge_w: float,
        live_source: str,
    ) -> float:
        """House load (kW) without the car.

        v1.23.5 — in EVCC live-data mode homePower comes from EVCC, which
        already leaves its loadpoints out (homePower = grid + PV + battery −
        charge power), so only a car EVCC does not see (the embedded OCPP
        server or the FoxESS Modbus charger) is subtracted. Subtracting the
        EVCC charge power again read the house load as too low, down to 0,
        while the car charged. In Hybrid and FoxESS-only mode homePower is the
        inverter's load, which includes every car.
        """
        car_in_home_w = float(ev_charge_power_w or 0)
        if live_source == LIVE_SOURCE_EVCC:
            car_in_home_w = max(0.0, car_in_home_w - float(evcc_charge_w or 0))
        return max(0.0, (float(home_power_w or 0) - car_in_home_w) / 1000)

    def _track_grid_energy(
        self, soc: float, capacity_kwh: float, buy_price: float, reliable: bool,
    ) -> None:
        """v1.30.2 — battery kWh bought from the grid and still stored, and
        their average buy price. A SoC rise during grid charging adds at the
        current buy price (solar charged in the same minutes counts as grid,
        the conservative side); any SoC fall takes grid energy first."""
        prev = self._grid_track_soc
        if not reliable or capacity_kwh <= 0:
            return
        self._grid_track_soc = soc
        if prev is None:
            return
        delta = (soc - prev) / 100.0 * capacity_kwh
        g = float(self._stored.get("grid_kwh", 0.0))
        cost = float(self._stored.get("grid_kwh_cost", 0.0))
        if delta > 0 and self._current_mode == MODE_GRID_CHARGING:
            cost = (g * cost + delta * buy_price) / (g + delta)
            g += delta
        elif delta < 0:
            g = max(0.0, g + delta)
        g = min(g, max(0.0, (soc - self._physical_floor_soc()) / 100.0 * capacity_kwh))
        self._stored["grid_kwh"] = round(g, 3)
        self._stored["grid_kwh_cost"] = round(cost, 4) if g > 0 else 0.0

    def _bridge_waits_for_prices(
        self, now: datetime, grid_slot_data: list, battery_soc: float,
        capacity_kwh: float, efficiency: float,
    ) -> bool:
        """v1.30.2 — whether the night bridge holds off until tomorrow's prices
        are published (NEXT_DAY_PRICES_LOCAL). Before then the known prices end
        at midnight, so a midday slot could look like the cheapest before the
        bridge ends when the night turns out cheaper. It waits only while the
        battery covers the house's forecast use until then."""
        if self._bridge_end is None or not grid_slot_data:
            return False
        prices_end = max(
            start + timedelta(hours=float(dur_h))
            for start, dur_h, *_rest in grid_slot_data
        )
        if prices_end >= self._bridge_end:
            return False
        local = now.astimezone()
        publish = local.replace(
            hour=NEXT_DAY_PRICES_LOCAL[0], minute=NEXT_DAY_PRICES_LOCAL[1],
            second=0, microsecond=0)
        if local >= publish:
            return False
        profile = self.get_house_load_profile(weekend=local.weekday() >= 5)
        need_kwh, t = 0.0, local
        while t < publish:
            step_end = min(publish, t.replace(minute=0, second=0, microsecond=0)
                           + timedelta(hours=1))
            need_kwh += profile[t.hour] * (step_end - t).total_seconds() / 3600.0
            t = step_end
        usable_kwh = max(0.0, (battery_soc - self._physical_floor_soc()) / 100.0
                         * capacity_kwh)
        return usable_kwh > need_kwh / max(efficiency, 0.5) ** 0.5

    def _bridge_worth_buying_kwh(
        self, now: datetime, usable_kwh: float, price_now: float,
        slot_prices: list[tuple[datetime, datetime, float]],
        efficiency: float, degradation_cost: float,
    ) -> float:
        """v1.31.3 — battery energy the night bridge buys at `price_now`.

        Walks the bridge's need in time order: the energy already in the
        battery covers the first hours. Of the rest, an hour counts only when
        its own import price is above `price_now` after the round trip and
        wear, the test _peak_cover_price_ok uses. An hour with no known price
        counts, as every hour did before. With every hour dearer this is the
        reserve less the usable energy, the shortfall before v1.31.3.
        """
        delivered_cost = price_now / max(efficiency, 0.5) + degradation_cost
        left = usable_kwh
        need = 0.0
        for start, dur_h, kwh in self._bridge_need_slots:
            if start + timedelta(hours=dur_h) <= now:
                continue
            covered = min(left, kwh)
            left -= covered
            rest = kwh - covered
            if rest <= 0.0:
                continue
            price = next((p for st, en, p in slot_prices if st <= start < en), None)
            if price is None or price > delivered_cost:
                need += rest
        return need

    @staticmethod
    def _shortfall_buy_wanted(
        until: datetime | None, now: datetime, shortfall_kwh: float,
        price_ok: bool,
    ) -> bool:
        """Whether a shortfall buy (night bridge, peak cover) runs this tick.

        v1.23.2 — a buy that has started (`until` set and not passed) runs
        until the shortfall is gone. Stopping once less than
        MIN_GRID_CHARGE_KWH was missing left that much unbought, and the house
        pulled the battery back over the threshold within minutes: a string of
        one-minute buys.
        """
        continuing = until is not None and now < until
        return price_ok and (
            shortfall_kwh >= MIN_GRID_CHARGE_KWH or continuing
        )

    def _update_house_load_hourly(
        self, base_load_kw: float, battery_soc: float | None = None,
    ) -> None:
        """Exponentially update the learned house load for the current hour of day.

        Builds a 24-slot daily load profile (kW per hour) that the day-ahead
        optimizer uses instead of the flat 24h average.  Uses the same EMA
        approach as EV charge learning so the profile adapts gradually to
        changes in usage habits over ~8 days per hour slot.

        Outlier guard (two layers):
        1. Hard ceiling: grid_max_kw — no real house load can exceed the breaker.
        2. Soft ceiling: once the model is warm, clamp to HOUSE_LOAD_OUTLIER_FACTOR ×
           the current estimate.  A 5× factor allows genuine large spikes (sauna,
           heat pump + oven simultaneously) while blocking sensor errors.
        """
        now = datetime.now()
        hour = now.hour
        # v1.23.2 — a peak-tariff hour that starts with the battery low is not
        # learned: the household rations its use then, and the forecast would
        # learn the rationed figure (see HOUSE_LOAD_PEAK_MIN_SOC). The decision
        # is taken on the hour's first tick and holds for the whole hour.
        if PEAK_TARIFF_FROM_HOUR <= hour < PEAK_TARIFF_TO_HOUR:
            hour_key = now.strftime("%Y-%m-%dT%H")
            if getattr(self, "_house_learn_hour_key", None) != hour_key:
                self._house_learn_hour_key = hour_key
                self._house_learn_hour_skip = (
                    battery_soc is not None and battery_soc < HOUSE_LOAD_PEAK_MIN_SOC
                )
            if self._house_learn_hour_skip:
                return
        # v0.46.0 — L1: update the profile for the current day type (weekday
        # Mon–Fri vs weekend Sat/Sun). Weekends have a different load shape
        # (later mornings, more daytime presence) that a single blended curve
        # smears out.
        key = "house_load_weekend" if now.weekday() >= 5 else "house_load_weekday"
        hourly: list[float] = self._stored.setdefault(key, [0.0] * 24)
        while len(hourly) < 24:
            hourly.append(0.0)
        current = hourly[hour]
        grid_max = float(self._stored.get("grid_max_kw", GRID_MAX_KW))
        # Layer 1 — hard physical ceiling
        clamped = max(0.0, min(base_load_kw, grid_max))
        # Layer 2 — soft outlier rejection (only when model is warm)
        if current >= HOUSE_LOAD_WARM_THRESHOLD_KW:
            clamped = min(clamped, current * HOUSE_LOAD_OUTLIER_FACTOR)
        hourly[hour] = round(
            (1 - HOUSE_LOAD_LEARNING_ALPHA) * current + HOUSE_LOAD_LEARNING_ALPHA * clamped,
            3,
        )
        self._record_house_load_hour(now, clamped)

    def _record_house_load_hour(self, now: datetime, load_kw: float) -> None:
        """v1.23.0 — accumulate the measured house load per local clock hour.

        Stored as {"YYYY-MM-DDTHH": [sum_kw, ticks]} so an hour's mean survives
        a restart. Entries older than HOUSE_LOAD_HISTORY_KEEP_DAYS are pruned.
        """
        # A house never draws exactly nothing: 0 kW is a missing reading, as on
        # the first learning tick after a restart, before live data arrives.
        if load_kw <= 0.0:
            return
        hours: dict = self._stored.setdefault("house_load_hours", {})
        key = now.strftime("%Y-%m-%dT%H")
        acc = hours.get(key) or [0.0, 0]
        hours[key] = [round(acc[0] + load_kw, 4), acc[1] + 1]
        if now.minute < 5:
            cutoff = (now - timedelta(days=HOUSE_LOAD_HISTORY_KEEP_DAYS)).strftime("%Y-%m-%dT%H")
            for k in [k for k in hours if k < cutoff]:
                del hours[k]

    def _house_hour_mean(self, day: date, hour: int) -> float | None:
        """Mean house load (kW) for a local day and hour, or None if too sparse."""
        acc = self._stored.get("house_load_hours", {}).get(f"{day.isoformat()}T{hour:02d}")
        if not acc or acc[1] < HOUSE_LOAD_MIN_TICKS_PER_HOUR:
            return None
        return acc[0] / acc[1]

    def get_house_load_profile(
        self, weekend: bool | None = None, now: datetime | None = None,
    ) -> list[float]:
        """Return the per-hour house load forecast (kW, 24 values) for the
        requested day type.

        v1.23.0 — each hour is a weighted mean of the same hour on the same day
        type over the last HOUSE_LOAD_WINDOW_DAYS of measured history (weight
        0.5^(age / HOUSE_LOAD_HALF_LIFE_DAYS)). An hour with fewer than
        HOUSE_LOAD_MIN_DAYS same-type days uses all days in the window; with
        fewer still, it uses the EMA profile. Cached per hour, since the
        dynamic floor reads it once per forecast slot.
        """
        now = now or datetime.now()
        if weekend is None:
            weekend = now.weekday() >= 5
        cache_key = (bool(weekend), now.strftime("%Y-%m-%dT%H"))
        cache = getattr(self, "_house_profile_cache", None)
        if cache and cache[0] == cache_key:
            return list(cache[1])
        ema = self._ema_house_load_profile(weekend)
        today = now.date()
        days = [today - timedelta(days=k) for k in range(1, HOUSE_LOAD_WINDOW_DAYS + 1)]
        out: list[float] = []
        for h in range(24):
            same: list[tuple[float, float]] = []
            every: list[tuple[float, float]] = []
            for d in days:
                v = self._house_hour_mean(d, h)
                if v is None:
                    continue
                w = 0.5 ** ((today - d).days / HOUSE_LOAD_HALF_LIFE_DAYS)
                every.append((v, w))
                if (d.weekday() >= 5) == bool(weekend):
                    same.append((v, w))
            pick = same if len(same) >= HOUSE_LOAD_MIN_DAYS else every
            if len(pick) >= HOUSE_LOAD_MIN_DAYS:
                out.append(round(sum(v * w for v, w in pick) / sum(w for _, w in pick), 3))
            else:
                out.append(ema[h])
        self._house_profile_cache = (cache_key, list(out))
        return out

    def _house_today_factor(self, now: datetime | None = None) -> float:
        """v1.23.0 — same-day scaling for the rest of today's house load.

        From HOUSE_TODAY_CORRECTION_FROM_HOUR to _TO_HOUR: sqrt of measured /
        forecast load over the last HOUSE_TODAY_CORRECTION_SPAN_H complete
        hours, clamped. 1.0 outside that window or with missing hours.
        """
        now = now or datetime.now()
        if not (HOUSE_TODAY_CORRECTION_FROM_HOUR <= now.hour < HOUSE_TODAY_CORRECTION_TO_HOUR):
            return 1.0
        profile = self.get_house_load_profile(weekend=now.weekday() >= 5, now=now)
        actual = forecast = 0.0
        for h in range(now.hour - HOUSE_TODAY_CORRECTION_SPAN_H, now.hour):
            v = self._house_hour_mean(now.date(), h)
            if v is None:
                return 1.0
            actual += v
            forecast += profile[h]
        if forecast <= 0.0:
            return 1.0
        ratio = max(HOUSE_TODAY_CORRECTION_MIN, min(HOUSE_TODAY_CORRECTION_MAX, actual / forecast))
        return round(ratio ** 0.5, 3)

    def _peak_cover_kwh(self, now: datetime | None = None) -> float:
        """v1.23.2 — learned extra house energy (kWh) for the peak block.

        For each of the last HOUSE_LOAD_WINDOW_DAYS with every block hour
        measured: the block's load minus the forecast for that day type,
        floored at 0. Returns the PEAK_COVER_PERCENTILE of those excesses, or 0
        with fewer than PEAK_COVER_MIN_DAYS days. Hours skipped for a low
        battery (HOUSE_LOAD_PEAK_MIN_SOC) leave that day out. Cached per day.
        """
        now = now or datetime.now()
        local = now.astimezone() if now.tzinfo else now
        today = local.date()
        cache = getattr(self, "_peak_cover_cache", None)
        if cache and cache[0] == today:
            return cache[1]
        hours = range(PEAK_TARIFF_FROM_HOUR, PEAK_TARIFF_TO_HOUR)
        excess: list[float] = []
        for k in range(1, HOUSE_LOAD_WINDOW_DAYS + 1):
            d = today - timedelta(days=k)
            vals = [self._house_hour_mean(d, h) for h in hours]
            if any(v is None for v in vals):
                continue
            profile = self.get_house_load_profile(weekend=d.weekday() >= 5, now=local)
            excess.append(max(0.0, sum(vals) - sum(profile[h] for h in hours)))
        cover = 0.0
        if len(excess) >= PEAK_COVER_MIN_DAYS:
            s = sorted(excess)
            pos = (len(s) - 1) * PEAK_COVER_PERCENTILE / 100.0
            lo = int(pos)
            hi = min(lo + 1, len(s) - 1)
            cover = round(s[lo] + (s[hi] - s[lo]) * (pos - lo), 3)
        self._peak_cover_cache = (today, cover)
        return cover

    @staticmethod
    def _buy_window_limit(
        slots: list[tuple], shortfall_kwh: float, kwh_per_hour: float,
    ) -> float | None:
        """v1.24.0 — highest buy price a shortfall buy (night bridge, peak
        cover) accepts: the price of the last slot needed when the window's
        (start, dur_h, price) slots are taken cheapest first at `kwh_per_hour`,
        and at least the cheapest price plus (BRIDGE_PRICE_TOLERANCE − 1) of
        its size, so a negative price widens the window upward too. A slow
        (cold) battery needs more slots, so the window widens. None without
        slots."""
        if not slots:
            return None
        ordered = sorted(slots, key=lambda sl: sl[2])
        cheapest = ordered[0][2]
        limit = cheapest + abs(cheapest) * (BRIDGE_PRICE_TOLERANCE - 1.0)
        got = 0.0
        for _start, dur_h, price in ordered:
            if got >= shortfall_kwh:
                break
            limit = max(limit, price)
            got += kwh_per_hour * dur_h
            if kwh_per_hour <= 0.0:
                break
        return limit

    @staticmethod
    def _expected_buy_slots(
        qualifying: list[tuple], shortfall_kwh: float, kwh_per_hour: float,
    ) -> list[datetime]:
        """v1.23.2 — the qualifying (start, dur_h, price) slots, in time order,
        that a shortfall buy needs to cover `shortfall_kwh` at `kwh_per_hour`.
        With no known rate, only the first slot is returned."""
        out: list[datetime] = []
        got = 0.0
        for start, dur_h, _price in sorted(qualifying, key=lambda p: p[0]):
            if out and got >= shortfall_kwh:
                break
            out.append(start)
            got += kwh_per_hour * dur_h
            if kwh_per_hour <= 0.0:
                break
        return out

    @staticmethod
    def _peak_cover_price_ok(
        price_now: float, window_limit: float | None, during: list[float],
        efficiency: float, degradation_cost: float,
    ) -> bool:
        """v1.23.2 — whether buying now for the peak block pays.

        The price must be inside the buy window before the block
        (`window_limit`, from _buy_window_limit; v1.24.0), and a kWh bought
        now and delivered in the block (price / round-trip efficiency + wear)
        must cost less than the block's average price.
        """
        if window_limit is None or not during:
            return False
        delivered_cost = price_now / max(efficiency, 0.5) + degradation_cost
        return (
            price_now <= window_limit
            and delivered_cost < sum(during) / len(during)
        )

    def _clear_peak_cover(self) -> None:
        self._peak_start = None
        self._peak_end = None
        self._peak_need_kwh = 0.0
        self._peak_pre_deltas = []
        self._peak_sun_end = None
        self._peak_pre_deltas_median = []
        self._peak_sun_slots = []

    def _size_peak_cover(
        self, now: datetime, slots: list[tuple], eff: float,
        median_solar_kw: dict | None = None,
    ) -> None:
        """v1.23.2 — size the next peak block for the peak-cover buy.

        Sets _peak_start / _peak_end, _peak_need_kwh (battery energy the block
        needs: house load net of solar, inverter standby and the learned cover)
        and _peak_pre_deltas (the battery's forecast change per slot from now to
        the block). Leaves them cleared while the block is running or when the
        forecast does not reach its end. `slots` are the dynamic floor's
        (start, house_kw, dur_h, solar_covers, charge_here, solar_kw).

        v1.31.3 — also sets _peak_sun_end and _peak_pre_deltas_median from
        `median_solar_kw` (slot start -> median forecast kW). The slots' own
        solar is the low Solcast estimate on an uncertain day: right for sizing
        what the battery must hold, but too low for judging how much of a buy
        the sun would have filled anyway.
        """
        local = now.astimezone()
        if PEAK_TARIFF_FROM_HOUR <= local.hour < PEAK_TARIFF_TO_HOUR:
            return
        start = local.replace(hour=PEAK_TARIFF_FROM_HOUR, minute=0, second=0, microsecond=0)
        if start <= local:
            start += timedelta(days=1)
        end = start.replace(hour=PEAK_TARIFF_TO_HOUR)
        se = eff ** 0.5
        deltas: list[float] = []
        deltas_median: list[float] = []
        block_kwh = 0.0
        reached = start
        sun_end = None
        sun_slots: list[tuple[datetime, datetime]] = []
        for st, house_kw, dur_h, _covers, _charge, solar_kw in slots:
            if st >= end:
                break
            if st < start:
                net = (solar_kw - house_kw) * dur_h
                deltas.append(net * se if net > 0 else net / se)
                median_kw = (median_solar_kw or {}).get(st, solar_kw)
                net = (median_kw - house_kw) * dur_h
                deltas_median.append(net * se if net > 0 else net / se)
                if median_kw > house_kw:
                    sun_end = st + timedelta(hours=dur_h)
                    sun_slots.append((st, sun_end))
            else:
                block_kwh += max(0.0, house_kw - solar_kw) * dur_h
                reached = st + timedelta(hours=dur_h)
        if reached < end:
            return
        block_h = PEAK_TARIFF_TO_HOUR - PEAK_TARIFF_FROM_HOUR
        self._peak_start = start
        self._peak_end = end
        self._peak_need_kwh = (
            block_kwh + INVERTER_STANDBY_KW * block_h + self._peak_cover_kwh(now)
        ) / se * self._coverage_factor()
        self._peak_pre_deltas = deltas
        self._peak_sun_end = sun_end
        self._peak_pre_deltas_median = deltas_median
        self._peak_sun_slots = sun_slots

    def _peak_wait_for_sun(
        self, now: datetime, shortfall_kwh: float, usable_kwh: float,
        max_usable_kwh: float, price_now: float, kwh_per_hour: float,
        after_sun: list[tuple], sun_sell: list[float],
    ) -> bool:
        """v1.31.3 — whether peak cover waits until the sun is done.

        Of the shortfall X, the median forecast says the sun fills a part f
        before the block. Buying X now costs X x price_now, and the sun it
        pushes out is sold at the average sell price s of the sun hours:
        X x (price_now - f x s), s over the median-surplus slots. Waiting lets the sun fill its part and buys
        the rest after it, at the price of the cheapest post-sun slots that
        hold it (`after_sun`, (start, dur_h, price)): X x (1 - f) x p_after.
        It waits only when that is cheaper and the post-sun slots can hold
        the rest. When the night costs less than the sun sells for, buying at
        night is right even if the sun is pushed out; when it costs more,
        waiting is.
        """
        if (self._peak_start is None or now >= self._peak_start or shortfall_kwh <= 0.0
                or self._peak_sun_end is None or now >= self._peak_sun_end
                or not after_sun or not sun_sell or kwh_per_hour <= 0.0):
            return False
        median_short = self._peak_shortfall_kwh(
            usable_kwh, max_usable_kwh, self._peak_pre_deltas_median)
        f = min(1.0, max(0.0, (shortfall_kwh - median_short) / shortfall_kwh))
        rest_kwh = (1.0 - f) * shortfall_kwh
        if rest_kwh > kwh_per_hour * sum(dur_h for _st, dur_h, _p in after_sun):
            return False
        p_after = self._buy_window_limit(after_sun, rest_kwh, kwh_per_hour)
        if p_after is None:
            return False
        s = sum(sun_sell) / len(sun_sell)
        return (1.0 - f) * p_after < price_now - f * s

    def _peak_shortfall_kwh(
        self, usable_kwh: float, max_usable_kwh: float,
        pre_deltas: list[float] | None = None,
    ) -> float:
        """v1.23.2 — battery energy missing at the start of the peak block:
        the need minus what the battery holds then, walking today's usable
        energy through the forecast slots before the block (bounded by empty
        and full).

        v1.31.3 — counted only up to what a buy now can still add at the
        block: the level the walk reaches from a full battery. When the sun
        fills the battery before the block, a buy now raises nothing at 17:00
        and only takes the sun's room. A need above the battery's size used
        to count as short even at 100 %, so it bought whatever the sun did.
        """
        if self._peak_start is None:
            return 0.0

        def _reach(e: float) -> float:
            for d in (self._peak_pre_deltas if pre_deltas is None else pre_deltas):
                e = min(max_usable_kwh, max(0.0, e + d))
            return e

        return max(0.0, min(self._peak_need_kwh, _reach(max_usable_kwh)) - _reach(usable_kwh))

    def _update_house_forecast_scorecard(self, now: datetime | None = None) -> None:
        """v1.23.0 — evening forecast scorecard.

        At HOUSE_SCORECARD_FROM_HOUR the forecast for the rest of the day is
        logged for the current method (with the same-day correction) and the
        EMA profile; the measured evening is filled in once the day is over.
        """
        now = now or datetime.now()
        log: dict = self._stored.setdefault("house_forecast_log", {})
        today = now.date()
        hours = range(HOUSE_SCORECARD_FROM_HOUR, 24)
        key = today.isoformat()
        if now.hour == HOUSE_SCORECARD_FROM_HOUR and key not in log:
            weekend = now.weekday() >= 5
            profile = self.get_house_load_profile(weekend=weekend, now=now)
            ema = self._ema_house_load_profile(weekend)
            factor = self._house_today_factor(now)
            log[key] = {
                "new": round(sum(profile[h] for h in hours) * factor, 3),
                "old": round(sum(ema[h] for h in hours), 3),
            }
        for k, entry in log.items():
            if "actual" in entry or k >= key:
                continue
            d = date.fromisoformat(k)
            vals = [self._house_hour_mean(d, h) for h in hours]
            entry["actual"] = (
                None if any(v is None for v in vals) else round(sum(vals), 3)
            )
        cutoff = (today - timedelta(days=HOUSE_SCORECARD_KEEP_DAYS)).isoformat()
        for k in [k for k in log if k < cutoff]:
            del log[k]

    def get_house_forecast_summary(self) -> dict:
        """v1.23.0 — mean absolute evening error (kWh) of both methods over
        the last HOUSE_SCORECARD_WINDOW scored evenings."""
        log: dict = self._stored.get("house_forecast_log", {})
        scored = [
            (k, e) for k, e in sorted(log.items())
            if e.get("actual") is not None and "new" in e and "old" in e
        ][-HOUSE_SCORECARD_WINDOW:]
        if not scored:
            return {"house_forecast_mae_new": None, "house_forecast_mae_old": None,
                    "house_forecast_samples": 0, "house_forecast_recent": []}
        n = len(scored)
        return {
            "house_forecast_mae_new": round(sum(abs(e["new"] - e["actual"]) for _, e in scored) / n, 3),
            "house_forecast_mae_old": round(sum(abs(e["old"] - e["actual"]) for _, e in scored) / n, 3),
            "house_forecast_samples": n,
            "house_forecast_recent": [
                {"date": k, "new": e["new"], "old": e["old"], "actual": e["actual"]}
                for k, e in scored[-7:]
            ],
        }

    def _ema_house_load_profile(self, weekend: bool | None = None) -> list[float]:
        """Return the EMA-learned per-hour house load profile (kW, 24 values)
        for the requested day type (v0.46.0 — L1). Fallback for
        `get_house_load_profile` and the scorecard's comparison baseline.

        `weekend=None` selects today's type. Each hour falls back, in order, to:
        its own learned value → the legacy combined profile → the other day
        type → the short-term rolling average — so the optimizer always has a
        reasonable estimate even before the split profiles have warmed up.
        """
        if weekend is None:
            weekend = datetime.now().weekday() >= 5
        key = "house_load_weekend" if weekend else "house_load_weekday"
        other_key = "house_load_weekday" if weekend else "house_load_weekend"
        profile = list(self._stored.get(key, [0.0] * 24))
        legacy = list(self._stored.get("house_load_hourly", [0.0] * 24))
        other = list(self._stored.get(other_key, [0.0] * 24))
        for src in (profile, legacy, other):
            while len(src) < 24:
                src.append(0.0)
        load_history = self._stored.get("load_history", [])
        fallback = _rolling_mean(load_history, VACATION_SHORT_WINDOW) if load_history else 0.5
        out: list[float] = []
        for h in range(24):
            v = profile[h]
            if v <= 0.0:
                v = legacy[h] if legacy[h] > 0.0 else (other[h] if other[h] > 0.0 else fallback)
            out.append(round(v, 3))
        return out

    def _predict_house_load_window(
        self, now: datetime, hours: float, vacation_mode: bool, load_2h: float,
    ) -> float:
        """Predict house energy (kWh) over the next `hours` (v0.47.5).

        Uses the learned weekday/weekend **hourly profile** for the daily shape
        — so a short-term spike is not extrapolated across the whole day (the
        old `load_2h × 1.1 × 24` blew a 2-hour evening peak up into roughly
        twice the real daily consumption). A bounded recent-activity scaler keeps it responsive: if the last
        two hours ran hotter than the profile expects for the current hour, the
        whole-day estimate is nudged up, clamped to ±, so genuine busy days
        still register without a single spike dominating.
        """
        if vacation_mode:
            # Away: the normal profile doesn't apply — track the (low) live load.
            return round(max(load_2h, 0.05) * hours, 3)
        total = 0.0
        cur = now.astimezone()
        remaining = float(hours)
        while remaining > 1e-6:
            step = min(1.0, remaining)
            total += self.get_house_load_profile(weekend=cur.weekday() >= 5)[cur.hour] * step
            cur = cur + timedelta(hours=step)
            remaining -= step
        # Bounded recent-activity scaler (last 2 h vs the profile's value for the
        # current hour) — responsive but a transient spike can't run away.
        local = now.astimezone()
        typical_now = self.get_house_load_profile(weekend=local.weekday() >= 5)[local.hour]
        if load_2h > 0 and typical_now > 0.05:
            total *= max(0.8, min(1.4, load_2h / typical_now))
        return round(total, 3)

    # ── Dynamic self-learning discharge floor (v0.47.0 — C) ───────────────
    def _bridge_solar_kw(self, slot_start: datetime, median_kw: float) -> float:
        """Solar to plan the dark bridge on: the pessimistic figure when Solcast
        is unsure about this slot, else the median it already uses.

        v1.18.0 — Solcast publishes a 10th and 90th percentile beside every
        median. On a settled day the 10th sits close to the median; on a day
        whose cloud outcome is open it can be a third of it, and the day's own
        confidence figure drops with it. Planning the night reserve on the
        median of a day like that is what empties the battery by morning, so
        for the bridge — and only the bridge — the low estimate is used once
        the gap is wide enough to mean something (SOLAR_P10_TRUST_RATIO). The
        DP's trade economics stay on the median: it is the better expectation,
        and buying decisions there are re-solved every 15 minutes anyway.
        """
        if median_kw <= 0:
            return median_kw
        p10_w = self._solar_p10_w_by_start.get(slot_start.isoformat())
        if p10_w is None:
            return median_kw
        p10_kw = max(0.0, float(p10_w) / 1000.0)
        if p10_kw >= SOLAR_P10_TRUST_RATIO * median_kw:
            return median_kw
        return p10_kw

    def _night_refill_credit(
        self, now: datetime, slots: list[tuple], start_idx: int,
        bridge_end: datetime, eff: float, refill: dict | None,
    ) -> tuple[float, float]:
        """v1.24.0 — battery energy (kWh) the night top-up can buy back before
        `bridge_end` at a price that beats selling it now, and the house energy
        needed before the first such slot. (0, 0) without inputs or when no
        buy-back pays.

        A buy-back slot pays when sell × √eff − buy / √eff − wear > 0, per kWh
        in the battery, and sell − buy / √eff reaches the user's minimum
        arbitrage spread. Its capacity is the sustained charge rate for the
        current battery temperature, limited by the grid import limit less the
        house's forecast use and the car's expected draw in that hour.
        `slots` are the dynamic floor's (start, house_kw, dur_h, solar_covers,
        charge_here, solar_kw).
        """
        if not refill:
            return 0.0, 0.0
        se = eff ** 0.5
        sell = float(refill.get("sell", 0.0))
        wear = float(refill.get("wear", 0.0))
        rate = float(refill.get("rate_kw", 0.0))
        if sell <= 0.0 or rate <= 0.0:
            return 0.0, 0.0
        # Pays after losses and wear, and beats the buy-back by the user's
        # minimum arbitrage spread (same measure as the optimiser's
        # grid_spread_ok: sell − buy / √eff).
        max_buy = min((sell * se - wear) * se,
                      (sell - float(refill.get("min_spread", 0.0))) * se)
        ev_kw = refill.get("ev_kw_by_hour") or [0.0] * 24
        grid_room = float(refill.get("grid_max_kw", 0.0)) - GRID_SAFETY_MARGIN_KW
        paying = [
            (st, dur, p) for st, dur, p in refill.get("slots", [])
            if st + timedelta(hours=dur) > now and st < bridge_end and p < max_buy
        ]
        if not paying:
            return 0.0, 0.0
        # The night top-up buys cheapest first (_buy_window_limit), so the
        # credit takes the paying slots in the same order until they cover the
        # night's need, and the house runs on the battery until the earliest
        # of the chosen slots, not until the first paying one.
        night_need = sum(
            (max(0.0, house_kw - solar_kw) + INVERTER_STANDBY_KW) * dur_h
            for _st, house_kw, dur_h, _c, _ch, solar_kw in slots[start_idx:]
            if _st < bridge_end
        ) / se
        house_by_hour = self.get_house_load_profile()
        credit = 0.0
        chosen: list[datetime] = []
        for st, dur, _p in sorted(paying, key=lambda sl: sl[2]):
            if credit >= night_need:
                break
            h = st.astimezone().hour
            room = grid_room - house_by_hour[h] - ev_kw[h]
            add = max(0.0, min(rate, room)) * dur * se
            if add > 0.0:
                credit += add
                chosen.append(st)
        if not chosen:
            return 0.0, 0.0
        first = min(chosen)
        need = 0.0
        for st, house_kw, dur_h, _covers, _charge, solar_kw in slots[start_idx:]:
            if st >= first:
                break
            need += (max(0.0, house_kw - solar_kw) + INVERTER_STANDBY_KW) * dur_h
        self._refill_buy_price = min(p for _st, _d, p in paying)
        return credit, need / se

    def _compute_dynamic_floor_soc(
        self, *, now: datetime, capacity_kwh: float, efficiency: float,
        solar_slot_data: list, grid_charge_kw: float, refill: dict | None = None,
    ) -> float | None:
        """Discharge floor that reserves enough SoC to run the house through the
        next *dark bridge* — the upcoming stretch where solar doesn't cover the
        house — until solar covers it again, *net of* any grid-charge the
        optimiser has planned to put back during the bridge, times a learned
        safety margin. Returns SoC %, clamped to the health band, or None if
        inputs are thin.

        v0.47.1 fix: the reserve is computed for the *next bridge* (e.g.
        tonight's sunset→sunrise), NOT "from now". Otherwise, during the day or
        before sunset the next refill is ~now, the reserve collapses to ~0, and
        the floor clamps to the minimum — which would let the pre-sunset export
        over-deplete the battery before the night even starts. The reserve is
        added on top of the hardware minimum SoC (the battery only delivers down
        to that floor), so the returned floor = hardware_floor + reserve%.

        v0.53.0 fix: only *solar covering the house* ends the dark bridge. A
        planned grid-charge no longer counts as a "refill" that ends it — it is
        instead credited for the energy it actually puts back (charge power ×
        planned hours), so a token charge offsets almost nothing and the floor
        stays high enough to protect the night, while a genuine multi-hour cheap
        charge offsets a lot and lets more be exported. The old binary treatment
        let any planned charge — even a 10-minute one — dissolve the whole
        bridge, dropping the floor to the bare minimum and letting the evening
        export sell the SoC the house needed overnight (drain to ~11 %).
        """
        # v1.17.0 — the bridge this call sizes, cleared first so an early return
        # cannot leave a stale one behind for the overnight bridge buy.
        self._bridge_reserve_kwh = 0.0
        self._bridge_end = None
        self._bridge_need_slots = []
        self._bridge_solar_surplus_kwh = 0.0
        self._refill_buy_price = None
        # Until a full night reserve is sized below, a sale needs the spread.
        self._floor_grid_credited = True
        self._clear_peak_cover()
        self._floor_schedule = []

        if capacity_kwh <= 0 or not solar_slot_data:
            return None

        onset = float(DYNAMIC_FLOOR_SOLAR_ONSET_FACTOR)

        # Planned grid-charge slot start times from the optimiser plan.
        planned_charge_dts: list = []
        for ps in (self._optimizer_plan or []):
            if ps.get("action") == "CHARGE":
                try:
                    planned_charge_dts.append(datetime.fromisoformat(ps["iso"]))
                except (ValueError, KeyError, TypeError):
                    pass

        # Build future slots: (start, house_kw, dur_h, solar_covers, charge_here).
        # solar_covers is the ONLY thing that ends the bridge; charge_here is
        # tracked separately so the planned-charge energy can be netted off.
        slots: list[tuple] = []
        median_solar_kw: dict = {}
        for s in solar_slot_data:
            slot_start, dur_h = s[0], s[1]
            # include the slot currently in progress + all future ones
            if (slot_start - now).total_seconds() < -900:
                continue
            loc = slot_start.astimezone()
            house_kw = self.get_house_load_profile(weekend=loc.weekday() >= 5)[loc.hour]
            # v0.60.1 — correct the forecast by the learned per-hour accuracy
            # factor. Using the raw (often optimistic) forecast here made the
            # floor think solar covered the house earlier than it really
            # would, shortening the dark bridge and under-reserving for the
            # night.
            # v0.75.13 — now uses get_solar_confidence_factor_for_hour, the
            # same confidence-percentile mechanism _dp_solve's _slot_factor
            # already used (this comment used to claim the two matched
            # "exactly" — they hadn't, since v0.44.0 upgraded the DP's copy
            # and left this one on the plain median). At the default 50th
            # percentile this is numerically identical to before; lowering
            # solar_confidence_pct now makes the floor more conservative too,
            # not just the DP's own price plan.
            # v1.24.4 — pick median or p10 on Solcast's own raw figures, then
            # apply the learned correction to whichever is used. Comparing the
            # raw p10 with the corrected median, and returning it uncorrected,
            # moved the 60 % test with the hour's correction factor.
            solar_kw = self._bridge_solar_kw(slot_start, s[4] / 1000.0)
            solar_kw *= self.get_solar_confidence_factor_for_hour(loc.hour)
            median_solar_kw[slot_start] = (
                s[4] / 1000.0 * self.get_solar_confidence_factor_for_hour(loc.hour))
            solar_covers = house_kw > 0 and solar_kw >= onset * house_kw
            slot_end = slot_start + timedelta(hours=float(dur_h))
            charge_here = any(slot_start <= pc < slot_end for pc in planned_charge_dts)
            slots.append((slot_start, house_kw, float(dur_h), solar_covers, charge_here, solar_kw))

        if not slots:
            return None

        # v1.15.1 — the reserve sits on top of the SoC the battery actually
        # stops delivering at, which is the inverter's own on-grid Min-SoC, not
        # the DYNAMIC_FLOOR_MIN_SOC constant this used to assume. That constant
        # is 20 while a typical setting is 10-13, so the base was over-stated
        # and every computed floor came out several points too high — holding
        # back battery that was in fact available.
        hw_floor = self._physical_floor_soc()

        self._size_peak_cover(now, slots, max(efficiency, 0.5), median_solar_kw)

        # Next bridge = first upcoming slot where solar does NOT cover the house.
        start_idx = next((i for i, x in enumerate(slots) if not x[3]), None)
        if start_idx is None:
            # Solar covers the house across the whole horizon — no bridge.
            # Nothing to hold for a night: energy above the floor is solar.
            self._floor_grid_credited = False
            return hw_floor

        # Across the dark bridge (until solar covers the house again, or the
        # horizon cap): sum the house energy consumed and the grid-charge hours
        # planned within it.
        #
        # v0.75.13 — house energy is now netted against that slot's own solar
        # (max(0, house_kw - solar_kw)) instead of reserving the full house
        # load for every slot until the onset threshold trips. Before, a slot
        # where solar was already covering 60% of house load — mid dawn-ramp,
        # not yet at the DYNAMIC_FLOOR_SOLAR_ONSET_FACTOR threshold that ends
        # the bridge — was reserved at 100% anyway, over-sizing the floor
        # exactly through the highest-value morning hours. This only changes
        # how much is reserved WITHIN the bridge; the onset threshold that
        # decides when the bridge ENDS (solar_covers, used for the break
        # below) is completely unchanged, so the specific past incident that
        # threshold was raised to fix (the bridge ending too early at first
        # light) isn't touched by this change. And solar_kw here is already
        # the confidence-percentile-corrected value (v0.75.13, see
        # get_solar_confidence_factor_for_hour above) — not the raw
        # forecast — so netting it stays exactly as conservative as the user
        # already set solar_confidence_pct to be.
        # v1.17.1 — solar surplus expected BEFORE the bridge starts: the next
        # chance to fill the battery from sun rather than from the grid. Net of
        # the house, which the sun serves first. The overnight bridge buy uses
        # it to decide whether buying now is needed at all.
        self._bridge_solar_surplus_kwh = sum(
            max(0.0, s[5] - s[1]) * s[2] for s in slots[:start_idx]
        )

        bridge_house_kwh = 0.0
        bridge_charge_h = 0.0
        bridge_h = 0.0
        bridge_slot_house: list[tuple[datetime, float, float]] = []
        bridge_end = slots[-1][0] + timedelta(hours=float(slots[-1][2]))
        for i in range(start_idx, len(slots)):
            _st, house_kw, dur_h, solar_covers, charge_here, solar_kw = slots[i]
            if i > start_idx and solar_covers:
                bridge_end = _st
                break
            if bridge_h >= DYNAMIC_FLOOR_REFILL_MAX_H:
                bridge_end = _st
                break
            bridge_house_kwh += max(0.0, house_kw - solar_kw) * dur_h
            bridge_slot_house.append((_st, dur_h, max(0.0, house_kw - solar_kw) * dur_h))
            if charge_here:
                bridge_charge_h += dur_h
            bridge_h += dur_h

        eff = max(efficiency, 0.5)
        # v0.61.0 — a safety factor on the deterministic reserve, NOT the old
        # self-learning integrator (which ratcheted on noise and was poisoned by
        # post-restart SoC=0 reads → pegged the floor at the 85% cap). v0.61.x
        # step 2: this is the empirical percentile (default 80, v0.75.14 —
        # user-configurable via 'Reserve percentile') of the overnight
        # house-load forecast error over clean nights once warm, clamped to a
        # sane band, falling back to the fixed factor until then — so it adapts
        # to this house's variance but can never leave
        # [RESERVE_FACTOR_MIN, RESERVE_FACTOR_MAX].
        margin = max(self._reserve_factor(), self._coverage_factor())
        # Battery energy the house will draw over the bridge. Delivering
        # bridge_house_kwh (house-side kWh) from energy ALREADY in the battery
        # costs only the ONE-WAY discharge leg, not the full round trip — the
        # energy is already stored, whichever way it got there. v1.10.6 — use
        # eff**0.5 to match the DP optimiser's own split (discharge_eff =
        # efficiency ** 0.5); dividing by the full round-trip eff over-reserved
        # the floor by ~4%.
        # v1.17.0 — plus the inverter's own overhead across the bridge. The house
        # meter does not see it, so a reserve sized on house load alone is short
        # by ~0.07 kW × the length of the night (see INVERTER_STANDBY_KW).
        house_need_kwh = (
            bridge_house_kwh + INVERTER_STANDBY_KW * bridge_h) / (eff ** 0.5)
        # Energy a planned grid-charge actually returns to the battery over the
        # bridge (one-way CHARGE leg → eff**0.5, v1.10.6, same DP consistency
        # as above). Credited in PROPORTION to how long it runs — a token
        # charge offsets almost nothing, a real multi-hour cheap charge offsets
        # a lot. grid_charge_kw is the continuously-learned *sustained* charge
        # rate (mean of real samples, not the p90 peak), so the credit reflects
        # what a planned charge realistically delivers. 0 → no credit, which is
        # the safe/conservative direction.
        charge_kwh = max(0.0, float(grid_charge_kw)) * bridge_charge_h * (eff ** 0.5)
        reserve_kwh = max(0.0, house_need_kwh - charge_kwh) * margin
        # v1.24.0 — sell-and-buy-back credit. Energy the night top-up can buy
        # back before it is needed, at a price below what selling it now earns
        # after losses and wear, does not have to stay in the battery. The
        # house's use until the first such buy-back slot always does.
        refill_kwh, need_before_refill_kwh = self._night_refill_credit(
            now, slots, start_idx, bridge_end, eff, refill)
        if refill_kwh > charge_kwh:
            reserve_kwh = max(
                need_before_refill_kwh, house_need_kwh - refill_kwh) * margin
        # The battery only delivers down to the hardware minimum SoC, so the
        # reserve must sit ON TOP of it: export floor = hardware_floor +
        # reserve%. Otherwise only (floor − hardware_floor) would actually be
        # usable overnight.
        floor_soc = hw_floor + reserve_kwh / capacity_kwh * 100.0
        # v1.30.3 — the floor at each later slot of the bridge: the reserve
        # less the house's use from now until that slot. The optimiser planned
        # with today's floor for the whole night, so energy freed as the night
        # went on looked sellable only at once — it sold at 01:00 for 1.31
        # instead of waiting for the morning price.
        # Only without grid credits: a planned charge or a buy-back credit
        # lowers the reserve only until it has happened, so a schedule built on
        # it would fall too early; the flat floor stays in that case.
        used_kwh = 0.0
        for i, (st, house_kw, dur_h, _covers, _charge, solar_kw) in enumerate(slots):
            if charge_kwh > 0.0 or refill_kwh > charge_kwh or st >= bridge_end:
                break
            left_kwh = max(0.0, reserve_kwh - used_kwh / (eff ** 0.5) * margin)
            self._floor_schedule.append((
                st, min(st + timedelta(hours=float(dur_h)), bridge_end),
                min(float(DYNAMIC_FLOOR_MAX_SOC),
                    hw_floor + left_kwh / capacity_kwh * 100.0)))
            if i >= start_idx:
                used_kwh += (max(0.0, house_kw - solar_kw) + INVERTER_STANDBY_KW) * dur_h
        # Grid buys counted against the reserve: energy above this floor is
        # refilled from the grid, so a sale needs the user's spread.
        # v1.30.1 — also when the reserve does not fit under the floor cap: the
        # night bridge then buys what the battery cannot hold, so energy above
        # the capped floor is bought back from the grid, not spare solar.
        self._floor_grid_credited = (
            charge_kwh > 0.0 or refill_kwh > charge_kwh
            or floor_soc > float(DYNAMIC_FLOOR_MAX_SOC))
        # v1.17.0 — publish the sized bridge for the overnight bridge buy. The
        # need is BEFORE the planned-charge credit: the buy decision is what
        # schedules that charge, so netting it off here would hide the shortfall
        # the moment a charge appeared in the plan.
        self._bridge_reserve_kwh = house_need_kwh * margin
        self._bridge_end = bridge_end
        # v1.31.3 — the same need slot by slot, so the bridge buy can weigh
        # each part against the price when it is used. Sums to the reserve.
        self._bridge_need_slots = [
            (st, dur_h, (kwh + INVERTER_STANDBY_KW * dur_h) / (eff ** 0.5) * margin)
            for st, dur_h, kwh in bridge_slot_house
        ]

        return min(float(DYNAMIC_FLOOR_MAX_SOC), floor_soc)

    def _update_daily_solar(self, pv_power_w: float) -> None:
        """Accumulate today's solar production; push to daily log when day rolls over."""
        today = datetime.now().date().isoformat()
        prev_date = self._stored.get("solar_today_date", "")
        if prev_date != today:
            if prev_date:  # Don't push on very first run
                daily: list[float] = self._stored.setdefault("solar_daily_kwh", [])
                daily.append(round(self._stored.get("solar_today_kwh", 0.0), 3))
                if len(daily) > SOLAR_DAILY_SAMPLES_MAX:
                    del daily[: len(daily) - SOLAR_DAILY_SAMPLES_MAX]
            self._stored["solar_today_date"] = today
            self._stored["solar_today_kwh"] = 0.0
        kwh_this_tick = pv_power_w / 1000 * (LEARNING_TICK_INTERVAL_SECONDS / 3600)
        self._stored["solar_today_kwh"] = round(
            self._stored.get("solar_today_kwh", 0.0) + kwh_this_tick, 4
        )

    def _update_load_history(self, base_load_kw: float) -> None:
        history: list[float] = self._stored.setdefault("load_history", [])
        history.append(round(base_load_kw, 3))
        if len(history) > LOAD_HISTORY_MAX_SAMPLES:
            del history[: len(history) - LOAD_HISTORY_MAX_SAMPLES]

    # ── Overnight reserve-factor learning (v0.61.x step 2) ────────────────
    # Passively measures the overnight house-load forecast error (actual vs
    # profile-predicted core-night house energy) over CLEAN nights, then sizes
    # the reserve factor as a configurable percentile (default 80) of that
    # error — clamped, with the fixed factor as the fallback until warm.
    # Mirrors the _update_daily_solar
    # date-rollover pattern. base_load_kw already excludes the EV, so the EV
    # never contaminates the house-load measurement.
    def _overnight_window_key(self, now: datetime) -> str:
        """Return the night-id (date the evening started) when `now` is inside the
        core-night window, else "" (daytime). A night spanning midnight keeps one
        key so it accumulates as a single sample."""
        local = now.astimezone()
        h = local.hour
        if h >= OVERNIGHT_START_HOUR:
            return local.date().isoformat()
        if h < OVERNIGHT_END_HOUR:
            return (local.date() - timedelta(days=1)).isoformat()
        return ""

    def _update_overnight_reserve_learning(
        self, now: datetime, base_load_kw: float, soc_reliable: bool,
    ) -> None:
        cur_key = self._overnight_window_key(now)
        prev_key = self._stored.get("overnight_night_id", "")
        if prev_key != cur_key:
            if prev_key:  # a night just ended — finalize it
                self._finalize_overnight_sample()
            self._stored["overnight_night_id"] = cur_key
            self._stored["overnight_actual_kwh"] = 0.0
            self._stored["overnight_ticks"] = 0
            self._stored["overnight_dirty"] = False
        if not cur_key:
            return  # daytime — nothing to accumulate
        tick_h = LEARNING_TICK_INTERVAL_SECONDS / 3600.0
        self._stored["overnight_actual_kwh"] = round(
            self._stored.get("overnight_actual_kwh", 0.0) + max(0.0, base_load_kw) * tick_h, 4,
        )
        self._stored["overnight_ticks"] = self._stored.get("overnight_ticks", 0) + 1
        if not soc_reliable:
            self._stored["overnight_dirty"] = True

    def _finalize_overnight_sample(self) -> None:
        """Close the completed night: if it was clean and well-covered, append the
        actual/predicted house-energy ratio to the rolling window."""
        actual = float(self._stored.get("overnight_actual_kwh", 0.0))
        ticks = int(self._stored.get("overnight_ticks", 0))
        dirty = bool(self._stored.get("overnight_dirty", False))
        # Predicted core-night HOUSE energy from the learned hourly profile (kWh;
        # each profile entry is kW held for one hour). No efficiency term — both
        # sides are house-side energy, so it cancels in the ratio.
        profile = self.get_house_load_profile()
        hours = list(range(OVERNIGHT_START_HOUR, 24)) + list(range(0, OVERNIGHT_END_HOUR))
        predicted = sum(profile[h] for h in hours if 0 <= h < 24)
        if dirty or ticks < OVERNIGHT_MIN_TICKS or predicted < 0.5 or actual < 0.1:
            return  # not a clean, usable night
        ratio = actual / predicted
        if not (RESERVE_RATIO_SANE_LO <= ratio <= RESERVE_RATIO_SANE_HI):
            return  # wild outlier — drop
        samples: list[float] = self._stored.setdefault("overnight_ratio_samples", [])
        samples.append(round(ratio, 3))
        if len(samples) > OVERNIGHT_SAMPLES_MAX:
            del samples[: len(samples) - OVERNIGHT_SAMPLES_MAX]

    def _coverage_factor(self) -> float:
        """v1.31.0 — coverage of the house's forecast use: the 'Planned house
        use factor' slider (e.g. 1.20 = cover 120 % of the forecast). The
        optimiser already plans with it (_dp_solve); it now also sizes the buy
        before the 17-21 block and sets the lowest night-reserve margin, so the
        battery carries the same buffer through the evening and the night.
        1.0 changes nothing."""
        return max(1.0, float(self._stored.get(
            "planner_house_load_factor", DEFAULT_PLANNER_HOUSE_LOAD_FACTOR)))

    def _reserve_factor(self) -> float:
        """Effective reserve safety factor for the dynamic floor. Once warm, the
        empirical percentile (v0.75.14 — user-configurable via 'Reserve
        percentile', default 80) of clean-night forecast error, clamped to the
        safety band. Until then, the user-set 'Reserve safety factor' number
        (v0.66.0, default 1.3) — so the reserve can be tuned immediately (lower =
        sell more into peaks, higher = hold more for the night) before the data
        takes over."""
        samples: list[float] = self._stored.get("overnight_ratio_samples", [])
        if len(samples) < OVERNIGHT_MIN_NIGHTS:
            manual = float(self._stored.get(
                "reserve_factor_manual", DYNAMIC_FLOOR_RESERVE_FACTOR))
            return round(max(1.0, min(2.0, manual)), 3)
        pct = float(self._stored.get(
            "reserve_percentile_pct", DEFAULT_RESERVE_PERCENTILE_PCT)) / 100.0
        s = sorted(samples)
        k = (len(s) - 1) * pct
        lo = int(k)
        hi = min(lo + 1, len(s) - 1)
        p = s[lo] + (s[hi] - s[lo]) * (k - lo)
        # v1.10.6 — the lower clamp is user-configurable ("Minimum reserve
        # factor", default RESERVE_FACTOR_MIN=0.8). Set it to 1.0 to keep the
        # old conservative behaviour (never reserve below the predicted
        # overnight need); lower it to let the learned percentile free more
        # battery for evening peaks. It is the user's risk-tolerance knob.
        rmin = float(self._stored.get("reserve_factor_min", RESERVE_FACTOR_MIN))
        return round(max(rmin, min(RESERVE_FACTOR_MAX, p)), 3)

    def _blocked_sell_hours(self) -> set[int]:
        """Parse the user's 'Blocked sell hours' text (comma-separated hours of
        day, e.g. "20,21") into a set of ints (v0.66.0). Robust to whitespace and
        garbage; values outside 0–23 are ignored."""
        raw = str(self._stored.get("blocked_sell_hours", "") or "")
        hours: set[int] = set()
        for tok in raw.replace(";", ",").split(","):
            tok = tok.strip()
            if not tok:
                continue
            try:
                h = int(tok)
            except ValueError:
                continue
            if 0 <= h <= 23:
                hours.add(h)
        return hours

    async def toggle_blocked_sell_hour(self, hour: int) -> None:
        """Toggle one hour-of-day in the blocked-sell-hours set (v0.66.1) — backs
        the clickable hour grid on the dashboard via the
        battery_arbitrage.toggle_blocked_sell_hour service."""
        if not (0 <= hour <= 23):
            return
        hours = self._blocked_sell_hours()
        hours.discard(hour) if hour in hours else hours.add(hour)
        self._stored["blocked_sell_hours"] = ",".join(str(h) for h in sorted(hours))
        if self.hass:
            await self._store.async_save(self._stored)
            await self.async_request_refresh()

    def _update_vacation_mode(self, load_2h: float, load_28d: float) -> bool:
        counter: int = self._stored.get("vacation_counter", 0)
        baseline = load_28d if load_28d > 0.05 else 0.2
        if load_2h < baseline * VACATION_THRESHOLD:
            counter = min(counter + 1, VACATION_MIN_DURATION + 1)
        else:
            counter = max(counter - 1, 0)
        self._stored["vacation_counter"] = counter
        return counter >= VACATION_MIN_DURATION

    def _calibrate_charge_rate(
        self, cell_temp: float, charge_kw: float, soc: float, work_mode: str,
        *, throttled: bool = False,
    ) -> None:
        # v1.24.0 — a tick whose Force Charge setpoint was cut below the learned
        # rate (grid import limit, car charging) measures the cut, not what the
        # battery takes at this temperature, and is skipped.
        if (
            throttled
            or work_mode != WORK_MODE_FORCE_CHARGE
            or charge_kw < CALIBRATION_MIN_CHARGE_KW
            or soc >= CALIBRATION_MAX_SOC
        ):
            return
        bucket = _temp_bucket(cell_temp)
        if bucket is None:
            return
        samples: list[float] = self._stored["charge_samples"].setdefault(bucket, [])
        samples.append(round(charge_kw, 3))
        if len(samples) > CALIBRATION_MAX_SAMPLES:
            del samples[: len(samples) - CALIBRATION_MAX_SAMPLES]
        if len(samples) >= 3:
            idx = int(0.90 * len(samples))
            learned = sorted(samples)[idx]
            self._stored["charge_rates"][bucket] = round(learned, 3)
            _LOGGER.debug(
                "Calibrated charge rate for %s: %.2f kW (%d samples)",
                bucket, learned, len(samples)
            )

    def _learn_capacity(self, battery_soc: float, battery_charge_kw: float) -> None:
        """Sample usable battery capacity from Force Charge ticks.

        During each charging tick we know energy_in and delta_SoC, giving:
            capacity = energy_in / (delta_SoC / 100)

        Samples are collected only when SoC is in the mid-range to avoid BMS
        edge effects near empty or full. The median of the rolling sample window
        is used as the learned value, which is robust to occasional outliers.
        """
        if self._prev_soc is None:
            self._prev_soc = battery_soc
            return

        delta_soc = battery_soc - self._prev_soc
        self._prev_soc = battery_soc

        if (
            self._current_mode == MODE_GRID_CHARGING
            and battery_charge_kw >= CAPACITY_MIN_CHARGE_KW
            and CAPACITY_MIN_SOC <= battery_soc <= CAPACITY_MAX_SOC
            and delta_soc >= CAPACITY_MIN_DELTA_SOC
        ):
            interval_h = LEARNING_TICK_INTERVAL_SECONDS / 3600
            energy_in_kwh = battery_charge_kw * interval_h
            capacity_sample = round(energy_in_kwh / (delta_soc / 100), 2)
            # Sanity-check: plausible battery size 3–30 kWh
            if 3.0 <= capacity_sample <= 30.0:
                samples: list[float] = self._stored.setdefault("capacity_samples", [])
                samples.append(capacity_sample)
                if len(samples) > CAPACITY_MAX_SAMPLES:
                    del samples[: len(samples) - CAPACITY_MAX_SAMPLES]

    def get_learned_capacity(self) -> float | None:
        """Return median of capacity samples, or None if not enough data yet."""
        samples: list[float] = self._stored.get("capacity_samples", [])
        if len(samples) < CAPACITY_MIN_SAMPLES:
            return None
        return round(statistics.median(samples), 2)

    def _learn_capacity_discharge(
        self,
        battery_soc: float,
        discharge_total_kwh: float | None,
        battery_charge_kw: float,
        soc_reliable: bool,
    ) -> None:
        """Sample usable capacity from a clean discharge run.

            capacity = energy_out / (SoC drop / 100)

        Energy out is read from the inverter's own cumulative discharge counter
        (end minus start), not by integrating the discharge-power sensor. That
        sensor under-reads by roughly 10 % once integrated over 5-minute ticks —
        it reports a rounded instantaneous value, so a step-function integral
        misses whatever happens between samples. The counter is accumulated in
        hardware and has no such gap.

        Only the battery's own energy balance matters, so where the energy goes
        is irrelevant — an ordinary house night and a Force-Discharge export are
        equally valid runs. The one thing that invalidates a run is energy going
        back IN, which is why any charge power at all ends it.

        A run is closed and re-opened each time it has fallen far enough to
        yield a sample, so a long night produces several rather than one.

        Run state is deliberately held in memory rather than storage: a restart
        mid-run means the counter start no longer pairs with the SoC start, so
        keeping it in memory discards such a run automatically.
        """
        def _reset(start: float | None) -> None:
            self._cap_dis_soc_start = None if start is None else float(start)
            self._cap_dis_total_start = (
                None if start is None else discharge_total_kwh)

        # A restart-time SoC read, anything charging, or no counter to read
        # from, voids the run outright.
        if (not soc_reliable
                or discharge_total_kwh is None
                or battery_charge_kw > CAPACITY_DIS_MAX_CHARGE_KW):
            _reset(None)
            return
        # Outside the usable band the BMS's SoC/energy relationship is not linear.
        if not (CAPACITY_DIS_MIN_SOC <= battery_soc <= CAPACITY_DIS_MAX_SOC):
            _reset(None)
            return

        start = self._cap_dis_soc_start
        if start is None:
            _reset(battery_soc)
            return
        if battery_soc > float(start):
            # SoC climbed above where the run began — something put energy in
            # that the charge-power gate missed. The counter delta no longer
            # explains the SoC delta, so start over rather than bank a bad sample.
            _reset(battery_soc)
            return

        total_start = self._cap_dis_total_start
        if total_start is None or discharge_total_kwh < total_start:
            # No paired start, or the counter went backwards (firmware reset).
            _reset(battery_soc)
            return

        drop = float(start) - battery_soc
        if drop < CAPACITY_DIS_MIN_DROP_SOC:
            return

        kwh = discharge_total_kwh - float(total_start)
        sample = round(kwh / (drop / 100.0), 2)
        # Same plausible-battery-size guard as the Force-Charge sampler.
        if 3.0 <= sample <= 30.0:
            samples: list[float] = self._stored.setdefault(
                "capacity_discharge_samples", [])
            samples.append(sample)
            if len(samples) > CAPACITY_DIS_MAX_SAMPLES:
                del samples[: len(samples) - CAPACITY_DIS_MAX_SAMPLES]
        _reset(battery_soc)

    def get_learned_discharge_capacity(self) -> float | None:
        """Median of the discharge-run capacity samples, or None until warm."""
        samples: list[float] = self._stored.get("capacity_discharge_samples", [])
        if len(samples) < CAPACITY_DIS_MIN_SAMPLES:
            return None
        return round(statistics.median(samples), 2)

    def get_auto_efficiency(self) -> float | None:
        """Return round-trip efficiency from FoxESS lifetime energy totals.

        Uses the inverter's own cumulative charge/discharge counters, which
        are hardware-accurate and available immediately on any existing install.
        Returns None if there isn't enough lifetime data yet.
        """
        charge_total = self._get_float_state(self.config.get(CONF_BATTERY_CHARGE_TOTAL_ENTITY, FOXESS_BATTERY_CHARGE_TOTAL))
        discharge_total = self._get_float_state(self.config.get(CONF_BATTERY_DISCHARGE_TOTAL_ENTITY, FOXESS_BATTERY_DISCHARGE_TOTAL))
        if (
            charge_total is None
            or discharge_total is None
            or charge_total < EFFICIENCY_MIN_TOTAL_KWH
        ):
            return None
        eff = discharge_total / charge_total
        # Sanity check: round-trip efficiency should be between 70–99 %
        if not 0.70 <= eff <= 0.99:
            return None
        return round(eff, 4)

    def _grid_counter_id(self, suffix: str, fallback: str) -> str | None:
        """Entity id of a FoxESS lifetime grid counter, found by unique-id suffix."""
        cached = self._grid_counter_ids.get(suffix)
        if cached:
            return cached
        from .discovery import _by_uid_suffix  # noqa: PLC0415
        found = _by_uid_suffix(self.hass, suffix)
        if not found and self.hass.states.get(fallback) is not None:
            found = fallback
        if found:
            self._grid_counter_ids[suffix] = found
        return found

    def _counter_delta(
        self, key: str, entity_id: str | None, now_ts: float, *, strict: bool = False,
        power_kw: float | None = None,
    ) -> float | None:
        """kWh a lifetime counter moved since the previous tick.

        None when the counter does not exist, so the caller can fall back. The
        last reading is kept with the stored data, so a restart shorter than
        an hour is bridged. A jump over 50 kWh or a gap over an hour counts as
        0; with strict=True these, the first reading and an unavailable counter
        give None instead.

        v1.40.0 — a step backwards means the inverter restored an older value
        of the counter (seen after a lost Modbus connection) and counts on from
        there. The energy of that step is then estimated from power_kw over the
        interval; counting goes on from the lower value.
        """
        if not entity_id or self.hass.states.get(entity_id) is None:
            return None
        invalid = None if strict else 0.0
        value = self._get_float_state(entity_id)
        if value is None:
            return invalid
        last_all: dict = self._stored.setdefault("energy_counter_last", {})
        last = last_all.get(key)
        last_all[key] = {"v": value, "t": now_ts}
        if not last:
            return invalid
        step = value - float(last.get("v", value))
        gap = now_ts - float(last.get("t", now_ts))
        if step > COUNTER_MAX_STEP_KWH or gap > COUNTER_MAX_GAP_S:
            return invalid
        if step < 0:
            if power_kw is None:
                return invalid
            _LOGGER.info("Counter %s stepped back %.2f kWh; step estimated from power", key, -step)
            return max(0.0, power_kw) * max(0.0, gap) / 3600
        return step

    def _accumulate_grid_energy(
        self, today: str, interval_h: float, grid_import_kw: float,
        buy_price_now: float, export_price: float,
        battery_charge_kw: float | None = None, battery_discharge_kw: float | None = None,
    ) -> None:
        """v1.35.0 — grid import and export per day, in kWh and money.

        kWh come from the inverter's lifetime grid counters, moved since the
        previous tick, priced at this tick's buy or export price. Integrating
        the power readings overstated the energy; the counters are what the
        meter-side inverter recorded. Without the counters the power readings
        are used as before. Also adds the battery counters to an open export
        or grid-charge session.

        v1.40.0 — prices are used with their sign: energy bought at a negative
        price is income, energy sold at a negative price is a cost, as on the
        bill. export_price is the export price before the floor at 0.
        """
        from .const import CONF_FOXESS_GRID_EXPORT_ENTITY, FOXESS_FEED_IN  # noqa: PLC0415
        now_ts = datetime.now(timezone.utc).timestamp()
        # v1.40.0 — a counter step is priced per price slot: the share before
        # the start of the current slot (or before midnight) at the previous
        # tick's prices, the rest at this tick's. A step across midnight puts
        # its earlier share on the day before.
        last_all: dict = self._stored.get("energy_counter_last", {})
        prices_last: dict = self._stored.get("energy_price_last", {})
        midnight_ts = time.mktime(date.fromisoformat(today).timetuple())   # local midnight
        yesterday = (date.fromisoformat(today) - timedelta(days=1)).isoformat()
        buy_prev = prices_last.get("buy", buy_price_now)
        sell_prev = prices_last.get("sell", export_price)
        self._stored["energy_price_last"] = {"buy": buy_price_now, "sell": export_price}

        def split_point(key: str) -> tuple[float, str]:
            prev_t = (last_all.get(key) or {}).get("t")
            b = energy_split.step_boundary(prev_t, now_ts, midnight_ts)
            return (energy_split.boundary_fraction(prev_t, now_ts, b),
                    yesterday if b == midnight_ts else today)

        f_imp, d_imp = split_point("grid_import")
        f_exp, d_exp = split_point("grid_export")
        f_sol, d_sol = split_point("solar")
        solar_prev_t = (last_all.get("solar") or {}).get("t")
        feed_in_kw = self._get_float_state(
            self.config.get(CONF_FOXESS_GRID_EXPORT_ENTITY, FOXESS_FEED_IN), 0.0,
        ) or 0.0
        imp_kwh = self._counter_delta(
            "grid_import", self._grid_counter_id(GRID_IMPORT_TOTAL_SUFFIX, FOXESS_GRID_IMPORT_TOTAL), now_ts,
            power_kw=grid_import_kw or 0.0)
        exp_kwh = self._counter_delta(
            "grid_export", self._grid_counter_id(GRID_EXPORT_TOTAL_SUFFIX, FOXESS_GRID_EXPORT_TOTAL), now_ts,
            power_kw=feed_in_kw)
        if imp_kwh is None:
            imp_kwh = max(0.0, grid_import_kw or 0.0) * interval_h
            f_imp = 0.0
        if exp_kwh is None:
            exp_kwh = max(0.0, feed_in_kw) * interval_h
            f_exp = 0.0

        if exp_kwh > 0:
            elog = self._stored.setdefault("export_income_log", [])
            for day, kwh, price in ((d_exp, exp_kwh * f_exp, sell_prev),
                                    (today, exp_kwh * (1 - f_exp), export_price)):
                if kwh <= 0:
                    continue
                inc = kwh * price
                self._stored["export_income_total"] = round(
                    self._stored.get("export_income_total", 0.0) + inc, 4)
                energy_split.add_daily_on(elog, day, inc, kwh)
        if imp_kwh > 0:
            ilog = self._stored.setdefault("import_cost_log", [])
            for day, kwh, price in ((d_imp, imp_kwh * f_imp, buy_prev),
                                    (today, imp_kwh * (1 - f_imp), buy_price_now)):
                if kwh <= 0:
                    continue
                cost = kwh * price
                self._stored["import_cost_total"] = round(
                    self._stored.get("import_cost_total", 0.0) + cost, 4)
                energy_split.add_daily_on(ilog, day, cost, kwh)

        # Solar production per day, for the period report.
        solar_kwh = self._counter_delta(
            "solar", self._grid_counter_id(SOLAR_TOTAL_SUFFIX, FOXESS_SOLAR_TOTAL), now_ts,
            power_kw=self._get_float_state(
                self.config.get(CONF_FOXESS_PV_POWER_ENTITY, DEFAULT_FOXESS_PV_POWER), 0.0) or 0.0)
        if solar_kwh:
            slog: list[dict] = self._stored.setdefault("solar_energy_log", [])
            since = self._stored.setdefault("solar_energy_log_since", today)
            if not slog or slog[-1].get("date") != today:
                entry = {"date": today, "kwh": 0.0}
                if today == since:
                    # The first day counts only from the upgrade on.
                    entry["kwh_partial"] = True
                slog.append(entry)
                if len(slog) > 400:
                    del slog[: len(slog) - 400]
            pre = solar_kwh * f_sol if d_sol == yesterday else 0.0
            if pre > 0:
                prev_entry = next((e for e in slog if e.get("date") == yesterday), None)
                if prev_entry is not None and "kwh" in prev_entry:
                    prev_entry["kwh"] = round(prev_entry["kwh"] + pre, 4)
                else:
                    pre = 0.0          # no entry for the day before: keep it on today
            slog[-1]["kwh"] = round(slog[-1]["kwh"] + solar_kwh - pre, 4)

        # v1.40.0 — what the solar saved, per price slot. Grid charging is not
        # part of it. Days without sun get an entry of 0.
        if solar_kwh is not None:
            load_id = self._grid_counter_id(LOAD_TOTAL_SUFFIX, FOXESS_LOAD_TOTAL)
            load_state = self.hass.states.get(load_id) if load_id else None
            if load_state is not None and getattr(load_state, "attributes", {}).get(
                    "unit_of_measurement", "kWh") != "kWh":
                load_id = None     # not an energy counter in kWh
            load_kwh = self._counter_delta(
                "load", load_id, now_ts, strict=True,
                power_kw=self._get_float_state(
                    self.config.get(CONF_FOXESS_LOAD_POWER_ENTITY, DEFAULT_FOXESS_LOAD_POWER), None))
            self._accumulate_solar_saving(
                today, solar_kwh, exp_kwh, load_kwh, f_sol,
                (buy_price_now, export_price), now_ts, solar_prev_t)

        # Battery counters for the open export / grid-charge session.
        chg = self._counter_delta(
            "battery_charge",
            self.config.get(CONF_BATTERY_CHARGE_TOTAL_ENTITY, FOXESS_BATTERY_CHARGE_TOTAL), now_ts,
            power_kw=battery_charge_kw)
        dis = self._counter_delta(
            "battery_discharge",
            self.config.get(CONF_BATTERY_DISCHARGE_TOTAL_ENTITY, FOXESS_BATTERY_DISCHARGE_TOTAL), now_ts,
            power_kw=battery_discharge_kw)
        session = self._open_action
        if session is None or chg is None or dis is None:
            return
        if session["type"] == "charge":
            kwh, price = chg, buy_price_now
        else:
            kwh, price = dis, export_price
        session["kwh_counted"] = round(session.get("kwh_counted", 0.0) + kwh, 4)
        session["dkk_counted"] = round(session.get("dkk_counted", 0.0) + kwh * price, 4)

    def _accumulate_solar_saving(
        self, today: str, solar_kwh: float, exp_kwh: float, load_kwh: float | None,
        f_before: float, prices_now: tuple[float, float], now_ts: float,
        prev_ts: float | None,
    ) -> None:
        """v1.40.0 — solar saving per day: solar used x buy price + solar sold x sell price.

        Counter steps are summed per price slot (a quarter of an hour). When a
        slot ends, its solar is split: the house load first, the surplus sold
        up to the export, surplus not sold went to the battery (see
        solar_split). Used is valued at the slot's buy price, sold at its sell
        price, and the result is added to the slot's day. Summing per slot
        first keeps the 0.1 kWh steps of the counters from skewing the split.

        The first day starts at the upgrade; its entry records from when, so
        the backfill can add the hours before it from the statistics.
        """
        log: list[dict] = self._stored.setdefault("solar_saving_log", [])
        if not log or log[-1].get("date") != today:
            entry = {"date": today, "dkk": 0.0, "kwh_used": 0.0, "kwh_sold": 0.0}
            if not self._stored.get("solar_saving_log_started"):
                # The counter step of this tick starts at the previous reading.
                since = (prev_ts if prev_ts is not None and now_ts - prev_ts <= COUNTER_MAX_GAP_S
                         else now_ts)
                entry["since_ts"] = since
                self._stored["solar_saving_log_started"] = today
                # The whole hours before it can be filled from the statistics now.
                self._solar_backfill_due = now_ts
            log.append(entry)
            if len(log) > 400:
                del log[: len(log) - 400]

        def scaled(share: float) -> tuple[float, float, float | None]:
            return (solar_kwh * share, exp_kwh * share,
                    None if load_kwh is None else load_kwh * share)

        slot_start = now_ts - (now_ts % energy_split.SLOT_S)
        slot = self._stored.get("solar_slot")
        share_new = 1.0
        if slot is not None and slot.get("start") != slot_start:
            energy_split.slot_add(slot, *scaled(f_before))
            share_new = 1.0 - f_before
            dkk, used, sold = energy_split.slot_saving(slot)
            entry = next((e for e in reversed(log) if e.get("date") == slot.get("day")), None)
            if entry is not None:
                entry["dkk"] = round(entry.get("dkk", 0.0) + dkk, 4)
                entry["kwh_used"] = round(entry.get("kwh_used", 0.0) + used, 4)
                entry["kwh_sold"] = round(entry.get("kwh_sold", 0.0) + sold, 4)
            slot = None
        if slot is None:
            slot = {"start": slot_start, "day": today, "buy": prices_now[0], "sell": prices_now[1],
                    "solar": 0.0, "export": 0.0, "load": 0.0}
            self._stored["solar_slot"] = slot
        energy_split.slot_add(slot, *scaled(share_new))

    def _maybe_retry_solar_backfill(self, now_ts: float) -> None:
        """Run the solar saving backfill again once its statistics should exist."""
        due = getattr(self, "_solar_backfill_due", None)
        if due is None or now_ts < due or getattr(self, "_solar_backfill_running", False):
            return
        self._solar_backfill_due = None
        self.hass.async_create_background_task(
            self.async_backfill_solar_saving(), "solar_ai_solar_saving_backfill")

    def _accumulate_ev_grid_cost(
        self, ev_power_kw: float, grid_import_kw: float, buy_price: float, interval_h: float,
    ) -> None:
        """v1.33.0 — the car's grid cost: kWh the car took from the grid times
        the buy price at the time, kept per day.

        The car's grid share is its power up to the grid import: grid import
        is counted against the car first, since the car is the large load and
        when the battery runs the house, the grid is what feeds the car. Power
        the car gets from the battery or the sun is not counted.
        """
        car_grid_kw = min(max(0.0, ev_power_kw or 0.0), max(0.0, grid_import_kw or 0.0))
        if car_grid_kw <= 0:
            return
        kwh = car_grid_kw * interval_h
        today = datetime.now().date().isoformat()
        log: list[dict] = self._stored.setdefault("ev_grid_cost_log", [])
        if not log or log[-1].get("date") != today:
            log.append({"date": today, "dkk": 0.0, "kwh": 0.0})
            if len(log) > 400:
                del log[: len(log) - 400]
        log[-1]["dkk"] = round(log[-1]["dkk"] + kwh * buy_price, 4)
        log[-1]["kwh"] = round(log[-1]["kwh"] + kwh, 4)

    def get_ev_grid_cost_summary(self) -> dict:
        """v1.33.0 — today's car grid cost and kWh (0 when nothing logged today)."""
        today = datetime.now().date().isoformat()
        log: list[dict] = self._stored.get("ev_grid_cost_log", [])
        entry = log[-1] if log and log[-1].get("date") == today else {}
        return {
            "ev_grid_cost_today": round(entry.get("dkk", 0.0), 2),
            "ev_grid_kwh_today": round(entry.get("kwh", 0.0), 2),
        }

    def _update_savings(
        self,
        mode: str,
        should_export: bool,
        should_grid_charge: bool,
        export_price: float,
        grid_spread: float,
        battery_discharge_kw: float,
        battery_charge_kw: float,
        learned_rate_kw: float,
        exportable_kwh: float,
        importable_kwh: float,
        grid_import_kw: float = 0.0,
        buy_price_now: float = 0.0,
        home_power_kw: float = 0.0,
        ev_power_kw: float = 0.0,
        export_price_raw: float | None = None,
    ) -> None:
        """Accumulate actual and missed DKK savings into today's daily log entry.

        export_price_raw is the export price before the floor at 0; the grid
        and solar accounting uses it, so selling at a negative price is a cost.
        """
        interval_h = LEARNING_TICK_INTERVAL_SECONDS / 3600  # 5/60 h
        self._accumulate_ev_grid_cost(ev_power_kw, grid_import_kw, buy_price_now, interval_h)

        today = datetime.now().date().isoformat()
        log: list[dict] = self._stored.setdefault("savings_log", [])

        # Roll to a new day entry when needed
        if not log or log[-1]["date"] != today:
            log.append({"date": today, "actual_dkk": 0.0, "missed_dkk": 0.0})
            if len(log) > SAVINGS_LOG_MAX_DAYS:
                del log[: len(log) - SAVINGS_LOG_MAX_DAYS]

        entry = log[-1]

        # v1.35.0 — grid import cost and export income, with the kWh, from the
        # inverter's lifetime grid counters (see _accumulate_grid_energy).
        self._accumulate_grid_energy(
            today, interval_h, grid_import_kw, buy_price_now,
            export_price if export_price_raw is None else export_price_raw,
            battery_charge_kw=battery_charge_kw, battery_discharge_kw=battery_discharge_kw)
        self._maybe_retry_solar_backfill(datetime.now(timezone.utc).timestamp())

        # v0.67.0 — baseline "no solar / no battery" house cost: what running the
        # house from the grid would have cost this tick (full house consumption ×
        # buy price). The true total saving the system delivers is then
        #   savings = baseline_cost − import_cost + export_income
        # which automatically captures solar self-consumption, battery savings,
        # arbitrage AND the cost of grid-charging — all at the meter level.
        if home_power_kw > 0:
            # v1.40.0 — with the price's sign, as the import cost it is set against.
            base = home_power_kw * interval_h * buy_price_now
            self._stored["baseline_cost_total"] = round(
                self._stored.get("baseline_cost_total", 0.0) + base, 4,
            )
            blog: list[dict] = self._stored.setdefault("baseline_cost_log", [])
            if not blog or blog[-1]["date"] != today:
                blog.append({"date": today, "dkk": 0.0})
                if len(blog) > 400:
                    del blog[: len(blog) - 400]
            blog[-1]["dkk"] = round(blog[-1]["dkk"] + base, 4)

        if mode == MODE_EXPORTING and battery_discharge_kw > 0 and export_price > 0:
            # Actual export revenue from the battery portion
            entry["actual_dkk"] = round(
                entry["actual_dkk"] + battery_discharge_kw * interval_h * export_price, 4
            )
        elif mode == MODE_GRID_CHARGING and battery_charge_kw > 0 and grid_spread > 0:
            # Estimated future value: cheap kWh bought × arbitrage spread
            entry["actual_dkk"] = round(
                entry["actual_dkk"] + battery_charge_kw * interval_h * grid_spread, 4
            )
        elif mode == MODE_DISABLED:
            # Estimate what we *would* have done — use learned rate as proxy for discharge/charge speed
            fallback_kw = max(learned_rate_kw, 1.0)  # min 1 kW if not yet calibrated
            if should_export and export_price > 0 and exportable_kwh > 0:
                # Cap at what's physically available in this interval
                rate_kw = min(fallback_kw, exportable_kwh / interval_h)
                entry["missed_dkk"] = round(
                    entry["missed_dkk"] + rate_kw * interval_h * export_price, 4
                )
            elif should_grid_charge and grid_spread > 0 and importable_kwh > 0:
                rate_kw = min(fallback_kw, importable_kwh / interval_h)
                entry["missed_dkk"] = round(
                    entry["missed_dkk"] + rate_kw * interval_h * grid_spread, 4
                )

    def _update_solar_accuracy(
        self, forecast_w: float, actual_w: float, *, curtailed: bool = False,
    ) -> None:
        """Append a (forecast, actual) PV power pair to the rolling sample buffer
        AND to the per-hour bucket for the current local hour.

        The per-hour buckets let the optimizer learn the *shape* of real output
        vs forecast — orientation effects (east panels over-forecast in afternoon,
        etc.) without the user telling us anything about the panels.

        v0.30.1: when `curtailed` is True (the solar export floor is currently
        active and the FoxESS MPPT is throttling the panels to match local
        consumption), the sample is dropped instead of recorded — comparing
        forecast against deliberately-throttled production would skew the
        learning toward "panels always under-perform".
        """
        if curtailed:
            return
        sample = {"f": round(forecast_w, 0), "a": round(actual_w, 0)}
        # Global rolling buffer (existing behaviour, used as fallback)
        samples: list[dict] = self._stored.setdefault("solar_accuracy_samples", [])
        samples.append(sample)
        if len(samples) > SOLAR_ACCURACY_MAX_SAMPLES:
            del samples[: len(samples) - SOLAR_ACCURACY_MAX_SAMPLES]
        # Per-hour bucket
        hour_key = str(datetime.now().hour)
        by_hour: dict = self._stored.setdefault("solar_accuracy_by_hour", {})
        bucket: list[dict] = by_hour.setdefault(hour_key, [])
        bucket.append(sample)
        if len(bucket) > SOLAR_ACCURACY_HOUR_BUCKET_MAX:
            del bucket[: len(bucket) - SOLAR_ACCURACY_HOUR_BUCKET_MAX]

    # ── Short-term solar correction (v0.28.6) ─────────────────────────────
    def _update_short_term_solar_correction(
        self,
        now: datetime,
        pv_power_w: float,
        solar_rates: list,
    ) -> None:
        """Track actual PV vs Solcast in 15-min slots and update the
        rolling short-term multiplier.

        Called every coordinator tick. Behaviour:
          1. Quantise `now` to the current 15-min slot.
          2. Accumulate live PV (W) into the slot's running mean.
          3. Accumulate the slot's forecasted W (from cached Solcast rates).
          4. On slot rollover, compute actual_mean / forecast_mean if both
             are above the daylight floor, append to the ring buffer
             (capped at 8 = 2 h), and recompute
             `_st_solar_factor = mean(ratio of last 4 closed slots)`.
        """
        slot_start = now.replace(
            minute=(now.minute // 15) * 15, second=0, microsecond=0,
        )

        # First call: initialise to current slot
        if self._st_solar_slot_start is None:
            self._st_solar_slot_start = slot_start
            self._st_solar_pv_sum_w = 0.0
            self._st_solar_pv_count = 0
            self._st_solar_forecast_sum_w = 0.0
            self._st_solar_forecast_count = 0

        # Slot rollover
        if slot_start > self._st_solar_slot_start:
            prev_start = self._st_solar_slot_start
            actual_mean_w = (
                self._st_solar_pv_sum_w / self._st_solar_pv_count
                if self._st_solar_pv_count > 0 else 0.0
            )
            forecast_mean_w = (
                self._st_solar_forecast_sum_w / self._st_solar_forecast_count
                if self._st_solar_forecast_count > 0 else 0.0
            )
            # v0.38.4 — Discard the slot if the export floor was active at
            # any tick during it. The actual PV reading was clipped by the
            # export-limit register, so the actual/forecast ratio is
            # artificially small. Letting it through corrupts
            # `_st_solar_factor` for up to 2 hours after the floor closes.
            if self._st_solar_floor_seen_during_slot:
                self._st_solar_last_curtailed_skip_iso = (
                    prev_start + timedelta(minutes=15)
                ).isoformat()
                _LOGGER.info(
                    "Short-term solar correction: skipping slot %s — solar "
                    "export floor was active (actual=%.0fW forecast=%.0fW). "
                    "Sample dropped to prevent ratio corruption.",
                    prev_start.strftime("%H:%M"),
                    actual_mean_w, forecast_mean_w,
                )
            # Only emit a residual when there's meaningful sun in BOTH
            # readings (avoids dawn/dusk noise and night divide-by-zero)
            # AND the slot wasn't curtailed.
            elif (
                actual_mean_w >= self._st_solar_min_w
                and forecast_mean_w >= self._st_solar_min_w
            ):
                ratio = actual_mean_w / forecast_mean_w
                ratio = max(0.1, min(3.0, ratio))   # clamp pathological values
                self._st_solar_residuals.append({
                    "slot_end": (prev_start + timedelta(minutes=15)).isoformat(),
                    "actual_w": round(actual_mean_w, 1),
                    "forecast_w": round(forecast_mean_w, 1),
                    "ratio": round(ratio, 3),
                })
                # Cap at last 8 slots (= 2 h history)
                if len(self._st_solar_residuals) > 8:
                    self._st_solar_residuals = self._st_solar_residuals[-8:]
                # Recompute rolling factor over the last 4 closed slots
                recent = [r["ratio"] for r in self._st_solar_residuals[-4:]]
                if recent:
                    self._st_solar_factor = max(0.3, min(2.0, sum(recent) / len(recent)))
                # v1.33.0 — kept with the stored data (saved on the next
                # learning tick) so a restart does not reset the correction.
                self._stored["st_solar_residuals"] = list(self._st_solar_residuals)
                _LOGGER.debug(
                    "Short-term solar correction: slot %s actual=%.0fW "
                    "forecast=%.0fW ratio=%.3f → factor=%.3f (n=%d)",
                    prev_start.strftime("%H:%M"), actual_mean_w,
                    forecast_mean_w, ratio, self._st_solar_factor,
                    len(self._st_solar_residuals),
                )
            # Reset accumulators for the new slot
            self._st_solar_slot_start = slot_start
            self._st_solar_pv_sum_w = 0.0
            self._st_solar_pv_count = 0
            self._st_solar_forecast_sum_w = 0.0
            self._st_solar_forecast_count = 0
            self._st_solar_floor_seen_during_slot = False   # v0.38.4

        # v0.38.4 — Mark this slot as curtailed if the floor block is open
        # at this tick. Sticky for the whole slot — even a single curtailed
        # tick poisons the slot's actual/forecast ratio, so we play it safe.
        if self._current_floor_block is not None:
            self._st_solar_floor_seen_during_slot = True

        # Always accumulate the live readings for the current slot
        if pv_power_w is not None and pv_power_w >= 0:
            self._st_solar_pv_sum_w += float(pv_power_w)
            self._st_solar_pv_count += 1
        slot_forecast_w = _current_slot_forecast(solar_rates or [], now)
        if slot_forecast_w is not None and slot_forecast_w >= 0:
            self._st_solar_forecast_sum_w += float(slot_forecast_w)
            self._st_solar_forecast_count += 1

    # A stored solar forecast older than this is not restored at start-up.
    _SOLAR_CACHE_MAX_AGE_H = 12.0

    def _restore_solar_forecast(self, now: datetime) -> None:
        """v1.33.0 — restore the last solar forecast after a restart.

        At start-up the solar source (Solcast, Forecast.Solar) may not have
        loaded yet, and the forecast was not kept, so the first plans saw no
        sun at all and could plan grid buys until the 5-minute retry got a
        forecast. A forecast fetched less than _SOLAR_CACHE_MAX_AGE_H ago is
        restored; past slots drop out by themselves.
        """
        data = self._stored.get("solar_rates_cache")
        iso = self._stored.get("solar_rates_cache_iso")
        if not isinstance(data, dict) or not data.get("rates") or not iso:
            return
        try:
            fetched = datetime.fromisoformat(iso)
        except (TypeError, ValueError):
            return
        if fetched.tzinfo is None:
            fetched = fetched.replace(tzinfo=timezone.utc)
        age_h = (now - fetched).total_seconds() / 3600.0
        if age_h < 0 or age_h > self._SOLAR_CACHE_MAX_AGE_H:
            return
        self._cached_solar_rates = data
        self._solar_p10_w_by_start = data.get("p10", {}) or {}

    def _restore_short_term_solar(self, now: datetime) -> None:
        """v1.33.0 — restore the short-term solar correction after a restart.

        The residuals lived in memory only, so a restart reset the factor to
        1.0. When the sun was beating the forecast, the first plan after a
        restart saw too little sun and could buy from the grid at midday;
        the next plan, once a new slot had closed, dropped the buy again.
        Residuals younger than the decay window are restored and the factor
        is recomputed from the last four, as during normal operation.
        """
        stored = self._stored.get("st_solar_residuals") or []
        cutoff = now - timedelta(hours=self._st_solar_decay_hours)
        kept: list[dict] = []
        for r in stored:
            try:
                end = datetime.fromisoformat(r["slot_end"])
                ratio = float(r["ratio"])
            except (KeyError, TypeError, ValueError):
                continue
            if end.tzinfo is None:
                end = end.replace(tzinfo=timezone.utc)
            if cutoff <= end <= now + timedelta(minutes=15):
                kept.append({**r, "ratio": ratio})
        self._st_solar_residuals = kept[-8:]
        recent = [r["ratio"] for r in self._st_solar_residuals[-4:]]
        self._st_solar_factor = (
            max(0.3, min(2.0, sum(recent) / len(recent))) if recent else 1.0)
        self._stored["st_solar_residuals"] = list(self._st_solar_residuals)

    def get_short_term_solar_factor(self, hours_ahead: float = 0.0) -> float:
        """Return the short-term multiplier with linear decay toward 1.0
        over `_st_solar_decay_hours` (default 2 h).

        At hours_ahead = 0 → full short-term factor.
        At hours_ahead = decay window → 1.0 (no influence).
        """
        if not self._st_solar_residuals:
            return 1.0
        if hours_ahead <= 0:
            return self._st_solar_factor
        if hours_ahead >= self._st_solar_decay_hours:
            return 1.0
        # Linear decay
        weight = 1.0 - (hours_ahead / self._st_solar_decay_hours)
        return 1.0 + weight * (self._st_solar_factor - 1.0)

    def get_solar_accuracy_factor_for_hour(self, hour: int) -> float:
        """Per-hour accuracy correction. Falls back to the global factor if the
        hour bucket hasn't warmed up yet.

        Result is clamped to [0.3, 1.5] so a single bad sample can't push the
        optimizer into pathological behaviour.
        """
        by_hour: dict = self._stored.get("solar_accuracy_by_hour", {})
        val = _weighted_ratio_percentile(by_hour.get(str(hour), []), 50.0)
        if val is not None:
            return round(max(0.3, min(1.5, val)), 3)
        return self.get_solar_accuracy_factor()

    def get_solar_hourly_accuracy_profile(self) -> list[float]:
        """Return 24 hourly accuracy factors. Hours without enough data fall
        back to the global factor. Used for diagnostics + the dashboard sensor."""
        return [self.get_solar_accuracy_factor_for_hour(h) for h in range(24)]

    def get_solar_confidence_factor_for_hour(self, hour: int) -> float:
        """Per-hour solar accuracy factor at the user's configured confidence
        percentile (`solar_confidence_pct`, v0.44.0), falling back to the
        plain per-hour median (`get_solar_accuracy_factor_for_hour`, itself
        falling back further to the global rolling factor) when that hour's
        percentile bucket hasn't warmed up yet. At the default confidence of
        50 this IS the median — numerically identical to calling
        `get_solar_accuracy_factor_for_hour` directly.

        v0.75.13 — the DP optimiser's own price plan (`_dp_solve`'s
        `_slot_factor`) has used this confidence-percentile mechanism since
        v0.44.0; the dynamic discharge floor (`_compute_dynamic_floor_soc`)
        was still on the plain median only. So lowering `solar_confidence_pct`
        to make the PROFIT side more conservative about optimistic solar had
        no effect on the SAFETY side at all — this gives the floor the same
        knob, sourced from the same underlying data.
        """
        confidence = float(self._stored.get(
            "solar_confidence_pct", DEFAULT_SOLAR_CONFIDENCE_PCT,
        ))
        pct = self.get_solar_hour_percentile(hour, confidence)
        return pct if pct is not None else self.get_solar_accuracy_factor_for_hour(hour)

    def get_solar_hourly_sample_counts(self) -> list[int]:
        """Return 24 sample counts (only samples where forecast ≥ comparison
        threshold, i.e. only daylight samples that contribute to the median).
        Useful as a warm-up progress indicator on the dashboard.
        """
        by_hour: dict = self._stored.get("solar_accuracy_by_hour", {})
        counts: list[int] = []
        for h in range(24):
            bucket = by_hour.get(str(h), [])
            counts.append(sum(
                1 for s in bucket
                if s.get("f", 0) >= SOLAR_ACCURACY_COMPARISON_W
            ))
        return counts

    # ── Solar forecast percentiles (v0.43.0 — S1 groundwork) ──────────────
    # The per-hour buckets already hold the raw (forecast, actual) pairs. The
    # existing factor collapses each bucket to a median; these expose the
    # spread (P10/P50/P90 of the actual/forecast ratio). NOT yet consumed by
    # the optimiser — observability only, so a later release can switch the DP
    # to a conservative percentile once the scorecard confirms the spread.
    def get_solar_hour_percentile(self, hour: int, p: float) -> float | None:
        """Percentile `p` (0–100) of the actual/forecast ratio for `hour`'s
        bucket, clamped to [0.3, 1.5] like the median factor. Returns None when
        the bucket hasn't reached the minimum sample count."""
        by_hour: dict = self._stored.get("solar_accuracy_by_hour", {})
        val = _weighted_ratio_percentile(by_hour.get(str(hour), []), p)
        if val is None:
            return None
        return round(max(0.3, min(1.5, val)), 3)

    def get_solar_hourly_percentile_profile(self, p: float) -> list[float | None]:
        """24-length list of the hour-bucket percentile `p`; None where cold."""
        return [self.get_solar_hour_percentile(h, p) for h in range(24)]

    # ── Prediction scorecard (v0.43.0 — M1) ───────────────────────────────
    def _update_prediction_scorecard(
        self, now: datetime, battery_soc: float,
    ) -> None:
        """On each 15-min slot rollover, record the optimiser plan's predicted
        SoC for the slot vs the realised SoC. Pure observability — never
        influences a decision. Lets accuracy be measured before any logic
        change is allowed to claim it improved precision."""
        # v0.46.1 — skip the post-restart warm-up window. The optimiser plan is
        # cold for the first few minutes after a restart and emits garbage
        # predicted SoC; logging it would inflate the MAE for the next 7 days.
        try:
            if (now - self._started_at).total_seconds() < PREDICTION_WARMUP_SECONDS:
                return
        except Exception:  # noqa: BLE001
            pass
        try:
            local = now.astimezone()
            slot_start = local.replace(
                minute=(local.minute // 15) * 15, second=0, microsecond=0,
            )
        except Exception:  # noqa: BLE001
            return
        # Same slot we already recorded → nothing to do.
        if self._sc_slot_start is not None and slot_start <= self._sc_slot_start:
            return
        # Skip implausible SoC reads (0 / unavailable). Common in the first
        # ticks after a restart before FoxESS live state populates — and the
        # battery never legitimately sits at 0 % (floor is well above it).
        # Recording one would poison the MAE. Don't advance the tracked slot,
        # so a valid read later in the same slot still gets recorded.
        if battery_soc is None or battery_soc <= 0:
            return
        self._sc_slot_start = slot_start
        # Find the plan's prediction for this slot (hour + 15-min bucket).
        h = slot_start.hour
        mb = (slot_start.minute // 15) * 15
        pred_soc = None
        pred_action = None
        for s in self._optimizer_plan:
            if s.get("hour") == h and ((s.get("minute", 0) // 15) * 15) == mb:
                pred_soc = s.get("soc")
                pred_action = s.get("action")
                break
        if pred_soc is None:
            return  # plan doesn't cover this slot (cold start / no day-ahead)
        log: list[dict] = self._stored.setdefault("prediction_log", [])
        log.append({
            "slot": slot_start.isoformat(),
            "hour": h,
            "pred_soc": int(round(float(pred_soc))),
            "act_soc": round(float(battery_soc), 1),
            "pred_action": pred_action,
        })
        if len(log) > PREDICTION_LOG_MAX:
            del log[: len(log) - PREDICTION_LOG_MAX]

    def get_prediction_accuracy_summary(self) -> dict:
        """Rolling prediction-accuracy metrics for the scorecard sensor.

        - SoC MAE (mean absolute error, % points) over 7 d / 30 d windows.
        - Solar forecast MAPE (%) from the per-hour buckets.
        - Action mix the plan asked for over the recent window.
        Count-based windows (96 slots/day) avoid timezone-string comparisons.
        """
        log: list[dict] = self._stored.get("prediction_log", [])

        def _soc_mae(n_slots: int) -> float:
            # Ignore any implausible-SoC samples (act_soc <= 0) that may have
            # been logged before the act_soc>0 guard existed, so a single
            # post-restart glitch can't pin the MAE.
            recent = [
                e for e in log[-n_slots:]
                if "pred_soc" in e and e.get("act_soc", 0) > 0
            ]
            if not recent:
                return 0.0
            errs = [abs(e["pred_soc"] - e["act_soc"]) for e in recent]
            return round(sum(errs) / len(errs), 2)

        # Solar MAPE from the per-hour (forecast, actual) buckets.
        by_hour: dict = self._stored.get("solar_accuracy_by_hour", {})
        sol_errs: list[float] = []
        for bucket in by_hour.values():
            for s in bucket:
                f = s.get("f", 0)
                a = s.get("a", 0)
                if f >= SOLAR_ACCURACY_COMPARISON_W:
                    sol_errs.append(abs(a - f) / f)
        solar_mape = round(100.0 * sum(sol_errs) / len(sol_errs), 1) if sol_errs else 0.0

        # Predicted-action mix over the 7-day window.
        recent = log[-PREDICTION_MAE_WINDOW_SLOTS:]
        action_mix = {"CHARGE": 0, "EXPORT": 0, "IDLE": 0}
        for e in recent:
            a = e.get("pred_action")
            if a in action_mix:
                action_mix[a] += 1

        return {
            "prediction_soc_mae_7d": _soc_mae(PREDICTION_MAE_WINDOW_SLOTS),
            "prediction_soc_mae_30d": _soc_mae(PREDICTION_MAE_WINDOW_SLOTS_LONG),
            "prediction_solar_mape": solar_mape,
            "prediction_samples": len(log),
            "prediction_action_mix": action_mix,
            "prediction_log": log[-96:],  # last 24 h for charting
        }

    # ── Tier-1 model-health monitor (v0.64.0) ─────────────────────────────
    def _check_model_health(self) -> tuple[list[str], list[str]]:
        """Detect a learned model that has drifted, pinned at a safety clamp, or
        whose predictions are persistently wrong, and return
        (issues, notes) as human-readable strings. Detection + surfacing
        ONLY — it never changes a model itself (that boundary is what keeps
        the self-correction stable). Would have caught both bugs hit in this
        development cycle: the capacity learner drifting
        high, and the reserve margin pinning at its cap. Cheap enough to call
        on the 5-min learning tick.

        v0.75.13 — `issues` (drives the "Problem" binary_sensor and the
        attention-needed notification) is now reserved for conditions that
        actually need a look. `notes` is for genuinely different conditions
        that are only worth surfacing, not alarming on — reserve factor
        pinned at its MINIMUM is the first of these: pinning at MAXIMUM means
        the learned overnight need exceeds the safety cap, a real thing to
        check; pinning at MINIMUM plausibly just means this house is unusually
        predictable and barely any margin is needed, or at most that the
        clamp itself (not a data problem) is now the binding constraint.
        Treating both edges identically as "Problem" was misleading — this
        was flagging live on a real system the night this was written.
        """
        issues: list[str] = []
        notes: list[str] = []
        # 1. Battery-capacity learner drift vs the authoritative (GUI/config) value.
        configured = float(self._stored.get(
            "battery_capacity", self.config.get("battery_capacity", DEFAULT_BATTERY_CAPACITY)))
        learned = self.get_learned_capacity()
        if learned is not None and configured > 0:
            drift = abs(learned - configured) / configured
            if drift > MODEL_HEALTH_CAPACITY_DRIFT_FRAC:
                issues.append(
                    f"Capacity learner drift: BMS-learned {learned:.1f} kWh vs set "
                    f"{configured:.1f} kWh ({drift * 100:.0f}%)")
        # 2. Reserve factor pinned at a safety clamp (only meaningful once warm).
        if len(self._stored.get("overnight_ratio_samples", [])) >= OVERNIGHT_MIN_NIGHTS:
            rf = self._reserve_factor()
            rmin = float(self._stored.get("reserve_factor_min", RESERVE_FACTOR_MIN))
            if rf >= RESERVE_FACTOR_MAX - 1e-6:
                # v1.23.4 — the cap is a constant, and the 'Reserve safety
                # factor' slider only applies before the nights are learned, so
                # the old "consider raising it" pointed at nothing a user can
                # change. Name the cause and the setting that does act.
                share = 100 - float(self._stored.get(
                    "reserve_percentile_pct", DEFAULT_RESERVE_PERCENTILE_PCT))
                issues.append(
                    f"Reserve factor at its cap ({RESERVE_FACTOR_MAX}): on {share:g} % or "
                    f"more of the learned nights the house used over {RESERVE_FACTOR_MAX:g}× "
                    f"its forecast (22-06 h). Check for night loads Solar AI does not see, "
                    f"such as a car on a charger outside Solar AI or electric heating, or "
                    f"lower Reserve percentile")
            elif rf <= rmin + 1e-6:
                notes.append(
                    f"Reserve factor pinned at min ({rmin:g}) — this house's "
                    f"overnight need is consistently low relative to the deterministic "
                    f"prediction; not necessarily a problem")
        # 3. Auto round-trip efficiency at a clamp edge (implausible learned value).
        eff = self.get_auto_efficiency()
        if eff is not None and (eff <= MODEL_HEALTH_EFFICIENCY_LO or eff >= MODEL_HEALTH_EFFICIENCY_HI):
            issues.append(f"Round-trip efficiency at clamp edge ({eff:.3f})")
        # 4. Solar accuracy factor persistently extreme (forecast badly biased).
        saf = self.get_solar_accuracy_factor()
        if saf <= MODEL_HEALTH_SOLAR_LO:
            issues.append(f"Solar forecast persistently optimistic (factor {saf:.2f})")
        elif saf >= MODEL_HEALTH_SOLAR_HI:
            issues.append(f"Solar forecast persistently pessimistic (factor {saf:.2f})")
        # 5. Prediction accuracy degraded (7-day predicted-vs-actual SoC error).
        try:
            mae = float(self.get_prediction_accuracy_summary().get("prediction_soc_mae_7d", 0.0))
            if mae > MODEL_HEALTH_SOC_MAE_PCT:
                issues.append(f"Prediction accuracy degraded: 7-day SoC error {mae:.0f}%")
        except Exception:  # noqa: BLE001 — observability must never break the loop
            pass
        return issues, notes

    # ------------------------------------------------------------------ #
    # Action log (export / grid-charge session tracking)                  #
    # ------------------------------------------------------------------ #

    async def _open_action_session(
        self, now: datetime, action_type: str, soc: float, price: float
    ) -> None:
        """Open a new export or grid-charge session in the action log."""
        local_now = now.astimezone(_CPH_TZ)
        self._open_action = {
            "type": action_type,   # "export" | "charge"
            "start_ts": local_now.strftime("%Y-%m-%dT%H:%M"),
            "soc_start": round(soc, 1),
            "price": round(price, 4),
        }
        _LOGGER.info(
            "Action log: opening %s session at %s (SoC %.1f%%, price %.4f DKK/kWh)",
            action_type, local_now.strftime("%H:%M"), soc, price,
        )
        # Mobile push notification — export start
        if action_type == "export" and self._stored.get("notify_export_start", False):
            await self._send_mobile_notification(
                self._msg("☀️ Solar AI: Export started", "☀️ Solar AI: Eksport startet"),
                self._msg(
                    f"Battery exporting to grid · SoC {soc:.0f}% · {price:.2f} {self._currency}/kWh",
                    f"Batteri eksporterer til nettet · SoC {soc:.0f}% · {price:.2f} {self._currency}/kWh",
                ),
            )
        # Mobile push notification — charge start
        elif action_type == "charge" and self._stored.get("notify_charge_start", False):
            await self._send_mobile_notification(
                self._msg("⚡ Solar AI: Charging started", "⚡ Solar AI: Opladning startet"),
                self._msg(
                    f"Battery charging from grid · SoC {soc:.0f}% · {price:.2f} {self._currency}/kWh",
                    f"Batteri oplades fra nettet · SoC {soc:.0f}% · {price:.2f} {self._currency}/kWh",
                ),
            )

    async def _close_action_session(
        self, now: datetime, soc_end: float, capacity_kwh: float
    ) -> None:
        """Close the current open session and append the completed entry to action_log."""
        if self._open_action is None:
            return
        local_now = now.astimezone(_CPH_TZ)
        start_ts: str = self._open_action["start_ts"]
        soc_start: float = self._open_action["soc_start"]
        price: float = self._open_action["price"]
        action_type: str = self._open_action["type"]

        # Duration in minutes
        try:
            start_dt = datetime.fromisoformat(start_ts).replace(tzinfo=_CPH_TZ)
            duration_min = int((local_now - start_dt).total_seconds() / 60)
        except Exception:
            duration_min = 0

        # v1.35.0 — kWh from the battery's lifetime counters over the session,
        # priced tick by tick. Sessions opened before the counters were read
        # fall back to |ΔSoC| / 100 × capacity at the opening price.
        if "kwh_counted" in self._open_action:
            kwh = round(self._open_action["kwh_counted"], 2)
            dkk = round(self._open_action.get("dkk_counted", 0.0), 2)
            if kwh > 0:
                price = round(dkk / kwh, 4)
        else:
            soc_delta = abs(soc_end - soc_start)
            kwh = round(soc_delta / 100.0 * capacity_kwh, 2)
            dkk = round(kwh * price, 2)

        entry: dict = {
            "type": action_type,
            "start_ts": start_ts,
            "end_ts": local_now.strftime("%Y-%m-%dT%H:%M"),
            "soc_start": soc_start,
            "soc_end": round(soc_end, 1),
            "duration_min": duration_min,
            "price": price,
            "kwh": kwh,
            "dkk": dkk,
        }
        log: list[dict] = self._stored.setdefault("action_log", [])
        log.append(entry)
        if len(log) > 500:
            del log[: len(log) - 500]
        self._open_action = None
        _LOGGER.info(
            "Action log: closed %s session — SoC %.1f%%→%.1f%%, %d min, %.2f kWh, %.2f DKK",
            action_type, soc_start, soc_end, duration_min, kwh, dkk,
        )
        # Mobile push notification — export stop
        if action_type == "export" and self._stored.get("notify_export_stop", False):
            await self._send_mobile_notification(
                self._msg("☀️ Solar AI: Export finished", "☀️ Solar AI: Eksport afsluttet"),
                f"SoC {soc_start:.0f}%→{soc_end:.0f}% · {duration_min} min · {kwh} kWh · {dkk} {self._currency}",
            )
        # Mobile push notification — charge stop
        elif action_type == "charge" and self._stored.get("notify_charge_stop", False):
            await self._send_mobile_notification(
                self._msg("⚡ Solar AI: Charging finished", "⚡ Solar AI: Opladning afsluttet"),
                f"SoC {soc_start:.0f}%→{soc_end:.0f}% · {duration_min} min · {kwh} kWh · {dkk} {self._currency}",
            )

    async def _async_disk_usage(self) -> dict[str, Any]:
        """Free/used space on the partition Home Assistant runs on.

        Uses the config directory as the probe path — that is where the
        recorder DB and .storage live, i.e. the disk that actually fills up
        on a Pi/SD-card install. shutil.disk_usage is a blocking stat, so it
        runs in the executor. Returns {} on error.
        """
        path = self.hass.config.config_dir

        def _usage() -> dict[str, Any]:
            try:
                total, used, free = shutil.disk_usage(path)
            except OSError:
                return {}
            return {
                "total_gb": round(total / 1_000_000_000, 1),
                "used_gb": round(used / 1_000_000_000, 1),
                "free_gb": round(free / 1_000_000_000, 2),
                "pct_free": round(100 * free / total, 1) if total else 0.0,
                "path": path,
            }

        try:
            return await self.hass.async_add_executor_job(_usage)
        except Exception:  # noqa: BLE001
            return {}

    async def _check_disk_alarm(self) -> None:
        """Latch the low-disk alarm and fire one push when it first trips.

        Edge-triggered with a recovery hysteresis so a reading that hovers at
        the threshold doesn't spam notifications. The alarm state itself
        (self._disk_low) drives the binary_sensor regardless of push config.
        """
        du = self._disk_usage
        pct = du.get("pct_free")
        if pct is None:
            return
        threshold = float(self._stored.get(
            "disk_alarm_threshold_pct", DEFAULT_DISK_ALARM_THRESHOLD_PCT))

        if not self._disk_low and pct < threshold:
            self._disk_low = True
            _LOGGER.warning(
                "Low disk space: %.1f%% (%s GB) free on %s — below %.0f%% threshold",
                pct, du.get("free_gb"), du.get("path"), threshold,
            )
            if (self._stored.get("notifications_enabled", False)
                    and self._stored.get("notify_disk_low", True)):
                await self._send_mobile_notification(
                    self._msg("⚠️ Solar AI: Low disk space",
                              "⚠️ Solar AI: Lav diskplads"),
                    self._msg(
                        f"Only {du.get('free_gb')} GB ({pct:.0f}%) free on "
                        f"{du.get('path')} — below the {threshold:.0f}% alarm threshold",
                        f"Kun {du.get('free_gb')} GB ({pct:.0f}%) ledig på "
                        f"{du.get('path')} — under {threshold:.0f}%-alarmgrænsen",
                    ),
                )
        elif self._disk_low and pct >= threshold + DISK_ALARM_RECOVERY_HYSTERESIS_PCT:
            self._disk_low = False
            _LOGGER.info("Disk space recovered: %.1f%% free on %s", pct, du.get("path"))

    async def _send_mobile_notification(self, title: str, message: str) -> None:
        """Send a push notification to all user-selected HA Companion mobile apps.

        Targets are stored as full service strings, e.g. "notify.mobile_app_my_phone".
        If no targets are configured the notification is silently skipped.
        """
        targets: list[str] = self._stored.get("notify_targets", [])
        if not targets:
            _LOGGER.debug("Mobile notification skipped — no targets configured")
            return
        for target in targets:
            parts = target.split(".", 1)
            domain, service = (parts[0], parts[1]) if len(parts) == 2 else ("notify", target)
            try:
                await self.hass.services.async_call(
                    domain, service,
                    {"title": title, "message": message},
                    blocking=False,
                )
            except Exception as err:
                _LOGGER.warning("Push notification to %s.%s failed: %s", domain, service, err)

    def get_action_log(self, n: int = 20) -> list[dict]:
        """Return last n action log entries, newest first."""
        log: list[dict] = self._stored.get("action_log", [])
        return list(reversed(log[-n:]))

    # ── Solar export floor log (block / resume events) ────────────────────
    # Mirrors the action-log pattern: a session is opened when the live sell
    # price drops below the floor and solar export gets capped at 25 W; closed
    # when the price rises back above the floor and full export resumes.

    def _open_floor_block(
        self, now: datetime, price: float, floor: float,
    ) -> None:
        local_now = now.astimezone(_CPH_TZ)
        # v0.36.0: writes to `_current_floor_block` (was `_open_floor_block`
        # — name clashed with this method).
        self._current_floor_block = {
            "start_ts": local_now.strftime("%Y-%m-%dT%H:%M"),
            "price_at_start": round(price, 4),
            "floor": round(floor, 4),
        }
        _LOGGER.info(
            "Solar floor log: opening block at %s (price %.4f ≤ floor %.2f DKK/kWh)",
            local_now.strftime("%H:%M"), price, floor,
        )

    def _close_floor_block(self, now: datetime, price: float) -> None:
        if self._current_floor_block is None:
            return
        local_now = now.astimezone(_CPH_TZ)
        start_ts: str = self._current_floor_block["start_ts"]
        try:
            start_dt = datetime.fromisoformat(start_ts).replace(tzinfo=_CPH_TZ)
            duration_min = int((local_now - start_dt).total_seconds() / 60)
        except Exception:
            duration_min = 0

        entry: dict = {
            "start_ts": start_ts,
            "end_ts": local_now.strftime("%Y-%m-%dT%H:%M"),
            "duration_min": duration_min,
            "price_at_start": self._current_floor_block.get("price_at_start", 0.0),
            "price_at_end":   round(price, 4),
            "floor":          self._current_floor_block.get("floor", 0.0),
        }
        log: list[dict] = self._stored.setdefault("solar_floor_log", [])
        log.append(entry)
        if len(log) > 500:
            del log[: len(log) - 500]
        self._current_floor_block = None
        _LOGGER.info(
            "Solar floor log: closed block — %d min "
            "(price %.3f → %.3f, floor %.2f)",
            duration_min, entry["price_at_start"], entry["price_at_end"], entry["floor"],
        )

    def get_solar_floor_log(self, n: int = 20) -> list[dict]:
        """Return last n solar-floor block entries, newest first."""
        log: list[dict] = self._stored.get("solar_floor_log", [])
        return list(reversed(log[-n:]))

    # ------------------------------------------------------------------ #
    # EV charge controller (Phase B1 — OCPP-driven dynamic surplus tracker) #
    # ------------------------------------------------------------------ #

    async def _run_ev_controller(
        self,
        evcc_state: dict,
        battery_soc: float,
        floor_soc: float,
    ) -> dict:
        """Run the 4-mode EV charge controller for one tick.

        Reads live solar / load / battery state, computes the target charge
        rate from the active mode, applies hysteresis + rate-of-change limits,
        and writes via the OCPP integration's service call. Returns a dict of
        telemetry keys merged into the coordinator result for the visibility
        sensors to consume.
        """
        # Master gate — feature is opt-in. Existing installs default OFF.
        if not self.config.get(CONF_EV_CONTROLLER_ENABLED, DEFAULT_EV_CONTROLLER_ENABLED):
            return {"ev_enabled": False, "ev_reason": "EV controller disabled"}

        # Backend dispatch (v0.57.0). The FoxESS Modbus backend has its own
        # simpler control path (single-phase solar following); the OCPP path
        # below is unchanged.
        from .const import (  # noqa: PLC0415
            CONF_EV_CHARGER_BACKEND, DEFAULT_EV_CHARGER_BACKEND, EV_BACKEND_FOXESS_MODBUS,
        )
        # Read via _setting so the dashboard select (Advanced pane) overrides
        # the config-entry value and applies on the next cycle without a reload.
        if (self._setting(CONF_EV_CHARGER_BACKEND, DEFAULT_EV_CHARGER_BACKEND)
                == EV_BACKEND_FOXESS_MODBUS):
            return await self._run_ev_controller_modbus(
                evcc_state, battery_soc, floor_soc,
            )

        charger_id = self.config.get(CONF_EV_OCPP_CHARGE_POINT_ID, "")
        if not charger_id:
            return {"ev_enabled": False, "ev_reason": "No OCPP charge point ID configured"}

        # Detect plug-in event and reset active mode to user's default
        ocpp_status = self._get_ocpp_status(charger_id)
        ev_connected = ocpp_status in (
            "Preparing", "Charging", "SuspendedEV", "SuspendedEVSE", "Finishing",
        )
        # Default mode on a plug-in: the dashboard override (v0.27.0) or the
        # config-entry value; Scheduled handling in _ev_mode_on_plug_in.
        # v1.23.7 — "Unavailable" means the charger is not talking to the
        # server (e.g. still reconnecting after a restart), which says nothing
        # about the cable: the plug state is left as it was.
        charger_known = ocpp_status != "Unavailable"
        if charger_known and self._ev_mode_on_plug_in(ev_connected):
            self._ev_above_start_count = 0
            self._ev_below_stop_count = 0
            self._ev_surplus_above_min_since_ts = None
            self._ev_surplus_below_min_since_ts = None
            self._ev_arm_drop_since_ts = None              # v0.38.5
            self._ev_cool_entry_ts = None                  # v0.39.11
            self._ev_pv_drain_since_ts = None              # v1.13.7
            _LOGGER.info("EV plugged in (%s) — mode %s", charger_id, self._ev_active_mode)
        if charger_known:
            self._set_ev_prev_connected(ev_connected)

        if not ev_connected:
            self._ev_last_amps = 0
            self._ev_last_reason = f"EV not connected (status: {ocpp_status})"
            # v0.38.1 — clear any pending probe/override cool-down on
            # disconnect so the next car plug-in is a fresh start.
            # v0.39.17 — `_ev_probe_started_at` removed; cool-down field
            # remains for the battery-full override.
            # v0.39.18 — also clear the session-override marker.
            if self._ev_probe_cooldown_until is not None:
                self._ev_probe_cooldown_until = None
            self._ev_session_was_override_induced = False
            self._reset_override_ramp()  # v0.39.21
            return self._ev_telemetry(0.0, 0, 0.0, ocpp_status)

        # ── Compute target ────────────────────────────────────────────────
        home_power_w = evcc_state.get("homePower", 0) or 0
        pv_power_w   = evcc_state.get("pvPower", 0) or 0
        # v0.39.19 — gridPower: positive = import, negative = export.
        # Used below to decide whether to bypass the battery-priority
        # gate when the grid is actively absorbing surplus PV.
        grid_power_w = evcc_state.get("gridPower", 0) or 0
        grid_export_kw = max(0.0, -grid_power_w / 1000.0)
        grid_import_kw = max(0.0, grid_power_w / 1000.0)
        ev_current_kw = self._get_ocpp_power_kw(charger_id)
        house_load_kw = home_power_w / 1000.0
        solar_kw      = pv_power_w / 1000.0

        # v0.39.17 — Battery-full override replaces the v0.36.2 → v0.39.15
        # curtailment probe.
        #
        # The probe depended on the FoxESS PV-limited flag (reg 49251)
        # reading True when MPPT throttles. Live observation:
        # battery at 100 %, export-stop active, PV throttled from a forecast
        # 5 kW down to 0.36 kW actual — and reg 49251 still reading False.
        # The probe never fires in this scenario, which is the exact case
        # users want it to handle. Reg 49251 is unreliable for battery-full
        # curtailment on this inverter; the probe strategy was building on
        # a signal that doesn't fire when it needs to.
        #
        # New strategy: when the user-controllable conditions for
        # "definitely want EV to absorb otherwise-wasted PV" all hold,
        # just command the EV to draw min. No state machine, no synthesis,
        # no reg 49251. The inverter responds to a new sink on the AC bus
        # by lifting MPPT — that's the inverter's job, not Solar AI's to
        # anticipate.
        #
        # Conditions (ALL required):
        #   1. effective_mode in (EV_MODE_PV, EV_MODE_PV_BATTERY) (checked at
        #      override apply site below, after _resolve_effective_ev_mode;
        #      v0.75.14 — PV_BATTERY added, see that site's comment)
        #   2. battery_soc >= max_soc - 2 (battery has no headroom)
        #   3. floor_active (price-floor block open — export is blocked)
        #   4. solar_kw > 0.1 (PV is actually producing something — even if
        #      curtailed; prevents trying at night or in deep cloud cover)
        #   5. cool-down not active (last attempt didn't fail recently)
        #
        # What stops the EV after a successful override start:
        #   - Real surplus tracking takes over once MPPT lifts (normal
        #     v0.26.0 surplus-based target). Override stays "active"; the
        #     target follows actual surplus.
        #   - If MPPT doesn't lift, the EV draws min (4.14 kW) from grid.
        #     stop_window (180 s default) catches it within ~3 minutes,
        #     then EV_CURTAILMENT_PROBE_COOLDOWN_SECONDS (15 min) blocks
        #     retries. Worst-case grid import per failed cycle ≈ 0.21 kWh.
        #
        # Cool-down reuses the existing `_ev_probe_cooldown_until` field
        # for backwards compatibility with state stored across restarts;
        # the field is still about preventing retry storms after failed
        # MPPT-lift attempts, just triggered by stop_window confirmation
        # instead of the v0.36.2 60-second window.
        now_ts = datetime.now(timezone.utc)
        floor_active = self._current_floor_block is not None
        max_soc = int(self._stored.get(
            "battery_max_soc",
            self.config.get("battery_max_soc", DEFAULT_BATTERY_MAX_SOC),
        ))
        battery_near_full = battery_soc >= (max_soc - 2)
        override_cooldown_active = (
            self._ev_probe_cooldown_until is not None
            and now_ts < self._ev_probe_cooldown_until
        )
        # Compute the override condition (mode check happens at apply
        # site below where effective_mode is in scope).
        #
        # v1.10.2 — added the grid-import gate; see the matching comment on
        # the Modbus controller's `override_active` (this OCPP path mirrors
        # it, though it's inactive on the install this was diagnosed on —
        # the embedded OCPP server is off, legacy lbbrhzn/ocpp is in use).
        # A genuine curtailment scenario implies supply already roughly
        # matches demand (grid import ~0); importing already means there is
        # no free/wasted solar to harvest, only a real deficit forcing more
        # EV draw on top of can only worsen.
        override_preconditions_ok = (
            floor_active
            and battery_near_full
            and solar_kw > 0.1
            and not override_cooldown_active
            and grid_import_kw <= EV_OVERRIDE_RAMP_GRID_IMPORT_THRESHOLD_KW
        )

        # Surplus = solar minus non-EV portion of house load
        non_ev_load_kw   = max(0.0, house_load_kw - ev_current_kw)
        solar_surplus_kw = max(0.0, solar_kw - non_ev_load_kw)

        # NET surplus available to the EV (v0.27.5): the physical solar
        # surplus minus what the house battery is currently absorbing.
        # When the battery is below the priority threshold it's actively
        # taking everything left over, so the EV-available surplus is 0
        # even though there's a positive physical surplus.
        # Charge and discharge are reported on separate sensors (each ≥ 0): the
        # charge sensor reads 0 while the battery is discharging, and vice versa.
        from .const import (  # noqa: PLC0415
            CONF_BATTERY_CHARGE_ENTITY, FOXESS_BATTERY_CHARGE_POWER,
            CONF_BATTERY_DISCHARGE_ENTITY, FOXESS_BATTERY_DISCHARGE_POWER,
        )
        battery_charge_kw = max(0.0, float(self._get_float_state(
            self.config.get(CONF_BATTERY_CHARGE_ENTITY, FOXESS_BATTERY_CHARGE_POWER),
            0.0,
        ) or 0.0))
        # Charge and discharge are reported on separate sensors (the charge
        # sensor sits at 0 while the battery discharges), so read discharge from
        # its own sensor — not as the negative of charge.
        battery_discharge_kw = max(0.0, float(self._get_float_state(
            self.config.get(CONF_BATTERY_DISCHARGE_ENTITY, FOXESS_BATTERY_DISCHARGE_POWER),
            0.0,
        ) or 0.0))
        net_surplus_for_ev_kw = max(0.0, solar_surplus_kw - battery_charge_kw)

        min_kw = float(self._stored.get("ev_min_charge_kw", DEFAULT_EV_MIN_CHARGE_KW))
        max_kw = float(self._stored.get("ev_max_charge_kw", DEFAULT_EV_MAX_CHARGE_KW))
        # Battery-priority threshold (v0.26.4): EV waits while battery_soc <
        # priority_soc in PV / PV+battery modes. Live slider, defaults 80 %.
        priority_soc = float(self._stored.get(
            "ev_battery_priority_soc",
            self.config.get(CONF_EV_BATTERY_PRIORITY_SOC, DEFAULT_EV_BATTERY_PRIORITY_SOC),
        ))

        # v0.36.0 — resolve SCHEDULED → concrete mode for this tick. For
        # non-scheduled modes this is a no-op (effective == active).
        effective_mode, active_link = self._resolve_effective_ev_mode(self._ev_active_mode)
        self._ev_effective_mode = effective_mode
        self._ev_active_schedule_link = active_link

        target_kw, reason = self._compute_ev_target_kw(
            effective_mode, solar_surplus_kw, battery_soc, floor_soc,
            min_kw, max_kw, priority_soc,
            grid_export_kw=grid_export_kw,
            ev_last_amps=self._ev_last_amps,
            mode_just_changed=self._ev_mode_change_pending,
            battery_discharge_kw=battery_discharge_kw,
        )

        # v0.39.17 — Battery-full override.
        # v0.39.18 — Two behavioural refinements:
        #   1. Floor, not cap. The override only forces target up to
        #      `min_kw` if `_compute_ev_target_kw` returned a value
        #      BELOW min. When real surplus is already ≥ min, normal
        #      surplus tracking returns the right (higher) target —
        #      no need to clamp it down to min.
        #   2. Session marker. Whenever the override is forcing this
        #      tick, mark `_ev_session_was_override_induced = True`.
        #      The marker is cleared when EV goes IDLE between sessions
        #      (handled here) and on disconnect. Used below to decide
        #      whether the session that just ended deserves a soft
        #      cool-down (10 min) — preventing rapid on/off cycling
        #      during partly-cloudy periods.
        if self._ev_last_amps == 0:
            # Fresh session about to begin (or no session in progress).
            # Reset the marker so we only flag actually-override-induced
            # sessions for the soft cool-down.
            self._ev_session_was_override_induced = False
        # v0.75.14 — extended to PV_BATTERY alongside plain PV. PV_BATTERY's own
        # gap-filling logic will happily drain the house battery to cover the
        # EV once surplus reads low — exactly the MPPT-throttled reading this
        # override exists to see through. The `battery_covering_ev` check right
        # below already yields the override the moment real discharge appears,
        # regardless of which mode triggered it, so PV_BATTERY gets the same
        # backoff plain PV always had.
        battery_full_override = (
            override_preconditions_ok
            and effective_mode in (EV_MODE_PV, EV_MODE_PV_BATTERY)
        )
        # v0.39.21 — Active ramp. In the override regime (battery full +
        # export blocked) MPPT self-throttles to match whatever the AC bus
        # draws, so the measured surplus never exceeds the EV's own draw —
        # surplus tracking alone stays pinned at min and never finds spare
        # PV. The ramp actively commands progressively more current and
        # watches the grid meter: while grid import stays low MPPT is
        # keeping up, so keep climbing; when it can't, back off. The ramp
        # value is the floor; if surplus tracking ever returns higher
        # (genuine surplus), the higher value wins and the override yields.
        # v0.54.0 — if the house battery is discharging to cover the EV, there
        # is no curtailed PV for the override to harvest (a full battery would
        # be absorbing, not discharging). The override's premise is false, so
        # don't fire it — otherwise it silently drains the battery into the car,
        # which grid-import feedback can't detect (grid stays ~0; the battery,
        # not the grid, covers the draw). Yield so PV-mode's stop takes over.
        battery_covering_ev = (
            battery_discharge_kw > EV_OVERRIDE_RAMP_BATTERY_DISCHARGE_THRESHOLD_KW
        )
        if battery_full_override and battery_covering_ev:
            battery_full_override = False
            self._reset_override_ramp()
        if battery_full_override:
            min_amps = self._kw_to_amps(min_kw)
            max_amps = self._kw_to_amps(max_kw)
            ramp_amps = self._update_override_ramp(
                now_ts, grid_import_kw, battery_discharge_kw, min_amps, max_amps,
            )
            ramp_kw = self._amps_to_kw(ramp_amps)
            override_forcing = target_kw <= ramp_kw
            if override_forcing:
                target_kw = ramp_kw
                reason = self._msg(
                    f"Override ramp: battery full ({battery_soc:.0f}% / max {max_soc}%) "
                    f"+ export-stop active — EV draws {ramp_amps} A "
                    f"({ramp_kw:.2f} kW), grid import {grid_import_kw:.2f} kW "
                    f"(raw PV: {solar_kw:.2f} kW, house load: {house_load_kw:.2f} kW)",
                    f"Override ramp: batteri fuld ({battery_soc:.0f}% / max {max_soc}%) "
                    f"+ eksport-stop aktiv — EV trækker {ramp_amps} A "
                    f"({ramp_kw:.2f} kW), net-import {grid_import_kw:.2f} kW "
                    f"(rå PV: {solar_kw:.2f} kW, husforbrug: {house_load_kw:.2f} kW)",
                )
                self._ev_session_was_override_induced = True
        else:
            override_forcing = False
            self._reset_override_ramp()

        target_amps = self._kw_to_amps(target_kw)

        # ── Anti-flap window (time-based, v0.26.0) ────────────────────────
        # v0.39.12 — pass `probing=True` to bypass start_window from IDLE
        # when a confidence signal (battery-full override) is active.
        # Without the bypass the EV would have to wait the full
        # start_window (60 s default) before charging, losing curtailed
        # PV during that window.
        final_amps = self._apply_ev_time_window(
            target_amps, probing=override_forcing,
            battery_discharge_kw=battery_discharge_kw,   # v1.13.7 drain guard
        )

        # v0.39.18 — soft cool-down on override-induced session end.
        # Whenever an override-induced session ends (ev_last_amps > 0
        # → final_amps == 0 AND the session marker is set), arm a
        # 10-min cool-down before the override is allowed to fire
        # again. This catches both cases the v0.39.17 narrow detection
        # missed:
        #   • Override stopped forcing because conditions changed (e.g.,
        #     battery dropped below 98 %), then the natural stop_window
        #     eventually confirmed a stop.
        #   • Override was still forcing when the stop_window confirmed
        #     (the original v0.39.17 case).
        # Either way, attempting to restart immediately would just cause
        # thrashing.
        if (self._ev_session_was_override_induced
                and self._ev_last_amps > 0
                and final_amps == 0):
            self._ev_probe_cooldown_until = now_ts + timedelta(
                seconds=EV_OVERRIDE_SOFT_COOLDOWN_SECONDS,
            )
            self._ev_session_was_override_induced = False
            _LOGGER.info(
                "EV controller: override-induced session ended — "
                "soft cool-down %d s engaged to prevent rapid restart.",
                EV_OVERRIDE_SOFT_COOLDOWN_SECONDS,
            )

        # ── Rate-of-change limit (smooth ramp) ────────────────────────────
        if final_amps > 0 and self._ev_last_amps > 0:
            step = EV_MAX_AMP_STEP_PER_TICK
            if final_amps > self._ev_last_amps + step:
                final_amps = self._ev_last_amps + step
            elif final_amps < self._ev_last_amps - step:
                final_amps = self._ev_last_amps - step

        # Net import limit — applied after the rate-of-change limit, which
        # slows downward moves too, so a throttle-down takes effect at once.
        final_amps, grid_limited = self._ev_grid_limit_amps(
            final_amps, EV_PHASES, grid_import_kw, ev_current_kw,
            EV_OCPP_MIN_AMPS, min(max(0.0, target_kw), max_kw), now_ts)
        if grid_limited:
            _grid_max = float(self._stored.get('grid_max_kw', GRID_MAX_KW))
            reason = self._msg(
                f"Throttled to the {_grid_max:.1f} kW net import limit",
                f"Begrænset til net-importgrænsen på {_grid_max:.1f} kW",
            )

        # ── Send OCPP write only when the change is meaningful ────────────
        send = False
        if final_amps == 0 and self._ev_last_amps > 0:
            send = True  # stopping
        elif final_amps > 0 and self._ev_last_amps == 0:
            send = True  # starting
        elif abs(final_amps - self._ev_last_amps) >= EV_MIN_AMP_CHANGE:
            send = True  # significant change
        elif grid_limited and final_amps != self._ev_last_amps:
            send = True  # net import limit — never deduplicate a throttle

        # v0.40.2 — periodic re-assert. A charger can silently drop its
        # charging profile (reconnect, reboot, new transaction) and revert
        # to its built-in default (full current) while our cached state still
        # reads "already at N A", so nothing re-sends and the EV free-runs
        # at max — pulling from the house battery in PV/PV+battery modes.
        # Re-send the active limit at least every EV_RATE_REASSERT_SECONDS
        # while charging, forcing past both dedupe layers, so a reset charger
        # is pulled back to the commanded rate within ~1 minute.
        reassert = (
            final_amps > 0
            and not send
            and (
                self._ev_last_rate_assert_ts is None
                or (now_ts - self._ev_last_rate_assert_ts).total_seconds()
                >= EV_RATE_REASSERT_SECONDS
            )
        )

        if send or reassert:
            await self._set_ocpp_charge_rate(charger_id, final_amps, force=reassert)
            self._ev_last_amps = final_amps
            self._ev_last_rate_assert_ts = now_ts

        # v0.39.21 — when the EV is idle (no session), the override ramp has
        # nothing to track; reset it so the next override session starts at
        # min and re-probes from scratch.
        if final_amps == 0:
            self._reset_override_ramp()

        # ── Initiate / terminate OCPP transaction (v0.27.1) ────────────────
        # SetChargingProfile sets the LIMIT but doesn't start a session.
        # When the charger sits in Preparing/SuspendedEV/SuspendedEVSE
        # (cable plugged, no transaction), the CSMS must send
        # RemoteStartTransaction to begin energy delivery. Likewise, when we
        # want to stop and a session is active, we send RemoteStopTransaction.
        # State-based (not transition-based) so reloads / mid-cycle deploys
        # don't get stuck. The OCPP server's own 30-s cooldown prevents
        # spamming RemoteStartTransaction while the charger thinks about it.
        # ── Per-session grid/solar energy split (v0.28.4) ─────────────────
        # Integrate per-tick: how much of the EV's current draw came from
        # locally-available solar surplus vs the grid. Stored on the
        # ChargePoint and emitted as part of last_session_summary on stop.
        use_embedded = self.config.get(CONF_OCPP_EMBEDDED, True)
        if use_embedded and self.ocpp_server is not None:
            cp_split = self.ocpp_server.get(charger_id)
            if cp_split is not None:
                if cp_split.session_active and ev_current_kw > 0:
                    now_split = datetime.now(timezone.utc)
                    last_ts = cp_split._session_split_last_ts
                    if last_ts is None:
                        elapsed_h = 0.0
                    else:
                        elapsed_s = (now_split - last_ts).total_seconds()
                        # Sanity cap: 5-min max tick (HA restart / pause)
                        elapsed_h = max(0.0, min(elapsed_s, 300.0)) / 3600.0
                    cp_split._session_split_last_ts = now_split
                    if elapsed_h > 0:
                        # surplus already accounts for non-EV house load
                        solar_to_ev_kw = max(0.0, min(ev_current_kw, solar_surplus_kw))
                        grid_to_ev_kw = max(0.0, ev_current_kw - solar_to_ev_kw)
                        cp_split.session_solar_wh += solar_to_ev_kw * 1000.0 * elapsed_h
                        cp_split.session_grid_wh += grid_to_ev_kw * 1000.0 * elapsed_h
                elif not cp_split.session_active:
                    cp_split._session_split_last_ts = None

        use_embedded = self.config.get(CONF_OCPP_EMBEDDED, True)
        if use_embedded and self.ocpp_server is not None:
            cp = self.ocpp_server.get(charger_id)
            if cp is not None:
                want_charging = final_amps > 0
                # v0.28.1 fix, v0.28.7 made configurable: the "cable
                # plugged" state set for RemoteStartTransaction. Lenient
                # (default) includes Charging and Finishing in addition
                # to the OCPP 1.6 spec set (Preparing, SuspendedEV,
                # SuspendedEVSE) because the FoxESS L11PMC lingers in
                # Finishing after a cool-down stop and in Charging with
                # a 0 A profile applied. Strict restricts to the spec
                # set for spec-compliant chargers.
                if self.config.get(CONF_OCPP_RESTART_STRICT, False):
                    cable_plugged = cp.status in (
                        "Preparing", "SuspendedEV", "SuspendedEVSE",
                    )
                else:
                    cable_plugged = cp.status in (
                        "Preparing", "Charging", "SuspendedEV", "SuspendedEVSE", "Finishing",
                    )
                if want_charging and cable_plugged and not cp.session_active:
                    await cp.remote_start_transaction(id_tag="solar_ai")
                elif (not want_charging) and cp.session_active and cp.session_transaction_id:
                    await cp.remote_stop_transaction(cp.session_transaction_id)

                # v0.40.5 — desync watchdog / auto-heal.
                delivering = ev_current_kw > EV_STUCK_DELIVERING_KW
                await self._ev_charge_watchdog(cp, want_charging, delivering, now_ts)

        # Battery-lock (v0.27.2, refined v0.30.1): in FULL mode, lock the
        # house battery only while the EV is *actually* drawing power, not
        # from the moment FULL mode was selected. This is the difference
        # that matters when the car has its own internal scheduled-charge
        # timer (e.g. user sets FULL at 22:00 but the car is scheduled to
        # charge 02:00–06:00): the lock now engages at 02:00 when current
        # actually flows, not at 22:00 the moment FULL was selected. Lock
        # releases automatically when draw drops back below the threshold.
        self._ev_lock_demand = (
            self._ev_effective_mode == EV_MODE_FULL
            and ev_current_kw > EV_BATTERY_LOCK_POWER_THRESHOLD_KW
        )
        want_lock = self._ev_lock_demand and not self._battery_charge_holds()
        if want_lock != self._ev_battery_locked:
            await self._set_battery_lock(want_lock)

        # v0.38.3 — honest telemetry during COOLING. When the controller
        # wants to stop (target_kw == 0) but the anti-flap window is still
        # holding the last-commanded amps at the charger, the user-facing
        # `reason` and `target_kw` should reflect reality: charging *is*
        # continuing at minimum during the cool-down, not "stopped".
        # Without this override the dashboard reads target=0 / "stoppet"
        # while the charger is drawing 3.9 kW — confusing.
        reported_target_kw = target_kw
        if final_amps > 0 and target_kw <= 0.0:
            # The hysteresis held us in charging-at-minimum mode.
            reported_target_kw = round(
                final_amps * EV_VOLTAGE * EV_PHASES / 1000.0, 2,
            )
            cooling_left_s: int | None = None
            if self._ev_surplus_below_min_since_ts is not None:
                stop_window = int(self.config.get(
                    CONF_EV_STOP_WINDOW_SECONDS, DEFAULT_EV_STOP_WINDOW_SECONDS,
                ))
                elapsed = (datetime.now() - self._ev_surplus_below_min_since_ts).total_seconds()
                cooling_left_s = max(0, int(stop_window - elapsed))
            if cooling_left_s is not None:
                reason = self._msg(
                    f"PV: surplus {net_surplus_for_ev_kw:.1f} kW < min — "
                    f"charging continues at minimum ({reported_target_kw:.1f} kW) "
                    f"cooling down ({cooling_left_s}s)",
                    f"PV: overskud {net_surplus_for_ev_kw:.1f} kW < min — "
                    f"oplader fortsætter ved minimum ({reported_target_kw:.1f} kW) "
                    f"i nedkøling ({cooling_left_s}s)",
                )
            else:
                reason = self._msg(
                    f"PV: surplus {net_surplus_for_ev_kw:.1f} kW < min — "
                    f"charging continues at minimum ({reported_target_kw:.1f} kW)",
                    f"PV: overskud {net_surplus_for_ev_kw:.1f} kW < min — "
                    f"oplader fortsætter ved minimum ({reported_target_kw:.1f} kW)",
                )

        self._ev_last_reason = reason
        # v0.27.5: show NET surplus on the dashboard (after battery's current
        # absorption), not the raw PV-minus-house-load number. Below the
        # priority threshold this will show 0 because the battery is
        # consuming everything.
        return self._ev_telemetry(
            reported_target_kw, final_amps, net_surplus_for_ev_kw, reason,
            live_kw=ev_current_kw, charger_status=ocpp_status)

    async def _get_modbus_backend(self):
        """Lazily build (and cache) the FoxESS Modbus charger backend.

        Returns None when no charger host is configured. The backend is rebuilt
        if the configured host/port/unit changes (config changes trigger an
        entry reload, which recreates the coordinator, so in practice this is
        created once per backend selection).
        """
        from .const import (  # noqa: PLC0415
            CONF_FOXESS_CHARGER_HOST, CONF_FOXESS_CHARGER_PORT, CONF_FOXESS_CHARGER_UNIT,
            DEFAULT_FOXESS_CHARGER_PORT, DEFAULT_FOXESS_CHARGER_UNIT,
            EV_MODBUS_SINGLE_PHASE_CAP_KW, EV_MODBUS_THREE_PHASE_CAP_KW,
            EV_MODBUS_MIN_AMPS, EV_MODBUS_MAX_AMPS, EV_MODBUS_SUSPEND_INTERVAL_MIN,
        )
        # Read via _setting so the dashboard host text + port/unit override the
        # config-entry values; rebuild the connection if any of them change.
        host = (self._setting(CONF_FOXESS_CHARGER_HOST, "") or "").strip()
        if not host:
            return None
        port = int(self._setting(CONF_FOXESS_CHARGER_PORT, DEFAULT_FOXESS_CHARGER_PORT))
        unit = int(self._setting(CONF_FOXESS_CHARGER_UNIT, DEFAULT_FOXESS_CHARGER_UNIT))
        key = (host, port, unit)
        if self._ev_modbus_backend is not None and self._ev_modbus_backend_key != key:
            await self.async_close_ev_backend()  # connection params changed
        if self._ev_modbus_backend is None:
            from .foxess_charger import FoxessModbusCharger  # noqa: PLC0415
            self._ev_modbus_backend = FoxessModbusCharger(
                host, port, unit,
                single_phase_cap_kw=EV_MODBUS_SINGLE_PHASE_CAP_KW,
                three_phase_cap_kw=EV_MODBUS_THREE_PHASE_CAP_KW,
                min_amps=EV_MODBUS_MIN_AMPS,
                max_amps=EV_MODBUS_MAX_AMPS,
                suspend_interval_min=EV_MODBUS_SUSPEND_INTERVAL_MIN,
            )
            self._ev_modbus_backend_key = key
        return self._ev_modbus_backend

    async def async_cancel_tariff_refresh(self) -> None:
        """Cancel a running background tariff refresh on unload."""
        task, self._tariff_task = self._tariff_task, None
        if task is not None and not task.done():
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass

    async def async_close_ev_backend(self) -> None:
        """Close the Modbus charger connection on unload (best-effort)."""
        if self._ev_modbus_backend is not None:
            try:
                await self._ev_modbus_backend.async_close()
            except Exception:  # noqa: BLE001
                pass
            self._ev_modbus_backend = None
            self._ev_modbus_backend_key = None

    @staticmethod
    def _ev_available_surplus_kw(
        ev_draw_kw: float, grid_export_kw: float, grid_import_kw: float,
        battery_charge_kw: float, battery_discharge_kw: float,
        battery_soc: float, priority_soc: float,
    ) -> float:
        """Export-aware available surplus for the EV (v0.59.0).

        The *solar* power the car could use right now:
          car draw + grid export − grid import − battery discharge
          (+ battery charge when the battery is at/above the EV priority SoC).

        - Subtracting battery discharge is essential: when the battery is
          covering part of the car's draw, that part is NOT solar, so without
          this the signal over-reads and the car over-commits (e.g. upshifts to
          three-phase on insufficient sun and drains the battery).
        - Adding battery charge above the priority SoC lets the car claim the
          surplus that would otherwise top off an already-high battery.
        Conserved as the car ramps (draw up, export down), so it doesn't
        oscillate. Clamped at >= 0.
        """
        extra = battery_charge_kw if battery_soc >= priority_soc else 0.0
        return max(
            0.0,
            ev_draw_kw + grid_export_kw - grid_import_kw - battery_discharge_kw + extra,
        )

    async def _run_ev_controller_modbus(
        self, evcc_state: dict, battery_soc: float, floor_soc: float,
    ) -> dict:
        """EV controller for the FoxESS Modbus backend — single-phase (v0.57.0).

        A simpler sibling of `_run_ev_controller`. Reuses the shared mode→target
        math, the anti-flap window, and the telemetry builder, but drives the
        charger over Modbus in single-phase: the power cap holds the charger in
        single-phase and the current modulates the rate (~1.4-3.7 kW), so the
        car follows much smaller solar surpluses than the 3-phase OCPP path.

        The setpoint is re-asserted every tick (heartbeat) because the charger
        reverts to full three-phase ~180 s after its last command. On a Modbus
        comms error the tick reports the charger unreachable and commands
        nothing — note this is the one drain risk the wire cannot cover: a dead
        link means we also cannot stop the charger before it self-reverts.
        """
        from .const import (  # noqa: PLC0415
            CONF_BATTERY_CHARGE_ENTITY, FOXESS_BATTERY_CHARGE_POWER,
            CONF_BATTERY_DISCHARGE_ENTITY, FOXESS_BATTERY_DISCHARGE_POWER,
            EV_MODBUS_MIN_AMPS, EV_MODBUS_MAX_AMPS,
            EV_MODBUS_UPSHIFT_KW, EV_MODBUS_DOWNSHIFT_KW, EV_MODBUS_SUSPEND_INTERVAL_MIN,
            EV_MODBUS_PHASE_AVG_WINDOW_SECONDS, EV_MODBUS_IMPORT_DOWNSHIFT_KW,
            EV_MODBUS_DOWNSHIFT_DWELL_SECONDS, EV_MODBUS_IMPORT_SUSTAINED_SECONDS,
            EV_MODBUS_MIN_DEADBAND_KW,
            CONF_EV_MODBUS_CURRENT_STEP, DEFAULT_EV_MODBUS_CURRENT_STEP,
            CONF_EV_SURPLUS_RAMP_STEP_A, DEFAULT_EV_SURPLUS_RAMP_STEP_A,
        )

        backend = await self._get_modbus_backend()
        if backend is None:
            return {"ev_enabled": False, "ev_reason": "FoxESS Modbus charger host not configured"}

        # Read live charger state. Fail-safe: on comms error, command nothing.
        try:
            state = await backend.read_state()
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("FoxESS Modbus charger unreachable: %s", err)
            self._ev_modbus_energy_last = None   # do not count across the gap
            self._ev_last_amps = 0
            self._ev_modbus_last_power_w = 0.0
            self._ev_last_reason = self._msg(
                f"Modbus charger unreachable: {err}",
                f"Modbus-lader ikke tilgængelig: {err}",
            )
            return {**self._ev_telemetry(0.0, 0, 0.0, self._ev_last_reason),
                    "ev_backend": "foxess_modbus", "ev_charger_online": False,
                    "charger_power_kw": 0.0}

        self._accumulate_modbus_charger_energy(
            float(state.get("power_kw") or 0.0), datetime.now(timezone.utc))

        ev_connected = state["connected"]

        # Plug-in detection → reset to the default-on-connect mode (mirror OCPP).
        # Default mode on a plug-in (Scheduled handling in _ev_mode_on_plug_in).
        if self._ev_mode_on_plug_in(ev_connected):
            self._ev_surplus_above_min_since_ts = None
            self._ev_surplus_below_min_since_ts = None
            self._ev_arm_drop_since_ts = None
            self._ev_cool_entry_ts = None
            self._ev_pv_drain_since_ts = None              # v1.13.7
            # Fresh session starts single-phase; let hysteresis upshift later.
            self._ev_modbus_phase = 1
            self._ev_modbus_phase_since_ts = None
            self._ev_modbus_avail_hist = []
            self._ev_modbus_import_hist = []
            self._ev_modbus_phase_avg_hist = []
            self._ev_modbus_import_since_ts = None
            self._ev_modbus_override_fail_since_ts = None
            self._ev_modbus_override_3ph_blocked_until = None
            self._ev_session_was_override_induced = False
            self._reset_override_ramp()
            self._reset_override_3ph_session()
            _LOGGER.info("EV plugged in (Modbus) — mode %s", self._ev_active_mode)
        self._set_ev_prev_connected(ev_connected)

        if not ev_connected:
            self._ev_last_amps = 0
            self._ev_modbus_last_power_w = 0.0
            self._ev_last_reason = self._msg(
                f"EV not connected (status: {state['status_label']})",
                f"EV ikke tilsluttet (status: {state['status_label']})",
            )
            return {**self._ev_telemetry(0.0, 0, 0.0, self._ev_last_reason),
                    "ev_backend": "foxess_modbus", "ev_charger_online": True,
                    "ev_status_label": state["status_label"],
                    "charger_power_kw": 0.0, "charger_status": state["status_label"]}

        # ── Available surplus for the EV (export-aware, stable) — v0.59.0 ────
        # Drive the target off actual grid flow, not solar-minus-load: the
        # FoxESS load CT includes the car, so solar−load oscillates as the car
        # ramps (the estimate chased itself across the phase thresholds and the
        # car ended up stopping while solar was exported). The car's true
        # headroom is what it already draws PLUS what is spilling to grid, minus
        # any grid import — a quantity conserved as the car ramps (draw up,
        # export down by the same amount), so it doesn't thrash, and it credits
        # exported power so a full battery feeds the car instead of the grid.
        home_power_w = evcc_state.get("homePower", 0) or 0
        pv_power_w   = evcc_state.get("pvPower", 0) or 0
        grid_power_w = evcc_state.get("gridPower", 0) or 0
        grid_export_kw = max(0.0, -grid_power_w / 1000.0)
        grid_import_kw = max(0.0, grid_power_w / 1000.0)
        ev_current_kw  = state["power_kw"]
        # v1.10.1 — cache the live draw so the main accounting tick (which
        # runs BEFORE this controller each cycle) can backfill
        # `ev_charge_power_w` next time round, the same one-tick-lagged
        # pattern already used for the OCPP ChargePoint's `power_w`.
        self._ev_modbus_last_power_w = ev_current_kw * 1000.0
        house_load_kw  = home_power_w / 1000.0
        solar_kw       = pv_power_w / 1000.0
        battery_charge_kw = max(0.0, float(self._get_float_state(
            self.config.get(CONF_BATTERY_CHARGE_ENTITY, FOXESS_BATTERY_CHARGE_POWER), 0.0,
        ) or 0.0))
        battery_discharge_kw = max(0.0, float(self._get_float_state(
            self.config.get(CONF_BATTERY_DISCHARGE_ENTITY, FOXESS_BATTERY_DISCHARGE_POWER), 0.0,
        ) or 0.0))
        priority_soc = float(self._stored.get(
            "ev_battery_priority_soc",
            self.config.get(CONF_EV_BATTERY_PRIORITY_SOC, DEFAULT_EV_BATTERY_PRIORITY_SOC),
        ))
        # Resolve the active mode (needed by the phase decision + anti-flap).
        effective_mode, active_link = self._resolve_effective_ev_mode(self._ev_active_mode)
        self._ev_effective_mode = effective_mode
        self._ev_active_schedule_link = active_link

        # Above the EV battery-priority SoC, power going INTO the house battery
        # also counts as available, so the car takes priority over topping the
        # battery past that point (your "prioritise the car above 80%").
        # v1.24.4 — in PV+battery mode at any SoC: solar above the 4.14 kW
        # baseline goes to the car, not into the house battery.
        available_kw = self._ev_available_surplus_kw(
            ev_current_kw, grid_export_kw, grid_import_kw,
            battery_charge_kw, battery_discharge_kw, battery_soc,
            0.0 if effective_mode == EV_MODE_PV_BATTERY else priority_soc,
        )
        # Fallback to the solar-minus-load estimate only if the grid-flow signal
        # is unusable (no draw, no export and no import — e.g. grid sensors
        # missing), so the controller still works without grid sensors.
        if available_kw <= 0.0 and grid_export_kw <= 0.0 and grid_import_kw <= 0.0:
            non_ev_load_kw = max(0.0, house_load_kw - ev_current_kw)
            available_kw = max(0.0, solar_kw - non_ev_load_kw)
        # Median-of-3 spike filter: the export/draw/discharge sensors briefly
        # disagree during a phase switch or ramp (one tick can read near-zero
        # while the car is actually pulling kW), which would otherwise trigger a
        # false stop → re-arm thrash. The median rejects a single bad tick
        # without lagging genuine trend changes.
        self._ev_modbus_avail_hist.append(available_kw)
        self._ev_modbus_avail_hist = self._ev_modbus_avail_hist[-3:]
        available_kw = sorted(self._ev_modbus_avail_hist)[len(self._ev_modbus_avail_hist) // 2]
        # v1.10.6 — median-filter grid import too, used ONLY at the override
        # ENTRY gate below. A full battery does brief (~15 s) charge/discharge
        # balancing pulses that flip the meter to import for a single tick; the
        # v1.10.2 gate read raw import, so such a blip could misfire the
        # curtailment override off and reset its harvest ramp. Median-of-3
        # rejects the single-tick blip without lagging a genuine sustained
        # deficit — which the in-flight ramp back-off and the 120 s drain guard
        # still evaluate on RAW import, so real over-draw protection is
        # unchanged.
        self._ev_modbus_import_hist.append(grid_import_kw)
        self._ev_modbus_import_hist = self._ev_modbus_import_hist[-3:]
        grid_import_med = sorted(self._ev_modbus_import_hist)[len(self._ev_modbus_import_hist) // 2]

        # ── Phase decision: single vs three-phase ────────────────────────────
        # Hysteresis on a ROLLING AVERAGE of the available surplus (v0.59.6),
        # gated by the hardware suspend interval. The averaging window is the
        # dwell: it rides out brief clouds (no spurious downshift) and brief sun
        # peaks (no spurious upshift). Crucially — unlike the v0.59.5 countdown
        # timers — a single sample above/below the threshold cannot reset it, so
        # a choppy day whose instantaneous surplus oscillates across the line no
        # longer strands the charger on three-phase below its 4.14 kW floor.
        now_ts = datetime.now(timezone.utc)
        # Phase-switch / suspend interval — dashboard-adjustable (v0.59.13). The
        # L11PMC was verified to accept a 1-min value on reg 0x300B (the
        # documented 5-min "minimum" is not hardware-enforced), so switches can
        # be far snappier. The hardware write is held at the floor; this gates
        # only the controller's anti-thrash window.
        suspend_interval_min = max(1, int(float(self._stored.get(
            "ev_modbus_suspend_interval_min", EV_MODBUS_SUSPEND_INTERVAL_MIN))))
        interval_s = suspend_interval_min * 60
        since_switch = (
            (now_ts - self._ev_modbus_phase_since_ts).total_seconds()
            if self._ev_modbus_phase_since_ts is not None else interval_s + 1
        )
        # Append this tick's surplus and drop samples older than the window.
        # Window is dashboard-adjustable (v0.71.0); shorter = snappier upshift, the
        # downshift stays sticky via its own dwell. Floored at 60 s.
        phase_avg_window_s = max(60, int(60 * float(self._stored.get(
            "ev_modbus_phase_avg_window_min",
            EV_MODBUS_PHASE_AVG_WINDOW_SECONDS / 60))))
        self._ev_modbus_phase_avg_hist.append((now_ts, available_kw))
        cutoff = now_ts - timedelta(seconds=phase_avg_window_s)
        self._ev_modbus_phase_avg_hist = [
            (t, v) for (t, v) in self._ev_modbus_phase_avg_hist if t >= cutoff
        ]
        avg_avail_kw = (
            sum(v for _, v in self._ev_modbus_phase_avg_hist)
            / len(self._ev_modbus_phase_avg_hist)
        )
        # Upshift threshold is dashboard-adjustable (v0.59.8); falls back to the
        # const default. v0.70.0 — clamp it at least EV_MODBUS_MIN_DEADBAND_KW above
        # the downshift line so the hysteresis band can never be made pathologically
        # thin (the slider's 4.3 floor vs the 4.2 downshift gave a 0.1 kW band that
        # flapped on any noise).
        upshift_kw = max(
            EV_MODBUS_DOWNSHIFT_KW + EV_MODBUS_MIN_DEADBAND_KW,
            float(self._stored.get("ev_modbus_upshift_kw", EV_MODBUS_UPSHIFT_KW)),
        )
        # ── Battery-full override → three-phase escalation (v0.59.13) ─────────
        # When the override is active (battery full + export blocked + sun) the
        # surplus signal is pinned ~0, so the rolling-average decision would keep
        # us single-phase — capping the car at ~3.7 kW while the inverter can
        # produce far more (measured 7.2 kW curtailed). Force three-phase to
        # reach the curtailed PV. If three-phase can't be sustained (grid imports
        # at the 6 A floor → PV < 4.14 kW), the grid-drain guard sets
        # `_ev_modbus_override_3ph_blocked_until` and we fall back to single.
        ovr_max_soc = int(self._stored.get(
            "battery_max_soc", self.config.get("battery_max_soc", DEFAULT_BATTERY_MAX_SOC)))
        override_cooldown_active = (
            self._ev_probe_cooldown_until is not None
            and now_ts < self._ev_probe_cooldown_until)
        # Regime A — "solar would be wasted" → bump the car to three-phase to
        # absorb it. Fires when the inverter is actively curtailing PV (reg 49251:
        # export-limited with nowhere to store the surplus — covers a full battery,
        # a physical export cap, AND installs with no battery / an empty one), OR
        # the legacy case of a price export-block with the battery near full. The
        # flag path carries no SoC gate, so battery-less installs still grab
        # curtailed solar instead of clipping it.
        #
        # v0.75.3 — the near-full gate used `battery_max_soc - 2` (98% with the
        # default 100% max), which missed a confirmed real case at 97% SoC:
        # export blocked (price floor active), PV suppressed to
        # ~1-2.7 kW despite clear evidence it could do 5-6 kW, battery genuinely
        # tapering. Switched to a fixed EV_OVERRIDE_NEAR_FULL_SOC (96%), measured
        # directly against this battery's actual charge-taper onset rather than
        # derived from the configurable max-SoC setting.
        #
        # v0.75.14 — extended from EV_MODE_PV-only to also cover PV_BATTERY.
        # PV_BATTERY mode's own gap-filling logic (below, in
        # _compute_ev_target_kw) will happily drain the house battery to cover
        # the EV once solar surplus reads low — exactly the MPPT-throttled
        # reading this override exists to see through. The
        # `battery_discharge_kw <= ...THRESHOLD_KW` gate immediately below is
        # the backoff: it already requires the battery to NOT be discharging
        # before the override activates at all, and `_update_override_ramp`
        # re-checks live discharge on every subsequent tick. So the moment
        # PV_BATTERY's own logic starts genuinely draining the battery to cover
        # the gap, this override backs off on its own — it can only ever force
        # three-phase and ramp current while the battery stays idle, i.e. while
        # what's being harvested really is otherwise-wasted curtailed PV, not
        # battery power dressed up as solar.
        #
        # v1.10.2 — added the grid-import gate. Live-diagnosed: with
        # battery at 100% and export blocked, the SoC-fallback branch fired
        # correctly by its own logic, but the inverter did not respond by
        # lifting MPPT or discharging the battery — it just imported from the
        # grid to cover the EV's forced draw, for as long as the override
        # stayed active (confirmed with a live A/B/A test: locking the EV out
        # showed no deficit at all; switching it back to pv reproduced the
        # override immediately, with battery discharge pinned at 0 kW through
        # sustained 0.3-1.4 kW grid import the whole time it was active, then
        # jumping to 1.9-2.4 kW the instant the override itself backed off).
        # A genuine curtailment scenario — PV throttled down with nowhere for
        # the surplus to go — implies supply already roughly matches demand,
        # so grid import should read ~0; if grid is already importing before
        # the override even engages, there is no free/wasted solar sitting
        # around to harvest, only a real deficit that forcing more EV draw on
        # top of can only worsen. Reuses the same 0.3 kW threshold the ramp's
        # own back-off logic already uses, so entry and in-flight behavior are
        # governed by one consistent number.
        override_active = (
            effective_mode in (EV_MODE_PV, EV_MODE_PV_BATTERY)
            and solar_kw > 0.1
            and not override_cooldown_active
            and battery_discharge_kw <= EV_OVERRIDE_RAMP_BATTERY_DISCHARGE_THRESHOLD_KW
            # v1.10.6 — median-filtered import (not raw) so a single-tick
            # battery-balancing blip can't misfire the override off + reset its
            # ramp; the in-flight ramp/drain guards still use raw import.
            and grid_import_med <= EV_OVERRIDE_RAMP_GRID_IMPORT_THRESHOLD_KW
            and (
                self._pv_power_limited_flag
                or (self._current_floor_block is not None
                    and battery_soc >= EV_OVERRIDE_NEAR_FULL_SOC)
            ))
        override_3ph_blocked = (
            self._ev_modbus_override_3ph_blocked_until is not None
            and now_ts < self._ev_modbus_override_3ph_blocked_until)
        # v1.12.0 — sticky 3φ hold through brief PV dips. `override_active`'s
        # entry gate (above) re-checks `battery_discharge <= 0.3` and
        # `grid_import_med <= 0.3` EVERY tick — so it self-de-asserts the instant
        # a 3φ hold causes any battery draw / grid import, which flipped
        # `override_3ph` False, re-armed the v1.10.8 fast-downshift, and flapped
        # to 1φ every ~70 s (measured live). Once on 3φ, keep preferring 3φ
        # while the curtailment premise holds — independent of the instantaneous
        # draw. The dip-dwell below (a time budget, not the flip-flopping entry
        # gate) is what decides when to fall back to 1φ.
        #
        # PRICE DOES NOT GATE THE ESCALATION. When the battery is full and export
        # is blocked, PV above the single-phase wall (~3.7 kW) is being CURTAILED —
        # thrown away by the inverter. Grabbing it into the car at three-phase is
        # free harvest at ANY price, so the escalation/hold below is premised only
        # on the curtailment fingerprint (battery full + export blocked, or the
        # PV-limited flag), never on the sell price.
        #   v1.12.1 — v1.12.0 wrongly required `bridge_ok` (sell price < 0) here,
        #   so at a positive/low price the override could not reach three-phase and
        #   the curtailed PV went unharvested: the car sat pinned at the 1φ wall
        #   while raw PV tracked the load and the excess was thrown away.
        #
        # `bridge_ok` still exists, but its ONLY job is the dip-dwell downshift
        # below: once on three-phase, if a SUSTAINED deficit appears (a real
        # battery/grid drain, not free harvest), keep three-phase only when selling
        # is a loss or PV is genuinely curtailed — otherwise throttle to 1φ. That
        # is the user's rule and it fixes the "5 kW while draining 0.3 kW from a
        # 96 % battery at a positive price" case, without blocking free harvest.
        selling_at_a_loss = (getattr(self, "_ev_export_price_raw", 0.0) or 0.0) < 0.0
        # v1.13.9 — the curtailment premise (`_pv_power_limited_flag`) shields
        # this bridge from firing on real battery drain: when battery is full
        # and MPPT is throttled, the flag stays True even during ticks where
        # PV briefly can't cover 3φ min and the house battery covers the gap.
        # Grid import stays ~0 (FoxESS prefers battery over grid), so the
        # existing v1.10.8 fast-downshift also misses. Observed live:
        # ~5 % SoC drop over 30 min on a partly-cloudy afternoon while the
        # override cycled and this bridge held 3φ. The `selling_at_a_loss`
        # branch stays uncondional — if export is genuinely negative, keep
        # bridging because stopping would waste worse. Scoped to PV only: in
        # PV_BATTERY the user has explicitly opted in to battery-covered
        # charging.
        # v1.13.11 — PV+Battery's own floor-fill (below) draws the battery for
        # every sub-4.14kW solar shortfall, all day, independent of price or
        # curtailment. Without this term the v1.12.0 budget above sees that as
        # an ordinary unfunded deficit and force-downshifts after 3 minutes —
        # bridge_ok's existing PV_BATTERY carve-out only fires alongside
        # `_pv_power_limited_flag`, which a plain daytime shortfall never sets.
        pv_battery_floor = self._ev_pv_battery_floor_soc(floor_soc)
        pv_battery_filling = (
            effective_mode == EV_MODE_PV_BATTERY and battery_soc > pv_battery_floor
        )
        bridge_ok = selling_at_a_loss or (
            self._pv_power_limited_flag
            and (effective_mode == EV_MODE_PV_BATTERY
                 or battery_discharge_kw <= EV_OVERRIDE_RAMP_BATTERY_DISCHARGE_THRESHOLD_KW)
        ) or pv_battery_filling
        override_holding = (
            self._ev_modbus_phase == 3
            and not override_3ph_blocked
            and effective_mode in (EV_MODE_PV, EV_MODE_PV_BATTERY)
            # v1.13.9 — matching guard: `override_holding` pins the phase
            # preference to 3 whenever the curtailment premise holds. Once
            # battery is genuinely paying, pinning at 3φ means we bridge from
            # battery even though the harvest excuse ("PV is being wasted")
            # no longer applies — PV that's now being consumed by house load
            # isn't wasted, it's being covered by battery. Same PV-only
            # scoping as bridge_ok above.
            and (effective_mode == EV_MODE_PV_BATTERY
                 or battery_discharge_kw <= EV_OVERRIDE_RAMP_BATTERY_DISCHARGE_THRESHOLD_KW)
            and (
                self._pv_power_limited_flag
                or (self._current_floor_block is not None
                    and battery_soc >= EV_OVERRIDE_NEAR_FULL_SOC)
            ))
        # Escalate the override to 3φ to harvest curtailed PV whenever the override
        # premise holds — regardless of price. The dip-dwell below is the economic
        # backstop that drops to 1φ on a sustained unfunded drain.
        override_escalate = override_active
        if effective_mode == EV_MODE_FULL:
            phase_pref = 3
        elif (override_escalate or override_holding) and not override_3ph_blocked:
            phase_pref = 3   # escalate / hold three-phase to harvest curtailed PV
        elif pv_battery_filling:
            # v1.13.11 — PV+Battery's baseline is three-phase, not a solar-
            # gated upshift: the mode's target formula already asks for the
            # 4.14 kW floor (battery-topped) whenever it's above its own
            # floor, so the phase must follow suit rather than waiting on
            # `avg_avail_kw`, which deliberately excludes battery entirely
            # (that exclusion is correct for every other mode — see
            # `_ev_available_surplus_kw`'s docstring — but PV+Battery has
            # explicitly opted out of it).
            phase_pref = 3
        elif avg_avail_kw >= upshift_kw:
            phase_pref = 3
        elif avg_avail_kw < EV_MODBUS_DOWNSHIFT_KW:
            phase_pref = 1
        else:
            phase_pref = self._ev_modbus_phase   # within the hysteresis band — hold
        override_3ph = (override_escalate or override_holding) and not override_3ph_blocked
        # Grid-import guard (v0.70.0 — now SUSTAINED). On 3φ and not curtailing, drop
        # to 1φ when the car is genuinely buying from the grid (no battery, or an
        # empty one, can't cover the shortfall). A full battery does brief
        # charge/discharge balancing pulses that flip the meter to import for ~15 s
        # even under steady sun, so an instantaneous check bounced the phase on those
        # blips. Require the import to be CONTINUOUS for EV_MODBUS_IMPORT_SUSTAINED_
        # SECONDS: the balancing blips reset the timer on each zero-import tick and
        # never accumulate, while a real shortfall (continuous import) trips it.
        # v0.72.0 — exempt EV_MODE_FULL: that mode's entire purpose is to charge at
        # max rate regardless of solar, so sustained grid import is intentional, not
        # a shortfall. Without this exemption the guard tripped ~90 s into every
        # full-power session (verified live: continuous ~11 kW import from 04:19:52,
        # guard fired at 04:21:35, dropping the car to 1φ/~2.9 kW for ~50 s before
        # Full mode forced it back to 3φ — a repeating ramp-up/drop-back cycle).
        # PV_BATTERY is NOT exempt: it only draws the house battery to cover a
        # shortfall, never the grid, so sustained import there still means the
        # protection should fire.
        import_sustained_s = max(0, int(float(self._stored.get(
            "ev_modbus_import_sustained_sec", EV_MODBUS_IMPORT_SUSTAINED_SECONDS))))
        if (self._ev_modbus_phase == 3 and not override_3ph
                and effective_mode != EV_MODE_FULL
                and grid_import_kw > EV_MODBUS_IMPORT_DOWNSHIFT_KW):
            if self._ev_modbus_import_since_ts is None:
                self._ev_modbus_import_since_ts = now_ts
            importing_on_3ph = (
                (now_ts - self._ev_modbus_import_since_ts).total_seconds()
                >= import_sustained_s)
        else:
            self._ev_modbus_import_since_ts = None
            importing_on_3ph = False
        # v1.10.8 — battery-full fast downshift. The 90 s sustained-import grace
        # (importing_on_3ph) and the 300 s downshift dwell both exist to ride out
        # brief sub-floor dips on BATTERY COVER: the battery absorbs the gap so no
        # grid flows, and a phase flap would be pointless churn. When the battery is
        # at/above the near-full mark there is no cover — a sub-floor surplus on 3φ
        # spills straight to the grid (measured: SoC 100%, car pinned at the 4.14 kW
        # 3φ floor while PV was only ~3 kW, ~1 kW imported for the whole hold). So
        # skip the grace and drop to 1φ as soon as the MEDIAN import (single-tick
        # battery-balancing blips already rejected by the median-of-3) confirms real
        # over-draw. Same exemptions as the sustained guard: not during the
        # curtailment override's own 3φ escalation (that path has its own drain-guard
        # fallback), and not in Full mode. Because this only fires at a surplus 1φ can
        # fully absorb (we are on 3φ yet importing → PV < the 4.14 kW floor, far below
        # the 5.5 kW upshift line), 1φ is the stable choice and it cannot bounce back
        # to 3φ — no flap. The interval_s floor below still bounds it to ≥1 switch/min.
        battery_full_importing = (
            self._ev_modbus_phase == 3
            and not override_3ph
            and effective_mode != EV_MODE_FULL
            and battery_soc >= EV_OVERRIDE_NEAR_FULL_SOC
            and grid_import_med > EV_MODBUS_IMPORT_DOWNSHIFT_KW
        )
        if importing_on_3ph or battery_full_importing:
            phase_pref = 1
        # v0.69.0 — Asymmetric anti-flap dwell. UPSHIFT (→3φ) stays fast: only the
        # rolling average gates it, so the car grabs solar immediately. DOWNSHIFT
        # (→1φ) must see the low surplus persist this long since the last switch —
        # because the surplus signal subtracts battery discharge, a passing cloud
        # the battery harmlessly covers still collapses the signal below the
        # downshift line; without the dwell that bounces 1φ↔3φ. Holding 3φ rides the
        # dip out on battery cover. Exempt: the import guard (drop at once when truly
        # buying), the battery-full fast downshift (v1.10.8 — no battery cover exists
        # at full SoC, so don't linger on 3φ importing), and the curtailment override
        # (Regime A bump-up never delayed).
        # v1.13.11 — PV+Battery reaching its own hardware floor is a deliberate,
        # already-decided stop, not cloud flicker to ride out. Without this
        # exemption the 5-minute dwell above holds the phase at 3 for up to 5
        # more minutes after the floor is hit, during which the brief-dip hold
        # below would keep re-forcing the 4.14 kW minimum — drawing the
        # battery past the floor it was just told to respect.
        pv_battery_floor_crossed = (
            effective_mode == EV_MODE_PV_BATTERY and battery_soc <= pv_battery_floor
        )
        going_down = phase_pref < self._ev_modbus_phase
        if (going_down and not importing_on_3ph and not battery_full_importing
                and not pv_battery_floor_crossed):
            required_dwell = max(interval_s, int(60 * float(self._stored.get(
                "ev_modbus_downshift_dwell_min",
                EV_MODBUS_DOWNSHIFT_DWELL_SECONDS / 60))))
        else:
            required_dwell = interval_s
        if phase_pref != self._ev_modbus_phase and since_switch >= required_dwell:
            _LOGGER.info(
                "EV Modbus phase switch %dφ → %dφ (avg surplus %.2f kW, now %.2f kW, "
                "import %.2f kW, dwell %ds)",
                self._ev_modbus_phase, phase_pref, avg_avail_kw, available_kw,
                grid_import_kw, required_dwell,
            )
            self._ev_modbus_phase = phase_pref
            self._ev_modbus_phase_since_ts = now_ts
        PHASES = self._ev_modbus_phase

        # Per-phase amp bounds from the min/max dropdowns (stored on a 3-phase
        # basis): recover the amps the user picked and apply to the ACTIVE phase.
        sel_min_amps = self._kw_to_amps(
            float(self._stored.get("ev_min_charge_kw", DEFAULT_EV_MIN_CHARGE_KW)))
        sel_max_amps = self._kw_to_amps(
            float(self._stored.get("ev_max_charge_kw", DEFAULT_EV_MAX_CHARGE_KW)))
        min_amps_sel = max(EV_MODBUS_MIN_AMPS, min(EV_MODBUS_MAX_AMPS, sel_min_amps))
        max_amps_sel = max(min_amps_sel, min(EV_MODBUS_MAX_AMPS, sel_max_amps))
        min_kw = self._amps_to_kw(min_amps_sel, PHASES)
        max_kw = self._amps_to_kw(max_amps_sel, PHASES)

        # Charging-current step (v0.59.9). The Modbus current register has 0.1 A
        # resolution; the default 1.0 A reproduces the prior whole-amp behaviour,
        # finer steps track the solar surplus more closely. The step is applied
        # inside _compute_ev_target_kw (where the surplus is floored to a step),
        # so the returned target_kw is already step-aligned.
        try:
            current_step = float(self._stored.get(
                CONF_EV_MODBUS_CURRENT_STEP, DEFAULT_EV_MODBUS_CURRENT_STEP))
        except (TypeError, ValueError):
            current_step = 1.0
        if current_step <= 0:
            current_step = 1.0

        target_kw, reason = self._compute_ev_target_kw(
            effective_mode, available_kw, battery_soc, floor_soc,
            min_kw, max_kw, priority_soc,
            grid_export_kw=grid_export_kw, ev_last_amps=self._ev_last_amps,
            phases=PHASES, current_step=current_step,
            mode_just_changed=self._ev_mode_change_pending,
            battery_discharge_kw=battery_discharge_kw,
        )
        # Convert the (already step-aligned) target to per-phase amps at the
        # register's native 0.1 A resolution, clamped to the user's envelope.
        if target_kw <= 0:
            target_amps = 0
        else:
            raw_amps = target_kw * 1000.0 / (EV_VOLTAGE * PHASES)
            target_amps = round(
                max(min_amps_sel, min(max_amps_sel, raw_amps)), 2)

        # v1.10.4 — surplus-tracking ramp-up cap (see the const.py comment on
        # CONF_EV_SURPLUS_RAMP_STEP_A for the live-diagnosed reasoning). Only
        # caps INCREASES — a downward move is always the safe direction, so it
        # stays immediate. Bypassed on a deliberate mode change, same as the
        # other mode-change bypasses tonight (respond immediately rather than
        # ramp through a transition the user just asked for). The battery-full
        # override below has its own, separate ramp and is unaffected: it only
        # ever raises target_amps further, never reads this cap.
        #
        # v1.10.5 — base the ramp on the phase-minimum floor, not raw
        # _ev_last_amps. On a fresh IDLE→charge start _ev_last_amps is 0, so
        # counting up from 0 wasted 2-3 ticks commanding sub-minimum values
        # (the charger clamps them all to its ~6 A hardware floor anyway)
        # before the ramp even cleared that floor — leaving the car stuck at
        # minimum while real surplus went unharvested, on a choppy day often
        # for the whole short session. Flooring the base at min_amps_sel lets a
        # fresh start jump straight into a sane band, while still step-limiting
        # a genuine mid-session surplus jump (the case the cap was added for,
        # where _ev_last_amps is already high so the floor is a no-op).
        ramp_limited = False
        if not self._ev_mode_change_pending:
            ramp_step_a = float(self._stored.get(
                CONF_EV_SURPLUS_RAMP_STEP_A, DEFAULT_EV_SURPLUS_RAMP_STEP_A))
            ramp_base = max(self._ev_last_amps, min_amps_sel)
            if target_amps > ramp_base:
                capped = round(min(target_amps, ramp_base + max(0.1, ramp_step_a)), 2)
                ramp_limited = capped < target_amps
                target_amps = capped

        # No separate battery-discharge hard-stop here (unlike the v0.54.0 OCPP
        # fix): `available_kw` already subtracts battery discharge, so by energy
        # balance it equals the true solar surplus. The target therefore tracks
        # the solar exactly and the car ramps down to match rather than draining
        # the battery — a hard stop would just cause stop/export/restart cycling.

        # ── Battery-full override (v0.59.10) ──────────────────────────────────
        # Ported from the OCPP controller, which the Modbus path never reaches
        # (_run_ev_controller hands off to this method before the override code).
        # Breaks the export-blocked + battery-full curtailment deadlock: when the
        # price-floor block is open (export blocked on a low/negative price), the
        # house battery is full, and PV is producing, the inverter throttles MPPT
        # to the AC load — so the export-aware surplus reads ~0, the car never
        # starts, and PV stays curtailed. Actively ramp the EV draw while watching
        # grid import / battery discharge so it harvests only the otherwise-wasted
        # PV; once MPPT lifts and real surplus appears, normal tracking returns a
        # higher target and the override yields.
        override_forcing = False
        # Fresh session about to begin → clear the override session marker so
        # only genuinely override-induced sessions get the soft cool-down.
        if self._ev_last_amps == 0:
            self._ev_session_was_override_induced = False
        # `override_active` was computed in the phase decision above (it also
        # drives the three-phase escalation). PHASES is already 3 here when the
        # override escalated, so the ramp climbs on three-phase to harvest the
        # curtailed PV the single-phase wall couldn't reach.
        if override_active:
            ramp_amps = self._update_override_ramp(
                now_ts, grid_import_kw, battery_discharge_kw,
                min_amps_sel, max_amps_sel,
            )
            ramp_kw = self._amps_to_kw(ramp_amps, PHASES)
            if target_amps <= ramp_amps:
                target_amps = ramp_amps
                override_forcing = True
                self._ev_session_was_override_induced = True
                reason = self._msg(
                    f"Override: battery full ({battery_soc:.0f}%/{ovr_max_soc}%) + export "
                    f"blocked — EV draws {ramp_amps:g} A {PHASES}φ ({ramp_kw:.2f} kW), "
                    f"grid import {grid_import_kw:.2f} kW (raw PV {solar_kw:.2f} kW)",
                    f"Override: batteri fuldt ({battery_soc:.0f}%/{ovr_max_soc}%) + eksport "
                    f"blokeret — EV trækker {ramp_amps:g} A {PHASES}φ ({ramp_kw:.2f} kW), "
                    f"net-import {grid_import_kw:.2f} kW (rå PV {solar_kw:.2f} kW)",
                )
            # 1φ drain guard (kept): if the override is on SINGLE-phase and can't
            # even cover the 1φ minimum (~1.4 kW) from PV — ramp pinned at min yet
            # still importing for a sustained stretch — there is nothing to
            # harvest, so cool down. v1.12.0 — the old THREE-phase branch of this
            # guard (block 3φ + fall to 1φ) is gone; the bounded bridge budget
            # below now governs the 3φ hold instead, so a brief dip is ridden out
            # rather than flapping.
            if (PHASES == 1
                    and ramp_amps <= min_amps_sel
                    and grid_import_kw > EV_OVERRIDE_RAMP_GRID_IMPORT_THRESHOLD_KW):
                if self._ev_modbus_override_fail_since_ts is None:
                    self._ev_modbus_override_fail_since_ts = now_ts
                elif (now_ts - self._ev_modbus_override_fail_since_ts).total_seconds() >= 120:
                    self._ev_modbus_override_fail_since_ts = None
                    self._reset_override_ramp()
                    self._ev_probe_cooldown_until = (
                        now_ts + timedelta(seconds=EV_CURTAILMENT_PROBE_COOLDOWN_SECONDS))
                    target_amps = 0
                    override_forcing = False
                    reason = self._msg(
                        "Override paused: MPPT not lifting (grid import at minimum) "
                        "— cooling down before retry",
                        "Override pause: MPPT løfter ikke (net-import ved minimum) "
                        "— afkøling før nyt forsøg",
                    )
            else:
                self._ev_modbus_override_fail_since_ts = None
        else:
            self._ev_modbus_override_fail_since_ts = None
            self._reset_override_ramp()

        # ── 3φ dip-bridge dwell (v1.12.0) ────────────────────────────────────
        # `override_3ph` is now sticky (see the phase decision), so it holds 3φ
        # through PV dips instead of flapping. Here we decide when a dip has gone
        # on too long to keep bridging: while on 3φ and in DEFICIT (PV can't cover
        # the 4.14 kW floor, so grid import or battery discharge is bridging), run
        # a timer. A brief dip clears the deficit → timer resets → the car keeps
        # harvesting at 3φ. Only when the deficit persists CONTINUOUSLY past the
        # user's "hold" budget do we give up 3φ and fall back to 1φ, with a
        # cooldown so it can't immediately re-escalate and re-flap. Since the
        # deficit rate is capped by the 3φ floor gap, bounding the *time* also
        # bounds the battery/grid spent — no separate energy budget needed.
        # v1.12.0 — applies to ANY 3φ (override or normal). While on 3φ and in
        # DEFICIT (grid import or battery discharge bridging the 4.14 kW floor),
        # decide whether the bridge is worth continuing:
        #   • selling at a loss / genuine curtailment (bridge_ok) → KEEP 3φ:
        #     exporting is worthless, so cram the surplus into the car even at a
        #     little battery/grid cost. The timer just resets — no fall-back.
        #   • otherwise → run the hold timer; a brief dip clears the deficit and
        #     resets it (stay 3φ, harvesting), but once the deficit persists past
        #     the user's hold budget, drop to 1φ (+ cooldown, so it can't re-flap)
        #     — let the car take only what solar gives and the excess top the
        #     battery / export for value, rather than draining the battery into
        #     the car. This also stops the normal-mode slow battery-drain at high
        #     SoC (the "5 kW while pulling 0.3 kW from a 96% battery" case). The
        #     time bound is enough because the deficit rate is capped by the floor
        #     gap. Full mode exempt.
        if PHASES == 3 and effective_mode != EV_MODE_FULL:
            in_deficit = (
                grid_import_kw > EV_OVERRIDE_RAMP_GRID_IMPORT_THRESHOLD_KW
                or battery_discharge_kw > EV_OVERRIDE_RAMP_BATTERY_DISCHARGE_THRESHOLD_KW
            )
            if in_deficit and not bridge_ok:
                if self._ev_override_3ph_deficit_since_ts is None:
                    self._ev_override_3ph_deficit_since_ts = now_ts
                else:
                    hold_s = 60.0 * float(self._stored.get(
                        "ev_override_3ph_bridge_max_minutes",
                        DEFAULT_EV_OVERRIDE_3PH_BRIDGE_MAX_MINUTES))
                    held = (now_ts - self._ev_override_3ph_deficit_since_ts).total_seconds()
                    if held > hold_s:
                        # Sustained draw not worth bridging → single-phase. Force
                        # the phase (takes effect next tick) and block override
                        # re-escalation for the cooldown so it can't re-flap.
                        self._ev_modbus_phase = 1
                        self._ev_modbus_phase_since_ts = now_ts
                        self._ev_modbus_override_3ph_blocked_until = (
                            now_ts + timedelta(seconds=EV_OVERRIDE_3PH_RETRY_SECONDS))
                        self._reset_override_ramp()
                        self._ev_override_3ph_deficit_since_ts = None
                        reason = self._msg(
                            "3φ was drawing from the battery and export pays — dropping to single-phase",
                            "3φ trak fra batteriet og salg betaler sig — falder til enfaset",
                        )
            else:
                # Brief dip, or bridging is worth it (selling at a loss) — keep 3φ.
                self._ev_override_3ph_deficit_since_ts = None
        else:
            self._reset_override_3ph_session()

        # Brief-dip hold (v0.59.6): on three-phase, if the instantaneous surplus
        # can't meet the 3φ floor (target 0) but the rolling average still favors
        # three-phase (we are still PHASES==3), hold at the 3φ minimum rather
        # than stopping — so a passing cloud doesn't interrupt a genuinely sunny
        # session. This draws a small amount from the battery for those moments.
        # It is bounded: a sustained dip drops the rolling average below the
        # downshift threshold, the phase decision falls to single-phase (which
        # charges from solar only), and at most one suspend interval (~5 min)
        # elapses before that downshift takes effect. Replaces the old guard that
        # stopped the car cleanly (which on a choppy day meant long stalls).
        # v0.75.5 — skip the brief-dip hold on the tick right after a mode
        # change. The hold's premise is "this is a momentary cloud dip inside
        # an already-established 3-phase session", which doesn't apply the
        # instant the mode itself just changed — `_ev_modbus_phase` can still
        # read 3 from whatever mode was active a moment ago (e.g. Full),
        # forcing the new mode's correctly-computed 0 target back up to the
        # 3-phase minimum and defeating the same-version mode-change bypass
        # in _apply_ev_time_window below.
        # v1.17.2 — only bridge a zero that came from surplus falling below the
        # 3-phase floor. A zero from the battery-first gate means the car is
        # meant to be waiting for the house battery, and holding it at the
        # 3-phase minimum both defeated that gate and relabelled it as a cloud
        # dip. Observed live: on the first tick after a restart the controller
        # upshifted to three phases, the gate zeroed the target because the
        # battery was below the threshold, and the hold started the car anyway.
        # v1.40.1 — only hold a session that is already charging. After a
        # switch from Full to PV the phase stays at 3 for the downshift dwell,
        # so the one-tick mode-change skip above was not enough: the first tick
        # stopped the car, and the next tick restarted it at the three-phase
        # minimum from the house battery with no solar at all.
        if _brief_dip_hold_applies(
                PHASES, target_amps, self._ev_last_amps,
                self._ev_mode_change_pending, self._ev_battery_priority_hold):
            target_amps = min_amps_sel
            reason = self._msg(
                f"PV: surplus {available_kw:.1f} kW < 3φ floor — "
                f"holding at three-phase minimum (brief dip)",
                f"PV: overskud {available_kw:.1f} kW < 3φ-grænse — "
                f"holder ved trefaset minimum (kortvarigt dyk)",
            )

        final_amps = self._apply_ev_time_window(
            target_amps, probing=override_forcing,
            battery_discharge_kw=battery_discharge_kw,   # v1.13.7 drain guard
        )

        # Soft cool-down on override-induced session end (v0.59.10, mirror of the
        # OCPP path): when an override-induced session ends (was drawing, now
        # stopping), arm a cool-down before the override may fire again, so it
        # can't thrash on/off as surplus oscillates under partly-cloudy skies.
        if (self._ev_session_was_override_induced
                and self._ev_last_amps > 0
                and final_amps == 0):
            self._ev_probe_cooldown_until = now_ts + timedelta(
                seconds=EV_OVERRIDE_SOFT_COOLDOWN_SECONDS)
            self._ev_session_was_override_induced = False

        # Ramp handling (v0.59.2 → v1.10.4/v1.10.5): the target is the
        # median-smoothed true solar surplus. v0.59.2 originally applied NO
        # per-tick ramp clamp (let the current go straight to the target),
        # because the old slow ramp lagged rising PV and exported the
        # difference during the climb. v1.10.4 re-introduced a per-tick
        # ramp-UP cap (above, `ramp_step_a`) specifically to stop a multi-kW
        # single-tick surplus jump from outrunning the inverter's own
        # Self-Use loop and briefly importing from grid — but only on
        # increases, and v1.10.5 floors its base at the phase minimum so a
        # fresh start still jumps straight into a sane band. Downward moves
        # remain immediate, and the export-aware signal self-corrects any
        # momentary overshoot on the next tick.

        # Net import limit — last word on the current, after every rule above
        # that can raise it.
        final_amps, grid_limited = self._ev_grid_limit_amps(
            final_amps, PHASES, grid_import_kw, ev_current_kw, min_amps_sel,
            min(max(0.0, target_kw), max_kw), now_ts)
        if grid_limited:
            _grid_max = float(self._stored.get('grid_max_kw', GRID_MAX_KW))
            reason = self._msg(
                f"Throttled to the {_grid_max:.1f} kW net import limit",
                f"Begrænset til net-importgrænsen på {_grid_max:.1f} kW",
            )

        # Heartbeat: ALWAYS apply (unlike OCPP's dedup) so the setpoint never
        # expires. amps<=0 stops; amps>0 holds the chosen phase + sets current.
        try:
            await backend.async_apply(
                final_amps, phases=PHASES, status=state["status"],
                drawing=state["live_phases"] > 0,
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("FoxESS Modbus apply failed: %s", err)
        self._ev_last_amps = final_amps
        self._ev_last_rate_assert_ts = now_ts

        # Battery-lock (v0.59.10 — ported from the OCPP path): in FULL ("hurtig")
        # mode, lock the house battery while the car is actually drawing, so the
        # car's demand is met from solar + grid and never by raiding the house
        # battery. Releases automatically when the draw stops or the mode leaves
        # FULL. (PV-mode never needs this — its target tracks solar surplus and
        # the battery-full override yields if the battery is discharging.)
        self._ev_lock_demand = (
            effective_mode == EV_MODE_FULL
            and ev_current_kw > EV_BATTERY_LOCK_POWER_THRESHOLD_KW
        )
        want_lock = self._ev_lock_demand and not self._battery_charge_holds()
        if want_lock != self._ev_battery_locked:
            await self._set_battery_lock(want_lock)

        # Honest telemetry: report the power the commanded amps actually draw,
        # not the pre-cap/pre-hold target. Covers the COOLING hold (target 0 but
        # holding at minimum) AND the v1.10.5 ramp cap (target reduced below the
        # computed surplus target) — previously the tile showed e.g. "3.68 kW"
        # while the car drew the ~1.38 kW minimum, contradicting itself.
        reported_target_kw = target_kw
        if final_amps > 0:
            reported_target_kw = round(self._amps_to_kw(final_amps, PHASES), 2)
        # Mark the reason ramp-limited so the text matches the (lower) number —
        # unless the override subsequently raised the target past the cap.
        if ramp_limited and not override_forcing:
            reason = reason + self._msg(" (ramp-limited)", " (rampe-begrænset)")

        self._ev_last_reason = reason
        return {
            **self._ev_telemetry(
                reported_target_kw, final_amps, available_kw, reason,
                live_kw=ev_current_kw, charger_status=state["status"]),
            "ev_backend": "foxess_modbus",
            "ev_charger_online": True,
            "ev_status_label": state["status_label"],
            # Surface to the existing charger sensors so they reflect Modbus —
            # the OCPP power/status sources are dead in Modbus mode.
            "charger_power_kw": ev_current_kw,
            "charger_status": state["status_label"],
            "charger_phase_currents": [state["l1"], state["l2"], state["l3"]],
            "charger_live_phases": state["live_phases"],
            "charger_target_phases": PHASES,
            # v0.59.12 TEST — actual 0x300B value the charger holds (1=accepted sub-5, 5=clamped).
            "charger_suspend_interval": state.get("suspend_interval"),
        }

    @property
    def _currency(self) -> str:
        """The currency the user chose, for prices and amounts in messages."""
        return self.config.get(CONF_CURRENCY, DEFAULT_CURRENCY)

    def _msg(self, en: str, da: str) -> str:
        """Return a user-facing string in the integration's resolved language (v0.41.0).

        Both arguments are already-formatted strings; this just picks one.
        Danish HA → `da`, anything else → `en`.
        """
        return da if self._lang == "da" else en

    @staticmethod
    def _ev_session_demand_kw(
        *,
        connected: bool,
        charging_now: bool,
        effective_mode: str,
        requested_mode: str,
        live_kw: float,
        max_kw: float,
        drew_recently: bool = True,
    ) -> float:
        """Live EV demand the optimiser should treat as near-certain (v0.45.0, E1).

        Returns 0.0 unless the EV is plugged in AND in a forced-draw situation —
        actively charging, the controller's effective mode is pv+battery or full
        (fast), or the requested EVCC mode is now/minpv. Pure-PV charging returns
        0.0 because the solar→EV idle dynamics already account for it. When a
        session is forced, prefer the live charge power, else the learned max.

        v1.24.4 — the learned max only for a car that drew within
        EV_REQUEST_STALE_SECONDS. A car left on Full after it is full draws
        nothing; planning it at ~10 kW made the sun look spoken for and let the
        optimiser buy what the sun would fill (the live headroom already
        ignores such a car)."""
        forced = bool(connected) and (
            bool(charging_now)
            or effective_mode in (EV_MODE_PV_BATTERY, EV_MODE_FULL)
            or requested_mode in (EV_MODE_NOW, EV_MODE_MIN_PV)
        )
        if not forced:
            return 0.0
        if live_kw > 0.0:
            return live_kw
        return max(0.0, float(max_kw)) if drew_recently else 0.0

    def _ev_pv_stop_kw(self) -> float:
        """v1.21.1 — the surplus below which a PV-mode car stops charging.

        The Modbus backend follows the sun on one phase, so its floor is the
        minimum current at one phase (6 A = 1.38 kW). The OCPP path runs at
        the stored minimum, which is on a three-phase basis.
        """
        from .const import (  # noqa: PLC0415
            CONF_EV_CHARGER_BACKEND, DEFAULT_EV_CHARGER_BACKEND, EV_BACKEND_FOXESS_MODBUS,
            EV_MODBUS_MIN_AMPS,
        )
        min_kw = float(self._stored.get("ev_min_charge_kw", DEFAULT_EV_MIN_CHARGE_KW))
        if (self._setting(CONF_EV_CHARGER_BACKEND, DEFAULT_EV_CHARGER_BACKEND)
                == EV_BACKEND_FOXESS_MODBUS):
            amps = max(EV_MODBUS_MIN_AMPS, self._kw_to_amps(min_kw))
            return self._amps_to_kw(amps, 1)
        return min_kw

    def _physical_floor_soc(self) -> float:
        """v1.15.0 — the SoC the battery actually stops discharging at.

        Distinct from the export floor: that one is a policy reserve ("don't
        SELL below this"), while this is a hardware limit ("the battery cannot
        deliver below this"). The optimiser needs both — the export floor to
        gate selling, this one to bound the SoC state space — because the band
        between them is real energy the house still draws overnight.

        Reads the inverter's own on-grid Min-SoC, but prefers the value stashed
        by `_apply_export_floor_min_soc`: during a Force Discharge that register
        is temporarily RAISED to the export floor, so a naive live read mid-sell
        would report the export floor as the hardware limit and reintroduce
        exactly the conflation this exists to avoid.
        """
        prev = self._stored.get("export_min_soc_prev")
        if prev is not None:
            try:
                return max(0.0, min(100.0, float(prev)))
            except (TypeError, ValueError):
                pass
        entity = self.config.get(CONF_FOXESS_MIN_SOC_ENTITY, FOXESS_MIN_SOC_ON_GRID_ENTITY)
        hw_floor = self._get_float_state(entity)
        if hw_floor is None:
            return float(DEFAULT_PHYSICAL_FLOOR_SOC)
        return max(0.0, min(100.0, float(hw_floor)))

    def _ev_pv_battery_floor_soc(self, arbitrage_floor_soc: float) -> float:
        """v1.13.10 — the SoC limit PV+Battery mode may draw the house battery to.

        PV+Battery exists to bridge a solar shortfall from the battery, so the
        arbitrage/export reserve floor is the wrong limit for it (that floor is
        commonly 55-70 % once the dynamic reserve is active, which made the mode
        a no-op). The real limit is the inverter's own on-grid Min-SoC — it is
        read live rather than mirrored into a Solar AI setting so the two can
        never drift apart, and the inverter enforces it in hardware regardless.

        Falls back to the arbitrage floor if the entity is missing (a non-Modbus
        install has no hardware floor to read, so the conservative floor is the
        only safe answer), and never returns a value above it — this may only
        ever lower the limit, never raise it beyond what arbitrage already
        allows.
        """
        entity = self.config.get(CONF_FOXESS_MIN_SOC_ENTITY, FOXESS_MIN_SOC_ON_GRID_ENTITY)
        hw_floor = self._get_float_state(entity)
        if hw_floor is None:
            return float(arbitrage_floor_soc)
        return min(float(arbitrage_floor_soc), max(0.0, hw_floor))

    def _compute_ev_target_kw(
        self, mode: str, solar_surplus: float, battery_soc: float,
        floor_soc: float, min_kw: float, max_kw: float,
        priority_soc: float = 80.0,
        grid_export_kw: float = 0.0,
        ev_last_amps: int = 0,
        phases: int = EV_PHASES,
        current_step: float = 1.0,
        mode_just_changed: bool = False,
        battery_discharge_kw: float = 0.0,
    ) -> tuple[float, str]:
        """Pure mode→target translation. Returns (target_kw, human-readable reason).

        Battery-priority threshold (v0.26.4): in PV mode, EV charging is held
        off until `battery_soc >= priority_soc`. The inverter naturally diverts
        solar surplus to the battery while the EV target is 0, so the battery
        fills first; once the threshold is reached, EV resumes normal surplus
        tracking. FULL mode ignores this (user wants max charge regardless of
        battery state), and PV+Battery does too — that mode's whole purpose is
        to draw the battery for the car, so gating it on battery fullness would
        contradict itself. (Docstring corrected in v1.13.10: it claimed the gate
        covered PV+battery, but the code has always checked `mode == EV_MODE_PV`
        only.)

        v0.39.19 — `grid_export_kw` bypasses the priority gate. When the
        inverter is actively exporting more than `min_kw` to the grid,
        the priority gate's "fill battery first" purpose is moot: PV
        already exceeds battery + house combined, the excess is being
        given away to the grid at sell price. Releasing the gate lets
        the EV consume the export at buy-price savings (typically a
        0.5-1.0 DKK/kWh net win per diverted kWh).

        v0.39.20 — `ev_last_amps` further narrows the gate to apply only
        when the EV is IDLE (`ev_last_amps == 0`). Once the EV is
        already charging, the gate's purpose ("don't start the EV mid-
        battery-fill") is moot — the start has already happened. Re-
        applying the gate during charging caused thrashing in v0.39.19:
        the EV's own draw would consume the export → grid_export drops
        to 0 → gate re-activates → target = 0 → stop_window → EV stops
        → export resumes → gate releases → cycle every ~4 min. Letting
        surplus tracking alone govern the running EV (it returns 0 when
        surplus < min, triggering the natural stop_window) eliminates
        the oscillation.

        v0.75.12 — `mode_just_changed` also opens the gate (in addition to
        `ev_last_amps == 0`). `ev_last_amps` is the raw last-commanded current
        from WHATEVER mode was active a moment ago, not specific to PV mode's
        own decision history — switching Full → PV mid-session leaves it
        non-zero (Full was just commanding max_kw), which made the gate treat
        a car that was charging for a completely different reason as "already
        legitimately charging under PV mode, don't interrupt it" and skip the
        battery-priority check entirely. A user reported exactly this: Full
        mode charging, switched to solar-only, and the EV kept charging past
        the priority SoC threshold instead of waiting for the battery to
        fill. The v0.39.20 anti-thrash reasoning still holds for an ONGOING
        pv-mode session — this only re-opens the gate for the single tick
        right after a deliberate mode switch, same scope as the other
        mode-change fixes tonight.

        v1.10.7 — the grid-export bypass now also requires that the battery is
        not itself discharging (`battery_discharge_kw`). A DP-planned arbitrage
        export force-discharges the battery to the grid, which reads as grid
        export just like solar overflow does; without this the bypass released
        the priority gate and let the car charge below the priority SoC while
        the battery was being drained below it. See the inline comment.
        """
        if mode == EV_MODE_LOCKED:
            return 0.0, self._msg("Mode: Locked — no charging", "Mode: Låst — ingen opladning")

        if mode == EV_MODE_FULL:
            return max_kw, self._msg(f"Mode: Full power — {max_kw:.1f} kW", f"Mode: Fuld kraft — {max_kw:.1f} kW")

        # Battery-priority gate (applies to PV mode only — v0.27.2 fix).
        # v0.39.19 — bypass when grid_export_kw > min_kw.
        # v0.39.20 — bypass when EV is already charging (the gate is
        # an IDLE→start gate, not a stop-the-running-EV gate).
        # v0.75.12 — also apply the gate (not bypass) on the tick right after
        # a mode change, even if ev_last_amps is stale-nonzero from whatever
        # mode was active before. See docstring.
        # v1.10.7 — the grid-export bypass assumed the export is SOLAR overflow
        # ("battery is full, PV is spilling to grid, let the car have it"). But a
        # DP-planned arbitrage EXPORT force-discharges the battery to the grid,
        # which also reads as grid_export_kw > min_kw — the bypass then released
        # the gate and let the car charge below the priority SoC while the battery
        # was being *drained* below it, the exact opposite of "battery first". So
        # the bypass now also requires the battery not be discharging: if the
        # battery is discharging more than the noise threshold, keep the gate
        # active regardless of grid export (the export is battery drain, not solar
        # surplus). Threshold reuses the "battery is meaningfully discharging"
        # value from the override-ramp guard.
        battery_draining = (
            battery_discharge_kw > EV_OVERRIDE_RAMP_BATTERY_DISCHARGE_THRESHOLD_KW
        )
        self._ev_battery_priority_hold = False
        if (mode == EV_MODE_PV
                and battery_soc < priority_soc
                and (grid_export_kw <= min_kw or battery_draining)
                and (ev_last_amps == 0 or mode_just_changed)):
            # v1.17.2 — flag it, so the 3-phase dip hold below does not read
            # this zero as a passing cloud and restart the car at the minimum.
            self._ev_battery_priority_hold = True
            return 0.0, self._msg(
                f"Battery prioritised: {battery_soc:.0f}% / {priority_soc:.0f}% "
                f"— EV waits until the battery is full",
                f"Batteri prioriteret: {battery_soc:.0f}% / {priority_soc:.0f}% "
                f"— EV venter til batteri er fyldt",
            )

        if mode == EV_MODE_PV:
            if solar_surplus >= min_kw:
                # Floor to the current step (v0.27.2 / v0.59.9): when surplus
                # falls *between* two steps, command the LOWER step so the
                # fractional surplus flows into the house battery instead of
                # being waste-exported or pulled from grid. The step defaults to
                # 1 A (whole amps), but the FoxESS Modbus backend can pass a
                # finer step (0.5 / 0.1 A) for tighter solar tracking. Example
                # at 1 A: 5.4 kW surplus → 7 A (4.83 kW to EV), 0.57 kW to battery.
                import math
                line_voltage_kw = EV_VOLTAGE * phases / 1000.0  # 0.69 kW/A (3φ), 0.23 (1φ)
                step = current_step if current_step > 0 else 1.0
                raw_amps = math.floor((solar_surplus / line_voltage_kw) / step) * step
                max_amps = max(EV_OCPP_MIN_AMPS, int(round(max_kw / line_voltage_kw)))
                amps = max(EV_OCPP_MIN_AMPS, min(max_amps, raw_amps))
                target = amps * line_voltage_kw
                excess = max(0.0, solar_surplus - target)
                if excess > 0.05:  # only show "til batteri" if meaningful
                    return target, self._msg(
                        f"PV: {solar_surplus:.2f} kW surplus → {target:.2f} kW "
                        f"({amps:g} A), {excess:.2f} kW to battery",
                        f"PV: {solar_surplus:.2f} kW overskud → {target:.2f} kW "
                        f"({amps:g} A), {excess:.2f} kW til batteri",
                    )
                return target, self._msg(
                    f"PV: {solar_surplus:.2f} kW surplus → {target:.2f} kW ({amps:g} A)",
                    f"PV: {solar_surplus:.2f} kW overskud → {target:.2f} kW ({amps:g} A)",
                )
            return 0.0, self._msg(
                f"PV: surplus {solar_surplus:.1f} kW < min {min_kw:.1f} kW — stopped",
                f"PV: overskud {solar_surplus:.1f} kW < min {min_kw:.1f} kW — stoppet",
            )

        if mode == EV_MODE_PV_BATTERY:
            if solar_surplus >= min_kw:
                target = min(solar_surplus, max_kw)
                return target, self._msg(
                    f"PV+battery: {solar_surplus:.1f} kW surplus → {target:.1f} kW",
                    f"PV+batteri: {solar_surplus:.1f} kW overskud → {target:.1f} kW",
                )
            # Solar can't reach min — can the battery help?
            # v1.13.10 — PV+Battery draws to the inverter's own hardware Min-SoC,
            # not the arbitrage reserve floor. Using the shared `floor_soc` here
            # was wrong for this mode: that floor is the *export/arbitrage*
            # reserve (dynamic, commonly 55-70 %), so "PV+battery" refused to
            # touch the battery for the car on any normal day and behaved
            # identically to plain PV. The mode's entire purpose is to bridge
            # the gap from the battery, so its limit is the hardware floor the
            # inverter itself enforces (read live, so it can't drift).
            pv_battery_floor = self._ev_pv_battery_floor_soc(floor_soc)
            if battery_soc > pv_battery_floor:
                # v1.13.11 — target is the 4.14 kW 3-phase floor, not the
                # phase-dependent `min_kw`. `min_kw` is resolved by the caller
                # from whichever phase is CURRENTLY active, so while stuck on
                # 1-phase (which it always was, before the matching phase-
                # decision fix) it read ~1.38 kW — the mode could never draw
                # enough to justify, or even reach, 3-phase. Battery fills
                # only the gap to the fixed floor; above it this is identical
                # to the branch above (solar alone, uncapped by the floor).
                target = min(max(DEFAULT_EV_MIN_CHARGE_KW, solar_surplus), max_kw)
                battery_share = max(0.0, target - solar_surplus)
                return target, self._msg(
                    f"PV+battery: solar {solar_surplus:.1f} kW + battery "
                    f"{battery_share:.1f} kW → {target:.1f} kW",
                    f"PV+batteri: sol {solar_surplus:.1f} kW + batteri "
                    f"{battery_share:.1f} kW → {target:.1f} kW",
                )
            # v1.13.11 — battery at its own floor: it stops contributing, but
            # that's not the same as the car stopping. Fall back to solar-
            # only tracking instead of an unconditional 0 — usable solar
            # below the 3-phase floor should still charge the car.
            #
            # Bug fixed in review: comparing against `min_kw` here is always
            # false — `min_kw` is the SAME value the branch at the top of
            # this mode already tested (`solar_surplus >= min_kw`) and found
            # too low to reach this code at all, so re-testing it can never
            # pass; this branch was dead. `min_kw` is also phase-CURRENT, not
            # phase-TARGET: on the tick the floor is crossed the phase relay
            # may not have caught up yet, so it can still read the 3-phase
            # value even though we're committing to 1-phase. Compare against
            # the fixed single-phase minimum instead — the one this fallback
            # is actually falling back to.
            single_phase_min_kw = self._amps_to_kw(EV_OCPP_MIN_AMPS, 1)
            if solar_surplus >= single_phase_min_kw:
                target = min(solar_surplus, max_kw)
                return target, self._msg(
                    f"PV+battery: battery at hardware minimum "
                    f"({pv_battery_floor:.0f}%) — solar-only {solar_surplus:.1f} kW "
                    f"→ {target:.1f} kW",
                    f"PV+batteri: batteri ved hardware-minimum "
                    f"({pv_battery_floor:.0f}%) — kun sol {solar_surplus:.1f} kW "
                    f"→ {target:.1f} kW",
                )
            return 0.0, self._msg(
                f"PV+battery: solar {solar_surplus:.1f} kW < min and battery at "
                f"hardware minimum ({pv_battery_floor:.0f}%) — stopped",
                f"PV+batteri: sol {solar_surplus:.1f} kW < min og batteri ved "
                f"hardware-minimum ({pv_battery_floor:.0f}%) — stoppet",
            )

        return 0.0, self._msg(f"Unknown mode: {mode}", f"Ukendt mode: {mode}")

    @staticmethod
    def _kw_to_amps(kw: float, phases: int = EV_PHASES) -> int:
        """Convert target kW to per-phase line current (A), clamped to limits.

        Danish wye system: P = phases × V_phase × I (cos φ ≈ 1 for EVs), with
        V_phase = 230 V. Defaults to 3-phase (the OCPP path); the Modbus
        single-phase backend passes `phases=1`.

        Verification (3-phase): 6 A → 4.14 kW (DEFAULT_EV_MIN_CHARGE_KW),
                     16 A → 11.04 kW (DEFAULT_EV_MAX_CHARGE_KW).
        Single-phase: 6 A → 1.38 kW, 16 A → 3.68 kW.
        """
        if kw <= 0:
            return 0
        amps = int(round(kw * 1000.0 / (EV_VOLTAGE * phases)))
        return max(EV_OCPP_MIN_AMPS, min(EV_OCPP_MAX_AMPS, amps))

    @staticmethod
    def _amps_to_kw(amps: int, phases: int = EV_PHASES) -> float:
        """Convert per-phase line current (A) back to kW. Inverse of _kw_to_amps."""
        return amps * EV_VOLTAGE * phases / 1000.0

    def _ev_grid_limit_amps(
        self, amps: float, phases: int, grid_import_kw: float,
        ev_current_kw: float, min_amps: float, requested_kw: float,
        now_ts: datetime,
    ) -> tuple[float, bool]:
        """Cap the EV current so total grid import stays within the Net import limit.

        Applied last, after every other rule that can raise the current (the
        brief-dip hold, the time window, the override ramp), so nothing can
        push the car back over the limit afterwards. The car may only use the
        headroom that is genuinely free right now: the limit, minus the safety
        margin, minus everything else currently drawing from the grid (house
        and battery charging). If that is below the charger's minimum for the
        active phase count the car pauses — it is never clamped back up to a
        minimum that would break the limit.

        Records what the car is asking for — its mode target, not the ramp
        step or the capped value, since both of those undercount a car that is
        still ramping or has just been throttled. The battery's grid-charge cap
        sizes itself against that request, so the house battery yields to the
        car first; the car is only throttled here when the battery has nothing
        left to give, or transiently until the battery's next re-cap. Also
        records when the car last drew, so a car this cap has just paused is
        still yielded to while one that is merely plugged in and full is not.

        Returns (amps, grid_limited).
        """
        nominal_kw_per_amp = EV_VOLTAGE * phases / 1000.0
        self._ev_requested_kw = max(
            0.0, requested_kw, amps * nominal_kw_per_amp if amps > 0 else 0.0)
        self._ev_requested_ts = now_ts
        if ev_current_kw > EV_BATTERY_LOCK_POWER_THRESHOLD_KW:
            self._ev_last_draw_ts = now_ts
        if amps <= 0:
            return amps, False
        grid_max_kw = float(self._stored.get("grid_max_kw", GRID_MAX_KW))
        other_grid_kw = max(0.0, grid_import_kw - ev_current_kw)
        free_kw = max(0.0, grid_max_kw - GRID_SAFETY_MARGIN_KW - other_grid_kw)
        # v1.16.1 — size the car from its measured power per amp. 230 V
        # nominal overstates it: live, 16 A drew 10.3–10.4 kW, not 11.04, and
        # the difference throttled the car with ~1 kW of the limit unused. The
        # measured rate is used only within 0.85–1.1× nominal; outside that the
        # car is ramping, tapering or has just switched phases, and the reading
        # does not describe the commanded current, so nominal is kept.
        kw_per_amp = nominal_kw_per_amp
        if self._ev_last_amps > 0 and ev_current_kw > EV_BATTERY_LOCK_POWER_THRESHOLD_KW:
            measured = ev_current_kw / self._ev_last_amps
            if 0.85 * nominal_kw_per_amp <= measured <= 1.1 * nominal_kw_per_amp:
                kw_per_amp = measured
        if amps * kw_per_amp <= free_kw:
            return amps, False
        cap_amps = int(free_kw / kw_per_amp * 10) / 10.0
        if cap_amps < min_amps:
            return 0, True
        return min(amps, cap_amps), True

    def _reset_override_ramp(self) -> None:
        """Clear the active-ramp state (v0.39.21).

        Called when the override deactivates, the EV goes idle, or it
        disconnects, so the next override session re-probes from min.
        """
        self._ev_override_ramp_amps = 0
        self._ev_override_ramp_last_step_ts = None
        self._ev_override_ramp_freeze_until = None

    def _reset_override_3ph_session(self) -> None:
        """Clear the override's 3φ dip-bridge deficit timer (v1.12.0).

        Called when no 3φ hold is active (override off, or on 1φ) and on plug-in,
        so the next dip starts a fresh hold budget.
        """
        self._ev_override_3ph_deficit_since_ts = None

    def _update_override_ramp(
        self,
        now_ts: datetime,
        grid_import_kw: float,
        battery_discharge_kw: float,
        min_amps: int,
        max_amps: int,
    ) -> int:
        """Advance the battery-full override ramp by at most one step (v0.39.21).

        Returns the amps the override should command this tick:
          - First override tick of a session → initialise to ``min_amps``.
          - Grid import OR house-battery discharge above threshold → the EV
            draw is not being covered by curtailed PV (MPPT isn't keeping up, or
            the battery is making up the gap), so step down 1 A and freeze
            further up-steps for ``EV_OVERRIDE_RAMP_FREEZE_SECONDS`` (v0.54.0
            adds the battery-discharge signal; grid import alone misses the case
            where the battery silently covers the draw).
          - Otherwise, once the EV is actually charging and the step
            interval has elapsed and we're not frozen and below ``max_amps``
            → step up 1 A.
          - Else hold.
        """
        # Initialise on the first override tick of a session.
        if self._ev_override_ramp_amps < min_amps:
            self._ev_override_ramp_amps = min_amps
            self._ev_override_ramp_last_step_ts = now_ts
            self._ev_override_ramp_freeze_until = None
            return self._ev_override_ramp_amps

        # Over-commit: grid importing or battery discharging → the last step
        # isn't being covered by curtailed PV.
        if (grid_import_kw > EV_OVERRIDE_RAMP_GRID_IMPORT_THRESHOLD_KW
                or battery_discharge_kw > EV_OVERRIDE_RAMP_BATTERY_DISCHARGE_THRESHOLD_KW):
            if self._ev_override_ramp_amps > min_amps:
                self._ev_override_ramp_amps -= 1
            self._ev_override_ramp_freeze_until = (
                now_ts + timedelta(seconds=EV_OVERRIDE_RAMP_FREEZE_SECONDS)
            )
            self._ev_override_ramp_last_step_ts = now_ts
            return self._ev_override_ramp_amps

        # Headroom available: ramp up if eligible.
        frozen = (
            self._ev_override_ramp_freeze_until is not None
            and now_ts < self._ev_override_ramp_freeze_until
        )
        # Step interval is dashboard-adjustable (v0.59.13); falls back to the
        # const default. Floor at 3 s so it can't busy-step.
        ramp_interval_s = max(3.0, float(self._stored.get(
            "ev_override_ramp_interval_s", EV_OVERRIDE_RAMP_INTERVAL_SECONDS)))
        interval_ok = (
            self._ev_override_ramp_last_step_ts is None
            or (now_ts - self._ev_override_ramp_last_step_ts).total_seconds()
            >= ramp_interval_s
        )
        if (
            not frozen
            and interval_ok
            and self._ev_override_ramp_amps < max_amps
            and self._ev_last_amps > 0  # only climb once actually charging
        ):
            self._ev_override_ramp_amps += 1
            self._ev_override_ramp_last_step_ts = now_ts
        return self._ev_override_ramp_amps

    def _ev_charge_threshold_w(self) -> float:
        """Return the configured 'EV is truly charging' threshold in watts."""
        return float(self.config.get(
            CONF_EV_CHARGE_THRESHOLD_W, DEFAULT_EV_CHARGE_THRESHOLD_W,
        ))

    # ────────────────────────────────────────────────────────────────────
    # Battery-lock helper (v0.27.2) — prevents house battery discharge
    # while EV is in FULL mode (so EV's grid demand isn't satisfied by
    # raiding the house battery). Battery may still charge from solar.
    # ────────────────────────────────────────────────────────────────────

    async def _set_battery_lock(self, locked: bool) -> None:
        """Apply or release the house-battery discharge lock (v0.27.4 hardened).

        v0.27.2 wrote 0 to max_discharge_current with `blocking=False` — which
        silently swallowed failures. Battery still drained because the call
        failed but we didn't notice.

        v0.27.4 uses defence-in-depth:
          1. Write 0 to `number.foxessmodbus_max_discharge_current` with
             `blocking=True` (raises on failure → logged at WARNING level
             so it surfaces in system_log).
          2. Verify entity exists before writing — log a clear error if not.
          3. If running on EVCC live-data, ALSO POST `batteryMode=hold` to
             EVCC's API. EVCC controls the inverter battery mode directly
             via its own Modbus integration, so this is a redundant but
             different code path.

        Either mechanism alone should suffice; together they should reliably
        prevent house-battery discharge while EV charges from grid.
        """
        if locked == self._ev_battery_locked:
            return

        max_discharge_entity = self.config.get(
            CONF_FOXESS_MAX_DISCHARGE_ENTITY, FOXESS_MAX_DISCHARGE_ENTITY,
        )

        # ─── ENGAGE LOCK ──────────────────────────────────────────────
        if locked:
            mechanisms_ok = []
            mechanisms_failed = []

            # Mechanism 1: max_discharge_current → 0
            entity_state = self.hass.states.get(max_discharge_entity)
            if entity_state is None:
                _LOGGER.error(
                    "Battery lock: entity %s not found — cannot apply "
                    "max_discharge_current mechanism. Verify FoxESS Modbus is loaded.",
                    max_discharge_entity,
                )
                mechanisms_failed.append("max_discharge_current (entity missing)")
            else:
                try:
                    prev = float(entity_state.state) if entity_state.state not in (None, "unknown", "unavailable") else 50.0
                    if prev > 0:
                        self._ev_battery_lock_prev_a = prev
                    await self.hass.services.async_call(
                        "number", "set_value",
                        {"entity_id": max_discharge_entity, "value": 0},
                        blocking=True,
                    )
                    mechanisms_ok.append(
                        f"max_discharge_current 0 A (was {self._ev_battery_lock_prev_a})"
                    )
                except Exception as err:  # noqa: BLE001
                    mechanisms_failed.append(f"max_discharge_current ({err})")

            # Mechanism 2: EVCC battery mode → hold (if on EVCC live-data)
            if self._setting(CONF_LIVE_DATA_SOURCE, "evcc") in ("evcc", "hybrid"):
                try:
                    evcc_url = self.config.get("evcc_url", "")
                    if not evcc_url:
                        raise RuntimeError("No EVCC URL configured")
                    session = async_get_clientsession(self.hass)
                    # v1.40.3 — EVCC 0.320.0 and later accept only
                    # "holddischarge"; older versions only "hold". Try the
                    # new name first. A rejected POST no longer counts as set.
                    held = None
                    for mode_name in (EVCC_BATTERY_HOLD_DISCHARGE, EVCC_BATTERY_HOLD):
                        if await self._evcc_post(
                                session, evcc_url,
                                f"{EVCC_API_BATTERY_MODE}/{mode_name}"):
                            held = mode_name
                            break
                    if held is None:
                        raise RuntimeError("EVCC rejected holddischarge and hold")
                    self._we_set_evcc_mode = True
                    mechanisms_ok.append(f"EVCC batteryMode={held}")
                except Exception as err:  # noqa: BLE001
                    mechanisms_failed.append(f"EVCC batteryMode ({err})")

            if mechanisms_ok:
                _LOGGER.info(
                    "EV controller: house battery LOCKED via [%s]%s",
                    "; ".join(mechanisms_ok),
                    f" — failures: {'; '.join(mechanisms_failed)}" if mechanisms_failed else "",
                )
                self._ev_battery_locked = True
                self._persist_battery_lock()
            else:
                _LOGGER.error(
                    "EV controller: house battery LOCK FAILED on all mechanisms: %s",
                    "; ".join(mechanisms_failed),
                )
                # Don't set the flag — we'll retry on next tick

        # ─── RELEASE LOCK ─────────────────────────────────────────────
        else:
            mechanisms_ok = []
            mechanisms_failed = []

            restore_a = self._ev_battery_lock_prev_a or 50.0
            entity_state = self.hass.states.get(max_discharge_entity)
            if entity_state is not None:
                try:
                    await self.hass.services.async_call(
                        "number", "set_value",
                        {"entity_id": max_discharge_entity, "value": restore_a},
                        blocking=True,
                    )
                    mechanisms_ok.append(f"max_discharge_current → {restore_a:.1f} A")
                except Exception as err:  # noqa: BLE001
                    mechanisms_failed.append(f"max_discharge_current ({err})")

            if (self._setting(CONF_LIVE_DATA_SOURCE, "evcc") in ("evcc", "hybrid")
                and self._we_set_evcc_mode):
                try:
                    evcc_url = self.config.get("evcc_url", "")
                    if not evcc_url:
                        raise RuntimeError("No EVCC URL configured")
                    session = async_get_clientsession(self.hass)
                    await self._evcc_post(
                        session, evcc_url,
                        f"{EVCC_API_BATTERY_MODE}/{EVCC_BATTERY_NORMAL}",
                    )
                    self._we_set_evcc_mode = False
                    mechanisms_ok.append("EVCC batteryMode=normal")
                except Exception as err:  # noqa: BLE001
                    mechanisms_failed.append(f"EVCC batteryMode ({err})")

            _LOGGER.info(
                "EV controller: house battery UNLOCKED via [%s]%s",
                "; ".join(mechanisms_ok) if mechanisms_ok else "no-op",
                f" — failures: {'; '.join(mechanisms_failed)}" if mechanisms_failed else "",
            )
            self._ev_battery_lock_prev_a = None
            self._ev_battery_locked = False
            self._persist_battery_lock()

    def _persist_battery_lock(self) -> None:
        """v1.24.4 — keep the battery lock across a restart, so the first tick
        after it releases a lock the car no longer needs instead of leaving the
        inverter's discharge current at 0 A."""
        self._stored["ev_battery_locked"] = self._ev_battery_locked
        self._stored["ev_battery_lock_prev_a"] = self._ev_battery_lock_prev_a
        if self._store is not None:
            self.hass.async_create_task(self._store.async_save(self._stored))

    def set_ev_battery_priority_soc(self, value: float) -> None:
        """Public setter for the battery-priority SoC slider (v0.26.4).

        Clamped to 50–100 %. Persists via storage so it survives HA restarts.
        """
        clamped = max(50.0, min(100.0, float(value)))
        self._stored["ev_battery_priority_soc"] = clamped
        if self.hass:
            self.hass.async_create_task(self._store.async_save(self._stored))

    # ────────────────────────────────────────────────────────────────────
    # OCPP session-log harvester (v0.27.0)
    # ────────────────────────────────────────────────────────────────────

    OCPP_SESSION_LOG_MAX = 500    # storage cap — same as solar_floor_log

    def _persist_charger_metadata(self) -> None:
        """Snapshot each connected ChargePoint's identity into storage (v0.27.3).

        Runs every main update tick. Lets the data survive HA restarts so
        sensors don't go blank between the moment Solar AI starts up and
        the moment the charger sends a fresh BootNotification (which
        usually doesn't happen on a transport reconnect).

        The dict is shared by-reference with `OcppServer.persisted_metadata`,
        so the server uses these values to pre-populate a new ChargePoint
        instance the moment it accepts the WebSocket connection.

        Storage write happens on the learning tick (not every fast tick) —
        in-memory dict mutations are cheap.
        """
        if self.ocpp_server is None:
            return
        md_root = self._stored.setdefault("charger_metadata", {})
        for cp_id, cp in self.ocpp_server.charge_points.items():
            if cp.vendor or cp.model or cp.serial or cp.energy_wh_total > 0:
                md_root[cp_id] = {
                    "vendor": cp.vendor,
                    "model": cp.model,
                    "firmware": cp.firmware,
                    "serial": cp.serial,
                    "last_energy_wh_total": cp.energy_wh_total,
                    "saved_at": datetime.now(timezone.utc).isoformat(),
                    # v0.37.0 — session-tracking snapshot. Persisting these
                    # alongside vendor/model lets a HA restart preserve the
                    # transaction id, which RemoteStopTransaction needs to
                    # target a runaway session. Without this, today's
                    # observed runaway (Item 5) repeats: charger keeps
                    # drawing, Solar AI's stop commands have nothing to
                    # target. Fields are restored in OcppServer._handle_connection.
                    "session_active": cp.session_active,
                    "session_transaction_id": cp.session_transaction_id,
                    "session_start_ts": (
                        cp.session_start_ts.isoformat()
                        if cp.session_start_ts is not None else None
                    ),
                    "session_start_energy_wh": cp.session_start_energy_wh,
                    "session_energy_wh": cp.session_energy_wh,
                    "session_solar_wh": cp.session_solar_wh,
                    "session_grid_wh": cp.session_grid_wh,
                }

    def _harvest_ocpp_sessions(self) -> None:
        """Pick up any completed sessions from the embedded OCPP server.

        Each ChargePoint sets `last_session_summary` to a dict when a
        StopTransaction arrives. We append it to `_stored["charger_session_log"]`
        (capped at 500), bump the lifetime energy counter, and clear the
        summary so the same session isn't appended twice.

        Pattern matches `_open_floor_block` / `solar_floor_log` from v0.25.x.
        """
        if self.ocpp_server is None:
            return
        log = self._stored.setdefault("charger_session_log", [])
        lifetime_kwh = float(self._stored.get("charger_lifetime_energy_kwh", 0.0))
        changed = False
        for cp in self.ocpp_server.charge_points.values():
            if cp.last_session_summary is None:
                continue
            log.append(cp.last_session_summary)
            lifetime_kwh += cp.last_session_summary.get("energy_kwh", 0.0)
            cp.last_session_summary = None
            changed = True
        if changed:
            # Cap at OCPP_SESSION_LOG_MAX (drop oldest)
            if len(log) > self.OCPP_SESSION_LOG_MAX:
                self._stored["charger_session_log"] = log[-self.OCPP_SESSION_LOG_MAX:]
            self._stored["charger_lifetime_energy_kwh"] = round(lifetime_kwh, 3)

    def get_charger_session_log(self, n: int = 20) -> list[dict]:
        """Return the last N completed charger sessions, newest first."""
        log = self._stored.get("charger_session_log", [])
        return list(reversed(log[-n:]))

    # Longest gap between two Modbus readings that is still counted.
    _MODBUS_ENERGY_MAX_GAP_S = 120.0

    def _accumulate_modbus_charger_energy(self, power_kw: float, now: datetime) -> None:
        """v1.33.0 — the FoxESS Modbus charger has no energy register we read,
        and the lifetime counter only grew from OCPP session totals, so it
        stood still on the Modbus backend. Add the energy between two power
        readings (their average × the time between them). A gap longer than
        _MODBUS_ENERGY_MAX_GAP_S (lost connection, restart) is not counted.
        The power register has 0.1 kW steps, so the total is approximate.
        """
        power_kw = max(0.0, power_kw)
        last, self._ev_modbus_energy_last = self._ev_modbus_energy_last, (now, power_kw)
        if last is None:
            return
        elapsed_s = (now - last[0]).total_seconds()
        if elapsed_s <= 0 or elapsed_s > self._MODBUS_ENERGY_MAX_GAP_S:
            return
        kwh = (last[1] + power_kw) / 2.0 * elapsed_s / 3600.0
        if kwh <= 0:
            return
        self._stored["charger_lifetime_energy_kwh"] = round(
            float(self._stored.get("charger_lifetime_energy_kwh", 0.0)) + kwh, 4)

    def get_charger_lifetime_energy_kwh(self) -> float:
        """Total kWh delivered by the charger over its lifetime (under our watch)."""
        return float(self._stored.get("charger_lifetime_energy_kwh", 0.0))

    async def _ev_charge_watchdog(
        self, cp, want_charging: bool, delivering: bool, now_ts: datetime,
    ) -> None:
        """Auto-heal a charger that won't deliver when charging is wanted (v0.40.5).

        If the controller wants charging but the charger isn't actually
        delivering power for a sustained period, escalate recovery instead of
        waiting for a manual replug/reboot:
          Stage 1 (>= EV_STUCK_RESYNC_SECONDS): TriggerMessage state re-sync.
          Stage 2 (>= EV_STUCK_RECOVER_SECONDS, rate-limited): cycle connector
                  availability — only for charger-side wedged states, never a
                  live Charging session or a car-side SuspendedEV.
        """
        if not want_charging or delivering:
            self._ev_stuck_since_ts = None
            return
        if self._ev_stuck_since_ts is None:
            self._ev_stuck_since_ts = now_ts
            return
        stuck_s = (now_ts - self._ev_stuck_since_ts).total_seconds()
        status = cp.status

        # Stage 1 — re-sync state (low risk), rate-limited.
        if stuck_s >= EV_STUCK_RESYNC_SECONDS and (
            self._ev_last_resync_ts is None
            or (now_ts - self._ev_last_resync_ts).total_seconds() >= EV_STUCK_RESYNC_SECONDS
        ):
            self._ev_last_resync_ts = now_ts
            cp.last_recovery_action = f"resync ({status}, {int(stuck_s)}s)"
            cp.last_recovery_ts = now_ts
            cp._log_event("watchdog", f"stage1 resync ({status}, {int(stuck_s)}s)")
            _LOGGER.warning(
                "EV watchdog: charger %s wanted charging but not delivering (%s) "
                "for %ds — re-syncing via TriggerMessage.",
                cp.id, status, int(stuck_s),
            )
            await cp.request_status_refresh()
            await cp.verify_applied_limit()  # v0.40.6 — log applied vs commanded

        # Stage 2 — connector availability cycle (conservative, rate-limited).
        # Only for charger-side wedged states; never a live Charging session or
        # a car-side SuspendedEV (cycling won't help and could be disruptive).
        if (
            stuck_s >= EV_STUCK_RECOVER_SECONDS
            and status in ("Preparing", "SuspendedEVSE", "Finishing")
            and (
                self._ev_last_recover_ts is None
                or (now_ts - self._ev_last_recover_ts).total_seconds()
                >= EV_STUCK_RECOVER_COOLDOWN_SECONDS
            )
        ):
            self._ev_last_recover_ts = now_ts
            cp.last_recovery_action = f"availability-cycle ({status}, {int(stuck_s)}s)"
            cp.last_recovery_ts = now_ts
            cp._log_event("watchdog", f"stage2 availability-cycle ({status}, {int(stuck_s)}s)")
            _LOGGER.warning(
                "EV watchdog: charger %s stuck in %s for %ds — cycling connector "
                "availability (Inoperative → Operative) to force a clean restart.",
                cp.id, status, int(stuck_s),
            )
            await cp.change_availability(False)
            await asyncio.sleep(3)
            await cp.change_availability(True)

    def get_charger_telemetry(self) -> dict:
        """Build a dict of OCPP charger fields for the result dict / sensors.

        Live ChargePoint instance values are primary. Persisted metadata
        from `_stored["charger_metadata"]` is used as fallback for empty
        fields (v0.27.3 — survives HA restarts so sensors don't go blank).
        """
        charger_id = self.config.get(CONF_EV_OCPP_CHARGE_POINT_ID, "")
        session_log = self._stored.get("charger_session_log", [])
        md = self._stored.get("charger_metadata", {}).get(charger_id, {})

        if (
            self.ocpp_server is None
            or not charger_id
            or charger_id not in self.ocpp_server.charge_points
        ):
            # No live ChargePoint — fall back to persisted snapshot if any
            return {
                "charger_status": "Disconnected" if md else "Unavailable",
                "charger_power_kw": 0.0,
                "charger_voltage_v": None,
                "charger_session_active": False,
                "charger_session_energy_kwh": 0.0,
                "charger_session_duration_min": 0.0,
                "charger_lifetime_energy_kwh": self.get_charger_lifetime_energy_kwh(),
                "charger_session_count": len(session_log),
                "charger_last_session": session_log[-1] if session_log else None,
                "charger_session_log_list": self.get_charger_session_log(20),
                "charger_session_solar_kwh": 0.0,
                "charger_session_grid_kwh": 0.0,
                "charger_vendor": md.get("vendor", ""),
                "charger_model": md.get("model", ""),
                "charger_firmware": md.get("firmware", ""),
                "charger_serial": md.get("serial", ""),
                "charger_seconds_since_seen": None,
                "charger_protocol_errors": 0,
                "charger_last_protocol_error": "",
                # v0.40.4 — command/telemetry observability
                "charger_transaction_id": None,
                "charger_commanded_amps": None,
                "charger_last_set_profile_status": None,
                "charger_last_set_profile_age_s": None,
                "charger_last_remote_start_status": None,
                "charger_last_remote_start_age_s": None,
                "charger_metervalues_age_s": None,
                "charger_stuck_seconds": 0.0,
                "charger_last_recovery_action": None,
                "charger_last_recovery_age_s": None,
                "charger_events": [],
            }
        cp = self.ocpp_server.charge_points[charger_id]
        now = datetime.now(timezone.utc)
        return {
            "charger_status": cp.effective_status(),
            "charger_power_kw": round(cp.power_w / 1000.0, 3),
            "charger_voltage_v": cp.voltage_v,
            "charger_session_active": cp.session_active,
            "charger_session_energy_kwh": round(cp.session_energy_wh / 1000.0, 3),
            "charger_session_duration_min": round(cp.session_duration_min(), 1),
            "charger_lifetime_energy_kwh": self.get_charger_lifetime_energy_kwh(),
            "charger_session_count": len(session_log),
            "charger_last_session": session_log[-1] if session_log else None,
            # v0.28.4: expose last 20 sessions newest-first for the Logs tab
            "charger_session_log_list": self.get_charger_session_log(20),
            # Live in-progress split (visible during charging on EV tab)
            "charger_session_solar_kwh": round(cp.session_solar_wh / 1000.0, 3),
            "charger_session_grid_kwh": round(cp.session_grid_wh / 1000.0, 3),
            # Live cp fields with persisted-metadata fallback for empties
            "charger_vendor": cp.vendor or md.get("vendor", ""),
            "charger_model": cp.model or md.get("model", ""),
            "charger_firmware": cp.firmware or md.get("firmware", ""),
            "charger_serial": cp.serial or md.get("serial", ""),
            "charger_seconds_since_seen": round(cp.seconds_since_seen, 1),
            "charger_protocol_errors": cp.protocol_errors,
            "charger_last_protocol_error": cp.last_protocol_error,
            # v0.40.4 — command/telemetry observability (OCPP diagnostics sensor)
            "charger_transaction_id": cp.session_transaction_id,
            "charger_commanded_amps": cp.last_commanded_amps,
            "charger_last_set_profile_status": cp.last_set_profile_status,
            "charger_last_set_profile_age_s": (
                round((now - cp.last_set_profile_ts).total_seconds(), 1)
                if cp.last_set_profile_ts else None
            ),
            "charger_last_remote_start_status": cp.last_remote_start_status,
            "charger_last_remote_start_age_s": (
                round((now - cp.last_remote_start_ts).total_seconds(), 1)
                if cp.last_remote_start_ts else None
            ),
            "charger_metervalues_age_s": (
                round((now - cp.last_metervalues_ts).total_seconds(), 1)
                if cp.last_metervalues_ts else None
            ),
            # v0.40.5 — desync watchdog observability
            "charger_stuck_seconds": (
                round((now - self._ev_stuck_since_ts).total_seconds(), 1)
                if self._ev_stuck_since_ts else 0.0
            ),
            "charger_last_recovery_action": cp.last_recovery_action,
            "charger_last_recovery_age_s": (
                round((now - cp.last_recovery_ts).total_seconds(), 1)
                if cp.last_recovery_ts else None
            ),
            "charger_events": list(cp.events),  # v0.40.6 rolling event log
        }

    def _apply_ev_time_window(
        self, target_amps: int, *,
        probing: bool = False,
        battery_discharge_kw: float = 0.0,
    ) -> int:
        """Time-based anti-flap (v0.26.0, narrowed in v0.27.4 to PV-only).

        Anti-flap windows are ONLY needed for `pv` mode — they exist to absorb
        cloud-flicker on the solar surplus signal. In any other mode
        (LOCKED, FULL, PV+battery) the target is deterministic and changes
        only via user action, so we should respond immediately.

        For PV mode: surplus must hold ≥ min for `start_window` seconds
        before charging starts, and < min for `stop_window` seconds before
        charging stops.

        v0.39.12 — `probing` kwarg (renamed semantically in v0.39.17 but
        kept as `probing` for backwards-compat with the call site). When
        a confidence signal is active — historically the v0.36.2 probe,
        now the v0.39.17 battery-full override — `_run_ev_controller`
        passes `probing=True` here to bypass the start_window. The
        confidence signal is the inverter explicitly reporting PV
        throttling (reg 49251) AND a Solar AI
        price-floor block is open. Forcing the EV to wait the full
        start_window (default 60 s) before starting creates a race with
        EV_CURTAILMENT_PROBE_SECONDS (also 60 s): the probe almost always
        expires before the start_window completes and the EV never starts,
        and the controller then enters its 15-minute probe cool-down. To
        break the race, `probing=True` bypasses start_window from IDLE.
        Stop-window and v0.39.11 entry-debounce are still applied (probe
        ends, surplus drops, normal stop sequence runs).
        """
        # v0.27.4: non-PV modes bypass time-windows entirely. Clear any
        # half-armed timers so they don't carry stale state if the user
        # switches back to PV later.
        # v0.36.0: uses effective mode so scheduled-resolved PV mode still
        # gets the anti-flap windows.
        if self._ev_effective_mode != EV_MODE_PV:
            self._ev_surplus_above_min_since_ts = None
            self._ev_surplus_below_min_since_ts = None
            self._ev_arm_drop_since_ts = None              # v0.38.5
            self._ev_cool_entry_ts = None                  # v0.39.11
            self._ev_pv_drain_since_ts = None              # v1.13.7
            return target_amps
        # v0.75.4 — a mode change just landed (see set_ev_mode). One-shot
        # bypass of every anti-flap timer so the new mode's target applies
        # immediately instead of riding out a stop_window/start_window meant
        # for cloud-flicker, not a deliberate switch. Also applies to a
        # switch INTO pv mode specifically, which the branch above doesn't
        # cover (that one only fires for switches OUT of pv mode).
        if self._ev_mode_change_pending:
            self._ev_mode_change_pending = False
            self._ev_surplus_above_min_since_ts = None
            self._ev_surplus_below_min_since_ts = None
            self._ev_arm_drop_since_ts = None
            self._ev_cool_entry_ts = None
            self._ev_pv_drain_since_ts = None              # v1.13.7
            return target_amps
        now = datetime.now()
        start_window = int(self.config.get(
            CONF_EV_START_WINDOW_SECONDS, DEFAULT_EV_START_WINDOW_SECONDS,
        ))
        stop_window = int(self.config.get(
            CONF_EV_STOP_WINDOW_SECONDS, DEFAULT_EV_STOP_WINDOW_SECONDS,
        ))
        # v0.40.7 — during the COOLING hold (surplus < min, waiting out the
        # stop-window) charge at the *minimum* rate, not the last-commanded
        # rate. In PV mode the deficit is covered by battery/grid, so holding
        # the higher last rate (e.g. 8 A) needlessly drains the battery; drop
        # to the floor so as little non-solar power as possible is used.
        min_amps = self._kw_to_amps(
            float(self._stored.get("ev_min_charge_kw", DEFAULT_EV_MIN_CHARGE_KW))
        )

        if target_amps == 0:
            # Want to stop ── arm the stop timer when currently charging
            if self._ev_last_amps > 0:
                # v1.13.7 — 1φ / OCPP dip-bridge dwell (mirror of v1.12.0's
                # 3φ bridge at lines ~5705-5734). The v0.40.7 COOLING hold
                # spends up to stop_window (180 s) drawing at min_amps
                # while waiting to confirm the stop. On 1φ / OCPP that
                # hold has no time-bounded deficit budget — if PV can't
                # cover min and the house battery covers the gap, the
                # drain runs for the whole window (~35 Wh per cycle,
                # compounding across cloudy afternoons — one user saw 5%
                # drop over 2 hours). The 3φ path solves this at 5705-5734
                # with a bounded bridge budget; this is its 1φ analog.
                #
                # While COOLING (or in the entry-debounce) AND the battery
                # is genuinely discharging (> threshold), arm a timer. If
                # PV recovers and the battery stops discharging, brief-dip
                # tolerance is preserved: timer resets, hold continues. If
                # the drain persists past EV_PV_DRAIN_BRIDGE_SECONDS, issue
                # an immediate hard stop, skipping the remainder of the
                # stop_window.
                #
                # Safe because:
                #  - Only reachable in PV mode (early-out at ~line 6580).
                #  - Only fires when target_amps == 0 (surplus < min, real).
                #  - Only fires when actively charging (_ev_last_amps > 0).
                #  - Threshold matches the value used everywhere else for
                #    "battery is genuinely discharging" (v0.54.0, v1.10.7,
                #    v1.12.0).
                #  - 30 s persistence requirement filters single-tick spikes.
                # 3φ Modbus is unaffected: line ~5755 rewrites target_amps
                # to min_amps_sel BEFORE we're called, so this branch isn't
                # entered; the v1.12.0 3φ bridge continues to govern 3φ drain.
                if battery_discharge_kw > EV_OVERRIDE_RAMP_BATTERY_DISCHARGE_THRESHOLD_KW:
                    if self._ev_pv_drain_since_ts is None:
                        self._ev_pv_drain_since_ts = now
                    elif (now - self._ev_pv_drain_since_ts).total_seconds() \
                            >= EV_PV_DRAIN_BRIDGE_SECONDS:
                        self._ev_surplus_below_min_since_ts = None
                        self._ev_cool_entry_ts = None
                        self._ev_surplus_above_min_since_ts = None
                        self._ev_arm_drop_since_ts = None
                        self._ev_pv_drain_since_ts = None
                        _LOGGER.info(
                            "PV mode: house battery covered EV for %d s "
                            "(%.2f kW discharge) — dip-bridge budget "
                            "exhausted, issuing hard stop.",
                            EV_PV_DRAIN_BRIDGE_SECONDS, battery_discharge_kw,
                        )
                        return 0
                else:
                    # Deficit cleared (PV recovered or house load dropped).
                    # Brief dip absorbed successfully — reset the timer.
                    self._ev_pv_drain_since_ts = None

                # v0.39.11 — entry debounce. Before setting
                # `_ev_surplus_below_min_since_ts` (which flips the
                # state name to COOLING), require EV_COOL_ENTRY_SECONDS
                # of sustained below-min. This dampens the cosmetic
                # flap when surplus oscillates by 50-100 W around the
                # min threshold under variable cloud cover. The EV
                # keeps drawing during the debounce — only the state
                # name (and the stop timer) is delayed.
                if self._ev_surplus_below_min_since_ts is None:
                    if self._ev_cool_entry_ts is None:
                        self._ev_cool_entry_ts = now
                    elapsed_entry = (now - self._ev_cool_entry_ts).total_seconds()
                    if elapsed_entry < EV_COOL_ENTRY_SECONDS:
                        # Still in entry debounce — stay CHARGING, but ease to min.
                        self._ev_surplus_above_min_since_ts = None
                        self._ev_arm_drop_since_ts = None
                        return min(self._ev_last_amps, min_amps)
                    # Sustained below-min — formally enter COOLING.
                    self._ev_surplus_below_min_since_ts = now
                    self._ev_cool_entry_ts = None
                self._ev_surplus_above_min_since_ts = None  # reset start timer
                self._ev_arm_drop_since_ts = None          # not in ARMING path
                elapsed = (now - self._ev_surplus_below_min_since_ts).total_seconds()
                if elapsed >= stop_window:
                    self._ev_surplus_below_min_since_ts = None
                    return 0                              # confirmed stop
                return min(self._ev_last_amps, min_amps)   # hold at minimum until confirmed
            # IDLE AND target dropped to 0.
            # v0.28.5: stale ARMING timestamps render as "Starter om -178s"
            # on the dashboard. Need to clear them.
            # v0.38.5: but a SINGLE TICK of surplus dipping below min should
            # NOT immediately nuke a partially-accumulated start timer. On
            # borderline surplus (e.g. cloudy 4.0 kW with noise), the start
            # timer would reset every few ticks and the EV would never
            # start even though average surplus exceeded min. Require
            # sustained below-min for EV_START_DROP_TIMEOUT_SECONDS before
            # clearing the start timer — mirror of the v0.38.3 stop-recovery
            # logic.
            if self._ev_surplus_above_min_since_ts is not None:
                # Start timer was running. Track how long this drop has lasted.
                if self._ev_arm_drop_since_ts is None:
                    self._ev_arm_drop_since_ts = now
                elapsed_below = (now - self._ev_arm_drop_since_ts).total_seconds()
                if elapsed_below < EV_START_DROP_TIMEOUT_SECONDS:
                    # Brief blip — keep start timer accumulating.
                    return 0
                # Sustained drop — clear the start timer for real.
                self._ev_surplus_above_min_since_ts = None
            self._ev_arm_drop_since_ts = None
            return 0

        # Want to charge ── arm the start timer when currently idle
        if self._ev_last_amps == 0:
            # v0.39.12 — curtailment probe bypass. See docstring.
            if probing:
                self._ev_surplus_above_min_since_ts = None
                self._ev_surplus_below_min_since_ts = None
                self._ev_arm_drop_since_ts = None
                self._ev_cool_entry_ts = None
                self._ev_pv_drain_since_ts = None          # v1.13.7
                return target_amps
            if self._ev_surplus_above_min_since_ts is None:
                self._ev_surplus_above_min_since_ts = now
            self._ev_surplus_below_min_since_ts = None     # reset stop timer
            self._ev_arm_drop_since_ts = None              # v0.38.5: recovered from any blip-below
            self._ev_cool_entry_ts = None                  # v0.39.11
            elapsed = (now - self._ev_surplus_above_min_since_ts).total_seconds()
            if elapsed >= start_window:
                self._ev_surplus_above_min_since_ts = None
                return target_amps                         # confirmed start
            return 0                                       # not enough sustained surplus yet

        # Already charging — two sub-cases.
        if self._ev_surplus_below_min_since_ts is not None:
            # v0.38.3 — We're in COOLING (stop pending). A momentary blip of
            # surplus above min should NOT reset the stop timer — that's the
            # cause of the "stuck in COOLING for 30 minutes while the charger
            # keeps drawing" symptom. Require EV_STOP_RECOVERY_SECONDS of
            # sustained recovery before clearing the stop timer.
            if self._ev_surplus_above_min_since_ts is None:
                self._ev_surplus_above_min_since_ts = now
            elapsed_above = (now - self._ev_surplus_above_min_since_ts).total_seconds()
            if elapsed_above < EV_STOP_RECOVERY_SECONDS:
                # Brief blip — keep the stop timer running, hold at minimum.
                return min(self._ev_last_amps, min_amps)
            # Sustained recovery — surplus has held above min long enough.
            self._ev_surplus_above_min_since_ts = None
            self._ev_surplus_below_min_since_ts = None
            self._ev_cool_entry_ts = None                  # v0.39.11
            self._ev_pv_drain_since_ts = None              # v1.13.7
            return target_amps

        # Already charging, no pending stop — normal live ramp.
        self._ev_surplus_above_min_since_ts = None
        self._ev_surplus_below_min_since_ts = None
        self._ev_cool_entry_ts = None                      # v0.39.11
        self._ev_pv_drain_since_ts = None                  # v1.13.7
        return target_amps

    async def _set_ocpp_charge_rate(self, charger_id: str, amps: int, force: bool = False) -> None:
        """Send the target current to the charger.

        Routes through Solar AI's embedded OCPP server if the embedded toggle
        is on (v0.27.0+ default), else falls back to the legacy lbbrhzn/ocpp
        HA service for users who haven't migrated.

        `force=True` re-asserts the limit even if it matches the last
        commanded value (used by the periodic re-assert below).
        """
        use_embedded = self.config.get(CONF_OCPP_EMBEDDED, True)
        if use_embedded and self.ocpp_server is not None:
            cp = self.ocpp_server.get(charger_id)
            if cp is None:
                _LOGGER.debug(
                    "Embedded OCPP: charger %s not connected — skipping write",
                    charger_id,
                )
                return
            ok = await cp.set_current(amps, force=force)
            if ok:
                _LOGGER.info(
                    "EV controller: set %s to %d A (%.1f kW target)",
                    charger_id, amps, amps * EV_VOLTAGE * EV_PHASES / 1000.0,
                )
            return
        # Legacy path: call lbbrhzn/ocpp's service
        try:
            await self.hass.services.async_call(
                "ocpp", "set_charge_rate",
                {"devid": charger_id, "limit_amps": amps},
                blocking=False,
            )
            _LOGGER.info(
                "EV controller (legacy ocpp service): set %s to %d A (%.1f kW)",
                charger_id, amps, amps * EV_VOLTAGE * EV_PHASES / 1000.0,
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Legacy OCPP set_charge_rate failed for %s: %s", charger_id, err)

    def _resolve_ocpp_entity(
        self, charger_id: str, override_key: str, default_suffix: str,
    ) -> str:
        """Pick the OCPP entity to read for a given purpose.

        Priority: user-set override (if the entity actually exists), else
        auto-derive `sensor.<charger_id-lowercase><default_suffix>`.

        Self-healing: if the configured override points to an entity that
        doesn't exist in HA's state registry (stale value left over from a
        previous CPID, for example), the override is silently ignored and
        we fall back to the auto-derived name.  This avoids requiring the
        user to manually clear the override fields after changing CPID —
        v0.26.x OptionsFlow has a known UX bug where empty fields don't get
        persisted as deletions; this self-heal makes that bug harmless.
        """
        override = self.config.get(override_key)
        if override:
            if self.hass.states.get(override) is not None:
                return override          # override exists — use it
            # Override points at a non-existent entity (probably a stale
            # auto-derived value from a previous CPID). Ignore it.
            _LOGGER.debug(
                "OCPP override %s = %r not in HA registry — auto-deriving",
                override_key, override,
            )
        return f"sensor.{charger_id.lower()}{default_suffix}"

    def _get_ocpp_status(self, charger_id: str) -> str:
        """Get the current OCPP status for the configured charger.

        v0.27.0+: reads from Solar AI's embedded OCPP server (in-memory state
        on the ChargePoint instance). Falls back to the legacy
        `sensor.<cpid>_status` HA entity lookup if the embedded server is
        off (for users still running lbbrhzn/ocpp alongside).
        """
        use_embedded = self.config.get(CONF_OCPP_EMBEDDED, True)
        if use_embedded and self.ocpp_server is not None:
            cp = self.ocpp_server.get(charger_id)
            if cp is None:
                return "Unavailable"
            return cp.effective_status()
        # Legacy: read HA entity owned by lbbrhzn/ocpp
        eid = self._resolve_ocpp_entity(
            charger_id, CONF_EV_OCPP_STATUS_ENTITY, "_status",
        )
        state = self.hass.states.get(eid)
        return state.state if state and state.state not in ("unknown", "unavailable") else "Unavailable"

    def _get_ocpp_power_kw(self, charger_id: str) -> float:
        """Get the live charge power for the configured charger (kW).

        v0.27.0+: reads from the embedded OCPP server's MeterValues stream.
        Falls back to the legacy HA entity for non-embedded setups.
        """
        use_embedded = self.config.get(CONF_OCPP_EMBEDDED, True)
        if use_embedded and self.ocpp_server is not None:
            cp = self.ocpp_server.get(charger_id)
            if cp is None:
                return 0.0
            return cp.power_w / 1000.0
        # Legacy: read HA entity owned by lbbrhzn/ocpp
        eid = self._resolve_ocpp_entity(
            charger_id, CONF_EV_OCPP_POWER_ENTITY, "_power_active_import",
        )
        return self._get_float_state(eid, 0.0) / 1000.0

    # v1.20.1 — statuses that mean the charger is NOT delivering, across both
    # backends: OCPP 1.6 names and the FoxESS Modbus charger's own words.
    # Matched case-insensitively.
    _EV_STOPPED_STATUSES = frozenset({
        "paused", "suspended", "suspendedev", "suspendedevse",
        "finished", "finishing", "idle", "available", "disconnected",
        "faulted", "unavailable", "stopped",
    })

    def _ev_control_interval_seconds(self) -> float:
        """How often the EV controller re-evaluates, used as the zero-draw grace."""
        try:
            return float(self.config.get(
                CONF_EV_CONTROL_INTERVAL_SECONDS, DEFAULT_EV_CONTROL_INTERVAL_SECONDS,
            ))
        except (TypeError, ValueError):
            return float(DEFAULT_EV_CONTROL_INTERVAL_SECONDS)

    def _ev_telemetry(
        self, target_kw: float, target_amps: int, surplus_kw: float, reason: str,
        *, live_kw: float | None = None, charger_status: str | None = None,
    ) -> dict:
        """Build the telemetry dict consumed by the visibility sensors.

        Includes the time-based anti-flap state (v0.26.0):
          - ev_state                  IDLE | ARMING | CHARGING | COOLING
          - ev_arming_seconds_left    seconds remaining until a start fires (0 if not arming)
          - ev_cooling_seconds_left   seconds remaining until a stop fires (0 if not cooling)
        Dashboard can render these as "PV: starter om 23 sek" / "stopper om 142 sek".
        """
        now = datetime.now()
        start_window = int(self.config.get(
            CONF_EV_START_WINDOW_SECONDS, DEFAULT_EV_START_WINDOW_SECONDS,
        ))
        stop_window = int(self.config.get(
            CONF_EV_STOP_WINDOW_SECONDS, DEFAULT_EV_STOP_WINDOW_SECONDS,
        ))
        arming_left = 0
        cooling_left = 0
        # v0.28.1: expose ISO timestamps for the dashboard to render a LIVE
        # per-second countdown. Static `*_seconds_left` only refreshes on
        # each coordinator tick (every 30 s by default), so the dashboard
        # number would jump in 30-s steps. With a fixed target timestamp
        # the dashboard can subtract `now()` every second.
        arming_until_iso = None
        cooling_until_iso = None
        # ARMING/COOLING only meaningful in PV mode where the time-windows apply (v0.27.4)
        # v0.36.0: uses effective mode so scheduled-PV also gets the countdown
        in_pv = (self._ev_effective_mode == EV_MODE_PV)
        # v1.20.1 — a session counts as live only when the charger confirms it.
        # `_ev_last_amps` is what we last COMMANDED; on its own it kept the
        # state machine in CHARGING/COOLING while the charger sat paused at
        # 0 kW, so the dashboard counted down a stop for a session that had
        # already ended (observed: charger paused from 13:38, a
        # 179 s cooling countdown published at 13:44:56, IDLE only at 13:48).
        # An explicit stopped status is believed at once; a zero reading has
        # to persist past one control interval, since a car that is ramping
        # up legitimately reads zero for a tick.
        status_stopped = str(charger_status or "").strip().lower() in self._EV_STOPPED_STATUSES
        if live_kw is not None and live_kw <= EV_STUCK_DELIVERING_KW:
            if self._ev_zero_draw_since_ts is None:
                self._ev_zero_draw_since_ts = now
        else:
            self._ev_zero_draw_since_ts = None
        zero_draw_settled = (
            self._ev_zero_draw_since_ts is not None
            and (now - self._ev_zero_draw_since_ts).total_seconds()
            >= self._ev_control_interval_seconds()
        )
        charger_idle = status_stopped or zero_draw_settled

        if self._ev_last_amps > 0 and not charger_idle:
            state = "CHARGING"
            # v1.13.8 — cooling countdown reflects the EFFECTIVE terminal time,
            # not just stop_window. When v1.13.7's dip-bridge dwell is armed
            # (battery covering the sub-min deficit), the hold ends at
            # `_ev_pv_drain_since_ts + EV_PV_DRAIN_BRIDGE_SECONDS`, which is
            # typically well before the 180 s stop_window. Take the earliest
            # of whichever timers are armed so the UI countdown matches when
            # the controller will actually stop the car.
            cooling_deadlines = []
            if in_pv and self._ev_surplus_below_min_since_ts is not None:
                cooling_deadlines.append(
                    self._ev_surplus_below_min_since_ts
                    + timedelta(seconds=stop_window)
                )
            if in_pv and self._ev_pv_drain_since_ts is not None:
                cooling_deadlines.append(
                    self._ev_pv_drain_since_ts
                    + timedelta(seconds=EV_PV_DRAIN_BRIDGE_SECONDS)
                )
            if cooling_deadlines:
                state = "COOLING"
                effective_deadline = min(cooling_deadlines)
                cooling_left = max(0, int(
                    (effective_deadline - now).total_seconds()
                ))
                cooling_until_iso = effective_deadline.isoformat()
        else:
            state = "IDLE"
            if in_pv and self._ev_surplus_above_min_since_ts is not None:
                state = "ARMING"
                elapsed = (now - self._ev_surplus_above_min_since_ts).total_seconds()
                arming_left = max(0, int(start_window - elapsed))
                arming_until_iso = (
                    self._ev_surplus_above_min_since_ts
                    + timedelta(seconds=start_window)
                ).isoformat()
        return {
            "ev_enabled": True,
            "ev_active_mode": self._ev_active_mode,
            # v0.36.0 — when ev_active_mode is "scheduled", these expose
            # the concrete mode currently in effect and which schedule
            # entity is driving it. For non-scheduled modes effective ==
            # active and active_schedule_link is None.
            "ev_effective_mode": self._ev_effective_mode,
            "ev_active_schedule_link": self._ev_active_schedule_link,
            "ev_target_kw": round(target_kw, 2),
            "ev_target_amps": target_amps,
            "ev_surplus_kw": round(surplus_kw, 2),
            "ev_reason": reason,
            "ev_last_commanded_amps": self._ev_last_amps,
            "ev_state": state,
            "ev_arming_seconds_left": arming_left,
            "ev_cooling_seconds_left": cooling_left,
            "ev_arming_until": arming_until_iso,
            "ev_cooling_until": cooling_until_iso,
            "ev_battery_locked": self._ev_battery_locked,
        }

    def _resolve_effective_ev_mode(self, requested_mode: str) -> tuple[str, str | None]:
        """Resolve `requested_mode` into a concrete operating mode.

        For LOCKED / PV / PV_BATTERY / FULL the requested mode IS the
        effective mode — returned unchanged.

        For SCHEDULED (v0.38.0 — native schedules) the resolver walks
        `_stored["ev_schedules"]` in slot-order and returns the first
        enabled slot whose `days` include today AND whose `[start, end)`
        window contains the current local time. End-before-start is
        handled as midnight-wrap. If no slot matches, falls back to the
        user-configured fallback mode (default `locked`).

        Schedules are owned entirely by Solar AI and edited from the
        dashboard — no HA `schedule.*` helper involvement (v0.36.0
        Phase A link-based design replaced).
        """
        if requested_mode != EV_MODE_SCHEDULED:
            return requested_mode, None

        slots = self._stored.get("ev_schedules", []) or []
        if slots:
            from datetime import time as _time, timedelta as _td   # noqa: PLC0415
            try:
                from homeassistant.util import dt as dt_util       # noqa: PLC0415
                now_local = dt_util.now()
            except Exception:                                      # noqa: BLE001
                now_local = datetime.now()                         # naive local fallback

            cur_t = now_local.time()
            weekday_today = EV_SCHEDULE_DAYS[now_local.weekday()]
            weekday_yesterday = EV_SCHEDULE_DAYS[(now_local.weekday() - 1) % 7]

            def _parse(s: str) -> "_time | None":
                try:
                    parts = (s or "").split(":")
                    return _time(int(parts[0]), int(parts[1]) if len(parts) > 1 else 0)
                except (ValueError, IndexError):
                    return None

            for slot in slots:
                if not isinstance(slot, dict) or not slot.get("enabled"):
                    continue
                mode = slot.get("mode") or ""
                if mode not in (EV_MODE_PV, EV_MODE_PV_BATTERY, EV_MODE_FULL):
                    continue
                days = slot.get("days") or []
                if not days:
                    continue
                start_t = _parse(slot.get("start"))
                end_t = _parse(slot.get("end"))
                if start_t is None or end_t is None:
                    continue
                slot_num = slot.get("slot", "?")
                label = f"Skema {slot_num}"

                if start_t == end_t:
                    # Degenerate "always on" — treat as covering all 24 h
                    if weekday_today in days:
                        return mode, label
                    continue

                if start_t < end_t:
                    # Same-day window
                    if weekday_today in days and start_t <= cur_t < end_t:
                        return mode, label
                else:
                    # Midnight wrap — slot spans (start..midnight..end)
                    if weekday_today in days and cur_t >= start_t:
                        return mode, label
                    if weekday_yesterday in days and cur_t < end_t:
                        return mode, label

        # No slot matched — use fallback
        fallback = self.config.get(
            CONF_EV_SCHEDULED_FALLBACK_MODE, DEFAULT_EV_SCHEDULED_FALLBACK_MODE,
        )
        if fallback not in (EV_MODE_LOCKED, EV_MODE_PV, EV_MODE_PV_BATTERY, EV_MODE_FULL):
            fallback = EV_MODE_LOCKED
        return fallback, None

    def set_schedule_link_mode(self, slot_idx: int, new_mode: str) -> None:
        """Public setter used by the per-slot dashboard select entities (v0.37.0).

        Writes the user's choice to `_stored[f"ev_schedule_link_{idx}_mode"]`
        so `_resolve_effective_ev_mode` picks it up on the next tick — no
        OptionsFlow trip required. Persisted to disk so it survives restart.
        """
        if new_mode not in EV_SCHEDULE_LINK_MODE_OPTIONS:
            _LOGGER.warning(
                "Schedule link %d: unknown mode '%s' ignored", slot_idx, new_mode,
            )
            return
        if not (1 <= slot_idx <= EV_SCHEDULE_LINKS_MAX):
            _LOGGER.warning(
                "Schedule link slot %d out of range (1..%d)",
                slot_idx, EV_SCHEDULE_LINKS_MAX,
            )
            return
        key = f"{EV_SCHEDULE_LINK_MODE_STORAGE_PREFIX}{slot_idx}_mode"
        self._stored[key] = new_mode
        if self.hass:
            self.hass.async_create_task(self._store.async_save(self._stored))

    # v0.38.0 — native-schedule mutators. These are the only blessed paths
    # for editing `_stored["ev_schedules"]`. Dashboard cards bind directly
    # to entities (mode select / enabled switch / start+end time) that
    # call these, or to `battery_arbitrage.*` services that wrap them.
    # All mutators persist asynchronously and notify listeners so platform
    # entities re-render.

    def get_schedule_slot(self, slot_idx: int) -> dict | None:
        """Return a copy of the slot dict or None."""
        slots = self._stored.get("ev_schedules") or []
        for s in slots:
            if isinstance(s, dict) and s.get("slot") == slot_idx:
                return dict(s)
        return None

    def _get_or_create_slot(self, slot_idx: int) -> dict:
        """Return the live slot dict; create a default if absent."""
        slots: list = self._stored.setdefault("ev_schedules", [])
        for s in slots:
            if isinstance(s, dict) and s.get("slot") == slot_idx:
                return s
        new_slot = {
            "slot": slot_idx,
            "enabled": False,
            "mode": EV_SCHEDULE_DEFAULT_MODE,
            "name": f"Skema {slot_idx}",
            "start": EV_SCHEDULE_DEFAULT_START,
            "end": EV_SCHEDULE_DEFAULT_END,
            "days": list(EV_SCHEDULE_DEFAULT_DAYS),
        }
        slots.append(new_slot)
        # Keep stable slot order
        slots.sort(key=lambda x: (x.get("slot") if isinstance(x, dict) else 99))
        return new_slot

    def _persist_schedules(self) -> None:
        """Async-save the storage; called after every schedule mutation."""
        if self.hass:
            self.hass.async_create_task(self._store.async_save(self._stored))

    def set_schedule_slot_mode(self, slot_idx: int, new_mode: str) -> None:
        if new_mode not in (EV_MODE_PV, EV_MODE_PV_BATTERY, EV_MODE_FULL):
            _LOGGER.warning("set_schedule_slot_mode: bad mode '%s'", new_mode); return
        if not (1 <= slot_idx <= EV_SCHEDULES_MAX): return
        slot = self._get_or_create_slot(slot_idx)
        slot["mode"] = new_mode
        self._persist_schedules()

    def set_schedule_slot_enabled(self, slot_idx: int, enabled: bool) -> None:
        if not (1 <= slot_idx <= EV_SCHEDULES_MAX): return
        slot = self._get_or_create_slot(slot_idx)
        slot["enabled"] = bool(enabled)
        self._persist_schedules()

    def set_schedule_slot_time(self, slot_idx: int, which: str, hhmm: str) -> None:
        """Update start or end time. `which` is 'start' or 'end'. `hhmm` is HH:MM[:SS]."""
        if which not in ("start", "end"): return
        if not (1 <= slot_idx <= EV_SCHEDULES_MAX): return
        # Normalise to HH:MM (drop seconds if present)
        normalised = (hhmm or "")[:5]
        if len(normalised) != 5 or normalised[2] != ":":
            _LOGGER.warning("set_schedule_slot_time: bad time '%s'", hhmm); return
        try:
            h = int(normalised[:2]); m = int(normalised[3:])
            assert 0 <= h <= 23 and 0 <= m <= 59
        except (ValueError, AssertionError):
            _LOGGER.warning("set_schedule_slot_time: out-of-range '%s'", hhmm); return
        slot = self._get_or_create_slot(slot_idx)
        slot[which] = normalised
        self._persist_schedules()

    def toggle_schedule_slot_day(self, slot_idx: int, day: str) -> None:
        if day not in EV_SCHEDULE_DAYS: return
        if not (1 <= slot_idx <= EV_SCHEDULES_MAX): return
        slot = self._get_or_create_slot(slot_idx)
        days: list = slot.setdefault("days", [])
        if day in days:
            days.remove(day)
        else:
            days.append(day)
            # Keep canonical order
            days.sort(key=EV_SCHEDULE_DAYS.index)
        self._persist_schedules()

    def set_schedule_slot_day(self, slot_idx: int, day: str, present: bool) -> None:
        """Add or remove a single weekday from a slot (for the GUI day toggles).

        Unlike toggle_schedule_slot_day this sets an explicit on/off state, so
        a switch turning on/off lands deterministically regardless of the
        current membership.
        """
        if day not in EV_SCHEDULE_DAYS:
            return
        if not (1 <= slot_idx <= EV_SCHEDULES_MAX):
            return
        slot = self._get_or_create_slot(slot_idx)
        days: list = slot.setdefault("days", [])
        if present and day not in days:
            days.append(day)
            days.sort(key=EV_SCHEDULE_DAYS.index)
        elif not present and day in days:
            days.remove(day)
        self._persist_schedules()

    def set_schedule_slot_days(self, slot_idx: int, days: list[str]) -> None:
        if not (1 <= slot_idx <= EV_SCHEDULES_MAX): return
        clean = [d for d in (days or []) if d in EV_SCHEDULE_DAYS]
        clean.sort(key=EV_SCHEDULE_DAYS.index)
        slot = self._get_or_create_slot(slot_idx)
        slot["days"] = clean
        self._persist_schedules()

    def delete_schedule_slot(self, slot_idx: int) -> None:
        """Remove a slot's entry entirely. The slot's entities stay (always-created)
        but report as 'empty' until the slot is added again."""
        if not (1 <= slot_idx <= EV_SCHEDULES_MAX): return
        slots = self._stored.get("ev_schedules") or []
        new = [s for s in slots if not (isinstance(s, dict) and s.get("slot") == slot_idx)]
        self._stored["ev_schedules"] = new
        self._persist_schedules()

    def add_schedule_slot_native(self) -> int | None:
        """Allocate the lowest unused slot index (1..MAX) and seed it with
        the default schedule. Returns the slot index or None if full."""
        slots = self._stored.setdefault("ev_schedules", [])
        used = {s.get("slot") for s in slots if isinstance(s, dict)}
        for i in range(1, EV_SCHEDULES_MAX + 1):
            if i not in used:
                self._get_or_create_slot(i)
                self._persist_schedules()
                return i
        return None

    def _set_auto_full(self, since: datetime | None, pre_mode: str | None) -> None:
        """v1.24.4 — record the auto-Full promotion for this run and across a
        restart. Without it a restart during a negative-price window left the
        car on Full with nothing to switch it back."""
        if since == self._ev_auto_full_active_since_ts and pre_mode == self._ev_pre_auto_full_mode:
            return
        self._ev_auto_full_active_since_ts = since
        self._ev_pre_auto_full_mode = pre_mode
        self._stored["ev_auto_full_since"] = since.isoformat() if since else None
        self._stored["ev_pre_auto_full_mode"] = pre_mode
        if self._store is not None:
            self.hass.async_create_task(self._store.async_save(self._stored))

    def _set_ev_prev_connected(self, ev_connected: bool) -> None:
        """Record the plug state for the next tick and across a restart."""
        self._ev_prev_connected = ev_connected
        self._stored["ev_prev_connected"] = ev_connected

    def _ev_mode_on_plug_in(self, ev_connected: bool) -> bool:
        """Apply the default-on-connect mode on a plug-in edge; True on a plug-in.

        v1.23.7 — a plug-in returns the master mode to the default-on-connect
        mode. Scheduled is kept only on the first plug-in after it was chosen,
        so choosing it before the car comes home still works (v1.11.0). Once a
        car has been unplugged while in Scheduled, the next plug-in returns to
        the default like any other mode; before, Scheduled stayed on across
        every later plug-in until changed by hand. The flag is stored, so it
        survives a restart.
        """
        if self._ev_prev_connected is None:
            return False      # baseline reading after an upgrade, see async_load_storage
        if (not ev_connected and self._ev_prev_connected
                and self._ev_active_mode == EV_MODE_SCHEDULED):
            self._stored["ev_scheduled_unplugged"] = True
        if not (ev_connected and not self._ev_prev_connected):
            return False
        default_mode = self._stored.get(
            "ev_default_mode",
            self.config.get(CONF_EV_DEFAULT_MODE, DEFAULT_EV_DEFAULT_MODE),
        )
        keep_scheduled = (
            self._ev_active_mode == EV_MODE_SCHEDULED
            and not self._stored.get("ev_scheduled_unplugged", False)
        )
        if not keep_scheduled:
            self._ev_active_mode = default_mode
            self._stored["ev_active_mode"] = default_mode
        self._stored["ev_scheduled_unplugged"] = False
        return True

    def set_ev_mode(self, new_mode: str, *, _from_auto_full: bool = False) -> None:
        """Public setter used by the mode select entity.

        v0.39.0 — `_from_auto_full=True` is set when the negative-price
        auto-promotion calls this setter, so we can distinguish that path
        from a user-triggered mode change. A user-triggered change while
        auto-Full is active clears the auto state — the user's choice wins.
        """
        if new_mode not in (EV_MODE_LOCKED, EV_MODE_PV, EV_MODE_PV_BATTERY, EV_MODE_FULL, EV_MODE_SCHEDULED):
            _LOGGER.warning("EV controller: unknown mode '%s' ignored", new_mode)
            return
        # v1.23.7 — choosing Scheduled starts a new schedule: the next plug-in
        # keeps it (see _ev_mode_on_plug_in).
        if new_mode == EV_MODE_SCHEDULED:
            self._stored["ev_scheduled_unplugged"] = False
        # v0.39.0 — user manually changed the mode while auto-Full was
        # active. Clear the auto state. The next negative-price event
        # will start fresh.
        if not _from_auto_full and self._ev_auto_full_active_since_ts is not None:
            _LOGGER.info(
                "EV controller: auto-Full state cleared because user "
                "manually changed master mode (%s → %s).",
                self._ev_active_mode, new_mode,
            )
            self._set_auto_full(None, None)
        # v0.75.4 — flag an actual change so the next control tick bypasses
        # the anti-flap windows instead of holding the old rate for up to a
        # full stop_window. Applies whether the change is manual or the
        # auto-full negative-price promotion/revert — both are deliberate
        # transitions, not surplus noise.
        if new_mode != self._ev_active_mode:
            self._ev_mode_change_pending = True
        self._ev_active_mode = new_mode
        self._stored["ev_active_mode"] = new_mode
        # Reset hysteresis state so the new mode takes effect on the next loop iteration
        self._ev_above_start_count = 0
        self._ev_below_stop_count = 0
        self._ev_surplus_above_min_since_ts = None
        self._ev_surplus_below_min_since_ts = None
        # Persist asynchronously
        if self.hass:
            self.hass.async_create_task(self._store.async_save(self._stored))

    async def _maybe_auto_full_negative_price(
        self, now_local: datetime, buy_price_now: float,
    ) -> None:
        """v0.39.0 — Promote EV mode to Full during negative-price periods
        and revert when the price-floor block closes.

        Behaviour
        ---------
        - Opt-in via `auto_full_on_negative_price` storage flag (the switch
          entity). Default OFF.
        - Promotion gate: switch ON + EV plugged + master mode != Full +
          buy_price ≤ 0 sustained for AUTO_FULL_DEBOUNCE_SECONDS.
        - Revert gate: floor block transitions from active to inactive.
        - Pre-promotion mode is stashed and restored on revert. Manual
          mode changes clear the auto state (see `set_ev_mode`).
        - EV unplug clears the auto state and the debounce timestamp.

        This logic is the only place that flips master mode automatically.
        """
        enabled = bool(self._stored.get(
            "auto_full_on_negative_price",
            self.config.get(CONF_AUTO_FULL_ON_NEGATIVE_PRICE,
                            DEFAULT_AUTO_FULL_ON_NEGATIVE_PRICE),
        ))
        if not enabled:
            # Feature off — clear any lingering state but otherwise no-op.
            if self._ev_auto_full_active_since_ts is not None:
                self._set_auto_full(None, None)
            self._ev_neg_price_seen_since_ts = None
            self._ev_prev_floor_block_active = self._current_floor_block is not None
            return

        # EV plug state — v1.24.4: the flag both charger controllers (OCPP and
        # FoxESS Modbus) maintain. Reading the OCPP status alone left the car
        # unplugged on every tick on the Modbus backend, so auto-Full never ran.
        ev_connected = bool(self._ev_prev_connected)
        if not ev_connected:
            # Clear all auto state on disconnect — next plug-in starts clean.
            if (self._ev_auto_full_active_since_ts is not None
                    or self._ev_neg_price_seen_since_ts is not None):
                _LOGGER.info(
                    "Auto-Full: EV disconnected — clearing auto state.",
                )
            self._set_auto_full(None, None)
            self._ev_neg_price_seen_since_ts = None
            self._ev_prev_floor_block_active = self._current_floor_block is not None
            return

        floor_active = self._current_floor_block is not None

        # ---- Revert edge: floor was active last tick, inactive this tick ----
        if (self._ev_prev_floor_block_active and not floor_active
                and self._ev_auto_full_active_since_ts is not None):
            restore_mode = self._ev_pre_auto_full_mode or EV_MODE_PV
            _LOGGER.info(
                "Auto-Full: price-floor block closed — restoring master "
                "mode to %s (had been auto-promoted from %s to Full at %s).",
                restore_mode, self._ev_pre_auto_full_mode,
                self._ev_auto_full_active_since_ts.isoformat(timespec="seconds"),
            )
            self._set_auto_full(None, None)
            self.set_ev_mode(restore_mode, _from_auto_full=True)
            # Don't return — still update prev_floor + maybe re-promote.

        self._ev_prev_floor_block_active = floor_active

        # ---- Promotion gate ----
        # Track sustained-below-zero on the buy price.
        try:
            buy_price = float(buy_price_now)
        except (TypeError, ValueError):
            buy_price = 0.001   # treat non-numeric as positive — no promotion
        if buy_price <= 0.0:
            if self._ev_neg_price_seen_since_ts is None:
                self._ev_neg_price_seen_since_ts = now_local
        else:
            self._ev_neg_price_seen_since_ts = None

        if self._ev_auto_full_active_since_ts is not None:
            return   # already promoted, nothing to do
        if self._ev_neg_price_seen_since_ts is None:
            return   # buy price not currently negative
        if self._ev_active_mode == EV_MODE_FULL:
            return   # user already in Full — no promotion needed
        elapsed = (now_local - self._ev_neg_price_seen_since_ts).total_seconds()
        if elapsed < AUTO_FULL_DEBOUNCE_SECONDS:
            return   # not sustained long enough

        # All gates passed — promote.
        prev_mode = self._ev_active_mode
        self._set_auto_full(now_local, prev_mode)
        _LOGGER.info(
            "Auto-Full: buy_price=%.4f DKK/kWh has been ≤ 0 for %.0fs "
            "(threshold %ds) — promoting master mode %s → Full. Will "
            "auto-revert to %s when the price-floor block closes.",
            buy_price, elapsed, AUTO_FULL_DEBOUNCE_SECONDS,
            prev_mode, prev_mode,
        )
        self.set_ev_mode(EV_MODE_FULL, _from_auto_full=True)

    # ------------------------------------------------------------------ #
    # Decoupled EV control loop (v0.26.0)                                   #
    # ------------------------------------------------------------------ #

    async def async_start_ev_control_loop(self) -> None:
        """Start the background EV control task if not already running."""
        if self._ev_control_task is not None and not self._ev_control_task.done():
            return
        # Use a *background* task so HA doesn't wait on it during the startup
        # phase (otherwise this infinite loop trips the bootstrap timeout — see
        # `Something is blocking Home Assistant from wrapping up the start up
        # phase` warning in v0.26.0/v0.26.1).
        self._ev_control_task = self.hass.async_create_background_task(
            self._ev_control_loop(), name="solar_ai_ev_control_loop"
        )
        _LOGGER.info("EV control loop started (background task)")

    async def async_stop_ev_control_loop(self) -> None:
        """Cancel the background EV control task."""
        if self._ev_control_task is None or self._ev_control_task.done():
            return
        self._ev_control_task.cancel()
        try:
            await self._ev_control_task
        except (asyncio.CancelledError, Exception):  # noqa: BLE001
            pass
        finally:
            self._ev_control_task = None
            _LOGGER.info("EV control loop stopped")

    async def _ev_control_loop(self) -> None:
        """Background loop: re-evaluates the EV target at the configured cadence.

        Runs independently of the main coordinator fast-poll. Reads cached
        inputs (evcc_state, battery_soc, floor_soc) written by the main update;
        on each tick, computes a fresh decision via `_run_ev_controller` and
        publishes the result to `_latest_ev_telemetry` for the main update to
        merge into its result dict on its next pass.

        Loop interval, start window, and stop window are configurable. If the
        main update has not yet populated the cache, the iteration is a no-op.
        """
        _LOGGER.debug("EV control loop entering")
        while True:
            # Read via _setting so the dashboard "EV control interval" number
            # (stored override) applies on the next iteration without a reload.
            interval = int(self._setting(
                CONF_EV_CONTROL_INTERVAL_SECONDS,
                DEFAULT_EV_CONTROL_INTERVAL_SECONDS,
            ))
            # Clamp to a sane minimum so a bad config value can't spin the loop
            interval = max(5, min(interval, 300))
            try:
                await asyncio.sleep(interval)
            except asyncio.CancelledError:
                _LOGGER.debug("EV control loop cancelled")
                return
            try:
                cached = self._cached_ev_inputs
                if cached is None:
                    continue  # main update hasn't produced fresh inputs yet
                telemetry = await self._run_ev_controller(
                    evcc_state=cached["evcc_state"],
                    battery_soc=cached["battery_soc"],
                    floor_soc=cached["floor_soc"],
                )
                self._latest_ev_telemetry = telemetry
            except Exception as err:  # noqa: BLE001
                _LOGGER.exception("EV control loop iteration failed: %s", err)

    # ------------------------------------------------------------------ #
    # Strømligning retailer pricing (v0.29.0)                              #
    # ------------------------------------------------------------------ #

    async def _maybe_refresh_stromligning_prices(
        self, session: aiohttp.ClientSession, now: datetime,
    ) -> None:
        """Refresh the Strømligning per-slot price cache if the mode is
        enabled and the cache is stale. No-op in manual mode.
        """
        if self._setting(CONF_BUY_PRICE_MODE, DEFAULT_BUY_PRICE_MODE) != BUY_PRICE_MODE_STROMLIGNING:
            return
        product_id = self._setting(CONF_STROMLIGNING_PRODUCT_ID, "")
        supplier_id = self._setting(CONF_STROMLIGNING_SUPPLIER_ID, "")
        if not product_id or not supplier_id:
            return
        # Cache freshness check (24 h by default)
        if (
            self._last_stromligning_refresh is not None
            and (now - self._last_stromligning_refresh).total_seconds()
                < STROMLIGNING_CACHE_HOURS * 3600
            and self._cached_stromligning_prices
        ):
            return

        # Derive price area from the DSO option, fall back to DK2
        price_area = "DK2"
        for opt in DSO_OPTIONS:
            if opt.get("stromligning") == supplier_id:
                price_area = opt.get("price_area") or "DK2"
                break

        customer_group = self.config.get(
            CONF_STROMLIGNING_CUSTOMER_GROUP, DEFAULT_STROMLIGNING_CUSTOMER_GROUP,
        )

        # Fetch a 48-hour window starting at the previous full hour
        from_dt = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)
        to_dt = from_dt + timedelta(hours=49)

        # Import here to avoid a hard module-load dependency for users who
        # never touch Strømligning mode
        from . import stromligning as sl

        prices = await sl.fetch_prices(
            session,
            product_id=product_id,
            supplier_id=supplier_id,
            customer_group_id=customer_group,
            price_area=price_area,
            from_dt=from_dt,
            to_dt=to_dt,
        )
        if prices is None:
            _LOGGER.warning(
                "Strømligning fetch returned None (product=%s, supplier=%s); "
                "keeping previous cache and falling back to manual stack",
                product_id, supplier_id,
            )
            return

        self._cached_stromligning_prices = prices
        self._last_stromligning_refresh = now
        # v0.59.4 — persist so a restart reuses these (and skips the daily
        # re-fetch while still fresh, which also avoids hammering the API).
        self._stored["stromligning_prices_cache"] = prices
        self._stored["stromligning_refresh_iso"] = now.isoformat()
        await self._store.async_save(self._stored)
        _LOGGER.debug(
            "Strømligning prices refreshed: %d slots for product=%s, supplier=%s, area=%s",
            len(prices), product_id, supplier_id, price_area,
        )

    def _stromligning_spot_forecast(self, now: datetime) -> dict:
        """Opt-in cross-source forecast fallback (v0.59.20).

        When EDS has no day-ahead data, derive an EDS-compatible spot-price
        forecast from the cached Strømligning prices — using their *spot*
        component (not the all-in total, which already bakes in tariffs + VAT) —
        so the price chart and the optimiser don't go blind during an EDS gap.

        Returns {"rates": [{"start": <utc-iso>, "value": <spot dkk/kwh>}, ...]}
        for still-future slots, or {} when the toggle is off, there's no
        Strømligning cache, or no usable future slots.
        """
        if not self._stored.get("price_cross_source_fallback", False):
            return {}
        cache = self._cached_stromligning_prices
        if not cache:
            return {}
        from . import stromligning as sl  # noqa: PLC0415
        cutoff = now - timedelta(minutes=15)
        rates: list[dict] = []
        for key, entry in cache.items():
            try:
                ts = datetime.strptime(key[:19], "%Y-%m-%dT%H:%M:%S").replace(
                    tzinfo=timezone.utc)
            except (ValueError, TypeError):
                continue
            if ts < cutoff:
                continue
            try:
                spot = float(sl.get_price_details(entry)["spot"])
            except Exception:  # noqa: BLE001
                continue
            rates.append({"start": ts.isoformat(), "value": spot})
        rates.sort(key=lambda r: r["start"])
        return {"rates": rates} if rates else {}

    def _compute_buy_price(
        self,
        spot: float,
        hour: int,
        slot_start_dt: datetime | None = None,
        *,
        spot_markup: float,
        tariff_this_hour_dso: float,
        elafgift: float,
        vat_factor: float,
    ) -> float:
        """Compute the per-slot buy price.

        In manual mode (default) this is the classic stack:
            (spot + markup + DSO tariff + elafgift) × VAT
        In Strømligning mode it tries the cached per-slot all-in price for the
        matching timestamp, falling back to the manual stack when no Strømligning
        data is available for that slot.

        With override mode enabled, it recomposes the price using Strømligning's
        spot/distribution/transmission components but the user's markup,
        elafgift, and VAT.
        """
        mode = self._setting(CONF_BUY_PRICE_MODE, DEFAULT_BUY_PRICE_MODE)

        # ── Pstryk mode (v1.32.0, Poland) ────────────────────────────────
        # The all-in buy price comes from the same response as the price
        # curve, so every slot has one. A slot without one (should not
        # happen) gets the highest cached buy price, which keeps the
        # optimiser from planning a buy on a price it does not know.
        if mode == BUY_PRICE_MODE_PSTRYK:
            if self._cached_pstryk_buy:
                if slot_start_dt is not None:
                    from .pstryk import slot_key  # noqa: PLC0415
                    hour_start = slot_start_dt.astimezone(timezone.utc).replace(
                        minute=0, second=0, microsecond=0)
                    price = self._cached_pstryk_buy.get(slot_key(hour_start))
                    if price is not None:
                        return price
                return max(self._cached_pstryk_buy.values())
            return spot

        # ── Octopus Energy mode (v0.30.0, UK) ────────────────────────────
        if mode == BUY_PRICE_MODE_OCTOPUS and slot_start_dt is not None:
            # Octopus rates are keyed by `valid_from` ISO Z timestamps,
            # always at half-hour boundaries.
            slot_key = slot_start_dt.astimezone(timezone.utc).replace(
                minute=(slot_start_dt.minute // 30) * 30,
                second=0, microsecond=0,
            ).strftime("%Y-%m-%dT%H:%M:%SZ")
            entry = self._cached_octopus_prices.get(slot_key)
            if entry is None:
                # Try the half-hour-aligned alternate (Octopus uses :00 and :30)
                slot_key_alt = slot_start_dt.astimezone(timezone.utc).replace(
                    minute=0, second=0, microsecond=0,
                ).strftime("%Y-%m-%dT%H:%M:%SZ")
                entry = self._cached_octopus_prices.get(slot_key_alt)
            if entry is not None:
                try:
                    # Octopus values are pence/kWh inc-VAT. Convert to
                    # currency-units/kWh (consistent with the rest of the
                    # integration which uses DKK/kWh by default; UK users
                    # set the currency to GBP in Configure).
                    return float(entry["value_inc_vat"]) / 100.0
                except (KeyError, TypeError, ValueError):
                    pass
            # Cache miss or parse failure → fall back to manual stack
            return (spot + spot_markup + tariff_this_hour_dso + elafgift) * vat_factor

        if mode != BUY_PRICE_MODE_STROMLIGNING or slot_start_dt is None:
            return (spot + spot_markup + tariff_this_hour_dso + elafgift) * vat_factor

        # Strømligning mode — lookup by 15-min aligned ISO timestamp.
        # Strømligning publishes 15-min slots; the cache key built in
        # `stromligning.fetch_prices` uses `(minute // 15) * 15`. v0.39.6
        # fixed an earlier bug where this lookup used hour-aligned keys
        # and silently received only the :45 quarter's price for every
        # intra-hour slot the optimizer queried. Hour-aligned fallback
        # covers products/dates where Strømligning returns hourly slots
        # (entries with `resolution: "1h"` land at minute=0 in the cache).
        slot_utc = slot_start_dt.astimezone(timezone.utc)
        slot_minute = (slot_utc.minute // 15) * 15
        slot_key = slot_utc.replace(
            minute=slot_minute, second=0, microsecond=0,
        ).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        entry = self._cached_stromligning_prices.get(slot_key)
        if entry is None and slot_minute != 0:
            # 15-min miss — try the hour-aligned key (handles hourly-resolution
            # entries from Strømligning).
            slot_key_h = slot_utc.replace(
                minute=0, second=0, microsecond=0,
            ).strftime("%Y-%m-%dT%H:%M:%S.000Z")
            entry = self._cached_stromligning_prices.get(slot_key_h)
        if entry is None:
            # No matching slot — fall back to manual stack
            return (spot + spot_markup + tariff_this_hour_dso + elafgift) * vat_factor

        if not self.config.get(
            CONF_STROMLIGNING_USE_MANUAL_OVERRIDES, DEFAULT_STROMLIGNING_USE_MANUAL_OVERRIDES,
        ):
            # Pure Strømligning — return the all-in number directly.
            # v0.39.5: was entry["price"]["price"]["total"] (wrong nesting),
            # silently fell through to the manual stack on every lookup.
            try:
                return float(entry["price"]["total"])
            except (KeyError, TypeError, ValueError):
                return (spot + spot_markup + tariff_this_hour_dso + elafgift) * vat_factor

        # Override mode — recompose using Strømligning components + user overrides
        from . import stromligning as sl
        try:
            d = sl.get_price_details(entry)
        except Exception:  # noqa: BLE001
            return (spot + spot_markup + tariff_this_hour_dso + elafgift) * vat_factor
        ex_vat = (
            d["spot"]
            + spot_markup
            + d["net_tariff"]
            + d["system_tariff"]
            + d["distribution"]
            + elafgift
        )
        return ex_vat * vat_factor

    # ------------------------------------------------------------------ #
    # Octopus Energy retailer pricing (v0.30.0)                            #
    # ------------------------------------------------------------------ #

    async def _refresh_tariff_schedule(
        self, session: aiohttp.ClientSession, now: datetime,
    ) -> None:
        """Fetch the DSO + Energinet tariff schedule and feed-in tariffs.

        v1.32.2 — runs as a background task started from _async_update_data.
        On success the schedule, the feed-in tariffs and the refresh time are
        stored; on a partial result the previous cache is kept and the next
        attempt follows in ~10 minutes.
        """
        from .tariffs import fetch_tariff_schedule, fetch_feed_in_tariff  # avoid circular import at module level
        dso_gln = self.config.get(CONF_DSO_GLN, DEFAULT_DSO_GLN)
        try:
            # v0.49.1 — fetch sequentially, NOT via one asyncio.gather.
            # Each call below itself issues two concurrent EDS queries, so
            # gathering all three fired six requests at once and reliably
            # tripped Energi Data Service's rate limit (HTTP 429). A 429 on
            # an unlucky tick committed degenerate/zero data that then stuck
            # for 24 h. This is a once-a-day fetch, so the small extra
            # latency from running them one after another is irrelevant and
            # keeps the burst within the rate limit.
            #
            # DSO: 24 hourly prices + genuinely varying hours, restricted
            # to the residential C-time band via Note substring.
            # v0.39.8 — `note_substring="Nettarif C"` because the
            # require-all-prices + require-varying filters alone still let
            # through tier-A and tier-B records (Dinel publishes 7 parallel
            # bands; previously all 6 distinct profiles were summed,
            # overstating the per-kWh tariff ~3x).
            dso_sched = await fetch_tariff_schedule(
                session, dso_gln, now,
                require_all_prices=True,
                require_varying_prices=True,
                note_substring="Nettarif C",
            )
            # Energinet: codes 40000 (Transmissions nettarif) + 41000
            # (Systemtarif) — both apply to residential consumers.
            # v0.39.8 — 41000 added; was missing before, halving the
            # Energinet contribution. Excludes 40010 (Indfødningstarif
            # produktion), 40020 (HV 132/150 kV), capacity / industrial.
            energinet_sched = await fetch_tariff_schedule(
                session, ENERGINET_GLN, now,
                allowed_codes=ENERGINET_TARIFF_CODES,
            )
            # Feed-in tariffs: DSO indfødning C + Energinet indfødning produktion (40010)
            dso_feed_in, en_feed_in = await fetch_feed_in_tariff(
                session, dso_gln, ENERGINET_GLN, now,
            )
            # v0.39.13 — only commit if BOTH fetches returned non-empty
            # data. Before this guard, a partial fetch (e.g. Energinet
            # returning [0]*24 due to a Datahub rate-limit or transient
            # network issue) would silently overwrite the cache with
            # bad data and lock that 24-hour-stale state for a full
            # day. Observed live: nettarif_denne_time
            # dropped from DSO+Energinet (correct) to DSO only
            # after one of several restarts re-fetched
            # while Datahub was flaky. Now: keep the previous good
            # cache and retry on the next coordinator tick.
            dso_ok = any(dso_sched)
            energinet_ok = any(energinet_sched)
            if dso_ok and energinet_ok:
                self._tariff_schedule = [
                    round(d + e, 4) for d, e in zip(dso_sched, energinet_sched)
                ]
                # v0.59.4 — persist the schedule + its refresh time so a
                # restart reuses it and skips the daily Datahub re-fetch
                # while still fresh (avoids the repeated-restart rate-limit).
                self._stored["tariff_schedule_cache"] = self._tariff_schedule
                self._stored["tariff_schedule_refresh_iso"] = now.isoformat()
                # v0.49.1 — fetch_feed_in_tariff now returns None (not 0.0)
                # when the lookup failed (e.g. an EDS 429 on the feed-in
                # queries while the consumption queries succeeded). Only
                # commit + persist a real value; otherwise keep the last
                # good cached one instead of zeroing the export price.
                if dso_feed_in is not None:
                    self._feed_in_tariff_dso = dso_feed_in
                    self._stored["feed_in_tariff_dso"] = dso_feed_in
                if en_feed_in is not None:
                    self._feed_in_tariff_energinet = en_feed_in
                    self._stored["feed_in_tariff_energinet"] = en_feed_in
                self._last_tariff_schedule_refresh = now
                # v0.49.1 — if we still have NO feed-in tariff at all (cold
                # cache plus a failed feed-in lookup, e.g. a 429 that the
                # retries didn't clear), don't sit on the 24-hour timer with
                # the export price stuck at 0. Pretend the refresh is nearly
                # stale so the next attempt happens in ~15 min instead.
                # Once any real feed-in value lands (and is persisted) this
                # branch stops firing and the normal 24-hour cadence holds.
                if not (self._feed_in_tariff_dso or self._feed_in_tariff_energinet):
                    self._last_tariff_schedule_refresh = now - timedelta(
                        seconds=max(0, TARIFF_SCHEDULE_REFRESH_SECONDS - 900),
                    )
                _LOGGER.debug(
                    "Tariff schedule refreshed (GLN %s + Energinet). "
                    "Hour 0: %.4f, Hour 12: %.4f DKK/kWh",
                    dso_gln,
                    self._tariff_schedule[0],
                    self._tariff_schedule[12],
                )
            else:
                _LOGGER.warning(
                    "Tariff schedule fetch partial — DSO ok=%s (sum=%.4f), "
                    "Energinet ok=%s (sum=%.4f). Keeping previous cache; "
                    "will retry in ~10 minutes.",
                    dso_ok, sum(dso_sched),
                    energinet_ok, sum(energinet_sched),
                )
                # Bump the refresh timestamp forward so the next retry
                # fires after ~10 minutes instead of 24 hours, but not
                # every coordinator tick (which would hammer Datahub).
                self._last_tariff_schedule_refresh = (
                    now - timedelta(seconds=TARIFF_SCHEDULE_REFRESH_SECONDS - 600)
                )
        except Exception as err:
            _LOGGER.warning("Tariff schedule refresh failed, keeping existing: %s", err)

    async def _refresh_pstryk_prices(
        self, session: aiohttp.ClientSession, now: datetime,
    ) -> bool:
        """Refresh the Pstryk price curve (v1.32.0, Poland).

        On success the sell prices replace `_cached_grid_rates` and the buy
        prices replace `_cached_pstryk_buy`; returns True. On failure the last
        good Pstryk prices stay; returns False so the caller retries soon. If
        there are no Pstryk prices yet, the grid rates are emptied instead of
        keeping another market's prices from before the switch.
        """
        from homeassistant.util import dt as dt_util  # noqa: PLC0415
        from . import pstryk  # noqa: PLC0415

        def _failed() -> bool:
            if not self._cached_pstryk_buy:
                self._cached_grid_rates = {"rates": []}
            return False

        api_key = str(self.config.get(CONF_PSTRYK_API_KEY, "") or "").strip()
        if self._pstryk_not_before is not None and now < self._pstryk_not_before:
            return _failed()
        if not api_key:
            # Saving a key in Configure reloads the integration, which clears
            # this wait; without one, warn once an hour rather than every retry.
            _LOGGER.warning("Pstryk price mode is selected but no API key is set")
            self._pstryk_not_before = now + timedelta(hours=1)
            return _failed()
        try:
            slots = await pstryk.fetch_prices(
                session, api_key, now, dt_util.now().tzinfo)
        except pstryk.PstrykAuthError as err:
            _LOGGER.error(
                "Pstryk rejected the API key (%s). Check the key in Configure; "
                "retrying in an hour", err)
            self._pstryk_not_before = now + timedelta(hours=1)
            return _failed()
        except pstryk.PstrykRateLimited as err:
            _LOGGER.warning("Pstryk rate limit: next request in %d s", err.retry_after)
            self._pstryk_not_before = now + timedelta(seconds=err.retry_after)
            return _failed()
        if not slots:
            return _failed()
        self._pstryk_not_before = None
        self._cached_grid_rates = {
            "rates": [{"start": s["start"], "value": s["sell"]} for s in slots],
        }
        self._cached_pstryk_buy = {s["start"]: s["buy"] for s in slots}
        _LOGGER.debug("Pstryk: %d hourly prices", len(slots))
        return True

    async def _maybe_refresh_octopus_prices(
        self, session: aiohttp.ClientSession, now: datetime,
    ) -> None:
        """Refresh the Octopus per-half-hour price cache.

        Only runs when CONF_BUY_PRICE_MODE is "octopus" and both product
        code and region are configured. Cache freshness window matches the
        tariff refresh interval (24 h by default). Octopus publishes Agile
        prices for tomorrow around 16:00 UK time; the daily refresh window
        guarantees we have today + tomorrow.
        """
        if self._setting(CONF_BUY_PRICE_MODE, DEFAULT_BUY_PRICE_MODE) != BUY_PRICE_MODE_OCTOPUS:
            return
        product_code = self.config.get(CONF_OCTOPUS_PRODUCT_CODE, "")
        region = self.config.get(CONF_OCTOPUS_REGION, DEFAULT_OCTOPUS_REGION)
        if not product_code or not region:
            return
        if (
            self._last_octopus_refresh is not None
            and (now - self._last_octopus_refresh).total_seconds()
                < OCTOPUS_CACHE_HOURS * 3600
            and self._cached_octopus_prices
        ):
            return

        # Fetch a 49-hour window — yesterday's tail + today + tomorrow
        from_dt = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)
        to_dt = from_dt + timedelta(hours=49)

        from . import octopus as oc

        prices = await oc.fetch_prices(
            session,
            product_code=product_code,
            region=region,
            from_dt=from_dt,
            to_dt=to_dt,
        )
        if prices is None:
            _LOGGER.warning(
                "Octopus fetch returned None (product=%s, region=%s); "
                "keeping previous cache and falling back to manual stack",
                product_code, region,
            )
            return

        self._cached_octopus_prices = prices
        self._last_octopus_refresh = now
        _LOGGER.debug(
            "Octopus prices refreshed: %d slots for product=%s, region=%s",
            len(prices), product_code, region,
        )

    # ------------------------------------------------------------------ #
    # Live state source dispatcher (EVCC / Hybrid / FoxESS)                #
    # ------------------------------------------------------------------ #

    async def _fetch_live_state(
        self, session: aiohttp.ClientSession, evcc_url: str
    ) -> dict:
        """Return live grid / PV / load / EV state in EVCC /api/state shape.

        Three modes (CONF_LIVE_DATA_SOURCE):
          - "evcc"   — single GET /api/state, fatal on failure (no fallback)
          - "hybrid" — FoxESS for grid/PV/load; EVCC for EV loadpoints + batteryMode.
                       Soft-fails on EVCC unreachability (empties loadpoints, keeps going).
          - "foxess" — FoxESS only; no EVCC calls at all; empty loadpoints.
        """
        source = self._setting(CONF_LIVE_DATA_SOURCE, DEFAULT_LIVE_DATA_SOURCE)

        if source == LIVE_SOURCE_EVCC:
            try:
                return await self._fetch_json(session, f"{evcc_url}{EVCC_API_STATE}")
            except Exception as err:
                raise UpdateFailed(f"EVCC unreachable: {err}") from err

        # FoxESS-derived base — used by both hybrid and foxess modes
        base = self._read_foxess_live_state()

        if source == LIVE_SOURCE_FOXESS:
            # No EV info, no EVCC coordination
            base["loadpoints"] = []
            base["batteryMode"] = EVCC_BATTERY_NORMAL
            return base

        # Hybrid: enrich with EVCC loadpoints + batteryMode; soft-fail on EVCC error
        try:
            evcc_state = await self._fetch_json(session, f"{evcc_url}{EVCC_API_STATE}")
            base["loadpoints"] = evcc_state.get("loadpoints", []) or []
            base["batteryMode"] = evcc_state.get("batteryMode", EVCC_BATTERY_NORMAL)
        except Exception as err:
            _LOGGER.warning(
                "Hybrid mode: EVCC unreachable for EV info (%s) — "
                "continuing with FoxESS data and empty loadpoints", err,
            )
            base["loadpoints"] = []
            base["batteryMode"] = EVCC_BATTERY_NORMAL
        return base

    def _read_foxess_live_state(self) -> dict:
        """Construct an EVCC-style live-state dict from FoxESS Modbus sensors.

        Uses the direction-separated grid sensors so the conventional sign
        question (CT clamp orientation) is irrelevant:
            gridPower = grid_consumption − feed_in   (positive = import)
        Returned values are in watts to match the EVCC API.
        """
        grid_in_kw  = self._get_float_state(
            self.config.get(CONF_FOXESS_GRID_IMPORT_ENTITY, DEFAULT_FOXESS_GRID_IMPORT), 0.0,
        )
        grid_out_kw = self._get_float_state(
            self.config.get(CONF_FOXESS_GRID_EXPORT_ENTITY, DEFAULT_FOXESS_GRID_EXPORT), 0.0,
        )
        pv_kw       = self._get_float_state(
            self.config.get(CONF_FOXESS_PV_POWER_ENTITY, DEFAULT_FOXESS_PV_POWER), 0.0,
        )
        load_kw     = self._get_float_state(
            self.config.get(CONF_FOXESS_LOAD_POWER_ENTITY, DEFAULT_FOXESS_LOAD_POWER), 0.0,
        )
        # Sensors may be unavailable on first tick — _get_float_state returns 0.0
        # in that case so we don't crash the update.
        return {
            "homePower": (load_kw or 0.0) * 1000,
            "pvPower":   (pv_kw or 0.0) * 1000,
            "gridPower": ((grid_in_kw or 0.0) - (grid_out_kw or 0.0)) * 1000,
            "loadpoints": [],
            "batteryMode": EVCC_BATTERY_NORMAL,
        }

    # ------------------------------------------------------------------ #
    # Solar forecast source dispatcher                                    #
    # ------------------------------------------------------------------ #

    async def _fetch_solar_forecast(
        self, session: aiohttp.ClientSession, evcc_url: str
    ) -> dict:
        """Fetch the per-slot solar forecast based on the configured source.

        Returns a dict in EVCC-compatible format:
            {"rates": [{"start": "<utc-iso>", "value": <watts>}, ...]}

        Source values (CONF_SOLAR_FORECAST_SOURCE):
          - "evcc"           → EVCC /api/tariff/solar (default; Solcast underneath)
          - "forecast_solar" → user-picked Forecast.Solar HA entity's `watts` attribute
          - "solcast"        → user-picked Solcast HA integration entity's `detailedForecast`
          - "auto"           → try EVCC → Forecast.Solar → Solcast in order until one returns data
        """
        source = self._setting(CONF_SOLAR_FORECAST_SOURCE, DEFAULT_SOLAR_FORECAST_SOURCE)
        fs_entity = self.config.get(CONF_FORECAST_SOLAR_ENTITY)
        solcast_entity = self.config.get(CONF_SOLCAST_ENTITY)
        solcast_tomorrow_entity = self.config.get(CONF_SOLCAST_TOMORROW_ENTITY)

        async def try_evcc() -> dict:
            try:
                data = await self._fetch_json(session, f"{evcc_url}{EVCC_API_SOLAR}")
                return data if data and data.get("rates") else {}
            except Exception as err:
                _LOGGER.debug("EVCC solar fetch failed: %s", err)
                return {}

        async def try_forecast_solar() -> dict:
            if not fs_entity:
                _LOGGER.debug("forecast_solar entity not configured")
                return {}
            return await self._fetch_solar_from_forecast_solar(fs_entity)

        def try_solcast() -> dict:
            if not solcast_entity:
                _LOGGER.debug("solcast entity not configured")
                return {}
            # v0.28.0: combine today + tomorrow forecasts for a true 48-h
            # horizon. The optimizer can now plan across midnight when
            # tomorrow's Solcast data is available.
            today_data = self._fetch_solar_from_solcast(solcast_entity)
            today_rates = today_data.get("rates", [])
            if solcast_tomorrow_entity:
                tom_data = self._fetch_solar_from_solcast(solcast_tomorrow_entity)
                tom_rates = tom_data.get("rates", [])
                # De-duplicate by start timestamp (in case of overlap at midnight)
                seen = {r["start"] for r in today_rates}
                merged = today_rates + [r for r in tom_rates if r["start"] not in seen]
                merged.sort(key=lambda r: r["start"])
                _LOGGER.debug(
                    "solcast: merged today (%d slots) + tomorrow (%d new slots) = %d total",
                    len(today_rates), len(merged) - len(today_rates), len(merged),
                )
                merged_p10 = dict(tom_data.get("p10", {}))
                merged_p10.update(today_data.get("p10", {}))
                return {"rates": merged, "p10": merged_p10} if merged else {}
            return today_data

        if source == SOLAR_SOURCE_EVCC:
            return await try_evcc()

        if source == SOLAR_SOURCE_FORECAST_SOLAR:
            return await try_forecast_solar()

        if source == SOLAR_SOURCE_SOLCAST:
            return try_solcast()

        if source == SOLAR_SOURCE_AUTO:
            data = await try_evcc()
            if data.get("rates"):
                return data
            _LOGGER.debug("Auto: EVCC empty — trying Forecast.Solar")
            data = await try_forecast_solar()
            if data.get("rates"):
                return data
            _LOGGER.debug("Auto: Forecast.Solar empty — trying Solcast")
            return try_solcast()

        _LOGGER.warning("Unknown solar forecast source '%s' — defaulting to EVCC", source)
        return await try_evcc()

    async def _fetch_solar_from_forecast_solar(self, entity_id: str) -> dict:
        """Read the per-slot forecast behind a Forecast.Solar entity.

        The built-in Forecast.Solar integration keeps its forecast in its
        coordinator and exposes it through its energy platform
        (`async_get_solar_forecast`, the call the Energy dashboard makes). Its
        sensors carry no per-slot attribute, so the forecast is read from the
        config entry that owns the configured entity.

        Integrations that put a `watts` attribute on the entity (custom
        Forecast.Solar-style integrations) are still read from that attribute
        when the energy platform returns nothing.
        """
        rates = await self._forecast_solar_energy_rates(entity_id)
        if rates:
            _LOGGER.debug(
                "forecast_solar: read %d slots via energy platform for %s (first=%s, last=%s)",
                len(rates), entity_id, rates[0]["start"], rates[-1]["start"],
            )
            return {"rates": rates}
        return self._forecast_solar_watts_attribute_rates(entity_id)

    async def _forecast_solar_energy_rates(self, entity_id: str) -> list[dict]:
        """Rates from the Forecast.Solar energy platform, or [] if unavailable."""
        from homeassistant.config_entries import ConfigEntryState
        from homeassistant.helpers import entity_registry as er

        reg_entry = er.async_get(self.hass).async_get(entity_id)
        if reg_entry is None or not reg_entry.config_entry_id:
            _LOGGER.debug("forecast_solar: %s has no config entry", entity_id)
            return []
        entry = self.hass.config_entries.async_get_entry(reg_entry.config_entry_id)
        if entry is None or entry.domain != "forecast_solar":
            _LOGGER.debug("forecast_solar: %s does not belong to Forecast.Solar", entity_id)
            return []
        if entry.state is not ConfigEntryState.LOADED:
            _LOGGER.debug("forecast_solar: config entry for %s is not loaded", entity_id)
            return []
        try:
            from homeassistant.helpers.importlib import async_import_module

            energy = await async_import_module(
                self.hass, "homeassistant.components.forecast_solar.energy"
            )
            forecast = await energy.async_get_solar_forecast(self.hass, entry.entry_id)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("forecast_solar: energy platform read failed: %s", err)
            return []
        wh_hours = (forecast or {}).get("wh_hours")
        if not isinstance(wh_hours, dict) or not wh_hours:
            _LOGGER.debug("forecast_solar: energy platform returned no data for %s", entity_id)
            return []
        return self._forecast_solar_wh_to_rates(wh_hours)

    @staticmethod
    def _forecast_solar_wh_to_rates(wh_hours: dict) -> list[dict]:
        """Convert `{iso_start: Wh in the period}` to `{start, value: average W}`.

        The period length is the gap to the next timestamp: one hour on a free
        Forecast.Solar account, shorter on paid accounts. The last period, and
        any gap outside (0, 2] hours such as the overnight gap, uses the
        previous period length, or one hour when there is none.
        """
        parsed: list[tuple[datetime, float]] = []
        for ts_str, wh in wh_hours.items():
            try:
                start_dt = datetime.fromisoformat(str(ts_str))
                if start_dt.tzinfo is None:
                    start_dt = start_dt.replace(tzinfo=_CPH_TZ)
                parsed.append((start_dt.astimezone(timezone.utc), float(wh)))
            except (ValueError, TypeError) as err:
                _LOGGER.debug("forecast_solar: skipping bad timestamp %s: %s", ts_str, err)
        parsed.sort(key=lambda p: p[0])

        rates: list[dict] = []
        last_dur_h = 1.0
        for i, (start, wh) in enumerate(parsed):
            dur_h = None
            if i + 1 < len(parsed):
                gap_h = (parsed[i + 1][0] - start).total_seconds() / 3600
                if 0 < gap_h <= 2:
                    dur_h = gap_h
            if dur_h is None:
                dur_h = last_dur_h
            else:
                last_dur_h = dur_h
            rates.append({"start": start.isoformat(), "value": round(wh / dur_h, 1)})
        return rates

    def _forecast_solar_watts_attribute_rates(self, entity_id: str) -> dict:
        """Read a `watts` attribute keyed by ISO timestamp, for integrations that set one."""
        state = self.hass.states.get(entity_id)
        if state is None or state.state in ("unknown", "unavailable"):
            _LOGGER.debug("forecast_solar entity %s unavailable", entity_id)
            return {}

        watts_dict = state.attributes.get("watts")
        if not isinstance(watts_dict, dict) or not watts_dict:
            _LOGGER.debug("forecast_solar entity %s missing/empty 'watts' attribute", entity_id)
            return {}

        rates: list[dict] = []
        for ts_str, watts in watts_dict.items():
            try:
                start_dt = datetime.fromisoformat(str(ts_str))
                if start_dt.tzinfo is None:
                    # forecast_solar usually returns local Copenhagen times without TZ
                    start_dt = start_dt.replace(tzinfo=_CPH_TZ)
                utc_dt = start_dt.astimezone(timezone.utc)
                rates.append({"start": utc_dt.isoformat(), "value": float(watts)})
            except (ValueError, TypeError) as err:
                _LOGGER.debug("forecast_solar: skipping bad timestamp %s: %s", ts_str, err)

        rates.sort(key=lambda r: r["start"])
        if rates:
            _LOGGER.debug(
                "forecast_solar: read %d slots from %s (first=%s, last=%s)",
                len(rates), entity_id, rates[0]["start"], rates[-1]["start"],
            )
        return {"rates": rates} if rates else {}

    def _fetch_solar_from_solcast(self, entity_id: str) -> dict:
        """Read a Solcast HA integration entity and convert to EVCC format
        (per-slot `{"start": iso, "value": watts}` where `value` is the
        average power during the slot in watts).

        Unit handling (v0.29.1 — bug fix):
        The Solcast HA integration's `pv_estimate` field is **kW (average
        power during the slot)** in modern versions (4.x and newer). Older
        v3.x versions reported `pv_estimate` as kWh per period (energy).
        The integration auto-detects which semantic applies by comparing
        the maximum `pv_estimate` in `detailedForecast` against the
        `peak_forecast_*` sibling sensor (which is unambiguously in W with
        `device_class: power`):
            - If the values match → pv_estimate is in kW (power).
            - If detailedForecast peak ≈ 2 × peak_forecast → pv_estimate
              is in kWh per 30-min slot (energy). Divide by dur_h.
        Default behaviour (when peak_forecast sibling can't be found) is
        kW, matching the modern Solcast HA integration.
        """
        state = self.hass.states.get(entity_id)
        if state is None or state.state in ("unknown", "unavailable"):
            _LOGGER.debug("solcast entity %s unavailable", entity_id)
            return {}

        # Solcast exposes the forecast under different attribute names across
        # versions; try the common ones in order of preference.
        forecast = (
            state.attributes.get("detailedForecast")
            or state.attributes.get("detailedHourly")
            or state.attributes.get("DetailedForecast")
        )
        if not isinstance(forecast, list) or not forecast:
            _LOGGER.debug("solcast entity %s has no detailedForecast/Hourly list", entity_id)
            return {}

        # Pre-compute per-entry start times so we can derive slot duration from gaps
        # v1.18.0 — `pv_estimate10` (Solcast's 10th percentile) is read from the
        # same entries as the median. It says how much Solcast is willing to
        # promise for that slot: close to the median on a settled day, far
        # below it when the cloud outcome is open. The dark-bridge reserve
        # plans on it when the gap is wide; nothing else uses it.
        parsed: list[tuple[datetime, float]] = []
        p10_by_start: dict[str, float] = {}
        for item in forecast:
            ts = item.get("period_start") or item.get("periodStart")
            value = item.get("pv_estimate")
            if ts is None or value is None:
                continue
            try:
                dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                dt = dt.astimezone(timezone.utc)
                parsed.append((dt, float(value)))
                p10 = item.get("pv_estimate10")
                if p10 is not None:
                    p10_by_start[dt.isoformat()] = float(p10)
            except (ValueError, TypeError) as err:
                _LOGGER.debug("solcast: skipping bad entry %s: %s", item, err)

        parsed.sort(key=lambda x: x[0])
        if not parsed:
            return {}

        # ── Unit detection (v0.29.1) ───────────────────────────────────────
        # Compare the maximum detailedForecast value against the matching
        # peak_forecast_today / peak_forecast_tomorrow sensor (in W,
        # device_class=power). The naming convention transforms
        # ".._forecast_today" → ".._peak_forecast_today".
        is_power = True   # Default: modern Solcast HA integration semantics
        if "forecast_today" in entity_id or "forecast_tomorrow" in entity_id:
            peak_entity = entity_id.replace("forecast_today", "peak_forecast_today")
            peak_entity = peak_entity.replace("forecast_tomorrow", "peak_forecast_tomorrow")
            peak_state = self.hass.states.get(peak_entity)
            if peak_state and peak_state.state not in ("unknown", "unavailable"):
                try:
                    peak_w = float(peak_state.state)   # always in W per sensor unit
                    max_value = max(v for _, v in parsed)
                    if max_value > 0:
                        ratio = (peak_w / 1000.0) / max_value
                        # ratio ≈ 1.0 → pv_estimate is in kW
                        # ratio ≈ 0.5 → pv_estimate is in kWh per 30-min slot
                        is_power = ratio > 0.75
                        _LOGGER.debug(
                            "Solcast unit detection: peak_w=%.0f W, max(pv_estimate)=%.3f, ratio=%.2f → %s",
                            peak_w, max_value, ratio,
                            "kW (power)" if is_power else "kWh per period (energy)",
                        )
                except (ValueError, TypeError):
                    pass

        rates: list[dict] = []
        for i, (start, value) in enumerate(parsed):
            # Slot duration = gap to next entry; fall back to 0.5 h (Solcast default)
            if i + 1 < len(parsed):
                dur_h = (parsed[i + 1][0] - start).total_seconds() / 3600
                if dur_h <= 0 or dur_h > 2:
                    dur_h = 0.5
            else:
                dur_h = 0.5
            if is_power:
                # value is already in kW (average power over the slot)
                watts = round(value * 1000, 1)
            else:
                # value is kWh per period (legacy Solcast v3.x semantic)
                watts = round(value / dur_h * 1000, 1)
            rates.append({"start": start.isoformat(), "value": watts})
            iso = start.isoformat()
            if iso in p10_by_start:
                p10_val = p10_by_start[iso]
                p10_by_start[iso] = round(
                    p10_val * 1000 if is_power else p10_val / dur_h * 1000, 1)

        if rates:
            _LOGGER.debug(
                "solcast: read %d slots from %s (first=%s, last=%s, is_power=%s)",
                len(rates), entity_id, rates[0]["start"], rates[-1]["start"], is_power,
            )
        return {"rates": rates, "p10": p10_by_start} if rates else {}

    # ------------------------------------------------------------------ #
    # Price source: Energi Data Service Elspotprices                      #
    # ------------------------------------------------------------------ #

    async def _fetch_eds_prices(
        self,
        session: aiohttp.ClientSession,
        price_area: str,
        reference_dt: datetime,
    ) -> dict:
        """Fetch day-ahead prices from Energi Data Service DayAheadPrices.

        Returns a dict in EVCC-compatible format:
            {"rates": [{"start": "<utc-iso>", "value": <dkk_per_kwh>}, ...]}

        The DayAheadPrices dataset has 15-minute resolution (4 slots/hour) and
        every quarter-hour record becomes its own rate — no hourly aggregation.
        The optimizer solves at this native 15-min slot resolution end-to-end
        (slot durations are derived from the gaps in `_forecast_slots`).

        Nord Pool day-ahead prices are published at 13:00 CET for the next
        calendar day.  We fetch today + tomorrow (limit=192 = 4×48h) so the
        full 24-h horizon is populated once tomorrow's prices are available.

        TimeDK values are local Copenhagen time (CET/CEST) without timezone
        info; we convert to UTC using the Europe/Copenhagen zone so that DST
        transitions are handled correctly year-round.
        """
        today_str = reference_dt.astimezone(_CPH_TZ).strftime("%Y-%m-%d")
        url = (
            f"{EDS_ELSPOT_URL}"
            f'?filter={{"PriceArea":"{price_area}"}}'
            f"&sort=TimeDK%20ASC"
            f"&start={today_str}"
            f"&limit=192"
        )
        try:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                resp.raise_for_status()
                # v0.55.1 — size-cap the body (see _fetch_json).
                # v1.10.5 — read the WHOLE body to EOF, not a single bounded
                # read. aiohttp's StreamReader.read(n) returns only what is
                # currently buffered (up to n) — it does NOT wait for n bytes
                # or EOF — so on a multi-segment response (the today+tomorrow
                # day-ahead payload spans several TCP reads) a single read()
                # returned a PARTIAL body and json.loads raised "Unterminated
                # string" — the recurring EDS fetch failure. iter_chunked
                # accumulates the full body while still enforcing the cap.
                _max_bytes = 8_000_000
                if resp.content_length is not None and resp.content_length > _max_bytes:
                    raise ValueError(f"EDS response too large (area {price_area})")
                _buf = bytearray()
                async for _chunk in resp.content.iter_chunked(65536):
                    _buf += _chunk
                    if len(_buf) > _max_bytes:
                        raise ValueError(f"EDS response exceeded size cap (area {price_area})")
                import json as _json  # noqa: PLC0415
                data = _json.loads(_buf) if _buf else {}
        except Exception as err:
            _LOGGER.warning(
                "EDS DayAheadPrices fetch failed (area %s): %s — using cached prices", price_area, err)
            return self._eds_fallback(reference_dt)

        records = data.get("records", [])
        if not records:
            _LOGGER.warning(
                "EDS DayAheadPrices: no records returned for area %s — using cached prices", price_area)
            return self._eds_fallback(reference_dt)

        rates: list[dict] = []
        for rec in records:
            time_dk = rec.get("TimeDK")
            spot_dkk_mwh = rec.get("DayAheadPriceDKK")
            if time_dk is None or spot_dkk_mwh is None:
                continue
            try:
                local_dt = datetime.fromisoformat(time_dk).replace(tzinfo=_CPH_TZ)
                utc_dt = local_dt.astimezone(timezone.utc)
                rates.append({
                    "start": utc_dt.isoformat(),
                    "value": round(float(spot_dkk_mwh) / 1000.0, 6),
                })
            except (ValueError, TypeError) as parse_err:
                _LOGGER.debug("EDS: skipping bad record %s: %s", rec, parse_err)

        _LOGGER.info(
            "EDS DayAheadPrices: area %s — %d records, %d valid rates",
            price_area, len(records), len(rates),
        )
        if rates:
            # v0.59.4 — cache the good rates (set _stored every cycle but DON'T
            # async_save here — EDS is fetched on every fast tick, and the
            # periodic learning-tick save persists it without flash-wear).
            self._cached_eds_rates = rates
            self._last_eds_refresh = reference_dt
            self._stored["eds_rates_cache"] = rates
            self._stored["eds_refresh_iso"] = reference_dt.isoformat()
            return {"rates": rates}
        return self._eds_fallback(reference_dt)

    def _eds_fallback(self, now: datetime) -> dict:
        """Return cached EDS rates whose slots are still current/future (v0.59.4).

        Lets a failed, garbled, or rate-limited fetch — or the window right
        after a restart — keep the plan running on the last known spot prices
        instead of returning nothing. Past slots are dropped so the optimiser
        only sees still-relevant prices; if nothing usable remains, returns {}.
        """
        if not self._cached_eds_rates:
            return {}
        cutoff = now - timedelta(hours=1)
        rates = []
        for r in self._cached_eds_rates:
            try:
                if datetime.fromisoformat(r["start"]) >= cutoff:
                    rates.append(r)
            except (ValueError, TypeError, KeyError):
                continue
        if rates:
            _LOGGER.info("EDS: falling back to %d cached spot rates", len(rates))
        return {"rates": rates} if rates else {}

    # ------------------------------------------------------------------ #
    # Day-ahead DP optimizer                                               #
    # ------------------------------------------------------------------ #

    def _run_optimizer(
        self,
        now: datetime,
        grid_slot_data: list[tuple],
        solar_slot_data: list[tuple],
        solar_accuracy_factor: float,
        current_soc: float,
        capacity_kwh: float,
        floor_soc: float,
        physical_floor_soc: float,
        ev_priority_soc: float,
        max_soc: float,
        efficiency: float,
        charge_rate_kw: float,
        grid_headroom_kw: float,
        house_load_profile: list[float],
        ev_charge_hourly: list[float],
        ev_max_kw: float,
        vat_factor: float,
        tariff_sched: list[float],
        elafgift: float,
        spot_markup: float,
        export_fee: float,
        feed_in_tariff: float,
        min_export_price: float,
        min_spread: float,
        max_export_kw: float,
        ev_session_kw: float = 0.0,
        ev_session_horizon_h: float = 0.0,
        house_load_weekend: list[float] | None = None,
        ev_pv_stop_kw: float = 0.0,
        ev_ignore_session: bool = False,
        house_today_factor: float = 1.0,
        solar_sale_needs_spread: bool = False,
        grid_min_sell: float | None = None,
        grid_sell_floor_soc: float = 0.0,
        grid_gate_until: datetime | None = None,
        floor_schedule: list | None = None,
        buy_running: bool = False,
    ) -> list[dict]:
        """Backward-induction dynamic programming optimizer.

        Solves the 24-h charge/export sequencing problem optimally over all
        future hourly slots.  The state is battery SoC (0–100 %, integer
        steps) and the actions are CHARGE, EXPORT, or IDLE.

        Returns a list of slot dicts — one per future hour — each containing:
            hour    : local hour of day (0–23)
            action  : "CHARGE" | "EXPORT" | "IDLE"
            soc     : expected SoC at the start of that hour (integer %)
            buy     : full buy-side price for that hour (DKK/kWh)
            sell    : sell-side price for that hour (DKK/kWh)

        The optimizer is intentionally conservative on the first run when the
        house-load and EV models are cold (all zeros).  Models warm up within
        a few days of operation, after which the optimizer has accurate per-hour
        demand forecasts to work with.
        """
        if not grid_slot_data or capacity_kwh <= 0 or charge_rate_kw <= 0:
            return []

        # v1.30.3 — energy the plan itself buys from the grid must not be sold
        # below the minimum gain over its cost. The solver cannot tell grid
        # energy from solar in a state, so the plan is followed forward with
        # grid energy leaving the battery first (as the executor counts it),
        # and a sale of grid energy below the gain is removed and the plan
        # solved again.
        blocked: set[str] = set()
        blocked_buys: set[str] = set()
        plan: list[dict] = []
        try:
            for _ in range(6):
                plan = self._dp_solve(
                    now, grid_slot_data, solar_slot_data, solar_accuracy_factor, current_soc,
                    capacity_kwh, floor_soc, physical_floor_soc, ev_priority_soc, max_soc, efficiency,
                    charge_rate_kw, grid_headroom_kw, house_load_profile, ev_charge_hourly, ev_max_kw,
                    vat_factor, tariff_sched, elafgift, spot_markup,
                    export_fee, feed_in_tariff, min_export_price, min_spread, max_export_kw,
                    ev_session_kw, ev_session_horizon_h,
                    house_load_weekend=house_load_weekend,
                    ev_pv_stop_kw=ev_pv_stop_kw,
                    ev_ignore_session=ev_ignore_session,
                    house_today_factor=house_today_factor,
                    solar_sale_needs_spread=solar_sale_needs_spread,
                    grid_min_sell=grid_min_sell,
                    grid_sell_floor_soc=grid_sell_floor_soc,
                    grid_gate_until=grid_gate_until,
                    floor_schedule=floor_schedule,
                    blocked_exports=frozenset(blocked),
                    blocked_charges=frozenset(blocked_buys),
                    buy_running=buy_running,
                )
                se = efficiency ** 0.5 if efficiency > 0 else 1.0
                # v1.31.2 — a buy above the house reserve that feeds a sale
                # must earn the minimum gain on its own. Such a buy is removed
                # and the sale kept; averaged with earlier cheap energy, a
                # 4.14 top-up before a 4.31 sale passed the sale check below.
                bad_buys = _sale_buys_below_gain(
                    plan, capacity_kwh, se, min_spread, full_soc=max_soc)
                if bad_buys - blocked_buys:
                    blocked_buys.update(bad_buys)
                    continue
                bad = _grid_sales_below_gain(
                    plan, capacity_kwh, se, min_spread,
                    max(0.0, (current_soc - grid_sell_floor_soc) / 100.0 * capacity_kwh)
                    if grid_min_sell is not None else 0.0,
                    (grid_min_sell - min_spread) * se if grid_min_sell is not None else 0.0,
                    full_soc=max_soc,
                )
                if not bad:
                    return plan
                # Block the flagged sale and every later slot that pays less
                # than that energy needs, so the plan cannot move the same
                # grid energy to the next slot at the same price.
                for i, slot in enumerate(plan):
                    if slot["iso"] in bad:
                        need = bad[slot["iso"]]
                        blocked.update(
                            later["iso"] for later in plan[i:] if later["sell"] < need)
            _LOGGER.warning(
                "Optimizer: planned sales of grid energy below the minimum gain "
                "remain after re-solving; the executor still blocks them")
            return plan
        except Exception as err:
            _LOGGER.warning("Optimizer failed — returning empty plan: %s", err)
            return []

    def _dp_solve(
        self,
        now: datetime,
        grid_slot_data: list[tuple],
        solar_slot_data: list[tuple],
        solar_accuracy_factor: float,
        current_soc: float,
        capacity_kwh: float,
        floor_soc: float,
        physical_floor_soc: float,
        ev_priority_soc: float,
        max_soc: float,
        efficiency: float,
        charge_rate_kw: float,
        grid_headroom_kw: float,
        house_load_profile: list[float],
        ev_charge_hourly: list[float],
        ev_max_kw: float,
        vat_factor: float,
        tariff_sched: list[float],
        elafgift: float,
        spot_markup: float,
        export_fee: float,
        feed_in_tariff: float,
        min_export_price: float,
        min_spread: float,
        max_export_kw: float,
        ev_session_kw: float = 0.0,
        ev_session_horizon_h: float = 0.0,
        house_load_weekend: list[float] | None = None,
        ev_pv_stop_kw: float = 0.0,
        ev_ignore_session: bool = False,
        house_today_factor: float = 1.0,
        solar_sale_needs_spread: bool = False,
        grid_min_sell: float | None = None,
        grid_sell_floor_soc: float = 0.0,
        grid_gate_until: datetime | None = None,
        floor_schedule: list | None = None,
        blocked_exports: frozenset = frozenset(),
        blocked_charges: frozenset = frozenset(),
        buy_running: bool = False,
    ) -> list[dict]:
        """Core DP computation at native 15-min resolution.

        Key model features (v0.22.0):
        - Solves at slot granularity (typically 15 min) rather than averaging to
          hourly. Captures short-duration price spikes that hourly averaging hides.
        - Horizon extends up to 48 h when tomorrow's day-ahead prices are
          available (published at 13:00 CET).
        - Terminal value at end of horizon = (remaining usable kWh) × (mean sell
          price across the planning window). Prevents the trivial-discharge bug
          at hour N-1 where V was previously zero.
        - `spread_ok` uses the cheapest buy *after* the candidate export slot,
          not the global cheapest — OR a genuine solar-funded refill later in
          the horizon (v0.75.13), so a real export opportunity isn't vetoed
          on a day with free solar coming but no cheap grid price. Stops the
          model from approving late-day exports that have no viable recharge
          ahead, grid- or solar-funded.
        - Battery degradation cost (DKK/kWh cycled) is subtracted from both
          CHARGE and EXPORT rewards so the optimizer prices in finite cycle life.
        """
        # ── Build per-slot data ───────────────────────────────────────────
        # Each slot keeps its native duration (typically 0.25 h for 15-min
        # day-ahead prices). Solar is mapped to slot by start timestamp.
        #
        # Per-slot accuracy correction: the optimizer now applies a HOUR-OF-DAY
        # specific factor learned from observation, falling back to the global
        # factor for hours that haven't warmed up yet. This captures the
        # orientation effect (east panels over-forecast in afternoon, west
        # panels in morning, etc.) without any user input about panel layout.
        global_acc = max(0.0, float(solar_accuracy_factor))
        # v0.44.0 — S1: the per-hour solar factor is the `confidence` percentile
        # of the observed forecast/actual ratio, not just the median. At the
        # default confidence of 50 this IS the median (numerically identical to
        # the prior behaviour), so the default is a no-op. Lowering it makes the
        # planner assume more conservative solar. Cold hours fall back to the
        # global rolling factor, exactly as before.
        confidence = float(self._stored.get(
            "solar_confidence_pct", DEFAULT_SOLAR_CONFIDENCE_PCT,
        ))
        hourly_acc: list[float] = []
        for h in range(24):
            pct = self.get_solar_hour_percentile(h, confidence)
            hourly_acc.append(global_acc if pct is None else pct)

        def _slot_factor(slot_start_dt):
            try:
                h = slot_start_dt.astimezone().hour
            except Exception:
                return global_acc
            base = max(0.0, float(hourly_acc[h] if 0 <= h < 24 else global_acc))
            # v0.28.6: layer the short-term residual on top of the long-term
            # per-hour factor for slots within the decay window.
            try:
                hours_ahead = max(0.0, (slot_start_dt - now).total_seconds() / 3600.0)
                st = self.get_short_term_solar_factor(hours_ahead)
                return base * st
            except Exception:  # noqa: BLE001
                return base


        while len(ev_charge_hourly) < 24:
            ev_charge_hourly.append(0.0)
        while len(house_load_profile) < 24:
            house_load_profile.append(0.5)
        while len(tariff_sched) < 24:
            tariff_sched.append(0.0)
        # v0.46.0 — L1: weekend profile (falls back to the weekday profile when
        # not supplied / not yet warmed up). Per-slot selection happens below.
        house_load_weekend = list(house_load_weekend) if house_load_weekend else list(house_load_profile)
        while len(house_load_weekend) < 24:
            house_load_weekend.append(0.5)

        # Efficiency split: assume symmetric charge/discharge. Defined here
        # because the per-slot idle dynamics below need it too.
        charge_eff = efficiency ** 0.5
        discharge_eff = efficiency ** 0.5

        # v1.22.0 — user margin on the learned house load (1.0 = as learned).
        house_factor = max(1.0, float(self._stored.get(
            "planner_house_load_factor", DEFAULT_PLANNER_HOUSE_LOAD_FACTOR)))

        slot_data: list[dict] = []
        for slot_start, dur_h, h, m, spot in grid_slot_data:
            # v0.29.0: buy price routes through _compute_buy_price so the DP
            # optimiser sees the same Strømligning-aware values as the rest
            # of the integration.
            buy_h = self._compute_buy_price(
                spot=spot,
                hour=h,
                slot_start_dt=slot_start,
                spot_markup=spot_markup,
                tariff_this_hour_dso=tariff_sched[h],
                elafgift=elafgift,
                vat_factor=vat_factor,
            )
            sell_h = max(0.0, spot - export_fee - feed_in_tariff)
            solar_kw = _covering_value(solar_slot_data, slot_start, 0.0) * _slot_factor(slot_start)
            # v0.46.0 — L1: pick the weekday or weekend load curve by the slot's
            # own date, so a 48 h horizon that spans into the weekend uses the
            # right shape per slot.
            try:
                slot_is_weekend = slot_start.astimezone().weekday() >= 5
            except Exception:  # noqa: BLE001
                slot_is_weekend = False
            house_kw = (house_load_weekend if slot_is_weekend else house_load_profile)[h] * house_factor
            # v1.23.0 — same-day correction applies to the rest of today only.
            try:
                if slot_start.astimezone().date() == now.astimezone().date():
                    house_kw *= house_today_factor
            except Exception:  # noqa: BLE001
                pass
            ev_prob = ev_charge_hourly[h]
            ev_kw = ev_prob * ev_max_kw
            # v0.45.0 — E1: within the live-session horizon, use the certain
            # session demand instead of the hour-of-day expectation, and block
            # battery grid-charging so it doesn't stack against the car's draw.
            hours_ahead = max(0.0, (slot_start - now).total_seconds() / 3600.0)
            ev_session_active = (
                ev_session_kw > 0.0 and hours_ahead <= ev_session_horizon_h
            )
            if ev_session_active:
                ev_kw = max(ev_kw, ev_session_kw)
            # v1.22.2 — no car draw is planned during a PV+battery session
            # (see `ev_pv_battery_session`); the session horizon still bounds it.
            if ev_ignore_session and hours_ahead <= ev_session_horizon_h:
                ev_kw = 0.0

            # Idle dynamics: solar → house → EV → battery, then any deficit from battery
            solar_to_house = min(solar_kw, house_kw)
            house_from_battery = max(0.0, house_kw - solar_kw)
            solar_remaining = solar_kw - solar_to_house
            # v1.15.2 — solar is allocated TWO ways, because the EV controller
            # changes who gets it depending on SoC. Below the battery-first
            # threshold it returns 0 A and the car gets nothing; above it the
            # car takes the surplus first. Which applies depends on the SoC
            # state, which is not known here — so both are computed and the
            # backward induction picks per state below.
            # v1.21.1 — a PV-mode car stops when the surplus falls below its
            # minimum charging power, and the rest of the sun reaches the
            # battery. A forced session draws regardless of the surplus.
            if ev_session_active or solar_remaining >= ev_pv_stop_kw:
                solar_to_ev = min(solar_remaining, ev_kw)
            else:
                solar_to_ev = 0.0
            solar_to_battery = max(0.0, solar_remaining - solar_to_ev)
            # SoC drift over the slot duration (% of capacity)
            # v1.15.0 — neither leg is lossless, and the idle drift used to treat
            # both as if they were. Storing surplus solar banks only charge_eff of
            # it; covering the house deficit costs the battery MORE than the house
            # receives (divide by discharge_eff). The CHARGE and EXPORT branches
            # already price both losses, so the idle path was the one place the
            # model got energy for free — drift ran optimistic in both directions,
            # understating overnight drain and overstating the solar refill.
            def _drift(to_battery: float) -> float:
                return (
                    to_battery * charge_eff - house_from_battery / discharge_eff
                ) * dur_h / capacity_kwh * 100.0

            idle_delta_pct = _drift(solar_to_battery)
            # Below the battery-first threshold the EV controller commands 0 A,
            # so the whole surplus reaches the battery. Modelling the car as
            # taking its share there made the planner believe the battery could
            # not fill from sun, and buy grid power to finish the job the sun
            # was about to do for free.
            idle_delta_batt_first_pct = _drift(solar_remaining)

            slot_data.append({
                "slot_start": slot_start,
                "h": h,
                "m": m,
                "dur_h": dur_h,
                "buy": round(buy_h, 4),
                "sell": round(sell_h, 4),
                "idle_delta_pct": idle_delta_pct,
                "idle_delta_batt_first_pct": idle_delta_batt_first_pct,
                # v0.75.13 — the expected/certain EV draw for this slot,
                # kept instead of collapsing straight to a binary "blocked"
                # flag; see the CHARGE branch below for how it's used.
                "ev_kw": ev_kw,
                "solar_kw": solar_kw,
            })

        N = len(slot_data)
        if N == 0:
            return []

        # ── Best buy AFTER each slot (for spread_ok check) ─────────────────
        # An EXPORT decision at slot t is only viable if there exists a cheaper
        # buy slot AFTER t — otherwise the round-trip is guaranteed to lose money.
        best_buy_after: list[float] = [float("inf")] * N
        running_min = float("inf")
        for t in range(N - 1, -1, -1):
            if t < N - 1:
                running_min = min(running_min, slot_data[t + 1]["buy"])
            best_buy_after[t] = running_min

        # ── Solar-funded refill available AFTER each slot ──────────────────
        # v0.75.13 — the check above only recognises a GRID-funded refill.
        # The value function's own idle-dynamics accounting (idle_delta_pct
        # below) already knows solar can refill the battery for free — this
        # pre-filter couldn't see that, so it could veto a genuinely
        # profitable export on a day with real solar and a thin grid spread
        # (exactly a "prices too flat for arbitrage" day) purely because no
        # cheap grid buy existed later, even though free solar did. Cumulative
        # sum (not running min, since solar refill accumulates across several
        # slots rather than coming from one best slot) of the positive
        # idle_delta_pct — genuine solar surplus over house load — for every
        # slot strictly after t. Gated at MIN_EXPORTABLE_KWH, the same
        # "worth bothering with" threshold already used elsewhere for export
        # decisions, so a negligible solar dribble doesn't unlock the gate.
        solar_kwh_after: list[float] = [0.0] * N
        running_solar_kwh = 0.0
        for t in range(N - 1, -1, -1):
            if t < N - 1:
                next_idle_pct = slot_data[t + 1]["idle_delta_pct"]
                if next_idle_pct > 0:
                    running_solar_kwh += next_idle_pct / 100.0 * capacity_kwh
            solar_kwh_after[t] = running_solar_kwh

        # ── Does the sun fill the battery before sunset? ───────────────────
        # v1.21.1 — `sun_fills_from[t][s]` is True when, starting at SoC s in
        # daylight slot t, the idle dynamics alone reach max SoC before the
        # sun sets. It follows the same split the EV controller applies:
        # battery first below the battery-first threshold, the car first above
        # it until the surplus drops below the car's minimum power, then the
        # battery again. The CHARGE branch uses it to refuse a grid buy the
        # sun makes redundant. Without it the planner bought grid power at
        # midday with several kWh of surplus still forecast, and the Force
        # Charge then took that surplus from the car. Night slots are False,
        # so overnight and evening buys are decided on price as before.
        soc_max_i = int(min(100, round(max_soc)))
        prio_i = int(max(0, min(100, round(ev_priority_soc))))
        sun_fills_from: list[list[bool]] = [[False] * 101 for _ in range(N)]
        for t in range(N):
            if slot_data[t]["solar_kw"] <= 0.0:
                continue
            for s0 in range(101):
                x = float(s0)
                u = t
                while u < N and slot_data[u]["solar_kw"] > 0.0:
                    x += (slot_data[u]["idle_delta_batt_first_pct"] if x < prio_i
                          else slot_data[u]["idle_delta_pct"])
                    if x >= soc_max_i:
                        sun_fills_from[t][s0] = True
                        break
                    x = max(0.0, x)
                    u += 1

        # ── Terminal value: worth of SoC remaining at the horizon end ──
        # v0.63.0 — value retained SoC at the AVOIDED-BUY price, not the sell
        # price. A kWh kept past the horizon is worth what it replaces: the
        # buy price the house would otherwise pay (buy > sell by the full retail
        # spread). The old mean-SELL proxy under-valued it, so the optimiser
        # dumped the final SoC at the horizon edge — an over-discharge bias that
        # the dynamic floor then had to fight. Avoided-buy is the economically
        # correct value ("never sell a kWh for less than it costs to replace");
        # peaks still exceed it so real arbitrage is unaffected, and spread_ok
        # still governs mid-horizon trades. Floored at mean sell (selling is
        # always an option) for robustness against degenerate price data.
        sell_vals = [s["sell"] for s in slot_data if s["sell"] > 0]
        buy_vals = [s["buy"] for s in slot_data if s["buy"] > 0]
        mean_sell = statistics.mean(sell_vals) if sell_vals else 0.0
        mean_buy = statistics.mean(buy_vals) if buy_vals else 0.0
        expected_terminal_value = max(mean_buy, mean_sell)
        if expected_terminal_value <= 0.0:
            expected_terminal_value = DEFAULT_TERMINAL_VALUE_FALLBACK

        # Effective export rate: use user cap if set, else same as charge rate
        export_rate_kw = max_export_kw if max_export_kw > 0 else charge_rate_kw

        # Battery degradation cost per kWh cycled (read once from storage)
        degradation_cost = float(self._stored.get(
            "battery_degradation_cost", DEFAULT_BATTERY_DEGRADATION_COST,
        ))

        SOC_STATES = 101  # SoC 0–100 %

        # Floor/max as integers.
        # v1.15.0 — two DISTINCT floors. `soc_floor` is the EXPORT reserve: it
        # gates selling only. `phys_floor` is where the battery actually stops
        # delivering, so it bounds the SoC state space and the value of retained
        # charge. Passing the export floor for both (the pre-v1.15.0 behaviour)
        # made the model unable to represent the battery below the reserve: any
        # projection that dipped under it was clamped back up and the shortfall
        # booked as a grid import at that slot's price, so the planner never saw
        # the overnight drain coming and CHARGE was strictly dominated by IDLE
        # (both land on the same clamped state, leaving only the charge's own
        # efficiency + degradation cost). Never above the export floor.
        soc_floor = int(max(0, round(floor_soc)))
        phys_floor = int(max(0, min(round(physical_floor_soc), soc_floor)))

        # v1.30.3 — the export floor at a slot: the night floor falls as the
        # night is used up (`floor_schedule`, never above today's floor); the
        # current floor applies outside the schedule.
        def _floor_at(slot_start) -> int:
            if not floor_schedule:
                return soc_floor
            if slot_start < floor_schedule[0][0] or slot_start >= floor_schedule[-1][1]:
                return soc_floor
            value = soc_floor
            for st, _en, f in floor_schedule:
                if st > slot_start:
                    break
                value = f
            return int(max(phys_floor, min(soc_floor, value)))
        # 0 disables the battery-first rule (any EV mode but PV, or a
        # session already charging), so `s < ev_priority_soc` never fires.
        ev_priority_soc = int(max(0, min(100, round(ev_priority_soc))))
        soc_max = int(min(100, round(max_soc)))

        # ── Backward induction ────────────────────────────────────────────
        # Initialize V at the horizon edge with the terminal value.
        # V_terminal[s] = (usable kWh at SoC s) × discharge_eff × expected_terminal_value
        V: list[float] = []
        for s in range(SOC_STATES):
            remaining_kwh = max(0.0, (s - phys_floor) / 100.0 * capacity_kwh)
            V.append(remaining_kwh * discharge_eff * expected_terminal_value)

        policy: list[list[str]] = [["I"] * SOC_STATES for _ in range(N)]

        # v1.22.0 — value at a fractional SoC, interpolated between the two
        # whole-percent states. Rounding the landing SoC to the nearest state
        # turned any drift between 0.5 % and 1.5 % per slot into exactly 1 %:
        # on a typical home battery a wide range of house loads became
        # 4 %/h, so the plan understated the evening drain by about a third.
        def _v_at(values: list[float], x: float) -> float:
            x = max(0.0, min(100.0, x))
            lo = int(x)
            if lo >= 100:
                return values[100]
            w = x - lo
            return values[lo] * (1.0 - w) + values[lo + 1] * w

        for t in range(N - 1, -1, -1):
            sd = slot_data[t]
            buy_h = sd["buy"]
            sell_h = sd["sell"]
            idle_delta_ev_first = sd["idle_delta_pct"]
            idle_delta_batt_first = sd["idle_delta_batt_first_pct"]
            ev_kw = sd["ev_kw"]
            dur_h = sd["dur_h"]

            # v0.75.13 — the battery's allowed charge rate for this slot is
            # reduced by the EV's expected draw, rather than the CHARGE
            # action being entirely unavailable above a hard EV-probability
            # threshold. charge_rate_kw is the grid-headroom-capped rate for
            # a SINGLE draw; sharing that same headroom with a simultaneous
            # EV draw means subtracting the EV's share from it. At ev_kw=0
            # this is unchanged from before; at high EV probability/certainty
            # it converges to the old fully-blocked behaviour when
            # charge_rate_kw itself is smaller than the EV's draw, but
            # recovers the real spare headroom in between instead of
            # discarding it at a single 0.7 cliff. The DP's plan is
            # inherently a forecast either way — the actual command at
            # execution time is still re-capped to LIVE headroom every cycle
            # by _maintain_charge_power, so an imprecise planning-time
            # estimate here can't cause a real overcurrent, only a
            # suboptimal plan that gets corrected when the slot arrives.
            # v1.15.3 — the car and the battery are limited by different things.
            # The battery is capped on the inverter side (charge_rate_kw); the
            # car draws from the grid and shares the NET IMPORT LIMIT
            # (grid_headroom_kw, which excludes the car's live draw). Subtracting
            # the car from the battery's own rate was wrong whenever that rate
            # was the smaller term: a 10.5 kW car against a 9.74 kW battery rate
            # left zero, although the grid still had 6 kW spare. The car now
            # comes off the grid headroom, and the battery gets whichever limit
            # binds first.
            effective_charge_rate_kw = max(
                0.0, min(charge_rate_kw, grid_headroom_kw - ev_kw))

            # Per-slot SoC step sizes (% of capacity) — duration matters at 15-min granularity
            charge_delta_slot = effective_charge_rate_kw * charge_eff * dur_h / capacity_kwh * 100.0
            export_delta_slot = export_rate_kw * dur_h / capacity_kwh * 100.0
            charge_kwh_slot = effective_charge_rate_kw * dur_h

            # Forward-only spread check: cheapest buy AFTER this slot
            #
            # v0.75.11 — recharge_cost_after now matches the CHARGE branch's
            # own economics (below): the true cost per usable kWh added by
            # grid-charging is buy_price / charge_eff, not buy_price divided
            # by the full round-trip `efficiency`. The CHARGE branch pays
            # buy_h on the raw grid kWh drawn but only banks charge_eff of it
            # as usable capacity — so /efficiency (charge_eff × discharge_eff,
            # the smaller number) overstated the real refill cost and made
            # this pre-filter gate stricter than the value function it's
            # gating ever actually prices the refill at. Since spread_ok only
            # decides whether EXPORT is offered as an option at a given state
            # — the real profit math (val_ex/val_ch below) is unaffected
            # either way — the old, too-pessimistic version could only ever
            # cause a missed opportunity, never a bad trade; this just lets
            # the optimiser recognise a few more of them.
            buy_after = best_buy_after[t]
            recharge_cost_after = (
                buy_after / charge_eff if charge_eff > 0 else buy_after
            )
            grid_spread_ok = (
                buy_after != float("inf")
                and sell_h - recharge_cost_after >= min_spread
            )
            # v0.75.13 — a solar-funded refill doesn't need a cheap grid buy to
            # exist the way grid_spread_ok does; later solar surplus refills the
            # battery for ~free. v1.10.7 — but "free refill" is not "free trade":
            # selling the battery now and letting solar top it back up still
            # spends a wear cycle to capture sell_h, so the SELL PRICE itself must
            # clear min_spread (refill cost ≈ 0, so sell_h *is* the spread).
            # Previously this bypassed min_spread entirely, which let a high user
            # min_spread be sidestepped by any day with later solar surplus — and,
            # when the DP planned a cheap grid top-up to do the refilling, dressed
            # a sub-threshold grid cycle up as a "solar" one. Requiring
            # sell_h >= min_spread makes the user's threshold bind on solar-funded
            # exports too; a normal (low) min_spread still admits them as before.
            # v1.24.0 — reversed by user decision: energy the sun will replace
            # is excess solar, and sells at any price above min_export_price
            # (checked with the EXPORT branch below); the value function prices
            # the wear. That holds only while the export floor keeps the whole
            # night's need; see solar_sale_needs_spread.
            # When grid buys were counted against the night reserve
            # (`solar_sale_needs_spread`), energy above the floor is refilled
            # from the grid, not the sun, and the sale needs min_spread.
            # v1.30.1 — measured as a gain over the grid buy-back
            # (grid_spread_ok), not as the sell price: comparing the sell price
            # with min_spread sold at 1.6 to buy back at 1.9 with 1.5 set.
            solar_refill_ok = (
                solar_kwh_after[t] >= MIN_EXPORTABLE_KWH
                and not solar_sale_needs_spread
            )
            spread_ok = grid_spread_ok or solar_refill_ok
            slot_floor = _floor_at(sd["slot_start"])
            slot_iso = (sd["slot_start"].isoformat()
                        if hasattr(sd["slot_start"], "isoformat") else str(sd["slot_start"]))
            # v1.30.2 — grid-bought energy still in the battery sells only at
            # the minimum gain over its cost. It is taken as the first energy
            # out, so states above `grid_sell_floor_soc` still hold it; the
            # gate ends at the next solar refill, by when the house has used it.
            grid_gate = (
                grid_min_sell is not None and sell_h < grid_min_sell
                and (grid_gate_until is None or sd["slot_start"] < grid_gate_until)
            )

            new_V: list[float] = [0.0] * SOC_STATES

            for s in range(SOC_STATES):
                # v1.15.2 — pick the solar split that the EV controller will
                # actually apply at this SoC. Below the battery-first threshold
                # the car is held at 0 A, so the battery receives the whole
                # surplus. `ev_priority_soc` is 0 when the rule does not apply
                # (any EV mode but PV, or a session already running), which
                # makes this branch never fire and preserves prior behaviour.
                idle_delta = (
                    idle_delta_batt_first if s < ev_priority_soc
                    else idle_delta_ev_first
                )
                # ── IDLE ──────────────────────────────────────────────────
                # Three regimes depending on where idle dynamics land SoC:
                #   below floor  → house deficit imported from grid at buy_h
                #   above max    → solar surplus exported to grid at sell_h
                #   in range     → SoC drifts within bounds; no extra grid flow
                unclamped = s + idle_delta
                # v1.24.4 — SoC steps are battery-side kWh. A deficit the house
                # imports is that × discharge_eff at the meter; solar spilled
                # past full is that / charge_eff.
                if unclamped < phys_floor:
                    deficit_pct = phys_floor - unclamped
                    deficit_kwh = deficit_pct / 100.0 * capacity_kwh * discharge_eff
                    grid_import_cost = deficit_kwh * buy_h
                    s_idle = phys_floor
                    val_idle = V[s_idle] - grid_import_cost
                elif unclamped > soc_max:
                    overflow_pct = unclamped - soc_max
                    overflow_kwh = overflow_pct / 100.0 * capacity_kwh / charge_eff
                    # Solar surplus exported — no degradation cost since the
                    # battery is not cycled (surplus bypasses storage).
                    solar_export_revenue = overflow_kwh * sell_h
                    s_idle = soc_max
                    val_idle = V[s_idle] + solar_export_revenue
                else:
                    val_idle = _v_at(V, unclamped)
                best_val = val_idle
                best_act = "I"

                # ── CHARGE ────────────────────────────────────────────────
                # Cost = (buy_price + degradation) × kWh charged from grid.
                # Same floor/max-aware accounting for residual idle dynamics.
                # v0.75.13 — gated on effective_charge_rate_kw (already
                # reduced by the EV's expected draw above) clearing the same
                # "not worth a token charge" minimum used elsewhere, instead
                # of the old hard ev_blocked cliff.
                # v1.21.1 — no grid buy while the sun left before sunset will fill
                # the room anyway, unless the grid pays to import.
                sun_fills = sun_fills_from[t][s] and buy_h >= 0.0
                # v1.31.2 — no buy is planned with less room than the executor
                # needs to start one (MIN_GRID_CHARGE_KWH), as for sales since
                # v1.24.0: the plan topped the battery up from 96-99 %, which
                # the executor could only carry out as 1 % bursts. A buy that
                # is already running may finish in the current slot.
                if (s < soc_max
                        and ((soc_max - s) / 100.0 * capacity_kwh >= MIN_GRID_CHARGE_KWH
                             or (buy_running and t == 0))
                        and effective_charge_rate_kw >= GRID_MIN_CHARGE_KW
                        and not sun_fills and slot_iso not in blocked_charges):
                    # v1.24.4 — Force Charge stops at max SoC, so only the room
                    # left after the slot's own solar is bought. Paying for the
                    # whole slot and selling the overshoot back made a last
                    # top-up before the peak look like a loss.
                    ch_pct = min(charge_delta_slot, max(0.0, soc_max - (s + idle_delta)))
                    unclamped_ch = s + ch_pct + idle_delta
                    val_ch = -(ch_pct / charge_delta_slot * charge_kwh_slot
                               if charge_delta_slot > 0 else 0.0) * (buy_h + degradation_cost)
                    if unclamped_ch < phys_floor:
                        deficit_pct = phys_floor - unclamped_ch
                        deficit_kwh = deficit_pct / 100.0 * capacity_kwh * discharge_eff
                        val_ch -= deficit_kwh * buy_h
                        s_ch = phys_floor
                    elif unclamped_ch > soc_max:
                        overflow_pct = unclamped_ch - soc_max
                        overflow_kwh = overflow_pct / 100.0 * capacity_kwh / charge_eff
                        val_ch += overflow_kwh * sell_h
                        s_ch = soc_max
                    else:
                        s_ch = None
                    val_ch += V[s_ch] if s_ch is not None else _v_at(V, unclamped_ch)
                    if val_ch > best_val:
                        best_val = val_ch
                        best_act = "C"

                # ── EXPORT ────────────────────────────────────────────────
                # Revenue = (kWh out × discharge_eff × sell) − (kWh out × degradation)
                # Floor/max-aware accounting for residual idle dynamics.
                # v1.24.0 — only when at least MIN_EXPORTABLE_KWH is above the
                # floor, the amount the executor needs to start a sale; smaller
                # planned sales never ran and only showed up in the plan.
                if ((s - slot_floor) / 100.0 * capacity_kwh * efficiency >= MIN_EXPORTABLE_KWH
                        and sell_h > min_export_price and spread_ok
                        # v1.30.3 — the minimum gain is a hard floor on the
                        # sell price of battery energy (see the executor).
                        and sell_h >= min_spread
                        and slot_iso not in blocked_exports
                        and not (grid_gate and s > grid_sell_floor_soc + 0.5)):
                    avail_pct = s - slot_floor
                    actual_exp_pct = min(export_delta_slot, avail_pct)
                    actual_exp_kwh = actual_exp_pct / 100.0 * capacity_kwh
                    val_ex = actual_exp_kwh * (discharge_eff * sell_h - degradation_cost)
                    unclamped_ex = s - actual_exp_pct + idle_delta
                    if unclamped_ex < phys_floor:
                        deficit_pct = phys_floor - unclamped_ex
                        deficit_kwh = deficit_pct / 100.0 * capacity_kwh * discharge_eff
                        val_ex -= deficit_kwh * buy_h
                        s_ex = phys_floor
                    elif unclamped_ex > soc_max:
                        overflow_pct = unclamped_ex - soc_max
                        overflow_kwh = overflow_pct / 100.0 * capacity_kwh / charge_eff
                        val_ex += overflow_kwh * sell_h
                        s_ex = soc_max
                    else:
                        s_ex = None
                    val_ex += V[s_ex] if s_ex is not None else _v_at(V, unclamped_ex)
                    if val_ex > best_val:
                        best_val = val_ex
                        best_act = "E"

                new_V[s] = best_val
                policy[t][s] = best_act

            V = new_V

        # ── Forward pass: generate the plan from current SoC ─────────────
        _ACTION_NAMES = {"I": "IDLE", "C": "CHARGE", "E": "EXPORT"}
        soc_f = max(0.0, min(100.0, float(current_soc)))
        plan: list[dict] = []

        for t in range(N):
            sd = slot_data[t]
            dur_h = sd["dur_h"]
            soc_s = max(0, min(100, int(soc_f + 0.5)))
            act_code = policy[t][soc_s]
            action = _ACTION_NAMES[act_code]

            plan.append({
                "hour": sd["h"],
                "minute": sd["m"],
                "action": action,
                "soc": soc_s,
                "buy": sd["buy"],
                "sell": sd["sell"],
                "iso": sd["slot_start"].isoformat() if hasattr(sd["slot_start"], "isoformat") else str(sd["slot_start"]),
                # v1.31.2 — the export floor at the slot (house reserve).
                "floor": _floor_at(sd["slot_start"]),
            })

            # v1.24.4 — the same EV-reduced rate the backward pass planned with.
            effective_charge_rate_kw = max(
                0.0, min(charge_rate_kw, grid_headroom_kw - sd["ev_kw"]))
            charge_delta_slot = effective_charge_rate_kw * charge_eff * dur_h / capacity_kwh * 100.0
            export_delta_slot = export_rate_kw * dur_h / capacity_kwh * 100.0
            # Same SoC-dependent solar split as the backward induction above.
            idle_delta = (
                sd["idle_delta_batt_first_pct"] if soc_f < ev_priority_soc
                else sd["idle_delta_pct"]
            )

            # The SoC path is physics, so it clamps at phys_floor; only the
            # exportable AMOUNT is measured against the export reserve.
            if act_code == "C":
                soc_f = soc_f + charge_delta_slot + idle_delta
            elif act_code == "E":
                avail_pct = max(0.0, soc_f - _floor_at(sd["slot_start"]))
                actual_exp_pct = min(export_delta_slot, avail_pct)
                soc_f = soc_f - actual_exp_pct + idle_delta
            else:
                soc_f = soc_f + idle_delta
            soc_f = max(float(phys_floor), min(float(soc_max), soc_f))

        n_charge = sum(1 for s in plan if s["action"] == "CHARGE")
        n_export = sum(1 for s in plan if s["action"] == "EXPORT")
        horizon_hours = sum(s["dur_h"] for s in slot_data)
        _LOGGER.debug(
            "Optimizer: %d charge slots, %d export slots over %d slots (%.1f h horizon) "
            "(SoC %d%%→%d%%, terminal_value=%.3f, degradation=%.3f)",
            n_charge, n_export, N, horizon_hours,
            int(current_soc + 0.5), soc_s,
            expected_terminal_value, degradation_cost,
        )
        return plan

    # ------------------------------------------------------------------ #
    # Helpers                                                               #
    # ------------------------------------------------------------------ #

    def _get_float_state(self, entity_id: str, default: float | None = None) -> float | None:
        state = self.hass.states.get(entity_id)
        if state is None or state.state in ("unknown", "unavailable"):
            return default
        try:
            return float(state.state)
        except ValueError:
            return default

    @staticmethod
    async def _fetch_json(session: aiohttp.ClientSession, url: str) -> dict:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            resp.raise_for_status()
            # v0.55.1 — cap the body so a hostile/runaway endpoint can't exhaust
            # memory. Real price/EVCC payloads are well under 8 MB.
            # v1.10.5 — read the WHOLE body to EOF via iter_chunked, not a single
            # resp.content.read(n): read(n) returns only the currently-buffered
            # bytes (up to n), so a multi-segment response was parsed partially
            # → intermittent json.loads "Unterminated string" failures. Chunked
            # accumulation keeps the memory cap while reading to EOF.
            max_bytes = 8_000_000
            if resp.content_length is not None and resp.content_length > max_bytes:
                raise ValueError(f"Response too large ({resp.content_length} B) from {url}")
            buf = bytearray()
            async for chunk in resp.content.iter_chunked(65536):
                buf += chunk
                if len(buf) > max_bytes:
                    raise ValueError(f"Response exceeded {max_bytes} B from {url}")
            import json as _json  # noqa: PLC0415
            return _json.loads(buf) if buf else {}

    @staticmethod
    def _make_result(mode: str = MODE_NORMAL, reason: str = "", **kwargs: Any) -> dict[str, Any]:
        return {"mode": mode, "reason": reason, **kwargs}

    async def async_restore_normal(self) -> None:
        """Force-restore normal operation (called on unload or disable)."""
        # v1.19.2 — release any manual hold first, or the next tick would
        # re-apply the very mode this call is cancelling.
        self._manual_mode = None
        if self._current_mode != MODE_NORMAL:
            # v0.75.8 — close any open export/charge action-log session before
            # the mode is overwritten below. This is the only other place
            # self._current_mode changes outside the per-tick decision loop's
            # own transition-detection (coordinator.py ~2298), and it was the
            # one path that bypassed _close_action_session entirely — leaving
            # revenue tracking open forever for a session ended by disabling
            # Solar AI (switch off, the restore_normal service, or unload)
            # rather than by the decision loop picking a new mode itself.
            if self._current_mode in (MODE_EXPORTING, MODE_GRID_CHARGING):
                battery_soc = self._get_float_state(
                    self.config.get(CONF_BATTERY_SOC_ENTITY, FOXESS_BATTERY_SOC), 0)
                capacity_kwh = float(self._stored.get(
                    "battery_capacity", self.config.get("battery_capacity", DEFAULT_BATTERY_CAPACITY)))
                await self._close_action_session(datetime.now(timezone.utc), battery_soc, capacity_kwh)
            await self._transition_to(MODE_NORMAL)
            self._current_mode = MODE_NORMAL
        # v0.60.2 — restoring the inverter mode is not a full restore if the EV
        # controller left the house battery locked (max_discharge_current = 0,
        # set during FULL-mode charging so the car isn't fed by the battery).
        # Without this, the restore_normal service would strand the lock and the
        # battery could not discharge. The unload path already unlocks before
        # calling this (so the guard skips there); this covers the service path.
        if self._ev_battery_locked:
            try:
                await self._set_battery_lock(False)
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning(
                    "Battery unlock during restore_normal failed: %s", err)
        # v0.65.0 — likewise restore the on-grid Min-SoC if export raised it, so
        # the hardware export-floor backstop never strands the house's overnight SoC.
        await self._restore_export_min_soc()


# ------------------------------------------------------------------ #
# Module-level pure functions (easy to unit test)                     #
# ------------------------------------------------------------------ #

def _brief_dip_hold_applies(
    phases: int, target_amps: float, last_amps: float,
    mode_change_pending: bool, battery_priority_hold: bool,
) -> bool:
    """Whether a zero target on three phases is held at the three-phase minimum.

    The hold rides out a passing cloud inside a session that is already
    charging. It never starts a stopped charger: with `last_amps` at 0 there is
    no session to keep, and holding would charge the car from the house battery.
    """
    return (phases == 3 and target_amps == 0 and last_amps > 0
            and not mode_change_pending and not battery_priority_hold)


def _evcc_managing_battery(battery_mode: str | None, we_set_mode: bool) -> bool:
    """Whether EVCC itself has changed the house battery's mode.

    EVCC reports "unknown" until it changes the mode and treats it like
    "normal". Only a mode Solar AI did not set counts as EVCC managing it.
    """
    if we_set_mode:
        return False
    return (battery_mode or EVCC_BATTERY_UNKNOWN) not in (
        EVCC_BATTERY_NORMAL, EVCC_BATTERY_UNKNOWN)


def _ev_soc_input(
    battery_soc: float, soc_reliable: bool, last_valid_soc: float | None,
) -> float:
    """SoC handed to the EV controller.

    A read of 0 means the sensor had no value. Use the last valid reading
    then; with none yet (first ticks after a restart) pass the read through.
    """
    if soc_reliable or last_valid_soc is None:
        return battery_soc
    return last_valid_soc


def _temp_bucket(temp_c: float) -> str | None:
    for key, min_c, max_c, _ in TEMP_BUCKETS:
        if (min_c is None or temp_c >= min_c) and (max_c is None or temp_c < max_c):
            return key
    return None


def _current_slot_forecast(rates: list[dict], now: datetime) -> float | None:
    """Return the Solcast forecasted watts for the current 15-min slot."""
    for rate in rates:
        start = datetime.fromisoformat(rate["start"])
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        end = start + timedelta(minutes=15)
        if start <= now < end:
            return float(rate["value"])
    return None


def _covering_value(
    slots: list[tuple], t: datetime, default: float,
) -> float:
    """v1.22.0 — kW of the forecast slot that covers `t`.

    `slots` is `_forecast_slots` output, value in W. Solcast delivers 30-min
    periods while prices run at 15 min, so looking a price slot up by exact
    start time found nothing for the :15 and :45 slots and the optimiser
    planned on half the forecast solar.
    """
    starts = [s[0] for s in slots]
    i = bisect_right(starts, t) - 1
    if i >= 0 and t < slots[i][0] + timedelta(hours=slots[i][1]):
        return slots[i][4] / 1000.0
    return default


def _sale_buys_below_gain(
    plan: list[dict], capacity_kwh: float, se: float, min_spread: float,
    full_soc: float = 100.0,
) -> set[str]:
    """v1.31.2 — planned buys made for a sale that pay less than the minimum
    gain. Returns the isos of those buys.

    A buy that starts at or above the slot's export floor adds energy beyond
    the house reserve; when a sale follows before the sun refills the battery,
    that energy is sold. Each such buy must earn the minimum gain against
    every sale it feeds: sell >= buy / se + min_spread. Buys below the floor
    fill the house reserve and are not checked here. The list resets when a
    slot without a buy fills the battery, as in _grid_sales_below_gain.
    """
    bad: set[str] = set()
    pending: list[dict] = []
    for i, slot in enumerate(plan[:-1]):
        nxt = plan[i + 1]["soc"]
        delta = (nxt - slot["soc"]) / 100.0 * capacity_kwh
        if slot["action"] == "EXPORT":
            for buy in pending:
                if slot["sell"] < buy["buy"] / se + min_spread:
                    bad.add(buy["iso"])
        if slot["action"] == "CHARGE" and delta > 0:
            if slot["soc"] >= slot.get("floor", full_soc + 1):
                pending.append(slot)
        elif slot["action"] != "CHARGE" and delta > 0 and nxt >= full_soc - 1:
            pending = []
    return bad


def _grid_sales_below_gain(
    plan: list[dict], capacity_kwh: float, se: float, min_spread: float,
    grid_kwh: float, grid_cost: float, full_soc: float = 100.0,
) -> dict[str, float]:
    """v1.30.3 — planned sales that follow a grid buy in the same plan, before
    the sun has filled the battery, and pay less than the minimum gain over
    that buy. Returns iso → the sell price they need.

    Grid energy is not netted against the house's use in between: when the
    plan buys at midday and sells in the evening, the energy sold is grid
    energy in substance, however the kWh are counted (a 1.75 buy and a 2.00
    sale passed when the house was taken to use the bought energy first).
    The count resets when a slot without a buy fills the battery, i.e. when
    the sun has refilled it. Counts from MIN_EXPORTABLE_KWH, as the executor.
    """
    bad: dict[str, float] = {}
    for i, slot in enumerate(plan[:-1]):
        nxt = plan[i + 1]["soc"]
        delta = (nxt - slot["soc"]) / 100.0 * capacity_kwh
        if slot["action"] == "EXPORT" and grid_kwh >= MIN_EXPORTABLE_KWH:
            need = grid_cost / se + min_spread
            if slot["sell"] < need:
                bad[slot["iso"]] = need
        if slot["action"] == "CHARGE" and delta > 0:
            grid_cost = (grid_kwh * grid_cost + delta * slot["buy"]) / (grid_kwh + delta)
            grid_kwh += delta
        elif slot["action"] != "CHARGE" and delta > 0 and nxt >= full_soc - 1:
            grid_kwh, grid_cost = 0.0, 0.0
    return bad


def _plan_run_starts(entries: list[dict], action: str) -> dict[date, list[str]]:
    """v1.23.2 — start time ("HH:MM", local) of each run of consecutive plan
    slots with `action`, grouped by local date. Slots up to 15 minutes apart
    belong to one run, so a buy from 01:15 to 01:45 reads as 01:15."""
    starts: list[datetime] = []
    for s in entries:
        if s.get("action") != action:
            continue
        try:
            starts.append(datetime.fromisoformat(s["iso"]).astimezone())
        except (KeyError, TypeError, ValueError):
            continue
    out: dict[date, list[str]] = {}
    prev: datetime | None = None
    for st in sorted(set(starts)):
        if prev is None or st - prev > timedelta(minutes=15):
            out.setdefault(st.date(), []).append(st.strftime("%H:%M"))
        prev = st
    return out


def _weighted_ratio_percentile(bucket: list[dict], p: float) -> float | None:
    """v1.22.0 — percentile `p` of actual/forecast, weighted by the forecast.

    Unweighted, a sample where the forecast was 30 W and the sun gave 200 W
    counted as much as a 3 kW sample, so cloudy evenings pushed the late-hour
    factors to 1.1-1.3 and the optimiser expected the sun to carry the house
    into the evening. Weighting by the forecast lets each sample count by the
    energy it describes. Returns None below the minimum sample count.
    """
    pairs = sorted(
        (s.get("a", 0) / s["f"], s["f"]) for s in bucket
        if s.get("f", 0) >= SOLAR_ACCURACY_COMPARISON_W
    )
    if len(pairs) < SOLAR_ACCURACY_HOUR_MIN_SAMPLES:
        return None
    target = sum(w for _, w in pairs) * max(0.0, min(100.0, p)) / 100.0
    acc = 0.0
    for ratio, w in pairs:
        acc += w
        if acc >= target:
            return ratio
    return pairs[-1][0]


def _forecast_slots(
    rates: list[dict], now: datetime, hours: float
) -> list[tuple]:
    """Return (slot_start, duration_h, local_hour, local_minute, value) for each slot.

    Handles any slot granularity (15-min, 30-min, 1h) automatically by deriving
    the duration from the gap to the next slot.  Falls back to 15 minutes for the
    last slot.  Slots are returned in ascending time order.

    v0.47.5 fix: the slot currently *in progress* is INCLUDED (a slot is kept if
    it has not yet ended, i.e. its end > now), not just slots starting at/after
    `now`. Previously slots were filtered `now <= start`, which dropped the
    in-progress slot whenever the plan was (re)built mid-slot. The decision
    logic matches the current (hour, minute-bucket) to a plan slot, so dropping
    the in-progress slot left the optimiser with no slot to act on for the
    current interval — it fell through to IDLE and never executed the planned
    charge/export. With the receding-horizon replan (every 15 min, usually
    mid-slot) this happened almost every cycle. Including the in-progress slot
    makes plan slot 0 cover "now", so the match — and execution — work.
    """
    cutoff = now + timedelta(hours=hours)
    parsed: list[tuple] = []
    for rate in rates:
        start = datetime.fromisoformat(rate["start"])
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        parsed.append((start, rate["value"]))
    parsed.sort(key=lambda x: x[0])

    result: list[tuple] = []
    for i, (start, value) in enumerate(parsed):
        if start >= cutoff:
            continue
        if i + 1 < len(parsed):
            next_start = parsed[i + 1][0]
            dur_h = (next_start - start).total_seconds() / 3600
        else:
            next_start = start + timedelta(minutes=15)
            dur_h = 0.25  # default 15 min for the last slot
        # Keep the slot if it hasn't ended yet (covers the in-progress slot) —
        # not just slots starting at/after `now`.
        if next_start <= now:
            continue
        local = start.astimezone()
        result.append((start, dur_h, local.hour, local.minute, value))
    return result


def _forecast_values(rates: list[dict], now: datetime, hours: float) -> list[float]:
    cutoff = now + timedelta(hours=hours)
    result = []
    for rate in rates:
        start = datetime.fromisoformat(rate["start"])
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        if now <= start < cutoff:
            result.append(rate["value"])
    return result


def _sum_forecast(rates: list[dict], now: datetime, hours: float, watts: bool = False) -> float:
    """Sum a forecast series over the next `hours`.

    v1.17.1 — each slot is weighted by its own duration, derived from the gap
    to the next slot the way `_forecast_slots` already does, with a 15-minute
    fallback for the last one. The power branch previously assumed every slot
    was 15 minutes, so a 30-minute source (Solcast) halved every solar total it
    produced and an hourly source quartered it. `_dp_solve` reads the slot list
    directly and was never affected, which is why the planner and the
    "rest of today" sensor disagreed with the 24 h sensor.
    """
    cutoff = now + timedelta(hours=hours)
    parsed: list[tuple] = []
    for rate in rates:
        start = datetime.fromisoformat(rate["start"])
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        parsed.append((start, rate["value"]))
    parsed.sort(key=lambda x: x[0])

    total = 0.0
    for i, (start, val) in enumerate(parsed):
        if not (now <= start < cutoff):
            continue
        if watts:
            if i + 1 < len(parsed):
                dur_h = (parsed[i + 1][0] - start).total_seconds() / 3600
            else:
                dur_h = 0.25
            total += val * dur_h / 1000  # W × slot hours → kWh
        else:
            total += val
    return round(total, 3)


def _rolling_mean(history: list[float], window: int) -> float:
    if not history:
        return 0.0
    relevant = history[-window:]
    return round(statistics.mean(relevant), 3) if relevant else 0.0


# NOTE: house-load projection moved to BatteryArbitrageCoordinator.
# _predict_house_load_window (v0.47.5) — it uses the learned hourly profile
# instead of flat-extrapolating the 2-hour average, which over-projected a
# short evening spike across the whole day.
