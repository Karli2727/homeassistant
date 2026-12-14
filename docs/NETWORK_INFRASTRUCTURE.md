# Gesamte Netzwerk- & Server-Infrastruktur (Gut & Klein Schoderleh)

Stand: 13.12.2026

> [!IMPORTANT]
> Zugangsdaten und Passwörter werden **nicht** in diesem Git-Repository gespeichert. Das vollständige Passwort- & Übergabe-Handbuch (inkl. eigenständigem **Helmuth-Kapitel** für Gut Schoderleh) liegt lokal im geschützten Tresor: `C:\Repos\_secrets\NETZWERK_HANDBUCH_SCHODERLEH.md`.

---

## 1. Topologie & Netzwerkknoten

### A. Subnetz Klein Schoderleh (`192.168.1.0/24`)
* **Router / Gateway (`192.168.1.1`):**
  * **TP-Link Omada ER605 v2** (FW `2.3.2 Build 20251029 Rel.12727`, `E0-D3-62-8C-4E-6F`), adoptiert im lokalen Omada Controller; ersetzt die bisherige AVM Fritz!Box (`FritzKlSchoderleh`).
  * WAN-Uplink ins untere Netz (`172.17.0.0/24`): MAC `E0-D3-62-8C-4E-70`, unten fest reserviert auf **`172.17.0.102`** (ACL-Gruppe `Klein-Schoderleh-WAN` erlaubt Direktzugriff in Karls Büro-VLAN 50).
  * *(Hinweis: Das frühere Windows-Netzlaufwerk `Z:` auf `\\192.168.1.1\Mediaserver` entfällt mit Ablöse der Fritz!Box.)*
* **Klein-Schoderleh-Pi (`192.168.1.250`):**
  * Hardware: Raspberry Pi 4 (Raspberry Pi OS Bookworm / Debian 12), **nur noch via `eth0` (`dc:a6:32:5a:9c:f5`)** angebunden (`wlan0` per `nmcli radio wifi off` deaktiviert).
  * Services:
    * **Home Assistant:** Docker Container `homeassistant`, Datenpfad `/home/pi/homeassistant`
    * **Home Assistant Matter Hub:** Docker Container `home-assistant-matter-hub` (`ghcr.io/riddix/home-assistant-matter-hub:latest`), Compose `/home/pi/matter-hub`, Web-UI `http://192.168.1.250:8482`, mDNS auf `eth0`, Bridge-Filter über HA-Label `google_home`
    * **Pi-Nexus MCP Server:** Python Server unter `/home/pi/mcp-server/server.py`, Systemd `pi-nexus.service`, Port `8080`
    * **Cloudflare Tunnel (`pi-altlengbach`):** Systemd Service `cloudflared.service`, Config `/etc/cloudflared/config.yml` (`home.karl-mai.at` → `127.0.0.1:8123`, `mcp.karl-mai.at` → `127.0.0.1:8080`)
    * **Omada Controller (Klein-Schoderleh):** Docker Container `omada-controller` (`mbentley/omada-controller:5.15`, `network_mode: host`, Web-UI `https://192.168.1.250:8043`, Compose `/home/pi/omada`), Swap auf 2 GB erhöht, OpenAPI-Sync unter `/home/pi/omada/tools/`
    * **Mosquitto MQTT Broker & Whitelist-Bridge:** `/etc/mosquitto/conf.d/cloudmqtt.conf` spiegelt ausschließlich explizit freigegebene `172.17.0.x`-Hof-Topics von `172.17.0.154` (verhindert Überschreiben oberer Tasmotas)
    * **Pharos/Uplink-Monitor (`/home/pi/scripts/pharos_monitor_oben.py`):** Cron alle 2 Min., überwacht `192.168.1.1 -> 172.17.0.141 -> 172.17.0.140 -> 172.17.0.1` + HA-Push-Alerting
    * **Automatisches SD-Boot-Backup:** `rpi-clone` auf `/dev/sda`
    * **Pi-Nexus Health Check, Willhaben-Watcher, Onleihe-Watcher, OctoPrint-Sync**
  * Netzlaufwerk auf Windows: **`H:`** (`\\server\Klein-Schoderleh-Pi` via Rclone SFTP)
* **Synology NAS (`192.168.1.210` – Fixpunkt vor dem freien DHCP-Pool):**
  * Storage-Pool: 4 TB; gemountet auf dem Pi unter `/mnt/nas_home` (`/etc/fstab` & Cron-Syncs)
  * Netzlaufwerke auf Windows: **`Y:`** (`\\192.168.1.210\home`), **`O:`** (`\\192.168.1.210\Onedrive`), **`V:`** (`\\192.168.1.210\video`)
* **Infrastruktur-Schaltsteckdosen oben:**
  * `192.168.1.80` (`Shelly-Router-Oben`, Shelly AZ Plug Gen3) – vor `ER605 #1`
  * `192.168.1.81` (`Shelly-Pharos-Oben`, Shelly AZ Plug Gen3) – vor Pharos oben
  * `192.168.1.82` (`Shelly-Pi-Oben`, Shelly AZ Plug Gen3) – vor `Klein-Schoderleh-Pi`
  * `192.168.1.84` (`Schalter-Deco-Haupt`, Woox R4026 Tasmota 9.2.0, `PowerOnState 1`) – Übergangs-Plug vor `Deco-PL-Haupt` bis zum Omada-PoE-Ausbau
  * *(Alle Shellys laufen mit `initial_state: "on"`, `output: true`, LEDs aus.)*

#### Strikte IP-Cluster-Struktur (`192.168.1.0/24`)
Vollständige Geräteliste siehe [docs/network/klein_schoderleh_192.csv](file:///c:/Repos/homeassistant/docs/network/klein_schoderleh_192.csv) (**74 aktive Omada-DHCP-Reservierungen**; freier DHCP-Pool **`.211 – .249`**):

| IP-Bereich | Cluster | Zuordnung / Bestand |
| :--- | :--- | :--- |
| **`.1 – .19`** | **Netzwerk & Omada Core** | `.1` ER605 Gateway · `.2–.4` Deco P9 *(Übergang; ab Jän. 2027 Omada PoE-Switch + EAPs `.11–.15`)* |
| **`.20 – .29`** | **Bridges** | `.25` Hue Bridge · `.26` VELUX Bridge · `.27` HomematicIP Bridge |
| **`.30 – .49`** | **PCs, Drucker, Cams & Mobil** | `.30` Desktop · `.31–.33` Laptops (`Laptop-Karl` `.31`, Cervantes, BPA) · `.35` Xerox C235 · `.40` Kamera Eingang · `.45–.47` Babyphones & Galaxy S8 |
| **`.50 – .79`** | **Media, TVs & Gaming** | `.51–.57` Sonos 1–7 · `.61–.63` Samsung The Frame 32"/43"/49" · `.64` Phoniebox · `.65–.68` Google Nest/Home (4×) · `.70–.71` Xbox & Switch |
| **`.80 – .99`** | **Native Shellys & Infra-Plugs** | `.80–.82` Infra-Shellys (Router/Pharos/Pi) · `.84` Schalter-Deco-Haupt · `.85` Pro 4PM · `.86` Plus i4 · `.87–.88` 2× Shelly 1 Gen3 |
| **`.100 – .119`** | **Haustechnik & Appliances** | `.101–.102` Miele (2×) · `.105–.106` Daikin Klima KiZi/SZ · `.110` Smart-Aroma-Diffuser (LocalTuya) · `.111` WordClock |
| **`.120 – .129`** | **Tasmota – Sensoren/Zähler** | `.121` Durchfluss-1 · `.122` Durchfluss-2 |
| **`.130 – .149`** | **Tasmota – Stecker (`Schalter_*`)** | `.131` Velux · `.132` Geschirrspüler · `.133` Standheizung · `.134` Heizstrahler (`SetOption57 1; Sleep 10`) · `.135` Sternenhimmel (`SetOption57 1; Sleep 10`) · `.136` Sonos-Beam/Sky · `.137` Frame-32 · `.138` Frame-43 |
| **`.150 – .169`** | **Tasmota – Licht EG** | `.151` Windfang · `.152` Küche · `.153` Esstisch · `.154` Couchtisch · `.155` Couchtisch-Vintage · `.156` Technikraum · `.157` Stiege |
| **`.170 – .189`** | **Tasmota – Licht OG** | `.171` Vorzimmer OG · `.172` Schlafzimmer · `.173` Kleiderschrank · `.174` Kinderzimmer · `.175` Badezimmer |
| **`.190 – .199`** | **Tasmota – Licht Außen** | `.191` Terrasse · `.192` Gartenlicht · `.193` Parkplatz · `.194` Bewegungsmelder |
| **`.200 – .210`** | **Storage / NAS** | **`.210` Synology `Netzwerkplatte`** *(Fixpunkt für `/etc/fstab` & Windows `O:/V:/Y:`)* |
| **`.211 – .249`** | **Freier dynamischer DHCP-Pool** | **39 IPs ohne Reservierungen** (Smartphones mit Random-MAC, Gäste, Neu-Anlernen) |
| **`.250`** | **Zentral-Server** | **`.250` `Raspberry-Pi-Zentrale`** (`eth0` fix, `MqttHost` aller Tasmotas oben & unten) |

* **Ausbauplan Jänner 2027 (Klein Schoderleh):** Ersatz der 3 `Deco P9` durch Omada PoE-Switch (`.2`) und Omada EAPs auf getrennten Kanälen (`1 / 6 / 11`, inkl. Prüfung/Reparatur des Dach-`EAP225`-Kabels).

---

### B. Subnetz Gut Schoderleh & Hof (`172.17.0.0/24`) + Büro-VLAN 50 (`192.168.50.0/24`)
Vollständige Inventur siehe [docs/network/gut_schoderleh_172.csv](file:///c:/Repos/homeassistant/docs/network/gut_schoderleh_172.csv).

* **Router / Gateway (`172.17.0.1`):** **TP-Link Omada ER605 v2** (`ER605 #2`, `E0-D3-62-8C-21-6F`, FW `2.3.2`), WAN direkt an Starlink; hat die FRITZ!Box 7530 abgelöst.
* **Gut-Schoderleh-Pi (`172.17.0.154`):** **Raspberry Pi 4 (4 GB, 128 GB SD)** – Mosquitto MQTT Broker, **Omada Controller v5.15** (`https://172.17.0.154:8043`), Watchdog `/home/pi/scripts/pharos_watchdog.py` (alle 2 Min.). Netzlaufwerk auf Windows: **`I:`**.
* **Watchdog-Shellys unten (alle `initial_state: "on"`, LEDs aus):**
  * `172.17.0.37` (`Shelly-Router-Unten`, AZ Plug) – vor `ER605 #2`, überwacht durch `Gut-Pi4`
  * `172.17.0.99` (`Shelly-Pharos-Unten`, Plug S Gen3) – natives Watchdog-Skript auf `172.17.0.140/ping` + `172.17.0.1`
  * `172.17.0.144` (`Shelly-Starlink`, AZ Plug) – vor Starlink, überwacht durch `Gut-Pi4` (20-Min.-Schwelle)
  * `172.17.0.173` (`Shelly-Pi-Unten`, AZ Plug) – manueller Not-Schalter vor `Gut-Pi4` (kein Watchdog-Skript)
* **Richtfunk & Outdoor-WLAN (Omada-adoptiert, Kanäle entzerrt):**
  * **4× Pharos Richtfunk (statische IPs):** `.139` `Pharos-Pferde`, `.140` `Pharos-Buero-Unten`, `.141` `Pharos-Klein-Schoderleh`, `.142` `Pharos-Brunnen`
  * **3× Omada Outdoor-EAPs:** `.143` `eapgartenundteich` (EAP110, **Kanal 11**), `.145` `eapsattelkammer` (EAP110, **Kanal 1**), `.188` `EAP225-Outdoor` (**Kanal 6**)
* **Büro-VLAN 50 (`192.168.50.0/24`, SSID `GS-Intern`):**
  * Per Gateway-/Switch-ACL strikt von `172.17.0.0/24` isoliert (für Helmuths LAN-Scanner unsichtbar; Zugriff von oben über `Klein-Schoderleh-WAN` `.102` erlaubt).
  * Geräte: `pc-karl` (`192.168.50.71`), `workhorse` (`192.168.50.77`, LAN VID 50), 3D-Drucker Shelly (`.50.110`), OctoPi, HS100 Ventilator (`.50.167`), `Karl-S6-Buero` (`.50.233`).
* **Fronius PV, go-e & Homematic (unten):**
  * Fronius: `.146` Klein Schoderleh, `.147` Reithalle *(+ `.150` MaiInnermanzing)* | go-eCharger: `.149` (`081320`), `.159` (`337853`)
  * Homematic: `.130` Haupt-CCU3, `.129` Funk-Repeater Brunnen *(statisch hinter Pharos-MAC-Proxy!)*, `.131` Stüberl, `.132` Garage, `.133` HmIP AP
  * Durchfluss-Zähler (Tasmota): `.155` Brunnen *(statisch hinter Pharos-MAC-Proxy!)*, `.156` Waschküche, `.157` Heizraum, `.158` Stall

#### Ist-Cluster-Analyse & Zielstruktur-Plan `172.17.0.0/24` (für Cleanup + Deco-P9-Umzug im Jänner 2027)
Unten sind die Technik-Blöcke zwischen `.101` und `.188` größtenteils bereits sinnvoll gewachsen; **nicht unnötig verschieben** sollte man vor allem die hardwareseitig statisch verdrahteten Geräte:
* **Unverändert lassen (bereits sauber geclustert / statisch gebunden):**
  * `.101 – .106`: Daikin Klimaanlagen + `.102` WAN-Uplink Klein Schoderleh
  * `.129 – .133`: Homematic CCU3 & 3× LAN-Gateways (`.129` Brunnen statisch hinter Pharos-MAC-Proxy)
  * `.139 – .145` (+ `.188`): Pharos Richtfunk (statisch!) & Omada Outdoor-EAPs
  * `.146 – .150` (+ `.159`): Fronius PV-Wechselrichter & go-eCharger Wallboxen
  * `.154 – .158`: `Gut-Pi4` (`.154`) & Tasmota-Durchflusszähler (`.155` statisch hinter Pharos-MAC-Proxy)
  * `.160 – .171`: Reolink-Kameras Stall/Hof
  * `.181 – .184`: Hof-Aktoren (Pumpe Gartenwasser, Elektrozäune, Zisterne)
* **Geplante Bereinigung im Jänner 2027 (sobald oben Omada-EAPs hängen):**
  1. **100-Mbit-Bremse im Deco-Mesh beseitigen (`.201 – .215`):** Alle veralteten **Deco E4R** (`.29`, `.210`, `.212`, `.213` – nur 100-Mbit-LAN-Ports) komplett ausmustern und durch Karls **3× Deco P9 (Gigabit-Ports + Powerline-Backhaul durch dicke Gutshof-Mauern)** aus Klein Schoderleh ersetzen.
  2. **Verstreute Einzelgeräte ordnen & Altlasten (`seen=old`) löschen:**
     * Verstreute Kameras (`Reolink-98` `.98`, `Eckkamera` `.107`) in den Kamera-Block `.160 – .175` ziehen.
     * Infrastruktur-Shellys (`.37`, `.99`, `.144`, `.173`), TVs (`.53`, `.60`), Sonos (`.92`, `.186`, `.187`), Siemens-Küche (`.117`, `.124`) & Büro-Drucker (`.96`) in saubere 10er-Blöcke unter `.100` bündeln.
  3. **Freien DHCP-Pool unten analog auf `.220 – .249` eingrenzen.**

---

### C. Arbeits-Laptop (`laptop-karl`, `192.168.1.31`, Tailscale `100.96.43.13`)
* **Hardware:** Intel Core i7-1355U, 16 GB RAM, 2 TB NVMe SSD, Realtek RTL8852BE-VS WiFi 6
* **Laufwerks-Zuordnungen:**
  * `C:` = Lokale SSD | `F:` = Retro-Fotobox | `G:` = Google Drive
  * `H:` = Klein-Schoderleh-Pi (`192.168.1.250`) | `I:` = Gut-Schoderleh-Pi (`172.17.0.154`)
  * `L:` = LetterboxStudio | `R:` = Retro-Fotobox Webspace
  * `O:` / `V:` / `Y:` = Synology NAS (`\\192.168.1.210\Onedrive`, `\video`, `\home`)
* **Hintergrund-Dienste:** Rclone Autostart (`mount_drives.ps1`), OneDrive Watchdog (`onedrive_watchdog.ps1`).

---

## 2. Cloud- & DNS-Infrastruktur (Cloudflare)
* Alle 23 Domains bei World4You wurden auf Cloudflare DNS umgestellt.
* **Wichtigste Adressen:**
  * `https://home.karl-mai.at`: Externe SSL-Adresse für Home Assistant (Cloudflare Tunnel direkt auf `192.168.1.250:8123`)
  * `https://mcp.karl-mai.at/mcp`: MCP-Endpunkt für Antigravity und mobile Assistenten (Port `8080`)
