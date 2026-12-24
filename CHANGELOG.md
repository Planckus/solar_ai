# Changelog

All notable changes to **Solar AI** are documented here.  
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

---

## [Unreleased]

---

## [1.40.3] — 2026-12-24

### Fixed — grid charging and export skipped while EVCC reported battery mode `unknown`

On the EVCC and Hybrid data sources, Solar AI treated every EVCC battery mode other than `normal` as EVCC controlling the battery, and then skipped grid charging and export. EVCC reports `unknown` until it changes the mode itself, for example after EVCC restarts, and treats `unknown` the same as `normal`. The plan still showed the buys, but none were carried out, and the status read "EVCC managing battery (unknown) — not overriding".

`unknown` and a missing value now count as `normal`. Solar AI still backs off when EVCC has set another mode itself.

### Fixed — battery lock in Full EV mode on EVCC 0.320.0 and later

EVCC 0.320.0 renamed the battery mode `hold` to `holddischarge` and rejects `hold`. When the EV controller locks the house battery in Full mode on the EVCC or Hybrid data source, Solar AI now sends `holddischarge` and falls back to `hold` for older EVCC versions. A mode that EVCC rejects is no longer counted as set. The lock through Max Discharge Current was not affected.

---

## [1.40.2] — 2026-12-14

### Fixed — the EV controller read a missing battery SoC as 0 %

When the battery SoC sensor was briefly `unknown` or `unavailable`, Solar AI read it as 0 %. The inverter control, the planner and the learners already skip such a read. The EV controller did not. In PV mode the battery-first gate then reported the battery at 0 %. In Solar + battery mode the read looked like the battery floor: the battery stopped supporting the car and the downshift dwell was skipped, so without sun the car stopped or dropped to one phase until the sensor returned.

The EV controller now uses the last valid SoC reading while the sensor has no value. Before the first valid reading after a restart it behaves as before.

---

## [1.40.1] — 2026-12-11

### Fixed — PV mode charged the car from the house battery after leaving Full

On the FoxESS Modbus charger, switching from Full to PV with no solar surplus stopped the car and then restarted it at the three-phase minimum from the house battery. Full runs on three phases, and the phase stays at three for the downshift dwell after the switch. The three-phase dip hold skipped only the first tick after a mode change; on the next tick it saw three phases and a zero target, took it for a passing cloud, and started the charger again. The dip-bridge timer would end it after its hold time.

The dip hold now applies only to a session that is already charging. It keeps a running session through a cloud dip as before, and it no longer starts a stopped charger.

### Changed — supported inverters

The tested H3-10.0-Smart row lists firmware Master 1.54, Manager 1.36.

---

## [1.40.0] — 2026-12-08

### Changed — the period report's solar saving

*Saved* under *Solar* in the period report is now what the solar saved:

- Solar used by the house or the battery counts at the buy price, and solar sold counts at the sell price, each at the price of the quarter hour it was produced in. The inverter's solar, house load and export counters are read every 5 minutes and summed per quarter hour; each quarter is split and valued when it ends, so today's figure lags by up to 15 minutes. Summing per quarter keeps the counters' coarse steps (one decimal) from skewing the split.
- Solar covers the house load first, including a charging car. The surplus is sold, up to the export; surplus that is not sold went to the battery. Export beyond the surplus is battery energy. Without a house load counter, or for a quarter where it gave no reading, export counts as solar first.
- Grid charging is not part of it.
- Days before this version, and the hours of the upgrade day before the first count, are filled in from Home Assistant's hourly statistics: the change of the solar, house load and export counters, and the mean of Solar AI's buy price and export price sensors. Each day is tried once. The upgrade day's whole hours are added at once, and the hour holding the upgrade when its statistics are compiled, shortly after it ends. A day with an hour missing from those statistics is kept as incomplete. The figure shows what is counted so far, and the card notes how many days are missing or incomplete.
- Without a solar counter the figure shows a dash.
- The period summary sensor has the new attributes `solar_saving` and `solar_saving_days_without_data`.

Why: the figure was the whole system's saving, the house's cost from the grid minus bought plus sold. On a day with grid charging it subtracted the cost of energy that was still in the battery, so the solar looked as if it had saved little. The `saving` attribute still holds that figure, the same as *Total savings in range*, but the card no longer shows it.

### Changed — grid net as on the electricity bill

The grid net in the period report is bought minus sold, as on the electricity bill. A positive figure is shown in red, a negative one in green. The state of the period summary sensor (`sensor.solar_ai_periodeoversigt`) is now bought minus sold as well; it was sold minus bought. Automations or graphs that read it see the sign change.

### Changed — negative prices keep their sign

Grid import, export, battery trades and the solar saving use the price with its sign, as on the bill: energy bought at a negative price is income, and energy sold at a negative price is a cost. Before, a price at or below zero counted as zero. The export price used here is the one before the floor at zero that the export price sensor shows. The baseline house cost behind *Total savings in range* and the car's grid cost follow the same rule.

### Fixed — grid amounts at the price of each quarter hour

Grid import, export and solar production are read from the inverter's lifetime counters every 5 minutes. Each step was priced at the price in force when it was read, so the minutes before a quarter-hour boundary got the next quarter's price, and the first reading after midnight booked the whole step on the new day. A step is now split at the boundary by time: the part before it is priced at the previous quarter's price, and across midnight it is booked on the day before. The error grew with the load around a price change, such as a charging car.

### Fixed — counters that step backwards

After a lost Modbus connection the inverter can restore an older value of its lifetime counters and count on from there. That step counted as zero, so the energy of those 5 minutes was lost. The step is now estimated from the power reading over the interval (grid import, export, solar, house load or battery power), and counting goes on from the lower value.

---

## [1.39.0] — 2026-12-08

### Added — the Prices card finds its own sensors

The Prices card (`solar-ai-price-card`) no longer needs entity ids:

- `entity` and `plan_entity` are optional. When one is missing, or names an entity that does not exist on the install, the card uses Solar AI's sensor with the translation key `price_forecast` or `todays_plan`, found in Home Assistant's entity registry. An id that exists is used as written.
- Adding *Solar AI Prices* from the card picker gives a working card. Before, the card stopped with "entity is required".

Why: entity ids depend on the language and device name an install was set up with, so the ids in the bundled dashboard do not exist on every install. The dashboard rewrites them when the integration creates it, but a card written by hand on another dashboard showed "No price data yet" with ids from another install.

---

## [1.38.0] — 2026-12-08

### Changed — export through the inverter's remote control on H3 Smart and H3 Pro

On a FoxESS H3 Smart or H3 Pro, an export no longer uses foxess_modbus' Force Discharge. Solar AI drives the inverter's remote control itself, as it does for a grid charge without PV since v1.37.0:

- It raises the on-grid Min-SoC to the export floor first, then sets *Self Use* and, once the inverter reports it, writes the remote-control timeout, the export setpoint and remote enable (registers 46001–46004).
- The setpoint is the export power cap, or the maximum of the Force Discharge power entity when the cap is 0. It is refreshed every tick, so a changed cap applies within one tick, and also on ticks with an unreliable SoC reading. The inverter stops at the raised Min-SoC, as under Force Discharge.
- When the export ends, remote control is switched off before the next work mode. The timeout is three ticks, at least 60 s. If Solar AI stops refreshing, the inverter returns to Self Use, where foxess_modbus' Force Discharge returned to Feed-in First.
- If remote control cannot be set up, Solar AI selects Force Discharge as before. Other inverters use Force Discharge.
- The FoxESS work mode select shows *Self Use* while Solar AI drives remote control: during an export, and during a grid charge started without PV (v1.37.0). Automations that trigger on *Force Charge* or *Force Discharge* in that select no longer fire for those on an H3 Smart or H3 Pro. Solar AI's own operating mode sensor still shows the export or grid charge.

Why: with grid charging and export under Solar AI's own remote control, the work modes that foxess_modbus emulates are no longer used on these models. foxess_modbus still provides the connection, the sensors and the register writes.

---

## [1.37.0] — 2026-12-08

### Why: a flaw in foxess_modbus' Force Charge

Solar AI selects Force Charge through the [foxess_modbus](https://github.com/nathanmarlor/foxess_modbus) integration. The H3 Smart and H3 Pro have no Force Charge work mode. foxess_modbus emulates it in `remote_control_manager.py` (`_update_charge`), checked against version 1.17.0b2:

- It decides whether there is sun from string voltage: any PV string above 70 V (`_PV_VOLTAGE_THRESHOLD`) counts as sun. An H3 can report more than 70 V on a string at night with no production, so at night it takes the daylight branch.
- In the daylight branch it reads the inverter's battery charge limit register (`pwr_limit_bat_up`). Below 50 W it switches remote control off and sets the work mode to Back-up, which holds the battery.
- With both conditions, Force Charge shows as the active work mode while the battery takes 0 kW.

Solar AI therefore drives remote control itself when PV produces nothing, so that it does not depend on the voltage test.

### Added — grid charging through the inverter's remote control on H3 Smart and H3 Pro

On a FoxESS H3 Smart or H3 Pro, a grid charge that starts while PV produces less than 0.1 kW no longer uses foxess_modbus' Force Charge. Solar AI drives the inverter's remote control itself:

- It sets *Self Use* and, once the inverter reports it, writes the remote-control timeout, the import setpoint and remote enable (registers 46001–46004). The setpoint is refreshed every tick.
- The setpoint is the Force Charge rate, capped to the main fuse headroom. It is 0 W when no headroom is left and at the maximum SoC, the lower of Solar AI's and the inverter's own Max SoC, because the inverter does not stop there under remote control.
- When the grid charge ends, remote control is switched off before the next work mode. The timeout is three ticks, at least 60 s, so the inverter returns to Self Use if Solar AI stops refreshing.
- The EV discharge lock (Full mode) is released only once remote control is on, and engaged again before it is switched off, or as soon as a refresh is older than the timeout.

With PV production, with an unknown PV reading, and on other inverters, Solar AI selects Force Charge as before. A fixed import setpoint displaces PV; foxess_modbus' Force Charge adjusts the import to keep PV in use.

### Added — grid-charge guard

Solar AI checks that a grid charge it starts reaches the battery.

- Five minutes into a Force Charge, with the battery below 0.1 kW and the SoC below max, it shows a persistent notification, *Solar AI: battery not charging*. The notification is removed when the battery starts charging.
- On an H3 Smart or H3 Pro it then takes over once through remote control, as above, and the notification says so. If the takeover fails, Force Charge is selected again.
- If the battery takes less than 0.1 kW five minutes into a charge under remote control, the notification says so.
- No notification appears while the setpoint is too small to measure.

---

## [1.36.0] — 2026-12-07

### Changed — Glass is the default card style

The *Card style* select defaults to *Glass* instead of *Native*. Installs that never chose a style show the Solar AI cards in *Glass* after the update; a style chosen in the *Appearance* card is kept. Select *Native* to keep the previous look.

### Added — the Solar AI Glass theme installs with the integration

Solar AI adds a Home Assistant theme, *Solar AI Glass*, to the frontend's theme list when it starts. It has the colours of the *Glass* card style and applies to every dashboard, the sidebar, the header and dialogs: translucent cards over a dark navy background with a blue and amber glow, with near-opaque sidebar, header and dialogs. The theme file is in the integration's folder (`themes/solar_ai_glass.yaml`), so HACS installs it and no `configuration.yaml` change is needed. Pick it under the user profile, *Theme*, or set it as the default with `frontend.set_theme`.

- The theme is declared for dark mode only (`modes: dark`), so Home Assistant uses its dark palette for input fields such as the date picker.
- A theme with the same name loaded from your own themes folder takes precedence.
- `frontend.reload_themes` replaces the theme list with the themes from YAML. Solar AI adds its theme back on the same event, and restores it as the default theme when the stored default names it. The same restore runs at start-up, because the frontend sets up before Solar AI and would otherwise fall back to the built-in default.

---

## [1.35.0] — 2026-12-06

### Added — bought and sold per period

The Logs page starts with a period report, `solar-ai-period-card`, backed by a new sensor, *Period summary* (*Periodeoversigt*). For the chosen period it shows:

- **Grid:** what was bought (import cost, kWh, average price) and sold (export income, kWh, average price), and the net total, sold minus bought.
- **Solar:** the solar production in kWh, from the inverter's lifetime solar counter, and what solar and battery together saved: what the house would have cost bought from the grid, minus what was bought, plus what was sold. This is the figure *Total savings in range* shows for the same dates.
- **Battery trades:** the grid charges and battery sales Solar AI made, with count, kWh and amount for each, and their net.
- **Trades:** each grid charge and battery sale with date, time, kWh, price and amount, newest first. The 15 newest are shown; *Show all* lists up to 100.

Buttons set the period to today, this week, this month, last month or this year, through a new service, `battery_arbitrage.set_report_period`. The from/to dates set any other period. They are the dates that already bounded *Total savings in range*, renamed *Period from* and *Period to*. The report replaces the session log table on the Logs page, which showed the 20 newest trades with times but no dates.

### Changed — the Logs page tables

*Charger session history* and *Price-floor blocks* use a new table card, `solar-ai-log-card`, in the style of the period report, instead of markdown tables. Each row shows the date as well as the time; the 10 newest rows show first, with *Show all* for the rest. The price-floor table showed its rows as plain text, because of a blank line in the template; that is gone with it. The *Logs* text section is removed.

### Fixed — a changed card bundle is loaded without a version change

Browsers keep the card bundle for 31 days, and its address changed only with the version. A bundle changed without a version change, such as during testing before a release, kept loading the old file, and new cards showed as configuration errors. The address now also carries a hash of the file's content.

### Changed — grid energy from the meter counters

Import cost and export income came from adding up the grid power readings every 5 minutes, which overstated the energy. They now come from the kWh the inverter's lifetime grid import and export counters moved since the last tick, priced at that tick's buy or export price. The daily logs keep the kWh next to the amount. Without the counters the power readings are used as before.

- Past days get their kWh at start-up from Home Assistant's long-term statistics of the two counters, and their solar production from the statistics of the solar counter. Their amounts are not recalculated. A day without statistics counts towards the amounts but not the kWh, and the report says how many such days the period has.
- The day of the upgrade has kWh only from the upgrade on; the next start-up after that day replaces them from the statistics.
- *Import cost*, *Net grid balance*, *Export income* and the savings figures that use them follow the counters from this release on.

### Changed — battery trades from the battery counters

A grid charge or battery sale recorded its kWh as the change in state of charge times the capacity, priced at the price when it started. New trades add the kWh the battery's charge counter (grid charge) or discharge counter (sale) moved, priced every 5 minutes, and record the average price. Trades recorded before this release are unchanged.

---

## [1.34.0] — 2026-12-06

### Changed — a price card replaces the price matrices

The *Prices & Plan* page starts with a new price card, `solar-ai-price-card`, in place of the buy-price and sell-price matrices and the 24-hour price chart, which showed the same prices. The matrices showed today and tomorrow as two rows of 24 cells, so on a phone the current hour could be off-screen and had to be scrolled to.

- **Top row:** the price now, with the other side's price below it, and the cheapest and highest price in the next 24 hours with their hour.
- **Bars:** the next 24 hours from the current hour, one bar per hour. Colour is relative to the window: green for the cheapest quarter of the range, red for the most expensive part. For sell prices the colours are reversed, so green is a good hour to sell. A dashed line marks midnight.
- **Hour prices:** pressing a bar shows that hour's buy and sell price in the first box. Pressing it again, or pressing the current hour, goes back to now.
- **Buy and sell:** a toggle switches the bars between buy and sell prices.
- **Plan marks:** a mark under a bar shows an hour where the plan buys from the grid or sells from the battery, from *Today's plan*.

The card fits a phone screen without sideways scrolling and uses the colours of the selected card style. Existing dashboards get the card by running `battery_arbitrage.create_dashboard` with `force: true`.

---

## [1.33.0] — 2026-12-06

### Added — the car's grid cost today

A new sensor, *EV grid cost today* (*Elbil netomkostning i dag*), shows what the car's charging from the grid cost today. Every 5 minutes it adds the car's power, up to the grid import, times the buy price at that moment. Grid import is counted against the car first: the car is the large load, and when the battery runs the house, the grid is what feeds the car. Power the car gets from the battery or the sun is not counted. The kWh from the grid are in the `kwh_from_grid` attribute. The sensor resets at midnight.

*Total savings today* is unchanged. Grid charging does not lower it, because it compares with buying everything from the grid, and the car's grid charging costs exactly that; the new sensor shows that cost on its own.

### Fixed — a restart no longer resets the short-term solar correction

Every 15 minutes Solar AI compares actual solar production with the forecast and corrects the next two hours by the ratio over the last hour. The samples were kept in memory only, so a restart reset the correction to neutral. When the sun was producing more than forecast, the first plan after a restart therefore saw too little sun and could plan a grid buy at midday; the next plan, once a new 15-minute slot had closed, dropped it again. The samples are now kept with the stored data, and samples younger than two hours are restored at start-up.

### Fixed — the solar forecast is kept across a restart

At start-up Solar AI can ask for the solar forecast before the solar source (Solcast, Forecast.Solar) has finished loading. The forecast was not kept, so until the retry five minutes later the plan saw no sun at all and could plan grid buys in the middle of a sunny day. The last forecast is now kept with the stored data and restored at start-up when it is less than 12 hours old; the fetch keeps retrying every five minutes until a fresh forecast arrives.

### Fixed — charger lifetime energy on the FoxESS Modbus backend

*Charger lifetime energy* (*Lader livstidsenergi*) only grew from the totals of completed OCPP sessions, so on the FoxESS Modbus backend it never changed. It now adds the energy between two power readings from the charger (their average × the time between them) on every EV control tick. The power register has 0.1 kW steps, so the total is accurate to a few percent. A gap over 2 minutes between readings, after a lost connection or a restart, is not counted. Energy delivered before this release is not added afterwards. The OCPP backend is unchanged.

### Changed — the dashboard lives at `/solar-ai`

- The bundled dashboard's navigation targets use `/solar-ai/…`, the address the integration creates the dashboard at, instead of `/battery-arbitrage/…`. A hand-imported copy at `/solar-ai` works without changes, and `create_dashboard` with `url_path` still points the links at any other dashboard it writes to.
- A Solar AI dashboard still at `/battery-arbitrage` is moved once, at start-up. When there is no dashboard at `/solar-ai` yet, its contents are copied there with the links pointed at `/solar-ai`, so your own edits are kept. The new dashboard takes the old one's place in each user's saved sidebar order, instead of landing at the bottom. The old dashboard is hidden from the sidebar, not deleted, and a notification says it can be deleted in *Settings → Dashboards*. Restart Home Assistant once afterwards so *Settings → Dashboards* shows the change. A dashboard at `/battery-arbitrage` that does not use Solar AI cards is left alone.

### Added — colour themes for the dashboard cards

The *Card style* select (*Kortstil*) has five built-in themes next to *Native* and *Rounded*. Each sets its own colours and shape for every Solar AI card, independent of the Home Assistant theme:

| Theme | Look |
|---|---|
| Control room (*Kontrolrum*) | Dark blue-grey cards, amber, blue and green accents, large corner radius |
| Daylight (*Dagslys*) | White cards, dark text, blue, green and red accents |
| Nordic (*Nordisk*) | Dark slate cards, frost-blue accents, muted green, yellow and red |
| High contrast (*Høj kontrast*) | Black cards, white text, bright accents and strong borders |
| Glass (*Glas*) | Translucent frosted cards with a soft blue and amber glow, a light top edge and soft shadows. Each card carries its own glow, so it reads as glass on a flat background; over a wallpaper the background blur shows through. On screens up to 600 px wide the corners are smaller and the blur lighter |

- A theme sets the Home Assistant colour variables, corner radius and border inside each card, so every element follows. The page background between the cards still follows the Home Assistant theme.
- All cards switch at once when the select changes. *Native* and *Rounded* look as before, and *Native* stays the default.
- The select is now on the dashboard's *Advanced setup* page (*Avanceret opsætning*), in the *Appearance* (*Udseende*) card. Existing dashboards get the new card by running the `battery_arbitrage.create_dashboard` service with `force: true`, which replaces the Solar AI dashboard with the bundled version.

---

## [1.32.5] — 2026-11-27

### Fixed — Vores Elnet and Elnet Midt tariffs were not loaded

The grid company list had two GLNs that no longer carry tariffs. Vores Elnet publishes no tariffs under 5790000681075 after 2024. Elnet Midt's 5790001088231 has no Nettarif C record and nothing after October 2025. For both, the tariff refresh found no current grid tariff, logged "Tariff schedule fetch partial — DSO ok=False" and kept an empty cache. The feed-in tariff lookup failed for the same reason.

- Vores Elnet now uses GLN 5790000610976 and Elnet Midt uses 5790001100520. Both carry the company's current tariffs, including Nettarif C.
- An existing install with one of the old GLNs is switched to the new one when Solar AI starts. No action is needed.

### Fixed — solar chart legend named Solcast for every source

The *Solar forecast (48h)* chart labelled its bars "Raw (Solcast)" whatever the selected forecast source. The bars show the forecast from the selected source, so the label is now "Raw forecast" ("Råt forecast" in Danish). An existing dashboard keeps the old label until it is created again with `force: true`.

---

## [1.32.4] — 2026-11-27

### Fixed — prices and amounts show the chosen currency

The currency setting now applies everywhere Solar AI shows a price or an amount. Before, only part of it followed the setting, and the rest said DKK or kr whatever currency was chosen.

| Where | Before | Now |
|---|---|---|
| Status card: buy price, sell price, saved today | kr | The currency from the sensor unit |
| Dashboard tables: export income, net balance | kr | The currency from the sensor unit |
| Sensors: export income, import cost, net balance, total savings (three), feed-in tariff, minimum export price, price forecast | DKK, DKK/kWh | The chosen currency |
| Settings sliders: minimum spread and the other five price settings | DKK/kWh | The chosen currency per kWh |
| Decision reasons and action-log notifications | DKK, DKK/kWh | The chosen currency |
| Names of the electricity duty and battery wear cost settings | Ended in "(DKK/kWh)" | No unit in the name; the unit is shown next to the value |

With DKK as the currency, the status card and dashboard tables show DKK where they showed kr.

The status card, sensors, settings and messages change when Solar AI is updated. The dashboard tables change when the dashboard is created again with `battery_arbitrage.create_dashboard` and `force: true`, which replaces the dashboard's contents.

On an installation with a currency other than DKK, Home Assistant reports a unit change for the sensors above under *Developer tools → Statistics*, where the recorded history can be adjusted.

---

## [1.32.3] — 2026-11-26

### Fixed — Forecast.Solar forecast was never read

With Forecast.Solar as the solar forecast source, Solar AI read a `watts` attribute from the selected entity. The Forecast.Solar integration built into Home Assistant has no such attribute on its sensors, so every refresh returned no data, the log showed "Solar forecast returned no rates — keeping cached data", and the optimiser planned without a solar forecast. Quick setup selects Forecast.Solar by default, so installs set up that way were affected.

- Solar AI now reads the forecast from the Forecast.Solar config entry that owns the selected entity, through the same call the Energy dashboard uses. Any sensor of the integration can be selected.
- Each period's energy (Wh) is converted to average power over the period, so hourly (free account) and shorter (paid account) periods both work.
- A `watts` attribute on the entity is still read when the integration call returns nothing, for custom integrations that provide one.
- The setup help text no longer mentions the `watts` attribute.

---

## [1.32.2] — 2026-11-25

### Fixed — tariff refresh no longer fails for hours on HTTP 429

Energi Data Service limits requests per IP over a short window and answers HTTP 429 with `Retry-After: 60`. The daily tariff refresh sent its six DatahubPricelist queries at once and retried a 429 after 1.5–5 seconds, inside the same window, so every query failed again. The whole round was repeated every 10 minutes and could fail for hours. The cached tariffs stayed in use, so prices were not affected, but a tariff change could arrive hours late.

- DatahubPricelist requests are sent one at a time, at least 65 seconds apart. Requests up to 30 seconds apart were refused; 75 seconds apart they all succeeded. A refresh now takes about five minutes, once a day.
- A 429 waits for the time in the server's `Retry-After` header before the next attempt.
- An identical query within 10 minutes is answered from memory. The DSO query that the tariff schedule and the feed-in tariff both used is now sent once.
- The refresh runs as a background task, so the paced requests never hold up the 15-second update that drives the inverter.

---

## [1.32.1] — 2026-11-25

### Fixed

- **Blocking call when the built-in OCPP server starts.** Solar AI imported the OCPP library inside its setup, so the library read its JSON schemas from disk inside Home Assistant's event loop, and Home Assistant logged "Detected blocking call". The OCPP module is now imported with the rest of the integration, which Home Assistant does in its import executor. Installs with the built-in OCPP server switched off were not affected.
- **Inverter ID help text.** The setup wizard called the inverter ID "a hex string". The FoxESS Modbus service accepts the inverter's friendly name in that integration or its device ID; a wrong value makes export-limit writes fail with "Unable to find an inverter". The text now says so, and the *Configure* page shows it too.

---

## [1.32.0] — 2026-11-24

### Added — Pstryk prices for Poland

Solar AI can take its buy and sell prices from Pstryk, the Polish dynamic-tariff retailer. In *Configure → Buy-price source*, choose **Poland (Pstryk)** as the country, choose **Pstryk** as the buy-price mode and enter the API key from the Pstryk app.

| What | In Pstryk mode |
|---|---|
| Price curve the optimiser plans over | Pstryk's hourly prosumer (sell) price, today and tomorrow once published |
| Buy price per slot | Pstryk's gross price for the same hour, used as it is |
| Sell price | Pstryk's prosumer price, with no sell-side fee and no feed-in tariff deducted |
| Danish tariff, elafgift, VAT and the Energinet tariff fetch | Not applied |

- Prices are fetched once an hour in one request. Tomorrow's prices are used once Pstryk has published a full day; incomplete or placeholder days are skipped.
- A rejected API key pauses requests for an hour and logs an error. HTTP 429 pauses requests for the time Pstryk asks for. A failed fetch keeps the last good prices.
- The API key is stored in the integration's configuration and sent only to Pstryk's API.

This is new and has not yet run on a Polish installation. It needs testing with a real Pstryk account before it can be called supported.

### Changed

- The buy-price step redraws itself when the country changes, so the price sources for the new country can be chosen without saving and reopening.
- PLN is available in the currency lists.

---

## [1.31.9] — 2026-11-19

### Changed — every change is checked before release

Changes now reach `main` through a pull request from the `dev` branch, and a release is made only when all checks pass:

| Check | What it does |
|---|---|
| Tests | Runs the test suite |
| Hassfest | Home Assistant's validation of the integration |
| HACS validation | Validates the repository for HACS and the Marketplace |
| Lint and security lint | Ruff for syntax errors and undefined names, Bandit for medium and high severity security findings |
| Public content | Fails on private IP addresses and blocked terms in added lines and commit messages; warns on dates, DKK amounts and kWh figures that may come from one installation |

### Fixed — findings from the first check run

- The manifest lists `http` and `lovelace` in `after_dependencies`. The integration serves its card files and registers a dashboard resource through them.
- The Price area and Charging current step selects no longer have translated option labels. Their option values (`DK1`, `DK2`, `0.1`, `0.5`, `1.0`) are not valid translation keys. The selects now show the option values. Stored settings are unchanged.
- The OCPP setup step writes the charger backend URL as `ws://HA-IP:PORT/CPID/`. The angle-bracket form was read as HTML.
- The embedded OCPP server keeps listening on all interfaces, since chargers on the local network connect to it. The line is marked as reviewed for Bandit.
- The test requirements include `websockets`, which the OCPP server tests import.
- The test suite runs in CI. Tests that created their own event loop are async tests, pytest-asyncio runs in auto mode, and the Tests job runs in Danish local time, which the peak-block and plan-time tests assume.
- The config flow tests cover the current setup wizard: the stop when FoxESS Modbus is missing, quick setup from source choice to a created entry, and the error for an unreachable EVCC. The previous tests described the first release's wizard.
- The manifest keys are sorted as hassfest requires.

---

## [1.31.8] — 2026-11-18

### Fixed — grid charging and export with EVCC controlling the battery

Solar AI no longer sets EVCC's battery mode to `hold` when it starts grid charging or export. When EVCC controls a FoxESS battery, EVCC carries out `hold` by switching remote control off, setting the work mode to Self Use and writing 0 A to Max Discharge Current. That cancelled Force Charge and Force Discharge: the work mode select still read Force Charge, but the battery took no power. The 0 A limit stayed until Solar AI was switched off.

Only installations on the EVCC or Hybrid data source are affected. The FoxESS data source never sent a battery mode to EVCC. The battery lock in Full EV mode still sets `hold`, as before.

If EVCC shows the battery discharge as locked, switch Solar AI off before updating and on again after. Switching off returns EVCC to `normal`, which restores Max Discharge Current.

> [!IMPORTANT]
> Solar AI does not keep track of a `hold` it sent across a Home Assistant restart. After a restart it treats EVCC's `hold` as EVCC's own decision and stops grid charging and export. Switching Solar AI off then does not release it: EVCC must be returned to `normal` on the EVCC side.

---

## [1.31.7] — 2026-11-14

### Fixed — a schedule card without weekdays said it was active

A charge schedule runs only on the weekdays selected on its card, and the controller skips a schedule with none selected. The card still showed *Active* (*Aktiv*) when it was switched on, so a schedule with its times and mode set but no weekday never charged the car, with nothing on the dashboard to say why. Schedules 2-4 start with no weekdays selected.

A card that is switched on with no weekday selected now shows *No days selected, not running* (*Ingen dage valgt, kører ikke*) in the warning colour. Scheduling itself is unchanged and is the same for the OCPP and FoxESS Modbus charger backends.

---

## [1.31.6] — 2026-11-11

### Changed — plain H3 listed as not supported

The Supported inverters table lists the plain H3 (not Smart or Pro) as Not supported instead of Untested. Grid charging does not work on this model over Modbus: work mode register 41000 has no Force Charge option, and the inverter rejects the remote power register 44002 (reported on firmware Master 2.23). H3 Smart and H3 Pro use different registers and are not affected.

No change in behaviour.

---

## [1.31.5] — 2026-11-05

### Changed — install instructions cover the Marketplace

Home Assistant 2026.11 includes HACS as the built-in Marketplace, and HACS can no longer be installed on 2026.11 or newer. The installation guide now gives both routes:

- Home Assistant 2026.11 or newer: *Settings → Marketplace → Add from link*, then install Solar AI. The setup opens directly when Home Assistant can load the integration, so no restart is needed for a first install.
- Home Assistant 2026.10 or older: HACS custom repository, as before.

An existing HACS install moves into the Marketplace when Home Assistant is updated and keeps receiving updates. The prerequisites now say where to install the FoxESS Modbus and Solcast integrations, and the Growatt guide names both routes for SolaX Inverter Modbus.

No change in behaviour.

---

## [1.31.4] — 2026-10-31

### Changed — notes no longer quote figures from one installation

The CHANGELOG, the README, code comments and earlier release notes quoted dates, prices and battery sizes from the installation the changes were tested on. Those figures do not apply to other installations and are removed; what each change does is described as before. Setting ranges and defaults, published tariff and tax rates, and release dates are kept.

The 1.31.3 replay result is now given as relative figures and corrected: the first version read the recorded price and forecast snapshots at the wrong times.

No change in behaviour.

---

## [1.31.3] — 2026-10-31

### Fixed — the night bridge filled the battery whatever the shortfall

Since v1.24.0 the night bridge filled the battery to the top whenever the price was in the day's cheapest quarter and the 24 h solar forecast was below the house's 24 h need. From October to February that holds on nearly every day, so most nights bought to 100 %. The fill-up is removed: the night bridge buys its shortfall only.

### Fixed — the night bridge bought for hours that cost no more than the buy

The night bridge bought the whole shortfall until the sun covers the house again, at the cheapest price before then. When Solcast is unsure, the bridge is sized on its low estimate and can run into the next evening. It then counted the night's own hours and the midday as part of the shortfall, though they cost about the same as the buy.

Each hour of the need now counts only when its own price is above the buy price after round-trip losses and *Battery wear cost*. The energy already in the battery covers the first hours. An hour without a known price still counts, as before.

### Fixed — peak cover bought what the sun would have filled

- A need for the 17-21 h block larger than the battery counted as short even at 100 %, so peak cover bought whatever the sun did. It now counts only what a buy now can still add at 17:00, which is nothing when the sun fills the battery before then.
- Peak cover waits until the sun is done when that is cheaper. It compares buying now, paying the price now and selling the sun the buy pushes out, with letting the median-forecast sun fill its part and buying the rest after the sun at the cheapest price before 17:00. A cheap night still buys at night when its price is below what the sun sells for.

In a ten-day replay on recorded prices, solar, house load and forecasts, run through the integration's own sizing code (plan buys and sales left out, as this release does not change them), net cost fell by about 3 %, with one day slightly higher; about 5 % less was bought for the battery; solar exported while the battery was full fell by about a fifth; imports at 17-21 h were unchanged. These figures were corrected after release; the first version read the recorded price and forecast snapshots at the wrong times.

### Known limitation

When Solcast is unsure (its low estimate below 60 % of the median), the night bridge plans on the low estimate. If the next afternoon and evening cost more than the night after losses, it still buys for them at night, and a sunny day then finds the battery full. In the replay of such a day the battery still reached about 94 % by 07:00.

---

## [1.31.2] — 2026-10-30

### Fixed — the battery bought in one-minute bursts near full

Every grid buy stopped as soon as the room left in the battery fell below 0.5 kWh, the room a buy needs to start, a few percent below full. The house then used 1 % and the buy started again: recorded nights show strings of 100-140 second buys from 95 % to 96 %, 16 in one night. The plan also asked for top-ups at 96-99 %, which could only run as these bursts.

- 0.5 kWh of room is now needed to start a buy, not to keep one going. A started buy runs until what it was started for is covered (the planned slot, or the night bridge or peak cover shortfall) or the battery is full. This applies to the plan, the night bridge, the peak cover and buys at a negative price. A manual charge still stops at 0.5 kWh of room.
- The optimiser no longer plans a buy with less than 0.5 kWh of room, the same rule sales have followed since v1.24.0. A buy that is already running may finish in the current slot when the plan is re-solved.

### Fixed — a top-up at a high price could be sold below the minimum gain

The check that energy bought from the grid sells only at *Minimum arbitrage spread* over its cost used the average cost of all buys before a sale. A dear top-up just before a sale passed because it was averaged with energy bought earlier at a lower price. When the check failed, it removed the sale, not the buy.

A buy that starts at or above the export floor adds energy beyond the house reserve; when a sale follows before the sun refills the battery, that energy is sold. Each such buy must now earn the minimum gain on its own against every sale it feeds. A buy that does not is removed from the plan, and the sale is kept. Buys below the export floor fill the house reserve and are not affected.

### Changed — the car is not part of battery buying

The optimiser took the car's learned charging habits into account when it planned battery buys. It expected the car to take about 3 kW of midday sun, concluded the sun would not fill the battery, and bought at night what the sun then filled. Battery buying is now sized on the house's use only:

- In *Full* mode the house battery is locked and the car charges from the grid; the scheduled mode does the same in its window.
- In the solar modes the car takes the surplus that is there. What it takes from the battery shows in the live SoC, and the plan is re-solved from it every 15 minutes.

The learned car habits no longer enter the plan, the night buy-back credit or the reactive buy decision. The grid import limit still includes the car's live draw.

In a replay of five recorded nights on recorded prices, solar and house load, the bursts went from 16, 3, 6, 0-1 and 0 per night to none; the cost per night was essentially unchanged; the house did not import at higher prices and no sale fell below the minimum gain.

---

## [1.31.1] — 2026-10-24

### Fixed — *Planned house use factor* could not be found or set to 1.25

- The setting was not on the bundled dashboard; it is now on the settings page under the reserve settings, with a help text in Danish and English.
- The slider moved in steps of 0.1, so a coverage such as 1.25 could not be set. It now moves in steps of 0.05 and shows two decimals.

---

## [1.31.0] — 2026-10-24

### Changed — *Planned house use factor* also covers the evening and the night

The setting scaled only the optimiser's plan. The buy before the 17-21 block (peak cover) and the night reserve were sized on the forecast alone, so the battery could reach the expensive hours and the night with no more than the forecast need, and sat at a low level until the next cheap hours or the sun. The factor now also:

- sizes the buy before the 17-21 block (forecast evening use, inverter standby and the learned heavy-evening cover, times the factor);
- sets the lowest margin of the night reserve: the reserve covers at least the factor times the forecast night use. The learned margin is used when it is higher.

When to buy is unchanged: the optimiser buys in the hours that cost less, after charge losses and wear, than the hours they cover, up to the next cheaper hours or the sun. The minimum gain still decides any sale. At 1.0, the default, nothing changes.

In a 9-day simulation on recorded prices, solar and house load (the plan and the night reserve; the evening buy not modelled), a factor of 1.1-1.3 halved the time the battery spent at 25 % or below (25.8 h to 13.5 h) and cut house imports in the dearest hours by about four fifths, at a small cost once the fuller battery at the end is valued.

---

## [1.30.3] — 2026-10-21

### Fixed — battery sales below the minimum gain

- **Spare solar in the battery sold below *Minimum arbitrage spread*.** Since v1.24.0, energy above the night reserve that the sun refills counted as spare solar and sold at any price above *Minimum export price*. It sold below the setting at night. The setting is now also the lowest price battery energy sells at, in the plan and when a sale starts. Solar exported because the battery is full is not a battery sale and still follows *Minimum export price*.
- **The plan could buy from the grid to sell later below the minimum gain.** When the plan bought at midday and sold in the evening, the house's use in between made the evening sale count as solar, so a 1.75 buy and a 2.00 sale passed. The optimiser now checks its own plan: a sale that follows a grid buy before the sun has filled the battery must beat that buy by the minimum gain. Sales that do not are removed and the plan is solved again.

### Changed — sales wait for the best price through the night

The optimiser planned with the current night floor for the whole night. As the night went on the floor fell, a little energy appeared above it at each step, and the optimiser sold it at once because it saw no later chance. It now gets the floor for each slot of the night (the reserve less the house's forecast use until then, never below *Minimum SoC* for export), so it can wait for the best price. While a planned night charge or a buy-back credit lowers the reserve, the flat floor is kept, because those credits only apply once the charge has happened.

In a 10-day simulation on recorded prices, solar and house load, the change made no battery sale below the setting (the previous version made four) and bought much less from the grid, at the same net cost.

### Documentation

- *Minimum arbitrage spread* help text and README: battery energy is never sold below it; a sale bought back from the grid must beat the buy-back by it, and energy charged from the grid must sell at least this much above its cost.

---

## [1.30.2] — 2026-10-18

Fixes from an audit of 10 days of recorded decisions against the settings, and of every place each setting is enforced.

### Fixed

- **Energy bought from the grid was sold below the minimum gain.** *Minimum arbitrage spread* (Danish: *Minimum gevinst pr. kWh*) applied only to a sale bought back afterwards, not to energy charged from the grid and sold later, which is what the setting describes. Solar AI now tracks the energy charged from the grid that is still in the battery and its average buy price. Selling it needs the minimum gain over that price, in the plan and when a sale starts. Grid energy counts as the first to leave the battery, so once the house has used it, spare solar sells as before.
- **The night bridge bought at midday before the next day's prices were out.** Until about 13:00 the known prices end at midnight, so a midday slot could look like the cheapest before the bridge ends when the night turned out cheaper. The bridge now waits until 13:30 while the prices do not reach the end of the bridge, unless the battery would not cover the house's forecast use until then.
- **The optimiser read the battery-first threshold as 0 % until the slider was moved.** The EV controller used the default of 80 %. The optimiser now uses the same default.
- **The reason for a charge the optimiser planned showed a cheapest-quarter test it had not passed**, for example "1.49 ≤ p25 1.48". It now reads "Optimiser plan: buying at … DKK/kWh".

### Documentation

- **Solar AI switch:** the help text now says it stops battery control only. Car charging (EV mode, Auto-Full) and the minimum export price stay active while it is off.
- **Auto-Full on negative price:** the help text now says it triggers on the all-in buy price at or below 0, not on the spot price.

### Tests

- Removed the tests for the self-learning discharge margin, removed in v0.75.x. Updated the temperature-bucket tests to the seven buckets introduced in May.

---

## [1.30.1] — 2026-10-18 — Hotfix

### Fixed — battery sales below the minimum gain

Two gaps let the battery sell in the evening at a price below *Minimum arbitrage spread* (Danish: *Minimum gevinst pr. kWh*), with the energy bought back from the grid the same night. It sold below the setting and planned a further sale whose night buy-back cost more than the sale earned.

- **A night need larger than the battery was not counted as a grid buy-back.** The night reserve is capped at 85 % SoC. When the reserve does not fit under the cap, the night bridge buys what the battery cannot hold, so energy above the capped floor is bought back from the grid. The sale was treated as spare solar and checked only against *Minimum export price*. It now needs the minimum gain.
- **A sale bought back from the grid was checked against the sell price, not the gain.** When grid buys hold the night, the optimiser compared the sell price itself with the minimum gain, so any sell price above the setting passed. It now requires the sale to beat the grid buy-back by the minimum gain, as every other battery sale does.

---

## [1.30.0] — 2026-10-18 — Major update

A review of the buy, sell and car-charging decision logic. Each fix below corrects a case where Solar AI bought, sold or held at the wrong time. No settings change, and existing settings keep their meaning.

### Fixed — night reserve

- **The night bridge and peak cover counted the discharge loss twice.** The need was in battery-side kWh, but the energy in the battery was reduced by the discharge leg again before the two were compared, so each buy was too large by the discharge loss. Both now compare battery-side kWh.
- **The Solcast low-estimate rule mixed corrected and raw forecasts.** The 10th percentile is used for the night reserve when it is below 60 % of the median. The test compared the raw 10th percentile with the median after the learned accuracy correction, and then used the 10th percentile uncorrected, so the rule moved with each hour's correction. The choice is now made on Solcast's own figures and the correction applies to the figure used.
- **The night bridge's fill-up stopped when the gap was covered.** Since v1.17.0, at a price in the day's cheapest quarter with little sun forecast, the bridge was documented to fill the battery, but the buy ended the tick the shortfall reached 0. It now keeps buying while the price and the forecast still qualify.

### Fixed — optimiser

- **A top-up that did not fit a whole 15-minute slot was priced as a loss.** The optimiser paid for the full slot and counted the part above the maximum SoC as sold back, although Force Charge stops at the maximum. A last top-up before the 17-21 h peak could be skipped. It now pays only for the room left.
- **Grid import and solar spill were priced in battery-side kWh.** A deficit is now priced at what the meter imports and spill at what it exports.
- **A car on Full that has stopped drawing was planned at its learned maximum.** A car left on Full after it is full drew nothing, but the plan reserved about 10 kW of the sun for it and could buy what the sun would have filled. The learned maximum now applies only to a car that drew recently.
- **A car that is not plugged in took sun in the plan.** The learned hour-of-day car draw is no longer applied in the next two hours while no car is plugged in.
- **The plan's SoC path used the full charge rate while the car was drawing.** It now uses the same reduced rate as the optimiser's own calculation.

### Fixed — selling

- **Manual export was cancelled on its first tick most of the winter.** The hold checked the energy above the floor minus the next 24 hours' net house need, which is 0 when the sun is low. It now runs until nothing is left above the floor.
- **EVCC live-data mode: a charging car read as solar going to export.** EVCC's home power leaves out its loadpoints, so the car's draw is now subtracted before a planned sale is checked against the solar surplus.

### Fixed — car charging

- **Auto-Full on negative price never started on the FoxESS Modbus charger.** It read the plug state from the OCPP charger only. It now uses the plug state both charger backends keep.
- **Solar + battery mode: solar above the 4.14 kW baseline went into the house battery** while it was below the battery-first threshold. It now goes to the car at any SoC.
- **An auto-Full promotion and the Full-mode battery lock were lost on a restart.** A restart during a negative-price window left the car on Full with nothing to switch it back, and a restart with the lock engaged could leave the inverter's discharge current at 0 A. Both are now stored and picked up after a restart.

---

## [1.24.3] — 2026-10-18

### Fixed — night bridge bought at midday when the sun would fill the battery

Before buying for the night, the night bridge checks whether the solar surplus expected before dark covers the shortfall. It compared the surplus with the whole night shortfall, even when that was larger than the room left in the battery. A night need the battery cannot hold cannot be stored from either source, so the check failed on a sunny afternoon and the battery was filled from the grid while the sun would have filled it, pushing that solar out to export. The check now compares the surplus with the smaller of the shortfall and the battery's free room. The rest of the night need is bought by the night top-up, after the evening has drawn the battery down. Today's plan uses the same test.

---

## [1.24.2] — 2026-10-17

### Fixed — price settings read "unavailable" on the settings page

VAT, electricity duty and spot markup only apply in the manual price mode, or with Strømligning when manual overrides are on. Otherwise the supplier's price already contains them and Home Assistant marks the three settings unavailable, which the settings page showed as "unavailable %" and "unavailable DKK/kWh". The page now shows *Included in the supplier price* (Danish: *Indregnet i leverandørprisen*) for them. The dashboard entities card takes a new optional `unavailable_text` per row for this.

---

## [1.24.1] — 2026-10-17

### Documentation — settings screenshots

The README *Screenshots* section has two images of the settings page: the master switches and battery limits, and the optimiser and notification settings. The *Customisable* section links to them. No change to the integration.

---

## [1.24.0] — 2026-10-17

### Added — sell in the evening, buy back in the night

The dynamic discharge floor reserved the house's whole night need, so the battery could only sell what lay above it. With the floor at its 85 % cap this was a few percent, and sales lasted one to five minutes. The floor did not count that the night bridge buys energy back at night. When selling now earns more than buying back costs, after round-trip losses and wear, the floor now keeps only the house's use until the night bridge's buy-back slots. Those slots are taken cheapest first, as the night bridge buys them, and count only as far as they can refill the battery within the sustained charge rate, the grid import limit, the house's use and the car's expected draw in that hour. When buying back does not pay, the floor is unchanged.

The *Minimum arbitrage spread* setting decides how much a sale must beat the buy-back by: the floor only lowers for a buy-back that clears it.

### Changed — energy the sun will replace sells above the minimum export price

A battery sale refilled by later sun needed a sell price of at least the *Minimum arbitrage spread*. Such energy is excess solar, so it now sells at any price above *Minimum export price*; the optimiser's value function still accounts for wear. This applies while the night floor holds the whole night's need in the battery, so the sun, not a night buy, refills it. When planned grid buys or the buy-back credit count against the night reserve, or the dynamic floor is off, the sale needs the *Minimum arbitrage spread* as before.

### Fixed — a sale stopped short of the floor

A sale stopped as soon as less than 0.5 kWh was left above the floor, so every sale kept that much unsold. A sale that has started now runs to the floor, and so does a manual export. The optimiser no longer plans sales below 0.5 kWh, which never ran and only showed in the plan.

### Changed — charge windows from the sustained charge rate at the battery's temperature

The optimiser planned charging with the 90th-percentile charge rate of the battery's temperature band. A cold battery charges slower, so the plan left too few slots. The optimiser, the night bridge and the peak cover now size their windows with the sustained rate, the mean of the observed charge power in that band. The night bridge and the peak cover take the cheapest slots before the deadline until the shortfall is covered at that rate, instead of only slots within 5 % of the cheapest. The inverter is still asked for the learned rate. Force Charge ticks where the setpoint was cut for the grid import limit no longer count as charge-rate samples.

### Documentation — supported inverters

The tested FoxESS H3-10.0-Smart and the H3 Smart series are listed as verified with v1.24.0.

### Documentation — customisable settings

The README has a *Customisable* section near the top that lists every setting behind the buy, sell, night reserve and EV charging decisions, with what each decides and its default.

### Documentation — screenshots

The README has a *Screenshots* section with five images of the bundled dashboard: front page status and charge mode, front page price and solar charts, *Prices & Plan*, *History* and the EV mode picker. Savings totals and dates are masked.

### Fixed — the night bridge and the peak cover did not buy at negative prices

Both required the price limit of their buy window to be above 0, so with a negative cheapest price they never bought. The 5 % allowance above the cheapest price was computed as cheapest × 1.05, which for a negative price lies below the cheapest price. Both now accept negative prices, and the allowance is 5 % of the cheapest price's size above it.

### Changed — the sale reason shows the buy-back

The reason for a sale showed a "spread" that divided the house's grid cost until the cheapest hour by the few kWh being sold, giving values far outside any real margin, and an amount that subtracted the house's whole 24-hour need. It now shows the sell price, the night buy-back price and the margin per kWh after losses and wear, or that the energy sold is above the night reserve, and the energy above the floor.

The *Net arbitrage spread* sensor, shown as *Arbitrage-spread* on the *Prices & Plan* page, used the same calculation. It is now the sell price minus the cheapest buy price ahead after charging losses, the measure the optimiser compares with *Minimum arbitrage spread*.

---

## [1.23.7] — 2026-10-14

### Fixed — Scheduled did not return to the default mode when the car was plugged in again

A plug-in sets the EV mode to *Default mode on connect*. Since v1.11.0 *Scheduled* was exempt, so a schedule chosen before the car came home was not undone on arrival. The exemption had no end: once the car had been unplugged and plugged in again, the mode stayed *Scheduled* until changed by hand, and the next night's window charged again. Scheduled is now kept on the first plug-in after it is chosen only. After the car has been unplugged in Scheduled, the next plug-in returns to the default mode, like every other mode. The state is stored, so it survives a restart. Both charger backends.

### Fixed — a Home Assistant restart reset the EV mode as if the car had been plugged in

The last plug state was only kept in memory and started as unplugged, so the first reading after a restart with the car plugged in counted as a plug-in and set the mode to *Default mode on connect*. A mode chosen by hand, such as *Full power*, was lost on every restart. The plug state is now stored and restored at startup. On the OCPP backend a charger that has not reconnected yet (status *Unavailable*) no longer counts as unplugged. A car plugged in while Home Assistant was down still gets the default mode. On the first start after this update, with no stored plug state yet, the first reading is taken as the starting point and does not change the mode.

### Documentation — supported inverters

The tested FoxESS H3-10.0-Smart and the H3 Smart series are listed as verified with v1.23.7.

---

## [1.23.6] — 2026-10-12

### Documentation — charger control over OCPP or Modbus TCP

The recommendation at the top of *Using Solar AI with EVCC* now names both ways Solar AI controls a charger: over OCPP 1.6 through the embedded OCPP server, for any OCPP 1.6 charger, and over Modbus TCP for a FoxESS charger, which adds single-phase charging from about 1.4 kW. EVCC is recommended only for chargers that support neither.

### Documentation — supported inverters

The tested FoxESS H3-10.0-Smart and the H3 Smart series are now listed as verified with v1.23.5. No change to the integration.

---

## [1.23.5] — 2026-10-12

### Fixed — in EVCC live-data mode the car was taken out of house load twice

EVCC reports `homePower` without its loadpoints (grid + PV + battery − charge power). Solar AI subtracted the EVCC charge power from it again, so while a car charged the house load read too low, down to 0 kW. The learned house load, the overnight reserve and the peak cover then learned too little use for those hours. In EVCC mode only a car EVCC does not see, on the embedded OCPP server or the FoxESS Modbus charger, is now subtracted. Hybrid and FoxESS-only mode are unchanged.

### Fixed — only the first EVCC loadpoint was read

The car's charge power came from the first EVCC loadpoint only, so a car on a second loadpoint was learned as house use. All loadpoints are now added up.

### Documentation — EVCC with FoxESS-only mode

In FoxESS-only mode Solar AI does not read EVCC and cannot see a car whose charger EVCC controls; the inverter's house load includes it, so each charging session is learned as house use. The *Using Solar AI with EVCC* section now warns against that combination, and the *Live data mode* table no longer recommends FoxESS only for any EV that does not draw from the house battery. The section also recommends letting Solar AI control the charger through the embedded OCPP server or the FoxESS Modbus charger connection, which sees the car in every mode.

---

## [1.23.4] — 2026-10-11

### Changed — the reserve-cap warning names the cause and the setting that acts

*Model health* reported "Reserve factor pinned at max (2.0): overnight need exceeds the cap — consider raising it". The cap is fixed in the code, and the *Reserve safety factor* setting applies only until seven nights are learned, so the advice pointed at nothing a user could change. The warning now reads: on the given share of learned nights the house used more than twice its forecast between 22:00 and 06:00; check for night loads Solar AI does not see, such as a car on a charger outside Solar AI or electric heating, or lower *Reserve percentile*. When the factor sits at the cap, the battery holds back more for the night than an ordinary night needs.

---

## [1.23.3] — 2026-10-09

### Changed — documentation refers to documents by name

The README, the CHANGELOG and the supported inverters data named documentation files by their file names. They now use plain names, such as *the Growatt support plan* and *the configuration reference*; the links are unchanged. No change to the integration.

### Changed — maintainer tooling

- The deploy script reads the Home Assistant token from the `HASS_TOKEN` environment variable only.
- An internal maintainer notes file is no longer part of the repository.

---

## [1.23.2] — 2026-10-08

### Fixed — the overnight bridge buy stopped short and then bought in one-minute bursts

The overnight bridge buy started when the battery was at least 0.5 kWh short of the night's need and stopped as soon as it was less than that. Every buy therefore left up to 0.5 kWh unbought. The house then drew the battery back over the threshold within minutes, which started a new buy that ran for about a minute. Recorded nights show strings of one-minute charges of one percent each. A buy that has started now runs until the shortfall is gone. The start threshold and the price rule are unchanged.

### Changed — peak hours with a low battery are not learned as house load

When the battery is low in the expensive 17-21 h hours, a household tends to cut its use. The house load forecast learned those hours like any other, so the next forecast predicted the reduced use, the plan bought less, and the battery ran low again. An hour from 17:00 to 21:00 that starts below 30 % SoC is now left out of the house load history. Hours outside that window, and hours that start at or above 30 %, are learned as before.

### Added — peak cover for the 17-21 h block

The night bridge buys at the cheapest price before the morning, which can fall after the expensive 17-21 h block. The optimiser buys for the forecast mean, so an evening with heavy cooking ran the battery out during the block and the rest came from the grid at peak price.

Before the block, Solar AI now checks whether the battery will hold the block's forecast house load plus a cover at 17:00, after the forecast sun and house use until then. If it will not, it buys the difference at the cheapest price before the block, provided the block's average price is still higher after battery losses (round-trip efficiency) and battery wear (degradation cost). A started buy runs until the shortfall is gone, like the night bridge. It does not act while another charge is running, while exporting, or during the block itself.

The cover is learned, not set: for each of the last 28 days with all block hours recorded, how far the block ran above the forecast, floored at 0; the cover is the 90th percentile of those values, so it covers nine evenings in ten. It is 0 until seven evenings are recorded, and on an install whose evening use stays at the forecast. Like the night bridge, it runs only with the dynamic discharge floor on.

### Changed — the plan shows the night bridge and peak-cover buys

*Today's plan* listed only the optimiser's buys. The night bridge and the peak cover decide slot by slot, so a buy they were about to make did not appear, and the plan could read as if nothing would be bought while the battery was short for the night. The plan now includes the slots each of them expects to buy in: their qualifying slots in time order until the shortfall is covered at the learned sustained charge rate. The plan lists the start time of each buy or sell run (`01:15`) instead of whole hours (`01h`), so a buy in the 01:15 slot no longer reads as 01:00. Consecutive slots form one run. Charge and export each list today and tomorrow, with *none* for a day without a planned action (`Charge: today none  |  tomorrow 03:45, 13:30`); this replaces the separate *No trades today* text.

The *Today's plan* card shows two lines, *Charge* and *Export*, taken from the plan text; the hour timeline and the charge / export table are removed. It now sits between *Price breakdown* and the 24 h price card on the *Prices & Plan* page.

### Fixed — night bridge sizing kept after turning the dynamic floor off

The night bridge reserve was only refreshed while the dynamic discharge floor was on, so after switching it off the last sized figure stayed in place. It is now cleared together with the peak block.

### Changed — the trade savings card is named *Trading gain*

The dashboard showed two cards called savings. *Total savings* is the saving at the meter: solar self-use, the battery and trading. The second card counts trades only: battery energy sold to the grid, and cheap grid charging valued at the expected spread. With no trades its figures do not change, which read as stuck history. The second card and its 7-day graph are now titled *Trading gain*, with the subtitle *Battery sales and cheap grid charging only*, on both the English and the Danish dashboard. The sensors and their entity ids are unchanged.

### Fixed — Danish text missing from the quick setup step

The quick setup step and the *FoxESS Modbus not installed* message had no Danish translation and showed in English on Danish installs.

---

## [1.23.1] — 2026-10-03

### Fixed — a missing load reading was stored as 0 kW in the hourly house load history

The first learning tick after a restart runs before live data has arrived, and the missing house load reads as 0 kW. The hourly history added in 1.23.0 counted it, which pulls that hour's mean about 8 % low when the restart falls early in the hour. Readings of 0 kW or less are no longer recorded.

### Added — supported inverters section in the README

A *Supported inverters* table near the top of the README lists tested, supported and untested models. It is generated from `supported_inverters.json` by `scripts/render_readme.py`, and a test fails when the README and the JSON disagree.

### Added — Growatt support plan

The [Growatt support plan](docs/GROWATT.md) records the planned Growatt support: scope limited to GEN4 hybrid inverters (MIN TL-XH, MOD TL3-XH, MID TL3-XH) whose firmware accepts VPP remote power control, connection through a ShineWLAN-X2 or an RS485-to-TCP adapter via the SolaX Inverter Modbus integration, every dependency, the control mapping against FoxESS, and the planned setup flow. Growatt is listed as *Planned, not available* in the supported inverters table. No Growatt code is included.

---

## [1.23.0] — 2026-10-02

### Changed — house load forecast from measured hourly history

The optimiser, the dynamic discharge floor and the night bridge took the house load from a per-hour exponential moving average that moved about 11 % a day toward each new value, per weekday / weekend. The weekend profile only updates two days a week, so it took four to five weeks to follow a change. Backtested over a winter, it ran low on the 16-24 h evening.

Solar AI now stores the measured house load per clock hour (excluding the car) for 35 days. Each hour's forecast is the weighted mean of the same hour on the same day type over the last 28 days, each day weighted 0.5^(age / 7 days). An hour with fewer than three days of history uses the moving average, which keeps learning as before; after an update the new method takes over hour by hour within about three weekdays and two weekends.

In a backtest of the evening 17-24 h forecast made at 17:00, using HA's long-term statistics with car hours excluded, the forecast error fell by about 16 % in winter and was unchanged in summer.

Planning on a higher percentile instead of the mean, and treating public holidays as weekends, were tested and did not improve the result reliably. A regression model on hour, day type, recent level and daylight did no better than the weighted mean.

### Added — same-day correction of the house load

From 15:00 to 20:00 the optimiser scales the rest of today's house load by the square root of measured / forecast load over the last six complete hours, clamped to 0.5-2. Backtested at forecast times from 10:00 to 20:00, it reduced the error by 4-16 % from 15:00 to 19:00 and increased it before 14:00, which is why it is limited to that window.

### Added — evening house load scorecard

At 17:00 the forecast for 17-24 h is logged for the method in use and for the moving average, and scored once the day is over. The new sensor *House load forecast error (evening)* shows the mean absolute error over the last 14 scored evenings, with the moving average's error on the same evenings as `mae_old_kwh`.

---

## [1.22.2] — 2026-10-02

### Fixed — grid charge planned while a PV+battery session ran on sun

In one recorded case the car was switched to PV+battery at 13:18. The sun (5.0-5.6 kW) covered the car's 4 kW and the house, and the battery kept charging. The optimiser still bought a quarter hour at 13:45 (Force Charge, 5.7-8.2 kW from the grid). It reserved the car's live draw for the next two hours as a fixed load, so the sun looked spoken for, the battery looked unable to fill before the evening, and the cheapest midday slot was bought.

A PV+battery session is no longer planned for: no reserved draw and no learned car load within the session horizon. What the car actually takes from the battery shows up in the live SoC, which every re-plan starts from. Fast mode and EVCC now/minpv are still planned as a fixed draw.

### Fixed — a mode change did not re-plan

The plan was re-solved every 15 minutes regardless of the car. In the same case the car went back to PV at 13:50:29, ten seconds after a re-plan, and the planned buy ran until 14:00. The optimiser now re-plans at once when the car's effective mode or plug state changes.

---

## [1.22.1] — 2026-10-02

### Fixed — Energinet's system tariff was missing from the grid tariff

Solar AI builds its own hourly grid tariff from DataHub: the DSO's C tariff plus Energinet's transmission tariff (40000) and system tariff (41000). The Energinet query asked for every record since 2022, oldest first, capped at 500. Energinet also publishes a daily network-loss tariff for consumers connected to the transmission grid (40021/40023), and those records filled the 500 before the 2026 system tariff was reached. The schedule carried 0.043 DKK/kWh for Energinet instead of 0.115, so every value built from it was 0.072 DKK/kWh low before VAT.

The Energinet codes are now filtered on the server, and the history query reads newest first. Records for two different Energinet codes are no longer merged when their rates are equal.

The schedule feeds *Nettarif denne time*, the buy prices in the 24 h price card and the price matrix, the buy price logged at the start of a grid charge, the savings and import-cost tracking, and the manual price stack used when Strømligning has no price for a slot. In Strømligning mode the optimiser takes Strømligning's all-in price per slot, which was correct throughout.

### Fixed — buy prices outside the optimiser left out the retailer's surcharge

The price card, the price matrix, the buy price logged at the start of a grid charge, the savings and import-cost tracking, and the cheapest-slot search in the export decision each computed the buy price from the manual stack (spot + markup + tariffs + elafgift, times VAT). In Strømligning mode the markup is 0, because Strømligning's price already contains the retailer's surcharge, so these prices left the surcharge out. They now use the same per-slot price as the optimiser: Strømligning's all-in price in Strømligning mode, and the manual stack in the other modes. With a retailer surcharge, the manual stack was low by that surcharge plus VAT in every slot, and further low before the tariff fix above.

### Fixed — a DSO tariff change was only found on its first day

The same history query, read oldest first, stopped at 500 records long before the current year for a DSO that publishes daily records, such as Dinel. A new tariff was found only by the separate start-from-today query, on the day it took effect; on later days the fetch returned nothing and the last good schedule was kept. A new tariff was therefore picked up only if a refresh happened on the day it took effect. Reading newest first finds the current record on any day.

### Changed — elafgift default is 0.008 DKK/kWh

Danish elafgift is 0.008 DKK/kWh in 2026. The default was 0.01. A stored value still at the old default is moved to 0.008 once; any other value is left as set.

---

## [1.22.0] — 2026-09-30

### Added — Planned house use factor

A slider (1.0-2.0x, default 1.0) that makes the optimiser plan as if the house uses that multiple of its learned hourly load. Above 1.0 a shortfall before the next refill shows up earlier, so the plan buys more and earlier before expensive hours, and sells less. In one recorded case, from 25 % at midnight, 1.0 planned one quarter-hour buy at night and one the next afternoon; 1.2 planned three at night and none the next afternoon, since with the higher load the next day's weak sun no longer filled the battery before the evening peak and the night price was lower. Buys remain whole quarter hours at the charge rate. Entity: `number.*_planner_house_load_factor` (*Planned house use factor* / *Planlagt husforbrug-faktor*).

### Fixed — `strings.json` was missing the dashboard missing-entities repair text

It had fallen out of step with `translations/en.json`; it is an exact copy again.

### Fixed — the optimiser planned on half the solar forecast

Solcast delivers the forecast in 30-minute periods and prices come in 15-minute slots. The optimiser looked up each price slot's solar by exact start time, so the :15 and :45 slots found no entry and were planned with no sun. Every plan saw half the forecast solar. On a clear day this showed the battery unable to refill from the sun and produced grid buys the sun would have covered: in one recorded case the plan bought at night and at midday for the next day, which reproduces exactly with half the solar and disappears with all of it. The same lookup fed the house-drag estimate in the export decision. Both now use the forecast period that covers the slot. The v1.17.1 note that the optimiser was unaffected by the 30-minute slot length was wrong.

### Fixed — the plan understated how fast the battery drains in the evening

The optimiser tracked SoC in whole percent and rounded after each 15-minute slot. On a typical home battery a wide range of house loads rounded to exactly 1 % per slot, so the plan drained the battery at a flat 4 %/h all evening and night. With ordinary evening loads the real rate was higher: from 100 % at 17:00 the plan showed 78 % at midnight where recorded evenings reached 60-67 %. The optimiser now interpolates between SoC states instead of rounding, and the plan's SoC path is carried as a fraction.

### Fixed — late-afternoon solar correction inflated by cloudy days

The per-hour solar correction was the median of actual/forecast ratios, with every sample counted equally. In the late afternoon, cloudy days produce samples with a forecast of 100-200 W and an actual output two to four times that, which pushed the 16-19 h factors to 1.05-1.28 and made the optimiser expect the sun to carry the house into the evening. Samples are now weighted by their forecast, so each counts by the energy it describes; the same data gives 0.97-1.02 for those hours. Midday factors change by less than 0.02. The *Solar confidence* percentile uses the same weighting, and 50 still equals the per-hour factor.

---

## [1.21.1] — 2026-09-30

### Fixed — grid charging at midday while the sun would fill the battery

On a clear afternoon with the car plugged in on PV mode, the planner scheduled a grid charge at the cheapest midday price although the forecast still held several kWh of surplus and the battery was 66–95 % full.

The optimiser models the car from its learned hour-of-day charging probability. Above the battery-first threshold that load takes the solar surplus ahead of the battery, so the model showed the battery unable to fill from the sun and bought the top-up from the grid. In practice a Force Charge takes the surplus first: the EV controller sees no surplus and stops the car, and the battery charges from both sun and grid. The grid buy replaced solar that would have reached the battery anyway.

Two changes to the optimiser:

- **A PV-mode car stops below its minimum power.** The model gave the car a share of the surplus however small it was. The EV controller stops the car when the surplus falls below its minimum charging power (1.38 kW, one phase at 6 A, on the FoxESS Modbus backend), and the rest of the sun reaches the battery. The model now does the same. A forced session (fast, PV+battery, EVCC now/minpv) draws regardless of the surplus, as before.
- **No grid charge the sun makes redundant.** For each daylight slot and SoC the optimiser checks whether the sun alone fills the battery before sunset, using the controller's own split: battery first below the battery-first threshold, the car first above it until the surplus drops below the car's minimum, then the battery again. A grid charge is not planned while that holds. Buys at a negative price, overnight buys and the night bridge are unchanged. On a cloudy day, where the sun does not fill the battery, cheap daylight buys are planned as before.

---

## [1.21.0] — 2026-09-29

### Added — `create_dashboard` can write into a dashboard you already have

The resolution added in v1.20.0 and v1.20.2 only ran when the integration created its own dashboard at `/solar-ai`. A dashboard imported by hand — the documented route before auto-creation existed — never benefited, and adopting a resolved copy meant abandoning the old one at a new address.

The action now takes an optional `url_path`. Point it at a dashboard you already have and the bundled layout is written there instead, resolved to your entity ids, with the navigation targets pointing at that dashboard rather than at `/solar-ai`, and with the mobile notification rows rebuilt from your own devices. It keeps its address, its sidebar entry and its position in the sidebar.

```yaml
action: battery_arbitrage.create_dashboard
data:
  url_path: battery-arbitrage
  force: true
```

The target must already exist; the action refuses rather than creating a dashboard at an arbitrary address, and names the place to check the exact url_path. Because writing replaces the dashboard's contents, `force` is required as well — with `url_path` set and `force` off the action refuses and says so.

Leaving `url_path` empty behaves exactly as before.

---

## [1.20.2] — 2026-09-29

### Fixed — dashboard navigation went to the wrong dashboard, and the notification rows named the author's devices

Reported in [#4](https://github.com/Planckus/solar_ai/issues/4). Two more places where the bundled YAML carried values that only made sense on one install.

**Navigation.** Every nav-card target and the price tile pointed at `/battery-arbitrage/…`, while the integration creates the dashboard at `/solar-ai`. Clicking any of them landed on the default dashboard. All eight targets in each language file are now rewritten to the url_path the dashboard is actually written to. The link to the integration's own settings page is spelled with an underscore and is left alone.

**Mobile notification rows.** The YAML carried two rows named after the author's phone and tablet. One switch exists per discovered companion app, named after that device, so those ids exist nowhere else. The rows are now rebuilt from the switches this install actually has — one per device, in order, labelled with the device's own name. With no companion app the rows and the divider above them are dropped rather than left pointing at nothing. Entries left behind by a removed or reinstalled app are skipped, so the integration cannot write a row that its own missing-entity check would then flag.

Both resolutions run whether or not `entity_map.json` loads. They do not depend on it, and an earlier draft gated them behind it — which would have reinstated exactly these two bugs if that file were ever missing.

### Known limitation — a hand-imported dashboard is not resolved

Resolution happens when the integration writes the dashboard. A dashboard imported by hand keeps whatever the YAML says, including the `/battery-arbitrage/` navigation targets, which will be wrong unless it happens to sit at that url_path. Running `battery_arbitrage.create_dashboard` creates a resolved copy at `/solar-ai` and leaves the hand-imported one untouched.

---

## [1.20.1] — 2026-09-29

### Fixed — the EV state machine reported a session the charger had already ended

The dashboard showed "EV stops in 146s" while the charger read 0.0 kW. Both statements came from the integration, and the countdown was the wrong one.

`_ev_telemetry` decided IDLE, ARMING, CHARGING or COOLING from `_ev_last_amps` alone — a record of the current Solar AI last *commanded*. It never received the charger's reported power or status, so it could not tell a live session from one the charger had ended on its own. In one recorded case the charger sat paused at 0.0 kW from 13:38; Solar AI reported CHARGING at 7 A, then published a 179-second stop countdown at 13:44:56, and only reached IDLE at 13:48. Ten minutes of a session that was not running, three of them counting down a stop with nothing to stop.

The state machine now takes what the charger reports. A session counts as live only when Solar AI is commanding current **and** the charger confirms it. An explicit stopped status — `paused`, `suspended`, `SuspendedEV`, `finished` and the rest, across both backends — is believed immediately. A zero-power reading has to persist past one control interval first, because a car that is ramping up legitimately reads zero for a tick.

The reason text was accurate throughout: the target really was zero. It was the countdown that lied.

Callers that pass neither reading keep the previous behaviour, so no code path changes silently.

---

## [1.20.0] — 2026-09-25

### Fixed — the bundled dashboard only worked on an install whose entity ids matched the author's

Every card in the bundled dashboard referred to a fixed entity id, and those ids are not portable. Three things move them:

- **The device rename.** The device is named Solar AI while the integration domain is still `battery_arbitrage`. Home Assistant never rewrites an existing entity id, so an install created before the rename keeps `sensor.battery_arbitrage_*` while a fresh one gets `sensor.solar_ai_*`. The bundled YAML carried a mix of both.
- **The setup language.** An entity id is slugged from the entity's translated name when it is first registered, so a Danish install and an English one disagree on the suffix — `solcelle_prognose` against `solcelleprognose`, `live_data_source` against `live_datakilde`.
- **Third-party device names.** The FoxESS entities carry whatever the user named that device.

A user reported having to hand-substitute twelve patterns before the dashboard rendered.

The integration now ships `dashboards/entity_map.json`, mapping every entity id the YAML uses to its translation key, which is stable across all three. When the dashboard is written the ids are resolved against this install's entity registry, and FoxESS entities are taken from what was chosen in the config flow. Simulated against a fresh Danish install with a differently-named inverter, the number of broken references drops from 133 to 3.

Nothing changes on an install whose ids already match, except that the English dashboard now resolves correctly on a Danish install and vice versa.

### Added — a Repairs issue listing dashboard entities that do not exist

Anything the resolver cannot match would otherwise render as an empty card with no explanation. `async_check_dashboard_entities` runs at setup and after `create_dashboard`, and raises a warning listing what is missing. Usually these are features that are simply not configured — no EV charger, no price provider — which is why it is a warning, not an error. It clears itself once the entities appear.

---

## [1.19.2] — 2026-09-23

### Fixed — a manually forced charge or export lasted seconds

`force_grid_charge` and `force_export` switched the inverter mode and set the coordinator's current mode, and nothing else. The next decision tick recomputed the mode from price and the plan, found the manual mode did not match, and switched the inverter straight back. Measured on the live system: Force Charge at 13:40:12, Self Use at 13:40:17. Both services were effectively no-ops, and the new front-page button inherited that.

Both services now set a hold that the decision loop honours. It overrides the price logic and releases itself when the job is done — a charge when the battery has no room left, an export when there is nothing above the floor to sell — or when `restore_normal` cancels it, which the front-page button calls to stop. The hold lives in memory, so a restart returns to automatic.

The mode is written only on the edge, not re-issued every tick, and the live overcurrent cap still governs charge power throughout. The hold decides what to do, never how hard.

---

## [1.19.1] — 2026-09-23

### Changed — the charge button is one control for both halves, and asks nothing

v1.19.0 put a core `button` card on the front page. It fired one fixed action, so stopping a manual charge still meant calling `restore_normal` by hand, and it did not appear for at least one user.

It is replaced by `solar-ai-charge-button-card`, which reads the operating-mode sensor and calls whichever service applies: `force_grid_charge` while idle, `restore_normal` while a grid charge is running. The label and icon follow the state, so the button says what the next tap will do. The confirmation dialog is gone — a tap acts immediately.

While the battery is exporting, the button is disabled and says so, because `restore_normal` is not charge-specific and would end the export session too.

---

## [1.19.0] — 2026-09-23

### Added — a manual charge button and cell temperature on the front page

Two dashboard additions.

**Start charging the battery.** A button on the front page calls the existing `force_grid_charge` service, which switches the inverter to Force Charge at the learned rate regardless of price. It asks for confirmation first, since the button sits next to everyday controls and the action costs money. `restore_normal` cancels it, as before.

**Cell temperature on the battery tile.** The status card takes an optional `battery_temp_entity` and shows it beside the state of charge and the floor. Charge rate falls off sharply at low cell temperature, so it belongs next to the figure it explains. A card without the option configured, or with an unavailable sensor, renders exactly as before.

The frontend resource is version-tagged, so the new card reaches the browser without a manual refresh.

---

## [1.18.0] — 2026-09-22

### Added — the overnight reserve plans on Solcast's low estimate when the day is undecided

Solcast publishes a 10th and a 90th percentile beside every median in `detailedForecast`, and Solar AI read only the median. A day the model is confident about and a day whose cloud outcome is wide open were therefore planned identically, even though the low estimate on an undecided day can be little more than a third of the median.

The dark-bridge reserve now reads `pv_estimate10` from the same entries it already parses — no extra API calls — and plans a slot on it whenever it falls below `SOLAR_P10_TRUST_RATIO` (0.6) of the median. Above that the two agree closely enough that the median remains the better planning figure.

This changes two decisions, both on the conservative side: how much the reserve holds back for the night, and whether the overnight bridge buys at the cheapest slot rather than trusting tomorrow's sun to cover the shortfall. Everything else is untouched — the optimiser's own trade economics still run on the median, which is the better expectation and is re-solved every 15 minutes.

Installs on EVCC or Forecast.Solar, or on a Solcast version that does not publish the percentile, see no change: with no low estimate for a slot the median is used exactly as before.

---

## [1.17.2] — 2026-09-20

### Fixed — the three-phase dip hold defeated the battery-first threshold

In solar mode the EV waits at 0 A until the house battery reaches the Battery-first threshold. A separate rule, the three-phase dip hold, parks the car at the three-phase minimum whenever its target falls to zero, so a passing cloud does not stop and restart the session. The hold did not check why the target was zero, and a zero from the battery-first gate is indistinguishable from a zero caused by a cloud — so the hold restarted the car at the minimum current and relabelled it as a dip in the EV reason.

Observed live: on the first tick after a restart the surplus was above the three-phase upshift threshold, so the controller moved to three phases; the gate zeroed the target because the battery was below the threshold; and the hold started the car anyway, at the three-phase minimum, while the reason read as a brief dip. Before the restart the charger had been on one phase, where the hold does not apply, and the gate had been holding the car correctly.

The hold now bridges only a zero caused by surplus falling below the three-phase floor. A zero from the battery-first gate is left alone, and the gate's own reason survives to the dashboard. Cloud dips are unaffected, including for a session already running below the threshold, which the gate deliberately does not stop.

---

## [1.17.1] — 2026-09-20

### Fixed — the solar forecast totals were half the real figure

`_sum_forecast` weighted every forecast slot as 15 minutes. A source that publishes 30-minute slots (Solcast) therefore halved both solar totals it produced — the 24-hour and the 6-hour forecast — and an hourly source quartered them.

The totals feed the "solar will fill the battery" check that vetoes grid charging, the overnight bridge rule's "little sun forecast" condition, the net house need behind export decisions, and the two forecast sensors. The optimiser was never affected: `_dp_solve` reads the slot list with each slot's own duration, which is why the "rest of today" figure and the 24-hour figure disagreed.

Each slot is now weighted by its own duration, derived from the gap to the next slot exactly as `_forecast_slots` does, with a 15-minute fallback for the last one. Installs on 15-minute data are unchanged; hourly and 30-minute sources are corrected.

### Fixed — the overnight bridge bought at midday with a day of sun ahead

The bridge rule asked "will solar fill the battery anyway?" by subtracting 24 hours of house load from 24 hours of solar and comparing the remainder to the room in the battery. That double-counts the coming night: the load the battery is being filled for was subtracted from the sun that would fill it. On a clear day the comparison could fail by a few percent and buy at midday with a full afternoon of sun still to come.

The test now runs over the window that decides it: the solar surplus expected between now and the moment the dark bridge starts, net of the house load the sun serves first. If that covers the shortfall, nothing is bought. Replayed against a clear autumn day it makes no purchase, and against the same forecast scaled down to a winter-grade day the bridge starts immediately and the buy still fires.

The cheapest-slot test is unchanged and continues to cover the other half: a purchase only happens when the current slot is within 5% of the cheapest before the bridge ends, so a cheaper hour later in the night still wins.

---

## [1.17.0] — 2026-09-16

### Fixed — the battery ran flat before sunrise two nights running

Two things, both measured on two recorded nights.

**The overnight reserve did not count the inverter's own consumption.** Measured against the battery-discharge and house-load counters over two consecutive nights, the battery gave up meaningfully more than the house meter recorded. The difference is a steady inverter overhead in the tens of watts, not a proportional loss, and the reserve was sized on house load plus a one-way discharge efficiency only. Over a long night that adds up to several points of SoC — which is why the battery reached the hardware floor before the solar refill rather than lasting to it. The learned hourly house-load profile was accurate over the same window and is unchanged. The dark-bridge reserve now adds `INVERTER_STANDBY_KW × bridge hours`.

**Nothing bought the shortfall.** The reserve only gates selling. When the battery does not hold enough to reach the next solar refill, the house imports the missing energy in the morning instead, at the day's high prices rather than the night's cheapest. The optimiser does not close this gap on its own: a CHARGE slot adds a full quarter-hour at the charge rate, far more than the gap, and the surplus is worth nothing on a day the sun refills the battery anyway, so the trade prices out.

Solar AI now buys that shortfall directly. While the battery holds less than the night needs, it grid-charges in the cheapest slot before the next solar refill (within 5% of it, so a flat night does not wait for a minimum it never meets), and only while solar is not expected to fill the battery anyway. If that price is also in the day's cheapest quarter and the 24-hour solar forecast is below the house's own 24-hour need, it fills the battery instead of buying only the gap.

Replayed against both nights: a single purchase in the cheapest slot of the night, ending well above the floor instead of on it, at a lower cost after charging losses and degradation.

All prices here are the full delivered price (spot plus tariffs, levies and VAT), which is what the decision compares. The `Næste slots pris` sensor shows raw spot and is not comparable to them.

The decision reason names it — "Night bridge: battery X kWh short of the house need until solar returns" — rather than reporting a p25 trade it is not.

---

## [1.16.1] — 2026-09-16

### Fixed — the car was throttled with headroom to spare

The Net import limit cap sized the car at 230 V per amp. Measured live, the car drew 10.3–10.4 kW at 16 A on three phases, not the 11.04 kW the nominal figure assumes. The cap compared that overstated figure against headroom derived from real meter readings, so with the battery grid-charging beside it the car was trimmed from 16 A to 14–15 A while roughly 1 kW of the limit went unused. Observed on the first grid charge after v1.16.0: grid import 15.5–16.4 kW against a 17 kW limit, battery at 6.2 kW, car reduced anyway.

The cap now uses the car's measured power per amp — live draw divided by the last commanded current — and falls back to 230 V nominal when the measurement cannot describe the commanded current: the car is not drawing, it is still ramping, it is tapering, or the phase count has just changed. The measured rate is only accepted within 0.85–1.1× nominal, so a stale or unrelated reading cannot widen the cap.

---

## [1.16.0] — 2026-09-15

### Added — the car is throttled to keep total grid import within the Net import limit

Until now the Net import limit only capped the battery's Force Charge setpoint. The EV charger was never limited, so the car plus the house could take grid import above the limit on their own.

Both EV controllers (OCPP and FoxESS Modbus) now apply a final cap to the charging current, after every other rule that can raise it. The car may use only the headroom that is free: the limit, minus the 0.5 kW safety margin, minus everything else drawing from the grid. If that is below the charger's minimum current, the car pauses instead of being held at a minimum that would break the limit. The EV reason reads "Throttled to the 17.0 kW net import limit" while the cap is active. On OCPP a throttle is always sent, never deduplicated.

The house battery yields before the car. The EV controllers record the power the car is asking for (its mode target), and the battery's grid-charge cap is sized against that request. When the car and a grid charge together exceed the limit, the battery's setpoint comes down first. The car is throttled only when the battery has nothing left to give, or for the few seconds until the battery's next re-cap. A car the cap has just paused is still yielded to for 120 s. A car that is plugged in but full does not reduce the battery's charge.

Grid import can still pass the limit briefly after a load the controller does not control starts, such as an oven, or when the car starts on its own. The next EV control tick corrects it, by default within 10 s.

### Fixed — Force Charge delivered nothing while a car charged in Full mode

In Full mode the EV controller sets the battery's max discharge current to 0 A while the car draws, so the car is not fed from the house battery. On the FoxESS H3 this also stops Force Charge. Observed live: the battery took 0 kW for 15 minutes at a 4.5–9.8 kW Force Charge setpoint, and grid charging with a car in Full mode never charged the battery.

The lock is now released while Force Charge is active, where the battery charges and cannot feed the car. The handover is ordered so the battery is never unlocked in Self Use: entering Force Charge releases the lock only after the inverter reports Force Charge, and leaving it re-engages the lock before the mode changes. If the Force Charge write fails, the lock stays on.

---

## [1.15.3] — 2026-09-15

### Fixed — the battery grid charge stopped when the car started, instead of throttling down

Starting the car during a grid charge should reduce the battery's share of the Net import limit. The live control did exactly that — the Force Charge setpoint dropped from 9.8 kW to 6.4 kW — but within two minutes the planner removed the charge from the plan and the battery stopped entirely.

Two things combined in the planner:

- **The car was subtracted twice.** The headroom handed to the planner was computed from live grid import, which already contained the car's draw. Inside the planner, the live EV session was then subtracted again.
- **The car was subtracted from the wrong limit.** `effective_charge_rate_kw = charge_rate_kw − ev_kw` took the car's grid draw off the battery's charge rate. The battery is limited on the inverter side and the car draws from the grid; they share the Net import limit, not each other's capacity. Whenever the battery rate was the smaller term, the car wiped it out — a 10.5 kW car against a 9.74 kW battery rate left zero, while the grid still had 6 kW spare.

The planner now receives the battery charge rate and the grid headroom separately, with the headroom excluding the car's live draw, and computes `min(battery rate, grid headroom − car)`. On the same situation it keeps charging alongside the car at the reduced rate rather than deferring until the car is finished. With no car the plan is unchanged.

The live Force Charge setpoint and the overcurrent guard are untouched and still use headroom that includes the car, since those are what protect the breaker.

Behaviour change: when a car is only expected to charge rather than plugged in, the planner may now allow the battery a higher rate in the same slots, because the grid headroom can carry both draws.

---

## [1.15.2] — 2026-09-13

### Fixed — the optimiser ignored the battery-first rule and bought grid power the sun was about to supply

The EV controller holds the car at 0 A while the house battery is below the **Battery-first threshold**, so below that SoC every watt of surplus reaches the battery. `_dp_solve` did not model this. Its per-slot solar split served the car first at every SoC:

```
solar_to_ev      = min(solar_remaining, ev_kw)
solar_to_battery = max(0.0, solar_remaining - solar_to_ev)
```

`ev_battery_priority_soc` existed only in the EV controller and its setter — it never reached the planner. So whenever SoC sat below the threshold with a car plugged in, the planner believed the car was taking solar the car was in fact forbidden from touching, concluded the battery could not fill from sun, and bought grid power to finish a job the sun was about to do for nothing.

The split is now computed both ways per slot — battery-first and EV-first — and the backward induction and forward pass each select per SoC state. The threshold is passed as 0 when the rule is not in force (any EV mode but PV, or a session already charging, since an established session is allowed to continue below the threshold), which restores the previous dynamics exactly.

Observed on a real case: at 69 % SoC with the car plugged in and waiting, the planner had scheduled two grid-charge slots and projected SoC falling to 65 %. With the rule modelled it schedules one, and projects solar taking the battery to 100 %. Above the threshold the plans are identical, since there the car really does compete.

### Fixed — a restart could leave the inverter in a work mode nothing would correct

The work mode was only written on a mode *transition*. `_current_mode` resets to `normal` on restart, so when the first post-restart decision was also `normal` the equality check never fired and no write was issued — leaving the inverter in whatever mode it happened to be in. A restart during a Force Charge was observed to leave it in **Back-up**, which reserves the battery for grid-outage support instead of self-consumption, so the battery would not have covered the evening peak it had just been charged for. Nothing in the code could recover from this; it took manual intervention.

The mode is now asserted once on the first decision after startup, whether or not it matches the internal state. It writes the mode that decision implies — Self Use, Force Charge or Force Discharge as appropriate — so a restart mid-session resumes correctly rather than stranding the inverter. The assertion waits for a trustworthy SoC reading, since the decision loop is already gated on one, and steady-state behaviour is unchanged.

### Fixed — mode-change notifications could announce a change that did not happen

`_send_mode_notification` fired whenever notifications were enabled, without checking that the mode had actually changed. Harmless previously, because it was only ever reached from a real transition — but the startup assertion above re-applies the current mode deliberately, which would have produced a notification on every restart. The notification is now conditional on the mode actually differing.

---

## [1.15.1] — 2026-09-06

### Fixed — the overnight reserve was built on an assumed hardware floor, not the real one

`_compute_dynamic_floor_soc` adds the overnight reserve on top of the SoC the battery stops delivering at, and took that base from `DYNAMIC_FLOOR_MIN_SOC` — a hardcoded 20 %, described in the code as "the hardware minimum SoC". A real on-grid Min-SoC is typically 10–13 %, so the base was around 7 points too high and every computed export floor inherited the error, holding back battery that was in fact available. The base now comes from the inverter's own on-grid Min-SoC, read live by the same helper the optimiser uses. The constant is removed rather than left misleading.

On a 13 % inverter setting this lowers the effective floor by about 7 points, releasing that much more battery for arbitrage each cycle, with no change to how much is genuinely reserved for the night.

### Fixed — "Solar will fill battery" was reported when the battery was simply full

When neither export nor grid charging ran, the decision reason picked the first true flag in a list of heuristics. A full battery makes grid charging impossible whatever the plan says — and "solar will fill battery" is usually true at the same moment — so the displayed reason named a heuristic while the actual blocker went unmentioned. The hard blocker is now reported first, with the room remaining.

### Fixed — the capacity learner read energy from the wrong source and came out ~10 % low

The v1.15.0 learner measured energy out by integrating the battery discharge-**power** sensor across 5-minute ticks. That sensor reports a rounded instantaneous value, so a step-function integral misses whatever happens between samples and lands about 10 % under the truth. Every capacity sample inherited that bias.

It now reads the inverter's cumulative discharge-energy **counter** — start of run subtracted from end. That value is accumulated in hardware, so there is no sampling gap, and it needs no integration at all. A counter that runs backwards (firmware reset) voids the run, as does a missing reading.

Verified against the same fourteen days of recorded history: the counter-based sampler settles about 10 % above the power-integration version, and two independent checks agree with the higher figure — the inverter's own BMS kWh-remaining register, and a direct comparison of counter delta against SoC drop over eight clean nights.

Samples collected by the old method are cleared once on upgrade, since all of them are biased. The learner re-populates within a few nights.

---

## [1.15.0] — 2026-09-05

### Added — battery capacity learned from discharge runs

Capacity is the most load-bearing number in the model. Every SoC-to-energy conversion goes through it, so an overstated value makes each percent look bigger than it is: the planner under-predicts how fast the battery falls, never projects a shortfall, and so never pre-buys against one.

Both existing samplers left a gap. The BMS-register learner was retired in v0.64.1 for drifting high (it roughly doubled the real capacity). The Force-Charge learner that replaced it is reliable but only fires *during a grid charge* — so on an install that seldom runs one, it never accumulates samples and capacity stays at whatever was typed during setup, uncorrected.

The new sampler measures the same quantity from ordinary discharge:

```
capacity = energy_out / (SoC drop / 100)
```

accumulated over a *run* rather than a tick — SoC is reported in whole percent, so a single tick moves it 0 or 1 point and the per-tick quotient is noise. A run is valid while nothing is charging the battery, SoC is falling, and SoC is inside 20–95 % (outside that the BMS's SoC/energy relationship is not linear). Where the energy goes is irrelevant, so a house night and a Force-Discharge export are both usable; only energy going back *in* voids a run. Each time a run has fallen 15 points it yields a sample and reopens, so a single night contributes two or three.

Safeguards, given the history of this particular learner: the median of a rolling 30-run window (not an EMA — the retired one ratcheted and was poisoned by a single bad read), a plausible-size guard, a minimum of 5 runs before the value is used at all, run state held in memory so a restart mid-run discards it rather than banking an under-count, and a hard clamp to ±50 % of the capacity you set. It can refine your figure; it cannot redefine your battery.

Replayed against two weeks of recorded history it warmed up in three days, produced 23 samples, and settled on a value 21 % below the configured one, matching an independent measurement of the same period to within a few percent. The `learned_capacity` sensor now reports it, with the value actually in use, both learners' estimates and their sample counts as attributes.

### Fixed — the "Minimum arbitrage spread" setting silently disabled grid charging

`should_grid_charge` requires a `price_data_sufficient` flag, a v0.59.15 sanity guard meant to catch a broken price feed — the case where a failed fetch leaves a handful of slots all reporting the same value, making the "is now a cheap hour?" percentile test meaningless. It tested two things: enough price slots, and a price range of at least `min_spread`.

That second half was the wrong comparison. `min_spread` is the user's **Minimum arbitrage spread** — a sell-side profitability preference — while the guard is asking whether the price data is intact. The two are unrelated, and the guard compares it against the **entire day's price range**. A DK1 day rarely spans more than about 1.3 DKK/kWh, so any spread set above that could never be satisfied and the flag was permanently false. Because `should_grid_charge` depends on it, **grid charging was switched off outright** — silently, on every day, regardless of what the optimiser had planned or how cheap the window was. Raising the bar for selling stopped all buying.

The sanity test now uses its own small threshold (`MIN_PRICE_RANGE_FOR_GRID_CHARGE`, 0.05 DKK/kWh), which is all it needs to tell real varying prices from a degenerate feed. `min_spread` continues to govern the export decisions it was written for — `grid_arbitrage_worthwhile`, and `grid_spread_ok` / `solar_refill_ok` inside the optimiser — so selling behaviour is unchanged.

Verified against real recorded price data: the guard admits a normal day's price range while still rejecting a flat feed (range 0.00) and a truncated one (2 slots).

### Fixed — the optimiser's idle drift treated the battery as lossless

Inside `_dp_solve`, the per-slot SoC drift for an idling battery was computed as `(solar_to_battery - house_from_battery)`, converting both straight to SoC with no efficiency term. Storing surplus solar banks only `charge_eff` of it, and covering the house deficit costs the battery more than the house receives (`/ discharge_eff`). The CHARGE and EXPORT branches already price both losses; the idle path was the one place the model got energy for free, so every projection drifted optimistic in both directions — understating overnight drain and overstating the solar refill. Idle drift now applies the same efficiency split as the other two actions.

Consequences are small per slot but accumulate across a 48-hour horizon: projected SoC is slightly lower throughout, and a marginal export that only cleared the spread by ignoring its own round-trip loss no longer does.

### Fixed — the DP optimiser treated the export reserve as the battery's physical floor

`_dp_solve` received a single `floor_soc` and used it for two unrelated jobs: gating export (correct) and bounding the battery's SoC state space (wrong). That value is the user's **Minimum SoC (export)** setting, raised further by the dynamic overnight reserve — commonly 55–70 %. The battery does not stop discharging there; it stops at the inverter's on-grid Min-SoC, and the house draws the whole band in between.

The effect was in the IDLE transition: any projected SoC that fell below the reserve was clamped back **up** to it, with the shortfall charged as a grid import at that slot's price. The model therefore could not represent the battery below the reserve at all.

- **The plan predicted a battery that does not exist.** Projected SoC sat pinned at the reserve overnight while the real battery ran down to its hardware floor, leaving a large standing error in the prediction scorecard that read as model noise rather than a modelling fault.
- **Grid-charging was arithmetically unable to win.** With IDLE and CHARGE both terminating on the same clamped state, the value difference reduced to the charge's own efficiency loss plus degradation — negative at every possible price. The optimiser idled through cheap overnight windows and met the morning peak on an empty battery, because in its model there was no shortfall to pre-empt.
- **Retained charge in the reserve band was valued at zero.** Terminal value measured energy above the export floor, so the kWh between the two floors — real energy the house runs on — counted for nothing at the planning horizon.

`_dp_solve` and `_run_optimizer` now take `physical_floor_soc` alongside `floor_soc`. The export floor keeps gating the export decision and the exportable amount; the physical floor bounds the state space, the IDLE/CHARGE/EXPORT SoC transitions, the forward-pass SoC path, and terminal value. It is read from the inverter's on-grid Min-SoC and can never exceed the export floor.

One subtlety is handled explicitly: while Force-Discharging, `_apply_export_floor_min_soc` temporarily raises that same register to the export floor as a hardware backstop. Reading it naively mid-sell would report the export floor as the hardware limit and reintroduce the conflation, so the pre-export value saved by that backstop is preferred whenever it is set. Installations without a readable on-grid Min-SoC fall back to `DEFAULT_PHYSICAL_FLOOR_SOC`.

No user-facing setting changes, and the export reserve behaves exactly as before — this only stops the planner mistaking it for physics.

---

## [1.14.1] — 2026-08-27

### Fixed — three stale/incorrect "EVCC" references in the GUI on non-EVCC installs

Found during an audit of every user-facing EVCC mention (dashboard reasons, entities, service descriptions) — the setup wizard's own EVCC options and entity discovery were all correctly gated already; these three were not.

- **Battery-hold reason string.** "EV actively charging (now/minpv) — holding battery for EVCC" fired whenever the EV controller was drawing from the battery, regardless of `live_data_source` — so it named EVCC even on FoxESS-only installs where EVCC was never configured. The hold logic itself was correct; only the wording was wrong. Reworded to be source-agnostic: "…holding battery for it."
- **`evcc_battery_mode` sensor.** Was created unconditionally on every install. On a FoxESS-only install nothing ever writes that key into the coordinator's data, so the entity sat permanently on its hardcoded `"normal"` fallback — a dead entity that only ever meant anything on EVCC/Hybrid installs. Now skipped at setup when `live_data_source == "foxess"`.
- **`force_grid_charge` service description.** Named EVCC as the actuator on every install (two independently-worded copies existed — `strings.json`/`translations/*.json` for the localized UI, and `services.yaml`, which is what Home Assistant's service registration and the `/api/services` API actually read; the first pass here only caught the former). The actual mechanism — traced through `_transition_to("grid_charging")` — is the FoxESS Work Mode select (Force Charge); EVCC only ever receives a courtesy notification, and only when `live_data_source` is EVCC or Hybrid. Both files reworded to name Force Charge instead.

### Internal


---

## [1.14.0] — 2026-08-27

### Added — dashboard card style selector

A new `select.solar_ai_card_style` (or `select.solar_ai_kortstil` on Danish installs) entity lets you choose between **Native Solar AI** (today's look, unchanged) and **Rounded theme** — a rounded control-room treatment (larger corner radius, a subtle card border, and four accent colors carried via CSS custom properties). Colors still come from the active Home Assistant theme in both styles; Rounded only changes surface shape and accent tone, not the underlying palette. Applies across the whole bundled card set from one setting. Defaults to Native, so existing installs render exactly as before until changed.

### Fixed — the EV battery-lock entity was hardcoded, unlike every other FoxESS entity reference

The house-battery discharge lock (used to stop the EV drawing from the battery while charging from grid in Full mode) wrote to `number.foxessmodbus_max_discharge_current` as a hardcoded constant — the one FoxESS entity reference in the whole integration that bypassed the config-driven entity-selection pattern every other entity uses. A user with a renamed or non-default entity would have had the lock silently fail with no error. Now configurable via `foxess_max_discharge_entity` (config flow + Options), auto-detected the same way the sibling Force Charge/Discharge entities are, with the old hardcoded value kept as the fallback default so existing installs are unaffected.

---

## [1.13.11] — 2026-08-14

### Fixed — PV+Battery mode was capped at ~1.4 kW and never reached 3-phase

v1.13.10 fixed *how low* PV+Battery mode could draw the house battery (down
to the inverter's hardware Min-SoC instead of the arbitrage reserve floor),
but the amount it asked for when the battery was helping was still hard-
capped at the phase-dependent single-phase minimum (~1.38 kW) — and because
the phase-upshift decision looks only at solar, never at battery, the mode
could never generate enough demand to justify or reach 3-phase in the first
place. Reported live: "still only charging on 1-phase and minimum on
3-phase."

PV+Battery mode's target is now the 4.14 kW 3-phase floor whenever the
battery is above its own floor, with the battery covering whatever solar
doesn't (and nothing once solar exceeds the floor, and no cap above it —
plentiful solar tracks 1:1 up to the max charge rate). The phase decision
now follows this directly: PV+Battery holds 3-phase whenever the battery is
above the floor, independent of the solar-only signal every other mode
uses. Two existing, unrelated mechanisms needed a matching exemption so
they don't fight the deliberate floor-crossing stop: the 3-phase dip-bridge
budget (which would otherwise treat continuous gap-fill as an unfunded
deficit and force a downshift after 3 minutes) and the phase-switch dwell
(which would otherwise hold the relay at 3-phase for up to 5 minutes after
the battery hits its floor, stalling the stop rather than executing it).

No new configuration, no ramp, no separate SoC margin — the hardware floor
from v1.13.10 is the only threshold, and the battery's contribution is
exactly the gap to it, nothing more.

### Interoperability

Scoped entirely to PV+Battery mode. Plain PV mode's solar-only phase
signal — deliberately excluding battery, by design, to prevent exactly
this kind of battery-funded upshift in every *other* mode — is untouched.
Full and Locked modes are untouched. The v1.12.0 3-phase dip-bridge and
v0.69.0 downshift dwell continue to govern every other mode exactly as
before; only PV+Battery's own floor-fill sessions are exempted from them.

---

## [1.13.10] — 2026-08-14

### Fixed — PV+Battery mode never actually used the battery

PV+Battery mode is supposed to charge the car from solar and cover any shortfall from the house battery. It checked the wrong limit before doing so: it used the **arbitrage export reserve floor** — the same floor that stops the optimiser selling the battery to the grid — instead of the inverter's own minimum. With the dynamic discharge floor enabled that reserve typically sits between 55 % and 70 %, so on any normal day the mode refused to touch the battery at all and behaved identically to plain PV mode, reporting `solar 0.0 kW < min and battery at floor — stopped` while the battery sat at 51 % with an 8-point margin above the hardware limit.

The limit for this mode is now the inverter's own on-grid Min-SoC — the floor the hardware itself enforces (13 % on the reporting install). The arbitrage reserve continues to govern selling to the grid, unchanged; it just no longer blocks the one mode whose entire purpose is to draw the battery for the car.

The hardware floor is read live from the inverter each tick rather than mirrored into a Solar AI setting, so the two can never drift out of sync — change it on the inverter or in the FoxESS app and the mode follows. On a non-Modbus install with no readable hardware floor, the mode falls back to the previous conservative behaviour.

### Note on reserve

PV+Battery can now draw the house battery down to the hardware minimum, which will often leave no reserve for the evening — the house may import at the evening rate, or the optimiser may grid-charge later to recover. That is the intended trade-off of the mode: pick PV (solar-only, reserve protected) or Full (grid + battery, ignores solar) if it isn't what you want for a given day.

### Also fixed

- The `_compute_ev_target_kw` docstring claimed the battery-priority gate applied to both PV and PV+Battery modes. The code has only ever applied it to PV; the docstring was wrong, not the code.

---

## [1.13.9] — 2026-08-09

### Fixed — 3-phase PV mode could still drain the house battery when export was price-blocked

v1.13.7 stopped the drain on the single-phase and OCPP paths (where the controller genuinely wants `target_amps = 0` during a cool-down). On the FoxESS-Modbus three-phase path a different silent-drain mechanism remained: whenever the battery was near full and export was price-blocked, the `pv_power_limited_flag` from the inverter kept two independent gates open — the curtailment override's `override_holding` (which pins the phase at three regardless of live draw) and the three-phase dip-bridge's `bridge_ok` (which suppresses the fall-back-to-single-phase timer). Together they let the car sit at the 4.14 kW three-phase floor while PV dipped below it, with the house battery quietly covering the deficit and grid import staying near zero. Observed live: the house battery dropped from 100 % to 95 % over roughly thirty minutes on a partly cloudy afternoon in exactly this state.

Both gates now include the same drain guard v1.13.7 introduced elsewhere: they suppress the three-phase hold when `battery_discharge_kw > EV_OVERRIDE_RAMP_BATTERY_DISCHARGE_THRESHOLD_KW` (the shared 0.3 kW threshold). When the battery is genuinely paying the bill, the phase preference drops to single-phase; once on single-phase the v1.13.7 dip-bridge dwell hard-stops the session if PV can't cover the single-phase minimum either.

Scoped to `EV_MODE_PV` only: in PV+Battery mode the user has explicitly opted into battery-covered charging, so the guard yields to that intent.

### Interoperability

- The curtailment harvest (v0.39.17 / v1.13.1) is preserved for its intended case: battery genuinely full and MPPT genuinely throttling with `battery_discharge_kw` near zero — the guard doesn't fire.
- The v0.75.4 mode-change bypass, v1.10.7 priority-gate guard, v1.10.8 fast-downshift on grid import, and the v1.12.0 three-phase dip-bridge budget are all untouched. The v1.12.0 bridge now arms correctly on the observed drain instead of being shielded by the flag.
- The v1.13.7 single-phase dip-bridge dwell is the second stage of the safety cascade: after this fix drops to single-phase, it hard-stops in ~30 s if PV can't cover 1φ min either. Two-stage protection.

### Internal

- Two conditions added, no new state, no new timer, no new tunable.
- coordinator.py `_run_ev_controller_modbus`: `bridge_ok` (line ~5436) and `override_holding` (line ~5437) each gain the discharge-threshold guard with a PV-Battery exemption.

---

## [1.13.8] — 2026-08-05

### Changed — PV-mode COOLING banner shows the actual terminal time and ticks per second

Two follow-ups to v1.13.7, both dashboard/telemetry only.

**Effective terminal time in the countdown.** The status-card banner *"EV stopper om X s — lav sol"* previously counted down from `stop_window` (180 s) irrespective of what was actually going to end the session. After v1.13.7 the effective terminal is whichever fires first — `stop_window` (180 s, if PV alone dips) or the new dip-bridge dwell (30 s, if the house battery is covering the deficit) — so the counter now takes the earliest of the armed deadlines. On a real drain the number starts near 30 s instead of 180 s.

**Per-second countdown.** The banner previously refreshed only on each coordinator tick (~10-30 s), so the number jumped in coarse steps. It now ticks visibly every second: 30, 29, 28, 27… The server exposes an ISO deadline (`arming_until` / `cooling_until` attributes on the EV status sensor, added in v0.28.1 for exactly this) and the status card runs a `setInterval(1000)` in `connectedCallback` that subtracts `Date.now()` from that deadline between server updates. Timer is cleaned up in `disconnectedCallback`.

### Internal

- `_ev_telemetry` computes `cooling_until` as `min(stop_window_deadline, dip_bridge_deadline_if_armed)` — reads the new `_ev_pv_drain_since_ts` field added in v1.13.7.
- `SolarAiStatusCard` gains `connectedCallback` / `disconnectedCallback` / `_tickCountdown`; the banner span carries `data-countdown-until` (ISO) and `data-countdown-kind` (translation key) so the tick handler can update either an ARMING or a COOLING banner with the same code path.

---

## [1.13.7] — 2026-08-05

### Fixed — PV mode's cool-down hold silently drained the house battery on cloudy days

**The situation.** In PV mode, when solar surplus drops below the EV's minimum charge rate (e.g. 6 A single-phase = 1.38 kW), the controller enters a cool-down state. Since v0.40.7 the charger is held at the *minimum* rate (not the last-commanded rate) during the entry-debounce + stop_window — an intentional trade-off to absorb brief cloud dips without stopping the session. But if PV can't cover even the minimum, the house battery quietly makes up the deficit.

**Observed live**: PV ~1.9 kW, EV drawing 1.3 kW (min, single-phase), non-EV load ~1.2 kW → battery discharging ~0.7 kW for the duration of the cool-down (up to ~190 s: 10 s entry-debounce + 180 s stop_window). Across a partly-cloudy afternoon with several such cycles, the house battery dropped ~5% while Solar AI was reporting "surplus below minimum — stopping". Each cycle burned ~35 Wh from the battery.

**Root cause.** The 3-phase Modbus path has two distinct time budgets for two distinct purposes: `stop_window` (180 s) to confirm the stop, and `ev_override_3ph_bridge_max_minutes` (v1.12.0, default 3 min) as a time-bounded deficit budget for how long it'll bridge a real drain before actually stopping. The single-phase Modbus path and the OCPP path never got that split — they use `stop_window` as double-duty for both purposes, with no time-bounded deficit budget. Result: 1φ silently drains for the full 180 s per cycle.

**Fix**: 1φ dip-bridge dwell. Mirrors the v1.12.0 3φ pattern for the 1φ / OCPP paths. While COOLING (or in the entry-debounce) AND the house battery is discharging above the shared drain threshold, a new timer arms. If PV recovers and the battery stops discharging, brief-dip tolerance is preserved — timer resets, hold continues. If the drain persists past `EV_PV_DRAIN_BRIDGE_SECONDS` (= 30 s), issue an immediate hard stop, skipping the remainder of the stop_window.

**Behaviour under the fix:**
- 20-second cloud where the battery covers the deficit → session survives; when PV returns and battery stops discharging, timer resets. **~4 Wh loss** for the dip. Brief-dip tolerance intact.
- Sustained cloud where the battery covers for 30+ s → hard stop at t=30 s. **~6 Wh loss** per cycle. No more silent drain.
- Multiple cycles across a cloudy afternoon → each capped at ~6 Wh, 5 cycles = ~30 Wh (well under 1 % of a typical home battery). Down from ~175 Wh (5 %) under v1.13.6.

**Why safe / not a regression:**
- Only reachable in PV mode (existing early-out at the top of `_apply_ev_time_window`).
- Only fires when target_amps == 0 (surplus < min, real) AND we were actively charging.
- Threshold reuses `EV_OVERRIDE_RAMP_BATTERY_DISCHARGE_THRESHOLD_KW` (0.3 kW) — the same value used in v0.54.0, v1.10.7, and v1.12.0 for "battery is genuinely discharging".
- 30-second persistence requirement filters single-tick sensor spikes.
- 3-phase Modbus path is untouched: line ~5755's rewrite (`target_amps = min_amps_sel` when 3φ + target=0) means the new block isn't reached; the v1.12.0 3φ bridge budget continues to govern 3φ drain.
- Interacts cleanly with v0.54.0 override yield, v0.75.4 mode-change bypass, v1.10.7 priority-gate guard, and v0.38.3 stop-recovery — see inline code comments.

**Why not user-configurable.** SolarAI decides. The 30 s value is derived from the physics of the 1φ floor gap (drain rate ≈ 5× smaller than 3φ's 4.14 kW floor, so a proportionally shorter budget). The 3φ knob exists because 3φ has a bigger trade-off worth surfacing; 1φ's shorter budget is derivable, not a tuning axis.

An INFO log line fires on each drain-bridge hard-stop so the behaviour is auditable from the logbook: *"PV mode: house battery covered EV for 30 s (0.72 kW discharge) — dip-bridge budget exhausted, issuing hard stop."*

### Internal
- New constant `EV_PV_DRAIN_BRIDGE_SECONDS = 30` in `const.py`.
- New instance field `_ev_pv_drain_since_ts: datetime | None` on the coordinator.
- New optional `battery_discharge_kw` parameter on `_apply_ev_time_window`; both call sites (OCPP `_run_ev_controller` and Modbus `_run_ev_controller_modbus`) pass the already-available value.
- Timer is reset alongside the other anti-flap timers in 6 places (non-PV bypass, mode-change bypass, probe bypass, post-COOLING recovery, live-ramp path, EV plug-in reset, Modbus fresh-session reset).

---

## [1.13.6] — 2026-08-04

### Changed

- README: updated the "Recent releases" summary so its range covers the current version (was lagging at v1.13.3) and added a note for the v1.13.4–v1.13.6 documentation refresh. Documentation only — no functional change.

---

## [1.13.5] — 2026-08-04

### Changed

- README: consolidated the reference half of the document. Removed a duplicated `## What it does` section; corrected stale details (EV modes four → five with Scheduled; Modbus phase-switch thresholds 4.5/4.0 → 5.5/4.2 kW; live-data poll default 30 s → 15 s; spot-price area now selected in the config flow rather than `const.py`); and documented the current EV features (curtailment-harvest override, three-phase dip-bridge, `EV connected` binary sensor, version sensor). Documentation only — no functional change.

---

## [1.13.4] — 2026-08-04

### Changed

- README: moved the Overview section directly below "What it does" (before Installation) so the high-level intro flows into the how-it-works framing; extended the "Recent releases" summary to cover v1.13.3 (the solar-forecast cold-start retry fix). Documentation only — no functional change.

---

## [1.13.3] — 2026-08-04

### Fixed

- **Solar forecast no longer stays empty for up to an hour after a cold start.** The solar-forecast fetch shares one refresh timer with the grid-price fetch, and the retry cadence was driven only by *price* success. On an HA restart where the solar source (e.g. the Solcast integration) finished loading a moment after the first fetch, the solar fetch returned no rates while the cache was still empty — but because the price fetch succeeded, the timer parked on the hourly cadence, so the optimiser and the dynamic discharge floor ran with a **zero solar forecast** until the next hourly refresh (observed live after a Solcast upgrade + restart). The cadence now also requires a usable solar forecast: while a configured solar source has produced no rates and nothing is cached, it retries on the fast (5-minute) cadence, so it self-heals in minutes. Setups with no solar source configured are unaffected.

---

## [1.13.2] — 2026-08-01

### Changed

- README: the feature overview now describes the EV curtailment-harvest behaviour, the FoxESS Modbus charger backend alongside OCPP, and the connection/default-mode UI; the release list gains a v0.76–v1.13.1 summary. Documentation only — no functional change.

---

## [1.13.1] — 2026-08-01

### Fixed

- **Curtailment-harvest override no longer refuses three-phase at a positive/low price (regression from 1.12.0).** When the battery is full and export is blocked, PV above the ~3.7 kW single-phase wall is curtailed — thrown away by the inverter. The override exists to grab it into the car at three-phase, which is free at any price. 1.12.0 wrongly required the sell price to be negative (`bridge_ok`) before the override could escalate to three-phase, so at a positive or merely low price the car stayed pinned at the single-phase wall while the curtailed solar went unharvested — the reported "car never jumps to three-phase when solar ramps" in both PV and PV+battery modes. Price no longer gates the escalation; it only governs the dip-bridge downshift, which still drops to single-phase on a *sustained* unfunded battery/grid drain at a positive price (the "5 kW while draining 0.3 kW from a 96 % battery" case). The v1.12.0 anti-flap stickiness and time-dwell are unchanged.
- **"EV connected" binary sensor now reports the real plug-in state.** The `ev_connected` sensor read `False` permanently — no code ever wrote its data-dict key — so it showed "not connected" even while the car was charging (in Modbus mode especially, where the OCPP-derived plug state is dead). It is now populated from `_ev_prev_connected`, the plug-in flag both the OCPP and Modbus controllers already maintain, so it is correct on every backend.

### Added

- **Connection state on the front-page status card.** The EV tile now always shows whether the car is plugged in — a green car icon with a "Connected" line (prefixed with the phase while charging) when connected, or a muted unplugged icon with "Not connected" when it isn't — so an unplugged car is no longer indistinguishable from a connected-but-idle one.
- **"Default mode on connect" now has its own mode-picker in the EV view.** The setting (which EV mode is auto-selected each time the car is plugged in) was a single row buried at the bottom of the EV settings list; it is now a button-row picker ("Standard opladningstilstand ved tilslutning") right below the current-mode picker at the top of the EV view, matching that card's look. Both dashboards.

---

## [1.12.0] — 2026-07-30

### Fixed

- **EV charger no longer flaps between single- and three-phase while harvesting curtailed solar.** When the battery is full and export is blocked, the curtailment override holds the car on three-phase to soak up otherwise-wasted PV. Its activation gate re-checked grid-import and battery-discharge every tick, so the moment a three-phase hold caused any draw it de-asserted, dropped to single-phase, then re-escalated as soon as the draw cleared — flapping 1φ↔3φ every ~70–150 seconds (bursts of four switches in four minutes), churning the phase contactor and blipping the grid. The three-phase hold is now sticky through brief PV dips (a time-dwell, the same anti-flap primitive the normal downshift already uses) — roughly an order of magnitude fewer phase switches, and the car keeps harvesting at three-phase through passing clouds.
- **The charger no longer quietly drains the house battery into the car to hold three-phase when it isn't worth it.** Whether to spend a little battery/grid to bridge a dip and stay on three-phase is now an economic decision: it only does so when exporting the surplus would be a **loss** (sell price < 0) or the inverter is genuinely curtailing PV. At a positive sell price it drops to single-phase after a sustained deficit, so the car takes only what solar gives and the excess tops up the battery or exports for value — instead of round-tripping the battery into the car. This also fixes the "holding ~5 kW on three-phase while pulling ~0.3 kW from a 96 %-full battery" behaviour.

### Added

- **"Three-phase dip-bridge (min)" GUI setting** (FoxESS Modbus backend, 1–5 min, default 3): how long the charger holds three-phase through a solar dip (drawing a little battery/grid) before dropping to single-phase, when selling isn't at a loss — tunable without a redeploy. Because the deficit rate is capped by the three-phase floor, bounding the time also bounds the small amount of battery/grid spent bridging.
- **Version display in Settings.** A diagnostic "Version" sensor reports the running integration version (from `manifest.json`, so it tracks each release automatically) and appears in the Settings → System section of the dashboard.

---

## [1.11.1] — 2026-07-29

### Fixed

- **Solar-forecast accuracy learner no longer biases future forecasts down during partial PV curtailment.** When the battery is full and export is blocked, the inverter throttles production to match consumption (house + EV). The per-hour accuracy learner only discarded such samples when production fell below 50% of forecast, so partial curtailment — production held at 50–90% of forecast, which is exactly what the EV harvest-override produces — was recorded as a genuine forecast miss and dragged the learned actual/forecast factor down, skewing midday forecasts low. The learner now detects curtailment from its physical signature — battery at/above the near-full mark, export blocked, and **nothing flowing** (no export, no grid import, no battery discharge), i.e. PV clamped to load — instead of the actual/forecast ratio, which is the quantity curtailment corrupts. This keeps genuine samples on both sides: a battery still absorbing or surplus actually being exported (production at potential), and genuine cloudy readings where the deficit is covered by grid import or battery discharge (which proves the panels are maxed out, not throttled). The short-term (15-minute) corrector already dropped any floor-active slot and is unchanged.

---

## [1.11.0] — 2026-07-27

### Added

- **Redesigned EV charge-schedule section (`solar-ai-schedule-card`).** The four "Skema 1–4" schedules on the EV subview, previously a stack of four 11-row entity lists plus a markdown summary table, are now one compact card per schedule in a responsive grid (collapses to a single column on narrow screens). Each card shows the slot number, an active/inactive status and enable toggle, a PV / PV+Bat / Full segmented mode control, start/end time pickers with a 24-hour range bar (including overnight/wraparound windows), and seven weekday pills — all touch-sized and wired directly to the existing per-slot entities (`switch.solar_ai_skema_N_aktiveret`, `select…_tilstand`, `time…_starttid/_sluttid`, `switch…_<weekday>`). A disabled slot dims its controls; a never-configured slot shows a "+ Add schedule N" tile that seeds sensible defaults (PV, 06:00–22:00, weekdays). The inactive-schedules banner (shown when EV mode isn't "Scheduled") is built into the card. Themed via HA CSS variables, so it tracks light/dark correctly.

### Fixed

- **Scheduled EV mode now survives the car being plugged in.** The default-on-connect mode (which resets the EV to your preferred default each time a car connects) overwrote the master mode on every plug-in — so with the EV set to "Scheduled", plugging in silently reverted it to the default (e.g. PV) and the schedules never took effect. The connect reset now preserves the master mode when it is Scheduled, on both the Modbus and OCPP paths; a new plug-in still starts a clean session otherwise.
- **EV charging no longer imports from the grid while holding three-phase over a full battery.** In PV mode the charger holds three-phase through brief surplus dips rather than dropping to single-phase, on the assumption the house battery covers the sub-floor gap (three-phase cannot charge below ~4.14 kW). When the battery is full that assumption fails — there is no headroom to draw from, so the gap is imported from the grid instead, and the 90-second sustained-import grace plus the 300-second downshift dwell kept the charger pinned to the three-phase floor for the whole hold (measured: battery at 100%, PV ~3 kW, car pinned at 4.14 kW, ~1 kW imported). When the battery is at or above the near-full mark (96%) and median-filtered grid import confirms real over-draw on three-phase, the charger now drops to single-phase immediately, where it tracks the available solar (~1.4–3.7 kW) with no grid draw. Battery-covered dips below full SoC are unchanged, so the existing anti-flap behaviour is preserved; the curtailment override's own three-phase escalation (which has a separate fallback) and Full mode are exempt.

---

## [1.10.7] — 2026-07-24

Stops the battery from discharging to grid for thin, forecast-dependent intraday arbitrage when solar is already available to sell, and closes an EV-charging side effect of the same behaviour. Three fixes: one on the planning side, one live export guard, and one EV priority-gate guard.

### Fixed

- **The minimum-arbitrage-spread threshold is now enforced on solar-funded battery exports, not just grid-funded ones.** The day-ahead optimizer offered a battery export when either a cheap grid buy could refill it at the required spread (`grid_spread_ok`) *or* later solar surplus could refill it "for free" (`solar_refill_ok`). The solar path bypassed the spread threshold entirely, so on any day with later solar surplus the user's threshold no longer gated battery exports — and when the plan scheduled a cheap grid top-up to do the refilling, a sub-threshold grid cycle was admitted dressed up as a solar one. A free refill is not a free trade: selling the battery and letting solar top it back up still spends a wear cycle to capture the sell price, so the sell price itself must now clear the spread threshold (the refill cost is ≈0, so the sell price *is* the spread). A normal (low) threshold still admits solar-funded exports exactly as before; a high threshold now suppresses them, as intended.
- **New live guard: hold the battery when solar surplus is already exportable and the battery has room.** When real PV surplus (production above whole-house load) of ≥0.5 kW is already flowing to grid and the battery is below its max SoC, a battery export below the day's peak price is now held. In that state the surplus solar already captures the price, so draining the battery only adds a wear cycle for a marginal intraday gain — its stored energy is worth more held for evening self-consumption or a higher-priced slot. At a genuine day-peak (sell price at or above the 75th-percentile reference) the export still proceeds; that is the moment to empty the battery. When solar is not covering the load or the battery is full, exports are unaffected.
- **The EV battery-priority gate no longer releases when the grid export is the battery discharging for arbitrage.** In PV mode the car is held off charging until the house battery reaches the priority SoC, with a bypass (v0.39.19) that releases the gate when the inverter is exporting to grid — on the assumption the export is solar overflow, so the battery is already full. A planned arbitrage export force-discharges the battery to the grid, which reads as grid export the same way solar overflow does, so the bypass released the gate and let the car charge while the battery was being drained below its priority SoC — the opposite of "battery first". The bypass now also requires the battery not be discharging (above the 0.3 kW noise threshold); a battery-drain export keeps the gate active, while genuine solar-overflow export still releases it as before.

---

## [1.10.6] — 2026-07-22

The four remaining items from the decision-logic review (v1.10.5 shipped the first two).

### Changed

- **The dynamic discharge floor now reserves less overnight when the data supports it, and the lower clamp is a new GUI setting.** The learned reserve factor's lower clamp was hardcoded at 1.0, which forbade reserving below the deterministic overnight-need prediction even though the model had measured this house consistently uses *less* than predicted (the "reserve factor pinned at min" health note). It is now a user-configurable **"Minimum reserve factor"** number (0.5–1.5, default 0.8): 1.0 keeps the old conservative behaviour (never reserve below predicted need), lower frees more battery for evening peaks — it is your risk-tolerance knob. Lowering the default from 1.0 to 0.8 also makes the previously-inert "Reserve percentile" setting actually do something. Still bounded by the per-sample sanity filter and the hardware minimum SoC the reserve sits on top of; the manual "Reserve safety factor" fallback (used before the learner warms up) stays clamped ≥1.0.
- **The dynamic floor now uses one-way discharge efficiency instead of the full round trip** when converting house-energy-need to reserved battery SoC, matching the DP optimizer's own convention (`eff**0.5`). It was over-reserving the floor by ~4%.
- **The solar-forecast accuracy learner no longer discards valid mid-day samples just because the export price floor is active.** A blocked export price does not mean production is throttled — when the house battery is still absorbing, the panels deliver full PV and the forecast-vs-actual sample is valid and high-signal. It was being dropped anyway, starving the per-hour learner exactly at peak mid-day hours in a solar-rich summer. Now a floor block is only treated as curtailment when production is actually suppressed well below forecast (the genuine battery-full throttle signature), detected from the forecast/actual divergence rather than the inverter's PV-limited flag (documented unreliable for battery-full curtailment on real installs).
- **The curtailment override's grid-import entry gate (v1.10.2) is now median-filtered.** A full battery does brief (~15 s) charge/discharge balancing pulses that flip the meter to import for a single tick; the raw reading let such a blip misfire the override off and reset its harvest ramp. A median-of-3 rejects the single-tick blip; the in-flight ramp back-off and drain guard still evaluate raw import, so genuine over-draw protection is unchanged.

## [1.10.5] — 2026-07-21

### Fixed

- **The recurring "EDS DayAheadPrices fetch failed — Unterminated string" price-fetch failures.** The day-ahead price fetch (and the shared JSON fetch used for EVCC/solar) read the HTTP body with a single bounded `read(n)`, but aiohttp's stream reader returns only what is currently buffered — so a multi-segment response (the today+tomorrow payload spans several TCP reads) was JSON-parsed while still partial, raising "Unterminated string." It self-healed by falling back to cached prices, but risked tomorrow's prices entering the plan late and a blind-optimizer window right after a restart. Both fetch sites now read the whole body to EOF (chunked, still memory-capped). Surfaced by a decision-logic review.
- **The v1.10.4 EV surplus ramp-up cap crippled the first few ticks of every charging session.** The per-tick cap counted up from the last commanded current, which is 0 on a fresh start — so it clamped the target to ~2 A and the car sat at the ~6 A hardware minimum for 2–3 ticks (wasted, since the charger can't draw less anyway) before the ramp cleared the floor; on a choppy day, often for the whole short session, leaving real surplus unharvested. The ramp now bases from the phase minimum, so a fresh start jumps straight into a sane band while a genuine mid-session surplus jump is still step-limited (the case the cap was actually added for). Also fixes a stale contradicting comment and makes the charge-power telemetry honest when the cap bites (the tile previously showed a higher kW than the car actually drew).

## [1.10.4] — 2026-07-21

### Added

- **New "Surplus ramp-up step (A)" setting.** In normal (non-override) `pv` mode, the EV's target already tracked the computed surplus almost tick-by-tick, with no time-smoothing beyond a median-of-3 filter — a genuine surplus jump (a cloud clearing, or the battery's own charge/discharge state changing between ticks) could swing the target several kW in a single ~10 s control-loop tick, outrunning how fast the inverter's own Self-Use control loop and the battery could actually follow, and producing a few seconds of real grid import before things settled. Live-diagnosed the same day as the curtailment-override fix below, from a live report of recurring small grid purchases even outside the override. Only *increases* are now capped per tick (decreases stay immediate, since reducing draw is always the safe direction); default 2 A/tick trades slightly slower EV ramp-up for less transient grid draw during fast solar/battery transitions, and is dashboard-adjustable if a different balance is wanted.

## [1.10.3] — 2026-07-21

### Fixed

- **The dashboard's Battery tile showed a bare magnitude with no charge/discharge indicator**, unlike the Grid tile right next to it (which has always had an explicit "Buying"/"Selling" label). This directly caused a live support back-and-forth: a user saw "1.5 kW" on the battery tile alongside a small grid purchase and read it as the battery helping cover load, when it was actually charging — taking a share of the solar for itself — which made an entirely normal, healthy grid trickle look like a bug. The battery tile now shows an explicit "Charging"/"Discharging" label in the same style and color logic as the grid tile's "Buying"/"Selling".

## [1.10.2] — 2026-07-21

### Fixed

- **The battery-full curtailment-harvesting override could force grid import instead of harvesting curtailed solar, with a fully-charged battery sitting idle.** Live-diagnosed with a controlled A/B/A test: locking the EV out showed no deficit at all (PV tracked house load closely); switching back to `pv` mode immediately re-triggered the override (battery at 100%, export blocked), and for as long as it stayed active, battery discharge was pinned at 0 kW through sustained 0.3–1.4 kW grid import — then jumped to 1.9–2.4 kW the instant the override backed off on its own. The override's premise — PV being throttled down with nowhere for the surplus to go — implies grid import should already read ~0; if grid is already importing before the override even engages, there is no free/wasted solar to harvest, only a real deficit that forcing more EV draw on top of can only worsen. Added a grid-import gate (reusing the same 0.3 kW threshold the ramp's own back-off logic already uses) to both EV controller backends, so the override no longer engages when there's already a real supply deficit.

## [1.10.1] — 2026-07-20

### Fixed

- **The FoxESS Modbus TCP charger backend had no equivalent to the OCPP backend's EV-power backfill.** Without EVCC and without the embedded OCPP server, `ev_charge_power_w` stayed 0 even while the Modbus controller was actively charging the car — house-load learning silently absorbed the EV's draw as if it were house load, and the "hold the battery for the EV" export-suppression logic never engaged. Added a matching backfill from the Modbus charger's own live power reading, the same one-tick-lagged pattern the OCPP backfill already used.

### Changed

- **Setup wizard wording corrected on two points, found and verified while investigating the fix above.** The EV charger backend label said "FoxESS Modbus TCP (single phase)" — accurate when written (v0.57.0), stale since the backend gained live 1φ↔3φ switching; now describes both phases. The "FoxESS only" data-source warning said EVCC's absence meant no EV coordination at all — actually only true for OCPP through a separate/external integration with the embedded server off; both the FoxESS Modbus TCP backend and the OCPP embedded server read the charger directly and don't need EVCC, which the fix above puts into practice for the Modbus side.

---

## [1.10.0] — 2026-07-18

A decision-logic strategy review plus dashboard usability work, bundled into one major release.

### Added

- **New "Reserve percentile" setting.** Once the overnight learner is warm (7 clean nights), the dark-bridge reserve factor is now driven by a user-configurable percentile of clean-night forecast error, instead of a hardcoded p80. Default 80 reproduces the prior behavior exactly; lowering it trades a small amount of safety margin for more arbitrage headroom.
- **Per-setting help popups on the dashboard.** Every number/select/switch setting in the Settings and EV Settings views now has a small "?" button that opens a short explanation of what it does — including, where relevant, when it actually applies (e.g. VAT/duty/markup settings are bypassed entirely under Octopus or plain Strømligning pricing, which already return an all-in price fetched from the supplier).

### Changed

Five decision-logic strategy improvements from a dedicated review (not a correctness audit — every finding independently re-verified against source before shipping):

- **The DP optimizer's export gate can now recognize a solar-funded battery refill, not just a grid-funded one.** Previously `spread_ok` only checked whether a cheaper grid buy existed later in the horizon to justify an export — it couldn't see that the value function's own idle-dynamics accounting already knows solar can refill the battery for free. On a day with real solar and a thin grid spread, this could veto a genuinely profitable export.
- **The dynamic discharge floor now uses the same confidence-percentile solar forecast the DP's own price plan has used since v0.44.0**, instead of a stale plain median that left the safety-critical reserve less risk-aware than the profit-seeking plan. Lowering `solar_confidence_pct` now makes both sides more conservative together.
- **The dark-bridge reserve now nets solar against house load per slot**, instead of reserving 100% of house load for every hour until a fixed onset threshold is crossed — crediting real solar arriving during the dawn ramp instead of ignoring it until the threshold trips. The onset threshold itself (deliberately raised after a past near-drain incident) is unchanged.
- **The DP's EV-awareness is now a per-slot headroom allocation instead of a hard on/off cliff at 70% learned probability.** Previously an hour at 69% EV-charge probability got the full battery charge rate, and 70% got zero, even with breaker headroom to spare for both. The battery's charge rate is now reduced by the EV's expected draw for that slot rather than blocked outright — the DP's planning-time estimate doesn't need to be perfectly precise here, since the actual command is still re-capped to live grid headroom every cycle by the existing `_maintain_charge_power` safety net.
- **Model health no longer treats "reserve factor pinned at minimum" the same as "pinned at maximum."** Pinning at maximum is a real signal (overnight need exceeds the safety cap) and still raises the "Problem" flag. Pinning at minimum plausibly means the opposite — a very predictable house needing little margin — and is now a separate, non-alarming note instead.

Also:

- **The learned reserve-factor clamp is now 1.0–2.0**, matching the manual "Reserve safety factor" slider's own range — a manually-set value above the old 1.60 cap no longer gets silently re-clamped down once the overnight learner warms up.
- **The curtailment-harvesting override (three-phase escalation + active current ramp when the battery is full and export is blocked) now also fires in PV+battery mode, not just plain PV mode**, with the same battery-discharge backoff plain PV mode always had, so PV+battery mode no longer drains the house battery instead of harvesting the curtailed solar sitting right there.

### Fixed

- **Switching from Full mode to solar-only (PV) mode mid-session no longer ignores the battery-priority threshold.** The gate (hold the EV off until the battery reaches its priority SoC) only applied while the EV was idle — deliberately, to avoid thrashing a session it started itself — but the "idle" check used the raw last-commanded current from whatever mode was active a moment ago, so a car left charging from Full mode was wrongly treated as "already legitimately running under PV mode."
- **Five sensors were logging an HA startup warning because their statistics state_class was invalid for a monetary device_class.** `device_class=monetary` only permits state_class `None` or `total` — four sensors using `total_increasing`/`measurement` are now `total`, and one per-kWh price sensor now omits `device_class` entirely to match its siblings. Cosmetic today; left uncorrected this could have started silently breaking HA's long-term statistics for these entities on a future core version.
- **The setting-help popup could only be opened once per page load** (fixed same night it shipped) — it reused a single dialog element across every "?" click, which silently failed to reopen after the first close. Now creates a fresh dialog on each open.

---

## [0.75.11] — 2026-07-18

### Changed

- **The DP optimizer's export pre-filter (`spread_ok`) now prices a future recharge using the same efficiency accounting the CHARGE branch actually uses.** It previously divided the future buy price by the full round-trip efficiency instead of the charge-side-only efficiency, overstating the true refill cost and making this gate stricter than the value function it filters for ever actually prices a recharge at. Since `spread_ok` only decides whether export is *offered* as an option at a given state — the real profit calculation is unaffected either way — this could only ever cause the optimizer to miss a genuinely profitable export-then-recharge cycle, never take a bad one. Confirmed intentional-fix (not a deliberate conservative buffer) before changing.

## [0.75.10] — 2026-07-18

### Fixed

- **Multi-day price forecasts could look up the wrong calendar day (or the wrong 15-minute quarter) for the reactive grid-charge fallback's price percentiles.** The buy-price computation reconstructed each forecast slot's timestamp as today's date at the slot's bare hour with the minute forced to 0, discarding which real day and quarter-hour a slot actually belonged to. With `forecast_hours` set above 24 (a valid, in-range setup-wizard setting — the DP optimizer itself already uses a 48h window), a slot belonging to tomorrow was priced as if it were today in the Octopus/Strømligning per-slot cache, either hitting the wrong day's cached price or silently falling back to the manual price stack; and Strømligning's 15-minute resolution could only ever match the top-of-hour quarter. Now uses each slot's real start timestamp (already computed elsewhere in the same tick, just not previously passed through) instead of reconstructing a synthetic one.
- **A charger reconnecting to the embedded OCPP server (without cleanly closing its old socket first — plausible on a flaky LAN/NAT reconnect, or a firmware reboot) leaked the previous connection and its read-loop task indefinitely.** Only the tracking dict entry was replaced; the old connection and task kept running detached. The old connection is now explicitly closed before being replaced, so its read loop exits naturally on the next receive.
- **A background task scheduled after every OCPP connect (`_post_connect_refresh`) was never tracked**, so the server's shutdown had no way to know about or cancel it. Now tracked in a self-pruning set and cancelled on `stop()`.
- **`RemoteStopTransaction` — arguably the higher-stakes of the two commands — had no retry, unlike `SetChargingProfile`, which already retries twice with backoff.** Now retries the same way by default. The `force_stop_charger` service's own multi-candidate-transaction-id fallback loop opts out (`retries=0`) since it already has its own faster strategy for working through several guesses.

These four OCPP-server fixes are real and independently verified against the source, but the embedded OCPP server is inactive on this install (FoxESS Modbus backend in use) — they haven't been exercised against a live charger connection this session.

## [0.75.9] — 2026-07-18

### Fixed

- **A transient SoC-read glitch could silently truncate revenue tracking for the rest of an active export/grid-charge session.** The per-tick action-log transition detector compared a local `new_mode` variable against `self._current_mode`, but on a tick where the SoC read is momentarily unreliable, the decision engine correctly holds the inverter steady (skipping `_execute_decision` entirely, so `self._current_mode` never changes) while the local `new_mode` still got force-set to "disabled" — closing the open session on that glitch tick, then never reopening it once SoC recovered (since `self._current_mode` had never actually moved). Action-log transition detection is now scoped inside the same branch that's the only place `self._current_mode` can change, so it can't fire on a tick where nothing really happened.
- **Disabling Solar AI mid-session (switch off, the `restore_normal` service, or integration unload) left that session's action-log entry open forever.** `async_restore_normal()` sets `self._current_mode` directly, bypassing the per-tick transition detector entirely — so the one code path that's supposed to catch "session ended because the mode changed" never saw it change. Now explicitly closes an open export/grid-charge session before resetting to normal.
- **A user could push the battery floor SoC above the max SoC via the dashboard sliders with no warning**, creating an operating band the battery can never legitimately occupy (export blocked below floor, charging blocked above max, floor above max). The coordinator's per-tick read now clamps floor down to max and logs a warning when this happens, rather than silently suppressing all arbitrage.

### Changed

- **Aligned the setup wizard's SoC range limits with the live dashboard sliders.** The wizard capped the discharge floor at 90% and required the max SoC to be at least 50%; the dashboard sliders always allowed the full 10-100% range for both. Widened the wizard to match — no risk to existing installs, since the dashboard already permitted values the wizard didn't.

## [0.75.8] — 2026-07-18

### Removed

- **Dead discharge-reserve-margin learner and its one-time migration resets.** `_update_discharge_margin` was already self-documented as uncalled since v0.61.0 (superseded by the fixed-then-empirically-learned reserve factor); removed entirely along with the three one-shot `discharge_margin_reset_*` storage migrations that only ever fed it, and the now-fully-unused `DYNAMIC_FLOOR_MARGIN_*` constant family. Live reserve-factor telemetry (`self._reserve_factor()`) is a separate, unaffected code path.
- **Dead BMS-kWh-remaining capacity learner.** `_learn_capacity_from_bms` was already self-documented as dead code since v0.64.1 (the FoxESS kWh-remaining register proved too sticky/lagging to trust); removed along with its two helper methods, the `discover_bms_kwh_remaining` discovery function (now orphaned as a result), and the `FOXESS_BMS_KWH_REMAINING`/`CAPACITY_SAMPLE_MAX_BATTERY_KW` constants. The reliable Force-Charge capacity sampler (`_learn_capacity`) is unaffected — capacity remains GUI-set and authoritative either way.
- **Dead `CONF_SPOT_MARKUP` config-entry migration write.** Only ever written by a v5→v6 migration and never read anywhere — the real spot-markup value has always lived in dashboard storage via the `number.py` entity. The rest of that migration step (correcting the Dinel DSO GLN) is unaffected.

### Changed

- Clarified with a comment why `REG_WORK_MODE` (FoxESS charger Modbus register) is intentionally never written — documented by the protocol spec, but redundant with putting the charger into "Modbus TCP" mode via the FoxESS app.

## [0.75.7] — 2026-07-18

### Removed

- **The EV minimum/maximum charge-rate kW sliders.** Redundant with the amp dropdown (`select.py`) that was already built to replace them — both wrote the identical `ev_min_charge_kw`/`ev_max_charge_kw` storage keys, so changing one silently changed what the other displayed. The dropdown is the one that survives.
- **The dead inverter-ID detection fallback in the setup wizard**, which always returned the same hardcoded placeholder string regardless of what it found, pre-filled into the "Inverter ID" field looking exactly like a genuine detection. It could never succeed where the primary detector (`discovery.discover_inverter_id`) didn't — it searched a strict subset of what the primary already covers. The wizard now falls through to an honest empty field on detection failure, same as every other discovery miss already does.

### Added

- **Field documentation for 6 services that had none**: `toggle_blocked_sell_hour`, `add_schedule_slot`, `remove_schedule_slot`, `toggle_schedule_day`, `set_schedule_days`, `force_stop_charger`. All 11 registered services now show names, descriptions, and field validation in Developer Tools → Actions.

## [0.75.6] — 2026-07-18

### Fixed

- **A grid-charge cycle could silently fragment an active price-floor block.** The floor-block open/close bookkeeping tracked the export-limit register value (`limit_w == 25`), which is pinned to `0` whenever grid-charging is active regardless of price — so a grid-charge cycle overlapping an already-active floor closed the block and reopened a new one when charging ended, fragmenting one continuous floor period into several and flickering `binary_sensor.solar_ai_eksport_stop_aktiv`. `_current_floor_block` feeds 7 places including the curtailment-override condition and the auto-Full-on-negative-price revert, so this could transiently suppress either on exactly the cheap/negative-price days where both are most likely active together. Now tracks the underlying price condition (`export_price_raw <= min_export_price`) directly, evaluated every tick instead of only when the register write changes.
- **The hardware export-floor backstop (raises the inverter's on-grid Min-SoC during Force Discharge) was only ever asserted once, at the moment a session enters `EXPORTING`.** The effective floor is recomputed every tick and can genuinely move mid-session as the day-ahead plan re-solves, so a long-running session could be left with a stale, too-low hardware stop-point. Now re-asserted every tick while `EXPORTING`; the underlying setter already only raises (never lowers) and reads the live register value, so this is a no-op unless the floor has genuinely risen.
- **A charger-side hardware reset (power cycle, firmware update) could permanently stop the suspend-interval register from being re-written**, on the FoxESS Modbus EV backend. The register was written once per `FoxessModbusCharger` instance rather than once per actual connection — the object persists across transparent TCP reconnects, so a reset on the charger's end (without a corresponding HA restart) meant the register never got re-asserted, and a phase downshift could pause the session longer than intended with no visible symptom. Now written every heartbeat cycle, matching the two adjacent registers it sits next to in the same function.

## [0.75.5] — 2026-07-18

### Fixed

- **v0.75.4's mode-change fix didn't fully take effect on the FoxESS Modbus backend.** A separate "brief-dip hold" (distinct from the anti-flap windows v0.75.4 addressed) runs earlier in the same tick: when already on three-phase and the freshly-computed target is 0, it unconditionally raises that back to the three-phase minimum (4.14 kW) to ride out a momentary cloud dip mid-session. Right after a mode switch the phase can still read 3 (carried over from whatever mode was active a moment before, e.g. Full), so this substituted a non-zero target before the mode-change bypass ever ran — same symptom as before (battery covering the gap), different cause. Now skipped specifically on the tick right after a mode change, using the same flag introduced in v0.75.4.

## [0.75.4] — 2026-07-18

### Fixed

- **EV charge-mode changes could take up to ~3 minutes to actually stop the charger, drawing from the battery/grid in the meantime.** The `pv`-mode anti-flap windows (start_window / stop_window) are meant to ride out brief cloud flicker on the solar-surplus signal, but a manual mode switch (e.g. PV+battery → PV) went through the exact same hold-at-minimum-then-confirm logic as a passing cloud, so the EV kept drawing the minimum rate — covered by the battery, since real solar was insufficient — for a full stop_window (default 180s) after the switch. `set_ev_mode` now flags an actual mode change; the next control tick bypasses the anti-flap windows entirely for that one tick, applying the new mode's target immediately, then reverts to normal cloud-flicker handling. Applies to both the OCPP and FoxESS Modbus backends (shared code path); does not affect schedule-resolved sub-mode transitions (a separate, narrower case, not addressed here).

## [0.75.3] — 2026-07-12

### Changed

- **Curtailment-override "battery near full" trigger loosened from a relative 98% (`battery_max_soc - 2`) to a fixed 96%.** Live case: export blocked by the price floor, battery at 97% SoC, PV suppressed to ~1-2.7 kW for 25+ minutes despite clearly being capable of 5-6 kW (confirmed once a manual Full-mode EV session gave the inverter a real sink and PV climbed within ~40 seconds). The 98% gate missed this by one point. Replaced with a fixed `EV_OVERRIDE_NEAR_FULL_SOC = 96`, matching the SoC at which this battery's charge acceptance is confirmed to taper. The existing safety net (stop_window + 15-minute cooldown, worst case ≈0.2-0.3 kWh per failed attempt) is unchanged — a wider trigger costs nothing extra when it guesses wrong, since the mechanism already bails out cheaply either way.

## [0.75.2] — 2026-07-11

### Added

- **First-party dashboard cards — the integration no longer depends on any third-party Lovelace card.** Seven new custom elements ship inside the integration itself and register automatically at startup (no HACS install, no manual "Settings → Dashboards → Resources" step):
  - `solar-ai-status-card` — the home/EV hero: mode badge, solar/battery/grid/EV energy-flow tiles (with a battery-floor marker), buy/sell/savings stats, solar today/tomorrow totals, an EV arming/cooling countdown banner, and the live mode/EV reasoning text.
  - `solar-ai-mode-picker-card` — the EV charge-mode button row (Locked/Solar/Solar+Battery/Full/Scheduled), reading its options directly from the `select` entity so it stays correct if a mode is ever added or removed, each mode with its own icon color.
  - `solar-ai-chart-card` — a hand-rolled SVG chart (bar, line, and bar+line combo, with a "now" marker) covering all five chart shapes the dashboard needs: the 24h price line, the 24h price bar, the 48h solar forecast (raw vs. adjusted), and the two 60-day money charts. Optional colored header icon.
  - `solar-ai-grid-card` — a reusable 24-cell hour grid with three modes: toggle (blocked sell hours), heatmap (the buy/sell price matrices), and timeline. Optional colored header icon.
  - `solar-ai-nav-card` — a colored icon button row for between-view navigation.
  - `solar-ai-view-card` — hosts an arbitrary list of child cards (native HA cards and our own alike, via HA's public `loadCardHelpers()` API) and caps + centers the whole stack at one consistent width — this is what replaces `card-mod`'s `:host` width-cap trick, but applied uniformly so native cards (e.g. a plain `entities` list) line up with the custom ones instead of sitting flush against the screen edge next to a centered island.
  - `solar-ai-entities-card` — a richer replacement for the native `entities` card: circular colored icon badges per row, larger type, and a proper on/off pill for switches and binary sensors instead of raw "on"/"off" text. Replaces all ~29 remaining native `entities` cards across Settings, History, Logs, Advanced, and EV — the last of the plain, unstyled list cards.
  - The chart and status cards read `hass.language` and localize their own UI chrome (English/Danish) independently of which dashboard YAML file is loaded, so a Danish install doesn't get English text baked into the shared script.

### Changed

- **`dashboard_en.yaml` and `dashboard_da.yaml` rewritten** to use the new cards everywhere a third-party or plain native card was doing the job (mushroom, apexcharts-card, power-flow-card-plus, card-mod, and the native `entities` card). The remaining native cards genuinely suited to staying native (`markdown`, `history-graph`, `grid`, `conditional`, stacks) are untouched. Net third-party card usage: zero.
- Every view uses the new `solar-ai-view-card` wrapper in place of a bare `vertical-stack`, so card widths stay consistent across native and custom cards on every page (this needed `panel: true` restored on every view — dropping it early in this rework, on the assumption the per-card width cap alone would be enough, was the direct cause of the layout looking broken partway through).
- The two entities-card `type: navigate` rows (home-view nav bar, the Advanced-view "Open integration setup" link) are not a real HA entities row type and rendered as configuration errors — replaced by the new `solar-ai-nav-card`.
- Every icon across every card now carries a deliberate color — the EV mode-picker buttons, the status card's grid tile, and every chart/grid card header. Colors are grouped by theme (amber for price/solar, blue for EV/battery, green for savings/income, purple for history/diagnostics, cyan for settings/grid-status) so a page reads as one coherent set rather than a mix of colored and default-grey icons.
- All font sizes raised (smallest text was 9 px, now 12 px minimum; the house-load hero number is 32 px, up from 26) and tile/button padding increased to match, after two rounds of live feedback that the first pass was still too small to read comfortably.
- Tile labels (the small text under an icon inside a colored tile) now use full-strength text color instead of the theme's secondary/muted color — stacked on the tile's own background tint, the muted color was dim enough to be genuinely hard to read. Labels are distinguished from the value below them by size, not color.
- `dashboard_setup.py`'s `REQUIRED_CARDS` list (used to raise a Repairs issue for missing third-party cards) is now empty, since the dashboard has nothing left to depend on.
- README: removed the "install five HACS cards" setup step and the "Dashboard dependencies" table; the remaining install steps are renumbered. Historical release notes mentioning the old third-party cards are left as an accurate record of past versions.

### Fixed

- Registering the bundled script via `frontend.add_extra_js_url` did not make the custom elements available in time for Lovelace's card-creation pass, and failed silently (no error, no console output — a successful module load is silent by default). Switched to registering the script in the Lovelace **resources storage collection** instead — the exact mechanism every other working custom card on the dashboard already used, confirmed by inspecting the live resource list.
- The hour-grid's 24 columns shrank to fit whatever width they were given, making the price-matrix text unreadable on narrower screens. Columns now have a fixed minimum width (46 px heatmap / 40 px toggle) and the grid scrolls horizontally instead of compressing below that — the same pattern the original price-matrix table already used (`overflow-x: auto` with a fixed minimum column width), just applied to the new component. Heatmap cells now use black text on the amber tier instead of white, for better contrast.
- **Blocked-sell-hours toggle grid appeared to randomly fail to block/unblock an hour.** Tapping a cell called the toggle service but gave no visual feedback until the full round trip (service call → coordinator update → re-render) completed; a second tap on the same cell in that gap was a genuine second toggle, silently cancelling the first. Fixed with an immediate optimistic color flip on tap and a short (1.2 s) per-cell click guard so a fast double-tap can't undo itself.
- A card-creation error occurring during the hass-update change-detection step (before a card's own render logic even runs) bypassed every card's error handling and fell through to Home Assistant's generic, textless "Konfigurationsfejl" card. Widened the try/catch to cover that step too, so any future failure shows the actual error message and stack trace directly on the card instead of a dead end.
- The price-matrix heatmap grid (Købspris-matrix / Salgspris-matrix) had no hour-axis labels, unlike the markdown table it replaced. Added a 24-cell hour header row (00–23, current hour outlined) above the today/tomorrow rows.

Built and shipped live-iteratively against a real installation (HA snapshot taken first): the resource-registration mechanism, the view width/centering, the nav row styling, icon colors, font sizing, and the entities-card rollout each went through rounds of live deploy → visual check → fix before landing on the design above.

## [0.73.0] — 2026-07-11

### Changed

- **Lowered the three-phase switch threshold's minimum from 5.0 to 4.5 kW.** The downshift threshold is fixed at 4.2 kW (60 W above the 4.14 kW hardware floor for three-phase) and is not user-adjustable, so the upshift threshold can't coherently go below it — doing so would collapse the hysteresis band to a single crossing point with no anti-flap protection at all. 4.5 kW gives a 0.3 kW band, letting the threshold be tuned closer to the physical minimum than the previous 0.8 kW floor while staying well clear of the 0.1 kW band that caused severe flapping (12–21 switches/hour, measured live) before v0.70.0.

## [0.72.0] — 2026-07-01

### Fixed

- **Full-power (Hurtig) mode dropped to single-phase mid-charge.** The v0.70.0 sustained grid-import guard did not exempt `Full power` mode, whose entire purpose is to charge at maximum rate from the grid regardless of solar. After ~90 s of the intentional, continuous ~11 kW grid draw that mode produces, the guard mistook it for a shortfall and dropped the car to single-phase (~2.9 kW); once single-phase, the mode immediately forced it back to three-phase, repeating the cycle roughly every 1.5–2 minutes. Verified on live data: continuous import from the moment three-phase engaged, guard fired at the ~90 s mark, phase dropped, then re-engaged ~50 s later — a full stall/re-ramp loop rather than a steady full-power charge. The guard now skips Full mode entirely; `PV+Battery` mode keeps the protection, since it only draws the house battery to cover a shortfall and never intentionally imports.

## [0.71.0] — 2026-06-29

### Changed

- **Phase-averaging window is now dashboard-adjustable and defaults to 3 minutes** (was a fixed 5). The window over which the solar surplus is averaged for the 1φ/3φ decision is exposed as a new control, *Phase-averaging window (min)* (1–10 min). A shorter window makes the **upshift** to three-phase snappier when the sun returns, reducing the lag before the car ramps up. This is safe to shorten because the window is only a secondary smoother — the anti-flap protection (wide hysteresis band, 90s sustained import-guard, and the downshift dwell) is independent of it, so the downshift stays sticky regardless.

## [0.70.0] — 2026-06-29

### Changed

- **Phase-switch import-guard now requires *sustained* grid import.** v0.69.0 still flapped on a sunny but full-battery day. Cause (confirmed on live data): at ~100% SoC the house battery does brief charge/discharge balancing pulses that flip the meter to grid import for ~15 seconds at a time even while PV is rock-steady (measured 0.5–0.9 kW import blips with zero between, PV flat at 7.5 kW). The import-guard checked import instantaneously, so each blip dropped the car to single-phase, it re-upshifted, and bounced. The guard now drops to single-phase only when grid import is *continuous* for `EV_MODBUS_IMPORT_SUSTAINED_SECONDS` (default 90s, adjustable via `ev_modbus_import_sustained_sec`); the balancing blips reset the timer on each zero-import tick and never trip it, while a genuine shortfall (no battery / empty battery) imports continuously and still trips it.
- **Minimum hysteresis band enforced.** The three-phase upshift threshold is dashboard-adjustable, but its slider minimum (4.3 kW) sat just above the 4.2 kW downshift line, giving a 0.1 kW band with effectively no hysteresis that flapped on any noise. The slider minimum and the runtime value are now floored at `downshift + EV_MODBUS_MIN_DEADBAND_KW` (0.8 kW), so the band can never be made pathologically thin.

## [0.69.0] — 2026-06-29

### Changed

- **Asymmetric anti-flap dwell on the phase downshift.** v0.68.0's wider band did not stop the flapping on a partly-cloudy day. Cause: the EV surplus signal subtracts house-battery discharge, so when a passing cloud dips PV the battery covers the car (no grid import — the intended behaviour) but the signal still collapses (e.g. 5.9 → 3.1 kW) and crosses the downshift line, bouncing the charger 1φ↔3φ. The downshift now requires the low surplus to persist (~5 min, `EV_MODBUS_DOWNSHIFT_DWELL_SECONDS`, dashboard-adjustable via `ev_modbus_downshift_dwell_min`) before dropping to single-phase, so a brief cloud is ridden out on battery cover instead of triggering a switch. The upshift stays fast (rolling-average gated only), so the car still grabs solar immediately. Two exemptions keep it safe: the grid-import guard still drops to single-phase at once when actually buying from the grid (no battery / empty battery), and the curtailment override still bumps to three-phase without delay.

## [0.68.0] — 2026-06-28

### Changed

- **EV solar phase-switching rebuilt around two regimes (anti-flap).** On choppy days the Modbus charger flapped between single- and three-phase (measured ~15 switches/hour), each switch dropping through zero-phase and interrupting charging. Diagnosis: below the EV battery-priority SoC the available-surplus signal excludes the house battery's charge, so the battery's on/off charge pulse (~2 kW) swung the signal through the narrow phase band via the export term. The phase logic now separates two cases:
  - **Surplus has a home (export paid, or the battery has room).** Nothing is wasted by the phase choice, so this is where anti-flap belongs: the upshift acts only on the rolling-average surplus (no single spike can trigger it) and the hysteresis band is widened (upshift 5.0 → 5.5 kW) so the battery's charge pulse no longer flips the phase.
  - **Surplus would be wasted (export limit / curtailment active).** The car is bumped to three-phase to absorb what would otherwise be clipped.

### Added

- **Battery-independent curtailment bump.** The three-phase "harvest curtailed solar" escalation now fires on the inverter's PV-curtailment flag (reg 49251), not only when the house battery is full. Installs with no battery, an empty battery, or a physical export cap now bump the car to three-phase when export is limited, instead of clipping the surplus.
- **Buffer-aware fast downshift.** When charging on three-phase below the 4.14 kW floor, a surplus collapse shows as grid import (a house battery covers a brief dip; without one, or with an empty battery, it does not). The car now drops to single-phase immediately on grid import while not curtailing, so it stops buying from the grid. Re-upshift remains average-gated, so this cannot thrash.

## [0.67.0] — 2026-06-26

### Added

- **Actual savings counter.** Three new sensors track the real money the system delivers — *Actual savings today*, *Actual savings total*, and *Actual savings in range* — computed as `baseline house cost − grid import cost + export revenue`, where the baseline is what running the house entirely from the grid would have cost. This single figure captures everything: solar self-consumption (energy you didn't buy because it came from the sun), battery savings, price arbitrage, and export revenue, net of what you paid to grid-charge the battery. Two date pickers (*Savings range — from / to*, default last 30 days) set the period for the range sensor, and the *today* sensor updates live. Tracking starts from this version; the total covers only the days it has measured.

## [0.66.2] — 2026-06-26

### Documentation

- Documented the features added since v0.59.x: the dashboard *Battery capacity*, *Reserve safety factor* and *Blocked sell hours* controls and the redesigned dynamic discharge floor (in the Settings reference), the *Model health* self-monitoring (in the safety overview), and a *Recent releases* summary of the v0.60.0–v0.66.1 floor-redesign and self-correction work.

## [0.66.1] — 2026-06-26

### Added

- **Clickable blocked-sell-hours grid.** Adds a `battery_arbitrage.toggle_blocked_sell_hour` service and a dashboard grid of 24 hour buttons that toggle each hour on/off (red = blocked), instead of typing into the text field. The text field still works and shows the result.

## [0.66.0] — 2026-06-26

### Added

- **Reserve safety factor slider.** A new *Reserve safety factor* number lets you tune the overnight reserve directly (lower = sell more into peaks, higher = hold more for the night). It sets the factor used until the adaptive p80 learner warms up (7 clean nights), after which the measured value takes over.
- **Blocked sell hours.** A new *Blocked sell hours* text field takes a comma-separated list of hours of day (e.g. `20,21`) in which the battery is never sold, regardless of price or plan. Self-consumption and solar export are unaffected — only battery export is held.
- **Tier-2 self-correction.** If a learned model stays flagged by the model-health monitor for about a day, the integration now auto-resets that learner (currently the capacity learner) and notifies you — a bounded circuit breaker that resets a drifted learner but never changes a safety limit. Your set values are untouched.

### Changed

- **The day-ahead plan is no longer second-guessed by reactive heuristics.** When the optimiser's plan drives a grid-charge it already models solar and the EV, so the reactive "solar will fill the battery" and "EV usually charges now" vetoes no longer override it; they still apply in the reactive fallback when no plan is available. (Together with the v0.65.0 export-gating fix, this stops the heuristics from suppressing economically-optimal trades.)

## [0.65.0] — 2026-06-26

### Fixed

- **Hardware export-floor backstop.** While Force-Discharging to sell, the integration now raises the FoxESS on-grid Min-SoC register to the export floor, so the inverter physically stops the sell at the floor even if a Solar AI control tick stalls. Previously the floor was enforced only by Solar AI re-evaluating each cycle and switching out of Force Discharge — a stalled or slow tick could over-discharge. The user's original Min-SoC is saved (in storage, so it survives a restart) and restored the moment export ends, on disable/unload, and on the next cycle after a mid-export restart — so overnight **house** self-use is never blocked, only the sell.
- **Export no longer double-reserves the house load.** The export decision gated on energy above the floor minus the *full 24 h* net house need, but the dynamic floor already reserves the overnight need — so in low-solar/winter conditions the second subtraction could fall to zero and veto a sell even when the optimiser's plan said export. It now gates on energy above the floor (the floor and the optimiser own the reservation).
- **Grid-charge power is re-capped to live grid headroom every cycle.** It was set only when grid-charging started, so a rise in house load mid-charge could push total grid draw over the breaker limit. A per-cycle maintainer now re-caps it to current headroom (matching the export-limit maintainer), writing only on a material change.
- Clarified the export reason text (it no longer implies the price is always at the p75 peak threshold when the day-ahead plan drove the decision).

## [0.64.1] — 2026-06-26

### Fixed

- **Retired the unreliable BMS battery-capacity learner.** It derived capacity from the FoxESS kWh-remaining register, which is sticky and lags the state-of-charge even when the battery is near idle, so the estimate drifted badly — eventually to roughly double the real capacity — despite the v0.60.0 idle-gate — the new model-health monitor flagged it on its first run. Capacity is set in the GUI and is authoritative for the optimiser regardless, so this only affected the diagnostic value. The BMS sampler is no longer called and its drifted samples are cleared once on upgrade; the reliable Force-Charge capacity sampler (real energy-in vs SoC change) remains. This clears the model-health flag.

## [0.64.0] — 2026-06-26

### Added

- **Model-health monitor.** A new *Model health* binary sensor (and edge-triggered notification) watches the learned models and raises a flag when one looks wrong, instead of letting it silently skew decisions. It checks: the BMS capacity learner drifting more than 25 % from the set capacity; the overnight reserve factor pinned at a safety clamp (e.g. its 1.60 cap, the signal to raise it for winter); auto round-trip efficiency at a clamp edge; the solar forecast factor persistently biased; and the 7-day predicted-vs-actual SoC error exceeding 12 %. The `issues` attribute lists what and why. It is detection-and-surface only — it never changes a model (that boundary is what keeps the self-correction stable). Both problems hit during the 0.60–0.63 work — the capacity learner drifting far above the real capacity, and the reserve margin pinning at its cap — would have been flagged automatically by this.

## [0.63.0] — 2026-06-26

### Changed

- **Optimiser values retained overnight SoC at the avoided-buy price, not the sell price.** The day-ahead optimiser estimates the worth of the energy left in the battery at the end of its planning horizon. It used the mean *sell* price, which under-values that energy — a kWh you keep is worth what it *replaces* (the buy price you would otherwise pay, which is higher than the sell price by the full retail spread of tariffs, fees and VAT). Under-valuing it biased the optimiser toward dumping the final SoC at the horizon edge, which the dynamic discharge floor then had to fight. It now values retained SoC at the avoided-buy price (mean buy, floored at mean sell for robustness) — the economically correct "never sell a kWh for less than it costs to replace." Real arbitrage is unaffected (price peaks still exceed the avoided-buy value, and the forward-spread check still governs mid-horizon trades); only the under-priced end-of-horizon discharge stops. On current prices this raises the retained-SoC valuation about 1.6×, matching the buy/sell spread.

## [0.62.0] — 2026-06-26

### Added

- **Adaptive overnight reserve factor.** The dynamic discharge floor's safety factor now adapts to your home's actual overnight house-load forecast error instead of using a fixed value. Each night the integration passively measures actual core-night (22:00–06:00) house consumption against what the learned load profile predicted, and sets the reserve factor to the **80th percentile** of that error over a rolling window of clean nights — so the reserve covers a typical bad night without over-reserving. It is **clamped to [1.05, 1.60]** and **falls back to the fixed 1.30** until seven clean nights are collected, so it cannot move the floor outside a sane band and there is no behaviour change until it has warmed up. Nights affected by a restart or an unreliable SoC read are excluded; the EV is already excluded from the house-load signal. This is the robust, bounded replacement for the self-learning margin retired in 0.61.0 — it adapts, but it is a windowed percentile (not a ratcheting integrator), so it cannot run away.

## [0.61.0] — 2026-06-26

### Changed

- **Dynamic discharge floor now uses a fixed safety factor instead of a self-learning margin.** The overnight reserve is `(predicted house need over the dark bridge − planned grid-charge) × 1.3`, sized from the already-learned hourly load profile and the accuracy-corrected solar forecast. The previous self-learning margin was a band-aid over the capacity, raw-solar and bridge bugs fixed in v0.60.x; with those corrected the deterministic reserve is accurate, and the integrator only added fragility — it ratcheted asymmetrically (fast up, ~2%/day down → ~40-day recovery), trained on anomalous nights, and was poisoned by post-restart `SoC = 0` reads, which pegged the floor at its 85% cap. A fixed factor cannot ratchet or be poisoned. The reserve still only ever *raises* the floor above your Minimum SoC (export) setting, and the dynamic floor can still be turned off entirely.

### Fixed

- **An unreliable battery-SoC reading no longer drives control or learning.** `battery_soc` defaults to 0 when the FoxESS entity is briefly unavailable (common for the first ticks after a restart). The integration now treats a non-positive SoC as unreliable and holds the current state for that cycle instead of acting on it (which could otherwise trigger a spurious grid-charge into an apparent near-empty battery). The capacity learners were already range-gated; the self-learning floor margin that this most affected has been retired (see above).

## [0.60.2] — 2026-06-25

### Fixed

- **`restore_normal` no longer strands the EV battery lock.** When the EV controller charges in FULL mode it locks the house battery (sets max discharge current to 0) so the car isn't fed by the battery. `async_restore_normal` — invoked by the `restore_normal` service — reset the inverter mode but did not release that lock, so calling it mid-charge left the battery unable to discharge. It now releases the lock as part of the restore. (The unload path already unlocked separately and is unaffected.)
- **A legitimately-zero spot price is no longer discarded.** The current-price read fell back to the Energi Data Service cache whenever the spot value was exactly `0.0`, which also caught genuine free/zero-price hours from a configured price entity. It now falls back only when the entity supplies no value at all.

---

## [0.60.1] — 2026-06-25

### Fixed

- **Discharge reserve margin reset after the capacity correction.** The self-learning reserve margin had ramped to its ceiling (2.50) while compensating for the capacity over-estimate fixed in v0.60.0. With capacity now correct, that margin over-reserves — it pegs the dynamic discharge floor at its 85% cap, suppressing arbitrage — and it relaxes only ~2%/day (≈40 days to recover). The margin is reset once on upgrade to its default so the floor is correct immediately and re-learns from a clean baseline.
- **Dynamic discharge floor now uses the accuracy-corrected solar forecast.** When deciding where the overnight "dark bridge" ends (the next slot solar covers the house), the floor used the raw forecast while the optimiser used the learned per-hour accuracy correction. With an optimistic forecast the floor ended the bridge too early and under-reserved for the night — a contributor to overnight over-discharge. The floor now applies the same per-hour accuracy factor as the optimiser.

---

## [0.60.0] — 2026-06-25

### Added

- **Battery capacity is now a dashboard setting.** A new *Battery capacity (kWh)* number (3–30 kWh) lets you set usable capacity without re-running the setup wizard. The value set here is authoritative — it is what the optimiser uses for reserve sizing, exportable energy and cycle planning.

### Fixed

- **BMS capacity learner drifted high during discharge.** The learner sampled `capacity = kWh_remaining / (SoC/100)` while the battery was actively charging or discharging. The BMS kWh-remaining register updates slowly while SoC moves live, so a stale-high kWh value divided by a live SoC inflated the estimate by nearly half. An overstated capacity lowers the dynamic discharge floor and oversizes trades. The learner is now skipped unless the battery is near idle (|power| ≤ 0.3 kW), and it is demoted to a read-only diagnostic — the GUI Battery capacity value drives the optimiser. The drifted sample window is reset once on upgrade.

---

## [0.59.21] — 2026-06-25

### Documentation

- **Clearer EVCC setup.** Added a dedicated *Using Solar AI with EVCC* section to the installation guide, walking through how the two run side by side (EVCC controls the EV charger; Solar AI does the battery arbitrage and reads EVCC's live data), the EVCC-vs-Hybrid live-data-source choice, and the setup steps. EVCC is now described as a prerequisite to install first, and the *Live data source* wizard row links to the new section. Addresses feedback that the EVCC install path was unclear. No code changes.

---

## [0.59.20] — 2026-06-24

### Added

- **Optional cross-source price-forecast fallback.** A new switch (*Cross-source price fallback*, off by default) makes the price forecast fall back to Strømligning when Energi Data Service has no day-ahead data — using Strømligning's spot component (not its all-in total), so the price chart and the optimiser keep working through an EDS gap instead of going blank. Off by default, so single-source setups are unaffected; only meaningful when the buy-price mode is Strømligning. This addresses the *root cause* of the recurring EDS outages, where the earlier fixes (data-sanity guards, fast retry, degraded-data alert) defend against the symptoms.

---

## [0.59.19] — 2026-06-24

### Added

- **Price-data health is now visible.** A new binary sensor (*Price data degraded*) turns on when the price feed is unusable — too few price slots, or the last refresh produced no rates — with the slot count and last-good-fetch time as attributes. When notifications are enabled it also sends an alert. So a silent feed failure becomes visible instead of quietly affecting trades; the system safely runs self-consumption meanwhile.

### Fixed

- **The battery is no longer sold on degenerate/thin price data.** The data-sanity guard added in 0.59.15 for grid-charging now also gates exporting: the battery is only sold when the price set is real (enough slots and a genuine cheap-vs-expensive range), so a failed price feed can't trigger a spurious sell on a meaningless "peak".

---

## [0.59.18] — 2026-06-24

### Fixed

- **The "Minimum SoC (export)" slider is now a hard floor that the dynamic discharge floor can never sell below.** Previously, when the dynamic discharge floor was enabled it *replaced* the slider value and could sell the battery all the way down to the hardware minimum — if it forecast a cheap overnight rebuy. When that forecast was wrong (or the price feed was thin), it drained the battery overnight and then had to grid-charge back at an expensive price. The dynamic reserve now only ever *raises* the floor above the slider (to reserve more for the night when needed); it never sells below the SoC you set. Set the slider to the lowest SoC you're comfortable selling down to.

---

## [0.59.17] — 2026-06-23

### Added

- The solar-forecast card now shows a **"today total"** row — today's actual production so far plus the forecast for the rest of the day. A quick forecast-vs-actual check alongside the existing rest-of-today and tomorrow figures. Dashboard-only; uses the inverter's PV-generation total.

---

## [0.59.16] — 2026-06-22

### Fixed

- **A price-feed gap now self-heals in minutes instead of blanking for up to an hour.** The price refresh runs hourly, and the timer was reset even when a fetch came back empty — so if Energi Data Service had no records and the cache had drained, prices stayed blank until the next hourly retry. Now, when a refresh produces no usable rates, the integration retries every few minutes (5 min) until it succeeds, then returns to the hourly cadence. This is source-agnostic — it simply retries whatever price source you have configured sooner, so single-source setups are unaffected.

---

## [0.59.15] — 2026-06-22

### Fixed

- **Grid-charging no longer fires on degenerate price data.** When the price feed fails or returns garbled/thin data (e.g. Energi Data Service hiccups), the forecast can collapse to a single price slot. The reactive "is now a cheap hour?" fallback then breaks down — a lone price is its own 25th-percentile — and the battery could grid-charge at whatever (possibly expensive) price happened to be loaded, even with a full battery and no real arbitrage opportunity. Grid-charging now requires a minimum number of genuine price slots **and** a real cheap-vs-expensive price range before any reactive charge; otherwise it runs self-consumption only. The same guard protects the "negative price → always charge" override (a failed feed left the buy price at a degenerate 0.0, which looked like a free hour).

---

## [0.59.14] — 2026-06-22

### Documentation

- Added an **EV charging settings** section to the configuration reference documenting every EV/charger GUI setting: charging mode and default-on-connect, min/max charge rate, battery-first threshold, control interval, and the FoxESS Modbus tuning controls (three-phase switch threshold, charging current step, phase-switch interval, override ramp step), plus charger backend, host, and the embedded OCPP server. Brought the README release highlights current through v0.59.13.

---

## [0.59.13] — 2026-06-21

### Added

- **The battery-full override now escalates to three-phase.** When the override harvests curtailed PV (battery full + export blocked), it previously ran single-phase, capping the car at ~3.7 kW even when the inverter could produce far more (measured 7.2 kW). It now drives three-phase to reach that curtailed solar, and falls back to single-phase if the sun can't sustain the 4.14 kW three-phase floor.
- **Two new dashboard settings** (FoxESS Modbus backend): *Phase-switch interval (min)* — minutes between phase switches; and *Override ramp step (s)* — how fast the override ramps the car up to the PV ceiling. Both take effect on the next control cycle.

### Changed

- **Phase switching can now be sub-5-minute.** The FoxESS L11PMC was verified to accept a 1-minute suspend interval on its Modbus register (the documented 5-minute "minimum" is not hardware-enforced), so the default phase-switch interval is now 1 minute and the override's three-phase escalate/fall-back is far more responsive.
- The override ramp step interval default is faster (30 s → 12 s) and is now adjustable.

---

## [0.59.11] — 2026-06-21

### Changed

- **Price matrix now shows two decimals and negative prices.** The buy/sell price-matrix cards display prices to two decimals (`0.00`) instead of one, so small values read correctly (e.g. `-0.04` instead of `-0.0`). The sell price in the price-chart and matrix data is no longer clamped at zero, so genuinely negative prices are shown — making pay-to-export hours, and the hours where importing (e.g. charging the car) actually earns money, visible. (The buy price was already unclamped; this surfaces the sell side and the finer precision.)

---

## [0.59.10] — 2026-06-21

### Fixed

- **Battery-full / export-blocked curtailment deadlock on the FoxESS Modbus backend.** When export was blocked by the price floor (a low or negative export price), the house battery was full, and the sun was strong, the inverter throttled PV down to the house load — so the surplus signal read ~0, the car never started, and the PV stayed curtailed. The battery-full override that breaks this deadlock existed only in the OCPP controller; it was never reached on the Modbus path (which returns earlier). It is now ported to the Modbus controller: when those conditions hold in solar mode, the car's draw is actively ramped up while watching grid import and battery discharge, so it harvests the otherwise-wasted PV without pulling from the grid or the battery. Once the inverter lifts its output and real surplus appears, normal surplus tracking takes over. A grid-drain guard trips a cool-down if the inverter can't cover even the minimum draw from PV.
- **Battery not locked in full-power ("hurtig") mode on the FoxESS Modbus backend.** The house battery could discharge to help feed the car in full-power mode. The battery-lock that prevents this also lived only in the OCPP controller. It is now applied on the Modbus path too: while the car is actually drawing in full-power mode, house-battery discharge is locked (`max_discharge_current` → 0), so the car is fed from solar and grid only; the lock releases when the draw stops or the mode changes.

---

## [0.59.9] — 2026-06-18

### Added

- **Charging current step is now selectable from the dashboard** (FoxESS Modbus backend). The charger's current register has 0.1 A resolution, but the controller previously quantised the per-phase target to whole amps. A new select offers 1.0 A (default, unchanged behaviour), 0.5 A, and 0.1 A. Finer steps track the solar surplus more closely — up to ~115 W (single-phase) / ~345 W (three-phase) less spilled to the grid or drawn from the battery per step. Takes effect on the next control cycle without a restart; greyed out on the OCPP backend. Note: the realised benefit depends on whether the EV's onboard charger follows sub-amp setpoints — some round to whole amps regardless.

---

## [0.59.8] — 2026-06-18

### Added

- **Three-phase switch threshold is now adjustable from the dashboard** (FoxESS Modbus backend). A new number entity sets the rolling-average solar surplus at which the charger switches the car to three-phase (default 5.0 kW). Higher = commit to three-phase only on strong, steady sun (fewer phase switches); lower = engage three-phase more eagerly at modest surplus. The slider floor (4.3 kW) keeps it above the downshift threshold so the hysteresis band cannot invert, and it takes effect on the next control cycle without a restart. Greyed out on the OCPP backend, where it has no effect.

---

## [0.59.7] — 2026-06-18

### Changed

- Point the manifest `documentation` and `issue_tracker` links at the current repository name (`Planckus/solar_ai`) instead of the former `ha-battery-arbitrage` name. The old links only worked through GitHub's rename redirect.

---

## [0.59.6] — 2026-06-18

### Fixed — Modbus solar charging on partly cloudy days

- **Stuck stopped on three-phase.** On a partly cloudy day the available surplus oscillates across the phase threshold every few seconds. The phase decision now uses a **rolling average** of the surplus rather than an instantaneous reading, so once a brief sun peak pushes the charger to three-phase it no longer gets stranded there below the 4.14 kW three-phase floor — sitting **stopped** — for the rest of the cloudy spell. The averaging window is itself the dwell: it rides out brief clouds and brief peaks, and no single sample can flip the decision.
- **Eager upshift.** Three-phase is now engaged only when the average surplus clears the 4.14 kW floor with margin (≥ 5.0 kW), so a brief peak no longer commits to three-phase and then gets stranded below the floor.
- **Hold instead of stop on brief dips.** While on three-phase, a momentary dip below the 4.14 kW floor now holds at the three-phase minimum (a small, temporary battery top-up) rather than stopping the car — so a passing cloud doesn't interrupt a genuinely sunny session. This is bounded: a sustained dip drops the average below the downshift line and the charger falls back to single-phase, which charges from solar only.
- **Spurious "start" churn.** The L11PMC occasionally reports "finished" for a moment mid-charge; the controller treated that as "needs starting" and fired a start command, which the charger rejected (Modbus exception 3) — harmless, but it caused a brief 0 kW blip and log spam. The start command is now sent only when the charger is genuinely **not drawing current**, and a declined start is logged at debug instead of as a failure.
- Net effect: sunny → fast three-phase; cloudy/choppy → continuous single-phase charging instead of repeated stalls; smooth transitions between them.

---

## [0.59.4] — 2026-06-17

### Added — prices survive restarts and failed fetches

- The day-ahead spot prices, the DSO tariff schedule, and the Strømligning retailer prices are now **persisted to storage** and restored on startup, and a failed/garbled/rate-limited fetch **falls back to the last known prices** (using only still-current/future slots) instead of blanking the plan. Previously these caches were in-memory only: a restart wiped them, and if the next fetch failed (e.g. Energi Data Service returning truncated data, or the DSO tariff endpoint rate-limiting after repeated restarts) the plan showed "No price data" until a fetch finally succeeded.
- Because the tariff and Strømligning caches now persist, a restart no longer re-hits those APIs while the cache is still fresh — which also avoids the rate-limiting that repeated restarts could trigger.

---

## [0.59.3] — 2026-06-17

### Fixed — "Plan for today" showed tomorrow's export on today's timeline

- The plan card drew its charge/export markers from bare hour-of-day numbers with no date, so an export the optimiser scheduled for *tomorrow* 20:00 appeared on *today's* 0–23 grid — looking like it would sell tonight. The plan sensor now also exposes the charge/export hours split by day (`charge_hours_today`/`_tomorrow`, `export_hours_today`/`_tomorrow`), and the card shows the date-correct summary at the top, draws the grid for **today only** (labelled as such), and lists tomorrow's actions on their own line. No behaviour change — display only.

---

## [0.59.2] — 2026-06-17

### Changed — faster solar tracking on the Modbus backend

- Removed the 2 A-per-cycle current ramp on the Modbus charger path. The control target is already the median-smoothed true solar surplus, so the current now goes straight to it instead of crawling up 2 A at a time. The slow ramp lagged behind rising PV and exported the difference while it climbed; the charger and car ramp their own draw smoothly regardless, and the export-aware signal corrects any momentary overshoot on the next cycle.

---

## [0.59.1] — 2026-06-17

### Fixed — no false stops during Modbus phase switches

- Added a median-of-3 spike filter to the available-surplus signal. During a single/three-phase switch or a fast ramp, the grid-export, car-draw and battery sensors can disagree for a single tick (one read briefly shows near-zero while the car is actually pulling kW). That spike could trigger a false stop and a re-arm cycle, leaving the car flapping between charging and idle (and exporting) for a few minutes before settling. The filter rejects a single bad reading without lagging genuine changes, so single↔three-phase transitions are smooth.

---

## [0.59.0] — 2026-06-17

### Fixed — Modbus solar charging no longer dumps surplus to the grid

- **Export-aware surplus.** The Modbus EV controller now measures available solar from actual grid flow (`car draw + grid export − grid import − battery discharge`) instead of `solar − house-load`. Subtracting battery discharge keeps the car from counting battery-sourced power as solar (which would make it over-commit to three-phase and drain the battery). The old estimate oscillated — the house-load meter includes the car, so as the car ramped the figure chased itself across the phase thresholds, and the car could end up **stopped while several kW were exported to the grid**. The new signal is stable (it's conserved as the car ramps) and credits exported power, so a full battery exporting to grid now feeds the car instead.
- **Car priority above the battery-priority SoC.** When the house battery is at/above the EV battery-priority SoC, the power that would otherwise top off the battery now counts as available to the car — so above that threshold the car genuinely takes the surplus (previously it could sit single-phase while the battery kept absorbing solar at 99%). Below the threshold the battery still has priority.
- **Smoother phase switching.** The single/three-phase decision runs on the stable signal, so it tracks real sun changes instead of measurement noise; the three-phase upshift threshold was lowered to 4.3 kW (just above the 4.14 kW three-phase floor) to reduce the export dead-band. Upshifting to three-phase now requires the surplus to stay high for a few minutes (so a brief sun peak doesn't strand the car in three-phase below its 4.14 kW floor), and if it does end up stranded there it stops cleanly rather than holding at 4.14 kW and draining the battery.
- **Graceful tracking instead of hard stops.** Because the surplus signal now equals the true solar surplus by energy balance, the car ramps down to match a dip in the sun rather than being hard-stopped the moment the battery briefly covers it — which previously caused stop/export/restart cycling.

These changes affect the FoxESS Modbus backend only; the OCPP path is unchanged.

---

## [0.58.0] — 2026-06-17

### Added — EV control interval on the dashboard

- The **EV control-loop interval** (how often the controller re-evaluates and writes the charger setpoint, 5–60 s) is now an editable number on the Advanced setup page, applied live without a reload. Previously it was only in the Configure dialog.
- On the Modbus backend this interval is the effective setpoint write/heartbeat cadence. It is re-asserted every tick and stays well under the charger's ~180 s setpoint-expiry window, so any value in range is safe; lower is more responsive, higher means fewer Modbus writes.

### Removed

- Dropped an unused `EV_MODBUS_HEARTBEAT_SECONDS` constant that was never wired up; the control-loop interval is the single source of the write cadence.

---

## [0.57.0] — 2026-06-16

### Added — FoxESS Modbus charger backend (single- and three-phase solar following)

- **New EV charger backend.** The EV controller can now drive a FoxESS L11PMC charger directly over Modbus TCP instead of OCPP. Select it under Configure → OCPP / EV settings ("Charger backend" → FoxESS Modbus TCP) and enter the charger's host, port (default 502), and unit id (default 1). OCPP remains the default; existing installs are unchanged.
- **Single- and three-phase charging.** The Modbus backend charges single-phase from ~1.4 kW (6 A) to 3.7 kW (16 A) — following small solar surpluses the three-phase OCPP path could not (its floor is 4.14 kW) — and switches up to three-phase (up to 11 kW) when the surplus is large enough. The power cap selects the phase count; the current modulates the rate within it.
- **Automatic phase switching with hysteresis.** Switches up to three-phase when the available surplus is sustained above 4.5 kW and back down below 4.0 kW, gated by the charger's suspend interval (held at its 5-minute minimum) so it never flaps or pauses the session. Full mode always uses three-phase. The min/max charge-rate dropdowns bound the current within whichever phase is active.
- **Setpoint heartbeat.** The charger's current and power limits expire about 180 seconds after the last command, after which it reverts to full three-phase. The controller re-asserts the setpoint every cycle so this never happens during a managed session.
- **Battery-drain guard.** In solar-only mode, if the house battery starts discharging to cover the car, charging stops — the same protection added for the OCPP path in 0.54.0.
- **Embedded OCPP server toggle on the dashboard.** The Advanced setup page now has a switch to enable/disable the embedded OCPP server (previously only in the Configure dialog). The server stays available regardless of the EV charger backend, since it is the path for OCPP chargers of any brand; toggling it reloads the integration.

### Notes

- **Single-phase charging is only available on the Modbus backend.** The OCPP path is three-phase only and cannot go below its 4.14 kW minimum (6 A × 3 phases) — the charger does not expose phase switching over OCPP. To follow small solar surpluses single-phase (down to ~1.4 kW), use the FoxESS Modbus backend.
- OCPP and Modbus are mutually exclusive at the charger; the mode is set in the FoxESS app. Selecting the Modbus backend requires the charger to be in Modbus TCP mode.
- The Modbus backend currently targets the FoxESS L11PMC. The embedded OCPP server remains the path for OCPP 1.6 chargers of any brand and stays available regardless of this setting.

---

## [0.56.0] — 2026-06-16

### Added — more setup options in the dashboard

- **Data-source and pricing selects.** Live data source, solar forecast source, buy-price mode, price area, and electricity product/provider are now dashboard selects (previously config-only), applied on the next control cycle without a reload.
- **Advanced setup page.** A new "Advanced setup" dashboard page groups the data-source and pricing selects, a deep link to the integration's Configure dialog, and read-only diagnostics (learned battery capacity, auto-detected efficiency, learned charge rate, forecast accuracy, effective discharge floor).

---

## [0.55.3] — 2026-06-16

### Fixed / Changed — home-page navigation

- **Fixed:** in v0.55.2 the new home-page solar-forecast section was placed *below* the page-navigation links, pushing them off the bottom. The forecast now sits above the nav links, so the EV / Prices / History / Settings / Logs links are back at the bottom where they were.
- **Changed:** the home-page navigation links are larger (taller chips, bigger text and icons) and colour-coded per page (EV blue, Prices amber, History purple, Settings cyan, Logs green) for visibility. Dashboard-only.

---

## [0.55.2] — 2026-06-14

### Changed — solar forecast on the home page

- The solar-forecast section (today/tomorrow expected production, the live forecast-correction card, and the 48-hour forecast chart) now also appears on the **home** dashboard view, not just the EV page. Dashboard-only; same cards and sensors.

---

## [0.55.1] — 2026-06-14

### Security — hardening of the embedded OCPP server and HTTP fetches

A security review flagged the embedded OCPP server as the integration's main attack surface: it's an unauthenticated plaintext listener on the LAN (OCPP 1.6 has no built-in auth). This release adds defence-in-depth; none of it is internet-exposed by default.

- **OCPP connection cap.** The server now tracks at most a fixed number of distinct charge points (5). Reconnects from a known charge-point ID are always allowed; only a flood of new IDs is refused, so a connection flood can't grow memory without bound. A normal install has one charger and is unaffected.
- **HTTP response size limits.** The price/EVCC/forecast fetches now refuse response bodies over 8 MB, so a hostile or runaway endpoint can't exhaust memory. Real payloads are far smaller; timeouts were already in place.
- **Documentation.** The README now states plainly that port 9000 is a plaintext, unauthenticated OCPP listener and must be kept on a trusted LAN (never port-forwarded).

Not changed here (tracked for later): a charge-point-ID allowlist and optional OCPP Basic-Auth, which would close LAN impersonation as well.

---

## [0.55.0] — 2026-06-14

### Added — friendlier onboarding

- **Quick setup.** When the FoxESS Modbus entities are all auto-detected, the wizard now collapses the ~6 entity-picker screens into a single confirm-and-go form that only asks for what can't be detected (battery capacity, grid company, currency). A "Customise advanced settings" toggle drops to the full per-entity wizard, which is unchanged. If detection is incomplete, the full wizard is used automatically.
- **Prerequisite pre-flight.** If the FoxESS Modbus integration isn't installed (or has no entities yet), setup now aborts immediately with a clear explanation and what to install first — instead of dropping the user into blank entity pickers.
- **Post-setup health summary.** A one-time notification after setup reports whether the key inputs (battery SoC, solar power, spot price) are actually reading, and reminds the user it starts in monitoring mode. It is wrapped so it can never block setup.
- **Forecast.Solar default.** When no Solcast or Forecast.Solar entity is detected, the solar-source step now defaults to Forecast.Solar (built into Home Assistant, no account) rather than an unconfigured source.

### Fixed

- `evcc_url` was read without a default on every update cycle, which would raise `KeyError` on a fresh FoxESS-only install (existing installs were unaffected because the key was already present). It now falls back to the default URL, which FoxESS/hybrid modes never call.

---

## [0.54.0] — 2026-06-13

### Fixed — solar-only EV charging drained the house battery on weak-sun evenings

In PV (solar-only) mode the EV could keep charging at the charger's 4.14 kW hardware minimum (6 A, 3-phase — it cannot go lower) while solar surplus was well below that, with the **house battery silently covering the shortfall**. Observed live: solar surplus ~1.2 kW, EV drawing 4.1 kW, battery discharging ~3.2 kW into the car, grid import ~0.

Root cause: the battery-full override (which harvests *curtailed* PV into the EV when the battery is full and export is price-blocked) judged "is there spare PV?" using **grid import only**. When the house battery covers the EV draw, grid import stays near zero, so the override never backed off — it kept the car at the minimum and drained the battery until it fell below the near-full threshold and the override released on its own.

- The override now also reads **house-battery discharge**. If the battery is discharging above a small threshold to cover the EV, the override's premise (curtailed PV to harvest) is false, so it **yields immediately** and PV mode's normal "surplus below minimum → stop" takes over.
- The override ramp backs off on battery discharge as well as grid import, so it can't climb while the battery is covering the draw.

Net effect: solar-only mode no longer pulls from the house battery. On a weak or intermittent-sun evening the EV stops instead of quietly emptying the battery.

### Added

- The **Auto-Full on negative price** switch (`switch.solar_ai_auto_fuld_ved_negativ_pris`) is now on the dashboard Settings page (Main switches), so it can be toggled from the GUI. The feature itself (auto-promote a connected EV to Full while the all-in price is ≤ 0, then revert) is unchanged.

---

## [0.53.0] — 2026-06-13

### Fixed — discharge floor dissolved by token grid-charges, draining the battery overnight

A week of live data showed the dynamic discharge floor still letting the battery drain to ~11 % overnight (in one case a full battery was exported 99 %→43 % in the evening, then Self-Use ran it down to 11 % before dawn). Root cause: the floor sized the overnight reserve as "house load until the next refill", but **treated *any* planned grid-charge as a full refill that ends the bridge — regardless of how much it actually charges.** A token charge (one case ran 10 minutes) collapsed the whole reserve, dropped the floor to the bare minimum, and let the evening export sell the SoC the house needed for the night.

- **Only solar covering the house now ends the dark bridge.** A planned grid-charge no longer counts as a refill.
- **A planned charge is credited for the energy it actually returns** (sustained charge rate × planned hours within the bridge), netted off the reserve. A short charge offsets almost nothing — so the floor stays high enough to protect the night — while a genuine multi-hour cheap charge offsets a lot, correctly allowing more to be exported. This matches the intended rule: never sell below what the house needs overnight, unless a cheap top-up will genuinely carry it through.
- **New continuously-learned sustained charge rate.** The charge credit uses the *mean* of observed force-charge power per temperature bucket — not the p90 *peak* rate (which is right for "can I refill in time?" but over-credits here, since a charge ramps, tapers and is throttled and never holds the peak across a slot). It learns from the samples already collected and rolls with them, so it tracks temperature and seasonal changes.
- The reserve stays driven entirely by learning inputs — rolling solar forecast, learned weekday/weekend house-load profile, learned capacity, learned efficiency, learned sustained charge rate, and the self-correcting safety margin — with no fixed rate assumptions or discount factors, so it adapts to solar production across days and seasons.
- The learned safety margin is reset once on upgrade — it had ramped to ~2 while compensating for the old broken bridge, which no longer applies; it re-tunes from the default against the corrected floor.

> The floor governs export only, by design: the reserve is there for the house to *use* overnight, not to be *sold*. A correct floor lets the battery glide down to roughly the comfort level right as the sun returns, instead of being emptied early.

---

## [0.52.0] — 2026-06-06

### Fixed — dynamic discharge floor under-reserved overnight, letting the battery drain

- The self-learning discharge floor reserves enough SoC to bridge the house through the dark hours until the battery's next refill. It was counting **cheap overnight grid-price windows** as "refills", so the reserve only had to last until the first cheap window (often ~4 h into an ~8–10 h night) instead of until power actually returned. Result: on nights without a planned grid-charge, evening arbitrage export emptied the battery down to the (too-low) floor and Self-Use then drained it close to empty before dawn.
- A refill is now only counted when energy genuinely arrives: **solar covering the house load**, or a **grid-charge the optimiser has actually planned** for that slot. A cheap price alone no longer shortens the bridge. The reserve therefore spans the whole dark stretch to the next real refill.
- Added a **dawn margin** (`DYNAMIC_FLOOR_SOLAR_ONSET_FACTOR` 1.0 → 1.3): solar must cover 1.3× the house load before a slot counts as the morning refill, so the thin shoulder around sunrise doesn't end the bridge prematurely.
- The reserve **margin learner** is now proportional: it raises the margin in proportion to how far below the comfort SoC the battery actually fell (`DYNAMIC_FLOOR_MARGIN_UP_PER_PCT` per % of undershoot) and only relaxes it after a comfortable surplus (`DYNAMIC_FLOOR_RELAX_HEADROOM` 15 %). The margin ceiling was raised (`DYNAMIC_FLOOR_MARGIN_MAX` 1.60 → 2.50) so a persistent shortfall can be fully corrected.
- The previously-learned margin is reset once on upgrade (the floor's bridge semantics changed, so the old value no longer applies); the learner re-tunes from the default.

> The floor still governs **export** only. Self-Use discharge below the floor is unchanged in this release; a hard inverter Min-SoC backstop is tracked as a follow-up.

---

## [0.51.2] — 2026-06-04

### Fixed — dashboard pages rendering full-width after a restart

- The remaining dashboard pages (Home, Prices, History, Settings, Logs) capped their width with a card-mod `:host` style on a bare `vertical-stack`. That style intermittently failed to apply after a Home Assistant restart, leaving the page stretched edge-to-edge. All pages now wrap their content in a `custom:mod-card` — the same fix the EV page got in v0.50.1 — which applies the ~1000 px width cap deterministically and survives reboots. Dashboard-only.

---

## [0.51.1] — 2026-06-04

### Fixed — auto-created dashboard not manageable until restart

- A dashboard created by v0.51.0 (wizard opt-in or the `create_dashboard` service) worked immediately but wasn't tracked by Home Assistant's *live* dashboards collection until the next restart — so it couldn't be edited or removed from Settings → Dashboards, and a manual dashboard reorganisation could drop it. Root cause: HA doesn't expose the live dashboards collection to integrations (it's a local object in lovelace's setup), so an integration can't register the dashboard with it in-process.
- Fix: on a newly-created dashboard the integration now raises a **persistent notification** explaining that the dashboard is ready to use but a one-time Home Assistant restart finalises it (after which it appears under Settings → Dashboards and behaves normally). The README and the `create_dashboard` service description document this. The dashboard itself is unchanged — usable straight away, and fully managed after the restart.

---

## [0.51.0] — 2026-06-03

### Added — automatic dashboard setup

- The dashboard YAML now ships **inside** the integration (`custom_components/battery_arbitrage/dashboards/`), so it is included in a HACS install. The setup wizard's Dashboard step has a **"Create the Solar AI dashboard for me"** option (on by default) that registers the dashboard automatically at `/solar-ai`, in your Home Assistant language — no manual raw-config paste. It is created once and never re-creates a dashboard you later delete.
- New `battery_arbitrage.create_dashboard` service for existing installs (and for refreshing after an update): `force: true` overwrites an existing Solar AI dashboard with the bundled layout.
- The custom Lovelace cards (Mushroom, ApexCharts, Power Flow Card Plus, card-mod, button-card) still need a one-time HACS Frontend install — HACS does not chain-install frontend plugins from an integration, and bundling third-party cards would be improper. To make that obvious, the integration now raises a **Repairs** issue listing exactly which of those cards are missing (with links), instead of leaving cryptic "Custom element doesn't exist" errors on the dashboard. The issue clears automatically once they're installed. (Only shown for installs using the bundled dashboard.)
- A **sell-price matrix** card on the Prices page, directly below the buy-price matrix: the hourly export (sell) price for today and tomorrow, from the same `price_forecast` sensor. Colour-coding is inverted versus the buy matrix — green = a high (good) sell price, red = low — so green always means "good for you".

### Changed

- Canonical dashboards moved from the repo-root `dashboard/` folder to `custom_components/battery_arbitrage/dashboards/`. `deploy.py` and the README import paths updated accordingly.

---

## [0.50.1] — 2026-06-03

### Fixed — EV page rendering full-width

- After v0.50.0 added the 28 weekday toggles, the EV / OCPP page rendered edge-to-edge instead of the centred ~1000 px width used by the other pages. The page wraps its content in a single `vertical-stack` whose width is capped by a card-mod `:host` style; the larger view tripped card-mod's timing so the style stopped applying. The EV view now wraps its content in a `custom:mod-card`, which applies the same max-width deterministically. Dashboard-only — no integration or restart needed.

### Docs

- README install instructions moved to the top and clarified: electricity prices are fetched automatically from Energi Data Service by choosing a country, price area (DK1/DK2) and grid company (DSO) — no separate price integration required. Added v0.50.0/v0.50.1 release notes.

---

## [0.50.0] — 2026-06-02

### Added — per-schedule weekday selection in the GUI

- Each EV charge schedule (1–4) now has **seven weekday on/off toggles** (Mon–Sun), so you can pick exactly which days a plan runs — e.g. charge 02:00–05:00 on Monday, Tuesday and Friday only — entirely from the dashboard. Backed by the schedule slot's existing `days` list and a new `set_schedule_slot_day()` coordinator method; the resolver already honours per-day activation (including windows that wrap past midnight). New slots still default to Mon–Fri. The toggles are grouped under each Skema / Schedule card on the EV page.

---

## [0.49.1] — 2026-06-02

### Fixed — feed-in tariff dropping to 0

- The grid feed-in tariff (DSO indfødning C + Energinet production tariff, deducted from the export price) could fall to **0 DKK/kWh** after a restart or whenever Energi Data Service rate-limited the tariff fetch (HTTP 429). The daily refresh fires several D03 queries near-simultaneously; when the consumption-tariff queries succeeded but the feed-in queries were 429'd, `fetch_feed_in_tariff` returned `0.0` and the old commit guard (which only checked the consumption schedules) overwrote the previously-good feed-in value with zero, locking it for up to an hour. The values were also not persisted, so every restart started at 0 until the next successful fetch.
- Three changes:
  - `fetch_feed_in_tariff` now returns `None` (not `0.0`) when a lookup fails or finds no valid record; the coordinator commits the new value only when it is a real number, otherwise keeping the last good cached value.
  - The feed-in tariff is now persisted to storage and restored on startup, so the export price is correct immediately after a restart.
  - The daily tariff refresh now issues its Energi Data Service queries sequentially instead of firing all six at once, which was reliably tripping the rate limit; `DatahubPricelist` requests also retry HTTP 429 and transient errors with a short, jittered backoff.

---

## [0.49.0] — 2026-06-02

### Changed — clearer "no-trade day" wording

- When the optimiser runs and finds nothing worth doing (prices too flat to clear the spread, battery already covered by solar), the daily plan now reads **"No trades today — prices too flat to arbitrage (running on self-use)"** / **"Ingen handler i dag — priserne er for flade til arbitrage (kører på selvforbrug)"** instead of a bare "Charge: none · Export: none", which looked like an error or a failed calculation. Display only — no change to optimiser logic.

### Added — disk-space alarm

- **`sensor.solar_ai_disk_free`** (diagnostic) — free space (GB) on the partition Home Assistant runs on, with `pct_free`, total/used, the probe path, and the alarm threshold as attributes. This watches the actual disk that fills up on a Pi/SD-card install (where the recorder DB and `.storage` live).
- **`binary_sensor.solar_ai_disk_low`** (device class `problem`) — turns on when free space drops below the configured threshold. Use it in your own automations.
- **Configurable threshold** — a number entity in the settings panel sets the alarm at a chosen **% free** (default 10%, range 1–50).
- **Mobile push** — fires once when free space first crosses below the threshold, with a recovery hysteresis so a borderline reading doesn't repeat. Gated by a new `notify_disk_low` switch (default on) and the master notifications toggle + targets.

---

## [0.48.1] — 2026-06-02

### Added — buy-price forecast + price matrix

- New `price_forecast` sensor exposing an **hourly, timestamped buy/sell price forecast over the full horizon** (today + tomorrow once the day-ahead prices publish ~13:00), as a `slots` attribute of `{iso, buy, sell}`. The existing 24h price-chart sensor only covered today and carried no dates; this one is date-aware and spans the whole horizon. A **price matrix** card on the Prices page lays the upcoming buy prices out as a two-row grid (today / tomorrow × hour), colour-coded green = cheap → red = pricey, with 1-decimal prices, pinned row labels and horizontal scroll for mobile.

---

## [0.48.0] — 2026-06-01

### Added — grid import cost + net grid balance

- **Import cost tracking.** A new `import_cost` sensor (DKK, `total_increasing` + `monetary`) accumulates the cost of **all** grid import — house load *and* battery grid-charging — as `import_kWh × full buy price` each tick, with today / 7d / 30d / month / year attributes and a daily series.
- **Net grid balance.** A new `net_grid_balance` sensor shows **export income − import cost** (true net cash flow with the grid; can be negative if you're a net buyer), with the same period rollups and a daily net series. The existing `export_income` figure remains **gross export revenue** — `net_grid_balance` is the figure that nets the import against it.
- The Prices/Priser dashboard page gains a net-balance card beside the export-income card.

---

## [0.47.7] — 2026-06-01

### Fixed — cold all-IDLE plan cached for ~15 min after a restart

- After a restart the optimiser ran on the first tick before the price cache and live SoC had loaded, producing a degenerate all-IDLE plan. Because that plan is non-empty it was cached until the next scheduled re-solve (`PLAN_REFRESH_SECONDS`, 15 min), so no charge/export executed for that whole window. The optimiser now only solves when its inputs are ready (`grid_slot_data` populated and `battery_soc > 0`); until then the plan stays empty and the reactive fallback covers the gap, then the first *real* plan is cached. This stops a restart from silently disabling trading for up to 15 minutes.

---

## [0.47.6] — 2026-06-01

### Fixed — battery arbitrage export now actually discharges to the grid

- **Export used the wrong work mode.** `MODE_EXPORTING` set FoxESS **"Feed-in First"**, which only re-routes *solar* surplus to the grid — it does **not** discharge the battery at night. So even when the optimiser decided to export (and switched the mode), no battery power flowed to the grid. It now uses **"Force Discharge"** and sets the discharge power, so the battery is actually pushed to the grid.
- **Power setpoints wrote the wrong unit.** `_set_charge_power` and `_set_discharge_power` did `int(kw * 1000)`, writing **watts** into the FoxESS force-charge/-discharge number entities, which are in **kW** (range 0–10). The out-of-range write silently failed, leaving the power at its default maximum (10 kW) — so grid-charging ran at full power **ignoring the grid-headroom cap** (an overcurrent risk) and any export cap was never applied. Both now write kW, clamped to the entity's range. Export with no cap defaults to the entity's max (full rate).

---

## [0.47.5] — 2026-06-01

### Fixed — optimiser never executed charge/export under receding-horizon (regression)

- **The planned charge/export action was rarely executed.** The plan was built from `_forecast_slots(..., now, ...)`, which kept only slots with `start >= now` — dropping the **in-progress** 15-minute slot. The decision logic matches the *current* (hour, minute-bucket) to a plan slot, so once the plan was (re)built mid-slot the current interval had no slot to act on and fell through to IDLE. With the v0.47.0 receding-horizon replan (every 15 min, almost always mid-slot) this happened nearly every cycle, so the battery sat in Self Use and missed export/charge windows — e.g. it failed to sell into a 3+ DKK/kWh evening price spike despite a full battery. `_forecast_slots` now includes the in-progress slot (kept if its end is after `now`), so plan slot 0 covers "now" and the match — and execution — work. Pre-0.47.0 (a once-daily plan built in the morning) included every slot, which is why this only surfaced after receding-horizon shipped.

### Fixed — house-load 24 h projection over-extrapolated short-term spikes

- `predicted_house_load_24h` was `max(load_2h × 1.1, load_28d × 0.5) × 24` — it multiplied the trailing **2-hour** average across the whole day, so a brief evening peak projected to roughly twice the real daily consumption. It now projects from the learned **weekday/weekend hourly profile** (correct daily shape) with a bounded recent-activity scaler (0.8–1.4×), so genuine busy days still register but a transient spike can't run away. This value feeds the reactive `truly_exportable` and `solar_will_fill` guards; the old over-projection made them needlessly conservative (reserving phantom house load against exportable energy and mis-judging whether solar would refill).

---

## [0.47.4] — 2026-06-01

### Documentation

- The README Settings reference now lists each control in **both English and Danish** (the GUI shows Danish labels on a Danish Home Assistant and English elsewhere), so users on either language can map the docs to what they see.

---

## [0.47.3] — 2026-06-01

### Documentation

- Added a complete **Settings reference** to the README, grouped to match the Settings (Indstillinger) dashboard page: master controls, battery limits, price parameters, optimizer, EV charge controller, temperature-banded charge rates, and notifications. Each setting lists its range, default, and a plain-English description. Corrected a stale value (the minimum-arbitrage-spread default is 0.30 DKK/kWh, not 1.00).

---

## [0.47.2] — 2026-06-01

### Changed

- **`Today's plan` sensor is now date-aware and bilingual.** It previously listed bare hour numbers (`Charge: 10h, 11h`), which made tomorrow's hours indistinguishable from today's. It now groups by day and tags them — e.g. `Køb: i dag 23h  ·  Salg: i morgen 10h, 11h, 14h` — using the resolved HA language.
- **Prediction-scorecard warm-up lengthened** from 15 → 30 minutes (`PREDICTION_WARMUP_SECONDS`), so the rolling SoC-MAE isn't inflated by the optimiser plan still settling shortly after a restart.

### Notes

- Verified the full buy/sell/charge pipeline runs at **native 15-minute price resolution**: EDS DayAheadPrices is fetched at 15-min (limit=192 = 4×48 h), every quarter-hour becomes a rate with no hourly aggregation, and the DP solves per-15-min slot with decisions matched on 15-min buckets. The hourly elements (DSO tariff, house-load and EV models) are hourly by nature. The `15-min price resolution` switch only affects the price *chart* density, not the calculations. Corrected a stale docstring that claimed the optimizer averages slots to hourly.

---

## [0.47.1] — 2026-06-01

### Fixed — dynamic discharge floor reserved for "now" instead of the night

- The dynamic discharge floor computed the reserve as the house load from *now* until the next refill. During the day (and before sunset in summer) the next refill is essentially now, so the reserve collapsed to ~0 and the floor clamped to the 20 % minimum — *below* a typical static floor, which would let the pre-sunset export over-deplete the battery before the night began (the opposite of the feature's intent). The floor is now computed for the **next dark bridge** — the upcoming stretch where neither solar covers the house nor a cheap grid window exists — from its start (e.g. tonight's sunset) through to its refill (sunrise / cheap window). So the reserve reflects the real overnight need regardless of the current time of day. The reserve is also added **on top of the hardware minimum SoC** (`DYNAMIC_FLOOR_MIN_SOC`, 20 %), since the battery only delivers down to that floor — so the export floor is `hardware_floor + bridge_reserve`, leaving the full bridge energy actually usable overnight. Also includes the dashboard control (switch + `effective_floor` sensor) added under Indstillinger → Batteri-grænser.

---

## [0.47.0] — 2026-06-01

### Changed — receding-horizon planning (A)

- **The DP plan now re-solves every 15 minutes** (plus on restart and the daily tariff refresh) instead of only once per day. Previously a plan computed in the morning was locked in for ~24 hours, so it never incorporated tomorrow's day-ahead prices when they publish (~13:00) and didn't adapt to the live SoC or to solar over/under-delivery. The plan now tracks current conditions and folds in new prices within 15 minutes (`PLAN_REFRESH_SECONDS`). The solver is unchanged — only the re-solve cadence.

### Added — dynamic self-learning discharge floor (C)

- **New `Dynamic discharge floor` switch (default OFF).** When on, the export floor is no longer a fixed SoC. Each cycle it is computed as the SoC needed to run the house (projected load, weekday/weekend-aware) until the next *refill* — whichever comes first of sunrise solar covering the house, or a cheap grid window (buy price within 10 % of the horizon minimum) — multiplied by a self-learned safety margin. Clamped to a battery-health band (`DYNAMIC_FLOOR_MIN_SOC` 20 %…`DYNAMIC_FLOOR_MAX_SOC` 85 %).
  - Effect: a short bridge (sun or a cheap window soon) lowers the floor so more can be exported at the peak; a long winter night with no cheap window raises it so enough is held to avoid expensive overnight imports.
  - **Self-learning margin**: once per day the margin nudges up if the reserve ran down to the hard floor (under-reserved → import risk) and slowly relaxes down if it never came close (over-reserved → missed arbitrage). Bounded 0.80–1.60.
  - New `effective_floor` sensor shows the floor actually in effect, with `dynamic_active`, `dynamic_floor_soc`, and `reserve_margin` attributes. When the switch is off, behaviour is unchanged (static floor slider).

---

## [0.46.1] — 2026-05-31

### Fixed — prediction scorecard restart artifacts

- The scorecard logged garbage predicted-SoC samples in the first minutes after a restart, when the optimiser plan is still cold (e.g. `pred_soc 0 / 45` while the battery was actually ~98 %). A few of these inflated the rolling SoC-MAE for the whole 7-day window. The scorecard now skips logging for a `PREDICTION_WARMUP_SECONDS` (15 min) warm-up after each (re)start — a restart is an operational event, not a prediction to grade. A one-time reset clears the already-contaminated early log for a clean baseline; the warm-up guard prevents recurrence.

---

## [0.46.0] — 2026-05-31

### Added — weekday/weekend house-load split (L1)

- **Separate weekday and weekend load profiles.** The learned 24-hour house-load curve is now split into Mon–Fri and Sat/Sun profiles (`house_load_weekday`, `house_load_weekend`), each learned with the same EMA. The optimiser picks the right curve per slot by the slot's own date, so a 48-hour horizon spanning into the weekend uses the correct shape. On upgrade both profiles are seeded from the previous combined curve, and each hour falls back (own value → legacy combined → other day type → rolling mean) so nothing goes cold. Weekends typically have later mornings and more daytime presence — a single blended curve smeared that out, mis-estimating idle SoC drift and house-deficit costs.

Tariff correctness (P1) was reviewed and is already handled: the DSO + Energinet schedule is fetched from EDS DatahubPricelist for the current date (seasonally correct) with time-of-day variation, and applied per hour-of-day across the horizon. No change needed.

---

## [0.45.0] — 2026-05-31

### Added — session-aware EV demand in the optimiser (E1)

- **Live EV session feeds the DP.** Previously the optimiser modelled EV load purely as an hour-of-day *probability* (`ev_charge_hourly[h] × ev_max_kw`). When the car is plugged in and in a forced-draw situation — actively charging, or the controller's effective mode is pv+battery / full (fast), or the requested EVCC mode is now/minpv — the optimiser now treats the next `EV_SESSION_DP_HORIZON_H` hours (default 2 h) of EV demand as near-certain (the live charge power, else the learned max) and blocks battery grid-charging across that window so the two draws don't stack against the grid-import limit. Beyond the horizon the learned hourly model resumes.
- Pure-PV charging is unchanged — it's already captured by the solar→EV idle dynamics, so it does not trigger a forced session.
- The reserved demand is surfaced as the `dp_session_demand_kw` attribute on the `ev_target_kw` sensor (0 = no live session, using the learned model).

Without the car's state of charge the full session length is unknown, so the certain window is capped at 2 h; extending it to the exact remaining-kWh is future work (E3, car-SoC integration).

---

## [0.44.0] — 2026-05-31

### Added — probabilistic solar in the optimiser (S1)

- **Solar confidence knob.** The DP optimiser now plans against a configurable percentile of each hour's observed forecast/actual ratio instead of the fixed median. New `Solar confidence` number entity (`solar_confidence_pct`, 10–90 %, default **50**). At 50 the percentile equals the median, so the default is numerically identical to 0.43.0 — **no behaviour change until you lower it**. Lowering it makes the planner assume more conservative solar (plan against e.g. the P35 outcome), so it grid-charges more readily in cheap windows and is less likely to over-export battery it will need on a cloudy day. Cold hours still fall back to the global rolling factor exactly as before. The active percentile is surfaced on the `solar_hourly_accuracy` sensor (`confidence_pct`).

This builds directly on the 0.43.0 P10/P50/P90 groundwork. Recommended workflow: leave it at 50 until the `prediction_accuracy` scorecard has a week of baseline, then lower it and watch the SoC-MAE / solar-MAPE for the effect.

---

## [0.43.0] — 2026-05-31

### Added — prediction scorecard + solar-forecast percentiles (observability)

Groundwork for measurably more precise buy/sell/charge decisions. Both additions are pure observability — no decision logic changes in this release, so behaviour is identical to 0.42.0. They establish a baseline so a later release can prove (on real data) that a logic change improved precision rather than assuming it.

- **Prediction scorecard (M1).** On each 15-minute slot rollover the optimiser's predicted battery SoC for the slot is logged against the realised SoC (`prediction_log`, 30-day cap). New sensor `prediction_accuracy` reports the rolling 7-day SoC mean-absolute-error (% points) as state, with attributes for 30-day MAE, solar-forecast MAPE (from the per-hour buckets), sample count, the predicted-action mix, and the last 24 h of slot records for charting.
- **Solar-forecast percentiles (S1 groundwork).** The per-hour `(forecast, actual)` buckets already collected are now also exposed as P10/P50/P90 of the actual/forecast ratio (`get_solar_hour_percentile`, surfaced on the `solar_hourly_accuracy` sensor). The optimiser still uses the median factor — the percentiles are visibility only, so a later release can switch export/charge sizing to a conservative percentile once the scorecard confirms the spread is real.

---

## [0.42.0] — 2026-05-31

### Added — export-income tracking

- **New sensor `export_income`** (DKK, `total_increasing` + `monetary`) — accumulates income from *all* exported energy (solar excess + battery-to-grid), `feed_in × interval × net export price`, on each learning tick. Being `total_increasing` + `monetary`, Home Assistant records long-term statistics, so income can be summed over any range via the **Energy dashboard's date picker** or a statistics card. Attributes expose at-a-glance period totals (`today`, `last_7_days`, `last_30_days`, `this_month`, `this_year`) and a `daily` series for charting. Backed by a daily log (`export_income_log`, ~13 months retained).
- **Dashboard (Prices/Priser section)** — an export-income panel with the period totals and a daily-income chart. For arbitrary from/to financial totals, add the export to HA's Energy dashboard (feed-in kWh + export-price entity) — see README.

---

## [0.41.0] — 2026-05-31

### Added — bilingual user-facing text (English / Danish)

The EV-controller status `reason` strings and the push notifications now render in English or Danish based on Home Assistant's configured language (Danish HA → Danish, anything else → English). Previously they were always Danish, so they showed Danish on the English dashboard. Display/notification text only — no behavioural change.

- New `_msg(en, da)` coordinator helper keyed off `hass.config.language` (resolved once at setup).
- ~13 EV reason strings (PV, PV+battery, priority gate, override ramp, cool-down, locked, full) and the 6 push notifications (export/charge start/stop, solar-export blocked/resumed) are now bilingual.
- Arbitrage mode reasons were already English; sensor states and entity names localise via the existing translation files. Added a `_msg` unit test.

---

## [0.40.7] — 2026-05-31

### Fixed

- **PV mode held the last charge rate during the cool-down instead of the minimum.** When solar surplus dropped below the minimum, the EV controller kept charging at the *last-commanded* rate (e.g. 8 A / 5.5 kW) through the stop-window — so the deficit (~3.7 kW) was pulled from the house battery/grid. It now eases to the configured minimum (e.g. 6 A / 4.14 kW) for the cool-down hold, minimising non-solar draw. (The telemetry already called this "minimum"; now it actually is.) Affects PV mode only — other modes are unchanged.

### Added

- **Dashboard:** a stop-window countdown chip ("EV stopper om X s — lav sol") under the energy-flow card, shown only while the EV is in the COOLING hold (PV surplus below minimum, counting down to stop).
- **English dashboard (`dashboard_en.yaml`) rebuilt to match the Danish one** — same single-screen layout, with all display text translated to English. Entity IDs are unchanged (identical to the Danish dashboard). Dynamic text generated by the integration (sensor `reason` strings, operating-mode states) still renders in Danish.

---

## [0.40.6] — 2026-05-30

### Added — OCPP reliability, part 3 (event log, read-back, tests)

- **Rolling OCPP event log.** The embedded server keeps the last 50 events (boot, status changes, SetChargingProfile / RemoteStart / ChangeAvailability results, transaction start/stop, watchdog actions) and surfaces them on the `ocpp_diagnostics` sensor as `recent_events` — a queryable history without a file log.
- **GetCompositeSchedule read-back.** `verify_applied_limit()` reads the charger's applied current limit and logs it (applied vs commanded) so a charger silently ignoring SetChargingProfile becomes visible. Self-disables after one NotSupported/error reply (many OCPP 1.6 chargers don't implement it); the periodic re-assert stays the primary safety net. Invoked during the watchdog's Stage-1 re-sync.
- **Unit tests** (`tests/test_ocpp_server.py`) covering SetChargingProfile verify/retry + dedupe/force, `session_active` reset on boot and on Available/Preparing, and the event-log cap. `ocpp` added to `requirements_test.txt`.

### Changed

- **Dashboard:** battery temperature (lowest cell) is shown as a chip under the energy-flow diagram (green normally, blue below 10 °C, red above 40 °C).

Note: cross-restart session-state persistence — the remaining Tier 3 item — was already provided by the shared `charger_metadata` snapshot, so no change was needed there.

---

## [0.40.5] — 2026-05-30

### Added — OCPP reliability, part 2 (desync watchdog / auto-heal)

When the controller wants the EV charging (commanded > 0) but the charger isn't actually delivering power, the controller now escalates recovery automatically instead of leaving it to a manual replug/reboot:

- **Stage 1 (≥ 60 s not delivering):** re-sync charger state via `TriggerMessage` (StatusNotification + MeterValues), rate-limited to once/60 s. Low-risk; also unfreezes stale power telemetry.
- **Stage 2 (≥ 180 s, once per 10 min):** cycle connector availability (`ChangeAvailability` Inoperative → Operative) to force a charger wedged in Preparing/SuspendedEVSE/Finishing to drop the stuck state and re-handshake, after which the normal RemoteStart begins a clean session. Standard OCPP op — does **not** reboot the charger. Deliberately never applied to a live `Charging` session or a car-side `SuspendedEV` (cycling wouldn't help there).

The watchdog state is exposed on the `ocpp_diagnostics` sensor (`stuck_seconds`, `last_recovery_action`, `last_recovery_age_s`). New `ChargePoint.change_availability()` method; tunables `EV_STUCK_RESYNC_SECONDS` (60), `EV_STUCK_RECOVER_SECONDS` (180), `EV_STUCK_RECOVER_COOLDOWN_SECONDS` (600).

---

## [0.40.4] — 2026-05-30

### Added — OCPP reliability, part 1 (observability + command verification)

First of a planned hardening pass on the embedded OCPP server.

- **OCPP diagnostics sensor** (`ocpp_diagnostics`) exposes the server's internal state as attributes — `session_active`, transaction id, commanded amps, last `SetChargingProfile` status + age, last `RemoteStartTransaction` status + age, MeterValues age, seconds-since-seen, protocol errors. Charge-rate / transaction desyncs (the kind that caused the 16 A free-run and the stuck-in-Preparing issues) are now visible at a glance instead of requiring a file log this HA doesn't keep.
- **`SetChargingProfile` is verified and retried.** `set_current` checks the charger's reply and only caches `last_commanded_amps` on an **Accepted** response; on Rejected/timeout/exception it retries up to twice with backoff. A rejected write is no longer treated as applied, so the periodic re-assert keeps correcting it. RemoteStart and SetChargingProfile outcomes are recorded for the diagnostics sensor.

---

## [0.40.3] — 2026-05-30

### Fixed

- **Charger wedged in "Preparing" — no charging started — after a reconnect/reboot.** A stale `session_active` flag (left True when a closing `StopTransaction` was missed across a charger reconnect or reboot) blocked `RemoteStartTransaction`, which only fires when no session is active. The controller kept commanding charge while the charger sat in Preparing at 0 W. The OCPP server now clears `session_active` whenever the charger reports **Available** or **Preparing** (states that definitionally have no active transaction) and on **BootNotification**, so a fresh session can be started.

---

## [0.40.2] — 2026-05-30

### Fixed

- **EV charged at full current, ignoring the commanded rate, after a charger reconnect.** When the charger reconnected or began a new transaction it cleared its charging profile and reverted to its built-in default (full current), but the cached commanded-amps value was unchanged — so neither the controller's change-gate nor the OCPP `set_current` dedupe re-sent the limit. The EV free-ran at max, drawing from the house battery in PV / PV+battery modes (observed: controller commanded 6 A while the charger pulled ~16 A / 10.9 kW from the battery). Two fixes:
  - The OCPP server resets its cached commanded-amps on `BootNotification` and `StartTransaction`, so the limit is always re-sent for a fresh session.
  - The controller re-asserts the active limit at least every 60 s (`EV_RATE_REASSERT_SECONDS`, forced past both dedupe layers), pulling a charger that silently dropped its profile back to the commanded rate within ~1 minute.

---

## [0.40.1] — 2026-05-30

Dashboard-only patch fixing the new energy-flow card.

### Fixed

- **Battery flow direction reversed.** `power-flow-card-plus` uses home-perspective naming (like the grid): `consumption` = energy into the home, `production` = energy out. The battery was wired `consumption: battery_charge / production: battery_discharge`, so a discharge was read as charging — producing a phantom solar→battery flow and a house reading 0 W. Corrected to `consumption: battery_discharge / production: battery_charge`.
- **Køb nu / Salg nu tiles showed "–".** They matched the current hour against `sensor.solar_ai_24h_priskort`'s `slots`, but that sensor prunes past 15-min slots, so the current hour was usually absent. Repointed to the dedicated current-price sensors that always hold the live value: `sensor.solar_ai_indkobspris_opdeling` (buy) and `sensor.battery_arbitrage_eksportpris` (sell).

### Changed

- Slowed the flow-dot animation (`min_flow_rate` 0.5 → 2, `max_flow_rate` 6 → 10).
- EV charger ("Bil") branch now always visible (`display_zero: true`), showing 0.00 kW when idle instead of disappearing.

Minor release. Bundles the v0.39.20 and v0.39.21 work (not previously released on GitHub) plus a full dashboard redesign.

### Added — redesigned Danish dashboard (EVCC-style single screen)

The dashboard (`dashboard/dashboard_da.yaml`) was rebuilt from a six-tab layout into a single cohesive screen modelled on the EVCC UI:

- **Home** is now one centered panel-mode column (max-width 1000 px on desktop, full width on mobile) instead of scattered tabs. Top to bottom: status + master on/off, current buy/sell price, EV charge status, a centered **Charge mode** selector (Fra · Sol · Sol+Bat · Hurtig · Planlagt), an animated energy-flow diagram, the 24 h price/SoC chart, and a bottom navigation row.
- **Energy flow** uses `power-flow-card-plus` — a single animated PV · battery · grid · house · car diagram — replacing the old markdown flow tables. The car is shown as its own branch and subtracted from house load.
- The five detail pages (EV/OCPP, Priser & Plan, Historik, Indstillinger, Logs) are now **subviews** reached from the bottom navigation, each rendered in the same centered panel style with a back button — they no longer clutter a tab bar.
- **EV mode selector** gains a **Planlagt** (Scheduled) option so the schedules can be activated from the dashboard.

**New dashboard prerequisites (HACS frontend):** `power-flow-card-plus`, `button-card`, `card-mod`, in addition to the existing `mushroom` and `apexcharts-card`.

### Added — schedule safeguard

The EV subview shows a banner ("Skemaer er inaktive lige nu") whenever the master mode is not `Planlagt`, making clear that editing a schedule's mode does not affect live charging unless Scheduled mode is selected. (Investigation confirmed the schedule resolver already ignores disabled slots and inactive modes; the banner removes the ambiguity.)

### Changed

- Removed install-specific per-device notification switches from the distributed dashboard template; two generic examples (Telefon, Tablet) remain.

### Included from v0.39.21

- **Battery capacity auto-detected from the BMS** — `Σ bms_kwh_remaining / (SoC/100)` sampled in the 15–85 % mid-range, fed into the rolling-median capacity learner. Warms up from normal cycling without needing a grid-charge cycle.
- **Active ramp during the battery-full override** — the EV steps up 1 A / 30 s while grid import stays ≤ 0.3 kW, backing off and freezing 120 s when it doesn't, so the charger finds the real PV ceiling instead of staying pinned at minimum.

### Included from v0.39.20

- Priority-SOC gate now only blocks the EV from *starting* (`ev_last_amps == 0`), fixing the export-consumption thrashing where an already-charging EV cycled on/off every ~4 minutes.

### Tooling

- `deploy.py --files-only` — deploy integration files + restart without touching the dashboard.

---

## [0.40.0] — 2026-05-29

Minor release. Bundles the v0.39.20 and v0.39.21 work (not previously released on GitHub) plus a full dashboard redesign.

### Added — redesigned Danish dashboard (EVCC-style single screen)

The dashboard (`dashboard/dashboard_da.yaml`) was rebuilt from a six-tab layout into a single cohesive screen modelled on the EVCC UI:

- **Home** is now one centered panel-mode column (max-width 1000 px on desktop, full width on mobile) instead of scattered tabs. Top to bottom: status + master on/off, current buy/sell price, EV charge status, a centered **Charge mode** selector (Fra · Sol · Sol+Bat · Hurtig · Planlagt), an animated energy-flow diagram, the 24 h price/SoC chart, and a bottom navigation row.
- **Energy flow** uses `power-flow-card-plus` — a single animated PV · battery · grid · house · car diagram — replacing the old markdown flow tables. The car is shown as its own branch and subtracted from house load.
- The five detail pages (EV/OCPP, Priser & Plan, Historik, Indstillinger, Logs) are now **subviews** reached from the bottom navigation, each rendered in the same centered panel style with a back button — they no longer clutter a tab bar.
- **EV mode selector** gains a **Planlagt** (Scheduled) option so the schedules can be activated from the dashboard.

**New dashboard prerequisites (HACS frontend):** `power-flow-card-plus`, `button-card`, `card-mod`, in addition to the existing `mushroom` and `apexcharts-card`.

### Added — schedule safeguard

The EV subview shows a banner ("Skemaer er inaktive lige nu") whenever the master mode is not `Planlagt`, making clear that editing a schedule's mode does not affect live charging unless Scheduled mode is selected. (Investigation confirmed the schedule resolver already ignores disabled slots and inactive modes; the banner removes the ambiguity.)

### Changed

- Removed install-specific per-device notification switches from the distributed dashboard template; two generic examples (Telefon, Tablet) remain.

### Included from v0.39.21

- **Battery capacity auto-detected from the BMS** — `Σ bms_kwh_remaining / (SoC/100)` sampled in the 15–85 % mid-range, fed into the rolling-median capacity learner. Warms up from normal cycling without needing a grid-charge cycle.
- **Active ramp during the battery-full override** — the EV steps up 1 A / 30 s while grid import stays ≤ 0.3 kW, backing off and freezing 120 s when it doesn't, so the charger finds the real PV ceiling instead of staying pinned at minimum.

### Included from v0.39.20

- Priority-SOC gate now only blocks the EV from *starting* (`ev_last_amps == 0`), fixing the export-consumption thrashing where an already-charging EV cycled on/off every ~4 minutes.

### Tooling

- `deploy.py --files-only` — deploy integration files + restart without touching the dashboard.

---

## [0.39.21] — 2026-05-29

### Added — battery capacity auto-detected from the BMS

The integration now learns usable pack capacity directly from the FoxESS BMS `kWh remaining` registers instead of relying on the configured value or a grid-charge cycle:

```
capacity = Σ kwh_remaining / (SoC / 100)
```

One sample is taken per learning tick (5 min) whenever SoC sits in the safe mid-range (15–85 %), summed across all installed battery modules (`_bms_kwh_remaining_1`, `_bms_kwh_remaining_2`, …). The mid-range gate excludes the near-full region, where the BMS holds SoC flat while balancing and `kwh_remaining` lags, and the near-empty region, where a hidden reserve skews the ratio. Samples feed the same rolling-median window as the existing Force Charge learner, so `get_learned_capacity()` stays the single source of truth.

Why it matters: the previous learner only sampled during `Force Charge` cycles, which rarely fire for a PV/arbitrage user — so capacity stayed pinned at the configured default. The BMS method warms up from normal daily cycling, with no grid charging required, and self-updates as the pack ages (tracks SoH).

- `discovery.py`: `discover_bms_kwh_remaining()` — finds all per-module `_bms_kwh_remaining_N` sensors via unique_id suffix match.
- `const.py`: `FOXESS_BMS_KWH_REMAINING` well-known fallback IDs.
- `coordinator.py`: `_resolve_bms_kwh_entities()` (discovery-first, cached), `_get_bms_total_kwh_remaining()` (sums installed modules), `_learn_capacity_from_bms()` (called alongside the Force Charge learner on each learning tick).

### Added — active ramp during the battery-full override

When the house battery is full and export is blocked by the price floor, the FoxESS MPPT self-throttles to match whatever the AC bus draws. The measured solar surplus therefore always equals the EV's own draw, so surplus tracking alone can never discover spare PV — the EV stayed pinned at the minimum (6 A) even when the panels could deliver more.

The override now actively probes for the real ceiling:

- Steps up 1 A at most once per 30 s while grid import stays at or below 0.3 kW (MPPT is keeping up).
- When grid import exceeds 0.3 kW (MPPT can't cover the last step), steps down 1 A and freezes up-steps for 120 s to let things settle.
- Floors at the configured min amps, caps at the configured max amps.
- Resets to min on session end, EV disconnect, or when the override deactivates (export resumes / battery drops below near-full).

This replaces the v0.39.18 "floor, not cap" behaviour inside the override regime: in that regime there is no higher real-surplus reading to preserve, so commanding the ramp ceiling is strictly better. Outside the regime, normal surplus tracking is unchanged. Cost of tracking a moving ceiling: roughly one 10 s tick of ~0.69 kW grid import every couple of minutes (~0.002 kWh) — negligible.

- `const.py`: `EV_OVERRIDE_RAMP_INTERVAL_SECONDS` (30), `EV_OVERRIDE_RAMP_GRID_IMPORT_THRESHOLD_KW` (0.3), `EV_OVERRIDE_RAMP_FREEZE_SECONDS` (120).
- `coordinator.py`: `_amps_to_kw()`, `_update_override_ramp()`, `_reset_override_ramp()`; override apply site reworked to command the ramp value; ramp reset wired into the idle/disconnect paths.

---

## [0.39.20] — 2026-05-27

### Fixed — v0.39.19 priority-gate bypass thrashed when EV's own draw consumed the export

v0.39.19 released the priority_soc gate when `grid_export_kw > min_kw`. Sound in intent (capture exported PV with the EV) but had a steady-state oscillation problem:

1. Gate releases because grid is exporting 4.5 kW
2. EV starts, ramps to 10 A (6.9 kW)
3. EV's own draw consumes what was being exported → `grid_export_kw` falls to ~0
4. Gate re-activates → `_compute_ev_target_kw` returns 0 with "Batteri prioriteret"
5. EV enters stop_window, stops after ~3 minutes
6. EV stops → exports resume → gate releases → cycle repeats every ~4 minutes

Until battery climbed to priority_soc (default 80 %), the system would cycle the EV on and off every ~4 min, achieving roughly 60-70 % capture rate of available solar instead of the ~95+ % a continuous run would deliver. Plus the dashboard would flap visibly.

### Fix

`_compute_ev_target_kw` accepts a new `ev_last_amps` parameter. The priority gate now requires **`ev_last_amps == 0`** in addition to the existing conditions. Once the EV is already charging, the gate is bypassed — surplus tracking alone decides when to stop.

```python
if (mode == EV_MODE_PV
        and battery_soc < priority_soc
        and grid_export_kw <= min_kw
        and ev_last_amps == 0):           # ← new
    return 0, "Batteri prioriteret: …"
```

Rationale: the priority_soc gate's purpose is "don't **start** the EV mid-battery-fill". Re-applying it to an already-charging EV inverts that intent — by the time the gate sees `grid_export_kw == 0`, the EV has already started precisely because the gate let it. The right thing once the EV is running is to let the natural `if solar_surplus < min_kw: return 0` branch handle the stop decision.

### Behaviour change

| Scenario | v0.39.19 | v0.39.20 |
|---|---|---|
| EV IDLE, battery < priority_soc, grid exporting > min_kw | Gate releases, EV starts | Same — no change |
| EV charging, grid_export drops to 0 because EV is consuming it | Gate re-activates, target = 0, stop_window engages, EV stops after ~3 min, cycle | Gate stays released (ev_last_amps > 0), surplus tracking continues, EV keeps running on real surplus |
| EV charging, PV genuinely drops to 0 (heavy cloud) | Same as above (target = 0 from gate) | Surplus < min branch catches it, target = 0 with "PV: overskud … < min" — EV stops via the right code path with the right reason text |
| EV IDLE, battery ≥ priority_soc | Gate already inactive — no change | No change |
| EV charging, battery climbs to priority_soc | Gate would have already released — no change | No change |

The fix is **additive only when EV is charging** — IDLE behaviour is identical to v0.39.19.

### Sites changed

`coordinator.py` only:
- `_compute_ev_target_kw` signature: new `ev_last_amps: int = 0` kwarg
- `_compute_ev_target_kw` gate: AND-ed with `ev_last_amps == 0`
- Docstring updated with v0.39.20 rationale
- Call site in `_run_ev_controller`: passes `ev_last_amps=self._ev_last_amps`

3 lines changed in the function, 1 line changed in the caller, plus docstring.

### What does not change

- v0.39.17 battery-full override path — unchanged.
- v0.39.18 soft cool-down — unchanged.
- v0.39.19 export-gate logic — augmented, not removed.
- `priority_soc` slider semantics — still gates IDLE→start; just no longer interrupts a running session.
- Stop_window, entry debounce — unchanged.

### Risks

- HA restart required.
- Edge case: rapid mode change (user toggles from PV to Locked and back) might leave `_ev_last_amps > 0` briefly while target is being recomputed. The mode check (`mode == EV_MODE_PV`) is evaluated first in the gate condition, so non-PV modes correctly bypass the gate entirely. No new risk.
- No config changes, no new constants, no new sliders.

---

## [0.39.19] — 2026-05-27

### Changed — battery-priority gate now releases when grid is actively exporting

Adds the export-active edge case to PV-mode behaviour. Before this fix, the EV would stay IDLE while `battery_soc < priority_soc` (default 80 %), **even when the inverter was actively exporting surplus to the grid**. Filling a home battery from a low state of charge, the priority hold can last a couple of hours of cloudless morning. During that window, PV peaks above battery max-charge + house load got exported at sell price while the EV sat idle — a net loss of the gap between buy and sell price per diverted kWh.

### Fix

`_compute_ev_target_kw` accepts a new `grid_export_kw` kwarg. The battery-priority gate now releases when `grid_export_kw > min_kw` — i.e., when the grid is absorbing more than the EV would draw at minimum (6 A / 4.14 kW). The gate's original purpose (don't let the EV raid the battery's morning fill) is moot in that case because PV is already exceeding battery + house combined.

```python
# Before:
if mode == EV_MODE_PV and battery_soc < priority_soc:
    return 0, "Batteri prioriteret: …"

# After:
if (mode == EV_MODE_PV
        and battery_soc < priority_soc
        and grid_export_kw <= min_kw):
    return 0, "Batteri prioriteret: …"
```

Caller in `_run_ev_controller` reads `grid_power_w = evcc_state.get("gridPower", 0)` (positive = import, negative = export) and computes `grid_export_kw = max(0, -grid_power_w / 1000)` before passing it down.

### Behaviour change

| Scenario | v0.39.18 | v0.39.19 |
|---|---|---|
| Battery 60 %, PV exporting 5 kW to grid, EV plugged in PV mode | EV IDLE ("Batteri prioriteret"); 5 kW continues exporting at sell price | EV target = surplus → ramps up to absorb the export. Inverter starts diverting from grid to EV. |
| Battery 60 %, PV all consumed by battery + house (no export) | EV IDLE (gate active, as before) | EV IDLE (gate still active, as before) — no change |
| Battery 90 %, any PV state | EV at surplus tracking (gate already inactive) | EV at surplus tracking — no change |
| Export-stop active (no export by definition) | v0.39.17/18 override path | v0.39.17/18 override path — no change |
| Pure cloud day, no surplus | EV IDLE (no surplus, no export) | EV IDLE (no surplus, no export) — no change |

The fix is **additive** — when the new condition `grid_export_kw > min_kw` doesn't hold, behaviour is identical to v0.39.18.

### Why `min_kw` as the threshold

The threshold is "the EV could fit". If only 0.3 kW is exporting (e.g., 3-phase imbalance noise), starting the EV at 4.14 kW would draw 3.84 kW from somewhere else — battery or grid import. The `> min_kw` threshold ensures the EV's draw is fully covered by the export, no net new grid import.

Alternative thresholds considered but not used:
- `> 0` (any export) — too aggressive, would draw from battery to cover the EV-vs-export gap
- `> 2 * min_kw` — too conservative, misses many real cases
- A user-configurable slider — added complexity for marginal benefit

### Sites changed (coordinator.py only)

- `_run_ev_controller`, evcc_state unpack (~line 2756): added `grid_power_w` read + `grid_export_kw` derivation.
- Call site for `_compute_ev_target_kw` (~line 2865): passes `grid_export_kw=grid_export_kw`.
- `_compute_ev_target_kw` signature: new `grid_export_kw: float = 0.0` kwarg (default 0 preserves backwards compat if any other caller appears later).
- `_compute_ev_target_kw` priority gate: AND-ed with `grid_export_kw <= min_kw`.
- Docstring updated to explain the new bypass condition.

### What does not change

- v0.39.17 battery-full override (for floor-active + battery-full case) — unchanged. Layers on top.
- v0.39.18 floor-not-cap + soft cool-down — unchanged.
- PV+battery mode — unchanged (gate didn't apply there to begin with).
- FULL mode — unchanged (no gate at all).
- LOCKED mode — unchanged.
- `priority_soc` slider — unchanged. User still controls "above this SoC, EV always competes". The new bypass adds "below this SoC, EV competes when there's export to absorb".

### Risks

- HA restart required. EV currently CHARGING via v0.39.18 override; restart will cut briefly (~16 s).
- Behaviour change: PV-mode EV will start earlier on cloudless mornings (when export starts before battery hits 80 %). Intended, but worth knowing.
- No config flow changes, no new constants, no new sliders.

---

## [0.39.18] — 2026-05-27

### Changed — battery-full override is now a floor (not a cap), with a 10-minute soft cool-down between sessions

Two related refinements to the v0.39.17 override.

#### Floor, not cap

Before (v0.39.17): when the override fired, `target_kw` was **unconditionally** forced to `min_kw` (4.14 kW). If real surplus tracking would have returned a higher target (e.g., 6 A wouldn't have been enough — surplus calls for 10 A), the override clamped it down. Net effect: during overcast-but-not-curtailed periods where battery happened to be near full, the EV ran below what the surplus could actually feed.

After (v0.39.18): the override is a **floor**. It only raises `target_kw` to `min_kw` if `_compute_ev_target_kw` returned a value below min. When real surplus tracking returns `≥ min_kw`, the natural value is kept and the EV runs at the higher rate. The override now only kicks in when surplus tracking would otherwise refuse to charge — its proper role.

#### Soft cool-down on override-induced session end

Before: a 15-minute cool-down (`EV_CURTAILMENT_PROBE_COOLDOWN_SECONDS`) was set only when `battery_full_override` was True at the exact moment the EV stopped via stop_window. In practice this rarely fired — by the time the stop confirmed (180 s after surplus first dipped below min), the battery had usually drained enough for `battery_near_full` to flip False, so `battery_full_override` was already False. No cool-down was set. Override fired again as soon as battery refilled (~90 s with a small battery). Cycle every 5-10 minutes.

After: a **session marker** tracks whether the current charging session was ever override-induced. Set on any tick where the override forces the target. Cleared when the EV is idle (`ev_last_amps == 0` at start of next tick) and on disconnect. When the EV stops while the marker is set, a **10-minute soft cool-down** (`EV_OVERRIDE_SOFT_COOLDOWN_SECONDS`) blocks the override from firing again. Long enough to prevent thrashing, short enough that the EV recovers within a reasonable window when sun stabilises.

### Why 10 minutes (not 15)

The v0.36.2 15-min cool-down was for "probe expired with reg 49251 still set — MPPT really won't respond". That's a hard failure mode. The v0.39.18 soft cool-down is for "the override-induced session ended for any reason" — usually transient cloud cover, not a hard failure. Shorter cool-down balances avoiding thrashing against recovering quickly when conditions improve.

### Behaviour change

| Scenario | v0.39.17 | v0.39.18 |
|---|---|---|
| Battery full, export-stop active, real surplus 7 A | Override clamps to 6 A. 1 A of surplus wasted. | Surplus tracking returns 7 A; override doesn't kick in. EV runs at 7 A. |
| Battery full, export-stop active, real surplus 0 (PV curtailed to ~house load) | Override forces 6 A. EV starts. | Override forces 6 A. EV starts. Same. |
| EV charging via override, cloud passes, battery drains to 97 % over 150 s | Override stops firing. EV continues at 6 A via inertia. After 180 s stop_window, EV stops. **No** cool-down set. Battery refills in ~90 s. Override fires again. Cycle every 5-10 min. | Override stops firing. Session marker stays True. EV continues, then stops via stop_window. **Soft cool-down (10 min) fires** because marker was True. Override is blocked for 10 min after the stop. Battery refills in 90 s but override doesn't fire. After 10 min, override can fire again. |
| EV charging via override, MPPT lifts to feed real surplus 10 A | Override clamps EV to 6 A even though 10 A is available. Underutilises sun. | Surplus tracking returns 10 A; override doesn't kick in (real target ≥ min). EV runs at 10 A on real PV. |

### Sites changed

- `const.py` — new `EV_OVERRIDE_SOFT_COOLDOWN_SECONDS = 600` constant.
- `coordinator.py`:
  - Import the new constant.
  - New instance attribute `_ev_session_was_override_induced: bool = False`. Doc-comment explains lifetime.
  - Disconnect handler clears the new marker.
  - Override logic: `override_forcing = battery_full_override and target_kw < min_kw`. Only force target when below min.
  - Session marker reset at start of new session (when `ev_last_amps == 0`).
  - Failure detection rewritten: now triggers on `_ev_session_was_override_induced AND ev_last_amps > 0 AND final_amps == 0`. Uses the new 10-min constant.

### What does not change

- `EV_CURTAILMENT_PROBE_COOLDOWN_SECONDS` (15 min) still defined but no longer set anywhere in `coordinator.py`. Left in `const.py` for backwards compatibility with any external references.
- Override trigger conditions (floor_active + battery_near_full + solar_kw > 0.1) — unchanged.
- start_window bypass — unchanged (passed via `probing=override_forcing`).
- stop_window, entry debounce, recovery guard — unchanged.

---

## [0.39.17] — 2026-05-27

### Changed — curtailment probe replaced with a battery-full override

The v0.36.2 → v0.39.15 curtailment probe is **removed**. In its place is a much simpler battery-full override that doesn't depend on the FoxESS `reg 49251` PV-limited flag.

### Why

Live observation, mid-afternoon: battery at 100 % SoC, export-stop block active (price floor crossed), PV throttled from a forecast ~5 kW down to **0.36 kW** actual, EV plugged in and in PV mode, EV IDLE. The probe trigger gate that v0.39.15 broadened — `pv_curtailed AND (floor_active OR battery_near_full)` — still didn't fire, because **`self._pv_power_limited_flag` (reg 49251) reads False on this inverter even when MPPT is plainly throttling**. The probe strategy across four releases (v0.36.2, v0.38.1, v0.38.2, v0.39.12, v0.39.15) was built on a signal that turns out not to fire in the exact case it was designed for.

Trying to keep polishing the probe is a dead end: it's pinned to a quirky Modbus register whose behaviour on real installs doesn't match what the design assumed. Need a different strategy.

### New strategy

When the user-controllable conditions for "definitely want EV to absorb otherwise-wasted PV" all hold, just command the EV to draw min. No state machine, no synthesised solar, no `reg 49251`. The inverter responds to a new sink on the AC bus by lifting MPPT — that's the inverter's job, not Solar AI's to anticipate.

Conditions (ALL required):

1. `effective_mode == EV_MODE_PV` (or scheduled-resolving-to-PV)
2. `battery_soc >= max_soc - 2` (house battery has no headroom)
3. `floor_active` (Solar AI's price-floor block is open — export is blocked)
4. `solar_kw > 0.1` (PV is actually producing something — even if curtailed; prevents trying at night or in deep cloud cover)
5. Cool-down not active (last attempt didn't fail recently)

What stops the EV after a successful override start:

- **Success path:** real surplus tracking takes over once MPPT lifts (normal v0.26.0 surplus-based target). Override remains "active" in the sense that conditions still hold, but the target follows actual surplus.
- **Failure path:** if MPPT doesn't lift, the EV draws min (~4.14 kW for 3-phase 6 A) from the grid. `stop_window` (180 s default) catches it within ~3 minutes, then `EV_CURTAILMENT_PROBE_COOLDOWN_SECONDS` (15 min) blocks retries. Worst-case grid import per failed cycle ≈ 0.21 kWh.

### Code changes

`coordinator.py` only:

- **Removed:** the v0.36.2 probe trigger block, probe state evaluation (60-s window check, expiry, cool-down), synthesised solar block. ~115 lines deleted.
- **Removed:** instance attribute `_ev_probe_started_at` (no longer needed).
- **Added:** ~30 lines computing the override conditions, applying the target override after `_compute_ev_target_kw`, and detecting failure (override active + `ev_last_amps > 0` + `final_amps == 0` → set cool-down).
- **Retained:** instance attribute `_ev_probe_cooldown_until` (reused for failure cool-down).
- **Retained:** `_pv_power_limited_flag` instance attribute and reg-49251 read path — still used by `_update_solar_accuracy` to drop curtailed samples from the learner (v0.39.15 behaviour, unchanged). Just no longer drives the EV probe.
- **Updated:** `_apply_ev_time_window` docstring to reflect that `probing=True` is now sent by the battery-full override instead of by the old probe state machine. The function signature is unchanged.

Net diff: 258 lines changed, -30 net.

### Behaviour change

| Scenario | Before (v0.39.15) | After (v0.39.17) |
|---|---|---|
| Battery 100 %, export-stop active, EV plugged in PV mode, PV throttled, reg 49251 reads True | Probe fires; EV starts within 1-2 ticks (race-fixed in v0.39.12) | Override fires; EV starts within 1-2 ticks. Same outcome. |
| Battery 100 %, export-stop active, EV plugged in PV mode, PV throttled, **reg 49251 reads False** (the observed case) | Probe never fires; EV stays IDLE; PV wasted | Override fires immediately; EV starts within 1-2 ticks |
| Battery 100 %, no export-stop, PV throttled | Probe gate fired (v0.39.15) — EV started absorbing the curtailed PV even without a price-floor block | Override does NOT fire (requires `floor_active`). Behaviour reverts to the v0.38.2 design: without a price-floor block, leave the system alone. |
| Battery not full + price-floor active | Probe fired if `pv_curtailed` (which is rare). EV would start. | Override does NOT fire (requires `battery_near_full`). Behaviour reverts to a stricter design: only fire when the case is unambiguous. |
| Pure grid-side fault | Probe didn't fire (correct). Override doesn't fire (correct). | Same — no change. |

The net narrowing (vs v0.39.15) is intentional. The probe was being broadened in successive releases to cover more cases, but it kept depending on an unreliable signal. The override is narrower but **actually works** for the exact case the user described.

### What does not change

- v0.39.12 start_window bypass when `probing=True` — preserved; the override uses the same flag.
- v0.39.11 symmetric COOLING entry debounce — preserved.
- v0.38.3 stop-recovery guard — preserved.
- v0.39.15 solar-accuracy learner curtailment signal (`floor_active OR mppt_curtailed`) — preserved; that fix was independent of the EV probe and is still useful.
- `EV_CURTAILMENT_PROBE_SECONDS` constant — still imported but no longer referenced in `coordinator.py`. Left in place for now (cleanup possible later).
- No config changes, no dashboard changes, no new constants.

### How to verify after deploy

Plug the EV in while battery is near full and an export-stop is active. Within ~10-20 s of the controller's first tick under these conditions, the EV should start drawing 6 A. Watch `sensor.solar_ai_ev_status` — the `reason` text will read "Override: batteri fuld (XX% / max YY%) + eksport-stop aktiv — EV trækker overskuds-PV". If the override fires but the EV then stops via `stop_window`, the cool-down log line "battery-full override failed — EV stopped via stop_window" will fire, and the next attempt is blocked for 15 minutes.

---

## [0.39.16] — 2026-05-27

### Documentation — README "Recent releases" v0.39.x section updated for v0.39.15

Three small edits to keep the README accurate after v0.39.15:

- Date range corrected from "Released in a single day (2026-05-26)" to "Released over 2026-05-26 → 2026-05-27".
- EV-controller fix count bumped from "three" to "four" to include v0.39.15.
- New bullet describing v0.39.15: the probe trigger gate broadened to `pv_curtailed AND (floor_active OR battery_near_full)`, and the solar learner's `curtailed=` signal broadened to `floor_active OR mppt_curtailed`. Cross-references the v0.38.2 design and explains why grid-side faults remain excluded.

No code changes. Manifest bumped per the project's per-push version rule. All integration code identical to v0.39.15.

---

## [0.39.15] — 2026-05-27

### Fixed — battery-full MPPT curtailment was not captured by the EV or the solar learner

Two coupled bugs flowing from the same misalignment: `pv_curtailed` (the FoxESS inverter's `reg 49251` "PV power limited" flag) was treated as a first-class signal for the EV curtailment-probe **only when combined with `floor_active`** (Solar AI's own price-floor block), and the solar-accuracy learner watched `floor_active` alone and ignored `pv_curtailed` entirely. Result: when the house battery filled up on a bright day and MPPT throttled PV to prevent export (no price-floor block — spot price was perfectly normal), the EV did not start charging and the solar learner saw artificially low actuals and biased its per-hour Solcast factor down.

#### Symptom 1 — EV did not start on battery-full curtailment

User scenario: full midday sun, house battery at 96 % SoC, no price-floor block. The FoxESS inverter throttles PV because the battery has no headroom to absorb more and grid-export would clip against any user-set export limit or the inverter's own internal logic. User plugs in the car. EV controller sees surplus ≈ 0 (because PV is throttled) and stays IDLE.

The v0.36.2 curtailment probe was specifically designed to handle this — synthesise enough demand to lift MPPT, EV draws the freed-up power, real PV catches up. But v0.38.2 had narrowed the trigger gate to `pv_curtailed AND floor_active`, on the rationale that non-price-floor curtailment is "rare 'curtailed for other reasons' cases (grid-operator hard limit, faults) that the EV can't reliably help with anyway". That rationale missed the most common non-floor case: battery-full curtailment, which the EV absolutely can help with — it's the exact mirror of the price-floor case.

#### Symptom 2 — solar learner skewed by curtailed-low actuals

`coordinator.py:992` called `_update_solar_accuracy(..., curtailed=floor_active)` — passing `True` only during price-floor blocks. When MPPT throttled PV for any other reason (battery full, user export limit, transient grid-side issue), the curtailed-low actual reading was fed into the per-hour Solcast factor learner. Over multiple cloudless-but-battery-full days, the learner concluded "Solcast over-estimates" and biased future forecasts downward. Optimiser then planned against under-predicted PV.

### Fix — single change, both sides

`_pv_power_limited_flag` (the inverter's own signal, already read every coordinator tick) is now used as a curtailment indicator in both places.

**EV probe trigger (`_run_ev_controller`, coordinator.py:2780-2820)**:

```python
floor_active = self._current_floor_block is not None
max_soc = int(self._stored.get(
    "battery_max_soc",
    self.config.get("battery_max_soc", DEFAULT_BATTERY_MAX_SOC),
))
battery_near_full = battery_soc >= (max_soc - 2)
if (pv_curtailed
        and (floor_active or battery_near_full)
        and self._ev_probe_started_at is None
        and not probe_cooldown_active):
    self._ev_probe_started_at = now_ts
```

The gate now fires the probe when **either** Solar AI's own price-floor block is open **or** the house battery is at/near `max_soc` (within 2 percentage points). Grid-side faults (where the AC bus would also reject the EV) are still excluded because they typically don't coincide with a full house battery.

**Solar learner curtailed signal (`_async_update_data`, coordinator.py:987-1008)**:

```python
floor_active = self._current_floor_block is not None
mppt_curtailed = self._pv_power_limited_flag
self._update_solar_accuracy(
    current_forecast_w, pv_power_w,
    curtailed=(floor_active or mppt_curtailed),
)
```

Samples are now dropped from learning whenever the inverter reports throttling, regardless of whether a price-floor block is open. Tick-ordering note: `_pv_power_limited_flag` is read once per coordinator update at line ~1468 (after this learning call), so this branch reads the *previous* tick's value — roughly 30 s of latency. Acceptable because MPPT throttling is stable across multiple ticks; the learner only triggers every `LEARNING_TICK_INTERVAL_SECONDS` anyway.

### Behaviour change

| Scenario | Before | After |
|---|---|---|
| Battery full + sunny day + EV plugged in (no price floor) | Probe never fires; EV stays IDLE; curtailed PV wasted | Probe fires; EV starts at min charge within 1-2 ticks (combined with the v0.39.12 race fix); MPPT lifts |
| Price-floor block + EV plugged in (battery any SoC) | Probe fires (unchanged) | Probe fires (unchanged) |
| Pure grid-side fault (battery not full, no floor block) | Probe doesn't fire (unchanged) | Probe doesn't fire (unchanged) |
| Solar learner during battery-full midday | Sample kept → factor biased down → forecast under-predicts | Sample dropped → factor preserved → forecast accurate |

### What does not change

- `EV_CURTAILMENT_PROBE_SECONDS` and the probe state machine — unchanged.
- `EV_CURTAILMENT_PROBE_COOLDOWN_SECONDS` (15-min cool-down after failed probe) — unchanged. Worst-case grid import per failed cycle ≈ 0.29 kWh.
- v0.39.12 race fix (probe bypasses start_window from IDLE) — unchanged; this fix layers on top.
- v0.38.1 drop of strict `battery_near_full` requirement — preserved. v0.38.1 dropped it as a *required* condition; v0.39.15 adds it back as an *alternative* trigger (alongside `floor_active`). The two design rationales coexist cleanly.
- No new constants, no config flow changes, no dashboard YAML changes.

---

## [0.39.14] — 2026-05-26

### Documentation — README "Recent releases" section updated for v0.39.x

The README's "Recent releases" section stopped at v0.38.x. Added a v0.39.x block grouped by theme:

- **Pricing accuracy** (v0.39.6, v0.39.8, v0.39.13) — Strømligning 15-min cache key, DSO tariff Note filter + Energinet 41000, partial-fetch guard
- **EV controller** (v0.39.10, v0.39.11, v0.39.12) — FoxESS-mode backfill, symmetric COOLING entry debounce, curtailment probe / start_window race fix
- **OptionsFlow cleanup** (v0.39.7) — removed obsolete schedule-helper link step
- **Tooling** (v0.39.9) — `deploy.py` path fix
- **Smaller patches** (v0.39.0, v0.39.1, v0.39.2, v0.39.3, v0.39.5) — one-line summaries

No code changes. Documentation only. Manifest bumped per the project's per-push version rule.

### What does not change

- All integration code identical to v0.39.13.
- HA installs already on v0.39.13 see no behaviour change after upgrading to v0.39.14 — the only delta is the README rendered on the HACS / GitHub repo pages.

---

## [0.39.13] — 2026-05-26

### Fixed — partial tariff-schedule fetch could lock the cache onto bad data for 24 hours

The daily tariff-schedule refresh in `coordinator.py` runs two parallel `fetch_tariff_schedule` calls (one for the user's DSO, one for Energinet) plus a feed-in fetch. The result was committed to `self._tariff_schedule` and `self._last_tariff_schedule_refresh = now` regardless of whether either fetch actually returned data. If one side returned an empty `[0]*24` schedule — Datahub rate-limit, transient network blip, anything — the cache silently overwrote the previous good data with the partial result and locked that 24-hour-stale state for a full day.

Observed live: after the v0.39.8 deploy, `sensor.solar_ai_nettarif_denne_time` correctly showed DSO + Energinet + elafgift. Several subsequent restarts (v0.39.9 / .10 / .11 / .12) each triggered a fresh tariff fetch. During one of them, the Energinet side returned empty (rate-limited or similar). The cache was overwritten to DSO-only, and `nettarif_denne_time` dropped to DSO + elafgift only. All downstream sensors that use the manual stack — `sensor.solar_ai_24h_priskort`, the Prissammensætning markdown card on the Priser & Plan tab, the optimizer's manual-stack fallback path — were now reading totals off by the Energinet tariff (or in the priskort's case, deflated).

The breakdown sensor `sensor.solar_ai_indkobspris_opdeling` is unaffected: it reads directly from Strømligning's API, not from `_tariff_schedule`.

### Fix

`coordinator.py` around the tariff-schedule commit: check that BOTH the DSO and Energinet fetches returned non-empty data before overwriting the cache.

```python
dso_ok = any(dso_sched)
energinet_ok = any(energinet_sched)
if dso_ok and energinet_ok:
    self._tariff_schedule = [round(d + e, 4) for d, e in zip(dso_sched, energinet_sched)]
    self._feed_in_tariff_dso = dso_feed_in
    self._feed_in_tariff_energinet = en_feed_in
    self._last_tariff_schedule_refresh = now
else:
    _LOGGER.warning("Tariff schedule fetch partial — keeping previous cache; will retry in ~10 minutes.")
    # Advance refresh timestamp by less than the full TTL so the next
    # retry fires after ~10 min, not 24 h.
    self._last_tariff_schedule_refresh = now - timedelta(
        seconds=TARIFF_SCHEDULE_REFRESH_SECONDS - 600,
    )
```

### Behaviour

| Scenario | Before | After |
|---|---|---|
| Both fetches succeed | Cache committed, fresh for 24 h | Same |
| Either fetch returns zeros | Cache overwritten with partial data, locked 24 h | Previous good cache preserved; retry in ~10 min |
| First-ever startup, one side fails | Cache populated with partial garbage | `_tariff_schedule` stays `[0]*24`; retry in ~10 min. Until first full success, manual-stack readers show zero tariff. Strømligning breakdown sensor is unaffected. |
| Permanent failure (e.g. wrong GLN) | Bad data persists 24 h | Retries every 10 min; manual stack stays at last good cache (or zeros on cold start) |

### What does not change

- `TARIFF_REFRESH_INTERVAL_SECONDS = 3600` (hourly price refresh) — unchanged.
- `TARIFF_SCHEDULE_REFRESH_SECONDS = 86400` (daily schedule refresh) — unchanged for the success path.
- Strømligning breakdown sensor — already reads the API directly, unaffected.
- v0.39.8 DSO Note filter + Energinet `{40000, 41000}` codes — unchanged. This patch is a guard against partial fetch failures, not a re-design of the fetch itself.

### Deploying this also fixes today's bad cache

The deploy includes the HA restart, which clears the in-memory cache and forces a fresh fetch. Datahub is responsive right now (verified live), so the fresh fetch should populate both DSO and Energinet correctly. Expected after restart: `sensor.solar_ai_nettarif_denne_time` returns to ~0.207–0.217 (depending on current local hour and DSO time-of-day rate); priskort buy at the current hour returns to ~0.26–0.28; Prissammensætning markdown card matches.

---

## [0.39.12] — 2026-05-26

### Fixed — curtailment probe and EV start-window raced at T=60 s; EV never started under export-stop + PV-limited

When `binary_sensor.solar_ai_eksport_stop_aktiv` is `on` (Solar AI's price-floor block is open) AND the FoxESS inverter reports PV throttling (holding register 49251 = 1), the EV controller is supposed to fire a 60-second curtailment probe (introduced v0.36.2, gated to floor-block-active in v0.38.2). The probe synthesises EV-demand-shaped solar to lift MPPT — the EV starts drawing, the inverter sees the new sink, MPPT releases the throttle, real PV catches up.

But the EV never actually started. Reason: `EV_CURTAILMENT_PROBE_SECONDS = 60` and `DEFAULT_EV_START_WINDOW_SECONDS = 60` were **equal**, and the probe-expiration check ran in `_run_ev_controller` **before** `_apply_ev_time_window` evaluated the start-window. At T=60+δ s (any non-zero tick jitter), `elapsed > 60` flipped True first → probe ended → synthesised solar was cleared → `target_amps` became 0 → `_apply_ev_time_window` returned 0 → the EV never received an OCPP `SetChargingProfile(6 A)` / `RemoteStartTransaction`. The controller then logged "probe window expired with flag still set — MPPT didn't respond" and entered a 15-minute cool-down before retrying. From the outside, the symptom looked like the probe feature was missing or broken.

### Root cause

The probe logic (v0.36.2) and the anti-flap start_window (v0.26.0) were written and tested in isolation. The coupling — start_window requires sustained synthesised surplus that lasts longer than the probe window — was never traced. The misleading log message hid the bug.

### Fix

`_apply_ev_time_window` accepts a new `probing` keyword. When `probing=True` and the EV is idle, the start_window is bypassed and `target_amps` is returned directly. The probe is itself a confidence signal — it only fires under two strict, simultaneous conditions (inverter PV-limited flag set + Solar AI price-floor block open), so the anti-flap protection is unnecessary in this path.

```python
if self._ev_last_amps == 0:
    if probing:
        # Bypass start_window — probe is the confidence signal.
        return target_amps
    # ... existing start_window logic unchanged
```

The single call site in `_run_ev_controller` now passes `probing=probing` (the existing local variable already set by the probe-state machine at lines 2769-2810).

### Behaviour change

| Scenario | Before | After |
|---|---|---|
| Probe fires, EV idle, PV mode | After 60 s race: probe expires → synthesised solar disappears → EV stays IDLE → 15-min cool-down armed. Repeats. | Probe-fire tick: `SetChargingProfile(6 A)` + `RemoteStartTransaction` sent. EV starts drawing within seconds. MPPT has the full 60 s probe window to respond. |
| Probe fires, EV already charging | No change | No change |
| Normal PV start (no probe) | start_window protection unchanged | start_window protection unchanged |
| Probe ends with MPPT having lifted | n/a (EV never started) | Real PV continues driving target; controller stays charging. |
| Probe ends without MPPT lifting | n/a | v0.39.11 entry debounce (10 s) → v0.38.3 stop_window (180 s) → confirmed stop. Worst-case grid import per failed probe attempt ≈ 250 s × ev_min_charge_kw ≈ 0.29 kWh (matches the magnitude estimated by the existing comment at coordinator.py:2735). Cooled down for 15 min before retry. |

### Sites changed

`coordinator.py`:
- `_apply_ev_time_window` signature: new `probing: bool = False` kwarg + docstring section.
- Idle-start branch: bypass block at top of the `ev_last_amps == 0` path.
- Call site at line 2859: passes `probing=probing` (probe state already tracked at lines 2769-2810).

No new constants. No config changes. No dashboard YAML changes.

### What does not change

- `EV_CURTAILMENT_PROBE_SECONDS = 60` and the probe state machine — unchanged.
- `start_window` / `stop_window` user-configurable values — unchanged.
- v0.39.11 cooling-entry debounce — unchanged.
- v0.38.3 stop-recovery guard — unchanged.
- v0.39.10 FoxESS backfill for `ev_charging_now` / `ev_charging_solar` — unchanged.

---

## [0.39.11] — 2026-05-26

### Fixed — EV controller state flapped CHARGING ↔ COOLING on borderline surplus

When solar surplus was hovering near the minimum charge threshold (`ev_min_charge_kw`, e.g. 4.14 kW for 3-phase 6 A) with typical variable-cloud noise of 50-100 W, the dashboard reported the EV state oscillating between `CHARGING` and `COOLING` every 20-30 seconds. Verified from `sensor.solar_ai_ev_status` history: 50+ state transitions over 30 minutes while `target_amps` and `last_commanded_amps` were both stuck at 6 the entire time — i.e. the charger never actually stopped, the state name was the only thing flipping.

### Root cause — asymmetric debouncing

`_apply_ev_time_window` had a debounce in only one direction:

| Direction | Behaviour |
|---|---|
| CHARGING → COOLING | **Immediate.** First single tick of `target_amps == 0` set `_ev_surplus_below_min_since_ts = now`, which `_ev_telemetry` reads to flip the state name. |
| COOLING → CHARGING | **10 s sustained recovery required.** v0.38.3 added `EV_STOP_RECOVERY_SECONDS = 10` to prevent the inverse flap (single tick above min during COOLING). |

So a single below-min tick during normal charging dropped the state into COOLING; 10 s of sustained recovery dropped it back. With surplus crossing the threshold every 10-20 s, the state name flapped at exactly that cadence while the charger drew 6 A continuously.

### Fix — symmetric entry debounce

Added `EV_COOL_ENTRY_SECONDS = 10` (mirror of `EV_STOP_RECOVERY_SECONDS`). When `target_amps == 0` and the EV is charging (`ev_last_amps > 0`) and the stop timer hasn't already armed, we now require the surplus to remain below min for `EV_COOL_ENTRY_SECONDS` of sustained ticks before setting `_ev_surplus_below_min_since_ts`. During the debounce window, state stays `CHARGING` and the EV continues drawing at `ev_last_amps`.

New instance attribute `_ev_cool_entry_ts` tracks the first below-min tick. Cleared on any above-min recovery while the EV is still in the pre-COOLING phase, on plug-in, on mode change, and on confirmed COOLING entry. Mirrors the lifetime of the v0.38.5 `_ev_arm_drop_since_ts` field but in the opposite direction.

### Behaviour change

| Scenario | Before | After |
|---|---|---|
| Surplus oscillates ±50 W around min, total time above ≥ 50 % | CHARGING ↔ COOLING flap every 10-20 s; EV draws at 6 A throughout | State stays `CHARGING`; EV draws at 6 A throughout |
| Genuine cloud passes (surplus < min for 30 s) | COOLING from T=0, stops at T=180 s | COOLING from T=10 s (after entry debounce), stops at T=190 s |
| Brief surplus drop during charging (< 10 s) | Single COOLING tick visible in state history | No state change |

Net effect: cosmetic flap eliminated. Actual stop behaviour delayed by `EV_COOL_ENTRY_SECONDS` = 10 s in the worst case (1.06 % of the 180 s stop window — not significant). No change to start_window, stop_window, or recovery logic.

### Sites changed

1. `const.py` — new `EV_COOL_ENTRY_SECONDS = 10` constant with doc-comment explaining the rationale.
2. `coordinator.py` — new `_ev_cool_entry_ts` instance attribute; entry-debounce block in `_apply_ev_time_window`; reset of the new field on plug-in, mode change, and the three exit paths.

### What does not change

- `EV_STOP_RECOVERY_SECONDS = 10` (the v0.38.3 recovery guard) — unchanged.
- `start_window` / `stop_window` (user-configurable in OptionsFlow) — unchanged.
- Actual OCPP commands sent to the charger — same as before.
- All other v0.39.10 / v0.39.9 / v0.39.8 fixes — unchanged.

---

## [0.39.10] — 2026-05-26

### Fixed — `ev_charging_now` and `ev_charging_solar` were hardwired False in FoxESS-only mode

Both flags were computed by walking `loadpoints` (the EVCC `/api/state` `loadpoints` array). In **FoxESS-only mode** there is no EVCC poll, so `loadpoints = []` and `any(...)` returns `False` regardless of what the EV is actually doing. Two visible effects:

1. **`binary_sensor.solar_ai_ev_oplader_solenergi` ("EV på solenergi") was permanently `off`** for FoxESS-only users even while the embedded OCPP server was actively serving a PV-mode charging session. The indicator users rely on to see "EV is absorbing curtailed solar / export-blocked surplus" never lit up.
2. **The optimizer's `should_export` guard ("don't fight EVCC: if EV is fast-charging, hold the battery for it") was never engaged.** Without `ev_charging_now`, the optimizer could decide to export the battery while the EV was simultaneously fast-charging from the grid. Net effect: the battery's stored energy could be exported at sell prices while grid power was used to charge the EV at higher buy prices. Magnitude depends on the user's actual usage of FULL / PV+battery modes.

The same defect class was fixed for `ev_charge_power_w` in v0.28.0 (the v0.28.0 fix added a backfill from the embedded OCPP server). That backfill was never extended to these two flags.

### Sites fixed

`coordinator.py:885-913` — added a single backfill block right after the loadpoints-based computations. When `loadpoints` is empty AND the OCPP draw is above the configured threshold, set the appropriate flag based on `_ev_effective_mode` (the controller's resolved active mode — accounts for `scheduled` mode resolution since v0.36.0):

| `_ev_effective_mode` | Flag set | Why |
|---|---|---|
| `pv` | `ev_charging_solar` | Pure surplus — same as EVCC `pv` mode |
| `pv_battery` | `ev_charging_now` | Uses house battery — same "hold the battery for the EV" rationale as EVCC `minpv` |
| `full` | `ev_charging_now` | Fast charge from grid — like EVCC `now` |
| `locked` | neither | Not charging |

### Behaviour changes for existing users

- FoxESS-only users will now see `binary_sensor.solar_ai_ev_oplader_solenergi` correctly toggle on/off while charging on PV.
- FoxESS-only users in PV+battery or Full mode will see the optimizer correctly suppress battery export while the EV is drawing. PV-only mode users see no behaviour change from the optimizer side.
- EVCC / Hybrid mode users see no change at all (the loadpoints path runs unmodified).

### What does not change

- No dashboard YAML changes. Dashboard is at v0.39.9 state.
- `deploy.py` unchanged.
- All other v0.39.9 fixes (15-min Strømligning cache, OptionsFlow cleanup, tariff filter, dashboard path) remain in place.

---

## [0.39.9] — 2026-05-26

### Fixed — `deploy.py` read from a stale legacy YAML and could destroy the live dashboard

`deploy.py`'s `DASHBOARD_YAML` constant pointed at `dashboard/battery_arbitrage_dashboard.yaml` — a backward-compatibility mirror that was supposed to track `dashboard/dashboard_da.yaml` but had silently drifted to a 1-view stale state. Every routine deploy (including any `--dashboard-only` call) pushed the stale file over the live Lovelace storage. Users editing `dashboard_da.yaml` (the file the README documents) had their edits ignored and risked having their live dashboard overwritten with the 1-view stub on the next deploy.

The v0.39.8 release tarball shipped to GitHub also contained the stale file. Anyone deploying v0.39.8 fresh with the default `deploy.py` mode would have destroyed their dashboard.

### Sites fixed

1. `deploy.py` — `DASHBOARD_YAML` repointed to `dashboard/dashboard_da.yaml` (the canonical Danish dashboard, documented in README).
2. `dashboard/battery_arbitrage_dashboard.yaml` — deleted. The README has documented `dashboard_da.yaml` and `dashboard_en.yaml` as the canonical files for some time; the legacy mirror was a footgun.

### Three dashboard improvements (originally drafted for v0.39.8, lost in the deploy mishap, now re-applied)

These were added to `dashboard_da.yaml` earlier in the session but never landed live because the deploy pushed from the wrong file:

- **Energy-flow card no longer double-counts EV in `total_out`.** Both Oversigt and EV / OCPP energy-flow markdown cards now compute `house = max(load - ev, 0)` (where `load = sensor.foxessmodbus_load_power` is the inverter's total house-side reading, which includes the EV) and use `house` for the "Forbrug" row + the outbound total. The "Forbrug" row is renamed to "Forbrug (ekskl. EV)" to make the exclusion explicit.
- **Conditional export-stop chip on EV / OCPP tab.** A `mushroom-template-card` wrapped in a `conditional` block now appears at the top of the EV / OCPP tab whenever `binary_sensor.solar_ai_eksport_stop_aktiv = on`. Shows the floor price that triggered the block, the activation time, and the spot price at block start. Hidden when export is allowed.
- **EV charge schedule cards on EV / OCPP tab.** The four native v0.38.0 schedule slots (`switch.solar_ai_skema_N_aktiveret`, `select.solar_ai_skema_N_tilstand`, `time.solar_ai_skema_N_starttid/sluttid`) now have dedicated cards: a "Planlagt opladning" summary markdown table at the top followed by four `entities` cards (Skema 1+2 side-by-side, Skema 3+4 side-by-side). Set the EV mode to `Scheduled` to use them.

### Why this came up

`deploy.py` had been pointing at the legacy file since the v0.21.x dashboard reorganisation. The dual-file scheme worked as long as a maintainer remembered to keep them in sync; once that broke, the script silently kept pushing the stale version. The destruction wasn't noticed earlier because the two files had been mostly identical until the recent (v0.36-v0.39) live dashboard work was never mirrored back to either file in the repo.

### What does not change

- `dashboard/dashboard_en.yaml` is unaffected. UK users still import the English version manually.
- Integration code (sensors, optimiser, OCPP server, EV controller) is unchanged from v0.39.8.

---

## [0.39.8] — 2026-05-26

### Fixed — manual-stack network tariffs were both over-included (DSO) and under-included (Energinet)

The `_tariff_schedule[h]` value that feeds the manual price stack (used by `sensor.solar_ai_nettarif_denne_time`, the 24h price chart, and as the fallback when Strømligning data is unavailable) was being assembled incorrectly in two ways that partially masked each other.

#### Bug 1A — DSO over-inclusion: all tier bands summed instead of just the residential one

Danish DSOs publish multiple parallel tariff records on the same day for different customer tiers — Dinel publishes 7 today: tier-A high/low (large industrial), tier-B spreed/high/low (small industrial), tier-C <100 / >100 (residential). Solar AI's existing filters (`require_all_prices=True` + `require_varying_prices=True`) kept all 7 because each tier has a complete 24-hour profile with varying prices. The "identical-profile" dedupe only collapsed C<100 and C>100 (which have the same prices), leaving 6 distinct profiles summed into a single schedule. A residential customer ended up paying for all four bands they don't actually pay for.

Verified against the live Datahub API for Dinel: old code returned the sum of six bands; the correct value is Nettarif C time only.

#### Bug 1B — Energinet system tariff omitted

`ENERGINET_TARIFF_CODES` only included code `40000` (Transmissions nettarif, ~0.043 DKK/kWh). It missed code `41000` (Systemtarif, ~0.072 DKK/kWh), which is a separate flat hourly rate every Danish residential consumer pays. The Energinet contribution to the manual stack was roughly half what it should have been. Strømligning's breakdown lists them as two separate components (`transmission.netTariff` + `transmission.systemTariff`).

#### Net effect

Combined tariff at hour 10 today, before and after:

| Source | DSO | Energinet | Combined |
|---|---|---|---|
| OLD code | 0.293 (6 bands) | 0.043 (40000 only) | 0.336 |
| **v0.39.8 fix** | **0.0923** (Nettarif C only) | **0.115** (40000 + 41000) | **0.2073** |
| Strømligning truth | 0.0923 | 0.115 | 0.2073 |

The two bugs partially cancelled — overstated DSO + missing Energinet system tariff. The dashboard markdown card on Priser & Plan still showed an inflated all-in price (0.468 vs the true 0.325 for the current 15-min slot).

### Sites fixed

1. `tariffs.py` `fetch_tariff_schedule` — added optional `note_substring` parameter. When provided, only records whose `Note` field contains the substring (case-insensitive) are included.
2. `coordinator.py` — DSO query now passes `note_substring="Nettarif C"` (the standard Danish term for the residential time-of-use band, used consistently across the 7 supported DSOs).
3. `const.py` — `ENERGINET_TARIFF_CODES` widened from `{"40000"}` to `{"40000", "41000"}`. Comment updated to enumerate the codes deliberately excluded.

### Customer-tier assumption

The "Nettarif C" filter assumes the user is on the residential C-time band — the standard for ~98% of Danish households and the only DSO tariff residential customers can be on. Tier-A or tier-B users (small/large industrial connections, very rare for HACS installs) would need a future tier-picker in OptionsFlow; not addressed in this patch.

### What does not change

- Strømligning mode is unaffected — the breakdown sensor and the optimizer's `_compute_buy_price` already read from the Strømligning API directly when in `stromligning` mode (since v0.39.5 + v0.39.6).
- Octopus mode (UK) is unaffected.
- The `sensor.solar_ai_24h_priskort` chart still uses the manual stack regardless of buy-price mode. Now that the manual stack is correct, the chart's numbers will match Strømligning for users on either mode. Routing the chart through `_compute_buy_price` for a single source of truth is a separate cleanup.

---

## [0.39.7] — 2026-05-26

### Fixed — leftover OptionsFlow step still asked users to create `schedule.*` helpers

v0.38.0 moved EV charge schedules into the dashboard (native `skema_1..4` entities — `select`/`switch`/`time`/`sensor` per slot, edited directly on the EV / OCPP tab). The OptionsFlow step that asked users to create HA schedule helpers in Settings → Helpers → Schedule and link them per EV mode was supposed to be removed at the same time, but the cleanup was never done. Users opening Configure → OCPP Settings landed on the obsolete "EV-opladningsplaner (v0.36.0)" step before they could reach the entity-mapping step.

### Sites fixed

1. `config_flow.py` — `async_step_ev_schedules` method removed. `async_step_ocpp_settings` now routes directly to `async_step_entities`.
2. `config_flow.py` — unused imports for `CONF_EV_SCHEDULE_LINKS`, `CONF_EV_SCHEDULED_FALLBACK_MODE`, `DEFAULT_EV_SCHEDULED_FALLBACK_MODE`, `EV_SCHEDULE_LINKS_MAX` dropped.
3. `translations/en.json`, `translations/da.json`, `strings.json` — `ev_schedules` step entry removed.

### What does not change

- The legacy `CONF_EV_SCHEDULE_LINKS` data in entry.data is **preserved**. `coordinator.py` still reads it once at setup for one-time migration of pre-v0.38.0 installs (see lines 604–662). New installs and already-migrated installs are unaffected; the migration is idempotent (gated on `"ev_schedules" not in self._stored`).
- Native dashboard schedule entities (`select.solar_ai_skema_N_tilstand`, `switch.solar_ai_skema_N_aktiveret`, `time.solar_ai_skema_N_starttid`, `time.solar_ai_skema_N_sluttid`, `sensor.solar_ai_skema_N`) are unchanged.

---

## [0.39.6] — 2026-05-26

### Fixed — Strømligning cache collapsed 15-min slots to a single hourly value

The cache key in `stromligning.fetch_prices` aligned every entry to the hour boundary instead of the 15-min boundary. Strømligning publishes prices at 15-min resolution (each entry carries `resolution: "15m"`), so for any given hour the four quarter-hour entries all hashed to the same key — last-write-wins, leaving only the `:45` quarter in the cache.

Two downstream effects:

1. **Optimizer plan was priced wrong on every intra-hour slot.** The DP loop iterates at 15-min resolution and calls `_compute_buy_price(slot_start_dt=...)` for each quarter. With the cache collapsed, all four quarters in a given hour received the same price — the `:45` quarter's value — even when the actual `:00`/`:15`/`:30` prices were several times higher. Charge/export decisions were made against this flattened view.
2. **Buy-price-breakdown sensor showed the `:45` quarter's price as the "current hour" value.** This is what surfaced the bug — the sensor reported the price of the hour's last quarter while the user's retailer page showed the early quarters of that hour.

### Sites fixed

1. `stromligning.py` `fetch_prices` — canonical cache key now uses `(minute // 15) * 15` instead of `minute=0`. Up to 4 entries per hour are stored under distinct keys.
2. `coordinator.py` `_compute_buy_price` (Strømligning branch) — lookup key built at 15-min resolution. Falls back to an hour-aligned key when the 15-min lookup misses, which handles products/dates where Strømligning returns hourly entries.
3. `sensor.py` `BatteryArbitrageBuyPriceBreakdownSensor._current_stromligning_entry` — same 15-min lookup + hour-aligned fallback. The breakdown sensor now updates four times per hour with the active quarter's components.

### Root cause

The minute collapse was introduced in v0.39.1 as a side-effect of the cache-key format-normalisation patch (which corrected a real bug — `+00:00` vs `.000Z` mismatch causing every lookup to miss). The format normalisation did not require dropping the minute resolution; that was a fingertips error. Doc-comments in all three sites now state the 15-min resolution contract explicitly so the next refactor doesn't strip it again.

### What does not change

- Strømligning cache TTL (24 h) is unchanged.
- Manual-stack and Octopus buy-price paths are unchanged.
- The 24-hour price chart (`sensor.solar_ai_24h_priskort`) uses a different code path (EDS spot + manual stack); not affected by this fix.

### Upgrade behaviour

Cache is in-memory and cleared on HA restart. After deploying v0.39.6, the first coordinator update repopulates the cache under the new (15-min) keys. No migration needed.

---

## [0.39.5] — 2026-05-25

### Fixed — Strømligning buy-price components were always read at the wrong nesting level

The live Strømligning API returns entries shaped like:

```jsonc
{
  "date": "2026-05-25T16:00:00.000Z",
  "price":   { "value": 0.909441, "total": 1.136801, "vat": 0.22736, "unit": "kr/kWh" },
  "details": { "electricity": {...}, "surcharge": {...},
               "transmission": { "netTariff": {...}, "systemTariff": {...} },
               "electricityTax": {...}, "distribution": {...} }
}
```

Three sites in the codebase indexed `entry["price"]["price"]["total"]` (two levels of `price`) and `entry["price"]["details"]` instead of `entry["details"]`. The KeyErrors were silently swallowed by surrounding `try/except` blocks, and every read fell through to the manual fallback or default 0.0. Result: the buy-price-breakdown sensor showed `mode=stromligning` with all components 0.0; the coordinator used the manual stack despite the cache being correctly populated; arbitrage decisions used wrong buy prices.

The wrong nesting has been in the code since Strømligning support was introduced (v0.29.0 / v0.35.1).

### Sites fixed

1. `coordinator.py` `_compute_buy_price` (Strømligning no-overrides branch): `entry["price"]["price"]["total"]` → `entry["price"]["total"]`
2. `sensor.py` `BatteryArbitrageBuyPriceBreakdownSensor.native_value`: same fix
3. `stromligning.py` `get_price_details`:
   - `details = price.get("details")` → `details = entry.get("details")`
   - `inner = price.get("price")` → removed; `total = price.get("total")`, `ex_vat = price.get("value")`

### How this relates to v0.39.1

v0.39.1's cache key normalisation was a defensive improvement (it makes the integration robust against ISO format variations from the API). It didn't fix the buy-price bug because the bug wasn't in the cache key path — it was in the reader paths. Both changes are kept: the cache is correctly normalised AND the readers now use the right nesting.

---

## [0.39.3] — 2026-05-25

### Fixed — UnboundLocalError in v0.39.0 auto-Full call

The v0.39.0 commit added a call to `_maybe_auto_full_negative_price` that referenced `current_buy_price` — a variable that is only defined inside a later grid-charge conditional block in `_async_update_data`. On code paths that didn't enter that block, the variable was undefined and the coordinator threw `UnboundLocalError`, putting the integration in `setup_retry` loop.

Caught during the staged-and-tested cycle before the public push — no GitHub release was made with the broken v0.39.0 / v0.39.1 / v0.39.2 in it. Live HA was briefly in `setup_retry` until v0.39.3 landed.

Fix: use `buy_price_next_slot` instead — same semantic value (the all-in buy price for the current/next slot), defined unconditionally at line ~880 in both the `if grid_slots:` and `else:` branches.

### Internal
- One-line change to `_async_update_data` swapping the variable name.
- Inline comment marks v0.39.3 fix so future readers see the bug-and-fix context together.

---

## [0.39.2] — 2026-05-25

### Added — `binary_sensor.solar_ai_eksport_stop_aktiv` for the EV/OCPP tab

A live indicator that the solar export floor block is currently open — i.e. Solar AI has dropped the export limit register (46616) to 25 W because the live export price is at or below the user's configured `min_export_price`. Useful for dashboard chips that tell the user at a glance "your panels are being clipped right now".

- **state**: `on` when `_current_floor_block is not None`, else `off`
- **attributes**:
  - `since` — ISO timestamp the current block opened
  - `floor` — the price floor that triggered it (DKK/kWh)
  - `price_at_start` — the export price when the block opened (DKK/kWh)

### Internal
- 4 new keys on the coordinator's data dict: `export_stop_active`, `export_stop_start_ts`, `export_stop_floor`, `export_stop_price_at_start`. All derived from existing `_current_floor_block` state — no new internal state.
- New entry in `BINARY_SENSORS` tuple in `binary_sensor.py`. Translation keys in en + da.
- Dashboard chip on the EV/OCPP tab to ship as a Lovelace push (separate from the integration code).

---

## [0.39.1] — 2026-05-25

### Fixed — Strømligning cache lookups always failed silently

The `buy-price-breakdown` sensor (`sensor.solar_ai_indkobspris_opdeling`) reported `mode = stromligning` with all per-component attributes (`spot`, `surcharge`, `net_tariff`, `system_tariff`, `distribution`, `elafgift`) at 0.0 and the state coming from the manual-stack fallback. Concretely on a DK install, the dashboard read about twice `sensor.stromligning_current_price_vat` — Solar AI was using the wrong buy price for arbitrage decisions.

Root cause: `stromligning.py fetch_prices` stored each entry under the API's `entry.date` field as-is. Strømligning's API returns timestamps in `"2026-05-20T07:00:00+00:00"` ISO format. The lookups in `_compute_buy_price` (coordinator) and `_current_stromligning_entry` (breakdown sensor) both use `"%Y-%m-%dT%H:%M:%S.000Z"` format. **Mismatch on every slot.** Every lookup silently returned None, every call fell back to the manual stack. Bug was present since v0.35.1 when Strømligning support was introduced.

### Fix

Normalise the storage key in `fetch_prices` to UTC hour-aligned `.000Z` format — matches the lookup format regardless of which ISO variant the API uses. No callers touched, no behavior change other than "lookups now succeed".

### Internal
- ~10 lines added to `stromligning.py`. Existing imports of `datetime`, `timezone` reused.
- Unparseable date fields are skipped with a debug log instead of crashing.

---

## [0.39.0] — 2026-05-25

### Added — Auto-Full on negative buy price (opt-in)

When enabled, the integration automatically promotes the EV master mode to **Full** during negative-price periods and reverts to the previous mode when the price-floor block closes. Designed for the specific situation where:

1. The buy price drops to or below 0 DKK/kWh — you're being paid to import
2. The export floor block is active — solar is being clipped because price is below your `min_export_price`
3. Free grid + wasted PV simultaneously — both reasons to charge the EV as hard as possible

### Behaviour

| Direction | Trigger |
|---|---|
| **Switch to Full (auto)** | Opt-in switch ON *AND* EV plugged in *AND* master mode ≠ Full *AND* `buy_price ≤ 0` sustained for `AUTO_FULL_DEBOUNCE_SECONDS` (5 min) |
| **Switch back (auto)** | Price-floor block transitions from active → inactive (export price rises back above `min_export_price`) |

The pre-promotion mode is stashed and restored on the revert. If you were in PV, you go back to PV. If Scheduled, back to Scheduled. The revert trigger is the floor-block-close edge rather than buy-price-going-positive — it's a single discrete signal Solar AI already tracks, no zero-crossing noise.

### Safety measures

1. **Opt-in.** New switch `switch.solar_ai_auto_full_paa_negativ_pris` — default OFF. Backwards-compatible.
2. **Manual override wins.** If you manually change the master mode while auto-Full is active, the auto state clears and stays cleared until the next negative-price event.
3. **EV unplug resets.** Disconnecting clears the auto state. Next plug-in starts clean.
4. **Verbose logging.** Every transition logs at INFO level so the logbook tells you what Solar AI did and why.

### Known trade-off

If the buy price goes briefly positive (e.g. +0.02 DKK/kWh) while the floor block is still active, you stay in Full mode and pay full price for grid import. Worst-case ~0.24 DKK/hour. Acceptable for the simplicity of the trigger.

### Internal
- `CONF_AUTO_FULL_ON_NEGATIVE_PRICE` config key, `AUTO_FULL_DEBOUNCE_SECONDS = 300`.
- New coordinator state: `_ev_auto_full_active_since_ts`, `_ev_pre_auto_full_mode`, `_ev_neg_price_seen_since_ts`, `_ev_prev_floor_block_active`.
- New method `_maybe_auto_full_negative_price` called once per main update tick after the floor state has been updated.
- `set_ev_mode` accepts a private `_from_auto_full=True` flag so the coordinator's own auto-promotion calls can be distinguished from user-triggered mode changes — manual overrides clear the auto state.
- `BatteryArbitrageAutoFullSwitch` entity in `switch.py`.

---

## [0.38.5] — 2026-05-25

### Fixed — EV start-window no longer resets on noise blips below min

The mirror image of v0.38.3. The stop-window bug was: a brief blip *above* min reset the stop timer, so the EV could never actually stop. The start-window bug is the same shape on the other side: a brief blip *below* min reset the start timer, so the EV could never actually start on borderline surplus.

Observed scenario: master mode PV, surplus hovering at ~4.0–4.3 kW around the 4.14 kW (6 A) minimum. Cloud-flicker took surplus below 4.14 for one tick every 30–60 s. Each dip cleared `_ev_surplus_above_min_since_ts`, so the 60-second start-window timer never accumulated. EV stayed idle for hours. User had to manually switch to Full to force charging.

### Changes

- New constant `EV_START_DROP_TIMEOUT_SECONDS = 10`. Mirrors `EV_STOP_RECOVERY_SECONDS` from v0.38.3.
- New state field `_ev_arm_drop_since_ts: datetime | None`. Tracks "first tick we saw below-min while idle with a start timer running".
- `_apply_ev_time_window` idle-AND-below-min branch: instead of immediately clearing the start timer, require `EV_START_DROP_TIMEOUT_SECONDS` of sustained below-min before clearing. Brief blips keep the timer accumulating; genuine drops clear it.
- The "want to charge while idle" branch clears `_ev_arm_drop_since_ts` (recovery acknowledged).
- Hygiene resets in the EV plug-in event and the non-PV-mode early-return.

### Trade-offs

- The 10 s threshold is symmetric with v0.38.3 — no asymmetry between starting and stopping.
- Genuine sustained drops (clouds rolling in for real, EV cable swap, sun setting) still reset the timer correctly within 10 s. No regression for the "surplus genuinely dropped" path.

---

## [0.38.4] — 2026-05-25

### Fixed — Intra-hour solar correction no longer poisoned by export-floor curtailment

The v0.28.6 short-term solar learner (compares actual PV to Solcast in 15-min slots, computes a rolling ratio over the last 4 slots, applies with 2-hour linear decay) had no guard against the solar export floor. When the user's `min_export_price` is crossed and Solar AI drops the export limit to 25 W, the inverter clips PV to match local load. The learner reads actual=1 kW vs forecast=8 kW, computes ratio=0.125 (clamped to 0.3), and that bad ratio drives the rolling factor for up to 2 hours after the floor closes. The "justeret 24h" / "justeret 6h" forecasts then read ~30% of raw for the rest of the afternoon on otherwise-normal days.

The v0.30.1 fix only filtered the per-hour accuracy learner. The intra-hour learner was missed.

v0.38.4 extends the filter: any 15-min slot in which `_current_floor_block is not None` for at least one tick is discarded at rollover. Its residual is not appended to the ring buffer, and `_st_solar_factor` keeps the last valid value computed from non-curtailed slots. The forecast adjustments resume normally once the floor closes and a fresh clean slot completes.

### New
- `coordinator._st_solar_floor_seen_during_slot: bool` — sticky per-slot flag.
- `coordinator._st_solar_last_curtailed_skip_iso: str | None` — diagnostic timestamp of the most recent skipped slot, exposed on the data dict as `solar_short_term_last_curtailed_skip` so the dashboard / logbook can confirm the filter is firing.
- INFO-level log entry on each skip: `Short-term solar correction: skipping slot HH:MM — solar export floor was active …`

### Trade-off

A few times a year, midday floor blocks during sunny low-price periods will discard up to ~8 slots of learning data. Acceptable — the alternative (factor stuck at 0.3 for 2 hours after the floor closes) was significantly worse.

---

## [0.38.3] — 2026-05-25

### Fixed — EV stop-window no longer resets on noise blips above min

Observed: a car had been plugged in for 30 minutes drawing ~3.9 kW (the 6 A OCPP minimum) entirely from solar — but the dashboard sensors read `target_kw = 0`, `ev_status = COOLING`, `reason = "stoppet"`. The car was physically charging the whole time while Solar AI's state machine thought it was perpetually "about to stop".

Root cause — two issues:

1. **Stop timer cleared on a single tick of recovery.** The anti-flap window for stopping (`stop_window_seconds`, default 180 s) was intended to absorb cloud-flicker on the surplus signal. But the implementation cleared `_ev_surplus_below_min_since_ts` the moment surplus crossed *briefly* above min — even for a single 10-second tick. When the EV is drawing close to min on borderline surplus, the surplus oscillates by 50–200 W. Each oscillation cleared the stop timer, so the 180 s window never completed and the charger held at min indefinitely. From the user's perspective the car was charging fine; from Solar AI's perspective it was always "in the process of stopping but never quite there".

2. **Misleading status during the hold.** While in this state, the controller was actively sending the last-commanded amps (e.g. 6 A) to the charger every tick — but `target_kw`, `target_amps`, and the `reason` sensor all reported as if the EV were stopped. `last_commanded_amps = 6` was the only sensor telling the truth.

### Changes

- **`_apply_ev_time_window` requires sustained recovery before clearing the stop timer.** New constant `EV_STOP_RECOVERY_SECONDS = 10`. When charging with a pending stop, surplus must hold above min for ≥ 10 s before the cool-down resets. Brief noise blips no longer interrupt the count-down.
- **Telemetry reflects reality during cool-down hold.** When `final_amps > 0` while `target_kw == 0` (the cool-down-holding case), `reported_target_kw` is overridden to the actual commanded power and `reason` becomes "PV: overskud N.N kW < min — oplader fortsætter ved minimum (X.X kW) i nedkøling (Ns)". The dashboard now matches the physical state of the charger.

### Internal
- One-line clamp + extra branch in `_apply_ev_time_window`.
- Reason / target_kw override at the end of `_run_ev_controller`.

---

## [0.38.2] — 2026-05-25

### Changed — Curtailment probe now only fires during price-floor blocks

The probe trigger gains a third condition: `_current_floor_block is not None` (Solar AI's existing flag for "price is below the user-configured minimum export floor right now and Solar AI has dropped the export limit to 25 W").

Before: probe fired whenever the inverter reported PV curtailment (reg `49251 = 1`), regardless of the underlying cause. That caught the bread-and-butter case (battery full while the price-floor block was open) plus a handful of rare edge cases (grid-operator hard limits, frequency-response events, inverter faults).

After: probe fires only when curtailment AND the price-floor block is open. The rare cases are skipped — they were a few hours per year at most on typical residential installs, and the probe couldn't reliably help with grid-operator limits anyway (MPPT can't lift past a hard cap).

What this buys: 1:1 correlation between "EV started on a kick-in" and "Solar AI's price-floor logic is currently active". Easier to reason about, easier to debug, and exactly matches what the user actually wants the feature to do.

In-flight probes are unaffected if the floor closes mid-probe — the existing window-expiry / flag-clears end conditions still apply. No stuttering when the price hovers near the floor.

### Internal
- Single-line condition added to the v0.38.1 probe trigger in `_run_ev_controller`.
- Log message updated to mention the floor-block precondition.

---

## [0.38.1] — 2026-05-25

### Fixed — Curtailment probe now triggers on car-swap and post-cloud restart

Two observed cases where the v0.36.2 curtailment probe failed to start the EV even though the inverter was reporting active PV curtailment (reg `49251 = 1`):

1. **Car swap mid-curtailment** — Car 1 charges through a successful probe, finishes, gets unplugged. A few seconds later Car 2 is plugged in. The battery had drifted from 100% down to ~97.5% during the brief gap while covering house load. The probe's `battery_near_full = soc ≥ max − 2 %` precondition (98% with default max 100%) failed, so the probe didn't fire, and Car 2 stayed at 0 A even though MPPT was still curtailed and there was free PV to extract.

2. **Cloud-then-sun restart** — Car charging from a probe-lifted MPPT. Clouds roll in, surplus drops, stop-window (180 s) stops the EV. Over the following 20–30 min of cloud the battery drops ~3 % covering house load. Sun returns, MPPT curtails again, but `battery_near_full` is now False (97% vs ≥ 98% required) — probe blocked, EV stayed idle.

In both cases the user's workaround was to flip the master mode to PV+Battery (which bypasses the surplus calc and uses the battery to gap-fill), then back to PV-only once MPPT had lifted.

### What changed

- **Dropped `battery_near_full` from the probe trigger.** Probe now fires whenever the PV-limited flag is set and the EV is plugged in. The safety net (180 s stop-window) backs out wrong probes within minutes at a worst-case cost of ~0.07 kWh grid import. The original gate was added in v0.36.2 to avoid probing during grid-operator-imposed curtailment that the EV can't help with — point 2 below replaces that protection.

- **Added a cool-down for failed probes.** When a 60 s probe expires with the flag still set (MPPT didn't respond — typically grid-operator hard limit, not the price-floor case), the controller waits `EV_CURTAILMENT_PROBE_COOLDOWN_SECONDS = 900` (15 minutes) before re-probing. Caps wasted grid import to at most ~0.07 kWh per 15 min in pathological cases.

- **Cool-down clears on EV disconnect.** A failed probe earlier in the day no longer blocks Car 2's plug-in from probing legitimately. Each new session is a fresh start.

- **Successful probe clears the cool-down too.** A flag-cleared probe means MPPT did lift, so any prior failure was specific to an earlier set of conditions; don't keep punishing the new state.

### Internal
- New state field `_ev_probe_cooldown_until: datetime | None` on the coordinator.
- New constant `EV_CURTAILMENT_PROBE_COOLDOWN_SECONDS = 900` in `const.py`.

---

## [0.38.0] — 2026-05-24

### Changed — EV scheduling moved entirely into the dashboard (native model)

The v0.36.0 Phase A scheduling required users to create `schedule.*` helpers in Settings → Helpers, then link them in the Configure flow, then flip the master mode to `Scheduled`. Every time-range edit took a Settings → Helpers detour. The v0.37.0 `add_schedule_slot` service that tried to create helpers programmatically required a HA restart to surface them on installs where the schedule integration was dormant. Both were friction.

v0.38.0 drops the dependency on HA's `schedule.*` helper integration entirely. Solar AI now owns the schedule data, owns the UI, and the dashboard is the only place schedules exist.

### New data model

`coordinator._stored["ev_schedules"]` is a list of slot dicts:

```jsonc
{
  "slot": 1, "enabled": true, "mode": "pv_battery",
  "name": "Skema 1",
  "start": "23:00", "end": "06:00",
  "days": ["mon", "tue", "wed", "thu", "fri"]
}
```

Up to `EV_SCHEDULES_MAX` (=4) slots. `end < start` means the window wraps midnight.

### `_resolve_effective_ev_mode` rewrite

Walks `_stored["ev_schedules"]` in slot-order. Returns the first enabled slot where:
- today's weekday is in `days`, and
- the current local time falls inside `[start, end)` (or the wrap-around half if `end < start`)

If no slot matches, falls back to the user-configured fallback mode (unchanged).

### New entities per slot (always created, 1..4)

| Entity | Type | What it backs |
|---|---|---|
| `select.solar_ai_skema_N_tilstand` | select | mode (PV / PV+Bat / Full) — kept from v0.37.0, now reads new data |
| `switch.solar_ai_skema_N_aktiveret` | switch | enabled toggle |
| `time.solar_ai_skema_N_starttid` | time | start (native HA time picker) |
| `time.solar_ai_skema_N_sluttid` | time | end (native HA time picker) |
| `sensor.solar_ai_skema_N` | sensor | state = `active` / `idle` / `disabled` / `empty`; attributes carry days, summary, name |

All four sets always exist so the dashboard cards always have entities to bind to. Empty slots have `state = "empty"` so the dashboard knows to render a "+ Tilføj skema" affordance.

Day toggling is service-driven (no per-day switch spam):

- `battery_arbitrage.toggle_schedule_day` (slot, day)
- `battery_arbitrage.set_schedule_days` (slot, days)
- `battery_arbitrage.add_schedule_slot` — allocates the next free slot with defaults (no HA `schedule.*` helper created, no restart needed)
- `battery_arbitrage.remove_schedule_slot` (slot) — clears the slot's data

### Migration v0.37.x → v0.38.0

On first load, if `_stored["ev_schedules"]` is absent and `ev_schedule_links` exists in the config entry:

1. For each link, look up the linked `schedule.*` helper's per-day attributes.
2. Take the first non-empty range as the new slot's `start`/`end` (one range per day in the new model — multiple ranges are dropped; user can re-edit on the dashboard).
3. Build `days` from the helper's day list.
4. Mode preserves the v0.37.0 `_stored["ev_schedule_link_N_mode"]` override or falls back to the link's `mode` field.

The old `schedule.*` helpers stay in Settings → Helpers (Solar AI doesn't delete user data) but Solar AI no longer reads them. Users can delete the helpers themselves once they're sure the migration looks correct.

### Removed

- The old `BatteryArbitrageEvScheduleLinkModeSelect` class (replaced by the new `BatteryArbitrageEvScheduleSlotModeSelect` that reads `ev_schedules`)
- The `add_schedule_slot` `.storage/schedule` direct-write path (and `schedule_helpers.py`'s `create_solar_ai_schedule` / `delete_schedule_by_entity_id` functions are no longer called by the integration — kept on disk for one cycle to avoid surprise breakages; deletable in v0.38.1)
- The Configure flow's "EV charge schedules" step exposure (kept readable for migration, but no longer editable — the flow step will be removed in v0.38.1)

### Added — `Platform.TIME` to the integration's platform list

So the new start/end time entities can be loaded by HA's `time` component.

### Internal
- 7 new coordinator setters: `set_schedule_slot_mode`, `set_schedule_slot_enabled`, `set_schedule_slot_time`, `toggle_schedule_slot_day`, `set_schedule_slot_days`, `delete_schedule_slot`, `add_schedule_slot_native`.
- `get_schedule_slot(slot_idx)` lookup helper.
- Dispatcher signal `battery_arbitrage_schedules_changed` fires on every mutation so the slot sensors, time entities, and enabled switches re-render in sync.

---

## [0.37.2] — 2026-05-24

### Fixed — Prisparametre card now greys out *all* shadowed manual sliders

v0.37.1 only greyed out the Moms slider in Strømligning / Octopus modes, but the same logic applies to the other two manual buy-component sliders that share the same code path:

- `number.solar_ai_elafgift_dkk_kwh` (Elafgift)
- `number.solar_ai_spotpris_tillaeg_elhandlertillaeg` (Spotpris-tillæg / elhandlertillæg)

Both are ignored by `_compute_buy_price` in `stromligning`-no-overrides and `octopus` modes (the API's `total` / `value_inc_vat` field includes their equivalents) but the Prisparametre dashboard card kept them looking active. Now all three are greyed out together when the API provides the full buy-price stack.

The helper was renamed from `_vat_slider_available` to `_manual_buy_component_available` to reflect its broader role; the old name is kept as a compatibility alias.

No buy-price calculation changed.

---

## [0.37.1] — 2026-05-24

### Fixed — buy-price breakdown card now matches the buy-price mode

A user reported confusion about whether the "Moms på køb" slider was double-applying VAT. Investigation found the slider behaved correctly — `_compute_buy_price` applies it once in `manual` mode and ignores it in `strømligning` / `octopus` modes — but the dashboard's "Prissammensætning" card always recomputed the breakdown locally using the slider value, regardless of the active source. This meant:

- In `strømligning` mode, the card showed the user's manual `number.*` slider values × the slider's VAT, while the optimiser actually used Strømligning's own all-in `total` field. The two numbers could legitimately differ if the manual sliders drifted from Strømligning's components.
- In `octopus` mode, same issue with `value_inc_vat`.

v0.37.1 resolves both:

1. **New sensor `sensor.solar_ai_buy_price_breakdown`** — per-component breakdown of the current slot's buy price, sourced from the live API in `strømligning` / `octopus` modes. Attributes include `mode`, per-component values (`spot`, `surcharge`, `net_tariff`, `system_tariff`, `distribution`, `elafgift`, `subtotal_ex_vat`, `vat_amount`, `vat_pct`, `total_inc_vat`). The state is the current slot's all-in buy price.

2. **Dashboard "Prissammensætning" card branches on `mode`** — renders the manual line stack in manual mode, the Strømligning per-component breakdown in strømligning mode (with VAT derived from Strømligning's `total − value`), and the Octopus VAT-inclusive line in octopus mode. The card now matches whatever the optimiser is actually using.

3. **VAT slider greys out when it has no effect** — `number.solar_ai_moms_pa_kob` is marked `unavailable` in `strømligning` mode without manual overrides, and in `octopus` mode. The slider was already ignored by the coordinator in those modes; now it's also visually communicated. Flipping back to manual mode or enabling Strømligning's manual-overrides toggle restores it.

No buy-price calculation changed — this is a UX and visibility fix.

### Internal
- `BatteryArbitrageConfigNumber` accepts an optional `available_when: Callable[[Coordinator], bool]` argument.
- New `_vat_slider_available` helper encodes the "when is the slider in play?" logic so it stays in one place.
- New `BatteryArbitrageBuyPriceBreakdownSensor` class in `sensor.py`.

---

## [0.37.0] — 2026-05-24

### Fixed — OCPP transaction tracking survives HA restarts (Item 5)

Resolves a class of runaway charging sessions where Solar AI's stop commands (`SetChargingProfile current=0`, `RemoteStopTransaction`) silently failed because the integration had lost track of the active OCPP transaction id after a HA restart or transport reconnect. Two complementary recovery paths:

1. **MeterValues recovery (live path)** — OCPP 1.6 lets chargers include the active `transactionId` on every `MeterValues.req`. `on_meter_values` now parses it and:
   - Adopts it as the current session if the integration has no tracked session (the canonical "after-restart" case — charger keeps charging, Solar AI thought IDLE).
   - Detects drift and re-syncs to the charger's view if a different id arrives (mid-disconnect session swap, e.g. car re-plugged during HA downtime).
   - Seeds `session_start_energy_wh` from the first `Energy.Active.Import.Register` after recovery so the in-session counter starts at 0 rather than going negative against a stale start.

2. **Persistence (cross-restart path)** — `_persist_charger_metadata` now snapshots `session_active`, `session_transaction_id`, `session_start_ts`, `session_start_energy_wh`, `session_energy_wh`, `session_solar_wh`, `session_grid_wh` alongside the existing vendor/model fields. `OcppServer._handle_connection` restores them onto the new `ChargePoint` instance on reconnect, so `RemoteStopTransaction` works from the first tick after HA comes back — before any MeterValues even arrives.

3. **`TriggerMessage(MeterValues)` on reconnect** — `request_status_refresh` now requests MeterValues in addition to Status + Boot. If a session is active when Solar AI (re)connects to the charger, the charger's immediate response carries the `transactionId`, which `on_meter_values` picks up via path (1). Belt-and-braces with path (2).

### Added — `battery_arbitrage.force_stop_charger` service

Brute-force escape hatch for the rare case where the recovery paths above didn't catch the session (e.g. crash before persistence flush, charger that doesn't include `transactionId` on MeterValues). The service walks a list of candidate transaction ids — user-supplied → tracked → 1 → 0 — and sends `RemoteStopTransaction` for each until the charger accepts. Most OCPP chargers stop the only active transaction regardless of the id supplied, so even tx=1 or tx=0 usually works.

Optional parameters:
- `transaction_id: <int>` — try this id first
- `charger_id: <cpid>` — limit to one charger (otherwise targets all connected)

### Added — EV schedules fully managed from the dashboard

Two complementary changes that move EV-charging scheduling out of the Configure flow and onto the EV/OCPP tab:

1. **Per-slot mode select** — each configured schedule link gets its own select entity (`select.solar_ai_skema_N_tilstand`, `N = 1..4`). Options: `PV`, `PV+Bat`, `Full`. The select writes to coordinator storage and `_resolve_effective_ev_mode` reads storage every tick (initial seed from the link dict's `mode` field via a one-shot migration on `async_setup_entry`). Users who already configured schedules pre-0.37.0 keep their setup.
2. **Create / remove schedule helpers from a service call** — two new HA services let the dashboard provision schedule helpers without sending the user to Settings → Helpers:
   - `battery_arbitrage.add_schedule_slot` — picks the lowest unused slot index, creates `schedule.solar_ai_skema_<N>` via the HA `schedule` storage collection, links it in PV mode, reloads the config entry. No params needed.
   - `battery_arbitrage.remove_schedule_slot(slot)` — deletes the helper for `slot` (1–4) and unlinks it.

Locked and Scheduled modes are deliberately excluded from the per-slot dropdown: an empty schedule already "locks" charging during its time window, and a `Scheduled` schedule that defers to another schedule would loop.

The dashboard layout (master mode selector + 4 slot positions with conditional "Opret skema N" buttons + edit-schedule popup) ships in a follow-up Lovelace push using the entity ids verified live after the integration deploy.

### Why

The v0.36.0 EV scheduling Phase A made schedule helpers + the link configuration possible, but every mode change required reopening Configure, and creating a new schedule meant a detour to Settings → Helpers. The dashboard now owns both flows.

### Internal
- `EV_SCHEDULE_LINK_MODE_OPTIONS = [pv, pv_battery, full]` in `const.py`.
- `set_schedule_link_mode(slot_idx, mode)` setter on the coordinator.
- `BatteryArbitrageEvScheduleLinkModeSelect` in `select.py`, one instance per configured link.
- New `schedule_helpers.py` module wrapping HA's `schedule` storage collection — handles both the historical (`hass.data["schedule"]` = collection) and dict-wrapped (`{"storage_collection": coll}`) layouts. Raises a clear error if the internal API ever changes; the rest of the integration continues to work and the user can create helpers manually via the UI as a fallback.
- Translation keys added to `strings.json`, `translations/en.json`, `translations/da.json`.

---

## [0.36.2] — 2026-05-24

### Changed — EV curtailment trigger now reads the inverter, not the forecast

The v0.30.1 forecast-substitution heuristic compared Solcast's predicted PV against actual PV to detect when the export-limit floor was throttling the panels. It worked, but only when (a) Solcast was accurate and (b) the curtailment was caused by Solar AI's own price floor. Other curtailment causes (grid-operator limits, battery-full with low export ceiling, frequency-response events) were invisible to it, and a wrong forecast on a partly-cloudy day could trigger spurious EV starts.

v0.36.2 replaces the heuristic with a direct read of the inverter's own curtailment signal: FoxESS holding register `49251` ("PV Power Limited Flag"). The value is 1 whenever the MPPT is actively throttling PV output, 0 otherwise — regardless of why. The coordinator reads this register every fast tick alongside the existing export-limit write (reg `46616`) and caches the value for the EV controller.

When the flag is 1 *and* the house battery is at/near its configured max SoC, the EV controller launches a 60-second probe: it synthesises just enough solar in the surplus calculation to guarantee `ev_min_charge_kw` of EV demand. MPPT lifts to deliver real PV through the charger, and after the probe ends the live solar reading takes over — no forecast involved. If the flag clears during the probe, the probe ends early and normal surplus control resumes. If the window expires with the flag still set (curtailment cause we can't undo), the probe releases and the existing 180-s stop-window backs the session out within minutes.

What this changes for the user:
- EV kick-start during curtailment is now reactive (factual) rather than predictive (forecast-based).
- Catches grid-operator and battery-full curtailment in addition to the price-floor case.
- No dependency on Solcast forecast accuracy for the EV trigger.
- Worst-case cost of a wrong probe is ~60 s × `ev_min_charge_kw` imported from the grid (≈ 0.07 kWh on three-phase 6 A) before the stop-window backs out.

The forecast remains the input for everything else (DP optimiser, planning chart, dashboard) — only the EV-controller trigger changed.

### New
- `FOXESS_PV_POWER_LIMITED_FLAG_REGISTER = 49251` constant.
- `EV_CURTAILMENT_PROBE_SECONDS = 60` probe-window constant.
- `_read_pv_power_limited_flag()` coordinator helper.
- Per-tick cached `_pv_power_limited_flag` on the coordinator.
- `_ev_probe_started_at` state field tracking an in-flight probe.

### Removed
- The forecast-substitution block in `_run_ev_controller` (`pv_power_w * 2` and `slot_forecast_w > 1000.0` heuristics).

---

## [0.36.1] — 2026-05-24

### Fixed — README note about 15-s card refresh

The v0.36.0 "Known limitations" note about end-to-end 15-second freshness implied that FoxESS Modbus's poll interval was a user-tunable setting and that dropping it was a prerequisite for true 15-s freshness. Both points were inaccurate:

- FoxESS Modbus's poll rate is adapter-specific and not exposed in the UI. `direct` / TCP adapters already poll every ~5 seconds — faster than the integration's new 15-s default. No user action is needed for direct/LAN setups.
- Solcast Solar's poll cadence is rate-limited by the user's API tier (free tier: 10 calls/day ≈ one refresh every 2.4 h). Forecasts change server-side every 30–60 minutes regardless, so a faster local poll wouldn't add freshness.
- OCPP charger data is event-driven (the charger pushes `MeterValues` to the embedded server), not polled.

The README note now reflects all of this. Docs-only change; no code or config behaviour modified.

---

## [0.36.0] — 2026-05-24

### Changed — Default fast-poll interval dropped from 30 s to 15 s

`DEFAULT_FAST_POLL_SECONDS` is now `15` (was `30`). Lovelace cards driven by integration-published sensors (price stack, savings, EV status, surplus, plan, charger live values, intra-hour solar correction, etc.) now refresh in 15 s instead of 30. Migration in `__init__.py` bumps existing config entries from 30 → 15 only when they were on the old default — values the user explicitly customised (e.g. 10 s, 20 s, 60 s) are preserved. Range and `Configure → Live data poll interval` slider unchanged at 10–300 s.

The full freshness gain depends on the data source — see the "Known limitations" note in README about FoxESS Modbus's own poll cadence, which is independent of this integration.

### Added — EV scheduling (Phase A — schedule-driven mode)

New EV charge mode `Scheduled` and a config-flow step "EV charge schedules" that links up to four HA schedule helper entities to EV modes. Use case: charge between specific times on specific weekdays, switching mode automatically (e.g. `Full power` 02:00–06:00 weekdays, `Solar only` 09:00–17:00 weekends), without having to flip the mode select manually or rely on the car's internal timer.

- Users create HA schedule helper entities themselves at *Settings → Helpers → Schedule* — HA's native helper provides per-weekday time-range editing in a mature UI. Solar AI then links each schedule to an EV mode.
- New `EV_MODE_SCHEDULED` value added to the EV mode select (alongside Locked / Solar only / Solar + battery / Full power).
- New `CONF_EV_SCHEDULE_LINKS` (list of `{schedule_entity, mode}` dicts, up to 4) and `CONF_EV_SCHEDULED_FALLBACK_MODE` (used when no link is currently active; defaults to `locked`).
- Coordinator resolves the effective mode once per tick via `_resolve_effective_ev_mode()` — walks links in order, first whose schedule entity is `on` wins. Existing battery-lock and anti-flap logic operate on the resolved effective mode, so a schedule that resolves to `Full power` still gets the actual-draw battery lock (v0.30.1) and a schedule resolving to `Solar only` still gets the anti-flap windows.
- New telemetry attributes on `sensor.solar_ai_ev_status`: `ev_effective_mode` (the resolved mode) and `ev_active_schedule_link` (which schedule is currently in control). When mode is non-scheduled, effective == active and the link is null.

Migration: existing config entries get `CONF_EV_SCHEDULE_LINKS = []` and fallback = `locked`. No behaviour change unless the user explicitly opts into the scheduled mode by selecting it on the EV mode select.

Phase B (optimiser-driven departure-by-time scheduling) deferred to a future release.

---

## [0.35.1] — 2026-05-23

Combined release of four iteration cycles (internally labelled 0.29.0 → 0.30.1) that were staged locally and tested on the user's HA over several days. Shipped together as v0.35.1 to keep the public release history tight while preserving the per-feature breakdown below.

### Headline changes
- Strømligning retailer pricing for Danish users (consumer-side all-in price stack via the Strømligning public API, with optional per-component overrides).
- Sell-side company picker — curated list of common Danish solar-export buyers with their typical commission.
- Country picker (Denmark / United Kingdom) — switches which smart-pricing source is offered.
- Octopus Energy retailer pricing for UK users (Agile, Tracker, Cosy, Go, Fixed and more via the free public Octopus API; 14 UK GSP regions).
- Solcast HA integration 2× units bug fix (was silently doubling forecast values on v4.x+).
- "Fuld kraft" EV charge mode now defers the house-battery discharge lock until the car actually starts pulling power (fixes the overnight-lock bug with cars that have their own internal charge timers).
- Spot price area + Danish tariff fetch are now editable from *Configure* (previously required a `const.py` edit).
- Solar visibility / curtailment handling for the EV controller when the export floor is active.

### Detailed breakdown (per iteration)

---

## [0.30.1] — 2026-05-22

### Added — Spot price area + Danish tariff fetch now configurable

The two Danish-specific settings that previously required a `const.py` edit are now editable from *Settings → Solar AI → Configure*:

- `CONF_PRICE_AREA` — dropdown of Nord Pool zones (`DK1` western Denmark / Jutland + Funen, `DK2` eastern Denmark / Zealand). Drives which area the Energi Data Service Elspotprices fetch queries. Default unchanged at `DK2` for backward compatibility.
- `CONF_TARIFF_FETCH_ENABLED` — toggle for the Danish DatahubPricelist tariff fetch (DSO time-of-use + Energinet system tariff + indfødningstarif). Default on. Turning off skips the daily fetch block entirely so the manual stack runs without API calls — appropriate for installs outside Denmark.

### Changed — "Fuld kraft" battery lock now follows actual charging window

The house-battery discharge lock in `EV_MODE_FULL` previously engaged the moment FULL mode was selected, based on the controller's amp setpoint. Symptom: if the car had its own internal charge timer (e.g. set to charge 02:00–06:00) and the user selected FULL at 22:00, the house battery was locked from 22:00 until 06:00 — eight hours unusable — even though the car only actually pulled power for the last four.

The lock condition now reads observed charger power (`ev_current_kw`) and engages only when draw exceeds `EV_BATTERY_LOCK_POWER_THRESHOLD_KW` (0.3 kW). Releases automatically when draw drops. Works with any car timer arrangement without extra configuration.

### Fixed — Solar visibility for the EV when the price floor is active

Two related problems while the solar export floor was throttling the panels (export limit at 25 W, typically when the spot price was at or below the user's configured floor):

1. **EV controller saw no surplus.** When the house battery was at/near `max_soc`, the FoxESS MPPT throttled the panels to match local consumption — `pv_power ≈ load`, and the EV controller's surplus calculation came out near zero. The EV refused to start even though sun was available for the taking. The controller now substitutes the forecast PV value into the surplus calculation when (a) the floor is active, (b) battery SoC ≥ `max_soc − 2`, (c) the slot's forecast exceeds 1 kW, and (d) actual production is less than half of forecast (clear curtailment signal). Once the EV starts pulling, panel MPPT rises to match real demand; if the forecast was wrong, the existing anti-flap stop-window (default 180 s) ends the session before any meaningful battery or grid draw.

2. **Per-hour solar accuracy learning was poisoned.** During curtailment the integration was sampling `(forecast, actual)` pairs where actual was deliberately throttled — pushing the per-hour learned accuracy factor toward "panels always under-perform" even though that's just the price-floor throttle. `_update_solar_accuracy` now accepts a `curtailed=True` parameter; the call site passes `True` when the floor is active, and the sample is dropped instead of recorded.

Migration: existing config entries are seeded with the new fields defaulted to current behaviour (DK2, tariff fetch on). No user action required.

---

## [0.30.0] — 2026-05-20

### Added — Country picker and Octopus Energy retailer pricing (UK)

Solar AI now supports UK users with native Octopus Energy retailer pricing alongside the existing Danish Strømligning path. The buy-price source step in the options flow asks the user to pick a country first, then offers the relevant smart-pricing source.

- New `CONF_COUNTRY` field with two options: `denmark` (default, current behaviour) and `uk`. Adding more countries later only requires extending `COUNTRY_OPTIONS` plus the matching buy-price mode branch.
- New `BUY_PRICE_MODE_OCTOPUS` mode available when country is UK.
- New `octopus.py` transport module with `fetch_products()`, `fetch_prices()`, and `load_bundled_products()`. Uses the free public Octopus REST API at `api.octopus.energy/v1`, no auth required.
- Bundled product catalogue in `data/octopus_products.json` (32 products, ~15 KB), used by the config-flow dropdown so first-install setup works offline. Refreshed on each release.
- Coordinator caches Octopus prices daily on the same trigger as the existing tariff and Strømligning refreshes. The buy-price helper `_compute_buy_price()` routes through Octopus when the mode is set, with `value_inc_vat` (already includes UK's 5% VAT) used directly as the per-slot price. Falls back to the manual stack on cache miss or transport failure.
- New options-flow fields: `CONF_OCTOPUS_PRODUCT_CODE` (e.g. `AGILE-24-10-01`) and `CONF_OCTOPUS_REGION` (UK GSP letter A–P). The 14 UK GSP regions are listed in `OCTOPUS_GSP_REGIONS` with their DNO names so users can pick the right one without knowing the letter convention.

Sell-side support for Octopus (Outgoing Agile, SEG products) is **not** in v0.30.0 — UK users use the existing manual seller-fee slider for now. The plumbing is in place to add it later as a small follow-up.

Manual mode remains the always-available fallback for all countries. Non-Octopus UK customers (~85% of the UK retail market) can use manual mode with their flat unit rate and standing charge handled outside the integration.

Migration: existing config entries get `CONF_COUNTRY` defaulted to `denmark`, preserving current behaviour for every existing install. UK users opt in via *Configure → Buy-price source*.

### Known limitation — DKK labels on GBP-configured installs

UK users who set the currency to GBP get functionally correct price math (Octopus returns pounds, all main price sensors render `GBP/kWh` correctly), but several surfaces still show `DKK/kWh` as a hardcoded literal:

- Six number-entity sliders (spot markup, elafgift, sell-side fee, min export price, battery degradation cost, min arbitrage spread).
- Two savings-related sensors.
- Mode-change notification text in the coordinator.
- Slider labels in `strings.json` carry the parenthetical `(DKK/kWh)`.

The Danish-specific term "Elafgift" also remains visible in the English UI. Fixing these surfaces requires replacing the hardcoded units with the same currency-template substitution already used by the main price sensors. Deferred to a follow-up release; the math is unaffected.

---

## [0.29.1] — 2026-05-20

### Fixed — Solcast HA integration unit interpretation (2× over-forecasting)

The integration was reading `pv_estimate` from the Solcast HA integration's `detailedForecast` attribute as **kWh per 30-min slot** and dividing by `dur_h` to convert to average power. In Solcast HA integration v4.x and newer, `pv_estimate` is already in **kW** (average power during the slot, matching the `device_class: power` sibling sensors). The division was doubling every forecast value.

Symptoms: forecasted peak ~2× the user's actual PV system DC capacity. Per-hour accuracy learning (4-day rolling EMA factor) was silently compensating around 0.5–0.7, so the optimiser plans were roughly correct, but the Solcelleprognose chart's grey raw-Solcast columns showed implausibly high values (e.g. 13 kW peak for a 9.4 kWp system).

Fix:
- `_fetch_solar_from_solcast` now auto-detects the unit semantic by comparing the max value in `detailedForecast` against the sibling `peak_forecast_today` / `peak_forecast_tomorrow` sensor (which is unambiguously in W with `device_class: power`).
- If ratio matches 1:1 → values are kW (modern), used directly: `watts = value × 1000`.
- If ratio matches 1:2 → values are kWh per period (legacy Solcast v3.x), divided by `dur_h` as before.
- Defaults to kW interpretation when the peak sensor can't be found.

After the fix the integration's per-hour accuracy learning will gradually drift back to ~1.0 over 4 days as fresh samples roll in. The optimiser keeps making the same decisions throughout — only the displayed numbers correct themselves.

---

## [0.29.0] — 2026-05-20

### Added — Strømligning retailer pricing and expanded DSO support

Solar AI can now source its buy-side price stack directly from Strømligning's public API, which aggregates every Danish electricity retailer's per-15-minute all-in price. The user picks DSO + retailer + product; the integration fetches the breakdown daily and uses it in place of the manually-composed `(spot + markup + DSO tariff + Energinet + elafgift) × VAT` stack.

The existing manual stack remains the default and is unchanged. Existing installs keep working without any configuration changes.

- **Phase A — expanded DSO coverage**: `DSO_OPTIONS` in `const.py` now lists Dinel, Radius, Cerius, N1, TREFOR El-Net, Vores Elnet, and Elnet Midt with verified GLN numbers and price-area mappings. Each entry also carries the matching Strømligning supplier id so the retailer dropdown filters automatically.

- **Phase B — Strømligning integration**:
  - New module `stromligning.py` with `fetch_prices()`, `fetch_suppliers()`, `fetch_companies()`, and `get_price_details()`. Transport-only, with graceful fallback to bundled offline snapshots when the API is unreachable.
  - Bundled snapshots in `data/stromligning_suppliers.json` and `data/stromligning_companies.json` (47 KB + 13 KB), refreshed each release. First-install setup works fully offline.
  - New constants `CONF_BUY_PRICE_MODE` (`manual` | `stromligning`), `CONF_STROMLIGNING_SUPPLIER_ID`, `CONF_STROMLIGNING_PRODUCT_ID`, `CONF_STROMLIGNING_CUSTOMER_GROUP`, `CONF_STROMLIGNING_USE_MANUAL_OVERRIDES`. All default to preserve current behaviour.
  - New options-flow step "Buy-price source" added between battery parameters and OCPP settings. New users default to `manual`; switch to `stromligning` to pick a retailer.
  - Coordinator caches Strømligning prices daily and routes both the stats block (`buy_price_min`, `buy_price_p25`, `buy_price_next_slot`) and the DP optimiser's per-slot buy price through a single helper `_compute_buy_price()` that branches on the configured mode.

- **Override mode**: when `stromligning_use_manual_overrides` is true, the integration uses Strømligning's spot/distribution/transmission components but the user's VAT / markup / elafgift values. Useful when a regulatory change hasn't propagated to Strømligning's database, or when a contract has a markup not in their catalogue.

### Added — Sell-side company picker

The Danish sell-side (solar-export) market is separate from buy-side retail — many users have a different company paying them for excess solar than the one charging them for consumption. Strømligning's API is buy-only, so this is a curated list maintained in `const.py`.

- New `CONF_SELL_SIDE_COMPANY` field on the same "Buy-price source" options-flow step. Dropdown of ~9 common Danish solar-export buyers (Andel Indfødningsaftale, NRGi Solcellepris, EWII, Tibber, Modstrøm, etc.) with their typical per-kWh commission, plus "same as buy-side retailer" (no fee) and "Custom" (use the manual slider).
- Coordinator resolves the export fee at runtime: if a curated company is selected, its `fee_dkk_kwh` overrides the slider value; otherwise the existing dashboard Sell-side fee number entity is the source.
- Fees in the list are starting points sourced from public price lists; users should verify against their actual contract. The list ships as data and updates per release.

Sell-side DSO + Energinet feed-in production tariff fetches from Energi Data Service are unchanged and continue to be deducted automatically on top.

Migration: existing config entries get all new fields seeded to safe defaults on first load (`buy_price_mode=manual`, `sell_side_company=custom`). No user action required to keep current behaviour. To opt in to either picker, go to *Configure → Buy-price source*.

---

## [0.28.7] — 2026-05-19

### Added — User-configurable OCPP charger compatibility

The two charger-quirk workarounds introduced in v0.28.0 and v0.28.1 are now exposed as settings in *Configure → OCPP Settings*, so the integration can be tuned to spec-compliant chargers as well as the FoxESS L11PMC it was originally developed against.

- New `CONF_OCPP_RESTART_STRICT` (default `False` = Lenient, preserves current behaviour for existing installs). When set to True, RemoteStartTransaction is only fired when the charger reports `Preparing`, `SuspendedEV`, or `SuspendedEVSE` — the OCPP 1.6 spec set. When False (default), `Charging` and `Finishing` are also accepted, which is required for the FoxESS L11PMC and any charger that lingers in non-spec states after a cool-down stop.
- New `CONF_OCPP_REMOTE_START_COOLDOWN_S` (default 30 s, range 5–300 s). Minimum gap between consecutive RemoteStartTransaction attempts on the same charger, previously hardcoded. Cooldown is still automatically cleared on every clean StopTransaction (the v0.28.1 fix), so this only throttles the within-failed-start retry loop.

Migration: existing config entries get both fields set to their defaults on first load of v0.28.7, so behaviour is identical for current users until they choose to change it.

The other two charger-related fixes from v0.28.0 / v0.28.1 — zeroing `cp.power_w` on `StopTransaction` and on non-charging StatusNotifications, and clearing `last_remote_start_attempt` on `StopTransaction` — remain hardcoded because they are universally correct under the OCPP 1.6 spec.

---

## [0.28.6] — 2026-05-19

### Added — Short-term solar forecast correction (Kalman-style intra-hour layer)

The existing per-hour accuracy correction is a 4-day slow-moving average — great for fixing systematic bias (your roof + Solcast settled at factor ≈ 0.7), but blind to the kind of "Solcast didn't see this cloud bank" miss that wrecks solar-only EV decisions in real time. v0.28.6 adds a second correction layer on top.

- **Per-tick PV residual tracking**: every coordinator tick the actual PV output is sampled and accumulated into the current 15-min slot, alongside the matching Solcast forecast value. On slot rollover, `actual_mean / forecast_mean` is computed and appended to a rolling ring of the last 8 closed slots (2 h of history).
- **Short-term multiplier**: `_st_solar_factor = mean(ratio over last 4 closed slots)` (= 1 h smoothing), clamped to [0.3, 2.0]. Recomputed every time a slot closes.
- **Linear decay across 2 h**: when forecasting future slots, `get_short_term_solar_factor(hours_ahead)` blends the short-term multiplier with 1.0 linearly across `_st_solar_decay_hours` (default 2 h). At t+0 → full short-term influence; at t+2 h → no influence; the long-term per-hour factor takes over from there.
- **Applied in both the optimizer and the 48 h chart**: the DP optimizer's `_slot_factor` and the Solcelleprognose chart's `_solar_adj_factor` now both call `get_short_term_solar_factor` so the adjusted curve the user sees on the chart matches exactly what the optimizer plans against.
- New `sensor.solar_ai_solcelleprognose_fejl_nu` (Danish) / `sensor.solar_ai_solar_forecast_error_now` (English): state is the current short-term deviation in percent (`+15%`, `-25%`, etc.). Attributes expose the recent ratio samples, sample count, raw factor, and decay window — so you can see exactly which 15-min slots are feeding the rolling correction.

---

## [0.28.5] — 2026-05-19

### Fixed — Stale ARMING timer rendered "Starter om -178 sek"

- `coordinator.py` (`_apply_ev_time_window`): when target drops to 0 and the EV is already idle, the function now clears any lingering `_ev_surplus_above_min_since_ts`. Previously this path was a bare `return 0`, so an arm timer set earlier (when surplus was above min) survived the surplus dropping below min — leaving the state machine in `ARMING` with an `arming_until` timestamp permanently in the past. Dashboard then rendered the countdown as a negative integer.
- Dashboard template clamped to `max(remaining, 0)` as belt-and-braces defence so even a transient one-tick lag in clearing `arming_until` no longer shows a negative second count.

---

## [0.28.4] — 2026-05-19

### Added — EV session log with grid / solar energy split

- `ChargePoint` now integrates a per-tick grid-vs-solar energy split during each active session by comparing live EV draw against the current solar surplus (PV minus non-EV house load). Numbers are approximate (depend on coordinator tick cadence) but make it visible how much of a charge actually came from the panels vs the grid.
- Each completed session in `sensor.solar_ai_lader_sessions_log` (formerly only exposed via `last_session`) now also carries `energy_kwh_solar` and `energy_kwh_grid` alongside the existing `energy_kwh`, `duration_min`, `start_ts`, `end_ts`, and `avg_power_kw` fields.
- New `sessions` attribute on the session-log sensor lists the last 20 completed sessions newest-first — ready for a dashboard history table.
- Live in-progress split also surfaced as `live_solar_kwh` / `live_grid_kwh` attributes so a session-in-progress card can show "currently 80% solar / 20% grid".

### Added — Dashboard cards

- "Bil tilsluttet" Mushroom card at the top of the EV / OCPP tab — clearly tells you whether a car is plugged in, and lets you tap through to the rest of the tab.
- Charge session history table on the Logs tab — start/stop, duration, total kWh, and the grid/solar split for each session.

---

## [0.28.3] — 2026-05-19

### Added — Daily forecast totals (today remaining + tomorrow)

- Two new sensors: `sensor.solar_ai_solcelle_rest_af_i_dag` and `sensor.solar_ai_solcelle_forventet_i_morgen`. Both expose the adjusted (per-hour-accuracy-scaled) kWh figure that the optimizer plans against — so what the user sees on the dashboard matches the number behind the charge/export plan.
- Both totals are also published as attributes (`today_remaining_kwh`, `today_remaining_raw_kwh`, `tomorrow_kwh`, `tomorrow_raw_kwh`) on `sensor.solar_ai_solcelleprognose_48t_graf` for easy use in the chart card header.
- Dashboard: small subtitle row added above the 48-h chart on the EV / OCPP tab showing both numbers.

---

## [0.28.2] — 2026-05-19

### Added — Solcast 48-hour forecast chart on EV tab

- New `sensor.solar_ai_solar_forecast_48h_chart` — exposes the full 48-hour PV forecast as a per-slot list under the `slots` attribute. Each entry carries `start` (ISO timestamp), `raw_kw` (raw Solcast / Forecast.Solar value), `adj_kw` (scaled by the per-hour accuracy factor — i.e. the same "solcelleprognose" adjustment the DP optimizer plans against), and `factor`.
- ApexCharts card added to the bottom of the EV / OCPP tab. Renders a two-series chart spanning "now → +48 h": a thin grey column series for the raw forecast and a thick amber line for the adjusted forecast. Makes it instantly visible when sun is expected and how much the per-hour calibration is shaving off.

---

## [0.28.1] — 2026-05-19

Hot-fix after the first day of solar-only EV charging. The 180 s anti-flap cool-down was stopping the session correctly when a cloud rolled in, but the controller never re-started the car when the sun came back — the dashboard kept showing "charging" while the car drew 0 kW. Also: the start/stop countdown only refreshed every 30 s.

### Fixed — Solar-only restart never fired after cool-down stop

- `coordinator.py`: broadened the post-stop restart guard from the narrow `{Preparing, SuspendedEV, SuspendedEVSE}` status set to the full plugged-in set `{Preparing, Charging, SuspendedEV, SuspendedEVSE, Finishing}`. Many chargers (incl. the L11PMC) linger in `Finishing` after a session ends, or stay in `Charging` with the 0 A profile still applied — both were silently excluded. With `session_active` already gating the start, it's safe to fire `RemoteStartTransaction` from any plugged-in state.
- `ocpp_server.py`: `on_stop_transaction` now clears `last_remote_start_attempt`, so a stale 30 s cooldown timestamp from earlier in the day can't block the next legitimate restart after the cool-down stop.

### Added — Live per-second countdown on EV anti-flap timer

- `coordinator.py`: telemetry now also exposes `ev_arming_until` and `ev_cooling_until` as ISO timestamps in addition to the existing `*_seconds_left` integers.
- `sensor.py`: `sensor.solar_ai_ev_status` surfaces the new `arming_until` / `cooling_until` attributes so the dashboard can render a true per-second countdown by subtracting `now()` instead of rendering a value that only refreshes every 30 s coordinator tick.

---

## [0.28.0] — 2026-05-19

Major fix release after the user spotted several real bugs during the first full day of live operation. The standout is that the optimizer had been planning pointless grid-charges (12:00 yesterday, 05:15 this morning) because its solar forecast was reading 0 kWh/24h — the configured Forecast.Solar entity didn't actually expose hourly data, and the Solcast source wasn't wired up for the two-entity (today + tomorrow) layout.

### Added — Solcast 48-hour forecast (today + tomorrow)

- New `CONF_SOLCAST_TOMORROW_ENTITY` — second Solcast sensor for tomorrow's `detailedHourly` forecast. When set alongside the existing today-entity, Solar AI merges the two into a true 48-hour PV forecast that the DP optimizer can plan against.
- `try_solcast()` wrapper now reads both entities, de-duplicates midnight overlap, and returns a sorted rate list.
- Existing `forecast_solar` source still works for single-entity Forecast.Solar setups; Solcast is now the more accurate option for 48-h planning.

### Fixed — EV draw double-counted in house-load model

- The `home_power_w` from FoxESS Modbus's `load_power` sensor includes the EV charger draw. The hourly house-load *learning model* was being fed this raw value in FoxESS-only mode because `evcc_state["loadpoints"]` is empty and `ev_charge_power_w` defaulted to 0 — so the subtraction in `base_load_kw = home_power_w - ev_charge_power_w` was a no-op. Over time the learned profile got inflated with EV-charging hours.
- Fix: when `ev_charge_power_w` is 0 from EVCC, backfill from the embedded OCPP server's `ChargePoint.power_w`. The EV's real draw is now correctly subtracted in all live-data modes.

### Fixed — `lader_effekt` sensor stuck after charger stops

- The OCPP `MeterValues` stream updates `cp.power_w` as the charger reports power. But when a session ends, the L11PMC doesn't send a final 0-W frame — so `cp.power_w` (and the `sensor.solar_ai_lader_effekt` it backs) stayed at the last reading (e.g. 4.7 kW), even though the charger was idle. Energy-flow card showed phantom EV consumption.
- Fix: zero `cp.power_w` in two places:
  - `on_stop_transaction` handler (explicit session end)
  - `on_status` handler when new status is `Available` / `Finishing` / `Faulted` / `Unavailable` / `Reserved` (any non-charging state)

### Fixed — Køb / Salg chips on Oversigt showed wrong price tier

- The `Køb` mushroom chip on the Overview tab read `sensor.battery_arbitrage_naeste_slots_pris` which returns a pre-VAT/pre-tariff value. The correct consumer-side buy price for the current hour is in the `slots` attribute of `sensor.solar_ai_24h_priskort`.
- Fix: both chips now template-read directly from the priskort `slots` array, selecting the entry whose hour matches `now().hour`. Single source of truth for the consumer price.

### Files touched

`ocpp_server.py`, `coordinator.py`, `const.py`, `config_flow.py`, `translations/en.json`, `translations/da.json`, `strings.json`, `manifest.json`.

### What this should fix in practice

- The optimizer's `Dagens plan` will now reflect tomorrow's actual sun, not phantom-zero forecasts → no more inexplicable grid-charge slots when sun is in the forecast.
- House-load predictions will drift downward over the next week as the learning model un-contaminates from EV hours.
- Energy-flow card's EV-lader line drops to 0 the moment a session ends.
- The "Køb" chip now matches the price chart and the optimizer's decisions.

---

## [0.27.8] — 2026-05-19

Dashboard polish — terminology.

### Changed

- Charger card title renamed from *"Foxess lader"* (FoxESS-specific) to *"EV-charger"* (vendor-neutral). The integration works with any OCPP 1.6-compatible charger via the embedded server, not just FoxESS L11PMC — the title now reflects that.

### Note

Applied to the live Lovelace dashboard via the WebSocket `lovelace/config/save` API. Reference `dashboard/*.yaml` files in the repo were not affected.

### Files touched

`manifest.json`.

---

## [0.27.7] — 2026-05-19

Dashboard polish — Foxess lader card icon mapping.

### Fixed

- The Foxess lader card's header icon used `mdi:help-circle` (`?`) as the fallback for OCPP states that weren't explicitly mapped — most visibly during the `Finishing` state (session ending). Replaced with a proper charger pictogram (`mdi:ev-station`) and added explicit entries for `Finishing` (`mdi:battery-charging-50`, cyan) and `Reserved` (`mdi:calendar-clock`, purple).

### Note

The live dashboard config lives in HA's storage (`/.storage/lovelace_battery-arbitrage`), not in this repo. This version bump captures the change in the changelog; the actual dashboard update is applied via the WebSocket `lovelace/config/save` API. New installs get the bundled `dashboard/*.yaml` files which serve as reference templates — those have not been auto-updated to match the live dashboard's accumulated v0.26.x → v0.27.x customizations.

### Files touched

`manifest.json`.

---

## [0.27.6] — 2026-05-19

Documentation accuracy fix.

### Changed

- README's FoxESS-only mode warning rewritten to reflect v0.27.x reality: it was wrongly claiming "no way to detect EV charging" and "could exceed your main breaker". Both claims are outdated:
  - The embedded OCPP server (v0.27.0+) detects EV charging directly via the charger
  - Grid-headroom protection (live grid-import monitoring, in Solar AI since v0.18.x) caps battery charge based on real grid import, so combined EV + battery draw cannot exceed the breaker regardless of EV-detection method
- Warning downgraded from ⚠️ to ℹ️ (informational note) — accurate trade-off explanation rather than scare text. EV-aware *scheduling* features (hourly probability learning, skip grid charge during EV hours) still require EVCC live-data mode and are inactive in FoxESS-only mode — that part remains true.

### Files touched

`manifest.json`.

---

## [0.27.5] — 2026-05-19

UX fix to the "Overskud" value shown on the EV-styring dashboard card. Previously it showed the **physical** solar surplus (PV − non-EV house load), which is misleading when the house battery is below its priority threshold and absorbing the entire surplus — the card would say *"Overskud: 0.4 kW"* even though the EV has zero kW available.

### Fixed

- `ev_surplus_kw` in the EV-status telemetry now represents the **net surplus available to the EV** = `max(0, physical_surplus − battery_charge_now)`.
  - When the house battery is below the priority threshold (PV mode) and actively charging from solar surplus → `battery_charge_now` consumes everything, `ev_surplus_kw` reports `0`.
  - When the battery is at/above threshold (no longer charging) → `battery_charge_now` ≈ 0, `ev_surplus_kw` reports the full physical surplus.
  - When the battery is discharging (e.g. PV+battery mode feeding the EV) → `battery_charge_now` is clamped to 0, so `ev_surplus_kw` shows the full physical surplus.
- Live battery-charge reading comes from `CONF_BATTERY_CHARGE_ENTITY` (default `sensor.foxessmodbus_battery_charge`), so the value is real-time.
- **Controller logic untouched** — `_compute_ev_target_kw` still uses the physical surplus to make its decisions. Only the display value is corrected.

### Files touched

`coordinator.py`, `manifest.json`.

---

## [0.27.4] — 2026-05-19

Two real bugs found during the first live FULL-mode test: (a) the v0.27.2 battery-lock didn't actually engage — house battery drained while EV charged from grid, and (b) the v0.26.0 stop-window blocked mode changes for 180 s, making mode switches feel broken.

### Fixed — Battery lock actually works now

- v0.27.2's lock called `hass.services.async_call(..., blocking=False)` which silently swallowed any failure. If the entity didn't exist, the inverter ignored `0`, or the service call was malformed — we'd never know. Battery kept discharging through the EV's grid demand and drained.
- v0.27.4 rewrites `_set_battery_lock`:
  - **`blocking=True`** — failures raise, get logged at WARNING level, surface in system_log
  - **Entity-existence check** — log a clear error if `number.foxessmodbus_max_discharge_current` is missing
  - **Defence-in-depth** — additionally POSTs `batteryMode=hold` to EVCC's `/api/batterymode` endpoint when on EVCC live-data source. EVCC controls the inverter's battery mode via its own Modbus integration, so this is a redundant path that should work even if the direct number entity write fails.
  - **Detailed lock/unlock logging** — INFO-level message lists which mechanism(s) succeeded and which failed, e.g. *"battery LOCKED via [max_discharge_current 0 A (was 50.0); EVCC batteryMode=hold]"*

### Fixed — Time-windows only apply to PV mode

- v0.26.0's `start_window` (60 s) and `stop_window` (180 s) anti-flap windows existed solely to absorb cloud flicker on the solar surplus signal. But they fired on ALL transitions — including user-initiated mode changes via the dashboard. Result: user switches from Fuld kraft to Låst, expects immediate stop, instead waits 3 minutes while the car keeps charging.
- v0.27.4 narrows the windows to **PV mode only**. LOCKED / FULL / PV+battery modes now respond immediately to mode changes — no `ARMING` / `COOLING` state, no delay. Time-windows still apply within PV mode (their original intended scope).
- `ev_telemetry`'s `state` field only shows `ARMING` / `COOLING` when in PV mode now. Other modes show `IDLE` / `CHARGING` directly.

### Files touched

`coordinator.py`, `manifest.json`.

---

## [0.27.3] — 2026-05-19

Fixes the "after HA restart, charger data goes blank until the charger is power-cycled" problem. Most OCPP 1.6 chargers don't re-send `BootNotification` or `StatusNotification` on a plain WebSocket reconnect — they just resume `Heartbeat` messages. So after every HA restart, Solar AI's `sensor.solar_ai_lader_status` would sit at `Unknown` and vendor/model/serial would be empty, even though the WebSocket connection was healthy.

Two complementary fixes, layered.

### Added — `TriggerMessage` on charger (re)connect

- New `ChargePoint.request_status_refresh()` outbound method: sends OCPP `TriggerMessage` for `StatusNotification` and `BootNotification` immediately after a charger connects, asking the charger to re-emit those messages on demand.
- The `OcppServer` schedules this via `asyncio.create_task` 2 seconds after each connection arrives — long enough for the read loop to come up so `route_message` can dispatch the responses.
- Chargers that don't implement `TriggerMessage` are handled gracefully (DEBUG log, no error spam).

### Added — Persisted charger metadata across restarts

- New `_persist_charger_metadata()` coordinator method runs every main update tick, snapshotting each connected charger's `vendor`, `model`, `firmware`, `serial`, and `last_energy_wh_total` into `_stored["charger_metadata"][cpid]`.
- The dict is **shared by reference** with `OcppServer.persisted_metadata`, so updates from either side propagate without an explicit write.
- When a charger (re)connects, `OcppServer._handle_connection` pre-populates the new `ChargePoint` instance from this dict — so sensors light up *immediately* with the last-known identity, instead of waiting for the next status-changing event from the charger.
- `get_charger_telemetry()` falls back to persisted values when a field on the live `ChargePoint` is empty (i.e. the charger hasn't yet re-sent that data).
- Also captures metadata from a previous `ChargePoint` instance when the same CPID reconnects mid-session (so even an intra-session reconnect doesn't lose state).

### Combined behaviour after HA restart

```
T+0s   HA starts                                Solar AI sets up
T+1s   OcppServer.persisted_metadata loaded     md = {"charger": {vendor:"EV Charger", model:"L11P", ...}}
T+5s   Charger reconnects                       cp.vendor/model/serial pre-populated from md
                                                sensor.solar_ai_lader_status: "Unknown" (not blank!)
                                                sensor.solar_ai_lader_info: shows charger model + serial immediately
T+7s   TriggerMessage(StatusNotification)       Charger replies "Available"
                                                sensor.solar_ai_lader_status: "Available" (fresh!)
```

If the charger doesn't support `TriggerMessage`, the persisted snapshot keeps the dashboard sane until the next natural status change.

### Files touched

`ocpp_server.py`, `coordinator.py`, `__init__.py`, `manifest.json`.

---

## [0.27.2] — 2026-05-18

Two PV-mode behaviour fixes discovered during the user's first live charging test.

### Fixed — Battery-priority gate scope

The v0.26.4 battery-priority gate held the EV off whenever the house battery was below the threshold AND the mode was either `pv` OR `pv_battery`. The PV+battery case was wrong: the whole point of that mode is that the user has explicitly opted in to using the house battery to top the EV up to its minimum charge rate — gating that on "battery must be full first" contradicts the mode's intent.

- **Gate now only applies to `pv` mode** (Kun solenergi). Logic for `pv_battery` (use battery to fill the gap to min, but never below the floor SoC) is unaffected.

### Fixed — PV-mode fractional-surplus handling (floor-amps + excess-to-battery)

Previously `_kw_to_amps` rounded to the *nearest* whole amp. In PV mode that could overshoot the available surplus and silently pull the difference from grid or battery — defeating the "solar only" intent.

- **PV mode now floors to the next-lower whole amp**, so when surplus falls between two amp steps the fractional difference flows into the house battery instead of being grid-drawn.
- Example: 5.4 kW surplus → 7 A (4.83 kW) to EV, 0.57 kW to battery. Old behaviour: 8 A (5.52 kW) to EV, 0.12 kW drawn from grid.
- FULL mode and PV+battery mode keep nearest-rounding (FULL deliberately maxes out; PV+battery has its own battery-fallback logic).
- The reason string on `sensor.solar_ai_ev_status` now shows the excess flowing to the battery, e.g. *"PV: 5.40 kW overskud → 4.83 kW (7 A), 0.57 kW til batteri"*.

### Added — House-battery lock during EV grid-charging

Previously, in `Fuld kraft` mode the EV would happily pull max power from a mix of solar + grid + **house battery** (because Self Use mode lets the battery discharge to cover any load it sees). That contradicts user intent: when picking Fuld kraft, the user wants grid + solar, NOT to drain their house battery into the EV.

- **New**: when the EV controller is actively charging (`final_amps > 0`) AND the active mode is `Fuld kraft`, Solar AI writes **`0` A to `number.foxessmodbus_max_discharge_current`** — effectively blocking the house battery from discharging. The battery may still *charge* from solar surplus; only the discharge path is closed.
- **Released** automatically when the EV stops charging, the mode changes away from Fuld kraft, the EV disconnects, OR the integration is unloaded (so a HA restart mid-FULL-charge doesn't leave the battery stuck locked).
- Previous max_discharge_current value is captured and restored on release (defaults to 50 A if nothing was observed).
- New telemetry field: `battery_locked` on `sensor.solar_ai_ev_status` (attribute, surfaced for the dashboard).

### Files touched

`coordinator.py`, `__init__.py`, `sensor.py`, `manifest.json`.

---

## [0.27.1] — 2026-05-18

Hotfix to v0.27.0 — chargers that don't auto-start sessions (FoxESS L11PMC included) now actually charge. Discovered during the user's first live test with the EV plugged in and mode set to Fuld kraft: Solar AI correctly commanded `SetChargingProfile @ 16 A`, but the charger sat in `Preparing` status with 0.0 kW flowing. Root cause: in OCPP 1.6, `SetChargingProfile` only sets the upper limit for a transaction — to actually deliver power the CSMS must initiate the transaction via `RemoteStartTransaction`. Some chargers (Easee, KEBA) auto-start on plug-in; others (the L11PMC) wait for the CSMS.

### Added

- **`ChargePoint.remote_start_transaction(id_tag, connector_id)`** — sends OCPP `RemoteStartTransaction` to begin a charging session. 30-second cooldown to prevent spamming if the charger keeps responding without entering a `Charging` state. Returns `True` if charger replies `Accepted`.
- **`ChargePoint.remote_stop_transaction(transaction_id)`** — sends OCPP `RemoteStopTransaction` to end the current session. Used when the EV controller wants to stop charging while a transaction is active.

### Changed

- **EV controller's OCPP write logic** now goes beyond `SetChargingProfile`:
  - When the controller wants to charge (`final_amps > 0`) AND the charger is in `Preparing` / `SuspendedEV` / `SuspendedEVSE` AND no session is active → send `RemoteStartTransaction(idTag="solar_ai")`.
  - When the controller wants to stop (`final_amps == 0`) AND a session IS active → send `RemoteStopTransaction(transaction_id)`.
- Logic is **state-based**, not transition-based — survives HA restarts and integration reloads cleanly. If the controller is restarted mid-cycle with a plugged-in car and FULL mode, the next tick re-detects the missing transaction and sends RemoteStartTransaction.

### Files touched

`ocpp_server.py`, `coordinator.py`, `manifest.json`.

---

## [0.27.0] — 2026-05-18

**Major release. Solar AI now ships its own embedded OCPP 1.6 server** — no separate HACS integration required for OCPP-connected EV chargers. This eliminates an entire class of compatibility bugs (the v0.10.12 `lbbrhzn/ocpp` integration's `vol.Match` schema serializer crash, the duplicate-cpid registration mess, the strict-validation rejection of the FoxESS L11PMC's slightly off-spec frames) and brings EV control fully inside Solar AI's surface.

### ⚠️ Breaking change — uninstall lbbrhzn/ocpp first

If you previously installed the `lbbrhzn/ocpp` HACS integration to drive an OCPP charger from Solar AI, **uninstall it before upgrading**:

1. Settings → Devices & Services → OCPP → 3-dots → **Delete**
2. HACS → Integrations → **Open Charge Point Protocol (OCPP)** → Remove
3. Restart Home Assistant
4. Upgrade Solar AI to v0.27.0 (this release)
5. Solar AI's embedded OCPP server starts on port 9000 (configurable)
6. The L11PMC continues pointing at `ws://<ha-ip>:9000/<cpid>/` — no charger-side change needed

If you skip steps 1–3, Solar AI's embedded server will fail to bind port 9000 and log a clear "port in use, did you uninstall lbbrhzn/ocpp?" message. EV controller stays inactive until the conflict is resolved.

If you prefer to keep `lbbrhzn/ocpp` for some reason, toggle **"Use Solar AI's embedded OCPP server"** OFF in Step 2 of the OptionsFlow. Solar AI then falls back to reading lbbrhzn/ocpp's HA entities (same behaviour as v0.26.x).

### Added

- **`ocpp_server.py`** — new file (~460 LOC) hosting an embedded OCPP 1.6 server with:
  - `OcppServer` class managing the WebSocket lifecycle (start/stop, port binding)
  - `ChargePoint` class per connected charger with permissive parsing (skips schema validation, catches protocol errors, ignores malformed `'[]'` keepalive frames the L11PMC sends, doesn't tear down the connection on bad frames)
  - **Inbound handlers**: `BootNotification`, `Heartbeat`, `StatusNotification`, `MeterValues`, `Authorize` (accept-all on LAN), `StartTransaction`, `StopTransaction`, `DataTransfer`
  - **Outbound**: `SetChargingProfile` (sets connector max current; called by EV controller)
  - **5-minute disconnect grace period** — `effective_status()` reports `Disconnected` only when no contact in 300 s. Survives Wi-Fi router reboots, charger power-cycles, brief network glitches without flapping the sensor state.
- **7 new charger sensors** (Solar AI's namespace, replacing `lbbrhzn/ocpp`'s entities):
  - `sensor.solar_ai_charger_status` — Available / Preparing / Charging / Finishing / Faulted / Disconnected
  - `sensor.solar_ai_charger_power` — live charge power (kW)
  - `sensor.solar_ai_charger_session_energy` — kWh delivered this session
  - `sensor.solar_ai_charger_session_duration` — minutes since session start
  - `sensor.solar_ai_charger_lifetime_energy` — total kWh (TOTAL_INCREASING, eligible for HA Energy dashboard)
  - `sensor.solar_ai_charger_info` — vendor/model/firmware/serial + last-heartbeat timestamp
  - `sensor.solar_ai_charger_session_log` — state = total sessions count; attribute = last 20 paired start/end with energy, duration, avg power
- **Permissive parsing** — catches python-ocpp's `ProtocolError` exceptions on each inbound frame and continues the loop. Counts errors in `cp.protocol_errors` for diagnostic visibility without log noise.
- **Configurable port** — `CONF_OCPP_PORT` (default 9000, range 1024–65535) in the OCPP Settings step.
- **Embedded toggle** — `CONF_OCPP_EMBEDDED` (default `True`) in the OCPP Settings step. Lets advanced users opt out and use `lbbrhzn/ocpp` instead (the existing entity-override fields then come back into play).
- **3 new select entities** on the EV / OCPP dashboard tab:
  - `select.solar_ai_ev_minimum_opladningshastighed` — minimum charge rate as whole-amp dropdown (6 A through 16 A). Replaces the previous kW slider with cleaner amp-based selection. Display labels show both A and kW: *"6 A (4.14 kW)"*, *"7 A (4.83 kW)"*, etc.
  - `select.solar_ai_ev_maksimum_opladningshastighed` — maximum charge rate, same widget type.
  - `select.solar_ai_standard_ev_tilstand_ved_tilslutning` — default EV mode applied when a vehicle plugs in fresh (Låst / Kun solenergi / Min via sol + batteri / Fuld kraft). Live-changeable from the dashboard instead of buried in the OptionsFlow's OCPP Settings step. Stored in `_stored["ev_default_mode"]` with fallback to the config-entry value.
  - The legacy `number.*_opladningshastighed_kw` slider entities remain in place for backward compatibility (any automation that referenced them keeps working) but are no longer shown on the dashboard.

### Changed

- `coordinator.py`:
  - `_get_ocpp_status()` / `_get_ocpp_power_kw()` now read from the embedded server's `ChargePoint.effective_status()` / `power_w` when the embedded toggle is on; legacy HA-entity path retained for users on lbbrhzn/ocpp.
  - `_set_ocpp_charge_rate()` calls `ChargePoint.set_current()` directly via WebSocket instead of going through the `ocpp.set_charge_rate` HA service.
  - New `get_charger_telemetry()` builds a dict of `charger_*` fields merged into the result dict for the new sensors.
  - New `_harvest_ocpp_sessions()` picks up completed sessions from each ChargePoint and appends them to a 500-cap session log in storage. Same pattern as `solar_floor_log`.

### Migration

- **v14 → v15** — seeds `ocpp_embedded = True` and `ocpp_port = 9000` for existing installs. EV controller's existing behaviour is preserved otherwise.

### Files touched

`ocpp_server.py` (new), `coordinator.py`, `sensor.py`, `config_flow.py`, `__init__.py`, `const.py`, `translations/en.json`, `translations/da.json`, `strings.json`, `manifest.json` (new requirement: `ocpp>=2.1.0`).

---

## [0.26.4] — 2026-05-18

User-facing feature add: a **battery-priority threshold** that lets the user say "fill the house battery first up to X %, then divert solar surplus to the EV". Standalone slider, no other behaviour changes.

### Added

- **`number.solar_ai_ev_batteri_forst_taerskel`** (Battery-first threshold) — new live slider on the EV / OCPP dashboard tab. Range 50–100 %, default 80 %.
  - In **PV** and **PV+battery** modes, the EV controller returns `target_kw = 0` while `battery_soc < threshold` and reports reason *"Batteri prioriteret: 60% / 80% — EV venter til batteri er fyldt"*. The inverter naturally diverts solar surplus into the house battery during this hold.
  - Once `battery_soc ≥ threshold`, the controller resumes normal surplus tracking and the EV starts charging.
  - **FULL** mode ignores the threshold (user wants max charge regardless of battery state).
  - **Låst** mode unaffected (already 0 by definition).
  - Persisted via the coordinator's `_stored` dict (live-adjustable, survives HA restart).
- New coordinator method `set_ev_battery_priority_soc(value)` for the slider entity to call.

### Migration

- **v13 → v14** — seeds `ev_battery_priority_soc = 80` for existing installs. Behaviour change is opt-in: users who want the old "EV competes with battery immediately" behaviour can drag the slider down to their floor SoC (e.g. 50 %).

### Files touched

`const.py`, `coordinator.py`, `number.py`, `__init__.py`, `config_flow.py`, `translations/en.json`, `translations/da.json`, `strings.json`, `manifest.json`.

---

## [0.26.3] — 2026-05-18

Self-healing patch for the OCPP entity override fields. Discovered during the first live EV-controller test session: when the user changed the CPID, the auto-derived status/power entity overrides (e.g. `sensor.<your-cpid>_status`) became stale and pointed at entities that no longer exist. Clearing them via OptionsFlow didn't actually remove them from the saved config (a separate OptionsFlow bug yet to be addressed). End result: Solar AI's EV controller reported "Unavailable" forever, even after the charger reconnected.

### Fixed

- **Self-healing OCPP entity override**. New helper `_resolve_ocpp_entity()` is used by both `_get_ocpp_status()` and `_get_ocpp_power_kw()`. If the user-set override points to an entity that doesn't exist in HA's state registry, the override is silently ignored and the coordinator falls back to the auto-derived name (`sensor.<cpid-lowercase>_status` / `sensor.<cpid-lowercase>_power_active_import`). Logs a debug line so the behaviour is traceable. This makes stale override values harmless — users no longer need to manually clear override fields after changing CPID.
- Translation label for `ev_ocpp_charge_point_id` still misleading (says "what the charger announces, e.g. <your-charger-serial>"). Should be re-worded to clarify it's the **CPID configured in the OCPP integration**, not the charger's announced serial. Deferred to a future patch — not strictly blocking.

### Files touched

`coordinator.py`, `manifest.json`.

---

## [0.26.2] — 2026-05-18

Patch follow-up to v0.26.1 fixing a startup-phase warning that v0.26.0 introduced when the decoupled EV control loop was added.

### Fixed

- **EV control loop no longer blocks HA's startup phase.** The previous implementation registered the loop via `hass.async_create_task`, which HA's bootstrap waits for during the startup phase — and an `await asyncio.sleep` inside a `while True:` loop never completes, so HA logged *"Something is blocking Home Assistant from wrapping up the start up phase"* every restart. Switched to `hass.async_create_background_task` (with a name argument) which is the supported way to register long-running tasks that the bootstrap should not wait on. No functional change; cleaner logs and faster startup.

### Files touched

`coordinator.py`, `manifest.json`.

---

## [0.26.1] — 2026-05-18

Follow-up to v0.26.0 that surfaces the new time-based hysteresis to the user. The controller had been computing `ev_state`, `ev_arming_seconds_left`, and `ev_cooling_seconds_left` since v0.26.0 but no sensor exposed them — so the dashboard could not show *why* the controller was being patient during cloud-flicker. This release wires those fields into a dedicated sensor and adds a Mushroom card to the EV / OCPP dashboard tab.

### Added

- **`sensor.solar_ai_ev_status`** — primary state machine indicator (IDLE / ARMING / CHARGING / COOLING) with the following attributes:
  - `arming_seconds_left` — countdown until charging starts (during ARMING)
  - `cooling_seconds_left` — countdown until charging stops (during COOLING)
  - `active_mode`, `target_kw`, `target_amps`, `surplus_kw`, `last_commanded_amps`, `reason`, `enabled`
- Translations (en, da, strings) for the new sensor name.

### Changed

- **Dashboard tab order**: the EV / OCPP tab moves from position 6 (rightmost) to position 2 (second from the left). New order: Oversigt / EV / OCPP / Priser & Plan / Historik / Indstillinger / Logs.
- **EV / OCPP dashboard tab** gains a Mushroom template card rendering the new sensor — *"Starter om 23 sek"* during ARMING, *"Stopper om 142 sek"* during COOLING, *"Oplader: 4.2 kW"* during CHARGING.

### Files touched

`sensor.py`, `translations/en.json`, `translations/da.json`, `strings.json`, `manifest.json`, plus the live Lovelace dashboard via WebSocket.

---

## [0.26.0] — 2026-05-18

This release reworks the EV charge controller so behaviour can be tuned to match any OCPP charger's response time, and so the start/stop anti-flap windows are configurable in seconds (not coordinator ticks). The controller now runs in its own asyncio task at a user-set cadence, decoupled from the main fast-poll. The EV "really charging" power threshold also becomes user-configurable. README polish: the inaccurate "every 5 minutes" claim is corrected to the actual 30 s default (10–300 s range).

### Added — Configurable EV control loop (time-based hysteresis)

- New **OCPP Settings** fields:
  - **Control loop interval** (5–60 s, default 10 s) — how often the EV controller re-evaluates surplus and adjusts the charge rate. Independent of the main coordinator fast-poll, so you can pick a cadence that matches your charger's OCPP write tolerance.
  - **Start window** (10–600 s, default 60 s) — solar surplus must hold ≥ minimum charge rate for this long before charging starts. Stops a passing cloud from triggering a stuttering session.
  - **Stop window** (30–1800 s, default 180 s) — solar surplus must stay below the minimum for this long before charging stops. After stop, a new start requires another full start-window of sustained surplus.
  - **EV charging detection threshold** (500–10 000 W, default 3 000 W) — above this power level, Solar AI treats the EV as truly charging (used by the grid-charge gating, hourly-pattern learner, and max-kW learner).
- **Decoupled control loop**: a dedicated `asyncio.Task` calls `_run_ev_controller` at the configured cadence; the main coordinator update only caches inputs. The loop is started in `async_setup_entry` and cancelled in `async_unload_entry`.
- **Time-based hysteresis** (`_apply_ev_time_window`) replaces the previous 2-tick counter. Timestamps mark when surplus crossed above/below the minimum-charge threshold; transitions fire only after the elapsed seconds exceed `start_window` / `stop_window`. Cancelling the opposite-side timer on each crossing prevents start/stop oscillation.
- **New telemetry**:
  - `ev_state` — `IDLE` / `ARMING` / `CHARGING` / `COOLING`
  - `ev_arming_seconds_left` — countdown until charging starts
  - `ev_cooling_seconds_left` — countdown until charging stops
  - Lets the dashboard render *"Starter om 23 sek"* or *"Stopper om 142 sek"* instead of just the binary state.

### Changed

- The 3 hard-coded `EV_CHARGE_THRESHOLD_W = 3000` references in `coordinator.py` are now read via `self._ev_charge_threshold_w()`, which honours the user-set value with the 3 000 W default as fallback.
- Plug-in event and `set_ev_mode` now reset the new timestamp-based timers, not just the legacy tick counters.
- README: "Every 5 minutes (configurable)" → **"Every 30 seconds (configurable, 10–300 s)"**. The actual default has always been 30 s; the README's claim of 5 minutes confused the max with the default.
- README: "Real charging detection" + "EV on Solar sensor" lines updated to call out that the 3 000 W threshold is now configurable.

### Migration

- **v12 → v13** — seeds the four new EV control settings with their defaults for existing installs. Existing behaviour is preserved: 60 s start window matches the previous *2-tick × 30 s* hysteresis exactly, and 180 s stop window is a slight relaxation (was 60 s) that gives passing-cloud tolerance. Users who want the old aggressive stop behaviour can dial the stop window back to 60 s.

### Files touched

`const.py`, `coordinator.py`, `config_flow.py`, `__init__.py`, `translations/en.json`, `translations/da.json`, `strings.json`, `manifest.json`.

---

## [0.25.5] — 2026-05-17

This release bundles several layers of new functionality: Phase B1 (the EV charge controller), adaptive solar learning, two new persistent logs, a redesigned 3-step OptionsFlow, and device-registry-aware entity discovery. The intermediate v0.25.1–v0.25.4 versions are folded into this release because they were all bug-fixes/iteration on top of v0.25.0 features and never shipped externally.

### Added — Phase B1: OCPP-driven EV charge controller (opt-in)

- **4 charging modes** selectable via `select.solar_ai_ev_mode`:
  - **Låst** — no charging
  - **Kun solenergi** — solar surplus only; stops below minimum
  - **Min via sol+batteri** — tops up to minimum with battery; never grid
  - **Fuld kraft** — max charge rate from any source
- **Dynamic surplus tracker** — ramps the OCPP current setpoint between 4.14 kW (3-phase 6 A) and 11 kW (3-phase 16 A) every coordinator tick, adapting in real-time to solar variation
- **Anti-flap hysteresis** — 2-tick (60 s) confirmation window before start/stop transitions; 2 A max ramp per tick; 1 A minimum change to trigger an OCPP write
- **User-pickable default mode** that takes effect when a vehicle plugs in fresh
- **Min/max charge rate sliders** (defaults: 4.14 / 11.0 kW for 3-phase 16 A)
- **5 visibility sensors**: `ev_target_kw`, `ev_target_amps`, `ev_surplus_kw`, `ev_active_mode`, `ev_reason`
- **Opt-in toggle** — feature is OFF by default. Existing installs see no behaviour change until the user explicitly flips `Enable EV charge controller (OCPP)` in Options.

### Added — Dedicated OCPP Settings pane in OptionsFlow

OptionsFlow restructured into 3 steps: Parameters → **OCPP Settings** (new) → Entity Mapping. The new pane consolidates everything Solar AI needs to drive an OCPP-connected charger:

- Master enable toggle (off by default)
- OCPP charge point ID (what the charger announces, e.g. `<your-charger-serial>`)
- Optional status / power sensor entity overrides (auto-derived from the charge point ID)
- Default EV mode on plug-in

### Added — Adaptive per-hour solar forecast correction

- **24 hour-of-day accuracy buckets** — Solar AI now learns a separate forecast→actual ratio for each hour, instead of one global ratio. Captures the shape difference between forecast and reality (e.g. east panels under-shoot afternoon forecasts) **without the user telling Solar AI anything about panel count, orientation, tilt, or shading**.
- Optimizer applies hour-specific factor per slot when building DP input; falls back to the global ratio for hours with fewer than 8 daylight samples.
- **Self-tuning** — ~7 days of daylight observations to fully populate the buckets. No configuration required.
- **`sensor.solar_ai_solar_hourly_learning`** exposes the 24 learned factors + sample counts as attributes. State = number of hours warmed up (0–24).

### Added — Solar floor event log

- **`sensor.solar_ai_solgulv_log_blokering`** — persistent record of every time the solar export floor activated and resumed. Paired block→resume sessions with `start_ts`, `end_ts`, `duration_min`, `price_at_start`, `price_at_end`, `floor`. State = total event count; last 20 events as the `events` attribute. Up to 500 entries retained.

### Added — Device-registry-aware entity discovery

- **New `discovery.py` module** finds FoxESS Modbus entities by their stable `unique_id` suffix rather than hard-coded `entity_id` strings. Survives entity renames, multi-inverter installs, language packs, and integration version changes.
- Setup wizard now uses discovery to pre-fill every FoxESS entity field. New users with a default FoxESS Modbus install go from "12 manual entity dropdowns" to "all fields pre-filled correctly".

### Added — Configuration reference doc

- **Configuration reference** — every slider, switch, and setup-wizard field explained in plain English: what it controls, its range and default, and concrete advice on when to change it. Linked from the README.

### Added — Dashboard

- **New "EV / OCPP" tab** on the dashboard exposing the mode selector, live target / surplus values, min/max sliders, EV-connection status, and a pointer to the OCPP Settings pane.
- **New "Logs" tab** consolidating the Session log, Solar floor block log, and Savings totals in a single place.

### Fixed

- **Solar floor log missed blocks that were active at HA startup.** Original logic only opened a block on a `10000 → 25` transition, but in-memory state resets to `-1` on every restart. Fixed to track any entry/exit of the floor-active state (limit == 25), regardless of where it transitions from. Notifications still only fire on direct `10000 ↔ 25` to avoid noise during grid-charge transitions.
- **OptionsFlow refused to submit when Forecast.Solar / Solcast entity fields were left blank.** The schema's `default=""` was being validated by the EntitySelector as "neither valid entity ID nor valid UUID". A new `_entity_optional` helper omits the default when no value is saved; combined with HA's frontend treating null/empty as absent for `vol.Optional`, the form now submits cleanly. Same fix applied to the setup-wizard solar source step and the OCPP Settings step's status/power entity overrides.

### Migrations

- **v9 → v10** seeds `live_data_source = "evcc"` for existing installs (v0.24.0 carry-over)
- **v10 → v11** seeds `ev_default_mode = "locked"`
- **v11 → v12** seeds `ev_controller_enabled = false`

### Setup requirements (one-time, only when EV controller is enabled)

- Requires the [lbbrhzn/ocpp](https://github.com/lbbrhzn/ocpp) HA integration installed
- L11PMC's OCPP backend must be repointed from EVCC to `ws://<ha-ip>:9000/<charger-id>/`
- EVCC must release the OCPP socket (stop the loadpoint or stop EVCC entirely)

---

## [0.24.0] — 2026-05-16

### Added — Phase A: EVCC becomes optional

The integration can now run without EVCC. A new first step in the setup wizard (and a new field in the Options menu for existing installs) lets you pick the **live data source**:

- **EVCC** — everything from EVCC (default; behaviour unchanged for existing installs)
- **Hybrid** — FoxESS sensors for live grid/PV/load, EVCC for EV state (loadpoints + battery mode)
- **FoxESS only** — no EVCC at all. Solar AI reads grid/PV/load from FoxESS Modbus sensors. No EV detection, no EVCC battery-mode coordination.

#### Solar forecast source expanded

Solcast HA integration is now supported as a direct source (in addition to EVCC and Forecast.Solar). The Auto fallback chain becomes EVCC → Forecast.Solar → Solcast. FoxESS-only installs see only the non-EVCC options in the dropdown.

#### Hard safety check for FoxESS-only mode

Selecting FoxESS-only forces the user to read a clear warning and tick a hard acknowledgement: *"I have no EV, or my EV charger is configured to avoid the house battery."* This is non-skippable because without EV charge detection the battery could grid-charge concurrently with EV charging, potentially overloading the mains breaker.

#### Hybrid mode resilience

When in Hybrid mode, if EVCC is unreachable on a tick, the integration logs a warning and continues with the FoxESS-derived live state and empty loadpoints — instead of dropping the whole entity. EVCC-only mode keeps its existing hard-fail behaviour.

#### v9 → v10 schema migration

Existing installs are automatically migrated with `live_data_source = "evcc"` so behaviour is unchanged unless explicitly switched.

---

## [0.23.0] — 2026-05-16

### Added

- **Solar forecast source picker** — the integration no longer has to read the solar forecast from EVCC/Solcast. A new config-flow step lets you choose between:
  - **EVCC** (default — unchanged behaviour, Solcast under the hood)
  - **Forecast.Solar** — the native HA integration. Solar AI reads the per-hour `watts` attribute from a user-picked sensor (typically `sensor.energy_production_today`) and converts it to the same internal format.
  - **Auto** — try EVCC first; fall back to Forecast.Solar if EVCC fails or returns empty.

  Existing installs are migrated automatically to source = EVCC, so behaviour is unchanged unless you explicitly change it. The new option is also available in the integration's Options menu (Settings → Devices & Services → Solar AI → Configure).

- **Solar export floor notifications** — two new mobile push toggles for when the integration blocks solar export (because the live sell price has dropped below your `min_export_price` floor) and when it resumes:
  - "Notifikation: solareksport blokeret (prisgulv)"
  - "Notifikation: solareksport genoptaget"

  These cover a behaviour that was previously silent — the export-limit register would flip between 25 W and 10 000 W based on price, with no log entry or notification. Both toggles default to off; enable per device in the Notifikationer card.

### Fixed

- **OptionsFlow now actually applies changes.** Before this release, the Options form saved values to `entry.options` but the coordinator only read from `entry.data`, so OptionsFlow edits to floor/max SoC, efficiency, currency, polling interval, and DSO were silently ignored. The OptionsFlow now writes back to `entry.data` directly so changes take effect after the automatic reload. If you've ever changed something in the Options menu and noticed it didn't apply — it will now.

### Removed

- **Dead config field `min_solar_export_price`** — defined in `const.py` and seeded into `entry.data` by the migration, but never read anywhere. The actual minimum export price floor is and remains controlled by the `min_export_price` slider, which is wired up correctly. Removing the dead constant is a no-op for behaviour.

---

## [0.22.1]

### Changed

- **Minimum gevinst pr. kWh slider range widened back to 0.00–3.00 DKK/kWh** (was 0.00–0.50 in v0.22.0). The tighter v0.22.0 range turned out to be too restrictive for setups that want a higher safety margin. The previous one-time migration that clamped stored values above 0.50 has been removed; existing values are now preserved as-is.
- **Dashboard restructured into 4 tabs** — Oversigt / Priser & Plan / Historik / Indstillinger. All 82 existing entities preserved, just reorganised so the daily-use overview is clean and configuration/diagnostics are tucked under the Indstillinger tab. No code changes; the dashboard YAML in `dashboard/dashboard_da.yaml` has been updated and the live Lovelace config on HA was updated via the WebSocket API.
- **Mushroom Cards added as an optional dashboard dependency** ([github.com/piitaya/lovelace-mushroom](https://github.com/piitaya/lovelace-mushroom)) — used for the status chips and large tiles on the Oversigt tab. Install via HACS → Frontend before importing the dashboard.

---

## [0.22.0] — 2026-05-16

### Changed — Optimizer rewrite (more accurate, more far-sighted)

This is a meaningful upgrade to the day-ahead DP optimizer. The decision quality should improve noticeably on days with large price spreads and especially in the last few hours of each day. Five things changed:

1. **Native 15-minute resolution** — the optimizer now solves directly at the Nord Pool day-ahead grid (15-min slots) instead of averaging 4 slots into an hourly bucket. Short evening price spikes that only last 15–30 minutes are now visible to the planner. Solving time is still well under 100 ms even at the longer 48-h horizon.
2. **48-hour horizon when available** — once tomorrow's day-ahead prices are published (around 13:00 CET each day), the optimizer plans across the full ~48-hour window instead of cutting off at hour 24. This lets it pre-charge tonight for tomorrow's morning peak, etc.
3. **Terminal value at horizon end** — previously the model assigned zero value to whatever SoC remained at the end of the planning window. That caused unnecessary discharge in the last few slots. The new terminal value `(remaining usable kWh) × discharge_eff × expected_sell_price` ensures the battery preserves usable charge into the next day.
4. **Forward-only spread check** — the "is this export profitable?" gate previously used the cheapest buy price *anywhere* in the planning window, which was overly optimistic for late-day exports (no cheap recharge available after them). The check now uses the cheapest buy *after* the candidate export slot only.
5. **Battery degradation cost** — every CHARGE and EXPORT decision now pays a small per-kWh cycle cost (default **0.10 DKK/kWh**, configurable via a new number entity). This stops the model from approving thin arbitrage that doesn't cover the wear it causes. Calibrated for residential LFP at ~2000 DKK/kWh installed cost using marginal-wear literature.
6. **Solar accuracy correction applied to optimizer input** — previously the learned solar accuracy factor (rolling median of actual/forecast ratio) was used only on display sensors. The DP planned against raw Solcast forecasts, which meant a systematic 20–30 % overshoot would lead the optimizer to assume more solar coverage than would actually arrive. The factor is now applied per slot inside the DP.
7. **House grid-import cost at floor** — when battery SoC sits at floor and house load exceeds solar, the deficit is imported from the grid at the current buy price. Previously the DP didn't see this cost and effectively treated it as free. The new model adds it explicitly, making strategic CHARGE actions more attractive when high-buy hours are expected later in the day.
8. **Solar overflow export revenue when full** — symmetric fix: when SoC sits at max and solar exceeds house load, the surplus is exported at the current sell price. The DP now counts this revenue, which makes strategic pre-emptive EXPORT (to make room for incoming solar) more attractive.

### Added

- **Battery wear cost setting** — new number entity `Batteri-slidomkostning` lets you tune the per-kWh degradation cost between 0.00 and 1.00 DKK/kWh. Default 0.10. Increase if you want the system to take fewer cycles; decrease (or set to 0) for maximum arbitrage activity.

### Changed

- **Minimum arbitrage spread slider** retuned for the new economic model. Range is now **0.00–0.50 DKK/kWh** in 0.05 steps (was 0.10–3.00), default lowered to **0.30**. With explicit degradation cost and efficiency losses now priced inside the DP, the old 1.0 default was effectively double-counting and blocking legitimate multi-cycle days. Existing installs with stored values above 0.50 are migrated down to 0.50 to keep the slider and the optimizer in sync.

---

## [0.21.5] — 2026-05-16

### Added

- **Configurable push notifications** — four new toggle switches let you choose exactly which events trigger a push notification on your iPhones (via the HA Companion app): export started, export stopped, charging started, charging stopped. Each toggle is independent — enable only the events you care about. A separate toggle is created automatically for every registered HA Companion device (iPhone, iPad, etc.) so you can pick exactly which devices receive the notifications.
- **Session log end time** — the Sessionslog dashboard card now shows both the start time and end time ("Slut") for each session, making it easier to see how long each export or charge window ran.

---

## [0.21.4] — 2026-05-16

### Added

- **Session log** — Solar AI now records every export and grid-charge session with a full summary: start and end time (Copenhagen local), SoC range (start → end %), duration in minutes, estimated kWh moved, and revenue/savings in DKK. Sessions are logged on each mode transition and stored persistently across restarts (up to 500 entries). A new `sensor.solar_ai_session_log` entity exposes the count of total logged sessions as its state and the 20 most recent sessions as a `sessions` attribute. A dashboard markdown card shows the last 15 sessions in a table.

---

## [0.21.3] — 2026-05-16

### Fixed

- **Integration fails to start when EVCC solar forecast endpoint is unavailable** — if EVCC's `/api/tariff/solar` returns 404 or any error on the first coordinator run, the integration entered `setup_retry` and all entities became unavailable. Solar forecast data is now fetched with independent error handling: a failure logs a warning and falls back to cached/empty data, without blocking the price fetch or startup. EDS spot prices and the optimizer continue to work normally.

---

## [0.21.2] — 2026-05-16

### Fixed

- **Sensor device class warning** — removed `device_class=ENERGY` from 10 forecast and snapshot sensors that represent estimated or available kWh values rather than cumulative energy meter readings (`solar_forecast_24h`, `solar_forecast_6h`, `solar_forecast_24h_adjusted`, `solar_forecast_6h_adjusted`, `predicted_load_24h`, `exportable_kwh`, `importable_kwh`, `net_solar_for_battery`, `solar_28d_avg`, `learned_capacity`). HA requires `state_class=total` or `total_increasing` when `device_class=energy` is used; since these sensors are not energy meters, the correct fix is to drop the device class. Units (`kWh`) and `state_class=measurement` are unchanged.

---

## [0.21.1] — 2026-05-16

### Fixed

- **EDS price source** — switched from the discontinued `Elspotprices` dataset (last updated 2025-09-30) to the current `DayAheadPrices` dataset. Field names updated: `TimeDK` (was `HourDK`) and `DayAheadPriceDKK` (was `SpotPriceDKK`). The new dataset has 15-minute resolution; the optimizer already averages slots within each hour so behaviour is unchanged. Fetch limit increased to 192 slots (4 × 48 hours) to cover today + tomorrow. This was the cause of the "no records returned" warning seen immediately after v0.21.0 was deployed.

---

## [0.21.0] — 2026-05-15

### Added

- **Day-ahead dynamic programming optimizer** — the core decision engine has been rebuilt. Instead of comparing the current price to a 24-hour percentile and acting reactively, Solar AI now runs a backward-induction DP over all 24 future hourly slots every time prices refresh. The state is battery SoC at 1 % resolution (101 states) and the actions are CHARGE, EXPORT, or IDLE. The optimizer finds the globally optimal multi-cycle sequence — e.g. "charge at 02h and 03h, export at 11h and 17h" — by accounting for round-trip efficiency, house load, solar forecast, EV charging likelihood, and all pricing costs in one computation. The resulting plan drives `should_export` and `should_grid_charge`; all existing safety guards (SoC bounds, EV active-charging lock, EVCC override, minimum export price floor, grid headroom cap) remain as hard constraints on top.

- **Per-hour house load profile learning** — alongside the existing 2h/28d rolling averages, Solar AI now maintains a 24-slot daily load profile: one learned kW value per hour of day, updated via exponential moving average with ~8-day memory per slot. The optimizer uses this profile to estimate per-slot battery drain from house load instead of a flat 24h estimate, significantly improving the accuracy of multi-cycle charge/export planning (e.g. correctly accounting for morning and evening demand peaks). Two-layer outlier guard: hard ceiling at `grid_max_kw` (physical limit) + soft ceiling at 5× the current estimate once the model is warm (rejects sensor spikes without blocking genuine large loads). Exposed as the **"House load — learned (this hour)"** sensor; full 24-slot profile is in the sensor's `profile_kw` attribute.

- **EV max charge rate learning** — a new season-independent single-value model learns the car's maximum AC charge rate (~20-sample EMA). Only full-speed sessions (≥ 80 % of current learned max) are included, so summer solar-throttled sessions do not drag the estimate down. The learned value is used by the optimizer to estimate how much solar the EV will consume per hour, giving the battery an accurate picture of net solar surplus. Exposed as the **"EV max charge rate (learned)"** sensor.

- **Energi Data Service spot price source** — spot prices are now fetched directly from the [Energi Data Service](https://api.energidataservice.dk) `DayAheadPrices` dataset (Nord Pool day-ahead, 15-min resolution, DKK/MWh → DKK/kWh) instead of EVCC's `/api/tariff/grid` endpoint. This removes the dependency on EVCC for price data and resolves the issue where EVCC returned zero rates. Copenhagen CET/CEST timezone conversion is handled correctly year-round. Today + tomorrow (up to 192 slots) are fetched in one call. EVCC grid tariff is kept as an automatic fallback if EDS is unreachable. Price zone defaults to DK2 (eastern Denmark); change via `CONF_PRICE_AREA` in `const.py` for DK1.

### Changed

- **Decision logic driven by optimizer plan** — `should_export` now requires the optimizer to have recommended EXPORT for the current hour (instead of checking `price ≥ p75` reactively). `should_grid_charge` now requires the optimizer to recommend CHARGE (instead of checking `buy price ≤ p25`). The reactive thresholds remain as a fallback before the first optimizer run (first hour after startup). All physical and EVCC safety guards are unchanged.

- **"Today's plan" sensor updated** — charge and export hours now come directly from the optimizer's output plan rather than a simple sorted-price greedy heuristic. The plan correctly accounts for multi-cycle scenarios where the cheapest charge slot is not necessarily the first slot of the day.

- **Minimum spread check in optimizer** — the DP EXPORT action is only allowed when `sell_price − best_24h_buy / efficiency ≥ min_spread`. This ensures the user-configured minimum spread threshold is respected in the plan, not just at execution time.

- **Outlier protection on both learning models** — house load profile and EV max rate both apply a two-layer guard on every learning tick: (1) hard physical ceiling at `grid_max_kw` — no real load can exceed the breaker; (2) soft ceiling at 5× the current estimate once the model is warm — rejects measurement spikes while allowing genuine large loads through.

---

## [0.20.1] — 2026-05-15

### Fixed
- **Dashboard switch entity ID** — the 15-minute price resolution toggle in the dashboard templates (`dashboard_da.yaml`, `dashboard_en.yaml`) referenced the wrong entity ID (`switch.battery_arbitrage_price_resolution_15min`). Corrected to the actual entity ID assigned by HA (`switch.solar_ai_15_minutters_prisoplosning`). The live dashboard was also patched with this fix and the 24h price chart section that was missing from it.

---

## [0.20.0] — 2026-05-15

### Added
- **15-minute price resolution** — a new switch entity "15-minute price resolution" controls the granularity of the 24h price chart. When on, the chart emits one row per native DSO slot (typically 15 minutes, showing HH:MM timestamps and up to 48 rows for the next 12 hours). When off (default), the chart shows one row per hour as before. The toggle appears directly above the price chart on the dashboard.

### Changed
- **Arbitrage model uses native slot resolution throughout** — the house drag cost and solar offset calculations now operate on the actual DSO slot granularity (15-min or hourly, whatever EVCC provides). Previously all calculations assumed 1-hour slots, which underestimated drag in 15-minute markets. Slot durations are derived automatically from the gap between consecutive EVCC forecast slots.
- **Per-slot solar forecast in drag model** — the house load drag calculation now uses the actual per-slot solar forecast (Watts from EVCC) to offset house load for each individual slot, rather than a flat `solar_kwh / 24` average. This means drag cost is lower during daylight hours (solar covers the house) and correctly zero-adjusted at night.

---

## [0.19.0] — 2026-05-15

### Changed
- **Arbitrage spread model now accounts for house load drag and round-trip efficiency**

  Previously the spread was simply `export_price − buy_price_min`, which ignored two real costs:

  1. **Round-trip losses on the recharge**: to restore what we sold we must buy more kWh than we exported. The recharge cost is now `buy_price_min ÷ round_trip_efficiency` instead of `buy_price_min` flat.

  2. **House load drag**: while the battery is depleted (from now until the cheapest recharge slot), the house must buy from the grid instead of drawing from the battery. The model now calculates this cost hour by hour using the actual forecast buy prices for each hour in the drag window, offset by expected solar production (`solar_forecast_24h ÷ 24` per hour). The drag cost is divided by the exportable kWh to get a per-kWh penalty that is subtracted from the spread.

  The temperature-adaptive learned charge rate determines how quickly the battery can recover once charging starts, and the drag window ends precisely when the cheapest charge slot begins.

  Net effect: the model will be more conservative — it will decline exports whose headline spread looked attractive but whose actual net profit (after recharge cost and grid house load during depletion) is below the minimum spread threshold.

---

## [0.18.3] — 2026-05-15

### Changed
- **Removed minimum spread and minimum solar export price from setup wizard and options flow** — both values are controlled exclusively via number entities on the dashboard and were redundant in the config flow. Existing values are preserved; the number entities remain the single source of truth.

---

## [0.18.2] — 2026-05-15

### Fixed
- **Options flow description clarified** — page 1 now reads "Press Submit to map your inverter and battery sensor entities on the next page." so users know exactly what to do to reach the entity mapping step.

---

## [0.18.1] — 2026-05-15

### Fixed
- **Options flow — entity mapping now discoverable** — the Parameters page (step 1 of 2) now shows a description: "Step 1 of 2 — Submit to continue to entity mapping →". Previously users had no indication a second page existed.

---

## [0.18.0] — 2026-05-15

### Added
- **Configurable entity mapping** — Solar AI no longer requires FoxESS Modbus entity IDs to be hardcoded. All six battery sensor entities (SoC, cell temperature, charge power, discharge power, lifetime charge total, lifetime discharge total) can now be mapped to any HA sensor during setup or changed later via the integration's Options flow. The setup wizard now has a dedicated "Battery Sensor Entities" step with HA entity pickers for each sensor. The three inverter control entities (work mode, force charge power, force discharge power) likewise now use entity pickers instead of plain text fields. Existing installs are automatically migrated at startup — they receive the FoxESS Modbus defaults and work without any manual intervention. This is the foundation for using Solar AI with non-FoxESS inverters or custom sensor naming.

### Changed
- Config entry schema version bumped 7 → 8 to accommodate the new sensor entity keys.
- Setup flow: "FoxESS Inverter Entities" step retitled to "Inverter Control Entities"; inverter control fields now use HA entity pickers (select/number domain filters). A new "Battery Sensor Entities" step follows it with sensor entity pickers.
- Options flow: a second page ("Entity Mapping") is now reachable from the options menu, listing all 10 entity fields (inverter ID + 3 control + 6 sensors) for post-install changes.

---

## [0.17.0] — 2026-05-15

### Changed
- **Solar export blocked below minimum export price floor** — Solar AI now writes the FoxESS export limit register (46616) directly on every poll tick, not just on mode transitions. When the net export price is at or below your configured floor, the limit is set to 25 W — effectively blocking solar panel export as well as battery export. When above the floor it is set to 10 000 W. During grid charging it is always set to 0 W (unchanged behaviour). This matches the behaviour of the legacy `FoxESS - Export Limit by Spotprice` automation that Solar AI was previously disabling. The floor is enforced even when Solar AI's arbitrage switch is off. The register is only written when the limit value actually changes, to avoid unnecessary wear.
- **README updated** — export floor section and decision loop updated to reflect the 25 W solar blocking behaviour.

---

## [0.16.2] — 2026-05-15

### Changed
- **README fully updated** — documents all features added since v0.11.2: negative price guard, 24h price chart, tonight's plan, generic spot price source, export power cap, mode-change notifications, minimum export price floor, auto-fetched indfødningstarif, feed-in tariff sensor, mirror display sensor, and Price Breakdown floor indicator. Updated sell-side price formula, decision loop, sensors reference, configuration table, dashboard section, prerequisites, and known limitations.

---

## [0.16.1] — 2026-05-15

### Changed
- **Price Breakdown card — export floor indicator** — the Arbitrage-spread section now shows a second status line when a minimum export price floor is configured (> 0): it displays the current net export price and a ✅/⛔ indicator showing whether it is above or below the floor. When the floor is 0.00 (default) the line is hidden to avoid clutter.

---

## [0.16.0] — 2026-05-15

### Added
- **Min. export price display sensor** — a new read-only sensor (`min_export_price_display`) mirrors the minimum export price setting and displays it with two decimal places (e.g. `0,10`). HA only applies `minimumFractionDigits` to number entities when the entity registry `dp` field is present, which is hardcoded to sensor-domain entities only. The mirror sensor is the correct fix: it gets `dp` via `suggested_display_precision=2` and the dashboard can show it in place of the raw number entity value. The number entity itself remains available for editing.

---

## [0.15.3] — 2026-05-15

### Changed
- Reverted display-precision workarounds from v0.15.1–v0.15.2 (entity registry options, `extra_state_attributes`). After tracing HA's source, the compact `dp` field that `getNumberFormatOptions` reads is hardcoded to `domain == "sensor"` entities only — there is no mechanism to force trailing zeros for number entities from outside HA. Code cleaned up and limitation documented in a comment.

---

## [0.15.2] — 2026-05-15

### Fixed
- **Minimum export price now displays with two decimal places** — HA's Lovelace number formatter checks `stateObj.attributes.display_precision` when determining how many fractional digits to show. The entity now exposes `display_precision: 2` in its state attributes, so the frontend applies `{minimumFractionDigits: 2}` and the card shows `0,10` instead of `0,1`. (Previous attempts via entity registry options didn't work because HA only computes the compact `dp` field for sensor entities, not number entities.)

---

## [0.15.1] — 2026-05-15

### Fixed
- Number entity `async_added_to_hass` now writes `display_precision` (not `suggested_display_precision`) into the entity registry options — the key the frontend reads for user-set precision on number entities.

---

## [0.15.0] — 2026-05-15

### Added
- **Auto-fetched indfødningstarif** — Solar AI now automatically retrieves the DSO and Energinet feed-in tariffs from Energi Data Service and deducts them from the export price. For DINEL customers this covers "Nettarif indfødning C" (code `TC_IND_03`, currently 0.0063 DKK/kWh) and the Energinet "Indfødningstarif produktion" (code `40010`, currently 0.005 DKK/kWh) — a combined 0.0113 DKK/kWh that was previously missing from the sell-side calculation. Works for any DSO whose indfødningstarif record Note contains "indfødning c". Refreshed on the same daily cycle as the import tariff schedule.
- **Feed-in tariff sensor** — new sensor `feed_in_tariff` shows the total auto-fetched indfødningstarif (DSO + Energinet) in DKK/kWh.

### Changed
- Export price formula updated: `net_export = spot_ex_vat − retailer_fee − feed_in_tariff_total`. The `export_fee` number entity now covers only the retailer/trading fee; the indfødningstarif is no longer something users need to enter manually.
- **Today's plan now respects the minimum export price floor** — export hours shown in the plan card only include hours where the net sell price exceeds your configured minimum. Hours that would be blocked at runtime no longer appear as planned export hours.
- **Minimum export price displays at two decimal places** — the number entity now shows and accepts values like `0.00`, `0.10` etc. (step 0.01, two-decimal display).

---

## [0.14.0] — 2026-05-15

### Added
- **Configurable minimum export price** — a new number entity (`min_export_price`, 0.00–2.00 DKK/kWh, step 0.01) lets you set a floor below which Solar AI will not export. At the default of 0.00 the behaviour is identical to before (only blocks when price is actually negative). Raise it to e.g. 0.50 DKK/kWh to avoid selling at times you consider unprofitable.

---

## [0.13.0] — 2026-05-15

### Added
- **24h price chart sensor** — a new sensor (`price_chart`) carries the buy and sell price for every hour in the 24h forecast window as extra attributes (`slots`). Each slot contains `h` (hour of day), `buy` (full buy price incl. tariffs + VAT), and `sell` (net export price). A dashboard card can now read these attributes to render a visual price overview.
- **Tonight's plan sensor** — a new sensor (`todays_plan`) summarises the three cheapest hours to charge and the three most valuable hours to export in plain text (e.g. `Charge: 23h, 00h, 01h  ·  Export: 08h, 09h, 10h`). Also exposed as `charge_hours` and `export_hours` attributes for automation use.
- **Negative spot price handling** — Solar AI now reacts correctly when spot prices go negative. It will never export when the export price is ≤ 0 (you would be paying the grid to take your energy). When the full buy price (incl. tariffs + VAT) reaches ≤ 0, it activates grid charging immediately regardless of the spread threshold — the grid is paying you to consume.
- **Generic spot price source** — the spot price entity is no longer tied to Strømligning. Any HA sensor that reports the current spot price excl. VAT in your local currency works: Strømligning, Tibber, or a custom template sensor. The config flow step is relabelled accordingly. `stromligning` removed from `after_dependencies` in manifest.json.
- **Export power cap** — a new number entity (`max_export_kw`, 0–10 kW, step 0.5 kW) lets you cap how much power the inverter pushes to the grid during export sessions. Set to 0 (default) for uncapped operation. When set, Solar AI writes the value to the FoxESS force-discharge-power entity on every export activation.
- **Mode-change notifications** — a new switch entity (`notifications_enabled`) enables Home Assistant persistent notifications whenever Solar AI transitions between operating modes. Each notification shows the new mode and the reason for the change. Off by default.

### Changed
- Config entry schema bumped to **v7**. Existing installs migrate automatically on restart: `stromligning_entity` is renamed to `spot_price_entity` preserving your current selection.
- `strings.json` kept in sync with `en.json` (language fallback for unsupported HA languages).
- **Dashboard — 24h price chart redesigned** — merged the colour, bar, and time into a single column, reducing from 5 columns to 3 (`Time | Buy | Sell`). Columns now align properly and the card is less cramped.
- **Dashboard — today's plan redesigned** — replaced the plain-text entity card with a markdown card showing a two-column summary (⚡ charge hours vs 💰 export hours) plus a full 24h visual timeline grid so you can see at a glance when the battery plans to charge and export.

---

## [0.12.2] — 2026-05-15

### Fixed
- **Dashboard markdown tables broken** — the YAML `>` (folding) block scalar was used for the markdown card content in both dashboard files, which collapses all newlines into spaces. Markdown tables require real newlines to render. Changed to `|` (literal) block scalar in `dashboard_da.yaml`, `dashboard_en.yaml`, and `battery_arbitrage_dashboard.yaml`.

---

## [0.12.1] — 2026-05-15

### Fixed
- **Language fallback broken** — `strings.json` (HA's fallback for unsupported languages) was out of sync with `en.json`, missing every entity and string added from v0.8.0 onwards. Any user with a non-Danish, non-English HA language would have seen missing or incorrect labels. `strings.json` is now identical to `en.json` and will be kept in sync going forward.

---

## [0.12.0] — 2026-05-15

### Added
- **Full language support** — Solar AI now ships complete English (`en`) and Danish (`da`) language packs covering every user-visible string: entity names, config flow labels, options flow labels, service descriptions, sensor state values, and binary sensor state labels.
- **Translated sensor states** — the *Operating mode* sensor now displays human-readable translated states (`Self-use` / `Exporting` / `Grid charging` / `Disabled` in English; `Selvforbrug` / `Eksporterer` / `Netopladning` / `Deaktiveret` in Danish). The *Season mode* sensor shows `Summer` / `Winter` (or `Sommer` / `Vinter`). All state values follow HA's configured language automatically.
- **Two dashboard files** — `dashboard/dashboard_en.yaml` (English) and `dashboard/dashboard_da.yaml` (Danish). Every card title, entity label override, and markdown card is fully consistent within each file. Import the one matching your language. `battery_arbitrage_dashboard.yaml` is kept for backwards compatibility and mirrors the Danish version.

### Changed
- Language follows Home Assistant's own language setting — no separate Solar AI language selector needed. Entity names and state labels switch automatically when HA's language is changed.

---

## [0.11.2] — 2026-05-14

### Fixed
- **DSO tariff double-counted** — Dinel publishes the same nettarif C time under two codes: `TCL<100_02` (residential, < 100 kWh/h) and `TCL>100_02` (large consumer, > 100 kWh/h) with identical 24-hour prices. Both passed the varying-prices filter and were summed, doubling the tariff (e.g. 2 × 0.24 = 0.48 DKK/kWh at peak instead of 0.24). Tariff records with identical 24-hour price profiles are now deduplicated — only the first match is included.

---

## [0.11.1] — 2026-05-14

### Fixed
- **Nettarif C time still showed 0 after 0.10.2 fix** — Dinel (and similar DSOs) pre-publish hundreds of future daily records.  The API returns results sorted alphabetically by `ChargeTypeCode`, so codes like `TAH`, `TAL`, `TBH` fill the first 500 positions and push `TCL<100_02` (the nettarif C time) beyond the fetch limit.  Both queries now include `end=tomorrow` which trims all future pre-published records from the response.  With that filter the daily `start=today&end=tomorrow` query returns only 7 records — and the correct nettarif C time is among them.

---

## [0.11.0] — 2026-05-14

### Added
- **DSO dropdown** — the DSO GLN field in *Settings → Integrations → Solar AI → Configure* is now a dropdown menu showing your grid operator by name instead of a raw GLN number. Dinel (Jutland/Fyn) is the first entry; more DSOs will be added over time.
- **Spot price markup entity** — new live box-input entity (0–0.50 DKK/kWh) for the per-kWh add-on that your electricity retailer charges on top of the raw spot price (handelstillæg / abonnementstillæg). Defaults to 0.00. Takes effect immediately on the next 5-minute tick. Added to the buy-side price formula: `(spot + markup + network tariff + elafgift) × VAT`.

### Fixed
- Config entry migrated to v6: existing installs with the old Dinel capacity-charge GLN (`5790000610976`) are automatically corrected to the nettarif C time GLN (`5790000610099`) on restart.

---

## [0.10.2] — 2026-05-14

### Fixed
- **Daily-updated DSO records now found** — DSOs like Dinel publish one tariff record per day (`ValidFrom=today`, `ValidTo=tomorrow`). The previous `start=2022-01-01&limit=500` query sorted oldest-first and never reached today's record (1 278+ records exist for Dinel going back to 2022). The tariff fetch now issues **two parallel queries**: one from today (catches daily records at position 0) and one from 2022 (catches seasonal/annual records from Energinet and other DSOs), then merges and deduplicates the results.
- **Default DSO GLN corrected** — changed from `5790000610976` (Dinel capacity/power charges only — no hourly nettarif) to `5790000610099` (Dinel nettarif C time — the correct hourly time-of-use tariff). Existing installs: update the **DSO GLN** field in *Settings → Integrations → Solar AI → Configure* to `5790000610099` if you are on Dinel.

---

## [0.10.1] — 2026-05-14

### Fixed
- **Tariff API query returned zero results** — the `start=today` date filter in the DatahubPricelist query meant only tariffs starting *in the future* were returned. Changed to a fixed lookback of 2022-01-01 so all currently-valid tariff records are captured.
- **Wrong Energinet GLN** — GLN `5790001102620` has no records in the datahub; corrected to `5790000432752` (Energinet transmission/system tariffs).
- **Energinet tariff over-counted non-residential charges** — the query now only includes charge code `40000` (Transmissions nettarif, 0.043 DKK/kWh), excluding `40010` (Indfødningstarif produktion — applies to large producers, not residential), `40020` (132/150 kV HV tariff), and TSO-connected industrial tariffs. No indfødningstarif is included on either the buy or sell side.
- **DSO query included capacity charges** — added a `require_all_prices` filter so only D03 records with a full 24-hour price profile are summed. This correctly excludes Effektbetaling (power/capacity charges that store only Price1) and keeps only the hourly time-variable nettarif C.
- **Default elafgift corrected** — changed default from 0.977 to 0.01 DKK/kWh. Existing installs: update the **Elafgift** entity value in the dashboard to match your actual electricity duty.

---

## [0.10.0] — 2026-05-14

### Added
- **Hourly DSO tariff integration** — Solar AI now fetches your grid operator's hourly network tariffs (nettarif C) from Energi Data Service (DatahubPricelist API), combined with Energinet's system/transmission tariffs. The tariff schedule is refreshed once per day and cached; on failure the previous schedule is kept.
- **Elafgift number entity** — A live box-input entity (0–3.00 DKK/kWh, default 0.977) lets you set the Danish government electricity duty. Takes effect immediately on the next 5-minute tick.
- **Grid tariff this hour sensor** — Shows the total network tariff (DSO + Energinet + elafgift) for the current local hour in DKK/kWh.
- **DSO GLN field** — The config / options flow now includes a text field for your DSO's GLN number (default: `5790000610976` — Dinel/Radius). Change it in *Settings → Integrations → Solar AI → Configure* if your DSO is different.

### Changed
- **Buy-side price now includes full tariff stack** — Grid-charge decisions use `(spot + DSO tariff + Energinet tariff + elafgift) × VAT` as the true buy cost. Previously only spot × VAT was used. Percentile comparisons for grid-charge thresholds are computed over these full buy-side costs, correctly accounting for which hours of the day are cheapest to charge.

---

## [0.9.0] — 2026-05-14

### Changed
- **Split-rate polling** — EVCC live state (`pvPower`, `gridPower`, EV status, battery mode) is now fetched on every fast tick. Price/tariff data (`/api/tariff/solar`, `/api/tariff/grid`) is refreshed at most once per hour, matching the rate at which DSO price data actually changes. This eliminates the unnecessary hourly hammering of the tariff endpoint while keeping live sensors fresh.
- **Configurable live-data poll interval** — new integer field in the config / options flow (10–300 seconds, default 30 s). Change it in *Settings → Integrations → Solar AI → Configure* and the integration reloads with the new interval.
- All learning models (load history, EV pattern, capacity sampling, savings, solar accuracy) continue to run every 5 minutes regardless of the fast poll rate, preserving the statistical validity of their rolling windows.
- Storage is only flushed to disk on 5-minute learning ticks, reducing I/O on flash-based HA installs.

---

## [0.8.0] — 2026-05-14

### Added
- **Configurable buy-side VAT** — a live number entity (0–50 %, box input) lets you enter the VAT percentage applied to your electricity purchase price. Replaces the hardcoded 25 % Danish rate. The arbitrage spread calculation and grid-charge decisions update on the next 5-minute tick.
- **Sell-side fee** — a live number entity (0–0.50 DKK/kWh, slider) lets you enter the per-kWh cut taken by your electricity seller when exporting. Defaults to 0.00. Previously this was hardcoded at 0.01 DKK/kWh.
- **Live solar production sensor** — exposes EVCC's `pvPower` as a proper power sensor (kW). Shows what the solar panels are producing right now.
- **Currency selector** — choose DKK, EUR, SEK, NOK, or GBP in the config / options flow. All price and savings sensor units (e.g. "DKK/kWh", "DKK") update automatically when the integration reloads. Existing installs default to DKK.

---

## [0.7.5] — 2026-05-14

### Added
- EV on Solar and EV on grid power tiles now show live charge power (e.g. "6.5 kW") directly on the tile. The active mode shows the actual kW; the inactive one shows "—". The `charge_kw` attribute is also available on both binary sensors for use in automations.

---

## [0.7.3] — 2026-05-14

### Changed
- Dashboard: EV Status is now a proper titled card (heading + three tiles) using a vertical-stack with a heading card.

---

## [0.7.2] — 2026-05-14

### Changed
- Dashboard: EV connection status, EV on Solar, and EV on grid power are now combined into a single three-tile row. All three turn green when active. Removed the standalone EV entry from the Conditions glance.

---

## [0.7.1] — 2026-05-14

### Changed
- Dashboard: *EV on grid power* and *EV on Solar* are now displayed as side-by-side tile cards that turn green when active. Removed the duplicate EV on grid power row from the Conditions glance.

---

## [0.7.0] — 2026-05-14

### Added
- **EV on Solar sensor** — new binary sensor that turns `on` when the EV is actively charging in EVCC's `pv` mode with real charge power flowing (> 3 000 W). Complements the existing *EV on grid power* sensor, which only triggers for `now`/`minpv` modes that compete for grid capacity.
- **Dashboard: colour-coded EV charging tiles** — the *EV on grid power* and *EV on Solar* sensors are now displayed as two side-by-side tile cards that turn green when active, making it immediately obvious which charging mode is in use.

---

## [0.6.0] — 2026-05-14

### Added
- **Automatic config migration** — Solar AI now migrates existing config entries when updating to a new version. Missing fields are filled in with sensible defaults automatically. Users never need to reconfigure the integration after an update.
- **Auto-detected round-trip efficiency** — Solar AI reads the FoxESS inverter's lifetime charge and discharge energy totals and computes the actual round-trip efficiency automatically (`discharge_total ÷ charge_total`). The manually configured value is used as a fallback for new installs with less than 100 kWh of lifetime data.
- **Learned battery capacity** — During Force Charge cycles, Solar AI measures energy put into the battery against the observed SoC rise to learn the true usable capacity over time. After 20 samples (typically a few charge cycles), the learned value replaces the manually configured one. The manually configured capacity remains the fallback until enough data is collected.
- **Three new sensors**: *Learned battery capacity* (kWh), *Auto-detected efficiency* (%), and *Capacity learning samples* (count) — track calibration progress directly in HA.

---

## [0.5.0] — 2026-05-14

### Added
- **Grid overcurrent protection** — Solar AI now reads the live grid import power from EVCC and calculates available headroom before starting battery charging. The force-charge rate is automatically capped to keep total grid draw below your circuit breaker limit (default 17 kW, with a 0.5 kW safety margin). If headroom drops below 0.3 kW, grid charging is skipped entirely for that tick.
- **Grid import limit input field** — New number entity lets you enter your circuit breaker capacity (5–63 kW, step 0.5 kW) directly from the dashboard. Persisted in storage, takes effect on the next 5-minute tick.
- **Two new sensors**: *Grid import power* (live kW from grid) and *Grid headroom* (kW remaining before the breaker limit). Both visible in the new Grid card on the dashboard.
- **Minimum arbitrage spread slider** — Live number entity (0.10–3.00 DKK/kWh, step 0.05) lets you tune the spread threshold without going through the config flow. Persisted in storage and takes effect on the next 5-minute tick.
- Refactored internal config-number class to be generic (supports both slider and box input modes), shared by all live-adjustable settings.

### Fixed
- **Buy-side VAT correction** — Grid charging decisions and spread calculations now use the electricity price including 25% Danish VAT (what you actually pay), while the sell side correctly continues to use the excl. VAT spot price (what you receive). Previously both sides used the excl. VAT price, which made the spread appear wider than it really is and could trigger grid charging that wasn't truly profitable.

---

## [0.4.0] — 2026-05-13

### Added
- **EV charge pattern learning** — Solar AI now learns, hour-by-hour, when your EV is actually charging (using real charge power > 3 000 W, not just "connected"). Grid charging is automatically skipped during hours where the EV typically charges, avoiding competition for cheap overnight electricity. The probability is learned via exponential smoothing (~8-day memory per hour of the day).
- **Seasonal mode detection** — A 28-day rolling average of daily solar production determines whether the system is in *summer* or *winter* mode (threshold: 6 kWh/day). This gradually adapts without hard-coded calendar dates. Defaults to *winter* (conservative) until 7 days of data are available.
- **Peak-price reservation for battery export** — The battery now only exports to the grid when the current export price is at or above the 75th-percentile price for the day. This reserves stored energy for true evening peak hours instead of selling too early at mediocre prices. Solar surplus still exports automatically in Self-Use mode.
- **3 new sensors**: `season_mode` (summer/winter), `solar_28d_avg` (kWh/day), `ev_charge_probability` (% this hour).

### Fixed
- `solar_will_fill` logic was too optimistic — it previously used raw 6 h gross solar production. It now uses the full 24 h accuracy-corrected solar forecast *minus* the predicted house consumption, giving the true net surplus available for battery charging.

---

## [0.3.0] — 2026-05-12

### Added
- **Live SoC threshold sliders** — Two number entities (sliders) in the dashboard let you adjust the battery floor SoC (minimum during export, 10–100 %) and maximum SoC (grid-charge ceiling, 10–100 %) at any time without restarting HA. Changes take effect on the next 5-minute tick and are persisted across restarts.
- **Actual & missed savings tracker** — Six new sensors track how much money Solar AI has saved (or would have saved if disabled):
  - *Actual savings*: revenue from battery export + cheap grid charging, per day / 7 days / 30 days.
  - *Missed savings*: estimated opportunity cost when the system is switched off, per day / 7 days / 30 days.
  - Values are stored in a 90-day rolling log that survives HA restarts.

---

## [0.2.0] — 2026-05-09

### Added
- **7-bucket temperature-based charge rate control** — Learned charge rates are now tracked across seven temperature bands (< 0 °C, 0–5 °C, 6–15 °C, 16–21 °C, 21–35 °C, 35–50 °C, > 50 °C) instead of five. This gives finer control at the critical low-temperature range where lithium batteries charge significantly more slowly.
- **Solar forecast accuracy factor** — Solar AI tracks actual PV production vs. Solcast forecasts over a 4-day rolling window (576 × 5-min samples) and applies a learned correction factor (0.3–1.5×) to all forecasts. This makes the self-use, export, and grid-charge decisions more realistic when Solcast consistently over- or under-estimates.
- **Net solar for battery sensor** — Shows how many kWh of solar are available for the battery after the house load is subtracted (24 h horizon, accuracy-corrected).
- **EVCC battery-mode awareness** — Solar AI now checks whether EVCC has independently taken control of the battery (hold/charge mode set by something other than Solar AI). If so, it does not override EVCC's decision. When Solar AI itself sets EVCC to hold/charge, it tracks that and restores *normal* mode when done.
- **Vacation / low-load detection** — If house load drops below 25 % of the 28-day baseline for 4+ hours, Solar AI flags vacation mode. Predicted house load uses a more conservative (1.5× short-term average) estimate during vacation to avoid unnecessary grid charging.

### Fixed
- System now defaults to **OFF** on first install — the user must consciously enable the arbitrage switch after a learning period, rather than starting in an active state.
- Metrics (prices, forecasts, learned rates) are always collected even when the switch is off, so data is ready when the user turns it on.

---

## [0.1.0] — 2026-05-07

### Added
- Initial release: **Battery Arbitrage** (later renamed Solar AI).
- Core arbitrage engine: buy cheap grid electricity, sell at peak prices using FoxESS Force Charge / Feed-in First work modes.
- Strømligning spot-price integration (excl. VAT) for sell-side pricing.
- EVCC integration for grid charging via EV charger infrastructure.
- 5-bucket temperature-based charge rate learning (calibrated during Force Charge cycles at 90th-percentile power).
- 28-day rolling house load model with 2 h short-term average for load prediction.
- Lovelace dashboard with price chart, battery status, load model, and arbitrage controls.
- Config flow with auto-detection of FoxESS Modbus entities.
- Services: `force_export`, `force_grid_charge`, `restore_normal`, `reset_learning`.
- Full Danish (da) and English (en) translations.
