# Willhaben-Watcher (Pi-Nexus)

Flexibler Suchagent für [willhaben.at](https://www.willhaben.at), der über 5 frei editierbare Home-Assistant-Textfelder (`input_text.willhaben_suche_1` bis `5`) und einen Master-Schalter (`input_boolean.willhaben_watcher_aktiv`) gesteuert wird.

## Funktionsweise

- **Intervall:** Läuft alle 2 Minuten per Cron auf dem Klein-Schoderleh-Pi (`/home/pi/willhaben-watcher/willhaben_watcher.py`).
- **Datenquelle:** Liest Willhabens eingebettetes `__NEXT_DATA__`-JSON (`sort=1`, neueste Inserate zuerst) ohne fragile CSS-Klassen-Selektoren.
- **Erst-Initialisierung (Baseline):** Jede neu eingetragene Suche speichert beim allerersten Lauf ihren aktuellen Stand in `seen_ads.json`, ohne alte Inserate als Push-Flut zu melden. Ab dem nächsten Lauf wird jedes neue Inserat sofort gemeldet.
- **Push & Dashboard:** Neue Treffer (1–3 Stück) kommen einzeln als High-Priority-Push mit Vorschaubild und Direktlink; Status und die jeweils 3 neuesten Inserate stehen in `sensor.willhaben_watcher` und im **Nexus-Dashboard** unter **Willhaben** (`/nexus/willhaben`).

## Unterstützte Such-Syntax in Home Assistant

| Eingabe im Suchfeld | Wirkung |
|---|---|
| `world of bricks` | Normale Stichwortsuche auf dem Marktplatz |
| `fahrrad <= 250` oder `fahrrad bis 250` | Maximalpreis 250 € (`PRICE_TO=250` + Client-Filter) |
| `lego 20-100` | Preisspanne 20 € bis 100 € (`PRICE_FROM=20&PRICE_TO=100`) |
| `iphone -defekt -suche` | Schließt Wörter aus Titel und Beschreibung aus |
| `https://www.willhaben.at/iad/...` | Übernimmt alle Filter der kopierten Willhaben-URL (Bezirk, Kategorie, PayLivery, Preis); optional `| -defekt` am Ende für Ausschlusswörter |
| *(leer lassen)* | Slot pausiert |

## Deployment auf dem Pi (`/home/pi/willhaben-watcher/`)

- `willhaben_watcher.py` – Hauptskript (nur Python-Standardbibliothek)
- `.env` – Enthält `HA_BASE_URL`, `HA_TOKEN` und optional `NOTIFY_SERVICE` (`chmod 600`, nicht in Git!)
- `seen_ads.json` – Persistenter Verlauf der gesehenen Inserate pro Suchauftrag
- `watcher.log` – Automatisches Log mit Rotation ab 512 KB

Manueller Test ohne Push/State-Änderung:

```bash
/usr/bin/python3 /home/pi/willhaben-watcher/willhaben_watcher.py --dry-run
```
