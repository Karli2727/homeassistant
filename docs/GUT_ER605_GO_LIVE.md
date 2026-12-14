# Gut Schoderleh (`172.17.0.0/24`) – ER605 #2 & Pi 4 Go-Live Checkliste

Stand: 12.12.2026 (Vorbereitung abgeschlossen – Produktivnetz unverändert)

---

## 1. Aktueller Testaufbau (heute Nacht)

* **Produktivnetz unten (`172.17.0.0/24`):** Läuft weiterhin unverändert über **FRITZ!Box 7530** (`172.17.0.1`) und alten **Pi 3** (`172.17.0.154`, Mosquitto + aktiver `pharos_watchdog.py`).
* **Test-Sandbox am Schreibtisch:**
  * **ER605 #2 (`v2.20`, FW `2.3.2`):** WAN an Deco → LAN `192.168.0.1/24`. Port 80 (`HTTP 200`), Port 443 (`HTTP 200`) und Port 53 (`DNS`) verifiziert.
  * **Neuer Pi 4 (`Gut-Schoderleh-Raspberry-Pi`, 4 GB RAM, 2 GB Swap, 128 GB SD):** Temp-IP `192.168.0.101`, Zeitzone `Europe/Vienna`, SSH-Keys übernommen, Mosquitto aktiv, **Omada Controller v5.15.24.19** (`https://192.168.0.101:8043`, `healthy`, ER605 #2 adoptiert).
  * **`pc-karl` LAN:** `192.168.0.100`.
* **Shelly Plugs unten (alle `initial_state: "on"`, `output: true`, LEDs aus):**
  * `172.17.0.99` (`Shelly-Pharos-Unten`, Plug S Gen3) – natives Watchdog-Skript + HA-Entität
  * `172.17.0.37` (`Shelly-Router-Unten`, AZ Plug) – Router-Watchdog via Gut-Pi + HA-Entität
  * `172.17.0.144` (`Shelly-Starlink`, AZ Plug) – Starlink-Watchdog (20 Min.) via Gut-Pi + HA-Entität

## 2. Vorbereitete Dateien & Skripte

* Inventur & Ziel-Reservierungen: [gut_schoderleh_172.csv](file:///c:/Repos/homeassistant/docs/network/gut_schoderleh_172.csv) (95 Einträge, davon **80 `reserve=yes`**, 15 bewusst ausgeschlossen) & [klein_schoderleh_192.csv](file:///c:/Repos/homeassistant/docs/network/klein_schoderleh_192.csv) (77 Einträge, nur Inventur).
* Omada OpenAPI-Skript auf neuem Pi 4 bereit unter `/home/pi/omada/tools/omada_reservations.py` (Kopie: [omada_reservations.py](file:///c:/Repos/homeassistant/scripts/omada/omada_reservations.py)) + `/home/pi/omada/tools/omada_creds.json`. Dry-Run mit 80 Ziel-IPs fehlerfrei getestet (`0 errors`). Das produktive Schreiben wartet auf den Subnet-Wechsel auf `172.17.0.1/24` (aktuell lehnt der Controller `172.17.0.x` ab, da das Test-LAN noch `192.168.0.0/24` ist).
* Watchdog-Aktivierungsskript auf neuem Pi 4 bereit (heute Nacht **nicht** aktiv): `/home/pi/scripts/go_live.sh` (installiert Crontab für `pharos_watchdog.py` und startet einen Check).

---

## 3. Go-Live-Checkliste für morgen Vormittag

1. **Vorab / direkt nach Tausch klären:** DECT ist geklärt (kein DECT-Telefon an der 7530). **Offen:** Nutzt ein Gerät das interne WLAN **`FRITZ!Box 7530 IA`** (Kanal 11)? Nach dem Router-Tausch direkt die Home-Assistant-Entitäten prüfen (falls ein Gerät fehlt, 7530 kurz als IP-Client dahinter hängen oder Gerät auf `Gut Schoderleh` umziehen).
2. **Alten Pi 3 (`172.17.0.154`) sauber ablösen:**
   * Watchdog-Crontab entfernen (`crontab -r`) und `sudo poweroff` ausführen.
3. **Test-LAN auf Zielnetz umstellen:**
   * **ER605-WAN-Kabel vom Deco abziehen** *(sonst WAN/LAN-Subnetzkonflikt bei `172.17.0.x`)*.
   * Im Omada-Controller über `pc-karl` (`https://192.168.0.101:8043`) unter *Settings → Wired Networks → LAN → Default* die Gateway-IP auf **`172.17.0.1/24`** und DHCP-Range auf **`172.17.0.20` – `172.17.0.239`** ändern.
4. **DHCP-Reservierungen einspielen & Pi 4 auf `.154` bringen:**
   * Auf dem neuen Pi 4 (sofern nötig über `pc-karl` oder per lokaler Konsole) die 80 Reservierungen einspielen:
     ```bash
     /usr/bin/python3 /home/pi/omada/tools/omada_reservations.py \
       --csv /home/pi/omada/tools/gut_schoderleh_172.csv \
       --creds /home/pi/omada/tools/omada_creds.json
     ```
   * Danach Netzwerk am Pi 4 neu verbinden (`sudo nmcli con up ...` oder LAN-Kabel kurz ziehen) → Pi 4 erhält per Reservierung **`172.17.0.154`**.
5. **Physischer Tausch im Technikraum:**
   * FRITZ!Box 7530 abstecken.
   * **ER605 #2** in **`Shelly-Router-Unten` (`.37`)** einstecken.
   * **Starlink-Kabel** → ER605 **Port 1 (WAN)**.
   * Bisherige LAN-Kabel (Hof, Decos, Pharos, Homematic, Pi 4 `.154`) → ER605 **Ports 2–5 (LAN)** bzw. Switch.
6. **WAN-Prüfung (Starlink-Handover):**
   * Kommt nach **3 Minuten** kein Internet über WAN → **Starlink** einmal kurz über Shelly `.144` (Home Assistant `switch.shelly_starlink_starlink`) aus-/einschalten, damit Starlink dem neuen Router per DHCP eine Lease gibt.
7. **Watchdogs & Endkontrolle:**
   * Auf dem neuen Pi 4 (`172.17.0.154`) ausführen: `/home/pi/scripts/go_live.sh`
   * Prüfen:
     * `Gut-Pi`-Watchdog meldet `OK` (`GW=up, WAN=up, Pharos140=up, Pharos141=up, ShellyPharos=ON`)
     * `Klein-Pi`-Monitor (`192.168.1.250`) meldet `OK`
     * Oberes Netz (`Fritz4040-WAN-Oben` auf `172.17.0.102`) online
     * Home-Assistant-Entitäten (Fronius `.146/.147/.150`, go-e `.149/.159`, Shellys `.37/.99/.144`, Durchfluss/Elektrozaun via Mosquitto `.154`) aktiv
8. **Später (erst wenn Punkt 7 komplett stabil ist):**
   * Die WLAN-SSID **`Gut Schoderleh`** (2,4 + 5 GHz, WPA2-PSK AES, kein Gastnetz; Zugangsdaten in `C:\Repos\_secrets\secrets.json` unter `infrastructure.omada_gut_schoderleh.wlan`) ist im Omada-Controller bereits angelegt.
   * Die 3 Outdoor-EAPs **einzeln** in dieser Reihenfolge adoptieren:
     1. **`172.17.0.188`** (EAP225-Outdoor v3) – danach prüfen, ob **Shelly `.181`** (hängt am EAP225) wieder online kommt
     2. **`172.17.0.143`** (EAP110-Outdoor v3) – danach Client-Reconnection prüfen
     3. **`172.17.0.145`** (EAP110-Outdoor v3) – danach Client-Reconnection prüfen
   * Eigenes Büro-VLAN (`192.168.50.0/24` + SSID `Karl Büro` + Firewall-ACL `172.17.0.0/24 -> 192.168.50.0/24 DENY`) erst anlegen, wenn der Büro-Uplink / AP steht.

---

## 4. Danach: ER605 #1 oben (`192.168.1.0/24`)

Erst nachdem der Go-Live unten stabil läuft:

1. **ER605 #1 lokal vorbereiten:** Per LAN-Kabel an `http://192.168.0.1` verbinden, LAN auf **`192.168.1.1/24`** und DHCP-Range auf **`192.168.1.20` – `192.168.1.239`** umstellen.
2. **Oberen Omada-Controller einrichten:** Setup-Wizard auf `https://192.168.1.250:8043` abschließen und ER605 #1 adoptieren.
3. **DHCP-Reservierungen einspielen:** Im oberen Controller eine eigene OpenAPI-App anlegen und [klein_schoderleh_192.csv](file:///c:/Repos/homeassistant/docs/network/klein_schoderleh_192.csv) über [omada_reservations.py](file:///c:/Repos/homeassistant/scripts/omada/omada_reservations.py) einspielen.

---

## 5. Bekannte Risiken & Hinweise

* **MAC-Proxy hinter Pharos-Bridge (`e2:62:79:f0:f6:bc`):** `.129` (`homematic-ccu2-lan-gateway`), `.155` (`Durchfluss-Brunnen-1-2`) und `.184` (`Zisterne-Box-Temperatur`) teilen sich dieselbe Proxy-MAC und sind **nicht** per DHCP reservierbar (`reserve=no`). Entweder auf der Pharos-Strecke WDS aktivieren oder statische IPs direkt im jeweiligen Gerät prüfen.
* **Push-Alarme beim Umbau:** `Klein-Pi`-Monitor (`192.168.1.250`) wird während des Router-Tauschs erwartungsgemäß Push-Meldungen (`router_unten_down` / Recovery) an Karls Handy senden.
