# Wasser- & Niederschlagsbilanz Schoderleh (2021–2026)

Stand: `14.12.2026`  
Standort-Referenz: Gut & Klein Schoderleh (`48.124507° N, 15.925262° E`, `408 m`)

---

## 1. Systemüberblick & Kalibrierung

### Zisternen-Sensorik (Lückenlose 5-Jahres-Historie ab 12/2021)
* **Entität in Home Assistant:** `sensor.pegelstand_zisterne_api` (`statistics_meta.id = 268`, über `CCU-Gut` / `homematicip_local`)
* **Backup-REST-Sensor (XML-API):** `sensor.pegelstand_zisterne_api_2` (parallel aktiv in `configuration.yaml`)
* **Historische Datenquelle (Import in `home-assistant_v2.db`):**
  * CCU3 Diagramm `14` (*Trinkwasser Pegel*): `1.366` bereinigte Messpunkte vom **`11.12.2021`** bis **`25.11.2025`**
  * Alter Füllstandssensor: `QEQ1647200` (`11.12.2021 – 22.02.2025`, `1.130` Punkte)
  * Aktueller Füllstandssensor: `TEQ0415957` (`26.02.2025 – laufend`, lückenlos in HA weitergeführt auf **über 10.349 Stundenzeilen**)
* **Kalibriertes Zisternen-Nutzvolumen:**
  * Aus `n = 200` reinen Entnahmestunden ohne Pumpenlauf (`Brunnen 1 + 2 = 0 L`, `Durchfluss Gesamt ≥ 40 L`, `Pegel > 15 %`, `ΔPegel ≤ -1,0 %`) ergibt sich ein Median von **`51,2 L pro Prozentpunkt`** (IQR `36,4 – 69,9 L/%`).
  * Das entspricht einem nutzbaren Gesamtspeicher von **`~5.120 L` (`~5,1 m³`)** bei `0–100 %`.

### Niederschlags-Referenzen
1. **GeoSphere Austria (offizieller 1-km-Rasterdatensatz für Schoderleh):**
   * `spartacus-v2-1d-1km` (Parameter `RR` in `kg/m² = mm`): lückenlos täglich ab **`01.01.2021` bis Vortag**.
   * `inca-v1-1h-1km` (Parameter `RR`): stündliche Analyse zur Echtzeit-Ergänzung bis zur aktuellen Stunde.
2. **Lokale Homematic-Wetterstation (`HmIP-SWO-PL` `00181D89B9E6DB` auf `CCU-Gut`):**
   * Historie `10/2025 – 05.11.2026` aus HA-LTS (`sensor.wettersensor_today_rain`, `8.631` Zeilen).
   * Live ab `14.12.2026` über native `CCU-Gut`-Entität `sensor.wetter_neu_hmip_swo_pl_00181d89b9e6db_regenmenge` (`total_increasing`, Baseline `795,0 mm`).
   * *Hinweis zu CCU3 Diagramm `7` („Regenmengen“):* In Diagramm `7` auf der CCU3 ist irrtümlich Datenpunkt `:1_11` (`RAINING`-Status `0/1`, Monatsmittel `0,000–0,003`) statt `RAIN_COUNTER` (`mm`) konfiguriert und die Altjahre `2021–2023` enthalten Float-Overflow-Artefakte (`> 1e15`). Die Auswertung nutzt daher GeoSphere `1 km` + die validen HA-Regen-Sensoren.

---

## 2. Gemessene Monats-Wasserbilanz (12/2025 – 12/2026)

Die Wasserzähler (`Durchfluss Gesamt`, `Menschen`, `Pferde`, `Gut Schoderleh`, `Stall`, `Klein Schoderleh`, `Brunnen 1 & 2`) wurden schrittweise zwischen **`30.11.2025`** und **`13.12.2025`** produktiv genommen. Ab `12/2025` liegen verlustfreie Langzeit-Summen über die `*_jahresverbrauch`-Sensoren vor:

| Monat | GeoSphere (mm) | HmIP (mm) | Verbrauch Ges. (m³) | Brunnen 1 (m³) | Brunnen 2 (m³) | Brunnen Ges. (m³) | Quell-/Eigenzulauf* | Menschen / Pferde (m³) | Gut / Stall / Klein (m³) | Ø / Min Pegel |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Dez 2025** *(ab 13.12.)* | 22,5 | 0 | 17,51 | 3,49 | 3,14 | 6,63 | ~9,9 m³ | 8,16 / 9,84 | 3,76 / 1,46 / 3,17 | 66,7 % / 6 % |
| **Jän 2026** | 31,8 | 2 | 31,01 | 11,19 | 7,79 | 18,98 | ~13,0 m³ | 14,51 / 17,24 | 4,73 / 5,32 / 4,79 | 52,5 % / 5 % |
| **Feb 2026** | 62,5 | 74 | 28,59 | 14,17 | 12,37 | 26,54 | ~5,3 m³ | 15,65 / 14,41 | 6,04 / 5,07 / 4,91 | 53,0 % / 14 % |
| **Mär 2026** | 34,2 | 37 | 32,18 | 10,71 | 5,68 | 16,40 | ~13,6 m³ | 15,59 / 18,61 | 6,47 / 4,40 / 5,08 | 63,7 % / 33 % |
| **Apr 2026** | 12,6 | 4 | 35,38 | 15,30 | 7,45 | 22,75 | ~13,0 m³ | 17,03 / 19,61 | 6,83 / 5,29 / 5,95 | 64,6 % / 20 % |
| **Mai 2026** | 67,5 | 46 | 39,36 | 0,07 | 7,26 | 7,33 | **~32,1 m³** | 22,38 / 17,84 | 6,18 / 11,71 / 5,20 | 60,4 % / 36 % |
| **Jun 2026** | 77,2 | 79 | 34,67 | 9,43 | 14,27 | 23,69 | ~11,0 m³ | 19,04 / 17,30 | 5,82 / 9,30 / 4,56 | 63,0 % / 46 % |
| **Jul 2026** | 48,3 | 16 | 22,68 | 9,99 | 9,76 | 19,75 | ~3,0 m³ | 8,70 / 15,51 | 2,79 / 3,28 / 3,25 | 60,5 % / 14 % |
| **Aug 2026** | 47,5 | 20 | 31,18 | 15,74 | 15,76 | **31,50** | **~0,0 m³** | 10,29 / 22,00 | 3,05 / 4,10 / 4,49 | 59,4 % / 47 % |
| **Sep 2026** | 76,0 | 61 | 28,73 | 10,49 | 12,43 | 22,93 | ~5,6 m³ | 10,73 / 18,97 | 4,32 / 3,24 / 3,88 | 63,9 % / 11 % |
| **Okt 2026** | 29,4 | 8 | 30,43 | 10,56 | 13,99 | 24,56 | ~5,6 m³ | 15,68 / 15,38 | 4,95 / 5,99 / 5,43 | 63,1 % / 53 % |
| **Nov 2026** | 54,3 | 4* | 26,96 | 9,26 | 14,32 | 23,58 | ~3,6 m³ | 23,07 / 12,83 | 11,48 / 11,35 / 4,39 | 62,9 % / 46 % |
| **Dez 2026** *(1.–14.12.)* | 26,8 | 0,0* | 24,41** | 3,58 | 6,19 | 9,78 | ~14,8 m³ | 27,90 / 9,75 | 19,14 / 13,23 / 2,45 | 62,7 % / 54 % |
| **Summe 2026 (bis 14.12.)** | **568,3** | — | **~365,7** | **124,1** | **127,3** | **251,4** | **~120,6 m³** | — | — | **60,7 % / 5 %** |

*\* Quell-/Eigenzulauf (Massenbilanz): `max(0, Verbrauch − (Brunnen 1 + Brunnen 2) + ΔPegel × 0,0512 m³)`. Während im feuchten Frühling (Mai 2026) nur `19 %` des Verbrauchs (`7,3 m³` von `39,4 m³`) aus den beiden Brunnen kamen und der Rest durch natürlichen Quell-/Eigenzulauf gedeckt wurde, mussten die Brunnen im trockenen **August 2026** `100 %` (`31,5 m³`) fördern.*  
*\*\* Hinweis Dez 2026: Vom `01.–10.12.` lag der gemessene Gesamtverbrauch bei `873 L/Tag` (`599–1.305 L/Tag`); am `12.–13.12.` registrierten die Teilzähler `Gut Schoderleh` & `Stall` außergewöhnlich hohe Tagesmengen (`2.918 L` bzw. `9.368 L`, z. B. während Netzwerk-/Tasmota-Arbeiten oder starker Entnahme), während `Klein Schoderleh` bei normalen `2,45 m³` (14 Tage) blieb.*

---

## 3. Forensik der Tränker-Leck-Krise (09/2025 – 12/2025)

Zwischen Juli/August und Mitte Dezember 2025 führte ein unbemerktes, schleichendes **Leck an einem Tränker** dazu, dass die Zisterne ab Anfang September regelmäßig leerlief und wöchentlich durch die Feuerwehr befüllt werden musste:

* **Verlauf im Zisternenpegel (`sensor.pegelstand_zisterne_api`):**
  * **Bis August 2025:** Völlig unauffällig (`0` Tage `< 50 %`, `Ø 69–74 %`).
  * **Ab `05.09.2025` bis `13.12.2025`:** Massiver Pegelabfall mit insgesamt **`30` Tagen unter `30 %`** (`Min = 6 %`, davon `15` Tage sogar unter `20 %`).
  * **Erkannte Feuerwehr-Lieferungen (`~15` markante Sprünge um `+45 %` bis `+92 %`):**  
    `07.09.` (`21→100%`), `12.09.` (`11→93%`), `18.09.` (`6→83%`), `24./26.09.` (`6→85%`), `02.10.` (`6→98%`), `05.10.` (`6→76%`), `10.10.` (`20→97%`), `18.10.` (`12→83%`), `25.10.` (`10→83%`), `31.10.` (`12→92%`), `08.11.` (`13→78%`), `14.11.` (`27→82%`), `22.11.` (`9→76%`), `27.11.` (`12→72%`), `01.12.` (`11→96%`), `11./13.12.2025` (`6→100%`).
  * **Geschätzte Fremdwassermenge:** **`~54–59 m³`** (`~3,4–4,5 m³` pro Anfahrt) über ca. `100` Tage.
  * **Berechnete Leckrate:** **`~550–800 L/Tag` bzw. `23–33 L/h` Dauerverlust** zusätzlich zum normalen Hofverbrauch.
* **Lösung & neuer Dauer-Schutz (`Tränker- & Leck-Wächter`):**
  * Mit Inbetriebnahme der Durchflusszähler (`13.12.2025`) wurde das Leck behoben.
  * Das Skript [`water_monthly_report.py`](file:///C:/Repos/infra/homeassistant/scripts/water_monthly_report.py) überwacht nun automatisch alle 15 Minuten das **nächtliche Stundenminimum zwischen `00:00` und `04:59 Uhr`** der letzten 48 Stunden für `Gesamt` und `Pferde`:
    * `🟢 Unauffällig`: Nacht-Min Pferde `≤ 10 L/h` & Gesamt `≤ 15 L/h` (aktueller Stand `14.12.2026`: `0 L/h` Pferde, `2 L/h` Gesamt)
    * `🟡 Erhöhte Nachtlast`: `> 10 L/h` Pferde bzw. `> 15 L/h` Gesamt
    * `🔴 Leck-Verdacht`: `> 25 L/h` Pferde bzw. `> 35 L/h` Gesamt

---

## 4. 5-Jahres-Vergleich (2022–2026) & Rückrechnungs-Methodik

| Jahr | Regen GeoSphere (mm) | Ø Pegel Zisterne | Min Pegel | Tage `< 50 %` | Tage `< 30 %` | Einordnung |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **2022** | 707 mm | 66,0 % | 44 % | 69 d | 0 d | Trockenjahr, Pumpen-Steuerung stabil |
| **2023** | 965 mm | 65,4 % | 43 % | 90 d | 0 d | Nassjahr, starke Eigenquelle |
| **2024** | 1.116 mm | 66,0 % | 11 % | 94 d | 2 d | Hochwasser Sep (`355 mm`), kurzer Dip 21./22.07. |
| **2025** | 772 mm | 61,1 % | 6 % | 145 d | **30 d** | ⚠️ **Tränker-Leck 09–12/2025 (~15× Feuerwehr)** |
| **2026** *(bis 14.12.)* | 568 mm | 60,7 % | 5 % | 70 d | 21 d | Trockenjahr (`~366 m³` Verbr., `251 m³` Brunnen, `~121 m³` Quelle) |

### Warum für 2021–2025 bewusst *keine* geschätzten Literzahlen im Dashboard stehen
1. **Streuungsfehler (`LOOCV MAPE = 26,3 %`):** Tagespegelhübe korrelieren im Referenzjahr `2026` nur grob mit dem realen Verbrauch (`k ≈ 96,1 L/%`).
2. **Umstellung der Pumpen-Hysterese:** Bis `2025` schwankte der Schwimmerschalter/Pegel um **`~5.830–6.450 %` pro Jahr**, seit `2026` (feinere Pumpenautomatik) nur noch um **`~3.390 %/Jahr`**. Eine lineare Übertragung des `2026`-Faktors auf `2022–2025` würde den historischen Verbrauch fälschlich auf `560–620 m³/Jahr` aufblähen.
3. **Stark variabler Quellzulauf:** Da je nach Monat `0 %` bis `81 %` des Wassers ohne Pumpenlauf direkt aus der Quelle zufließen, sind **exakte 5-Jahres-Pegelwerte + exakter GeoSphere-Niederschlag** die ehrlichste und präziseste Vergleichsbasis.

---

## 5. Technische Umsetzung im Home Assistant

* **Skript auf `Klein-Pi`:** `/home/pi/scripts/water_monthly_report.py` (Repo: [water_monthly_report.py](file:///C:/Repos/infra/homeassistant/scripts/water_monthly_report.py))
* **Cache:** `/home/pi/homeassistant/water_precip_cache.json` (GeoSphere `SPARTACUS` + `INCA`, Aktualisierung alle 3–6 h, lokaler `HmIP-SWO-PL`-Zählerstand).
* **Cronjob (`Klein-Pi`):** `*/15 * * * * /usr/bin/python3 /home/pi/scripts/water_monthly_report.py >/dev/null 2>&1`
* **HA-Entität:** `sensor.wasser_monatsanalyse` (`~4 KB` Attribute: `md_summary`, `md_month_5yr`, `md_12m_table`, `md_5yr_annual`).
* **Lovelace-Dashboard:** `/home/pi/homeassistant/.storage/lovelace.wasser` (Backup: `lovelace.wasser.bak_monatsanalyse`), `View 0` (`path: wasser`, `max_columns: 2`), volle Breite ganz unten als **Section 3 (`column_span: 2`)** mit 3 dynamischen Markdown-Karten und 2 Langzeit-Statistikdiagrammen (`5-Jahres-Pegel` + `Monatsmengen m³`).
