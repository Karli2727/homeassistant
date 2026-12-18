# Home Assistant & Pi-Nexus Projekt-Status (Gut & Klein Schoderleh)

Stand: 18.12.2026

---

## 1. Systemübersicht & Netzwerk
Ausführliche technische Details zu allen Knoten, Subnetzen und Diensten siehe [docs/NETWORK_INFRASTRUCTURE.md](file:///C:/Repos/infra/homeassistant/docs/NETWORK_INFRASTRUCTURE.md).

* **Klein-Schoderleh-Pi (`192.168.1.250` / `100.95.176.71`):**
  * OS: Raspberry Pi OS (User `pi`, SSH-Key `id_ed25519` / PW `raspberry`)
  * Home Assistant: Docker Container `homeassistant`, Config in `/home/pi/homeassistant`
  * Pi-Nexus MCP-Server: `/home/pi/mcp-server/server.py` (Port 8080 / via Cloudflare `https://mcp.karl-mai.at/mcp`)
  * Monitoring & Dashboard: `health_check.py` (10-Min.-Check auf `sensor.nexus_system_health` + 06:00-Uhr-Push ans S26 Ultra) & Lovelace `/nexus` (`lovelace.nexus`, S26-Ultra-optimiert ohne Badge-Overflow)
  * Cloudflare Tunnel: `home.karl-mai.at` (Home Assistant Web-UI per SSL)
  * Fronius Wechselrichter: Live-Abfrage von `172.17.0.146` (Klein Schoderleh) und `172.17.0.147` (Reithalle)
* **Attersee-Pi (`172.17.0.250` / `100.71.126.43`):**
  * OS: Raspberry Pi OS (User `pi`, SSH-Key `id_ed25519`)
  * Home Assistant: Docker Container in `/home/pi/home-assistant`
  * Cloudflare Tunnel: `https://attersee.familie-mai.at` (systemd `cloudflared.service`)
  * Automatisches Backup: Täglich 03:30 Uhr via `/home/pi/scripts/backup_ha.sh` mit Offsite-Sync per Tailscale nach Altlengbach (`/home/pi/backups/attersee/`)
  * Bare-Metal Klon: Täglich `@daily` via `rpi-clone` auf externe 64 GB MicroSD (`/dev/sda`)
  * Pi-Nexus Monitoring: Voll integriert in `health_check.py` & `server.py` (Tailscale, Cloudflare Web-Status & Backup-Gültigkeit)
* **Gut-Schoderleh-Pi (`172.17.0.154`):**
  * Pi 4 (4 GB, `DC-A6-32-AB-64-75`, `wlan0` disabled) aktiv im Technikraum; alter Pi 3 abgelöst
  * Dienste: Docker `omada-controller` (v5.15, `healthy`), `mosquitto`, Watchdog-Cron (`pharos_watchdog.py`)
* **Omada & Watchdog-Umbau (Gut & Klein Schoderleh):**
  * **Omada Controller oben (`192.168.1.250:8043`, v5.15):** Produktiv mit **ER605 #1 (`192.168.1.1`, `E0-D3-62-8C-4E-6F`, FW `2.3.2`)** (`Default` `192.168.1.1/24`, DHCP-Pool **`.211–.249`**, IPv6 aus), **74** strikt geclusterte DHCP-Reservierungen aus [klein_schoderleh_192.csv](file:///C:/Repos/infra/homeassistant/docs/network/klein_schoderleh_192.csv) eingespielt (`.210` Synology NAS als Fixpunkt vor DHCP-Pool, `.250` Pi-Zentrale mit deaktiviertem `wlan0`); WAN-MAC `E0-D3-62-8C-4E-70` unten auf `172.17.0.102` reserviert *(vorläufige Lease `.175` zusätzlich in `Klein-Schoderleh-WAN` ACL freigegeben)*
  * **Omada Controller unten (`172.17.0.154:8043`, v5.15):** Produktiv mit **ER605 #2 (`172.17.0.1`, `E0-D3-62-8C-21-6F`, FW `2.3.2`)** (`Default` `172.17.0.0/24` + `VLAN50-Intern` `192.168.50.0/24`), 82 DHCP-Reservierungen eingespielt
  * **Outdoor-EAPs adoptiert:** `.143` (`EAP110`, FW `5.1.2`, Kanal `11`), `.145` (`EAP110`, FW `5.1.2`, Kanal `1`), `.188` (`EAP225`, FW `5.1.11`, 2,4 GHz Kanal `6` / 5 GHz Kanal `40`)
  * **VLAN 50 (`192.168.50.0/24`, SSID `GS-Intern`, sichtbar):** Gateway-ACL `PERMIT` ab `172.17.0.102/32` (oben) → VLAN 50, `DROP` ab `Default` (`172.17.0.0/24`) → VLAN 50; umgezogen: `workhorse` (`192.168.50.77`, `VLAN_ID=50` über `Ethernet 2`), `pc-karl` (`192.168.50.71`), `Shelly-3D-Drucker` (`192.168.50.110`), `OctoPi` (`192.168.50.237`); `Karl-S6-Buero` (`192.168.50.233`) & `Ventilator HS100` (`192.168.50.167`) vorreserviert
  * **Watchdog-Shellys unten & oben:** Unten `172.17.0.99` (Pharos `.140`), `172.17.0.37` (Router `.1`), `172.17.0.144` (Starlink), `172.17.0.173` (`Shelly-Pi-Unten`); oben `192.168.1.80` (`Shelly-Router-Oben`), `192.168.1.81` (`Shelly-Pharos-Oben`), `192.168.1.82` (`Shelly-Pi-Oben`), `192.168.1.84` (`Schalter-Deco-Haupt`, Woox R4026 Tasmota mit `PowerOnState 1` als Übergang vor `Deco-PL-Haupt`) – alle in HA aktiv, `initial_state: on`, LEDs aus (beide Pi-Shellys ohne Auto-Off-Skript); `Schalter_Sternenhimmel` & `Schalter_Heizstrahler` per `SetOption57 1; Sleep 10` stabilisiert
  * MQTT-Bridge (`cloudmqtt.conf`) auf strikte Hof-Whitelist umgestellt
  * Watchdog-/Omada-Skripte unter [scripts/watchdogs/](file:///C:/Repos/infra/homeassistant/scripts/watchdogs/) und [scripts/omada/](file:///C:/Repos/infra/homeassistant/scripts/omada/)
* **Synology NAS (`192.168.1.210`):**
  * 4 TB Speicherpool mit Freigaben `home`, `Onedrive`, `video`, `homes`, `PlexMediaServer`, `photo`, `music`, `NetBackup`
* **Laufwerks-Zuordnung (Windows Host):**
  * `H:` = `Klein-Schoderleh-Pi` (`192.168.1.250`, Rclone SFTP via SSH-Key)
  * `I:` = `Gut-Schoderleh-Pi` (`172.17.0.154`, Rclone SFTP via SSH-Key)
  * `L:` = `LetterboxStudio` (Rclone SFTP)
  * `O:` = `\\192.168.1.210\Onedrive` (Synology Onedrive-Archiv)
  * `R:` = `Retro-Fotobox` (Rclone SFTP)
  * `V:` = `\\192.168.1.210\video` (Synology Video- & Mediathek)
  * `Y:` = `\\192.168.1.210\home` (Synology Admin-Home)
  * `Z:` = `Fritz!NAS` (`192.168.1.1`) – komplett aus Windows & Reconnect-Skripten entfernt
  * Autostart & Reconnect: `shell:startup\Rclone_Drives.lnk` + Aufgabenplanung **`DriveReconnect`** (alle 5 Min. + Logon → `C:\Repos\infra\pc-cleanup\scripts\nas_reconnect.vbs` → `O:/V:/Y:` & `mount_drives.ps1` für `R:/L:/H:/I:` per `Win32_Process.Create`; alter `NAS-Reconnect`-Task auf Alt-Pfad `cleanup PC` deaktiviert)

---

## 2. Aktueller Status Home Assistant
* **Integrationen:** Alle Config-Entries & `2.380+` Entities aktiv:
  * **`Homematic(IP) Local` (`CCU-Gut`):** über `ER605 #1` NAT-Port-Forwarding `:40000` (`521` Entitäten; XML-API REST-Sensoren bleiben als `_2`-Backup erhalten).
  * **Neu integriert (`14.12.2026`):** **`Synology DSM` (`192.168.1.210`, DS216se, `39` Entitäten)**, **`Starlink` (`192.168.100.1:9200`, `29` Entitäten)**, **`TP-Link Omada` (`Omada-Klein-Schoderleh` `192.168.1.250:8043`, `13` Entitäten)** sowie **`Daikin`**-Titel oben auf `192.168.1.105` / `192.168.1.106` nachgezogen. *(Offen bei Bedarf: `Omada-Unten` `172.17.0.154:8043`, falls Web-UI-Login abweichend vom Device-Passwort gewünscht; `Reolink`-Kameras später optional).*
  * **Badezimmer → Heizstrahler Long-Press & Fail-Safe:** läuft autark direkt als Tasmota `Rule1` auf `Licht-Badezimmer` (`192.168.1.175`, `on switch1#state=3 do publish cmnd/Schalter_Heizstrahler/POWER 2 endon`, `SwitchMode1 6`, `SetOption32 4`). Auf `Schalter_Heizstrahler` (`192.168.1.134`) greift hart im Tasmota **`PulseTime1 1000`** (`15 Min.` Auto-OFF auch ohne HA/WLAN) und **`PowerOnState 0`** (Aus nach Stromausfall), zusätzlich zur HA-Schutzautomation (`1729162630408`).
  * **Smart Aroma Diffuser (`bf0654ae6b2841b92e6nzb`, Model `DT-1522-X`, `192.168.1.98` via `LocalTuya`):** Vollständig auf alle 10 Tuya-DPs erweitert (`binary_sensor.smart_aroma_diffuser_wassermangel` DP `12`, `light.smart_aroma_diffuser_led` DP `11/108/109/111`, `select` für Nebelstärke DP `103`, Timer DP `13`, LED-Modus DP `110` & Restzeit `sensor.smart_aroma_diffuser_restzeit` DP `14`); Trockenlauf-Schutz (`aroma_diffuser_trockenlauf_schutz` + Guard in `aroma_an_7_uhr`) + **Nexus-Push-Überwachung** in `health_check.py` aktiv (`aroma_water_low`).
* **`health_check.py` Fix:** `.129` `Funk-Repeater Brunnen` (`CCU2GW0001`) prüft jetzt primär den CCU3-`CONNECTED`-Status statt roher Pharos-TCP-Probes → `hm_lgw_brunnen_status = ONLINE`.
* **Wasser-Monatsanalyse & 5-Jahres-Historie (`14.12.2026`):**
  * `1.366` historische CCU3-Pegelpunkte (`11.12.2021–25.11.2025`, `QEQ1647200` + `TEQ0415957`) nahtlos in `sensor.pegelstand_zisterne_api` (`home-assistant_v2.db`, `10.349+` LTS-Zeilen) importiert.
  * `/home/pi/scripts/water_monthly_report.py` (15-Min.-Cron) kombiniert SQLite-LTS + GeoSphere Austria (`SPARTACUS 1 km` + `INCA 1 h`, `2021–2026`) + lokale `HmIP-SWO-PL` Wetterstation (`sensor.wasser_monatsanalyse`, inkl. nächtlichem Tränker-Leck-Wächter) und speist eine neue Vollbreite-Sektion ganz unten im `Wasser`-Dashboard (`lovelace.wasser`). Siehe [docs/WASSER_BILANZ_2021_2026.md](file:///C:/Repos/infra/homeassistant/docs/WASSER_BILANZ_2021_2026.md).
* **Backups:** Tägliche Backups in `/home/pi/homeassistant/backups/`.
* **Lokale Sicherungen:** In `/home/pi/homeassistant/` liegen `.bak_pumpfix`-Kopien von `automations.yaml`, `configuration.yaml` und `.storage/`.
* **Onleihe 3.0 Watcher (`noe-book.onleihe.com`):**
  * **Pi-Deployment (`/home/pi/onleihe-watcher/`):** `onleihe_watcher.py` (reine Python-3-Standardbibliothek, anonymer Guest-Token über Onleihe 3.0 API), `seen_books.json` (12 initialisierte Titel), `watcher.log`.
  * **Cronjob (aktiv, stündlich Minute 5):** `5 * * * * /usr/bin/python3 /home/pi/onleihe-watcher/onleihe_watcher.py --webhook-url http://127.0.0.1:8123/api/webhook/onleihe_neue_buecher >> /home/pi/onleihe-watcher/watcher.log 2>&1` (Läufe bis `14.12.2026 11:05` fehlerfrei protokolliert).
  * **Onleihe 2.0 Wien Watcher (`onleihe.com/wien/`):** `onleihe_wien_watcher.py` + `watchlist_wien.json` (inkl. *Lichtspiel* von Daniel Kehlmann). Cronjobs aktiv: Neuzugänge stündlich (`10 * * * *`, 20 Titel initialisiert), Vormerk-Watchlist alle 15 Min (`*/15 * * * *`) → Log `wien_watcher.log`.
  * **Home Assistant Automation:** `onleihe_neue_buecher` (`Onleihe: Neue Bücher benachrichtigen`) in `automations.yaml` aktiv auf `notify.mobile_app_karl_s_s26` (`clickAction: app://de.divibib.onleihe3`).
  * **Repo-Dateien:** [onleihe-watcher/](file:///C:/Repos/infra/homeassistant/onleihe-watcher/) (`onleihe_watcher.py`, `onleihe_wien_watcher.py`, `watchlist_wien.json`, `ha_automation.yaml`, `README.md`) & [docs/onleihe_watcher_chat_backup.md](file:///C:/Repos/infra/homeassistant/docs/onleihe_watcher_chat_backup.md).

---

## 3. Offene Aufgaben & Anforderungen
1. **Go-e Charger Einbindung:**
   * Neuer Go-e Charger wurde in Betrieb genommen und muss noch ins Zielnetzwerk eingebunden und in Home Assistant integriert werden.
2. **Dashboard- & Statistik-Monitoring:**
   * Langzeit-Plausibilität der Brunnen- und Pumpenstatistiken (LTS-Werte & Durchflussmengen) im Dashboard prüfen.
3. **Netzwerk- & Monitoring-Automatisierungen:**
   * Weiterer Ausbau der Automationen über Pi-Nexus und MQTT.
   * Cleanup Phase 6: `health_check.py` um Synology-Freiplatz- (`192.168.1.210`) und Foto-Sync-Checks erweitern.
4. **VLAN-50-Restarbeiten (unten, beim nächsten Vor-Ort-Termin):**
   * Speedtest am `S26 Ultra` auf Kanal 11 (`.143`) gegenmessen; bei Bedarf `EAP225` (`.188`) ↔ `EAP110` (`.143`) inkl. Gigabit-PoE-Injektor tauschen bzw. `pc-karl` vorübergehend per LAN-Kabel anbinden.
   * `Ventilator HS100` (`172.17.0.167` → `192.168.50.167`) per Kasa-App/Reset umhängen & HA-Config-Entry `01M1TZG795H9NZRY03YSQV2FR8` umstellen; `Karl-S6-Buero` (`192.168.50.233`) in `GS-Intern` verbinden; ggf. `GS-Intern` danach auf `hidden` setzen.
   * `RETRO-FOTOBOX` (`172.17.0.55`) bleibt vorerst auf Deco `Gut Schoderleh` (innen kein Outdoor-EAP-Empfang); `Schalter-3D-Drucker-Licht` (`172.17.0.238`) war offline.
5. **WLAN- & Abschluss-Aufgaben oben:**
   * Dach-`EAP225` (PoE/Kabel) prüfen; ggf. 3× Deco-PL oben durch Omada-APs ersetzen und `Deco-PL` statt `Deco E4R` unten einsetzen.
   * Nach Ablauf der 2h-DHCP-Leases oben (bzw. nach optionalem Kurz-Reboot von `ER605 #1` + Decos) prüfen: Geräte auf den neuen Cluster-IPs (`.121–.194`, `Shelly-Router-Oben` → `.80`, `ER605 #1` WAN → `.102` – danach `.175` aus ACL entfernen); `Daikin` `.105/.106`, `Shelly_i4_Schwimmer` (`.46` → `.86`) und `Shelly-Pumpe-1-MAX` (`.56` → `.87`) in HA bereits nachgezogen (`0` Shelly-Ausfälle); noch offen: `The Frame (32)` (`host .27` → `.61` prüfen), `Smart-Aroma-Diffuser` (`.98` → `.110` nach DHCP-Renew) und veraltete `fritz`/`fritzbox`-HA-Integration entfernen.
   * Vollständiges Passwort- & Übergabe-Handbuch (inkl. Helmuth-Teil für `172.17.0.0/24`) liegt lokal unter `C:\Repos\_secrets\NETZWERK_HANDBUCH_SCHODERLEH.md`.

---

## 4. Dokumentation & Historie
* [docs/NETWORK_INFRASTRUCTURE.md](file:///C:/Repos/infra/homeassistant/docs/NETWORK_INFRASTRUCTURE.md) – Detaillierte Netzwerktopologie, IPs, Ports und Dienste
* [docs/GUT_ER605_GO_LIVE.md](file:///C:/Repos/infra/homeassistant/docs/GUT_ER605_GO_LIVE.md) – Go-Live-Checkliste für ER605 #2 & Pi 4 unten (`172.17.0.x`)
* [docs/network/gut_schoderleh_172.csv](file:///C:/Repos/infra/homeassistant/docs/network/gut_schoderleh_172.csv) & [docs/network/klein_schoderleh_192.csv](file:///C:/Repos/infra/homeassistant/docs/network/klein_schoderleh_192.csv) – Geräte-Inventuren & DHCP-Reservierungslisten
* [docs/ATTERSEE_SETUP.md](file:///C:/Repos/infra/homeassistant/docs/ATTERSEE_SETUP.md) – Attersee Infrastruktur, Backup-Stand & Vor-Ort Checkliste
* [docs/CHAT_SESSION_TRANSFER.md](file:///C:/Repos/infra/homeassistant/docs/CHAT_SESSION_TRANSFER.md) – Vollständiges Übergabeprotokoll aus der bisherigen Hauptsession
* [docs/onleihe_watcher_chat_backup.md](file:///C:/Repos/infra/homeassistant/docs/onleihe_watcher_chat_backup.md) – Onleihe-Watcher Projektstand
