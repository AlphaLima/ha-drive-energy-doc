# Changelog

## 0.2.3 (2027-01-01)
- Fixed (issue #8): image links (vehicle picture, receipt photos) and the CSV export expired after an hour in a panel that stayed open, Home Assistant counted the requests as failed logins and banned the computer. The panel now reloads its data before the links expire (also when the tab comes back to the foreground) and signs the CSV link only when you click it.
- Fixed (issue #7): a charge at a public charger whose charge level is reported only every few minutes, or whose plug sensor flickers, was split into many small entries. A new charge that starts within 30 minutes of the previous one at the same charge level, the same odometer reading and the same place, without the plug having been pulled in between, is now merged into the previous entry.

## 0.2.2 (2026-12-31)
- The list shows the number of photos as a small badge on the thumbnail when an entry has more than one (white number).
- Changed: the line of notes in the panel header no longer shows open windows or doors (the logbook still notes them after a trip), the fault memory counter, or service items that are only “pending”. Many cars report these values late or technically, and the manufacturer's app does not show them. Warnings of the car and due or overdue service are still shown.

## 0.2.2b1 (2026-12-27)
- The list shows the number of photos as a small badge on the thumbnail when an entry has more than one.

## 0.2.1 (2026-12-25)
- Fixed: an entry made from a receipt that is sent much later (for example from work) no longer takes the car's current position. The position of the station is used instead: from an earlier entry with the same address, otherwise by searching the address.
- Changed: the PDF file name of the printout is the title of the printout (logbook or fuel log, vehicle, plate, month), the title is shown as “Logbook” / “Fuel log”.

## 0.2.0 (2026-12-24)
Stable release with everything from 0.1.92b1, 0.2.0b1 and 0.2.0b2. A Home Assistant restart is needed after the update.

- **Trip log** (new, optional, under Configure → Logbook): trips from the odometer and position, driver detection and questions by Companion app or Telegram, private/business, trip list with filters, movable and hideable columns, driver colours, statistics per day, week, month or year, CSV and print export, compact view on phones.
- **Setup assistant**: guided setup, sensor suggestions from the car's device, check report, diagnostics download.
- **Car information**: CO₂ sensors, service reminder, warnings of the car in the panel header.
- **Languages**: dialogs and error messages in 36 languages (machine translated, not yet reviewed by native speakers).
- **Known limitation**: cars whose integration reports the position late or rarely (for example only the last parking place) can show a wrong destination and a single point in time for a trip; the distance from the odometer is still right.

## 0.2.0b2 (2026-12-24)
- Printing the trip log with the chart switched on includes the chart and the summary table above the list.
- Trip log rows are tinted by driver, in the same colours as the chart; the colour button switches it off.
- Trip log columns: start location (off by default) and GPS position can be switched on and off in the columns dialog.
- Trip log statistics: the chart button now shows distance or number of trips per day, week, month or year, split by driver or purpose, with a table below.
- Trip log: columns can be rearranged by dragging the header and hidden via the columns button, per vehicle; the printout follows the same order.
- Trip log: the start column is off by default (it repeats the previous destination) and can be switched on in the columns dialog.
- Trip log on phones: each trip is a compact card (date, time and distance, destination on one line, driver, purpose and odometer below).

## 0.2.0b1 (2026-12-23)
- New: trip log (individual trips) under Configure → Logbook: trips are detected from the odometer and the car's position (or, without car sensors, from the driver's phone), with start and destination address, times, odometer readings and distance. After each trip a Companion app or Telegram message with one button per driver asks who drove; the driver can also be changed in the panel. The purpose (private or business) is asked with buttons as well and can be set in the list. New **Trips** view with CSV and print/PDF export, sums per driver and purpose; columns are sortable and the list can be filtered by driver, purpose and month. Service `add_trip` enters a trip by hand.
- New: logbook notifications are off by default; *ask who drove*, *ask private or business*, the channels (Companion app, Telegram) and a standard purpose are settings, and *Send a test trip* (service `simulate_trip`) tries the questions. Car sensors (tyre pressure, warnings, oil level, inspection, windows/doors) are found automatically from the car's device and can be reported as notes in the logbook; "Inspection due" is added when a service reminder is overdue.
- New: problems of the car (alert sensors, open windows/doors, overdue service) show as a line under the vehicle name in the panel header.
- New: **Configure → Import car sensors** reads the car's device and fills odometer, position, level, charging power and the logbook alert sensors (after a preview).
- New: optional “is in the car” sensor per driver (Shortcuts automation with the car's name, or the Driving focus) as the strongest driver hint.
- New: driver detection from the phones during the trip: phone stayed with the car, left home at about the same time as the car, or all other drivers' phones stayed home or far away (also with router or Bluetooth trackers); shown as a suggestion.
- New: the service reminder can be set in the options dialog (Configure → Service (reminder)), no longer only through the service `log_service`.
- New: all dialog texts (setup, options, field names, entity names) and all error messages are translated into 36 languages, the panel already was; the translations were machine-made and not yet reviewed by native speakers.
- Changed: hints in the panel header are split: warnings of the car (orange) and information such as a service due or an engine-oil notice (blue, with friendly state words like “pending”).
- Changed: error messages of the services and the panel are translated (services use translation keys).

## 0.1.92b1 (2026-12-22)
- New: setup assistant. Adding the integration now asks first how the data should come in (the car's sensors, or only photo and receipt), then runs the global settings and the first vehicle in one go (no second "add integration" round), asks for the plug sensor of electric cars and hybrids, and ends with a check report (sensor values and units, position, AI for receipts, price source, message channels) before anything is saved. In the photo mode the sensor section is folded.
- New: set up a vehicle from its device: pick the car's device (from the manufacturer's integration) and drive type, level, odometer, location, charging power and charging type sensors are suggested (by name, unit and class); a plug-in hybrid is recognised by having both a fuel and a battery level.
- New: diagnostics download (Settings → Devices & services → Drive Energy Doc → ⋮) with license plate, positions, addresses, stations, keys, phone numbers and notes redacted.
- New: sensors CO₂ (12 months) and CO₂ per km (fuel litres and electricity with an adjustable grid factor, default 380 g/kWh; solar electricity counts 0).
- New: service reminder: service `log_service` (interval, optional odometer) and sensor "Next service in" (negative when overdue).
- The setting "Quiet time without increase" now says that it does not end an electric charge as long as a plug sensor, the position or the odometer is known (the charge then ends when unplugged, driving off or after 48 hours), and points to the button "Finish charge now".

## 0.1.91 (2026-12-21)
- Fixed: a charge or refuelling was lost when no price had been determined and the car has an odometer sensor (crash while saving).
- Fixed: slow home charging was never recognised. A rise of the state of charge was discarded after 10 minutes without a further one, but at 3.4 kW a 77 kWh battery needs about 15 minutes per percent. It is now kept for up to 2 hours.
- Unplugging now saves the charge after at most 2 minutes instead of up to 10.
- Charging again shortly after unplugging no longer counts the previous session's wallbox energy.
- A charge is no longer lost silently when saving fails: the error is written to the log with its full traceback, saving is retried twice and finally a basic entry (levels, time, estimated energy) is stored.
- Fixed: a fixed electricity price with a decimal comma or a unit ("0,35", "70 HUF") was silently ignored.
- The plug sensor states `done` and `scheduled` count as plugged in. A state that means neither plugged nor unplugged is written to the log.
- New: the edit dialog has the fields station and address, with a list of stations from the Tankerkönig integration and from earlier entries. Changing them updates the position: from the list, from an earlier entry of the same station, otherwise from the address via OpenStreetMap. A real GPS position close by is kept.
- `/drive-energy-doc?vehicle=` now also accepts the license plate and works while the panel is already open.
- Fixed: the "Live charge kWh" sensor used the state class "measurement", which Home Assistant rejects for energy sensors (warning in the log); it is now "total".
- Charging curve: the state of charge is drawn as a line between the moments it changes instead of a staircase.

## 0.1.90 (2026-12-19)
- Home charging ends when the plug sensor reports "no car" (Fronius Wattpilot): spaces, hyphens and underscores in plug states now count the same, so the charge is saved on unplugging instead of staying open.
- Accessory entries (AdBlue, oil …) ignore the odometer printed on the receipt and take the last known reading instead.
- Editing an entry no longer marks quantity, price and odometer as "manual" when they were not changed (the dialog sends all fields).
- AdBlue entries now show their consumption (litres per 100 km since the previous AdBlue fill-up) in the consumption column.
- Average AdBlue consumption now starts at the first AdBlue fill-up with a known odometer reading (the first fill only sets the baseline) instead of the very first odometer reading, so it shows from the second fill-up on.
- A receipt photo with the same quantity and total as an existing entry is now attached to that entry as documentation (address and values from the receipt apply) instead of asking whether to overwrite.
- Fix: a home charge booked from EV Home Charging now gets the odometer reading of the detected charge (it stayed empty when the session was booked first).
- New: home charges from the integration **EV Home Charging** are booked automatically. DED listens to its event `ev_home_charging_session_finished` and creates the charging entry of the detected vehicle (energy from the wallbox meter, mixed price, solar share, peak and average power). The wallbox fields below are then not needed; they stay for other wallboxes. If DED already detected the same charge from the level, the two are merged (no double entry; a receipt keeps priority).
- Fix: since 0.1.89 new home charges showed only the average power instead of battery and wallbox energy. The note column and the edit/note dialogs now show battery kWh, wallbox kWh, loss (dialogs) and average power together; the power is no longer written into the note field.

## 0.1.89 (2026-12-05)
- Phone view: entry cards are more compact (date and time on one line, smaller receipt thumbnail and buttons, less padding).
- New charging entries get the average charging power in the note (e.g. "Ø 7,4 kW"); existing entries are not changed.
- Printed list is more compact: date and GPS position stay on one line and empty station/address lines no longer add blank space to every row.
- Electric and plug-in hybrid vehicles also get: average charging loss (12 months), energy (kWh) and power (kW, needs the wallbox power sensor) of the running charge (0 when idle), and a binary sensor "Charging".
- New sensors per vehicle: odometer, cost per 100 km (12 months), and solar share (12 months) for electric and plug-in hybrid vehicles. The last-refuel sensor has a `recent` attribute with the last 5 entries (excluded from the recorder). Python change: needs a Home Assistant restart.
- Double-clicking an entry row opens the edit dialog (same as Enter on the selected row).
- Changing the language in the user profile is applied to the panel right away, without reloading the page; the currency symbol follows the new number format.

## 0.1.88 (2026-11-30)
- With colours switched off, the whole printout is black and white: receipt photos, car picture, logo, plate and charts are printed in greyscale.
- Photo cropping is more relaxed: only tall, narrow paper receipts are cropped, with a wider margin (4 % instead of 1.5 %); pump, charger and dashboard photos stay uncropped, as do photos where the crop would remove little.
- In the statistics view the picture button (receipts in print) switches the chart: off hides the chart and its selector on screen and in print, only the table remains.
- Clicking a statistics chart switches the numbers in the bars on or off (remembered per browser).
- Statistics charts show the value as a number inside each bar or bar segment (high enough) for all vehicle types in the month and year view. Y-axis labels keep the decimals of their step (2.5 instead of 3).
- Plug-in hybrids use the same colour scheme in the distance charts: the km chart and the electricity / fuel share charts (% and km) split the electric part into solar (yellow) and grid (green) next to fuel (red-orange).
- Cost charts (amount, price per kWh, cost per 100 km) for EVs and plug-in hybrids split the electricity cost into solar (yellow) and grid (green). Solar energy is valued at the median price of charges with 100 % solar (usually the feed-in tariff); without such charges at the price of the charge itself.
- With row colours switched off (colour button), all charts are drawn in greyscale: fuel dark, electricity medium, solar / accessories light grey, other series by brightness.
- Row colours of the entry list use the chart colours: fuel red-orange, charging green shading to yellow with the solar share of the charge, accessories blue (home charging no longer has its own yellow).
- Statistics charts show the solar share in yellow (also the solar-share chart itself): for EVs the distance, energy and consumption bars (km, kWh, kWh/100 km) are split into solar and grid, for plug-in hybrids the electricity column of the double bars; the tooltip shows the split.
- Chart bars are drawn semi-transparent with a solid outline in the series colour and vertical grid lines per period (like the Home Assistant energy charts). Chart colours: electricity is green and fuel red-orange in all statistics charts, the charging curve (wallbox green, car dark green, charge level green) and the charging-loss chart.
- Statistics have their own toolbar button (bar chart icon, highlighted while active) instead of the “List” entry in the selector; the “+” button (manual entry) moved from the toolbar to a smaller tile next to the photo button; the selector next to it now only picks the period (week / month / year / loss by power). While statistics are shown, Print / PDF prints the statistics (chart and totals table as displayed) instead of the entry list. Switching on returns to the last chosen period, default month. The chosen view (list or statistics with its period) is remembered per browser and kept when switching vehicles; the push-notification link still opens the list.
- EV consumption: calculated from the battery balance instead of “full to full” (batteries are rarely charged full, charge targets change, many small PV charges): energy charged since the last charge with a known charge level, corrected for the difference in charge level, divided by the distance (at least 50 km). Charging losses stay included, as measured at the wallbox. Imported charges marked as implausible restart the balance instead of distorting it.
- Duplicate warning: entries measured by the home wallbox are no longer flagged as “duplicate” (same amount, or several charges at the same odometer reading after raising the charge target or with PV surplus are normal there).
- Import: new websocket command `drive_energy_doc/import` takes over entries from another refuel or charging log (list of entries; entries already imported, recognised by `import_key`, are skipped, or updated with `update: true`; photos and acknowledgements stay). Imported entries that were already implausible in the old log carry a warning “Imported, values in the old charging log implausible”.
- Totals table: bar chart above the table with its own column selector “Chart” (default consumption – for hybrids “l/100 km + kWh/100 km”; “none” hides it; remembered per browser), independent of the sort order. One bar per period, oldest on the left, tooltip per bar; negative values such as a charging loss point downwards. Sorting and chart use the values as displayed (e.g. mpg). Plug-in hybrids: “Amount” and “Cost/100 km” are shown as stacked bars split into fuel (red-orange), electricity (green) and accessories (blue) (legend and tooltip with the parts). New chart option “Quantity l + kWh” for plug-in hybrids: fuel and electricity as paired bars per period, litres on the left axis, kWh on the right axis, each with its own scale. The same for consumption (“l/100 km + kWh/100 km”). For hybrids these replace the separate quantity and consumption chart options; the axis units are shown above each axis. New chart option “Electricity / Fuel (%)” for hybrids: one 100 % bar per period, split by the share of distance driven on electricity vs. fuel, estimated as electric distance = kWh ÷ electric consumption (measured, at least 20 kWh/100 km, because a hybrid's measured consumption is spread over all kilometres), at most the distance driven in the period; the rest counts as fuel. Both parts are labelled in the middle of their colour segment; the tooltip shows the estimated distance per part. A second option “Electricity / Fuel (km)” shows the same split as stacked bars in absolute distance on one km axis, each part labelled with its distance.
- Totals table (week / month / year): sortable by clicking a column header (first click descending, next click ascending; empty values always at the bottom; remembered per browser). The period column (week / month / year) sorts the same way: newest at the top first, oldest at the top on the next click.
- Statistics: new tile “€/100 km (12 months)” (all amounts including accessories after the first entry with an odometer reading in the last 12 months, divided by the distance driven) and, for diesel vehicles, “AdBlue l/100 km” (all AdBlue entries over the distance driven). The totals table (week / month / year) gets the columns “€/100 km” and, for diesel, “AdBlue l/100 km”. Imperial units: per 100 mi and US gallons.
- Merging entries: new websocket command `drive_energy_doc/merge` combines two entries of the same charge (e.g. charge target reached, then raised later): quantities, amounts and energy are added, power and solar share weighted by quantity, start and charge level “from” come from the earlier entry, end and “to” from the later one; the charging curves are joined.
- Charge during a data gap of the car: if the car's backend delivers nothing for hours and then reports a higher charge level and a higher odometer reading at the same time (driven and charged elsewhere in between), DED now recognises this. The quantity adds the energy used for the distance driven (Ø consumption of the last five charges), the outdated position is not used, and the entry gets a warning “location and quantity estimated” (gone once a receipt replaces the values). Previously only the net increase was recorded, at the last known position.
- Charging curve: where the power sensor delivered no value (unavailable) or no sample was recorded for more than 30 minutes, the line now has a gap instead of a straight diagonal across the gap (e.g. a pause overnight).

## 0.1.87 (2026-11-28)
- Charge type: If the car reported its charge level only after the charge (e.g. Audi with a stale state of charge), the charge type sensor was never sampled and AC was missing. If the home wallbox delivered the quantity, AC is now assumed (source “Wallbox”).
- HACS: Every release now includes the file `drive_energy_doc.zip` (contents of `custom_components/drive_energy_doc`). HACS installs from it (`zip_release` in hacs.json) and shows the download count in the store. If a beta tag is moved, the release workflow only replaces the ZIP file instead of failing with “release already exists”.
- Imperial units: If Home Assistant uses the imperial unit system, DED shows miles, gallons and mpg (USA: US gallon; GB: miles and mpg with the imperial gallon, fuel is still bought in litres) and electricity consumption in kWh/100 mi. Data is still stored in metric units (km, litres); conversion happens only on input and output: odometer sensor in miles, receipts in gallons (the receipt AI reads the unit), typed values and odometer photos, panel (list, totals, analysis, print, edit), messenger texts, CSV export and sensors (consumption, price, last refuel). In the panel, a “US”/“UK” ↔ “SI” button in the toolbar switches the display to metric units (remembered per browser, only shown when HA is not set to metric).
- List: column headers (icons) centred.
- List: the “Station” column shows a fuel pump icon (a charging station with a bolt for EVs, both for plug-in hybrids) instead of a location pin; “Quantity” is shown as “Litres/l” or “kWh” (right-aligned), “km” and “l/100 km” without an icon, the amount as “Σ/€”, text only.
- List: units are shown in the column header as “icon/unit” (e.g. /km, /l, /l/100 km, /kWh, /kW, /%), the cells show only the number; differing units (PHEV electricity in kWh, accessories in pieces) stay next to the number. In the card view on phones, units stay next to the numbers.
- Installations outside the euro area (e.g. GB): amounts are now converted to the currency set in Home Assistant (Settings → System → General) instead of always to euros; euro receipts are converted there at the ECB daily rate like any other foreign currency. Panel, print, messenger texts and sensors (price, 12-month costs) show the home currency (£, $, CHF …). Nothing changes for euro installations.
- The menu button on phones did not appear in b3: HA set `narrow` before the panel file was loaded, and the value shadowed the setter (as previously with `hass`); it is now adopted when the panel is attached. The logo is no longer cut off on the left.
- Panel on phones (Companion app, narrow screens): menu button at the top left opens the collapsed sidebar; previously there was no way back from the panel to Home Assistant. Uses HA's own `ha-menu-button` (hidden on desktop, also shown with “sidebar always hidden”).
- Receipt AI with Claude: DED now remembers the fallback to “JSON as text” permanently (`.storage/drive_energy_doc.ai_no_schema`), not only until the next restart; the first request after an HA restart no longer runs into the 400 error first.
- Receipt AI with Claude (official Anthropic integration): the Anthropic API rejected the structured request with “Schema is too complex” (too many optional fields), so no receipt was recognised. If an AI rejects the request, DED now asks once more without `structure`, requests the same fields as JSON and parses the answer itself; this stays in effect for that AI until the next restart. Gemini and OpenAI work as before.
- If the AI still rejects a request (e.g. due to the AI account or settings), DED now says so in the messenger and in the panel (“The selected AI rejected the request …”) instead of silently reporting “nothing readable”; the photo is not stored in that case.
- Home charging (quantity from your own wallbox): no more request for a receipt after the charge; instead a short “Home charge recorded” with a summary in the panel, without a push notification. The prompt at the start of charging to photograph the charging station is also skipped while your own wallbox is delivering.
- “Finish charge now” button (check mark) in the “Charging” row: finishes the running charge immediately, without driving away or unplugging; if the car keeps charging, a new charge starts (websocket `drive_energy_doc/finish_charge`).
- “Charging” row now looks like finished entries: without the “wallbox” label below the quantity, battery and wallbox kWh shown on two lines in the note.
- “Charging” row: provisional charging loss “≈ … %” already during the charge (wallbox energy up to the last charge level report compared with the estimate, from 3 kWh); the final value appears as before once the wallbox is idle and the charge level has stayed the same for 10 minutes.
- The “Charging” row shows the charge type AC/DC already during the charge: from the car's charge type entity (if configured), otherwise estimated from peak or wallbox power.
- The panel often got stuck at “No vehicle yet” (main cause, since the loader file in 0.1.83): HA sometimes created the panel element and set `hass` before the panel file was loaded; the value then shadowed the setter and the panel never loaded. It is now adopted when the panel is attached.
- Panel after an HA restart: if HA re-attaches the panel (detached and attached again), it reloads immediately when there are no vehicles; the per-minute timer also reloads as long as the list is empty or an error is shown.
- “Ø charging power” column also in the “Charging” row (wallbox energy divided by active charging time, otherwise estimate divided by duration); older electricity entries without a stored value show an approximation “≈ … kW” from quantity and charging duration (pauses included, not used in the “Loss by power” analysis).
- Charging curve: if the wallbox power sensor is briefly unavailable, there is a gap instead of a drop to 0 kW.
- Panel: during a running charge, the per-minute refresh could pick up an empty vehicle list during an HA restart; the panel then got stuck at “No vehicle yet”. Empty or incomplete lists are now reloaded normally (every 5 s), and after reconnecting to HA the panel reloads everything.

## 0.1.86 (2026-11-26)
- Panel: when opened right after an HA restart, it got stuck at “No vehicle yet” (no per-minute reload since 0.1.84). It now checks again every 5 seconds until the vehicles are available; the same after an error.

## 0.1.85 (2026-11-26)
- Hassfest: `recorder` in `after_dependencies` (wallbox history after restart), removed duplicate `brand/logo.png` (same as `icon.png`).

## 0.1.84 (2026-11-26)
- Review (HACS): photos are named and stored entirely in the executor (no more file access in the event loop, also not when rescanning); photo names from the panel are only accepted if the integration assigned them itself during the scan (no paths like ../configuration.yaml possible).
- Restart safety: a running charge or refuel (level, last increase) is now saved every minute and on shutdown; anything charged during the restart is caught up on start. The “Charging” row appears as soon as the wallbox delivers, even if the car has not yet reported an increase.
- Reconfiguring and restarting: when the vehicle is reloaded (e.g. after changing the language), the running charge is saved with its current state; the wallbox history and the start of wallbox delivery are also kept.
- Restart during a wallbox charge: the start of delivery and the meter reading before it are fetched from the history (recorder) on start, so the amount in the “Charging” row no longer starts at zero.
- List: “Solar share” and “Charging loss” columns (EVs and plug-in hybrids only), headers as icons, compact column widths (saved widths are reset once); home charges without “receipt missing”; in the edit dialog the note suggests battery kWh, wallbox kWh and charging loss.
- Totals: selector List / Week / Month / Year; table per period with entries, distance driven (difference of odometer readings), quantity, Ø consumption per 100 km (weighted by distance), Ø price, amount (including accessories), solar share (weighted by quantity) and charging loss, grand total at the bottom; respects the filter.
- Additional columns (EVs and plug-in hybrids, hidden by default): charging from / to (time), charge level from / to, charge type AC/DC, battery kWh, wallbox kWh, Ø charging power (energy divided by active charging time, pauses excluded) and peak power (car sensor, otherwise wallbox). Column dialog in two columns with icons and a “Default” button.
- Charging curve: during a charge, DED records wallbox power, power reported by the car and charge level once a minute (less often during pauses) and stores the curve as a separate file per entry when the charge finishes (`drive_energy_doc/<vehicle>/curves/`, a few KB). “Charging curve” button on the entry: two charts (power, charge level) with a shared time axis and tooltip. Survives restarts and reconfiguration.
- “Loss by power” analysis in the totals selector (EVs, plug-in hybrids): scatter chart of charging loss over Ø charging power (one charge = one dot, tooltip) and a table per power range (up to 2.3 / 3.7 / 7.4 / 11 / 22 kW and above).
- Column settings (selection, order, widths) are saved per vehicle.
- The panel only redraws when data has changed; no per-minute refresh without a running process.
- The panel file is loaded fresh every time it is opened (small loader file); changes are visible without a restart and without clearing the browser cache.
- Panel: the “Charging” row is updated on its own, the page no longer flickers; it also shows odometer, price, amount and charging loss.

## 0.1.83 (2026-11-25)
- Home wallbox: optional field “Solar share of the charge in %” (sensor, e.g. derived from grid import and wallbox power). DED averages the value over the charge and shows it in the “Solar share” column.
- Surplus charging with pauses: an EV charge no longer ends after the completion time, but only when the car drives away (position or odometer) or is unplugged; pauses of several hours (clouds) stay in the same entry. Without position, odometer and plug sensor, the completion time still applies; at the latest after 48 hours without an increase the charge is finished. The “Charging” row is updated every minute and shows “paused” during a pause.
- New optional field “Plug: car connected” in the home wallbox menu (binary or text sensor): the charge ends when unplugged.
- Wallbox quantity across long pauses: the meter reading at the start and at the last delivery are recorded during the charge (also surviving a restart).
- Home charging: entries whose quantity comes from the home wallbox are highlighted in yellow and can be selected with the new “Home charging” filter.
- Running charge: while a car is charging, a turquoise “Charging” row at the top of the list shows the start, level, quantity (wallbox kWh, otherwise estimate) and power; it disappears once the entry is finished.
- Home wallbox as a separate, optional and experimental “Home wallbox” submenu (at the very bottom of the menu) (EVs and plug-in hybrids only), separate from the car's sensors: meter reading (kWh), power (optional) and price €/kWh of the charge (number or entity, e.g. a blended price from grid, battery and PV; averaged over the charge). For a home charge, DED uses the energy actually delivered including charging losses (“wallbox”) and calculates the cost from it; the losses feed into the correction factor. The quantity is not used if it does not match the estimate (car charged elsewhere), two vehicles charge at the same wallbox at the same time, or the history is missing; the estimate is kept in that case.
- Estimate and receipt are both kept on the entry. From both, DED learns a correction factor (charging losses, capacity errors); from three entries with a receipt, charges and refuels without a receipt are corrected (“calculated (corrected)”), the factor is shown in the bar above the list and the deviation in the edit dialog.
- Charge type AC/DC as a guess with its source (sensor, receipt/charger display, peak power, average power), abbreviation in the list, editable by hand; new optional fields charging power, charge type sensor and maximum AC power in the sensors group. Correction factors are learned per charge type once there are three entries of that type.

## 0.1.82 (2026-11-24)
- Security (review note): the vehicle image URL (`entity_picture` of an image or camera entity) and the unit of an accessory entry are escaped before being inserted into the panel (no more HTML injection). Installation section: search in the marketplace/HACS first, the custom repository as a fallback.
- Coloured rows in the list: charging green, refuelling orange, everything else (accessories) blue; a button in the toolbar turns the colours on and off (remembered in the browser).
- List filter: selector next to the buttons with All, Refuelling, Charging, Refuelling & Charging, Accessories, Oil, AdBlue (diesel only), Washer fluid, Car wash and Other, each with the number of entries. Only groups that have entries are shown (Refuelling & Charging only if both exist). The printout uses the active filter (rows, receipts and totals; the header shows “Filter: …”).
- The notification timing (automatic, at the start, at the end, none) can be set per channel, including Telegram and WhatsApp. For example, the Companion app can notify at the start of refuelling and Telegram only at the end.
- The notification timing also offers “No notification” (suppresses the notifications for a detected refuel and a missing receipt in all channels).
- The notification for a detected refuel and a missing receipt can be turned on and off per channel (not only for the Companion app, also for Telegram and WhatsApp).
- Communication per channel as its own submenu (Companion app, Telegram, WhatsApp) directly in the vehicle's options menu, each with its own “Channel active” switch and its own test message. During setup the selected channels come one after another.
- More compact vehicle pages: vehicle data is in three groups (Vehicle, Sensors, Appearance and language), “Appearance” is collapsed for existing vehicles, labels are shorter. In communication, channels that are not set up are collapsed.
- Communication channels can be turned on and off per vehicle (“Channel active for this vehicle” switch in each channel group); credentials are kept, a disabled channel neither sends nor receives.
- Push link for capture: tapping the Companion app push notification for “Refuel detected” (and the reminder about the missing receipt) opens the panel with the right vehicle and directly the choice of camera or gallery. The browser only allows starting the camera after a tap, hence a large dialog instead of an automatic start. In the setup (Companion app group), the push notification for a detected refuel and a missing receipt, and the link in it, can be turned on and off per vehicle (default: on). Telegram and WhatsApp receive these notifications independently.
- Early push: the notification now arrives **as soon as refuelling or charging is running** (level rises noticeably), not only after it finishes. You are still standing at the pump and can photograph the display. The photo and a receipt from today are assigned to the running process when it finishes. The timing can be set per vehicle (setup, Companion app group): automatic (default: fuel at the start, electricity at the end of charging), always at the start or always at the end.
- New service `drive_energy_doc.simulate_refuel` for testing the notifications on the phone: sends the messages of a refuel or charge (start, finish or both with a pause) with sample values, without saving anything. Channels, push switches, timing and link apply as in normal operation; the messages are marked with 🧪. In addition, a **Simulate refuel** button per vehicle (for plug-in hybrids also **Simulate charge**) on the device page, Diagnostics section; one press starts the sequence without blocking.
- Photo in the “Manual entry”/“Edit” dialog: while reading, the same progress dialog as for a normal upload appears (vehicle image, licence plate, photo with magnifier, **Cancel**) instead of a simple spinner. The AI wait time is shorter: 75 s per attempt instead of 120 s, at most three attempts with 4 and 10 seconds pause (previously up to four attempts).
- Faster reading: the photo is sent to the AI at a maximum edge length of 1568 px (less data and fewer tokens). The AI response time is logged (Receipt AI: answer after … s) and shown in the dialog during a photo scan (“AI 12 s”). The country lookup for the currency waits at most 4 seconds.
- Several photos in the “Manual entry”/“Edit” dialog: all selected photos are read one after another (progress “1 / 3”) and the values are merged: the first photo and every receipt overwrite existing values, a later display or odometer photo only fills gaps. All photos are attached to the entry.
- Foreign currency conversion is rounded properly (half up): amount to two, price per litre/kWh to three decimal places, also with manual currency selection. Previously the dialog showed long values like 49.92879….
- Enter on a selected row opens the edit dialog (not while a dialog is open or a button, link or input field has focus).
- Licence plate rendering closer to the real plates: **Switzerland** with the flag on the left, the canton coat of arms on the right and the notation “SG·197 052”; **Great Britain** with the Union Jack and “GB” in the blue band and “AB12 EHJ” on a yellow background; **Belgium** with red lettering and a red border, coat of arms and sticker after the first digit (“1-ABC-003”); **Denmark** with a red border and a silver band; **Germany** with stickers after the district code; **Austria** with coat of arms; **Luxembourg** yellow with black lettering. **Italy** with the coat of arms between letters and digits and the second blue band on the right (“AA 111AA”). More countries: **France** with a second band on the right, **Croatia** (chequered coat of arms), **Slovakia**, **Slovenia** and **Liechtenstein** with the coat of arms in the middle (Liechtenstein without band), **Norway** and **Ukraine** with the flag in the band, **Serbia** with the tricolour, **Albania** with a red band, **Russia** with the region field and “RUS”. Typical notations for Sweden, Norway, Denmark, Finland, Hungary, Portugal, Czech Republic, Slovakia, Croatia, Bulgaria, Luxembourg, Estonia, Lithuania, Russia, France and Spain.
- Licence plates worldwide: 51 more countries outside Europe (Americas, Asia, Middle East, Africa, Oceania) with typical colours and features, for example Japan (green lettering), China (blue), Indonesia/Malaysia/Singapore (black), Brazil and Argentina (Mercosur band at the top), India and Israel (band on the left), Colombia, Hong Kong, Kenya and Sri Lanka (yellow). Scripts such as Kanji, Hangul or Thai cannot be rendered. The country list in the vehicle dialog now covers 99 countries.
- Printout: the header shows the Drive Energy Doc logo, the car image as in the panel header and, on the right, the rendered licence plate of the vehicle (with country band, coat of arms and stickers) instead of plain text.
- Order of channels: Companion app (recommended for getting started), Telegram, WhatsApp, in the README and in the setup.

## 0.1.81 (2026-11-24)
- Fuel grade per refuel entry: in the edit dialog, next to **Type**, the field **Fuel type** (petrol: Super E10, E5, 95, 98, LPG; diesel: Diesel, Diesel Premium). The AI reads the grade from the receipt or the pump, the list shows it below the quantity.
- Fuel type autogas (LPG) selectable; prices come from the receipt there (the price services do not know LPG). The edit dialog is more compact; the currency selector sits next to the price and only appears if the currency was not recognised.
- Currency not recognised, further steps: if the vehicle's position is missing (or the receipt is not from today), the capture location is taken from the photo metadata (EXIF GPS); messengers usually remove it, a photo sent as a file or uploaded in the panel keeps it. If that fails too, the note contains a warning (“Country could not be determined: values assumed to be in euros”). In the edit dialog, receipts with a conversion or warning get a **Receipt currency** field with **Convert**: amount and price are recalculated from the original values at the daily rate, the note is replaced.
- Foreign currency without a recognised currency: if the receipt does not name a currency, the country is determined from the vehicle's GPS position (reverse lookup via OpenStreetMap/Nominatim, only the position rounded to 0.1° is sent), the national currency is assumed and converted at the daily rate. The note then says “No currency recognised, national currency X assumed (country)”. Only for receipts from today; in the euro area or without a position, nothing changes. Conversion notes never appear twice in the note.
- Telegram albums: several photos in one message (pump, odometer, receipt) count as one process. The bot waits 3 seconds for the last photo, reads them one after another, does not ask in between and sends one combined reply including the plausibility check at the end.
- Display and receipt of the same process: an entry just created (last 6 hours) and a new photo with the same price per unit, one without a station (pump display) and one with a station (receipt), belong together, even if quantity and amount differ because of a blurry display reading: the receipt replaces the values, a display photo after the receipt is only attached as a photo. Two entries with the same odometer reading and the same energy type get a warning triangle (“duplicate”).
- Acknowledging warnings: clicking a warning triangle or question mark in the list shows the explanation with **Acknowledge**. After that, the warning is hidden as long as the message stays exactly the same; if a value changes, it reappears. All columns with the same message are acknowledged together.
- Odometer photo rejected: an entry whose date is only the upload time (created from a pump photo and odometer) no longer counts as a “later” entry when checking the order of odometer readings. If a reading from the AI is still discarded as implausible, the bot states the value and the reason (“does not match the order of entries”) instead of “nothing readable”, the panel shows it in the dialog, and the log contains a warning.
- List: two entries of the same energy type with the same quantity and the same amount (very likely the same receipt twice) both get a **warning triangle** in quantity, price and amount; the tooltip names the number of the other entry.
- Receipt after pump and odometer: if the same receipt with the same quantity and amount arrives for an entry just created (within 6 hours, e.g. from a pump photo and odometer), it is assigned to that entry: date, time, station and price from the receipt apply, no second entry is created. For older entries, the user is asked as before.
- Plug-in hybrid: the plausibility check takes the switch between petrol and electricity into account: no warning triangle for the consumption of individual entries, no consumption check of odometer readings on photos, instead the combined consumption from 300 km, only values that are too high (above 60 kWh/100 km) are reported.
- List: implausible values get a **warning triangle** (quantity × price does not match the amount, unusual price, quantity above tank/battery size, odometer below the previous reading or more than 5000 km above it, unusual consumption), missing data a **question mark** (quantity, amount, odometer; for accessories amount and odometer). The explanation is in the tooltip. Accessories get the last known odometer reading (grey, italic), an odometer photo right after replaces it; as with refuelling.
- Incorrectly read receipt values are repaired: if a pump display is missing the decimal point or exactly one value was misread (e.g. quantity 2.6 instead of 21.60), the app calculates it from the other two if there is exactly one usual explanation.
- AI: works with Claude (Anthropic) just like with Gemini. The overload message no longer names a provider, also recognises Claude (529) and “entity_not_found” shortly after HA start and retries several times. If the AI task selected in the global settings no longer exists, the integration falls back to another one with a log warning.
- Duplicate receipts: if the same receipt is sent again (same quantity and amount, with a date on the same day; without a date, as with a pump display, within 3 days), the app does not create a second entry but asks: “yes” assigns the photo to the existing entry, “no” discards it. Accessories are excluded.
- Odometer photo before the receipt: if the odometer reading is more than 50 km above that of the nearest entry in time (which already has its own reading), the app creates a new entry and then assigns the receipt to it, instead of attaching the odometer as an extra photo to the previous entry (photo-only mode).
- Panel live: if a photo arrives in the background (Telegram, WhatsApp), “Reading photo …” appears at the top, then the bot's reply as a message at the bottom, the list is updated immediately and jumps to the new row. Previously this took up to a minute.
- Telegram setup: note that the bot must be made **an administrator** in a group if photos do not arrive (README in English and German). The odometer test images in the `test_images_hybrid` folder are easier to read (large mileage display without ghost segments).
- Configuration: the battery fields (charge level in %, battery size in kWh) now only appear in a separate step when “Plug-in hybrid” is ticked; if the tick is removed, they disappear. Fixed: the scheduled photo rescan was started from the wrong thread.
- Test images for the plug-in hybrid in `tests/test_images_hybrid/`: 10 matching processes (fuel pump or charging station, receipt, odometer photo, skewed and partly blurred) plus 10 images from all over Europe in the local language and currency.
- New vehicle type **Plug-in hybrid** (tick box on the vehicle): fuel (l) and electricity (kWh) in one list, charging receipts are recognised by the AI, consumption separately per energy type (l/100 km and kWh/100 km), second sensor “Electricity consumption”, “Electricity” option in the edit dialog. Automatic charge detection via a second sensor (battery charge level in %, battery size in kWh) alongside refuel detection; regeneration is not counted as charging (movement over 200 m via GPS or 1 km via odometer), also for pure EVs.
- List: note and type (accessories) appear as a bubble with the full text when hovering with the mouse (tap on phones); the browser tooltip on the icon is gone.
- Photos: descriptive file names like `2026-10-15_1240_Oel_Cerpaci-stanice-Zlaty-Lan.jpg` (date, type, dealer) instead of random names, also in `originals/`. Existing photos are renamed once on first start and the entries updated.
- Photos: stronger compression (crop max. 1400 px / quality 80, original max. 1800 px / quality 82, progressive JPEG). Existing larger files are shrunk once if that saves at least 20 %.
- AI overloaded (Google 503): up to four attempts with a pause, then a clear warning instead of “nothing readable”; nothing is saved.
- Edit dialog: “Type” selector (fuel/electricity or accessories / consumables), can also be changed later (e.g. an oil receipt that was read as refuelling); for accessories, description and unit appear.
- Consumables: category selector with AdBlue, Oil, Washer fluid and Car wash (pre-fills description and unit) and “Other” for free entry. Consumables are not included in the consumption.
- Odometer: fixed ranking of sources. 1. the car's entity, 2. odometer photo, 3. reading on the receipt (often entered by hand, therefore never ahead of the others). A reading set by hand always wins. The sensor value only applies if the entry matches the time of creation (otherwise receipts uploaded later would get the wrong current reading).
- “Manual entry”: the camera icon reads a photo with the AI and fills the values found into the open dialog (date, quantity, price, amount, odometer, note). Only “Save” creates the entry with the photo. If the photo yields no data, a dialog asks whether to keep it for documentation anyway or discard it. The photo button in the edit dialog always asks for camera or gallery; the note icon in the list is gone (the note is in the dialog). A new manual entry starts with “Accessories / Other”.
- Unreadable photo (normal upload): prompt with “Documentation only” (entry without numbers, not counted in consumption) or “Delete”.
- Foreign currency: receipts in other currencies (CHF, PLN, CZK, GBP, SEK, DKK …) are converted to euros at the ECB daily rate of the receipt date (frankfurter.dev). Original amount, currency and rate are in the note. If no rate is available, the values stay unchanged and the note warns.
- Phone: the entry dialog opens without the keyboard, shows quantities and prices in two columns and adapts to the on-screen keyboard.
- Test images `tests/test_images_zubehoer/`: 13 dummy receipts for consumables from petrol stations and car parts dealers all over Europe.

## 0.1.80
- Panel: the list can be sorted by clicking any column header (first click ascending ▲, each further click toggles to descending ▼); empty values always stay at the bottom, the choice is remembered per browser, a double click on a column divider resets it. Default without a choice: date descending, the newest entry is at the top and has the highest number. As in Device and Entity Inventory.
- Documentation: chapter “Setting up AI for receipt recognition” (AI Task, Gemini, links to Home Assistant) and a sample printout (list and receipts, as image and PDF).

## 0.1.79
Patch release: documentation and packaging only, no functional change compared with 0.1.78.
- README: note about made-up dummy data, country overview of price portals, description of batch upload, “leave it out when in doubt” and the new dialogs, badges.
- Test images: detailed instructions (DE/EN) with capture time instead of file name and the self-test script `tests/test_images/vergleich.py`.

## 0.1.78
- Configuration dialog (vehicle): preview of the vehicle image (uploaded image or selected image entity) next to the licence plate, also right after selecting a file.
- When in doubt, an odometer reading read from a photo is left out without asking: if it does not match the entry, is below the previous reading or results in implausible consumption, the odometer photo stays on the entry as an extra photo and the odometer stays empty (receipt: the receipt is used, the reading is not). Only readings typed by hand are still confirmed.
- Batch upload: photos are processed chronologically by capture time (EXIF, otherwise the file's modification date), not by file name or selection order; cameras assign file names arbitrarily.
- More robust odometer recognition: the AI prompt requires an explicitly labelled line on receipts (receipt number, pump number and card number do not count). A reading is checked against the order of entries (not below the previous, not above the next, at most a 5000 km jump, at most six digits) and ignored otherwise. On start, impossible readings not set by hand from older versions are removed.
- New fuel price sources: **Spain** (MINETUR) and **Italy** (MIMIT Osservaprezzi), without a key, automatically by country. The national files are loaded at most every 30 minutes. Spain needs an older TLS setting for the connection (only for this request).
- Batch upload: plausibility check and odometer prompts only at the end (overview with warnings), cancel button in the progress dialog, photos are assigned by capture time (EXIF), the progress dialog is kept when reloading.
- A remembered unreadable photo no longer blocks every further upload.
- Photos from the panel are assigned by their capture time (EXIF), not by the upload time: an odometer photo uploaded later ends up at the right refuel. Telegram/WhatsApp remove EXIF, so the message time still applies there. The test images now carry the refuel time in EXIF.
- Unreadable photo: prompt for the odometer reading instead of silently attaching it to the last entry.
- Panel: large correction/manual entry dialog with all fields; odometer prompt with “New entry” as the default.
- Panel: result dialog with fixed answer buttons: only the text above scrolls, the buttons always stay reachable (also on phones); long prompts are below the image.
- Odometer photo with implausible consumption: the prompt also offers “New entry” (panel button or reply “new”) if the photo does not belong to any existing refuel.
- Panel: the progress dialog for several photos shows all photos as a strip (finished ones with a check mark, the current one highlighted), the counter “(2 / 3)” and a progress bar; preview and counter change with each photo.
- Fix: error when uploading several photos in quick succession (two simultaneous uploads overwrote each other's reply list, “NoneType is not iterable”); uploads now run one after another per vehicle. AI errors are logged with their type.
- Odometer photo: if the reading matches an entry without an odometer photo almost exactly (within 50 km), it goes there ahead of the time (even if another refuel is closer in time or the photos are uploaded later); this avoids a second entry for receipt + odometer in the same batch (e.g. uploaded later).
- Fix: an odometer photo was never evaluated because the AI result without quantity and amount was discarded; the reading now counts (in photo mode it immediately creates a new entry).
- Photo on which neither a receipt nor an odometer reading is readable (and no entry exists yet): instead of “No refuel found to assign”, the bot remembers the photo and asks for the odometer reading as text (with an input field in the panel); this creates the entry with the photo.
- Fix: prompts went in circles because old unanswered questions (overwrite, odometer, date) remained. A new photo now replaces open prompts, expired ones no longer count, and an answered question clears the others.
- An odometer reading from the receipt is no longer silently used if the consumption is implausible: the receipt is saved, the odometer reading only after confirmation (in the panel with “Accept” / “Cancel” buttons, via the bot with “yes” / “no”).
- Panel: prompts have ready-made answer buttons (Accept / Cancel for yes/no questions such as “receipt already recorded”, “New entry” or “Cancel” for date questions).

## 0.1.77
- Panel: columns can be shown and hidden via a column button (remembered per browser); the number column is narrow (46 px).
- Panel: upload several photos at once (file picker with multiple selection, processed one after another with progress “(1 / 3)”, bot prompts immediately, an overview at the end).
- Refuels are numbered consecutively (“No.” column in the panel, CSV and printout; oldest = 1).
- Duplicate receipt: if there is already an entry with a receipt for the day, the bot reports it (explicitly if quantity and total match) and asks whether to overwrite (yes/no).
- Photo mode: the most recently created, still incomplete entry (odometer photo without receipt or receipt without odometer) stays “open” for 6 hours; receipt and odometer photo belong together regardless of order and of the date on the receipt. If an odometer photo comes first, a new row is created immediately, and after 30 minutes the bot asks once for the missing receipt or pump photo.

## 0.1.76
New since 0.1.69:
- **36 languages** for panel and bot (all European languages and Russian), language of bot replies configurable per vehicle, commands understood in all languages. The sidebar is called “Tankbuch” in German, and accordingly otherwise (based on the system language).
- **Photo mode without a car connection** (fleet management): level, odometer and GPS sensors are optional; odometer photo and receipt photo via Telegram create the entries.
- **Odometer photo and reading:** assignment to the matching refuel, prompt on large deviations and a **plausibility check via consumption** (refuel quantity, distance driven, average) with a warning and a question whether to accept the reading anyway.
- **Receipt via AI:** the prompt is now in English (better for other AI providers) and also reads the station, address and time.
- **Panel:** card view on phones, more compact table (time below the date), note as an icon with its own dialog, photo selection for several photos, large photo button with a small “Camera / Photo from gallery” dialog, waiting dialog with vehicle image and a magnifier over the receipt, large result window after upload, vehicle selection by clicking the header (remembered per browser), default print in portrait.
- **Bugs fixed:** photo upload from the panel failed with error 500 (since 0.1.66); processing now continues even if the connection drops. A new test finds undefined names.
- **Marketplace/HACS:** categories in the manifest, Hassfest and HACS checks green, README in German and English with chapters on Telegram, WhatsApp and electric vehicles.
- Configure menu: vehicle data first, then communication, then refuel detection; licence plate and country in the configuration dialog.

## 0.1.73
- Panel: the photo selection appears when hovering over the image (without the counter icon).

## 0.1.72
- Vehicle: level, odometer and GPS sensors are optional (photo-only mode); receipts without a matching entry then automatically create a new one.

## 0.1.71
- Panel: selection by hover/click for several photos, visible divider lines on the column headers (to adjust the width).

## 0.1.70
- Panel (PC): more compact table, time below the date, address and GPS on one line.

## 0.1.69
- Panel: note as an icon, text on hover (tooltip) or click (popup).

## 0.1.68
- Panel (phone): even more compact cards, time below the date.

## 0.1.67
- Panel: compact card view of the list on narrow screens (phones).

## 0.1.66
- First public version: refuel/charging log for several vehicles, automatic detection, price sources, Telegram/WhatsApp receipts via AI, accessories, odometer photo, panel with CSV/PDF, licence plate rendering.
