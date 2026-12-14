# OctoPi / 3D-Drucker Setup-Notizen & Backup-Referenz

Stand: 24.11.2026 (vor Neuinstallation auf aktuellem OctoPi-Image mit Python 3)

---

## 1. Netzwerk & Hardware
* **Hostname:** `octopi`
* **Aktuelle IP (DHCP im Netz Gut Schoderleh):** `172.17.0.237` (WLAN-SSID: `Gut Schoderleh`)
* **Hardware:** Raspberry Pi 3 Model B Rev 1.2
* **Drucker:** Creality Ender 3 (mit BLTouch)
* **Steckdose:** Shelly Plug S Gen3 (`172.17.0.110`, HA-Entity `switch.shellyplugsg3_d885ac1fdc34`)
* **Backup-Archiv:** `/home/pi/backups/octopi_backup_2026-11-24.tar.gz` auf Klein-Schoderleh-Pi (`192.168.1.250`)
  *(Enthält `config.yaml`, `users.yaml`, `printerProfiles`, `scripts`, `slicingProfiles`, `data` sowie die 4 aktuellen `CE3_*`-G-Codes.)*

---

## 2. Home Assistant Anbindung
* **Integration:** OctoPrint (`entry_id: 01M48BE25SHPK4P70DWKT01BFN`)
* **Host / Port:** `172.17.0.237:80` (SSL: `false`)
* **Benutzer:** `Karli2727`
* **Application / API Key (HA):** `B06D524CF0884E71BBAC31E55D8A7ACD`
* **Global API Key (alt):** `652492BE26C945968902463C74FA086C`
* **Automation:** `Octoprint Turn OFF` ([automations.yaml](file:///C:/Repos/homeassistant/config/automations.yaml#L258-L280)) schaltet `switch.shellyplugsg3_d885ac1fdc34` 10 Minuten nach Druckende (`Printing -> Operational`) ab.

---

## 3. Druckerprofil (`Ender3`) & Serial
* **Serial Port:** `/dev/ttyACM0`
* **Baudrate:** `115200` (`autoconnect: true`)
* **Bauraum:** `220.0 × 220.0 × 250.0 mm` (Rechteckig, Origin: `lowerleft`)
* **Extruder:** 1 Düse, `0.4 mm`, Heated Bed: `true`, Heated Chamber: `false`
* **Achsen-Geschwindigkeiten:** X `6000`, Y `6000`, Z `200`, E `300`
* **Temperatur-Profile:**
  * `PLA`: Extruder `220 °C`, Bed `60 °C`
  * `ABS`: Extruder `210 °C`, Bed `100 °C`

---

## 4. BLTouch & Bed Level Visualizer
* **BLTouch / BedLevelVisualizer G-Code:**
  ```gcode
  G28 ;Homing
  @BEDLEVELVISUALIZER	; instruct plugin to start recording responses from printer.
  G29 T			; report the bed leveling mesh points.
  M500
  ```
* **Mesh-Raster:** `4×4` (`X: 0, 73, 147, 220`, `Y: 0, 73, 147, 220`, `Z-Height: 250`)

---

## 5. Installierte Plugins (wichtige Auswahl)
* **BLTouch** (`0.3.4` -> neu auf aktuellem Stand installieren)
* **Bed Level Visualizer** (`1.1.2`)
* **DisplayLayerProgress** (`1.28.0`) – Custom NavBar-Format in `config.yaml` unter `plugins.DisplayLayerProgress.navBarMessagePattern`
* **Octolapse** (`0.4.1`)
* **Dashboard** (`plugin_dashboard`)
* **PrintJobHistory** (`plugin_PrintJobHistory`)
* **Preheat** (`0.8.0`)
* **UltimakerFormatPackage** (`1.0.2` – Cura-Thumbnails)
* **M150Control** (`0.2.0`) – Presets: Aus, White (`#ffffff`, White `88`), Grün (`#00ff00`), Rot (`#ff0000`), Blau (`#0000ff`)
* **Enclosure** (`4.13.2`) – Output `Light` (`gcode_output`: `M117 ON`, `show_on_navbar: true`)
* **MQTT** (`0.8.16`) – Broker: `192.168.1.250`
* **MQTT Publish** – `enableM117: true`, `topicM117: cmnd/Schalter_3D_Drucker_Licht_extern/POWER`
* **TabOrder** (`1.0.0`) – Ausgeblendete Tabs: `plugin_enclosure`, `timelapse`, `plugin_tasmota`, `plugin_arc_welder`
* *(Hinweis: `Tasmota`-Plugin wird nach Wechsel auf Shelly Plug nicht mehr benötigt.)*

---

## 6. Webcam
* **Snapshot URL:** `http://127.0.0.1:8080/?action=snapshot`
* **Stream URL:** `/webcam/?action=stream`
* **FFmpeg:** `/usr/bin/ffmpeg`

---

## 7. Checkliste nach Neu-Flash (Raspberry Pi Imager -> OctoPi)
1. Im **Raspberry Pi Imager** vor dem Schreiben einstellen:
   * Hostname: `octopi`
   * WLAN: `Gut Schoderleh` + Passwort
   * SSH aktivieren (User `pi`)
   * *(Optional)* IP `172.17.0.237` in der Fritz!Box/DHCP reservieren oder später in Home Assistant die neue IP der OctoPrint-Integration aktualisieren.
2. Ersten Setup-Wizard in OctoPrint durchlaufen, Benutzer `Karli2727` anlegen und den **Application Key** `B06D524CF0884E71BBAC31E55D8A7ACD` (oder neuen Key in Home Assistant eintragen) hinterlegen.
3. Druckerprofil (`Ender3`, `220×220×250`, `/dev/ttyACM0`, `115200`) anlegen.
4. Gewünschte Plugins über den Plugin Manager installieren (`BLTouch`, `Bed Level Visualizer`, `DisplayLayerProgress`, `Octolapse`, `Dashboard`, `Preheat`, `UltimakerFormatPackage`, `MQTT`).
5. **Vor dem ersten Druck:** BLTouch-Stecker und Probe-Pin vor Ort prüfen und einmal `G28` testen.
