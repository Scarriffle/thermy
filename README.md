# Thermy

Eine Home-Assistant-Integration, die ein Thermostat auf einen **externen** Temperatursensor regelt.

Gedacht für Heizkörperthermostate (Tado, IKEA, Matter over Thread, Zigbee, egal), deren eigener
Fühler direkt am heißen Heizkörper sitzt und deshalb 28 °C meldet, während der Raum 19 °C hat.
Diese Integration ignoriert den internen Fühler komplett.

Kein Zeitplan, keine Presets, keine Anwesenheitserkennung — nur regeln und Fenster beachten.
Alles andere machst du mit normalen HA-Automationen auf die hier erzeugte Entität.

## Was sie macht

Sie erzeugt eine eigene `climate`-Entität. Die bedienst du, nicht mehr das echte Thermostat:

| Situation | Was ans echte Thermostat geht |
|---|---|
| Externe Temperatur ≤ Soll − Hysterese | Sollwert auf das Maximum des Geräts, Modus `heat` → Ventil voll auf |
| Externe Temperatur ≥ Soll + Hysterese | Modus `off` (oder, falls das Gerät kein Aus kennt, sein Minimum) |
| Dazwischen | Nichts, der aktuelle Zustand bleibt |
| Fenster offen (nach Verzögerung) | Aus, Regelung ruht |
| Externer Sensor ausgefallen | Deine Solltemperatur 1:1 ans Thermostat, es regelt mit eigenem Fühler weiter (Warnung im Log) |

Geschrieben wird nur, wenn sich etwas ändert — wichtig für Batterie und Funk. Zusätzlich prüft die
Integration alle 15 Minuten, ob das Thermostat noch da steht, wo sie es hingeschrieben hat, und
schickt sonst nochmal (Thread/Matter-Schreibvorgänge gehen gelegentlich still verloren).

**Verstellen am Gerät oder in der Hersteller-App** wird als dein Wunsch übernommen: der dort
gesetzte Sollwert wird zur neuen Solltemperatur der Integration. Das Gerät selbst springt danach
sofort wieder auf Vollgas, denn nur so heizt es ungebremst.

## Installation

Den Ordner `custom_components/thermy/` nach `/config/custom_components/` auf dem
Home-Assistant-Host kopieren (Samba, SSH oder File-Editor-Add-on), dann Home Assistant neu starten.

Direkt aus dem Repo heraus:

```bash
cd /config/custom_components
git clone --depth 1 https://git.scarriffle.com/Scarriffle/thermy.git /tmp/thermy
cp -r /tmp/thermy/custom_components/thermy .
rm -rf /tmp/thermy
```

Updates später mit demselben Ablauf; danach Home Assistant neu starten.

### HACS

**Nur mit einem GitHub-Spiegel.** HACS löst Custom Repositories ausschließlich über die
GitHub-API auf, eine selbst gehostete Gitea-Instanz kann es nicht einlesen. Die `hacs.json`
liegt bei: spiegelst du das Repo nach `github.com/Scarriffle/thermy`, funktioniert dieser
Button ohne weitere Änderung.

[![Repo in HACS öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Scarriffle&repository=thermy&category=integration)

## Einrichten

[![Thermy einrichten](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=thermy)

Oder von Hand: **Einstellungen → Geräte & Dienste → Integration hinzufügen → Thermy**.

| Feld | Bedeutung | Default |
|---|---|---|
| Name | Name der neuen Entität, z. B. „Wohnzimmer" | – |
| Thermostate | Alle Thermostate des Raums, mehrere erlaubt | – |
| Externer Temperatursensor | Der Fühler, auf den geregelt wird | – |
| Fenstersensoren | Optional, mehrere; einer offen = Fenster offen | – |
| Hysterese | Schaltabstand nach oben und unten | 0,3 K |
| Fenster offen, bis die Heizung aus geht | Verzögerung in Sekunden | 60 s |
| Fenster zu, bis die Heizung wieder an geht | Verzögerung in Sekunden | 60 s |
| Min / Max / Schrittweite | Grenzen der eigenen Entität | 5 / 30 / 0,5 °C |
| Komfort / Eco / Super-Eco | Temperatur hinter den drei Presets | 21 / 19 / 16 °C |

Alles davon ist später über *Konfigurieren* änderbar (die Integration lädt sich dann neu).

Danach: **die echten Thermostat-Entitäten im Dashboard ausblenden.** Sie zeigen ab jetzt den
Maximalwert des Geräts an, das ist normal und unvermeidlich — siehe unten.

## Warum das Gerät 30 °C anzeigt

Ein Thermostat entscheidet die Ventilstellung selbst, aus *seinem* Fühler gegen *seinen* Sollwert.
Über HA gibt es bei Matter genau zwei Hebel: Sollwert und Modus. Volle Heizleistung gibt es also
nur mit einem Sollwert über der intern gemessenen Temperatur. Einen Offset/Kalibrierungswert
(`LocalTemperatureCalibration`) kennt Matter zwar, aber nur ±2,5 K, und Home Assistant legt ihn bei
Matter-Thermostaten nicht offen. Am Gerätedisplay und in der Hersteller-App steht deshalb der
Maximalwert. In Home Assistant siehst du nur noch die Entität dieser Integration mit deinem
richtigen Sollwert.

## Was dabei entsteht

Pro Eintrag legt Thermy ein Gerät an, darunter:

- eine **`climate`-Entität** — dein Bedienelement. `hvac_action` zeigt *heizt* / *bereit* /
  *aus* und steht bei offenem Fenster auf *aus*, nicht auf *bereit*.
- drei **Presets**: *Komfort*, *Eco* und *Super-Eco*. Eines auszuwählen setzt die
  Solltemperatur auf den in der Konfiguration hinterlegten Wert. Änderst du die Temperatur
  danach von Hand — in Home Assistant oder am Thermostat selbst — springt das Preset zurück
  auf *Manuell*, damit die Anzeige nicht lügt. *Manuell* hat keine eigene Temperatur, es
  behält die aktuelle. Das gewählte Preset überlebt einen Neustart.

  Intern heißt *Super-Eco* `away`. Grund: die better-thermostat-ui-card färbt und
  bebildert nur die sieben Presets, die Home Assistant selbst kennt; ein eigener Name
  bekäme dort die graue Aus-Farbe und kein Symbol. Das Label bleibt „Super-Eco".
Attribute der Climate-Entität: `external_temperature`, `window_open`, `call_for_heat`,
`external_sensor`, `thermostats`.

## Lovelace-Karte mit Dropdown

`www/thermy-card.js` ist ein gebauter Fork der
[better-thermostat-ui-card](https://github.com/KartoffelToby/better-thermostat-ui-card)
(Version 3.4.0), dessen Preset-Feature bei `style: dropdown` ein echtes Auswahlmenü mit
Text zeichnet statt einer Leiste aus Symbolen. Sonst ist nichts geändert.

Auf dem Home-Assistant-Host:

```bash
mkdir -p /config/www && cd /config/www
curl -O https://git.scarriffle.com/Scarriffle/thermy/raw/branch/main/www/thermy-card.js
```

Dann die Original-Karte in HACS deinstallieren — der Fork benutzt dieselben Element-Namen,
beide gleichzeitig geben eine leere Karte. Danach unter *Einstellungen → Dashboards → ⋮ →
Ressourcen* die URL `/local/thermy-card.js` als **JavaScript-Modul** eintragen und neu laden.
In der Browser-Konsole steht dann `Better Thermostat UI - 3.4.0-thermy.1`.

```yaml
type: custom:better-thermostat-normal-climate-card
entity: climate.DEINE_ENTITAET
disable_presets: true
features:
  - type: climate-preset-modes
    style: dropdown
    preset_modes: [comfort, eco, away, none]
```

## Fenstersymbol auf der Karte

Die [better-thermostat-ui-card](https://github.com/KartoffelToby/better-thermostat-ui-card)
zeigt bei offenem Fenster ein Fenstersymbol im Temperaturring. Sie erkennt eine passende
Entität am Attribut `call_for_heat` und liest dann `window_open` — beides liefert Thermy,
die Karte funktioniert also ohne Konfiguration damit, inklusive der Verzögerungen.

Installieren über HACS (Frontend, das Repo liegt auf GitHub), dann eine Karte vom Typ
*Better Thermostat Normal UI Card* auf die Thermy-Entität zeigen lassen.

Nebenwirkung: Die Karte behandelt Thermy damit wie eine Better-Thermostat-Entität und
ignoriert ihre eigene Option `humidity_sensor`. Luftfeuchte zeigt sie nur, wenn die
Climate-Entität selbst `current_humidity` liefert — Thermy tut das nicht.

## Bekannte Grenzen

- Rechnet in °C, ohne Einheitenumrechnung.
- Ein Sollwert, der genau dem entspricht, den die Integration geschrieben hat, wird beim Verstellen
  am Gerät nicht erkannt (nicht von der eigenen Rückmeldung zu unterscheiden).
- Zweipunktregelung: die Raumtemperatur schwingt zwangsläufig um den Sollwert. Bei einem externen
  Sensor mit langem Senderintervall die Hysterese größer wählen.
- Fenstersensor `unavailable` gilt als geschlossen, damit eine leere Batterie den Raum nicht auskühlt.

## Logik testen

```bash
python3 tests/test_logic.py
```

Prüft die Regelentscheidung und die Fensterauswertung ohne Home-Assistant-Installation.
