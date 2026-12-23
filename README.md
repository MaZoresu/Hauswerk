<picture>
  <source media="(prefers-color-scheme: dark)" srcset="custom_components/hauswerk/brand/dark_logo.png">
  <img alt="Hauswerk" src="custom_components/hauswerk/brand/logo.png" height="64">
</picture>

# Hauswerk

**Das ganze Haus in einem Panel für Home Assistant** – Heizung, Rollläden, Energie, Licht, Garten, Sicherheit, Saugroboter, 3D-Drucker und Netzwerk, dazu Wartung mit Tickets, Morgen-Briefing und Wochenbericht. Ohne YAML, ohne Blueprints, alles im Seitenmenü-Panel – auf dem Handy, am PC und als Wand-Tablet.

[![Prüfen](https://github.com/MaZoresu/Hauswerk/actions/workflows/ci.yml/badge.svg)](https://github.com/MaZoresu/Hauswerk/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/MaZoresu/Hauswerk)](https://github.com/MaZoresu/Hauswerk/releases)
[![HACS](https://img.shields.io/badge/HACS-Benutzerdefiniert-41BDF5)](https://hacs.xyz/)

## Auf einen Blick

- **Eine Startseite für alles:** Uhr, Wetter, „Zu tun“ aus allen Modulen mit „Erledigt“, Urlaubsmodus, Kacheln je Modul mit Live-Wert – und an jedem Modul eine Zahl, wenn dort etwas zu tun ist.
- **Erklärt, was es tut:** Jede Entscheidung (warum heizt der Raum, warum ist der Rollladen zu) steht an der Kachel und im Protokoll.
- **Benachrichtigungen an einer Stelle:** Handy (App, Pushover, Telegram, E-Mail), Sprachausgabe, Tablet und die **Hauswerk-Glocke** – je Anlass Aus, Protokoll, Normal oder Wichtig, mit Ruhezeit und Knöpfen wie „Gesehen“ oder „Gewechselt“. Was an einer Stelle erledigt wird, verschwindet überall.
- **Wand-Tablet:** eigener Tabletmodus ohne Scrollen, Bildschirmschoner, Aufwecken bei Bewegung, Sperre gegen Verstellen.
- **Lernt mit:** Aufheizzeiten je Raum, Lüftdauer, wann Waschmaschine & Co. fertig sind, wie lange das Licht nach Bewegung brennt.
- **Läuft lokal** in Home Assistant, ohne Cloud; Daten bleiben in `config/.storage`.

## Module

| Modul | Was es macht |
|---|---|
| <img src="docs/icons/heizwerk.svg" height="20"> **Heizwerk** | Raumweise Heizungsregelung für Heizkörper und Flächenheizung: Heizpläne, Vorheizen (lernend, nach Wetter), Fensterpause, Anwesenheit und Urlaub, Lüften mit Schimmelschutz (nur in Räumen mit Fensterkontakt), Raumklima-Empfehlung, Kindersicherung, Notbetrieb bei ausgefallenem Fühler, Heizleistung je Raum, Wärmeanforderung an die Therme |
| <img src="docs/icons/rollwerk.svg" height="20"> **Rollwerk** | Rollläden mit Profilen wie die Cover Control Automation: Zeiten, Sonne, Helligkeit, Beschattung, Hitzeschutz, Lüften, Bewohner schläft, Sturm; **Garagentore** als eigene Kachel mit Öffnung in % und Verlauf |
| <img src="docs/icons/kraftwerk.svg" height="20"> **Kraftwerk** | Energiefluss live (Solar, Netz, Batterie, Haus, Verbraucher), Tageswerte, Autarkie und Kosten aus dem Energie-Dashboard, **lernende Fertig-Erkennung** für Waschmaschine, Trockner und Spülmaschine, Überschuss-Regeln, Grundlast und Kühlschrank-Wächter |
| <img src="docs/icons/lichtwerk.svg" height="20"> **Lichtwerk** | Licht nach dem Vorbild von „Smart Light“: Sonne, Helligkeit, Uhrzeit, Bewegung, Nachtlicht, Tageszeiten-Szenen, Urlaubs-Simulation; Bericht mit Brenndauer, Vorschlägen und Liste nicht erreichbarer Leuchten |
| <img src="docs/icons/beetwerk.svg" height="20"> **Beetwerk** | Garten: Mähroboter mit Pause bei Regen, Nässe und Frost, Bewässerung (Ventile, Bodenfeuchte, Smart Irrigation), Verschleiß-Hinweise |
| **Wachwerk** | Sicherheit: Rauch-, CO- und Wassermelder (Fluchtweg: Rollläden hoch, Licht an), amtliche Warnungen (NINA, DWD), Türen und Tore, Alarmanlage, Klingel mit Kamerabild, Check beim Verlassen, Sicherheits-Check des Systems |
| **Putzwerk** | Saugroboter mit Garage: Räume von der Karte mit Ampel, Raumreinigung, Garage öffnen und schließen, Verbrauchsmaterial |
| **Druckwerk** | 3D-Drucker (Bambu Lab): Druck live mit Kamera, AMS mit Restmenge und Feuchte, Druckbuch mit Strom und Kosten, **Verbrauch je Spule (RFID) und Spulen-Lager**, Steckdose nach dem Abkühlen aus, Wartung nach Druckstunden |
| **Netzwerk** | Heimnetz über die FRITZ!Box: Geräte nach Netz und WLAN-Band, neue und verschwundene Geräte, Internet-Ausfälle und Durchsatz, NAS-Wächter (QNAP) und Backups |

Dazu kommen die **Hausdienste** im Kern: **Wartung** mit Tickets, **Morgen-Briefing**, **Wochenbericht**, **Jahresrückblick**, **Tagesablauf**, Geburtstage und Termine aus Kalendern, Urlaub und Anwesenheit für alle Module.

## Installation

1. In HACS › ⋮ › **Benutzerdefinierte Repositories** `https://github.com/MaZoresu/Hauswerk` als **Integration** hinzufügen und **Hauswerk** installieren – oder den Ordner `custom_components/hauswerk` nach `config/custom_components/hauswerk` kopieren.
2. Home Assistant neu starten.
3. **Einstellungen › Geräte & Dienste › Integration hinzufügen › Hauswerk**.
4. Im Seitenmenü **Hauswerk** öffnen und auf der Startseite **„Hauswerk einrichten“** antippen: Personen, Wetter, Räume, Rollläden und Energie in einem Durchgang (später unter Einstellungen › Einrichtung).

**Voraussetzung:** Home Assistant 2024.11 oder neuer. Das eigene Logo unter Geräte & Dienste und in HACS zeigt Home Assistant ab 2026.3.

**Berechtigungen:** Einstellungen ändern dürfen Admins – oder alle Benutzer, wenn ein Admin das unter Einstellungen › Berechtigungen freigibt (z. B. für ein Wand-Tablet). Temperatur ±0,5 °C, Boost, „Erledigt“ und Tickets dürfen immer alle.

**Updates:** Neue Versionen kommen über HACS; die Änderungen stehen in der [CHANGELOG.md](CHANGELOG.md) und als Update-Notizen in Home Assistant. Nach einem Update Home Assistant neu starten und die App einmal neu laden.

### Umstieg von Heizwerk

Hauswerk ersetzt die frühere Integration „Heizwerk“. Räume, Heizpläne, Einstellungen, Statistik und gelernte Aufheizzeiten werden beim ersten Start automatisch aus `config/.storage/heizwerk.data` übernommen.

1. Hauswerk wie oben installieren und einrichten.
2. Die alte Integration **Heizwerk** unter Geräte & Dienste löschen und den Ordner `config/custom_components/heizwerk` entfernen – sonst regeln beide gleichzeitig dieselben Thermostate.
3. Home Assistant neu starten.
4. Automationen und Dashboards umstellen: aus `switch.heizwerk_…` wird `switch.hauswerk_…`, aus `sensor.heizwerk_…` wird `sensor.hauswerk_…`.

# Bedienung

- **Start:** Uhr, Begrüßung mit Hausstand, **Urlaubsmodus** (mit Palme, Ende und Urlaubstemperatur; „Urlaub in Sicht“ drei Tage vorher), **Zu tun** aus allen Modulen, Wetter mit Stundenvorhersage und je Modul eine Kachel.
- **Zahlen an den Modulen:** gleiche Regeln für alle Module – rote Zahl bei Alarm, Zahl bei „zu tun“, Punkt bei „läuft gerade“. Je Benachrichtigungsart einstellbar: Zahl, Punkt oder aus.
- **Glocke:** die Hauswerk-Glocke ist ein eigener Empfänger wie das Handy; „Gesehen“ an einer Stelle nimmt die Nachricht überall weg (Glocke, Handys, Home Assistant).
- **Suche** (Lupe, am PC `/` oder Strg+K): Seiten, Räume, Geräte, Heizpläne, Rollläden, Profile, Verbraucher, Einstellungen und Protokoll – auch mit Synonymen.
- **Einstellungen:** ein Einstieg für Haus und alle Module, mit Suche; Punkte, die geprüft werden sollten, sind orange markiert und nennen den Grund.
- **Protokoll:** was wann warum entschieden wurde, 14 Tage lang, mit Filter nach Modul, Raum und Kategorie.
- **Urlaub:** Schalter, Zeitraum oder Kalender mit Stichworten – dazu beliebig viele **eigene Zeiträume**, die zusätzlich gelten.
- **Hell oder dunkel** folgt Home Assistant oder (am Tablet) dem Sonnenstand.

## Tabletmodus (Wand-Tablet)

Unter *Einstellungen › Darstellung › Tabletmodus* je Gerät einschalten – oder als Start-Adresse `…/hauswerk?tablet` eintragen (z. B. in Fully Kiosk; `?tablet=0` schaltet ihn wieder aus).

- **Modul-Leiste links**, Unterseiten oben als Umschalter; **Wand-Kacheln im festen Raster**, kein Scrollen – passt es nicht auf eine Seite, gibt es weitere zum Wischen.
- **Zurück zur Startseite** nach 2 Min. ohne Berührung, danach der **Bildschirmschoner** mit Uhr, Wetter (Regen und Schnee als Animation), Hinweisen, nächsten Rollladen-Fahrten und Terminen; nachts dunkler, der Inhalt wandert gegen Einbrennen.
- **Aufwecken bei Bewegung** über Bewegungsmelder oder die Kamera in Fully; **Tablet sperren:** nur bedienen, nichts einstellen – 3 Sekunden auf das Logo entsperrt für 10 Minuten.
- **Fully Kiosk:** „Bildschirm anlassen“ einschalten; mit JavaScript-Schnittstelle dunkelt Hauswerk das Display im Bildschirmschoner zusätzlich ab. Den Bildschirmschoner von Fully besser ausschalten – Hauswerk hat einen eigenen.

# Modul Heizwerk

Raumweise Heizungsregelung.

- **Heizkörper und Flächenheizung** werden unterschiedlich geregelt (siehe unten), auch gemischt in einem Raum.
- **Fensterpause:** Thermostat auf Frostschutz oder aus, solange ein Fenster offen ist.
- **Heizpläne:** gemeinsame Pläne für mehrere Räume oder ein eigener Plan je Raum, Komfortzeiten je Wochentag, Import aus einem Kalender; Feiertage wie Wochenende.
- **Anwesenheit & Urlaub** (für das ganze Haus): Absenken, wenn alle weg sind; auf dem Heimweg vorheizen.
- **Lüften:** „Jetzt lüften“ mit Dauer, Lüft-Timer, Schimmel-Ampel, gelernte Lüftdauer je Raum – nur in Räumen mit Fensterkontakt.
- **Raumklima heute:** Empfehlungen gegen Hitze und Kälte (Sonne aufs Fenster, Beschattung durch Rollwerk).
- **Sicherheit:** Kindersicherung (Bediensperre der Thermostate), **Notbetrieb**, wenn ein Raumfühler ausfällt (Temperatur vom Thermostat oder fest 19 °C, einstellbar).
- **Bericht:** Heizdauer, Komfortzeit, Fensterpausen, Ø-Temperatur, Heizleistung je Raum mit Urteil, Ventilverlauf als Wärmekarte.

## Heizkörper oder Flächenheizung

| Einstellung | Heizkörper | Flächenheizung | Warum |
|---|---|---|---|
| Fensterpause nach | 60 s | 15 min | Kurzes Stoßlüften kühlt einen Estrich kaum aus, Abschalten bringt dort nichts |
| Vorheizen vor Komfortbeginn | 15 min | 120 min | Fußbodenheizungen brauchen Stunden zum Aufheizen |
| Max. Absenkung unter Komfort | unbegrenzt | 2 °C | Tiefes Absenken kostet bei trägen Systemen beim Wiederaufheizen mehr, als es spart |
| Thermostat nachführen | wählbar | aus | Heizkörper-Thermostate messen am Heizkörper zu warm |

Alle Werte lassen sich je Raum ändern; seltene Feinheiten (Absenkgrenze, Fenster-Temperatur, Ausgleich, Kalibrierung, Ventil, Übersteuern, Helfer) zeigt der Raum-Dialog erst mit dem Schalter **Experte** (gemerkt je Gerät). Leere Felder nutzen die Werte der Heizungsart.

## Weitere Funktionen

| Funktion | Wo | Was sie tut |
|---|---|---|
| Raum-Assistent | Heizwerk › Räume › „Raum anlegen“ | Schritt für Schritt: Bereich aus Home Assistant, Nutzung (Temperatur-Vorschläge), Heizungsart inkl. Mischbetrieb, Geräte automatisch aus dem Bereich, Komfort/Eco und Heizzeiten. „Ohne Assistent“ öffnet den vollen Dialog |
| Wartezeit beim Heimkommen | Hauswerk › Einstellungen › Anwesenheit | Erst nach X Minuten zu Hause wird wieder normal geheizt |
| Vorheizen: Lernen, feste Zeit oder aus | Heizwerk › Einstellungen › Vorheizen, je Raum unter Vorheizen & Fenster änderbar | Feste Zeit getrennt für Heizkörper und Flächenheizung. Lernend: misst je Raum, wie schnell er warm wird (°C pro Stunde), und startet so früh, dass die Komforttemperatur pünktlich erreicht ist (höchstens X Minuten vorher) |
| Gemeinsame Heizpläne | Heizpläne, im Raum unter „Heizplan“ auswählen | Ein Plan für mehrere Räume; Komfort/Eco bleiben je Raum. Beim Löschen behalten die Räume die Zeiten als eigenen Plan |
| Gemeinsamer Plan live aus Kalender | Heizpläne › Plan › „HA-Kalender (live)“ | Läuft ein Termin (optional mit Stichwort), heizen alle Räume mit diesem Plan auf Komfort; Vorheizen vor dem nächsten Termin. Termine werden alle 5 Minuten gelesen, ganztägige zählen nicht |
| Heizplan aus Kalender importieren | Heizpläne › „Aus Kalender importieren“ | Termine der nächsten 7 Tage (optional nach Stichwort) werden Zeitfenster, gleiche Uhrzeiten an mehreren Tagen zusammengefasst |
| Zeitplan oder Kalender aus Home Assistant | Raum › Heizplan › Aus Home Assistant | `schedule.*` oder `calendar.*` statt eines Heizplans (an bzw. Termin = Komfort), Vorheizen vor dem nächsten Schaltpunkt bzw. Termin |
| Urlaub aus Kalender | Hauswerk › Einstellungen › Urlaub | Läuft ein Termin mit einem der Stichworte (z. B. „Urlaub, Ferien“), ist Urlaub; Abfrage alle 5 Minuten, die nächsten Termine stehen im Pop-up |
| Abwesend: Temperatur oder Absenkung | Heizwerk › Einstellungen › Abwesenheit & Urlaub | „höchstens X °C“ oder „um X °C absenken“; wahlweise Thermostate ganz aus |
| Lange Abwesenheit | Heizwerk › Einstellungen › Abwesenheit & Urlaub | Nach X Tagen ohne Personen auf Frostschutz |
| Eco erzwingen | Übersicht, `switch.hauswerk_eco_erzwingen` | Alle Räume auf Eco (Boost und manuelle Änderungen gehen vor) |
| Fenster-Temperatur je Raum | Raum › Vorheizen & Fenster | Eigene Temperatur bei offenem Fenster statt Frostschutz |
| Heizperiode aus Entität | Heizwerk › Einstellungen › Saison | `input_boolean` o. Ä.: an = Heizperiode; Ersatzverhalten, wenn der Außensensor ausfällt |
| Manuelle Änderungen je Herkunft | Raum › Regelung | Am Gerät gedreht und in Home Assistant geändert getrennt übernehmen |
| Zeitfenster für Präsenzmelder | Raum › Geräte | Präsenzmelder zählt nur, solange ein `schedule.*` an ist |
| Fester Ausgleich, eigene Entitäten | Raum › Regelung | Sollwert-Ausgleich ±X °C; Kalibrier- und Ventil-Entität selbst wählen; Kalibrier-Intervall in den Einstellungen |
| Auf dem Heimweg vorheizen | Hauswerk › Einstellungen › Anwesenheit | Entfernungs-Sensoren (z. B. Integration „Nähe“): näher als X Meter gilt als zu Hause |
| Gäste | Übersicht, `switch.hauswerk_gaste` | Nie auf Abwesend absenken |
| Party | Übersicht, `switch.hauswerk_party` | Alle Räume mindestens auf Komfort, auch im Urlaub oder bei Abwesenheit |
| Boost | Raumkarte | Thermostate eines Raums für X Minuten ganz auf |
| Sommerpause | Heizwerk › Einstellungen › Saison | Thermostate aus (oder Frostschutz) ab einer Außentemperatur, 1 °C Hysterese, oder von Hand |
| Entkalkungsschutz | Heizwerk › Einstellungen, `switch.hauswerk_entkalken` | Einmal pro Woche alle Ventile für X Minuten ganz öffnen |
| Präsenzmelder | Raum › Geräte | Komfortzeit nur, wenn jemand im Raum ist – oder Komfort, sobald jemand da ist |
| Komfort/Eco aus Helfern | Raum › Regelung | `input_number` ersetzt den festen Wert |
| Kleinste Temperatur statt Aus | Raum › Erweitert | Für Thermostate, die „aus“ schlecht vertragen |
| Aus, wenn warm genug | Raum › Erweitert | Thermostat aus ab Soll + X °C, wieder an unter Soll |
| Übersteuern | Raum › Erweitert | Bei großer Abweichung höheren/tieferen Sollwert senden, damit träge Thermostate schneller reagieren |
| Kalibrieren | Raum › Erweitert | Offset-Entität des Thermostats (`number.*calibration*`/`*offset*`) auf den Raumsensor einstellen |
| Ventil direkt steuern | Raum › Erweitert | Ventil-Entität (`number.*valve*`/`*position*`) proportional zum Abstand zum Soll |
| Vorheizen nach Wetter | Heizwerk › Einstellungen › Vorheizen | Bezug 5 °C außen: je Grad kälter 4 % mehr Vorlauf, je Grad wärmer 4 % weniger (0,6- bis 1,8-fach). Lernende Räume rechnen ihre Aufheizgeschwindigkeit auf 5 °C um |
| Feiertage wie Wochenende | Hauswerk › Einstellungen › Kalender | Kalender der Integration „Arbeitstag“ (workday, ersatzweise ihr Sensor): fehlt an einem Werktag der Arbeitstag, gelten die Zeiten von Samstag oder Sonntag – in Heizwerk für alle Heizpläne (auch in der Vorschau), in Rollwerk fürs Öffnen und Schließen |
| Lüften & Schimmelschutz | Heizwerk › Einstellungen › Lüften | Hinweis „Jetzt lüften“, wenn drinnen ab X % Luftfeuchte und die Luft draußen trockener ist (absolute Feuchte, Taupunkt) – nur in Räumen mit Fensterkontakt |
| Nach dem Duschen nachheizen | Raum › Geräte (mit Feuchtesensor) | Steigt die Luftfeuchte in 15 Min. um X Prozentpunkte, heizt der Raum für X Min. auf Komfort (höchstens einmal pro Stunde) |
| Fenster ohne Kontakt erkennen | Raum › Vorheizen & Fenster | Fällt die Raumtemperatur in 5 Min. um X °C (Standard 1 °C), Fensterpause für X Min. (Standard 15) |
| Weitere Geräte nur anzeigen | Raum › Geräte | Z. B. Heizkörper-Thermostat, Stellantrieb oder Schalter der Fußbodenheizung neben dem Wandthermostat, das Heizwerk einstellt: Symbole an Raumkarte und kompakter Kachel – Ventil mit Öffnung in % (höchster Wert; gelesen aus dem Thermostat oder automatisch aus einem %-Sensor wie „Ventilöffnungsgrad“ am selben Gerät), Fußbodenheizung an/aus – und alle Werte auf der Raumseite |
| Zweite Regelung erkennen | automatisch, Hinweis unter der Glocke | Nennt eine andere Integration ein Thermostat in ihren Attributen (z. B. Better Thermostat, ein anderes Heizungsprogramm) oder stellen Automationen, Skripte oder Integrationen es 3-mal in 2 Stunden um, warnt Hauswerk mit deren Namen. Solche Änderungen stehen im Protokoll als „von …“ |
| Wandthermostat und Heizkörper gekoppelt | Raum › Geräte | Wandthermostat und Heizkörper-Thermostate im Raum (erkannt am Modell, z. B. HmIP-WTH und HmIP-eTRV, sonst am Namen): Hauswerk stellt nur das Wandthermostat, die Heizkörper folgen über die CCU. Weicht ein Heizkörper länger als 15 Min. ab, stellt Hauswerk ihn wieder selbst. „Alle selbst stellen“ schaltet das ab |
| Mischbetrieb (Fußbodenheizung + Heizkörper) | Raum › Geräte | Gewählte Heizkörper-Thermostate (in der CCU aus der Heizgruppe genommen, auf manuell) sind Zusatzheizung: zu (Frostschutz), solange die Fußbodenheizung über das Wandthermostat reicht; Raum-Soll (um den Messfehler am Heizkörper erhöht), wenn der Raum X °C (Standard 0,5) unter Soll liegt, beim Vorheizen und Boost – bis 0,1 °C unter Soll. Nicht gewählte Heizkörper folgen weiter dem Wandthermostat |
| Funk-Auslastung (Duty Cycle) | Hauswerk › Einstellungen › Funk-Auslastung | Duty-Cycle-Sensoren (automatisch alle %-Sensoren mit „duty_cycle“, z. B. CCU, Access Point, Router): ab X % (Standard 70) nur Betriebsart-Wechsel und Änderungen ab 1 °C, höchstens alle 15 Min. je Thermostat, keine Ventil- und Kalibrier-Befehle. Geräte mit „Duty Cycle erreicht“ bekommen keine Befehle |
| Heizkörper bleibt kalt | automatisch, Glocke und Nachricht | Ventil eine Stunde ≥ 90 % offen, Raum ≥ 0,5 °C unter Soll und kaum wärmer (< 0,3 °C): Hinweis auf Luft im Heizkörper, hängenden Ventilstift oder fehlende Wärme; bei mehreren Räumen gleichzeitig: Heizung prüfen |
| Wärmeanforderung | Heizwerk › Einstellungen › Wärmeanforderung | Wärmeerzeuger (z. B. Zone der Vaillant-Anlage) absenken oder ausschalten, wenn X Min. kein Raum Wärme braucht (Ventil unter X %, kein Vorheizen/Boost); sofort zurück, sobald ein Raum Wärme braucht; beim Vorheizen optional anheben. Gemerkte Werte werden wiederhergestellt |
| Heizleistung je Raum | Heizwerk › Bericht | Urteil (Passt, Reserve, Knapp, Reicht nicht, Messung prüfen) aus „Komfort erreicht“, Ø Abweichung, Ø Ventil und „ganz auf“, Aufheizgeschwindigkeit, überheizt und kalten/milden Tagen – mit Ursachen und Tipps (Heizkörper/Vorlauf, Thermostat misst falsch, Heizkurve bei Frost, Reserve für niedrigere Vorlauftemperatur) |
| Ventilverlauf | Heizwerk › Bericht | Ø Ventilöffnung je Raum und Stunde als Wärmekarte (inkl. Fußbodenheizung an/aus) |
| Diagnose | Geräte & Dienste › Hauswerk › ⋮ › Diagnose herunterladen | Einstellungen, Räume, Zustände aller beteiligten Entitäten (mit Gerätemodell) und die letzten 1500 Protokolleinträge als Datei; Fehler eines Moduls stehen unter „fehler“ |
| Homematic-Verknüpfungen | Heizwerk › Einstellungen, Raum › Geräte; Lichtwerk › Einstellungen, Leuchte | Direktverknüpfungen der CCU (Integration „Homematic(IP) Local“, nur lesen): Kopplung Wandthermostat/Heizkörper, Fensterpause der CCU überlassen, Hinweise bei fehlenden Verknüpfungen oder freien Aktor-Kanälen; Lichtwerk erkennt Leuchten, die ein Melder oder Taster direkt schaltet (nicht „von Hand“, Warnung bei doppeltem Schalten) |
| Batterie-Warnung | Wartung, Einstellungen › Benachrichtigungen | Laut Battery Notes: Aufgabe „Batterie wechseln“ in der Wartung (mit Batterietyp und „Gewechselt“) und auf Wunsch Nachricht; Hauswerk erkennt den Wechsel auch selbst |

## Vorrang der Betriebsarten

`Automatik aus` › `Fenster offen` › `Entkalken` › `Sommerpause` › `Boost` / `Manuell` › `Party` › `Urlaub` › `Abwesend` › `Präsenzmelder` › `Vorheizen` / `Komfort` / `Eco`

Danach kann **Warm genug** einen Raum noch abschalten (außer beim Boost).

- **Manuell**: Wer am Thermostat dreht oder im Panel ± tippt, bekommt den Wert bis zur nächsten Planänderung (abschaltbar je Raum).
- **Abwesend** senkt nur ab und hebt nie an.
- Thermostate, die vom Nutzer ausgeschaltet wurden (`off`), lässt Hauswerk in Ruhe.
- Thermostate, die Hauswerk wegen eines offenen Fensters ausgeschaltet hat, schaltet es danach wieder in den vorherigen Modus, auch nach einem Neustart.

# Modul Rollwerk

Rollläden mit **Profilen** nach dem Vorbild der [Cover Control Automation (CCA)](https://github.com/hvorragend/ha-blueprints) – ohne Blueprint und YAML, alles im Panel (Rollwerk › Rollläden und Rollwerk › Einstellungen).

- **Rollläden-Seite:** nach Räumen aus Home Assistant, je Rollladen Stellung, was die Automatik gerade will und warum, ↑ ■ ↓ und Schieberegler; Hinweise für Beschattung, gekippt/offen, Bewohner schläft, von Hand – mit „Automatik übernimmt“.
- **Profile:** jeder Rollladen nutzt ein Profil (z. B. „Standard“, „Süd mit Hitze“, „Schlafzimmer“) mit fünf Abschnitten; Profile lassen sich anlegen, kopieren, umbenennen (Name oben im Profil-Dialog) und löschen (die Rollläden bekommen dann ein gewähltes Ersatzprofil). Zuerst nur das Wichtige, mit **Experte** alle Einstellungen der Cover Control Automation:
  - **Tagesablauf:** nach Uhrzeit oder mit der Sonne (früheste/späteste Zeit, Werktag und frei getrennt, Sonnenhöhe), Stellungen in % für öffnen und schließen; abends wahlweise **in zwei Stufen** (Stufe 1 auf X % ab Sonnenrichtung, -höhe oder Uhrzeit, Stufe 2 zur spätesten Zeit ganz zu – beide schaltbar); Experte: Kalender, Helligkeit, „Arbeitstag morgen“.
  - **Sonnenschutz:** Fensterrichtung per Kompass mit **Empfehlung je Himmelsrichtung** (übernehmbar) und ein Satz mit − / + für Sonnenhöhe, Außentemperatur und Stellung; Experte: Bedingungen mit und/oder, Sonnenhöhe, Innen-/Außentemperatur, Helligkeit, Vorhersage, Wetterlage, Wartezeiten.
  - **Fenster & Lüften:** Tür offen = nicht herunterfahren (oder höchstens bis X %) – auch beim Erzwingen; gekippt = Lüftungsstellung (in jedem Profil standardmäßig an).
  - **Ausnahmen:** niemand zu Hause (wie immer, tagsüber zu, beschattet) und Urlaub mit zufälligen Zeiten – beides aus Hauswerk › Anwesenheit/Urlaub; von Hand verstellt; Schlafzimmer-Schalter; Experte: Erzwingen.
  - **Feinheiten:** alle Stellungen; Experte: Toleranz, Fahrzeit, Verzögerung, Regeln im Detail.
- **Assistent „Rollladen hinzufügen“:** Rollläden wählen, Richtung am Kompass, Kontakte (im Bereich gefunden), Raum-Art und Sonnenschutz – passendes Profil wird vorgeschlagen oder neu angelegt (Name frei wählbar).
- **Tagesleiste:** je Profil und Rollladen – heute öffnen, Beschattung möglich, schließen – und „Als Nächstes“.
- **Je Rollladen:** Profil, Raum aus Heizwerk (automatisch über den Bereich), Kontakte (aus dem Heizwerk-Raum: Türen = ganz offen, Fenster = gekippt – oder eigene), Automatik und Sturmschutz an/aus. Die Raumtemperatur aus Heizwerk zählt beim Sonnenschutz als Innentemperatur.
- **Garagentore:** eigene Kachel mit Tor-Bild in der Größe der Rollläden, Öffnung in %, „offen seit“ und ⚠ solange offen; ein Tipp zeigt Kontakt, Taster und die Fahrten der letzten 7 Tage. Tore ohne eigene Stellung lassen sich mit einer Template-Vorlage (Taster + Kontakt + Fahrzeit) als `cover` mit Lage in % einbinden.
- **Sturmschutz:** ab der Sturmgrenze aus Hauswerk › Wetter hoch, Ende nach 15 Min. unter 80 %; Böen vom Wetterdienst oder dem Böen-Sensor unter Hauswerk › Wetter.
- **Nach Neustart:** nichts, verpasste Wechsel nachholen oder immer auf Sollstellung.

**Protokoll:** jede Fahrt (Kategorie „Rollläden“, mit Grund und vorheriger Stellung), Übersteuerungen von Hand, Sturmschutz sowie Änderungen an Profilen und Rollläden mit Vorher → Nachher; Filter „Rollwerk“.

Einstellungen aus Version 0.24 werden beim ersten Start übernommen (je Fassade ein Profil). Anwesenheit, Urlaub, Feiertage, Sonnenstand, Wetter und Sturmgrenze stellt man nur einmal unter Hauswerk ein. Alles steht im Protokoll.

# Modul Kraftwerk

Zeigt, woher der Strom kommt und wohin er fließt (Kraftwerk › Energiefluss):

- **Energiefluss live:** Solar, Netz (Bezug oder Einspeisung), Batterie (lädt/entlädt, Ladestand) und Haus als Kreise; animierte Linien zeigen, wer wen versorgt – Solar zuerst ins Haus, dann in die Batterie, der Rest ins Netz. Am Haus steht, wie viel Prozent gerade selbst gedeckt sind.
- **Verbraucher jetzt:** einzelne Geräte mit Leistungsmessung (Wärmepumpe, Wallbox …) mit eigenem Namen, passendem Symbol (nach dem Namen gewählt) und Anteil am Hausverbrauch; der Rest erscheint als „Sonstiges“.
- **Heute und Verlauf** (Heute, 7 Tage, 30 Tage, 12 Monate): erzeugt, verbraucht, Netzbezug, eingespeist, Batterie, **Eigenverbrauch** und **Autarkie** in %, Kosten bzw. Ertrag. Balken je Stunde, Tag oder Monat: Verbrauch aus Solar, Batterie und Netz, darunter die Einspeisung.
- **Einstellungen:** nur die Leistungs-Sensoren (W/kW) für Solar, Netz (mit Vorzeichen oder Bezug/Einspeisung getrennt, Vorzeichen umkehrbar), Batterie (+ Ladestand), Hausverbrauch (sonst errechnet) und Verbraucher. **Automatisch erkennen** schlägt sie vor – aus dem Energie-Dashboard, von denselben Geräten wie die dort eingetragenen Zähler oder nach Namen.
- **Nichts doppelt:** Zähler (kWh) und Preise kommen aus dem **Energie-Dashboard von Home Assistant** und dessen Statistik.
- **Widget „Energie“** für die Startseite: klein Solar und Netz, mittel vier Werte und Autarkie heute, groß mit Energiefluss und Tageswerten.
- **Solar-Prognose** aus dem Energie-Dashboard (z. B. Forecast.Solar): Stundenbalken mit Grundlast-Linie und „Heute ab 11 Uhr ca. 1,8 kW Überschuss“.
- **Grundlast** (Verlauf): niedrigster Verbrauch nachts, Kosten im Jahr, welche Verbraucher dazu beitragen.
- **Akku-Rest:** gespeicherte Energie und „reicht bis ca. 04:30“ – rot, wenn er vor Sonnenaufgang leer ist.
- **Fertig-Erkennung:** Waschmaschine, Trockner, Spülmaschine & Co. an einer Steckdose mit Messung – Hauswerk lernt das Muster je Gerät, meldet „fertig“ mit Dauer und kWh (Knöpfe „Ausgeräumt“, „Läuft noch“) und zeigt auf der Startseite „fertig um …“.
- **Steuern:** Überschuss nutzen („laufen lassen“ mit Mindestlaufzeit oder „einmal starten“ für Spülmaschine & Co.), Standby nachts aus, Akku-Reserve vor schlechter Solar-Prognose.
- **Wächter:** Stromfresser (z. B. Kühlschrank mit vereister Dichtung), gestiegene Grundlast, Wechselrichter liefert nichts, Akku wird nicht mehr voll, Zähler sendet nicht.

# Modul Lichtwerk

Licht mit **Profilen** nach dem Vorbild des Blueprints [🔆 Smart Light](https://community.home-assistant.io/t/smart-light-entity-sun-elevation-ambient-time-triggers/527354) (Blackshome) – ohne Blueprint und YAML, alles im Panel (Lichtwerk › Licht und Lichtwerk › Einstellungen). Ein Profil entspricht einer Smart-Light-Automation, jede Leuchte (auch Gruppe oder Schalter) nutzt eines.

- **Einschalten:** Sonne sinkt unter x°, Helligkeit fällt unter x lx, Uhrzeit, eine Entität geht an (z. B. Fernseher), die Rollläden im selben Bereich schließen.
- **Ausschalten:** spätestens um, Sonne steigt über x°, Helligkeit über x lx, Entität aus.
- **Wechsel statt Zustand** wie im Blueprint: an bei Sonnenuntergang, aus um 23:00 – und um 5 Uhr nicht wieder an. Feste Auslöser (Sonne, Uhrzeit) werden für heute vorausberechnet: Tagesleiste, „als Nächstes“ und der richtige Stand nach einem Neustart.
- **Bewegung** (optional, wie „Sensor Light“): an bei Bewegung (nur wenn dunkel), aus nach x Min. ohne Bewegung.
- **Tage:** Wochentage und Arbeitstage-Kalender aus Hauswerk.
- **Licht:** Helligkeit, Übergang, Farbtemperatur oder Farbe; **dynamisch** nach Sonnenhöhe oder Helligkeit; **Nachtlicht** mit eigener Helligkeit und Überblenden.
- **Tageszeiten:** je Profil Szenen ab Uhrzeit mit eigener Helligkeit und Farbtemperatur (z. B. Morgen kühl, Abend warm, Nacht gedimmt) – in der Tagesleiste farbig; beim Wechsel wird übergeblendet.
- **Ansicht „Räume“:** je Raum eine Kachel mit allen an/aus, den Leuchten als Zeilen und einem gemeinsamen Profil für den Raum.
- **Bericht** (Lichtwerk › Bericht): Brenndauer je Leuchte und Tag (7 Tage), Energie aus der Messung am Gerät oder der eingetragenen Leistung, wie oft von Hand geschaltet; **Vorschläge** wie „Profil „Abendlicht“: 4× von Hand eingeschaltet, im Mittel 20 Min. vor dem Plan – früher einschalten?“ oder „brennt 6 Std. am Tag – Bewegungsmelder?“.
- **Gerätezustand:** Funk schwach und „schaltet nicht“ (Lichtwerk prüft 30 s nach jedem Befehl) – an der Kachel, unter „Zu tun“ und im Protokoll; „n nicht erreichbar“ öffnet die Liste mit „seit wann“. Schwache Batterien stehen in der Wartung.
- **Ablauftimer:** Licht über Bewegungsmelder zeigt „aus in 0:42“ – bei HmIP-Direktverknüpfungen mit der Einschaltdauer aus der CCU, nach einigen Schaltungen mit der gelernten tatsächlichen Zeit.
- **Vorrang:** Automatik aus › Pause-Schalter › von Hand (Automatik wartet bis zum nächsten Wechsel oder eine feste Zeit) › niemand zu Hause (aus; im Urlaub optional Anwesenheits-Simulation mit zufälligen Zeiten) › Bewegung › Profil. Die Ursache steht an jeder Kachel.
- **Vorlagen:** Abendlicht, Außenlicht, Flur mit Bewegung, Fernsehlicht, Deko/Weihnachten, Morgenlicht.
- **Benachrichtigungen:** „Licht an, niemand zu Hause“ und „Leuchte nicht erreichbar“.
- **Übernahme:** bestehende Licht-Automationen werden aufgelistet und lassen sich nach dem Einrichten abschalten.
- **Widget „Licht“**, Zeile in „Lage“ und im Bildschirmschoner, Symbole in der Legende, Protokoll mit Filter „Lichtwerk“.

# Modul Wachwerk

Wachwerk findet die Sicherheitsgeräte selbst (Einstellungen › Wachwerk, dort auch von Hand wählbar):

- **Rauch-, CO- und Wassermelder:** Alarm als wichtige Nachricht (auch in der Ruhezeit). Bei Rauch oder CO fahren alle Rollläden hoch und alle Lichter gehen auf 100 % – als Fluchtweg (abschaltbar).
- **Amtliche Warnungen** (NINA, DWD): neue Warnung mit Überschrift und Text als Nachricht und unter der Glocke.
- **Türen & Tore:** Hinweis, wenn länger offen als eingestellt; beim Verlassen des Hauses ein **Check**, was noch offen (Türen, Fenster aus Heizwerk) oder an ist (Lichter aus Lichtwerk).
- **Alarmanlage** (ohne Code, z. B. Alarmo): scharf abwesend / zu Hause / Nacht oder unscharf – auf der Seite und als Wand-Kachel.
- **Klingel:** Nachricht mit Kamerabild, Zähler der Woche.
- **Sicherheits-Check:** Admins ohne Zwei-Faktor, alte Zugangstoken, Fernzugriff, Cloud-Integrationen mit lokaler Alternative, Sicherheits-Updates, Backup-Alter – dazu eine Checkliste zum Abhaken.

# Modul Beetwerk

- **Mähroboter:** Start, Pause, Station, Feierabend und Winterpause; Mähpause bei Regen, nassem Boden, Frost und während der Bewässerung; „Garten belegt“ für Grillabende.
- **Bewässerung:** Ventile, Bodenfeuchte und Smart Irrigation; Alarm, wenn ein Ventil zu lange offen ist.
- **Verschleiß:** Messer, Begrenzungsdraht, WLAN, Akku und Feuchte als Wartung bzw. Ticket.

# Modul Putzwerk

- **Saugroboter mit Garage:** Räume von der Karte mit Ampel (wann zuletzt gereinigt), Raumreinigung in gewählter Reihenfolge und Anzahl, Garage vor dem Start öffnen und danach schließen.
- **Verbrauchsmaterial** (Bürsten, Filter, Sensoren) als Wartung mit „Erledigt“, das den Zähler im Gerät zurücksetzt.

# Modul Netzwerk

Für die FRITZ!Box (Integration „FRITZ!Box Tools“) und QNAP-NAS.

- **Geräte:** nach Heim- und Gastnetz, WLAN-Band oder LAN, Repeater, zuletzt online, zugehöriges Gerät in Home Assistant; neue Geräte mit „Kenne ich“, verschwundene Geräte, Internetzugang je Gerät.
- **Internet:** Ausfälle der letzten 30 Tage, Durchsatz 24 Std./7 Tage.
- **NAS & Backups:** Volumes mit „voll in …“, Plattenzustand und Temperaturen, Backups von Home Assistant je Ziel.

# Modul Druckwerk

Für 3D-Drucker von Bambu Lab mit der Integration „Bambu Lab“ (HACS). Unter Einstellungen › Druckwerk den Sensor „Druckstatus“ des Druckers und seine Steckdose wählen; alles Übrige findet Druckwerk am Gerät (auch das AMS).

- **Drucker:** Fortschrittsring, Schicht, fertig um, Restzeit, Gewicht, Strom bisher; Düse, Bett und Druckraum mit Ziel; Kamera bzw. Titelbild; Druckraumlicht und Steckdose. Pause und Abbrechen nur, wenn die Integration dafür Knöpfe hat (LAN-Entwicklermodus; nicht bei Bambu-Cloud mit MQTT-Verschlüsselung).
- **Filament:** AMS-Slots mit Farbe, Typ, Restmenge und „in Benutzung“, Feuchte-Ampel, Trocknung mit Restzeit.
- **Spulen und Lager:** jede Bambu-Spule am RFID-Chip erkannt – Rest in Gramm, verbrauchtes Filament und Zahl der Drucke je Spule (mehrfarbige Drucke nach Rückgang des Rests aufgeteilt). Originalverpackte Spulen mit Anzahl im Lager; „Bald leer“ zeigt Ersatz im Lager oder „nachkaufen“.
- **Verlauf:** 30 Tage (Drucke, Erfolgsquote, Stunden, Filament, Strom, Kosten, Bereitschaft), jeder Druck mit Dauer, Gewicht je Spule, kWh, € und Zeitraffer; Wartung nach Druckstunden mit „Erledigt“.
- **Nachrichten:** fertig mit Titelbild, Fehler, abgebrochen, vom Drucker angehalten (z. B. Filament leer), AMS zu feucht, Filament fast leer, Wartung fällig; Live-Kachel auf dem iPhone während des Drucks.
- **Steckdose aus nach dem Druck** (auf Wunsch): sobald Düse und Bett abgekühlt sind – nie während Druck, Pause oder Trocknung. Solange die Steckdose aus ist, meldet die Wartung die Entitäten des Druckers nicht als „nicht verfügbar“.

# Hausdienste

## Wartung und Tickets

- **Aufgaben** aus Vorlagen oder eigene – fällig nach **Intervall**, **Saison**, **Termin** oder **Nutzung** (Durchläufe der Fertig-Erkennung, Betriebsstunden, Zählerstand). Je Aufgabe Raum, zuständige Person, Gerät (Modell, Kaufdatum, Garantie, Ersatzteil, Anleitung) und Fachbetrieb mit „Termin vereinbaren“. Beim Erledigen Notiz, Kosten, Messwert und Foto; Kosten je Jahr.
- **Automatisch:** schwache Batterien (Battery Notes), Verbrauchsmaterial aus den Geräten (Saug- und Mähroboter, Spülmaschine …), Melder am Lebensende, Garantie-Ende, Updates, Technik-Prüfung (nicht verfügbare Entitäten, fehlende Aktionen in Automationen, Skripten und Dashboards, gestörte Integrationen, Rechner).
- **Tickets** für Störungen, die Hauswerk findet (Heizkörper bleibt kalt, Gerät offline, Integration gestört, Mäher-Verschleiß), und für eigene Meldungen mit Ort-Vorauswahl: Status **Offen · In Arbeit · Wartet · Erledigt**, zuständige Person, Verlauf mit Notizen und Kosten. Tritt ein Problem binnen 30 Tagen wieder auf, öffnet sich das alte Ticket („2× aufgetreten“, ab dem 3. Mal „Fachmann fragen?“). „Wartet“ stellt die Erinnerung ruhig. Nachricht nur bei neuen oder wieder geöffneten Tickets.
- **„Erledigt“ auf der Startseite** stellt den Punkt auch in der Wartung zurück.
- **In Home Assistant:** Aufgabenliste `todo.hauswerk_wartung` und Kalender `calendar.hauswerk_wartung`.

## Briefing, Berichte und Kalender

- **Morgen-Briefing:** eine Nachricht zur gewählten Uhrzeit (Werktag/Wochenende getrennt) mit bis zu 6 Zeilen aus Warnungen, Wetter, Terminen und **Geburtstagen**, Heizung und Fenstern, Strom und Geräten, Müll und Wartung, Garten, Putzen und Technik.
- **Wochenbericht** (Standard Sonntag 18:00) je Modul eine Zeile, auf Wunsch von einer KI formuliert; **Jahresrückblick**.
- **Tagesablauf:** was Hauswerk heute noch tut (Rollläden, Licht, Heizen, Mähen …), mit „Auslassen“ für heute.
- **Geburtstage, Hochzeits- und Todestage** aus einem Kalender mit eigenem Symbol und Alter. Dienst `hauswerk.kalender_jaehrlich` fasst einzelne ganztägige Termine zu jährlichen Serien zusammen.

# Entitäten und Dienste

| Entität / Dienst | Inhalt |
|---|---|
| `switch.hauswerk_urlaub` | Urlaub an/aus (von Hand), für Automationen |
| `switch.hauswerk_gaste` / `switch.hauswerk_party` / `switch.hauswerk_eco_erzwingen` / `switch.hauswerk_entkalken` | Gäste, Party, Eco erzwingen, Entkalkungsschutz |
| `switch.hauswerk_<raum>_automatik` | Automatik des Raums |
| `sensor.hauswerk_<raum>_soll` | Solltemperatur, Attribute: Betriebsart, Raumtemperatur, Luftfeuchte, Fenster offen, heizt, manuell bis |
| `sensor.hauswerk_<raum>_heizdauer_heute` | Heizminuten heute |
| `sensor.hauswerk_leistung` | Leistung des Hauses (Kraftwerk) |
| `todo.hauswerk_wartung` / `calendar.hauswerk_wartung` | Wartung als Aufgabenliste und Kalender |
| `hauswerk.kalender_jaehrlich` | Einzelne ganztägige Termine eines Kalenders zu Jahresserien zusammenfassen (`probe: true` = nur berichten) |

# Aufbau des Projekts

```
custom_components/hauswerk/
  __init__.py       Einstieg, Panel, Module (hass.data["hauswerk"]: "log", "haus", "heizen", "rollwerk", "kraftwerk", "lichtwerk", …)
  core.py           Hauswerk-Kern für alle Module: Anwesenheit, Urlaub (auch Kalender), Wetter (Frost-Vorhersage),
                    Benachrichtigungen mit Ruhezeit, Darstellung, Widgets, Berechtigungen (config/.storage/hauswerk.haus)
  logic.py          Modul Heizwerk: Regel-Logik ohne Home-Assistant-Abhängigkeit (getestet)
  controller.py     Modul Heizwerk: Speicher, Zustandsüberwachung, Ansteuerung der Thermostate, Statistik
  log.py            Protokoll für alle Module (config/.storage/hauswerk.protokoll, 14 Tage)
  rollwerk.py       Modul Rollwerk: Rollläden (config/.storage/hauswerk.rollwerk)
  kraftwerk.py      Modul Kraftwerk: Sensoren für den Energiefluss (config/.storage/hauswerk.kraftwerk)
  light_logic.py    Modul Lichtwerk: Regel-Logik (Auslöser, Vorausrechnung, Nachtlicht, Vorrang), getestet
  lichtwerk.py      Modul Lichtwerk: Lichter und Profile (config/.storage/hauswerk.lichtwerk)
  beetwerk.py, wachwerk.py, putzwerk.py, druckwerk.py, netzwerk_modul.py   weitere Module
  dienste.py        Hausdienste: Wartung, Wochenbericht, Briefing (briefing.py), Tickets (tickets.py), Kalender (kalender.py)
  diagnostics.py    Diagnose-Download (Geräte & Dienste › Hauswerk › Diagnose herunterladen)
  api.py            WebSocket-Befehle fürs Panel (hauswerk/heizen/get, /subscribe, /room/save …, hauswerk/log/get, /subscribe, hauswerk/notify/test)
  sensor.py, switch.py, entity.py
  brand/            Logo und Symbol für Home Assistant (icon.png, logo.png, dark_logo.png, je mit @2x)
  frontend/hauswerk-panel.js   Panel als Web-Komponente, ohne Build-Schritt
tests/test_logic.py             Regel-Logik
tests/test_smoke.py             Kern, Heizwerk und Protokoll mit nachgebautem Home Assistant
tests/test_panel.py             Panel und Backend passen zusammen (Widget-Typen)
tests/test_panel_ui.py          Klicktests im Browser (Playwright): alle Seiten, Fenster, Widgets; gesendete Befehle gegen api.py
dev/vorschau.html               Panel mit simuliertem Home Assistant im Browser ansehen
.github/workflows/ci.yml        Prüfen bei jedem Push: pytest, hassfest, HACS
.github/workflows/release.yml   Release, sobald sich die Version in manifest.json ändert; Text aus CHANGELOG.md
CHANGELOG.md                    Änderungen je Version – erscheinen als Update-Notizen in Home Assistant (HACS)
```

Nach jeder Änderung am Panel `python3 dev/pack.py` ausführen – das legt die komprimierte `hauswerk-panel.js.gz` daneben (ein Test prüft, dass sie passt).

Tests: `pip install pytest`, dann im Projektordner `python -m pytest tests` (Home Assistant wird nicht gebraucht). Für die Klicktests zusätzlich `pip install playwright voluptuous` und `python -m playwright install chromium`.

Vorschau: `dev/vorschau.html` direkt im Browser öffnen. Alle Daten sind erfunden, Speichern wirkt nur bis zum Neuladen.

Speicher: alle Daten in `config/.storage/hauswerk.*` (Kern `hauswerk.haus`, Heizwerk `hauswerk.heizen`, je Modul eine eigene Datei).

## Mitmachen

Fehler und Wünsche bitte als [Issue](https://github.com/MaZoresu/Hauswerk/issues). Bei jedem Push laufen Tests, hassfest und die HACS-Prüfung (Workflow „Prüfen“).
