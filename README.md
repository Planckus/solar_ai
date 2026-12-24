# Solar AI

[![HACS Custom Repository](https://img.shields.io/badge/HACS-Custom-orange?logo=home-assistant-community-store)](https://hacs.xyz)

A Home Assistant integration that schedules a FoxESS battery against Nord Pool day-ahead prices, drives an EV charger — OCPP 1.6 or FoxESS Modbus TCP — from solar surplus, and learns from observed production and consumption. Every rule for when it buys, sells and holds back is a setting you can change from the dashboard; see [Customisable](#customisable).

## Supported inverters

Solar AI controls the battery through the [FoxESS Modbus](https://github.com/nathanmarlor/foxess_modbus) integration and needs write access to the inverter. The table is generated from [`supported_inverters.json`](supported_inverters.json). Growatt support is planned for GEN4 hybrid models only; see the [Growatt support plan](docs/GROWATT.md) for the scope and dependencies. To report a model, open an issue with the model, connection and firmware versions.

<!-- supported-inverters:start -->
<!-- Generated from supported_inverters.json by scripts/render_readme.py. Do not edit by hand. -->

| Status | Brand | Model | Connection | Firmware | Verified with | Notes |
|---|---|---|---|---|---|---|
| Tested | FoxESS | H3-10.0-Smart | Modbus TCP over LAN, via the FoxESS Modbus integration | Master 1.54, Manager 1.36 | v1.24.0 | Maintainer's system. All features, including the PV-curtailment flag (register 49251) used to send otherwise throttled solar to the car. |
| Supported | FoxESS | H3 Smart series (all H3-xx-Smart sizes) | Modbus TCP over LAN, via the FoxESS Modbus integration | — | v1.24.0 | Same platform as the tested H3-10.0-Smart; the sizes differ in power rating only. |
| Untested | FoxESS | H1 (incl. AC1, AIO-H1, G2), AC3, AIO-H3, H3 Pro, P1, KH | Modbus TCP or RS485, via the FoxESS Modbus integration with write access | — | — | Expected to work when the integration exposes work mode, force charge / discharge power and min SoC. The PV-curtailment flag is read from an H3 register and may be unavailable on other models. Reports welcome as GitHub issues. |
| Untested | Rebranded FoxESS | Kuara H3, Sonnenkraft SK-HWR, STAR, Solavita SP, a-TroniX AX | Via the FoxESS Modbus integration with write access | — | — | Listed as supported by the FoxESS Modbus integration. Same conditions as the FoxESS row above. |
| Not supported | FoxESS | H3 (plain model, not Smart or Pro) | Via the FoxESS Modbus integration with write access | Reported on Master 2.23 | — | Grid charging does not work over Modbus: work mode register 41000 has no Force Charge option, and the inverter rejects the remote power register 44002. Reports from other firmware versions welcome as GitHub issues. |
| Planned, not available | Growatt | MIN TL-XH, MOD TL3-XH, MID TL3-XH (GEN4 hybrid) | ShineWLAN-X2 (Modbus TCP, port 502) or RS485-to-TCP adapter, via the SolaX Inverter Modbus integration | Must support VPP remote power control (registers 30407-30410); versions not yet confirmed | — | Not available yet. Scope, dependencies and design: [Growatt support plan](docs/GROWATT.md). |
| Not supported | Growatt | SPH, SPA (GEN3), MIC, MIN TL-X, MOD TL3-X, MID TL3-X, SPF, WIT | — | — | — | Older generation, no battery, off-grid or commercial models. Only GEN4 hybrids with VPP remote power control are in scope. |
| Not supported | Other brands | Any | — | — | — | Battery control is written for FoxESS, with Growatt GEN4 hybrids planned. |
<!-- supported-inverters:end -->

## What it does

Solar AI is an automated energy manager for a FoxESS solar-and-battery system. It runs entirely inside Home Assistant and makes the decisions a battery owner would otherwise make by hand — when to store solar, when to buy cheap grid power, when to sell, and when to hold enough back for the house — and it remakes them every 15 minutes, around the clock, adjusting as prices, weather and your consumption change. You set it up once; it runs itself.

### The core loop — buy low, sell high, cover your own use first

Every 15 minutes it builds a plan over the next 48 hours from the day-ahead electricity prices, your solar forecast, your learned house consumption and the battery's state, and acts on it:

- **Stores your solar.** Surplus production charges the battery instead of being exported for a few øre, so you run the house on your own power in the expensive evening hours rather than buying it back.
- **Buys low.** When grid power is cheap — or negative, when the grid pays you to consume — it charges the battery from the grid, but only when that genuinely beats waiting for solar.
- **Sells high.** When prices rise enough to clear the round-trip cost (including battery wear), it exports stored energy to the grid and pockets the difference.
- **Keeps the house covered.** Before selling, it reserves enough charge to run your home through the dark hours until solar returns — so it never empties the battery and leaves you importing at peak prices overnight.

**The benefit:** your battery does more than store solar for the evening. It actively shifts energy from cheap hours into expensive ones and earns from the daily price swings, while always covering your own consumption first — turning a flat electricity bill into one that follows the cheapest hours.

### Charges your EV from spare solar

Solar AI charges the car from **surplus solar** — the power that would otherwise be sold cheaply. You pick the behaviour per session or per schedule: solar-only, solar-plus-battery, full-speed, or charging windows you set per weekday. It won't drain the house battery into the car unless you ask it to, and it won't compete with the charger for the cheap night hours. The dashboard shows at a glance whether the car is plugged in, and you set which mode a fresh plug-in defaults to.

Two charger backends are supported: an **OCPP 1.6 charger** (via an embedded server, no separate integration) and a **FoxESS charger in Modbus TCP mode**. On the Modbus backend it can additionally drop to **single-phase charging (down to ~1.4 kW)** to follow small surpluses on weak-sun days — below the 4.14 kW floor a three-phase charger is stuck at — and switch back up to three-phase (up to 11 kW) automatically when there's plenty of sun. Single-phase is only available on the Modbus backend.

When the house battery is full and exporting is blocked or would sell at a loss, the inverter throttles your panels down to match the house load and the extra solar is **curtailed — thrown away**. Solar AI detects this and pushes that otherwise-wasted power into the car at three-phase, holding through brief cloud dips. When exporting the surplus actually pays, it does the opposite — throttling the car back rather than draining stored battery into it.

**The benefit:** the car charges from your own roof for free where possible, or from the cheapest grid hours when there isn't enough sun — and it soaks up solar that would otherwise be curtailed — without you touching the charger.

### Handles prices and tariffs for you

No separate price integration (Tibber, Nord Pool, etc.) is needed. Pick your country, price area and grid company during setup, and Solar AI fetches the day-ahead spot price and the network tariffs automatically (Denmark today, via Energi Data Service / Strømligning) and keeps them current.

### Learns your home and adapts

Solar AI tunes itself to your specific system instead of running on fixed assumptions. It continuously learns your solar-forecast accuracy, your weekday and weekend consumption pattern, your true battery capacity, round-trip efficiency, and how fast the battery charges at different temperatures. Its decisions sharpen over the first few days and keep following the seasons — short summer nights, long winter ones — with no re-tuning from you.

### Safe and transparent

- **Respects your main fuse.** Total grid draw (house + battery + EV) is held under your breaker rating, so charging never trips the main.
- **Checks that a grid charge reaches the battery.** On a FoxESS H3 Smart or H3 Pro, a grid charge without PV production runs under Solar AI's own remote control. Any other grid charge that still takes less than 0.1 kW after five minutes gets a notification, and on those models Solar AI takes over. See [Grid-charge guard](#grid-charge-guard).
- **Protects the battery.** It accounts for cycle wear and temperature and keeps a health floor, so chasing a few øre never costs you battery life.
- **Watches its own models.** A **Model health** sensor flags any learned value that has drifted, pinned at a safety limit, or whose predictions have gone persistently wrong — and resets a clearly-broken learner on its own — so a silent model error surfaces instead of quietly skewing decisions. Learned values are also clamped to safe bands so none can ever run away.
- **Show, then trust.** Run it in monitoring mode first — it shows exactly what it *would* do on a built-in dashboard (prices, the plan, battery, EV, earnings and history) — and hand over control only when you're satisfied.

Everything runs locally in Home Assistant, on top of your existing FoxESS Modbus and solar-forecast integrations. No cloud account, and no external service makes the decisions.

---

## Customisable

Solar AI decides within limits you set. Each one is a number, switch or picker on the dashboard's settings page ([screenshots](#screenshots)), applies within 15 minutes and needs no restart. The defaults suit a typical install; change any of them to match your own priorities.

**Selling**

| Setting | What it decides | Default |
|---|---|---|
| Minimum export price | Lowest price at which solar and battery energy is sold; below it, export is blocked at the inverter, which covers negative prices | 0.00 DKK/kWh |
| Minimum arbitrage spread | Lowest price battery energy is sold at, and how much a sale must beat a grid buy-back (or the grid energy's cost) by, after charging losses | 0.30 DKK/kWh |
| Battery wear cost | Cost per kWh cycled, counted in every buy and sell decision | 0.10 DKK/kWh |
| Minimum SoC (export) | The battery is never sold below this | 50 % |
| Blocked sell hours | Hours in which the battery is never sold | none |
| Export power cap | Maximum battery export power | no cap |

**Buying**

| Setting | What it decides | Default |
|---|---|---|
| Maximum SoC (grid charge) | Highest SoC a grid charge fills to | 100 % |
| Grid import limit | Your main fuse; battery and car are kept below it together | 17 kW |
| Planned house use factor | Coverage of the house's forecast use (e.g. 1.2 = 120 %) for the plan, the buy before 17-21 and the night reserve, so it buys earlier and more before expensive hours | 1.0× |
| Solar confidence | Which forecast percentile the plan relies on; lower plans for less sun | 50 % |
| Price components | Spot markup, sell-side fee, electricity duty and VAT, so the prices it compares match your bill | set during setup |

**Night reserve**

| Setting | What it decides | Default |
|---|---|---|
| Dynamic discharge floor | Holds back the energy the house needs until the sun returns, instead of a fixed floor | off |
| Reserve safety factor | Margin on the night reserve until the overnight learner has data | 1.3× |
| Reserve percentile | How much forecast error the learned reserve covers | 80 % |
| Minimum reserve factor | Lower limit on the learned reserve | 0.8× |

**EV charging**

| Setting | What it decides | Default |
|---|---|---|
| Charge mode | Locked, Solar only, Solar + battery, Full power or Scheduled | — |
| Default mode on connect | The mode a newly plugged-in car starts in | Locked |
| Battery-first threshold | The car waits for solar until the house battery reaches this SoC. Not in Solar + battery mode, where solar above the 4.14 kW baseline goes to the car | 80 % |
| Schedules 1–4 | Weekday time windows, each with its own charge mode | off |
| Minimum / maximum charge rate | Limits for the charge current | 6 A / 16 A, three-phase |

**Dashboard**

| Setting | What it decides | Default |
|---|---|---|
| Card style (theme) | The look of every Solar AI card: *Native* (your Home Assistant theme), *Rounded*, or a built-in theme with its own colours and shape: *Control room*, *Daylight*, *Nordic*, *High contrast* or *Glass* (translucent frosted cards). All cards switch at once. The page background between the cards follows the Home Assistant theme | Glass |

Solar AI also adds a Home Assistant theme, *Solar AI Glass*, with the same colours for the whole page: background, sidebar, header and dialogs. It installs with the integration and needs no `configuration.yaml` change. To use it, pick *Solar AI Glass* under your profile, *Theme*. It is a dark theme, so Home Assistant shows it in dark mode. A theme of your own with the same name takes precedence.

The [configuration reference](docs/CONFIGURATION.md) describes every setting in full.

---

## Screenshots

The bundled dashboard, Danish edition, on a FoxESS H3 install. Savings totals and dates are masked.

| Front page: live status, charge mode and battery charge button | Front page: 24 h prices and 48 h solar forecast |
|---|---|
| ![Front page with house load, solar, battery, grid and EV tiles, buy and sell price, charge mode picker and battery charge button](docs/images/dashboard-status.png) | ![24 hour buy and sell price chart and 48 hour solar forecast chart](docs/images/dashboard-charts.png) |

| Prices & Plan: price card with the planned buy and sell hours | History: savings, trading gain and battery SoC |
|---|---|
| ![Price card with the price now, the cheapest and highest price, a bar per hour for the next 24 hours and marks for the planned buy and sell hours](docs/images/prices-plan.png) | ![Total savings, trading gain and a 24 hour battery state-of-charge chart](docs/images/history.png) |

| Settings: master switches and battery limits | Settings: optimiser and notifications |
|---|---|
| ![Settings page with master switches, battery capacity, minimum and maximum SoC, export cap, grid import limit, dynamic floor and reserve settings](docs/images/settings-limits.png) | ![Settings page with minimum profit per kWh, battery wear cost and notification switches](docs/images/settings-optimizer-notifications.png) |

EV page: charge mode and default mode on connect.

![EV charge mode and default charge mode on connect](docs/images/ev-modes.png)

---

## Overview

If you have solar panels, a FoxESS hybrid inverter with a battery, and variable electricity prices, you have a daily optimisation problem with too many moving parts to solve by hand:

- Day-ahead spot prices change every hour and often vary 10× between the cheap night hours and the evening peak.
- Solar production depends on weather forecasts that are wrong 20–30% of the time.
- Network distribution tariffs (DK) and elafgift add a time-of-use surcharge on top of the spot price.
- House load is irregular — a kettle, an oven, a heat pump cycling.
- Cycling the battery costs something in degradation that has to be weighed against the price spread it captures.
- An EV that wants to charge now might be better off charging tomorrow if a sunny day is coming.

Solar AI handles all of this in one decision loop. Every hour it runs a backward-induction **dynamic programming optimiser** over a 48-hour horizon at 15-minute resolution. The model includes battery state of charge (1% steps, interpolated between them), terminal value of energy left in the battery at the horizon, degradation cost, the full DK or UK price stack (spot + retailer markup + DSO tariff + Energinet + elafgift + VAT on the buy side; spot − indfødningstarif − seller fees on the sell side), and a per-hour learned solar accuracy factor with a short-term residual correction on top. The output is an ordered plan of CHARGE / EXPORT / IDLE actions per slot.

Between plan refreshes a **15-second execution tick** reads live FoxESS Modbus state, decides what the plan implies for *right now*, and writes the inverter's work mode, force-charge / force-discharge power, and export-limit register. An **embedded OCPP 1.6 server** (no separate integration required — the charger connects directly to `ws://<ha-ip>:9000/<cpid>/`) drives a connected EV charger from the same loop; a **FoxESS Modbus TCP** charger backend is also supported, adding single-phase solar-following (~1.4 kW) and a curtailment-harvest mode that pushes otherwise-throttled solar into the car at three-phase when the battery is full and export is blocked. Five EV modes are available: locked, solar-only, solar + battery-to-minimum, full power, and schedule-driven.

The integration **learns**: it tracks per-hour solar forecast accuracy over the last 4 days, intra-hour residual error over the last 2 hours, actual battery charge/discharge rates at different temperatures, and your real house load by hour. Those corrections feed back into the next optimiser run, so after a few weeks of operation the plan reflects your specific install rather than a generic model. A live dashboard shows every decision and why; a session log records each EV charging session split into solar vs grid kWh; a savings tracker accumulates the realised arbitrage spread against a baseline of doing nothing.

Country support today: **Denmark** (Strømligning retailers + DK1/DK2 price areas + DatahubPricelist tariff fetch), **United Kingdom** (Octopus Energy + GSP region picker) and **Poland** (Pstryk buy and sell prices, new in v1.32.0 and not yet tested on a Polish install). Other Nord Pool / EU markets work with the manual price-stack inputs.

---

## Installation

This is a step-by-step walkthrough written for someone who has used Home Assistant but has never installed a custom integration. Budget about 30 minutes. Read [Prerequisites](#prerequisites) first and make sure the required integrations (at minimum the FoxESS Modbus integration and a solar-forecast source) are already installed and producing data — Solar AI builds on top of them.

**Electricity prices are handled for you.** You do **not** need a separate price integration (Tibber, Nord Pool, etc.). During setup you just pick your **country**, **price area** (DK1/DK2 in Denmark) and your **electricity grid company (DSO)** from dropdowns, and Solar AI fetches the day-ahead spot price and the network tariffs automatically from Energi Data Service. In Poland, Solar AI takes both prices from your Pstryk account instead — see [Poland: Pstryk prices](#poland-pstryk-prices). Pointing it at an existing price sensor is optional (step 4).

### Before you start

| Needed | What for | Detail |
|---|---|---|
| Home Assistant **2024.7.0** or newer | Minimum supported version | — |
| **Marketplace** (Home Assistant 2026.11 or newer) or **HACS** (2026.10 or older) | Installing and updating Solar AI | [Step 1](#1-marketplace-or-hacs) |
| **FoxESS Modbus integration**, with **write access** to the inverter | Reading the battery and grid, and controlling work mode and charge power | [Prerequisites](#prerequisites) |
| **A solar forecast source** — Solcast (free account and API key), Forecast.Solar, or EVCC | Planning around tomorrow's sun | [Prerequisites](#prerequisites) |
| An **EV charger** — EVCC, OCPP, or FoxESS Modbus | Optional; only for the EV features | [Step 5](#5-connect-an-ev-charger-optional) |
| **Poland only:** a Pstryk account and its **API key** | Buy and sell prices from Pstryk | [Poland: Pstryk prices](#poland-pstryk-prices) |

Electricity prices need nothing installed: Solar AI fetches the day-ahead spot price and your network tariffs itself.

A read-only Modbus setup is the one that catches people out — Solar AI will show data and never control anything. [Prerequisites](#prerequisites) lists the exact entities and services it needs.

The steps, in order:

1. Check which installer your Home Assistant has: the built-in Marketplace (2026.11 or newer) or HACS (2026.10 or older).
2. Add Solar AI and install it — or copy the files manually.
3. Restart Home Assistant (HACS and manual installs only).
4. Add and configure the integration (the setup wizard). In Poland, then switch the prices to Pstryk.
5. Connect an EV charger (optional).
6. Import the dashboard.
7. Set your retailer price components (auto-filled if you use Strømligning).
8. Run in monitoring mode, then enable control.

### 1. Marketplace or HACS

Home Assistant 2026.11 includes HACS (the Home Assistant Community Store) as the built-in **Marketplace**. Which one you use depends on your Home Assistant version, shown under *Settings → About*:

| Home Assistant | Installer | Before step 2 |
|---|---|---|
| 2026.11 or newer | **Marketplace**, under *Settings → Marketplace* | Nothing to install. The first time you open the Marketplace, read the notice and select **I understand the risks and agree**; installing is blocked until you do. |
| 2026.10 or older | **HACS** | If *Settings → Devices & Services* already shows a **HACS** entry, continue to step 2. Otherwise follow the official guide: <https://hacs.xyz/docs/use/download/download/>, restart Home Assistant and add the HACS integration. |

HACS cannot be installed on 2026.11 or newer. If you installed Solar AI with HACS and then update Home Assistant to 2026.11, there is nothing to do: Home Assistant moves your HACS content into the Marketplace, and Solar AI stays installed and keeps receiving updates.

### 2. Add Solar AI

Solar AI is added from its GitHub link, as a custom repository.

**Marketplace (Home Assistant 2026.11 or newer)**

1. Go to *Settings → Marketplace*.
2. In the upper-right corner, select **Add from link**.
3. Under **GitHub link**, enter `https://github.com/Planckus/solar_ai` (or `Planckus/solar_ai`) and select **Add**. If GitHub is not connected yet, the Marketplace asks you to connect it first: it shows a code, you enter the code on GitHub and approve the connection. The connection reads public information only.
4. Select **Solar AI** in the list, then **Install**, and confirm the version shown.
5. When Home Assistant can load Solar AI right away, its setup opens as soon as the installation is complete: skip step 3 and continue with step 4 at the setup wizard. If you close it, add Solar AI later under *Settings → Devices & Services*. If a repair under *Settings → System → Repairs* asks for a restart instead, restart and then continue with step 4.

**HACS (Home Assistant 2026.10 or older)**

1. Open **HACS** from the left sidebar.
2. Click the three-dot menu (⋮) in the top-right corner and choose **Custom repositories**.
3. In **Repository**, paste:
   ```
   https://github.com/Planckus/solar_ai
   ```
4. In **Type**, choose **Integration**, then click **Add**. Close the dialog.
5. Back in HACS, search for **Solar AI**, open it, and click **Download** (accept the version shown). 
6. Continue to step 3 to restart.

**Updates.** With either installer, new versions of Solar AI appear under *Settings → Updates*. Restart Home Assistant after an update; on 2026.11 or newer a repair reminds you and can restart for you.

**Manual installation (no Marketplace or HACS).** If you prefer not to use either:

1. Download the repository as a ZIP from <https://github.com/Planckus/solar_ai> (green **Code** button → **Download ZIP**) and unzip it.
2. Copy the folder `custom_components/battery_arbitrage` from the unzipped files into your Home Assistant configuration folder so the final path is:
   ```
   /config/custom_components/battery_arbitrage/
   ```
   Use the **File editor** or **Studio Code Server** add-on, the **Samba share** add-on, or SSH to copy files. The `custom_components` folder sits next to your `configuration.yaml`; create it if it does not exist.
3. Continue to step 3.

### 3. Restart Home Assistant

*Settings → System → (power icon, top-right) → Restart Home Assistant.* Wait for it to come back online. This is what makes the newly-copied integration code available. Skip this step if you installed from the Marketplace and its setup opened directly.

### 4. Add and configure the integration

1. Go to *Settings → Devices & Services → **Add Integration*** (bottom-right).
2. Search for **Solar AI** and click it. (If it does not appear after a HACS or manual install, the restart in step 3 was missed, or the browser needs a hard-refresh.)
3. A setup wizard opens. Work through the pages:

   | Page | What to enter |
   |---|---|
   | **Live data source** | Pick **EVCC**, **Hybrid**, or **FoxESS only** — see the [Live data mode](#live-data-mode) table. If unsure and you have no EV, choose **FoxESS only**. Using EVCC? See [Using Solar AI with EVCC](#using-solar-ai-with-evcc). |
   | **EVCC URL** *(EVCC/Hybrid only)* | The address of your EVCC instance, e.g. `http://your-ha-ip:7070`. |
   | **FoxESS live sensors** *(Hybrid / FoxESS-only)* | Grid-import, grid-export, PV-power and house-load sensors. Auto-detected defaults are pre-filled — change only if your entity IDs differ. |
   | **No-EV acknowledgement** *(FoxESS-only)* | Confirm you have no EV, or that your charger never pulls from the house battery. This avoids tripping your main breaker. |
   | **Inverter control entities** | The work-mode `select`, the force-charge and force-discharge `number` entities, and the inverter ID (the inverter's friendly name in the FoxESS Modbus integration, or its device ID; a wrong value makes export-limit writes fail with "Unable to find an inverter"). Defaults match the FoxESS Modbus integration; see [FoxESS Modbus entity IDs](#foxess-modbus-entity-ids). |
   | **Battery sensors** | SoC, cell temperature, charge/discharge power, and lifetime charge/discharge totals. |
   | **Country, price area & grid company** | Choose your **country** (Denmark / UK / Poland), your **price area** (DK1 = western Denmark / Jutland + Fyn, DK2 = eastern Denmark / Sjælland), and your **electricity grid company (DSO)** from the dropdown. With just these, Solar AI fetches the day-ahead spot price **and** the network tariffs for your area automatically — **you do not need a separate electricity-price integration**. |
   | **Electricity price source** *(optional)* | **Leave the spot-price entity blank** to use the automatic Energi Data Service prices from the choices above. Only fill it in if you'd rather read an existing price sensor instead (Strømligning, Tibber, etc.). |
   | **Solar forecast source** | EVCC, Solcast, Forecast.Solar, or Auto — plus the entity overrides. For Solcast see [the two-entity wiring note](#solcast-ha-integration--two-entity-wiring-v0280). |
   | **Battery & trading parameters** | Battery capacity (kWh), round-trip efficiency, starting thresholds and currency. |
   | **Dashboard** | Leave **"Create the Solar AI dashboard for me"** ticked (recommended) and the integration builds the dashboard for you at the URL `/solar-ai`, with the entity ids resolved to your system — you skip the manual import in step 6. Untick it if you'd rather import the YAML by hand or link an existing dashboard; a hand-imported copy keeps the bundled ids and may need editing. |

Everything here can be changed later from *Settings → Devices & Services → Solar AI → **Configure*** without re-running the wizard. When the wizard finishes, Solar AI creates its sensors and switches and starts in monitoring mode (control off).

### Poland: Pstryk prices

New in v1.32.0 and not yet tested on a Polish installation. Pstryk mode takes the buy price and the sell price for each hour from your Pstryk account, so no Danish tariffs or taxes are added.

1. Get your API key in the Pstryk app.
2. Finish the setup wizard in step 4. Its grid-company and price-area choices are Danish; pick any, they are not used in Pstryk mode. Choose **PLN** as the currency on the page that asks for it.
3. Open *Settings → Devices & Services → Solar AI → **Configure***, then click **Submit** on the first page to reach **Buy-price source**.
4. Set **Country** to **Poland (Pstryk)** and click **Submit**. The page redraws with the Polish price source.
5. Set **Buy-price mode** to **Pstryk**, paste the key into **Pstryk API key** and click **Submit**. Finish the remaining pages.

Solar AI fetches prices once an hour. Tomorrow's prices are used once Pstryk has published them for the whole day, normally in the afternoon. If the key is wrong, the Home Assistant log shows "Pstryk rejected the API key" and Solar AI tries again an hour later. The price parameters in [step 7](#7-set-your-retailer-price-components) are not used in Pstryk mode.

### Using Solar AI with EVCC

**Recommended: let Solar AI control the charger instead.** Solar AI controls a charger in two ways: over **OCPP 1.6** through its embedded OCPP server, for any OCPP 1.6 charger, or over **Modbus TCP** for a FoxESS charger, which adds single-phase charging from about 1.4 kW for small solar surpluses. Setup for both is in [Connect an EV charger](#5-connect-an-ev-charger-optional), and the controller is described under [EV charge controller](#ev-charge-controller-opt-in). With either, Solar AI reads the car's power directly in every live-data mode and keeps it out of the learned house load. It also applies its charging modes, the battery-first threshold and the grid import limit to the car and the house battery together. Use EVCC only when your charger supports neither OCPP 1.6 nor FoxESS Modbus TCP, or when you already depend on EVCC.

**What each one does.** EVCC ([evcc.io](https://evcc.io)) is a separate, free application that controls your EV charger — when and how fast the car charges, including solar following. Solar AI does the home-battery arbitrage — it reads live grid, PV and EV data and decides when to charge the battery from the grid, when to export, and when to hold. They run side by side: EVCC owns the car, Solar AI owns the battery, and Solar AI reads EVCC's live data over the LAN so the two don't fight.

You do **not** set up EVCC from inside Solar AI. EVCC must already be installed and running, with your charger (and, for EVCC mode, your grid/PV meters) configured in EVCC itself. Solar AI only needs EVCC's address — it reads from EVCC's local API and never changes EVCC's configuration.

1. **Get EVCC running first (prerequisite).** Install EVCC (Home Assistant add-on, Docker, or standalone — see [evcc.io](https://evcc.io)) and confirm its web UI is reachable, e.g. `http://your-ha-ip:7070`. Note that address. No EVCC API key or special setting is required; Solar AI uses EVCC's standard read endpoints on the local network.
2. **Pick EVCC or Hybrid as the live data source** when the Solar AI wizard asks:

   | Choose | When | Live grid + PV from | EV data from |
   |---|---|---|---|
   | **EVCC** | EVCC already sees your grid and PV meters | EVCC | EVCC |
   | **Hybrid** | You want grid + PV straight from the FoxESS inverter, but still let EVCC run the car | FoxESS Modbus sensors | EVCC |

   > **If EVCC controls your charger, do not choose FoxESS only.** In FoxESS-only mode Solar AI does not read EVCC and cannot see the car. The inverter's house-load reading includes the car, so every charging session is learned as house use. That raises the learned house load, the overnight reserve and the 17-21 h peak cover, and the battery holds back and buys more than the house needs. Choose Hybrid or EVCC.

3. **Enter the EVCC URL** from step 1 (both modes), e.g. `http://your-ha-ip:7070`.
4. **(Hybrid only) Confirm the FoxESS live sensors** — grid import/export, PV power, house load. Auto-detected defaults are pre-filled; change only if your entity IDs differ. Hybrid also needs a solar-forecast source (Solcast or Forecast.Solar), since it doesn't take the PV forecast from EVCC.

The rest of the wizard (inverter control, battery, prices, forecast) is identical in all modes. EV-aware scheduling and EVCC battery-mode coordination are active in both EVCC and Hybrid mode — see [Live data mode](#live-data-mode).

### 5. Connect an EV charger (optional)

For an OCPP 1.6 charger driven by the integration's EV controller:

1. In *Solar AI → Configure → OCPP Settings*:
   - Enable the EV charge controller.
   - Use the embedded OCPP server (default).
   - Set the OCPP server port (default `9000`).
   - Set the Charge Point ID (CPID), e.g. `charger` or `foxess_l11pmc`.
2. On the charger:
   - OCPP backend URL: `ws://<ha-ip>:9000/`. Trailing slash, no CPID in the URL.
   - Charger ID field: the same string set as CPID in HA.
   - Some FoxESS firmware appends the Charger ID to the URL automatically. Verify the final URL the charger reports is `ws://<ha-ip>:9000/<cpid>/`.
   - Leave authentication blank (LAN-only, no auth).
   - Save and power-cycle the charger to force a fresh OCPP connection.
3. Verify within 30–60 s:
   - `sensor.solar_ai_lader_status` moves from `Unavailable` to `Available` (or `Preparing` if a vehicle is already plugged in).
   - `sensor.solar_ai_lader_info` populates with vendor, model, firmware, serial.
   - The EV / OCPP dashboard tab shows the OCPP-connected line.

The embedded server tolerates non-standard OCPP frames (empty-`[]` keepalives from the FoxESS L11PMC are silently ignored). Charger metadata is persisted to HA storage and `TriggerMessage` is sent on reconnect so sensors do not blank after an HA restart.

**Alternative: FoxESS Modbus TCP backend (single-phase capable).** A FoxESS L11PMC can instead be driven directly over Modbus TCP, which unlocks single-phase charging (~1.4–3.7 kW) for following small solar surpluses — something the OCPP path cannot do, as it is three-phase only with a 4.14 kW minimum.

1. In the FoxESS app, switch the charger to **Modbus TCP mode** (this drops its OCPP connection — the two are mutually exclusive).
2. In *Solar AI → Configure → OCPP Settings* (or on the dashboard's **Advanced setup** page): set **Charger backend** to **FoxESS Modbus TCP**, and enter the charger's **host/IP** (e.g. `192.168.x.x`), port (`502`), and unit id (`1`).
3. The controller then charges single-phase on small surpluses and switches up to three-phase automatically when the surplus is large enough; the min/max charge-rate dropdowns bound the current within whichever phase is active.

The embedded OCPP server stays available regardless of this setting — it is the path for OCPP 1.6 chargers of any brand (Easee, Zaptec, Wallbox, etc.). You can turn it off from the Advanced setup page if you don't use it.

> **Security — keep the OCPP port on your trusted LAN.** OCPP 1.6 is plaintext and unauthenticated, so the embedded server on port `9000` accepts connections from any device that can reach it. Keep it on your home/trusted network only — **do not port-forward `9000` to the internet or expose it across an untrusted VLAN**. The server bounds how many charge points it will track to limit abuse, but it cannot authenticate the charger; treat the port as you would any other internal-only service.

### 6. Import the dashboard

**If you left "Create the Solar AI dashboard for me" ticked in step 4, the dashboard already exists** — a **Solar AI** entry in the sidebar (URL `/solar-ai`), in your Home Assistant language, with every entity id resolved to the ones on your own system (see [Dashboard entity ids](#dashboard-entity-ids)). No card installs or hard-refresh needed: the dashboard's cards are bundled with the integration and register themselves automatically. Skip to step 7. **Restart Home Assistant once** when convenient to finalise it (you'll get a notification reminding you): the dashboard works right away, but until that restart it isn't yet listed under *Settings → Dashboards*, so it can't be edited or removed there. After the restart it behaves like any normal dashboard. (To recreate or refresh it later, call the service **Developer Tools → Actions → `battery_arbitrage.create_dashboard`** — use `force: true` to overwrite an existing one with the latest bundled layout.)

To import it **manually** instead, two ready-made dashboard files are included — pick one by language:

| File | Language |
|---|---|
| `custom_components/battery_arbitrage/dashboards/dashboard_en.yaml` | English |
| `custom_components/battery_arbitrage/dashboards/dashboard_da.yaml` | Danish |

Both share the same single-screen layout (the English file is a full translation of the Danish one). Integration-generated text (status reasons, notifications) follows Home Assistant's configured language regardless of which file you pick.

To import it:

1. Open the file you want on GitHub, e.g. <https://github.com/Planckus/solar_ai/blob/main/custom_components/battery_arbitrage/dashboards/dashboard_en.yaml>, click the **Raw** button, and copy the entire contents (`Ctrl/Cmd+A`, then `Ctrl/Cmd+C`). If you installed manually, the same file is in your downloaded copy.
2. In Home Assistant, go to *Settings → **Dashboards*** → **Add dashboard** (bottom-right) → **New dashboard from scratch**. Give it a title (e.g. "Solar AI"), optionally an icon, and click **Create**.
3. Open the new (empty) dashboard. Click the pencil **Edit** icon (top-right). If asked, choose to take control / continue.
4. Click the three-dot menu (⋮, top-right) → **Raw configuration editor**.
5. Select all the existing text in the editor and delete it, then paste the YAML you copied in step 1. Click **Save**, then close the editor.

The dashboard now renders — no HACS card installs needed, since every custom card it uses (`solar-ai-status-card`, `solar-ai-chart-card`, etc.) ships with the integration itself and registers automatically. If you see "Custom element doesn't exist" messages, restart Home Assistant once (this re-runs the card registration) and hard-refresh the browser.

**A hand-imported copy is used exactly as written — two things in it are install-specific.** The YAML contains fixed entity ids, and fixed navigation targets (`/solar-ai/…`, before v1.33.0 `/battery-arbitrage/…`) pointing at the dashboard's own url_path. Cards that stay empty are the first; nav buttons that land on the wrong dashboard are the second, and they will be wrong unless your dashboard happens to sit at that exact url_path. See [Dashboard entity ids](#dashboard-entity-ids) for why. The automatic path above rewrites them for you; a hand-pasted copy is used exactly as written. Either let the integration create the dashboard instead (`battery_arbitrage.create_dashboard` with `force: true`), or edit the affected cards to point at your own entities. A Repairs issue lists which ids did not match.

### 7. Set your retailer price components

You do **not** enter electricity prices here — the **spot price and the network/feed-in tariffs are already fetched automatically** from the country / price area / grid company you chose in step 4. This step is only for the few values that depend on your specific **retailer contract**, and even those are filled in for you if you picked Strømligning (Denmark). On the dashboard **Settings / Indstillinger** page, check the **Price parameters** card:

- **Elafgift** — electricity duty (from your bill).
- **Spot markup** — your retailer's per-kWh add-on.
- **VAT** — 25% in Denmark.
- **Seller-side fee** — your retailer's per-kWh cut on exports, if any.
- **Minimum export price** — optional floor below which Solar AI will not export (default 0.00).

(In Strømligning mode these fields are greyed out — they're filled automatically.) The grid feed-in tariff (DSO + Energinet production tariff) is always fetched and deducted automatically. In Pstryk mode (Poland) none of these values or tariffs are used: Pstryk's prices already include everything.

### 8. Run in monitoring mode, then enable control

Solar AI starts with the **Arbitrage enabled** switch **off**. In this mode it calculates and shows what it *would* do but never changes the inverter. On the dashboard, watch:

- **Today's plan** — the charge/export hours it has scheduled.
- **Decision reason** — why it is choosing the current action.

Let it run for a day or two and confirm the planned actions look sensible for your setup and prices. When you are comfortable, turn **Arbitrage enabled** on (Settings page or `switch.solar_ai_...arbitrage`). From then on it actively sets the inverter work mode and charge/export power within your configured limits.

### Verify the install / troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| "Solar AI" not in the Add Integration list | Restart HA (step 3) was skipped, or the browser is cached — hard-refresh (`Ctrl/Cmd+Shift+R`). |
| Integration loads but values are `unknown` / `unavailable` | A source integration isn't ready. Confirm FoxESS Modbus and your solar-forecast entities have live values; re-check the entity IDs in *Solar AI → Configure*. |
| Dashboard shows "Custom element doesn't exist: …" | The bundled cards register themselves automatically — no HACS install needed. Restart Home Assistant once (this re-runs registration) and hard-refresh the browser. |
| No charge/export ever happens | Expected if **Arbitrage enabled** is off (step 8), or if prices are too flat to clear your minimum spread — check **Today's plan** and **Decision reason**. |
| EV charger stays `Unavailable` | Re-check the OCPP backend URL and Charge Point ID (step 5), then power-cycle the charger. |
| Prices look wrong | Re-check the price parameters (step 7) and your selected grid operator (DSO) in *Configure*. |

For installs on a Raspberry Pi / SD card, also enable the [disk-space alarm](#disk-space-alarm) so you are warned before storage fills up.

---

## Recent releases

### v1.40.3 — grid charging and export with EVCC battery mode `unknown`, `holddischarge` for newer EVCC

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Fixed:** on the EVCC and Hybrid data sources, Solar AI took EVCC's battery mode `unknown` as EVCC controlling the battery and skipped every planned grid charge and export. `unknown` now counts as `normal`, as it does in EVCC.
- **Fixed:** EVCC 0.320.0 renamed the battery mode `hold` to `holddischarge` and rejects `hold`. The battery lock in Full EV mode sends `holddischarge` and falls back to `hold` for older EVCC versions.

### v1.40.2 — the EV controller no longer reads a missing battery SoC as 0 %

- **Fixed:** while the battery SoC sensor is briefly `unknown` or `unavailable`, the EV controller uses the last valid reading instead of 0 %. In Solar + battery mode a dropout could stop the car or drop it to one phase.

### v1.40.1 — PV mode no longer charges the car from the house battery after Full

- **Fixed:** on the FoxESS Modbus charger, switching from Full to PV with no solar surplus restarted the car at the three-phase minimum from the house battery. The three-phase dip hold now applies only to a session that is already charging.
- **Supported inverters:** the tested H3-10.0-Smart row lists firmware Master 1.54, Manager 1.36.

### v1.40.0 — solar saving at the quarter hour's price, grid net as on the bill

- **Solar saving:** *Saved* in the period report is now what the solar saved: solar used by the house and the battery at the buy price, plus solar sold at the sell price, each at the price of the quarter hour it was produced in. Grid charging is not part of it. Earlier days are filled in from Home Assistant's statistics. See [Period report](#period-report).
- **Grid net as on the bill:** the period report's grid net, and the state of the period summary sensor, is bought minus sold.
- **Negative prices keep their sign:** energy bought at a negative price is income, energy sold at a negative price is a cost.
- **Counters that step backwards:** the step is estimated from the power reading instead of counting as zero.
- **Priced per quarter hour:** a counter step across a quarter-hour boundary is priced on each side at that quarter's price, and a step across midnight is split between the two days.

### v1.39.0 — Prices card finds its own sensors

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Prices card without entity ids:** the Prices card finds Solar AI's buy-price forecast and plan sensors by translation key when `entity` or `plan_entity` is missing or does not exist on the install. `type: custom:solar-ai-price-card` is enough on your own dashboard, and adding *Solar AI Prices* from the card picker gives a working card. See [Dashboard cards](#dashboard-cards-no-hacs-install-needed).

### v1.38.0 — export through remote control

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Export through remote control:** on a FoxESS H3 Smart or H3 Pro, an export runs under Solar AI's own remote control (Self Use underneath, an export setpoint refreshed every tick) instead of foxess_modbus' Force Discharge. The on-grid Min-SoC is raised to the export floor before the export starts. See [Grid-charge guard](#grid-charge-guard).

### v1.37.0 — grid charging through remote control, grid-charge guard

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Grid charging through remote control:** on a FoxESS H3 Smart or H3 Pro, a grid charge that starts without PV production runs under Solar AI's own remote control (Self Use underneath, an import setpoint refreshed every tick), the way the FoxESS app's force charge does. foxess_modbus' Force Charge treats a PV string voltage at night as sun and can leave the inverter in Back-up with the battery at 0 kW. With sun, Force Charge is used as before, because it keeps PV in use.
- **Grid-charge guard:** when a Force Charge has not reached the battery after five minutes, Solar AI shows a notification, and on an H3 Smart or H3 Pro it takes over through remote control. See [Grid-charge guard](#grid-charge-guard).

### v1.36.0 — Glass card style by default, Solar AI Glass theme

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Glass is the default card style:** installs that never chose a card style now show the Solar AI cards in *Glass*. A style chosen in the *Appearance* card is kept. To keep the previous look, select *Native*.
- **Solar AI Glass theme:** a Home Assistant theme with the Glass colours for every dashboard, the sidebar and dialogs installs with the integration. Pick it under your profile, *Theme*. It is declared for dark mode, so input fields such as the date picker use the dark palette.

### v1.35.0 — bought and sold per period

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Period report on the Logs page:** what was bought from and sold to the grid in a chosen period, in kWh and money, with the net total; the solar production and what solar and battery saved; the battery trades Solar AI made, with their totals; and each trade with date, time, kWh and price. Buttons pick today, this week, this month, last month or this year, and the from/to dates pick any other period. It replaces the session log table, which showed the 20 newest trades without dates. Existing dashboards get it by running `battery_arbitrage.create_dashboard` with `force: true`.
- **Logs page tables:** *Charger session history* and *Price-floor blocks* are tables in the same style, with the date on every row. The price-floor table showed its rows as plain text before.
- **Grid energy from the meter counters:** import cost and export income now come from the inverter's lifetime grid counters instead of adding up power readings, which overstated the energy. Past days get their kWh from Home Assistant's statistics; their amounts are unchanged.

### v1.34.0 — a price card replaces the price matrices

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Price card:** the *Prices & Plan* page starts with the price now, the cheapest and the highest price in the next 24 hours, and a bar per hour. Pressing a bar shows that hour's buy and sell price. A toggle switches between buy and sell prices, and marks under the bars show the hours the plan buys or sells. It replaces the two price matrices, which could leave the current hour off-screen on a phone, and the 24-hour price chart on that page. Existing dashboards get it by running `battery_arbitrage.create_dashboard` with `force: true`.

### v1.33.0 — the car's grid cost today, colour themes, charger lifetime energy

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **New sensor *EV grid cost today*:** what the car's charging from the grid cost today, with the kWh as an attribute. Charging from the battery or the sun is not counted.
- **Restart:** the solar forecast and the short-term solar correction are kept across a restart, so the first plans after it no longer see too little sun, or none, and buy at midday.
- **Dashboard address:** the dashboard lives at `/solar-ai`. A Solar AI dashboard still at `/battery-arbitrage` is moved there once at start-up, with your edits kept; the old one is hidden from the sidebar and can then be deleted.
- **Charger lifetime energy on the FoxESS Modbus backend:** it stood still, because it only counted OCPP sessions. It now adds up the charger's power readings.
- **Colour themes:** the *Card style* select adds five built-in themes with their own colours and shape (*Control room*, *Daylight*, *Nordic*, *High contrast*, *Glass*) next to *Native* and *Rounded*, and it is now on the dashboard's *Advanced setup* page, in the *Appearance* card. Existing dashboards get the new card by running `battery_arbitrage.create_dashboard` with `force: true`.

### v1.32.5 — Vores Elnet and Elnet Midt tariffs are loaded again

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Vores Elnet and Elnet Midt:** the grid company list used GLNs that no longer carry tariffs, so grid tariffs and the feed-in tariff were missing. Solar AI now uses the GLNs the companies publish under, and switches existing installs over at startup.
- **Solar forecast chart:** the legend says "Raw forecast" instead of "Raw (Solcast)", since the bars show whichever source is selected. Create the dashboard again with `force: true` to get the new label.

### v1.32.4 — prices and amounts show the chosen currency

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **The currency setting applies everywhere Solar AI shows a price or an amount:** the status card, the dashboard tables, sensor units, the price settings and the decision and notification texts. Before, several of them said DKK or kr whatever currency was chosen. The dashboard tables change when the dashboard is created again with `force: true`.

### v1.32.3 — Forecast.Solar forecast is read again

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Forecast.Solar source:** Solar AI reads the forecast from the built-in Forecast.Solar integration instead of a sensor attribute that integration does not provide. Before this, the Forecast.Solar source returned no data and the optimiser planned without a solar forecast.

### v1.32.2 — tariff refresh no longer fails for hours on HTTP 429

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Danish tariff refresh:** requests to Energi Data Service are sent one at a time with a pause between them, a rate-limit answer (HTTP 429) waits as long as the server asks, and a duplicate query is gone. The refresh runs in the background, so it never holds up battery control.

### v1.32.1 — no blocking call when the OCPP server starts

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **OCPP server start:** Home Assistant no longer reports a blocking call from Solar AI when the built-in OCPP server starts.
- **Inverter ID help text:** the setup and *Configure* pages describe the inverter ID as the inverter's friendly name in the FoxESS Modbus integration, or its device ID.

### v1.32.0 — Pstryk prices for Poland

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Pstryk (Poland):** choose *Poland (Pstryk)* and the *Pstryk* buy-price mode in *Configure*, and enter the API key from the Pstryk app. Solar AI then plans with Pstryk's hourly sell price and buys at Pstryk's gross price, with no Danish tariffs or taxes applied. Not yet tested on a Polish install.
- **Setup:** the buy-price step redraws itself when the country changes; PLN is in the currency lists.

### v1.31.9 — every change is checked before release

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Changes reach `main` through a pull request and are released only when all checks pass:** tests, Home Assistant's hassfest, HACS validation, lint and security lint, and a public-content check.
- **Fixes from the first check run:** manifest dependencies, the OCPP setup text, and the Price area and Charging current step selects, which now show their option values (`DK1`, `0.1` and so on) instead of translated labels. Stored settings are unchanged.

### v1.31.8 — grid charging and export with EVCC controlling the battery

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Grid charging and export now work when EVCC controls the FoxESS battery.** Solar AI no longer sets EVCC's battery mode to `hold` when it starts either one. EVCC carried out `hold` by writing 0 A to Max Discharge Current, which cancelled Force Charge and Force Discharge. Only installations on the EVCC or Hybrid data source are affected.

### v1.31.7 — schedule cards warn when no weekday is selected

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **A charge schedule that is switched on but has no weekday selected now says it will not run**, instead of showing *Active*. Applies to the OCPP and FoxESS Modbus charger backends alike.

### v1.31.6 — plain H3 listed as not supported

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **The Supported inverters table lists the plain H3 (not Smart or Pro) as Not supported.** The model has no Force Charge path over Modbus, so grid charging does not work. No change in behaviour.

### v1.31.5 — install from the Marketplace or HACS

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **The installation guide covers Home Assistant's built-in Marketplace (2026.11 or newer) and HACS (2026.10 or older).** An existing HACS install moves into the Marketplace on update. No change in behaviour.

### v1.31.4 — notes without installation-specific figures

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Release notes, the README and code comments no longer quote dates, prices or battery sizes from one installation.** Setting values, published tariffs and release dates are kept. No change in behaviour.

### v1.31.3 — the night buys only what pays, peak cover leaves room for the sun

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **The night bridge no longer fills the battery to the top.** It buys its shortfall only, and only for hours that cost more than the buy after losses and wear.
- **Peak cover buys only what a buy can still add before 17:00,** and waits until the sun is done when that is cheaper than buying now.
- **Known limitation:** on days when Solcast is unsure, the night can still buy for the next afternoon and evening, and a sunny day then finds the battery full.

### v1.31.2 — no buy bursts near full, minimum gain per buy, car out of battery buying

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **No more one-minute buys near full.** 0.5 kWh of room is needed to start a buy, not to keep one going, and the optimiser no longer plans top-ups with less room than that.
- **A buy that feeds a sale must earn the minimum gain on its own.** A dear top-up can no longer pass by being averaged with energy bought earlier at a lower price.
- **The car is not part of battery buying.** The plan buys for the house's use; what the car takes shows in the live SoC at the next re-plan.

### v1.31.1 — house-use coverage on the settings page, 0.05 steps

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- ***Planned house use factor* is on the settings page** of the bundled dashboard, under the reserve settings, with a help text.
- **It moves in steps of 0.05,** so a coverage such as 1.25 can be set.

### v1.31.0 — one coverage setting for the plan, the evening and the night

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- ***Planned house use factor* is now the house-use coverage everywhere.** At 1.25 the optimiser plans for 125 % of the forecast use, the buy before 17-21 covers 125 % of the evening, and the night reserve covers at least 125 % of the night. The battery keeps a buffer instead of reaching its low point before the next cheap hours. At 1.0 nothing changes.

### v1.30.3 — battery sales never below the minimum gain, best price through the night

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Battery energy is never sold below *Minimum arbitrage spread*,** including spare solar. Solar exported because the battery is full still follows *Minimum export price*.
- **The optimiser plans with the night floor as it falls through the night,** so a sale waits for the best price instead of selling as soon as a little energy appears above the floor.
- **The plan no longer buys from the grid to sell later below the minimum gain.**

### v1.30.2 — minimum gain on grid-bought energy, midday bridge waits for prices

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Energy bought from the grid sells only at the minimum gain over what it cost**, as the setting describes.
- **The night bridge waits for the next day's prices** before buying at midday, unless the battery would run short first.
- **The optimiser uses the battery-first threshold's default (80 %)** until the slider is first moved; it read 0 %.
- **Help texts:** the Solar AI switch stops battery control only; Auto-Full triggers on the all-in buy price.
- **Reason text** for a charge the optimiser planned no longer claims a cheapest-quarter price test.

### v1.30.1 — hotfix: battery sales below the minimum gain

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Evening sales ignored *Minimum arbitrage spread* when the night needs grid buys.** A sale bought back from the grid the same night now has to beat that buy-back by the configured gain.

### v1.30.0 — major update: decision logic review

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

A review of the buy, sell and car-charging decisions, with fixes for the cases where Solar AI bought, sold or held at the wrong time.

- **Night reserve:** the night bridge and peak cover no longer count the discharge loss twice, the Solcast low-estimate rule now applies the learned forecast correction consistently, and the night bridge's fill-up now fills the battery as documented.
- **Optimiser:** pays only for the room left in the battery, so a last top-up before the 17-21 h peak is no longer rejected; a car on Full that has stopped drawing, or a car that is not plugged in, no longer takes the sun in the plan.
- **Manual export** runs until nothing is left above the floor. It was cancelled on its first tick most of the winter.
- **Auto-Full on negative price** works with the FoxESS Modbus charger.
- **Solar + battery mode:** solar above the 4.14 kW baseline goes to the car at any battery SoC.
- **Restart:** an auto-Full promotion and the Full-mode battery lock are kept across a Home Assistant restart.

### v1.24.3 — no midday night-bridge buy when the sun fills the battery

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **The night bridge compared the afternoon sun with the whole night shortfall.** It now compares it with the room left in the battery when that is smaller, so a sunny afternoon fills the battery from solar instead of the grid.

### v1.24.2 — price settings no longer read "unavailable"

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **VAT, electricity duty and spot markup show *Included in the supplier price*** on the settings page when the supplier's price already contains them.

### v1.24.1 — settings screenshots

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Two screenshots of the settings page** in the [Screenshots](#screenshots) section: master switches and battery limits, and the optimiser and notification settings.

### v1.24.0 — sell in the evening, buy back in the night

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **The battery can sell at an evening peak and buy the energy back in the night** when that pays after losses and wear. The house's use until the buy-back stays in the battery.
- **A started sale runs to the floor**; sales no longer stop 0.5 kWh short.
- **Charge windows use the sustained charge rate at the battery's temperature**, so a cold battery gets a longer window.
- **The sale reason and the *Net arbitrage spread* sensor show the real sell-versus-buy-back margin**; the old figure gave values far outside any real margin.
- **New [Customisable](#customisable) and [Screenshots](#screenshots) sections.**

### v1.23.7 — EV mode on plug-in: Scheduled and restarts

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **A car plugged in again after a scheduled session starts in the default mode on connect.** Scheduled is kept only on the first plug-in after it is chosen.
- **A Home Assistant restart no longer resets the EV mode** as if the car had been plugged in.

### v1.23.6 — charger control documentation

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **The EVCC section recommends Solar AI's own charger control over OCPP 1.6 or FoxESS Modbus TCP**, with EVCC only for chargers that support neither.
- **Supported inverters:** the H3 Smart rows are verified with v1.23.5.

### v1.23.5 — EVCC house-load fixes and a FoxESS-only warning

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **EVCC mode no longer subtracts the car from house load twice**; house load read too low while a car charged.
- **All EVCC loadpoints are read**, not only the first.
- **Recommendation:** let Solar AI control the charger (embedded OCPP server or FoxESS Modbus charger). With a charger controlled by EVCC, choose Hybrid or EVCC as live data source; in FoxESS-only mode the car is learned as house use.

### v1.23.4 — clearer reserve-cap warning

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **The *Model health* warning for a reserve factor at its cap now names the cause and the setting that acts.** It used to suggest raising the cap, which is fixed, and pointed users at the *Reserve safety factor*, which no longer applies once nights are learned.

### v1.23.3 — documentation and tooling cleanup

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Documents are referred to by name** in the README and CHANGELOG instead of by file name.
- **The deploy script reads the Home Assistant token from `HASS_TOKEN`** only.

### v1.23.2 — peak cover for 17-21 h, complete overnight bridge buys

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Peak cover for 17-21 h.** Before the block, the battery is filled at the cheapest earlier price to the block's forecast use plus a learned cover for a heavy evening (the 90th percentile of how far recent evenings ran above the forecast).
- **A started overnight bridge buy now runs until the battery covers the night.** It used to stop just short and then restart in one-minute bursts.
- **A 17-21 h hour that starts below 30 % SoC is not learned as house load.** Use cut back because the battery is low no longer lowers the next day's forecast.
- **Today's plan includes the night bridge and peak-cover buys** expected to happen, not only the optimiser's own, and lists start times (`01:15`) instead of whole hours.
- **The trade savings card is now called *Trading gain*** and says it counts battery sales and cheap grid charging only.
- **Danish text for the quick setup step** and the *FoxESS Modbus not installed* message.

### v1.23.1 — house load history guard and a supported inverters table

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **A missing load reading after a restart was stored as 0 kW** in the hourly house load history. It is now skipped.
- **New [Supported inverters](#supported-inverters) section**, generated from `supported_inverters.json` by `scripts/render_readme.py`; a test fails when the two disagree.

### v1.23.0 — house load forecast from 28 days of measured history

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **House load is forecast from the measured hourly load of the last 28 days**, recent days weighted more, per weekday / weekend. In a backtest the evening forecast error fell by about 16 % in winter, where the previous moving average ran low, and was unchanged in summer.
- **Same-day correction from 15:00 to 20:00**: the rest of the day is scaled by how the last six hours compared with the forecast.
- **New sensor *House load forecast error (evening)*** scores the 17-24 h forecast every evening against the previous method.

### v1.22.2 — no grid charge for a PV+battery session running on sun

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **A PV+battery session is no longer planned for.** Its draw was reserved for two hours as a fixed load, so the optimiser bought grid power at midday while the sun covered the car and the battery was still charging. What the car takes from the battery now shows up in the live SoC at the next re-plan.
- **The plan is re-solved as soon as the car's mode or plug state changes**, instead of at the next 15-minute refresh.

### v1.22.1 — the grid tariff includes Energinet's system tariff, and all buy prices match Strømligning

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Energinet's system tariff (0.072 DKK/kWh in 2026) was missing** from Solar AI's own grid tariff, so *Nettarif denne time*, the price card, the price matrix and the savings tracking showed buy prices about 0.09 DKK/kWh low including VAT. The DataHub query now asks for the Energinet tariff codes directly and reads newest first.
- **A DSO tariff change was only found on the day it took effect.** The same query now finds the current tariff on any day.
- **Buy prices outside the optimiser left out the retailer's surcharge in Strømligning mode.** The price card, price matrix, logged charge price and savings now use the same per-slot price as the optimiser.
- **Elafgift default is 0.008 DKK/kWh**, the 2026 rate.

### v1.22.0 — the optimiser sees the whole solar forecast and the real evening drain

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Half the solar forecast was missing from the plan.** 30-minute Solcast periods were matched to 15-minute price slots by exact start time, so every :15 and :45 slot had no sun. Grid buys followed on days the sun would have filled the battery.
- **The plan drained the battery too slowly in the evening.** SoC was rounded to whole percent every 15 minutes, which turned most house loads into a flat 4 %/h. The optimiser now interpolates between SoC states.
- **Late-afternoon solar corrections were inflated by cloudy days.** Per-hour factors are now weighted by the forecast, so near-zero forecasts no longer dominate.
- **New Planned house use factor.** Plans as if the house uses more than learned (1.0-2.0x), so the optimiser buys more before expensive hours.

### v1.21.1 — no midday grid charge when the sun will fill the battery

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **The planner bought grid power on sunny afternoons with a PV-mode car plugged in.** It counted the car's learned afternoon draw as a fixed load that took the solar surplus, concluded the sun could not fill the battery above the battery-first threshold, and planned a Force Charge at the cheapest midday price. The Force Charge then took the surplus from the car, and the EV controller stopped it. The planner now models the car stopping below its minimum power (1.38 kW on the Modbus backend), which leaves the weak afternoon sun to the battery, and refuses a daylight grid charge while the sun alone fills the battery before sunset.

### v1.21.0 — resolve a dashboard you already have

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **`create_dashboard` takes an optional `url_path`.** Point it at an existing dashboard and the bundled layout is written there — resolved to your entity ids, navigation pointing at that dashboard, notification rows rebuilt from your own devices — so a hand-imported dashboard keeps its address and its place in the sidebar instead of being replaced by a second one at `/solar-ai`. The target must exist, and `force` is required since its contents are replaced.

### v1.20.2 — dashboard navigation and the mobile notification rows

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Nav buttons went to the wrong dashboard.** Every navigation target in the bundled YAML pointed at `/battery-arbitrage/…` while the integration creates the dashboard at `/solar-ai`, so they landed on the default dashboard. They are now rewritten to the url_path actually used.
- **The notification rows named the author's phone and tablet.** They are rebuilt from the companion apps this install has — one row per device, none if there are none.
- A hand-imported dashboard is still used exactly as written; see the CHANGELOG for the limitation.

### v1.20.1 — the EV countdown follows the charger, not our own command

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **"EV stops in 146s" while the charger read 0.0 kW.** The EV state machine decided whether a session was live from the current Solar AI last commanded, never from what the charger reported back, so a charger that paused on its own left the integration counting down a stop for a session that had already ended. It now requires the charger to confirm the session: an explicit stopped status counts at once, a zero-power reading after one control interval.

### v1.20.0 — the bundled dashboard adapts to your entity ids

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **The dashboard assumed one particular set of entity ids.** Ids differ between installs for three reasons: the device rename from Battery Arbitrage to Solar AI (Home Assistant never rewrites an existing id), the language the install was first set up in, and the device name on third-party entities such as the FoxESS inverter. The integration now resolves every id against your own entity registry when it writes the dashboard, using each entity's translation key, and takes FoxESS entities from your configuration. See [Dashboard entity ids](#dashboard-entity-ids).
- **A Repairs issue lists any dashboard entity that does not exist**, instead of leaving empty cards.

### v1.19.2 — a forced charge or export now holds

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **`force_grid_charge` and `force_export` lasted about five seconds.** They set the inverter mode, and the next decision tick recomputed it from price and reverted. Both now set a hold the decision loop honours, released by `restore_normal` or when the job is done — the battery full, or nothing left above the floor to sell.

### v1.19.1 — the charge button starts and stops, and no longer asks

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **One button for both halves of a manual grid charge.** The front-page button is now a Solar AI card that follows the operating mode: it starts a charge when idle and stops one that is running, with the label and icon changing to match. No confirmation dialog. It is disabled while the battery is exporting, since the cancel service would end that session too.

### v1.19.0 — manual charge button, cell temperature on the battery tile

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Start charging the battery** from a button on the front page — it calls `force_grid_charge`. (Replaced in v1.19.1 by a start/stop card.)
- **Cell temperature on the battery tile**, beside the state of charge and the floor, via the status card's new optional `battery_temp_entity`.

### v1.18.0 — the night reserve plans on Solcast's low estimate when the day is undecided

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **A confident forecast and an open one were treated the same.** Solcast publishes a 10th percentile beside every median; on a day whose cloud outcome is undecided it can be around a third of the median, while a settled day sits close to it. The dark-bridge reserve now plans a slot on the low estimate when it falls below 60% of the median, which affects how much is held back for the night and whether the overnight bridge buys rather than trusting tomorrow's sun. The optimiser's trade economics still use the median. No extra API calls; sources without a published percentile are unchanged.

### v1.17.2 — the dip hold no longer overrides the battery-first threshold

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **The car could charge below the Battery-first threshold.** The three-phase dip hold, which keeps a session alive through a passing cloud, treated the battery-first gate's zero as if it were a cloud dip and restarted the car at the three-phase minimum — reporting it as a dip. It now bridges only a zero caused by surplus falling below the three-phase floor.

### v1.17.1 — solar forecast totals were half the real figure

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Both solar forecast totals read low.** Slot energy assumed 15-minute slots, so a 30-minute forecast source halved them and an hourly source quartered them. This affected the grid-charge veto, the export net-need figure and the forecast sensors; the optimiser itself was never affected, which is why "rest of today" disagreed with the 24-hour figure. Slots are now weighted by their own duration.
- **The overnight bridge bought at midday with a day of sun ahead.** Its solar test compared 24-hour totals and subtracted the coming night's load from the sun meant to cover it. It now measures the solar surplus expected between now and the start of the dark bridge.

### v1.17.0 — the battery reaches sunrise

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **The overnight reserve ignored the inverter's own consumption.** Delivering house load costs the battery a steady overhead in the tens of watts more than the house meter shows. Over a long night that leaves the reserve several points of SoC short, and the battery hits the hardware floor before the sun returns. The dark-bridge reserve now includes it. The learned house-load profile was accurate and is unchanged.
- **Nothing bought the difference when the battery was short for the night.** The reserve only gates selling, and the optimiser's smallest charge is far larger than the gap, so the house imported the missing energy at the morning price instead. Solar AI now buys the shortfall in the cheapest slot before the next solar refill — and fills the battery instead when that price is in the day's cheapest quarter and the solar forecast is below the house's own 24-hour need.

### v1.16.1 — the car keeps its current when the limit has room

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **The Net import limit trimmed the car while headroom was unused.** The cap assumed 230 V per amp, while the car actually drew 10.3–10.4 kW at 16 A, so it throttled against power that was never drawn. It now sizes the car from its measured power per amp, falling back to the nominal figure whenever the measurement cannot describe the commanded current.

### v1.16.0 — the car respects the Net import limit, and Force Charge works alongside a Full-mode car

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **The EV charger is now throttled to keep total grid import within the Net import limit**, on both the OCPP and FoxESS Modbus backends. The house battery's grid charge yields first; the car is reduced only when the battery has nothing left to give, and pauses rather than being held at a minimum current that would break the limit.
- **Force Charge delivered 0 kW while a car charged in Full mode.** The Full-mode battery lock (max discharge current 0 A) also blocks Force Charge on the H3. The lock is now released while Force Charge is active and re-engaged before the inverter returns to Self Use, so the battery still never feeds the car.

### v1.15.3 — the battery charge throttles alongside the car instead of stopping

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Starting the car stopped a battery grid charge instead of throttling it.** The live setpoint already reduced the battery's share of the Net import limit when the car started, but the planner then counted the car twice and subtracted its grid draw from the battery's own charge rate. With a car drawing more than the battery's rate, that left nothing, and the planner cancelled the charge. It now takes the car off the grid headroom and caps the battery at whichever limit binds first, so the battery keeps charging at the reduced rate while the car runs.

### v1.15.2 — the planner now respects the battery-first rule

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **A restart could leave the inverter in a work mode nothing would correct.** The work mode was only written when the mode changed, and since the internal state resets to normal on restart, a restart whose first decision was also normal issued no write at all — leaving the inverter wherever it happened to be. A restart during a grid charge was seen to leave it in Back-up, which reserves the battery rather than using it for the house. The mode is now asserted once on the first decision after startup, so a restart mid-session resumes correctly instead of stranding the inverter.
- **The optimiser bought grid power that the sun was about to supply.** While the house battery sits below the Battery-first threshold the EV controller holds the car at 0 A, so the whole solar surplus reaches the battery — but the planner's model served the car first at every state of charge and had no knowledge of the threshold at all. With a car plugged in below the threshold it therefore concluded the battery could not fill from sun and bought grid power to finish the job. It now models both allocations and applies whichever the EV controller will actually use at that state of charge. Above the threshold nothing changes, because there the car genuinely does compete for the surplus.

### v1.15.1 — capacity measured from the right sensor, and the reserve built on the real hardware floor

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **The capacity learner was reading the wrong sensor** and came out about 10 % low. It integrated battery discharge *power* across 5-minute ticks; that sensor reports a rounded instantaneous value, so the integral misses whatever happens between samples. It now reads the inverter's cumulative discharge-energy counter, which is accumulated in hardware and needs no integration. Samples taken by the old method are cleared once on upgrade.
- **The overnight reserve sat on an assumed hardware floor of 20 %** rather than the inverter's real on-grid Min-SoC, which is commonly 10–13 %. Every computed export floor was therefore several points too high, holding back battery that was actually available. The reserve now sits on the value read from the inverter.
- **The decision reason said "Solar will fill battery" when the battery was simply full.** A full battery blocks grid charging regardless of the plan, and that hard blocker is now reported ahead of the heuristics.

### v1.15.0 — grid charging works again, and the optimiser stops confusing the export reserve with the battery's real floor

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Battery capacity is learned again — from ordinary discharge runs.** Capacity is the most load-bearing number in the model: overstate it and every SoC point looks bigger than it is, so the planner under-predicts how fast the battery falls and never sees a shortfall coming. The previous auto-learner read a BMS register that lagged reality and was retired; the remaining one only samples during a grid charge, so on an install that rarely runs one it never learns anything. The new learner measures energy out against the SoC it cost over a clean discharge run — nothing charging the battery, SoC falling, away from the BMS's non-linear ends — which an ordinary night supplies two or three times over. It takes the median of a rolling window and may only move capacity within ±50 % of the value you set, so it can refine your figure but never redefine your battery. Replayed against two weeks of recorded data it warmed up in three days and settled 21 % below the configured value, matching an independent measurement of the same period.
- **The Minimum arbitrage spread setting silently disabled grid charging.** The guard that protects against a broken price feed compared the whole day's price range against that setting — but the setting is a sell-side profitability preference, not a description of feed health. A Danish price day rarely spans more than about 1.3 DKK/kWh, so a spread set above the day's range could never be satisfied, and since the grid-charge decision depends on that guard, buying was switched off entirely: silently, every day, regardless of what the plan said or how cheap the window was. Raising the bar for selling stopped all buying. The feed-health test now uses its own small threshold; the setting still governs the export decisions it was written for, so selling behaviour is unchanged.
- **The optimiser's idle drift treated the battery as lossless.** When the battery was neither charging nor exporting, the model converted surplus solar into stored charge, and the house deficit into battery drain, at face value — with no round-trip loss on either leg, although the charge and export actions both priced theirs. Projections therefore ran optimistic in both directions: less overnight drain and more solar refill than the battery can actually deliver. Idle drift now uses the same efficiency split as the other actions.
- **The planner could not represent the battery below the export reserve.** The Minimum SoC (export) setting — raised further by the dynamic reserve, commonly to 55–70 % — was passed to the optimiser as if it were the point the battery stops discharging. It is not: it governs selling only, and the house keeps drawing down to the inverter's own on-grid Min-SoC. Any projection that dipped under the reserve was clamped back up to it and the shortfall booked as a grid import, so the plan predicted the battery sitting flat at the reserve overnight while it was really heading for its hardware floor. Two consequences: the predicted-SoC scorecard showed a large standing error against reality, and grid-charging was arithmetically unable to win — with both IDLE and CHARGE landing on the same clamped state, charging only ever added its own efficiency loss and degradation cost, so the optimiser idled through cheap overnight windows and met the morning peak on an empty battery. The optimiser now takes both floors: the export floor still gates selling and the exportable amount, while the physical floor bounds the state space and the value of retained charge. Energy between the two is counted as the usable house energy it is.

### v0.76.0–v1.13.11 — EV solar-following overhaul, curtailment harvest, and connection UI

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Solar+Battery mode now works as described (v1.13.10, v1.13.11).** The mode is meant to charge the car from solar and cover any shortfall from the house battery, but two separate faults meant it never did. It checked the battery against the *arbitrage export reserve* — a floor commonly sitting at 55-70 % once the dynamic reserve is active — rather than the inverter's own minimum, so on an ordinary day it refused to use the battery at all and behaved exactly like plain PV mode. Even when it did engage, it asked for only the single-phase minimum (~1.4 kW), and the phase-upshift decision reads a solar-only signal that deliberately excludes battery power, so it could never reach three-phase. Solar+Battery now targets the 4.14 kW three-phase minimum whenever the battery is above the inverter's own Min-SoC, with the battery supplying only the gap solar doesn't cover and solar tracking 1:1 above it. When the battery reaches that floor it stops contributing and the car continues on solar alone. Scoped to Solar+Battery only — plain PV, Full, and Locked are unchanged.
- **Three-phase PV mode could drain the house battery when export was price-blocked (v1.13.9).** With the battery near full and export blocked, the inverter's PV-limited flag held two independent gates open — the curtailment override's three-phase hold and the dip-bridge's fall-back suppression — so the car sat at the three-phase floor while solar dipped below it and the house battery quietly covered the difference, with grid import reading near zero throughout. Observed as roughly 5 % of house battery over half an hour. Both gates now yield once the battery is genuinely supplying the deficit.
- **Cool-down countdown shows the real stop time and ticks every second (v1.13.8).** The "EV stopping in X s" banner counted down from the full stop window regardless of whether the shorter dip-bridge dwell was going to end the session first, and only refreshed on each control cycle. It now shows whichever limit actually applies and counts down smoothly.
- **PV-mode battery-drain fix (v1.13.7).** During single-phase or OCPP-driven solar charging, if the sun dropped below the car's minimum for the full stop-confirmation window, the house battery would quietly cover the gap for up to three minutes — measurable as a few percent of house-battery loss over a cloudy afternoon. A short dip-bridge dwell now caps that period at 30 seconds: a brief cloud is still absorbed without stopping the session, but a real deficit triggers an immediate hard stop instead of the full stop_window drawn from the battery. The three-phase Modbus path already had this budget via the dip-bridge slider from v1.12.0; this brings the single-phase and OCPP paths to parity.
- **Curtailment harvest into the EV.** When the house battery is full and export is blocked or would sell at a loss, otherwise-throttled solar is pushed into the car at three-phase and held through brief cloud dips. Whether to spend a little battery/grid to hold three-phase through a dip is an economic decision — it bridges only when exporting would be a loss (or the inverter is genuinely curtailing) and throttles to single-phase otherwise, with anti-flap stickiness so the phase contactor isn't churned. A **three-phase dip-bridge** slider tunes how long a dip is bridged.
- **EV connection made visible.** An `EV connected` sensor now reports the real plug-in state on both the OCPP and FoxESS-Modbus backends, and the front-page status card's EV tile shows connection at a glance. A **default charge mode on connect** picker sets which mode a fresh plug-in starts in; a planned (scheduled) charge survives the car being plugged in rather than being reset to the default.
- **Custom EV schedule card.** The per-weekday charging schedules (Skema 1–4) moved to a first-party `solar-ai-schedule-card` with inline editing.
- **Solar-forecast learner fixed for partial curtailment.** When production is throttled (battery full, export blocked), the reduced output is no longer recorded as a forecast miss that would drag the learned accuracy factor down.
- **Optimiser refinements** — EV demand enters the plan as a headroom allocation rather than a probability cliff; the sell decision accounts for solar-funded battery refill, not just grid charges; the overnight reserve nets solar against house load per slot and uses a user-configurable forecast-error percentile.
- **Version sensor** — a diagnostic sensor shows the running integration version in the dashboard's Settings pane.
- **Robust solar forecast on restart.** After a Home Assistant restart where the solar source (e.g. the Solcast integration) finishes loading a moment late, the solar forecast now recovers within minutes instead of potentially running empty for up to an hour — so the optimiser and dynamic discharge floor are never left planning without solar.
- **Documentation refresh** (v1.13.4–v1.13.6). The README was reorganised (Overview moved directly under "What it does", a duplicated section removed) and its reference tables corrected and brought up to date with the current features (five EV modes, current phase-switch thresholds, config-flow price-area selection, the curtailment-harvest override, dip-bridge, and the EV-connected and version sensors).

### v0.67.0–v0.75.2 — first-party dashboard cards, total-savings counter, EV anti-flap tuning

Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **The dashboard no longer depends on any third-party Lovelace card.** Seven custom cards (`solar-ai-status-card`, `solar-ai-mode-picker-card`, `solar-ai-chart-card`, `solar-ai-grid-card`, `solar-ai-nav-card`, `solar-ai-view-card`, `solar-ai-entities-card`) ship inside the integration and register automatically — Mushroom, ApexCharts Card, Power Flow Card Plus, card-mod, and button-card are no longer required. Native HA cards (`entities`, `markdown`, `history-graph`, etc.) are used unchanged everywhere they're still the right fit.
- **Total savings counter** — a comprehensive savings figure (sell revenue plus everything avoided by not buying, i.e. solar self-consumption, battery arbitrage, and export) with a settable date range, alongside the existing arbitrage-only savings metric.
- **Three-phase switching threshold tuning** — the upshift threshold's dashboard-adjustable minimum was lowered from 5.0 to 4.5 kW, closer to the 4.2 kW downshift line while keeping a hysteresis band wide enough to avoid flapping.
- **Full-power (Hurtig) mode no longer drops to single-phase mid-charge** — the sustained grid-import guard added for solar anti-flap now exempts Full mode, whose intentional continuous grid draw was previously mistaken for a shortfall.

### v0.60.0–v0.66.1 — discharge-floor redesign, self-correction, and new controls

A run of changes that reworked the overnight reserve from a fragile self-learning margin into a robust, self-correcting design, and added several dashboard controls. Per-version detail is in the [CHANGELOG](CHANGELOG.md).

- **Battery capacity is now a dashboard setting** (*Batterikapacitet*) and authoritative for all the energy maths. The BMS-based capacity auto-learner proved unreliable on some hardware (a sticky kWh-remaining register drifted the estimate high) and was retired in favour of the value you set.
- **The dynamic discharge floor was rebuilt.** The old self-learning margin could ratchet to its cap — pinning the floor near 85 % and suppressing arbitrage — and was vulnerable to bad inputs. It is replaced by a deterministic reserve (predicted overnight need from the learned load profile and accuracy-corrected solar forecast) times a safety factor that adapts from the **measured overnight forecast error** (the 80th percentile over clean nights), clamped so it can never run away. A new **Reserve safety factor** control tunes it directly.
- **Hardware export-floor backstop.** While Force-Discharging, the inverter's own on-grid Min-SoC is raised to the export floor, so a stalled control tick can't over-discharge the battery; the original value is restored the moment selling stops (house self-use is never blocked).
- **The optimiser values retained overnight SoC at the avoided-buy price** instead of the lower sell price, so it no longer dumps the last of the battery at the end of its planning horizon.
- **Model-health monitor** (*Model health* sensor) — flags a learned model that has drifted, pinned at a safety limit, or whose predictions are persistently wrong, and auto-resets a clearly-broken learner.
- **Blocked sell hours** — a clickable 24-hour grid (and text field) to veto selling in chosen hours, without affecting solar export or self-consumption.
- Hardening: an unreliable (0 / unavailable) SoC reading no longer drives control or learning; the day-ahead plan is no longer over-ridden by reactive heuristics it already accounts for; grid-charge power is re-capped to live grid headroom every cycle; clearer EVCC setup docs.

### v0.59.13 — three-phase override + sub-5-minute phase switching

- The battery-full override — which charges the car from solar that would otherwise be curtailed when export is price-blocked and the house battery is full — now drives **three-phase**, reaching the full inverter output instead of the single-phase ~3.7 kW wall. It falls back to single-phase if the sun can't sustain the 4.14 kW three-phase floor.
- The FoxESS charger was found to accept a **1-minute** phase-switch interval (the documented 5-minute minimum is not hardware-enforced), so phase switching is far more responsive. Two new dashboard sliders — **Phase-switch interval** and **Override ramp step** — let you tune the timings.

### v0.59.11 — price matrix: two decimals and negative prices

- The buy/sell price matrix shows two decimals (`0.00`) and no longer clamps the sell price at zero, so negative-price hours are visible.

### v0.59.10 — curtailment recovery + full-power battery lock on the Modbus backend

- Two protections that previously worked only on the OCPP path now apply to the FoxESS Modbus backend: the car **recovers from the export-blocked + battery-full curtailment deadlock** (it draws the otherwise-wasted solar instead of stalling), and the **house battery is locked while charging in full-power mode** so the car is fed from solar and grid rather than draining the battery.

### v0.59.0–v0.59.9 — solar EV charging refinements + new controls

- An export-aware surplus signal (no more dumping solar to the grid while the car waits), prices that **survive restarts and failed fetches**, a date-correct "today's plan" card, smoother phase switching that no longer stalls on broken-cloud days, and two new dashboard controls: the **three-phase switch threshold** and the **charging current step** (1 / 0.5 / 0.1 A).

### v0.58.0 — EV control interval on the dashboard

- How often the EV controller re-evaluates and re-asserts the charger is now adjustable from the dashboard.

### v0.57.0 — FoxESS Modbus charger backend (single- and three-phase solar following)

- A FoxESS L11PMC can now be driven directly over **Modbus TCP** as an alternative to OCPP, which unlocks **single-phase charging** (~1.4–3.7 kW) for following small solar surpluses — below the 4.14 kW floor the three-phase OCPP path is stuck at. It switches up to three-phase (up to 11 kW) automatically when the surplus is large, by hysteresis (up ≥ 4.5 kW, down < 4.0 kW) gated by the charger's 5-minute suspend interval. **Single-phase is only available on the Modbus backend; OCPP is three-phase only.**
- The backend selector, charger IP, and an embedded-OCPP-server on/off switch are on the dashboard's Advanced setup page (and in Configure). The embedded OCPP server stays the generic path for OCPP chargers of any brand regardless of the selected backend.
- `sensor.solar_ai_lader_effekt` reports live Modbus power, per-phase currents, and the live vs target phase count. The solar-only battery-drain guard (0.54.0) applies to the Modbus backend too.

### v0.56.0 — more setup options in the dashboard

- Live data source, solar forecast source, buy-price mode, price area, and electricity product/provider are now dashboard selects (previously config-only), applied without a reload. A new **Advanced setup** dashboard page groups these plus diagnostics and a deep link to Configure.

### v0.55.3 — home-page navigation fix + polish

- Fixes a v0.55.2 regression where the home-page solar-forecast section pushed the page-navigation links off the bottom; the links are back at the bottom. The nav links are also larger and colour-coded per page for visibility. Dashboard-only.

### v0.55.2 — solar forecast on the home page

- The solar-forecast section (today/tomorrow expected production, the live forecast-correction card, and the 48-hour forecast chart) now also shows on the home dashboard view, not just the EV page. Dashboard-only.

### v0.55.1 — security hardening

- Defence-in-depth from a security review of the embedded OCPP server (an unauthenticated plaintext LAN listener) and the HTTP fetches: the OCPP server now caps how many distinct charge points it tracks (reconnects from a known charger are always allowed; a flood of new IDs is refused) to bound memory; the price/EVCC/forecast fetches refuse response bodies over 8 MB; and the README documents that port 9000 must stay on a trusted LAN. Nothing is internet-exposed by default. A charge-point-ID allowlist and optional OCPP Basic-Auth remain tracked as follow-ups.

### v0.55.0 — friendlier onboarding

- The setup wizard now offers a **quick setup**: when your FoxESS Modbus entities are all auto-detected, it collapses the entity-picker screens into one confirm-and-go form that only asks for what can't be detected (battery capacity, grid company, currency), with a "Customise advanced settings" toggle for the full per-entity wizard. If something can't be detected, the full wizard is used automatically. Setup also **pre-checks the FoxESS Modbus prerequisite** and aborts with clear guidance if it's missing, **defaults the solar forecast to Forecast.Solar** (no account needed) when nothing else is detected, and shows a **one-time post-setup health summary** confirming SoC / solar / price are reading. Also fixes a latent `KeyError` (`evcc_url`) that would have affected fresh FoxESS-only installs.

### v0.54.0 — solar-only EV charging no longer drains the house battery

- In PV (solar-only) mode the EV could keep charging at the charger's 4.14 kW hardware minimum (6 A, 3-phase — it can't go lower) while solar surplus was well below that, with the house battery silently covering the gap (observed: ~1.2 kW surplus, EV at 4.1 kW, battery discharging ~3.2 kW). Cause: the battery-full override that harvests curtailed PV into the EV judged spare PV by grid import only, and grid import stays ~0 when the battery covers the draw — so it never backed off. The override now also reads house-battery discharge: if the battery is discharging to cover the EV, it yields and PV mode's normal "surplus below minimum → stop" takes over. Solar-only mode no longer pulls from the house battery.

### v0.53.0 — discharge floor no longer dissolved by token grid-charges

- A week of live data showed the discharge floor still letting the battery drain to ~11% overnight: it sized the reserve as "house load until the next refill" but treated *any* planned grid-charge as a full refill, so a token charge (one case ran 10 minutes) collapsed the whole reserve and let the evening export sell the SoC the house needed for the night. Now only solar covering the house ends the dark bridge; a planned charge is credited for the energy it *actually* returns (sustained charge rate × planned hours) and netted off the reserve. A short charge offsets almost nothing (the floor stays high enough to protect the night); a genuine multi-hour cheap charge offsets a lot (more can be exported). The charge credit uses a new continuously-learned *sustained* charge rate (the mean of observed charge power per temperature bucket, rather than the p90 peak, which over-credits). The reserve is driven entirely by learning inputs — solar forecast, house-load profile, capacity, efficiency, sustained charge rate and the self-correcting margin — with no fixed rate assumptions, so it adapts across days and seasons. The learned margin is reset once on upgrade (it had ramped up while fighting the old broken bridge).

### v0.52.0 — dynamic discharge floor no longer drains overnight

- The dynamic discharge floor was counting cheap overnight grid-price windows as battery "refills", so its reserve only had to bridge the house to the first cheap hour instead of to the next real energy arrival. On nights without a planned grid-charge, evening export emptied the battery to that too-low floor and Self-Use then drained it close to empty before dawn. Now a slot counts as a refill only when solar actually covers the house load, or the optimiser has planned a grid-charge for that slot — a cheap price alone no longer shortens the bridge. A dawn margin keeps the thin shoulder around sunrise from ending the bridge early, the self-learned safety margin is now raised in proportion to how far below comfort the battery actually fell (with a higher ceiling), and the previously-learned margin is reset once on upgrade. The floor still governs export only.

### v0.51.2 — dashboard width fix on all pages

- Every dashboard page now wraps its content in a `custom:mod-card` width cap (the EV page already did). This replaces the card-mod `:host`-on-a-bare-stack trick that intermittently failed after a restart and left pages stretched full-width.

### v0.51.1 — auto-dashboard finalise-on-restart

- An auto-created dashboard works immediately but isn't listed under *Settings → Dashboards* (so it can't be edited/removed there) until the next Home Assistant restart — a limitation of HA not exposing its live dashboards collection to integrations. The integration now raises a notification telling you to restart once to finalise it; after that it behaves like any normal dashboard.

### v0.51.0 — automatic dashboard setup + sell-price matrix

- The dashboard now ships inside the integration and the setup wizard can **create it for you** (opt-in, on by default) at `/solar-ai` in your HA language — no manual raw-config paste. A `battery_arbitrage.create_dashboard` service does the same for existing installs (`force: true` to refresh). The custom Lovelace cards still need a one-time HACS Frontend install — and the integration now raises a **Repairs** issue naming exactly which cards are missing (clears once installed).
- A **sell-price matrix** on the Prices page, directly below the buy-price matrix: the hourly export price for today and tomorrow, colour-coded so green = a high (good) sell price and red = low.

### v0.50.1 — EV page width fix

- After v0.50.0 added the weekday toggles, the larger EV / OCPP page rendered full-width because card-mod's `:host` max-width style stopped applying to the bare stack. The page content is now wrapped in a `custom:mod-card` so the 1000 px width cap holds reliably, matching the other pages. Dashboard-only.

### v0.50.0 — per-schedule weekday selection in the GUI

- Each EV charge schedule (1–4) now has seven weekday on/off toggles (Mon–Sun), so you can pick exactly which days a charge plan runs — e.g. charge 02:00–05:00 on Monday, Tuesday and Friday only — entirely from the dashboard. New schedules still default to Mon–Fri; the resolver honours per-day activation including windows that wrap past midnight.

### v0.49.0 — clearer no-trade wording + disk-space alarm

- **No-trade-day wording.** When the optimiser finds nothing worth doing (prices too flat to clear the spread, battery already covered by solar), the daily plan now says so explicitly instead of a bare "none · none" that read like an error.
- **Disk-space alarm.** New `disk_free` sensor (free GB + % on the partition HA runs on) and `disk_low` problem binary_sensor, with a GUI threshold (default 10% free) and an optional mobile push. Aimed at Pi/SD-card installs. See [Disk-space alarm](#disk-space-alarm).

### v0.47.5–v0.48.1 — execution fixes, net balance, price matrix

- **Export/charge execution fixes (v0.47.5–v0.47.7).** The optimiser's planned charge/export wasn't reliably executing: the in-progress 15-minute slot was dropped from the plan (so the current interval matched nothing), export used FoxESS "Feed-in First" (which only routes solar, never discharges the battery) instead of "Force Discharge", the force-charge/-discharge power setpoints wrote watts into kW fields (so they ran at full power, ignoring the grid-headroom cap), and a cold plan right after a restart was cached for ~15 min. All fixed — the battery now actually performs arbitrage export.
- **Net grid balance (v0.48.0).** New `import_cost` sensor (all grid import — house + battery charging) and `net_grid_balance` sensor (export income − import cost), with a net-balance card beside export income on the Prices page. `export_income` remains gross export.
- **Buy-price matrix (v0.48.1).** New `price_forecast` sensor (hourly, timestamped buy/sell prices over today + tomorrow) and a colour-coded price-matrix card on the Prices page, so upcoming buy prices are visible at a glance (green = cheap, red = expensive).

### v0.47.0 — receding-horizon planning + dynamic discharge floor

Two changes to how the optimiser reserves and times battery use:

- **Receding-horizon planning.** The DP plan now re-solves every 15 minutes (and on restart / daily tariff refresh) instead of once per day, so it picks up tomorrow's day-ahead prices when they publish (~13:00) and tracks the live SoC and solar through the day. Previously a plan made in the morning was used unchanged for ~24 hours.
- **Dynamic self-learning discharge floor** (new `Dynamic discharge floor` switch, default off). When on, the export floor is the SoC needed to run the house until the next refill — sunrise solar or a cheap grid window — times a self-learned safety margin, instead of a fixed value. A short bridge lets it export more; a long night with no cheap window holds enough to avoid expensive overnight imports. The margin self-corrects daily from whether the reserve actually lasted. The `effective_floor` sensor shows the floor in effect.

### v0.46.0 — weekday/weekend house-load split

The learned house-load profile is now split into weekday and weekend curves, each learned separately and selected per slot by the slot's date (so a 48-hour horizon spanning the weekend uses the right shape). Both seed from the previous combined curve on upgrade. Tariff handling (seasonal + time-of-day, from EDS DatahubPricelist) was reviewed and already correct, so no tariff change was needed.

### v0.45.0 — session-aware EV demand

The optimiser used to model EV load as an hour-of-day probability. When the car is plugged in and in a forced-draw situation (actively charging, fast/pv+battery mode, or EVCC now/minpv), it now treats the next 2 hours of EV demand as near-certain — the live charge power — and won't grid-charge the house battery against it. Beyond that window the learned hourly model resumes. Pure-PV charging is unaffected (already handled by the solar→EV dynamics). The reserved demand shows as the `dp_session_demand_kw` attribute on the `ev_target_kw` sensor.

### v0.44.0 — probabilistic solar in the optimiser

The DP optimiser can now plan against a configurable percentile of each hour's observed solar forecast/actual ratio instead of the fixed median. A new `Solar confidence` control (10–90 %, default 50) sets the percentile; at 50 it equals the median, so the default is identical to 0.43.0 with no behaviour change. Lowering it makes the planner assume more conservative solar — grid-charging more readily in cheap windows and avoiding over-exporting battery it will need on a cloudy day. Builds on the 0.43.0 percentile groundwork; pair it with the `prediction_accuracy` scorecard to measure the effect before and after.

### v0.43.0 — prediction scorecard + solar-forecast percentiles

Observability groundwork for more precise decisions; no behaviour change. The optimiser's predicted battery SoC is now logged against the realised SoC every 15 minutes, surfaced as a `prediction_accuracy` sensor (rolling 7-day SoC mean-absolute-error, plus 30-day MAE, solar-forecast MAPE, and the predicted-action mix). The per-hour solar `(forecast, actual)` buckets are also exposed as P10/P50/P90 of the actual/forecast ratio. Together these give a measured baseline so a later release can switch export/charge sizing to a conservative solar percentile and prove the improvement on real data rather than assuming it. (v0.46.1 hardened the scorecard against restart artifacts — it skips a 15-minute warm-up after each restart so the cold optimiser plan doesn't inflate the error metric.)

### v0.42.0 — export-income tracking

A new `export_income` sensor (`sensor.solar_ai_eksport_indtaegt`) accumulates the running revenue from exported energy (`feed-in kWh × export price`, integrated each coordinator tick) and exposes period totals as attributes: `today`, `last_7_days`, `last_30_days`, `this_month`, `this_year`, plus a `daily` list. The Prices page gains a period-totals chip row and a daily-income bar chart. Because the sensor is `monetary` + `total_increasing`, it can be added to Home Assistant's **Energy dashboard** (Settings → Dashboards → Energy → *Individual devices* / *Grid* gas-and-cost), giving an arbitrary from/to date picker and daily/weekly/monthly breakdowns for any period. See [Export income](#export-income) below.

### v0.41.0 — bilingual user-facing text

The EV-controller status reasons and push notifications now follow Home Assistant's configured language — Danish on a Danish HA, English everywhere else. Combined with the translated English dashboard (v0.40.7), an English install is now fully English; a Danish install is unchanged.

### v0.40.1–v0.40.7 — dashboard fixes + OCPP reliability

A run of fixes and a hardening pass on top of the v0.40.0 redesign:

- **Energy-flow card** — corrected the battery flow direction, slowed the flow-dot animation, kept the EV branch always visible, switched the buy/sell tiles to live current-price sensors, added a battery-temperature chip, and a stop-window countdown chip shown while solar charging winds down. (v0.40.1, v0.40.6, v0.40.7)
- **Solar-mode cool-down (v0.40.7)** — when PV surplus drops below the minimum, the EV now eases to the *minimum* rate during the stop-window hold instead of the last (higher) rate, minimising battery/grid draw while it waits to see if the sun recovers.
- **English dashboard (v0.40.7)** — `dashboard_en.yaml` rebuilt to mirror the Danish layout, fully translated (entity IDs unchanged).
- **EV charge-rate enforcement (v0.40.2)** — after an OCPP reconnect the charger could drop its charging profile and free-run at full current (pulling from the house battery). The controller now re-asserts the commanded limit at least every 60 s, and only caches a rate once the charger replies `Accepted`.
- **Session recovery (v0.40.3)** — a stale `session_active` flag left by a reconnect could wedge the charger in `Preparing` with no charging starting. It's now cleared on `Available`/`Preparing` and on boot.
- **OCPP hardening (v0.40.4–v0.40.6)** — an `ocpp_diagnostics` sensor exposing the embedded server's internals (session, transaction, last command results + ages, MeterValues age, a rolling event log); verified/retried `SetChargingProfile`; a desync watchdog that auto-heals a charger that won't deliver (TriggerMessage re-sync, then a connector-availability cycle); a `GetCompositeSchedule` read-back; and unit tests for the charge-point behaviours.

### v0.40.0 — dashboard redesign + capacity/ramp learning

The Danish dashboard was rebuilt into a single cohesive-style screen: one centered column with the master controls, current prices, a `power-flow-card-plus` energy-flow diagram, a Charge-mode selector, and the 24 h chart, with the five detail pages moved to subviews reached from a bottom navigation row. New dashboard prerequisites at the time: `power-flow-card-plus`, `card-mod`, `button-card` (superseded as of v0.75.0 — the dashboard is now fully first-party, no third-party cards required).

This release also bundles two integration features first added in v0.39.21: **battery capacity is auto-detected from the BMS** (`Σ bms_kwh_remaining / SoC`, sampled in the 15–85 % mid-range) so it no longer depends on a grid-charge cycle; and an **active ramp during the battery-full override** steps the EV up 1 A at a time while grid import stays low, so the charger finds the real PV ceiling instead of staying at minimum. The v0.39.20 priority-gate fix (only block the EV from *starting*, not while already charging) is included as well.

### v0.39.x — pricing accuracy, FoxESS-mode parity, and EV-controller hardening

Released over 2026-05-26 → 2026-05-27 as a chain of small fixes. The latest release in the chain is the version HACS will install. Earlier v0.39.x tags exist in the release history for traceability but are superseded.

**Pricing accuracy (v0.39.6, v0.39.8, v0.39.13).** Three independent fixes restored the buy-price computation to the value retail customers actually pay:

- `stromligning.fetch_prices` cache key collapsed all four 15-min slots per hour into one key (last-write-wins meant only the `:45` quarter survived). Now keyed at 15-min resolution with an hour-aligned fallback for products/dates where Strømligning returns hourly entries. (v0.39.6)
- DSO tariff fetch summed all of a DSO's parallel tariff bands (Dinel publishes seven — tier-A high/low, tier-B spreed/high/low, tier-C residential <100/>100). The existing `require_all_prices` + `require_varying_prices` filters kept six of them after profile-dedupe. Added a `note_substring` filter; the coordinator passes `"Nettarif C"` to restrict to the residential C-time band. Energinet `ENERGINET_TARIFF_CODES` widened from `{"40000"}` to `{"40000", "41000"}` (Systemtarif was missing entirely). Combined network tariff at hour 10 today went from 0.336 (wrong) to 0.2073 (matches the Strømligning breakdown sensor to 4 decimal places). (v0.39.8)
- Daily tariff-schedule refresh used to commit a partial fetch (one of DSO or Energinet returning empty) into the cache and lock that 24-hour-stale state for a full day. New guard checks that both fetches returned non-empty data before overwriting; otherwise keeps the previous good cache and advances the refresh timestamp by less than the full TTL so the next retry fires after ~10 minutes. (v0.39.13)

**EV controller — four related fixes (v0.39.10, v0.39.11, v0.39.12, v0.39.15).**

- `ev_charging_now` and `ev_charging_solar` were derived purely from the EVCC `loadpoints` array. In FoxESS-only mode (no EVCC poll) `loadpoints = []`, so both flags reported `False` regardless of what the EV was actually doing. `binary_sensor.solar_ai_ev_oplader_solenergi` was permanently off for FoxESS-only users, and the optimizer's "hold the battery for the EV" guard against `should_export` was never engaged. Same backfill pattern as the v0.28.0 fix for `ev_charge_power_w`: when loadpoints is empty, derive from the embedded OCPP server's draw + `_ev_effective_mode`. (v0.39.10)
- Anti-flap state-name flapped CHARGING ↔ COOLING every 20-30 s when solar surplus oscillated within ~100 W of `ev_min_charge_kw` under variable cloud cover. Verified live from `sensor.solar_ai_ev_status` history: 50+ state transitions in 30 minutes while the charger drew at a steady 6 A throughout — the state name was flipping while the EV kept charging. Root cause: the v0.38.3 stop-recovery guard debounced COOLING → CHARGING but the CHARGING → COOLING entry was immediate. New `EV_COOL_ENTRY_SECONDS = 10` mirror requires sustained below-min before flipping state. (v0.39.11)
- Curtailment probe (v0.36.2) and start_window (60 s default) were both 60 seconds and raced at T=60 s; the probe almost always expired before the start_window completed and the EV never started. Probe ends → synthesised solar disappears → `target_amps = 0` → `_apply_ev_time_window` returns 0 → 15-minute cool-down. From outside the probe feature looked broken. New `probing` kwarg on `_apply_ev_time_window` bypasses start_window when the probe is in flight; the probe is itself a confidence signal (fires only when the inverter explicitly reports PV throttling AND a Solar AI price-floor block is open). (v0.39.12)
- Probe trigger gate broadened from `pv_curtailed AND floor_active` to `pv_curtailed AND (floor_active OR battery_near_full)`. v0.38.2's `floor_active` gate excluded the most common non-price-floor curtailment case — battery full on a bright day, MPPT throttling because there's nowhere to put the PV. The EV is exactly the right sink for that. Same change broadens the solar-accuracy learner's `curtailed=` signal from `floor_active` alone to `floor_active OR mppt_curtailed` so battery-full curtailed days no longer poison the per-hour Solcast factor. Grid-side faults (where the AC bus would reject the EV too) remain excluded because `battery_near_full` happens to also exclude them. (v0.39.15)

**OptionsFlow cleanup (v0.39.7).** v0.38.0 moved EV schedules into the dashboard but the OptionsFlow step that asked users to link HA `schedule.*` helpers per EV mode was never removed. Step retired; `ocpp_settings` now routes directly to `entities`. Legacy `CONF_EV_SCHEDULE_LINKS` data is preserved in entry.data — the coordinator's one-time migration path at lines 604–662 still runs on pre-v0.38.0 setups.

**Tooling (v0.39.9).** `deploy.py`'s `DASHBOARD_YAML` constant had pointed at a legacy backward-compat mirror (`battery_arbitrage_dashboard.yaml`) that had silently drifted from the canonical `dashboard_da.yaml`. Repointed to the documented canonical file; the legacy mirror is deleted.

**Smaller patches.** v0.39.0 added an opt-in auto-Full mode that promotes the EV to `Full` while spot price is ≤ 0 and reverts when the price-floor block closes. v0.39.1 normalised Strømligning cache keys to handle ISO-format variations (`+00:00` vs `.000Z`). v0.39.2 added `binary_sensor.solar_ai_eksport_stop_aktiv` so dashboards can render a conditional chip while the price-floor block is open. v0.39.3 fixed an `UnboundLocalError` introduced by v0.39.0. v0.39.5 corrected the nesting level the buy-price-breakdown sensor used to read Strømligning's `entry.price.total` and `entry.details`. See the [CHANGELOG](CHANGELOG.md) for per-version detail.

### v0.38.x — EV scheduling on the dashboard + curtailment-probe refinements

- **Native EV scheduling, owned end-to-end by the integration.** v0.38.0 drops the dependency on HA's `schedule.*` helper integration. Schedule data lives in `coordinator._stored["ev_schedules"]` and is edited entirely from the dashboard — no Settings → Helpers detour, no Configure-flow step. Four slots per install with mode (PV / PV+Bat / Full), enabled toggle, start/end times (native HA time picker), and per-weekday chips. New services: `add_schedule_slot`, `remove_schedule_slot`, `toggle_schedule_day`, `set_schedule_days`. Migration imports any pre-existing `ev_schedule_links` automatically; the old `schedule.*` helpers stay around but are no longer read.
- **Curtailment-probe trigger fixes.** v0.38.1 dropped the `battery_near_full` precondition that was falsely blocking the probe when the battery had drifted a few percent (car-swap mid-curtailment, post-cloud restart). v0.38.2 added a `_current_floor_block is not None` gate so the probe is now coupled 1:1 to the user's price-floor feature — fires only during price-floor blocks, ignores rare non-price-floor curtailment cases that the EV couldn't help with anyway. Added a 15-minute cool-down after a failed probe (MPPT didn't lift) so grid-import waste is capped.
- **Stop-window stuck-in-COOLING fix.** v0.38.3 made the stop timer require ≥ 10 s of sustained surplus above min before clearing, so 50–200 W noise blips on borderline surplus no longer keep the controller perpetually "about to stop" while the charger holds at minimum from solar. Telemetry override during cool-down hold reports the actual commanded power (`target_kw`) and an honest reason ("oplader fortsætter ved minimum… i nedkøling") instead of `target_kw = 0 / "stoppet"`.

### v0.37.x — OCPP transaction recovery + EV schedule modes on the dashboard

- **OCPP transaction tracking survives HA restarts.** Multi-restart sessions used to lose the active `transactionId`, leaving Solar AI unable to send `RemoteStopTransaction` — the charger kept drawing while the integration thought IDLE. v0.37.0 adds three coordinated recovery paths: live capture of `transactionId` from every `MeterValues` frame (with drift detection), persistence of session state alongside vendor/model metadata, and `TriggerMessage(MeterValues)` on reconnect so a fresh frame arrives within ~2 s.
- **`battery_arbitrage.force_stop_charger` service.** Brute-force escape hatch for runaway sessions — walks candidate transaction ids (user-supplied → tracked → 1 → 0) and sends `RemoteStopTransaction` for each. Most chargers stop the only active transaction regardless of the id supplied.
- **Per-slot EV schedule mode selects.** Each configured `ev_schedule_link` gets its own `select.solar_ai_skema_N_tilstand` entity on the EV/OCPP tab. Options: PV / PV+Bat / Full. Edits persist to coordinator storage; `_resolve_effective_ev_mode` prefers storage over the link dict's seeded mode. Mode changes no longer require reopening Configure.
- **Schedule provisioning services.** `battery_arbitrage.add_schedule_slot` creates a `schedule.solar_ai_skema_N` helper + adds a link; `remove_schedule_slot(slot)` deletes the helper + unlinks. The dashboard layout grouping (master selector + slot cards + edit-schedule popup) ships in a follow-up Lovelace push.

### v0.36.x — inverter-driven EV curtailment + 15-second card refresh + EV scheduling Phase A

- **Curtailment trigger reads the inverter, not the forecast.** v0.36.2 replaces the v0.30.1 forecast-substitution heuristic with a direct read of FoxESS reg `49251` ("PV Power Limited Flag"). When the flag is set and the house battery is at/near its max SoC, a 60-second probe synthesises just enough solar in the surplus calculation to guarantee `ev_min_charge_kw` of EV demand. MPPT lifts to deliver real PV; after the probe ends the live solar reading takes over. No forecast in the EV trigger path. Catches grid-operator and battery-full curtailment in addition to the price-floor case.
- **15-second default fast-poll.** v0.36.0 dropped `DEFAULT_FAST_POLL_SECONDS` from 30 to 15. Lovelace cards driven by integration sensors (price stack, savings, EV status, surplus, plan, charger live values) now refresh in 15 s. Migration bumps existing entries from 30 → 15 only when they were on the old default.
- **EV scheduling Phase A.** Master mode select got a fifth option (`Scheduled`). When active, the coordinator resolves each tick by walking a configured list of `schedule.*` helpers → EV mode links, with a configurable fallback. Schedule helpers are created via Settings → Helpers → Schedule and linked from the options flow.
- **`_open_floor_block` name-clash fix.** Pre-existing v0.30.1 bug where an instance attribute shadowed a method of the same name, surfacing as `setup_retry` when the export floor was active.

### v0.30.x — v0.35.x — buy-side pricing, country picker, retail integrations

- **Strømligning (DK) retailer pricing.** New `stromligning.py` transport module with bundled offline supplier snapshots, sell-side company picker, USE_MANUAL_OVERRIDES toggle for diagnostics.
- **Country picker (DK / UK) + Octopus Energy (UK).** New `octopus.py` module with bundled product catalogue + region (GSP letter A–N). Sell-side support deferred (UK users keep the manual seller-fee slider).
- **Configurable DK price area + tariff fetch.** DK1 / DK2 dropdown, separate toggle for the Energi Data Service DatahubPricelist fetch. Previously hard-coded in `const.py`.
- **EV battery-lock follows real power draw.** v0.30.1 — battery-lock now triggers on `ev_current_kw > 0.3 kW` rather than mode flag alone, so an overnight session driven by the car's own timer correctly engages the lock when the car actually wakes up.
- **Solcast HA integration units fix.** v0.29.1 — modern Solcast v4.x reports `pv_estimate` as kW (power), not kWh per period. Auto-detected by comparing `max(detailedForecast)` against the peak_forecast sensor.

### v0.28.x — production hardening after first weeks of live operation

- Solcast HA integration supports both `today` and `tomorrow` entities; optimiser plans against a full 48-hour PV horizon (previously 24 h).
- Intra-hour short-term solar correction (v0.28.6): per-tick residual tracking compares actual PV to the matching Solcast 15-min slot, computes a rolling ratio over the last 4 closed slots, and applies the correction with linear decay over a 2-hour horizon on top of the existing 4-day per-hour accuracy factor.
- 48-hour solar forecast chart on the EV / OCPP tab. Two series: raw Solcast (columns) and the per-hour adjusted forecast the optimiser uses (line). Includes today-remaining-kWh and tomorrow-expected-kWh totals.
- EV charge session log with per-tick grid vs solar energy split. Each completed session records start, stop, duration, total kWh, energy from solar surplus, and energy from grid. Rendered as a history table on the Logs tab.
- Bug fixes: lader_effekt now zeros on session end; cool-down restart works from any plugged-in OCPP state; ARMING timer clears when surplus drops below minimum; EV charge power is subtracted before house-load learning; live anti-flap countdown computes against a fixed-target timestamp.

See the [CHANGELOG](CHANGELOG.md) for the per-version detail.

### v0.27.x — embedded OCPP server and EV charge controller

- Built-in OCPP 1.6 server. The charger connects directly to `ws://<ha-ip>:9000/<cpid>/`. No separate `lbbrhzn/ocpp` HACS integration required.
- Four EV charge modes: Locked, Solar-only, Solar+Battery-to-minimum, Full power (with house-battery discharge lock).
- Time-based anti-flap windows (configurable start / stop) and amp-step rate limiting to stay within charger and breaker tolerances.
- Persistent charger metadata across HA restarts; `TriggerMessage` on reconnect.

### Configuration reference

The [configuration reference](docs/CONFIGURATION.md) lists every slider, switch, and setup field with the value range and effect.

---

## Features

### Arbitrage engine

| Item | Detail |
|---|---|
| Optimiser | Backward-induction dynamic programming. 15-min slots over 24–48 h. SoC state at 1% resolution. CHARGE / EXPORT / IDLE actions. |
| Multi-cycle planning | Handles `charge at 02h, export at 11h, charge again at 14h, export again at 19h` correctly. Simple threshold logic cannot. |
| Buy price | `(spot + retailer markup + DSO tariff + Energinet tariff + elafgift) × VAT` |
| Sell price | `spot − seller-side fee − indfødningstarif (DSO + Energinet, auto-fetched)` |
| Minimum spread | Export only when `sell_price − cheapest_recharge_cost / efficiency ≥ min_spread`. Default 1.00 DKK/kWh, configurable 0.10–3.00. |
| Minimum export price floor | Hard floor below which the export limit register is set to 25 W, blocking both battery and solar export. Default 0.00 (blocks only negative or zero prices). |
| Export power cap | Optional cap on battery discharge during export (0–10 kW). Default 0 (no cap). |
| Negative-price grid charge | When the buy price drops to ≤ 0 DKK/kWh, grid charging starts regardless of spread or EV schedule. |

### Price stack

All components are live-configurable number entities:

| Component | Default | Range |
|---|---|---|
| Buy-side VAT | 25% | 0–50% |
| Seller-side fee | 0.00 DKK/kWh | 0.00–0.50 |
| Spot price markup (retailer add-on) | 0.00 DKK/kWh | 0.00–0.50 |
| Elafgift | 0.008 DKK/kWh | 0.00–3.00 |
| Min. export price floor | 0.00 DKK/kWh | 0.00–2.00 |

### Network tariff integration

- Hourly DSO time-of-use tariffs are fetched from the Energi Data Service DatahubPricelist API by GLN number, refreshed daily.
- Energinet system and transmission charges (code `40000`) are fetched daily.
- The DSO feed-in production tariff (e.g. Nettarif indfødning C, code `TC_IND_03`) and Energinet production tariff (code `40010`) are auto-fetched and deducted from the export price.
- DSO is set in *Settings → Solar AI → Configure → Grid operator*. Dinel (Jutland/Fyn) is wired now; additional DSOs are added in `const.py`.

### Solar forecast

| Item | Detail |
|---|---|
| Sources | EVCC (Solcast under the hood), Solcast HA integration (today + tomorrow entities), Forecast.Solar HA integration, Auto (fallback chain) |
| Per-hour accuracy correction | Rolling per-hour-of-day factor in [0.3, 1.5]: the forecast-weighted median of actual/forecast (v1.22.0). Applied inside the optimiser. |
| Intra-hour correction (v0.28.6) | Per-tick residual tracking; `_st_solar_factor = mean(actual / forecast over last 4 closed 15-min slots)`. Applied with linear decay over 2 h on top of the per-hour factor. |
| Net surplus | Predicted house load subtracted from forecast PV to compute available kWh for the battery. Grid charge skipped when solar will fill the battery. |
| Planner sun-fill rule (v1.21.1) | During daylight the optimiser does not plan a grid charge when the sun alone fills the battery before sunset. The car is not part of the plan (v1.31.2): what it takes from the sun or the battery shows in the live SoC, and the plan is re-solved from it every 15 minutes. Buys at a negative price, overnight buys and the night bridge are unaffected. |

### House load model

| Item | Detail |
|---|---|
| Per-hour forecast (v1.23.0) | Weighted mean of the same hour on the same day type (weekday / weekend) over the last 28 days of measured load, each day weighted by 0.5^(age / 7 days). An hour with fewer than 3 days of history uses the exponential moving average below. |
| Same-day correction (v1.23.0) | From 15:00 to 20:00 the rest of today is scaled by the square root of measured / forecast load over the last 6 hours, clamped to 0.5-2. |
| Low-battery peak hours (v1.23.2) | An hour from 17:00 to 21:00 that starts below 30 % SoC is not recorded, so use reduced because the battery is low does not lower the forecast. |
| Peak cover (v1.23.2) | Before 17:00 the battery is bought up, at the cheapest earlier price when the block's average still beats it after battery losses and wear, to the 17-21 h forecast plus a cover: the 90th percentile of how far each of the last 28 evenings ran above the forecast (0 until seven evenings are recorded). Requires the dynamic discharge floor. Since v1.31.3 it counts only what a buy now can still add at 17:00, and waits until the sun is done when that is cheaper than buying now and selling the sun the buy pushes out. |
| Evening scorecard (v1.23.0) | The 17-24 h forecast is logged at 17:00 for both the current method and the moving average, and scored after midnight. Shown by the *House load forecast error (evening)* sensor. |
| Per-hour fallback | 24 slots, ~8-day exponential moving average per slot |
| Short-term mean | 2-hour rolling average |
| Long-term mean | 28-day rolling average |
| Vacation detection | If load drops below 25% of 28-day baseline for ≥ 4 hours, the model switches to a conservative estimate. |
| Outlier guard | Two-layer: physical ceiling at `grid_max_kw`, soft cap at 5× current estimate once warm. |
| EV-subtracted (v0.28.0) | Active EV charge power is subtracted before learning, so leaving a car plugged in does not inflate the predicted 24-h house load. |

### EV-aware scheduling (requires EVCC live data mode)

EV-aware features run in EVCC and Hybrid live-data modes. In FoxESS-only mode they are inactive (probability stays at 0).

| Item | Detail |
|---|---|
| Charging detection | Based on actual EV charge power, configurable 500–10000 W (default > 3000 W). |
| Hourly probability | Exponential smoothing over ~8 days. Shown on the dashboard; since v1.31.2 it does not affect battery buying. |
| Max charge rate | ~20-sample EMA from full-speed sessions only (≥ 80% of current learned max). Solar-throttled sessions excluded. |
| Battery-bypass model | EVCC's setting "battery does not feed the EV" is honoured. |
| EVCC battery mode | Not changed during grid charging or export. When EVCC controls a FoxESS battery, its `hold` switches remote control off, sets Self Use and writes 0 A to Max Discharge Current, which cancels Force Charge and Force Discharge. Set to `holddischarge` (`hold` on EVCC before 0.320.0) only while the EV controller locks the battery in Full mode. If EVCC has independently changed the mode, the integration backs off. `unknown`, which EVCC reports until it changes the mode itself, counts as `normal`. |

### EV charge controller (opt-in)

Optional active control of a connected charger, disabled by default. Enable in *Settings → Solar AI → Configure → OCPP Settings*. Two backends, selectable there or on the dashboard's Advanced setup page:

| Backend | Charger | Phases |
|---|---|---|
| **OCPP** (default) | Any OCPP 1.6 charger (Easee, Zaptec, Wallbox, FoxESS, …) via the embedded server | Three-phase only; 4.14 kW (6 A) minimum |
| **FoxESS Modbus TCP** | FoxESS L11PMC over direct Modbus | Single- **and** three-phase; ~1.4 kW (6 A, 1φ) minimum |

**Single-phase charging is only available on the Modbus backend.** Over OCPP the charger does not expose phase switching, so it is three-phase only and cannot go below 4.14 kW. The Modbus backend can hold single-phase to follow small surpluses and switch up to three-phase when the surplus is large.

Five modes selectable from the dashboard (both backends):

| Mode | Behaviour |
|---|---|
| Locked | No charging. |
| Solar-only | Charge only from real-time PV surplus. Stops when surplus drops below the minimum. If the house battery starts discharging to cover the car, charging stops. |
| Solar+Battery-to-minimum | Solar surplus first; house battery tops up to the minimum when surplus is insufficient. Stops at the battery floor. |
| Full power | Maximum charge rate from any source, within the Net import limit. House battery discharge is locked at 0 A while the car draws, so the EV's grid demand cannot be supplemented from the house battery. The lock is lifted while Solar AI is grid-charging the battery (Force Charge), where the battery cannot feed the car. On the Modbus backend, full mode always uses three-phase. |
| Scheduled | Follows the per-weekday charging windows (Skema 1–4) set on the dashboard; each window selects one of the modes above, with a configurable fallback outside any window. A window runs only on the weekdays selected on its card; a card that is switched on with no weekday selected never runs and says so (*No days selected, not running*). Scheduled survives the first plug-in after it is chosen, so it can be set before the car comes home. Once the car has been unplugged in Scheduled, the next plug-in returns to the default-on-connect mode, like every other mode. |

Which mode a freshly plugged-in car starts in is set by the **default charge mode on connect** picker (both backends).

Control loop properties:

- Decoupled asyncio task at a configurable cadence (5–60 s, default 10 s), independent of the main coordinator fast-poll. Editable live from the Advanced setup page; on the Modbus backend this is the setpoint write/heartbeat cadence (kept well under the charger's ~180 s expiry window).
- Ramps the current setpoint between 6 A and 16 A at a maximum of 2 A per tick. The resulting power depends on the active phase count (3-phase: 4.14–11 kW; single-phase: ~1.4–3.7 kW).
- Subtracts the EV's own current draw from house load when measuring surplus.
- Anti-flap windows: start window (default 60 s, range 10–600 s) and stop window (default 180 s, range 30–1800 s). After a stop, the start counter resets.
- **Modbus phase switching** (Modbus backend only): single ↔ three-phase by hysteresis on the available surplus — up at a sustained ≥ 5.5 kW, down at < 4.2 kW — with an asymmetric anti-flap dwell so a passing cloud the battery covers doesn't bounce the phase. Phase count is read back from the per-phase currents.
- **Curtailment harvest** (Modbus backend): when the house battery is full and export is blocked or would sell at a loss, otherwise-throttled solar is pushed into the car at three-phase and held through brief dips. Whether to spend a little battery/grid to hold three-phase is an economic decision — bridge only when selling is a loss or the inverter is genuinely curtailing, otherwise throttle to single-phase — tuned by a **three-phase dip-bridge** slider.
- **Connection state**: an `EV connected` binary sensor reports the real plug-in state on both backends, surfaced on the front-page status card's EV tile.
- **Modbus setpoint heartbeat:** the charger's limits expire ~180 s after the last command (reverting to full three-phase), so the controller re-asserts them every cycle.
- Smart OCPP writes: `SetChargingProfile` is only sent on start, stop, or ≥ 1 A change.
- `sensor.solar_ai_ev_status` exposes the controller state machine (`IDLE` / `ARMING` / `CHARGING` / `COOLING`) and `arming_until` / `cooling_until` ISO timestamps for live per-second countdowns. On the Modbus backend, `sensor.solar_ai_lader_effekt` reports live power, per-phase currents, and the live vs target phase count.

### Battery model

| Item | Detail |
|---|---|
| Round-trip efficiency | Auto-detected from FoxESS lifetime charge/discharge totals. Activates after 100 kWh cycled. Falls back to configured value until then. |
| Usable capacity | Learned during Force Charge cycles by measuring energy delivered vs SoC rise per tick. Activates after 20 samples. |
| Temperature-adaptive charge rate | 7 buckets: `< 0`, `0–5`, `6–15`, `16–21`, `21–35`, `35–50`, `> 50 °C`. Each bucket records actual charge power during Force Charge and updates the learned rate at the 90th percentile; ticks where the charge was cut below that rate for the grid import limit are not recorded (v1.24.0). The inverter is asked for the learned rate. Charge windows (the optimiser, the night bridge, the peak cover) are sized with the sustained rate, the mean of the bucket's samples, so a cold battery gets a longer window. Each bucket is also exposed as an editable number entity for manual override. |

### Seasonal mode

- 28-day rolling daily solar average switches between `summer` and `winter` mode at a threshold of 6 kWh/day.
- Defaults to `winter` (conservative) until at least 7 days of data are recorded.
- No hard-coded calendar dates.

### Grid overcurrent protection

- Every fast-poll tick reads live grid import power (from EVCC or directly from the FoxESS CT clamp).
- Available headroom = `breaker limit − 0.5 kW safety margin − current grid draw`.
- The battery charge rate is automatically capped to stay within the breaker limit.
- Grid charging is skipped entirely if headroom drops below 0.3 kW.
- Limit is configurable in the config flow (5–63 kW, default 17 kW).

### Savings tracker

- Actual savings: revenue from battery export plus the estimated value of cheap grid charging.
- Missed savings: estimated opportunity cost while the arbitrage switch is off.
- Reported for today, 7 days, and 30 days.
- Shown on the dashboard as *Trading gain*. It changes only on days with battery export or grid charging. Solar self-consumption and the battery covering the house are counted in *Total savings*, not here.
- Stored in a 90-day rolling log that survives HA restarts.
- Hours blocked by the minimum export price floor are excluded from both actual and missed calculations.

### Polling

- Live state (grid power, PV, EV status, battery mode) is fetched on every fast-poll tick.
- Price and tariff data is refreshed at most once per hour.
- Live data poll interval is configurable in *Configure* (10–300 s, default 15 s).

### Settings reference

Every setting below is editable from the dashboard (**Indstillinger / Settings** page) without restarting HA — changes take effect on the next coordinator cycle. The groupings match the cards on that page. Home Assistant shows the labels in Danish on a Danish install and in English elsewhere — both are listed below (**English**<br>_Danish_).

#### Master controls

| Setting | Type | What it does |
|---|---|---|
| **Arbitrage enabled**<br>_Arbitrage aktiv_ | on/off | Master switch. When **off**, Solar AI still computes and reports its plan but sends **no** charge/export commands to the inverter — i.e. monitoring mode. Turn on to let it actually control the battery. Car charging (EV mode, Auto-Full) and the minimum export price stay active while it is off. |
| **Mode-change notifications**<br>_Notifikationer ved tilstandsskift_ | on/off | Master toggle for push notifications on mode changes (the per-event toggles below still apply). |
| **15-minute price resolution**<br>_15-minutters prisopløsning_ | on/off | **Display only.** On = the price chart shows every 15-min slot; off = one row per hour. Does **not** affect the calculations — the optimiser always runs at native 15-min resolution. |

#### Battery limits

| Setting | Range | Default | What it does |
|---|---|---|---|
| **Minimum SoC (export)**<br>_Minimum SoC (eksport)_ | 10–100 % | 50 % | The static export floor — the battery is never *exported* below this SoC, reserving the rest for the house. With *Dynamic discharge floor* on this is a hard minimum the dynamic reserve can only raise, never go below. |
| **Maximum SoC (grid charge)**<br>_Maksimum SoC (netopladning)_ | 10–100 % | 100 % | Ceiling that grid-charging will fill the battery to. |
| **Battery capacity**<br>_Batterikapacitet (kWh)_ | 3–30 kWh | from setup | Usable capacity used for all the energy maths (reserve sizing, exportable energy, cycle planning). Your value is the anchor: once the discharge-run learner has measured the real capacity it refines this, but only within ±50 % of what you set. |
| **Planned house use factor**<br>_Planlagt husforbrug-faktor_ | 1.0–2.0× (step 0.05) | 1.0× | Coverage of the house's forecast use. The optimiser plans as if the house uses this multiple of its learned load; the buy before the 17-21 block is sized with it; and the night reserve covers at least this multiple of the forecast (the learned margin is used when it is higher) (v1.31.0). Higher = buys more, and earlier, before expensive hours, keeps the battery fuller, and sells less. Buys stay whole quarter hours at the charge rate. |
| **Reserve safety factor**<br>_Reserve-sikkerhedsfaktor_ | 1.0–2.0× | 1.3× | Multiplier on the predicted overnight need that the *Dynamic discharge floor* reserves. Lower = sell more into peaks; higher = hold more for the night. Used until the adaptive learner has ≈7 clean nights of data, after which the measured value takes over and this setting has no effect. The learned factor is capped at 2.0; when it sits at the cap, *Model health* reports it, and *Reserve percentile* is the setting that changes it. |
| **Blocked sell hours**<br>_Blokerede salgstimer_ | hours of day | none | Hours in which the battery is never sold — set with the clickable hour grid on the Settings page (or as a comma list, e.g. `20,21`). Solar export and house self-consumption are unaffected; only the battery *sell* is held. |
| **Export power cap**<br>_Eksporteffekt-grænse (0 = ingen)_ | 0–10 kW | 0 (no cap) | Limits how fast the battery discharges to the grid. 0 = use the full available rate. |
| **Grid import limit**<br>_Net-importgrænse_ | 5–63 kW | 17 kW | Your main breaker rating. Total grid draw is kept under this, less a 0.5 kW margin. Grid-charge power is reduced first to leave headroom for the house and the car; the EV charging current is then capped to what remains, pausing the car if that is below its minimum current. |
| **Dynamic discharge floor**<br>_Dynamisk afladningsgulv (selvlærende)_ | on/off | off | When on, raises the export floor to the SoC needed to run the house from now until solar covers it again (net of any planned grid-charge), on top of your *Minimum SoC*. The reserve is a deterministic calculation from the learned load profile and accuracy-corrected solar forecast, multiplied by the *Reserve safety factor*. Short bright night → lower floor (export more); long winter night → higher floor (hold more). When selling now earns more than buying the energy back during the night costs, after round-trip losses and wear, the reserve covers only the house's use until the night bridge's cheapest buy-back slots, as far as those slots can refill the battery within the charge rate and the grid import limit (v1.24.0). While Force-Discharging it also raises the inverter's own on-grid Min-SoC to the floor as a hardware backstop, and restores it the moment selling stops. |
| **Effective discharge floor**<br>_Effektivt afladningsgulv_ | read-only | — | Shows the floor actually in effect right now (the static value, or the computed dynamic reserve), with the reserve factor in use as an attribute. |

#### Price parameters

These build the buy- and sell-side prices the optimiser uses. (The DSO + Energinet **net tariff is fetched automatically** from Energi Data Service — it is not set here.)

| Setting | Range | Default | What it does |
|---|---|---|---|
| **Buy-side VAT**<br>_Moms på køb_ | 0–50 % | 25 % | VAT applied to the buy price. |
| **Electricity duty (elafgift)**<br>_Elafgift_ | 0.00–3.00 DKK/kWh | 0.008 | Danish electricity tax added to the buy price. |
| **Spot price markup**<br>_Spotpris-tillæg (elhandlertillæg)_ | 0.00–0.50 DKK/kWh | 0.00 | Your retailer's per-kWh add-on on top of spot (buy side). |
| **Sell-side fee**<br>_Salgsgebyr_ | 0.00–0.50 DKK/kWh | 0.00 | Per-kWh cut your provider takes from export revenue (subtracted from the sell price). |
| **Minimum export price**<br>_Minimum eksportpris (0 = tillad negativ)_ | 0.00–2.00 DKK/kWh | 0.00 | Blocks exporting when the net sell price is below this. 0 = allow any price, including negative. |

#### Optimizer

| Setting | Range | Default | What it does |
|---|---|---|---|
| **Minimum arbitrage spread**<br>_Minimum arbitrage-spread_ | 0.00–3.00 DKK/kWh | 0.30 | Required gap between selling now and buying back later (after round-trip losses) before the optimiser will export-and-rebuy. Higher = more conservative, fewer cycles. Battery energy is never sold below this price, including energy the sun will replace (v1.30.3); solar exported because the battery is full is governed by *Minimum export price*. When the night need is larger than the battery, or grid buys hold the night, a sale must beat the grid buy-back by this amount (v1.30.1). Energy bought from the grid and still in the battery sells only at this gain over what it cost (v1.30.2). A grid buy above the export floor that a planned sale uses must earn this gain on its own; it is not averaged with cheaper buys (v1.31.2). |
| **Battery wear cost**<br>_Batteri-slidomkostning_ | 0.00–1.00 DKK/kWh | 0.10 | Estimated battery degradation per kWh cycled. Subtracted from both charge and export rewards so the optimiser won't cycle the battery for tiny gains. The night bridge and peak cover add it when they weigh a buy against the hours it covers (v1.31.3). Higher = less cycling. |
| **Solar confidence**<br>_Sol-konfidens_ | 10–90 % | 50 | The percentile of each hour's solar forecast the optimiser plans against. 50 = median (neutral, = previous behaviour). Lower = assume less solar (more conservative — grid-charges more readily in cheap windows, holds back more battery). |

#### EV charge controller (requires the OCPP server or EVCC live-data mode)

| Setting | Range | Default | What it does |
|---|---|---|---|
| **EV minimum charge rate**<br>_EV minimum opladningshastighed_ | 1.4–11 kW | 4.14 | Lowest rate the controller will run the car at — your charger's minimum (4.14 kW ≈ 3-phase 6 A). |
| **EV maximum charge rate**<br>_EV maksimum opladningshastighed_ | 1.4–22 kW | 11.0 | Cap on the EV charge rate (11 kW ≈ 3-phase 16 A). |
| **Battery-first threshold**<br>_Batteri-først tærskel_ | 50–100 % | 80 % | In Solar only mode, the EV waits until the house battery reaches this SoC before it starts consuming solar surplus. In Solar + battery mode solar above the 4.14 kW baseline goes to the car at any SoC (v1.30.0). |
| **Auto-Full on negative price**<br>_Auto-Fuld ved negativ pris_ | on/off | off | When on, automatically promotes the EV to Full charging while the buy price is negative (paid to consume), then restores the previous mode afterwards. Works with the OCPP and the FoxESS Modbus charger, and the previous mode is restored after a restart (v1.30.0). |

#### Charge rates by temperature (auto-learned)

Seven `Max charge rate` / `Maks. opladning` controls (`<0`, `0–5`, `6–15`, `16–21`, `21–35`, `35–50`, `>50 °C`) hold the battery's maximum charge rate per cell-temperature band. These are **learned automatically** from observed charging; you can override a band manually if needed.

#### Notifications

Per-event push toggles — **export started / stopped**, **charging started / stopped**, **solar export blocked / resumed (price floor)** — plus one toggle per discovered Home Assistant Companion device to choose where notifications are delivered.

### Export income

`sensor.solar_ai_eksport_indtaegt` ("Solar AI Eksport-indtægt" / "Export income") tracks revenue from exported energy. Every 5 minutes it adds the kWh the inverter's lifetime export counter moved, times the export price, to a running total and to a per-day log. Without the counter it falls back to `feed-in kW × interval × export price`. Attributes hold the rolled-up periods:

| Attribute | Period |
|---|---|
| `today` | Since local midnight |
| `last_7_days` | Trailing 7 days |
| `last_30_days` | Trailing 30 days |
| `this_month` | Calendar month to date |
| `this_year` | Calendar year to date |
| `daily` | List of `{date, dkk, kwh}` (last ~400 days) |

The Prices page shows these as a chip row plus a daily-income bar chart.

For an arbitrary from/to date range with daily/weekly/monthly breakdowns, add the sensor to Home Assistant's **Energy dashboard** — the sensor is `device_class: monetary`, `state_class: total_increasing`, so HA keeps long-term statistics for it:

1. **Settings → Dashboards → Energy**.
2. Under **Grid consumption / Return to grid**, on the *Return to grid* energy source, set its **cost/income** to *Use an entity tracking the total costs* and pick `sensor.solar_ai_eksport_indtaegt` (or add it as an individual monetary sensor).
3. Open the **Energy** dashboard; its date-range picker (day / week / month / year / custom from–to) then shows export income for any period.

Pair it with the feed-in kWh entity for energy totals and the export-price entity for the rate, both of which the integration already reads.

**Note — export income is gross.** `export_income` is export revenue only; it does **not** subtract what you pay to import. For the true net position, two companion sensors are provided (v0.48.0):

- **`import_cost`** ("Import-omkostning" / "Import cost") — cumulative cost of **all** grid import (house load *and* battery grid-charging): the kWh the lifetime import counter moved × full buy price, every 5 minutes, with the same period attributes.
- **`net_grid_balance`** ("Netto el-balance" / "Net grid balance") — **export income − import cost** (can be negative if you're a net buyer), with `today` / `last_7_days` / `last_30_days` / `this_month` / `this_year` and a daily net series.

The Prices page shows a net-balance card beside the export-income card.

### Period report

The Logs page starts with *Bought and sold in the period* (*Køb og salg i perioden*). It shows, for a chosen period:

| Section | Content |
|---|---|
| Grid | Bought (import cost, kWh, average price), sold (export income, kWh, average price) and the net total as on the electricity bill: bought minus sold |
| Solar | Solar production in kWh, and what the solar saved: solar used by the house and the battery at the buy price, plus solar sold at the sell price, each at the price when it was produced. Grid charging is not part of it |
| Battery trades | The grid charges and battery sales Solar AI made: count, kWh and amount for each, and the net |
| Trades | Each grid charge and battery sale with date, time, kWh, price and amount, newest first |

Buttons set the period to today, this week, this month, last month or this year; the *Period from* and *Period to* dates (`date.solar_ai_besparelsesperiode_fra` / `_til`) set any other period. The same dates bound *Total savings in range* on the History page. The figures come from `sensor.solar_ai_periodeoversigt` (*Period summary*): its state is the net grid total as bought minus sold (until v1.40.0 it was sold minus bought), and the attributes hold the rest, including `solar_saving`. The `saving` attribute keeps the figure of *Total savings in range*, which the card no longer shows.

The solar saving comes from the inverter's solar, house load and export counters, read every 5 minutes and summed per quarter hour. When a quarter ends, its solar is split and valued at that quarter's buy and sell price, so today's figure lags by up to 15 minutes. Solar covers the house load first, including a charging car. The surplus is sold, up to the export; surplus that is not sold went to the battery. Export beyond the surplus is battery energy. Without a house load counter, or for a quarter where it gave no reading, export counts as solar first. Without a solar counter the figure shows a dash.

Days before v1.40.0, and the hours of the upgrade day before the first count, are filled in from Home Assistant's hourly statistics of the three counters and of Solar AI's buy price and export price sensors, split and valued per hour. Each day is tried once. The upgrade day's whole hours are added at once, and the hour holding the upgrade when its statistics are compiled, shortly after it ends. A day with an hour missing from those statistics is kept as incomplete. The figure shows what is counted so far, and the card says how many days of the period are missing or incomplete.

Grid import and export are priced per counter step. A step across a quarter-hour boundary is split by time: the part before it at the previous quarter's price, the rest at the current one. A step across midnight is split between the two days the same way.

Prices keep their sign, as on the bill: energy bought at a negative price is income, and energy sold at a negative price is a cost. The export price used is the one before the floor at zero. Days filled in from statistics use the export price sensor, which is floored at zero, so solar sold in an hour with a negative export price counts as zero there.

When a counter steps backwards (the inverter restored an older value, for example after a lost Modbus connection), the energy of that step is estimated from the power reading over the interval, and counting goes on from the lower value.

kWh come from the inverter's lifetime grid and solar counters. Days recorded before v1.35.0 get their kWh from Home Assistant's long-term statistics of those counters at start-up; a day without statistics counts towards the amounts but not the kWh, and the card says how many such days the period has. Battery trades from v1.35.0 on take their kWh from the battery's charge and discharge counters, priced every 5 minutes; older trades keep the estimate from the change in state of charge.

---

### Disk-space alarm

On a Raspberry Pi / SD-card install the disk can fill up over time (mostly Home Assistant's recorder database). Solar AI watches free space on the partition HA runs on and warns before it becomes a problem.

| Entity | What it does |
|---|---|
| `sensor.solar_ai_disk_free` ("Ledig diskplads" / "Free disk space") | Free space in GB. Attributes: `pct_free`, `total_gb`, `used_gb`, `path`, `alarm_threshold_pct`. |
| `binary_sensor.solar_ai_disk_low` ("Lav diskplads" / "Low disk space") | Problem sensor — on when free space is below the threshold. Hang your own automations off this. |
| `number.solar_ai_…_threshold` ("Alarmgrænse for lav diskplads" / "Low-disk alarm threshold") | The threshold in **% free** (default 10, range 1–50), in the settings panel. |
| `switch.solar_ai_…_notify_disk_low` ("Notifikation: lav diskplads" / "Notify: low disk space") | Toggles the mobile push (default on). |

Free space is checked every 5 minutes. When it first drops below the threshold a single mobile push is sent (subject to the master notifications switch and configured targets); the alarm clears only after recovering a few points above the threshold, so a borderline reading doesn't repeat. The `disk_low` binary sensor reflects the state regardless of whether push is configured.

---

## Prerequisites

### Live data mode

The integration supports three live-data modes. Pick one during setup:

| Mode | When to choose | Required components |
|---|---|---|
| EVCC | EVCC is running and EV-aware coordination is wanted | EVCC + Solcast (via EVCC) + FoxESS Modbus |
| Hybrid | EVCC handles the EV, but live grid and PV come directly from the inverter | EVCC + FoxESS Modbus + a solar forecast source |
| FoxESS only | No EV, or the car charges through Solar AI's own charger connection (embedded OCPP server or FoxESS Modbus charger). Not with a charger controlled by EVCC: Solar AI cannot see that car and learns its charging as house use. | FoxESS Modbus + a solar forecast source (Solcast direct or Forecast.Solar) |

Note on FoxESS-only mode: if there is an OCPP-connected EV charger, the embedded OCPP server (v0.27.0+) still detects EV charging directly via the charger. Grid-headroom protection caps battery charging based on live grid-import readings in all modes. EV charge probability learning requires EVCC live-data mode and is inactive in FoxESS-only mode. It does not affect battery buying (v1.31.2).

### What the FoxESS Modbus integration must provide

Solar AI reads the inverter and also writes to it. A Modbus connection set up read-only will populate every sensor and never change the inverter.

| Kind | What Solar AI uses |
|---|---|
| Sensors it reads | battery state of charge, lowest cell temperature, battery charge and discharge power, battery charge and discharge lifetime totals, load power, feed-in, grid consumption, PV power |
| Entities it writes | `select.*_work_mode`, `number.*_force_charge_power`, `number.*_force_discharge_power`, `number.*_max_discharge_current`, `number.*_min_soc_on_grid` |
| Services it calls | `foxess_modbus.read_registers` and `foxess_modbus.write_registers`, for the export limit (register 46616), the PV-curtailment flag (register 49251) and, on H3 Smart and H3 Pro, grid charging and export through remote control (registers 46001–46004) |

### Grid-charge guard

foxess_modbus implements *Force Charge* through the inverter's remote control. When a PV string reads above about 70 V without sun and the inverter reports a battery charge limit of 0 W, foxess_modbus switches remote control off and leaves the inverter in *Back-up*, which holds the battery. Force Charge then shows as active while the battery takes 0 kW.

How Solar AI runs a grid charge:

| Situation | What Solar AI does |
|---|---|
| H3 Smart or H3 Pro, PV below 0.1 kW at the start | Sets *Self Use* and, once the inverter reports it, writes the remote-control timeout, the import setpoint and remote enable (registers 46001–46004), refreshed every tick |
| PV production, an unknown PV reading, or another inverter | Selects *Force Charge*. foxess_modbus adjusts the import to keep PV in use |
| Battery below 0.1 kW five minutes into a Force Charge, SoC below max | Shows a notification, *Solar AI: battery not charging*. On an H3 Smart or H3 Pro it takes over once through remote control; if that fails, Force Charge is selected again |
| Battery below 0.1 kW five minutes into a charge under remote control | Shows the notification: the battery is not charging, although Solar AI drives remote control |
| The grid charge ends | Switches remote control off before the next work mode |

Under remote control:

- The setpoint is the Force Charge rate: the learned rate, capped to the main fuse headroom. It is 0 W when no headroom is left.
- At the maximum SoC the setpoint is 0 W, which holds the battery. The inverter does not stop at its Max SoC under remote control, so Solar AI uses the lower of its own maximum and the inverter's.
- The remote-control timeout is three ticks, at least 60 s. If Solar AI stops refreshing, the inverter returns to Self Use when it runs out.
- In EV Full mode the battery discharge lock is released only while remote control is refreshed, so the battery does not feed the car in Self Use.
- The mode is chosen when the grid charge starts. A charge that runs past sunrise stays under remote control and displaces PV until it ends.

Exports on an H3 Smart or H3 Pro also run under remote control (v1.38.0): the on-grid Min-SoC is raised to the export floor first, then Self Use is set and the export setpoint written, refreshed every tick. The setpoint is the export power cap, or the Force Discharge power entity's maximum when the cap is 0. The inverter stops at the raised Min-SoC. If remote control cannot be set up, Force Discharge is used.

The entity names above are the defaults; each one is selectable in Solar AI's options if your inverter device carries a different name.

### Solar forecast source

| Source | Account needed | Notes |
|---|---|---|
| Solcast HA integration | Yes — free tier | The free tier allows a limited number of API polls per day (10 at the time of writing). Wire **both** the today and tomorrow entities, or the optimiser plans 24 hours instead of 48. |
| Forecast.Solar | No | Built into Home Assistant. |
| EVCC | No extra | Only in EVCC or Hybrid live-data mode. |

### Component checklist

| Component | EVCC | Hybrid | FoxESS only | Link |
|---|:---:|:---:|:---:|---|
| FoxESS Modbus integration | Required | Required | Required | [GitHub](https://github.com/nathanmarlor/foxess_modbus) |
| EVCC | Required | Required | Not used | [evcc.io](https://evcc.io) |
| Solar forecast (one of: EVCC/Solcast, Solcast HA integration with both today + tomorrow entities, Forecast.Solar) | Required | Required | Required (excl. EVCC) | [Solcast](https://solcast.com) / [Forecast.Solar](https://www.home-assistant.io/integrations/forecast_solar/) |
| Spot price entity (Strømligning, Tibber, etc.) | Optional | Optional | Optional | — |

The FoxESS Modbus integration and the Solcast HA integration are community integrations listed in the catalog: install them from *Settings → Marketplace* on Home Assistant 2026.11 or newer, or from HACS on 2026.10 or older. Search for **FoxESS - Modbus** and **Solcast PV Forecast**. Forecast.Solar is built into Home Assistant and EVCC runs as an add-on or on its own host.

If no spot price entity is configured, Solar AI reads spot prices directly from [Energi Data Service](https://api.energidataservice.dk).

### Solcast HA integration — two-entity wiring (v0.28.0+)

The Solcast HA integration creates one entity per forecast day (typically `sensor.solcast_pv_forecast_forecast_today` and `sensor.solcast_pv_forecast_forecast_tomorrow`). The integration reads both for a full 48-hour forecast. Set them in *Settings → Solar AI → Configure → Solar forecast source*:

| Field | Set to |
|---|---|
| Solar forecast source | `solcast` |
| Solcast (today) | `sensor.solcast_pv_forecast_forecast_today` |
| Solcast (tomorrow) | `sensor.solcast_pv_forecast_forecast_tomorrow` |

If the tomorrow field is left blank, the optimiser plans against a 24-h horizon (today only). With both wired, the optimiser plans against the full 48 h and avoids night-time grid charges when the next day is sunny.

### Feature availability by mode

| Feature | EVCC | Hybrid | FoxESS only |
|---|:---:|:---:|:---:|
| Day-ahead DP optimiser (15-min, 48-h) | Yes | Yes | Yes |
| Battery floor / max SoC enforcement | Yes | Yes | Yes |
| Minimum arbitrage spread + degradation cost | Yes | Yes | Yes |
| Solar export floor | Yes | Yes | Yes |
| Temperature-adaptive charge rate learning | Yes | Yes | Yes |
| Capacity + round-trip efficiency auto-detection | Yes | Yes | Yes |
| Solar forecast accuracy learning | Yes | Yes | Yes |
| House load profile learning | Yes | Yes | Yes |
| 30-day savings tracker | Yes | Yes | Yes |
| Session log (exports and charges) | Yes | Yes | Yes |
| Mode-change notifications | Yes | Yes | Yes |
| Live dashboard sliders / switches | Yes | Yes | Yes |
| Grid headroom overcurrent protection | Yes | Yes | Yes (FoxESS CT) |
| EV charge probability learning | Yes | Yes | No (stays at 0) |
| EVCC battery-mode coordination | Yes | Yes | n/a |

### Dashboard cards (no HACS install needed)

As of v0.74.0, the dashboard is entirely first-party: every card it uses (`solar-ai-status-card`, `solar-ai-mode-picker-card`, `solar-ai-chart-card`, `solar-ai-grid-card`, `solar-ai-nav-card`, `solar-ai-view-card`) ships inside the integration itself and registers automatically at startup — no Mushroom, ApexCharts Card, Power Flow Card Plus, card-mod, or button-card required, and no separate frontend resource to add by hand. Native Home Assistant cards (`entities`, `markdown`, `history-graph`, etc.) are used unchanged everywhere they're a good fit.

If a card ever shows "Custom element doesn't exist", restart Home Assistant once (this re-runs the auto-registration) and hard-refresh the browser.

**Prices card on your own dashboard (v1.39.0).** The Prices card (`solar-ai-price-card`) finds Solar AI's buy-price forecast and plan sensors itself, so it needs no entity ids:

```yaml
type: custom:solar-ai-price-card
```

Adding *Solar AI Prices* from the card picker gives the same. `entity` and `plan_entity` are optional. When one is set and exists, the card uses it. When it is missing or does not exist on your install, the card looks the sensor up by its translation key, as the dashboard does on creation (see [Dashboard entity ids](#dashboard-entity-ids)).

### FoxESS Modbus entity IDs

The setup wizard auto-detects these. Override them in the config flow if your names differ:

```
sensor.foxessmodbus_battery_soc_1
sensor.foxessmodbus_bms_cell_temp_low_1
sensor.foxessmodbus_battery_charge
sensor.foxessmodbus_battery_discharge
sensor.foxessmodbus_load_power
sensor.foxessmodbus_feed_in
select.foxessmodbus_work_mode
number.foxessmodbus_force_charge_power
number.foxessmodbus_force_discharge_power
```

---

## Decision loop

### Hourly — optimiser run

```
On spot price refresh (typically once per hour):

1. Fetch prices:
   - Energi Data Service Elspotprices (Nord Pool day-ahead, configured area DK1/DK2)
   - Falls back to EVCC /api/tariff/grid if EDS is unreachable
   - Buy-side: (spot + markup + DSO tariff + Energinet tariff + elafgift) × VAT
   - Sell-side: spot − seller-side fee − indfødningstarif (auto-fetched daily)

2. Run DP optimiser (backward induction):
   - State: battery SoC at 1% resolution (0–100% = 101 states)
   - Actions per slot: CHARGE | EXPORT | IDLE
   - Inputs: per-slot buy/sell prices, learned house load profile (24 slots),
             per-slot solar forecast (with per-hour + short-term correction),
             charge/discharge efficiency, export floor SoC,
             physical floor SoC, max SoC (the car is not an input, v1.31.2)
   - Two distinct floors: the export floor gates selling; the physical floor
     (the inverter's own on-grid Min-SoC) bounds the SoC state space, since
     the house keeps drawing the band between them
   - EXPORT allowed only when:
       sell_price > min_export_price floor
       AND sell_price − cheapest_recharge / efficiency ≥ min_spread
   - CHARGE planned only with at least 0.5 kWh of room; a buy already
     running may finish its slot
   - A buy above the export floor that feeds a sale must earn
     min_spread on its own, or it is removed and the plan re-solved
   - Output: ordered plan {slot_start, action, expected SoC, buy, sell}

3. Plan is stored and drives decisions for the next 60 minutes.
```

### Fast tick — execution

```
1. Fetch EVCC state: grid power, solar, EV charge power, battery mode.
2. Read FoxESS: SoC, cell temp, charge/discharge power, work mode.
3. Update models: house load hourly profile, EV max rate, load history,
                  solar accuracy (long-term + short-term), EV hourly probability,
                  daily solar kWh.
4. Compute grid headroom: limit − 0.5 kW − current import.
5. Look up the plan for the current slot:

   EXPORT if      optimiser says EXPORT
              AND sell price > min export price floor
              AND exportable kWh ≥ 0.5
              AND SoC > floor SoC
              AND EV is not actively charging (now / minpv mode)
              AND EVCC is not managing the battery independently

   GRID CHARGE if optimiser says CHARGE
              AND solar will not fill the battery on its own
              AND (importable kWh ≥ 0.5 OR a buy is already running)
              AND grid headroom ≥ 0.3 kW

   NIGHT BRIDGE buy if the battery is short for the house until the sun
              covers it again, counting only hours priced above the buy
              price after losses and wear (v1.31.3), at the cheapest
              price before then
   PEAK COVER buy if the battery is short for 17-21 h, for what a buy
              now can still add at 17:00, when the block's price beats it
              after losses and wear; waits for the sun when that is
              cheaper (v1.31.3)

   FORCED CHARGE if buy price ≤ 0 (overrides all other checks)

   FALLBACK if no plan exists yet: reactive logic — export if sell ≥ p75,
   charge if buy ≤ p25.

6. Execute (if the master switch is on): set FoxESS work mode, capped
   charge power, EVCC mode. Optionally cap discharge to max_export_kw.
7. Write export limit register every tick:
     grid charging   → 0 W
     price ≤ floor   → 25 W (blocks solar + battery export)
     price > floor   → 10000 W
8. Send a persistent HA notification on mode transition (optional).
9. Accumulate actual / missed DKK into the daily log.
10. Persist learned state (rates, load history, EV probabilities, solar history).
```

---

## Sensor reference

### Decision and control

| Entity | Description |
|---|---|
| `switch.*_arbitrage_aktiv` | Master on/off switch |
| `switch.*_notifikationer_ved_tilstandsskift` | Mode-change notifications toggle |
| `sensor.*_driftstilstand` | Current mode: `normal` / `exporting` / `grid_charging` / `disabled` |
| `sensor.*_begrundelse_for_tilstand` | Plain-language reason for the current decision |
| `sensor.*_version` | Running Solar AI integration version (diagnostic; shown in the Settings pane) |

### Price

| Entity | Description |
|---|---|
| `sensor.*_eksportpris` | Current net export price (DKK/kWh). Never < 0. |
| `sensor.*_net_arbitrage_spread` | Sell price now minus the cheapest buy price ahead after charging losses (buy / √efficiency), the measure *Minimum arbitrage spread* is compared with |
| `sensor.*_24h_prisminimum/maksimum/gennemsnit` | 24-h price statistics |
| `sensor.*_24h_pris_25/75_percentil` | Quartile thresholds used for fallback decisions |
| `sensor.*_naeste_slots_pris` | Price for the next 30-minute slot |
| `sensor.*_nettarif_denne_time` | DSO + Energinet + elafgift for the current hour, excl. VAT (DKK/kWh) |
| `sensor.*_husforbrug_prognosefejl_aften` | Mean absolute error (kWh) of the evening house load forecast over the last 14 scored evenings. Attributes: `mae_old_kwh` (moving-average method on the same evenings), `samples`, `recent`. Unknown until the first evening is scored. |
| `sensor.*_indfodningstarif_dso_energinet` | Auto-fetched feed-in production tariff (DKK/kWh) |
| `sensor.*_minimum_eksportpris` | Configured export price floor |
| `sensor.*_24h_priskort` | 24-h price chart sensor; `slots` attribute = list of `{h, buy, sell}` |
| `sensor.*_dagens_plan` | Today's plan as plain text; `charge_hours` and `export_hours` attributes |

### Number entities (live-editable)

See the [configuration reference](docs/CONFIGURATION.md) for the full reference.

| Entity | Range | Description |
|---|---|---|
| `number.*_minimum_arbitrage_spread` | 0.00–3.00 DKK/kWh | Spread threshold before arbitrage triggers |
| `number.*_minimum_eksportpris_*` | 0.00–2.00 DKK/kWh | Minimum export price floor |
| `number.*_eksporteffekt_graense_*` | 0–10 kW | Max battery discharge power during export (0 = no cap) |
| `number.*_salgsgebyr_pr_kwh` | 0.00–0.50 DKK/kWh | Seller-side fee |
| `number.*_spotpris_tillaeg_*` | 0.00–0.50 DKK/kWh | Retailer spot markup |
| `number.*_elafgift_dkk_kwh` | 0.00–3.00 DKK/kWh | Elafgift |
| `number.*_moms_pa_kob` | 0–50% | VAT on purchases |
| `number.*_minimum_soc_eksport` | 10–100% | Battery floor SoC for export |
| `number.*_maksimum_soc_netopladning` | 10–100% | Battery max SoC for grid charging |
| `number.*_net_importgraense` | 5–63 kW | Circuit breaker capacity |

### Solar

| Entity | Description |
|---|---|
| `sensor.*_solcelleproduktion_live` | Real-time PV output (kW) |
| `sensor.*_solcelle_prognose_24h/6h` | Raw Solcast forecast (kWh) |
| `sensor.*_solcelle_prognose_24h/6h_justeret` | Accuracy-corrected forecast |
| `sensor.*_solcelle_prognose_nojagtighed` | Rolling accuracy factor (%) |
| `sensor.*_netto_sol_til_batteri_24h` | Net solar surplus after house load (kWh) |
| `sensor.*_sol_gennemsnit_28_dage` | 28-day average daily solar production (kWh) |
| `sensor.*_saesontilstand` | `summer` or `winter` |
| `sensor.*_solcelleprognose_48t_graf` | 48-h chart sensor; `slots` attribute = per-slot `{start, raw_kw, adj_kw, factor}` |
| `sensor.*_solcelleprognose_fejl_nu` | Short-term forecast deviation (%) over the last 4 closed 15-min slots |

### Battery

| Entity | Description |
|---|---|
| `sensor.*_eksporterbar_energi` | kWh available for export above floor SoC |
| `sensor.*_importerbar_energi` | kWh room to charge below max SoC |
| `sensor.*_tid_til_fuld_opladning` | Hours to reach max SoC at current rate |
| `sensor.*_batteritemperatur_laveste_celle` | Lowest cell temperature |
| `sensor.*_laert_opladningshastighed_*` | Learned charge rate per temperature bucket (kW) |
| `sensor.*_laert_batterikapacitet` | Learned usable capacity (kWh), measured from discharge runs — active after 5 runs, typically 2–3 days. Attributes show the value actually in use, both learners' estimates and their sample counts. |
| `sensor.*_auto_detekteret_effektivitet` | Measured round-trip efficiency from FoxESS lifetime totals (%) |
| `sensor.*_kapacitets_laeringseksempler` | Number of capacity learning samples collected |

### Grid

| Entity | Description |
|---|---|
| `sensor.*_net_importeffekt` | Live grid import power (kW) |
| `sensor.*_net_raaderum` | Headroom before breaker limit (kW) |

### EV and load

| Entity | Description |
|---|---|
| `sensor.*_ev_opladningssandsynlighed_denne_time` | Learned EV charge probability this hour (%) |
| `sensor.*_ev_maks_opladningshastighed_laert` | Learned EV peak AC charge rate (kW) |
| `sensor.*_husstand_forbrug_2h_gennemsnit` | 2-h average house load (kW) |
| `sensor.*_husstand_forbrug_28_dages_gennemsnit` | 28-day average house load (kW) |
| `sensor.*_huslast_laert_denne_time` | Learned house load for the current hour of day (kW); `profile_kw` attribute = 24-slot array |
| `sensor.*_forudsagt_husstand_forbrug_24h` | Predicted house consumption today (kWh) |
| `binary_sensor.*_ev_oplader_solenergi` | EV is charging on solar power (pv mode, > 3 kW) |

### EV controller

| Entity | Description |
|---|---|
| `sensor.*_ev_status` | State machine: `IDLE` / `ARMING` / `CHARGING` / `COOLING`. Attributes include `arming_until`, `cooling_until` (ISO timestamps for live countdown), `target_kw`, `target_amps`, `surplus_kw`. |
| `sensor.*_lader_status` | OCPP status from the charger |
| `sensor.*_lader_effekt` | Live charger power (kW) |
| `sensor.*_lader_info` | Vendor / model / firmware / serial of the charger |
| `sensor.*_lader_livstidsenergi` | Energy the charger has delivered while Solar AI watched it (kWh, total increasing). OCPP: the sum of completed sessions. FoxESS Modbus (v1.33.0 and later): added up from the charger's power readings, accurate to a few percent; gaps over 2 minutes are not counted. |
| `sensor.*_lader_sessions_log` | Completed session list. `sessions` attribute = last 20 sessions newest-first with `energy_kwh`, `energy_kwh_solar`, `energy_kwh_grid`, `duration_min`, `start_ts`, `end_ts`. |
| `binary_sensor.*_ev_tilsluttet` | EV plug-in state (connected / not). Works on both the OCPP and FoxESS-Modbus backends; shown on the front-page status card's EV tile. |

### Savings

| Entity | Description |
|---|---|
| `sensor.*_faktisk_besparelse_i_dag/7_dage/30_dage` | Actual savings earned (DKK) |
| `sensor.*_forpasset_besparelse_i_dag/7_dage/30_dage` | Missed savings while disabled (DKK) |
| `sensor.*_elbil_netomkostning_i_dag` | What the car's charging from the grid cost today: the car's power up to the grid import, × the buy price at the time. Power from the battery or the sun is not counted. Attribute `kwh_from_grid`. Grid charging does not lower *Total savings today*, because it costs exactly what buying from the grid would; this sensor shows that cost separately. |

---

## Configuration reference

All settings are in *Settings → Devices & Services → Solar AI → Configure*, or live via dashboard number entities:

| Parameter | Default | Live | Description |
|---|---|---|---|
| Battery capacity | from setup | No (config flow) | Anchor value. Refined by the discharge-run learner after 5 runs, clamped to ±50 % of what you set. |
| Round-trip efficiency | 92% | No (config flow) | Fallback. Replaced by FoxESS lifetime totals after 100+ kWh cycled. |
| Forecast horizon | 24 h | No (config flow) | Hours of price data to analyse |
| Min SoC during export | 50% | Yes | Battery will not export below this SoC |
| Max SoC for grid charge | 100% | Yes | Battery will not grid-charge above this SoC |
| Min arbitrage spread | 1.00 DKK/kWh | Yes | Minimum sell − buy spread to trigger arbitrage |
| Min export price floor | 0.00 DKK/kWh | Yes | Floor below which the integration will not export |
| Export power cap | 0 kW | Yes | Max battery discharge power during export. 0 = no cap. |
| Grid import limit | 17 kW | Yes | Circuit breaker capacity for overcurrent protection |
| Buy-side VAT | 25% | Yes | VAT on grid electricity purchases |
| Seller-side fee | 0.00 DKK/kWh | Yes | Retailer's per-kWh cut on exports |
| Spot price markup | 0.00 DKK/kWh | Yes | Retailer's add-on to spot price |
| Elafgift | 0.01 DKK/kWh | Yes | Danish electricity duty |
| Indfødningstarif | Auto-fetched | Read-only sensor | Feed-in production tariff deducted from export price. Updated daily. |
| Notifications | Off | Yes | Persistent HA notification on every mode change |
| Grid operator (DSO) | Dinel (Jutland/Fyn) | Options flow | DSO for hourly network tariff and indfødningstarif data |
| Currency | DKK | Options flow | Currency for prices and amounts: sensor units, settings, the dashboard and status messages (DKK, EUR, SEK, NOK, GBP, PLN, USD, AUD) |
| Live data poll interval | 15 s | Options flow | Fast-poll cadence (10–300 s) |
| Embedded OCPP server | On | Options flow → OCPP Settings | Integration hosts its own OCPP 1.6 server. Turn off to use `lbbrhzn/ocpp` instead. |
| Embedded OCPP port | 9000 | Options flow → OCPP Settings | TCP port the embedded server listens on |
| EV controller enabled | Off | Options flow → OCPP Settings | Master gate for the OCPP-driven EV charge controller |
| EV control loop interval | 10 s | Options flow → OCPP Settings | How often the EV controller re-evaluates surplus (5–60 s) |
| EV start window | 60 s | Options flow → OCPP Settings | Sustained-surplus seconds before charging starts (10–600 s) |
| EV stop window | 180 s | Options flow → OCPP Settings | Sustained-shortage seconds before charging stops (30–1800 s) |
| EV charging detection threshold | 3000 W | Options flow → OCPP Settings | Above this charge power, the EV is considered actually charging (500–10000 W) |
| EV default mode on plug-in | Locked | Options flow → OCPP Settings | Mode applied when a vehicle is freshly connected |
| EV min / max charge rate | 4.14 / 11.0 kW | Dashboard sliders | OCPP current setpoint range (6 A / 16 A on 3-phase) |
| Spot price area | DK2 | Config flow | Nord Pool price zone, selected during setup. `DK1` = Jutland/Fyn, `DK2` = Zealand/Copenhagen. |

---

## Services

| Service | Description |
|---|---|
| `battery_arbitrage.force_export` | Activate Feed-in First regardless of prices |
| `battery_arbitrage.force_grid_charge` | Start grid charging immediately |
| `battery_arbitrage.restore_normal` | Cancel active export or charging; return to Self-Use |
| `battery_arbitrage.reset_learning` | Clear all learned rates, load history, and solar samples |

---

## Dashboard entity ids

Entity ids are not the same on every install, so the bundled dashboard is rewritten to match yours when the integration creates it.

Three things move an id:

| Cause | Effect |
|---|---|
| The device was renamed from Battery Arbitrage to Solar AI | Home Assistant never rewrites an existing entity id, so installs created before the rename keep `sensor.battery_arbitrage_*` and newer ones get `sensor.solar_ai_*` |
| The language the install was first set up in | The id is slugged from the entity's translated name at registration, so Danish and English installs differ in the suffix |
| Third-party device names | The FoxESS entities use whatever you named that device |

The integration ships `dashboards/entity_map.json`, which maps each id the dashboard uses to that entity's translation key — stable across all three cases. On creation, each key is looked up in your entity registry and the id is substituted. FoxESS entities come from what you selected in the config flow.

Anything that cannot be matched is listed in a Repairs issue rather than left as an empty card. That normally means a feature you have not configured. To re-run the resolution after changing your configuration:

```yaml
action: battery_arbitrage.create_dashboard
data:
  force: true
```

Note that `force: true` overwrites the dashboard, discarding edits you have made to it by hand.

**Already have a dashboard you imported by hand?** Add `url_path` and the resolved layout is written into that dashboard instead of a second one appearing at `/solar-ai`. It keeps its address, its sidebar entry and its position in the sidebar, and its navigation targets are pointed at itself:

```yaml
action: battery_arbitrage.create_dashboard
data:
  url_path: battery-arbitrage
  force: true
```

Use the url_path exactly as it appears in *Settings → Dashboards* — the part of the address after the host. The dashboard must already exist; the action will not create one at an arbitrary address.

## Known limitations

- **Denmark-focused.** The price model is built around DKK/kWh, Nord Pool Elspot via Energi Data Service, and the Danish DatahubPricelist tariff API. Tariff fetching is Danish-specific. The spot price area (DK1/DK2) is selected in the config flow; it defaults to DK2.
- **Poland (Pstryk) is untested.** Pstryk mode (v1.32.0) follows Pstryk's API as used by existing Home Assistant integrations but has not yet run on a Polish installation. Setup is in [Poland: Pstryk prices](#poland-pstryk-prices). Like UK installs, PLN installs see some `DKK/kWh` labels; the numbers are in PLN.
- **FoxESS Modbus required.** Work-mode control uses FoxESS-specific entities. Other inverters require code changes in `coordinator.py`.
- **EVCC required for EV-aware scheduling.** Solar forecasts, live grid power, and EV charge data come from EVCC's API in EVCC and Hybrid modes. FoxESS-only mode loses the EV-aware scheduling features (the OCPP controller still works).
- **DSO coverage.** Network tariff and indfødningstarif auto-fetch covers Dinel (Jutland/Fyn). Other Danish DSOs can be added in `const.py`; GLN numbers are available in the Energi Data Service DatahubPricelist.
- **Learning period.** The system reaches steady-state accuracy after 1–2 weeks of data. The first few days use conservative defaults for charge rates and EV patterns.
- **GBP installs still see some DKK labels.** UK users on Octopus (v0.30.0+) get correct numeric values, but six number-entity sliders (spot markup, elafgift, sell-side fee, min export price, battery degradation cost, min arbitrage spread), two savings sensors, mode-change notifications, and the "Elafgift" label all render hardcoded `DKK/kWh`. The math is unaffected. To be addressed in a follow-up release with template-substituted units.
- **15-second card refresh depends on the data source (v0.36.0+).** The default fast-poll interval is now 15 s, so integration-driven sensors (price stack, savings, EV status, surplus, plan) publish new values every 15 s and cards re-render at that cadence. Upstream data sources have their own polls:
  - **FoxESS Modbus** — poll rate is adapter-specific and not exposed in the UI. `direct` / TCP adapters poll every ~5 s (already faster than 15 s); `aux` serial adapters are slower. No user action needed for direct/LAN setups.
  - **Solcast Solar HA integration** — rate-limited by Solcast's API tier (free tier: 10 calls/day ≈ one refresh every 2.4 h; paid tiers higher). Forecasts server-side change every 30–60 minutes anyway, so a faster local poll wouldn't add freshness.
  - **OCPP charger** — event-driven; the charger pushes `MeterValues` to Solar AI's embedded server when the reading changes, not on a fixed schedule.

---

## Changelog

See the [CHANGELOG](CHANGELOG.md) for full version history.

---

## License

MIT.
